"""Data-source registry for the Data Sources page, computed from the database (#98).

Each source names the feed it reads (see base.record). Status: healthy when the
feed answered in the latest ingest and its data is at most twice the source's
cadence old, degraded when older, offline when it did not answer, pending when a
required key is not configured. Curated references are listed as such, with no
sync time. Sample data never counts as a sync (#129)."""
import os
from datetime import datetime, timezone

import config  # noqa: F401  (loads .env)
from config import pg

# (name, provides, cadence hours, feed, key env var or None, kind)
SOURCES = [
    ("Yahoo Finance", "Quotes, market caps, TTM financials", 24, "finance.yahoo.com", None, "feed"),
    ("SEC EDGAR", "US filings: 8-K/10-K/10-Q events, XBRL financials, deals, company-stated patent counts", 24, "data.sec.gov", None, "feed"),
    ("Korea DART", "Korean filings and quarterly statements", 24, "opendart.fss.or.kr", "DART_API_KEY", "feed"),
    ("Eastmoney announcements", "China A-share / HK filing index: deals and company news", 24, "np-anotice-stock.eastmoney.com", None, "feed"),
    ("UN Comtrade", "Bilateral trade lanes; producer shares for mapped HS codes", 24 * 30, "comtradeapi.un.org", None, "feed"),
    ("World Bank WITS (TRAINS)", "Applied MFN import tariffs on trade routes", 24 * 30, "wits.worldbank.org", None, "feed"),
    ("US Census Bureau (foreign trade)", "Monthly US goods trade with each key country", 24 * 7, "www.census.gov", None, "feed"),
    ("WTO Quantitative Restrictions", "Export restrictions notified by each material's top producers", 24 * 7, "qr.wto.org", "WTO_API_KEY", "feed"),
    ("WTO ePing", "Product regulations notified by WTO members", 24, "epingalert.org", "WTO_API_KEY", "feed"),
    ("GDELT DOC", "Global news by company", 24, "api.gdeltproject.org", None, "feed"),
    ("GDELT Cloud", "Supplier / customer links stated in SEC filings", 24 * 7, "gdeltcloud.com", "GDELT_CLOUD_API_KEY", "feed"),
    ("Hacker News (Algolia)", "Tech-press news for private AI companies", 24, "hn.algolia.com", None, "feed"),
    ("NIST NVD + CISA KEV", "High-severity CVEs and exploited vulnerabilities per vendor", 24, "services.nvd.nist.gov", None, "feed"),
    ("THOTH cyber-news tracker", "Cyber incidents, ransomware leak claims and filings per company (local export)", 24 * 7, "thoth", None, "feed"),
    ("US Federal Register", "Export-control and CHIPS rules", 24, "www.federalregister.gov", None, "feed"),
    ("World Bank WGI", "Political stability per country", 24 * 30, "api.worldbank.org", None, "feed"),
    ("INFORM Risk Index (EC JRC)", "Natural-hazard exposure per country (supplier profiles)", 24 * 30, "drmkc.jrc.ec.europa.eu", None, "feed"),
    ("Wikidata", "Company metadata: CEO, HQ, founded", 24 * 7, "query.wikidata.org", None, "feed"),
    ("USPTO PatentsView", "Patent grants per assignee", 24 * 7, "search.patentsview.org", "PATENTSVIEW_API_KEY", "feed"),
    ("Curated reference", "Facility locations, buyer-supplier links, chokepoints, material prices and producer shares not covered by Comtrade", None, None, None, "curated"),
]


def _ago(ts: datetime, now: datetime) -> str:
    h = (now - ts).total_seconds() / 3600
    return f"{max(1, round(h * 60))}m ago" if h < 1 else f"{round(h)}h ago" if h < 48 else f"{round(h / 24)}d ago"


def _cadence(h: int | None) -> str:
    return "Static" if h is None else "Daily" if h <= 24 else "Weekly" if h <= 24 * 7 else "Monthly"


def build(feeds: dict[str, tuple[datetime | None, bool]], env: dict, now: datetime) -> list[dict]:
    """feeds: feed -> (when its newest data was fetched, answered in the latest ingest). Pure."""
    out = []
    for name, provides, cad, feed, key, kind in SOURCES:
        row = {"name": name, "provides": provides, "cadence": _cadence(cad), "free": True, "kind": kind}
        if kind == "curated":
            out.append({**row, "lastSync": "—", "status": "curated"})
            continue
        if key and not env.get(key):
            out.append({**row, "lastSync": "—", "status": "pending", "note": f"{key} not configured"})
            continue
        ts, answered = feeds.get(feed, (None, False))
        if not (ts and answered):  # say when it last worked, if it ever did
            out.append({**row, "lastSync": _ago(ts, now) if ts else "—", "status": "offline"})
            continue
        stale = (now - ts).total_seconds() > 2 * cad * 3600
        out.append({**row, "lastSync": _ago(ts, now), "lastSyncAt": ts.isoformat(timespec="minutes"),
                    "status": "degraded" if stale else "healthy"})
    return out


def run(industry: str = "_global") -> dict:
    with pg() as conn:
        feeds = {f: (t, ok) for f, t, ok in conn.execute("select feed, synced_at, answered from feed_sync").fetchall()}
    env = {k: os.environ.get(k, "") for k in {s[4] for s in SOURCES if s[4]}}
    return {"sources": build(feeds, env, datetime.now(timezone.utc))}
