"""GDELT 2.0 DOC API -> news dataset (latest English articles per company).

Fallback (#70): GDELT rate-limits per host (HTTP 429, "one request every 5 seconds")
and can refuse even single requests for a while. When it fails or yields nothing
attributable, the news comes from Yahoo Finance's per-ticker news instead, in the
same item shape, so news_enrich scores it and the UI renders it unchanged."""
import calendar
import logging
import re
import time
from datetime import datetime
import entities
from sources import gdelt_cloud
from sources.base import get_json, ago

log = logging.getLogger(__name__)

API = "https://api.gdeltproject.org/api/v2/doc/doc"
HIGH = re.compile(r"restrict|export control|ban|sanction|tension|halt|shortage|lawsuit", re.I)
MED = re.compile(r"delay|concern|probe|tariff|risk|cut|drop", re.I)


def _epoch(seendate: str) -> float:
    return calendar.timegm(time.strptime(seendate, "%Y%m%dT%H%M%SZ"))


def normalize_article(art: dict, company: str, idx: int, now_epoch: float | None = None) -> dict:
    title = art["title"].strip()
    impact = _impact(title)
    return {
        "id": f"n{idx}",
        "company": company,
        "headline": title[:140],
        "impact": impact,
        "impactLabel": f"Market Impact: {impact.capitalize()}",
        "ago": ago(_epoch(art["seendate"]), now_epoch),
        # ISO date so the UI can derive the relative time live (ago goes stale)
        "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_epoch(art["seendate"]))),
        "provider": art.get("domain") or "GDELT",
        "url": art.get("url"),
    }


def _impact(title: str) -> str:
    return "high" if HIGH.search(title) else "medium" if MED.search(title) else "low"


def _yahoo_epoch(item: dict) -> float | None:
    """Publish time of a yfinance news item, in either feed shape: the newer
    {"content": {"pubDate": "2026-12-15T01:02:03Z", ...}} or the older flat
    {"providerPublishTime": 1765760523, ...}."""
    c = item.get("content") or item
    if c.get("pubDate"):
        try:
            return datetime.fromisoformat(str(c["pubDate"]).replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    t = c.get("providerPublishTime")
    return float(t) if isinstance(t, (int, float)) else None


def normalize_yahoo_item(item: dict, company: str, idx: int, now_epoch: float | None = None) -> dict | None:
    """yfinance news item -> news item (same shape as normalize_article), or None."""
    c = item.get("content") or item
    title = (c.get("title") or "").strip()
    epoch = _yahoo_epoch(item)
    if not title or epoch is None:
        return None
    provider = c.get("provider")
    provider = provider.get("displayName") if isinstance(provider, dict) else c.get("publisher")
    impact = _impact(title)
    return {
        "id": f"n{idx}",
        "company": company,
        "headline": title[:140],
        "impact": impact,
        "impactLabel": f"Market Impact: {impact.capitalize()}",
        "ago": ago(epoch, now_epoch),
        "date": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch)),
        "provider": provider or "Yahoo Finance",
        "url": _yahoo_url(c),
    }


def _yahoo_url(c: dict) -> str | None:
    """Article link from either yfinance feed shape."""
    for k in ("canonicalUrl", "clickThroughUrl"):
        v = c.get(k)
        if isinstance(v, dict) and v.get("url"):
            return v["url"]
    return c.get("link")


def _names(name: str, headline_lower: str) -> bool:
    """Whole-word, case-insensitive match of a company name in a headline
    ("AMD" must not match "Samdisk"; "NVIDIA" matches "Nvidia's")."""
    return re.search(r"(?<![a-z0-9])" + re.escape(name.lower()) + r"(?![a-z0-9])", headline_lower) is not None


def _yahoo_fetch(ticker: str) -> list[dict]:
    import yfinance as yf  # lazy: only the fallback needs it
    return yf.Ticker(ticker).get_news(count=10) or []


