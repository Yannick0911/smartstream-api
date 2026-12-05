# Checklist Confidentialité & Conformité légale

## Côte d'Ivoire - Loi n°2013-450 du 19 juin 2013

Si le projet traite des données à caractère personnel de résidents ivoiriens
(ce qui est le cas dès qu'il y a inscription/compte utilisateur), cette loi
s'applique, régulée par l'ARTCI (Autorité de Régulation des
Télécommunications/TIC de Côte d'Ivoire), qui agit comme Autorité de
Protection des données personnelles.

- [ ] Identifier si le traitement nécessite une déclaration ou une
      autorisation préalable auprès de l'ARTCI selon la nature des données
      (données sensibles, biométriques, judiciaires = régime plus strict).
- [ ] Évaluer si le volume/la nature du traitement impose de désigner un
      Correspondant à la protection des données (CPD) - obligation encadrée
      par l'Arrêté n°0099/MTND/CAB du 16 août 2024, avec enregistrement
      possible via la plateforme CERTINUM de l'ARTCI.
- [ ] Recueillir le consentement préalable et exprès de la personne
      concernée avant tout traitement, sauf exception légale.
- [ ] Documenter : finalité de la collecte, durée de conservation, mesures
      de sécurité, et les droits d'accès/rectification offerts à
      l'utilisateur.
- [ ] **Si développement pour un client tiers (freelance/agence)** :
      préciser explicitement dans le contrat que le développeur agit en
      tant que *maître d'œuvre / sous-traitant technique*, et que la
      qualité de *responsable de traitement* devant l'ARTCI incombe au
      client donneur d'ordre - cette clause protège le développeur d'une
      responsabilité légale qui n'est pas la sienne.

## RGPD - si audience ou utilisateurs dans l'UE

Le RGPD s'applique de façon extraterritoriale dès qu'un résident de l'UE
utilise le service, indépendamment de la localisation de l'entreprise.
Amendes possibles jusqu'à 20M€ ou 4% du chiffre d'affaires mondial.

- [ ] Politique de confidentialité claire et accessible : quelles données,
      pourquoi, combien de temps, quels droits.
- [ ] Bannière de consentement cookies qui **bloque réellement** les
      cookies non essentiels (analytics, marketing) tant que le
      consentement n'est pas donné - un bandeau décoratif qui n'empêche
      rien ne suffit pas et est le principal point de non-conformité
      observé.
- [ ] Symétrie de choix : "Tout accepter" et "Tout refuser" doivent être
      aussi visibles et faciles l'un que l'autre.
- [ ] Consentement granulaire : analytics et marketing sont deux cases
      séparées, pas une seule case "cookies".
- [ ] Accord de sous-traitance (DPA) avec chaque sous-traitant qui touche
      des données personnelles (hébergeur, service d'analytics, prestataire
      d'e-mailing, passerelle de paiement).
- [ ] Mécanisme technique réel pour honorer le droit à l'effacement
      (Art. 17) et le droit d'accès - pas seulement une promesse dans le
      texte légal.
- [ ] Procédure de notification de violation de données sous 72h à
      l'autorité compétente en cas de fuite avérée.

## Principes transverses (les deux régimes les partagent)

- [ ] Minimisation : ne collecter que les données strictement nécessaires
      à la fonctionnalité.
- [ ] Durée de rétention définie et purge automatique au-delà.
- [ ] Pages légales accessibles depuis le pied de page : mentions légales,
      CGU/CGV, politique de confidentialité, politique de cookies.
