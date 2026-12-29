"""Downloads stop at a size limit instead of filling memory (#67)."""
import io
import json
import os
import zipfile

import pytest
import requests
from sources import base, opendart


def _response(chunks, status=200):
    """A real requests.Response over `chunks`; .sent counts how many were read."""
    resp = requests.Response()
    resp.status_code, resp.url, resp.sent, resp.closed = status, "https://x.test/a", 0, False

    class Raw:
        def stream(self, size, decode_content=True):
            for c in chunks:
                resp.sent += 1
                yield c

        def close(self):
            resp.closed = True

        def release_conn(self):
            pass
    resp.raw = Raw()
    return resp


@pytest.fixture
def answer(monkeypatch, tmp_path):
    monkeypatch.setattr(base, "CACHE_DIR", tmp_path)

    def set_answer(chunks, status=200):
        resp = _response(chunks, status)

        def fake_get(url, stream=False, **kwargs):
            assert stream, "the body must not be read before the limit applies"
            return resp
        monkeypatch.setattr(base.requests, "get", fake_get)
        return resp
    return set_answer


def test_normal_answer_is_unchanged(answer):
    answer([b'{"a": ', "\"\ud55c\"}".encode()])
    r = base.get("https://x.test/a")
    assert (r.json(), r.content) == ({"a": "한"}, '{"a": "한"}'.encode())


def test_answer_of_exactly_the_limit_is_accepted(answer):
    answer([b"x" * 10])
    assert base.get("https://x.test/a", max_bytes=10).content == b"x" * 10


def test_endless_answer_is_stopped_at_the_limit(answer):
    resp = answer(b"x" * 1024 for _ in range(10_000_000))
    with pytest.raises(base.FetchError, match="x.test: answer is larger than 4096 bytes"):
        base.get("https://x.test/a?api_key=s3cretkey99", max_bytes=4096)
    assert resp.sent == 5 and resp.closed


def test_oversized_answer_keeps_the_last_good_one(answer, tmp_path):
    path = tmp_path / "k.json"
    path.write_text('{"good": 1}')
    os.utime(path, (1, 1))  # expired
    answer([b"[" + b"1," * 100 + b"1]"])
    assert base.get_json("https://x.test/a", "k", max_bytes=50) == {"good": 1}
    assert json.loads(path.read_text()) == {"good": 1}


def _zip(data: bytes) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("CORPCODE.xml", data)
    return out.getvalue()


def test_corp_codes_are_read_from_the_zip(answer, monkeypatch, tmp_path):
    monkeypatch.setattr(opendart, "CACHE_DIR", tmp_path)
    xml = "<r><list><corp_code>00126380</corp_code><stock_code>005930</stock_code></list></r>"
    answer([_zip(xml.encode())])
    assert opendart._corp_code_map() == {"005930": "00126380"}


def test_zip_that_unpacks_too_large_is_refused():
    with pytest.raises(base.FetchError, match="unpacks to more than 1000 bytes"):
        opendart._unzip_first(_zip(b"0" * 100_000), max_bytes=1000)


def test_zip_that_lies_about_its_size_is_refused(monkeypatch):
    blob = _zip(b"0" * 100_000)
    real = zipfile.ZipFile.infolist

    def lying(self):
        info = real(self)
        info[0].file_size = 10
        return info
    monkeypatch.setattr(zipfile.ZipFile, "infolist", lying)
    # Python stops at the declared size and then finds the checksum wrong: refused either way.
    with pytest.raises((base.FetchError, zipfile.BadZipFile)):
        opendart._unzip_first(blob, max_bytes=1000)
