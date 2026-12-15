"""Country risk from the World Bank Worldwide Governance Indicators (#92).

`tension` is political instability = 100 - the WGI "Political Stability and
Absence of Violence/Terrorism" score (GOV_WGI_PV.SC, 0-100, latest year). It
measures the likelihood of political instability or politically motivated
violence inside a country, not cross-border tension; the UI labels it so.

Countries: those already profiled, those with a mapped facility, and the top
producers of tracked materials. `role` and `chokepoints` on profiled countries
are curated notes (marked roleSource: curated); `localization` had no source
and is dropped. A country the WGI does not cover keeps tension = None."""
import logging

from real_loader import read_dataset
from sources.base import get_json

log = logging.getLogger(__name__)

API = "https://api.worldbank.org/v2/country/{codes}/indicator/GOV_WGI_PV.SC"
SOURCE = "World Bank Worldwide Governance Indicators: Political Stability (GOV_WGI_PV.SC)"

ISO3 = {
    "Australia": "AUS", "Canada": "CAN", "Chile": "CHL", "China": "CHN", "DR Congo": "COD",
    "Finland": "FIN", "France": "FRA", "Germany": "DEU", "Hungary": "HUN", "India": "IND",
    "Indonesia": "IDN", "Ireland": "IRL", "Israel": "ISR", "Japan": "JPN", "Malaysia": "MYS",
    "Netherlands": "NLD", "Poland": "POL", "Singapore": "SGP", "South Korea": "KOR",
    "Sweden": "SWE", "Taiwan": "TWN", "Thailand": "THA", "UAE": "ARE", "UK": "GBR",
    "Ukraine": "UKR", "USA": "USA", "Argentina": "ARG", "Brazil": "BRA", "Philippines": "PHL",
    "Russia": "RUS", "South Africa": "ZAF", "Mexico": "MEX", "Vietnam": "VNM", "Belgium": "BEL",
    "Switzerland": "CHE", "Norway": "NOR", "Spain": "ESP", "Italy": "ITA", "Zimbabwe": "ZWE",
    "Peru": "PER", "Morocco": "MAR", "Gabon": "GAB", "Myanmar": "MMR", "Kazakhstan": "KAZ",
    "Turkey": "TUR", "Saudi Arabia": "SAU", "Qatar": "QAT", "Mozambique": "MOZ", "Madagascar": "MDG",
    "New Caledonia": "NCL", "Cuba": "CUB", "Bolivia": "BOL", "Austria": "AUT", "Czechia": "CZE",
}
FLAG_EXEMPT = {"TWN"}  # the WB API rejects TWN inside a multi-country list: fetched alone


def flag(iso3: str | None, name: str) -> str:
    iso2 = {"AUS": "AU", "CAN": "CA", "CHL": "CL", "CHN": "CN", "COD": "CD", "FIN": "FI", "FRA": "FR",
            "DEU": "DE", "HUN": "HU", "IND": "IN", "IDN": "ID", "IRL": "IE", "ISR": "IL", "JPN": "JP",
            "MYS": "MY", "NLD": "NL", "POL": "PL", "SGP": "SG", "KOR": "KR", "SWE": "SE", "TWN": "TW",
            "THA": "TH", "ARE": "AE", "GBR": "GB", "UKR": "UA", "USA": "US", "ARG": "AR", "BRA": "BR",
            "PHL": "PH", "RUS": "RU", "ZAF": "ZA", "MEX": "MX", "VNM": "VN", "BEL": "BE", "CHE": "CH",
            "NOR": "NO", "ESP": "ES", "ITA": "IT", "ZWE": "ZW", "PER": "PE", "MAR": "MA", "GAB": "GA",
            "MMR": "MM", "KAZ": "KZ", "TUR": "TR", "SAU": "SA", "QAT": "QA", "MOZ": "MZ", "MDG": "MG",
            "NCL": "NC", "CUB": "CU", "BOL": "BO", "AUT": "AT", "CZE": "CZ"}.get(iso3 or "")
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in iso2) if iso2 else "🌐"


