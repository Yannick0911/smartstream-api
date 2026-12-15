"""SSRF, rebinding, HLS ingestion limits and webhook signatures."""

import functools

import httpx
import pytest

import src.core.security as security
from src.services import hls_parser
from src.services.hls_parser import MediaFetchError, _select_window_segments, download_hls_segments
from src.workers.tasks import sign_webhook


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/",
        "http://127.0.0.1:8000/",
        "http://[::1]/",
        "http://10.0.0.5/",
        "http://192.168.1.1/",
        "http://172.16.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://100.100.100.200/",
        "http://224.0.0.1/",
        "http://0.0.0.0/",
        "http://[::ffff:127.0.0.1]/",
        "http://internal.test/",
        "ftp://example.com/",
        "http://user:pw@example.com/",
        "not a url",
        "http://",
        "",
    ],
)
def test_untrusted_urls_are_rejected(url):
    assert security.validate_url_security(url) is False


def test_public_url_is_pinned_to_its_vetted_ip():
    assert security.validate_url_security("https://example.com/v.m3u8") is True
    assert security.pin_url("https://example.com:8443/a/b.m3u8?x=1") == (
        "https://93.184.215.14:8443/a/b.m3u8?x=1",
        "example.com:8443",
    )


def test_file_scheme_only_in_development(monkeypatch):
    assert security.validate_url_security("file:///etc/passwd") is False
    monkeypatch.setattr(security.settings, "environment", "development")
    assert security.validate_url_security("file:///tmp/fixture.mp4") is True


def _mock_cdn(monkeypatch, routes: dict[str, str | bytes]) -> list[str]:
    """Serve `routes` by path and record every request the downloader really issues."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(f"{request.headers['host']}{request.url.path}")
        body = routes.get(request.url.path)
        return httpx.Response(404) if body is None else httpx.Response(200, content=body)

    client = functools.partial(httpx.AsyncClient, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(hls_parser.httpx, "AsyncClient", client)
    return seen


async def test_master_playlist_cannot_pivot_to_internal_host(monkeypatch, tmp_path):
    seen = _mock_cdn(
        monkeypatch,
        {
            "/master.m3u8": "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\nhttp://169.254.169.254/latest/x.m3u8\n",
        },
    )
    with pytest.raises(security.UnsafeURLError):
        await download_hls_segments("https://cdn.example.com/master.m3u8", str(tmp_path / "out"))
    assert seen == ["cdn.example.com/master.m3u8"]  # the metadata endpoint was never contacted


async def test_lightest_variant_and_init_segment_are_fetched(monkeypatch, tmp_path):
    seen = _mock_cdn(
        monkeypatch,
        {
            "/master.m3u8": "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=5000000\nhi.m3u8\n"
            "#EXT-X-STREAM-INF:BANDWIDTH=300000\nlo.m3u8\n",
            "/lo.m3u8": '#EXTM3U\n#EXT-X-MAP:URI="init.mp4"\n#EXTINF:4,\ns1.m4s\n#EXTINF:4,\ns2.m4s\n#EXT-X-ENDLIST\n',
            "/init.mp4": b"I",
            "/s1.m4s": b"A",
            "/s2.m4s": b"B",
        },
    )
    out = tmp_path / "out"
    await download_hls_segments("https://cdn.example.com/master.m3u8", str(out))
    assert out.read_bytes() == b"IAB"
    assert "cdn.example.com/hi.m3u8" not in seen


async def test_encrypted_and_non_hls_sources_are_refused(monkeypatch, tmp_path):
    _mock_cdn(
        monkeypatch,
        {
            "/enc.m3u8": '#EXTM3U\n#EXT-X-KEY:METHOD=AES-128,URI="k"\n#EXTINF:4,\ns.ts\n#EXT-X-ENDLIST\n',
            "/movie.mp4": b"\x00\x00\x00\x18ftypmp42",
        },
    )
    for path in ("enc.m3u8", "movie.mp4"):
        with pytest.raises(MediaFetchError):
            await download_hls_segments(f"https://cdn.example.com/{path}", str(tmp_path / "out"))


async def test_oversized_playlist_is_cut_off(monkeypatch, tmp_path):
    _mock_cdn(monkeypatch, {"/big.m3u8": b"#EXTM3U\n" + b"#" * (hls_parser.MAX_PLAYLIST_BYTES + 1)})
    with pytest.raises(security.UnsafeURLError):
        await download_hls_segments("https://cdn.example.com/big.m3u8", str(tmp_path / "out"))


def test_window_selection_keeps_playback_order_without_overlap():
    class Seg:
        def __init__(self, i):
            self.uri, self.duration = f"s{i}", 10.0

    segs = [Seg(i) for i in range(10)]
    assert [s.uri for s in _select_window_segments(segs, 20, 30)] == ["s0", "s1", "s7", "s8", "s9"]
    assert len(_select_window_segments(segs, 60, 60)) == 10  # short media: every segment exactly once
    zero = [Seg(i) for i in range(5)]
    for s in zero:
        s.duration = 0.0  # hostile EXTINF:0 must not loop forever
    assert len(_select_window_segments(zero, 20, 20)) == 5


def test_webhook_signature_is_verifiable_and_bound_to_timestamp():
    body = b'{"status":"completed"}'
    sig = sign_webhook("whsec", 1700000000, body)
    assert sig == sign_webhook("whsec", 1700000000, body)
    assert sig != sign_webhook("whsec", 1700000001, body)
    assert sig != sign_webhook("other", 1700000000, body)
