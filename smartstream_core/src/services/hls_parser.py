"""Secure HLS Parser for SSRF-protected streaming segment fetching.

Downloads only necessary chunks (first 3 minutes, last 5 minutes)
and enforces 20MB segment limits and timeout to prevent Zip Bombs.
"""

from typing import Any
from urllib.parse import urljoin

import httpx
import m3u8  # type: ignore

from src.core.security import validate_hls_manifest_urls

MAX_SEGMENT_BYTES = 20 * 1024 * 1024
DOWNLOAD_CHUNK_BYTES = 1024 * 1024


class SegmentSizeError(Exception):
    """Raised when a downloaded segment exceeds the maximum allowed size."""


async def _resolve_media_playlist(client: httpx.AsyncClient, m3u8_url: str) -> tuple[Any, str]:
    """Follow a master playlist down to a playable media playlist."""
    resp = await client.get(m3u8_url)
    resp.raise_for_status()
    playlist = m3u8.loads(resp.text)
    if not playlist.is_variant:
        return playlist, m3u8_url

    variant_url = playlist.playlists[0].uri
    if not variant_url.startswith("http"):
        variant_url = urljoin(m3u8_url, variant_url)

    resp = await client.get(variant_url)
    resp.raise_for_status()
    return m3u8.loads(resp.text), variant_url


def _select_window_segments(segments: list[Any], intro_mins: float, outro_mins: float) -> list[Any]:
    """Keep only the opening and closing windows, in chronological order."""
    intro: list[Any] = []
    elapsed = 0.0
    for segment in segments:
        intro.append(segment)
        elapsed += segment.duration or 0.0
        if elapsed >= intro_mins * 60:
            break

    total_duration = sum(s.duration or 0.0 for s in segments)
    if total_duration <= (intro_mins + outro_mins) * 60:
        return intro

    outro: list[Any] = []
    elapsed = 0.0
    for segment in reversed(segments):
        if segment in intro:
            break
        outro.append(segment)
        elapsed += segment.duration or 0.0
        if elapsed >= outro_mins * 60:
            break

    # The tail was walked backwards, so restore playback order before writing.
    return intro + list(reversed(outro))


def _absolute_segment_urls(segments: list[Any], base_url: str) -> list[str]:
    """Resolve segment URIs against the playlist base, preserving playback order."""
    urls = [s.uri if s.uri.startswith("http") else urljoin(base_url, s.uri) for s in segments]
    # dict.fromkeys dedupes while keeping order; a set would scramble the stream.
    return list(dict.fromkeys(urls))


async def _stream_segments_to_disk(client: httpx.AsyncClient, urls: list[str], output_path: str) -> None:
    """Append every segment to disk under a strict per-segment size cap."""
    with open(output_path, "wb") as handle:
        for url in urls:
            async with client.stream("GET", url) as resp:
                resp.raise_for_status()
                written = 0
                async for chunk in resp.aiter_bytes(chunk_size=DOWNLOAD_CHUNK_BYTES):
                    written += len(chunk)
                    if written > MAX_SEGMENT_BYTES:
                        raise SegmentSizeError("Segment exceeds 20MB limit (Zip Bomb prevention).")
                    handle.write(chunk)


async def download_hls_segments(
    m3u8_url: str, output_path: str, intro_mins: float = 3.0, outro_mins: float = 5.0
) -> bool:
    """Download HLS segments for intro and outro windows securely."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            playlist, base_url = await _resolve_media_playlist(client, m3u8_url)
            if not playlist.segments:
                return False

            targets = _select_window_segments(playlist.segments, intro_mins, outro_mins)
            segment_urls = _absolute_segment_urls(targets, base_url)
            if not validate_hls_manifest_urls(segment_urls):
                raise ValueError("Untrusted HLS segment URLs detected (SSRF prevention).")

            await _stream_segments_to_disk(client, segment_urls, output_path)
            return True

    except Exception:
        return False
