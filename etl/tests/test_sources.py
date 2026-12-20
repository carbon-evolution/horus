from sources.base import fmt_cap, ago


def test_fmt_cap():
    assert fmt_cap(3.42e12) == "$3.42T"
    assert fmt_cap(87.3e9) == "$87.3B"
    assert fmt_cap(512e6) == "$512M"


def test_ago():
    now = 1_000_000_000
    assert ago(now - 120, now) == "2m ago"
    assert ago(now - 7200, now) == "2h ago"
    assert ago(now - 3 * 86400, now) == "3d ago"


from sources.yahoo import normalize_company, normalize_financial


def test_normalize_company():
    raw = {"id": "nvidia", "name": "NVIDIA", "ticker": "NVDA", "currency": "USD",
           "price": 135.2, "market_cap": 3.42e12, "change24h": 1.8, "changeYtd": 24.5}
    c = normalize_company(raw)
    assert c == {"id": "nvidia", "name": "NVIDIA", "ticker": "NVDA",
                 "marketCap": "$3.42T", "price": "$135.20",
                 "change24h": 1.8, "changeYtd": 24.5}


def test_normalize_financial():
    raw = {"name": "NVIDIA", "revenue": 235.1e9, "profit": 120.4e9,
           "rnd": 8.67e9, "capex": 3.2e9}
    f = normalize_financial(raw)
    assert f == {"company": "NVIDIA", "revenue": 235.1, "profit": 120.4,
                 "rnd": 8.67, "capex": 3.2}


from sources.wikidata import facts_from, merge_profile, profile_from_info


def _b(**kv):
    """A SPARQL binding; item given as a QID."""
    out = {"item": {"value": f"http://www.wikidata.org/entity/{kv.pop('item')}"}}
    out.update({k: {"value": v} for k, v in kv.items()})
    return out


def test_wikidata_facts_pick_current_ceo_and_latest_dated_employees():
    facts = [_b(item="Q1", desc="american multinational technology company", hqLabel="Santa Clara",
                countryLabel="United States", founded="+1993-04-05T00:00:00Z", website="https://nvidia.com")]
    ceos = [_b(item="Q1", ceoLabel="Old Boss", start="+1990-01-01T00:00:00Z"),
            _b(item="Q1", ceoLabel="Jensen Huang", start="+1993-04-05T00:00:00Z"),
            _b(item="Q2", ceoLabel="Q12345")]                                     # unlabelled: skipped
    emps = [_b(item="Q1", n="26196", date="+2023-01-29T00:00:00Z"),
            _b(item="Q1", n="36000", date="+2025-01-26T00:00:00Z"),
            _b(item="Q1", n="999")]                                               # undated: loses to dated
    f = facts_from(facts, ceos, emps)["Q1"]
    assert f["description"] == "American multinational technology company"
    assert f["hq"] == "Santa Clara, United States" and f["country"] == "United States"
    assert f["founded"] == "1993" and f["website"] == "https://nvidia.com"
    assert f["ceo"] == "Jensen Huang" and f["ceoSince"] == "1993-04-05"
    assert f["employees"] == "36,000" and f["employeesAsOf"] == "2025-01-26"
    assert "ceo" not in facts_from([], ceos, []).get("Q2", {})                  # Q-id label never shown


def test_yahoo_profile_picks_current_ceos_and_cleans_names():
    info = {"companyOfficers": [
                {"name": "Mr. Tae-Moon  Roh Ph.D.", "title": "President, CEO & Executive Director"},
                {"name": "Mr. Young-Hyun  Jun", "title": "Vice Chairman & CEO"},
                {"name": "Mr. Pushkar  Ranade Ph.D.", "title": "CTO & Chief of Staff to the CEO"}],
            "fullTimeEmployees": 81100, "city": "Suwon-si", "country": "South Korea",
            "longBusinessSummary": "Makes chips. Also phones. And TVs."}
    p = profile_from_info(info)
    assert p["ceo"] == "Tae-Moon Roh & Young-Hyun Jun"
    assert p["employees"] == "81,100" and p["hq"] == "Suwon-si, South Korea"
    assert p["summary"] == "Makes chips. Also phones. And TVs."
    long = profile_from_info({"longBusinessSummary": "word " * 200})["summary"]
    assert long.endswith("…") and len(long) <= 401 and "  " not in long
    amzn = profile_from_info({"companyOfficers": [
        {"name": "Mr. Andrew R. Jassy", "title": "President, CEO & Director"},
        {"name": "Mr. Douglas J. Herrington", "title": "Chief Executive Officer of Worldwide Amazon Stores"},
        {"name": "Mr. Judson B. Althoff", "title": "Executive VP & CEO of Commercial Business"}]})
    assert amzn["ceo"] == "Andrew R. Jassy" and "ceoTitle" not in amzn
    catl = profile_from_info({"companyOfficers": [
        {"name": "Mr. Yuqun  Zeng", "title": "Executive Co-Chairman & GM"},
        {"name": "Mr. Shu  Zheng", "title": "CFO & Accounting Supervisor"}]})
    assert catl == {"ceo": "Yuqun Zeng", "ceoTitle": "Executive Co-Chairman & GM"}
    calb = profile_from_info({"companyOfficers": [
        {"name": "Mr. He  Fan", "title": "Vice General Manager"},
        {"name": "Mr. Ying  Dai", "title": "Executive Director, Deputy GM & Joint Company Secretary"},
        {"name": "Ms. Jingyu  Liu", "title": "Executive Chairwoman & President"}]})
    assert calb["ceo"] == "Jingyu Liu"


def test_merge_profile_prefers_yahoo_and_never_invents():
    wd = {"ceo": "Michelle Johnston Holthaus", "ceoSince": "2024-12-01", "founded": "1968",
          "description": "American company", "employees": "121,100", "employeesAsOf": "2021-01-01"}
    m = merge_profile(wd, {"ceo": "Lip-Bu Tan", "employees": "81,100"}, "Q248", "2026-12-15")
    assert m["ceo"] == "Lip-Bu Tan" and "ceoSince" not in m
    assert m["employees"] == "81,100" and m["employeesAsOf"] == "2026-12-15"
    assert m["founded"] == "1968" and m["sources"]["founded"] == "Wikidata"
    assert m["source"] == "Wikidata + Yahoo Finance"
    for k in ("healthScore", "exposure", "segments"):
        assert k not in m
    assert merge_profile({}, {}, None, "2026-12-15")["note"] == "No public profile found"


from sources.sec_facts import build_history, _series


def _pt(start, end, val, form="10-K", fp="FY", fy=None):
    return {"start": start, "end": end, "val": val, "form": form, "fp": fp,
            "fy": fy if fy is not None else int(end[:4])}


def test_sec_facts_annual_series_and_fallback():
    g = {
        # primary R&D tag: two full years
        "ResearchAndDevelopmentExpense": {"units": {"USD": [
            _pt("2023-01-01", "2023-12-31", 5_000_000_000),
            _pt("2024-01-01", "2024-12-31", 7_000_000_000),
            _pt("2024-07-01", "2024-09-30", 1_800_000_000, fp="Q3"),  # quarter — ignored
        ]}},
        # capex: primary tag empty for recent year, fallback carries it
        "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [
            _pt("2023-01-01", "2023-12-31", 1_000_000_000),
        ]}},
        "PaymentsToAcquireProductiveAssets": {"units": {"USD": [
            _pt("2024-01-01", "2024-12-31", 3_240_000_000),
        ]}},
    }
    hist = build_history({"facts": {"us-gaap": g}})
    assert hist["rnd"] == [{"year": 2023, "val": 5.0}, {"year": 2024, "val": 7.0}]
    # fallback backfills 2024, primary keeps 2023
    assert {r["year"]: r["val"] for r in hist["capex"]} == {2023: 1.0, 2024: 3.24}
    assert "acquisitions" not in hist  # no data -> metric dropped


def test_sec_facts_currency_conversion():
    g = {"Revenues": {"units": {"EUR": [
        _pt("2024-01-01", "2024-12-31", 10_000_000_000),  # 10B EUR -> ~10.8B USD
    ]}}}
    rev = _series(g, ["Revenues"], 6)
    assert rev == [{"year": 2024, "val": 10.8}]


from sources.yahoo_facts import _to_series, build_history as yf_build_history


class _FakeDF:
    """Minimal stand-in for a yfinance statement DataFrame (index + .loc rows)."""
    def __init__(self, rows):
        import datetime
        self.index = list(rows)
        self._rows = {k: {datetime.datetime(y, 12, 31): v for y, v in pairs}
                      for k, pairs in rows.items()}
        self.empty = not rows

    class _Loc:
        def __init__(self, outer):
            self.outer = outer

        def __getitem__(self, key):
            import pandas as pd
            return pd.Series(self.outer._rows[key])

    @property
    def loc(self):
        return _FakeDF._Loc(self)


def test_yahoo_facts_to_series_fx_and_abs():
    # KRW values -> USD billions; capex is a negative cash outflow -> abs.
    pairs = [(2024, 53_741_600_000_000), (2025, 52_153_100_000_000)]
    out = _to_series([(y, -v) for y, v in pairs], fx=1 / 1400.0)
    assert out == [{"year": 2024, "val": 38.39}, {"year": 2025, "val": 37.25}]


def test_yahoo_facts_build_history_picks_rows_and_skips_missing():
    inc = _FakeDF({"Total Revenue": [(2024, 300_000_000_000_000)],
                   "Net Income": [(2024, 33_000_000_000_000)]})  # no R&D row
    cf = _FakeDF({"Capital Expenditure": [(2024, -53_000_000_000_000)]})
    hist = yf_build_history(inc, cf, fx=1 / 1400.0)
    assert hist["revenue"] == [{"year": 2024, "val": 214.29}]
    assert hist["capex"] == [{"year": 2024, "val": 37.86}]
    assert "rnd" not in hist and "acquisitions" not in hist


from sources.derive import build_compare_radar


def test_compare_radar_uses_scores_only():
    companies = [{"id": i, "name": i.upper()} for i in ("a", "b", "c", "d", "e", "f", "g", "h")]
    scores = {"a": {"geopolitical": 20, "financial": 30, "cyber": 40, "esg": None, "supplierDependency": 50},
              "b": {"geopolitical": 40, "financial": 50, "cyber": 60},
              "c": {"geopolitical": 60, "financial": None, "cyber": 80},
              "d": {}}
    out = build_compare_radar(companies, scores)
    names = [x["entity"] for x in out["series"]]
    # best covered: Geopolitical, Cyber (3 each), then Financial / Supplier (tie at 2 vs 1 -> Financial)
    assert names == ["A", "B", "Sector Composite"] and out["insufficientData"] == ["C", "D", "E", "F", "G", "H"]
    assert [a["axis"] for a in out["series"][0]["axes"]] == ["Geopolitical", "Financial", "Cyber"]
    assert "ESG" in out["axesWithoutData"] and "Supplier Dependency" in out["axesWithoutData"]
    comp = out["series"][-1]["axes"]
    assert comp[0]["value"] == 30 and build_compare_radar(companies, scores) == out



from sources.materials_intel import enrich_material


