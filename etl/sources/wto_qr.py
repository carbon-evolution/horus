"""Export restrictions notified to the WTO, per material and producer (#104).

WTO Quantitative Restrictions database (api.wto.org/qrs, key WTO_API_KEY).
For each material's top producing countries we ask which export prohibitions
or licensing measures *in force* that country has notified for the
material's HS6 code. Many notifications are broad regimes (dual-use lists,
hazardous waste) covering hundreds of tariff lines; we keep the line count so
the page can say "broad regime" rather than imply a targeted measure.
"Nothing notified" is recorded too: measures a country never notified (for
example licensing introduced outside the WTO process) will not appear."""
import json
import logging
import os
import time

from config import CACHE_DIR
from real_loader import read_dataset
from sources import base
from sources.base import record
from sources.wits_tariff import HS6, EU

log = logging.getLogger(__name__)

FEED = "qr.wto.org"  # name in feed_sync
API = "https://api.wto.org/qrs/qrs"
LINK = "https://qr.wto.org/en/qrs/{id}"
SOURCE = "WTO Quantitative Restrictions database (notified measures in force)"
BROAD = 50   # a notification covering more tariff lines than this is a general regime
MEMBER = {  # WTO member code = "C" + ISO 3166 numeric; the EU notifies as one member
    "China": "C156", "USA": "C840", "Japan": "C392", "South Korea": "C410", "Taiwan": "C158",
    "India": "C356", "Malaysia": "C458", "Vietnam": "C704", "Singapore": "C702", "Hong Kong": "C344",
    "Mexico": "C484", "Canada": "C124", "Thailand": "C764", "Indonesia": "C360", "Philippines": "C608",
    "UK": "C826", "Australia": "C036", "Chile": "C152", "Brazil": "C076", "Israel": "C376",
    "Switzerland": "C756", "Norway": "C578", "Turkey": "C792", "Saudi Arabia": "C682", "Russia": "C643",
    "South Africa": "C710", "Peru": "C604", "Argentina": "C032", "Zimbabwe": "C716", "Gabon": "C266",
    "Bolivia": "C068", "Kazakhstan": "C398", "Ukraine": "C804", "Mozambique": "C508", "Madagascar": "C450",
    "DR Congo": "C180", "DRC": "C180", "Congo (DRC)": "C180", "New Caledonia": None, "Myanmar": "C104",
}


def member(country: str) -> str | None:
    return "C899" if country in EU else MEMBER.get(country)


def _name(v) -> str:
    return v.get("en", "") if isinstance(v, dict) else (v or "")


def export_measures(qrs: list[dict], hs6: str) -> list[dict]:
    """Keep export measures whose products cover hs6 (pure)."""
    out = []
    for q in qrs:
        if not any(m.get("flow") == "export" for m in q.get("measures") or []):
            continue
        codes = [p.get("product_code", "") for p in q.get("products") or []]
        if not any(hs6.startswith(c) or c.startswith(hs6) for c in codes if c):
            continue
        lines = len(codes)
        out.append({
            "id": q.get("id"), "inForce": q.get("in_force_from"),
            "description": " ".join((q.get("general_description") or "").split())[:220],
            "legalBasis": " ".join((q.get("national_legal_bases") or "").split())[:160],
            "measure": ", ".join(sorted({_name(m.get("description")) for m in q.get("measures") or [] if m.get("flow") == "export"})),
            "lines": lines, "broad": lines > BROAD, "url": LINK.format(id=q.get("id")),
        })
    out.sort(key=lambda m: (m["broad"], m["inForce"] or ""))
    return out


def fetch(code: str, hs6: str, http=None) -> list[dict]:
    path = CACHE_DIR / f"wto_qr_{code}_{hs6}.json"
    if path.exists() and time.time() - path.stat().st_mtime < 7 * 86400:
        record(FEED, True, path.stat().st_mtime)
        return json.loads(path.read_text())
    http = http or base
    key = os.environ.get("WTO_API_KEY", "")
    rows, page = [], 1
    while page <= 5:
        time.sleep(0.2)
        r = http.get(API, params={"reporter_member_code": code, "product_codes": hs6, "in_force_only": "true", "page": page},
                     headers={"Ocp-Apim-Subscription-Key": key}, timeout=60)
        r.raise_for_status()
        j = r.json()
        rows += j.get("data") or []
        if page >= (j.get("meta") or {}).get("last_page", 1):
            break
        page += 1
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(rows))
    record(FEED, True)
    return rows


def for_material(mat: dict, lookup=fetch) -> dict | None:
    hs6 = HS6.get(mat.get("name", ""))
    if not hs6:
        return None
    checked, measures = [], []
    for p in (mat.get("topProducers") or [])[:4]:
        country = p.get("country")
        code = member(country or "")
        if not code:
            continue
        try:
            found = export_measures(lookup(code, hs6), hs6)
        except Exception as e:  # noqa: BLE001 - one producer failing must not drop the rest
            log.warning("WTO QR %s %s: %s", country, hs6, e)
            record(FEED, False)
            continue
        checked.append(country)
        label = f"EU (for {country})" if code == "C899" else country
        measures += [{"country": label, **m} for m in found]
    return {"hs6": hs6, "checked": checked, "measures": measures, "source": SOURCE} if checked else None


def run(industry: str = "semiconductor") -> dict:
    if not os.environ.get("WTO_API_KEY"):
        log.info("WTO_API_KEY not set; skipping")
        return {}
    mats = read_dataset(industry, "materials") or []
    changed = False
    for m in mats:
        q = for_material(m)
        if q:
            m["wtoQr"] = q
            changed = True
    return {"materials": mats} if changed else {}
