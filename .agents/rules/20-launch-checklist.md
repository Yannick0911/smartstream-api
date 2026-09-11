# Checklist Lancement / SEO / Performance / Accessibilité

## Performance — Core Web Vitals (seuils Google 2026)

Mesurés au 75e percentile des visites réelles (Chrome UX Report), sur une
fenêtre glissante de 28 jours — un score parfait en local ne garantit rien
si 25%+ des visiteurs réels sont sur un appareil/réseau plus lent.

- [ ] **LCP** (Largest Contentful Paint — temps d'affichage du plus grand
      élément visible) < 2,5s.
- [ ] **INP** (Interaction to Next Paint — réactivité aux interactions,
      remplace FID depuis 2024) < 200ms.
- [ ] **CLS** (Cumulative Layout Shift — stabilité visuelle) < 0,1.
- [ ] Vérifié sur PageSpeed Insights / Google Search Console, pas
      uniquement sur un Lighthouse local.

## Accessibilité — WCAG 2.2 niveau AA (standard légal de référence 2026)

- [ ] Texte alternatif (`alt`) descriptif sur toutes les images
      informatives.
- [ ] Contraste texte/fond ≥ 4,5:1 (texte normal) ou ≥ 3:1 (texte large).
- [ ] Navigation complète au clavier (Tab/Shift+Tab/Entrée) avec état de
      focus visible sur chaque élément interactif.
- [ ] Hiérarchie de titres HTML sémantique et logique (pas de niveau
      sauté).
- [ ] Champs de formulaire correctement labellisés, messages d'erreur
      accessibles (pas seulement une couleur rouge).
- [ ] Sous-titres/transcriptions pour tout contenu vidéo/audio.
- [ ] Testé avec un outil automatique (axe, WAVE, Lighthouse — ils ne
      couvrent qu'environ 57% des problèmes) ET manuellement au clavier et
      avec un lecteur d'écran (NVDA sur Windows, VoiceOver sur Mac/iOS) pour
      le reste.

## SEO on-page

- [ ] Titre de page (`<title>`) unique pour chaque page.
- [ ] Meta description unique et pertinente pour chaque page.
- [ ] Fil d'Ariane (breadcrumb) sur les pages profondes.
- [ ] `robots.txt` présent et cohérent avec ce que tu veux/ne veux pas
      indexer.
- [ ] Liens internes entre pages pertinentes (pas de pages orphelines).
- [ ] Google Analytics (ou équivalent) installé et vérifié fonctionnel —
      en respectant le consentement cookie (voir
      `15-privacy-legal-checklist.md`).
- [ ] Schema.org / balisage Google My Business si l'activité a une existence
      locale.
- [ ] Image de partage réseaux sociaux (`og:image`) définie pour chaque page
      principale.

## Conversion & UX

- [ ] Call-to-action principal visible sans scroller sur la page d'accueil.
- [ ] CTA sticky sur mobile (reste visible pendant le scroll).
- [ ] Page de remerciement dédiée après soumission d'un formulaire (pas juste
      un message inline).
- [ ] FAQ présente pour lever les objections courantes.
- [ ] Page 404 personnalisée (pas la page par défaut du framework/hébergeur).

## Confiance & crédibilité

- [ ] Vrais avis clients affichés (pas de faux témoignages).
- [ ] Section étude de cas / preuve sociale.
- [ ] Vraie photo de l'équipe (pas de stock photo générique).
- [ ] Promesse claire de délai de réponse ou de livraison.

## Pages légales & localisation

- [ ] Page politique de confidentialité présente et à jour (voir
      `15-privacy-legal-checklist.md` pour le contenu requis).
- [ ] Google Maps avec itinéraire si l'activité a un point physique.
