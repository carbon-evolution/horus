"""Derived datasets computed from other loaded datasets (run last in the flow):
  - kpis: patch real company/news counts into the seeded KPI cards.
  - compareRadar: a per-axis risk profile for EVERY tracked company (not just the
    3 curated leaders), so the Risk Radar can show the whole universe. Curated
    entities keep their hand-assessed values; the rest are derived from the real
    signals we have (companyMeta.healthScore, .exposure, esg emissions) blended
    with a deterministic per-company seed, anchored to the sector composite so
    values stay plausible. The Sector Composite reference line is preserved.
"""
from real_loader import read_dataset



def build_kpis(seeded: list[dict], counts: dict[str, int | None]) -> list[dict]:
    """Every KPI card is a count of what the app actually tracks (#90). The seed
    supplies only label, icon and colour; a card with nothing to count shows "—"
    and `sub` says what it counts."""
    out = []
    for k in seeded:
        k = dict(k)
        n = counts.get(k["label"])
        k["value"] = f"{n:,}" if n else "—"
        if k["label"] in KPI_SUB:
            k["sub"] = KPI_SUB[k["label"]]
        out.append(k)
    return out


KPI_SUB = {
    "Companies Tracked": "in this industry",
    "Suppliers & Vendors Monitored": "named in the supplier graph",
    "Facilities Worldwide": "mapped sites of tracked companies",
    "Raw Materials Tracked": "with trade data",
    "Countries Monitored": "with a mapped site or geopolitical profile",
    "Policy & Regulatory Updates": "Federal Register + curated rules",
    "News Impacting Markets": "headlines in the industry feed",
}


def kpi_counts(companies, news, facilities, materials, policies, edges, profiles, geo) -> dict[str, int | None]:
    suppliers = {e.get("supplier") for e in edges} | {p.get("name") for p in profiles}
    countries = {f.get("country") for f in facilities} | {g.get("country") for g in geo}
    return {
        "Companies Tracked": len(companies),
        "Suppliers & Vendors Monitored": len(suppliers - {None, ""}),
        "Facilities Worldwide": len(facilities),
        "Raw Materials Tracked": len(materials),
        "Countries Monitored": len(countries - {None, ""}),
        "Policy & Regulatory Updates": len(policies),
        "News Impacting Markets": len(news),
    }


def _cap_num(s: str) -> float:
    """'$1.20T' -> 1.2e12, '$300B' -> 3e11."""
    try:
        s = (s or "").strip().lstrip("$")
        mult = 1e12 if s.endswith("T") else 1e9 if s.endswith("B") else 1e6 if s.endswith("M") else 1.0
        return float(s.rstrip("TBMK")) * mult
    except Exception:
        return 0.0


def _fmt_cap(n: float) -> str:
    if n >= 1e12:
        return f"${n / 1e12:.2f}T"
    if n >= 1e9:
        return f"${n / 1e9:.0f}B"
    if n >= 1e6:
        return f"${n / 1e6:.0f}M"
    return f"${n:.0f}"


def build_market_snapshot(companies: list[dict]) -> dict | None:
    """Live sector snapshot from the real Yahoo quotes in the companies dataset:
    aggregate market cap, 24h breadth, YTD average, cap concentration and movers."""
    rows = [c for c in companies if _cap_num(c.get("marketCap")) > 0]
    if not rows:
        return None
    by_cap = sorted(rows, key=lambda c: -_cap_num(c.get("marketCap")))
    total = sum(_cap_num(c.get("marketCap")) for c in rows) or 1.0
    top3 = sum(_cap_num(c.get("marketCap")) for c in by_cap[:3])
    ch = [c for c in rows if isinstance(c.get("change24h"), (int, float))]
    yts = [c["changeYtd"] for c in rows
           if c.get("ticker") != "Private" and isinstance(c.get("changeYtd"), (int, float))]

    def mover(c: dict) -> dict:
        return {"id": c["id"], "name": c["name"], "ticker": c.get("ticker", ""),
                "changePct": round(c.get("change24h", 0), 2)}

    return {
        "totalMarketCap": _fmt_cap(total),
        "tracked": len(rows),
        "advancers": sum(1 for c in ch if c["change24h"] > 0),
        "decliners": sum(1 for c in ch if c["change24h"] < 0),
        "avgYtdPct": round(sum(yts) / len(yts), 1) if yts else None,
        "top3ConcentrationPct": round(top3 / total * 100, 1),
        # only names that actually rose / fell (a 0.00% or negative "gainer" was shown before, #112)
        "topGainers": [mover(c) for c in sorted(ch, key=lambda c: -c["change24h"]) if c["change24h"] > 0][:3],
        "topLosers": [mover(c) for c in sorted(ch, key=lambda c: c["change24h"]) if c["change24h"] < 0][:3],
        "asOf": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "leaders": [{"id": c["id"], "name": c["name"], "ticker": c.get("ticker", ""),
                     "marketCap": c.get("marketCap", ""),
                     "capSharePct": round(_cap_num(c.get("marketCap")) / total * 100, 1)}
                    for c in by_cap[:5]],
    }


