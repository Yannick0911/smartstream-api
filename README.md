# SmartStream API | Intro & End-Credits Skip Markers as a Service

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?style=flat-square&logo=fastapi&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-ARQ_Workers-DC382D?style=flat-square&logo=redis&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![FFmpeg](https://img.shields.io/badge/Media-FFmpeg_+_OpenCV_+_Chromaprint-007808?style=flat-square)

SmartStream analyzes an HLS stream and returns the markers a player needs for a Netflix-style experience: **skip intro**, **skip credits**, **post-credits scene** and the **next-episode** prompt. Jobs run asynchronously on CPU workers; results are delivered by signed webhook and kept for polling.

## Architecture

```mermaid
flowchart LR
    CLIENT["Platform backend"] -->|POST /api/v1/analyze| API["FastAPI<br/>(API key · quota · SSRF gate)"]
    API -->|JSON job| REDIS[("Redis / ARQ")]
    REDIS --> WORKER["Worker<br/>HLS windows → FFmpeg · OpenCV · Chromaprint"]
    WORKER -->|Results & usage| PG[("PostgreSQL")]
    WORKER -->|Signed webhook| CLIENT
    PLAYER["Player + SDK"] -. markers via platform backend .-> CLIENT
```

The worker downloads only the opening and closing windows of the stream (lightest rendition), so a one-hour episode costs a few dozen megabytes. Segment timestamps are preserved, so markers land on the real timeline.

## Engine status (measured, not claimed)

| Corpus | Result |
|---|---|
| 2 animated episodes used for calibration | Credits onset exact (0.000 s), intro aligned |
| 6 live-action titles (QA campaign 2026-08-17) | **NO-GO**: 0/6 credits within 2 s |

The current outro heuristics are tuned on animation and do not generalize. A rework of the detection engine is in progress; see `PROJECT_STATUS.md`. Only HLS sources are supported (TS or fMP4, unencrypted).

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

`ruff` (with Bandit security rules), `pytest` (62 tests, offline), `pip-audit`, `npm audit`, ESLint, `tsc`, `next build` and gitleaks run in CI on every push. Security controls are documented in [`docs/SECURITY_REPORT.md`](docs/SECURITY_REPORT.md). Real-content QA: `scripts/run_qa_campaign.py` against operator ground truth.

## Author

Built by **Yannick Sica**, Full-Stack Engineer (Abidjan, Côte d'Ivoire).
