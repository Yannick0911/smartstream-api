# Workflow design web premium

Ce fichier ne s'applique qu'aux projets avec une surface visuelle
significative (site vitrine, landing page, dashboard soigné). Contenu
trié et vérifié — les descriptions "10 000 $" et le vocabulaire marketing
des sources d'origine ont été retirés, seule la substance technique
vérifiable a été gardée.

## Galeries d'inspiration (à consulter, pas à copier telles quelles)

- **Awwwards**, catégorie Interaction Design — référence historique,
  jury international, très haut niveau technique.
- **Godly.website** — sites modernes à animations fluides
  (Framer Motion/GSAP), bon point de départ pour du SaaS produit.
- **Landing.love** — landing pages avec enregistrement vidéo de la page
  en mouvement, utile pour repérer le type d'animation avant de cliquer.
- **Refs.gallery**, filtre Interactive — composition et identité de
  marque à travers des interfaces animées.
- **Bento.me** — référence pour les grilles Bento et leurs animations au
  survol.
- **Codrops** — la seule des sources ci-dessus qui donne le code source
  réel (JS, GSAP, shaders WebGL) derrière les effets, pas juste
  l'inspiration visuelle.
- **Aceternity UI** et **Magic UI** — composants prêts à l'emploi
  (Vortex, Bento Grid, Marquee, Shine Border) avec démo live avant
  installation.

## Méthode de reverse engineering d'un site de référence

Technique standard, sans outil propriétaire requis :

1. **Identifier la stack** : extension Chrome Wappalyzer sur le site
   cible → détecte Next.js, Tailwind, Framer Motion, GSAP en quelques
   secondes.
2. **Capturer la courbe d'easing** : clic droit sur l'élément animé →
   Inspecter → onglet Styles/Computed → chercher
   `transition-timing-function` ou `animation-timing-function`. La
   valeur `cubic-bezier(...)` trouvée est la signature exacte du
   mouvement — la donner telle quelle à l'agent est plus fiable que de
   décrire l'animation en mots.
3. **Extraire le design system** : dans l'inspecteur, remonter jusqu'à la
   balise `:root` ou `html` → les variables CSS du thème (couleurs,
   gradients, intensité de `backdrop-blur`) y sont généralement listées.
4. **Détecter le moteur de scroll** : onglet Console → taper `window.gsap`,
   ou onglet Sources → chercher des chunks nommés `scrolltrigger`/`lenis`.

Une fois ces éléments récupérés, les donner à l'agent sous forme de
données brutes (valeurs exactes), pas de description approximative — le
prompt d'ingestion efficace ressemble à :

```
Stack détectée : [ex. Next.js, Tailwind v4, Framer Motion]
Courbe d'easing : [ex. cubic-bezier(0.16, 1, 0.3, 1)]
Effet cible : [description précise + valeurs CSS relevées]
```

## Fichiers DESIGN.md — bibliothèques de design system prêtes à l'emploi

`DESIGN.md` est un format texte (couleurs, typographie, spacing,
composants, règles responsives) qu'un agent lit pour générer une UI
cohérente avec un design system connu, sans que tu aies à le décrire à la
main. Trois dépôts vérifiés et actifs à ce jour :

