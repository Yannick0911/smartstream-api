# SmartStream API | Intro & End-Credits Skip Markers as a Service

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?style=flat-square&logo=fastapi&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-ARQ_Workers-DC382D?style=flat-square&logo=redis&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![FFmpeg](https://img.shields.io/badge/Media-FFmpeg_+_OpenCV_+_SciPy-007808?style=flat-square)

SmartStream analyzes an HLS stream and returns the markers a player needs for a Netflix-style experience: **skip intro**, **skip credits**, **post-credits scene** and the **next-episode** prompt. Jobs run asynchronously on CPU workers; results are delivered by signed webhook and kept for polling.

## Architecture

```mermaid
flowchart LR
    CLIENT["Platform backend"] -->|POST /api/v1/analyze| API["FastAPI<br/>(API key · quota · SSRF gate)"]
    API -->|JSON job| REDIS[("Redis / ARQ")]
    REDIS --> WORKER["Worker<br/>HLS windows → FFmpeg · OpenCV · SciPy"]
    WORKER -->|Results & usage| PG[("PostgreSQL")]
    WORKER -->|Signed webhook| CLIENT
    PLAYER["Player + SDK"] -. markers via platform backend .-> CLIENT
```

The worker downloads only the opening and closing windows of the stream (lightest rendition), so a one-hour episode costs a few dozen megabytes. Segment timestamps are preserved, so markers land on the real timeline.

## Detection engine

**Credits (single episode, no reference needed).** The closing 15 minutes are decoded at 2 fps. Each frame gets two measurements: the area of legible text lines (morphological gradient + connected components, subtitle band ignored) and how rigidly the picture moves (phase correlation: a roll or a card moves as one block, footage does not). A maximum-subarray search over the per-frame evidence finds the roll; it is split on stretches of plain story and extended back to the black or artwork it opens on. The start is then refined on every native frame to the first legible line or the first frame of the fade that introduces it. A story scene after the roll (moving, text-free, ≥ 15 s, no more roll after it) is reported as post-credits.

**Intro (two episodes of a series).** The first 10 minutes of both soundtracks (8 kHz mono) are aligned by GCC-PHAT cross-correlation; the longest stretch that stays correlated after alignment is the shared intro, and both edges are located to the sample by a change-point search on the aligned signals. Without a previous episode, no intro is returned.

Timestamps come from FFmpeg's presentation stamps, so markers match the player's `currentTime` on MP4 and HLS (TS offsets, B-frames, gaps).

| Check | Result |
|---|---|
| 6 live-action titles vs operator ground truth (`scripts/run_qa_campaign.py`) | **GO**: credits 6/6 within the ±2 s operator uncertainty (worst +0.96 s), post-credits 1/1, no false positive; intro 2/2 pairs, 3/3 unrelated pairs rejected. 6–9 s per title. |
| 15 generated credits cases (23.976–59.94 fps, 360p–1080p, scope, crawl, cards, fades, cuts, burned subtitles, captions, post-credits) | Exact to the frame, except credits over moving footage (not detected: reported as unavailable, never a wrong marker). |
| Frame timestamps, MP4 and MPEG-TS with an 11.4 s clock offset and B-frames | Every frame correct, ≤ 0.05 ms (container rounding). |
| Intro edges: random signals with gain and 20 dB noise; real audio through different codecs and sample rates | ≤ 1 ms; ≤ 1 ms. Through HLS the edge includes the AAC priming delay (≈ 21 ms), as a player would play it. |

Known limits: credits printed over moving footage; a series' first episode has no intro reference. Only HLS sources are supported (TS or fMP4, unencrypted).

## API

All calls take `X-API-Key: ss_live_…`.

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/clients/register` | Create an account. Returns `api_key` and `webhook_secret` **once**. |
| `POST` | `/api/v1/analyze` | `{video_id, video_url, previous_video_url?, webhook_url?}` → `202 {task_id}` |
| `GET` | `/api/v1/analyze/{task_id}` | `queued` / `in_progress` / `completed` + `result` / `failed` + `error` |
| `GET` | `/api/v1/videos/{video_id}/markers` | Latest markers for a video (what your player backend serves) |
| `GET` | `/api/v1/clients/me` | Plan, usage and quota |
| `PUT` | `/api/v1/clients/webhook` | Default webhook URL |

Webhooks carry `X-SmartStream-Signature: t=<unix>,v1=<hex>` where `v1 = HMAC-SHA256(webhook_secret, "<t>.<raw body>")`. Reject stale timestamps and compare in constant time.

Player integration: fetch markers server-side, then `new SmartStreamPlayer(videoElement, markers, { onNextEpisode })` (`sdk/smartstream-player.js`). Never ship the API key to browsers.

## Run locally

```bash
cd smartstream_core
cp .env.example .env            # fill POSTGRES_PASSWORD and REDIS_PASSWORD
docker compose up -d --build    # postgres, redis, api (migrates on start), worker
curl -s localhost:8000/health

cd ../frontend
npm ci && npm run dev           # dashboard on :3000 (SMARTSTREAM_API_URL defaults to localhost:8000)
```

Development without Docker: `pip install -e ".[dev]"`, `alembic upgrade head`, `uvicorn src.main:app --reload`, `arq src.workers.tasks.WorkerSettings`. Set `ENVIRONMENT=development` to analyze local `file://` fixtures.

## Quality gates

`ruff` (with Bandit security rules), `pytest` (61 tests, offline, including FFmpeg-generated media), `pip-audit`, `npm audit`, ESLint, `tsc`, `next build` and gitleaks run in CI on every push. Security controls are documented in [`docs/SECURITY_REPORT.md`](docs/SECURITY_REPORT.md). Real-content QA: `scripts/run_qa_campaign.py` against operator ground truth.

## Author

Built by **Yannick Sica**, Full-Stack Engineer (Abidjan, Côte d'Ivoire).
