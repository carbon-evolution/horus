"""Yahoo Finance quarterly statements -> financialsTTM + financialHealth (#84).

financialsTTM[id]: up to 8 reported quarters (oldest first) of revenue, net
profit, operating income, R&D and capex in $B, each with its period-end date.
Amounts are converted to USD at the day's Yahoo FX rate (recorded with its
date); a company with no quarterly data gets no series (nothing synthetic).

financialHealth[id]: 0-100, the mean of four sub-scores from reported figures,
each linear between the bounds in SCALES and clamped:
  net margin (TTM), revenue growth (latest quarter vs the same quarter a year
  earlier), current ratio and debt-to-equity (latest balance sheet).
At least three of the four inputs must exist, else no score. The inputs, the
statement date and the method are stored next to the score so the UI can show
how it was reached."""
import math
import time
from datetime import date

import entities
from real_loader import read_dataset
from sources import filing_quarters as fq
from sources.base import get_json
from config import DART_API_KEY

REVENUE_ROWS = ("Total Revenue", "Operating Revenue")
PROFIT_ROWS = ("Net Income", "Net Income Common Stockholders")
OPINC_ROWS = ("Operating Income",)
RND_ROWS = ("Research And Development",)
CAPEX_ROWS = ("Capital Expenditure", "Purchase Of PPE")
MAX_QUARTERS = 8

# sub-score = 0 at the first bound, 100 at the second (linear, clamped)
SCALES = {
    "netMargin": (-0.10, 0.30),       # TTM net income / TTM revenue
    "revenueGrowth": (-0.20, 0.30),   # latest quarter vs same quarter a year before
    "currentRatio": (0.8, 2.5),       # current assets / current liabilities
    "debtToEquity": (2.0, 0.0),       # total debt / equity (lower is better)
}
METHOD = ("Mean of four 0-100 sub-scores: TTM net margin (-10%→0, 30%→100), YoY quarterly "
          "revenue growth (-20%→0, +30%→100), current ratio (0.8→0, 2.5→100), "
          "debt-to-equity (2.0→0, 0→100).")


def _num(v) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _row(df, names) -> dict:
    """{period-end date 'YYYY-MM-DD': value} for the first row with data."""
    if df is None or getattr(df, "empty", True):
        return {}
    for n in names:
        if n in df.index:
            out = {str(c.date()): _num(v) for c, v in df.loc[n].items()}
            out = {k: v for k, v in out.items() if v is not None}
            if out:
                return out
    return {}


def inventory_days(inv: dict, cogs: dict) -> dict:
    """{period end: days of inventory} = inventory / quarterly cost of sales x 91 (pure).
    Ratios are currency-free, so no FX is needed."""
    return {e: round(inv[e] / cogs[e] * 91, 1) for e in inv if cogs.get(e) and cogs[e] > 0 and inv[e] >= 0}