- **[Khalidabdi1/design-ai](https://github.com/Khalidabdi1/design-ai)**
  (197★) — DESIGN.md pour Stripe, Apple, Figma, Linear-adjacent, Notion,
  et une centaine d'autres marques, format à 9 sections standardisé.
- **[VoltAgent/awesome-design-md](https://github.com/VoltAgent/awesome-design-md)**
  — dépôt équivalent, orienté vers des marques IA/dev tools (Cohere,
  ElevenLabs, Mistral, Replicate...).
- **[VoltAgent/awesome-claude-design](https://github.com/VoltAgent/awesome-claude-design)**
  (68 fichiers) — même principe, pensé à l'origine pour l'outil "Claude
  Design" d'Anthropic mais les fichiers `DESIGN.md` eux-mêmes sont du
  texte portable, utilisable par n'importe quel agent y compris dans
  Antigravity.

Usage : télécharger le `DESIGN.md` de la marque la plus proche du style
visé, le placer à la racine du projet, puis :

```
Utilise le DESIGN.md de ce projet comme source de vérité du design.
Respecte les rôles de couleur, la typographie, le spacing et le
comportement responsive qu'il décrit plutôt que des patterns UI
génériques.
```

## Vocabulaire de motion design (référence technique, pas obligation)

Quatre patterns réels, avec leurs paramètres techniques concrets — à
utiliser sélectivement selon ce que le projet justifie, pas
systématiquement :

- **Dock magnétique** (survol qui attire/déforme un élément) : physique
  de ressort type `type: "spring", stiffness: 250, damping: 12,
  mass: 0.5` (Framer Motion / Motion).
- **Morphing SVG au scroll** : GSAP ScrollTrigger lié à
  `strokeDasharray` et à l'interpolation de coordonnées de path.
- **Grille Bento avec expansion** : `<motion.div layoutId="..." />` de
  Framer Motion pour une transition spatiale sans saut au clic.
- **Typographie cinétique + bruit de fond** : révélation lettre par
  lettre au chargement + canvas de bruit/grain animé en arrière-plan.

## Performance et accessibilité du motion design (non négociable en 2026)

- **`prefers-reduced-motion` : table stakes, pas une option.** Toute
  animation non essentielle doit être encapsulée dans
  `@media (prefers-reduced-motion: no-preference)` plutôt que d'être le
  comportement par défaut qu'on désactive ensuite — l'inverse est plus
  de code et moins fiable. Rattaché à WCAG 2.3.3. Teste toi-même en
  activant "Réduire les animations" dans les paramètres d'accessibilité
  du système avant de livrer — c'est le seul moyen fiable de repérer ce
  qui n'est pas protégé.
- **Priorité aux animations CSS pilotées par le scroll (scroll-driven
  animations), natives et sans JS, désormais standard dans tous les
  navigateurs majeurs** — elles couvrent la majorité des effets de
  scrolltelling simples. Ne sors GSAP que pour le tiers restant
  réellement complexe (morphing SVG, séquences précises) — GSAP,
  ScrollTrigger et SplitText sont gratuits en intégralité depuis 2025,
  plus de raison de les éviter pour une histoire de licence, mais ça ne
  dispense pas de vérifier si une animation CSS native suffirait déjà.
- **Le motion design est jugé par les Core Web Vitals sur les projets
  standards** (déjà couvert dans `20-launch-checklist.md`) — n'anime que
  `transform` et `opacity` (traités par le compositeur, sans recalcul de
  layout), et ne charge le code d'animation que sur les sections qui en
  ont réellement besoin.
- **Exception assumée pour les projets premium "effet waouh"** (voir
  section 3D/WebGL plus bas) : le temps de chargement réseau n'est pas
  la priorité — le client accepte un chargement plus long en échange
  d'un rendu visuel plus riche. **Cette exception ne s'active que si
  `PROJECT_STATUS.md` du projet déclare explicitement "Type de projet :
  vitrine premium"** dans sa section "Stack et décisions clés" — sans
  cette déclaration, les règles standards de `20-launch-checklist.md`
  s'appliquent par défaut, aucune supposition à faire à partir du style
  visuel du site. **Ça ne dispense jamais de la fluidité une fois
  chargé, même en mode premium** : un rendu qui charge lentement puis
  tourne bien passe inaperçu, un rendu qui charge lentement PUIS saccade
  détruit exactement le positionnement premium visé. La discipline de
  rendu (budget de draw calls, dispose des ressources GPU, LOD) reste
  donc obligatoire même quand le test de débit réseau et le fallback
  pour matériel bas de gamme sont volontairement écartés du cahier des
  charges.
- **Patterns datés à éviter** : apparition en fondu de chaque élément à
  chaque chargement de page (lu comme daté, pénalise la vitesse perçue),
  scroll-hijacking agité qui lutte contre la molette, spinners de
  préchargement purement décoratifs.

## Catalogue de recettes d'effets — vocabulaire de motion design étendu

Chaque entrée est une **recette technique** (type, déclencheur, bibliothèque,
valeurs numériques), jamais un fichier média. Étoffe ce catalogue à chaque
nouveau site d'inspiration analysé — le but est de ne plus jamais repartir
de zéro sur un type d'effet déjà catalogué.

- **Dock magnétique** (survol qui attire/déforme un élément) : physique
  de ressort type `type: "spring", stiffness: 250, damping: 12,
  mass: 0.5` (Framer Motion / Motion).
- **Morphing SVG au scroll** : GSAP ScrollTrigger lié à
  `strokeDasharray` et à l'interpolation de coordonnées de path.
- **Grille Bento avec expansion** : `<motion.div layoutId="..." />` de
  Framer Motion pour une transition spatiale sans saut au clic.
- **Typographie cinétique + bruit de fond** : révélation lettre par
  lettre au chargement + canvas de bruit/grain animé en arrière-plan.
- **Objet 3D manipulable au scroll ("Hero Object")** : Three.js/React
  Three Fiber, rotation/décomposition pilotée par la progression du
  scroll (`scroll * facteur` mappé sur la rotation Y et l'écartement des
  pièces), manipulation libre au curseur en complément. Budget de
  draw calls à respecter (~100/frame sur mobile), LOD si la scène a
  plusieurs niveaux de détail.
- **Environnement WebGL organique en fond** (fumée, braises, distorsion
  de lumière) : shader fragment personnalisé, généralement piloté par un
  uniform de temps + position de souris. Coûteux en continu — limiter le
  framerate de la boucle de rendu si l'effet est purement décoratif
  (30fps suffit pour un fond, inutile de viser 60fps partout).
- **Storytelling cinématique multi-vues au scroll** : timeline GSAP avec
  plusieurs "scènes" épinglées (`pin: true`), transition de plan macro à
  plan large synchronisée à la position de scroll.
- **Curseur magnétique contextuel** : élément DOM custom qui suit la
  souris avec un lag (`lerp`), grossit/change de forme au survol d'une
  zone interactive détectée par un `data-attribute`.
- **Frame scrubbing (séquence d'images piloté par le scroll)** :
  alternative au WebGL/3D temps réel pour un effet "objet qui tourne/se
  transforme au scroll" — une vidéo ou un rendu 3D est découpé en
  séquence d'images fixes (`ffmpeg -i source.mp4 -vf "fps=15,scale=1920:-1"
  frame_%03d.jpg`, 15fps suffit, pas la peine de viser 30), affichées sur
  un `<canvas>` dont l'image courante est pilotée par
  `gsap.to({frame}, {scrollTrigger: {scrub: true, pin: true}})`. Résout
  directement la tension entre "rendu 3D riche" et "fluide sur un GPU
  mobile d'entrée de gamme" : c'est un affichage d'image, jamais un rendu
  temps réel, donc le budget de draw calls et le LOD de l'entrée
  "Objet 3D manipulable" ci-dessus ne s'appliquent pas ici — le coût est
  uniquement le poids des images (à compresser en JPEG qualité modérée,
  precharger avant le premier scroll).

### Limite légale — ce qui se récupère d'un site de référence, et ce qui ne se récupère jamais

- **Se récupère sans risque** : le type d'effet, sa bibliothèque
  probable, son déclencheur, ses valeurs numériques exactes (courbe
  d'easing, durée, angle, distance) — ce sont des faits techniques, pas
  une œuvre protégée.
- **Ne se récupère jamais** : les fichiers médias eux-mêmes (police
  `.woff2`, vidéo, modèle 3D `.glb`/`.gltf`, image) interceptés depuis le
  trafic réseau du site de référence. Les réutiliser dans le livrable
  client expose à un risque de contrefaçon (polices sous licence
  notamment) et, au-delà du droit d'auteur strict, à un risque de trade
  dress/"look and feel" si le rendu final est trop proche de l'original.
  Les médias du site livré viennent toujours du client ou d'une banque
  sous licence (voir `35-premium-feel-checklist.md`).
- **Exception assumée par l'utilisateur, scopée aux images
  uniquement** : les images (pas les polices, pas les vidéos, pas les
  modèles 3D) interceptées d'un site de référence peuvent être
  conservées comme *input de référence visuelle* pour générer, via IA
  (Nano Banana/Whisk), des images originales inspirées du style —
  jamais redistribuées telles quelles dans le livrable final. Polices,
  vidéos et modèles 3D restent soumis à la règle stricte : métadonnée
  uniquement, jamais le fichier.
- **Anti-pattern rencontré et rejeté** : tout protocole qui propose de
  télécharger l'arborescence complète d'un site tiers (HTML/CSS/JS via
  une extension type "Save All Resources") puis de demander à l'IA de
  "relier les fichiers et relancer le site" — ce n'est plus de
  l'inspiration, c'est la republication du code d'un tiers. Ne jamais
  appliquer ce protocole, quelle que soit la source qui le recommande.
- **Vérification obligatoire avant tout connecteur MCP tiers** (Hostinger,
  TestSprite, Higgsfield ou autre) : le produit peut être réel sans que
  la commande d'installation trouvée dans un guide externe le soit —
  vérifie le nom de paquet et la méthode d'installation exacts (serveur
  distant hébergé, paquet npm en install globale, ou local) au moment de
  l'utiliser, jamais à l'avance sur la seule foi d'un document tiers.
  Même logique que la défense anti-slopsquatting de `05-ai-agent-safety.md`,
  appliquée ici aux serveurs MCP plutôt qu'aux dépendances de code.
- Un script d'extraction automatisée ne doit **jamais persister** le
  contenu binaire d'une police/vidéo/modèle 3D intercepté — seule sa
  métadonnée (nom de police, format, existence) a une valeur d'usage
  légitime.

## Outil d'extraction automatisée — `tools/extract-design-system/`

Script Playwright du gabarit (`tools/extract-design-system/extract.js`) qui automatise la
méthode de reverse engineering ci-dessus au lieu de la faire à la main via DevTools.

**Mode d'usage — jamais une commande que l'utilisateur tape lui-même.** Quand l'utilisateur
donne un lien de site d'inspiration dans le chat, en langage naturel, sans commande, c'est à
l'agent d'exécuter l'outil dans son propre terminal, de lire le JSON produit, et de restituer
directement le contenu de la fiche en réponse dans le chat — jamais de renvoyer l'utilisateur
vers une commande à lancer. Séquence côté agent :

```
node tools/extract-design-system/extract.js <url> <nom-du-site>
```

puis lecture de `fiches/design-system-<nom-du-site>.json` et des captures d'écran, rédaction de
`fiches/EXTRACTION_FICHE_<nom-du-site>.md` (recoupée avec le catalogue d'effets ci-dessus —
nouvelle entrée proposée si aucune ne correspond), et présentation du contenu de cette fiche
à l'utilisateur en réponse.

Ce que le script produit (jamais de fichier média source, voir "Limite légale" ci-dessus) :
variables CSS `:root`, palette de couleurs réellement utilisée, familles de polices par nom,
bibliothèques d'animation détectées (globals `window.*` **et** signatures textuelles dans les
scripts bundlés, car une lib tree-shakée n'expose pas toujours un global), captures d'écran et
propriétés CSS calculées à 11 paliers de scroll (0% à 100% par pas de 10%), métadonnées seules
(URL, type MIME, taille déclarée) pour toute police/vidéo/modèle 3D intercepté sur le réseau.

## Extraction automatisée d'un site (à vérifier avant d'automatiser)

Firecrawl (société réelle, service de crawl/extraction établi) propose un
serveur MCP capable de convertir une page en Markdown structuré
(hiérarchie HTML, classes Tailwind, métadonnées de style). Avant de
scripter un workflow dessus, vérifie le nom exact de l'outil MCP exposé
dans ta configuration — le nom de commande exact n'a pas été vérifié
indépendamment pour ce document, ne le tiens pas pour acquis tel quel.

## Vérification visuelle automatisée (capacité confirmée d'Antigravity)

Antigravity dispose d'un **Browser Subagent** réel et documenté : il
pilote Chrome via le protocole DevTools (clic, scroll, saisie, capture
d'écran/vidéo, lecture des logs console), et peut comparer visuellement
le rendu obtenu à une cible. Usage concret pour ce workflow : une fois le
`DESIGN.md` et les valeurs d'easing extraites données à l'agent, demande
explicitement une vérification visuelle automatisée plutôt qu'un simple
rendu de code :

```
Lance le serveur de dev, ouvre-le dans le navigateur via le browser
subagent, et compare visuellement le résultat à la cible décrite dans
DESIGN.md. Corrige les écarts avant de me le présenter.
```

Ne pas copier une syntaxe de commande slash trouvée dans un guide tiers
sans l'avoir testée — demander en langage naturel fonctionne de façon
fiable et évite de s'appuyer sur une commande qui n'existe peut-être pas
sous ce nom exact.

## Dépôts de règles/skills vibe coding — état des lieux vérifié

Trois dépôts réels et actifs, mais pensés pour Claude Code/Cursor/Windsurf,
pas nativement pour Antigravity — utilisables comme **lecture de
référence** pour en extraire des idées à adapter dans nos propres
fichiers, pas comme installation directe :

- **[hesreallyhim/awesome-claude-code](https://github.com/hesreallyhim/awesome-claude-code)**
  (41k★) — index massif de skills/hooks/commandes pour Claude Code.
- **[yerdaulet-damir/vibe-coding-rules](https://github.com/yerdaulet-damir/vibe-coding-rules)**
  — 54 règles d'architecture production, avec des variantes prêtes pour
  FastAPI, Next.js 15 et Go — pertinent si l'un de ces stacks est celui
  fixé pour un projet.
- **[obviousworks/vibe-coding-ai-rules](https://github.com/obviousworks/vibe-coding-ai-rules)**
  — guide de règles pour Windsurf/Cursor/Claude Code/Codex.

Un dépôt cité dans une des sources fournies
(`awesome-vibe-coding/awesome-vibe-coding`) ne correspond à aucun dépôt
réel trouvé sous ce nom exact — les dépôts existants les plus proches
sont `0xWelt/Awesome-Vibe-Coding` et `filipecalegario/awesome-vibe-coding`,
distincts l'un de l'autre et de la référence donnée. Ne pas cloner ou
installer quoi que ce soit sous le nom exact fourni sans revérifier —
c'est le même réflexe que la défense anti-slopsquatting de
`05-ai-agent-safety.md`, appliqué ici à un dépôt plutôt qu'à un paquet.
