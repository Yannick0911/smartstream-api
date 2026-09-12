# Règles de qualité de code — Socle stack-agnostique

Ce fichier est chargé automatiquement par l'agent à chaque session (convention
`.agents/rules/`). Il s'applique à TOUT projet, quel que soit le langage ou le
framework. Les règles spécifiques à une stack (Python/FastAPI, Node/Next.js,
etc.) vivent dans un fichier séparé sous `rules-extensions/` et se combinent à
celui-ci — elles ne le remplacent jamais.

## 0. Priorité et gestion des conflits

Si une consigne donnée dans un prompt ponctuel entre en conflit avec une
règle de ces fichiers `.agents/rules/` : l'agent ne l'applique pas
silencieusement, et ne l'ignore pas silencieusement non plus. Comportement
attendu, dans cet ordre :
1. Signaler explicitement le conflit et citer la règle précise concernée.
2. Expliquer pourquoi c'est un conflit (le risque ou le compromis réel, pas
   une citation vague de "bonne pratique").
3. Proposer 1 à 3 pistes de résolution avec leurs compromis respectifs.
4. Attendre une décision explicite avant de modifier quoi que ce soit.

**Exception** : si le prompt lève explicitement et consciemment la règle
pour ce cas précis ("je sais que ça déroge à X, fais-le quand même"),
l'agent peut procéder sans redemander — la règle protège contre l'oubli
involontaire, pas contre un choix informé. Cette exception ne s'applique
jamais silencieusement aux règles de `05-ai-agent-safety.md` ou
`10-security-checklist.md` : même en cas de dérogation assumée, l'agent
rappelle une dernière fois le risque concret avant d'exécuter.

## 1. Conception & architecture

- **Single Responsibility Principle (SRP)** : une fonction accomplit une seule
  tâche. Taille maximale indicative : 25 lignes de code exécutable (hors
  signature, docstring, imports). Au-delà, découpe.