def test_enrich_material_deep_fields_and_restrictions():
    m = {"id": "gallium", "name": "Gallium", "price": "$340/kg", "category": "Metal",
         "supplyRisk": "high", "concentration": 90,
         "topProducers": [{"country": "China", "share": 90}, {"country": "Japan", "share": 5}]}
    policies = [{"title": "China gallium/germanium export licensing", "authority": "MOFCOM",
                 "summary": "Export permits required for gallium."}]
    out = enrich_material(m, policies, {"China": 60, "Japan": 20})
    # computed, not curated (#112): producer risk = share-weighted WGI instability
    assert out["producerRisk"]["score"] == round((90 * 60 + 5 * 20) / 95) and out["producerRisk"]["coveredShare"] == 95
    assert out["supplyRiskScore"] == round((90 + 58) / 2) and out["supplyRisk"] == "high" and out["curatedRisk"] == "high"
    from sources.materials_intel import supply_risk
    assert supply_risk(80, {"score": 30}) == (55, "medium")
    assert supply_risk(80, {"score": 30}, restricted=True) == (55, "high")   # export control lifts one band
    assert supply_risk(None, {"score": 30}) == (None, None)
    assert "strategicImportance" not in out and "shortageStatus" not in out
    assert out["topProducerShare"] == 90
    no_wgi = enrich_material({**m, "supplyRisk": "medium"}, [], {})
    assert no_wgi["producerRisk"] is None and no_wgi["supplyRisk"] == "medium"     # nothing to compute: label kept
    assert out["globalProduction"] == "~600 t/yr" and out["recyclability"] == "low"
    assert out["alternatives"] and out["exportRestrictions"][0]["authority"] == "MOFCOM"
    assert "priceHistory" not in out and out["priceSource"] == "curated estimate, undated"   # no generated series (#96)
    # base fields preserved
    assert out["concentration"] == 90 and out["name"] == "Gallium"


from sources.supplier_intel import build_profiles, top_suppliers


def test_supplier_profiles_only_sourced_numbers():
    edges = [
        {"buyer": "TSMC", "supplier": "ASML", "tier": 1, "material": "EUV"},
        {"buyer": "TSMC", "supplier": "Applied Materials", "tier": 1, "material": "Etch"},
        {"buyer": "Intel", "supplier": "Applied Materials", "tier": 1, "material": "Etch"},
        {"buyer": "Intel", "supplier": "Mystery Co", "tier": 2, "material": "Gas"},
    ]
    scores = {"asml": {"financial": 20, "cyber": 30, "esg": None}}
    hz = {"Netherlands": 51, "USA": 70}.get
    profiles = build_profiles(edges, scores, {"asml": "asml"}, hazard_of=hz)
    by = {p["name"]: p for p in profiles}
    assert by["ASML"]["dependency"]["soleSource"] is True and by["ASML"]["tracked"] is True
    assert by["ASML"]["risk"]["financial"] == 20 and by["ASML"]["risk"]["esg"] is None
    assert by["ASML"]["risk"]["disaster"] == 51 and by["ASML"]["country"] == "Netherlands"
    amat = by["Applied Materials"]   # untracked: no invented financial/cyber/esg
    assert amat["risk"]["financial"] is None and amat["risk"]["cyber"] is None and amat["risk"]["disaster"] == 70
    unknown = by["Mystery Co"]       # unknown country, untracked: nothing at all
    assert unknown["overallRisk"] is None and unknown["overallBand"] is None and unknown["riskInputs"] == 0
    assert "totalSpend" not in amat and "performance" not in amat
    assert [r["name"] for r in top_suppliers(profiles)] == [p["name"] for p in profiles if p["overallRisk"] is not None][:5]


def test_inform_parse_and_latest_workflow():
    from sources import hazard as H
    assert H.parse([{"Iso3": "JPN", "IndicatorScore": 8.3}, {"Iso3": "X", "IndicatorScore": None}]) == {"JPN": 83}
    flows = [{"WorkflowId": 1, "Name": "INFORM Risk 2026", "WorkflowDate": "2026-01-01", "FlagGnaPublished": "x"},
             {"WorkflowId": 2, "Name": "INFORM Risk Mid 2026", "WorkflowDate": "2026-08-07", "FlagGnaPublished": "y"},
             {"WorkflowId": 3, "Name": "INFORM Severity", "WorkflowDate": "2026-09-01", "FlagGnaPublished": "z"}]
    assert H.latest_workflow(lambda *a, **k: flows) == (2, "INFORM Risk Mid 2026")


from ai.summary import generate as gen_summary


def test_generate_exec_summary_is_factual():
    ctx = {"name": "TSMC", "industry": "semiconductor",
           "scores": {"overall": 71, "band": "D", "geopolitical": 90, "supplierDependency": 60,
                      "cyber": 55, "financial": 30, "esg": 45, "customerDependency": 50},
           "topRisk": {"title": "Geopolitical tension in Taiwan (82)"},
           "hq": "Hsinchu, Taiwan"}
    s = gen_summary(ctx)
    assert "TSMC" in s and "band D" in s and "Taiwan" in s
    assert 40 <= len(s.split()) <= 120


from sources.scores import build_scores, overall_and_band, SCORE_WEIGHTS


def test_overall_and_band_weighted():
    subs = {"supplierDependency": 80, "customerDependency": 50, "esg": 40,
            "cyber": 70, "financial": 60, "geopolitical": 90}
    overall, band = overall_and_band(subs)
    assert 0 <= overall <= 100 and band in ("A", "B", "C", "D", "F")
    assert abs(sum(SCORE_WEIGHTS.values()) - 1.0) < 1e-6


def test_build_scores_leaves_unknown_factors_out():
    ctx = {"id": "tsmc", "name": "TSMC", "healthScore": 70, "exposure": "high",
           "esg": {"scope1": 2.2, "scope2": 8.1, "scope3": 12.4, "ethicalSourcing": "low"},   # no source
           "cyber": {"score": 65}, "edges": [], "geoTension": 17, "prevTrend": []}
    s = build_scores(ctx)
    assert s["customerDependency"] is None and s["supplierDependency"] is None and s["esg"] is None
    assert s["geopolitical"] == 17 and s["financial"] == 30 and s["cyber"] == 65
    assert s["overall"] == overall_and_band({"geopolitical": 17, "financial": 30, "cyber": 65})[0]
    assert build_scores({**ctx, "esg": {**ctx["esg"], "source": "CDP 2025"}})["esg"] is not None
    assert s["band"] == overall_and_band({k: s[k] for k in SCORE_WEIGHTS})[1]
    assert s["trend"] and s["trend"][-1]["value"] == s["overall"]


def test_build_scores_deterministic():
    ctx = {"id": "x", "name": "X", "healthScore": 50, "exposure": "medium", "esg": {},
           "cyber": {"score": 40}, "edges": [], "geoTension": None, "prevTrend": []}
    assert build_scores(ctx) == build_scores(ctx)


from sources.risks import build_risks, PLAYBOOK


def test_build_risks_derives_from_signals():
    ctx = {
        "id": "tsmc", "name": "TSMC",
        "cyber": {"score": 80, "kevHits": [{"id": "CVE-1", "name": "tsmc"}]},
        "policies": [{"title": "DUV export curbs", "targets": ["TSMC"], "severity": "high"}],
        "geoCountry": "Taiwan", "geoTension": 82,
        "supplierEdges": [{"buyer": "TSMC", "supplier": "Sole Co", "risk": "high", "material": "neon"}],
        "healthScore": 40,
    }
    risks = build_risks(ctx)
    cats = {r["category"] for r in risks}
    assert {"cyber", "regulatory", "geopolitical"} <= cats
    for r in risks:
        assert 0 <= r["severity"] <= 100 and 0.0 <= r["probability"] <= 1.0
        assert r["recommendedActions"] and r["source"] and r["category"] in PLAYBOOK


from sources.cyber import score_from_counts, band_for


def test_cyber_score_and_band():
    assert score_from_counts(cve_count=0, kev_count=0, breach_count=0) < 20
    assert score_from_counts(cve_count=25, kev_count=4, breach_count=2) > 70
    assert band_for(85) == "F" and band_for(10) == "A"


from sources.news_enrich import classify_news, enrich_item


def test_classify_news_taxonomy():
    assert classify_news("Ransomware attack cripples chipmaker network")[0] == "cyber-attack"
    assert classify_news("Company X to acquire rival in $5B deal")[0] == "m&a"
    assert classify_news("New fab expansion announced in Arizona")[0] == "factory-expansion"
    assert classify_news("Earthquake disrupts production in Taiwan")[0] == "disaster"
    assert classify_news("Workers strike over wages")[0] == "labor-strike"
    assert classify_news("Quarterly earnings beat expectations")[0] == "financial"
    assert classify_news("Some unremarkable headline")[0] == "general"


def test_enrich_item_scores_and_related():
    item = {"headline": "Ransomware attack hits NVIDIA suppliers in Taiwan", "company": "NVIDIA"}
    out = enrich_item(item, ["NVIDIA", "TSMC"])
    assert out["category"] == "cyber-attack"
    assert 0 <= out["impactScore"] <= 100 and out["impact"] in ("low", "medium", "high")
    assert 0.0 <= out["confidence"] <= 1.0
    assert "NVIDIA" in out["relatedCompanies"] and out["geo"] == "Taiwan"


from sources.opendart import classify


def test_opendart_classify_material_and_noise():
    # material M&A / corporate actions -> (label, severity)
    assert classify("주요사항보고서(회사합병결정)") == ("Merger", "high")
    assert classify("타법인주식및출자증권취득결정") == ("Acquisition of equity stake", "high")
    assert classify("주요사항보고서(자기주식취득결정)") == ("Share buyback", "medium")
    assert classify("단일판매ㆍ공급계약체결") == ("Major supply contract", "medium")
    # generic major-event report still surfaces
    assert classify("주요사항보고서(유상증자결정)") == ("Rights offering (capital raise)", "medium")
    # insider-ownership / holding noise -> dropped
    assert classify("임원ㆍ주요주주특정증권등소유상황보고서") is None
    assert classify("주식등의대량보유상황보고서") is None
    assert classify("분기보고서") is None


from sources.patentsview import normalize_patents


def test_normalize_patents():
    rows = normalize_patents("NVIDIA", total=1867,
                             cpc_counts={"G06": 934, "H01": 560, "G11": 373, "B60": 12})
    assert rows["company"] == "NVIDIA"
    assert rows["total"] == 1867
    assert rows["pending"] is None   # not estimated (#90)
    assert len(rows["categories"]) == 3
    assert rows["categories"][0]["count"] >= rows["categories"][1]["count"]


from sources.comtrade import _lane
from sources.derive import build_material_lanes, build_material_sankey, facility_hubs


def test_lane():
    s = _lane("Netherlands", "Taiwan", "Semiconductor Machinery", "air", 8.4e9)
    assert s["lane"] == "Netherlands → Taiwan"
    assert s["origin"] == "Netherlands" and s["destination"] == "Taiwan"
    assert s["mode"] == "air" and s["commodity"] == "Semiconductor Machinery"
    assert s["volume"] == "$8.4B/yr"
    assert s["risk"] == "high"  # Taiwan lane is chokepoint-adjacent


def test_material_sankey_matches_curated_producers():
    # The sourcing sankey must use the SAME producer shares as the Raw Materials
    # dataset so the two views stay consistent (photoresist = Japan, not Germany).
    materials = [{
        "name": "Photoresist", "concentration": 96, "usedIn": "Litho",
        "topProducers": [{"country": "Japan", "share": 78}, {"country": "USA", "share": 10}],
    }]
    sk = build_material_sankey(materials)
    names = [n["name"] for n in sk["nodes"]]
    assert "Photoresist" in names and "Japan" in names
    assert sk["unit"] == "% of supply"
    mat = names.index("Photoresist")
    inbound = {names[l["source"]]: l["value"] for l in sk["links"] if l["target"] == mat}
    assert inbound["Japan"] == 78 and inbound["USA"] == 10  # verbatim curated shares
    # no invented consumer column (#96)
    assert not any(n.endswith(" ") for n in names) and len(sk["links"]) == 2


