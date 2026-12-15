"""Raw-materials intelligence: overlay the curated `materials` base with the deep
fields an analyst needs — strategic importance, global production, shortage
status, import reliance, recyclability, alternatives, environmental concern,
export restrictions (linked to the policies dataset). Curated reference facts
and derivations from the base materials; runs read-only after the base
materials + policies are loaded. No price history: the old series was
generated (#96); the current price stays, labelled as a curated, undated
estimate unless the material row names a priced source."""
from real_loader import read_dataset

# Per-material reference facts (keyed by lowercased name). Materials absent here
# (e.g. AI 'GPUs') get graceful defaults.
MATERIAL_REF = {
    "polysilicon": ("~1,000,000 t/yr", "low", ["upgraded metallurgical silicon"], "High energy/carbon (Siemens process)"),
    "neon gas": ("~540 t/yr (semi-grade)", "medium", ["krypton/xenon blends (partial)"], "Air-separation & steel byproduct"),
    "gallium": ("~600 t/yr", "low", ["silicon for some RF devices"], "Byproduct of alumina refining"),
    "germanium": ("~140 t/yr", "medium", ["silicon photonics"], "Byproduct of zinc/coal ash"),
    "photoresist": ("Specialty chemical", "none", ["EUV vs DUV resist chemistries"], "PFAS/solvent concerns"),
    "rare earths": ("~350,000 t/yr", "low", ["ferrite magnets (weaker)"], "Radioactive tailings, high impact"),
    "palladium": ("~210 t/yr", "high", ["platinum (partial substitution)"], "PGM mining footprint"),
    "tungsten": ("~84,000 t/yr", "high", ["molybdenum (some uses)"], "Moderate; conflict-mineral scrutiny"),
    "lithium": ("~180,000 t/yr", "low (growing)", ["sodium-ion (emerging)"], "Brine water use / hard-rock mining"),
    "cobalt": ("~230,000 t/yr", "medium", ["LFP cobalt-free chemistries"], "Artisanal mining / human-rights risk"),
    "nickel": ("~3,600,000 t/yr", "high", ["LFP chemistries"], "Laterite smelting emissions"),
    "graphite": ("~1,600,000 t/yr", "low", ["silicon anode (emerging)"], "Flake mining / synthetic energy use"),
    "manganese": ("~20,000,000 t/yr", "medium", ["high-manganese alt cathodes"], "Moderate mining impact"),
}
# Export-control keyword -> matches a material by name substrings.
RESTRICTION_TERMS = {
    "gallium": ["gallium"], "germanium": ["germanium"], "rare earths": ["rare earth", "rare-earth"],
    "graphite": ["graphite"], "tungsten": ["tungsten"], "neon gas": ["neon"],
}
# Documented real-world export controls (keyed by lowercased material name).
# Federal Register (our live policy feed) rarely names specific commodities, so
# these well-known controls are curated to supplement any policy-linked matches.
KNOWN_RESTRICTIONS = {
    "gallium": [{"title": "China gallium export licensing (permits required)", "authority": "MOFCOM"}],
    "germanium": [{"title": "China germanium export licensing (permits required)", "authority": "MOFCOM"}],
    "graphite": [{"title": "China graphite export permit requirements", "authority": "MOFCOM"}],
    "rare earths": [{"title": "China rare-earth extraction/separation export controls", "authority": "MOFCOM"}],
    "tungsten": [{"title": "China tungsten & related export controls", "authority": "MOFCOM"}],
    "neon gas": [{"title": "Ukraine neon supply disruption (semiconductor-grade)", "authority": "Market"}],
}
RISK_METHOD = ("Supply risk = mean of sourcing concentration (top-3 producer share) and producer risk "
               "(World Bank WGI political instability inside the producing countries, weighted by their share). "
               "High >= 65, medium >= 45; one band higher when the material is under a documented export "
               "control, which the WGI index does not measure.")


def _clamp(v, lo=5, hi=99):
    return int(max(lo, min(hi, round(v))))


def _restrictions(name: str, policies: list[dict]) -> list[dict]:
    """Documented known controls for the material, plus any live policy that
    names it (deduped by title)."""
    hits = list(KNOWN_RESTRICTIONS.get(name.lower(), []))
    seen = {h["title"] for h in hits}
    terms = RESTRICTION_TERMS.get(name.lower(), [name.lower()])
    for p in policies:
        text = f"{p.get('title', '')} {p.get('summary', '')}".lower()
        title = p.get("title", "")
        if any(t in text for t in terms) and title not in seen:
            hits.append({"title": title, "authority": p.get("authority", p.get("region", ""))})
            seen.add(title)
    return hits[:3]


def producer_risk(producers: list[dict], political: dict) -> dict | None:
    """Share-weighted WGI political instability of the producing countries (pure).
    Only producers with a score count; coverage says how much supply that is."""
    scored = [(p["share"], political.get(p.get("country"))) for p in producers or [] if p.get("share")]
    have = [(s, v) for s, v in scored if v is not None]
    if not have:
        return None
    w = sum(s for s, _ in have)
    return {"score": round(sum(s * v for s, v in have) / w), "coveredShare": w,
            "source": "World Bank WGI political stability (inverted), weighted by producer share"}


def supply_risk(conc: float | None, prisk: dict | None, restricted: bool = False) -> tuple[int | None, str | None]:
    """(score, band) from concentration and producer risk; None without both (pure).
    An export control raises the band one step: WGI instability does not see it."""
    if conc is None or not prisk:
        return None, None
    score = round((conc + prisk["score"]) / 2)
    band = "high" if score >= 65 else "medium" if score >= 45 else "low"
    if restricted:
        band = {"low": "medium", "medium": "high", "high": "high"}[band]
    return score, band


def enrich_material(m: dict, policies: list[dict], political: dict | None = None) -> dict:
    name = m.get("name", "")
    ref = MATERIAL_REF.get(name.lower(), ("—", "n/a", [], "—"))
    production, recyclability, alternatives, environmental = ref
    conc = m.get("concentration")
    top_share = m["topProducers"][0]["share"] if m.get("topProducers") else conc
    prisk = producer_risk(m.get("topProducers") or [], political or {})
    restrictions = _restrictions(name, policies)
    controls = [r for r in restrictions if r.get("authority") != "Market"]   # a market disruption is not a control
    score, band = supply_risk(conc, prisk, restricted=bool(controls))
    out = dict(m)
    for k in ("strategicImportance", "strategicLabel", "shortageStatus"):   # were derived from a curated label
        out.pop(k, None)
    if band:
        out["curatedRisk"] = m.get("curatedRisk") or m.get("supplyRisk")
        out["supplyRisk"] = band
    out.update({
        "producerRisk": prisk,
        "supplyRiskScore": score,
        "riskMethod": RISK_METHOD,
        "globalProduction": production,
        "topProducerShare": top_share,
        "recyclability": recyclability,
        "alternatives": alternatives,
        "environmentalConcern": environmental,
        "exportRestrictions": restrictions,
        "priceSource": m.get("priceSource") or "curated estimate, undated",
    })
    out.pop("priceHistory", None)
    out.pop("importReliance", None)
    return out


def run(industry: str = "semiconductor") -> dict:
    materials = read_dataset(industry, "materials") or []
    policies = read_dataset(industry, "policies") or []
    from sources.supplier_intel import political_lookup
    countries = {p.get("country") for m in materials for p in m.get("topProducers") or []} - {None}
    political = political_lookup(countries)
    return {"materials": [enrich_material(m, policies, political) for m in materials]}
