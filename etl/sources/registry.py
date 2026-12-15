"""Data-source registry for the Data Sources page, computed from the database (#98).

Each source lists the datasets it writes. Last sync = the newest updated_at of
those datasets across industries; status: healthy when that is within twice the
source's cadence, degraded when older, offline when the datasets are missing or
empty, pending when a required key is not configured. Curated references are
listed as such, with no sync time. Replaces the hard-coded mock list."""
import os
from datetime import datetime, timezone

import config  # noqa: F401  (loads .env)
from config import pg

# (name, provides, cadence hours, datasets, key env var or None, kind)
SOURCES = [
    ("Yahoo Finance", "Quotes, market caps, TTM financials", 24, ["financials", "financialsTTM"], None, "feed"),
    ("SEC EDGAR", "US filings: 8-K/10-K/10-Q events, XBRL financials, deals, company-stated patent counts", 24, ["filings", "financialHistory", "deals", "patents"], None, "feed"),
    ("Korea DART", "Korean filings and quarterly statements", 24, ["filings"], "DART_API_KEY", "feed"),
    ("Eastmoney announcements", "China A-share / HK filing index: deals and company news", 24, ["deals", "companyNews"], None, "feed"),
    ("UN Comtrade", "Bilateral trade lanes; producer shares for mapped HS codes", 24 * 30, ["shipments"], None, "feed"),
    ("World Bank WITS (TRAINS)", "Applied MFN import tariffs on trade routes", 24 * 30, ["shipments", "materialLanes"], None, "feed"),
    ("US Census Bureau (foreign trade)", "Monthly US goods trade with each key country", 24 * 7, ["usTrade"], None, "feed"),
    ("WTO Quantitative Restrictions", "Export restrictions notified by each material's top producers", 24 * 7, ["materials"], "WTO_API_KEY", "feed"),
    ("WTO ePing", "Product regulations notified by WTO members", 24, ["regNotices"], "WTO_API_KEY", "feed"),
    ("GDELT DOC", "Global news by company", 24, ["news", "companyNews"], None, "feed"),
    ("GDELT Cloud", "Supplier / customer links stated in SEC filings", 24 * 7, ["filingRelationships"], "GDELT_CLOUD_API_KEY", "feed"),
    ("Hacker News (Algolia)", "Tech-press news for private AI companies", 24, ["companyNews"], None, "feed"),
    ("NIST NVD + CISA KEV", "High-severity CVEs and exploited vulnerabilities per vendor", 24, ["cyber"], None, "feed"),
    ("THOTH cyber-news tracker", "Cyber incidents, ransomware leak claims and filings per company (local export)", 24 * 7, ["cyberPosture"], None, "feed"),
    ("US Federal Register", "Export-control and CHIPS rules", 24, ["policies"], None, "feed"),
    ("World Bank WGI", "Political stability per country", 24 * 30, ["geo"], None, "feed"),
    ("INFORM Risk Index (EC JRC)", "Natural-hazard exposure per country (supplier profiles)", 24 * 30, ["supplierProfiles"], None, "feed"),
    ("Wikidata", "Company metadata: CEO, HQ, founded", 24 * 7, ["companyMeta"], None, "feed"),
    ("USPTO PatentsView", "Patent grants per assignee", 24 * 7, ["patents"], "PATENTSVIEW_API_KEY", "feed"),
    ("Curated reference", "Facility locations, buyer-supplier links, chokepoints, material prices and producer shares not covered by Comtrade", None, [], None, "curated"),
]


def _ago(ts: datetime, now: datetime) -> str:
    h = (now - ts).total_seconds() / 3600
    return f"{max(1, round(h * 60))}m ago" if h < 1 else f"{round(h)}h ago" if h < 48 else f"{round(h / 24)}d ago"


def _cadence(h: int | None) -> str:
    return "Static" if h is None else "Daily" if h <= 24 else "Weekly" if h <= 24 * 7 else "Monthly"


def build(updated: dict[str, tuple[datetime, bool]], env: dict, now: datetime) -> list[dict]:
    """updated: dataset -> (newest updated_at, any non-empty payload). Pure."""
    out = []
    for name, provides, cad, datasets, key, kind in SOURCES:
        row = {"name": name, "provides": provides, "cadence": _cadence(cad), "free": True, "kind": kind}
        if kind == "curated":
            out.append({**row, "lastSync": "—", "status": "curated"})
            continue
        if key and not env.get(key):
            out.append({**row, "lastSync": "—", "status": "pending", "note": f"{key} not configured"})
            continue
        seen = [updated[d] for d in datasets if d in updated and updated[d][1]]
        if not seen:
            out.append({**row, "lastSync": "—", "status": "offline"})
            continue
        ts = max(t for t, _ in seen)
        stale = (now - ts).total_seconds() > 2 * cad * 3600
        out.append({**row, "lastSync": _ago(ts, now), "lastSyncAt": ts.isoformat(timespec="minutes"),
                    "status": "degraded" if stale else "healthy"})
    return out


def run(industry: str = "_global") -> dict:
    with pg() as conn:
        rows = conn.execute(
            "select dataset, max(updated_at), bool_or(payload not in ('[]'::jsonb, '{}'::jsonb, 'null'::jsonb)) "
            "from industry_dataset group by dataset").fetchall()
    updated = {d: (t if t.tzinfo else t.replace(tzinfo=timezone.utc), bool(ne)) for d, t, ne in rows}
    env = {k: os.environ.get(k, "") for k in {s[4] for s in SOURCES if s[4]}}
    return {"sources": build(updated, env, datetime.now(timezone.utc))}
