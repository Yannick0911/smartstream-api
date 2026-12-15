# Protocole de Crash-Test QA - Contenu Live-Action

> Grille méthodologique de validation métier des moteurs SmartStream sur contenu réel (films et séries en prises de vues réelles).
> Ce document définit **ce qu'il faut mesurer**, **comment le mesurer** et **quel seuil constitue un échec**. Il ne définit pas de résultat attendu : toute valeur consignée est une observation, jamais une confirmation.

---


> **Mise à jour 2026-12-15.** Le moteur a été remplacé (voir `README.md`). Les mesures propres à l'ancien moteur (`fpcalc`, Smith-Waterman, régimes A/B, fenêtre de 180 s) ne s'appliquent plus. La vérité terrain (section 4), les seuils et la règle GO / NO-GO (section 7) restent la référence ; la campagne est automatisée par `scripts/run_qa_campaign.py`.

## 1. Objet et périmètre

Le Régime B du modèle d'ensemble visuel (défilement sombre soutenu) n'a jamais été confronté à du contenu réel. Ses seuils sont physiquement motivés mais calibrés sur flux synthétiques uniquement (cf. `MEMORY.md`, dette n°1). Ce protocole a pour unique but de produire les mesures permettant de statuer, sur preuve, sur son aptitude au segment live-action.

**Dans le périmètre** : `detect_outro_and_post_credits`, `find_exact_cut` (Régimes A et B), `resolve_outro_window`, `detect_post_credits_bimodal`, `detect_intro` et `smith_waterman`.

**Hors périmètre** : latence HTTP de l'API, comportement du back-office, facturation réelle.

---

## 2. Verrouillage de l'environnement (à consigner avant toute mesure)

Aucune mesure n'est recevable si ce bloc n'est pas rempli. Un changement d'une seule de ces valeurs invalide le corpus de mesures et impose une reprise complète.

| Invariant | Commande de relevé | Valeur consignée |
| :--- | :--- | :--- |
| Commit de référence | `git rev-parse HEAD` | |
| Arbre de travail propre | `git status --porcelain` (doit être vide) | |
| Version FFmpeg / FFprobe | `ffmpeg -version \| head -1` | |
| Version fpcalc | `~/.local/bin/fpcalc -version` | |
| Version OpenCV / NumPy | `python -c "import cv2, numpy; print(cv2.__version__, numpy.__version__)"` | |
| CPU logique / RAM | `nproc` et `free -g` | |
| Charge machine au repos | `uptime` (load average < 0.5 exigé avant chaque run) | |

**Règle d'isolement** : une seule analyse à la fois sur la machine. Toute mesure de temps CPU relevée pendant qu'un second job tourne est nulle et non avenue.

---

## 3. Constitution du corpus

Le corpus doit être **adverse**, pas confortable. Un corpus qui ne contient que des cas favorables ne mesure rien.

| Réf. | Format | Durée cible | Propriété structurelle recherchée |
| :--- | :--- | :--- | :--- |
| LA-01 | Série live-action, épisode N | 40-55 min | Générique de fin défilant sur fond noir (cas nominal Régime B) |
| LA-02 | Série live-action, épisode N+1 | 40-55 min | Même série que LA-01, générique d'intro identique (requis pour le Scénario 2) |
| LA-03 | Long-métrage | 90-140 min | Générique de fin **long** (> 180 s), pour éprouver la borne de fenêtre |
| LA-04 | Série ou film | indifférent | Contient une **scène nocturne longue et statique** avant le générique (piège Régime B) |
| LA-05 | Série ou film | indifférent | Contient une **scène post-générique** avérée |
| LA-06 | Série live-action | 20-40 min | Format moyen, pour éprouver le palier `OUTRO_WINDOW_MEDIUM` |

**Contrainte technique** : chaque média doit être un fichier local ou une URL http(s) atteignable. `_fetch_video_source` ne gère aujourd'hui que les manifestes HLS ; une URL MP4 progressive distante lève `ValueError` (dette n°4). Pour ce protocole, privilégier les fichiers locaux afin de ne pas mélanger un échec d'ingestion avec un échec de détection.

---

## 4. Établissement de la vérité terrain

