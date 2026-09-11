# Conventions de projet transverses

Règles de convention pure — pas de sécurité, pas de qualité de code, juste
des standards à respecter pour que tous les projets issus de ce starter
kit restent cohérents entre eux.

## Registre de ports partagé

Cette machine héberge plusieurs projets en parallèle (conteneurs Docker et
services natifs). Un port choisi au hasard ou par habitude (5432, 8000, 8080…)
a de bonnes chances d'entrer en collision avec un projet déjà présent — vécu
concrètement sur SoutraFood, deux fois dans la même mission (port Postgres,
puis ports API/frontend).

- Fichier : `~/dev/PORTS.md` (à la racine du dossier `dev/`, pas dans un
  projet individuel — il est partagé entre tous les projets confondus, tous
  types confondus, un tableau simple : port, projet, service, type).
- Il n'est **pas** une source de vérité garantie à jour — un projet peut
  libérer ou réoccuper un port entre deux sessions — mais c'est le point de
  départ obligatoire avant toute vérification.

### Procédure avant de fixer un port

Avant d'écrire un port dans un `docker-compose.yml`, un fichier de config
d'app, ou une commande de lancement :

1. **Consulter `~/dev/PORTS.md`** pour voir ce qui est déjà attribué et
   éviter les candidats évidents.
2. **Vérifier l'exactitude avec deux commandes, jamais une seule** :
   - `ss -tuln` (ou `sudo ss -tulpn` pour identifier le processus) — montre
     tous les ports réellement occupés, Docker ou non.
   - `docker ps -a` — identifie *qui* occupe un port Docker.
   Un service natif (ex. PostgreSQL installé via `apt`, tournant comme
   service systemd) peut occuper un port sans jamais apparaître dans
   `docker ps` — seul `ss -tuln` le révèle. Ne jamais se fier à `docker ps -a`
   seul pour conclure qu'un port est libre.
3. **Choisir un port confirmé libre par `ss -tuln`.**
4. **Enregistrer immédiatement le choix dans `~/dev/PORTS.md`** (port,
   projet, service, type), avant de passer à l'étape suivante.

### Ce que cette règle ne fait pas

Pas d'automatisation, pas de script d'audit, pas de vérification en CI. Le
registre est un fichier markdown tenu à jour manuellement au fil des
projets — la discipline de le consulter et de le mettre à jour tient lieu de
garde-fou, pas un outil.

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
