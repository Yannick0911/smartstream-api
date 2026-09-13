# Checklist Ressenti Premium — au-delà du SEO pur

Ce fichier ne remplace pas `20-launch-checklist.md` (SEO/performance/
accessibilité, mesurable) ni `30-web-design-workflow.md` (technique de
reverse engineering et motion design) — il couvre ce qui reste, la
différence entre "techniquement irréprochable" et "se vend cher". Une
partie de cette checklist se juge à l'œil, pas par un outil automatique
— reste honnête avec toi-même en la relisant plutôt que de cocher par
réflexe.

## Système de composants / design system

- [ ] Un design system ou une bibliothèque de composants choisie avant
      de coder (Aceternity UI, Magic UI, shadcn/ui, ou équivalent) —
      pas du CSS ad hoc page par page.
- [ ] Tokens de design (couleurs, spacing, typographie, rayons de
      bordure) définis une seule fois dans un fichier central (config
      Tailwind, variables CSS, `DESIGN.md` du projet) — jamais
      redéfinis à la main composant par composant.
- [ ] Échelle d'espacement cohérente sur tout le site — pas de valeurs
      "magiques" ponctuelles qui ne suivent aucune grille.

## Copywriting et contenu

- [ ] Promesse claire du produit/service lisible dans les 3 premières
      secondes, avant tout scroll.
- [ ] Hiérarchie des titres qui raconte une histoire à elle seule — si
      on ne lit que les titres de section de haut en bas, ça doit avoir
      du sens sans le reste du texte.
- [ ] Ton cohérent sur tout le site (pas un mélange de registre formel
      et familier selon les pages).
- [ ] Micro-copie soignée : libellés de formulaire, messages d'erreur,
      états vides — pas seulement la page d'accueil.
- [ ] Aucun texte de remplissage (`lorem ipsum`, placeholder oublié)
      restant en production.

## Collecte d'assets client (particulièrement pertinent pour un
commerce physique — restaurant, salon, boutique)

- [ ] Vraies photos professionnelles du lieu/des produits — jamais de
      photo de stock générique sur un élément central de la page.
- [ ] Logo fourni en vectoriel (SVG), pas une capture d'écran ou un PNG
      basse résolution récupéré à la volée.
- [ ] Palette de marque validée avec le client **avant** de coder — pas
      choisie par défaut puis à refaire une fois le client mécontent.
- [ ] Contenu réel (menu, prix, horaires, adresse) collecté avant le
      développement — pas des espaces réservés qui traînent jusqu'au
      lancement.

## Ressenti "premium" — jugé à l'œil, pas par un outil

- [ ] Espacement (whitespace) généreux et cohérent — le contenu n'est
      jamais tassé pour "tout faire rentrer" dans un écran.
- [ ] Traitement photo uniforme : même ratio, même style de recadrage,
      même traitement colorimétrique d'une image à l'autre.
- [ ] États de chargement soignés (skeleton screens ou transition
      douce) plutôt qu'un flash de contenu non stylé (FOUC).
- [ ] Transitions entre pages fluides et cohérentes — pas de saut
      brutal d'une page à l'autre.
- [ ] Favicon et image de partage social soignés (déjà couvert dans
      `20-launch-checklist.md` — rappelé ici car ça fait partie du même
      ressenti d'ensemble, pas un point technique isolé).

## Cinq choix délibérés qui distinguent un rendu haut de gamme

Pas des règles absolues — des choix à trancher consciemment plutôt que
laisser l'agent décider par défaut :

- [ ] **Mode sombre envisagé intentionnellement**, pas par défaut ni par
      opposition — beaucoup de marques premium (Linear, Vercel, Apple sur
      certaines pages) utilisent un fond sombre pour isoler le contenu et
      intensifier une couleur d'accent unique.
- [ ] **Paire typographique choisie, jamais la police système par
      défaut** (Inter/Roboto/Open Sans en titre) — une police de titre
      distinctive change immédiatement la perception, même avec un
      corps de texte classique en dessous.
- [ ] **Espace blanc traité comme une directive de design à part
      entière**, pas comme de l'espace inutilisé à combler.
- [ ] **Hero avec les 5 éléments distincts** : promesse de valeur claire
      (titre court, orienté résultat), sous-titre qui apporte une
      précision concrète, un seul CTA principal net, un visuel produit
      qui donne envie de scroller, un signal de confiance immédiat (logo
      client, chiffre concret, avis réel).
- [ ] **Palette construite sur une répartition 60/30/10** (dominante /
      secondaire / accent) plutôt qu'une accumulation de couleurs à
      poids égal — l'accent (10%) réservé aux CTA et éléments actifs
      uniquement, jamais dilué ailleurs sur la page.

## Ce que cette checklist ne peut pas remplacer

Aucune règle ne rend un site "premium" à ta place — l'œil et la qualité
du contenu fourni par le client comptent au moins autant que l'outillage.
Utilise cette liste pour repérer ce qui manque, pas comme une garantie
de résultat une fois toutes les cases cochées.
