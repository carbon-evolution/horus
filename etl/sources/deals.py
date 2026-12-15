"""Deals & partnerships from evidence (#86), last 12 months, per company.

Each deal has a date, a type, the parties, a value only when stated, a
description, its source and a link. `evidence` says how strong it is:
  "filing" - the company's own regulatory filing:
             SEC 8-K Items 1.01 / 1.02 / 2.01 (text read from the filing),
             Korea OpenDART major-event reports (structured stake deals, and the
             classified disclosures already in `filings`), and partner /
             material-agreement links found in SEC filings (filingRelationships);
  "news"   - a headline that states a deal ("X to acquire Y", "partners with",
             "signs … agreement", "joint venture", "merger", "invests $N in").
Nothing is curated or estimated: the old hand-written rows are gone."""
import html
import json
import re
import time
from datetime import date, timedelta

import entities
from config import CACHE_DIR, DART_API_KEY
from real_loader import read_dataset
from sources.base import UA, get_json
from sources import china_filings

SUB = "https://data.sec.gov/submissions/CIK{cik}.json"
DOC = "https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}"
DART_VIEW = "https://dart.fss.or.kr/dsaf001/main.do?rcpNo={rcept_no}"
WINDOW_DAYS = 365
DEAL_ITEMS = ("1.01", "1.02", "2.01")
MAX_NEWS_PER_COMPANY = 6

# ---------------------------------------------------------------- SEC 8-K ---
_TYPES = [  # (type, pattern) - first match wins; the opening sentence is tried first
    ("Financing", r"indenture|notes? due|senior notes|credit agreement|term loan|revolving (credit )?facility|"
                  r"underwriting agreement|commercial paper|delayed draw|equity distribution agreement|"
                  r"at-the-market|convertible preferred stock offering|facility agreement"),
    ("Corporate action", r"recapitali[sz]ation|stock dividend|certificate of incorporation|bylaws|stock split"),
    ("Merger", r"agreement and plan of merger|merger agreement|\bmerger\b"),
    ("Supply Agreement", r"master purchase agreement|supply agreement|purchase of .{0,60}products|offtake|"
                         r"capacity reservation|purchase commitment"),
    ("Investment", r"preferred stock|equity commitment|investment agreement|subscription agreement|stake in"),
    ("Acquisition", r"\bacquir|\bacquisition\b|asset purchase agreement|stock purchase agreement|tender offer"),
    ("Joint Venture", r"joint venture"),
    ("Partnership", r"partnership|collaboration|strategic alliance|strategic arrangement"),
]
NOT_A_DEAL = {"Corporate action"}


def classify_8k(items: set[str], text: str) -> str:
    if "1.02" in items and "1.01" not in items:
        return "Agreement terminated"
    if "2.01" in items and "1.01" not in items:
        return "Divestiture" if re.search(r"disposition|sale of|sold|divest", text, re.I) else "Acquisition completed"
    opening = re.split(r"(?<=\.)\s+(?=[A-Z])", text, maxsplit=1)[0]
    for chunk in (opening, text):
        for t, pat in _TYPES:
            if re.search(pat, chunk, re.I):
                return t
    return "Material agreement"


def item_section(text: str, item: str) -> str:
    """The body of '<Item x.xx>' (skips a table-of-contents mention)."""
    pat = re.compile(r"Item\s*" + re.escape(item) + r"\.?", re.I)
    best = ""
    for m in pat.finditer(text):
        body = text[m.end():m.end() + 2500]
        body = re.split(r"\bItem\s*\d\.\d\d\b", body, flags=re.I)[0]
        body = re.sub(r"^[\s.:\-–—]*(Entry into a Material Definitive Agreement|Termination of a Material "
                      r"Definitive Agreement|Completion of Acquisition or Disposition of Assets)\.?", "",
                      body, flags=re.I).strip()
        if re.match(r"On\s+[A-Z][a-z]+\s+\d", body):
            return body
        if len(body) > len(best):
            best = body
    return best


_MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s*(billion|million|trillion|bln|bn|mln|mn)?\b", re.I)


