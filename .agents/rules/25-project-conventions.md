# Conventions de projet transverses

Règles de convention pure — pas de sécurité, pas de qualité de code, juste
des standards à respecter pour que tous les projets issus de ce starter
kit restent cohérents entre eux.

## Registre de ports partagé

Comme plusieurs projets tournent en local sur la même machine, un registre
central évite les collisions de port entre projets lancés simultanément.

- Fichier : `~/dev/PORTS.md` (à la racine du dossier `dev/`, pas dans un
  projet individuel — il est partagé entre tous les projets).
- Format attendu : une ligne par projet, avec le port utilisé et le
  service concerné (ex. `estheti-k — 3000 (Next.js dev server), 5432
  (Postgres local)`).
- Avant de lancer un nouveau service en local sur un projet, vérifier ce
  fichier et y ajouter le port choisi s'il n'y est pas déjà — évite qu'un
  agent choisisse par défaut un port déjà occupé par un autre projet en
  cours.

## Standard visuel : pas d'emoji Unicode dans l'interface

Aucun émoji Unicode natif (🚀, ✅, 🔥, etc.) dans l'interface utilisateur
d'un site ou produit livré — landing page, dashboard, emails
transactionnels, notifications. Si un pictogramme est nécessaire, utiliser
une icône vectorielle originale (SVG, bibliothèque d'icônes cohérente avec
le design system du projet) plutôt qu'un émoticône.

Cette règle s'applique au **produit livré**, pas aux commentaires de code
ou aux messages d'échange avec l'agent — ne pas la confondre avec un
standard de communication interne.

Point de vigilance direct : une bonne partie du contenu de référence
externe (guides, manifestes, exemples trouvés en ligne) utilise des
émojis à outrance dans ses propres titres et structures. Ce n'est pas un
standard à copier dans l'UI d'un projet — uniquement le contenu technique
de ces sources est à retenir, pas leur mise en forme.

## Couverture du .gitignore contre les caches d'outils de build

À vérifier explicitement à la mise en place de chaque projet, pas
seulement quand un problème apparaît : les outils de build laissent des
caches locaux qui ne doivent jamais être suivis par Git, même quand
`node_modules/` l'est déjà — certains vivent hors de ce dossier ou sont
générés indépendamment.

- [ ] `node_modules/` (toujours, quel que soit le gestionnaire de
      paquets).
- [ ] `.vite/` et `node_modules/.vite/` — cache de pré-bundling de Vite,
      régénéré à chaque démarrage, reconnaissable à des fichiers du type
      `nom-du-paquet.js` + `.js.map` accompagnés d'un `_metadata.json`.
- [ ] `.next/` (Next.js), `.turbo/` (Turborepo), `.parcel-cache/`
      (Parcel), `dist/`/`build/` (bundlers génériques).
- [ ] Test de vérification rapide après un premier build/dev local :
      `git status` ne doit plus rien montrer venant d'un de ces dossiers
      une fois le `.gitignore` correctement renseigné — un dossier de
      cache qui réapparaît dans les changements après un `git rm -r
      --cached` suivi d'un commit signale un `.gitignore` mal placé
      (mauvais chemin relatif) plutôt qu'un cache légitime.
- [ ] **Piège fréquent, découvert en pratique** : un `.gitignore` correct
      n'agit que sur les fichiers pas encore suivis — il ne "détrack"
      jamais rétroactivement un fichier déjà indexé avant son ajout.
      Un projet peut donc avoir `node_modules/`/`.next/`/`venv/`
      massivement suivis malgré un `.gitignore` qui semble irréprochable.
      Vérification qui détecte ce cas, à faire une fois par projet et
      pas seulement en cas de doute : `git ls-files | grep -E
      "node_modules|\.next|venv|dist|build"` — toute sortie non vide
      signale un dossier à untracker avec `git rm -r --cached`, même si
      le `.gitignore` le couvre déjà.

## Organisation du dépôt — racine propre, documentation rangée

La racine d'un dépôt donne la première impression du sérieux du projet
(collaborateur, client, futur toi sur une autre machine) — elle reste
minimale, pas encombrée de fichiers de suivi interne.

- [ ] **Reste à la racine, nécessaire au fonctionnement** : `.agents/rules/`,
      `PROJECT_STATUS.md`, `.gitignore`, `.env.example`,
      `.pre-commit-config.yaml`, `README.md`.
- [ ] **Va dans un dossier `docs/`, versionné mais rangé** : toute
      documentation technique ou de suivi (architecture, décisions,
      audits, dette technique, scorecards). Rien de tout ça n'est à
      exclure du dépôt — c'est de la vraie documentation utile dans le
      temps — mais ça n'a pas vocation à être visible en premier en
      ouvrant le repo.
- [ ] **À vérifier avant de committer** : les dossiers générés par des
      outils tiers (`.claude/`, `.impeccable/`, etc.) — certains
      contiennent de la configuration partagée légitimement utile à
      committer (skills, règles), d'autres du cache/log de session sans
      valeur versionnée. Ne pas committer par défaut sans avoir vérifié
      la nature réelle du contenu.

## README clair — exigence, pas suggestion vague

Chaque dépôt a un `README.md` qui répond, dans cet ordre, sans exiger
de lire le code pour comprendre le projet :

- [ ] Nom du projet et une phrase claire de ce qu'il fait.
- [ ] Stack technique utilisée.
- [ ] Instructions d'installation/lancement en local, testées et
      exactes (pas des commandes copiées d'un autre projet sans
      vérifier qu'elles marchent ici).
- [ ] Lien vers le déploiement en ligne si le projet est déployé.
- [ ] Capture d'écran ou GIF si le projet a une interface visuelle.

Un `README.md` vide, générique, ou laissé au contenu par défaut d'un
outil de scaffolding n'est jamais acceptable comme état final d'un
projet, même en phase de prototypage.

## Fichier .claude/settings.json — utile en complément, jamais comme seule protection

Un fichier `.claude/settings.json` à la racine peut restreindre les
outils de Claude Code sur des patterns de fichiers — **mais le mécanisme
`permissions.deny` est documenté comme buggé dans plusieurs cas réels**,
notamment dans l'extension VS Code (dont Antigravity est un fork) où les
règles ne sont parfois pas lues du tout. Ne jamais présenter ce fichier
comme une garantie de sécurité — la vraie protection contre une fuite de
secret reste `.gitignore` + gitleaks + push protection GitHub, déjà en
place.

Si utilisé quand même (défense en profondeur, sans illusion sur sa
fiabilité), la syntaxe correcte exige toujours un nom d'outil en
préfixe — jamais un glob nu :

```json
{
  "permissions": {
    "deny": [
      "Read(**/node_modules/**)",
      "Read(**/.venv/**)",
      "Read(**/.next/**)",
      "Read(**/dist/**)",
      "Read(**/*.mp4)",
      "Read(**/*.png)",
      "Read(**/*.jpg)",
      "Read(**/coverage/**)",
      "Read(**/*.log)",
      "Read(.env)",
      "Read(.env.*)",
      "Read(**/*.pem)",
      "Read(**/*.key)"
    ]
  }
}
```

Pour un blocage réellement fiable des fichiers sensibles (pas juste une
tentative), la voie recommandée par la communauté Claude Code est un
hook PreToolUse (script qui intercepte l'appel d'outil avant exécution)
— plus d'ingénierie qu'un fichier de config, mais réellement appliqué.
Hors périmètre de cette version du kit ; à construire séparément si le
besoin devient réel.
