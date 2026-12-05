# Checklist Sécurité - à valider avant toute mise en production

Ce fichier s'utilise de deux façons :
1. **Passif** : chargé en contexte permanent par l'agent, qui doit s'y
   conformer au fil du développement - pas seulement en fin de projet.
2. **Actif** : avant un déploiement, demande explicitement à l'agent
   "audite ce repo contre 10-security-checklist.md" et fais-toi remettre un
   rapport point par point. Voir aussi `05-ai-agent-safety.md` pour les
   risques spécifiques au code généré par IA, et section RLS ci-dessous si
   Supabase/Postgres.

## Repère - OWASP Top 10:2025 (mis à jour nov. 2025)

Structure de référence pour prioriser. Deux nouveautés notables par rapport
à 2021 : le supply chain logiciel devient une catégorie à part entière, et
la gestion des erreurs aussi.

| # | Catégorie | Ce qui a changé |
|---|---|---|
| A01 | Broken Access Control | #1 inchangé - le SSRF y est maintenant fusionné |
| A02 | Security Misconfiguration | monte de #5 à #2 |
| A03 | Software Supply Chain Failures | **nouveau** - dépendances, CI/CD, build |
| A04 | Cryptographic Failures | descend de #2 à #4 |
| A05 | Injection | descend de #3 à #5 |
| A06 | Insecure Design | descend de #4 à #6 |
| A07 | Authentication Failures | inchangé, renommé |
| A08 | Software/Data Integrity Failures | inchangé |
| A09 | Security Logging & Alerting Failures | inchangé, renommé (l'alerting compte, pas que le log) |
| A10 | Mishandling of Exceptional Conditions | **nouveau** - mauvaise gestion des erreurs/exceptions |

## Secrets & configuration

- [ ] Toutes les clés API et secrets dans un fichier `.env`, jamais en dur.
- [ ] `.env` dans `.gitignore` - et vérifié qu'il n'a **jamais** été commit.
      S'il l'a été, un simple ajout au `.gitignore` ne suffit pas : il faut
      réécrire l'historique (`git filter-repo` ou BFG Repo-Cleaner) ET
      considérer tout secret exposé comme compromis - **le rotationner
      immédiatement**, même après la purge. Un secret fuité en clair sur
      GitHub peut être exploité en quelques minutes.
- [ ] Scan de secrets automatique en pre-commit ET en CI (gitleaks ou
      équivalent) - ne pas se reposer uniquement sur la vigilance humaine.
- [ ] Côté client, seule une clé **publique** est exposée. La clé secrète
      ne quitte jamais le serveur.
- [ ] Envisager **dotenvx** (`dotenvx.com`) pour chiffrer les valeurs du
      `.env` (clé publique intégrée au fichier, clé privée séparée jamais
      commitée) - défense en profondeur si le fichier fuit malgré tout
      (repo exposé, backup volé, CI compromis) : les valeurs restent
      inutilisables sans la clé privée.

## Authentification & mots de passe

- [ ] Hachage avec **Argon2id** (recommandation OWASP 2024+) : configuration
      minimale mémoire 19 MiB, itérations 2, parallélisme 1 - ou variante
      haute-mémoire (46 MiB, 1 itération) si CPU limité côté serveur. bcrypt
      (coût ≥ 12) reste acceptable si contrainte de librairie. Ne jamais
      utiliser SHA-256/SHA-512 seuls pour un mot de passe - ce sont des
      fonctions rapides, donc faites pour être brute-forcées vite.
- [ ] Confirmation par e-mail obligatoire à l'inscription.
- [ ] Un seul message d'erreur générique pour un échec de connexion
      ("identifiants invalides") - jamais "email inconnu" vs "mot de passe
      incorrect" séparément (évite l'énumération de comptes).

## Rate limiting & anti-brute-force

- [ ] Limitation active sur la page de connexion ET sur tous les endpoints
      sensibles (pas seulement le login).
- [ ] Préférer un **throttling progressif** (délai croissant entre
      tentatives) à un verrouillage dur après N échecs : un verrouillage dur
      peut être détourné par un attaquant pour bloquer légitimement les
      comptes d'autres utilisateurs (déni de service via ta propre
      sécurité).
- [ ] Réponse `429 Too Many Requests` avec en-tête `Retry-After`.
- [ ] MFA/2FA disponible sur les comptes - c'est le contrôle avec le
      meilleur ratio effort/impact contre le brute-force, à considérer même
      pour un MVP si le compte donne accès à des données sensibles.

## Sessions & tokens

- [ ] Cookies de session : `Secure`, `HttpOnly`, `SameSite` configurés.
- [ ] L'ID de session est régénéré après connexion (empêche la fixation de
      session) et après tout changement de privilège.
