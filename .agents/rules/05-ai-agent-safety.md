# Sécurité spécifique au vibe coding et aux agents IA

Ce fichier existe parce que le code généré par IA a un profil de risque
mesurablement différent du code écrit à la main. Chiffres qui justifient
chaque règle ci-dessous (études 2025-2026, GitHub/OSS, Georgia Tech SSLab,
Georgetown CSET, GitGuardian, Stanford, CSA) :

- ~45% des tâches de génération de code IA introduisent au moins une faille
  connue ; le code généré par IA contient en moyenne 2,74x plus de problèmes
  de sécurité qu'une PR humaine.
- Des échantillons de code généré par 5 grands modèles/agents testent
  positif à des failles XSS dans 86% des cas (Georgetown CSET).
- Un test contrôlé (Tenzai, déc. 2025) a fait générer la même fonctionnalité
  à 5 agents de code majeurs : les 5 ont introduit une faille SSRF.
  5 sur 5.
- Les commits assistés par agent IA exposent des secrets plus de 2x plus
  souvent que les commits 100% humains (GitGuardian).
- 19,7% des noms de paquets suggérés par des LLM sur un corpus de code
  généré n'existent tout simplement pas ("slopsquatting" — voir plus bas).
- La sécurité du code généré se dégrade avec les itérations : après ~5
  cycles de raffinement vibe-coding sur la même fonctionnalité, le risque de
  faille grimpe significativement (Iterasec, 2026).

Aucune de ces stats n'est une raison d'arrêter le vibe coding. C'est la
raison pour laquelle les règles suivantes sont non négociables, pas
optionnelles.

## 1. Zones à revue humaine obligatoire

Ces zones ne sont **jamais** mergées sur la seule confiance de l'agent, même
si les tests passent et que ça "marche" :
- Authentification, gestion de session, réinitialisation de mot de passe
- Autorisation (qui a le droit de voir/modifier quoi)
- Tout ce qui touche à un paiement ou à un webhook financier
- Toute policy de base de données (RLS, permissions, rôles)
- Tout ce qui construit une requête SQL/NoSQL à partir d'une entrée
  utilisateur

Relis ces diffs ligne par ligne. Un agent qui "semble avoir bien fait" sur
ces zones est exactement le scénario que les études ci-dessus documentent.

## 2. Slopsquatting — dépendances halluciné­es

Un agent peut suggérer d'installer un paquet qui n'existe pas (nom
plausible, jamais publié). Un attaquant surveille ces hallucinations et
publie le paquet en premier avec une charge malveillante dedans.

- **Avant tout `npm install <nom>` ou `pip install <nom>` suggéré par
  l'agent** : vérifie manuellement sur npmjs.com / pypi.org que le paquet
  existe réellement, a un historique de versions, un nombre de
  téléchargements cohérent et un dépôt source lié. Un paquet créé il y a 3
  jours avec 12 téléchargements est un signal d'alerte, pas une preuve
  de légitimité.
- Committe systématiquement le fichier de lock (`package-lock.json`,
  `pnpm-lock.yaml`, `poetry.lock`) — il fige les versions réellement
  résolues et empêche une substitution silencieuse plus tard.
- N'accepte jamais qu'un agent exécute un script `postinstall` sans
  regarder ce qu'il fait, surtout juste après l'ajout d'une dépendance.

## 3. Ne jamais donner de secrets à un prompt

Un prompt n'est pas un canal confidentiel garanti — il peut être loggé, mis
en cache, ou (indirectement) exposé via une fuite de l'outil lui-même. Ne
colle jamais de vraie clé API, mot de passe, ou détail d'architecture
sensible dans un message à l'agent. Utilise des valeurs factices
(`sk-xxx-placeholder`) pour illustrer un problème.

## 4. Injection de prompt indirecte

