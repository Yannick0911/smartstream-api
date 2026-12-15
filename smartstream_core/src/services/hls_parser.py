"""SSRF-safe HLS ingestion: only the opening and closing windows are downloaded.

Segments keep their original timestamps (MPEG-TS PTS / fMP4 tfdt), so the stitched
file still reports positions on the real timeline: no offset bookkeeping needed.
"""

from typing import Any
from urllib.parse import urljoin

import httpx
import m3u8  # type: ignore[import-untyped]

from src.core.security import read_capped, safe_stream

MAX_PLAYLIST_BYTES = 2 * 1024 * 1024
MAX_SEGMENT_BYTES = 32 * 1024 * 1024
MAX_TOTAL_BYTES = 1024 * 1024 * 1024
MAX_SEGMENTS = 600


class MediaFetchError(Exception):
    """The remote media cannot be retrieved or is not supported."""


async def _get_playlist(client: httpx.AsyncClient, url: str) -> Any:
    async with safe_stream(client, "GET", url) as resp:
        if resp.status_code != 200:
            raise MediaFetchError(f"Playlist request failed with HTTP {resp.status_code}")
        text = (await read_capped(resp, MAX_PLAYLIST_BYTES)).decode("utf-8", "replace")
    if not text.lstrip().startswith("#EXTM3U"):
        raise MediaFetchError("Only HLS (.m3u8) sources are supported")
    return m3u8.loads(text, uri=url)


async def _resolve_media_playlist(client: httpx.AsyncClient, url: str) -> tuple[Any, str]:
    """Follow a master playlist to its lightest video rendition: analysis runs at 320x180 anyway."""
    playlist = await _get_playlist(client, url)
    if not playlist.is_variant:
        return playlist, url
    variant = min(playlist.playlists, key=lambda p: p.stream_info.bandwidth or 0)
    variant_url = urljoin(url, variant.uri)
    return await _get_playlist(client, variant_url), variant_url


def _select_window_segments(segments: list[Any], intro_seconds: float, outro_seconds: float) -> list[Any]:
    """Keep the opening and closing windows, in playback order, without overlap."""
    head, elapsed = [], 0.0
    for segment in segments:
        if elapsed >= intro_seconds:
            break
        head.append(segment)
        elapsed += segment.duration or 0.0

    tail, elapsed = [], 0.0
    for segment in reversed(segments[len(head) :]):
        if elapsed >= outro_seconds:
            break
        tail.append(segment)
        elapsed += segment.duration or 0.0
    return head + tail[::-1]


def _segment_urls(playlist: Any, segments: list[Any], base_url: str) -> list[str]:
    if any(key and key.method not in (None, "NONE") for key in playlist.keys):
        raise MediaFetchError("Encrypted HLS streams are not supported")
    if len(segments) > MAX_SEGMENTS:
        raise MediaFetchError("Too many segments in the analysis window")
    urls = [urljoin(base_url, s.uri) for s in segments]
    init = segments[0].init_section if segments else None
    # fMP4/CMAF fragments are undecodable without their initialization segment.
    return ([urljoin(base_url, init.uri)] if init is not None else []) + urls


async def _stream_to_disk(client: httpx.AsyncClient, urls: list[str], output_path: str) -> None:
    total = 0
    with open(output_path, "wb") as handle:  # noqa: ASYNC230 - local temp file, writes are bounded
        for url in urls:
            async with safe_stream(client, "GET", url) as resp:
                if resp.status_code != 200:
                    raise MediaFetchError(f"Segment request failed with HTTP {resp.status_code}")
                data = await read_capped(resp, MAX_SEGMENT_BYTES)
            total += len(data)
            if total > MAX_TOTAL_BYTES:
                raise MediaFetchError("Analysis window exceeds the download budget")
            handle.write(data)


async def download_hls_segments(
    m3u8_url: str, output_path: str, intro_seconds: float = 600.0, outro_seconds: float = 900.0
) -> None:
    """Materialize the analysis windows of an HLS stream into one local file."""
    async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0)) as client:
        playlist, base_url = await _resolve_media_playlist(client, m3u8_url)
        if not playlist.segments:
            raise MediaFetchError("Playlist has no segments")
        segments = _select_window_segments(list(playlist.segments), intro_seconds, outro_seconds)
        await _stream_to_disk(client, _segment_urls(playlist, segments, base_url), output_path)
