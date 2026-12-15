# PROJECT_STATUS.md

## Stack et décisions clés

**Backend** : Python 3.11+ (image 3.12), FastAPI, PostgreSQL 17 (SQLAlchemy 2 async, Alembic), Redis + ARQ (sérialisation JSON), SQLAdmin optionnel. FFmpeg 7, OpenCV, Chromaprint (`fpcalc`).

**Frontend** : Next.js 16 (App Router). La clé API vit dans un cookie `HttpOnly` lu par un proxy serveur (`/api/v1/*`), jamais par le JavaScript du navigateur.

**SDK** : `sdk/smartstream-player.js` reçoit les marqueurs (pas de clé) ; le backend de l'intégrateur les récupère via `GET /api/v1/videos/{id}/markers`.

**Ingestion** : HLS uniquement (TS et fMP4 non chiffrés), rendu le plus léger, fenêtres début (10 min) et fin (15 min). Les timestamps des segments sont conservés, donc les marqueurs tombent sur la timeline réelle (vérifié).

**Sécurité** : voir `docs/SECURITY_REPORT.md` (audit 2026-12-15, tous les points corrigés).

## État actuel (2026-12-15)

- Audit complet réalisé et remédié : SSRF (variantes HLS, CGNAT, rebinding), RCE pickle via Redis, `file://` par défaut, IDOR, clés en clair, webhooks non signés, quota, admin, CSP.
- Stack Docker validée de bout en bout sur un flux HLS public réel (inscription → analyse → résultat persisté → facturation à la durée réelle).
- Qualité : ruff (règles sécurité incluses) 0, pytest 62/62 hors ligne, ESLint 0, `tsc` 0, `next build` OK. CI à la racine (l'ancienne, dans `smartstream_core/.github`, n'a jamais tourné).

## Moteur de détection : état réel

- Calibration (2 épisodes d'animation, `~/test1.mp4`, `~/test2.mp4`) : générique exact (0,000 s), intro 4,21 → 22,41 s.
- Campagne live-action du 2026-08-17 (`tests/qa_reports/`) : **NO-GO**, 0/6 génériques à moins de 2 s, régime B en faux positif sur LA-04.
- Le corpus LA-01 à LA-06 n'est plus sur le disque local (`tests/fixtures/qa_corpus/` vide) ; les vidéos sont sur le Google Drive de l'utilisateur.

## En cours

Refonte du moteur de détection (phase 3) : recherche de l'état de l'art, nouvelle approche, validation sur corpus réel et tests mathématiques de précision.

## Dette connue

- MP4 progressif distant non supporté (HLS seulement).
- Paiement en ligne non implémenté (plans affichés « bientôt disponible »).
- Comptes gratuits « farmables » par rotation d'IP (3 inscriptions/h/IP).
