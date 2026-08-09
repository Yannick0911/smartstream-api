# SmartStream API - Directives de Code et Standards Qualité (RULES.md)

Ce document régit la qualité, la structure et la maintenabilité du code source de SmartStream API. Toutes les modifications doivent s'y conformer strictement.

---

## 1. Conception & Clean Architecture
- **Single Responsibility Principle (SRP)** : Une fonction ne doit accomplir qu'une seule tâche. Taille maximale : **25 lignes de code exécutable** par fonction.
- **DRY (Don't Repeat Yourself)** : Zéro duplication de logique.
- **Séparation des responsabilités** : Découpage strict entre la logique métier (`services/`), les structures de données (`models/`), les routes API (`api/`) et l'infrastructure (`core/`, `workers/`).

## 2. Concision & Pattern Control Flow
- **Focus Delta** : Utiliser la notation de delta pour les révisions partielles.
- **KISS (Keep It Simple, Stupid)** : Interdiction d'ajouter des abstractions ou du sur-engineering prématuré.
- **Guard Clauses (Retours Anticipés)** : Utiliser systématiquement des garde-fous en début de fonction pour éliminer les blocs `if/else` imbriqués.

## 3. Robustesse & Typage Strict
- **Type Hints Obligatoires** : Typage strict sur tous les arguments de fonctions et valeurs de retour (`from typing import ...` ou syntaxe Python 3.10+ native).
- **Gestion Granulaire des Erreurs** : Attraper uniquement les exceptions ciblées (`except (socket.gaierror, ValueError):`). Interdiction des `except Exception` génériques non justifiés.
- **Testabilité** : Découplement du code et injection de dépendances.

## 4. Politique de Commentaires
- **Zéro commentaire évidents** : Pas de paraphrase de code.
- **Commenter uniquement le "Pourquoi"** : Expliciter uniquement les formules mathématiques, les optimisations de traitement du signal/vision, ou les contours d'edge cases contre-intuitifs.

## 5. Asynchronisme (Spécifique FastAPI)
- **Non-Blocage de l'Event Loop** : Interdiction absolue d'exécuter des I/O synchrones ou des traitements lourds CPU directement dans les fonctions de routes `async def`. Déléguer les calculs lourds aux workers `ARQ` / `Redis` ou utiliser `run_in_threadpool`.

## 6. Sécurité & Input Sanitization
- **Validation Pydantic** : Toute donnée entrante (Body, Query, Path) doit être validée par un schéma Pydantic strict avant d'atteindre la couche service.
- **SSRF Defense** : Interdiction de contacter des URL non vérifiées par `validate_url_security`.
