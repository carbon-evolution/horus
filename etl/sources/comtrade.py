"""UN Comtrade public preview API -> real trade data, cached on disk.

Produces TWO datasets per industry:
  shipments — top bilateral export lanes (freight table)
  sankey    — origin country -> material -> destination flow with REAL USD
              volumes (link value = $B/yr), so the diagram can draw thickness
              proportional to trade and dependency shares per material.

Keyless preview endpoint; rate-limited, so responses cache to etl/cache/
(24h) and every call is throttled. Stale beats broken (see base.get_json).
"""
from sources.base import get_json
from real_loader import read_dataset

API = "https://comtradeapi.un.org/public/v1/preview/C/A/HS"

# Per-industry material map: label -> (HS code, dominant freight mode).
MATERIALS = {
    "semiconductor": {
        "Silicon": ("280461", "sea"),           # polysilicon >99.99%
        "Rare Earths": ("280530", "sea"),
        "Photoresist": ("370790", "air"),
        "Neon/Rare Gases": ("280429", "sea"),
    },
    "ai": {
        "Processors/GPUs": ("854231", "air"),
        "HBM/Memory": ("854232", "air"),
        "AI Servers": ("847150", "air"),
        "Storage Units": ("847170", "air"),
    },
    "battery": {
        "Lithium Carbonate": ("283691", "sea"),
        "Cobalt": ("810520", "sea"),
        "Graphite": ("250410", "sea"),
        "Nickel": ("750210", "sea"),
    },
}
# Reporter sets (max 8 for the preview API) — the plausible top exporters.
REPORTERS = {
    "semiconductor": "156,158,276,392,410,528,804,842",  # CN,TW,DE,JP,KR,NL,UA,US
    "ai": "156,158,392,410,458,528,704,842",             # CN,TW,JP,KR,MY,NL,VN,US
    "battery": "36,152,156,180,360,392,410,842",         # AU,CL,CN,DRC,ID,JP,KR,US
}
# Real sourcing shares per material: id -> (HS code, reporter codes).
# Verified against WITS (wits.worldbank.org), e.g. lithium carbonate HS 283691
# -> Chile is the top exporter. Only materials with a clean HS mapping are
# listed; specialty inputs with ambiguous codes (photoresist, gallium, HBM,
# CoWoS...) keep their curated USGS/Statista estimates.
MATERIAL_SOURCING = {
    # Semiconductor inputs have NO trustworthy trade mapping — verified vs
    # USGS/Statista production data 2026-07-08: polysilicon/tungsten trade
    # hides China (domestic consumption), 2846 mirrors count Myanmar→China
    # concentrate, palladium shows re-export hubs (France mines none), and
    # 280429 lumps helium (Qatar artifact). All stay curated USGS/Statista.
    "semiconductor": {},
    "ai": {},  # HBM/CoWoS/substrate/GPU shares are production splits, not trade flows
    "battery": {
        "lithium":   "283691",
        "cobalt":    "810520",
        # nickel needs the full chain: mattes/MHP 7501 + ferronickel/NPI
        # 720260 + refined 750210 — Indonesia exports NPI/matte, not class-1
        "nickel":    "750110,750120,750210,720260",
        "graphite":  "250410",
        "manganese": "260200",
    },
}
# Mirror panel: shares come from what major importers DECLARE as origin, so
# non-reporting exporters (e.g. DR Congo) still show up correctly.
IMPORTER_PANEL = "156,842,392,410,276,56,528,699"  # CN,US,JP,KR,DE,BE,NL,IN
CURATED_SOURCE = "Curated estimate (not yet verified against USGS)"

# Legacy freight lanes for the semiconductor table (chip trade, not materials).
CHIP_COMMODITY = {"8542": ("Integrated Circuits", "sea"), "8486": ("Semiconductor Machinery", "air")}
HIGH_RISK = {"China", "Taiwan"}

SHORT = {
    "Other Asia, nes": "Taiwan",
    "Rep. of Korea": "South Korea",
    "Dem. Rep. of the Congo": "DR Congo",
    "United States of America": "USA",
    "China, Hong Kong SAR": "Hong Kong",
    "Russian Federation": "Russia",
    "United Kingdom": "UK",
    "Netherlands (Kingdom of the)": "Netherlands",
    "Viet Nam": "Vietnam",
    "Dem. People's Rep. of Korea": "North Korea",
    "Bolivia (Plurinational State of)": "Bolivia",
    "United Rep. of Tanzania": "Tanzania",
    "Iran (Islamic Rep. of)": "Iran",
    "Lao People's Dem. Rep.": "Laos",
    "T\u00fcrkiye": "Turkey",
}


def _short(name: str) -> str:
    return SHORT.get(name, name)


def _rows(industry: str, code: str, reporters: str | None = None) -> list[dict]:
    data = get_json(
        API, f"comtrade_{industry}_{code}" + ("_src" if reporters else ""),
        params={"reporterCode": reporters or REPORTERS[industry], "period": "2024",
                "cmdCode": code, "flowCode": "X", "includeDesc": "true"},
        max_age_h=24, throttle_s=1.5,
    )
    return [r for r in data.get("data", [])
            if r.get("partnerDesc") not in (None, "World") and r.get("primaryValue")]


IMPORTER_NAMES = "China, USA, Japan, South Korea, Germany, Belgium, Netherlands, India"
# What a trade code measures when it is broader than the material (#112).
HS_SCOPE = {
    "811292": "HS 811292 also covers hafnium, indium, niobium and rhenium; gallium and germanium share it",
    "854232": "HS 854232 is all memory chips, not only HBM",
    "854231": "HS 854231 is all processors and controllers, not only GPUs",
    "280429": "HS 280429 is all rare gases other than argon, not only neon",
    "370790": "HS 370790 is photographic chemical preparations in general, not only photoresist",
    "280530": "HS 280530 is rare-earth metals only (not oxides or compounds)",
}
TRADE_YEAR = 2024


