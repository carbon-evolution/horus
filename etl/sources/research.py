"""Research table: R&D spend and intensity per company (#112).

Built from the final `financials` dataset (SEC / DART / TWSE filings first,
Yahoo Finance otherwise), the same TTM figures the Financials page shows, so
the two pages agree. A company that reports no R&D line (Amazon reports
"technology and infrastructure"; some Japanese and Indian filers report none
in Yahoo's data) shows "—", never $0. Patent counts come from the patents
dataset (company statements in SEC annual reports, #100)."""
from real_loader import read_dataset


def rows(financials: list[dict], patents: list[dict]) -> list[dict]:
    """(pure)"""
    pat = {p["company"]: p for p in patents or []}
    out = []
    for f in financials or []:
        rnd, rev = f.get("rnd"), f.get("revenue")
        has = isinstance(rnd, (int, float)) and rnd > 0
        p = pat.get(f.get("company"))
        out.append({
            "company": f.get("company"),
            "rndExpense": f"${rnd:.1f}B" if has else "—",
            "rndPctRevenue": f"{rnd / rev * 100:.1f}%" if has and rev else "—",
            "patents": f"{p['total']:,}" if p else "—",
            "rndUsdB": round(rnd, 2) if has else None,
            "rndPct": round(rnd / rev * 100, 1) if has and rev else None,
            "source": f.get("source") or "—",
        })
    return out


def run(industry: str = "semiconductor") -> dict:
    fin = read_dataset(industry, "financials") or []
    return {"research": rows(fin, read_dataset(industry, "patents") or [])} if fin else {}
