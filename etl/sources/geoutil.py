"""Shared geography helpers for the scoring/risk stages. Wikidata HQ strings are
bare cities ('Seoul', 'California') and ai/battery have no companyMeta at all, so
we can't derive a company's country from meta reliably. This authoritative
id->country map (+ a country tension baseline) lets geopolitical scoring work for
every tracked company across all three industries."""

# Company id -> HQ country (country names align with the geo datasets where possible).
COUNTRY_BY_ID = {
    # semiconductor
    "nvidia": "USA", "tsmc": "Taiwan", "samsung": "South Korea", "asml": "Netherlands",
    "intel": "USA", "skhynix": "South Korea", "qualcomm": "USA", "micron": "USA",
    "ti": "USA", "infineon": "Germany", "broadcom": "USA", "amd": "USA", "amat": "USA",
    "lam": "USA", "tel": "Japan", "arm": "United Kingdom", "mediatek": "Taiwan",
    "kla": "USA", "nxp": "Netherlands", "adi": "USA",
    # ai
    "microsoft": "USA", "alphabet": "USA", "amazon": "USA", "meta": "USA", "openai": "USA",
    "alibaba": "China", "palantir": "USA", "anthropic": "USA", "databricks": "USA",
    "xai": "USA", "perplexity": "USA", "scaleai": "USA", "midjourney": "USA",
    "cerebras": "USA", "mistral": "France", "cohere": "Canada", "abridge": "USA",
    "huggingface": "USA", "runway": "USA", "deepseek": "China",
    # battery
    "catl": "China", "byd": "China", "tesla": "USA", "lges": "South Korea",
    "panasonic": "Japan", "samsungsdi": "South Korea", "skon": "South Korea",
    "calb": "China", "eve": "China", "gotion": "China", "toshiba": "Japan",
    "clarios": "USA", "svolt": "China", "aesc": "Japan", "sunwoda": "China",
    "lishen": "China", "northvolt": "Sweden", "exide": "India", "quantumscape": "USA",
    "gsyuasa": "Japan",
}

def geo_index(read=None) -> dict[str, dict]:
    """Country -> WGI-scored geo row, across all industries (#92). Only rows with
    a sourced instability value count; nothing is assumed for other countries."""
    if read is None:
        from real_loader import read_dataset as read
    out = {}
    for ind in ("semiconductor", "ai", "battery"):
        for g in read(ind, "geo") or []:
            if g.get("country") and g.get("tension") is not None and g.get("tensionSource"):
                out.setdefault(g["country"], g)
    return out


ALIASES = {"United Kingdom": "UK", "United States": "USA"}


def instability(country: str, idx: dict[str, dict]) -> int | None:
    g = idx.get(country) or idx.get(ALIASES.get(country, ""))
    return int(g["tension"]) if g else None


def country_for(cid: str) -> str:
    return COUNTRY_BY_ID.get(cid, "")


def country_tension(cid: str, idx: dict[str, dict]) -> tuple[str, int | None]:
    """(HQ country, WGI political instability or None)."""
    country = COUNTRY_BY_ID.get(cid, "")
    return country, (instability(country, idx) if country else None)


def company_geo(cid: str, facilities: list[dict], idx: dict[str, dict]) -> tuple[int | None, dict]:
    """Geopolitical exposure = mean WGI instability over the company's mapped
    sites plus its HQ (pure). None when no country has a score."""
    countries = [f.get("country") for f in facilities if f.get("companyId") == cid and f.get("country")]
    hq = COUNTRY_BY_ID.get(cid)
    if hq and hq not in countries:
        countries.append(hq)
    vals = [(c, instability(c, idx)) for c in countries]
    scored = [v for _, v in vals if v is not None]
    if not scored:
        return None, {"note": "no scored country", "countries": sorted(set(countries))}
    by: dict[str, int] = {}
    for c, v in vals:
        if v is not None:
            by[c] = v
    return round(sum(scored) / len(scored)), {"sites": len(scored), "byCountry": by,
                                               "source": "World Bank WGI political stability (100 - score)"}


_IDX: dict | None = None


def political(country: str) -> int | None:
    """WGI instability for a country, from the stored geo rows (loaded once;
    empty when the database is unavailable, e.g. in unit tests)."""
    global _IDX
    if _IDX is None:
        try:
            _IDX = geo_index()
        except Exception:
            _IDX = {}
    return instability(country, _IDX)