def yahoo_news(ents: list[dict], per_company: int = 4, limit: int = 30,
               fetch=_yahoo_fetch, pause_s: float = 0.5) -> list[dict]:
    """Latest headlines from the news feed of every tracked company that has a ticker.
    A ticker's feed also carries market-wide stories, so each headline is attributed
    to the tracked company it names (first match, as for GDELT) and dropped if it
    names none. Deduplicated by headline, at most `per_company` per company (so one
    busy company can't fill the feed), newest first, ids renumbered n1..nN."""
    picked: list[tuple[float, dict]] = []
    seen: set[str] = set()
    per: dict[str, int] = {}
    for i, e in enumerate(ents):
        if not e.get("ticker"):
            continue
        if i and pause_s:
            time.sleep(pause_s)
        try:
            raw = fetch(e["ticker"])
        except Exception as err:  # one ticker failing must not drop the rest
            log.warning("yahoo news %s failed: %s", e["ticker"], err)
            continue
        for item in raw:
            norm = normalize_yahoo_item(item, e["name"], 0)
            if not norm:
                continue
            key = norm["headline"].lower()
            named = next((x["name"] for x in ents if _names(x["name"], key)), None)
            if not named or key in seen or per.get(named, 0) >= per_company:
                continue
            seen.add(key)
            per[named] = per.get(named, 0) + 1
            norm["company"] = named
            picked.append((_yahoo_epoch(item) or 0.0, norm))
    picked.sort(key=lambda p: p[0], reverse=True)
    out = [it for _, it in picked[:limit]]
    for k, it in enumerate(out, 1):
        it["id"] = f"n{k}"
    return out


def _gdelt_news(ents: list[dict], industry: str) -> list[dict]:
    """One combined OR query (GDELT 429s on rapid consecutive calls); each
    article is attributed to the first company whose name appears in its title."""
    # GDELT rejects quoted single words ("phrase too short") — quote only multi-word names.
    terms = [f'"{e["name"]}"' if " " in e["name"] else e["name"] for e in ents]
    query = "(" + " OR ".join(terms) + ") sourcelang:english"
    data = get_json(
        API, f"gdelt_{industry}",
        params={"query": query, "mode": "ArtList", "format": "json",
                "maxrecords": 75, "timespan": "3d", "sort": "DateDesc"},
        max_age_h=3, throttle_s=5.0,
    )
    items, idx, seen = [], 1, set()
    for art in data.get("articles", []) or []:
        title = (art.get("title") or "").strip()
        key = title.lower()
        if not title or key in seen or not art.get("seendate"):
            continue
        company = next((e["name"] for e in ents if e["name"].lower() in key), None)
        if not company:
            continue
        seen.add(key)
        items.append(normalize_article(art, company, idx))
        idx += 1
    return items[:30]


MIN_ITEMS = 10  # top up from the next source when one yields fewer than this


def run(industry: str = "semiconductor", gdelt=_gdelt_news, yahoo=yahoo_news,
        cloud=gdelt_cloud.news) -> dict:
    """GDELT Cloud (keyed, budgeted, #72), then the public GDELT DOC API, then
    Yahoo Finance per-ticker news (#70). Sources are tried in order until at
    least MIN_ITEMS headlines are collected (deduplicated, newest first, at most
    30). Raises only if all give nothing, so the runner keeps the previous news
    rather than writing an empty feed."""
    ents = entities.load(industry)
    items, seen, reasons = [], set(), []
    for name, src in (("gdelt-cloud", lambda: cloud(ents, industry)),
                      ("gdelt", lambda: gdelt(ents, industry)),
                      ("yahoo", lambda: yahoo(ents))):
        try:
            got = src()
        except Exception as err:
            reasons.append(f"{name}: {str(err)[:160]}")
            log.warning("news %s: %s unavailable (%s)", industry, name, str(err)[:160])
            continue
        new = [it for it in got if it["headline"].lower() not in seen]
        seen.update(it["headline"].lower() for it in new)
        items += new
        log.info("news %s: %d items from %s", industry, len(new), name)
        if not got:
            reasons.append(f"{name}: no attributable articles")
        if len(items) >= MIN_ITEMS:
            break
    if not items:
        raise RuntimeError("no news: " + "; ".join(reasons))
    items.sort(key=lambda it: it.get("date") or "", reverse=True)
    items = items[:30]
    for k, it in enumerate(items, 1):
        it["id"] = f"n{k}"
    return {"news": items}
