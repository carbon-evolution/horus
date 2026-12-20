"""Write fetched dataset payloads into industry_dataset (same upsert as seeds)."""
from psycopg.types.json import Jsonb
from config import pg
from sources import base

UPSERT = """
insert into industry_dataset (industry, dataset, payload)
values (%s, %s, %s)
on conflict (industry, dataset)
do update set payload = excluded.payload, updated_at = now()
"""
# Several sources may use one feed: it answered if any of them got an answer.
FEED = """
insert into feed_sync (feed, synced_at, answered) values (%s, to_timestamp(%s), %s)
on conflict (feed) do update set
  synced_at = greatest(feed_sync.synced_at, excluded.synced_at),
  answered = feed_sync.answered or excluded.answered
"""


def upsert_datasets(industry: str, datasets: dict) -> list[str]:
    with pg() as conn:
        for name, payload in datasets.items():
            conn.execute(UPSERT, (industry, name, Jsonb(payload)))
    return sorted(datasets.keys())


def run_source(mod, industry: str) -> list[str]:
    """Run one source and store its datasets, and which feeds answered it, even if it failed."""
    base.feeds.clear()
    try:
        return upsert_datasets(industry, mod.run(industry))
    finally:
        with pg() as conn:
            for feed, (ok, at) in base.feeds.items():
                conn.execute(FEED, (feed, at, ok))


def start_ingest() -> None:
    """Every feed has to answer again in this ingest."""
    with pg() as conn:
        conn.execute("update feed_sync set answered = false")


def read_dataset(industry: str, dataset: str):
    """Current payload (seeded or previously fetched) — for read-modify-write patches."""
    with pg() as conn:
        row = conn.execute(
            "select payload from industry_dataset where industry=%s and dataset=%s",
            (industry, dataset),
        ).fetchone()
    return row[0] if row else None
