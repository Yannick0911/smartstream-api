"""Secure HLS Parser for SSRF-protected streaming segment fetching.

Downloads only necessary chunks (first 3 minutes, last 5 minutes)
and enforces 20MB segment limits and timeout to prevent Zip Bombs.
"""

import httpx
import m3u8  # type: ignore
import os
from urllib.parse import urljoin
from src.core.security import validate_hls_manifest_urls


class SegmentSizeError(Exception):
    """Raised when a downloaded segment exceeds the maximum allowed size."""
    pass


async def download_hls_segments(m3u8_url: str, output_path: str, intro_mins: float = 3.0, outro_mins: float = 5.0) -> bool:
    """Download HLS segments for intro and outro windows securely."""
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(m3u8_url)
            resp.raise_for_status()
            
            playlist = m3u8.loads(resp.text)
            if playlist.is_variant:
                # If master playlist, grab the first stream
                playlist_url = playlist.playlists[0].uri
                if not playlist_url.startswith("http"):
                    playlist_url = urljoin(m3u8_url, playlist_url)
                
                resp = await client.get(playlist_url)
                resp.raise_for_status()
                playlist = m3u8.loads(resp.text)
                base_url = playlist_url
            else:
                base_url = m3u8_url

            segments = playlist.segments
            if not segments:
                return False

            total_duration = sum(s.duration for s in segments if s.duration)
            
            # Select segments for first intro_mins and last outro_mins
            target_segments = []
            accumulated_time = 0.0
            
            # Intro window
            for s in segments:
                target_segments.append(s)
                accumulated_time += s.duration
                if accumulated_time >= intro_mins * 60:
                    break
                    
            # Outro window
            if total_duration > (intro_mins + outro_mins) * 60:
                accumulated_time = 0.0
                for s in reversed(segments):
                    if s not in target_segments:
                        target_segments.insert(len(target_segments), s)  # Keep it in end zone
                    accumulated_time += s.duration
                    if accumulated_time >= outro_mins * 60:
                        break

            # Validate all URLs
            segment_urls = []
            for s in target_segments:
                s_uri = s.uri if s.uri.startswith("http") else urljoin(base_url, s.uri)
                segment_urls.append(s_uri)

            if not validate_hls_manifest_urls(segment_urls):
                raise ValueError("Untrusted HLS segment URLs detected (SSRF prevention).")

            # Download securely
            with open(output_path, "wb") as f:
                for s_uri in set(segment_urls):  # use set to avoid downloading same segment twice just in case
                    async with client.stream("GET", s_uri) as s_resp:
                        s_resp.raise_for_status()
                        downloaded_bytes = 0
                        async for chunk in s_resp.aiter_bytes(chunk_size=1024*1024):
                            downloaded_bytes += len(chunk)
                            if downloaded_bytes > 20 * 1024 * 1024:  # 20 MB cap
                                raise SegmentSizeError("Segment exceeds 20MB limit (Zip Bomb prevention).")
                            f.write(chunk)
            
            return True
            
    except Exception:
        return False
