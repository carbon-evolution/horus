"""Per-company risk register. Each risk object is derived from a real signal
(cyber score, export-control policy, geopolitical tension, sole-source supplier,
financial weakness) so `source` always traces to data. Recovery time + actions
are per-category heuristics; 'projection' items are flagged in `source`."""
import entities
from real_loader import read_dataset
from sources.geoutil import country_tension, geo_index

# category -> (recommended actions, typical recovery days)
PLAYBOOK = {
    "cyber": (["Patch KEV-listed CVEs within 72h", "Segment OT/IT networks", "Review third-party access"], 21),
    "regulatory": (["Map affected SKUs to controlled ECCNs", "File license applications", "Qualify non-restricted alternates"], 120),
    "geopolitical": (["Dual-source outside the flashpoint region", "Build 60-90d safety stock", "Model tariff pass-through"], 180),
    "single-source": (["Qualify a second source", "Negotiate buffer inventory", "Add contractual capacity guarantees"], 150),
    "financial": (["Monitor supplier liquidity", "Prepay/secure critical POs", "Prepare alternate-supplier bench"], 90),
    "operational": (["Activate continuity plan", "Reroute logistics", "Confirm alternate capacity"], 30),
}


def _risk(cid, cat, title, severity, prob, impact, suppliers, facilities, conf, source):
    actions, recovery = PLAYBOOK[cat]
    return {"id": f"{cid}-{cat}", "category": cat, "title": title,
            "severity": int(severity), "probability": round(prob, 2),
            "financialImpactUsd": int(impact), "timeToRecoveryDays": recovery,
            "impactedSuppliers": suppliers, "impactedFacilities": facilities,
            "recommendedActions": actions, "confidence": round(conf, 2), "source": source}


def build_risks(ctx: dict) -> list[dict]:
    cid, name = ctx["id"], ctx["name"]
    risks = []
    cyber = ctx.get("cyber") or {}
    if (cyber.get("score") or 0) >= 45:
        kev = len(cyber.get("kevHits") or [])
        risks.append(_risk(cid, "cyber", f"Elevated cyber exposure ({cyber['score']}/100)",
                           cyber["score"], min(0.9, 0.3 + 0.15 * kev), 5e7 + kev * 2e7,
                           [], [], 0.6 + 0.1 * bool(kev), "NVD + CISA KEV"))
    for p in ctx.get("policies") or []:
        targets = p.get("targets") or []
        text = f"{p.get('title', '')} {p.get('summary', '')}"
        if any(name == t or name in t for t in targets) or name.lower() in text.lower():
            sev = {"high": 78, "medium": 55, "low": 35}.get(p.get("severity"), 50)
            risks.append(_risk(cid, "regulatory", f"Policy exposure: {p['title']}", sev, 0.7,
                               8e7, [], [], 0.7, "Federal Register / policy tracker"))
            break
    country, tension = ctx.get("geoCountry", ""), ctx.get("geoTension")
    if country and tension is not None and tension >= 55:
        risks.append(_risk(cid, "geopolitical", f"Political instability in {country} (World Bank WGI {tension})",
                           tension, tension / 120, 1.2e8, [], [], 0.65,
                           f"Geo risk index ({country})"))
    # Single source (#94): a material this buyer gets from exactly one supplier in the curated graph.
    edges = ctx.get("supplierEdges") or []
    sole = [e for e in edges if e.get("buyer") == name
            and len({x["supplier"] for x in edges if x.get("buyer") == name and x["material"] == e["material"]}) == 1]
    if sole:
        mats = ", ".join(sorted({e["material"] for e in sole})[:3])
        risks.append(_risk(cid, "single-source", f"Single-source dependency: {mats}", 70, 0.5,
                           6e7, [e["supplier"] for e in sole][:5], [], 0.6, "Curated supplier graph"))
    hs = ctx.get("healthScore")
    if isinstance(hs, (int, float)) and hs < 55:
        risks.append(_risk(cid, "financial", f"Financial fragility (financial health {hs}/100 from reported statements)",
                           100 - hs, 0.4, 4e7, [], [], 0.55, "Yahoo Finance quarterly statements"))
    risks.sort(key=lambda r: -r["severity"])
    return risks


def run(industry: str = "semiconductor") -> dict:
    meta = read_dataset(industry, "companyMeta") or {}
    health = read_dataset(industry, "financialHealth") or {}
    cyber = read_dataset(industry, "cyber") or {}
    policies = read_dataset(industry, "policies") or []
    idx = geo_index()
    edges = read_dataset(industry, "supplierEdges") or []
    out = {}
    for e in entities.load(industry):
        m = meta.get(e["id"], {})
        country, tension = country_tension(e["id"], idx)
        ctx = {"id": e["id"], "name": e["name"], "cyber": cyber.get(e["id"]),
               "policies": policies, "geoCountry": country, "geoTension": tension,
               "supplierEdges": edges, "healthScore": (health.get(e["id"]) or {}).get("score")}
        out[e["id"]] = build_risks(ctx)
    return {"risks": out}
