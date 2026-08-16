# SmartStream API - Journal de Bord Technique & Architecture (MEMORY.md)

> **CONSIGNE OBLIGATOIRE DE MISE À JOUR** :
> Ce document est la mémoire vivante de l'architecture du projet SmartStream API.
> Tout développeur ou agent IA modifiant la structure, ajoutant un module, modifiant un algorithme ou faisant évoluer la pile technique **DOIT IMPÉRATIVEMENT** mettre à jour ce fichier immédiatement après l'exécution des changements.

---

## 1. État Actuel du Projet

- **Phase Actuelle** : Phase V2 Finalisée (Phases 1 à 4) - Moteurs V2 Audio Chromaprint + Smith-Waterman & Visuel ImageHash DCT + absdiff & DevSecOps Hardening
- **Environnement** : Python 3.10 / 3.11 avec `libchromaprint-tools` (`fpcalc`), `FFmpeg` et OpenCV.
- **Statut des Tests** : 100% de succès sur la suite Pytest (27 tests unitaires et d'intégration validés).

---

## 2. Décisions Architectures et Briques Métier

### A. Bouclier Réseau Anti-SSRF (`src/core/security.py`)
- **Objectif** : Intercepter toute tentative d'attaque de type Server-Side Request Forgery (SSRF) lors de la soumission d'URL de flux vidéo par les clients.
- **Principe Algorithmique (Pseudo-code)** :

```text
FONCTION validate_url_security(url: chaîne) -> booléen:
    SI url est vide OU non-chaîne ALORS
        RETOURNER Faux
    
    TENTER:
        parsed_url = analyser_url(url)
        SI schema(parsed_url) PAS DANS ["http", "https"] ALORS
            RETOURNER Faux
        
        hostname = nom_hote(parsed_url)
        SI hostname est vide ALORS
            RETOURNER Faux
        
        ip_texte = resoudre_dns(hostname)
        ip_objet = convertir_ip(ip_texte)
        
        SI ip_objet.est_privee OU ip_objet.est_loopback OU ip_objet.est_reservee ALORS
            RETOURNER Faux
        
        RETOURNER Vrai
    EN CAS D'ERREUR (DNS_fail, Format_invalide):
        RETOURNER Faux
```

### C. Contrats de Données & Schemas Pydantic v2 (`src/models/schemas.py`)
- **Objectif** : Garantir la validation stricte des entrées et l'immutabilité du contrat de réponse JSON `AnalysisResponse` exigé par les clients B2B.
- **Structure du Payload Contractuel** :
  - `SubmitTaskRequest` : Validation de l'URL vidéo cliente (`video_url`) et endpoint de retour optionnel (`webhook_url`).
  - `AnalysisResponse` :
    - `api_version` (ex: `"2026-08"`)
    - `video_id` (Identifiant unique du média)
    - `processing_time_seconds` (Temps d'exécution sur CPU)
    - `playback_features` :
      - `skip_markers` : `intro` & `outro` (`start`, `end`, `confidence_score`)
      - `transitions` : `has_post_credits_scene`, `post_credits_start`

### D. Circuit d'Ingestion Asynchrone (API -> Redis -> Worker -> Webhook)
- **Objectif** : Traiter les fichiers vidéos de manière asynchrone non-bloquante pour conserver un temps de réponse HTTP instantané (< 50ms).
- **Architecture de la Plomberie** :
  1. `POST /api/v1/analyze` : Valide l'URL (`validate_url_security`), produit un job ARQ et l'insère dans la file Redis (`app.state.redis_pool`). Retourne immédiatement `HTTP 202 Accepted` me avec le `task_id`.
  2. `GET /api/v1/results/{task_id}` : Interroge le statut du job dans Redis (`pending`, `in_progress`, `completed`).
  3. `src/workers/tasks.py` (`process_video_task`) : Le worker extrait le job de la file Redis, crée un dossier de travail éphémère (`tempfile.TemporaryDirectory`), effectue les calculs et expédie le JSON de résultat via un POST HTTP Webhook (`httpx.AsyncClient`) si une URL de webhook a été fournie.

### E. Moteurs d'Analyse CPU (`src/services/audio_engine.py` & `src/services/vision_engine.py`)
- **Moteur Audio (Librosa + FFmpeg)** :
  - Extraction audio 16kHz mono WAV via commande sous-processus `FFmpeg`.
  - Corrélation croisée sur spectrogrammes STFT pour détecter la signature temporelle du générique d'intro (`detect_intro`).
  - Gestion du cold-start (Episode 1) avec renvoi d'un score de confiance nul (`0.0`).
- **Moteur Visuel (OpenCV + EasyOCR CPU)** :
  - Curseur positionné aux 7 dernières minutes du fichier via `cv2.CAP_PROP_POS_MSEC`.
  - **Optimisations CPU & RAM** : Rognage spatial sur le tiers inférieur (zone des crédits), redimensionnement largeur max 640px.
  - Libération mémoire stricte à chaque itération : `del frame`, `gc.collect()`, et fermeture garantie `finally: cap.release()`.
  - Détection de scène post-générique (`has_post_credits_scene`) si la détection OCR s'interrompt prématurément avant la fin du flux.

### F. Back-Office SQLAdmin & Base de Données (`src/core/database.py`, `src/models/db_models.py`, `src/api/admin.py`)
- **Infrastructure PostgreSQL / Async SQLAlchemy 2.0** :
  - Engine asynchrone `create_async_engine` connecté à PostgreSQL 15 (`asyncpg`).
  - Initialisation automatique des tables au démarrage via l'event `lifespan` FastAPI (`Base.metadata.create_all`).
- **Modèles Métier Persistés** :
  - `Client` : API Key unique, statut d'activité (`is_active`), et plan tarifaire (`free`, `growth`, `enterprise`).
  - `AuditLog` : Traçabilité d'appel API par client (`client_id`, `video_url`, `origin_domain`, `timestamp`).
  - `TimemarkOverride` : Correction administrative manuelle (`video_id`, `intro_start`, `intro_end`, `outro_start`, `outro_end`).
- **Tableau de Bord Zéro-Code (SQLAdmin)** :
  - Administration graphique des clients et overrides de repères temporels.
  - `AuditLogAdmin` configuré en **Lecture Seule Absolue** (`can_create=False`, `can_edit=False`, `can_delete=False`).

### G. Assemblage Final, Authentification & Orchestration du Worker (`src/api/dependencies.py` & `src/workers/tasks.py`)
- **Authentification & Audit API Key** (`get_current_client`) :
  - Interception de l'en-tête `X-API-Key`.
  - Vérification en BDD du statut `is_active` du client. Levee d'une exception `HTTP 401 Unauthorized` si invalide ou inactif.
  - Enregistrement automatique et asynchrone d'une entrée de traçabilité dans `AuditLog`.
- **Orchestrateur Worker non-bloquant** (`process_video_task`) :
  - **Étape A (Override BDD)** : Vérification prioritaire de l'existence d'un `TimemarkOverride` pour le `video_id`. Si présent, forge immédiatement la réponse JSON avec un score de certitude de `100.0` sans calcul CPU.
  - **Étape B & C (Non-blocage Event Loop)** : Exécution des traitements CPU lourds (`detect_intro` et `detect_outro_and_post_credits`) obligatoirement encapsulée dans `asyncio.to_thread()`, préservant la réactivité de la boucle d'événements du worker ARQ.
  - **Étape D & E** : Construction de l'objet Pydantic `AnalysisResponse` strict et expédition asynchrone HTTP Webhook (`httpx.AsyncClient`).

### H. Intégration Continue (GitHub Actions) & Télémétrie Sentry (`.github/workflows/ci.yml` & `src/main.py`)
- **Workflow CI GitHub Actions** : Pipeline automatisé se déclenchant sur `push` et `pull_request` vers `main`. Exécute le linting via `ruff check .` et la suite de tests unitaires complète via `pytest` sur un runner `ubuntu-latest`.
- **Capture d'Erreurs Sentry** : Intégration conditionnelle de `sentry_sdk` avec l'extension FastAPI (`FastApiIntegration`). L'initialisation est activée uniquement si la variable d'environnement `SENTRY_DSN` est définie.

---

## 3. Historique des Modifications Architecturelles

| Date | Auteur | Phase | Description |
| :--- | :--- | :--- | :--- |
| 2026-08-09 | Lead Dev | Phase 1 | Initialisation arborescence `smartstream_core`, setup Docker, pyproject.toml, module SSRF et tests unitaires. |
| 2026-08-09 | Lead Dev | Phase 1 | Implémentation des schémas Pydantic v2 (`SubmitTaskRequest`, `AnalysisResponse`) et validation Pytest (`test_schemas.py`). |
| 2026-08-09 | Lead Dev | Phase 1 & 3 | Finalisation du circuit asynchrone (FastAPI lifespan, routes `/analyze` & `/results`, Worker ARQ `process_video_task`, Docker Compose Redis, Webhook HTTPX). |
| 2026-08-09 | Lead Dev | Phase 2 | Implémentation du moteur audio (FFmpeg + Librosa), moteur visuel (OpenCV + EasyOCR CPU), `.gitignore` et tests mockés (`test_engines.py`). |
| 2026-08-09 | Lead Dev | Phase 3 | Configuration de la base de données PostgreSQL async, modèles SQLAlchemy (`Client`, `AuditLog`, `TimemarkOverride`), SQLAdmin back-office et tests SQLite (`test_database.py`). |
| 2026-08-09 | Lead Dev | Phase 3.3 | Assemblage final : Authentification X-API-Key, traçabilité AuditLog, overrides BDD et déchargement CPU-bound via `asyncio.to_thread()` (`test_integration.py`). |
| 2026-08-09 | Lead Dev | Phase 4 | Création du workspace frontend Next.js (App Router, Tailwind, TypeScript), intégration du DemoWidget interactif et de la page vitrine B2B. |
| 2026-08-09 | Lead Dev | Phase 9 | Configuration de l'intégration continue GitHub Actions (`ci.yml`), intégration Sentry (`sentry-sdk[fastapi]`) et ajout de `ruff`. |
| 2026-08-10 | Staff Engineer | Phase 13 | Implémentation du Zero Trust (Exceptions globales), création du SDK JavaScript B2B Vanilla, et câblage HTTP Frontend (Next.js) <-> Backend (FastAPI). |
| 2026-08-10 | Staff Engineer | Phase 13.5 | Finalisation du câblage du Dashboard B2B : Création des routes d'inscription client (`POST /clients/register`) et de configuration Webhook (`PUT /clients/webhook`), ajout de `webhook_url` en BDD, et intégration complète avec Next.js (`ApiKeyManager`, `WebhookConfig`). |
| 2026-08-10 | Architecte Backend | Phase 8 & 11 | Implémentation du module de Facturation et Quotas : Modèle `Client.hours_used`, moteur de quotas bloquant (HTTP 402), simulation d'incrémentation asynchrone dans le worker, route `POST /billing/checkout` avec mock Paystack/Stripe, et intégration de la grille tarifaire (Frontend Next.js). |
| 2026-08-11 | Architecte Backend | Core Engine Fix | Résolution des erreurs d'intro & post-crédits : Restriction de la recherche du générique aux 360 premières secondes, élimination du faux positif à 8:56 (cut density 1.205s à 2:35-3:30 retenu), et augmentation du seuil post-crédits à 15s pour ignorer les logos de production/bumpers de fin. |
| 2026-08-11 | Lead Dev | Hardening & Crash Test | Correctif de l'avertissement d'hydratation Next.js (`RootLayout` dans `layout.tsx` avec `suppressHydrationWarning`) contre les extensions de navigateur. Validation de 3 jobs d'analyse vidéo consécutifs en crash test client (`j_complete=3, j_failed=0`). |
| 2026-08-11 | Architecte R&D & DevSecOps | Refonte V2 (Phases 1-4) | Suppression de la dette technique (`librosa`, `scipy`, `easyocr`). Déploiement des moteurs V2 : Audio Chromaprint (`fpcalc`) + Smith-Waterman NumPy, Visuel ImageHash pHash DCT + `cv2.absdiff` à 24 FPS et Énergie Bimodale (Luminance + Audio RMS). Support `previous_video_url` pour le Cold Start d'épisodes (API FastAPI & UI Next.js `DemoWidget`). |
| 2026-08-11 | Architecte R&D & DevSecOps | Calibration & Hardening DevSecOps | **Audio** : Calibration Smith-Waterman à 10 bits max, pénalités `-2`, garde de confiance `< 60%` (Intro isolée à 18.2s vs ~20s réelles, élimination du faux positif de 2m57s). **Visuel** : Agnosticisme de résolution (`scale=320:180`), seuil dynamique adaptatif basé sur la médiane (`max(median * 5.0, 1000.0)`), et détection du pic prédominant. **Sécurité RAM/CPU** : Streaming binaire frame-par-frame (`172 800 octets`) en RAM $O(1)$, timeouts stricts `subprocess` et destruction forcée `proc.kill()` dans `finally`. Audit SAST (Bandit/Safety) et Pytest 100% (27/27). |
| 2026-08-16 | Architecte B2B & DevSecOps Senior | Remédiation Audit Externe (3 CVE Bloquantes) | **LFI** (`src/core/security.py`) : `validate_url_security` n'autorise plus `file://` que si `ENVIRONMENT="development"`, refus catégorique en production. **Téléchargement Distant** (`src/workers/tasks.py`) : câblage de `download_hls_segments` (`hls_parser.py`, jusque-là orphelin) via un nouvel helper `_fetch_video_source`, remplaçant l'écriture de fichier vide qui rendait toute analyse d'URL distante non fonctionnelle. **Contournement de Quota** (`src/api/routes.py`) : rate limiting `slowapi` (3/heure/IP) sur `POST /clients/register`, via une instance `Limiter` partagée extraite dans `src/core/limiter.py` pour éviter l'import circulaire avec `main.py`. Tests `test_security.py` et `test_api.py` mis à jour, Pytest 100% (29/29). |

---

## 4. Point d'Arrêt & Reprise pour la Prochaine Session

### 📌 Emplacement du Code
- Fichier concerné : `src/services/vision_engine.py`
- Fonction : `find_exact_cut(video_url: str, start_window: float, duration: float = 60.0) -> float`

### 🔍 Statut Actuel & Diagnostic
1. **Intro (`skip_intro`) : 100% VALIDAIS & CONFORME**
   - Résultat obtenu : `0.0s` à `18.2s` (`available: true`).
   - Conforme à l'attendu manuel (~20s). Aucun travail supplémentaire requis sur le moteur audio.

2. **Outro (`skip_credits`) : ENCORES À AJUSTER**
   - **Résultat obtenu :** `674.76s` (durée totale `679.92s`).
   - **Résultat attendu :** `~649.80s` (le vrai début du générique).
   - **Cause exacte :** Dans `find_exact_cut`, la boucle cherche le pic maximal absolu (`max_score`). Le fondu au noir final (5 secondes avant la fin de la vidéo) fait basculer la totalité des 57 600 pixels au noir, produisant le score théorique maximum de `57 600.0` et supplantant la coupure réelle du générique à `649.80s` (qui produisait pourtant un pic massif de `38 306.0`).

### 🎯 Objectif de la Prochaine Session
Modifier `find_exact_cut` dans `src/services/vision_engine.py` pour sélectionner le **premier pic majeur** (ex: premier pic dépassant un seuil absolu élevé tel que `15 000` ou `20 000`, ou un ratio du pic maximum) dans la fenêtre de scan des 60 dernières secondes, plutôt que de retenir aveuglément le tout dernier fondu au noir absolu.








