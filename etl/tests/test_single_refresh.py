"""Price changes without a price history (#134), and what refreshing one source re-runs (#135)."""
from types import SimpleNamespace

import pandas as pd
import pytest
import real_loader
import run_source
from sources import derive, wits_tariff, yahoo

NVDA = {"id": "nvidia", "name": "NVIDIA", "ticker": "NVDA"}


def _ticker(ytd, last5):
    empty = pd.DataFrame()
    return lambda symbol: SimpleNamespace(
        fast_info={"lastPrice": 110.0, "currency": "USD", "marketCap": 3e12}, info={},
        quarterly_income_stmt=empty, quarterly_cashflow=empty,
        history=lambda period: pd.DataFrame({"Close": {"ytd": ytd, "5d": last5}[period]}, dtype=float))


@pytest.mark.parametrize("ytd, last5, day, year", [
    ([88.0, 110.0], [100.0, 110.0], 10.0, 25.0),
    ([], [100.0, 110.0], 10.0, None),
    ([88.0, 110.0], [], None, 25.0),
    ([], [], None, None),
    ([110.0], [110.0, 110.0], 0.0, 0.0),  # a real zero stays a zero
])
def test_a_missing_price_history_is_no_value_not_zero(monkeypatch, ytd, last5, day, year):
    monkeypatch.setattr(yahoo.yf, "Ticker", _ticker(ytd, last5))
    company = yahoo.normalize_company(yahoo._fetch_one(NVDA)[0])
    assert (company["change24h"], company["changeYtd"], company["price"]) == (day, year, "$110.00")


def test_market_snapshot_leaves_out_missing_and_private_changes():
    rows = [{"id": "a", "name": "A", "ticker": "A", "marketCap": "$3B", "change24h": None, "changeYtd": None},
            {"id": "b", "name": "B", "ticker": "B", "marketCap": "$2B", "change24h": 1.0, "changeYtd": 20.0},
            {"id": "p", "name": "P", "ticker": "Private", "marketCap": "$1B", "change24h": 0, "changeYtd": 0}]
    snap = derive.build_market_snapshot(rows)
    assert (snap["avgYtdPct"], snap["advancers"], snap["tracked"]) == (20.0, 1, 3)
    assert derive.build_market_snapshot(rows[:1])["avgYtdPct"] is None


def _run(monkeypatch, name, industry="semiconductor", failing=()):
    """Run the command with every stage stubbed; return (exit code, stages in the order they ran)."""
    ran = []

    def stage(mod, ind):
        stage_name = mod.__name__.rsplit(".", 1)[-1]
        ran.append(stage_name)
        if stage_name in failing:
            raise RuntimeError("down")
        return [stage_name]

    monkeypatch.setattr(run_source.real_loader, "run_source", stage)
    monkeypatch.setattr(run_source.warm, "run", lambda: ran.append("warm") or 1)
    monkeypatch.setattr(run_source.sys, "argv", ["run_source.py", name, industry])
    return run_source.main(), ran


@pytest.mark.parametrize("name, later", [
    ("yahoo", ["quarterly", "derive", "wits_tariff", "research"]),
    ("derive", ["wits_tariff"]),
    ("comtrade", ["materials_intel", "derive", "wits_tariff", "wto_qr"]),
    ("gdelt", ["news_enrich"]),
    ("sec", ["opendart", "nvd"]),
    ("sec_facts", ["yahoo_facts"]),
    ("patentsview", ["sec_patents", "research"]),
    ("holdings", []),
])
def test_one_source_reruns_the_stages_that_add_to_its_data(monkeypatch, name, later):
    assert _run(monkeypatch, name) == (0, [name, *later, "warm"])


def test_later_stages_follow_the_industry(monkeypatch):
    assert _run(monkeypatch, "sec", "ai") == (0, ["sec", "opendart", "warm"])  # NVD is semiconductor only


def test_a_failed_later_stage_is_reported_and_the_rest_still_run(monkeypatch, capsys):
    code, ran = _run(monkeypatch, "yahoo", failing=("quarterly",))
    assert code == 1 and ran == ["yahoo", "quarterly", "derive", "wits_tariff", "research", "warm"]
    assert "quarterly[semiconductor] failed" in capsys.readouterr().out


def test_nothing_follows_a_failed_source(monkeypatch):
    assert _run(monkeypatch, "yahoo", failing=("yahoo",)) == (1, ["yahoo"])


def test_refreshing_derive_keeps_the_tariffs(monkeypatch, fresh_db):
    real_loader.upsert_datasets("semiconductor", {
        "companies": [], "facilities": [{"country": "USA"}],
        "materials": [{"name": "Neon", "category": "Gas", "concentration": 70, "topProducers": [{"country": "China", "share": 60}]}]})
    monkeypatch.setattr(wits_tariff, "label", lambda country, commodity: "2% MFN (USA 2023)")
    monkeypatch.setattr(run_source.sys, "argv", ["run_source.py", "derive"])
    assert run_source.main() == 0
    lanes = real_loader.read_dataset("semiconductor", "materialLanes")
    assert lanes and all(row["tariffSource"] == wits_tariff.SOURCE for row in lanes)
