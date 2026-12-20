import os
import sys
from pathlib import Path

# Make etl modules importable as top-level (config, seed_loader, ...).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Redirect the whole test session to an ISOLATED database before config is
# imported, so `fresh_db`'s truncate can never wipe the dev data the app reads.
# Derives `<db>_test` from DATABASE_URL and creates it once if missing.
import psycopg  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

# Same source of settings as config.py, read first so the redirect below sees it.
load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")
_base = os.environ.get("DATABASE_URL", "").strip()
if not _base:
    raise SystemExit("DATABASE_URL is not set: set it in .env or the environment to run the ETL tests.")
if not _base.endswith("_test"):
    _admin = _base.rsplit("/", 1)[0] + "/postgres"
    _test_db = _base.rsplit("/", 1)[-1] + "_test"
    try:
        with psycopg.connect(_admin, autocommit=True) as _c:
            if not _c.execute("select 1 from pg_database where datname=%s", (_test_db,)).fetchone():
                _c.execute(f'create database "{_test_db}"')
    except Exception as exc:
        # Never fall back to the base database: fresh_db truncates its tables.
        raise SystemExit(f"could not create the test database {_test_db!r}: {exc}") from exc
    os.environ["DATABASE_URL"] = _base.rsplit("/", 1)[0] + "/" + _test_db

# Same for Redis: warm.run() in the tests would otherwise copy the test
# database's fixtures over the live scr:* keys the app reads (#110). Use
# logical database 15 on the same server.
TEST_REDIS_DB = 15
_redis = os.environ.get("REDIS_URL", "").strip()
if _redis:
    from urllib.parse import urlsplit, urlunsplit  # noqa: E402
    _u = urlsplit(_redis)
    os.environ["REDIS_URL"] = urlunsplit((_u.scheme, _u.netloc, f"/{TEST_REDIS_DB}", _u.query, _u.fragment))

import pytest  # noqa: E402
import migrate  # noqa: E402
from config import pg  # noqa: E402


@pytest.fixture
def fresh_db():
    """Ensure schema exists and both tables are empty before each test."""
    migrate.run()
    with pg() as conn:
        conn.execute("truncate industry_dataset")
        conn.execute("truncate company")
        conn.execute("truncate feed_sync")
    yield
