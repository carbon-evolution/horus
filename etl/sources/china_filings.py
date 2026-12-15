"""China / Hong Kong exchange announcements -> company news items and deals (#88).

Shanghai, Shenzhen and HKEX announcements are statutory disclosures. They are
read from Eastmoney's public announcement index (CNINFO, the official
platform, does not resolve from this host). Titles follow standard forms
("关于对外投资的公告"), so each is labelled in English from a fixed glossary;
the original Chinese title is kept beside the label. There is no machine
translation. Routine notices (daily HK returns, legal opinions, AGM
resolutions, employee share plans…) and titles the glossary does not cover
are dropped, so the feed shows only the announcements a reader acts on.

A company is covered when its ticker is .SZ / .SS / .HK or its seed has
`ashare: "002594"` (an A-share code next to an HK ticker)."""
import logging
import re
import time
from datetime import date

from sources.base import get_json

log = logging.getLogger(__name__)

API = "https://np-anotice-stock.eastmoney.com/api/security/ann"
DETAIL = "https://data.eastmoney.com/notices/detail/{code}/{art}.html"
PAGE = 50
REPEATS = {"Share buyback", "Periodic report", "Bond issue"}  # keep only the latest of each

# (pattern on the title, English label, deal type or None, impact). First match wins.
# Simplified and traditional forms are both listed: HK filings use traditional.
GLOSSARY = [
    (r"诉讼|訴訟|仲裁", "Litigation / arbitration", None, "high"),
    (r"处罚|處罰|立案|监管函|監管函|警示函", "Regulatory penalty or notice", None, "high"),
    (r"[终終]止.{0,20}(收购|收購|重组|重組|合作|投资|投資|交易(?!所))", "Deal terminated", "Agreement terminated", "high"),
    (r"财务资助|財務資助", "Financial assistance", None, "low"),
    (r"年度上限", "Related-party transaction", None, "low"),
    (r"股东.{0,20}(转让|轉讓|减持|減持)|股東.{0,20}(轉讓|減持)|权益变动|權益變動", "Major shareholder selling", None, "medium"),
    (r"(出售|转让|轉讓).{0,30}(股权|股權|资产|資產|股份)", "Sale of stake or assets", "Divestiture", "medium"),
    (r"收购|收購|购买.{0,20}股权|購買.{0,20}股權|重大资产重组|重大資產重組", "Acquisition", "Acquisition", "medium"),
    (r"合资|合資|合营|合營", "Joint venture", "Joint Venture", "medium"),
    (r"关连交易|關連交易|关联交易|關聯交易|关联采购", "Related-party transaction", None, "low"),
    (r"(供货|供貨|供应|供應|采购|採購).{0,8}(框架)?(协议|協議|合同)", "Supply agreement", "Supply Agreement", "medium"),
    (r"(政府|管委会|管委會).{0,30}(协议|協議|合同|合作)", "Investment agreement with local government", "Investment", "medium"),
    (r"战略合作|戰略合作|合作协议|合作協議|框架协议|框架協議", "Strategic cooperation agreement", "Partnership", "medium"),
    (r"(重大|日常经营).{0,10}(合同|合约|合約)|签订.{0,20}(合同|协议)|簽訂.{0,20}(合同|協議)", "Major contract", "Supply Agreement", "medium"),
    (r"须予披露|須予披露|主要交易", "Discloseable transaction", "Material agreement", "medium"),
    (r"参与投资.{0,40}(基金|合伙企业)|參與投資.{0,40}(基金|合夥企業)|产业投资基金|產業投資基金", "Investment in a fund", "Investment", "low"),
    (r"对外投资|對外投資|投资建设|投資建設|投资设立|投資設立|项目投资|項目投資|增资|增資", "Investment / new project", "Investment", "medium"),
    (r"(债券|債券|票据|票據|中期票据).{0,20}(发行|發行)|(发行|發行).{0,20}(债券|債券|票据|票據)", "Bond issue", "Financing", "low"),
    (r"担保|擔保", "Guarantee", None, "low"),
    (r"业绩预告|業績預告|业绩快报|業績快報|盈利警告|盈利預告", "Earnings preview / profit warning", None, "medium"),
    (r"(年度|季度|中期)(报告|報告|业绩|業績)(?!.*摘要)", "Periodic report", None, "low"),
    (r"减持|減持", "Major shareholder selling", None, "medium"),
    (r"增持", "Major shareholder buying", None, "low"),
    (r"回购|回購", "Share buyback", None, "low"),
    (r"捐赠|捐贈", "Donation", None, "low"),
    (r"(董事|总经理|總經理|首席执行官|行政總裁).{0,10}(辞职|辭任|变更|變更|聘任|委任)", "Management change", None, "medium"),
]
ROUTINE = re.compile(
    r"翌日披露报表|翌日披露報表|证券变动月报表|證券變動月報表|月報表|董事会会议召开日期|董事會會議召開日期|"
    r"法律意见书|核查意见|独立意见|股东(大)?会|股東(大)?會|董事会决议|董事會決議|监事会|監事會|"
    r"投资者关系活动|投资者活动关系|员工持股计划|股权激励|股票期权|完成私募投资基金备案|摘要|提示性公告|"
    r"更正|补充|章程|议事规则|制度|通函|代表委任表格|展示文件|核查报告|核查報告|监管协议|監管協議|现金管理")


