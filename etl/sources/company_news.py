"""Per-company news -> companyNews {company_id: [news items]} (#80).

The industry `news` feed holds ~30 headlines for the whole industry (a few per
company). This source gives each company page its own feed:

- every tracked company with a ticker: its Yahoo Finance news (free), keeping
  only headlines that name the company or a seed alias (a ticker feed also
  carries market-wide stories);
- companies with `deep: true` in their seed: also a 30-day GDELT Cloud story
  search for the company (4 QU through the shared budget, cached 7 days),
  keeping stories whose title or entity links name the company;
- private companies (no ticker) and listed companies whose Yahoo feed is thin
  (fewer than THIN items): a 30-day search on the free GDELT DOC API (#88),
  keeping headlines that name the company and, for ambiguous names, also
  match the seed's `newsContext` pattern. The seed's `newsQuery` overrides the
  search string. (Google News RSS is not used: its feed terms allow personal,
  non-commercial use only.)

Items have the industry-news shape plus `url`, deduplicated by headline, newest
first, scored by news_enrich, at most MAX_PER_COMPANY each. A company whose
fetch fails keeps its previous items."""
import logging
import re
import time

import entities
from real_loader import read_dataset
from sources import china_filings, gdelt_cloud
from sources.base import get_json
from sources.gdelt import API as DOC_API, _epoch as _doc_epoch, _yahoo_epoch, normalize_article, normalize_yahoo_item
from sources.news_enrich import enrich_item

log = logging.getLogger(__name__)

MAX_PER_COMPANY = 40
DEEP_DAYS = 30
DEEP_CACHE_H = 7 * 24
THIN = 5            # a Yahoo feed with fewer items is topped up from GDELT DOC
DOC_DAYS = 30
DOC_CACHE_H = 12
DOC_THROTTLE_S = 5.5  # GDELT DOC allows one request every 5 seconds
DOC_RETRY_S = 20
DOC_BUDGET_S = 120  # GDELT DOC time per run; companies not reached keep their items until the next run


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


def doc_query(e: dict) -> str:
    """GDELT DOC query: the seed's newsQuery, else the names OR-ed (quoted
    only when multi-word: GDELT rejects quoted single words)."""
    if e.get("newsQuery"):
        q = e["newsQuery"]
    else:
        terms = [f'"{n}"' if " " in n else n for n in _names(e)]
        q = terms[0] if len(terms) == 1 else "(" + " OR ".join(terms) + ")"
    return f"{q} sourcelang:english"


def doc_keep(e: dict, title: str) -> bool:
    """The title names the company; for ambiguous names (seed newsContext) with
    its exact capitalisation and an industry word; never a newsExclude phrase."""
    if not _mentions(_names(e), title):
        return False
    if e.get("newsExclude") and re.search(e["newsExclude"], title, re.I):
        return False
    ctx = e.get("newsContext")
    if not ctx:
        return True
    exact = any(re.search(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])", title) for n in _names(e))
    return exact and bool(re.search(ctx, title, re.I))


def doc_items(e: dict, fetch=None) -> list[tuple[float, dict]]:
    params = {"query": doc_query(e), "mode": "ArtList", "format": "json", "maxrecords": 75,
              "timespan": f"{DOC_DAYS}d", "sort": "DateDesc"}
    get = fetch or (lambda p: get_json(DOC_API, f"gdeltdoc_company_{e['id']}", params=p,
                                       max_age_h=DOC_CACHE_H, throttle_s=DOC_THROTTLE_S))
    try:
        data = get(params)
    except Exception:              # rate-limited (a text reply): wait once, retry
        time.sleep(DOC_RETRY_S)
        data = get(params)
    out = []
    for art in (data or {}).get("articles") or []:
        title = (art.get("title") or "").strip()
        if not title or not art.get("seendate") or not doc_keep(e, title):
            continue
        out.append((_doc_epoch(art["seendate"]), normalize_article(art, e["name"], 0)))
    return out


HN = "https://hn.algolia.com/api/v1/search_by_date"
HN_DAYS = 90


def hn_items(e: dict, fetch=None) -> list[tuple[float, dict]]:
    """Hacker News stories (free Algolia API) whose title names the company
    (and matches newsContext, if set). The link is the story's own article."""
    since = int(time.time()) - HN_DAYS * 86400
    params = {"query": f'"{e["name"]}"', "tags": "story", "hitsPerPage": 50,
              "numericFilters": f"created_at_i>{since},points>2"}
    data = (fetch or (lambda p: get_json(HN, f"hn_company_{e['id']}", params=p, max_age_h=12, throttle_s=0.5)))(params)
    out = []
    for h in (data or {}).get("hits") or []:
        title = (h.get("title") or "").strip()
        epoch = h.get("created_at_i")
        if not title or not epoch or not doc_keep(e, title):
            continue
        url = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
        dom = re.sub(r"^www\.", "", re.sub(r"^https?://([^/]+).*", r"\1", url))
        out.append((float(epoch), {
            "id": "n0", "company": e["name"], "headline": title[:140], "impact": "low",
            "impactLabel": "Market Impact: Low", "ago": "",
            "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch)),
            "provider": f"{dom} via Hacker News", "url": url}))
    return out


def china_items(e: dict) -> list[tuple[float, dict]]:
    return china_filings.news_items(e, china_filings.since_days(DOC_DAYS * 6))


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


def run(industry: str = "semiconductor", yahoo=yahoo_items, deep=deep_items, doc=doc_items,
        hn=hn_items, china=china_items, previous=None, pause_s: float = 0.4) -> dict:
    ents = entities.load(industry)
    names = [e["name"] for e in ents]
    prev = previous if previous is not None else (read_dataset(industry, "companyNews") or {})
    out: dict[str, list[dict]] = dict(prev)
    doc_deadline = time.monotonic() + DOC_BUDGET_S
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
        if china_filings.listing(e):
            try:
                groups.append(china(e))
                ok = True
            except Exception as err:
                log.warning("company news %s: exchange announcements failed: %s", e["name"], str(err)[:120])
        if sum(len(g) for g in groups) < THIN:
            try:
                groups.append(hn(e))
                ok = True
            except Exception as err:
                log.warning("company news %s: Hacker News failed: %s", e["name"], str(err)[:120])
        if sum(len(g) for g in groups) < THIN and time.monotonic() < doc_deadline:
            try:
                groups.append(doc(e))
                ok = True
            except Exception as err:  # GDELT DOC rate-limits; keep previous items
                log.warning("company news %s: GDELT DOC failed: %s", e["name"], str(err)[:120])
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
