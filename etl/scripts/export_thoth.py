"""Export cyber-incident evidence for Horus companies from THOTH (#92).

THOTH (~/Downloads/Opencode/daily_news) keeps its Postgres on an internal
Docker network with no host port, so this reads it through `docker exec`
and writes a JSON snapshot that sources/thoth_posture.py turns into scores.
Only headline, link, date, source and tags are exported (THOTH stores no
article text). Run when THOTH's database container is up:

    etl/.venv/bin/python etl/scripts/export_thoth.py

Writes etl/cache/thoth_incidents.json (ignored by git, like other caches)."""
import json
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "cache" / "thoth_incidents.json"
CONTAINER = "cybernews-postgres-1"
DAYS = 365


def thoth_ids() -> list[str]:
    ids = set()
    for ind in ("semiconductor", "ai", "battery"):
        for c in yaml.safe_load((ROOT / "seeds" / f"{ind}.yaml").read_text())["companies"]:
            if c.get("thoth"):
                ids.add(str(c["thoth"]))
    return sorted(ids)


def query(ids: list[str]) -> str:
    for i in ids:  # ids go into SQL text: allow only watchlist-id characters
        if not all(ch.isalnum() or ch == "-" for ch in i):
            raise ValueError(f"bad THOTH id: {i!r}")
    arr = ",".join(f"'{i}'" for i in ids)
    return (
        "SELECT coalesce(json_agg(row_to_json(t)), '[]') FROM ("
        " SELECT e AS entity, a.published_at::date AS date, a.title, a.title_en, a.url, a.source_id,"
        "  a.publisher, a.country, a.categories, a.severity, a.actors"
        f" FROM articles a, unnest(a.entities) e WHERE e IN ({arr})"
        f" AND a.published_at > now() - interval '{DAYS} days'"
        " AND (a.categories && ARRAY['breach','ransomware','cyberattack']::text[]"
        "      OR a.source_id ~ 'ransomwarelive|mops|edgar|dart')"
        " ORDER BY e, a.published_at DESC) t")


def main() -> int:
    ids = thoth_ids()
    sql = query(ids)
    cmd = ["docker", "exec", CONTAINER, "sh", "-c",
           'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -v ON_ERROR_STOP=1 -c "$0"', sql]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        print("THOTH export failed (is the cybernews postgres container running?):", res.stderr.strip()[:300])
        return 1
    rows = json.loads(res.stdout or "[]")
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps({"exportedAt": time.strftime("%Y-%m-%d"), "days": DAYS, "entities": ids,
                               "rows": rows}, ensure_ascii=False))
    print(f"exported {len(rows)} rows for {len(ids)} companies -> {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
