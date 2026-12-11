# Notes théoriques

## 1. LiDAR et archéologie

Le LiDAR (Light Detection And Ranging) envoie des impulsions laser depuis un avion. Chaque
impulsion peut avoir plusieurs retours : **premier retour** (cime de la végétation, toits),
**retours intermédiaires** (strates de végétation), **dernier retour** (sol ou proche du sol).
En ne gardant que les points classés sol et en interpolant, on obtient un **MNT (Modèle
Numérique de Terrain)** qui représente le sol nu, même sous forêt dense.

IGN LiDAR HD : ≥ 10 points/m², LAZ 1.4 (COPC), dalles de 1 km × 1 km, Lambert 93
(EPSG:2154), points classés (sol, végétation basse / moyenne / haute, bâtiment, eau…).

---

## 2. Du nuage de points au MNT

```
.laz → points sol (classification IGN) → interpolation (TIN) → MNT raster → couches RVT
```

- **Filtrage du sol** : CSF (Cloth Simulation Filter, un tissu qui tombe sur le terrain), PMF
  (érosion / dilatation progressives), SMRF (variante plus robuste). Ici, classification IGN
  conservée (`DECISIONS.md`).
- **Outils** : laspy (lecture `.laz` en Python), PDAL (chaînes de traitement), lidR (package R
  courant dans les articles), CloudCompare (3D), QGIS (analyse, extension RVT).

---

## 3. Visualisations du relief (couches RVT)

| Couche | Description | Intérêt archéologique |
|--------|-------------|------------------------|
| **Pente** | Gradient du MNT | Talus, remparts |
| **Relief local** | MNT − MNT lissé | Micro-reliefs isolés de la topographie générale ; référence de détection |
| **SVF** (Sky View Factor) | Part du ciel visible | Très sensible aux micro-reliefs |
| **Openness** | Ouverture angulaire, positive ou négative | Bosses et creux, sans direction privilégiée |
| **Ombrage** | Relief éclairé par une source simulée | Lecture visuelle seulement |

Entrées des modèles : couches **indépendantes de l'éclairage** (SVF, openness, relief local,
pente), calculées à plusieurs échelles (0,5 / 1 / 2 / 4 m). **Jamais d'ombrage** : une
structure parallèle à la direction de la lumière disparaît (biais directionnel). L'ombrage
multidirectionnel sert à l'affichage (vitrine, relecture).

---

## 4. Détection non supervisée

**Pourquoi pas de classification supervisée** : les structures connues sont peu nombreuses,
toutes sur un site fouillé depuis 1935 (ruines dégagées). Un modèle supervisé apprendrait
« ruine dégagée de Saint-Blaise », pas « trace ancienne sous la garrigue ».

**Méthodes comparées** (même courbe de gain, §5) :
- **Hasard** : référence basse (diagonale de la courbe).
- **Relief local** : score = écart au MNT lissé ; référence simple, à battre.
- **Isolation Forest** sur les indicateurs RVT agrégés par patch : un patch vite isolé par des
  coupes aléatoires est anormal.
- **Autoencodeur convolutif** sur patches 64 × 64 multi-échelle : score = erreur de
  reconstruction ; le terrain courant est bien reconstruit, l'inhabituel non.
- Les patches qui touchent un site connu sont **retirés de l'apprentissage**, puis notés comme les
  autres : un modèle qui apprend sur les vestiges les trouve normaux et ne les signale plus.
- v1 : une seule des deux dernières. **Embeddings préentraînés** (ImageNet / DINOv2) : v2.

**Tri** des anomalies : connue (`sites`, Mérimée, AC1) / cartographiée IGN (BD TOPO
`construction_lineaire`) / moderne / inconnue.