def test_material_sankey_thickness_is_traded_value():
    from sources.comtrade import trade_values
    prods = trade_values([{"country": "China", "share": 90}, {"country": "Japan", "share": 5}], {"China": 2.5e9, "USA": 1e6})
    assert prods[0]["tradeValueUsd"] == 2500000000 and prods[1]["tradeValueUsd"] is None   # no row -> None, not 0
    mats = [{"name": "Gallium", "concentration": 95, "topProducers": prods, "trade": {"year": 2024}},
            {"name": "CoWoS", "concentration": 85, "topProducers": [{"country": "Taiwan", "share": 85}]}]
    sk = build_material_sankey(mats)
    names = [n["name"] for n in sk["nodes"]]
    by = {(names[l["source"]], names[l["target"]]): l for l in sk["links"]}
    assert sk["unit"] == "$M imported in 2024"
    assert by[("China", "Gallium")]["value"] == 2500.0 and by[("China", "Gallium")]["share"] == 90
    assert by[("Japan", "Gallium")]["noTrade"] is True and by[("Japan", "Gallium")]["value"] == 0
    assert by[("Taiwan", "CoWoS")]["noTrade"] is True                     # units never mixed


def test_material_lanes_go_to_facility_hubs_without_invented_value():
    facilities = [{"country": "Taiwan"}, {"country": "Taiwan"}, {"country": "USA"}, {"country": "Japan"}]
    assert facility_hubs(facilities) == [("Taiwan", 2), ("Japan", 1), ("USA", 1)]
    mats = [{"name": "Photoresist", "category": "Chemical", "concentration": 90,
             "topProducers": [{"country": "Japan", "share": 78}, {"country": "Taiwan", "share": 10}]}]
    lanes = build_material_lanes(mats, facilities, [{"country": "Japan", "tension": 12}])
    assert [(l["origin"], l["destination"]) for l in lanes] == [("Japan", "Taiwan"), ("Taiwan", "Japan")]
    assert lanes[0]["volume"] == "78% of supply" and lanes[0]["mode"] == "air" and "$" not in lanes[0]["volume"]


from sources.gdelt import normalize_article


def test_normalize_article():
    n = normalize_article(
        {"title": "TSMC to expand Arizona fab amid export control tension",
         "seendate": "20260706T010000Z"},
        company="TSMC", idx=3, now_epoch=1_782_000_000)
    assert n["id"] == "n3" and n["company"] == "TSMC"
    assert n["impact"] == "high"          # matches 'export control' keyword
    assert n["headline"].startswith("TSMC to expand")
    assert n["ago"].endswith(" ago")


from sources.derive import build_kpis


def test_build_kpis_are_counts_only():
    seeded = [{"label": "Companies Tracked", "value": "99", "icon": "Building2", "accent": "#3b82f6"},
              {"label": "Facilities Worldwide", "value": "1,246", "icon": "Factory", "accent": "#34d399"},
              {"label": "Suppliers & Vendors Monitored", "value": "1,320", "icon": "Users", "accent": "#a78bfa"}]
    from sources.derive import kpi_counts
    counts = kpi_counts([{}] * 10, [], [{"country": "China"}] * 1200, [], [], [], [], [])
    by = {k["label"]: k for k in build_kpis(seeded, counts)}
    assert by["Companies Tracked"]["value"] == "10" and by["Companies Tracked"]["icon"] == "Building2"
    assert by["Facilities Worldwide"]["value"] == "1,200"
    assert by["Suppliers & Vendors Monitored"]["value"] == "—"          # nothing to count: no seeded number
    assert counts["Countries Monitored"] == 1


import pandas as pd

from sources.yahoo import REVENUE_ROWS, _ttm


def _stmt(rows: dict) -> pd.DataFrame:
    cols = pd.to_datetime(["2026-09-30", "2026-06-30", "2026-03-31", "2025-12-31", "2025-09-30"])
    return pd.DataFrame(rows, index=cols).T


def test_ttm_falls_back_when_total_revenue_is_missing():
    # Yahoo's quarterly statement for NVDA has "Operating Revenue" only (#55).
    df = _stmt({"Operating Revenue": [10.0, 20.0, 30.0, 40.0, 999.0]})
    assert _ttm(df, REVENUE_ROWS) == 100.0


def test_ttm_prefers_the_first_row_with_data():
    df = _stmt({"Total Revenue": [1.0, 1.0, 1.0, 1.0, 1.0],
                "Operating Revenue": [9.0, 9.0, 9.0, 9.0, 9.0]})
    assert _ttm(df, REVENUE_ROWS) == 4.0
    empty_first = _stmt({"Total Revenue": [None] * 5, "Operating Revenue": [2.0] * 5})
    assert _ttm(empty_first, REVENUE_ROWS) == 8.0


def test_ttm_is_zero_when_no_row_exists():
    assert _ttm(_stmt({"Cost Of Revenue": [1.0] * 5}), REVENUE_ROWS) == 0.0
    assert _ttm(_stmt({"Total Revenue": [5.0] * 5}), "Total Revenue") == 20.0  # single label still works


# ── GDELT → Yahoo Finance news fallback (#70) ─────────────────────────
import pytest

import sources.gdelt as gdelt_mod
from sources.gdelt import normalize_yahoo_item, yahoo_news

NOW = 1_765_800_000  # 2025-12-15T12:00:00Z


def _no_cloud(ents, industry):
    raise RuntimeError("GDELT_CLOUD_API_KEY not set")


def _yitem_new(title, iso, provider="Motley Fool"):
    return {"id": "x", "content": {"title": title, "pubDate": iso, "provider": {"displayName": provider}}}


def _yitem_old(title, epoch, publisher="Reuters"):
    return {"title": title, "providerPublishTime": epoch, "publisher": publisher}


def test_normalize_yahoo_item_both_feed_shapes():
    a = normalize_yahoo_item(_yitem_new("Nvidia faces export control probe", "2025-12-15T10:00:00Z"),
                             company="NVIDIA", idx=2, now_epoch=NOW)
    assert a["id"] == "n2" and a["company"] == "NVIDIA"
    assert a["impact"] == "high" and a["impactLabel"] == "Market Impact: High"
    assert a["date"] == "2025-12-15T10:00:00Z" and a["ago"] == "2h ago"
    assert a["provider"] == "Motley Fool"
    b = normalize_yahoo_item(_yitem_old("TSMC revenue climbs", NOW - 3 * 86400), company="TSMC", idx=1, now_epoch=NOW)
    assert b["impact"] == "low" and b["ago"] == "3d ago" and b["provider"] == "Reuters"


def test_normalize_yahoo_item_rejects_untitled_or_undated():
    assert normalize_yahoo_item({"content": {"title": "", "pubDate": "2025-12-15T10:00:00Z"}}, "X", 1) is None
    assert normalize_yahoo_item({"content": {"title": "Headline"}}, "X", 1) is None
    assert normalize_yahoo_item({"content": {"title": "Headline", "pubDate": "not a date"}}, "X", 1) is None


def test_yahoo_news_attributes_dedupes_caps_and_sorts():
    feeds = {
        "NVDA": [_yitem_new(f"Nvidia story {i}", f"2025-12-15T0{i}:00:00Z") for i in range(6)]
                + [_yitem_new("Dow futures slip on rate worries", "2025-12-15T09:50:00Z")],  # names no one → dropped
        "TSM": [_yitem_new("TSMC and AMD shared headline", "2025-12-15T09:30:00Z"),
                _yitem_new("TSMC story", "2025-12-14T08:00:00Z")],
        "AMD": [_yitem_new("TSMC and AMD shared headline", "2025-12-15T09:45:00Z"),  # duplicate → dropped
                _yitem_new("Nvidia beats AMD in benchmark", "2025-12-15T08:30:00Z")],  # AMD feed, names Nvidia first
    }
    ents = [{"name": "NVIDIA", "ticker": "NVDA"}, {"name": "TSMC", "ticker": "TSM"},
            {"name": "AMD", "ticker": "AMD"}, {"name": "Private Co", "ticker": None}]
    out = yahoo_news(ents, per_company=4, fetch=lambda t: feeds[t], pause_s=0)
    heads = [n["headline"] for n in out]
    assert "Dow futures slip on rate worries" not in heads                # no tracked company named
    assert [n["company"] for n in out].count("NVIDIA") == 4               # capped per named company
    assert "Nvidia beats AMD in benchmark" not in heads                   # NVIDIA already at its cap
    assert heads.count("TSMC and AMD shared headline") == 1               # deduplicated
    dates = [n["date"] for n in out]
    assert dates == sorted(dates, reverse=True)                           # newest first
    assert [n["id"] for n in out] == [f"n{i}" for i in range(1, len(out) + 1)]


def test_yahoo_news_attribution_follows_the_headline_not_the_feed():
    feeds = {"AMD": [_yitem_new("Nvidia unveils new GPU", "2025-12-15T10:00:00Z"),
                     _yitem_new("Samdisk results beat estimates", "2025-12-15T09:00:00Z")]}
    ents = [{"name": "NVIDIA", "ticker": None}, {"name": "AMD", "ticker": "AMD"}]
    out = yahoo_news(ents, fetch=lambda t: feeds[t], pause_s=0)
    assert [(n["company"], n["headline"]) for n in out] == [("NVIDIA", "Nvidia unveils new GPU")]  # whole-word match only


def test_yahoo_news_survives_one_ticker_failing():
    def fetch(t):
        if t == "BAD":
            raise RuntimeError("boom")
        return [_yitem_new("Good news", "2025-12-15T10:00:00Z")]
    out = yahoo_news([{"name": "Bad", "ticker": "BAD"}, {"name": "Good", "ticker": "OK"}], fetch=fetch, pause_s=0)
    assert [n["company"] for n in out] == ["Good"]


def test_run_falls_back_to_yahoo_when_gdelt_fails(monkeypatch):
    monkeypatch.setattr(gdelt_mod.entities, "load", lambda industry: [{"name": "NVIDIA", "ticker": "NVDA"}])

    def gdelt_429(ents, industry):
        raise RuntimeError("429 Client Error: Too Many Requests")
    yahoo_items = [{"id": "n1", "company": "NVIDIA", "headline": "From Yahoo"}]
    assert gdelt_mod.run("semiconductor", cloud=_no_cloud, gdelt=gdelt_429, yahoo=lambda ents: yahoo_items) == {"news": yahoo_items}
    # GDELT reachable but nothing attributable → also falls back
    assert gdelt_mod.run("semiconductor", cloud=_no_cloud, gdelt=lambda e, i: [], yahoo=lambda ents: yahoo_items) == {"news": yahoo_items}


def test_run_prefers_gdelt_and_fails_loudly_when_both_empty(monkeypatch):
    monkeypatch.setattr(gdelt_mod.entities, "load", lambda industry: [])
    g = [{"id": f"n{i}", "company": "X", "headline": f"From GDELT {i}", "date": f"2025-12-{10+i}"} for i in range(10)]
    called = []
    assert len(gdelt_mod.run("ai", cloud=_no_cloud, gdelt=lambda e, i: g, yahoo=lambda ents: called.append(1) or [])["news"]) == 10
    assert not called                                                 # Yahoo not touched when GDELT works
    with pytest.raises(RuntimeError, match="no news"):
        gdelt_mod.run("ai", cloud=_no_cloud, gdelt=lambda e, i: [], yahoo=lambda ents: [])


