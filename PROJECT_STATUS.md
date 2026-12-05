# PROJECT_STATUS.md

## Stack et décisions clés

**Backend** : Python 3.10/3.11, FastAPI + Uvicorn, PostgreSQL 15 (async
SQLAlchemy 2.0 / `asyncpg`), Redis + worker ARQ pour le traitement
asynchrone, SQLAdmin pour le back-office. `libchromaprint-tools` (`fpcalc`),
FFmpeg et OpenCV pour l'analyse média. Sentry en télémétrie conditionnelle
(`SENTRY_DSN`). CI GitHub Actions (`ruff check .` + Pytest sur push/PR vers
`main`).

**Frontend** : Next.js (App Router) + TypeScript + Tailwind, SDK JavaScript
vanilla pour l'intégration B2B.

**Décision produit centrale** : détection des marqueurs intro/outro
(skip markers) sur du contenu vidéo, exposée en API B2B asynchrone
(`POST /api/v1/analyze` → webhook), avec facturation par quota d'heures et
back-office client (API keys, overrides manuels, audit log en lecture
seule).

**Décision d'architecture V2 notable** : abandon des approches par
amplitude/seuil statique pour la détection d'outro (mesurées comme
structurellement peu fiables sur corpus réel - voir gotchas), remplacées par
un modèle à deux régimes évalués en parallèle sur une seule passe FFmpeg
(rafale rythmique pour l'animation, défilement sombre soutenu pour le
live-action), avec fenêtre d'analyse adaptée à la durée du média.

**Sécurité** : anti-SSRF strict sur les URLs soumises par les clients
(rejet des IP privées/loopback/réservées, `file://` toléré uniquement en
développement), authentification par `X-API-Key` avec audit automatique,
rate limiting `slowapi` sur les endpoints sensibles.

## État actuel

- Moteur V2 finalisé : audio (Chromaprint `fpcalc` + Smith-Waterman NumPy)
  et visuel (ImageHash pHash DCT + `cv2.absdiff`), dette technique de la V1
  (`librosa`, `scipy`, `easyocr`) supprimée.
- Qualité au vert au dernier point de contrôle (2026-08-17) : `ruff check .`
  à 0 violation, Pytest 44/44, `npx tsc --noEmit` à 0 erreur.
- Intro (`skip_intro`) : conforme, mesuré à 18.2s pour ~20s attendues
  manuellement, confiance 100.
- Outro Régime A (rafale rythmique, animation/action) : conforme, erreur
  ramenée à 0.000s sur le corpus de test après plusieurs itérations de
  calibration.
- Outro Régime B (défilement sombre soutenu, live-action) : implémenté et
  prouvé par tests synthétiques uniquement - **jamais validé sur contenu
  réel**.
- 3 CVE bloquantes d'un audit externe corrigées le 2026-08-16 (LFI sur
  `file://` restreint à `development`, téléchargement HLS distant câblé,
  contournement de quota sur `/clients/register` corrigé par rate limiting).
- Frontend : `DemoWidget` durci (polling séquentiel avec `AbortController`
  au lieu d'un `setInterval` empilant des requêtes concurrentes).

## En cours

- Il existe des modifications locales non commitées sur
  `frontend/src/components/DemoWidget.tsx` et sur ce `MEMORY.md` d'origine
  au moment de cette consolidation, ainsi que des fichiers non suivis
  (`scripts/`, `tests/`) - à vérifier avant de considérer l'état ci-dessus
  comme figé (voir `git status`).

## Bloquant / en attente d'une décision utilisateur

1. **Campagne de crash test live-action réelle non exécutée.** Le protocole
   est prêt (`smartstream_core/QA_CRASH_TEST.md`) mais le corpus de 6
   vidéos (`LA-01` à `LA-06`) reste à constituer - condition pour valider
   le Régime B en conditions réelles.
2. **Score de confiance cosmétique** : `detect_outro_and_post_credits`
   renvoie `92.5` ou `75.0` selon un simple test d'égalité, sans lien avec
   une mesure réelle (longueur de rafale ou durée de maintien).
3. **Facturation forfaitaire** : `_increment_client_usage` facture `0.4h`
   par job quelle que soit la durée réelle du média.
4. **Pas de téléchargement MP4 progressif distant** : `download_hls_segments`
   ne gère que les manifestes HLS ; une URL MP4 distante lève une
   `ValueError`.
5. **Faux positif potentiel post-générique** : `detect_post_credits_bimodal`
   se déclenche sur toute remontée conjointe luminance + RMS, y compris les
   logos de production et bumpers de fin.
6. **`except Exception` générique dans `detect_intro`** - avale toute
   défaillance d'empreinte en la déguisant en Cold Start, contraire à la
   règle de gestion granulaire des erreurs (`00-code-quality-core.md` §4).

## Dernière session

Consolidation de `smartstream_core/MEMORY.md` dans ce fichier (format
standard du gabarit) et propagation des 3 fichiers de règles du starter kit
(`00`, `10`, `25`). Historique détaillé phase par phase (dates, auteurs,
mesures) conservé dans `smartstream_core/MEMORY.md.migre` et dans `git log`.