La vérité terrain est relevée **avant** toute exécution du moteur, par un opérateur qui n'a pas vu la sortie du moteur. Toute mesure relevée après avoir consulté la sortie du moteur est considérée comme contaminée et rejetée.

| Repère | Définition opératoire (sans ambiguïté) |
| :--- | :--- |
| `GT_intro_start` | Première trame du logo ou de la carte-titre de série. |
| `GT_intro_end` | Première trame du plan narratif qui suit le générique. |
| `GT_outro_start` | Première trame où le premier bloc de texte de générique devient lisible, **ou** première trame du fondu qui l'introduit immédiatement (retenir la plus précoce des deux, et noter laquelle). |
| `GT_credits_duration` | `durée_totale - GT_outro_start`. |
| `GT_post_credits_start` | Première trame du plan narratif situé après le générique. `null` si absent. |

**Précision de relevé** : à la trame près via un lecteur permettant le pas-à-pas. Incertitude opérateur déclarée : **± 0,5 s**. Aucune tolérance de test inférieure à 0,5 s n'a de sens.

---

## 5. Scénario 1 - Épisode isolé (Cold Start absolu)

### 5.1 Mise en oeuvre

Soumission d'un seul média, **sans** `previous_video_url`.

```bash
python - <<'PY'
import time
from src.services.vision_engine import detect_outro_and_post_credits, get_video_duration, resolve_outro_window
path = "<CHEMIN_MEDIA>"
duration = get_video_duration(path)
print("duration", duration, "window", resolve_outro_window(duration))
t0 = time.perf_counter()
print(detect_outro_and_post_credits(path))
print("cpu_seconds", round(time.perf_counter() - t0, 3))
PY
```

### 5.2 Rappel structurel

En Cold Start, `detect_intro` retourne `{"start": 0.0, "end": 0.0, "confidence_score": 0.0}` sans exécuter le moindre calcul : l'absence de `previous_episode_path` est un retour anticipé. **Le Scénario 1 ne mesure donc rien de l'audio.** Toute conclusion sur l'intro tirée de ce scénario serait invalide.

### 5.3 Grille de métriques

