"""Run one source end-to-end: fetch -> upsert -> later stages that add to its data -> warm.
Usage: run_source.py <name> [industry]   (industry defaults to semiconductor)."""
import sys
import real_loader
import warm
from flows import sources_for
from sources.base import redact
from sources import (yahoo, yahoo_facts, wikidata, patentsview, comtrade, gdelt, gdelt_relationships, company_news, sec,
                     sec_facts, sec_patents, quarterly, opendart, nvd, fedreg, holdings, deals, geo_wgi, thoth_posture, news_enrich, cyber,
                     risks, scores, supplier_intel, materials_intel, summary, derive, wits_tariff, census_trade, wto_qr, wto_eping, sec_edges, research, registry)

SOURCES = {m.__name__.rsplit(".", 1)[-1]: m
           for m in (yahoo, yahoo_facts, wikidata, patentsview, comtrade, gdelt, gdelt_relationships, company_news, sec,
                     sec_facts, sec_patents, quarterly, opendart, nvd, fedreg, holdings, deals, geo_wgi, thoth_posture, news_enrich, cyber,
                     risks, scores, supplier_intel, materials_intel, summary, derive, wits_tariff, census_trade, wto_qr, wto_eping, sec_edges, research, registry)}

# Stages of the full ingest that add to what a source writes. Running the source alone
# replaces those datasets, so these run again after it, in the order of the full ingest (#135).
LATER = {
    "yahoo": {"quarterly", "derive", "wits_tariff", "research"},
    "derive": {"wits_tariff"},
    "comtrade": {"materials_intel", "derive", "wits_tariff", "wto_qr"},
    "gdelt": {"news_enrich"},
    "sec": {"opendart", "nvd"},
    "sec_facts": {"yahoo_facts"},
    "patentsview": {"sec_patents", "research"},
}


def _run(mod, industry: str) -> bool:
    name = mod.__name__.rsplit(".", 1)[-1]
    try:
        loaded = real_loader.run_source(mod, industry)
    except Exception as exc:  # noqa: BLE001 — a traceback would print request URLs, keys included
        print(f"{name}[{industry}] failed: {redact(f'{type(exc).__name__}: {exc}')}")
        return False
    print(f"{name}[{industry}]: upserted {loaded}")
    return True


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    industry = sys.argv[2] if len(sys.argv) > 2 else "semiconductor"
    mod = SOURCES.get(name)
    if not mod:
        print(f"usage: run_source.py <{'|'.join(SOURCES)}> [industry]")
        return 2
    if not _run(mod, industry):
        return 1
    later = [m for m in sources_for(industry) if m.__name__.rsplit(".", 1)[-1] in LATER.get(name, ())]
    ok = [_run(m, industry) for m in later]  # one failing does not stop the others
    print(f"warmed {warm.run()} keys")
    return 0 if all(ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
