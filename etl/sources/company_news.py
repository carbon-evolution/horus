"""Per-company news -> companyNews {company_id: [news items]} (#80).

The industry `news` feed holds ~30 headlines for the whole industry (a few per
company). This source gives each company page its own feed:

- every tracked company with a ticker: its Yahoo Finance news (free), keeping
  only headlines that name the company or a seed alias (a ticker feed also
  carries market-wide stories);
- companies with `deep: true` in their seed: also a 30-day GDELT Cloud story
  search for the company (4 QU through the shared budget, cached 7 days),
  keeping stories whose title or entity links name the company.

Items have the industry-news shape plus `url`, deduplicated by headline, newest
first, scored by news_enrich, at most MAX_PER_COMPANY each. A company whose
fetch fails keeps its previous items."""
import logging
import re
import time

import entities
from real_loader import read_dataset
from sources import gdelt_cloud
from sources.gdelt import _yahoo_epoch, normalize_yahoo_item
from sources.news_enrich import enrich_item

log = logging.getLogger(__name__)

MAX_PER_COMPANY = 40
DEEP_DAYS = 30
DEEP_CACHE_H = 7 * 24


def _names(e: dict) -> list[str]:
    return [e["name"], *(e.get("aliases") or [])]


def _mentions(names: list[str], text: str) -> bool:
    low = text.lower()
    return any(re.search(r"(?<![a-z0-9])" + re.escape(n.lower()) + r"(?![a-z0-9])", low) for n in names)


def _yahoo_fetch(ticker: str) -> list[dict]:
    import yfinance as yf  # lazy
    return yf.Ticker(ticker).get_news(count=40) or []


def yahoo_items(e: dict, fetch=_yahoo_fetch) -> list[tuple[float, dict]]:
    out = []
    for raw in fetch(e["ticker"]):
        n = normalize_yahoo_item(raw, e["name"], 0)
        if n and _mentions(_names(e), n["headline"]):
            out.append((_yahoo_epoch(raw) or 0.0, n))
    return out


def deep_items(e: dict, http_get=None) -> list[tuple[float, dict]]:
    kw = {"http_get": http_get} if http_get else {}
    body = gdelt_cloud.paid_get(gdelt_cloud.API, {"search": e["name"], "days": DEEP_DAYS, "limit": 100},
                                f"gdelt_cloud_company_{e['id']}", DEEP_CACHE_H, 4, **kw)
    stories = body if isinstance(body, list) else (body.get("data") or [])
    out = []
    for s in stories:
        refs = " | ".join((r.get("name") or "") for r in s.get("entity_refs") or [])
        if not _mentions(_names(e), f"{s.get('title') or ''} | {refs}"):
            continue
        n = gdelt_cloud.normalize_story(s, [e])
        if n:
            out.append((gdelt_cloud._epoch(s) or 0.0, n))
    return out


def merge(groups: list[list[tuple[float, dict]]], names: list[str]) -> list[dict]:
    seen, picked = set(), []
    for epoch, item in sorted((p for g in groups for p in g), key=lambda p: -p[0]):
        key = item["headline"].lower()
        if key in seen:
            continue
        seen.add(key)
        picked.append(enrich_item(item, names))
        if len(picked) >= MAX_PER_COMPANY:
            break
    for k, it in enumerate(picked, 1):
        it["id"] = f"c{k}"
    return picked


def run(industry: str = "semiconductor", yahoo=yahoo_items, deep=deep_items,
        previous=None, pause_s: float = 0.4) -> dict:
    ents = entities.load(industry)
    names = [e["name"] for e in ents]
    prev = previous if previous is not None else (read_dataset(industry, "companyNews") or {})
    out: dict[str, list[dict]] = dict(prev)
    for i, e in enumerate(ents):
        groups, ok = [], False
        if e.get("ticker"):
            if i and pause_s:
                time.sleep(pause_s)
            try:
                groups.append(yahoo(e))
                ok = True
            except Exception as err:  # one ticker failing must not drop the rest
                log.warning("company news %s: yahoo failed: %s", e["name"], str(err)[:120])
        if e.get("deep"):
            try:
                groups.append(deep(e))
                ok = True
            except gdelt_cloud.Unavailable as err:
                log.warning("company news %s: GDELT Cloud unavailable: %s", e["name"], err)
        if ok:
            items = merge(groups, names)
            if items or e["id"] not in out:
                out[e["id"]] = items
    log.info("company news %s: %d companies, %d items", industry, sum(1 for v in out.values() if v),
             sum(len(v) for v in out.values()))
    return {"companyNews": out}
