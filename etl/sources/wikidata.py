"""Wikidata SPARQL -> companyMeta (#82): facts only, nothing invented.

Per company (seed `qid`, verified against Wikidata labels): description, HQ
and country, founding year, website, the current CEO (a P169 statement with no
end date; the latest start wins) and the latest employee count with its
point-in-time date. Listed companies take CEO, employees, HQ and website from
Yahoo Finance's profile first (more current). Every entry records its QID, the
source of each field and the retrieval date. A fact neither has is left out; health, exposure and segments are not produced here
(they were derived from a hash of the company id before #82)."""
import json
import re
import time
import entities
from sources.base import CACHE_DIR, get_json

_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_HONORIFIC = re.compile(r"^(Mr|Mrs|Ms|Dr|Prof)\.?\s+|,?\s+(Ph\.?D\.?|J\.?D\.?|M\.?B\.?A\.?|CPA|Esq\.?)$", re.I)
_NOT_CEO = re.compile(r"to the CEO|office of the CEO|deputy|vice ceo|former|chief executive assistant"
                      r"|\bCEO of\b|chief executive officer of\b|\bCEO,? (?:AWS|Asia|Americas|Europe)", re.I)
_TOP_EXEC = re.compile(r"general manager|\bGM\b|\bpresident\b", re.I)
_SUBORDINATE = re.compile(r"\b(vice|deputy|assistant|senior vp|executive vp|head of)\b", re.I)

SPARQL = "https://query.wikidata.org/sparql"
_NOT_DEPRECATED = "?st wikibase:rank ?rank . FILTER(?rank != wikibase:DeprecatedRank)"


def _values(qids: list[str]) -> str:
    return " ".join(f"wd:{q}" for q in qids)


def _query(kind: str, qids: list[str], industry: str) -> list[dict]:
    v = _values(qids)
    q = {
        "facts": f"""SELECT ?item ?desc ?hqLabel ?countryLabel ?founded ?website WHERE {{
            VALUES ?item {{ {v} }}
            OPTIONAL {{ ?item schema:description ?desc FILTER(LANG(?desc)="en") }}
            OPTIONAL {{ ?item wdt:P159 ?hq }}
            OPTIONAL {{ ?item wdt:P17 ?country }}
            OPTIONAL {{ ?item wdt:P571 ?founded }}
            OPTIONAL {{ ?item wdt:P856 ?website }}
            SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}""",
        "ceo": f"""SELECT ?item ?ceoLabel ?start WHERE {{
            VALUES ?item {{ {v} }}
            ?item p:P169 ?st . ?st ps:P169 ?ceo . {_NOT_DEPRECATED}
            FILTER NOT EXISTS {{ ?st pq:P582 ?end }}
            OPTIONAL {{ ?st pq:P580 ?start }}
            SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }} }}""",
        "employees": f"""SELECT ?item ?n ?date ?rank WHERE {{
            VALUES ?item {{ {v} }}
            ?item p:P1128 ?st . ?st ps:P1128 ?n . {_NOT_DEPRECATED}
            OPTIONAL {{ ?st pq:P585 ?date }} }}""",
    }[kind]
    data = get_json(SPARQL, f"wikidata_{kind}_{industry}", params={"query": q, "format": "json"},
                    max_age_h=24 * 7, throttle_s=1.0, timeout=90)
    return data["results"]["bindings"]


def _v(b: dict, k: str) -> str | None:
    return b[k]["value"] if k in b else None


def _qid(b: dict) -> str:
    return b["item"]["value"].rsplit("/", 1)[-1]


def facts_from(facts: list[dict], ceos: list[dict], emps: list[dict]) -> dict[str, dict]:
    """Bindings of the three queries -> {qid: facts}; pure, so it is unit-tested."""
    out: dict[str, dict] = {}
    for b in facts:
        f = out.setdefault(_qid(b), {})
        desc = _v(b, "desc")
        if desc and "description" not in f:
            f["description"] = desc[:1].upper() + desc[1:]
        if _v(b, "hqLabel"):
            f.setdefault("_hq", set()).add(_v(b, "hqLabel"))
        if _v(b, "countryLabel"):
            f.setdefault("_country", set()).add(_v(b, "countryLabel"))
        if _v(b, "founded"):
            y = _v(b, "founded").lstrip("+")[:4]
            if y.isdigit():
                f["founded"] = min(f.get("founded", y), y)
        if _v(b, "website") and "website" not in f:
            f["website"] = _v(b, "website")
    for f in out.values():
        hq = sorted(f.pop("_hq", set()))
        country = sorted(f.pop("_country", set()))
        if hq:
            one = country[0] if len(country) == 1 else None   # several countries: don't guess
            f["hq"] = hq[0] + (f", {one}" if one and one not in hq[0] else "")
        elif country:
            f["hq"] = country[0]
        if country:
            f["country"] = country[0]
    best: dict[str, tuple[str, str]] = {}
    for b in ceos:  # current CEO: no end date; latest start wins
        q, start = _qid(b), (_v(b, "start") or "").lstrip("+")[:10]
        if q not in best or start > best[q][1]:
            best[q] = (_v(b, "ceoLabel"), start)
    for q, (name, start) in best.items():
        if name and not (name.startswith("Q") and name[1:].isdigit()):  # unlabelled item id
            out.setdefault(q, {})["ceo"] = name
            if _DATE.match(start):
                out[q]["ceoSince"] = start
    emp: dict[str, tuple[str, float]] = {}
    for b in emps:  # latest dated count; undated counts only if nothing is dated
        q, date = _qid(b), (_v(b, "date") or "").lstrip("+")[:10]
        try:
            n = float(_v(b, "n"))
        except (TypeError, ValueError):
            continue
        if q not in emp or date > emp[q][0]:
            emp[q] = (date, n)
    for q, (date, n) in emp.items():
        out.setdefault(q, {})["employees"] = f"{int(n):,}"
        if _DATE.match(date):
            out[q]["employeesAsOf"] = date
    return out