# ── GDELT Cloud stories (#72) ─────────────────────────────────────────
import sources.gdelt_cloud as gc


class _Resp:
    def __init__(self, status=200, body=None, cost=4):
        self.status_code, self._body, self.headers = status, body or {"data": []}, {"x-quota-cost": str(cost)}
        self.ok = status < 400

    def json(self):
        return self._body


@pytest.fixture
def cloud_env(monkeypatch, tmp_path):
    monkeypatch.setattr(gc, "CACHE_DIR", tmp_path)
    monkeypatch.setenv("GDELT_CLOUD_API_KEY", "test-key")
    monkeypatch.setenv("GDELT_CLOUD_QU_BUDGET", "10")
    return tmp_path


def _story(title, date="2025-12-14", refs=(), domain="reuters.com"):
    return {"title": title, "story_date": date, "processed_at": date + "T06:00:00Z",
            "entity_refs": [{"name": r} for r in refs], "top_articles": [{"domain": domain}]}


ENTS = [{"name": "NVIDIA"}, {"name": "SK hynix"}, {"name": "AMD"}]


def test_cloud_normalize_credits_title_then_entity_links():
    a = gc.normalize_story(_story("US indicts executive in Nvidia chip-smuggling case"), ENTS, now_epoch=NOW)
    assert a["company"] == "NVIDIA" and a["impact"] == "high" and a["provider"] == "GDELT Cloud · reuters.com"
    b = gc.normalize_story(_story("New wafer fab planned in Japan", refs=["SK hynix"]), ENTS)
    assert b["company"] == "SK hynix"
    assert gc.normalize_story(_story("Samdisk profits rise"), ENTS) is None       # whole-word only
    assert gc.normalize_story({"title": "Nvidia", "story_date": None}, ENTS) is None


def test_cloud_news_dedupes_caps_sorts():
    stories = [_story(f"Nvidia story {i}", f"2025-12-1{i}") for i in range(7)] + \
              [_story("AMD launches chip", "2025-12-13"), _story("AMD launches chip", "2025-12-12")]
    out = gc.news(ENTS, "semiconductor", per_company=5, fetch=lambda ind: stories)
    assert [n["company"] for n in out].count("NVIDIA") == 5
    assert [n["headline"] for n in out].count("AMD launches chip") == 1
    assert [n["date"] for n in out] == sorted((n["date"] for n in out), reverse=True)
    assert [n["id"] for n in out] == [f"n{i}" for i in range(1, len(out) + 1)]


def test_cloud_fetch_spends_within_budget_and_caches(cloud_env):
    calls = []

    def http(params, key):
        calls.append((params, key))
        return _Resp(body={"data": [_story("Nvidia news")]}, cost=4)
    assert len(gc.fetch_stories("semiconductor", http_get=http)) == 1
    assert gc.fetch_stories("semiconductor", http_get=http)                  # cache hit: no second call
    assert len(calls) == 1 and calls[0][1] == "test-key" and calls[0][0]["limit"] == 100
    assert gc.read_ledger()["used"] == 4
    gc.fetch_stories("ai", http_get=http)                                     # 8 of 10 used
    with pytest.raises(gc.Unavailable, match="budget"):
        gc.fetch_stories("battery", http_get=http)                            # 8 + 4 > 10: refused
    assert len(calls) == 2


def test_cloud_fetch_stops_after_access_denied_and_hides_key(cloud_env):
    def denied(params, key):
        return _Resp(403, {"code": "PROGRAMMATIC_ACCESS_DENIED"}, cost=0)
    with pytest.raises(gc.Unavailable) as e:
        gc.fetch_stories("semiconductor", http_get=denied)
    assert "PROGRAMMATIC_ACCESS_DENIED" in str(e.value) and "test-key" not in str(e.value)
    with pytest.raises(gc.Unavailable, match="stopped earlier"):
        gc.fetch_stories("ai", http_get=lambda p, k: pytest.fail("must not call again"))


def test_cloud_fetch_without_key(cloud_env, monkeypatch):
    monkeypatch.delenv("GDELT_CLOUD_API_KEY")
    with pytest.raises(gc.Unavailable, match="not set"):
        gc.fetch_stories("semiconductor", http_get=lambda p, k: pytest.fail("no call without key"))


def test_run_prefers_cloud_then_falls_back(monkeypatch):
    monkeypatch.setattr(gdelt_mod.entities, "load", lambda industry: ENTS)
    c = [{"id": "n", "company": "NVIDIA", "headline": f"Cloud {i}", "date": f"2025-12-{10+i}"} for i in range(10)]
    g = [{"id": "n", "company": "NVIDIA", "headline": f"GDELT {i}", "date": f"2025-12-{10+i}"} for i in range(10)]
    out = gdelt_mod.run("semiconductor", cloud=lambda e, i: c, gdelt=lambda e, i: pytest.fail("x"),
                        yahoo=lambda e: pytest.fail("x"))["news"]
    assert {n["headline"] for n in out} == {f"Cloud {i}" for i in range(10)}   # later sources untouched
    out = gdelt_mod.run("semiconductor", cloud=_no_cloud, gdelt=lambda e, i: g,
                        yahoo=lambda e: pytest.fail("x"))["news"]
    assert {n["headline"] for n in out} == {f"GDELT {i}" for i in range(10)}


def test_run_tops_up_a_thin_feed_from_the_next_source(monkeypatch):
    monkeypatch.setattr(gdelt_mod.entities, "load", lambda industry: ENTS)
    c = [{"id": "x", "company": "NVIDIA", "headline": f"Cloud {i}", "date": f"2025-12-1{i}"} for i in range(3)]
    y = [{"id": "y", "company": "AMD", "headline": "Cloud 1", "date": "2025-12-11"}] + \
        [{"id": "y", "company": "AMD", "headline": f"Yahoo {i}", "date": f"2025-12-0{i}"} for i in range(9)]
    out = gdelt_mod.run("semiconductor", cloud=lambda e, i: c, gdelt=_no_cloud, yahoo=lambda e: y)["news"]
    heads = [n["headline"] for n in out]
    assert len(out) == 12 and heads.count("Cloud 1") == 1               # topped up, deduplicated
    assert heads[:3] == ["Cloud 2", "Cloud 1", "Cloud 0"]                 # newest first
    assert [n["id"] for n in out] == [f"n{i}" for i in range(1, 13)]


# ── SEC-filing suppliers/customers via GDELT Cloud (#74) ──────────────
import sources.gdelt_relationships as gr

REL_ENTS = [{"id": "nvidia", "name": "NVIDIA"}, {"id": "tsmc", "name": "TSMC"}, {"id": "skhynix", "name": "SK hynix"}]
NV = REL_ENTS[0]


def _rel(name, rel, direction, conf=0.98, seen="2026-02-25", doc="10-K Item 1 (Business)"):
    return {"name": name, "relationship": rel, "direction": direction, "confidence": conf,
            "last_seen_date": seen, "source": {"document": doc, "url": "https://www.sec.gov/x"}}


def test_relationship_direction_and_filtering():
    rows = [_rel("TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD", "supplier", "out"),   # own filing: supplier
            _rel("RAMBUS INC", "customer", "in"),                                    # their filing: NVIDIA is customer
            _rel("Super Micro Computer, Inc.", "supplier", "in"),                    # their filing: NVIDIA supplies them
            _rel("Dell Technologies Inc.", "customer", "out"),                       # own filing: customer
            _rel("Anthropic, PBC", "partner", "in"),                                 # partner: dropped
            _rel("Low Conf Corp", "supplier", "out", conf=0.75),                     # below floor: dropped
            _rel("NVIDIA CORP", "supplier", "in")]                                   # itself: dropped
    out = {(i["side"], i["counterpart"]): i for i in gr.normalize(rows, NV, REL_ENTS)}
    assert set(out) == {("upstream", "TSMC"), ("upstream", "Rambus"),
                        ("downstream", "Super Micro Computer"), ("downstream", "Dell Technologies")}
    assert out[("upstream", "TSMC")]["statedBy"] == "company"
    assert out[("upstream", "Rambus")]["statedBy"] == "counterpart"
    assert out[("upstream", "TSMC")]["url"].startswith("https://www.sec.gov/")


def test_relationship_names_and_dedupe():
    assert gr.display_name("SK hynix Inc.", REL_ENTS) == "SK hynix"
    assert gr.display_name("HP INC", REL_ENTS) == "HP"
    assert gr.display_name("Hewlett Packard Enterprise Co", REL_ENTS) == "Hewlett Packard Enterprise"
    rows = [_rel("Coherent Corp.", "supplier", "in", seen="2026-08-14"),
            _rel("COHERENT CORP", "supplier", "in", seen="2025-01-01")]
    out = gr.normalize(rows, NV, REL_ENTS)
    assert len(out) == 1 and out[0]["lastSeen"] == "2026-08-14"       # newest kept


def test_relationships_run_caps_new_calls_and_keeps_previous(monkeypatch, tmp_path):
    monkeypatch.setattr(gr.gdelt_cloud, "CACHE_DIR", tmp_path)
    ents = [{"id": f"c{i}", "name": f"Co{i}"} for i in range(4)]
    monkeypatch.setattr(gr.entities, "load", lambda industry: ents)
    called = []

    def fetch(e):
        called.append(e["name"])
        return [_rel("Acme Parts Inc", "supplier", "out")]
    prev = [{"company": "Co3", "counterpart": "Old Supplier", "side": "upstream"}]
    items = gr.run("semiconductor", fetch_fn=fetch, previous=prev)["filingRelationships"]
    assert called == ["Co0", "Co1"]                                   # at most 2 uncached per run
    assert {(i["company"], i["counterpart"]) for i in items} == {("Co0", "Acme Parts"), ("Co1", "Acme Parts"),
                                                                  ("Co3", "Old Supplier")}


