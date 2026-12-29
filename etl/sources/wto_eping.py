"""Product-regulation notices filed with the WTO, via ePing (#106).

WTO members must notify draft technical regulations (TBT) and food / plant
safety rules (SPS); we keep TBT only, since SPS does not cover our products before adopting them. ePing (api.wto.org/eping, key
WTO_API_KEY) lets us search those notices by HS code. Per industry we search
the products and materials we track, last 12 months, one call per code
(several codes in one call undercounts), and keep each notice once. Nothing
is scored: the notice says what the member plans, and the comment deadline
says whether trading partners can still respond."""
import html
import json
import logging
import os
import re
import time
from datetime import date, timedelta

from config import CACHE_DIR
from sources import base
from sources.base import record

log = logging.getLogger(__name__)

FEED = "epingalert.org"  # name in feed_sync
API = "https://api.wto.org/eping/notifications/search"
LINK = "https://epingalert.org/en/Search?viewData={symbol}"
SOURCE = "WTO ePing (TBT/SPS notifications)"
HS = {  # HS codes searched per industry (prefix match in ePing)
    "semiconductor": ["854231", "854232", "8541", "8486", "280461", "811292", "280530"],
    "ai": ["847150", "847330", "854231", "854232", "8517"],
    "battery": ["8507", "283691", "282520", "810520", "750210", "250410", "260200"],
}
MAX_ROWS = 40


def _text(s: str | None) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s or "")).split())


def _day(s: str | None) -> str | None:
    return s[:10] if s else None


def normalize(item: dict, searched: str) -> dict:
    symbol = (item.get("documentSymbol") or "").strip()
    codes = sorted({re.sub(r"\D", "", c.get("code") or "") for c in item.get("hsCodes") or []} - {""})
    return {
        "id": str(item.get("id")), "symbol": symbol, "member": item.get("notifyingMember") or "—",
        "area": item.get("area") or "", "type": item.get("notificationType") or "",
        "date": _day(item.get("distributionDate")), "commentDeadline": _day(item.get("commentDeadlineDate")),
        "entryIntoForce": _day(item.get("proposedEntryIntoForceDate")),
        "title": _text(item.get("title"))[:200], "summary": _text(item.get("description"))[:320],
        "products": _text(item.get("productsFreeText"))[:160], "hsCodes": codes[:6], "matched": searched,
        "url": LINK.format(symbol=symbol) if symbol else None,
    }


def relevant(item: dict, hs: str) -> bool:
    """Technical regulations (TBT) whose listed HS codes really cover hs.
    ePing's HS search is loose (it returned veterinary SPS notices for chip
    codes), so we check the notice's own codes (pure)."""
    if item.get("area") != "TBT":
        return False
    codes = {re.sub(r"\D", "", c.get("code") or "") for c in item.get("hsCodes") or []}
    return any(c and (c.startswith(hs) or (len(c) >= 4 and hs.startswith(c))) for c in codes)


def merge(batches: list[tuple[str, list[dict]]]) -> list[dict]:
    """One row per relevant notice, newest first (pure)."""
    seen = {}
    for code, items in batches:
        for it in items:
            if it.get("id") is not None and str(it["id"]) not in seen and relevant(it, code):
                seen[str(it["id"])] = normalize(it, code)
    return sorted(seen.values(), key=lambda r: r["date"] or "", reverse=True)[:MAX_ROWS]


def fetch(hs: str, since: str, http=None) -> list[dict]:
    path = CACHE_DIR / f"wto_eping_{hs}_{since}.json"
    if path.exists() and time.time() - path.stat().st_mtime < 86400:
        record(FEED, True, path.stat().st_mtime)
        return json.loads(path.read_text())
    http = http or base
    key = os.environ.get("WTO_API_KEY", "")
    items, page = [], 1
    while page <= 3:
        time.sleep(0.2)
        r = http.get(API, params={"language": 1, "hs": hs, "distributionDateFrom": since, "page": page, "pageSize": 50},
                     headers={"Ocp-Apim-Subscription-Key": key}, timeout=60)
        r.raise_for_status()
        j = r.json()
        items += j.get("items") or []
        if page * 50 >= (j.get("totalCount") or 0):
            break
        page += 1
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(items))
    record(FEED, True)
    return items


def run(industry: str = "semiconductor", today: date | None = None) -> dict:
    if not os.environ.get("WTO_API_KEY"):
        log.info("WTO_API_KEY not set; skipping")
        return {}
    since = ((today or date.today()) - timedelta(days=365)).isoformat()
    batches = []
    for hs in HS.get(industry, HS["semiconductor"]):
        try:
            batches.append((hs, fetch(hs, since)))
        except Exception as e:  # noqa: BLE001 - one code failing must not drop the rest
            log.warning("ePing %s: %s", hs, e)
            record(FEED, False)
    rows = merge(batches)
    return {"regNotices": rows} if rows else {}