def _clean_name(n: str) -> str:
    n = " ".join((n or "").split())
    for _ in range(3):
        n = _HONORIFIC.sub("", n).strip()
    return n


def _short(text: str, limit: int = 400) -> str:
    """Whole sentences up to `limit`; one over-long sentence ends at a word with an ellipsis."""
    out = ""
    for sent in re.split(r"(?<=\.)\s+", text):
        if len(out) + len(sent) + 1 > limit:
            break
        out = f"{out} {sent}".strip()
        if len(out) > limit * 0.6:
            break
    if not out:
        out = text[:limit].rsplit(" ", 1)[0].rstrip(",;") + "…"
    return out


def profile_from_info(info: dict) -> dict:
    """yfinance `.info` -> current CEO(s), employees, HQ, website, summary (pure)."""
    out: dict = {}
    ceos = [_clean_name(o.get("name", "")) for o in info.get("companyOfficers") or []
            if re.search(r"\bCEO\b|chief executive", o.get("title") or "", re.I)
            and not _NOT_CEO.search(o.get("title") or "")]
    ceos = [c for c in dict.fromkeys(ceos) if c]
    if ceos:
        out["ceo"] = " & ".join(ceos[:2])
    else:  # no officer titled CEO (common for Chinese filers): top executive, with real title
        top = next((o for o in info.get("companyOfficers") or []
                    if _TOP_EXEC.search(o.get("title") or "") and not _NOT_CEO.search(o.get("title") or "")
                    and not _SUBORDINATE.search(o.get("title") or "")
                    and _clean_name(o.get("name", ""))), None)
        if top:
            out["ceo"] = _clean_name(top["name"])
            out["ceoTitle"] = " ".join(top["title"].split())
    if isinstance(info.get("fullTimeEmployees"), int) and info["fullTimeEmployees"] > 0:
        out["employees"] = f"{info['fullTimeEmployees']:,}"
    place = ", ".join(x for x in (info.get("city"), info.get("country")) if x)
    if place:
        out["hq"] = place
    if info.get("website"):
        out["website"] = info["website"]
    summ = (info.get("longBusinessSummary") or "").strip()
    if summ:
        out["summary"] = _short(summ)
    return out


def _yahoo_info(ticker: str) -> dict:
    """Cached 7 days on disk; {} on any failure (Wikidata then fills in)."""
    path = CACHE_DIR / f"yahoo_profile_{re.sub(r'[^A-Za-z0-9.]', '_', ticker)}.json"
    if path.exists() and time.time() - path.stat().st_mtime < 7 * 86400:
        return json.loads(path.read_text())
    try:
        import yfinance as yf
        info = yf.Ticker(ticker).info or {}
        keep = {k: info.get(k) for k in ("companyOfficers", "fullTimeEmployees", "city", "country",
                                         "website", "longBusinessSummary")}
        CACHE_DIR.mkdir(exist_ok=True)
        path.write_text(json.dumps(keep))
        time.sleep(0.4)
        return keep
    except Exception:
        return json.loads(path.read_text()) if path.exists() else {}


def merge_profile(wd: dict, yh: dict, qid: str | None, retrieved: str) -> dict:
    """Yahoo (current filings-based profile) wins for CEO/employees/HQ/website;
    Wikidata supplies description, founding year and the gaps. `sources` names
    where each shown field came from; dates say how current it is."""
    if not wd and not yh:
        return {"qid": qid, "source": None, "note": "No public profile found"}
    out: dict = {"qid": qid, "retrieved": retrieved, "sources": {}}
    for k in ("description", "founded", "ceo", "ceoSince", "employees", "employeesAsOf", "hq",
              "country", "website"):
        if k in wd:
            out[k] = wd[k]
            out["sources"][k] = "Wikidata"
    for k in ("ceo", "ceoTitle", "employees", "hq", "website", "summary"):
        if k in yh:
            if k == "ceo" and out.get("ceo") != yh["ceo"]:
                out.pop("ceoSince", None)       # Wikidata's start date was for someone else
            out[k] = yh[k]
            out["sources"][k] = "Yahoo Finance"
    if out["sources"].get("employees") == "Yahoo Finance":
        out["employeesAsOf"] = retrieved
    out["source"] = " + ".join(sorted(set(out["sources"].values())))
    return out


def run(industry: str = "semiconductor") -> dict:
    ents = entities.load(industry)
    qids = [e["qid"] for e in ents if e.get("qid")]
    facts = facts_from(_query("facts", qids, industry), _query("ceo", qids, industry),
                       _query("employees", qids, industry)) if qids else {}
    today = time.strftime("%Y-%m-%d")
    meta = {}
    for e in ents:
        yh = profile_from_info(_yahoo_info(e["ticker"])) if e.get("ticker") else {}
        meta[e["id"]] = merge_profile(facts.get(e.get("qid"), {}), yh, e.get("qid"), today)
    return {"companyMeta": meta}
