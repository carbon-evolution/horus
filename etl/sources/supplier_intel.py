"""Supplier Intelligence: turn the supplier graph (supplierEdges) into a
per-supplier profile: country, tier, products, dependent buyers, risk
sub-scores, dependency flags (sole-source / alternates) (#94).

Only sourced numbers: a supplier that is a tracked company (in any industry)
reuses its computed financial / cyber / ESG scores; political = World Bank WGI
instability; disaster = INFORM natural-hazard index. Anything else is None (no
data). Spend and delivery / quality / lead-time metrics had no source and are
not produced. The buyer->supplier links themselves are curated (source:
"curated"). Read-only over other datasets (runs after scores)."""
from real_loader import read_dataset
from sources.geoutil import political as wgi_political
from sources.hazard import SOURCE as HAZARD_SOURCE, edition as hazard_edition, hazard

INDUSTRIES = ("semiconductor", "ai", "battery")
# Supplier -> HQ country (covers every name appearing in supplierEdges).
SUPPLIER_COUNTRY = {
    "ASML": "Netherlands", "Applied Materials": "USA", "Broadcom": "USA", "CATL": "China",
    "Cymer": "USA", "Dell": "USA", "GM": "USA", "Ganfeng Lithium": "China",
    "Glencore": "Switzerland", "Huayou Cobalt": "China", "Marvell": "USA", "NVIDIA": "USA",
    "POSCO Future M": "South Korea", "Panasonic": "Japan", "SK hynix": "South Korea",
    "Shin-Etsu Chemical": "Japan", "Sumitomo": "Japan", "TSMC": "Taiwan",
    "Tokyo Electron": "Japan", "Umicore": "Belgium", "Vertiv": "USA", "Zeiss": "Germany",
    "Albemarle": "USA", "SUMCO": "Japan",
}
RISK_BANDS = [(66, "high"), (40, "medium"), (0, "low")]


def _band(v: int) -> str:
    for t, b in RISK_BANDS:
        if v >= t:
            return b
    return "low"


def political_lookup(countries) -> dict:
    """WGI instability for supplier home countries, fetching any the geo rows lack."""
    from sources import geo_wgi
    out = {c: wgi_political(c) for c in countries}
    missing = [geo_wgi.ISO3[c] for c, v in out.items() if v is None and c in geo_wgi.ISO3]
    if missing:
        try:
            got = geo_wgi.fetch(missing)
            for c in out:
                if out[c] is None and geo_wgi.ISO3.get(c) in got:
                    out[c] = int(round(100 - got[geo_wgi.ISO3[c]][0]))
        except Exception:  # noqa: BLE001 - stays None (no data)
            pass
    return out


def build_profiles(edges: list[dict], scores: dict, name_to_id: dict, hazard_of=None, political_of=None) -> list[dict]:
    hz = hazard_of or hazard
    pol = political_of or wgi_political
    suppliers = sorted({e["supplier"] for e in edges})
    mat_suppliers: dict[str, set] = {}
    for e in edges:
        mat_suppliers.setdefault(e["material"], set()).add(e["supplier"])

    out = []
    for name in suppliers:
        mine = [e for e in edges if e["supplier"] == name]
        country = SUPPLIER_COUNTRY.get(name)
        cid = name_to_id.get(name.strip().lower())
        tracked = scores.get(cid) if cid else None
        risk = {"financial": (tracked or {}).get("financial"), "cyber": (tracked or {}).get("cyber"),
                "esg": (tracked or {}).get("esg"),
                "political": pol(country) if country else None,
                "disaster": hz(country) if country else None}
        known = [v for v in risk.values() if v is not None]
        overall = round(sum(known) / len(known)) if known else None
        materials = sorted({e["material"] for e in mine})
        sole = any(len(mat_suppliers[m]) == 1 for m in materials)
        alternates = max((len(mat_suppliers[m]) - 1 for m in materials), default=0)
        out.append({
            "name": name, "country": country, "companyId": cid, "tracked": bool(tracked),
            "tier": min(e["tier"] for e in mine),
            "products": materials, "buyers": sorted({e["buyer"] for e in mine}),
            "overallRisk": overall, "overallBand": _band(overall) if overall is not None else None,
            "riskInputs": len(known), "risk": risk,
            "dependency": {"soleSource": sole, "alternates": alternates},
        })
    out.sort(key=lambda p: -(p["overallRisk"] if p["overallRisk"] is not None else -1))
    return out


def top_suppliers(profiles: list[dict], n: int = 5) -> list[dict]:
    rows = [p for p in profiles if p["overallRisk"] is not None][:n]
    return [{"name": p["name"], "category": ", ".join(p["products"][:2]), "risk": p["overallBand"],
             "overallRisk": p["overallRisk"], "buyers": len(p["buyers"])} for p in rows]


def run(industry: str = "semiconductor") -> dict:
    edges = read_dataset(industry, "supplierEdges") or []
    scores, name_to_id = {}, {}
    for ind in INDUSTRIES:   # a supplier may be tracked in another industry (NVIDIA for AI buyers)
        scores.update(read_dataset(ind, "scores") or {})
        for c in read_dataset(ind, "companies") or []:
            name_to_id.setdefault(c["name"].strip().lower(), c["id"])
    pol = political_lookup({SUPPLIER_COUNTRY[e["supplier"]] for e in edges if e["supplier"] in SUPPLIER_COUNTRY})
    profiles = build_profiles(edges, scores, name_to_id, political_of=pol.get)
    band = {p["name"]: p["overallBand"] for p in profiles}
    edges = [{k: v for k, v in e.items() if k not in ("spend", "risk")} | {"risk": band.get(e["supplier"]), "source": "curated"}
             for e in edges]
    return {"supplierProfiles": profiles, "suppliers": top_suppliers(profiles), "supplierEdges": edges,
            "supplierInfo": {"political": "World Bank WGI Political Stability", "disaster": HAZARD_SOURCE,
                             "disasterEdition": hazard_edition(), "links": "curated buyer-supplier links",
                             "scores": "tracked companies' computed scores; others no data"}}
