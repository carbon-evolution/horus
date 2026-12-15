"""Patent counts stated by the companies themselves in SEC annual reports (#100).

Keyless alternative while the USPTO API key is pending: the latest 10-K or 20-F
of every tracked company with a CIK is scanned for sentences where the company
says how many patents it holds ("As of <date>, we had approximately 7,200
patents in the United States..."). Only first-person statements count, so a
director's biography or a lawsuit about someone else's patent is ignored.

Counts are kept on the basis the company states them, and the basis is stored
in `scope`: worldwide, US only, a sum of stated regions (e.g. US + foreign,
China + other countries), patent families, or patents + applications combined.
They are not comparable across scopes, and the page says so. A company that
states nothing gets no row. USPTO rows, once the key is configured, win."""
import re

import entities
from real_loader import read_dataset
from sources.base import get_json
from sources.deals import DOC, SUB, _doc_text

SOURCE = "Company statement in SEC annual report (10-K / 20-F)"
FORMS = ("10-K", "20-F", "10-K/A", "20-F/A")
_NUM = r"\d{1,3}(?:,\d{3})+|\d+"
SENT = re.compile(r"[^.]{0,260}?\b(?:" + _NUM + r")\+?\s+(?:[\w-]+\s+){0,5}?(?:patents|patent families|patent applications)\b[^.]{0,300}\.", re.I)
PAIR = re.compile(r"(?P<n>" + _NUM + r")\+?\s+(?P<q>(?:[\w-]+\s+){0,5}?)(?P<kind>patent families|patent applications|applications|patents)\b", re.I)
FIRST_PERSON = re.compile(r"\b(we|our|us)\b", re.I)
NOT_HOLDINGS = re.compile(r"\$|\binventor\b|\bhe\b|\bshe\b|\bholds \d|expir|infring|damages|royalt|licens(e|ing) (fee|charge)", re.I)
WORLD = re.compile(r"worldwide|US and (?:other countries|foreign)|United States and (?:other countries|foreign)", re.I)
FOREIGN = re.compile(r"foreign|other countries|various other|outside (?:the US|China)", re.I)
CHINA = re.compile(r"\bin (?:mainland )?China\b", re.I)
US = re.compile(r"\bUS\b|United States", re.I)


def _norm(text: str) -> str:
    return text.replace("U.S.", "US").replace("U. S.", "US")


def _region(window: str) -> str | None:
    if WORLD.search(window):
        return "worldwide"
    if CHINA.search(window):
        return "China"
    if FOREIGN.search(window):
        return "foreign"
    if US.search(window):
        return "US"
    return None


def pairs(sentence: str) -> list[dict]:
    """Every (count, kind, region) the sentence states (pure)."""
    ms = list(PAIR.finditer(sentence))
    default = "worldwide" if re.search(r"worldwide", sentence, re.I) else None
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(sentence)
        window = m.group("q") + sentence[m.end("kind"):end]
        kind = m.group("kind").lower()
        before = sentence[max(0, m.start() - 30):m.start()]
        if "famil" in kind:
            k = "families"
        elif "applic" in kind:
            k = "pending"
        elif re.match(r"\s+and (?:patent )?applications", sentence[m.end("kind"):], re.I):
            k = "combined"
        elif re.search(r"been granted|cumulative|to date", before + m.group("q"), re.I):
            k = "cumulative"
        else:
            k = "issued"
        out.append({"n": int(m.group("n").replace(",", "")), "kind": k, "region": _region(window)})
    # an issued count with no region takes the region of the applications stated right after it
    for i, p in enumerate(out):
        if p["region"] is None and p["kind"] == "issued" and i + 1 < len(out) and out[i + 1]["kind"] == "pending":
            p["region"] = out[i + 1]["region"]
        if p["region"] is None:
            p["region"] = default
    return out


def statements(text: str) -> list[str]:
    t = _norm(text)
    return [m.group(0).strip() for m in SENT.finditer(t)
            if FIRST_PERSON.search(m.group(0)) and not NOT_HOLDINGS.search(m.group(0))]


def summarize(sentences: list[str]) -> dict | None:
    """Pick the broadest stated basis: worldwide > sum of regions > US > families > combined (pure)."""
    best = None
    for s in sentences:
        ps = pairs(s)
        issued = [p for p in ps if p["kind"] == "issued"]
        pend = [p for p in ps if p["kind"] == "pending"]
        cand = None
        world = [p for p in issued if p["region"] == "worldwide"]
        regions = {p["region"] for p in issued if p["region"]}
        if world:
            wp = [p for p in pend if p["region"] in ("worldwide", None)]
            cand = (5, world[0]["n"], wp[0]["n"] if wp else None, "worldwide")
        elif len(regions) > 1:
            label = " + ".join(sorted(regions, key=lambda r: (r != "US", r != "China", r)))
            cand = (4, sum(p["n"] for p in issued), sum(p["n"] for p in pend) if pend else None,
                    f"sum of stated regions ({label.replace('foreign', 'other countries')})")
        elif issued and issued[0]["region"] == "US":
            up = [p for p in pend if p["region"] in ("US", None)]
            cand = (3, issued[0]["n"], up[0]["n"] if up else None, "US only")
        elif issued:
            cand = (2, issued[0]["n"], pend[0]["n"] if pend else None, "as stated (region not given)")
        elif any(p["kind"] == "families" for p in ps):
            cand = (1, next(p["n"] for p in ps if p["kind"] == "families"), None, "patent families")
        elif any(p["kind"] == "combined" for p in ps):
            comb = [p for p in ps if p["kind"] == "combined"]
            cand = (0, sum(p["n"] for p in comb), None, "patents + applications combined")
        if cand and (best is None or cand[0] > best[0][0]):
            best = (cand, s)
    if not best:
        return None
    (_, total, pending, scope), s = best
    return {"total": total, "pending": pending, "scope": scope, "statement": s[:400]}


def company_row(ent: dict) -> dict | None:
    cik = str(ent["cik"]).zfill(10)
    sub = get_json(SUB.format(cik=cik), f"sec_{cik}", throttle_s=0.2)
    rec = sub["filings"]["recent"]
    annual = [k for k, f in enumerate(rec.get("form", [])) if f in FORMS]
    # the original report first: amendments (10-K/A) usually carry only exhibits or Part III
    order = sorted(annual[:3], key=lambda k: (rec["form"][k].endswith("/A"), annual.index(k)))[:2]
    for i in order:
        accn = rec["accessionNumber"][i]
        url = DOC.format(cik=int(cik), acc=accn.replace("-", ""), doc=rec["primaryDocument"][i])
        found = summarize(statements(_doc_text(url, accn)))
        if found:
            return {"company": ent["name"], "companyId": ent["id"], **found, "categories": [],
                    "asOf": rec["reportDate"][i] or rec["filingDate"][i], "form": rec["form"][i], "url": url,
                    "source": SOURCE}
    return None


def run(industry: str = "semiconductor") -> dict:
    current = read_dataset(industry, "patents") or []
    keep = [r for r in current if r.get("source") not in (None, SOURCE) or ("source" not in r and r.get("total"))]
    have = {r["company"] for r in keep}
    rows = list(keep)
    for e in entities.load(industry):
        if not e.get("cik") or e["name"] in have:
            continue
        try:
            row = company_row(e)
        except Exception:  # noqa: BLE001 - one filing failing must not drop the others
            row = None
        if row:
            rows.append(row)
    return {"patents": rows}
