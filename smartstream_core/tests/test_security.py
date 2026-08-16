"""Unit tests for Network Security & SSRF Protection module."""

import pytest

import src.core.security as security_module
from src.core.security import validate_hls_manifest_urls, validate_url_security
from src.workers.tasks import _validate_task_urls


def test_validate_url_security_valid_public_urls():
    """Verify that public, routable HTTP/HTTPS URLs are accepted."""
    assert validate_url_security("https://example.com/video.mp4") is True
    assert validate_url_security("http://8.8.8.8/stream.m3u8") is True
    assert validate_url_security("https://cloudflare.com/hls/ep1.m3u8") is True



def test_validate_url_security_blocks_loopback():
    """Verify that loopback addresses and localhost are blocked."""
    assert validate_url_security("http://127.0.0.1/video.mp4") is False
    assert validate_url_security("http://127.0.0.1:8000/internal") is False
    assert validate_url_security("http://localhost/video.mp4") is False
    assert validate_url_security("http://localhost:8000/api") is False


def test_validate_url_security_blocks_private_ips():
    """Verify that RFC 1918 private IP ranges are blocked."""
    assert validate_url_security("http://192.168.1.1/stream.mp4") is False
    assert validate_url_security("http://10.0.0.5/video.mkv") is False
    assert validate_url_security("http://172.16.0.1/media") is False
    assert validate_url_security("http://169.254.169.254/latest/meta-data/") is False  # AWS Metadata IP


def test_validate_url_security_invalid_schemes():
    """Verify that non-HTTP/HTTPS schemes are blocked."""
    assert validate_url_security("ftp://example.com/file.mp4") is False
    assert validate_url_security("gopher://localhost") is False
    assert validate_url_security("dict://localhost") is False


def test_validate_url_security_malformed_input():
    """Verify that invalid strings, empty values, or malformed inputs return False safely."""
    assert validate_url_security("") is False
    assert validate_url_security(None) is False  # type: ignore
    assert validate_url_security("not_a_valid_url") is False
    assert validate_url_security("http://") is False


def test_validate_url_security_allows_file_in_development(monkeypatch):
    """Verify local file:// fixtures are permitted only in the development environment."""
    monkeypatch.setattr(security_module.settings, "environment", "development")
    assert validate_url_security("file:///etc/passwd") is True


def test_validate_url_security_blocks_file_in_production(monkeypatch):
    """Verify the file:// LFI bypass is categorically rejected in production."""
    monkeypatch.setattr(security_module.settings, "environment", "production")
    assert validate_url_security("file:///etc/passwd") is False


def test_worker_rejects_local_file_payload_in_production(monkeypatch):
    """Verify the worker ingestion path enforces the LFI guard, not just the API layer."""
    monkeypatch.setattr(security_module.settings, "environment", "production")

    with pytest.raises(ValueError, match="untrusted video URL"):
        _validate_task_urls("file:///etc/shadow", None)


def test_worker_rejects_ssrf_webhook_target(monkeypatch):
    """Verify a public video paired with an internal webhook is still refused."""
    monkeypatch.setattr(security_module.settings, "environment", "production")

    with pytest.raises(ValueError, match="untrusted webhook URL"):
        _validate_task_urls("https://example.com/video.mp4", "http://169.254.169.254/latest/meta-data/")


def test_hls_manifest_rejects_any_untrusted_segment():
    """Verify one poisoned segment invalidates the whole manifest batch."""
    assert validate_hls_manifest_urls(["https://example.com/a.ts", "https://example.com/b.ts"]) is True
    assert validate_hls_manifest_urls(["https://example.com/a.ts", "http://127.0.0.1/b.ts"]) is False
