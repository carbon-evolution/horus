"""US goods trade by partner country from the US Census Bureau, keyless (#102).

census.gov/foreign-trade/balance/c<code>.html publishes, per partner country,
monthly US goods exports, imports and balance in $ millions (nominal, not
seasonally adjusted). We keep the last 24 months and the latest full year for
the countries that matter to each industry: those with tracked facilities and
the top producers of tracked materials. Country codes are Census Schedule C
codes, each checked against the page heading. Goods only, no services."""
import html
import logging
import re
import time

from config import CACHE_DIR
from real_loader import read_dataset
from sources.base import record

log = logging.getLogger(__name__)

FEED = "www.census.gov"  # name in feed_sync
URL = "https://www.census.gov/foreign-trade/balance/c{code}.html"
SOURCE = "US Census Bureau, U.S. trade in goods by country"
CODE = {  # verified: page heading "Trade in Goods with <country>"
    "China": "5700", "Taiwan": "5830", "South Korea": "5800", "Japan": "5880", "Netherlands": "4210",
    "Germany": "4280", "Malaysia": "5570", "Vietnam": "5520", "India": "5330", "Chile": "3370",
    "Australia": "6021", "Indonesia": "5600", "Mexico": "2010", "Canada": "1220", "Israel": "5081",
    "Singapore": "5590", "Philippines": "5650", "Thailand": "5490", "Hong Kong": "5820", "France": "4279",
    "UK": "4120", "Hungary": "4370",
}
MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                       "September", "October", "November", "December"], 1)}


def _num(s: str) -> float | None:
    s = s.replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def parse(page: str) -> dict:
    """Monthly rows and full-year totals from a country page (pure)."""
    months, years = [], {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page or "", re.S):
        cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", row, re.S)]
        if len(cells) != 4:
            continue
        label, ex, im, bal = cells[0].split(), _num(cells[1]), _num(cells[2]), _num(cells[3])
        if len(label) != 2 or None in (ex, im, bal) or not label[1].isdigit():
            continue
        if label[0] == "TOTAL":
            years[int(label[1])] = {"exports": ex, "imports": im, "balance": bal}
        elif label[0] in MONTHS:
            months.append({"month": f"{label[1]}-{MONTHS[label[0]]:02d}", "exports": ex, "imports": im, "balance": bal})
    months.sort(key=lambda m: m["month"])
    return {"months": months, "years": years}


def _page(code: str) -> str:
    import requests
    path = CACHE_DIR / f"census_balance_{code}.html"
    if path.exists() and time.time() - path.stat().st_mtime < 7 * 86400:
        record(FEED, True, path.stat().st_mtime)
        return path.read_text()
    time.sleep(0.3)
    r = requests.get(URL.format(code=code), headers={"User-Agent": "scr-radar-etl/1.0 research dashboard"}, timeout=40)
    r.raise_for_status()
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(r.text)
    record(FEED, True)
    return r.text


def countries_for(industry: str) -> list[str]:
    want = {f.get("country") for f in read_dataset(industry, "facilities") or []}
    for m in read_dataset(industry, "materials") or []:
        want |= {p.get("country") for p in m.get("topProducers") or []}
    return sorted(c for c in want if c in CODE and c != "USA")


def summarize(country: str, parsed: dict) -> dict | None:
    months = parsed["months"][-24:]
    if not months:
        return None
    full = [y for y, v in parsed["years"].items() if sum(1 for m in parsed["months"] if m["month"].startswith(f"{y}-")) == 12]
    year = max(full) if full else None
    return {"country": country, "code": CODE[country], "latestMonth": months[-1]["month"], "months": months,
            "lastFullYear": year, "yearTotals": parsed["years"].get(year) if year else None,
            "unit": "$ millions, nominal, not seasonally adjusted", "url": URL.format(code=CODE[country]),
            "source": SOURCE}


def run(industry: str = "semiconductor") -> dict:
    rows = []
    for c in countries_for(industry):
        try:
            s = summarize(c, parse(_page(CODE[c])))
        except Exception as e:  # noqa: BLE001 - one country failing must not drop the rest
            log.warning("Census %s: %s", c, e)
            record(FEED, False)
            s = None
        if s:
            rows.append(s)
    rows.sort(key=lambda r: -abs((r["yearTotals"] or {}).get("balance") or 0))
    return {"usTrade": rows} if rows else {}