**P(historique)** (v2) : classifieur calibré sur les labels de relecture et les sites connus.
La « distance aux sites connus » est exclue (elle mesure l'intensité des recherches passées) ;
validation par blocs spatiaux, sinon les scores sont gonflés par l'autocorrélation entre
pixels voisins. Positifs : traces visibles sur le MNT seulement, pondérées par leur confiance ; test sur
un ensemble de sites jamais vu à l'apprentissage.

---

## 5. Évaluation et métriques

Pour un problème fortement déséquilibré, précision, rappel, F1 et aire sous la courbe P/R
sont plus parlants que l'exactitude. Mais ces métriques supposent une vérité terrain complète.
Ici, elle ne l'est pas : seules les structures **connues** sont labellisées, et les anomalies
**inconnues** ne sont jugées que par relecture sur écran. D'où les mesures ci-dessous.
Code : `src/lidar_arch/evaluation/metriques.py` (`courbe_gain`, `gain_kvamme`, `kappa_cohen`) ;
seuils dans `constants.py` (`SEUIL_EMPRISE`, `BUDGET_SURFACE`, `KAPPA_MIN`).

### Gain de Kvamme — retrouver le connu dans peu de surface

Question : si on n'inspecte que les zones les plus anormales, quelle part des structures
connues retrouve-t-on ?

- `pa` : part de la surface retenue (patches triés par score décroissant), ex. 5 % → 0,05
- `ps` : part des structures connues retrouvées dans cette surface, ex. 28 sur 40 → 0,70
- **Gain** : `G = 1 − pa / ps` (Kvamme 1988 ; Verhagen 2007)

| Situation | pa | ps | G | Lecture |
|-----------|----|----|---|---------|
| Modèle au hasard | 0,05 | 0,05 | 0 | aucun apport |
| Bon modèle | 0,05 | 0,70 | 0,93 | 70 % des structures dans 5 % de la surface |
| Zone trop large | 0,50 | 0,95 | 0,47 | presque tout retrouvé, mais moitié de la zone à inspecter |
| Modèle trompeur | 0,05 | 0,02 | −1,5 | pire que le hasard |

Pourquoi pas le rappel seul : on l'amène à 100 % en retenant toute la surface (`ps = pa = 1`,
`G = 0`). Le gain combine **exactitude** (les structures sont-elles capturées ?) et
**précision spatiale** (la zone à inspecter est-elle petite ?). Il vaut au plus 1 (jamais
atteint), 0 au hasard, et devient négatif si le modèle fait pire que le hasard.

Le gain dépend du budget `pa` choisi : on trace donc la **courbe de gain** (`pa` en abscisse de
0 à 100 %, `ps` en ordonnée, diagonale = hasard) et on compare les méthodes sur la même courbe,
en rapportant `G` à 1 %, 5 % et 10 %.

Règles du projet :
- dénominateur de `pa` = surface utile (hors masque bâti) ;
- une structure est **retrouvée** si ≥ 30 % de son emprise tombe dans la surface retenue ;
- seules les structures `visible_mnt = TRUE` comptent (une structure remblayée ou détruite est
  indétectable par le relief) ;
- **stratifier** : structures visibles sur orthophoto (présentes en BD TOPO `construction_lineaire`)
  vs visibles seulement en LiDAR — le second gain mesure l'apport réel du LiDAR ;
- avec peu de structures (quelques dizaines), le gain est instable : toujours donner les effectifs
  (« 28/40 ») à côté.

Limite (biais de prospection) : les structures connues sont celles qu'on a cherchées — à
Saint-Blaise, des ruines fouillées et dégagées depuis 1935. Un gain élevé dit « le modèle
retrouve ce qu'on connaît », pas « il trouve ce qu'on ne connaît pas ». D'où la précision sur
les anomalies inconnues ci-dessous.

### Précision@k — trouver de l'inconnu (v2)

Sur les anomalies **inconnues** (ni dans `sites`, ni BD TOPO, ni modernes), classées par score :
`précision@k` = part des `k` premières jugées « trace anthropique » à la relecture.

Incertitude (intervalle de confiance à 95 %) : `p ± 1,96 × √(p(1 − p) / k)`.
Pour `p ≈ 0,3` : ± 13 points à `k = 50`, ± 9 à `k = 100`, ± 6 à `k = 200`.

**Lot commun relu en aveugle** : top 50 de la référence « relief local » + top 50 de la
meilleure méthode, dédoublonnés, + 25 anomalies tirées au hasard ; méthode d'origine masquée.
Si les anomalies tirées au hasard ne sont pas nettement moins bonnes, le score ne classe rien.

### Kappa de Cohen — fiabilité des labels de relecture (v2)

Une relecture sur écran n'est pas une vérité terrain. Pour savoir si les labels sont fiables, on
fait labelliser **le même échantillon** deux fois. Le kappa mesure l'accord **au-delà du
hasard** :

- `po` : accord observé (part des anomalies où les deux labels coïncident)
- `pe` : accord attendu par hasard = Σ sur les catégories de (part A × part B)
- **Kappa** : `κ = (po − pe) / (1 − pe)` (Cohen 1960)

Exemple — 50 anomalies, deux relecteurs :

| | B : anthropique | B : non | Total A |
|---|---|---|---|
| **A : anthropique** | 12 | 4 | 16 |
| **A : non** | 6 | 28 | 34 |
| **Total B** | 18 | 32 | 50 |

`po = (12 + 28) / 50 = 0,80` ; `pe = 0,32 × 0,36 + 0,68 × 0,64 = 0,55` ;
`κ = (0,80 − 0,55) / (1 − 0,55) ≈ 0,56`.