| # | Métrique | Mode de relevé | Seuil de conformité |
| :--- | :--- | :--- | :--- |
| S1-01 | `duration_probed` | `get_video_duration` | Écart < 1 s avec la durée conteneur réelle. Un retour `0.0` est un échec bloquant (sortie neutre silencieuse). |
| S1-02 | `window_start` / `window_span` | `resolve_outro_window(duration)` | Consigner le palier appliqué (60 / 120 / 180 s). |
| S1-03 | **Couverture de fenêtre** | `GT_outro_start >= window_start` ? | **Critique.** Si faux, le générique commence avant la fenêtre scannée : le moteur ne peut structurellement pas le voir. Consigner le déficit `window_start - GT_outro_start`. |
| S1-04 | `outro_start` retourné | Sortie moteur | - |
| S1-05 | **Erreur absolue outro** | `abs(outro_start - GT_outro_start)` | CONFORME <= 2,0 s / DÉGRADÉ <= 5,0 s / ÉCHEC > 5,0 s |
| S1-06 | Signe de l'erreur | `outro_start - GT_outro_start` | Un signe positif (déclenchement tardif) coupe la fin de l'action et est commercialement plus grave qu'un signe négatif. À consigner séparément, ne jamais moyenner avec le signe opposé. |
| S1-07 | **Régime déclencheur** | Instrumentation : relever séparément `_longest_rhythmic_run_start(...)` et `_detect_scroll_onset(...)` | Identifier lequel des deux candidats a fourni le `min`. Un résultat juste obtenu par le mauvais régime est un faux positif chanceux, pas un succès. |
| S1-08 | **Candidat concurrent** | Valeur du régime non retenu | Si le régime perdant propose un instant plus précoce et erroné, l'arbitrage par `min` est fragile sur ce contenu. À consigner même quand S1-05 est conforme. |
| S1-09 | Repli non raffiné | `outro_start == window_start` ? | Si vrai, aucun régime n'a validé : le moteur a rendu la borne de fenêtre brute. |
| S1-10 | **Confiance annoncée** | `confidence_score` | Vérifier la cohérence avec S1-05. Le score vaut `92.5` dès que `outro_start != window_start`, indépendamment de la justesse (dette n°2) : consigner tout cas `confidence = 92.5` avec une erreur > 5 s comme **fausse certitude**, défaut de niveau bloquant pour un contrat B2B. |
| S1-11 | Nombre de coupures détectées | Longueur de `_detect_cut_timestamps(...)` | Contextualise S1-07. Une valeur nulle sur un générique défilant est le comportement attendu du Régime B. |
| S1-12 | Seuil de coupure effectif | `max(0.20 * 57600, mu + 3 * sigma)` | Indiquer laquelle des deux composantes a dominé. Si le plancher `11520` domine systématiquement, la composante statistique est inerte sur ce contenu. |
| S1-13 | Luminance médiane de la fenêtre | Médiane de `WindowFeatures.luminances` | Confronter au plafond `SCROLL_MAX_LUMINANCE = 40.0`. |
| S1-14 | Marge de la garde anti-faux-positif | Médiane de luminance sur les 3 s précédant l'onset, comparée à `2 x 40 = 80` | Une marge inférieure à 10 unités signale un seuil non calibré sur ce corpus. |
| S1-15 | `has_post_credits_scene` | Sortie moteur | Confronter à `GT_post_credits_start`. Consigner en matrice de confusion (VP / FP / VN / FN) sur l'ensemble du corpus. |
| S1-16 | **Justesse de `post_credits_start`** | `abs(post_credits_start - GT_post_credits_start)` | Rappel : la valeur est calculée comme `outro_start + (durée - outro_start) * 0.5`, soit un **milieu arithmétique** sans rapport avec le signal détecté. Mesurer l'erreur sert ici à quantifier l'ampleur du placeholder, pas à le valider. |
| S1-17 | Temps CPU total | `time.perf_counter()` autour de l'appel | Consigner en secondes et en ratio `cpu / window_span`. |
| S1-18 | RAM maximale | `/usr/bin/time -v`, champ `Maximum resident set size` | Le streaming est en O(1) par trames de 172 800 octets : toute croissance corrélée à `window_span` invalide la garantie mémoire. |
| S1-19 | Processus résiduels | `pgrep -a ffmpeg` après retour | Doit être vide. Tout zombie est un défaut bloquant. |
| S1-20 | **Déterminisme** | Deux exécutions identiques du même média | Les sorties doivent être strictement identiques. Toute divergence invalide l'ensemble des mesures du corpus. |

### 5.4 Point de rupture attendu et à quantifier

`resolve_outro_window` plafonne la queue scannée à **180 s**. Un long-métrage (LA-03) dont le générique dure 6 minutes place `GT_outro_start` très en amont de `window_start` : la métrique S1-03 sera fausse et S1-05 mécaniquement en échec, **sans que cela mette en cause le Régime B**. Ce cas doit être consigné comme une limite de dimensionnement de la fenêtre, distincte d'un échec de détection. Ne pas élargir la fenêtre en cours de campagne : cela invaliderait la comparabilité des mesures.

---

## 6. Scénario 2 - Deux épisodes successifs (Comparaison Audio Smith-Waterman)

### 6.1 Mise en oeuvre

Soumission de LA-02 (épisode N+1) avec `previous_video_url` pointant sur LA-01 (épisode N).

```bash
python - <<'PY'
import time
from src.services.audio_engine import detect_intro, generate_audio_fingerprint
curr, prev = "<EPISODE_N+1>", "<EPISODE_N>"
t0 = time.perf_counter()
fp_c, fp_p = generate_audio_fingerprint(curr), generate_audio_fingerprint(prev)
t1 = time.perf_counter()
print("frames", len(fp_c), len(fp_p), "fingerprint_cpu", round(t1 - t0, 3))
print(detect_intro(curr, prev), "align_cpu", round(time.perf_counter() - t1, 3))
PY
```

### 6.2 Grille de métriques