def test_relationships_run_stops_when_budget_spent(monkeypatch, tmp_path):
    monkeypatch.setattr(gr.gdelt_cloud, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(gr.entities, "load", lambda industry: [{"id": "a", "name": "A"}, {"id": "b", "name": "B"}])
    called = []

    def fetch(e):
        called.append(e["name"])
        raise gr.gdelt_cloud.Unavailable("QU budget reached (150/150)")
    assert gr.run("ai", fetch_fn=fetch, previous=[])["filingRelationships"] == []
    assert called == ["A"]                                            # no further attempts


def test_relationships_fetch_uses_budgeted_cached_call(cloud_env):
    calls = []

    def http(params, key, url=None):
        calls.append(url)
        return _Resp(body={"success": True, "data": {"relationships": {"items": [_rel("TSMC", "supplier", "out")]}}}, cost=4)
    assert gr.fetch(NV, http_get=http)[0]["name"] == "TSMC"
    assert gr.fetch(NV, http_get=http)                                # 30-day cache: no second call
    assert calls == ["https://gdeltcloud.com/api/v2/entities/NVIDIA/relationships"] and gr.LIMIT == 50
    assert gr.gdelt_cloud.read_ledger()["used"] == 4


def test_relationship_names_map_across_industries_longest_first():
    known = REL_ENTS + [{"id": "microsoft", "name": "Microsoft"}, {"id": "samsung", "name": "Samsung"},
                        {"id": "samsungsdi", "name": "Samsung SDI"}]
    assert gr.display_name("MICROSOFT CORP", known) == "Microsoft"
    assert gr.display_name("SAMSUNG SDI CO., LTD.", known) == "Samsung SDI"
    assert gr.display_name("Samsung Electronics Co., LTD.", known) == "Samsung"


def test_relationship_aliases_map_and_fetch(cloud_env):
    alpha = {"id": "alphabet", "name": "Alphabet", "aliases": ["Google"]}
    known = REL_ENTS + [alpha]
    assert gr.display_name("GOOGLE LLC", known) == "Alphabet"
    assert gr.display_name("Google Cloud Platform", known) == "Alphabet"
    calls = []

    def http(params, key, url=None):
        calls.append(url)
        items = [] if url.endswith("/Alphabet/relationships") else [_rel("SKYWORKS SOLUTIONS, INC.", "customer", "in")]
        return _Resp(body={"data": {"relationships": {"items": items}}}, cost=2)
    rows = gr.fetch(alpha, http_get=http)
    assert [c.rsplit("/", 2)[1] for c in calls] == ["Alphabet", "Google"]          # name, then each alias
    assert gr._is_cached(alpha)                                                      # both cached
    out = gr.normalize(rows + [_rel("Google LLC", "supplier", "out")], alpha, known)
    assert [(i["side"], i["counterpart"]) for i in out] == [("upstream", "Skyworks Solutions")]  # self dropped


def test_relationship_partners_kept_without_direction(cloud_env):
    pltr = {"id": "palantir", "name": "Palantir", "partners": True}
    assert [k for _, k, _ in gr._queries(pltr)] == ["customer,supplier", "partner,counterparty,material_event"]
    assert [k for _, k, _ in gr._queries({"id": "x", "name": "X"})] == ["customer,supplier"]   # opt-in only
    rows = [_rel("LEAR CORP", "partner", "in"),
            {**_rel("Nebius Group N.V.", "material_event", "in", doc="Form 8-K"), "event_type": "material_agreement"},
            _rel("U.S. federal government", "customer", "out")]
    out = {i["counterpart"]: i for i in gr.normalize(rows, pltr, REL_ENTS)}
    assert out["Lear"]["side"] == "partner" and out["Lear"]["kind"] == "partner"
    assert out["Nebius"]["side"] == "partner" and out["Nebius"]["event"] == "material agreement"
    assert out["U.S. federal government"]["side"] == "downstream" and out["U.S. federal government"]["kind"] is None


# ── Per-company news (#80) ────────────────────────────────────────────
import sources.company_news as cn

PLTR = {"id": "palantir", "name": "Palantir", "ticker": "PLTR", "deep": True}


def test_company_news_yahoo_keeps_only_headlines_naming_the_company():
    feed = [_yitem_new("Palantir wins Army contract", "2025-12-15T10:00:00Z"),
            _yitem_new("Dow futures slip", "2025-12-15T09:00:00Z")]
    feed[0]["content"]["canonicalUrl"] = {"url": "https://finance.yahoo.com/x"}
    out = cn.yahoo_items(PLTR, fetch=lambda t: feed)
    assert [n["headline"] for _, n in out] == ["Palantir wins Army contract"]
    assert out[0][1]["url"] == "https://finance.yahoo.com/x"


def test_company_news_deep_search_filters_and_budgets(cloud_env):
    stories = [_story("Palantir expands NATO deal", "2025-12-14"),
               _story("Defense AI spending rises", "2025-12-13", refs=["Palantir Technologies"]),
               _story("Unrelated chip story", "2025-12-12")]
    calls = []

    def http(params, key, url=None):
        calls.append(params)
        return _Resp(body={"data": stories}, cost=4)
    out = cn.deep_items(PLTR, http_get=http)
    assert [n["headline"] for _, n in out] == ["Palantir expands NATO deal", "Defense AI spending rises"]
    assert calls[0]["search"] == "Palantir" and calls[0]["days"] == 30
    cn.deep_items(PLTR, http_get=http)
    assert len(calls) == 1                                                     # cached
    assert cn.gdelt_cloud.read_ledger()["used"] == 4


def test_company_news_run_merges_dedupes_and_keeps_previous_on_failure(monkeypatch):
    other = {"id": "acme", "name": "Acme", "ticker": "ACME"}
    monkeypatch.setattr(cn.entities, "load", lambda industry: [PLTR, other])
    a = {"id": "x", "company": "Palantir", "headline": "Palantir up", "date": "2025-12-15T10:00:00Z"}
    b = {"id": "y", "company": "Palantir", "headline": "Palantir up", "date": "2025-12-14T10:00:00Z"}
    c = {"id": "z", "company": "Palantir", "headline": "Palantir deal", "date": "2025-12-13T10:00:00Z"}

    def yahoo(e):
        if e["id"] == "acme":
            raise RuntimeError("boom")
        return [(2.0, dict(a)), (0.5, dict(c))]
    out = cn.run("ai", yahoo=yahoo, deep=lambda e: [(1.0, dict(b))], doc=lambda e: [], hn=lambda e: [], china=lambda e: [], pause_s=0,
                 previous={"acme": [{"headline": "old"}]})["companyNews"]
    assert [n["headline"] for n in out["palantir"]] == ["Palantir up", "Palantir deal"]   # deduped, newest first
    assert [n["id"] for n in out["palantir"]] == ["c1", "c2"]
    assert "category" in out["palantir"][0]                                              # scored
    assert out["acme"] == [{"headline": "old"}]                                           # failure keeps previous


from sources.quarterly import build_series, build_health, quarter_label


def test_quarterly_series_is_real_quarters_in_usd_billions():
    rev = {"2026-01-31": 68.127e9, "2026-04-30": 81.615e9, "2026-07-31": 96.221e9}
    s = build_series(rev, {"2026-07-31": 50e9}, {}, {"2026-07-31": 5e9}, {"2026-07-31": -2e9}, fx=1.0)
    assert [p["period"] for p in s] == ["Q1'26", "Q2'26", "Q3'26"]
    assert s[-1] == {"period": "Q3'26", "end": "2026-07-31", "revenue": 96.221, "profit": 50.0,
                     "opIncome": None, "rnd": 5.0, "capex": 2.0}
    assert s[0]["profit"] is None                         # missing stays missing
    assert build_series(rev, {}, {}, {}, {}, fx=0.5)[0]["revenue"] == pytest.approx(34.0635, abs=1e-3)
    assert quarter_label("2025-12-28") == "Q4'25"


def test_financial_health_from_reported_ratios():
    q = ["2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"]
    rev = dict(zip(q, [100, 110, 120, 130, 125]))
    profit = dict(zip(q, [10, 11, 12, 13, 12.5]))         # 10% TTM net margin
    h = build_health(rev, profit, {"2026-06-30": 200}, {"2026-06-30": 100},
                     {"2026-06-30": 50}, {"2026-06-30": 100})
    assert h["inputs"] == {"netMargin": 0.1, "revenueGrowth": 0.25, "currentRatio": 2.0, "debtToEquity": 0.5}
    # sub-scores 50, 90, 70.6, 75 -> mean 71
    assert h["score"] == 71 and h["asOf"] == "2026-06-30" and "net margin" in h["method"]
    # a skipped quarter must not be read as year-on-year
    gappy = dict(zip(["2025-03-31", "2025-09-30", "2025-12-31", "2026-03-31", "2026-06-30"], [1, 1, 1, 1, 1]))
    assert "revenueGrowth" not in (build_health(gappy, gappy, {"2026-06-30": 2}, {"2026-06-30": 1}, {}, {}) or {"inputs": {}})["inputs"]
    assert build_health({"2026-06-30": 1}, {}, {}, {}, {}, {}) is None   # too few inputs: no score
    neg = build_health(rev, profit, {"2026-06-30": 1}, {"2026-06-30": 1}, {"2026-06-30": 9}, {"2026-06-30": -5})
    assert neg["inputs"]["debtToEquity"] == 2.0                          # negative equity scores worst


def test_scores_without_financials_leave_factor_out_and_never_seed_history():
    ctx = {"id": "x", "name": "X", "healthScore": None, "esg": {}, "cyber": {"score": 40},
           "edges": [], "geoTension": 60, "prevTrend": [{"period": "2026-01", "value": 12}]}
    s = build_scores(ctx)
    assert s["financial"] is None
    assert s["overall"] == overall_and_band({k: s[k] for k in SCORE_WEIGHTS})[0]
    assert [p["period"] for p in s["trend"]] == [s["trend"][-1]["period"]]   # seeded point dropped
    assert s["trend"][-1]["computed"] is True


from sources import filing_quarters as FQ
from sources.quarterly import merge_sources


def _fact(start, end, val, form="10-Q", filed="2026-01-01", accn="0001-26-000001"):
    return {"start": start, "end": end, "val": val, "form": form, "filed": filed, "accn": accn}


def test_sec_quarters_reported_and_derived_from_year_to_date():
    facts = {"facts": {"us-gaap": {
        "Revenues": {"units": {"USD": [
            _fact("2025-01-01", "2025-03-31", 10), _fact("2025-04-01", "2025-06-30", 12),
            _fact("2025-01-01", "2025-09-30", 33),                                   # 9M YTD only
            _fact("2025-01-01", "2025-12-31", 48, form="10-K", accn="0001-26-000009"),
            _fact("2025-01-01", "2025-03-31", 11, filed="2026-05-01")]}},           # restated later
        "PaymentsToAcquirePropertyPlantAndEquipment": {"units": {"USD": [
            _fact("2025-01-01", "2025-03-31", 2), _fact("2025-01-01", "2025-06-30", 5)]}}}}}
    cur, q = FQ.sec_quarters(facts)
    assert cur == "USD"
    rev = {e: p["val"] for e, p in q["revenue"].items()}
    assert rev == {"2025-03-31": 11, "2025-06-30": 12, "2025-12-31": 15}   # restated Q1; Q4 = 48 − 33
    assert q["revenue"]["2025-12-31"]["derived"] and q["revenue"]["2025-12-31"]["form"] == "10-K"
    assert {e: p["val"] for e, p in q["capex"].items()} == {"2025-03-31": 2, "2025-06-30": 3}


def test_dart_rows_give_quarters_and_q4_from_annual():
    row = lambda n, a, add=None, rc="20261116001482": {"fs_div": "CFS", "account_nm": n,  # noqa: E731
                                                          "thstrm_amount": a, "thstrm_add_amount": add, "rcept_no": rc}
    q = FQ.dart_rows_to_quarters({
        (2025, "11014"): [row("매출액", "195,253", "500,626")],
        (2025, "11011"): [row("매출액", "700,000", rc="20260310000001")],
        (2026, "11013"): [row("당기순이익(손실)", "75,136"),
                          {**row("지배기업의 소유주지분", "-481"), "account_id": "ifrs-full_ProfitLossAttributableToOwnersOfParent"}]})
    assert q["revenue"]["2025-09-30"]["val"] == 195253
    assert q["revenue"]["2025-12-31"]["val"] == 700000 - 500626 and q["revenue"]["2025-12-31"]["derived"]
    assert q["revenue"]["2025-09-30"]["filed"] == "2026-11-16"
    assert q["revenue"]["2025-09-30"]["url"].endswith("rcpNo=20261116001482")
    assert q["profit"]["2026-03-31"]["form"] == "DART Q1 report"
    assert q["profit"]["2026-03-31"]["val"] == -481            # attributable to owners, not total


def test_compare_and_merge_prefer_the_filing():
    filing = {"revenue": {"2026-07-26": {"val": 96.221e9, "form": "10-Q", "accn": "0001045810-26-000001"},
                          "2026-10-25": {"val": 115.844e9, "form": "10-Q", "accn": "0001045810-26-000002"}}}
    yahoo = {"revenue": {"2026-07-31": 96.221e9 * 1.05}, "rnd": {"2026-07-31": 5e9}}
    rows = FQ.compare(filing, yahoo, fx=1.0)
    assert rows == [{"end": "2026-07-26", "revenue": {"filing": 96.221, "yahoo": 101.032, "diffPct": 5.0}}]
    vals, cites = merge_sources(filing, yahoo, "0001045810")
    assert vals["revenue"]["2026-07-26"] == 96.221e9            # filing wins over Yahoo
    assert vals["rnd"] == {"2026-07-26": 5e9}                    # Yahoo fills a missing line item
    assert cites["2026-10-25"]["url"].startswith("https://www.sec.gov/Archives/edgar/data/1045810/")


def test_twse_year_to_date_check():
    rows = [{"公司代號": "2330", "年度": "115", "季別": "3", "營業收入": "3,898,726,974.00",
             "營業利益（損失）": "2302013957.00", "淨利（淨損）歸屬於母公司業主": "2042106112.00"}]
    ytd = FQ.twse_ytd(rows, "2330")
    assert ytd["end"] == "2026-09-30" and ytd["revenue"] == 3898726974000.0
    yahoo = {"revenue": {"2026-03-31": 1.0e12, "2026-06-30": 1.3e12, "2026-09-30": 1.598726974e12},
             "profit": {"2026-06-30": 1.0e12}}                    # profit quarters incomplete
    row = FQ.compare_ytd(ytd, yahoo, fx=1.0)
    assert row["revenue"]["diffPct"] == 0.0 and "profit" not in row
    assert FQ.twse_ytd(rows, "9999") is None


def test_ttm_row_needs_four_consecutive_quarters():
    from sources.quarterly import ttm_row
    q = lambda end, r: {"end": end, "revenue": r, "profit": 1.0, "rnd": None, "capex": 0.5, "source": "SEC 10-Q"}  # noqa: E731
    pts = [q("2025-12-31", 10), q("2026-03-31", 11), q("2026-06-30", 12), q("2026-09-30", 13)]
    assert ttm_row("X", pts) == {"company": "X", "revenue": 46, "profit": 4.0, "rnd": None, "capex": 2.0,
                                 "asOf": "2026-09-30", "source": "SEC/DART filings"}
    gap = [q("2025-06-30", 10), q("2026-03-31", 11), q("2026-06-30", 12), q("2026-09-30", 13)]
    assert ttm_row("X", gap) is None and ttm_row("X", pts[:3]) is None


from sources import deals as DL


def test_8k_section_classification_value_and_counterparty():
    text = ("Table of Contents ITEM 1.01. ENTRY INTO A MATERIAL DEFINITIVE AGREEMENT. 3 ITEM 9.01 ... "
            "ITEM 1.01. ENTRY INTO A MATERIAL DEFINITIVE AGREEMENT. On February 27, 2026, Amazon.com NV Investment "
            "Holdings LLC, a wholly-owned subsidiary of Amazon.com, Inc., entered into an equity commitment letter "
            "agreement with OpenAI Group PBC, pursuant to which it agreed to purchase shares of Series C Preferred "
            "Stock for $50 billion. Item 9.01 Financial Statements")
    body = DL.item_section(text, "1.01")
    assert body.startswith("On February 27, 2026") and "Item 9.01" not in body
    assert DL.classify_8k({"1.01", "7.01"}, body) == "Investment"
    assert DL.money_usd(body) == 50e9 and DL.fmt_usd(50e9) == "$50.0B"
    assert DL.counterparty(body, ["Amazon"], ["OpenAI", "Amazon"]) == "OpenAI"
    assert DL.classify_8k({"1.01", "2.03"}, "a $20.0 billion senior unsecured term loan facility") == "Financing"
    assert DL.classify_8k({"1.02"}, "") == "Agreement terminated"
    assert DL.money_usd("no amounts here") is None and DL.fmt_usd(None) == "Undisclosed"
    assert DL.money_usd("$750,000,000 notes and $1.25 billion notes") == 1.25e9


def test_news_deal_filter_rejects_investment_advice():
    assert DL.news_deal_type("Palantir Technologies Showcases New AI Partnerships and Real-World Uses") == "Partnership"
    assert DL.news_deal_type("Tesla Stock Lost $273 Billion After SpaceX Merger Talks Collapsed. Is It a Buy Now?") is None
    assert DL.news_deal_type("Time to Buy Meta?") is None
    assert DL.news_deal_type("Is FSD Subscription Expansion Altering The Investment Case For Tesla (TSLA)?") is None
    assert DL.news_deal_type("Nvidia to acquire Groq assets for $20 billion") == "Acquisition"
    assert DL.news_deal_type("Samsung signs $16.5 billion chip supply contract with Tesla") == "Agreement"


def test_counterparty_is_the_contracting_party_not_a_word_match():
    nv = ("On August 17, 2026, NVIDIA Corporation announced a multi-year partnership with SB Energy Corp. to advance "
          "a large-scale AI data center campus. An affiliate of OpenAI Group PBC will be the tenant.")
    assert DL.counterparty(nv, ["NVIDIA"], ["Scale AI", "OpenAI", "NVIDIA"]) == "SB Energy Corp."
    assert DL.classify_8k({"1.01"}, nv) == "Partnership"
    amd = ("Warrant On February 23, 2026, in connection with a strategic arrangement between Advanced Micro Devices, "
           "Inc. and Meta Platforms, Inc. governing the purchase of AMD Instinct GPU products by Meta, AMD issued a warrant.")
    assert DL.counterparty(amd, ["AMD", "Advanced Micro Devices"], ["Meta", "AMD"]) == "Meta"
    assert DL.classify_8k({"1.01"}, amd) == "Supply Agreement"
    assert DL.classify_8k({"1.01"}, "On June 1, 2026, Alphabet entered into an Equity Distribution Agreement") == "Financing"
    assert DL.classify_8k({"1.01"}, "the Board approved a Recapitalization and a stock dividend") in DL.NOT_A_DEAL


def test_news_deal_must_be_the_companys_own():
    item = lambda h: {"headline": h, "date": "2026-12-14T00:00:00Z", "provider": "X", "url": "u"}  # noqa: E731
    msft = {"id": "microsoft", "name": "Microsoft"}
    assert DL.news_deals(msft, [item("Apple Inks First Offshore Wind Deal, Trailing Microsoft, Alphabet and Amazon")],
                         ["Alphabet", "Amazon"], "2026-01-01") == []
    sdi = {"id": "samsungsdi", "name": "Samsung SDI"}
    d = DL.news_deals(sdi, [item("Mercedes-Benz secures multi-year EV battery supply deal with Samsung SDI")],
                      ["Samsung", "Samsung SDI"], "2026-01-01")
    assert d and d[0]["counterparty"] is None and d[0]["type"] == "Agreement"
    pan = {"id": "panasonic", "name": "Panasonic"}
    assert DL.news_deals(pan, [item("Makita to Acquire Panasonic's Power Tool Business")], [], "2026-01-01")[0]["type"] == "Divestiture"
    catl = {"id": "catl", "name": "CATL"}
    d = DL.news_deals(catl, [item("Deepseek raises $15 bln in Tencent, CATL-backed funding round")], ["DeepSeek"], "2026-01-01")
    assert d[0]["counterparty"] == "DeepSeek" and d[0]["valueUsd"] == 15e9
    assert DL.news_deal_type("Forget ASML: Tokyo Electron Has More China Sales at Stake in the MATCH Act") is None
    assert DL.news_deal_type("Palantir Billionaire Peter Thiel Buys an AI Index Fund") is None
    assert DL.news_deal_type("A Small China Update Sends Tesla Stock 5% Higher After SpaceX Merger Collapse") is None


def test_own_legal_name_and_longer_names_are_not_counterparties():
    amd = ("in connection with a strategic arrangement between Advanced Micro Devices, Inc. (“AMD”) and Meta "
           "Platforms, Inc. governing the purchase of AMD Instinct GPU products")
    assert DL.counterparty(amd, ["AMD", "ADVANCED MICRO DEVICES"], ["Meta", "AMD"]) == "Meta"
    sdi = {"id": "samsungsdi", "name": "Samsung SDI"}
    d = DL.news_deals(sdi, [{"headline": "Samsung SDI to sell part of its stake in Samsung Display",
                              "date": "2026-08-24T00:00:00Z"}], ["Samsung"], "2026-01-01")
    assert d and d[0]["counterparty"] is None


from sources import company_news as CN


def test_doc_query_and_filter_for_private_companies():
    runway = {"id": "runway", "name": "Runway", "newsQuery": 'Runway ("AI" OR startup)',
              "newsContext": r"\bAI\b|video|model|startup"}
    assert CN.doc_query(runway) == 'Runway ("AI" OR startup) sourcelang:english'
    assert CN.doc_query({"id": "o", "name": "Scale AI", "aliases": ["ScaleAI"]}) == '("Scale AI" OR ScaleAI) sourcelang:english'
    assert CN.doc_query({"id": "o", "name": "Anthropic"}) == "Anthropic sourcelang:english"
    assert CN.doc_keep(runway, "Runway launches new AI video model")
    assert not CN.doc_keep(runway, "Lily Collins walks the runway in Paris")       # no context word
    assert not CN.doc_keep(runway, "Startup news roundup")                        # company not named
    arts = {"articles": [
        {"title": "Runway raises $300M for AI video", "seendate": "20261201T100000Z", "domain": "x.com", "url": "u1"},
        {"title": "Fashion week runway looks", "seendate": "20261201T100000Z", "domain": "y.com", "url": "u2"}]}
    got = CN.doc_items(runway, fetch=lambda p: arts)
    assert [n["headline"] for _, n in got] == ["Runway raises $300M for AI video"] and got[0][1]["company"] == "Runway"


def test_doc_tops_up_private_and_thin_feeds_only():
    ents = [{"id": "p", "name": "PrivCo"}, {"id": "l", "name": "ListCo", "ticker": "L"}]
    calls = []
    def doc(e):
        calls.append(e["id"]); return [(1.0, {"headline": f"{e['name']} news", "company": e["name"]})]
    many = [(float(i), {"headline": f"ListCo item {i}", "company": "ListCo"}) for i in range(6)]
    import entities as _ent
    orig = _ent.load
    _ent.load = lambda ind: ents
    try:
        out = CN.run("x", yahoo=lambda e: many, deep=lambda e: [], doc=doc, hn=lambda e: [], china=lambda e: [], previous={}, pause_s=0)
    finally:
        _ent.load = orig
    assert calls == ["p"] and out["companyNews"]["p"][0]["headline"] == "PrivCo news"


from sources import china_filings as CF


def test_china_announcements_are_labelled_and_routine_dropped():
    assert CF.classify("关于参与投资厦门时代怡远创业投资基金合伙企业(有限合伙)的公告")[:2] == ("Investment in a fund", "Investment")
    assert CF.classify("关于2026年度第八期绿色科技创新债券发行完成的公告")[1] == "Financing"
    assert CF.classify("关于收购某公司51%股权的公告")[1] == "Acquisition"
    assert CF.classify("須予披露交易 - 收購目標公司")[1] == "Acquisition"
    assert CF.classify("关于终止收购某公司股权的公告")[1] == "Agreement terminated"
    assert CF.classify("H股公告(翌日披露报表)") is None
    assert CF.classify("2026年第二次临时股东会决议公告") is None
    assert CF.classify("关于召开会议的通知") is None                      # not in the glossary
    assert CF.listing({"ticker": "300750.SZ"}) == ("300750", "A", "SZSE")
    assert CF.listing({"ticker": "3931.HK"}) == ("03931", "H", "HKEX")
    assert CF.listing({"ticker": "1211.HK", "ashare": "002594"}) == ("002594", "A", "SZSE")
    assert CF.listing({"ticker": "TSLA"}) is None
    rows = [{"notice_date": "2026-12-02 00:00:00", "art_code": "AN1", "title": "宁德时代:关于全资子公司参与投资产业投资基金的公告"},
            {"notice_date": "2026-12-01 00:00:00", "art_code": "AN4", "title": "宁德时代:关于回购公司A股股份的进展公告"},
            {"notice_date": "2026-11-01 00:00:00", "art_code": "AN5", "title": "宁德时代:关于回购公司A股股份的进展公告（二）"},
            {"notice_date": "2026-10-01 00:00:00", "art_code": "AN6", "title": "宁德时代:关于收购某公司51%股权的公告"},
            {"notice_date": "2026-12-02 00:00:00", "art_code": "AN2", "title": "宁德时代:H股公告(翌日披露报表)"},
            {"notice_date": "2025-01-01 00:00:00", "art_code": "AN3", "title": "宁德时代:关于收购股权的公告"}]
    ent = {"id": "catl", "name": "CATL", "ticker": "300750.SZ"}
    d = CF.deal_items(ent, "2026-01-01", rows)
    assert [x["type"] for x in d] == ["Acquisition"] and d[0]["url"].endswith("/300750/AN6.html")   # fund: news only
    n = CF.news_items(ent, "2026-01-01", rows)
    assert len(n) == 3 and n[0][1]["headline"].startswith("CATL SZSE filing · Investment in a fund: ")


def test_hacker_news_keeps_titles_naming_the_company():
    hits = {"hits": [{"title": "Anthropic releases a new model", "created_at_i": 1765000000, "url": "https://www.example.com/a", "objectID": "1"},
                     {"title": "Show HN: my weekend project", "created_at_i": 1765000000, "url": None, "objectID": "2"}]}
    got = CN.hn_items({"id": "anthropic", "name": "Anthropic"}, fetch=lambda p: hits)
    assert [x[1]["headline"] for x in got] == ["Anthropic releases a new model"]
    assert got[0][1]["provider"] == "example.com via Hacker News"


def test_ambiguous_names_need_exact_case_and_no_exclusions():
    runway = {"id": "runway", "name": "Runway", "newsContext": r"video|AI"}
    assert not CN.doc_keep(runway, "Victoria Secret Video Generator – Turn a photo into a runway video")
    assert CN.doc_keep(runway, "Runway launches a new video model")
    scale = {"id": "scaleai", "name": "Scale AI", "newsExclude": r"\bto scale AI\b|scale AI (factor|infra)"}
    assert not CN.doc_keep(scale, "Nvidia, Cisco Introduce New Pluggable Optics Form Factor to Scale AI Factories")
    assert CN.doc_keep(scale, "Scale AI wins Pentagon data contract")


def test_china_glossary_edge_cases():
    assert CF.classify("关于公司终止发行H股股票并在香港联合交易所有限公司主板上市的公告") is None or \
        CF.classify("关于公司终止发行H股股票并在香港联合交易所有限公司主板上市的公告")[1] != "Agreement terminated"
    assert CF.classify("中金公司关于某公司股东向特定机构投资者询价转让股份的核查报告") is None
    assert CF.classify("关于新签订募集资金三方监管协议的公告") is None
    assert CF.classify("关于亿纬动力与Fluence签署供货框架协议的公告")[1] == "Supply Agreement"
    assert CF.classify("关于拟与启东市政府签订投资合作协议书的公告")[1] == "Investment"
    assert CF.classify("关于子公司收到其合资公司归还财务资助部分款项的进展公告")[1] is None
    assert CF.classify("修订2024至2026年度工程建设框架协议项下之年度上限")[1] is None
    assert CF.classify("关于5%以上股东协议转让部分公司股份暨权益变动的进展公告")[1] is None

    assert CF.classify("关连交易有关收购武汉公司8.3155%股权的公告")[1] == "Acquisition"


def test_ex_employer_is_not_a_party():
    alpha = {"id": "alphabet", "name": "Alphabet", "aliases": ["Google"]}
    item = {"headline": "SpaceX Faces Fresh Competition as Ex-Google CEO Eric Schmidt Lands Massive Deal", "date": "2026-12-15T00:00:00Z"}
    assert DL.news_deals(alpha, [item], [], "2026-01-01") == []


def test_inventory_days_and_industry_median():
    from sources.quarterly import inventory_days, industry_inventory
    assert inventory_days({"2026-09-30": 50.0, "2026-06-30": 40.0}, {"2026-09-30": 91.0, "2026-06-30": 0}) == {"2026-09-30": 50.0}
    per = {"a": {"2026-09-30": 30.0}, "b": {"2026-09-30": 60.0}, "c": {"2026-09-30": 90.0, "2026-06-30": 10.0}}
    assert industry_inventory(per) == [{"period": "Q3'26", "value": 60.0, "companies": 3}]   # Q2 has 1 company: dropped
    many = {f"c{i}": {"2026-09-30": 10.0, **({"2026-06-30": 5.0} if i < 5 else {})} for i in range(10)}
    assert [q["period"] for q in industry_inventory(many)] == ["Q3'26"]          # 5 of 10 < 60%


from sources import geo_wgi as GW


def test_wgi_parse_and_build():
    body = [{"page": 1}, [{"countryiso3code": "CHN", "country": {"value": "China"}, "date": "2025", "value": 66.0},
                          {"countryiso3code": "", "country": {"value": "Taiwan, China"}, "date": "2025", "value": 83.1},
                          {"countryiso3code": "COD", "country": {"value": "Congo"}, "date": "2025", "value": None}]]
    sc = GW.parse(body)
    assert sc == {"CHN": (66.0, "2025"), "TWN": (83.1, "2025")}
    geo = [{"country": "China", "flag": "🇨🇳", "role": "Cell mfg", "tension": 78, "localization": 90, "chokepoints": ["Malacca"]},
           {"country": "Middle East", "role": "x", "tension": 50}]
    rows = GW.build(geo, [{"country": "Taiwan"}, {"country": "Taiwan"}], [{"name": "Cobalt", "topProducers": [{"country": "DR Congo", "share": 74}]}], sc)
    by = {r["country"]: r for r in rows}
    assert set(by) == {"China", "Taiwan", "DR Congo"}                       # region dropped
    assert by["China"]["tension"] == 34 and by["China"]["roleSource"] == "curated" and by["China"]["localization"] is None
    assert by["Taiwan"]["tension"] == 17 and by["Taiwan"]["role"] == "2 mapped sites" and by["Taiwan"]["flag"] == "🇹🇼"
    assert by["DR Congo"]["tension"] is None and "Cobalt" in by["DR Congo"]["role"]   # not covered: no score
    assert [r["country"] for r in rows][-1] == "DR Congo"                   # unscored last
    again = {r["country"]: r for r in GW.build(rows, [], [], sc)}
    assert again["Taiwan"]["roleSource"] == "derived"                        # a derived role stays derived


def test_wgi_fetch_asks_taiwan_alone():
    calls = []
    def http(url, key):
        calls.append(url); return [{}, []]
    GW.fetch(["CHN", "TWN", "USA"], http=http)
    assert any("/CHN;USA/" in u for u in calls) and any("/TWN/" in u for u in calls)


def test_company_geo_averages_sites_and_hq():
    from sources.geoutil import company_geo
    idx = {"Taiwan": {"tension": 17}, "USA": {"tension": 40}, "Japan": {"tension": 12}}
    fac = [{"companyId": "tsmc", "country": "Taiwan"}, {"companyId": "tsmc", "country": "Taiwan"},
           {"companyId": "tsmc", "country": "USA"}, {"companyId": "tsmc", "country": "Atlantis"}]
    v, f = company_geo("tsmc", fac, idx)
    assert v == round((17 + 17 + 40) / 3) and f["byCountry"] == {"Taiwan": 17, "USA": 40}
    assert company_geo("nobody", [], idx)[0] is None


from sources import thoth_posture as TP


def test_thoth_incidents_cluster_filter_and_score():
    from datetime import date
    rows = [{"date": "2026-12-08", "title": "LG에너지솔루션 랜섬웨어 공격에 공장 15곳 셧다운", "source_id": "kr-a"},
            {"date": "2026-12-10", "title": "LG Energy Solution resumes plants after cyberattack", "source_id": "ph-g"},
            {"date": "2026-12-09", "title": "SK하이닉스, 해킹 막는다…보안 인증 획득", "source_id": "kr-b"},      # defence
            {"date": "2026-12-09", "title": "[이슈종합] 금융권 해킹·SK하이닉스 실적", "source_id": "kr-c"},        # round-up
            {"date": "2026-03-01", "title": "Company data leak reported", "source_id": "x"},                 # single, no claim
            {"date": "2026-02-01", "title": "N0n group claims Samsung on leak site", "source_id": "int-ransomwarelive-api"}]
    incs = TP.incidents(rows)
    assert [(i["start"], i["headlines"], i["severe"], i["leak"]) for i in incs] == [
        ("2026-12-08", 2, True, 0), ("2026-02-01", 1, False, 1)]
    s = TP.score(incs, date(2026, 12, 15))
    assert 0 < s < 100 and TP.score([], date(2026, 12, 15)) == 0
    assert TP.score(incs[:1], date(2026, 12, 15)) > TP.score(incs[:1], date(2027, 6, 1))   # older incidents weigh less


def test_registry_status_from_feed_answers():
    from datetime import datetime, timedelta, timezone
    from sources import registry as R
    now = datetime(2026, 12, 15, 12, tzinfo=timezone.utc)
    feeds = {"finance.yahoo.com": (now - timedelta(hours=3), True), "www.federalregister.gov": (now - timedelta(days=5), True),
             "api.worldbank.org": (now - timedelta(days=1), False)}
    rows = {r["name"]: r for r in R.build(feeds, {"DART_API_KEY": "x"}, now)}
    assert rows["Yahoo Finance"]["status"] == "healthy" and rows["Yahoo Finance"]["lastSync"] == "3h ago"
    assert rows["US Federal Register"]["status"] == "degraded"          # daily source, 5 days old
    assert rows["World Bank WGI"]["status"] == "offline"                # no answer this time
    assert rows["World Bank WGI"]["lastSync"] == "24h ago"
    assert rows["Wikidata"]["status"] == "offline" and rows["Wikidata"]["lastSync"] == "—"
    assert rows["USPTO PatentsView"]["status"] == "pending"             # key not configured
    assert rows["Curated reference"]["status"] == "curated" and "Statista" not in rows


def test_sidebar_source_names_match_registry():
    import re
    from pathlib import Path
    from sources import registry as R
    nav = (Path(__file__).resolve().parents[2] / "src" / "lib" / "nav.ts").read_text()
    block = nav[nav.index("export const DATA_SOURCES = ["):]
    names = re.findall(r'"([^"]+)"', block[:block.index("];")])
    assert names == [n for n, *_rest, kind in R.SOURCES if kind == "feed"]


def test_sec_patent_statements_parse_each_basis():
    from sources import sec_patents as SP
    S = {
        "amd": "As of December 27, 2025, we had approximately 7,200 patents in the United States and approximately 2,200 patent applications pending in the United States. Including United States and foreign matters, we have approximately 18,900 patent matters worldwide consisting of approximately 12,600 issued patents and 6,300 patent applications pending.",
        "micron": "Patents and Licenses As of September 3, 2026, we have been granted over 62,000 patents and we owned approximately 15,500 active U.S. patents and 8,000 active foreign patents.",
        "kla": "As of June 30, 2026, we owned over 9,100 active patents in the U.S. and other countries and had over 3,600 U.S. and foreign patent applications pending.",
        "adi": "As of October 31, 2026, we held 4,625 U.S. patents and 431 published pending U.S. applications.",
        "nxp": "We have a broad portfolio of approximately 9,500 patent families (each patent family includes all patents and patent applications originating from the same invention).",
        "alibaba": "As of March 31, 2026, we had around 19,100 issued patents and approximately 8,100 publicly filed patent applications in China, and approximately 5,500 issued patents and approximately 1,800 publicly filed patent applications in various other countries and jurisdictions globally.",
        "qs": "As of December 31, 2025, we owned, or licensed on an exclusive basis, more than 180 issued U.S. patents and patent applications, and more than 220 granted foreign patents and patent applications.",
        "bio": "In addition, he is the inventor or co-inventor of 13 patents, has edited or co-edited five books.",
        "suit": "MCP seeks $ 66 million to $ 398 million in damages for royalties between the 2020 case filing and the 2023 patent expiration date.",
    }
    got = {k: SP.summarize(SP.statements(v)) for k, v in S.items()}
    assert (got["amd"]["total"], got["amd"]["pending"], got["amd"]["scope"]) == (12600, 6300, "worldwide")
    assert (got["micron"]["total"], got["micron"]["scope"]) == (23500, "sum of stated regions (US + other countries)")
    assert (got["kla"]["total"], got["kla"]["pending"], got["kla"]["scope"]) == (9100, 3600, "worldwide")
    assert (got["adi"]["total"], got["adi"]["pending"], got["adi"]["scope"]) == (4625, 431, "US only")
    assert (got["nxp"]["total"], got["nxp"]["scope"]) == (9500, "patent families")
    assert (got["alibaba"]["total"], got["alibaba"]["pending"]) == (24600, 9900)
    assert got["alibaba"]["scope"].startswith("sum of stated regions (China")
    assert (got["qs"]["total"], got["qs"]["scope"]) == (400, "patents + applications combined")
    assert got["bio"] is None and got["suit"] is None


def test_wits_tariff_label():
    from sources import wits_tariff as W
    xml = '<Obs TIME_PERIOD="2023" OBS_VALUE="3.70000004768372" TARIFFTYPE="MFN" />'
    assert W.parse(xml) == 3.7 and W.parse("Not Found") is None
    calls = []
    look = lambda rep, hs: calls.append((rep, hs)) or (3.7, 2023)
    assert W.label("USA", "Lithium Carbonate", look) == "3.7% MFN (USA 2023)"
    assert W.label("Germany", "Cobalt", look) == "3.7% MFN (EU 2023)" and calls[-1] == ("918", "810520")
    assert W.label("Taiwan", "Lithium", look).endswith("(Taiwan 2023)") and calls[-1][0] == "158"
    assert W.label("Atlantis", "Lithium", look) == "—" and W.label("USA", "CoWoS Packaging", look) == "—"


def test_census_trade_parse_and_summary():
    from sources import census_trade as C
    page = ("<table><tr><th>Month</th><th>Exports</th><th>Imports</th><th>Balance</th></tr>"
            + "".join(f"<tr><td>{m}  2025</td><td>1,000.0</td><td>3,000.5</td><td>-2,000.5</td></tr>"
                      for m in ["January", "February", "March", "April", "May", "June", "July", "August",
                                "September", "October", "November", "December"])
            + "<tr><td>TOTAL  2025</td><td>12,000.0</td><td>36,006.0</td><td>-24,006.0</td></tr>"
            + "<tr><td>January   2026</td><td>8,329.1</td><td>21,057.9</td><td>-12,728.8</td></tr>"
            + "<tr><td>TOTAL  2026</td><td>8,329.1</td><td>21,057.9</td><td>-12,728.8</td></tr></table>")
    p = C.parse(page)
    assert p["months"][-1] == {"month": "2026-01", "exports": 8329.1, "imports": 21057.9, "balance": -12728.8}
    s = C.summarize("China", p)
    assert s["lastFullYear"] == 2025 and s["yearTotals"]["balance"] == -24006.0   # 2026 is partial
    assert s["latestMonth"] == "2026-01" and s["url"].endswith("c5700.html") and len(s["months"]) == 13


def test_wto_qr_export_measures_and_material():
    from sources import wto_qr as W
    qrs = [
        {"id": 1, "in_force_from": "2014-10-01", "general_description": "Dual use goods", "national_legal_bases": "Law X",
         "measures": [{"flow": "export", "description": {"en": "Non-automatic licensing"}}],
         "products": [{"product_code": f"{i:06d}"} for i in range(80)] + [{"product_code": "811292"}]},
        {"id": 2, "in_force_from": "2020-01-01", "general_description": "Gallium export ban", "national_legal_bases": None,
         "measures": [{"flow": "export", "description": {"en": "Prohibition"}}], "products": [{"product_code": "8112"}]},
        {"id": 3, "in_force_from": "2019-01-01", "general_description": "Import ban",
         "measures": [{"flow": "import", "description": {"en": "Prohibition"}}], "products": [{"product_code": "811292"}]},
        {"id": 4, "in_force_from": "2019-01-01", "general_description": "Other goods",
         "measures": [{"flow": "export", "description": "Prohibition"}], "products": [{"product_code": "280461"}]},
    ]
    m = W.export_measures(qrs, "811292")
    assert [x["id"] for x in m] == [2, 1]                       # specific before broad; import + unrelated dropped
    assert m[0]["broad"] is False and m[1]["broad"] is True and m[1]["lines"] == 81
    assert m[0]["url"] == "https://qr.wto.org/en/qrs/2" and m[0]["measure"] == "Prohibition"
    mat = {"name": "Gallium", "topProducers": [{"country": "China"}, {"country": "Germany"}, {"country": "Atlantis"}]}
    calls = []
    q = W.for_material(mat, lookup=lambda code, hs: calls.append(code) or (qrs if code == "C156" else []))
    assert calls == ["C156", "C899"] and q["checked"] == ["China", "Germany"]
    assert {x["country"] for x in q["measures"]} == {"China"}
    q = W.for_material({"name": "Gallium", "topProducers": [{"country": "Germany"}]}, lookup=lambda c, h: qrs)
    assert q["measures"][0]["country"] == "EU (for Germany)"
    assert W.for_material({"name": "CoWoS Packaging", "topProducers": [{"country": "Taiwan"}]}) is None


def test_wto_eping_normalize_and_merge():
    from sources import wto_eping as E
    a = {"id": "122142", "area": "TBT", "notificationType": "Regular Notification", "distributionDate": "2026-12-10T00:00:00+00:00",
         "commentDeadlineDate": "2027-02-08T00:00:00+00:00", "documentSymbol": " G/TBT/N/BRA/458/Add.4 ",
         "notifyingMember": "Brazil", "title": "<p>Ordinance NO. 715</p>", "description": "<p>Amends &quot;marks&quot;</p>",
         "productsFreeText": "Lead-acid batteries (HS 850710)", "hsCodes": [{"code": "850710"}, {"code": "850710"}]}
    b = {"id": "1", "area": "TBT", "distributionDate": "2026-01-05T00:00:00+00:00", "documentSymbol": "", "title": "Old",
         "hsCodes": [{"code": "8507.60"}]}
    sps = {"id": "2", "area": "SPS", "distributionDate": "2026-12-12T00:00:00+00:00", "hsCodes": [{"code": "850710"}]}
    loose = {"id": "3", "area": "TBT", "distributionDate": "2026-12-12T00:00:00+00:00", "hsCodes": [{"code": "0201"}]}
    rows = E.merge([("8507", [b, a, sps, loose]), ("8542", [a])])
    assert [r["id"] for r in rows] == ["122142", "1"]          # deduped, newest first
    r = rows[0]
    assert r["title"] == "Ordinance NO. 715" and r["summary"] == 'Amends "marks"'
    assert r["date"] == "2026-12-10" and r["commentDeadline"] == "2027-02-08" and r["hsCodes"] == ["850710"]
    assert r["matched"] == "8507" and r["url"] == "https://epingalert.org/en/Search?viewData=G/TBT/N/BRA/458/Add.4"
    assert rows[1]["url"] is None and rows[1]["member"] == "—"


def test_sec_edges_verify_statuses():
    from sources import sec_edges as S
    hit = {"filer": "NVIDIA", "names": "SK hynix", "form": "10-K", "date": "2026-02-25", "url": "u"}
    calls = []

    def look(f, o):
        calls.append((f, o))
        return hit if (f, o) == ("NVIDIA", "SK hynix") else None
    assert S.verify({"supplier": "SK hynix", "buyer": "NVIDIA"}, look) == {"status": "named in filing", "evidence": [hit]}
    assert calls == [("NVIDIA", "SK hynix")]                    # only SEC filers are searched
    assert S.verify({"supplier": "TSMC", "buyer": "Apple"}, lambda f, o: None)["status"] == "not named in filings"
    assert S.verify({"supplier": "Ganfeng Lithium", "buyer": "CATL"}, look)["status"] == "no SEC filer"
    assert S.verify({"supplier": "TSMC", "buyer": "Apple"}, lambda f, o: "error")["status"] == "check failed"
    assert S._q("TSMC") == '"TSMC" OR "Taiwan Semiconductor Manufacturing"'


def test_research_rows_from_filed_financials():
    from sources.research import rows
    fin = [{"company": "Amazon", "revenue": 797.45, "rnd": None, "source": "SEC/DART filings"},
           {"company": "Meta", "revenue": 241.61, "rnd": 76.54, "source": "SEC/DART filings"},
           {"company": "GS Yuasa", "revenue": 3.93, "rnd": 0, "source": "Yahoo Finance"}]
    r = {x["company"]: x for x in rows(fin, [{"company": "Meta", "total": 1234}])}
    assert r["Amazon"]["rndExpense"] == "—" and r["Amazon"]["rndPct"] is None     # not $0.0B
    assert r["GS Yuasa"]["rndExpense"] == "—"
    assert r["Meta"]["rndExpense"] == "$76.5B" and r["Meta"]["rndPct"] == 31.7 and r["Meta"]["patents"] == "1,234"


def test_market_snapshot_movers_have_the_right_sign():
    from sources.derive import build_market_snapshot
    cos = [{"id": "a", "name": "A", "marketCap": "$1.0T", "change24h": 0.0},
           {"id": "b", "name": "B", "marketCap": "$0.5T", "change24h": -0.7},
           {"id": "c", "name": "C", "marketCap": "$0.2T", "change24h": -5.1}]
    s = build_market_snapshot(cos)
    assert s["topGainers"] == [] and [m["id"] for m in s["topLosers"]] == ["c", "b"]
    assert s["advancers"] == 0 and s["decliners"] == 2 and s["asOf"].endswith("UTC")