def _mirror_totals(code: str) -> dict[str, float]:
    """USD imported by the importer panel from each origin country (mirror data)."""
    data = get_json(
        API, f"comtrade_mirror_{code}",
        params={"reporterCode": IMPORTER_PANEL, "period": "2024", "cmdCode": code,
                "flowCode": "M", "includeDesc": "true"},
        max_age_h=24, throttle_s=1.5,
    )
    totals: dict[str, float] = {}
    for r in data.get("data", []):
        origin = r.get("partnerDesc")
        if origin in (None, "World") or not r.get("primaryValue"):
            continue
        c = _short(origin)
        totals[c] = totals.get(c, 0.0) + r["primaryValue"]
    return totals


def trade_values(producers: list[dict], totals: dict[str, float]) -> list[dict]:
    """Attach each producer's traded value (USD) from mirror totals (pure).
    A producer the panel bought nothing from gets None, not 0."""
    return [{**p, "tradeValueUsd": round(totals[p["country"]]) if totals.get(p.get("country")) else None}
            for p in producers]


def _producer_shares(industry: str, code: str) -> list[dict]:
    """Top origin countries of an HS code, % of tracked world imports (mirror
    data: importer-declared origins, robust to non-reporting exporters)."""
    totals = _mirror_totals(code)
    grand = sum(totals.values())
    if not grand:
        return []
    top = sorted(totals.items(), key=lambda kv: -kv[1])[:3]
    return [{"country": c, "share": max(1, round(v / grand * 100))} for c, v in top]


def _fmt_vol(val: float) -> str:
    return f"${val / 1e9:.1f}B/yr" if val >= 1e9 else f"${val / 1e6:.0f}M/yr"


def _lane(origin: str, dest: str, commodity: str, mode: str, val: float) -> dict:
    risky = origin in HIGH_RISK or dest in HIGH_RISK
    return {
        "lane": f"{origin} → {dest}", "origin": origin, "destination": dest,
        "mode": mode, "commodity": commodity, "volume": _fmt_vol(val),
        "tariff": "—", "risk": "high" if risky else "medium" if val >= 5e9 else "low",
    }


def run(industry: str = "semiconductor") -> dict:
    out: dict = {}

    # NOTE: the sourcing sankey is built in derive.py from the curated `materials`
    # dataset (Comtrade's broad HS categories misrepresent semiconductor specialty
    # inputs — e.g. HS 370790 shows German photographic-chemical re-exports, not
    # Japan-dominated photoresist). Comtrade here provides the real freight lanes.

    # Freight lanes. Semiconductor keeps the chip-trade lanes; ai/battery build
    # lanes from their material flows.
    lanes: list[dict] = []
    if industry == "semiconductor":
        for code, (name, mode) in CHIP_COMMODITY.items():
            rows = _rows(industry, code)
            rows.sort(key=lambda r: -r["primaryValue"])
            lanes += [_lane(_short(r["reporterDesc"]), _short(r["partnerDesc"]), name, mode, r["primaryValue"])
                      for r in rows[:6]]
    else:
        for mat, (code, mode) in MATERIALS[industry].items():
            rows = sorted(_rows(industry, code), key=lambda r: -r["primaryValue"])
            lanes += [_lane(_short(r["reporterDesc"]), _short(r["partnerDesc"]), mat, mode, r["primaryValue"])
                      for r in rows[:3]]
    if lanes:
        lanes.sort(key=lambda s: -float(s["volume"].strip("$").split("B")[0].split("M")[0])
                   * (1e9 if "B" in s["volume"] else 1e6))
        out["shipments"] = lanes[:10]

    # Replace curated producer shares with real Comtrade export shares where a
    # clean HS mapping exists; label everything with its provenance. derive.py
    # rebuilds the sankey + material lanes from these shares afterwards.
    materials = read_dataset(industry, "materials") or []
    touched = False
    for m in materials:
        code = MATERIAL_SOURCING.get(industry, {}).get(m.get("id"))
        if code:
            producers = _producer_shares(industry, code)
            if producers:
                m["topProducers"] = producers
                m["concentration"] = min(99, sum(p["share"] for p in producers))
                m["source"] = f"UN Comtrade 2024 trade flows · HS {code.replace(',', '/')} (WITS)"
                touched = True
                continue
        if not m.get("source") or str(m.get("source")).startswith("Industry estimates"):
            m["source"] = CURATED_SOURCE   # never verified against USGS / Statista
            touched = True
    # Traded value per producer for every material with an HS code, so the
    # sourcing diagram can draw band thickness by quantity traded (#112).
    from sources.wits_tariff import HS6
    for m in materials:
        code = MATERIAL_SOURCING.get(industry, {}).get(m.get("id")) or HS6.get(m.get("name", ""))
        if not code or not m.get("topProducers"):
            continue
        try:
            totals = _mirror_totals(code)
        except Exception:  # noqa: BLE001 - keep the material without trade values
            continue
        if totals:
            m["topProducers"] = trade_values(m["topProducers"], totals)
            m["trade"] = {"hs": code.replace(",", "/"), "year": TRADE_YEAR, "importers": IMPORTER_NAMES,
                          "source": "UN Comtrade (importer-declared origins)", "covers": HS_SCOPE.get(code)}
            touched = True
    if touched and materials:
        out["materials"] = materials

    return out
