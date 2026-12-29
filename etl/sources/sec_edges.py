"""Check curated supplier links against company annual reports (#110).

The company-level supply links (supplierEdges) are hand-entered. For each
link we search, with SEC EDGAR full-text search (keyless), the latest
10-K / 20-F of whichever party files with the SEC for the other party's
name. A hit means the filing names the counterparty, with a link; it does
not prove the direction or size of the relationship. No hit, or no SEC filer
in the pair (most Asian suppliers), leaves the link marked curated."""
import logging
import time
from datetime import date, timedelta


from real_loader import read_dataset
from sources import base
from sources.base import UA

log = logging.getLogger(__name__)

EFTS = "https://efts.sec.gov/LATEST/search-index"
DOC = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
FORMS = "10-K,20-F"
CIK = {  # SEC filers that appear in supplier links (checked against EDGAR name search)
    "Alphabet": "0001652044", "Amazon": "0001018724", "AMD": "0000002488", "Applied Materials": "0000006951",
    "ASML": "0000937966", "Broadcom": "0001730168", "Intel": "0000050863", "Meta": "0001326801",
    "Micron": "0000723125", "Microsoft": "0000789019", "NVIDIA": "0001045810", "Tesla": "0001318605",
    "TSMC": "0001046179", "Apple": "0000320193", "Dell": "0001571996", "Marvell": "0001835632",
    "CoreWeave": "0001769628", "Vertiv": "0001674101", "GM": "0001467858", "Lam Research": "0000707549",
    "KLA": "0000319201", "Qualcomm": "0000804328",
}
ALIAS = {  # how filings write the counterparty's name
    "SK hynix": ['"SK hynix"', '"SK Hynix"'], "Samsung": ['"Samsung"'], "Samsung SDI": ['"Samsung SDI"'],
    "TSMC": ['"TSMC"', '"Taiwan Semiconductor Manufacturing"'], "Shin-Etsu Chemical": ['"Shin-Etsu"'],
    "Tokyo Electron": ['"Tokyo Electron"'], "Zeiss": ['"Zeiss"'], "Cymer": ['"Cymer"'],
    "LG Energy": ['"LG Energy Solution"', '"LGES"'], "CATL": ['"CATL"', '"Contemporary Amperex"'],
    "Panasonic": ['"Panasonic"'], "Ganfeng Lithium": ['"Ganfeng"'], "Huayou Cobalt": ['"Huayou"'],
    "Glencore": ['"Glencore"'], "POSCO Future M": ['"POSCO"'], "Sumitomo": ['"Sumitomo"'], "Umicore": ['"Umicore"'],
    "BYD": ['"BYD"'], "Applied Materials": ['"Applied Materials"'], "ASML": ['"ASML"'], "NVIDIA": ['"NVIDIA"'],
    "Intel": ['"Intel"'], "Micron": ['"Micron"'], "Apple": ['"Apple"'], "Tesla": ['"Tesla"'], "GM": ['"General Motors"'],
    "Amazon": ['"Amazon"', '"AWS"'], "Microsoft": ['"Microsoft"'], "Meta": ['"Meta Platforms"'],
    "Alphabet": ['"Google"', '"Alphabet"'], "CoreWeave": ['"CoreWeave"'], "Broadcom": ['"Broadcom"'],
    "Marvell": ['"Marvell"'], "Dell": ['"Dell"'], "Vertiv": ['"Vertiv"'],
}


def _q(name: str) -> str:
    return " OR ".join(ALIAS.get(name, [f'"{name}"']))


def search(filer: str, other: str, since: str, http=base) -> dict | None:
    """Latest 10-K/20-F of `filer` that names `other`, or None."""
    time.sleep(0.15)
    r = http.get(EFTS, params={"q": _q(other), "forms": FORMS, "dateRange": "custom", "startdt": since,
                               "enddt": date.today().isoformat(), "ciks": CIK[filer]}, headers=UA, timeout=40)
    r.raise_for_status()
    hits = (r.json().get("hits") or {}).get("hits") or []
    if not hits:
        return None
    h = max(hits, key=lambda x: x["_source"].get("file_date", ""))
    acc, _, doc = h["_id"].partition(":")
    src = h["_source"]
    return {"filer": filer, "names": other, "form": (src.get("form") or src.get("root_forms", [""])[0]),
            "date": src.get("file_date"), "url": DOC.format(cik=int(CIK[filer]), acc=acc.replace("-", ""), doc=doc)}


def verify(edge: dict, lookup) -> dict:
    """Evidence for one link (pure apart from `lookup`)."""
    s, b = edge.get("supplier", ""), edge.get("buyer", "")
    pairs = [(b, s), (s, b)]
    filers = [(f, o) for f, o in pairs if f in CIK]
    if not filers:
        return {"status": "no SEC filer", "evidence": []}
    found = [lookup(f, o) for f, o in filers]
    ev = [e for e in found if isinstance(e, dict)]
    if ev:
        return {"status": "named in filing", "evidence": ev}
    return {"status": "check failed" if "error" in found else "not named in filings", "evidence": []}


def run(industry: str = "semiconductor") -> dict:
    edges = read_dataset(industry, "supplierEdges") or []
    if not edges:
        return {}
    since = (date.today() - timedelta(days=760)).isoformat()   # two annual reports
    memo: dict = {}

    def lookup(f, o):
        if (f, o) not in memo:
            try:
                memo[(f, o)] = search(f, o, since)
            except Exception as e:  # noqa: BLE001 - one search failing must not drop the rest
                log.warning("EDGAR FTS %s/%s: %s", f, o, e)
                memo[(f, o)] = "error"
        return memo[(f, o)]

    for e in edges:
        e["verification"] = verify(e, lookup)
    return {"supplierEdges": edges}
