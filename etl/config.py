import os
from pathlib import Path
import psycopg
import redis
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")



def require_env(name: str) -> str:
    """Return a required setting, or exit with a message that says how to fix it.

    There are no built-in connection defaults: the old ``scr:scr`` fallback was a
    usable credential (issue #61).
    """
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(
            f"{name} is not set. Copy .env.example to .env in the repo root and fill in "
            f"{name} (and POSTGRES_PASSWORD / REDIS_PASSWORD for docker compose)."
        )
    return value


DATABASE_URL = require_env("DATABASE_URL")
REDIS_URL = require_env("REDIS_URL")
CACHE_TTL = int(os.environ.get("CACHE_TTL", "86400"))

FIXTURES_DIR = ROOT / "etl" / "seeds" / "fixtures"
MIGRATIONS_DIR = ROOT / "etl" / "migrations"
CACHE_DIR = ROOT / "etl" / "cache"
SEEDS_DIR = ROOT / "etl" / "seeds"
PATENTSVIEW_API_KEY = os.environ.get("PATENTSVIEW_API_KEY")  # optional
DART_API_KEY = os.environ.get("DART_API_KEY")  # optional — OpenDART (Korea FSS)


def pg():
    """Return a new autocommit Postgres connection."""
    return psycopg.connect(DATABASE_URL, autocommit=True)


def rds():
    """Return a Redis client."""
    return redis.Redis.from_url(REDIS_URL, decode_responses=True)
