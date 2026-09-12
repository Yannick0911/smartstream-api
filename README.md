# SmartStream API

Moteur B2B d'analyse vidéo asynchrone qui détecte les marqueurs intro/outro
(skip markers) d'un contenu vidéo et les expose via une API REST
(`POST /api/v1/analyze` → webhook), avec facturation par quota d'heures et
back-office client (clés API, overrides manuels, audit log en lecture seule).

## Stack technique

**Backend** (`smartstream_core/`) : Python 3.10/3.11, FastAPI + Uvicorn,
PostgreSQL 15 (SQLAlchemy 2.0 async / `asyncpg`), Redis + worker ARQ pour le
traitement asynchrone, SQLAdmin pour le back-office. Analyse média via
`libchromaprint-tools` (`fpcalc`), FFmpeg et OpenCV (`opencv-python-headless`,
`imagehash`, `pillow`). Rate limiting `slowapi`, télémétrie Sentry
conditionnelle. Migrations via Alembic. CI GitHub Actions (`ruff check .` +
Pytest sur push/PR vers `main`, voir `smartstream_core/.github/workflows/ci.yml`).

**Frontend** (`frontend/`) : Next.js 16 (App Router) + React 19 + TypeScript,
Tailwind CSS 4.

**SDK** (`sdk/`) : SDK JavaScript vanilla (`smartstream-player.js`) pour
l'intégration côté client B2B, avec une page de démo (`demo.html`).

**Scripts** (`scripts/`) : `run_qa_campaign.py`, campagne de QA/crash-test sur
corpus vidéo réel (voir `smartstream_core/QA_CRASH_TEST.md`).

**Tests** (`tests/`) : fixtures et rapports QA de la campagne de crash-test ;
les tests unitaires/intégration du backend vivent dans
`smartstream_core/tests/`.

## Installation et lancement local

### Prérequis

- Python 3.10+ et `pip`
- Node.js (pour le frontend Next.js)
- Docker (pour PostgreSQL et Redis via `docker-compose`)
- FFmpeg et `libchromaprint-tools` (fournit `fpcalc`) installés sur le système

### Backend (`smartstream_core/`)

```bash
cd smartstream_core

# dépendances Python (installe fastapi, sqlalchemy, arq, etc. + outils dev)
pip install -e .[dev]

# services PostgreSQL (port 5435) et Redis (port 6379)
docker-compose up -d

# lancer l'API en local (rechargement à chaud)
uvicorn src.main:app --reload
```

L'API écoute par défaut sur `http://localhost:8000`. La configuration
(`src/core/config.py`) se surcharge via un fichier `.env` à la racine de
`smartstream_core/` (`redis_url`, `database_url`, `admin_secret_key`,
`sentry_dsn`, `environment`) — toutes les valeurs ont un défaut de
développement, aucune n'est obligatoire pour démarrer en local.

Lancer les tests et le lint (les deux checks exécutés en CI) :

```bash
ruff check .
pytest
```

### Frontend (`frontend/`)

```bash
cd frontend
npm install
npm run dev
```

Ouvrir `http://localhost:3000`.

### SDK

`sdk/demo.html` est une démo statique du SDK JavaScript
(`sdk/smartstream-player.js`) : l'ouvrir directement dans un navigateur.

## Déploiement

Aucun déploiement actif recensé à ce jour (pas d'URL de production connue).

## Documentation complémentaire

- `PROJECT_STATUS.md` — état courant du projet, décisions clés, points
  bloquants.
- `docs/SECURITY_REPORT.md` — rapport d'audit et de remédiation sécurité.
- `smartstream_core/QA_CRASH_TEST.md` — protocole de crash-test live-action.
