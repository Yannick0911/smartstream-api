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
  2. `GET /api/v1/analyze/{task_id}` : Interroge le statut du job dans Redis (`in_progress`, `completed`).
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

### I. Modèle d'Ensemble Visuel pour la Détection d'Outro (`src/services/vision_engine.py`)

- **Objectif** : Localiser le début exact du générique de fin sans dépendre de l'amplitude d'une coupure, mesure qui s'est révélée structurellement inexploitable.

- **Pourquoi les approches par amplitude échouent (mesuré sur corpus réel)** :
  - **Maximum absolu** : le fondu au noir final fait basculer les 57 600 pixels, produisant le score plafond `57 600.0` que nul plan réel ne peut dépasser. Erreur constatée `+24.96s`.
  - **Premier pic / Z-Score seul** : les 60 dernières secondes contiennent des coupures narratives antérieures et **plus fortes** que le générique. Sur le corpus, le vrai début (`649.802s`, score `38 306`, z `5.09`) possède le z-score **le plus faible** des pics majeurs, derrière des coupures narratives à `622.677s` (z `5.14`) et `633.552s` (z `6.00`). Le premier dépassement aurait renvoyé `622.677s`, soit `-27s`.
  - **Seuil `max(median * 5.0, 1000.0)`** : inerte sur l'animation. La médiane vaut `0.0` car 61.2% des paires de trames sont strictement identiques (images tenues), donc le seuil retombe toujours sur le plancher constant.

- **Principe retenu : deux régimes structurels évalués en parallèle sur une seule passe FFmpeg.**

  **Régime A - Rafale rythmique** (animation, action). Le générique est un montage monté sur la musique.
  - Détection des coupures par seuil hybride : `seuil = max(0.20 x N_pixels, mu + 3 sigma)`. La composante `mu + 3 sigma` s'adapte à la ligne de base du mouvement local ; le plancher `0.20 x N_pixels` est indispensable car sur contenu statique `mu` et `sigma` s'effondrent et le seuil statistique dériverait vers le bruit de compression.
  - Sélection : premier instant de la **plus longue série** de coupures espacées de `<= 1.5s` (minimum 4). Le fondu au noir ne forme qu'une rafale de 3 trames, les coupures narratives des séries de 2 a 3 ; seul le générique produit une série de 23.

  **Régime B - Défilement lent sur fond noir** (live-action, cinéma). Signature exactement inverse : aucune coupure.
  - Condition soutenue sur `>= 8s` : luminance moyenne `<= 40/255` **et** mouvement inter-trame `<= 5%` des pixels (le texte défilant garde un mouvement faible mais non nul).
  - Garde anti-faux-positif : la médiane de luminance des 3 secondes précédentes doit valoir au moins `2x` le plafond d'obscurité, ce qui distingue une entrée en générique d'un simple plan sombre.

  **Arbitrage** : `find_exact_cut` retourne le **premier régime validé** (`min` des candidats). Si aucun ne valide, retour de `start_window` non raffiné, signalé par une confiance dégradée.

- **Fenêtre d'analyse dynamique** (`resolve_outro_window`) : le générique s'allonge avec le format, donc la queue scannée suit la durée. `< 20 min` -> `60s` ; `20-40 min` -> `120s` ; `>= 40 min` -> `180s`, borné par la durée totale.

- **Stratégie de Tests Synthétiques (`tests/test_vision_engine.py`)** : les deux régimes sont prouvés sans aucun fichier vidéo, via des flux d'octets générés qui imitent la sortie `image2pipe` de FFmpeg.
  - `SyntheticPipe` sert les trames **paresseusement** depuis un générateur et journalise chaque appel `read`, ce qui prouve la consommation trame par trame (`172 800 octets`) sans jamais matérialiser les ~54 Mo du flux complet.
  - Générateur Régime A : montage à valeur de plan alternée, coupures narratives isolées, rafale cadencée, puis trame intégralement noire (transition 100%) pour vérifier qu'elle est bien rejetée.
  - Générateur Régime B : bande de texte décalée cycliquement par `np.roll`, ce qui maintient luminance et mouvement inter-trame **strictement constants** même au franchissement du bord (un simple modulo introduisait une discontinuité et invalidait le test).
  - Résilience : un `TimeoutExpired` simulé est contenu (dégradation vers le marqueur non raffiné) et `proc.kill()` est asserté appelé, prouvant l'absence de processus zombie.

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
| 2026-08-16 | Ingénieur R&D | Correctif Moteur Outro (Rafale Rythmique) | Abandon de la sélection par pic maximal, qui capturait systématiquement le fondu au noir final (`57 600` pixels, erreur `+24.96s` sur les deux épisodes du corpus). Introduction du seuil hybride `max(0.20 x N_pixels, mu + 3 sigma)` et de la sélection par plus longue rafale rythmique. **Erreur ramenée à `0.000s` sur les deux épisodes** (`649.802s` et `653.986s`), pour ~2s de CPU. Balayage de 60 combinaisons de paramètres confirmant un plateau stable (z de 2.0 a 3.5, écart `<= 1.5s`), donc absence de surajustement. |
| 2026-08-16 | Architecte R&D & Lead QA | Modèle d'Ensemble, Tests Synthétiques & Purge CI | **Ensemble visuel** : ajout du détecteur Régime B (défilement sombre soutenu) évalué en parallèle du Régime A sur une passe FFmpeg unique (`WindowFeatures`), arbitrage par premier régime validé, et fenêtre d'analyse dynamique `60/120/180s` selon la durée (`resolve_outro_window`). **QA** : création de `tests/test_vision_engine.py` (12 tests) prouvant les deux régimes par flux d'octets synthétiques paresseux, plus la sécurité RAM (lecture par trames de `172 800` octets), le confinement de `TimeoutExpired` avec `proc.kill()`, et `shell=False`. Tests transversaux LFI/SSRF étendus au worker (`_validate_task_urls`). **Dette** : `ruff check .` ramené de 42 violations à **0**, toutes les fonctions ramenées sous la limite de 25 instructions de RULES.md (`smith_waterman`, `download_hls_segments`, `process_video_task`, `detect_post_credits_bimodal` découpées ; non-régression audio prouvée à `(0.0, 18.2, 100.0)`). Correction de deux bugs d'ordonnancement dans `hls_parser.py` : les segments étaient écrits sur disque via un `set()` (ordre aléatoire) et la fenêtre outro était concaténée en ordre anti-chronologique. Pytest 100% (44/44). |