Pourquoi pas l'accord brut : quand une catégorie domine, le hasard suffit à faire coïncider les
labels. Deux relecteurs qui disent « non » à 90 % des anomalies peuvent afficher 80 % d'accord
brut et un kappa négatif (−0,11) : ils ne s'accordent pas sur les rares « anthropique », qui sont
justement ce qui compte.

Lecture usuelle (Landis & Koch 1977 — repère d'usage, pas une norme) : < 0 pire que le
hasard ; 0–0,20 léger ; 0,21–0,40 passable ; 0,41–0,60 modéré ; 0,61–0,80 substantiel ;
0,81–1 presque parfait.

Règles du projet :
- catégories : `anthropique_ancien`, `anthropique_recent`, `naturel`, `artefact_mnt`,
  `indecidable` (le kappa fonctionne au-delà de deux catégories) ;
- **au moins 50 doubles relectures** (mélange de premières et de tirées au hasard) ;
- distinguer **intra-relecteur** (la même personne deux semaines plus tard, ordre mélangé, sans
  voir sa première réponse : stabilité des critères) et **inter-relecteur** (deux personnes :
  critères transmissibles) ;
- **κ ≥ 0,6 avant d'utiliser les labels** pour entraîner P(historique) ; en dessous, préciser
  la fiche de critères et recommencer ;
- incertitude : pour κ ≈ 0,6, l'intervalle à 95 % vaut environ ± 0,29 à n = 30 et ± 0,22 à
  n = 50. Le seuil de 0,6 est un repère, pas un test : rapporter κ avec son intervalle.

### Taux de confirmation terrain (v2)

Part des anomalies visitées confirmées sur place (niveau de preuve `terrain` : depuis un chemin
ou avec accord du propriétaire, sans ramasser ni creuser). 10 à 20 anomalies regroupées sur 2–3
boucles (une demi-journée à une journée). Toujours donner les effectifs (« 9/15 ») et signaler
le biais « anomalies accessibles » : les anomalies proches des chemins ne représentent pas
l'ensemble.

### Procédure de relecture (v2)

Catégories et niveaux de preuve : `GLOSSARY.md`, « Relecture des anomalies ».

- **Ordre de décision** : artefact_mnt → naturel → anthropique_recent → anthropique_ancien →
  indecidable.
- **Vues affichées** : mélange VAT (ombrage multidirectionnel + SVF + relief local), orthophoto
  actuelle, plus ancienne photo disponible (date notée), couches BD TOPO, densité des points sol.
- **Champs du label** : `detection_id`, `categorie`, `confiance` (faible / moyenne / forte),
  `niveau_preuve`, `indices` (forme, photo ancienne, BD TOPO, État-Major, cadastre, densité),
  `date_photo_ancienne`, `relecteur`, `date`, `commentaire`.
- **Charge** : ~6 h en 3–4 séquences de 2 h maximum ; 50 doubles relectures deux semaines plus
  tard.
- Labels privés (modèle de menace, `DECISIONS.md`).

Références : Kvamme K. L. (1988), *Development and testing of quantitative models*, in Judge &
Sebastian (dir.), *Quantifying the Present and Predicting the Past* ; Verhagen P. (2007), *Case
Studies in Archaeological Predictive Modelling*, Leiden University Press ; Cohen J. (1960),
*A coefficient of agreement for nominal scales* ; Landis J. R. & Koch G. G. (1977), *The
measurement of observer agreement for categorical data*.

---

## Lectures à faire (priorité décroissante)

- **Štular et al. (2012)** — *Visualization of lidar-derived relief models for detection of archaeological features*
  → SVF, openness — §3 — PDF gratuit : https://hal.science/halshs-00743691/
- **Guyot et al. (2021)** — *Objective Comparison of Relief Visualization Techniques with Deep CNN for Archaeology*
  → choix des visualisations en entrée d'un réseau — PDF gratuit : https://hal.science/hal-03229809/document
- **Jaturapitpornchai et al. (2024)** — *Impact of LiDAR visualisations on semantic segmentation of archaeological objects*
  → extension de Guyot 2021 — PDF gratuit : https://www.arxiv.org/pdf/2404.05512
- **Verhagen (2007)** — *Testing Archaeological Predictive Models: A Rough Guide* (CAA 2007)
  → gain de Kvamme, biais de prospection — §5 — PDF gratuit : https://archiv.ub.uni-heidelberg.de/propylaeumdok/523/1/09_01_verhagen_predictive.pdf
- **Opitz & Cowley (2013)** — *Interpreting Archaeological Topography* (Oxbow Books)
  → fond théorique, optionnel ; pas gratuit (~50 €) — bibliothèque universitaire ou PEB
- **Chase et al. (2011)** — LiDAR maya, cas d'étude fondateur → contexte, optionnel
