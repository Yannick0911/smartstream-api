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
