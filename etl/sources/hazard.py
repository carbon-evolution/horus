"""Natural-hazard exposure per country from the INFORM Risk Index (#94).

INFORM (European Commission JRC) publishes a 0-10 "Natural hazard" score
(indicator HA.NAT: earthquake, tsunami, flood, tropical cyclone, drought) for
191 countries. We use the latest published workflow and scale it to 0-100.
Taiwan is not covered by INFORM and gets None (no data), not a guess."""
import logging

from sources.base import get_json
from sources.geo_wgi import ISO3

log = logging.getLogger(__name__)

API = "https://drmkc.jrc.ec.europa.eu/inform-index/API/InformAPI"
SOURCE = "INFORM Risk Index, Natural hazard (HA.NAT), European Commission JRC"
_CACHE: dict | None = None


def latest_workflow(get=get_json) -> tuple[int, str] | None:
    from datetime import date
    for year in (date.today().year, date.today().year - 1):
        flows = get(f"{API}/workflows/GetByYear/{year}", f"inform_workflows_{year}", max_age_h=24 * 30, timeout=40) or []
        ok = [w for w in flows if w.get("FlagGnaPublished") and "INFORM Risk" in (w.get("Name") or "")]
        if ok:
            w = max(ok, key=lambda w: w.get("WorkflowDate") or "")
            return int(w["WorkflowId"]), w["Name"]
    return None


def parse(rows) -> dict[str, int]:
    return {r["Iso3"]: int(round(float(r["IndicatorScore"]) * 10))
            for r in rows or [] if r.get("Iso3") and r.get("IndicatorScore") is not None}


def load(get=get_json) -> dict:
    """{'scores': {ISO3: 0-100}, 'edition': name} or empty on failure."""
    try:
        wf = latest_workflow(get)
        if not wf:
            return {}
        rows = get(f"{API}/countries/Scores/", f"inform_hanat_{wf[0]}", params={"WorkflowId": wf[0], "IndicatorId": "HA.NAT"},
                   max_age_h=24 * 30, timeout=40)
        return {"scores": parse(rows), "edition": wf[1]}
    except Exception as e:  # noqa: BLE001 - source isolation: no hazard data rather than a crash
        log.warning("INFORM fetch failed: %s", e)
        return {}


def hazard(country: str) -> int | None:
    global _CACHE
    if _CACHE is None:
        _CACHE = load()
    iso = ISO3.get(country)
    return (_CACHE.get("scores") or {}).get(iso) if iso else None


def edition() -> str | None:
    return (_CACHE or {}).get("edition")