- [ ] Ré-authentification exigée après un événement à risque : changement
      de mot de passe/email, connexion depuis un appareil/IP inhabituel.
- [ ] Sessions avec expiration - pas de session éternelle.
- [ ] **JWT vs session** : pour une application mono-service classique (un
      seul backend qui sert ton propre frontend), une session serveur
      classique est plus simple et plus sûre qu'un JWT - révocation
      instantanée, pas de secret de signature à protéger. Le JWT ne se
      justifie que si plusieurs services indépendants doivent valider un
      token sans état partagé.
- [ ] Si JWT malgré tout : algorithme figé côté serveur (rejeter `none` et
      tout algorithme non attendu), expiration courte (5-15 min) sur le
      token d'accès avec rotation du refresh token, jamais de donnée
      sensible dans le payload (encodé, pas chiffré - lisible par n'importe
      qui).

## Autorisation

- [ ] Tous les droits d'accès vérifiés **côté serveur** - une vérification
      uniquement côté navigateur ne compte pas comme protection.
- [ ] Sur chaque endpoint qui reçoit un identifiant d'objet (`/api/items/42`),
      vérifier que l'appelant est bien propriétaire/autorisé sur CET objet
      précis, pas seulement qu'il est connecté (c'est la faille BOLA -
      première cause d'incidents API selon l'OWASP API Top 10, ~40% des
      attaques d'API observées).

## Protection des données & RLS (Supabase/Postgres)

Voir `05-ai-agent-safety.md` section 6 pour le protocole de test complet -
c'est la faille la plus documentée du code généré par IA en 2025-2026
(CVE-2025-48757, incident Moltbook). Résumé des points non négociables :
- [ ] RLS activée sur **toutes** les tables sans exception, y compris les
      tables secondaires (notifications, logs, réglages).
- [ ] Test anon-only effectué sur chaque table : 0 ligne retournée sans
      authentification.
- [ ] Clé `service_role` jamais exposée côté client.
- [ ] Sauvegarde automatique et régulière de la base de données selon la
      règle **3-2-1-1-0** : 3 copies, 2 supports différents, 1 hors-site, 1
      copie immuable/isolée, 0 erreur de restauration tolérée. Un backup
      jamais restauré en test n'est pas un backup fiable - teste la
      restauration au moins une fois par trimestre.

## Validation des entrées & upload de fichiers

- [ ] Toute donnée utilisateur validée par un schéma strict avant
      d'atteindre la base de données.
- [ ] Upload de fichiers - défense en profondeur, dans cet ordre :
      liste blanche de types acceptés (jamais une liste noire) → vérification
      du type par signature binaire ("magic bytes"), pas seulement
      l'extension ou le `Content-Type` déclaré par le client → taille
      maximale imposée côté serveur → renommage du fichier en identifiant
      aléatoire (le nom d'origine n'est jamais utilisé pour le stockage) →
      stockage hors racine web ou en object storage sans droit d'exécution
      → scan antivirus/malware avant mise à disposition → livraison via
      `Content-Disposition: attachment` avec une Content-Security-Policy
      stricte (empêche l'exécution d'un SVG/HTML malveillant uploadé).

## CORS

- [ ] Jamais `Access-Control-Allow-Origin: *` combiné à
      `Access-Control-Allow-Credentials: true` - cette combinaison contourne
      entièrement la same-origin policy pour un endpoint authentifié.
- [ ] Piège à vérifier en plus du wildcard : le **reflected origin**
      (l'origine reçue est renvoyée telle quelle sans être comparée à une
      liste blanche) - visuellement ça ressemble à une config correcte mais
      c'est fonctionnellement identique au wildcard.
- [ ] Liste blanche explicite de domaines, jamais un sous-domaine
      générique (`*.example.com`) si un sous-domaine oublié/abandonné peut
      être repris par un attaquant.

## Webhooks

- [ ] Vérification par signature HMAC sur le **corps brut** de la requête
      (avant tout parsing JSON - le parsing casse la signature) avec
      comparaison en temps constant.
- [ ] Horodatage inclus dans la signature, requêtes rejetées au-delà d'une
      fenêtre de 5 minutes (protection anti-rejeu).
- [ ] Traitement idempotent : dédoublonnage sur l'ID d'événement fourni par
      l'émetteur, pas seulement sur la signature.
- [ ] Rotation de secret possible sans interruption (accepter
      ancien+nouveau secret pendant une fenêtre de recouvrement).
- [ ] Jamais logger le payload complet ou le secret en clair.

### Paiement mobile money (Wave, Orange Money, MTN MoMo) - fallback et idempotence

