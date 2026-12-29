"""Shared helpers for source modules: cached HTTP + display formatters."""
import json
import os
import re
import time
from urllib.parse import urlsplit

import requests
from config import CACHE_DIR

UA = {"User-Agent": "scr-radar-etl/1.0 (research dashboard; contact: local)"}


# What each feed (by host name) answered since real_loader last stored it:
# feed -> (any request worked, age of the newest data as epoch seconds or None).
feeds: dict[str, tuple[bool, float | None]] = {}


def record(feed: str, ok: bool, at: float | None = None) -> None:
    """Note one request to a feed. `at` is when the data was fetched, if it came from a
    cache. get_json does this itself; a source that fetches another way calls it."""
    if ok and at is None:
        at = time.time()
    was_ok, newest = feeds.get(feed, (False, None))
    feeds[feed] = (was_ok or ok, max((t for t in (newest, at) if t is not None), default=None))

KEY_PARAM = re.compile(r"(?i)([?&][\w.-]*(?:key|token|secret)=)[^&\s'\")]+")
SECRET_ENV = re.compile(r"(?i)(key|token|secret|password)$")


class FetchError(RuntimeError):
    """A request that failed, or was answered with an error. Its message is safe to log."""


# Largest answer read from any feed, counted after decompression. The biggest real one
# (SEC company facts) is about 5 MB.
MAX_BYTES = 20 * 1024 * 1024


def get(url: str, *, max_bytes: int = MAX_BYTES, **kwargs) -> requests.Response:
    """requests.get that stops reading once the body passes `max_bytes`, so an oversized or
    endless answer cannot exhaust memory. Raises FetchError then; otherwise returns the
    response with its body read, as requests.get does."""
    resp = requests.get(url, stream=True, **kwargs)
    try:
        body = bytearray()
        for chunk in resp.iter_content(64 * 1024):
            body += chunk
            if len(body) > max_bytes:
                raise FetchError(f"{urlsplit(url).netloc}: answer is larger than {max_bytes} bytes")
    finally:
        resp.close()
    resp._content = bytes(body)  # what .content, .text and .json() read
    return resp


def redact(text: object) -> str:
    """`text` without API keys: the configured ones, and any value of a key-like URL parameter."""
    out = str(text)
    for name, value in os.environ.items():
        if len(value) >= 6 and SECRET_ENV.search(name):
            out = out.replace(value, f"<{name}>")
    return KEY_PARAM.sub(r"\1<hidden>", out)


def error_in(data) -> str | None:
    """The message of an error sent with HTTP 200, or None for a normal answer."""
    if isinstance(data, list):  # World Bank: [{"message": [{"key": "Invalid value", ...}]}]
        first = data[0] if data else None
        return str(first["message"]) if isinstance(first, dict) and set(first) == {"message"} else None
    if not isinstance(data, dict):
        return None
    status = data.get("status")
    if isinstance(status, str) and re.fullmatch(r"\d{3}", status) and status not in ("000", "013"):
        return f"status {status}: {data.get('message')}"  # OpenDART; 013 = no filings in range
    if data.get("error"):  # MediaWiki and others; an empty "error" is normal (Comtrade)
        return str(data["error"])
    if isinstance(data.get("statusCode"), int) and data["statusCode"] >= 400:  # API gateways
        return f"{data['statusCode']}: {data.get('message')}"
    return None


def get_json(url: str, cache_key: str, params: dict | None = None,
             headers: dict | None = None, max_age_h: float = 12.0,
             throttle_s: float = 0.0, timeout: float = 30.0,
             max_bytes: int = MAX_BYTES):
    """GET JSON with an on-disk cache. On any fetch error, including an error sent
    with HTTP 200, fall back to the last cached copy regardless of age (source
    isolation: stale beats broken); without one, raise FetchError.
    An answer over `max_bytes` is such an error.
    `throttle_s` sleeps before the network request only — cache hits are free —
    for APIs that 429 on rapid consecutive calls (GDELT)."""
    feed = urlsplit(url).netloc
    CACHE_DIR.mkdir(exist_ok=True)
    path = CACHE_DIR / f"{cache_key}.json"
    if path.exists() and (time.time() - path.stat().st_mtime) < max_age_h * 3600:
        record(feed, True, path.stat().st_mtime)
        return json.loads(path.read_text())
    try:
        if throttle_s:
            time.sleep(throttle_s)
        resp = get(url, max_bytes=max_bytes, params=params, headers={**UA, **(headers or {})}, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        if error := error_in(data):
            raise FetchError(error)
        path.write_text(json.dumps(data))
        record(feed, True)
        return data
    except Exception as exc:
        record(feed, False, path.stat().st_mtime if path.exists() else None)
        if path.exists():
            return json.loads(path.read_text())
        # `from None`: the original exception carries the URL, key included.
        raise FetchError(redact(f"{type(exc).__name__}: {exc}")) from None


def fmt_cap(usd: float) -> str:
    """1_234e9 -> '$1.23T'; 45.6e9 -> '$45.6B'."""
    if usd >= 1e12:
        return f"${usd / 1e12:.2f}T"
    if usd >= 1e9:
        return f"${usd / 1e9:.1f}B"
    return f"${usd / 1e6:.0f}M"


def ago(epoch: float, now: float | None = None) -> str:
    """Epoch seconds -> '2h ago' / '3d ago' (matches fixture style)."""
    delta = max(0, (now if now is not None else time.time()) - epoch)
    if delta < 3600:
        return f"{max(1, int(delta // 60))}m ago"
    if delta < 86400:
        return f"{int(delta // 3600)}h ago"
    return f"{int(delta // 86400)}d ago"
