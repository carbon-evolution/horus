"""GDELT Cloud (gdeltcloud.com) Stories API -> news items (#72).

Optional and keyed: set GDELT_CLOUD_API_KEY in .env. One industry-wide story
search per industry (the `search` parameter has no OR operator, so per-company
queries would cost one call each), cached for 24 h. Each story is credited to
the tracked company its title names, else the first tracked company in GDELT
Cloud's own entity links; stories naming none are dropped.

The free plan grants 200 query units (QU) once, and a 100-story search costs 4.
A local ledger adds up the `x-quota-cost` header of every call and refuses to
call once GDELT_CLOUD_QU_BUDGET (default 150) is reached; an access-denied or
quota answer also stops further calls. The key is sent only as a header and is
never logged or included in an error."""
import json
import logging
import os
import re
import time
from datetime import datetime, timezone

import requests

from config import CACHE_DIR
from sources.base import UA, ago

log = logging.getLogger(__name__)

API = "https://gdeltcloud.com/api/v2/stories"
LIMIT = 100          # 4 QU per call at 100 stories
MAX_AGE_H = 24.0
DEFAULT_BUDGET = 150
LEDGER = "gdelt_cloud_ledger.json"
# One semantic search phrase per industry (no boolean OR in the API).
QUERIES = {
    "semiconductor": "semiconductor chip companies",
    "ai": "artificial intelligence companies",
    "battery": "battery and electric vehicle makers",
}
HIGH = re.compile(r"restrict|export control|ban|sanction|tension|halt|shortage|lawsuit|smuggl|indict", re.I)
MED = re.compile(r"delay|concern|probe|tariff|risk|cut|drop|penalt", re.I)


class Unavailable(RuntimeError):
    """No key, budget spent, or the service refused: fall back to another source."""


def _key() -> str | None:
    return (os.environ.get("GDELT_CLOUD_API_KEY") or "").strip() or None


def _budget() -> int:
    try:
        return int(os.environ.get("GDELT_CLOUD_QU_BUDGET", DEFAULT_BUDGET))
    except ValueError:
        return DEFAULT_BUDGET


def _ledger_path():
    CACHE_DIR.mkdir(exist_ok=True)
    return CACHE_DIR / LEDGER


def read_ledger() -> dict:
    p = _ledger_path()
    if p.exists():
        try:
            return json.loads(p.read_text())
        except ValueError:
            pass
    return {"used": 0, "calls": 0, "blocked": None}


def _write_ledger(led: dict) -> None:
    _ledger_path().write_text(json.dumps(led))


def _http_get(params: dict, key: str):
    return requests.get(API, params=params, timeout=60,
                        headers={**UA, "Authorization": f"Bearer {key}"})


def fetch_stories(industry: str, http_get=_http_get) -> list[dict]:
    """Stories for one industry: from the 24 h cache, else one paid call."""
    cache = CACHE_DIR / f"gdelt_cloud_{industry}.json"
    if cache.exists() and time.time() - cache.stat().st_mtime < MAX_AGE_H * 3600:
        return json.loads(cache.read_text())
    key = _key()
    if not key:
        raise Unavailable("GDELT_CLOUD_API_KEY not set")
    led = read_ledger()
    if led.get("blocked"):
        raise Unavailable(f"stopped earlier: {led['blocked']}")
    cost = LIMIT // 25  # expected cost, checked before spending
    if led["used"] + cost > _budget():
        raise Unavailable(f"QU budget reached ({led['used']}/{_budget()})")
    params = {"search": QUERIES.get(industry, f"{industry} companies"),
              "days": 3, "limit": LIMIT}
    try:
        resp = http_get(params, key)
    except requests.RequestException as err:
        raise Unavailable(f"request failed: {type(err).__name__}") from None
    charged = int(resp.headers.get("x-quota-cost") or 0)
    led["used"] += charged
    led["calls"] += 1
    if resp.status_code in (401, 402, 403, 429):
        try:
            code = resp.json().get("code") or resp.status_code
        except ValueError:
            code = resp.status_code
        if resp.status_code != 429:
            led["blocked"] = f"HTTP {resp.status_code} {code}"
        _write_ledger(led)
        raise Unavailable(f"HTTP {resp.status_code} {code}")
    _write_ledger(led)
    if not resp.ok:
        raise Unavailable(f"HTTP {resp.status_code}")
    data = resp.json().get("data") or []
    cache.write_text(json.dumps(data))
    return data


def _names(name: str, text: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(name.lower()) + r"(?![a-z0-9])", text) is not None


def _epoch(story: dict) -> float | None:
    for k in ("processed_at", "story_date"):
        v = story.get(k)
        if v:
            try:
                dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            except ValueError:
                continue
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.timestamp()
    return None


def normalize_story(story: dict, ents: list[dict], now_epoch: float | None = None) -> dict | None:
    title = (story.get("title") or "").strip()
    epoch = _epoch(story)
    if not title or epoch is None:
        return None
    low = title.lower()
    company = next((e["name"] for e in ents if _names(e["name"], low)), None)
    if not company:
        refs = " | ".join((r.get("name") or "").lower() for r in story.get("entity_refs") or [])
        company = next((e["name"] for e in ents if _names(e["name"], refs)), None)
    if not company:
        return None
    impact = "high" if HIGH.search(title) else "medium" if MED.search(title) else "low"
    arts = story.get("top_articles") or []
    return {
        "id": "n0",
        "company": company,
        "headline": title[:140],
        "impact": impact,
        "impactLabel": f"Market Impact: {impact.capitalize()}",
        "ago": ago(epoch, now_epoch),
        "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch)),
        "provider": f"GDELT Cloud · {arts[0]['domain']}" if arts and arts[0].get("domain") else "GDELT Cloud",
    }


def news(ents: list[dict], industry: str, per_company: int = 5, limit: int = 30,
         fetch=fetch_stories) -> list[dict]:
    """Credited, deduplicated stories, at most `per_company` each, newest first."""
    picked, seen, per = [], set(), {}
    for s in fetch(industry):
        n = normalize_story(s, ents)
        if not n or n["headline"].lower() in seen or per.get(n["company"], 0) >= per_company:
            continue
        seen.add(n["headline"].lower())
        per[n["company"]] = per.get(n["company"], 0) + 1
        picked.append(n)
    picked.sort(key=lambda n: n["date"], reverse=True)
    out = picked[:limit]
    for k, n in enumerate(out, 1):
        n["id"] = f"n{k}"
    return out
