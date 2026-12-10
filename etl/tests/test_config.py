"""Required settings fail with a message naming the variable (issue #61)."""
import pytest

import config


def test_require_env_returns_trimmed_value(monkeypatch):
    monkeypatch.setenv("HORUS_TEST_SETTING", "  redis://:pw@127.0.0.1:6380  ")
    assert config.require_env("HORUS_TEST_SETTING") == "redis://:pw@127.0.0.1:6380"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_require_env_exits_with_clear_message(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("HORUS_TEST_SETTING", raising=False)
    else:
        monkeypatch.setenv("HORUS_TEST_SETTING", value)
    with pytest.raises(SystemExit, match=r"HORUS_TEST_SETTING is not set.*\.env\.example"):
        config.require_env("HORUS_TEST_SETTING")
