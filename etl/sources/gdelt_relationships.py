"""GDELT Cloud entity relationships -> filingRelationships (#74).

Suppliers and customers of each tracked company as SEC filings state them
(GDELT Cloud extracts them from filing text; every row keeps its filer,
document and EDGAR link). Written to its own dataset so the curated
`supplierEdges`, and the risk/score stages that read them, stay unchanged.

Direction, relative to the tracked company E and a counterpart X:
  supplier, out  E's filing names X as a supplier      -> X is upstream
  customer, in   X's filing names E as its customer    -> X is upstream
  customer, out  E's filing names X as a customer      -> X is downstream
  supplier, in   X's filing names E as its supplier    -> X is downstream
Partners, 8-K counterparties and material events are left out.

Budget: one call per company (suppliers + customers only, first 50 rows, ~2 QU) through the shared
GDELT Cloud ledger (#72), cached 30 days per company (filings change
quarterly), at most MAX_NEW_PER_RUN uncached companies per run, so the
universe fills in gradually instead of spending the budget at once."""
import logging
import os
import re
from urllib.parse import quote

import entities
from real_loader import read_dataset
from sources import gdelt_cloud

log = logging.getLogger(__name__)

URL = "https://gdeltcloud.com/api/v2/entities/{}/relationships"
CACHE_DAYS = 30
MAX_NEW_PER_RUN = 2   # override with GDELT_REL_MAX_NEW for a one-off backfill
LIMIT = 50            # suppliers + customers only; 2 QU expected
MIN_CONFIDENCE = 0.8
DIRECTION = {("supplier", "out"): "upstream", ("customer", "in"): "upstream",
             ("customer", "out"): "downstream", ("supplier", "in"): "downstream"}
# Filing names that differ from the tracked company's display name.
ALIASES = {
    "taiwan semiconductor manufacturing": "TSMC",
    "samsung electronics": "Samsung",
    "advanced micro devices": "AMD",
    "applied materials": "Applied Materials",
    "texas instruments": "Texas Instruments",
    "nxp semiconductors": "NXP",
    "arm holdings": "Arm Holdings",
    "contemporary amperex": "CATL",
}
_SUFFIX = re.compile(r"[\s,]+(inc\.?|corp\.?|corporation|co\.?,? ltd\.?|co\.?|ltd\.?|limited|plc|n\.v\.|"
                     r"s\.a\.|l\.?p\.?|ag|se|holdings?|group|/[a-z]{2}/)$", re.I)


def _cache_name(company_id: str, alias: str | None = None) -> str:
    return f"gdelt_rel_{company_id}" + (f"_{re.sub(r'[^a-z0-9]+', '_', alias.lower()).strip('_')}" if alias else "")


def _queries(company: dict) -> list[tuple[str, str]]:
    """(name to query, cache name) for the company and each seed alias: filings may
    name an operating company instead of the parent (#78: Alphabet -> Google LLC)."""
    return [(company["name"], _cache_name(company["id"]))] + \
        [(a, _cache_name(company["id"], a)) for a in company.get("aliases") or []]


def _words(name: str, text: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(name.lower()) + r"(?![a-z0-9])", text) is not None


def display_name(raw: str, ents: list[dict]) -> str:
    """Filing name -> the tracked company's name when it is one, else a tidied name
    ("HP INC" -> "HP", "Super Micro Computer, Inc." -> "Super Micro Computer")."""
    low = raw.lower()
    for alias, name in ALIASES.items():
        if alias in low:
            return name
    # Longest whole-word match of a tracked name or seed alias wins
    # ("SAMSUNG SDI CO" -> Samsung SDI, not Samsung; "Google LLC" -> Alphabet).
    hits = [(len(n), e["name"]) for e in ents for n in [e["name"], *(e.get("aliases") or [])] if _words(n, low)]
    if hits:
        return max(hits)[1]
    name = raw.strip()
    for _ in range(3):
        name = _SUFFIX.sub("", name).strip(" ,.")
    if name.isupper() and len(name) > 4:
        name = " ".join(w if len(w) <= 3 else w.capitalize() for w in name.split())
    return name or raw.strip()


