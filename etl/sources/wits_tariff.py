"""Import tariffs on trade routes from World Bank WITS (TRAINS), keyless (#100).

For each route (Comtrade freight lanes in `shipments`, projected material
routes in `materialLanes`) the destination country's applied MFN tariff on the
commodity's HS 6-digit code is looked up for the latest year WITS has (up to
four years back) and shown as e.g. "3.7% MFN (USA 2023)". MFN is the
most-favoured-nation rate: it excludes preferential rates and extra duties
such as US Section 301 tariffs, and the label says so. EU members use the EU
schedule. Unknown codes or countries keep "—".

Runs after derive, which rebuilds materialLanes."""
import logging
import re
from datetime import date

from config import CACHE_DIR
from real_loader import read_dataset
from sources.base import record

log = logging.getLogger(__name__)

FEED = "wits.worldbank.org"  # name in feed_sync
API = "https://wits.worldbank.org/API/V1/SDMX/V21/datasource/TRN/reporter/{r}/partner/000/product/{h}/year/{y}/datatype/reported"
SOURCE = "World Bank WITS (UNCTAD TRAINS), applied MFN tariff"
# Commodity label (shipments / materials) -> HS 2017+ 6-digit code.
HS6 = {
    "Polysilicon": "280461", "Silicon": "280461", "Gallium": "811292", "Germanium": "811292",
    "Rare Earths": "280530", "Palladium": "711021", "Tungsten": "810194", "Neon Gas": "280429",
    "Neon/Rare Gases": "280429", "Photoresist": "370790", "Lithium": "283691", "Lithium Carbonate": "283691",
    "Cobalt": "810520", "Nickel": "750210", "Graphite": "250410", "Manganese": "260200",
    "HBM Memory": "854232", "HBM/Memory": "854232", "GPUs": "854231", "Processors/GPUs": "854231",
    "AI Servers": "847150", "Storage Units": "847170", "Integrated Circuits": "854231",
    "Semiconductor Machinery": "848620",
}
EU = {"Germany", "Netherlands", "France", "Belgium", "Hungary", "Poland", "Finland", "Sweden", "Ireland",
      "Italy", "Spain", "Austria", "Czechia", "Europe"}
# Country -> WITS reporter code (UN M49); the EU reports as one customs union (918).
M49 = {
    "USA": "840", "China": "156", "Japan": "392", "South Korea": "410", "Taiwan": "158", "India": "699",
    "Malaysia": "458", "Vietnam": "704", "Singapore": "702", "Hong Kong": "344", "Mexico": "484",
    "Canada": "124", "Thailand": "764", "Indonesia": "360", "Philippines": "608", "UK": "826",
    "Australia": "036", "Chile": "152", "Brazil": "076", "Israel": "376", "Switzerland": "756",
    "Norway": "578", "Turkey": "792", "UAE": "784", "Saudi Arabia": "682",
}


def reporter(country: str) -> str | None:
    return "918" if country in EU else M49.get(country)


def parse(xml: str) -> float | None:
    m = re.search(r'<Obs [^>]*OBS_VALUE="([0-9.]+)"', xml or "")
    return round(float(m.group(1)), 2) if m else None


def fetch(rep: str, hs: str, http=None) -> tuple[float, int] | None:
    """Latest reported MFN simple-average rate and its year, cached 30 days."""
    import requests
    import time
    CACHE_DIR.mkdir(exist_ok=True)
    for y in range(date.today().year - 1, date.today().year - 5, -1):
        path = CACHE_DIR / f"wits_trn_{rep}_{hs}_{y}.xml"
        if path.exists() and time.time() - path.stat().st_mtime < 30 * 86400:
            body = path.read_text()
            record(FEED, True, path.stat().st_mtime)
        else:
            try:
                r = (http or requests.get)(API.format(r=rep, h=hs, y=y), headers={"User-Agent": "scr-radar-etl/1.0"}, timeout=40)
                if r.status_code not in (200, 404):  # 404 = no rate that year; anything else is no answer
                    raise RuntimeError(f"HTTP {r.status_code}")
                body = r.text if r.status_code == 200 else ""
                record(FEED, True)
            except Exception as e:  # noqa: BLE001 - leave this year, try the next
                log.warning("WITS %s %s %s: %s", rep, hs, y, e)
                record(FEED, False)
                continue
            path.write_text(body)
        v = parse(body)
        if v is not None:
            return v, y
    return None


def label(country: str, commodity: str, lookup=fetch) -> str:
    rep, hs = reporter(country), HS6.get(commodity)
    if not rep or not hs:
        return "—"
    got = lookup(rep, hs)
    if not got:
        return "—"
    who = "EU" if rep == "918" else country
    return f"{got[0]:g}% MFN ({who} {got[1]})"


def run(industry: str = "semiconductor") -> dict:
    out = {}
    memo: dict = {}

    def cached(country, commodity):
        k = (country, commodity)
        if k not in memo:
            memo[k] = label(country, commodity)
        return memo[k]

    for ds in ("shipments", "materialLanes"):
        rows = read_dataset(industry, ds) or []
        if rows:
            out[ds] = [{**r, "tariff": cached(r.get("destination", ""), r.get("commodity", "")),
                        "tariffSource": SOURCE} for r in rows]
    return out
