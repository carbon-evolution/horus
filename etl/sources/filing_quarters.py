"""Quarterly figures from government filings (#84).

SEC EDGAR XBRL company facts (10-Q / 10-K, US GAAP or IFRS): a quarter is a
reported ~3-month value, or the difference of two cumulative values that share
a start date (e.g. Q4 = full year − nine months, cash-flow items are reported
year-to-date). Each value keeps the form, filing date and accession number so
the page can cite the filing.

`compare` lines these up against the Yahoo Finance quarters and reports the
difference per quarter, so disagreements between a data vendor and the filing
are visible instead of hidden."""
from datetime import date

TAGS = {
    "revenue": [("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"), ("us-gaap", "Revenues"),
                ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"), ("us-gaap", "SalesRevenueNet"),
                ("ifrs-full", "Revenue")],
    "profit": [("us-gaap", "NetIncomeLoss"), ("ifrs-full", "ProfitLossAttributableToOwnersOfParent"),
               ("ifrs-full", "ProfitLoss")],
    "opIncome": [("us-gaap", "OperatingIncomeLoss"), ("ifrs-full", "ProfitLossFromOperatingActivities")],
    "rnd": [("us-gaap", "ResearchAndDevelopmentExpense"),
            ("us-gaap", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"),
            ("ifrs-full", "ResearchAndDevelopmentExpense")],
    "capex": [("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment"),
              ("us-gaap", "PaymentsToAcquireProductiveAssets"),
              ("ifrs-full", "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities")],
}
QUARTER_DAYS = (80, 100)


def _days(start: str, end: str) -> int:
    return (date.fromisoformat(end) - date.fromisoformat(start)).days


def _tag_quarters(node: dict) -> tuple[str | None, dict[str, dict]]:
    """{quarter end: {val, form, filed, accn, derived}} for one tag's main currency."""
    units = node.get("units") or {}
    if not units:
        return None, {}
    cur = max(units, key=lambda u: len(units[u]))
    latest: dict[tuple[str, str], dict] = {}          # (start, end) -> latest-filed point
    for p in units[cur]:
        if not p.get("start") or not p.get("end"):
            continue
        k = (p["start"], p["end"])
        if k not in latest or (p.get("filed") or "") > (latest[k].get("filed") or ""):
            latest[k] = p
    out: dict[str, dict] = {}
    for (s, e), p in latest.items():                  # reported 3-month values
        if QUARTER_DAYS[0] <= _days(s, e) <= QUARTER_DAYS[1]:
            out[e] = {"val": p["val"], "form": p.get("form"), "filed": p.get("filed"),
                      "accn": p.get("accn"), "derived": False}
    by_start: dict[str, list[dict]] = {}
    for (s, e), p in latest.items():
        by_start.setdefault(s, []).append({**p, "start": s, "end": e})
    for pts in by_start.values():                     # cumulative differences
        pts.sort(key=lambda p: p["end"])
        for a, b in zip(pts, pts[1:]):
            if b["end"] in out:
                continue
            if QUARTER_DAYS[0] <= _days(a["end"], b["end"]) <= QUARTER_DAYS[1]:
                out[b["end"]] = {"val": b["val"] - a["val"], "form": b.get("form"),
                                 "filed": b.get("filed"), "accn": b.get("accn"), "derived": True}
    return cur, out


def sec_quarters(facts_json: dict) -> tuple[str | None, dict[str, dict[str, dict]]]:
    """(currency, {metric: {end: point}}): earlier tags win per quarter end."""
    facts = facts_json.get("facts") or {}
    cur_out, out = None, {}
    for metric, tags in TAGS.items():
        merged: dict[str, dict] = {}
        for ns, tag in tags:
            node = (facts.get(ns) or {}).get(tag)
            if not node:
                continue
            cur, q = _tag_quarters(node)
            if metric == "revenue" and q and cur_out is None:
                cur_out = cur
            if cur_out and cur and cur != cur_out:
                continue                              # never mix currencies
            for e, p in q.items():
                merged.setdefault(e, p)
        if merged:
            out[metric] = merged
    return cur_out, out


def near(end: str, ends, max_days: int = 10) -> str | None:
    """The date in `ends` closest to `end` within `max_days` (fiscal calendars differ by days)."""
    best = min(ends, key=lambda x: abs(_days(x, end)), default=None)
    return best if best is not None and abs(_days(best, end)) <= max_days else None


def compare(filing: dict[str, dict[str, dict]], yahoo: dict[str, dict[str, float]],
            fx: float, limit: int = 4) -> list[dict]:
    """Per recent quarter: filing vs Yahoo revenue and profit ($B) and % difference."""
    rows = []
    for end in sorted(filing.get("revenue", {}))[-limit * 2:]:
        row = {"end": end}
        for m, ym in (("revenue", "revenue"), ("profit", "profit")):
            f = (filing.get(m) or {}).get(end)
            y_end = near(end, (yahoo.get(ym) or {}).keys())
            if not f or not y_end:
                continue
            fv, yv = f["val"] * fx / 1e9, yahoo[ym][y_end] * fx / 1e9
            row[m] = {"filing": round(fv, 3), "yahoo": round(yv, 3),
                      "diffPct": round((yv - fv) / abs(fv) * 100, 2) if fv else None}
        if len(row) > 1:
            rows.append(row)
    return rows[-limit:]


# --- Korea: OpenDART single-company key accounts (FSS electronic disclosure) ---
DART_FIN = "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json"   # full statements (CFS)
DART_VIEW = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
# report code -> (quarter end MM-DD, label); half-year/Q1/Q3 "thstrm_amount" is the 3-month figure
DART_REPORTS = {"11013": ("03-31", "Q1 report"), "11012": ("06-30", "half-year report"),
                "11014": ("09-30", "Q3 report"), "11011": ("12-31", "annual report")}
# IFRS account ids first (comparable with SEC NetIncomeLoss = attributable to the
# parent's owners), Korean account names as fallback.
DART_ACCOUNTS = {"revenue": ("ifrs-full_Revenue", "매출액", "수익(매출액)", "영업수익"),
                 "opIncome": ("dart_OperatingIncomeLoss", "ifrs-full_ProfitLossFromOperatingActivities",
                              "영업이익", "영업이익(손실)"),
                 "profit": ("ifrs-full_ProfitLossAttributableToOwnersOfParent", "ifrs-full_ProfitLoss",
                            "당기순이익(손실)", "당기순이익")}


def _pick(rows: list[dict], names) -> dict | None:
    """First row matching an account id/name in priority order; income statement before
    comprehensive income; consolidated rows only when any exist."""
    cfs = [r for r in rows if r.get("fs_div", "CFS") == "CFS"] or rows
    cfs = sorted(cfs, key=lambda r: 0 if r.get("sj_div") == "IS" else 1)
    for n in names:
        for r in cfs:
            if r.get("account_id") == n or r.get("account_nm") == n:
                return r
    return None


def _amt(s) -> float | None:
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


def dart_rows_to_quarters(reports: dict[tuple[int, str], list[dict]]) -> dict[str, dict[str, dict]]:
    """{(year, report code): DART rows} -> {metric: {end: point}} (pure).
    Consolidated (CFS) rows; Q4 = annual − nine-month cumulative of the Q3 report."""
    out: dict[str, dict[str, dict]] = {}
    for (year, code), rows in sorted(reports.items()):
        mmdd, label = DART_REPORTS[code]
        end = f"{year}-{mmdd}"
        for metric, names in DART_ACCOUNTS.items():
            row = _pick(rows, names)
            if not row:
                continue
            val, derived = _amt(row.get("thstrm_amount")), False
            if code == "11011":                       # annual: subtract 9M cumulative
                q3 = _pick(reports.get((year, "11014"), []), names)
                nine = _amt(q3.get("thstrm_add_amount")) if q3 else None
                if val is None or nine is None:
                    continue
                val, derived = val - nine, True
            if val is None:
                continue
            rc = row.get("rcept_no") or ""
            out.setdefault(metric, {})[end] = {
                "val": val, "form": f"DART {label}", "filed": f"{rc[:4]}-{rc[4:6]}-{rc[6:8]}" if len(rc) >= 8 else None,
                "accn": rc, "derived": derived, "url": DART_VIEW.format(rcept_no=rc) if rc else None}
    return out


def dart_quarters(corp_code: str, key: str, today: date | None = None) -> tuple[str, dict]:
    """Last two years of DART quarterly key accounts for one company (KRW)."""
    from sources.base import get_json
    today = today or date.today()
    reports = {}
    for year in (today.year - 1, today.year):
        for code in DART_REPORTS:
            try:
                j = get_json(DART_FIN, f"dart_finall_{corp_code}_{year}_{code}",
                             params={"crtfc_key": key, "corp_code": corp_code, "bsns_year": str(year),
                                     "reprt_code": code, "fs_div": "CFS"},
                             max_age_h=24 if year == today.year else 24 * 7, throttle_s=0.2)
            except Exception:
                continue
            if j.get("status") == "000" and j.get("list"):
                reports[(year, code)] = j["list"]
    return "KRW", dart_rows_to_quarters(reports)


# --- Taiwan: TWSE OpenAPI (filed income statements of listed companies, MOPS) ---
TWSE_IS = "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ci"
TWSE_MOPS = "https://mops.twse.com.tw/mops/#/web/t164sb04"
_Q_END = {"1": "03-31", "2": "06-30", "3": "09-30", "4": "12-31"}


def twse_ytd(rows: list[dict], code: str) -> dict | None:
    """Latest filed year-to-date figures for one company, in TWD (pure).
    Year is ROC (115 = 2026); amounts are thousands of TWD."""
    r = next((x for x in rows if x.get("公司代號") == code), None)
    if not r:
        return None
    try:
        year, q = int(r["年度"]) + 1911, str(r["季別"]).strip()
    except (KeyError, ValueError):
        return None
    k = lambda name: _amt(r.get(name)) * 1000 if _amt(r.get(name)) is not None else None  # noqa: E731
    return {"year": year, "quarter": int(q), "end": f"{year}-{_Q_END.get(q, '12-31')}",
            "revenue": k("營業收入"), "opIncome": k("營業利益（損失）"),
            "profit": k("淨利（淨損）歸屬於母公司業主")}


def compare_ytd(ytd: dict, yahoo: dict[str, dict[str, float]], fx: float) -> dict | None:
    """Filed year-to-date vs the sum of Yahoo's quarters of that year (pure)."""
    row = {"end": ytd["end"], "period": f"{ytd['year']} Q1–Q{ytd['quarter']} (year to date)"}
    for m in ("revenue", "profit"):
        ends = [e for e in (yahoo.get(m) or {}) if e[:4] == str(ytd["year"]) and e <= ytd["end"]]
        if ytd.get(m) is None or len(ends) != ytd["quarter"]:
            continue                                  # a missing Yahoo quarter would skew the sum
        yv = sum(yahoo[m][e] for e in ends) * fx / 1e9
        fv = ytd[m] * fx / 1e9
        row[m] = {"filing": round(fv, 3), "yahoo": round(yv, 3),
                  "diffPct": round((yv - fv) / abs(fv) * 100, 2) if fv else None}
    return row if len(row) > 2 else None