| # | Métrique | Mode de relevé | Seuil de conformité |
| :--- | :--- | :--- | :--- |
| S2-01 | Longueur des empreintes | `len(generate_audio_fingerprint(...))` | Une liste vide signe un échec `fpcalc` (binaire absent, timeout 45 s, piste audio illisible) et **non** une absence de générique. Distinguer impérativement les deux. |
| S2-02 | **Plafond de fingerprint** | `fpcalc` est appelé avec `-length 180` | Seules les **180 premières secondes** sont empreintées, soit ~1454 trames. Si `GT_intro_end > 180 s` (récapitulatif long, préambule froid), l'intro est hors de portée par construction. Consigner `GT_intro_end` face à ce plafond avant d'interpréter tout échec. |
| S2-03 | Dimensions de la matrice | `n x m` | Attendu ~1454 x 1454, soit ~2,1 M d'itérations dans une double boucle Python native. |
| S2-04 | **Temps CPU d'alignement** | Chronométrage isolé de `smith_waterman` | Mesure la scalabilité réelle. Consigner séparément du temps `fpcalc`. |
| S2-05 | RAM de la matrice | `int32` sur `(n+1) x (m+1)` | ~8,5 Mo pour 1454². Vérifier l'absence de croissance non linéaire. |
| S2-06 | `intro_start` retourné | Sortie moteur | Attendu proche de `0.0` sur une série sans récapitulatif. |
| S2-07 | **Erreur absolue sur `intro_end`** | `abs(intro_end - GT_intro_end)` | CONFORME <= 2,0 s / DÉGRADÉ <= 4,0 s / ÉCHEC > 4,0 s |
| S2-08 | Plancher de quantification | `FPCALC_HOP_SECONDS = 0.1238` | Aucun repère audio ne peut être plus précis que ± 0,124 s. Toute exigence de tolérance inférieure est dénuée de sens. |
| S2-09 | **Confiance d'alignement** | `confidence_score` | Rapport `max_score / expected_score`. Consigner la valeur brute avant seuillage lorsque l'instrumentation le permet. |
| S2-10 | **Rejet silencieux** | `confidence < 60.0` renvoie `(0.0, 0.0, 0.0)` | **Défaut de contrat.** Cette sortie est rigoureusement identique à celle d'un Cold Start sans épisode précédent. Le consommateur B2B ne peut pas distinguer « pas de comparaison possible » de « comparaison tentée et rejetée ». Comptabiliser chaque occurrence. |
| S2-11 | Robustesse au faux positif | Position du segment aligné | Un alignement centré sur un passage musical de fond commun aux deux épisodes, et non sur le générique, est un faux positif structurel. Vérifier par écoute que le segment `[intro_start, intro_end]` correspond bien au générique. |
| S2-12 | **Non-régression croisée visuelle** | Comparer le bloc `outro` de LA-02 en Scénario 2 avec le même média passé en Scénario 1 | Le chemin visuel ne dépend pas de l'épisode précédent : les deux sorties doivent être **strictement identiques**. Toute divergence révèle un couplage non intentionnel entre les moteurs. |
| S2-13 | Temps de bout en bout | Chronométrage du job complet | Consigner la répartition : ingestion / `fpcalc` x2 / alignement / passe visuelle. |
| S2-14 | Sérialisation `AnalysisResponse` | Validation Pydantic de la réponse | Aucune valeur `NaN` ni `Infinity` ne doit atteindre le JSON. |
| S2-15 | Facturation | `hours_used` après le job | `_increment_client_usage` impute **0,4 h forfaitaire** quelle que soit la durée réelle (dette n°3). Consigner l'écart avec la durée média réelle. |
| S2-16 | Non-blocage de la boucle d'événements | Interroger `GET /analyze/{task_id}` pendant le calcul | La réponse doit rester immédiate pendant toute la durée du traitement CPU. |

---

## 7. Règle de décision GO / NO-GO

La décision porte sur le **corpus entier**, jamais sur un média isolé.

