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
Partners, 8-K counterparties and material events are fetched only for
companies with `partners: true` in their seed (#80) and kept as side
"partner": a partnership states no supply direction, so none is invented.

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
                     r"s\.a\.|l\.?p\.?|ag|se|holdings?|group|/[a-z]{2}/?)$", re.I)
# Short words kept upper-case when tidying an all-caps filing name.
ACRONYMS = {"HP", "USA", "US", "IBM", "ADT", "AMD", "NXP", "AI", "LG", "SK", "TE", "UK", "EV", "AT&T", "GE", "SAP", "PBC"}


def _cache_name(company_id: str, alias: str | None = None) -> str:
    return f"gdelt_rel_{company_id}" + (f"_{re.sub(r'[^a-z0-9]+', '_', alias.lower()).strip('_')}" if alias else "")


SUPPLY_KINDS = "customer,supplier"
PARTNER_KINDS = "partner,counterparty,material_event"
EVENT_LABEL = {"material_agreement": "material agreement", "acquisition": "acquisition",
               "merger": "merger", "investment": "investment"}


def _queries(company: dict) -> list[tuple[str, str, str]]:
    """(name to query, relationship kinds, cache name) for the company and each seed
    alias (filings may name an operating company instead of the parent, #78), plus
    partners/8-K counterparties for `partners: true` companies (#80)."""
    q = [(company["name"], SUPPLY_KINDS, _cache_name(company["id"]))] + \
        [(a, SUPPLY_KINDS, _cache_name(company["id"], a)) for a in company.get("aliases") or []]
    if company.get("partners"):
        q.append((company["name"], PARTNER_KINDS, _cache_name(company["id"], "partners")))
    return q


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
    name = re.sub(r"\s*/[A-Za-z]{2}/?$", "", raw.strip())   # state suffix: "Inc./DE", "INC /DE/"
    for _ in range(3):
        name = _SUFFIX.sub("", name).strip(" ,.")
    if name.isupper() and len(name) > 3:
        name = " ".join(w if w in ACRONYMS or len(w) <= 2 or not w.isalpha() else w.capitalize() for w in name.split())
    else:  # mixed case with a stray all-caps word ("Surf AIR Mobility")
        name = " ".join(w.capitalize() if w.isupper() and w.isalpha() and len(w) > 2 and w not in ACRONYMS and any(c in "AEIOU" for c in w) else w
                        for w in name.split())
    return name or raw.strip()


def normalize(rows: list[dict], company: dict, ents: list[dict]) -> list[dict]:
    """Relationship rows of one company -> deduplicated filingRelationships items."""
    out: dict[tuple[str, str], dict] = {}
    for r in rows:
        kind = (r.get("relationship") or "").lower()
        if kind in ("partner", "counterparty", "material_event"):
            side = "partner" if company.get("partners") else None   # opt-in only (#80)
        else:
            side = DIRECTION.get((kind, (r.get("direction") or "").lower()))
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
            "kind": kind if side == "partner" else None,
            "event": EVENT_LABEL.get(r.get("event_type") or "", None) if side == "partner" else None,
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
    for query, kinds, cache in _queries(company):
        body = gdelt_cloud.paid_get(URL.format(quote(query, safe="")),
                                    {"limit": LIMIT, "relationship": kinds},
                                    cache, CACHE_DAYS * 24, -(-LIMIT // 25), **kw)
        data = body.get("data") or {}
        rel = data.get("relationships") if isinstance(data, dict) else None
        rows += (rel or {}).get("items") or []
    return rows


def _is_cached(company: dict) -> bool:
    import time
    for _, _, cache in _queries(company):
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