def industry_inventory(per_company: dict[str, dict]) -> list[dict]:
    """Median days of inventory per calendar quarter across companies; a
    quarter needs at least 3 companies and 60% of those reporting inventory,
    so the median compares like with like (pure)."""
    from statistics import median
    by_q: dict[str, list[float]] = {}
    for days in per_company.values():
        for end, d in days.items():
            by_q.setdefault(quarter_label(end), []).append(d)
    keys = sorted(by_q, key=lambda q: (q[-2:], q[1]))   # "Q3'26" -> year, quarter
    need = max(3, -(-len(per_company) * 3 // 5))
    return [{"period": q, "value": round(median(by_q[q]), 1), "companies": len(by_q[q])}
            for q in keys if len(by_q[q]) >= need][-8:]


def quarter_label(end: str) -> str:
    y, m = int(end[:4]), int(end[5:7])
    return f"Q{(m - 1) // 3 + 1}'{str(y)[2:]}"


def build_series(rev: dict, profit: dict, opinc: dict, rnd: dict, capex: dict, fx: float) -> list[dict]:
    """Quarters with reported revenue, oldest first, $B USD; pure (unit-tested)."""
    pts = []
    for end in sorted(rev)[-MAX_QUARTERS:]:
        b = lambda d: round(d[end] * fx / 1e9, 3) if end in d else None  # noqa: E731
        p = {"period": quarter_label(end), "end": end, "revenue": b(rev), "profit": b(profit),
             "opIncome": b(opinc), "rnd": b(rnd)}
        c = b(capex)
        p["capex"] = abs(c) if c is not None else None   # cash-flow capex is negative
        pts.append(p)
    return pts


def _sub(name: str, v: float) -> float:
    lo, hi = SCALES[name]
    return max(0.0, min(100.0, (v - lo) / (hi - lo) * 100))


def build_health(rev: dict, profit: dict, cur_assets: dict, cur_liab: dict, debt: dict,
                 equity: dict) -> dict | None:
    """Score from reported figures; None if fewer than three inputs exist (pure)."""
    inputs: dict[str, float] = {}
    q = sorted(rev)
    last4 = q[-4:]
    if len(last4) == 4 and all(d in profit for d in last4):
        r = sum(rev[d] for d in last4)
        if r > 0:
            inputs["netMargin"] = sum(profit[d] for d in last4) / r
    if len(q) >= 5:
        latest, year_ago = q[-1], q[-5]
        # the column 4 places back must really be ~a year earlier (Yahoo skips quarters)
        gap = (int(latest[:4]) - int(year_ago[:4])) * 12 + int(latest[5:7]) - int(year_ago[5:7])
        if 11 <= gap <= 13 and rev[year_ago] > 0:
            inputs["revenueGrowth"] = rev[latest] / rev[year_ago] - 1
    bs = sorted(set(cur_assets) & set(cur_liab))
    if bs and cur_liab[bs[-1]] > 0:
        inputs["currentRatio"] = cur_assets[bs[-1]] / cur_liab[bs[-1]]
    eq = sorted(equity)
    if eq:
        e = equity[eq[-1]]
        if e <= 0:
            inputs["debtToEquity"] = SCALES["debtToEquity"][0]   # negative equity: worst
        elif eq[-1] in debt:
            inputs["debtToEquity"] = debt[eq[-1]] / e
    if len(inputs) < 3:
        return None
    score = round(sum(_sub(k, v) for k, v in inputs.items()) / len(inputs))
    as_of = max([q[-1]] + ([bs[-1]] if bs else []) + ([eq[-1]] if eq else []))
    return {"score": score, "asOf": as_of, "inputs": {k: round(v, 4) for k, v in inputs.items()},
            "method": METHOD}


_FX: dict[str, tuple[float, str]] = {}


def fx_to_usd(cur: str) -> tuple[float, str] | None:
    """(rate, date) from Yahoo `{CUR}USD=X`; None if unavailable (company then skipped)."""
    if cur == "USD":
        return 1.0, time.strftime("%Y-%m-%d")
    if cur not in _FX:
        try:
            import yfinance as yf
            h = yf.Ticker(f"{cur}USD=X").history(period="5d")["Close"].dropna()
            _FX[cur] = (float(h.iloc[-1]), str(h.index[-1].date()))
        except Exception:
            return None
    return _FX[cur]


SEC_FACTS = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
EDGAR_DOC = "https://www.sec.gov/Archives/edgar/data/{cik}/{accn}-index.html"


def _fresh(ends, days: int = 200) -> bool:
    return bool(ends) and (date.today() - date.fromisoformat(max(ends))).days <= days


def merge_sources(filing: dict, yahoo: dict, cik: str | None) -> tuple[dict, dict]:
    """Per metric {end: value} with the filing first, Yahoo only where the filing
    lacks the line item; plus {end: citation} for the filing-backed quarters (pure)."""
    ends = sorted(filing.get("revenue", {}))[-MAX_QUARTERS:]
    vals: dict[str, dict] = {}
    for m in ("revenue", "profit", "opIncome", "rnd", "capex"):
        d = {}
        for e in ends:
            if e in (filing.get(m) or {}):
                d[e] = filing[m][e]["val"]
            else:
                y_end = fq.near(e, (yahoo.get(m) or {}).keys())
                if y_end:
                    d[e] = yahoo[m][y_end]
        vals[m] = d
    cites = {}
    for e in ends:
        p = filing["revenue"][e]
        cites[e] = {"form": p.get("form"), "filed": p.get("filed"), "derived": p.get("derived"),
                    "url": p.get("url") or (EDGAR_DOC.format(cik=int(cik), accn=p["accn"]) if cik and p.get("accn") else None)}
    return vals, cites


def _fetch(ent: dict) -> dict | None:
    import yfinance as yf
    t = yf.Ticker(ent["ticker"])
    inc, cf, bs = t.quarterly_income_stmt, t.quarterly_cashflow, t.quarterly_balance_sheet
    try:
        cur = str(t.info.get("financialCurrency") or "USD")
    except Exception:
        cur = "USD"
    yahoo = {"revenue": _row(inc, REVENUE_ROWS), "profit": _row(inc, PROFIT_ROWS),
             "opIncome": _row(inc, OPINC_ROWS), "rnd": _row(inc, RND_ROWS), "capex": _row(cf, CAPEX_ROWS)}
    filing, fcur = {}, None
    if ent.get("cik"):
        cik = str(ent["cik"]).zfill(10)
        try:
            fcur, filing = fq.sec_quarters(get_json(SEC_FACTS.format(cik=cik), f"secfacts_{cik}",
                                                    throttle_s=0.2, max_age_h=24))
        except Exception:
            filing = {}
    authority = "U.S. SEC EDGAR (10-Q / 10-K XBRL)" if filing else None
    ks = (ent.get("ticker") or "").split(".")
    if not filing and len(ks) == 2 and ks[1] in ("KS", "KQ") and DART_API_KEY:
        try:
            from sources.opendart import _corp_code_map
            cc = _corp_code_map().get(ks[0])
            if cc:
                fcur, filing = fq.dart_quarters(cc, DART_API_KEY)
                authority = "Korea FSS OpenDART (quarterly / annual reports)"
        except Exception:
            filing = {}
    use_filing = len(filing.get("revenue", {})) >= 4 and _fresh(filing["revenue"].keys())
    cur_used = (fcur or cur) if use_filing else cur
    fx = fx_to_usd(cur_used)
    if fx is None:
        return None
    rate, fx_date = fx
    if use_filing:
        vals, cites = merge_sources(filing, yahoo if cur == cur_used else {}, ent.get("cik"))
    else:
        vals, cites = yahoo, {}
    if not vals.get("revenue"):
        return None
    series = build_series(vals["revenue"], vals["profit"], vals["opIncome"], vals["rnd"], vals["capex"], rate)
    for pt in series:
        c = cites.get(pt["end"])
        pt["source"] = (c["form"] if c["form"].startswith("DART") else f"SEC {c['form']}") + (" (derived from year-to-date)" if c.get("derived") else "") if c else "Yahoo Finance"
        if c:
            pt["filed"], pt["url"] = c.get("filed"), c.get("url")
    health = build_health(vals["revenue"], vals["profit"], _row(bs, ("Current Assets",)),
                          _row(bs, ("Current Liabilities",)), _row(bs, ("Total Debt",)),
                          _row(bs, ("Stockholders Equity", "Common Stock Equity")))
    src = {"source": (f"{authority.split(' (')[0]} filings (income) + Yahoo Finance (balance sheet)" if use_filing
                      else "Yahoo Finance quarterly statements"),
           "currency": cur_used, "fxToUsd": rate, "fxDate": fx_date, "retrieved": time.strftime("%Y-%m-%d")}
    check = None
    if filing.get("revenue") and fcur == cur:
        frate = fx_to_usd(fcur)
        rows = fq.compare(filing, yahoo, frate[0]) if frate else []
        if rows:
            diffs = [abs(r[m]["diffPct"]) for r in rows for m in ("revenue", "profit")
                     if m in r and r[m]["diffPct"] is not None]
            check = {"authority": authority, "quarters": rows,
                     "maxDiffPct": max(diffs) if diffs else None,
                     "status": "matches" if diffs and max(diffs) <= 2 else "differs",
                     "checked": time.strftime("%Y-%m-%d")}
    tw_code = str(ent["twse"]) if ent.get("twse") else (ks[0] if ks[-1] in ("TW", "TWO") else None)
    if check is None and tw_code:
        try:
            ytd = fq.twse_ytd(get_json(fq.TWSE_IS, "twse_is_listed", max_age_h=24), tw_code)
            row = fq.compare_ytd(ytd, yahoo, rate) if ytd and cur == "TWD" else None
        except Exception:
            row = None
        if row:
            diffs = [abs(row[m]["diffPct"]) for m in ("revenue", "profit") if m in row and row[m]["diffPct"] is not None]
            check = {"authority": "Taiwan Stock Exchange / MOPS filed statements (TWSE OpenAPI)", "quarters": [row],
                     "maxDiffPct": max(diffs) if diffs else None, "url": fq.TWSE_MOPS,
                     "status": "matches" if diffs and max(diffs) <= 2 else "differs",
                     "checked": time.strftime("%Y-%m-%d")}
    inv = inventory_days(_row(bs, ("Inventory",)), _row(inc, ("Cost Of Revenue", "Reconciled Cost Of Revenue")))
    return {"series": series, "health": {**health, **src} if health else None, "src": src, "check": check,
            "inventoryDays": inv}


def ttm_row(name: str, pts: list[dict]) -> dict | None:
    """Sum of the last four consecutive quarters ($B); None unless revenue is complete (pure)."""
    last = pts[-4:]
    if len(last) < 4 or any(p.get("revenue") is None for p in last):
        return None
    if (date.fromisoformat(last[-1]["end"]) - date.fromisoformat(last[0]["end"])).days > 300:
        return None                                   # a skipped quarter would understate TTM
    def tot(k):  # all four quarters must report the item, else it stays missing
        vals = [p.get(k) for p in last]
        return round(sum(vals), 2) if all(v is not None for v in vals) else None
    return {"company": name, "revenue": tot("revenue"), "profit": tot("profit"), "rnd": tot("rnd"),
            "capex": tot("capex"), "asOf": last[-1]["end"],
            "source": "SEC/DART filings" if str(last[-1].get("source", "")).startswith(("SEC", "DART"))
            else "Yahoo Finance"}


def run(industry: str = "semiconductor") -> dict:
    prev_s = read_dataset(industry, "financialsTTM") or {}
    prev_h = read_dataset(industry, "financialHealth") or {}
    prev_c = read_dataset(industry, "financialCheck") or {}
    series, health, checks, inv = {}, {}, {}, {}
    for e in entities.load(industry):
        if not e.get("ticker"):
            continue
        try:
            got = _fetch(e)
        except Exception:
            got = None
        time.sleep(0.3)
        if not got:  # keep the last real data rather than dropping the company
            if prev_s.get(e["id"]) and isinstance(prev_s[e["id"]], list) and prev_s[e["id"]][0].get("end"):
                series[e["id"]] = prev_s[e["id"]]
            if prev_h.get(e["id"]):
                health[e["id"]] = prev_h[e["id"]]
            if prev_c.get(e["id"]):
                checks[e["id"]] = prev_c[e["id"]]
            continue
        series[e["id"]] = [{**p, "currency": got["src"]["currency"]} for p in got["series"]]
        if got["health"]:
            health[e["id"]] = got["health"]
        if got["check"]:
            checks[e["id"]] = got["check"]
        if got.get("inventoryDays"):
            inv[e["id"]] = got["inventoryDays"]
    # TTM snapshot (Financials page) from the same filing-first quarters at live FX;
    # companies without four quarters keep their previous row.
    snap = {f.get("company"): f for f in (read_dataset(industry, "financials") or [])}
    for e in entities.load(industry):
        row = ttm_row(e["name"], series.get(e["id"]) or [])
        if row:
            snap[e["name"]] = row
    days = industry_inventory(inv)
    out_inv = {"inventoryDays": {"quarters": days, "byCompany": inv,
                                 "source": "Yahoo Finance quarterly balance sheet and income statement",
                                 "method": "median of inventory / quarterly cost of sales x 91"}} if days else {}
    return {**out_inv, "financialsTTM": series, "financialHealth": health, "financialCheck": checks,
            "financials": [snap[e["name"]] for e in entities.load(industry) if e["name"] in snap]}