def normalize(rows: list[dict], company: dict, ents: list[dict]) -> list[dict]:
    """Relationship rows of one company -> deduplicated filingRelationships items."""
    out: dict[tuple[str, str], dict] = {}
    for r in rows:
        side = DIRECTION.get(((r.get("relationship") or "").lower(), (r.get("direction") or "").lower()))
        if not side or not r.get("name") or float(r.get("confidence") or 0) < MIN_CONFIDENCE:
            continue
        name = display_name(r["name"], ents)
        if name.lower() == company["name"].lower():
            continue
        src = r.get("source") or {}
        item = {
            "company": company["name"],
            "counterpart": name,
            "side": side,
            "statedBy": "company" if r["direction"] == "out" else "counterpart",
            "document": src.get("document") or "SEC filing",
            "url": src.get("url"),
            "lastSeen": r.get("last_seen_date"),
            "confidence": round(float(r.get("confidence") or 0), 2),
            "source": "SEC EDGAR via GDELT Cloud",
        }
        key = (side, name.lower())
        prev = out.get(key)
        if not prev or (item["lastSeen"] or "") > (prev["lastSeen"] or ""):
            out[key] = item
    return sorted(out.values(), key=lambda i: (i["side"], -(i["confidence"]), i["counterpart"]))


def fetch(company: dict, http_get=None) -> list[dict]:
    """Rows for the company's name and each alias, concatenated (normalize dedupes)."""
    kw = {"http_get": http_get} if http_get else {}
    rows: list[dict] = []
    for query, cache in _queries(company):
        body = gdelt_cloud.paid_get(URL.format(quote(query, safe="")),
                                    {"limit": LIMIT, "relationship": "customer,supplier"},
                                    cache, CACHE_DAYS * 24, -(-LIMIT // 25), **kw)
        data = body.get("data") or {}
        rel = data.get("relationships") if isinstance(data, dict) else None
        rows += (rel or {}).get("items") or []
    return rows


def _is_cached(company: dict) -> bool:
    import time
    for _, cache in _queries(company):
        p = gdelt_cloud.CACHE_DIR / f"{cache}.json"
        if not (p.exists() and time.time() - p.stat().st_mtime < CACHE_DAYS * 86400):
            return False
    return True


def all_tracked() -> list[dict]:
    """Tracked companies of every industry, for name mapping: a semiconductor
    company's customer may be tracked under AI (e.g. Microsoft)."""
    seen, out = set(), []
    for ind in ("semiconductor", "ai", "battery"):
        try:
            for e in entities.load(ind):
                if e["name"] not in seen:
                    seen.add(e["name"])
                    out.append(e)
        except FileNotFoundError:
            continue
    return out


def run(industry: str = "semiconductor", fetch_fn=fetch, previous=None, names=None) -> dict:
    """Refresh cached companies for free and at most MAX_NEW_PER_RUN new ones;
    companies not refreshed keep their previous rows."""
    ents = entities.load(industry)
    known = names if names is not None else ents + [e for e in all_tracked() if e["name"] not in {x["name"] for x in ents}]
    prev = previous if previous is not None else (read_dataset(industry, "filingRelationships") or [])
    by_company: dict[str, list[dict]] = {}
    for it in prev:
        by_company.setdefault(it["company"], []).append(it)
    try:
        max_new = int(os.environ.get("GDELT_REL_MAX_NEW", MAX_NEW_PER_RUN))
    except ValueError:
        max_new = MAX_NEW_PER_RUN
    new_calls = 0
    for e in ents:
        cached = _is_cached(e)
        if not cached and new_calls >= max_new:
            continue
        try:
            rows = fetch_fn(e)
        except gdelt_cloud.Unavailable as err:
            log.warning("relationships %s: %s", e["name"], err)
            if "budget" in str(err) or "stopped" in str(err) or "not set" in str(err):
                break
            continue
        if not cached:
            new_calls += 1
        by_company[e["name"]] = normalize(rows, e, known)
    items = [it for name in sorted(by_company) for it in by_company[name]]
    log.info("relationships %s: %d rows for %d companies (%d new calls)",
             industry, len(items), sum(1 for v in by_company.values() if v), new_calls)
    return {"filingRelationships": items}
