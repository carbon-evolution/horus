"""Per-company cyber exposure from NVD CVEs + CISA KEV + breach news.
Deterministic score (NOT a commercial rating). Vendor keyword per company from
sources.nvd.VENDORS; breaches pulled from the enriched `news` (category
cyber-attack). Per-source isolation: on any fetch error the company simply gets
a low/empty cyber record rather than failing the run."""
from datetime import datetime, timedelta, timezone
import entities
from real_loader import read_dataset
from sources.base import get_json
from sources.nvd import VENDORS, _score as cvss_of

NVD = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
WINDOW_DAYS = 120  # NVD rejects pubStartDate..pubEndDate ranges over 120 days (#92)
BANDS = [(80, "F"), (65, "D"), (50, "C"), (30, "B"), (0, "A")]


def band_for(score: int) -> str:
    for threshold, letter in BANDS:
        if score >= threshold:
            return letter
    return "A"


def score_from_counts(cve_count: int, kev_count: int, breach_count: int) -> int:
    """0-100 exposure. KEV (actively exploited) and breaches weigh heaviest."""
    raw = min(45, cve_count * 3) + min(35, kev_count * 12) + min(20, breach_count * 10)
    return int(min(100, raw))


# Company id -> NVD keyword for its products (#92). Companies without a product
# vendor name in NVD (equipment makers, private model labs, cell makers) are
# left out and get no cyber score rather than a zero.
CYBER_VENDOR = {
    "nvidia": "nvidia", "intel": "intel", "amd": "amd", "qualcomm": "qualcomm", "broadcom": "broadcom",
    "mediatek": "mediatek", "nxp": "nxp", "ti": "texas instruments", "infineon": "infineon",
    "micron": "micron", "samsung": "samsung", "microsoft": "microsoft", "alphabet": "google",
    "amazon": "amazon", "meta": "facebook", "alibaba": "alibaba", "palantir": "palantir",
    "openai": "openai", "huggingface": "hugging face", "databricks": "databricks", "tesla": "tesla",
    "panasonic": "panasonic", "toshiba": "toshiba", "byd": "byd", "adi": "analog devices",
}


def _vendor_for(cid: str) -> str | None:
    return CYBER_VENDOR.get(cid)


def run(industry: str = "semiconductor") -> dict:
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=WINDOW_DAYS)
    fmt = "%Y-%m-%dT%H:%M:%S.000"
    try:
        kev = get_json(KEV, "cisa_kev", max_age_h=24)
        kev_ids = {v["cveID"] for v in kev.get("vulnerabilities", [])}
    except Exception:
        kev_ids = set()
    news = read_dataset(industry, "news") or []
    posture = read_dataset(industry, "cyberPosture") or {}   # THOTH incident record (#92)
    out: dict[str, dict] = {}
    for e in entities.load(industry):
        vendor = _vendor_for(e["id"])
        recent, kev_hits, checked = [], [], False
        if vendor:
            try:
                data = get_json(NVD, f"cyber_{vendor.replace(' ', '_')}",
                                params={"keywordSearch": vendor, "pubStartDate": start.strftime(fmt),
                                        "pubEndDate": end.strftime(fmt), "resultsPerPage": 40,
                                        "cvssV3Severity": "HIGH"}, max_age_h=24, throttle_s=6.5)
                checked = isinstance(data, dict) and "vulnerabilities" in data
            except Exception:
                data = {}
            for v in data.get("vulnerabilities", [])[:40]:
                cve = v.get("cve", {})
                cid = cve.get("id", "")
                recent.append({"id": cid, "cvss": cvss_of(cve), "vendor": vendor})
                if cid in kev_ids:
                    kev_hits.append({"id": cid, "name": vendor})
        breaches = [{"title": n.get("headline", n.get("title", "")), "date": n.get("ago", "")}
                    for n in news if n.get("category") == "cyber-attack"
                    and e["name"] in (n.get("relatedCompanies") or [])][:5]
        # No product CVE check and no breach report: unknown, not zero (#92).
        product = score_from_counts(len(recent), len(kev_hits), len(breaches)) if (checked or breaches) else None
        incident = (posture.get(e["id"]) or {}).get("score")
        parts = [v for v in (product, incident) if v is not None]
        score = max(parts) if parts else None   # the worse of product exposure and incident record
        out[e["id"]] = {"score": score, "band": band_for(score) if score is not None else None,
                        "vendor": vendor, "checked": checked, "productExposure": product, "incidentScore": incident,
                        "method": "higher of NVD product exposure and THOTH incident record, where available",
                        "note": None if score is not None else ("NVD query failed" if vendor else "no product vendor in NVD"),
                        "recentCves": recent[:8], "kevHits": kev_hits[:5], "breaches": breaches}
    return {"cyber": out}