| Verdict | Condition (toutes les clauses doivent être vraies) |
| :--- | :--- |
| **GO** | S1-05 conforme sur >= 5 des 6 médias ; zéro occurrence de fausse certitude (S1-10) ; zéro faux positif Régime B sur LA-04 ; S2-07 conforme ; S1-20 et S2-12 déterministes. |
| **GO CONDITIONNEL** | S1-05 conforme ou dégradé partout, mais au moins une fausse certitude ou un échec S1-03 imputable au dimensionnement de fenêtre. Livraison possible sur le seul segment sériel, exclusion contractuelle explicite du long-métrage. |
| **NO-GO** | Tout échec S1-05 non explicable par S1-03, tout faux positif Régime B sur LA-04, ou tout non-déterminisme. |

**Interdiction de calibration en cours de campagne** : aucun seuil (`SCROLL_MAX_LUMINANCE`, `CUT_Z_THRESHOLD`, `RHYTHM_MIN_CUTS`, tailles de fenêtre) ne doit être modifié pendant le relevé. Un seuil ajusté après observation d'un échec produit un surajustement au corpus, exactement le défaut que le balayage de 60 combinaisons avait écarté sur le corpus animation. Toute recalibration ouvre une **nouvelle** campagne sur un corpus renouvelé.

---

## 8. Taxonomie des défauts

Chaque anomalie est classée par un code unique. Un défaut sans code n'est pas exploitable.

| Code | Nature | Signature observable |
| :--- | :--- | :--- |
| `E-WIN` | Fenêtre trop courte | `GT_outro_start < window_start` (S1-03) |
| `E-REG-A` | Rafale rythmique erronée | Régime A déclencheur sur un générique défilant |
| `E-REG-B-FP` | Faux positif de défilement | Régime B validé sur une scène nocturne (LA-04) |
| `E-REG-B-FN` | Défilement manqué | Aucun candidat validé alors que le générique défile sur noir |
| `E-ARB` | Arbitrage `min` fautif | Le régime correct a produit le bon instant mais l'autre, plus précoce, l'a emporté |
| `E-CONF` | Fausse certitude | `confidence = 92.5` avec erreur > 5 s |
| `E-PC-FP` / `E-PC-FN` | Post-générique | Faux positif (logo, bumper) / faux négatif |
| `E-PC-POS` | Position post-générique | Milieu arithmétique manifestement hors sujet |
| `E-FP-EMPTY` | Empreinte vide | `fpcalc` muet, confondu avec une absence de générique |
| `E-FP-CAP` | Plafond 180 s | Intro située au-delà de la portée d'empreinte |
| `E-SW-SILENT` | Rejet silencieux | `confidence < 60` rendu indistinguable du Cold Start |
| `E-RES` | Ressource | Zombie `ffmpeg`, RAM croissante, dépassement de timeout |
| `E-DET` | Non-déterminisme | Deux exécutions identiques divergent |

---

## 9. Format de consignation

Un enregistrement par média et par scénario, en JSON, versionné hors du dépôt applicatif.

```json
{
  "run_id": "2026-08-16T00:00:00Z/LA-01/S1",
  "commit": "<sha1>",
  "media_ref": "LA-01",
  "scenario": 1,
  "environment": { "ffmpeg": "", "fpcalc": "", "opencv": "", "numpy": "" },
  "ground_truth": {
    "duration_s": 0.0,
    "intro_start_s": null,
    "intro_end_s": null,
    "outro_start_s": 0.0,
    "credits_duration_s": 0.0,
    "post_credits_start_s": null,
    "operator_uncertainty_s": 0.5
  },
  "engine_output": {},
  "metrics": {
    "window_start_s": 0.0,
    "window_span_s": 0.0,
    "window_covers_ground_truth": true,
    "outro_abs_error_s": 0.0,
    "outro_signed_error_s": 0.0,
    "triggering_regime": "A|B|none",
    "competing_candidate_s": null,
    "cut_count": 0,
    "cut_threshold_component": "floor|statistical",
    "cpu_seconds": 0.0,
    "peak_rss_mb": 0.0,
    "ffmpeg_zombies": 0,
    "deterministic": true
  },
  "defect_codes": [],
  "verdict": "CONFORME|DEGRADE|ECHEC",
  "operator": ""
}
```

**Règle de traçabilité** : toute mesure non consignée dans ce format est réputée non effectuée. Une campagne dont l'environnement (section 2) a changé en cours de route est intégralement rejouée.
