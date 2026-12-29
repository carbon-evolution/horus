"""What counts as a successful sync, what reaches the logs, and what replaces a cached answer."""
import json
import os
from types import SimpleNamespace

import pytest
import real_loader
import requests
import seed_loader
from config import pg
from sources import base, registry


class Reply:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Server Error for url: https://x.test/list.json?crtfc_key=s3cretkey99&page=1")

    def iter_content(self, size):
        yield json.dumps(self.data).encode()

    def json(self):
        return self.data

    def close(self):
        pass


@pytest.fixture
def net(monkeypatch, tmp_path):
    """requests.get answers with net.reply; the cache is an empty folder."""
    class Net:
        reply = Reply({})
    monkeypatch.setattr(base, "CACHE_DIR", tmp_path)
    monkeypatch.setattr(base.requests, "get", lambda *a, **k: Net.reply)
    Net.cache = tmp_path
    return Net


def _module(run, name="sources.fake"):
    return SimpleNamespace(__name__=name, run=run)


def _status(name="Yahoo Finance"):
    return next(s for s in registry.run()["sources"] if s["name"] == name)


# --- errors sent with HTTP 200 ---

@pytest.mark.parametrize("error", [
    {"status": "020", "message": "사용한도를 초과하였습니다."},                       # OpenDART: quota used up
    {"error": {"code": "maxlag", "info": "Waiting for a database server"}},       # MediaWiki API
    [{"message": [{"id": "120", "key": "Invalid value", "value": "..."}]}],        # World Bank
    {"statusCode": 429, "message": "Rate limit is exceeded. Try again later."},   # UN Comtrade gateway
])
def test_error_answer_does_not_replace_the_cached_one(net, error):
    good = {"status": "000", "list": [1]}
    path = net.cache / "k.json"
    path.write_text(json.dumps(good))
    os.utime(path, (1, 1))  # long expired
    net.reply = Reply(error)
    assert base.get_json("https://x.test", "k") == good
    assert json.loads(path.read_text()) == good


def test_error_answer_without_a_cached_one_is_an_error(net):
    net.reply = Reply({"status": "020", "message": "quota"})
    with pytest.raises(Exception, match="quota"):
        base.get_json("https://x.test", "k")
    assert not (net.cache / "k.json").exists()


@pytest.mark.parametrize("ok", [
    {"status": "013", "message": "no data"}, {"status": "000", "list": []}, {"error": "", "data": [1]}, {"error": None},
    [{"page": 1}, [{"value": 1}]], [], {"status": "ok", "message": "fine"}])
def test_normal_answers_are_cached(net, ok):
    net.reply = Reply(ok)
    assert base.get_json("https://x.test", "k") == ok
    assert json.loads((net.cache / "k.json").read_text()) == ok


# --- keys ---

def test_a_failed_request_does_not_name_the_key(net):
    net.reply = Reply({}, 500)
    with pytest.raises(Exception) as e:
        base.get_json("https://x.test", "k")
    assert "500" in str(e.value) and "s3cretkey99" not in str(e.value)


def test_redact_hides_configured_values_and_key_parameters(monkeypatch):
    monkeypatch.setenv("SOME_API_KEY", "abcdef123456")
    out = base.redact("a abcdef123456 b ?crtfc_key=zzz&x=1 &token=yyy&subscription-key=www Monkey=1")
    assert all(s not in out for s in ("abcdef123456", "zzz", "yyy", "www"))
    assert "x=1" in out and "Monkey=1" in out


# --- what counts as a sync ---

SEC = "https://data.sec.gov/x.json"


def _sec(net, reply, run=None):
    real_loader.start_ingest()
    net.reply = reply
    real_loader.run_source(_module(run or (lambda i: {"filings": base.get_json(SEC, "k", max_age_h=0)})), "semiconductor")
    return next(s for s in registry.run()["sources"] if s["name"] == "SEC EDGAR")


def test_sample_data_is_not_a_sync(fresh_db):
    seed_loader.run()
    assert [s["name"] for s in registry.run()["sources"] if s["status"] == "healthy"] == []


def test_a_source_is_healthy_after_its_own_fetch_only(fresh_db, net):
    assert _sec(net, Reply({"v": 1}))["status"] == "healthy"
    others = [s["name"] for s in registry.run()["sources"] if s["status"] == "healthy"]
    assert others == ["SEC EDGAR"]


def test_a_failed_fetch_is_offline_and_says_when_it_last_worked(fresh_db, net):
    _sec(net, Reply({"v": 1}))
    seed_loader.run()  # the next ingest puts the samples back first
    now = _sec(net, Reply({}, 500))
    assert now["status"] == "offline" and now["lastSync"] != "—"
    assert real_loader.read_dataset("semiconductor", "filings") == {"v": 1}  # the cached copy is still used


def test_a_source_that_hides_its_errors_is_still_offline(fresh_db, net):
    """Many sources catch errors per company and return what they had."""
    def run(_):
        try:
            base.get_json(SEC, "k")
        except base.FetchError:
            pass
        return {"filings": [{"curated": True}]}
    assert _sec(net, Reply({}, 500), run)["status"] == "offline"


def test_a_source_that_raises_is_recorded_too(fresh_db, net):
    with pytest.raises(base.FetchError):
        _sec(net, Reply({}, 500))
    with pg() as c:
        assert c.execute("select answered from feed_sync where feed = 'data.sec.gov'").fetchone() == (False,)


def test_one_failed_company_does_not_make_the_feed_offline(fresh_db, net):
    def run(_):
        base.get_json(SEC, "a")
        net.reply = Reply({}, 500)
        with pytest.raises(base.FetchError):
            base.get_json(SEC, "b")
        return {}
    assert _sec(net, Reply({"v": 1}), run)["status"] == "healthy"


def test_wits_does_not_remember_a_refused_request_as_no_data(monkeypatch, tmp_path):
    from sources import wits_tariff
    monkeypatch.setattr(wits_tariff, "CACHE_DIR", tmp_path)
    reply = SimpleNamespace(status_code=429, text="slow down")
    assert wits_tariff.fetch("840", "854231", http=lambda *a, **k: reply) is None
    assert list(tmp_path.iterdir()) == []
    reply = SimpleNamespace(status_code=404, text="")  # really no rate for that year
    assert wits_tariff.fetch("840", "854231", http=lambda *a, **k: reply) is None
    assert len(list(tmp_path.iterdir())) == 4
