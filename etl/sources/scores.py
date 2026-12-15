"""Composite per-company risk scores (0-100, higher = more risk). Every subscore
is a pure function of real signals and records its inputs in `factors`. Overall =
weighted blend -> A-F band. Trend accretes: append the current overall to the
prior stored trend so real history builds up over ingests."""
from datetime import date
import entities
from real_loader import read_dataset
from sources.geoutil import company_geo, geo_index

SCORE_WEIGHTS = {  # must sum to 1.0
    "geopolitical": 0.22, "supplierDependency": 0.20, "cyber": 0.18,
    "financial": 0.16, "esg": 0.12, "customerDependency": 0.12,
}
EXPOSURE_GEO = {"low": 35, "medium": 58, "high": 82}
BANDS = [(78, "F"), (62, "D"), (46, "C"), (30, "B"), (0, "A")]


def _clamp(v, lo=5, hi=98):
    return int(max(lo, min(hi, round(v))))


def band_for(overall):
    for t, b in BANDS:
        if overall >= t:
            return b
    return "A"


def overall_and_band(subs):
    """Weighted mean over the factors that have a value (a missing one, e.g. no
    reported financials, is left out and the remaining weights re-normalised)."""
    have = {k: w for k, w in SCORE_WEIGHTS.items() if subs.get(k) is not None}
    total = sum(have.values()) or 1
    overall = _clamp(sum(subs[k] * w for k, w in have.items()) / total)
    return overall, band_for(overall)


def _esg_score(esg):
    """None unless the ESG row cites a source (#92): the fixture rows had none."""
    if not esg or not esg.get("source"):
        return None
    total = sum(esg.get(k, 0) or 0 for k in ("scope1", "scope2", "scope3"))
    sourcing = {"low": 25, "medium": 12, "high": 0}.get(esg.get("ethicalSourcing"), 15)
    return _clamp(min(70, total * 1.1) + sourcing, 15, 92)


def _supplier_dependency(name, edges):
    mine = [e for e in edges if e.get("buyer") == name]
    if not mine:
        return None, {"edges": 0, "note": "no tracked supplier edges"}
    sole = sum(1 for e in mine if e.get("risk") == "high")
    return _clamp(35 + sole * 15 + max(0, 10 - len(mine)) * 2), {"edges": len(mine), "soleSource": sole}


def _customer_dependency(name, edges):
    """Sell-side concentration: how few / how risky this company's buyers are.
    Uses the same supplier graph (edges where this company is the supplier)."""
    mine = [e for e in edges if e.get("supplier") == name]
    if not mine:
        return None, {"buyers": 0, "note": "no tracked customer edges"}
    buyers = {e.get("buyer") for e in mine}
    concentrated = sum(1 for e in mine if e.get("risk") == "high")
    score = _clamp(35 + concentrated * 15 + max(0, 4 - len(buyers)) * 6)
    return score, {"buyers": len(buyers), "highRiskLinks": concentrated}


def build_scores(ctx):
    cid, name = ctx["id"], ctx["name"]
    supplier, sf = _supplier_dependency(name, ctx.get("edges") or [])
    esg = _esg_score(ctx.get("esg") or {})
    cs = (ctx.get("cyber") or {}).get("score")
    cyber = _clamp(cs) if isinstance(cs, (int, float)) else None
    hs = ctx.get("healthScore")
    financial = _clamp(100 - hs) if isinstance(hs, (int, float)) else None   # #84: no invented value
    geo_base = ctx.get("geoTension")
    geopolitical = _clamp(geo_base) if geo_base is not None else None
    customer, cf = _customer_dependency(name, ctx.get("edges") or [])
    subs = {"supplierDependency": supplier, "customerDependency": customer, "esg": esg,
            "cyber": cyber, "financial": financial, "geopolitical": geopolitical}
    overall, band = overall_and_band(subs)
    prev = list(ctx.get("prevTrend") or [])
    period = date.today().strftime("%Y-%m")
    # Only points this job really computed (#84 dropped the seeded back-history,
    # which carried no "computed" flag); one point per month from here on.
    prev = [p for p in prev if p.get("period") != period and p.get("computed")]
    trend = (prev + [{"period": period, "value": overall, "computed": True}])[-12:]
    esg_total = round(sum((ctx.get("esg") or {}).get(k, 0) or 0 for k in ("scope1", "scope2", "scope3")), 1) if esg is not None else None
    return {**subs, "overall": overall, "band": band, "trend": trend,
            "factors": {"supplierDependency": sf,
                        "customerDependency": cf,
                        "esg": {"scopeTotal": esg_total} if esg is not None else {"note": "no sourced ESG data"},
                        "cyber": {"exposure": cyber}, "financial": {"healthScore": hs if hs is not None else "no reported financials"},
                        "geopolitical": ctx.get("geoFactors") or {"base": geo_base}}}


def run(industry: str = "semiconductor") -> dict:
    meta = read_dataset(industry, "companyMeta") or {}
    health = read_dataset(industry, "financialHealth") or {}
    esg_list = read_dataset(industry, "esg") or []
    esg_by = {e["company"]: e for e in esg_list}
    cyber = read_dataset(industry, "cyber") or {}
    edges = read_dataset(industry, "supplierEdges") or []
    idx = geo_index()
    facilities = read_dataset(industry, "facilities") or []
    prev_scores = read_dataset(industry, "scores") or {}
    out = {}
    for e in entities.load(industry):
        m = meta.get(e["id"], {})
        gt, gf = company_geo(e["id"], facilities, idx)
        ctx = {"id": e["id"], "name": e["name"], "healthScore": (health.get(e["id"]) or {}).get("score"),
               "exposure": m.get("exposure"), "esg": esg_by.get(e["name"]),
               "cyber": cyber.get(e["id"]), "edges": edges, "geoTension": gt, "geoFactors": gf,
               "prevTrend": (prev_scores.get(e["id"]) or {}).get("trend")}
        out[e["id"]] = build_scores(ctx)
    return {"scores": out}
