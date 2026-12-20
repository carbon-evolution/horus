"""Prefect flow: dump fixtures -> migrate -> seed load -> entity sync ->
real fetchers (each isolated) -> derived KPIs -> warm redis.

Run locally with: `python flows.py`  (or `make ingest`).
Seeds always load first, so a failing fetcher leaves the fixture row in place.
"""
import subprocess
from pathlib import Path
from prefect import flow, task, get_run_logger

import migrate
import seed_loader
import warm
import entities
import real_loader
from sources.base import redact
from sources import (yahoo, yahoo_facts, wikidata, patentsview, comtrade, gdelt, gdelt_relationships, company_news, sec,
                     sec_facts, sec_patents, quarterly, opendart, nvd, fedreg, holdings, deals, geo_wgi, thoth_posture, news_enrich, cyber,
                     risks, scores, supplier_intel, materials_intel, summary, derive, wits_tariff, census_trade, wto_qr, wto_eping, sec_edges, research, registry)

ROOT = Path(__file__).resolve().parent.parent
INDUSTRIES = ["semiconductor", "ai", "battery"]
# Order matters: wikidata/derive read companies (yahoo), yahoo reads patents,
# nvd appends CVE alerts onto the `alerts` stream that sec.py writes first.
# Semiconductor is the fully-instrumented universe; ai/battery run the subset
# that generalises cleanly (yahoo merges real onto curated, sec/fedreg are
# US-gov, gdelt is name-based). patentsview stays semi-only (key-gated); wikidata runs for every industry
# since #82 (verified QIDs, facts only) — was semi-only (
# would overwrite curated private meta); comtrade runs for ALL industries since
# 2026-07-07 (per-industry HS material maps -> real sankey + shipments).
def sources_for(industry: str):
    # Intelligence stages run after their inputs and before derive: news_enrich
    # (needs news) -> cyber (needs enriched news) -> risks (needs cyber/policies/
    # geo/edges) -> scores (needs cyber/esg/geo/edges) -> summary (needs scores/risks).
    common_tail = [news_enrich, cyber, risks, scores, supplier_intel, materials_intel, summary]
    if industry == "semiconductor":
        return [patentsview, yahoo, wikidata, comtrade, gdelt, gdelt_relationships, company_news, sec, sec_facts, sec_patents, yahoo_facts, quarterly,
                opendart, nvd, fedreg, holdings, deals, geo_wgi, thoth_posture, *common_tail, derive, wits_tariff, census_trade, wto_qr, wto_eping, sec_edges, research]
    return [yahoo, wikidata, comtrade, gdelt, gdelt_relationships, company_news, sec, sec_facts, sec_patents, yahoo_facts, quarterly, opendart, fedreg, holdings, deals, geo_wgi, thoth_posture, *common_tail, derive, wits_tariff, census_trade, wto_qr, wto_eping, sec_edges, research]


@task(retries=1, retry_delay_seconds=2)
def dump_fixtures():
    subprocess.run(["npm", "run", "dump:fixtures"], cwd=ROOT, check=True)


@task(retries=2, retry_delay_seconds=2)
def apply_migrations():
    return migrate.run()


@task(retries=2, retry_delay_seconds=2)
def load_seeds():
    return seed_loader.run()


@task(retries=1, retry_delay_seconds=2)
def sync_entities():
    return entities.sync_company_table()


@task
def fetch_all() -> dict:
    """Run each industry's applicable sources; a failure only skips that
    source's datasets (per-source isolation)."""
    log = get_run_logger()
    status: dict = {}
    real_loader.start_ingest()
    for industry in INDUSTRIES:
        entities.sync_company_table(industry)
        for mod in sources_for(industry):
            name = mod.__name__.rsplit(".", 1)[-1]
            key = f"{industry}.{name}"
            try:
                status[key] = real_loader.run_source(mod, industry)
                log.info("source %s -> %s", key, status[key])
            except Exception as exc:  # noqa: BLE001 — isolation is the point
                status[key] = f"SKIPPED: {redact(exc)}"
                log.warning("source %s skipped: %s", key, redact(exc))
    try:  # data-source registry from dataset timestamps (#98), after every source ran
        status["_global.registry"] = real_loader.upsert_datasets("_global", registry.run("_global"))
    except Exception as exc:  # noqa: BLE001
        status["_global.registry"] = f"SKIPPED: {redact(exc)}"
    return status


@task(retries=2, retry_delay_seconds=2)
def warm_cache():
    return warm.run()


@flow(name="scr-ingest")
def ingest():
    dump_fixtures()
    apply_migrations()
    load_seeds()
    sync_entities()
    fetch_all()
    warm_cache()


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        # Long-running scheduler: daily ingest at 07:00 local. Ctrl-C to stop.
        ingest.serve(name="scr-ingest-daily", cron="0 7 * * *")
    else:
        ingest()