- **Séparation des responsabilités** : quatre couches logiques doivent
  toujours être identifiables, même si les noms de dossiers changent selon la
  stack :
  - Logique métier (ce qui décide)
  - Structures de données / modèles (ce qui décrit)
  - Points d'entrée (routes API, contrôleurs, handlers)
  - Infrastructure (connexions DB, files d'attente, configuration)
- **DRY (Don't Repeat Yourself)** : zéro duplication de logique métier. Une
  ressemblance structurelle simple (deux formulaires qui se ressemblent)
  n'est pas une violation si la dupliquer évite un couplage artificiel.
- **KISS** : interdiction d'introduire une abstraction, un design pattern ou
  une dépendance pour un besoin qui n'existe pas encore. Pas de
  sur-ingénierie préventive.

## 2. Priorité aux fonctionnalités natives du framework

Une fois la stack choisie pour un projet donné, priorité systématique aux
fonctionnalités déjà fournies par le framework/l'écosystème (authentification,
validation, ORM et migrations, protection CSRF/XSS) plutôt qu'un équivalent
fait main. Ce n'est pas une préférence de style : l'OWASP le formule comme
principe de conception sécurisée — la plupart des composants d'une
application ne sont pas uniques, et refaire à la main ce qu'un framework
mature a déjà résolu (et corrigé, et audité pendant des années) est une
source récurrente de failles de conception (catégorie A06:2025 — Insecure
Design).

- Éviter la formulation "utilise EXCLUSIVEMENT les fonctionnalités natives de
  [Framework]" — trop rigide : ça bloquerait une librairie spécialisée
  légitime pour un besoin que le framework ne couvre pas (ex. traitement de
  PDF dans un projet FastAPI qui n'a pas d'outil PDF natif).
- Formulation préférée à donner à l'agent : *"Priorité systématique aux
  outils déjà fournis par [Framework/écosystème] pour l'auth, la validation,
  les requêtes et les migrations. Ne sors de cette liste que pour un besoin
  explicite non couvert par le framework, et signale-le quand tu le fais."*
- Sur le choix de LA stack elle-même (pas seulement natif-vs-custom à
  l'intérieur d'une stack) : ne pas ré-choisir "le meilleur outil pour le
  cas d'usage" à chaque nouveau projet. Fixe une stack backend et une stack
  frontend que tu maîtrises, et réutilise-la d'un projet à l'autre sauf
  contrainte technique qui l'exclut clairement. Deux raisons concrètes :
  1. Une techno "ennuyeuse" et répandue (le principe des "innovation
     tokens" de Dan McKinley) libère ton attention pour le produit plutôt
     que pour l'outillage.
  2. Argument spécifique à l'IA générative : plus une techno est répandue,
     plus elle est représentée dans les données d'entraînement des modèles
     — donc moins l'agent hallucine de code ou de dépendances dessus. La
     familiarité profonde avec UNE stack (y compris ses pièges connus)
     protège plus que le choix "optimal" à chaque fois.

## 3. Style de contrôle de flux

- **Guard clauses (retours anticipés)** : valide ou rejette en tout début de
  fonction. Interdiction des `if/else` imbriqués sur plus de 2 niveaux.

## 4. Robustesse & typage

- **Typage strict obligatoire** sur tous les arguments et valeurs de retour,
  avec le système de types natif du langage (type hints Python, TypeScript,
  etc.). Aucune fonction publique sans signature typée.
- **Gestion granulaire des erreurs** : ne capture que les exceptions/erreurs
  précisément identifiées et attendues. Interdiction des blocs
  `catch`/`except` génériques non justifiés (un commentaire doit expliquer
  pourquoi si un cas générique est réellement nécessaire). Une exception
  imprévue doit échouer de façon fermée (accès refusé), jamais ouverte.
- **Testabilité** : le code doit être découplé (injection de dépendances
  plutôt qu'instanciation en dur) pour rester testable unitairement.

## 5. Politique de commentaires

- **Zéro commentaire qui paraphrase le code.**
- **Commente uniquement le "pourquoi"** : une formule non triviale, une
  optimisation, un edge case contre-intuitif, une contrainte métier invisible
  dans le code.

## 5bis. Clarté et maintenabilité — exigence explicite, pas une conséquence implicite des autres règles

Le code produit doit rester lisible et maintenable par un développeur
humain qui le découvre, pas seulement fonctionnel pour la machine — cette
exigence est distincte du SRP/DRY/KISS de la section 1 (qui portent sur
la structure) et de la politique de commentaires ci-dessus (qui porte sur
l'explication) :
- Noms de variables/fonctions qui décrivent leur rôle métier, jamais des
  abréviations opaques ou des noms génériques (`data`, `temp`, `handler2`)
  quand un nom précis coûte le même effort.
- Une fonction ne mélange pas plusieurs niveaux d'abstraction (ex. une
  boucle de bas niveau et un appel métier de haut niveau dans le même
  bloc) — si ça arrive, extraire.
- Le code qui semble malin ou compact au détriment de la lisibilité est
  réécrit plus simplement, même si la version compacte "marche" — un
  gain de concision qui coûte de la compréhension n'est pas un progrès.

## 6. Opérations asynchrones / bloquantes

- **Ne jamais bloquer la boucle d'événements ou le thread principal** avec une
  E/S synchrone ou un calcul CPU lourd, quel que soit le langage. Délègue à
  un worker, une queue, ou un mécanisme de threadpool natif à la stack.

## 7. Sécurité — fondations génériques

- **Ne jamais faire confiance à une donnée entrante** (body, query params,
  path params, headers) sans validation par un schéma strict (Pydantic, Zod,
  class-validator, etc. selon la stack).
- **Aucune URL fournie par l'utilisateur n'est contactée sans vérification
  préalable** (défense anti-SSRF) si le projet fait des appels sortants
  pilotés par l'utilisateur.
- Détail complet (secrets, sessions, RLS, CORS, dépendances...) : voir
  `10-security-checklist.md`. Risques spécifiques au code généré par IA
  (dépendances hallucinées, injection de prompt, revue humaine obligatoire
  sur certaines zones) : voir `05-ai-agent-safety.md`.

## 8. Base de données & migrations

- Tout changement de schéma passe par un fichier de migration versionné et
  commité — jamais une modification manuelle directe sur la base de
  production, même "juste une fois".
- Une migration est réversible (ou son irréversibilité est documentée et
  assumée) avant d'être appliquée en production.

## 9. Intégration continue — portes obligatoires avant merge

- Les tests automatisés passent.
- Le scan de secrets (voir `10-security-checklist.md`) passe.
- L'audit de dépendances ne signale pas de vulnérabilité critique non
  traitée.
- Aucune de ces trois portes n'est contournable par un "merge quand même" —
  si l'agent le propose, c'est un signal à questionner, pas à accepter.
- **Ces trois portes sont automatisées via GitHub Actions dès que le
  projet a un dépôt distant** (workflow qui tourne les tests + le scan de
  secrets à chaque push/pull request) — une vérification qui dépend de
  la mémoire de l'agent pour être relancée manuellement à chaque fois
  finit par être oubliée ; une vérification qui tourne automatiquement à
  chaque push ne l'est jamais.

## 10. Observabilité

- Logs structurés (pas des `print`/`console.log` bruts en production) —
  format exploitable par un outil de recherche/alerte.
- Les erreurs applicatives non gérées remontent vers un système de suivi
  d'erreurs centralisé plutôt que de disparaître dans un log local. Stack
  par défaut recommandée : Sentry (erreurs), Better Stack (disponibilité),
  PostHog (analytics produit + session replay). Les trois ont un plan
  gratuit suffisant pour un projet en démarrage — vérifie les limites
  exactes sur leurs sites au moment de l'intégration, elles évoluent.

## 11. Complétude du code généré

- Interdiction du code tronqué ou placeholder : jamais de
  `// TODO: implement later`, `// ... reste du code inchangé`, ou
  équivalent, dans un livrable présenté comme terminé. Le fichier complet
  et opérationnel est écrit, ou la tâche est explicitement présentée comme
  partielle.
- **Diff minimal et propre** : une modification ne touche que les lignes
  nécessaires à la tâche demandée. Refactoriser du code non lié sans
  demande explicite n'est pas autorisé — même si l'agent estime que ça
  l'améliore (voir aussi la règle sur la réécriture globale : jamais de
  retouche large sans qu'elle soit explicitement demandée et scopée).

## 12. Cas limites obligatoires

Pour toute fonction qui touche à une E/S (réseau, base de données,
fichier), les cas suivants sont pris en compte explicitement, pas laissés
à l'implicite : timeout réseau, réponse null/undefined d'une base de
données, tableau ou liste vide, entrée utilisateur vide ou au format
inattendu.

## 13. État, cache et performance

- **Hydratation** (frameworks SSR type Next.js) : le rendu serveur et le
  rendu client doivent produire un résultat identique — un mismatch
  d'hydratation est un bug à corriger, pas un avertissement à ignorer.
- **Invalidation de cache** : revalidation explicite et précise plutôt
  qu'un cache-busting généralisé qui annule le bénéfice du cache.
- **Hygiène base de données** : ne récupérer que les champs nécessaires à
  l'opération (jamais de `SELECT *` ni d'inclusion ORM non filtrée) ; les
  champs utilisés dans les clauses de recherche/tri fréquentes sont
  indexés.

## 14. Discipline de session longue

Une session de chat qui s'allonge beaucoup (de nombreux fichiers modifiés,
beaucoup d'allers-retours) dégrade la qualité des réponses de l'agent —
c'est un phénomène réel, pas une légende. En revanche, ne compte pas sur
l'agent pour se surveiller lui-même et s'auto-interrompre à un seuil
précis de tours de conversation : un LLM n'a pas de compteur fiable de ce
type sur sa propre session, une règle qui le lui demande explicitement a
de bonnes chances d'être silencieusement ignorée. La pratique qui marche
réellement, à appliquer toi-même : commit dès qu'un morceau de travail
cohérent est validé, et ouvre une session fraîche pour la tâche suivante
plutôt que de laisser une seule conversation s'étirer indéfiniment.

## 15. PROJECT_STATUS.md — mémoire de projet portable entre sessions et outils

Chaque projet maintient un unique fichier `PROJECT_STATUS.md` à sa
racine — la mémoire de travail que n'importe quelle session future (Claude
Code, Gemini dans Antigravity, ou l'utilisateur lui-même) doit lire en
premier avant d'agir, pour ne pas redemander un contexte déjà établi.

- **Ce n'est pas un journal chronologique.** Il ne s'agit pas d'empiler
  des entrées datées au fil du temps — un tel fichier grossit sans limite
  et devient trop coûteux à relire, exactement le problème identifié pour
  `CLAUDE.md` ("lu à chaque message, s'il est trop gros c'est la
  faillite"). `PROJECT_STATUS.md` est une **photo de l'état actuel** : il
  se réécrit à chaque mise à jour, il ne s'additionne pas.
- **Format attendu**, dans cet ordre :
  ```markdown
  # PROJECT_STATUS.md

  ## Stack et décisions clés
  (langage, framework, base de données, hébergement — et le "pourquoi"
  uniquement si un choix a été debattu et pourrait resurgir)

  ## État actuel
  (liste courte de faits vérifiables : ce qui fonctionne, ce qui est
  deployé, ce qui est teste)

  ## En cours
  (ce qui se travaille activement au moment de la derniere mise a jour)

  ## Bloquant / en attente d'une décision utilisateur
  (rien de plus frustrant qu'une session qui ignore un point deja
  identifie comme bloque)

  ## Dernière session
  (2-3 lignes maximum — pas un compte-rendu detaille, l'historique
  detaille existe deja dans `git log` et les rapports de phase produits
  par ailleurs, ne le duplique pas ici)
  ```
- **L'historique détaillé existe déjà ailleurs** : `git log` et les
  rapports d'audit/de phase déjà produits pour ce projet sont la source
  de vérité pour "qu'est-ce qui s'est passé et quand" — `PROJECT_STATUS.md`
  ne duplique jamais ce contenu, il pointe dessus si nécessaire.
- Si un fichier de suivi de projet existe déjà sous un autre nom
  (`MEMORY.md`, `PROJECT_STATE.md`, etc.), consolide son contenu réel dans
  `PROJECT_STATUS.md` selon ce format — ne perds aucune information
  substantielle dans la consolidation, et signale dans le rapport ce qui a
  été fusionné plutôt que de supprimer l'ancien fichier en silence.
