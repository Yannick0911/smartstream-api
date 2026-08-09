# SmartStream API - Journal de Bord Technique & Architecture (MEMORY.md)

> **CONSIGNE OBLIGATOIRE DE MISE À JOUR** :
> Ce document est la mémoire vivante de l'architecture du projet SmartStream API.
> Tout développeur ou agent IA modifiant la structure, ajoutant un module, modifiant un algorithme ou faisant évoluer la pile technique **DOIT IMPÉRATIVEMENT** mettre à jour ce fichier immédiatement après l'exécution des changements.

---

## 1. État Actuel du Projet

- **Phase Actuelle** : Phase 1 - Infrastructure Sécurisée & Modulaire
- **Environnement** : Python 3.11-slim avec installation du binaire système `FFmpeg`.
- **Statut des Tests** : 100% de succès sur la suite Pytest (`tests/test_security.py`).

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

### B. Point d'Entrée FastAPI (`src/main.py`)
- Instanciation d'une application FastAPI 7.0.0.
- Placeholders structurés et prêts pour l'intégration de SlowAPI (Rate Limiting) et SQLAdmin (Back-office zéro-code).

---

## 3. Historique des Modifications Architecturelles

| Date | Auteur | Phase | Description |
| :--- | :--- | :--- | :--- |
| 2026-08-09 | Lead Dev | Phase 1 | Initialisation arborescence `smartstream_core`, setup Docker, pyproject.toml, module SSRF et tests unitaires. |