def money_usd(text: str) -> float | None:
    """Largest US-dollar amount stated in the text."""
    vals = []
    for num, unit in _MONEY.findall(text):
        v = float(num.replace(",", ""))
        v *= {"trillion": 1e12, "billion": 1e9, "bln": 1e9, "bn": 1e9, "million": 1e6, "mln": 1e6,
              "mn": 1e6}.get((unit or "").lower(), 1)
        if v >= 1e6:
            vals.append(v)
    return max(vals) if vals else None


def fmt_usd(v: float | None) -> str:
    if v is None:
        return "Undisclosed"
    return f"${v / 1e9:.1f}B" if v >= 1e9 else f"${v / 1e6:.0f}M"


_ORG = re.compile(r"\b(?:with|between|and)\s+((?:[A-Z][\w&.'\-]*,?\s?){1,6}?"
                  r"(?:Inc\.|Corp\.|Corporation|LLC|L\.P\.|Ltd\.?|Limited|PBC|plc|N\.V\.|AG|S\.A\.|"
                  r"Co\.,? Ltd\.|Company|GmbH|B\.V\.))")


def _mask(text: str, own: list[str]) -> str:
    """Blank the filer's own names so 'Samsung' isn't found inside 'Samsung SDI'."""
    for o in sorted(own, key=len, reverse=True):
        text = re.sub(re.escape(o), " " * len(o), text, flags=re.I)
    return text


def counterparty(text: str, own: list[str], tracked: list[str]) -> str | None:
    """The organisation the agreement is with (named after with/between/and),
    shown by its tracked name when it is a tracked company; else a tracked
    company named in the text (case-sensitive, so 'large-scale AI' is not Scale AI)."""
    masked = _mask(text, own)
    for m in _ORG.finditer(masked):
        org = m.group(1).strip().rstrip(",")
        if not org or org.split()[0] in ("the", "The"):
            continue
        # a legal name starts with the tracked name ("OpenAI Group PBC" -> OpenAI)
        hit = next((t for t in sorted(tracked, key=len, reverse=True) if re.match(re.escape(t) + r"\b", org)), None)
        return hit or org
    for name in sorted(tracked, key=len, reverse=True):
        if re.search(_whole(name), masked):
            return name
    return None


def _whole(name: str) -> str:
    """A whole company name: not the first word of a longer one ('Samsung' in 'Samsung Display')."""
    return r"\b" + re.escape(name) + r"\b(?!\s+[A-Z][a-z])"


def first_sentences(text: str, limit: int = 320) -> str:
    out = ""
    for s in re.split(r"(?<=[.;])\s+(?=[A-Z])", text):
        if len(out) + len(s) > limit:
            break
        out = f"{out} {s}".strip()
    return out or text[:limit].rsplit(" ", 1)[0] + "…"


def _doc_text(url: str, accn: str) -> str:
    path = CACHE_DIR / f"sec8k_{accn}.txt"
    if path.exists():
        return path.read_text()
    import requests
    time.sleep(0.2)
    r = requests.get(url, headers=UA, timeout=60)
    r.raise_for_status()
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", r.text)
    t = html.unescape(re.sub(r"(?s)<[^>]+>", " ", t)).replace("\xa0", " ")
    t = re.sub(r"\s+", " ", t)
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(t)
    return t


def sec_deals(ent: dict, tracked: list[str], since: str) -> list[dict]:
    cik = str(ent["cik"]).zfill(10)
    sub = get_json(SUB.format(cik=cik), f"sec_{cik}", throttle_s=0.2)
    rec = sub["filings"]["recent"]
    legal = re.sub(r"[\s,]+(INC|CORP|CORPORATION|LTD|LIMITED|PLC|N\s?V|CO|HOLDINGS?)\.?$", "", sub.get("name") or "", flags=re.I)
    out = []
    for i, form in enumerate(rec.get("form", [])):
        if form not in ("8-K", "8-K/A") or rec["filingDate"][i] < since:
            continue
        items = {x.strip() for x in (rec["items"][i] or "").split(",")}
        hit = [x for x in DEAL_ITEMS if x in items]
        if not hit:
            continue
        accn = rec["accessionNumber"][i]
        url = DOC.format(cik=int(cik), acc=accn.replace("-", ""), doc=rec["primaryDocument"][i])
        try:
            body = item_section(_doc_text(url, accn), hit[0])
        except Exception:
            body = ""
        own = [ent["name"]] + list(ent.get("aliases") or []) + ([legal] if legal else [])
        kind = classify_8k(items, body)
        if kind in NOT_A_DEAL:
            continue
        cp = None if kind == "Financing" else counterparty(body, own, tracked)
        v = money_usd(body)
        out.append({
            "date": rec["filingDate"][i], "companyId": ent["id"], "company": ent["name"], "counterparty": cp,
            "parties": f"{ent['name']} ↔ {cp}" if cp else ent["name"], "type": kind,
            "value": fmt_usd(v), "valueUsd": v,
            "description": first_sentences(body) if body else f"8-K Item {', '.join(hit)}",
            "source": f"SEC 8-K Item {', '.join(hit)}", "url": url, "evidence": "filing"})
    return out