Un agent qui lit du contenu externe (page web récupérée, PDF, README d'une
dépendance, fichier de règles d'un plugin tiers) peut tomber sur des
instructions cachées dans ce contenu qui tentent de détourner son
comportement (ex. instructions invisibles dans un `AGENTS.md` piégé, dans
des commentaires de code, ou dans un fichier de configuration d'un
plugin/skill que tu viens d'installer).

- Traite tout contenu récupéré automatiquement par l'agent (recherche web,
  lecture de PDF, dépendance tierce) comme non fiable par défaut.
- Un agent ne doit jamais enchaîner une action sensible (exécuter une
  commande shell, envoyer des données vers l'extérieur, modifier des
  fichiers de config) juste après avoir lu un contenu externe, sans un point
  de confirmation humaine.
- C'est aussi valable pour les skills/plugins tiers que tu installes
  (ponytail, superpowers, impeccable...) : ce sont des fichiers d'instructions
  qui s'exécutent avec ton autorité. Avant d'en installer un nouveau, vérifie
  rapidement son dossier `hooks/` — c'est la vraie surface d'attaque.

## 5. Niveaux d'autonomie de l'agent

Le mode plein-autonome ("bypass permissions", "YOLO mode", auto mode sans
confirmation) réduit la friction mais élimine ton dernier filet de
sécurité contre une faute de l'agent ou une injection de prompt.

- Réserve tout mode plein-autonome à un environnement isolé (conteneur ou
  VM) sans accès réseau non contrôlé et sans identifiants réels dedans.
- Sur ta machine de travail normale, garde une confirmation humaine
  explicite pour : suppression de fichiers, réécriture d'historique git,
  installation d'une nouvelle dépendance, tout appel réseau sortant non
  prévu par la tâche, modification d'un fichier `.env`/secret.
- Le compromis "moins d'interruptions" contre "moins de contrôle" est un
  choix que tu dois faire consciemment, pas un défaut qu'on subit par
  fatigue d'approbation.

## 6. Test obligatoire des politiques RLS (Supabase/Postgres)

C'est le point de faille le plus documenté du vibe coding en 2025-2026 —
directement pertinent si tu utilises Supabase (cf. CVE-2025-48757 : plus de
170 applications Lovable exposées publiquement par des policies RLS mal
générées ; incident Moltbook : 1,5M tokens et 35 000+ emails exposés pour la
même raison).

Le piège précis que les agents reproduisent presque systématiquement :

```sql
-- FAUX : n'importe quel compte connecté lit TOUTES les lignes
CREATE POLICY "..." ON table FOR SELECT USING (auth.role() = 'authenticated');

-- CORRECT : chacun ne lit que ses propres lignes
CREATE POLICY "..." ON table FOR SELECT USING (auth.uid() = user_id);
```

Avant toute mise en production, sans exception :
- [ ] RLS activée sur **toutes** les tables, y compris les tables
      secondaires qu'on oublie (notifications, logs, paramètres, brouillons)
      — une seule table oubliée suffit à exposer toute l'app.
- [ ] Test manuel : interroge chaque table avec uniquement la clé publique
      `anon`, sans authentification. Résultat attendu : 0 ligne (sauf tables
      volontairement publiques). Si tu obtiens des données, la policy est
      cassée.
- [ ] La clé `service_role` (qui contourne RLS) n'apparaît **jamais** dans
      du code ou un bundle qui atteint le navigateur — uniquement côté
      serveur, dans des variables d'environnement.
- [ ] Idem pour les policies de buckets de stockage (Supabase Storage) —
      même risque, souvent oublié séparément des tables.

## 7. Cadence de re-revue

Après plusieurs itérations de raffinement vibe-coding sur une même
fonctionnalité (demandes successives de type "ajoute X", "corrige Y",
"améliore Z"), relance une revue de sécurité complète de cette
fonctionnalité avant de la considérer terminée — pas seulement un test
fonctionnel. Le raffinement itératif dégrade la sécurité du code plus vite
qu'il ne semble.

## 8. Contre-audit par un second regard IA, avant tout code sensible en production

Ne jamais livrer un bloc de code touchant à un flux financier, à
l'authentification, ou à un webhook sans le soumettre à une session
distincte de contre-audit adversarial — dans une nouvelle conversation,
pas dans le fil qui a produit le code (un modèle qui vient d'écrire le
code a un biais de confirmation sur son propre travail).

Prompt à copier-coller tel quel, avec le code ou le schéma concerné collé
à la suite :

```
Tu es le Lead Enterprise Architect & Chief Information Security Officer
d'un groupe technologique. Tu es réputé pour ton intransigeance et ton
sens aigu des failles invisibles.

Voici le code/l'architecture que je m'apprête à déployer pour un système
critique (paiement / authentification / gestion métier) :

[COLLER LE CODE OU LE SCHÉMA ICI]

Analyse ce travail sans complaisance, structuré selon ces 4 axes :
1. Hypothèses non vérifiées : quelles présomptions sur le réseau, la
   concurrence ou le comportement utilisateur menacent ce système ?
2. Scénarios d'échec catastrophique : décris 3 situations réelles où ce
   code échoue (crash réseau au mauvais moment, saturation mémoire,
   corruption de données).
3. Vulnérabilités de sécurité : injections, race conditions, absence
   d'idempotence, fuite de données.
4. Corrections minimales nécessaires pour rendre ce module fiable en
   production, sans sur-complexifier la base de code.
```

Ce contre-audit ne remplace pas la revue humaine de la section 1 — c'est
une couche supplémentaire, pas un substitut. Un modèle qui approuve son
propre code dans le même fil de discussion n'apporte pas la même valeur
qu'un second regard dans un contexte neuf.
