# PROJECT_STATUS.md

## Stack et décisions clés

**Backend** : Python 3.11+ (image 3.12), FastAPI, PostgreSQL 17 (SQLAlchemy 2 async, Alembic), Redis + ARQ (sérialisation JSON), SQLAdmin optionnel. FFmpeg 7, OpenCV, NumPy/SciPy.

**Frontend** : Next.js 16 (App Router). La clé API vit dans un cookie `HttpOnly` lu par un proxy serveur (`/api/v1/*`), jamais par le JavaScript du navigateur.

**SDK** : `sdk/smartstream-player.js` reçoit les marqueurs (pas de clé) ; le backend de l'intégrateur les récupère via `GET /api/v1/videos/{id}/markers`.

**Ingestion** : HLS uniquement (TS et fMP4 non chiffrés), rendu le plus léger, fenêtres début (10 min) et fin (15 min). Les timestamps des segments sont conservés, donc les marqueurs tombent sur la timeline réelle (vérifié).

**Sécurité** : voir `docs/SECURITY_REPORT.md` (audit 2026-12-15, tous les points corrigés).

## État actuel (2026-12-15)

- Audit complet réalisé et remédié : SSRF (variantes HLS, CGNAT, rebinding), RCE pickle via Redis, `file://` par défaut, IDOR, clés en clair, webhooks non signés, quota, admin, CSP.
- Stack Docker validée de bout en bout sur un flux HLS public réel (inscription → analyse → résultat persisté → facturation à la durée réelle).
- Qualité : ruff (règles sécurité incluses) 0, pytest 61/61 hors ligne, ESLint 0, `tsc` 0, `next build` OK. CI à la racine (l'ancienne, dans `smartstream_core/.github`, n'a jamais tourné).

## Moteur de détection : état réel (2026-12-15)

- Moteur refait de zéro (phase 3) : générique = surface de texte lisible + mouvement rigide (corrélation de phase) + recherche de sous-tableau maximal, affiné à l'image native ; intro = corrélation croisée GCC-PHAT des bandes son de deux épisodes, bords à l'échantillon. Plus de Chromaprint, de Smith-Waterman ni de « régimes ».
- Campagne live-action (`scripts/run_qa_campaign.py`, vérité terrain opérateur) : **GO**. Génériques 6/6 dans ±2 s (pire +0,96 s), post-générique 1/1, aucun faux positif ; intro 2/2, 3/3 paires sans rapport rejetées.
- Tests mathématiques : horodatage image exact (≤ 0,05 ms) en MP4 et MPEG-TS décalé ; 15 cas synthétiques de génériques exacts à l'image ; bords d'intro ≤ 1 ms (signaux aléatoires et vrais codecs).
- Corpus LA-01 à LA-06 : sur le Google Drive de l'utilisateur, à placer dans `tests/fixtures/qa_corpus/` (ignoré par git) pour rejouer la campagne.

## Limites connues du moteur

- Génériques incrustés sur des images en mouvement : non détectés (renvoyés « indisponible », jamais un faux marqueur).
- Premier épisode d'une série (pas d'épisode précédent) : pas d'intro.

## Dette connue

- MP4 progressif distant non supporté (HLS seulement).
- Paiement en ligne non implémenté (plans affichés « bientôt disponible »).
- Comptes gratuits « farmables » par rotation d'IP (3 inscriptions/h/IP).