def _color(idx: int) -> str:
    """Distinct categorical hue per company via the golden angle (HSL->hex)."""
    h = (idx * 137.508) % 360
    s, l = 0.62, 0.60
    c = (1 - abs(2 * l - 1)) * s
    x = c * (1 - abs((h / 60) % 2 - 1))
    m = l - c / 2
    r, g, b = [((x, c, 0), (c, x, 0), (0, c, x), (0, x, c), (x, 0, c), (c, 0, x))[int(h // 60)][k]
               for k in range(3)]
    return "#" + "".join(f"{round((v + m) * 255):02x}" for v in (r, g, b))


def _clamp(v: float, lo: int = 12, hi: int = 93) -> int:
    return int(max(lo, min(hi, round(v))))


def _esg_score(profile: dict) -> int:
    """ESG *risk* 0-100 from emissions + ethical sourcing (higher = worse)."""
    total = (profile.get("scope1", 0) or 0) + (profile.get("scope2", 0) or 0) + (profile.get("scope3", 0) or 0)
    emissions = min(70, total * 1.1)  # ~64 Mt maps toward the high end
    sourcing = {"low": 25, "medium": 12, "high": 0}.get(profile.get("ethicalSourcing"), 15)
    return _clamp(emissions + sourcing, 15, 92)


RADAR_AXES = [  # (axis label, scores key) - every value is a computed sub-score (#92)
    ("Geopolitical", "geopolitical"), ("Supplier Dependency", "supplierDependency"),
    ("Customer Dependency", "customerDependency"), ("Financial", "financial"),
    ("Cyber", "cyber"), ("ESG", "esg"),
]


def build_compare_radar(companies: list[dict], scores: dict) -> dict:
    """Per-company risk profile from the scores dataset (pure). An axis is kept
    when enough companies have a value; a company is drawn only when
    it has every kept axis (others are listed as lacking data). Axes: the three
    best covered, plus any other that at least 75% of companies have. The Sector
    Composite is the per-axis median of the drawn companies."""
    from statistics import median
    rows = [(c.get("name", c["id"]), scores.get(c["id"]) or {}) for c in companies]
    n = len(rows) or 1
    cov = {k: sum(1 for _, sc in rows if sc.get(k) is not None) for _, k in RADAR_AXES}
    ranked = sorted((ax for ax in RADAR_AXES if cov[ax[1]]), key=lambda ax: -cov[ax[1]])
    # the three best-covered axes, plus any other that 75% of companies have
    chosen = {k for i, (_, k) in enumerate(ranked) if i < 3 or cov[k] * 4 >= n * 3}
    keep = [ax for ax in RADAR_AXES if ax[1] in chosen]
    series, missing = [], []
    for idx, (name, sc) in enumerate(rows):
        if keep and all(sc.get(k) is not None for _, k in keep):
            series.append({"entity": name, "color": _color(idx),
                           "axes": [{"axis": lab, "value": sc[k]} for lab, k in keep]})
        else:
            missing.append(name)
    if series:
        series.append({"entity": "Sector Composite", "color": "#94a3b8",
                       "axes": [{"axis": lab, "value": round(median(a["value"] for s in series for a in s["axes"] if a["axis"] == lab))}
                                for lab, _ in keep]})
    dropped = [lab for lab, k in RADAR_AXES if (lab, k) not in keep]
    return {"series": series, "insufficientData": missing, "axesWithoutData": dropped,
            "source": "Composite risk sub-scores (scores dataset): WGI, filings, NVD, supplier graph"}


AIR_CATEGORIES = {"Process Gas", "Chemical", "Component", "Accelerator"}
SKIP_CATEGORIES = {"Utility"}  # not physically shipped (e.g. grid power)


def facility_hubs(facilities: list[dict], n: int = 5) -> list[tuple[str, int]]:
    """Countries with the most tracked facilities in this industry: the consuming
    end of a material route (#96). Replaces invented hub weights."""
    count: dict[str, int] = {}
    for f in facilities:
        if f.get("country"):
            count[f["country"]] = count.get(f["country"], 0) + 1
    return sorted(count.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def build_material_lanes(materials: list[dict], facilities: list[dict], geo: list[dict]) -> list[dict]:
    """Producer country -> the industry's main facility country, per material, so
    the chokepoint map can project each supply route (#96). Producers and shares
    come from the materials dataset (UN Comtrade where mapped, else curated);
    the destination is the country with the most tracked facilities that is not
    the producer. No trade value is attached: there is no per-route source."""
    hubs = [c for c, _ in facility_hubs(facilities)] or ["USA"]
    tension = {g["country"]: g.get("tension") for g in geo}
    lanes: list[dict] = []
    for m in materials:
        cat = m.get("category", "")
        if cat in SKIP_CATEGORIES:
            continue
        mode = "air" if cat in AIR_CATEGORIES else "sea"
        conc = m.get("concentration") or 0
        for p in sorted(m.get("topProducers", []), key=lambda x: -x["share"])[:2]:
            origin = p["country"]
            dest = next((h for h in hubs if h != origin), hubs[0])
            t = tension.get(origin) or 0
            risk = "high" if t >= 70 or conc >= 85 else "medium" if t >= 45 or conc >= 70 else "low"
            lanes.append({
                "lane": f"{origin} → {dest}", "origin": origin, "destination": dest,
                "mode": mode, "commodity": m["name"], "volume": f"{p['share']}% of supply", "tariff": "—", "risk": risk,
                "basis": "producer share; destination = country with most tracked facilities",
            })
    return lanes


def build_material_sankey(materials: list[dict]) -> dict:
    """Producer country -> material, link value = share of supply (%), from the
    same materials dataset the Raw Materials page uses (#96). The old consumer
    column split supply by invented hub weights and is gone."""
    mats = sorted((m for m in materials if m.get("topProducers")), key=lambda m: -(m.get("concentration") or 0))
    nodes: list[dict] = []
    index: dict[str, int] = {}

    def node(name: str) -> int:
        if name not in index:
            index[name] = len(nodes)
            nodes.append({"name": name})
        return index[name]

    # Thickness = quantity traded (#112): 2024 import value from UN Comtrade
    # where the material has an HS code. Units are never mixed: materials
    # without trade data are drawn as thin "no trade data" links.
    traded = any(p.get("tradeValueUsd") for m in mats for p in m["topProducers"])
    if not traded:
        links = [{"source": node(p["country"]), "target": node(m["name"]), "value": p["share"]}
                 for m in mats for p in m["topProducers"]]
        return {"nodes": nodes, "links": links, "unit": "% of supply"}
    links = []
    for m in mats:
        for p in m["topProducers"]:
            v = p.get("tradeValueUsd")
            link = {"source": node(p["country"]), "target": node(m["name"]), "share": p["share"],
                    "value": round(v / 1e6, 1) if v else 0}
            if not v:
                link["noTrade"] = True
            links.append(link)
    year = next((m["trade"]["year"] for m in mats if m.get("trade")), None)
    return {"nodes": nodes, "links": links, "unit": f"$M imported{f' in {year}' if year else ''}",
            "basis": "UN Comtrade, imports declared by China, USA, Japan, South Korea, Germany, Belgium, "
                     "Netherlands and India. Dashed = no trade data for that producer or material."}


def run(industry: str = "semiconductor") -> dict:
    seeded = read_dataset(industry, "kpis") or []
    companies = read_dataset(industry, "companies") or []
    news = read_dataset(industry, "news") or []
    health = read_dataset(industry, "financialHealth") or {}
    materials = read_dataset(industry, "materials") or []
    geo = read_dataset(industry, "geo") or []
    out = {
        "kpis": build_kpis(seeded, kpi_counts(
            companies, news, read_dataset(industry, "facilities") or [], materials,
            read_dataset(industry, "policies") or [], read_dataset(industry, "supplierEdges") or [],
            read_dataset(industry, "supplierProfiles") or [], geo)),
    }
    cr = build_compare_radar(companies, read_dataset(industry, "scores") or {})
    out["compareRadar"] = cr["series"]
    out["compareRadarInfo"] = {k: v for k, v in cr.items() if k != "series"}
    comp = next((x for x in cr["series"] if x["entity"] == "Sector Composite"), None)
    out["radar"] = comp["axes"] if comp else []
    if materials:
        out["sankey"] = build_material_sankey(materials)
        out["materialLanes"] = build_material_lanes(materials, read_dataset(industry, "facilities") or [], geo)
    # Merge a live market snapshot into the (otherwise curated) marketIntel so the
    # Market Intelligence page shows real quotes, not just static inventory data.
    snapshot = build_market_snapshot(companies)
    # Market intel holds only real data (#90): live quotes and days of inventory
    # from quarterly statements. Lead times and utilisation have no free source,
    # so they are empty and the page says so.
    inv = read_dataset(industry, "inventoryDays") or {}
    out["marketIntel"] = {"inventoryRatio": inv.get("quarters") or [], "inventorySource": inv.get("source"),
                          "inventoryMethod": inv.get("method"), "leadTimes": [], "utilization": [],
                          **({"marketSnapshot": snapshot} if snapshot else {})}
    return out
