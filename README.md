# SmartStream API | Async B2B Video Intro/Outro Detection Engine

![Python](https://img.shields.io/badge/Python-3.10+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Async-009688?style=flat-square&logo=fastapi&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-ARQ_Workers-DC382D?style=flat-square&logo=redis&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-15_Async-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![FFmpeg](https://img.shields.io/badge/Media-FFmpeg_+_OpenCV_+_Chromaprint-007808?style=flat-square)

**SmartStream API** is an asynchronous **B2B video analysis engine** that automatically detects **intro and outro skip markers** (similar to Netflix's *"Skip Intro"*) and delivers timestamp payloads via REST API + webhooks, with usage-based quota billing.

---

## Architecture

```mermaid
flowchart LR
    CLIENT["B2B Streaming Platform"] -->|POST /api/v1/analyze| API["FastAPI Async Gateway<br/>(API Key Auth · Quota Check)"]
    API -->|Enqueue Job| REDIS[("Redis Queue")]
    REDIS --> WORKER["ARQ Async Worker<br/>(FFmpeg · OpenCV · Chromaprint fpcalc)"]
    WORKER -->|Persist Markers & Usage| PG[("PostgreSQL 15 / asyncpg")]
    WORKER -->|Signed Webhook Callback| CLIENT
    ADMIN["SQLAdmin Back-Office"] --> PG
```

---

## Key Engineering Highlights

- **Non-Blocking Media Pipeline**: Heavy audio/video fingerprinting (`libchromaprint-tools` / `fpcalc`, `FFmpeg`, `OpenCV`) runs off the HTTP thread inside dedicated **Redis + ARQ** async workers.
- **Full Async I/O Stack**: PostgreSQL 15 accessed via async SQLAlchemy 2.0 (`asyncpg`) for high-throughput job status polling and webhook dispatching.
- **B2B Ready**: API key authentication, hour-based quota metering, `SQLAdmin` operational back-office, and completed security audit (`docs/SECURITY_REPORT.md`).

---

## Development Timeline & Metrics

| Metric | Value |
|---|---|
| **Development Window** | Aug 2026 – Dec 2026 |
| **Active Build Days** | 8 focused engineering days |
| **Commit History** | 40 structured commits |
| **Role** | Solo Backend & Systems Engineer |

---

## Tech Stack

- **Core**: Python 3.10/3.11, FastAPI, Uvicorn, SQLAlchemy 2.0 (async / `asyncpg`), PostgreSQL 15
- **Async Processing**: Redis, ARQ workers
- **Media Processing**: FFmpeg, OpenCV, Chromaprint (`fpcalc`)
- **Admin & Security**: SQLAdmin, signed webhooks, `gitleaks`

---

## Local Setup

```bash
# Start infrastructure (PostgreSQL + Redis)
docker compose up -d

# Install & run API + Worker
pip install -r requirements.txt
cp .env.example .env
uvicorn smartstream_core.main:app --reload
arq smartstream_core.worker.WorkerSettings
```

---

## Author

Built by **Yannick Sica** | Full-Stack Engineer & AI-Native Solo Builder (Abidjan, Côte d'Ivoire).