# ------------------------------------------------------------------ Korea ---
DART_STAKE_APIS = {"otcprStkInvscrInhDecsn": "Investment", "otcprStkInvscrTrfDecsn": "Divestiture",
                   "tgastInhDecsn": "Asset acquisition", "tgastTrfDecsn": "Asset disposal",
                   "bsnInhDecsn": "Acquisition", "cmpMgDecsn": "Merger"}
DART_DEAL_LABELS = {"Acquisition of equity stake": "Investment", "Equity investment": "Investment",
                    "Tangible-asset acquisition": "Asset acquisition", "Major supply contract": "Supply Agreement",
                    "Merger": "Merger", "Split-merger": "Merger", "Spin-off / split": "Divestiture"}


def _ko_amount(s) -> float | None:
    try:
        return float(str(s).replace(",", ""))
    except (TypeError, ValueError):
        return None


def en_name(ko: str) -> str:
    """English label of a Korean company via an exact Wikidata label match; else the Korean name."""
    base = re.sub(r"\(주\)|㈜|주식회사", "", ko).strip()
    path = CACHE_DIR / "ko_en_names.json"
    cache = json.loads(path.read_text()) if path.exists() else {}
    if base in cache:
        return cache[base] or ko
    en = None
    try:
        r = get_json("https://www.wikidata.org/w/api.php", f"wd_ko_{base}",
                     params={"action": "wbsearchentities", "search": base, "language": "ko",
                             "uselang": "en", "limit": 3, "format": "json"}, max_age_h=24 * 30, throttle_s=0.5)
        for h in r.get("search", []):
            if (h.get("match") or {}).get("text") == base and h.get("label") and h["label"] != base:
                en = h["label"]
                break
    except Exception:
        en = None
    cache[base] = en
    path.write_text(json.dumps(cache, ensure_ascii=False))
    return f"{en} ({ko})" if en else ko


def dart_deals(ent: dict, corp_code: str, fx_krw: float | None, since: str, filings: list[dict]) -> list[dict]:
    out, seen = [], set()
    for api, kind in DART_STAKE_APIS.items():
        try:
            j = get_json(f"https://opendart.fss.or.kr/api/{api}.json", f"dart_{api}_{corp_code}",
                         params={"crtfc_key": DART_API_KEY, "corp_code": corp_code,
                                 "bgn_de": since.replace("-", ""), "end_de": date.today().strftime("%Y%m%d")},
                         max_age_h=24, throttle_s=0.2)
        except Exception:
            continue
        for x in (j.get("list") or []) if j.get("status") == "000" else []:
            rc = x.get("rcept_no", "")
            target = x.get("iscmp_cmpnm") or x.get("dlptn_cmpnm") or x.get("mgptncmp_cmpnm")
            krw = next((_ko_amount(x.get(k)) for k in ("inhdtl_inhprc", "trfdtl_trfprc", "inh_prc", "trf_prc")
                        if _ko_amount(x.get(k))), None)
            usd = krw * fx_krw if krw and fx_krw else None
            cp = en_name(target) if target else None
            purpose = (x.get("inh_pp") or x.get("trf_pp") or x.get("bsn_inh_pp") or x.get("mg_pp") or "").strip()
            seen.add(rc)
            out.append({
                "date": f"{rc[:4]}-{rc[4:6]}-{rc[6:8]}", "companyId": ent["id"], "company": ent["name"],
                "counterparty": cp, "parties": f"{ent['name']} ↔ {cp}" if cp else ent["name"], "type": kind,
                "value": fmt_usd(usd) + (f" (₩{krw / 1e12:.2f}T)" if krw and krw >= 1e12 else ""), "valueUsd": usd,
                "description": f"{kind} disclosed to Korea's FSS" + (f"; stated purpose (Korean): {purpose}" if purpose else ""),
                "source": "DART major-event report", "url": DART_VIEW.format(rcept_no=rc), "evidence": "filing"})
    for f in filings:  # classified disclosures already collected by opendart.py
        kind = DART_DEAL_LABELS.get(f.get("label", ""))
        rc = (f.get("href") or "").rsplit("=", 1)[-1]
        if f.get("form") != "DART" or not kind or f.get("date", "") < since or rc in seen:
            continue
        out.append({"date": f["date"], "companyId": ent["id"], "company": ent["name"], "counterparty": None,
                    "parties": ent["name"], "type": kind, "value": "Undisclosed", "valueUsd": None,
                    "description": f"{f['label']} (details in the DART filing)", "source": "DART disclosure",
                    "url": f.get("href"), "evidence": "filing"})
    return out