def parse(body) -> dict[str, tuple[float, str]]:
    """WB API body -> {iso3: (score, year)}; Taiwan comes back without an iso3 (pure)."""
    rows = body[1] if isinstance(body, list) and len(body) > 1 and body[1] else []
    out = {}
    for r in rows:
        iso = r.get("countryiso3code") or ("TWN" if "Taiwan" in ((r.get("country") or {}).get("value") or "") else "")
        if iso and r.get("value") is not None:
            out[iso] = (float(r["value"]), str(r.get("date")))
    return out


def fetch(codes: list[str], http=None) -> dict[str, tuple[float, str]]:
    get = http or (lambda url, key: get_json(url, key, params={"source": 3, "format": "json", "mrv": 1,
                                                              "per_page": 300}, max_age_h=24 * 7, timeout=40))
    out = {}
    batch = sorted(c for c in codes if c not in FLAG_EXEMPT)
    if batch:
        out.update(parse(get(API.format(codes=";".join(batch)), "wgi_pv_" + "_".join(batch)[:120])))
    for c in sorted(set(codes) & FLAG_EXEMPT):
        out.update(parse(get(API.format(codes=c), f"wgi_pv_{c}")))
    return out


def build(geo: list[dict], facilities: list[dict], materials: list[dict], scores: dict) -> list[dict]:
    """Merge countries and WGI scores into geo rows, most unstable first (pure)."""
    prof = {g["country"]: g for g in geo if g.get("country")}
    sites: dict[str, int] = {}
    for f in facilities:
        if f.get("country"):
            sites[f["country"]] = sites.get(f["country"], 0) + 1
    producers: dict[str, list[str]] = {}
    for m in materials:
        for p in m.get("topProducers") or []:
            c = p.get("country") if isinstance(p, dict) else p
            if c:
                producers.setdefault(c, []).append(m.get("name") or "")
    out = []
    for c in sorted(set(prof) | set(sites) | set(producers)):
        iso = ISO3.get(c)
        if not iso:
            continue                                   # regions ("Middle East") have no country score
        g = prof.get(c, {})
        curated = bool(g.get("role")) and g.get("roleSource", "curated") == "curated"
        sc = scores.get(iso)
        parts = []
        if sites.get(c):
            parts.append(f"{sites[c]} mapped site{'s' if sites[c] > 1 else ''}")
        if producers.get(c):
            parts.append("top producer of " + ", ".join(sorted(set(producers[c])))[:80])
        out.append({
            "country": c, "iso3": iso, "flag": g.get("flag") or flag(iso, c),
            "tension": round(100 - sc[0]) if sc else None,
            "stabilityScore": round(sc[0], 1) if sc else None, "year": sc[1] if sc else None,
            "tensionSource": SOURCE if sc else None,
            "role": (g.get("role") if curated else None) or "; ".join(parts) or "—",
            "roleSource": "curated" if curated else "derived",
            "chokepoints": g.get("chokepoints") or [],
            "localization": None, "sites": sites.get(c, 0),
        })
    return sorted(out, key=lambda r: (r["tension"] is None, -(r["tension"] or 0)))


def run(industry: str = "semiconductor") -> dict:
    geo = read_dataset(industry, "geo") or []
    facilities = read_dataset(industry, "facilities") or []
    materials = read_dataset(industry, "materials") or []
    rows = build(geo, facilities, materials, {})
    try:
        scores = fetch([r["iso3"] for r in rows])
    except Exception as err:          # keep the previous scored rows rather than blanking
        log.warning("WGI fetch failed: %s", str(err)[:120])
        if any(g.get("tensionSource") for g in geo):
            return {}
        scores = {}
    return {"geo": build(geo, facilities, materials, scores)}
