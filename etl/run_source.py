"""Run one source end-to-end: fetch -> upsert -> warm.
Usage: run_source.py <name> [industry]   (industry defaults to semiconductor)."""
import sys
import real_loader
import warm
from sources.base import redact
from sources import (yahoo, yahoo_facts, wikidata, patentsview, comtrade, gdelt, gdelt_relationships, company_news, sec,
                     sec_facts, sec_patents, quarterly, opendart, nvd, fedreg, holdings, deals, geo_wgi, thoth_posture, news_enrich, cyber,
                     risks, scores, supplier_intel, materials_intel, summary, derive, wits_tariff, census_trade, wto_qr, wto_eping, sec_edges, research, registry)

SOURCES = {m.__name__.rsplit(".", 1)[-1]: m
           for m in (yahoo, yahoo_facts, wikidata, patentsview, comtrade, gdelt, gdelt_relationships, company_news, sec,
                     sec_facts, sec_patents, quarterly, opendart, nvd, fedreg, holdings, deals, geo_wgi, thoth_posture, news_enrich, cyber,
                     risks, scores, supplier_intel, materials_intel, summary, derive, wits_tariff, census_trade, wto_qr, wto_eping, sec_edges, research, registry)}


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else ""
    industry = sys.argv[2] if len(sys.argv) > 2 else "semiconductor"
    mod = SOURCES.get(name)
    if not mod:
        print(f"usage: run_source.py <{'|'.join(SOURCES)}> [industry]")
        return 2
    try:
        loaded = real_loader.run_source(mod, industry)
    except Exception as exc:  # noqa: BLE001 — a traceback would print request URLs, keys included
        print(f"{name}[{industry}] failed: {redact(f'{type(exc).__name__}: {exc}')}")
        return 1
    warmed = warm.run()
    print(f"{name}[{industry}]: upserted {loaded}, warmed {warmed} keys")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