# ------------------------------------------------- filing relationships ---
def relationship_deals(ent: dict, rels: list[dict], since: str) -> list[dict]:
    out = []
    for r in rels:
        if r.get("company") != ent["name"] or r.get("side") != "partner" or (r.get("lastSeen") or "") < since:
            continue
        kind = "Material agreement" if r.get("kind") == "material_event" else "Partnership"
        out.append({"date": r["lastSeen"], "companyId": ent["id"], "company": ent["name"],
                    "counterparty": r["counterpart"], "parties": f"{ent['name']} ↔ {r['counterpart']}",
                    "type": kind, "value": "Undisclosed", "valueUsd": None,
                    "description": f"Named in {r.get('document') or 'an SEC filing'}"
                                   + (f" ({'by ' + r['counterpart'] if r.get('statedBy') == 'counterpart' else 'by ' + ent['name']})"),
                    "source": r.get("source") or "SEC filing", "url": r.get("url"), "evidence": "filing"})
    return out


# -------------------------------------------------------------------- news ---
_NEWS_TYPES = [
    ("Merger", r"\bmerger\b|\bto merge\b|\bmerges with\b"),
    ("Acquisition", r"\b(to acquire|acquires|acquired|agrees to buy|takeover of|acquisition of)\b"),
    ("Joint Venture", r"\bjoint venture\b"),
    ("Investment", r"\binvests?\s+\$|\binvestment of \$|(?<!at )\bstake in\b|\bfunding round\b|\braises \$|\bleads? \$[\d.]+\s*[bm]"),
    ("Partnership", r"\b(partners|partnering|teams up|collaborates|alliance) with\b|\bpartnership with\b|\bnew (\w+ ){0,2}partnerships?\b"),
    ("Agreement", r"\b(signs?|signed|inks?|wins?|won|awarded|secures?|lands?)\b.{0,40}\b(deal|agreement|contract|order)\b"),
]
_NOT_DEAL = re.compile(r"\binvestors?\b|investment case|invested \$|time to buy|stocks? to buy|buy (now|the dip|rating)|"
                       r"is it a buy|should you buy|13f|\betf\b|price target|buyback|buy back|\bbuy\?|"
                       r"\bopinion\b|\bwould you\b|what to know|\bstocks?\b.{0,20}\bbuy\b|\bat stake\b|collaps|called off|scrapped|falls? through|\bis dead\b|premium is gone", re.I)
SUBJECT_GAP, OBJECT_GAP = 50, 35


def news_deal_type(headline: str) -> str | None:
    m = _news_match(headline)
    return m[0] if m else None


def _news_match(headline: str):
    if not headline or _NOT_DEAL.search(headline):
        return None
    for t, pat in _NEWS_TYPES:
        m = re.search(pat, headline, re.I)
        if m:
            return t, m
    return None