Les passerelles mobile money ouest-africaines ont des retards de
notification fréquents et des pannes ponctuelles - ne jamais dépendre
d'un seul agrégateur pour un flux de paiement critique.

- [ ] **Djamo** (néobanque ivoirienne, réelle et sérieuse - 1M+
      utilisateurs, soutenue par Y Combinator/Partech) peut compléter la
      liste des moyens de paiement proposés au client final (cartes
      Visa émises par Djamo). **Vérifier avant intégration** si Djamo
      expose une API marchande/checkout comparable à Wave/CinetPay - les
      sources publiques la présentent surtout comme une app bancaire
      grand public, pas confirmé comme passerelle de paiement web
      intégrable au même titre que les autres.

- [ ] **Pattern de fallback stratégique** : paiement primaire via l'API
      directe du fournisseur (ex. Wave) ; en cas d'erreur `5xx` ou de
      timeout supérieur à 8 secondes, bascule automatique sur un
      agrégateur de repli (CinetPay, Bizao, Hub2) plutôt que d'échouer la
      transaction.
- [ ] **Schéma d'idempotence dédié**, une ligne par tentative de
      transaction avec une clé métier unique :
      ```sql
      CREATE TABLE payment_transactions (
          id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
          order_id VARCHAR(64) NOT NULL UNIQUE,
          provider VARCHAR(32) NOT NULL, -- 'wave', 'mtn', 'orange', 'cinetpay'
          provider_reference VARCHAR(128),
          amount NUMERIC(12, 2) NOT NULL,
          currency VARCHAR(3) DEFAULT 'XOF',
          status VARCHAR(32) NOT NULL DEFAULT 'PENDING',
          raw_webhook_payload JSONB,
          processed_at TIMESTAMP WITH TIME ZONE,
          created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
      );
      CREATE INDEX idx_payment_order ON payment_transactions(order_id);
      ```
      L'`order_id` unique empêche qu'un renvoi automatique de webhook par
      l'opérateur télécom ne crédite deux fois le même client.
- [ ] Ne jamais tester un flux de paiement mobile money uniquement en
      local avec des données mockées - exposer le staging via un tunnel
      (Cloudflare Tunnel, Ngrok) pour recevoir de vrais webhooks pendant
      les ateliers de recette.

## En-têtes de sécurité HTTP

- [ ] `Content-Security-Policy` sans `unsafe-inline` ni `unsafe-eval` - ces
      deux directives annulent l'essentiel de la protection anti-XSS de la
      CSP.
- [ ] `Strict-Transport-Security` (HSTS), au moins 1 an, `includeSubDomains`
      - n'active `preload` que si tous les sous-domaines sont
      définitivement en HTTPS (la sortie de la liste preload prend des
      mois).
- [ ] `X-Content-Type-Options: nosniff`, `Referrer-Policy` définie,
      `Permissions-Policy` pour désactiver les capacités navigateur non
      utilisées.

## Supply chain & dépendances

- [ ] Fichier de lock committé (`package-lock.json`, `poetry.lock`, etc.).
- [ ] Mise à jour automatisée des dépendances (Dependabot ou Renovate)
      avec revue avant merge, pas d'auto-merge aveugle.
- [ ] Voir `05-ai-agent-safety.md` pour le protocole anti-slopsquatting
      avant d'accepter une dépendance suggérée par l'agent.
- [ ] **Vérification ponctuelle mais prioritaire (menace active fin
      2025-2026)** : campagnes de scan de masse en cours ciblant
      spécifiquement Next.js et Vite pour voler des `.env` - vérifier la
      version installée contre CVE-2026-39364 (lecture de fichiers via
      Vite), CVE-2025-55182 "React2Shell" (Next.js, 900+ compromissions
      confirmées à ce jour), et CVE-2025-29927 (contournement de
      middleware Next.js). Une version vulnérable identifiée est un motif
      suffisant pour prioriser une mise à jour même majeure, en
      coordination avec l'utilisateur si le projet est en production.

## Journalisation & gestion des erreurs

- [ ] Messages d'erreur détaillés (stack trace, requête SQL) désactivés en
      production - message générique au client, détail dans les logs
      serveur uniquement.
- [ ] Logs non-verbeux et sans secret/PII en clair.
- [ ] Les événements de sécurité (échecs d'auth répétés, erreurs
      d'autorisation) sont non seulement loggés mais **déclenchent une
      alerte** - un log que personne ne regarde ne sert à rien en incident.
- [ ] Une exception inattendue échoue de façon fermée (accès refusé par
      défaut), jamais ouverte (accès accordé par défaut en cas d'erreur).