def classify(title: str) -> tuple[str, str | None, str] | None:
    """(English label, deal type or None, impact) for a material announcement; None to drop it."""
    if not title or ROUTINE.search(title):
        return None
    for pat, label, deal, impact in GLOSSARY:
        if re.search(pat, title):
            return label, deal, impact
    return None


def listing(ent: dict) -> tuple[str, str, str] | None:
    """(stock code, eastmoney ann_type, exchange label) or None."""
    if ent.get("ashare"):
        code = str(ent["ashare"])
        return code, "A", "SSE" if code.startswith("6") else "SZSE"
    sym, _, suf = (ent.get("ticker") or "").partition(".")
    if suf in ("SZ", "SS") and sym.isdigit():
        return sym, "A", "SSE" if suf == "SS" else "SZSE"
    if suf == "HK" and sym.isdigit():
        return sym.zfill(5), "H", "HKEX"
    return None


def fetch(code: str, ann_type: str, pages: int = 6) -> list[dict]:
    out = []
    for p in range(1, pages + 1):
        args = dict(params={"sr": -1, "page_size": PAGE, "page_index": p, "ann_type": ann_type,
                            "client_source": "web", "stock_list": code},
                    max_age_h=12, throttle_s=1.0)
        try:
            j = get_json(API, f"cnann_{ann_type}_{code}_p{p}", **args)
        except Exception:                   # the index resets connections under load: retry once
            time.sleep(5)
            j = get_json(API, f"cnann_{ann_type}_{code}_p{p}", **args)
        rows = ((j or {}).get("data") or {}).get("list") or []
        out += rows
        if len(rows) < PAGE:
            break
    return out


def items(ent: dict, since: str, rows: list[dict] | None = None) -> list[dict]:
    """Material announcements since `since` (YYYY-MM-DD), newest first."""
    li = listing(ent)
    if not li:
        return []
    code, ann_type, exch = li
    rows = fetch(code, ann_type) if rows is None else rows
    out, seen = [], set()
    for a in rows:
        d = (a.get("notice_date") or "")[:10]
        title = (a.get("title_ch") or a.get("title") or "").strip()
        zh = re.sub(r"^[^:：]{1,12}[:：]", "", title).strip()     # drop the "宁德时代:" prefix
        c = classify(zh)
        if not d or d < since or not c or zh in seen or (c[0] in REPEATS and c[0] in seen):
            continue
        seen.update((zh, c[0]))
        label, deal, impact = c
        out.append({"date": d, "label": label, "dealType": deal, "impact": impact, "titleZh": zh,
                    "exchange": exch, "url": DETAIL.format(code=code, art=a.get("art_code", "")),
                    "titleEn": (a.get("title_en") or "").strip() or None})
    return out


def news_items(ent: dict, since: str, rows=None) -> list[tuple[float, dict]]:
    """Announcements in the company-news item shape, with their epoch."""
    out = []
    for x in items(ent, since, rows):
        epoch = time.mktime(time.strptime(x["date"], "%Y-%m-%d"))
        head = x["titleEn"] or f"{x['label']}: {x['titleZh']}"
        out.append((epoch, {
            "id": "n0", "company": ent["name"], "headline": f"{ent['name']} {x['exchange']} filing · {head}"[:160],
            "impact": x["impact"], "impactLabel": f"Market Impact: {x['impact'].capitalize()}",
            "ago": "", "date": f"{x['date']}T00:00:00Z", "provider": f"{x['exchange']} announcement",
            "url": x["url"], "titleZh": x["titleZh"]}))
    return out


def deal_items(ent: dict, since: str, rows=None) -> list[dict]:
    out = []
    for x in items(ent, since, rows):
        if not x["dealType"] or x["label"] == "Investment in a fund":   # fund commitments: news, not deals
            continue
        out.append({"date": x["date"], "companyId": ent["id"], "company": ent["name"], "counterparty": None,
                    "parties": ent["name"], "type": x["dealType"], "value": "Undisclosed", "valueUsd": None,
                    "description": f"{x['label']} — {x['titleEn'] or x['titleZh']}",
                    "source": f"{x['exchange']} announcement", "url": x["url"], "evidence": "filing"})
    return out


def since_days(days: int) -> str:
    return date.fromordinal(date.today().toordinal() - days).isoformat()