def news_role(headline: str, own: list[str], m) -> str | None:
    """'subject' if the company is named just before the deal phrase, 'object'
    if just after it; None if the headline is about someone else's deal."""
    for o in own:
        for hit in re.finditer(r"\b" + re.escape(o) + r"\b", headline, re.I):
            if re.search(r"(\bex-|\bformer\s+)$", headline[:hit.start()], re.I):
                continue                              # "Ex-Google CEO …" is about a person
            if hit.end() <= m.start() and m.start() - hit.end() <= SUBJECT_GAP:
                return "subject"
            if hit.start() >= m.end() - 1 and hit.start() - m.end() <= OBJECT_GAP:
                between = headline[m.end():hit.start()]
                if re.fullmatch(r"[\s,:'’\-]*(?:(?:with|of|in|to|for|from|by|the|its|a)\s+)*", between, re.I):
                    return "object"                   # "deal with Samsung SDI", "partnership with CATL"
                if re.match(r"-(backed|led|supported)\b", headline[hit.end():], re.I):
                    return "object"                   # "…, CATL-backed funding round"
    return None


def news_deals(ent: dict, items: list[dict], tracked: list[str], since: str) -> list[dict]:
    out, keys = [], set()
    own = [ent["name"]] + list(ent.get("aliases") or [])
    others = [t for t in tracked if t.lower() not in {o.lower() for o in own}]
    for n in sorted(items, key=lambda x: x.get("date") or "", reverse=True):
        h = n.get("headline") or n.get("title") or ""
        d = (n.get("date") or "")[:10]
        hit = _news_match(h)
        if not hit or d < since:
            continue
        kind, m = hit
        role = news_role(h, own, m)
        if not role:
            continue
        if kind == "Acquisition" and role == "object":
            kind = "Divestiture"                      # "Makita to acquire Panasonic's tool business"
        side = _mask(h[m.end():] if role == "subject" else h[:m.start()], own)
        cp = next((t for t in sorted(others, key=len, reverse=True)
                   if re.search(_whole(t), side) or re.search(_whole(t), side, re.I)
                   and not re.search(re.escape(t) + r"\s+[A-Z][a-z]", side, re.I)), None)
        week = date.fromisoformat(d).isocalendar()[:2]
        key = cp or week                              # one row per counterparty / per week
        if key in keys:
            continue
        keys.add(key)
        v = money_usd(h)
        out.append({"date": d, "companyId": ent["id"], "company": ent["name"], "counterparty": cp,
                    "parties": f"{ent['name']} ↔ {cp}" if cp else ent["name"], "type": kind,
                    "value": fmt_usd(v), "valueUsd": v, "description": h,
                    "source": f"News · {n.get('provider') or 'press'}", "url": n.get("url"), "evidence": "news"})
        if len(out) >= MAX_NEWS_PER_COMPANY:
            break
    return out


# --------------------------------------------------------------------- run ---
def _tracked_names() -> list[str]:
    names = []
    for ind in ("semiconductor", "ai", "battery"):
        for e in entities.load(ind):
            names += [e["name"]] + list(e.get("aliases") or [])
    return [n for n in dict.fromkeys(names) if len(n) >= 3]


def run(industry: str = "semiconductor") -> dict:
    since = str(date.today() - timedelta(days=WINDOW_DAYS))
    tracked = _tracked_names()
    filings = read_dataset(industry, "filings") or {}
    rels = read_dataset(industry, "filingRelationships") or []
    news = read_dataset(industry, "companyNews") or {}
    fx_krw = None
    try:
        from sources.quarterly import fx_to_usd
        fx = fx_to_usd("KRW")
        fx_krw = fx[0] if fx else None
    except Exception:
        pass
    corp = {}
    if DART_API_KEY:
        try:
            from sources.opendart import _corp_code_map
            corp = _corp_code_map()
        except Exception:
            corp = {}
    deals: list[dict] = []
    for e in entities.load(industry):
        if e.get("cik"):
            try:
                deals += sec_deals(e, tracked, since)
            except Exception:
                pass
        ks = (e.get("ticker") or "").split(".")
        if len(ks) == 2 and ks[1] in ("KS", "KQ") and corp.get(ks[0]):
            deals += dart_deals(e, corp[ks[0]], fx_krw, since, filings.get(e["id"]) or [])
        if china_filings.listing(e):
            try:
                deals += china_filings.deal_items(e, since)
            except Exception:
                pass
        deals += relationship_deals(e, rels, since)
        deals += news_deals(e, news.get(e["id"]) or [], tracked, since)
    deals.sort(key=lambda d: (d["date"], d["evidence"] == "filing"), reverse=True)
    return {"deals": deals}