| 2026-08-16 | Architecte Logiciel & DevOps | Reprise post-crash, Robustesse Frontend & Protocole QA | **Récupération** : diagnostic post-reboot concluant à un dépôt sain (`ruff` 0 violation, Pytest 44/44, `tsc` et `eslint` 0), donc **aucun rollback** ; les modifications en cours ont été conservées. **Frontend** : remplacement du `setInterval` de `DemoWidget` par une boucle de polling séquentielle (`runPolling`) - un sondage plus lent que l'intervalle de 2 s empilait des requêtes concurrentes et consommait le budget de 120 tentatives avec des appels jamais aboutis. Ajout d'un `AbortController` par exécution, propagé jusqu'à `fetch` via `AbortSignal.any` (composition avec le timeout dur de 15 s), qui annule réellement les requêtes en vol au démontage au lieu de laisser une réponse tardive écrire dans un composant démonté. Tolérance de `3` échecs consécutifs avant abandon, pour qu'un redémarrage de worker ne coule plus un job de quatre minutes. Chaînage des causes d'erreur (`new Error(msg, { cause })`). **QA** : création de `QA_CRASH_TEST.md`, grille méthodologique live-action (corpus adverse, vérité terrain, métriques instrumentées par régime, règle GO/NO-GO, taxonomie de défauts et format de consignation JSON). |

---

## 4. Point d'Arrêt & Reprise pour la Prochaine Session

### Statut Actuel (2026-08-16)

| Brique | Statut | Mesure |
| :--- | :--- | :--- |
| Intro (`skip_intro`) | CONFORME | `0.0s` a `18.2s`, confiance `100.0` (attendu manuel ~20s) |
| Outro Régime A (rafale) | CONFORME | Erreur `0.000s` sur les deux épisodes du corpus, ~2s CPU |
| Outro Régime B (défilement) | IMPLÉMENTÉ, NON VALIDÉ SUR RÉEL | Prouvé uniquement par flux synthétiques |
| Qualité | `ruff check .` a 0 violation, Pytest 44/44, aucune fonction > 25 instructions |

### Dette Connue & Priorités Suivantes

1. **Valider le Régime B sur du contenu live-action réel.** Le détecteur de défilement sombre n'a jamais vu de vrai film ; ses seuils (`40/255` de luminance, `5%` de mouvement, `8s` de maintien) sont physiquement motivés mais non calibrés sur corpus. C'est la priorité numéro un avant toute promesse commerciale sur ce segment. **Le protocole de mesure est prêt et figé dans `QA_CRASH_TEST.md`** : il reste à constituer le corpus et à exécuter la campagne. Point de rupture anticipé à quantifier en premier : `resolve_outro_window` plafonne la queue scannée à `180s`, alors qu'un générique de long-métrage dépasse couramment cette durée, ce qui place son début hors de la fenêtre analysée.
2. **Score de confiance cosmétique.** `detect_outro_and_post_credits` renvoie encore `92.5` ou `75.0` selon un simple test d'égalité. Cette valeur ne mesure rien : avant correction, le moteur annonçait `92.5` en se trompant de 25 secondes. Elle devrait dériver de la longueur de la rafale (Régime A) ou de la durée de maintien (Régime B).
3. **Facturation forfaitaire.** `_increment_client_usage` facture `0.4h` par job quelle que soit la durée réelle du média.
4. **`download_hls_segments` ne gère que les manifestes HLS.** Une URL MP4 progressive distante léve `ValueError` dans `_fetch_video_source`. Un chemin de téléchargement direct reste à ajouter si le catalogue client sert des fichiers progressifs.
5. **Faux positif potentiel post-générique.** `detect_post_credits_bimodal` déclenche sur toute remontée conjointe luminance + RMS, ce qui inclut les logos de production et bumpers de fin.
6. ~~**Fichiers `scratch*.py` encore versionnés**~~ **RÉSOLU (2026-08-16)** : les sept scripts `scratch*.py` et les quatre rapports d'audit générés (`bandit_report.txt`, `mypy_report.txt`, `pytest_report.txt`, `safety_report.txt`) ont été supprimés du suivi Git, et `.gitignore` interdit désormais leur réintroduction via les motifs `scratch*.py` et `*_report.txt`.

7. **`except Exception` générique dans `detect_intro`** (`src/services/audio_engine.py`). La clause avale toute défaillance d'empreinte en la déguisant en Cold Start, ce qui contrevient à la règle de gestion granulaire des erreurs de `RULES.md` §3 et rend le défaut `E-FP-EMPTY` du protocole QA indétectable depuis la réponse API.

