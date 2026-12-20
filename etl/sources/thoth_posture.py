"""Cyber incident record per company from THOTH evidence (#92).

Input: cache/thoth_incidents.json, written by scripts/export_thoth.py from the
THOTH cyber-news tracker (headlines, links and tags in 49 languages). Only
companies with a `thoth` watchlist id in their seed are covered.

A headline counts as an incident about the company when it names an incident
(breach, leak, hacked, ransomware, intrusion... in English, Korean, Chinese
and Japanese), is not about defence (certification, prevention, audits,
investment) and is not a multi-topic news round-up. Incident headlines less
than CLUSTER_GAP days apart form one incident; an incident needs at least two
headlines, a ransomware leak-site claim or an official incident filing
(Taiwan MOPS, SEC 8-K, Korea DART).

Points (last 365 days) are summed, then score = 100 x (1 - e^(-points/50)), 0-100, higher = worse:
  each incident   15 + 5 x log2(headlines), cap 40   (coverage ~ impact)
                  +20 if ransomware or an operational shutdown is reported
                  x0.5 when it ended more than 90 days ago
  leak-site claims  15 each (unverified by nature), cap 30
  incident filings  20 each, cap 40
"""
import json
import re
from datetime import date

import entities
from config import CACHE_DIR
from sources.base import record

FILE = CACHE_DIR / "thoth_incidents.json"
INCIDENT = re.compile(
    r"breach|leak|hack(ed|ers?)\b|ransomware|cyber-?attack|intrusion|stolen|exposed|compromis|data theft|extort|"
    r"유출|해킹|랜섬웨어|사이버\s?공격|침해|탈취|뚫|"
    r"外洩|洩漏|洩密|遭駭|駭客|勒索|入侵|網攻|攻擊|"
    r"漏えい|漏洩|流出|不正アクセス|サイバー攻撃|ランサム", re.I)
DEFENCE = re.compile(
    r"certif|strengthen|bolster|invest|partners? with|launch|protect|prevent|defen[cs]e|"
    r"how to|tips|best practice|webinar|stock|shares|buy\b|roundup|round-up|weekly|threat intelligence report|"
    r"인증|강화|대응\s?중|점검|투자|공급|수혜|방어|차단|보안체계|만전|긴장|주목|경계령|막는다|막아|예방|보호|경쟁력|높이|이슈종합|뉴스\]|"
    r"認證|強化|備戰|防駭|投資|股票|怎麼|早報|晚報|懶人包|"
    r"強化|対策|認証|まとめ", re.I)
SEVERE = re.compile(r"ransom|랜섬|勒索|ランサム|shut ?down|halt|셧다운|멈|가동\s?중단|停工|停產|停止|操業停止", re.I)
CLUSTER_GAP = 14
SATURATION = 50
LEAK = re.compile(r"ransomwarelive")
FILING = re.compile(r"mops|edgar|dart")
RECENT_DAYS = 90


def is_incident(row: dict) -> bool:
    text = " ".join(x for x in (row.get("title"), row.get("title_en")) if x)
    if LEAK.search(row.get("source_id") or "") or FILING.search(row.get("source_id") or ""):
        return True
    return bool(INCIDENT.search(text)) and not DEFENCE.search(text)


def incidents(rows: list[dict]) -> list[dict]:
    """Cluster incident rows into incidents (pure)."""
    hits = sorted((r for r in rows if is_incident(r)), key=lambda r: r["date"][:10])
    groups: list[list[dict]] = []
    for r in hits:
        d = date.fromisoformat(r["date"][:10])
        if groups and (d - date.fromisoformat(groups[-1][-1]["date"][:10])).days <= CLUSTER_GAP:
            groups[-1].append(r)
        else:
            groups.append([r])
    out = []
    for g in groups:
        sids = [r.get("source_id") or "" for r in g]
        leak = sum(1 for x in sids if LEAK.search(x))
        filing = sum(1 for x in sids if FILING.search(x))
        if len(g) < 2 and not leak and not filing:
            continue
        text = " ".join((r.get("title") or "") + " " + (r.get("title_en") or "") for r in g)
        # headline sample: the most-covered wording first, one per day
        seen, sample = set(), []
        for r in sorted(g, key=lambda r: r["date"], reverse=True):
            if r["date"][:10] in seen:
                continue
            seen.add(r["date"][:10])
            sample.append({"date": r["date"][:10], "title": r.get("title_en") or r.get("title"),
                           "original": r.get("title") if r.get("title_en") else None,
                           "url": r.get("url"), "source": r.get("publisher") or r.get("source_id")})
        out.append({"start": g[0]["date"][:10], "end": g[-1]["date"][:10], "headlines": len(g),
                    "leak": leak, "filing": filing, "severe": bool(SEVERE.search(text)), "sample": sample[:3]})
    return sorted(out, key=lambda i: i["end"], reverse=True)


def score(incs: list[dict], today: date) -> int:
    import math
    pts = 0.0
    for i in incs:
        p = min(40.0, 15 + 5 * math.log2(max(1, i["headlines"]))) + (20 if i["severe"] else 0)
        if (today - date.fromisoformat(i["end"])).days > RECENT_DAYS:
            p *= 0.5
        pts += p
    leaks = sum(i["leak"] for i in incs)
    filings = sum(i["filing"] for i in incs)
    raw = pts + min(30, leaks * 15) + min(40, filings * 20)
    return int(round(100 * (1 - math.exp(-raw / SATURATION))))   # diminishing: many incidents -> near 100


def run(industry: str = "semiconductor", path=None, today: date | None = None) -> dict:
    f = path or FILE
    if not f.exists():
        return {}                      # no export yet: leave the dataset untouched
    snap = json.loads(f.read_text())
    record("thoth", True, f.stat().st_mtime)
    by: dict[str, list[dict]] = {}
    for r in snap.get("rows") or []:
        by.setdefault(r.get("entity"), []).append(r)
    out = {}
    for e in entities.load(industry):
        tid = e.get("thoth")
        if not tid:
            continue
        incs = incidents(by.get(tid, []))
        t = today or date.today()
        rec = {"score": score(incs, t), "incidentCount": len(incs),
               "leakClaims": sum(i["leak"] for i in incs), "filings": sum(i["filing"] for i in incs),
               "incidents": incs[:6]}
        out[e["id"]] = {**rec, "thothId": tid, "exportedAt": snap.get("exportedAt"),
                        "source": "THOTH cyber-news tracker (news in 49 languages, ransomware.live claims, MOPS/SEC/DART filings)"}
    return {"cyberPosture": out}
