# Décisions techniques

## 2026-11 — Dalle `0857_6263` ajoutée dans l'édition IGN 2025-03-12 (55 dalles)

**Constat** : la dalle au nord du château de l'Hauture manquait à la grille (oubliée dans la liste de `download.py`) ; terrestre (15,3 M points), même mission `21LHD7OQ` que ses voisines. L'IGN ne diffuse plus que l'**édition 2025-03-12** (Géoplateforme, classification `IGN_AUTO_V5`), alors que les 54 autres viennent de l'édition d'origine (2023, ancienne spécification) ; l'ancien stockage OVH répond 401.

**Vérification avant intégration** (points par classe, dalle et trois voisines) :

| Dalle | Édition | Sol (2) | Classes présentes | Classe 65 |
|---|---|---|---|---|
| `0857_6263` | 2025 | 61 % | 1, 2, 3, 4, 5, 6, 9, 67 | absente |
| `0857_6262` | 2023 | 56 % | 1, 2, 3, 4, 5, 6, 9, 17, 64, 65, 67 | 5 101 points (0,02 %) |
| `0857_6264` | 2023 | 54 % | 1, 2, 3, 4, 5, 6, 9, 65, 67 | 2 708 points (0,02 %) |
| `0858_6263` | 2023 | 57 % | 1, 2, 3, 4, 5, 6, 9, 65 | 1 034 points (0,01 %) |

En-tête identique (LAS 1.4, format de point 6, précision 1 cm, COPC, Lambert 93) ; aucune classe nouvelle ; la classe 65 disparaît comme le prévoit la nouvelle spécification.

**Décision** : dalle intégrée telle quelle, sous son nom IGN (`…_PTS_LAMB93…`, sans `C`), plutôt qu'un trou dans la grille. `GROUND_CLASSES = (2, 65)` reste valable : la classe 65 pèse moins de 0,03 % des points des voisines, son absence ne change pas le MNT de façon mesurable. MNT recalculé (55 dalles, 27 min) : `0857_6263` a 33,6 % de nodata, dû à l'étang de l'Estomac et à des marais (pas de point sol sur l'eau), comme sa voisine `0857_6264` (33,1 %). À contrôler visuellement : raccords du MNT avec les voisines (`explore/controle_qgis.md`, section 4).

**Conséquence** : `dvc pull` est la seule source des 54 dalles d'origine (édition 2023 introuvable ailleurs). Un téléchargement complet depuis l'IGN donnerait aujourd'hui l'édition 2025 de toutes les dalles — un autre jeu de données, à ne pas mélanger sans nouvelle vérification.

---

## 2026-11 — Périmètre chronologique v1 : structures antérieures à 1800

**Constat** : la répartition du masque bâti (exclusion / protection) bute sur des ouvrages construits, mais récents : deux blockhaus (`0858_6263`), les arènes de Fos (`0857_6262`). Aucun critère de date n'était fixé.

**Décision** : la cible v1 est l'ensemble des structures **antérieures à 1800**. Conséquences :
- ouvrages postérieurs (blockhaus, XXe s. probable ; arènes modernes) → **exclusion**, comme le bâti moderne ;
- monuments antérieurs → **protection** là où le MNT les montre (oppidum, enceinte de l'Hauture, ressaut de l'enceinte de Saint-Mitre, ruines) ; monuments couverts d'un toit → exclusion comme le bâti, et table `sites` (voir « Masque bâti », contrôle QGIS) ;
- murs non datés (pierres sèches, soutènements) : ni protégés ni exclus en v1.

---

## 2026-11 — Sécurité : vulnérabilité `diskcache` (CVE-2025-69872) acceptée, sans correctif disponible

**Constat** : alerte Dependabot n° 1 (modérée) — GHSA-w8v5-vhqr-4h9v / [CVE-2025-69872](https://nvd.nist.gov/vuln/detail/CVE-2025-69872) : `diskcache` sérialise en pickle ; qui peut écrire dans le dossier du cache obtient l'exécution de code au moment où l'application le relit (CVSS 4.0 : accès local, compte local requis).
- Toutes les versions sont touchées ; la 5.6.3 (2023-08-31) est la dernière publiée : **aucun correctif**.
- Dépendance transitive, pas directe : `dvc[gdrive]` 3.67.1 → `dvc-data` 3.18.3 (dernière version, requiert `diskcache>=5.2.1`).
- Usage par DVC : cache des empreintes (`state`) et index des données, dans `site_cache_dir` = `/var/tmp/dvc/` sous Linux — dossier partagé entre utilisateurs (DVC le signale lui-même dans `dvc/dirs.py`).

**Décision** : risque accepté, alerte fermée sur GitHub (motif *tolerable risk*). L'exploitation suppose un autre compte local capable d'écrire dans `/var/tmp/dvc/` ; aucun des contextes d'exécution du projet n'en a :
- Dev Container : un seul utilisateur (`ubuntu`), `/var/tmp` propre au container ;
- CI : runner GitHub éphémère, un job par machine virtuelle ;
- WSL2 : DVC non installé.

**Quand réexaminer** : la correction ne peut venir que des mainteneurs — une version de `diskcache` postérieure à 5.6.3 qui corrige la faille, ou une version de `dvc-data` qui n'utilise plus `diskcache`. L'alerte étant fermée, ne pas compter sur GitHub pour le rappel : vérifier sur PyPI à chaque mise à jour de `dvc[gdrive]` dans `pyproject.toml` (épinglé à 3.67.1).

**Si le projet tourne un jour sur une machine à plusieurs comptes** (serveur de calcul partagé) : le risque devient réel, un autre utilisateur pouvant écrire dans `/var/tmp/dvc/`. Faire alors écrire le cache DVC dans un dossier personnel, inaccessible aux autres comptes : `export DVC_SITE_CACHE_DIR="$HOME/.cache/dvc-site"`.

---

## 2026-11 — Masque bâti : sources externes datées et couche de protection des monuments (en cours)

**Constat** (contrôle QGIS de la dalle `0857_6262`, puis mesure sur les points) : le masque « classe 6 + tampon 10 m » **efface un monument ancien et laisse passer du bâti moderne** :
- château de l'Hauture (Fos-sur-Mer, x 857 547 / y 6 261 894) : 2 754 points classe 6 dans un carré de 30 m, 71 % de ce carré à ≤ 10 m d'un point classe 6 → **masqué** ;
- courts de tennis voisins : points sol (classe 2), loin de tout bâtiment → **non masqués**.

Les paramètres du masque (fermeture 1 m, emprise minimale 10 m², tampon 10 m) ne s'appuyaient sur aucune source.

**Ce que disent les sources** :
- **Classification IGN** (descriptif de contenu LiDAR HD) : châteaux, monuments et remparts sont visés en classe 6 (bâtiment). La classe 67 « divers – bâtis » regroupe les points de bâtiment moins certains (bâtiments atypiques notamment), issus de la classification automatique. Les parties de bâtiments ruinés sans toit sont traitées comme des murs, donc en non classé (1). La classe 67 n'apparaît dans la documentation qu'en septembre 2023, mais **nos dalles en contiennent** (comptage sur les 54 dalles : 154 701 points classe 67, contre 24,2 M en classe 6 et 9,4 M en classe 1) ; **aucun** autour du château. L'ajouter au masque ne changerait rien au cas du château.
- **Travaux comparables** : aucun ne dérive le masque de la seule classification du nuage, et aucun ne publie de distance de tampon.
  - WODAN2.0 (Pays-Bas) : zones bâties et routes tirées de la carte topographique nationale (BGT), utilisées pour déclasser les détections **après** le modèle.
  - Tumulus de Galice : masque d'occupation du sol (Sentinel-2) appliqué au MNT **avant** la détection (toits, routes, piscines, carrières) ; il reste 33 toits et 9 piscines sur 324 faux positifs vérifiés.
- **BD TOPO** : le thème Bâti couvre bâtiments, cimetières, terrains de sport, constructions linéaires et surfaciques. Mais les constructions linéaires ont aussi les natures « Ruines », « Mur » (dont remparts et murs de fortification) et « Mur de soutènement » (dont remparts de fortification) : la BD TOPO contient des **vestiges**, qu'un masque pris en bloc effacerait.

**Inventaire BD TOPO 2023-03-15 sur l'emprise des 54 dalles** (`explore/02_bdtopo_inventaire.py`, rapport `explore/reports/bdtopo_inventaire.txt`, localisation par requêtes sur le GeoPackage) — communes : Fos-sur-Mer, Istres, Martigues, Port-de-Bouc, Saint-Mitre-les-Remparts :
- **Bâti moderne** : `batiment` 9 910 objets sur 9 924 (Indifférenciée 9 499, Industriel/agricole/commercial 358, Serre 46, Tribune 7) ; `terrain_de_sport` 48 (dont 17 courts de tennis) ; `cimetiere` 8 ; `reservoir` 15.
- **Monuments et vestiges avec emprise réelle** :
  - `batiment` : Chapelle 4 (dont chapelle Saint-Blaise, `0860_6265`), Eglise 3, Tour/donjon 4 (dont 2 au château de l'Hauture, `0857_6262`), Fort/blockhaus/casemate 2 (`0858_6263` : deux ouvrages de ~10 × 10 m, 2,5 m de haut, à 30 m l'un de l'autre — des blockhaus, pas le fort de Bouc, sans toponyme correspondant dans l'emprise), Arène ou théâtre antique 1 (`0857_6262` : 41 × 34 m, 1 m de haut, à 100 m du « Parking des Arènes », quartier « les Arènes » de Fos-sur-Mer — vraisemblablement les arènes modernes) ;
  - `construction_lineaire` : Ruines 112 (dont 30 sur `0860_6265`, l'oppidum), Mur/Rempart 3 (enceinte du château de l'Hauture), Mur de pierres sèches 12.
- **Monuments ponctuels seulement** (géométrie fictive, `fictif` = 1, ~5 × 6 m) : « Site Archéologique de Saint-Blaise » (`zone_d_activite_ou_d_interet`, Vestige archéologique / Oppidum), « Château de l'Hauture » et 6 « Ruines » dont l'aqueduc de Lavalduc (`zone_d_habitation`) → une **localisation, pas une emprise** : l'étendue de l'oppidum devra venir de la table `sites`.
- Autres : `ligne_orographique` Carrière 3 (`0857_6267`), `troncon_hydrographique` Aqueduc 2.

**Monuments historiques — base Mérimée, export 2026-11-26** (`explore/03_merimee.py`, rapport `explore/reports/merimee.txt`) : 23 notices dans les 5 communes, toutes avec coordonnées ; **9 dans l'emprise des dalles** :
- `0857_6262` (Fos-sur-Mer) : « Remparts » (classé MH 1937, XIIIe–XIVe s.) = enceinte du château de l'Hauture, à 1 m d'un « Mur » BD TOPO ; Église Saint-Sauveur et Chapelle Notre-Dame de la Mer (inscrites 1964 et 1965). → **Le château de l'Hauture est un monument classé** : le masquer était bien un défaut.
- `0860_6265` : Oppidum Saint-Blaise (classé MH 1943, protection partielle), Chapelle Saint-Blaise (classée 1939).
- `0862_6264` (village de Saint-Mitre) : « Enceinte de la ville » (inscrite 1993, XVe–XVIe s.) — objet BD TOPO le plus proche : l'église, à 16 m ; **aucun mur dans la BD TOPO** (les 14 « Mur de soutènement » à moins de 250 m du point sont des soutènements de voirie, à 145–580 m au sud) → emprise prise dans les servitudes AC1 (ci-dessous). La notice protège les remparts et quatre portes (porte d'Istres, porte des Esperettes, poterne sud, portail de Martigues) ; une partie a été abattue au XIXe s. pour ouvrir des portes ; ses parcelles (section D de 1993) n'existent plus au cadastre 2022-10-01 (sections refaites AA à AW) ; Église Saint-Blaise (inscrite 1992 — église du village, **à ne pas confondre** avec la chapelle de l'oppidum) ; Ancienne maison des consuls (inscrite partiellement 1993).
- `0863_6264` : Chapelle Saint-Michel (ruines), inscrite 1971, bâtiment « Chapelle » BD TOPO.
- Hors emprise : 14 notices, dont le fort de Bouc (Martigues, dalle `0860_6257`) — les blockhaus de `0858_6263` ne sont donc pas le fort.
- Limites : un point par notice, pas d'emprise ; siècles partiels pour les sites archéologiques (oppidum : « 4e s.;5e s. » seulement) → la datation des structures viendra des plans du site, pas de Mérimée.

**Emprises des Monuments historiques — servitudes AC1, extraites le 2026-11-29** (`explore/04_ac1.py`, rapport `explore/reports/ac1.txt`, source dans DATA.md) : le générateur de la servitude AC1 est la géométrie du monument ; son nom contient l'identifiant agrégé Mérimée. **9 générateurs sur 9 monuments**, tous surfaciques, numérisés depuis le RGE (source datée 2018-01-01) :
- oppidum Saint-Blaise : 26,4 ha — tout le plateau, bien plus que les 5,5 ha d'habitat du dépliant 2012 ;
- enceinte de Saint-Mitre : 3 morceaux, 382 m² (~320 m de mur) ; remparts de l'Hauture : 887 m² ;
- chapelles, églises, maison des consuls : 83 à 392 m².

→ La couche de protection part de ces emprises, plus de « point + rayon ». Service sans édition datée : exception à la règle « édition après le vol », sans conséquence pour des monuments.

**Contrôle QGIS** (2026-11-29, checklist `explore/controle_qgis.md`) :
- **Principe précisé** : le MNT ne contient que le sol. Un monument couvert d'un toit, ou un mur pris dans des maisons, n'y laisse qu'une interpolation : le protéger garderait du bruit, pas un signal. → La protection se limite à ce que le MNT peut montrer (remparts libres, ruines sans toit, ressauts, terrasses, oppidum) ; le reste est traité comme le bâti et inscrit dans la table `sites`.
- **Château de l'Hauture** : AC1 « Remparts » et lignes BD TOPO « Rempart » se superposent et suivent le mur lisible sur l'ombrage ; AC1 n'est qu'une bande le long du mur. Protection = bande + tampon ; pas l'intérieur, occupé par un cimetière moderne (48 × 54 m, tombes visibles, non classées bâtiment).
- **Oppidum** : le polygone AC1 couvre le plateau, la falaise ouest, Castelveyre (butte au nord-ouest de la chapelle), la ville basse et le rempart jusqu'à la tour méridionale. Protection = polygone entier. Bord est (voie à ornières, nécropole rupestre) : à vérifier avec la Fig. 1 *Gallia* géoréférencée.
- **Enceinte de Saint-Mitre** : remparts devenus façades de maisons, absents du MNT ; seul un ressaut du terrain au pied du rempart se lit côté sud-est. Protection de ce ressaut seulement ; exclusion ailleurs ; l'enceinte entière dans la table `sites`.
- **Monuments couverts ou en ruine** : mesuré sur les points LiDAR (classe 6 dans l'emprise AC1) par le code du masque, pas à l'œil.
- **Murs non datés, routes, voie ferrée** : ni exclus ni protégés en v1 ; revus seulement si l'analyse des erreurs du modèle le demande. Les « Mur de soutènement » proches de Saint-Mitre sont des soutènements de voirie.
- **Fos** : la ville moderne est presque entièrement couverte par le masque provisoire, mais des trouées restent (rues, places, jardins à plus de 10 m du bâti) → à traiter par la calibration du tampon d'exclusion.

**Répartition retenue** :

| Couche ou source | Exclusion | Protection | Ni l'un ni l'autre (v1) | Reste à régler |
|---|---|---|---|---|
| `batiment` (BD TOPO + classe LiDAR 6) | Indifférenciée, Industriel/agricole/commercial, Serre, Tribune, Arène ou théâtre antique (arènes de Fos), Fort/blockhaus (XXe s. probable), Chapelle/Eglise **couvertes** | Chapelle/Eglise **en ruine**, Tour/donjon de l'enceinte de l'Hauture | — | couvert ou en ruine : points classe 6 dans l'emprise |
| `construction_lineaire` | — | Ruines, Mur/Rempart (lignes + tampon) | Mur de pierres sèches, Mur de soutènement | revus d'après les erreurs du modèle |
| `terrain_de_sport`, `cimetiere`, `reservoir` | tout, dont le cimetière dans l'enceinte de l'Hauture | — | — | — |
| objets ponctuels fictifs | — | point + rayon, puis emprise de la table `sites` | — | rayon |
| Monuments historiques (AC1, 9/9) | couverts, comme le bâti : églises Saint-Sauveur et Saint-Blaise, Notre-Dame de la Mer, maison des consuls (à confirmer par la classe 6) | oppidum : polygone entier ; Hauture : bande du mur ; Saint-Mitre : ressaut côté sud-est ; chapelle Saint-Michel (ruines) | — | tampon calibré sur le MNT (pied du mur repéré par la pente) |
| `troncon_de_route`, voie ferrée | — | — | tout | revus d'après les erreurs du modèle |

**Décision** :
- **Source externe autorisée si datée** : BD TOPO v3.3, édition 2023-03-15, première publiée après la fin du vol LiDAR (2022-09-01, voir DATA.md). Révise le « pas de donnée externe » de la décision « Zones urbaines ».
- **Deux couches** :
  - exclusion = bâti moderne (classes LiDAR bâtiment + objets BD TOPO modernes : natures à fixer après inventaire) ;
  - protection = monuments et vestiges connus (BD TOPO « Ruines » / « Rempart », Monuments historiques — emprises AC1 rattachées aux notices Mérimée, table `sites`), **limitée à ce que le MNT peut montrer** (voir « Contrôle QGIS »).
  - `masque_final = exclusion ET NON protection` : la protection l'emporte toujours.
- **Tampon calibré par la mesure**, pas fixé a priori : rugosité du MNT (ex. écart-type du TPI) en fonction de la distance au bâti ; tampon = distance où elle rejoint le niveau du terrain rural. Méthode propre au projet (pas d'équivalent publié trouvé). Même principe pour le tampon de protection : pied des murs repéré par la pente.
- **Ordre** : 1) inventaire BD TOPO sur l'emprise (`explore/02_bdtopo_inventaire.py`) et liste des Monuments historiques des communes couvertes ; 2) contrôle QGIS (checklist `explore/controle_qgis.md`) — fait ; 3) natures retenues consignées ici — fait ; 4) code du masque.

**Références** :
- IGN, *LiDAR HD – Descriptif de contenu* : https://data.geopf.fr/annexes/ressources/documentation/DC_LiDAR_HD_1-0.pdf
- IGN, *BD TOPO – construction linéaire* : https://bdtopoexplorer.ign.fr/construction_lineaire
- Verschoof-van der Vaart et al. (2020), *Combining Deep Learning and Location-Based Ranking for Large-Scale Archaeological Prospection of LiDAR Data from The Netherlands*, ISPRS IJGI
- Berganzo-Besga et al. (2021), *Hybrid MSRM-Based Deep Learning and Multitemporal Sentinel 2-Based Machine Learning Algorithm Detects Near 10k Archaeological Tumuli in North-Western Iberia*, Remote Sensing 13, 4181
- Zeynali, Mandanici, Bitelli (2025), *A Technical Note on AI-Driven Archaeological Object Detection in Airborne LiDAR Derivative Data*, Remote Sensing 17, 2733

---

## 2026-11 — Table `dalles` : schéma révisé, id stable, remplissage hors DVC

**Décision** : la table `dalles` est remplie par `python -m lidar_arch.db.dalles` (`src/lidar_arch/db/dalles.py`) depuis les dalles brutes et leur MNT. Schéma de Phase 0 révisé :
- **id stable dérivé du nom** (`0860_6265` → `8606265`) au lieu d'un id interne : la base est régénérable, les références depuis `detections` doivent survivre à une reconstruction
- **`chemin_laz` / `chemin_mnt` relatifs à la racine du projet** au lieu d'un chemin absolu WSL2 : le même fichier est `/home/…/lidar` sous WSL2 et `/workspaces/lidar` dans le container
- **Supprimés** : `chemin_gcs` (plus de GCS, DVC sur Google Drive), `date_telechargement` (inconnue pour les 54 dalles) → remplacée par `date_maj`
- **Ajoutés** : `code`, `z_min/z_max`, comptages par classe (sol, 65, végétation, bâtiment, eau), `densite_sol`, `pct_nodata_mnt` — utiles en Phase 2/3 (masque bâti, dalles côtières, fiabilité du MNT)
- `statut` : `en_attente | telecharge | mnt_genere`

**Idempotent** : `INSERT … ON CONFLICT (id) DO UPDATE` — relançable sans erreur, y compris quand des détections référencent déjà la dalle.

**Pas d'étape DVC** : DVC supprime les sorties d'une étape avant de la relancer ; la base DuckDB contient aussi `sites` (annotations manuelles) et `detections`, qui seraient perdues. La base reste locale et régénérable (`.gitignore`).

**`duckdb` passe en dépendance principale** (était en `dev`) : utilisé par le code du package, pas seulement par les outils.

---

## 2026-11 — Zones urbaines (Saint-Mitre) : MNT complet, masque d'exclusion bâti appliqué au dataset

**Constat** : une partie des dalles couvre le village de Saint-Mitre-les-Remparts. Aucun impact sur le temps de calcul du MNT (moins de points sol sous les toits → dalles plutôt plus rapides). Le risque est en apprentissage : le bâti moderne (murs de clôture, talus de routes, plateformes, terrasses, piscines) produit des micro-reliefs proches de structures archéologiques.

**Décision** :
- Le MNT de référence reste **complet** (aucun masque) : c'est un produit de référence, réutilisable tel quel
- Un **masque d'exclusion bâti** est dérivé du nuage lui-même : points classe 6 (bâtiment) rastérisés à 0.5m + tampon (jardins, voirie). Pas de donnée externe → cohérent avec la date d'acquisition LiDAR
  > ⚠️ Révisé : sources externes datées et couche de protection — voir « Masque bâti : sources externes datées… » (2026-11)
- Le masque est appliqué **à la construction du dataset (Phase 3)** : exclusion de l'échantillonnage, ou conservation d'un petit nombre de négatifs difficiles — dosage décidé en Phase 3 sur les métriques
- Évaluation en **validation croisée spatiale** (zones géographiquement séparées) : sinon les scores sont gonflés par l'autocorrélation entre pixels voisins train/test

**Pourquoi** :
- Négatifs tirés au hasard → majoritairement urbains : le modèle apprendrait « moderne vs ancien » ou « village vs plateau » au lieu de « structure vs terrain naturel »
- Faux positifs massifs attendus dans le village sans masque
- Cas particulier : remparts médiévaux du noyau ancien de Saint-Mitre (structure historique réelle dans le bâti) — étiquetage ou exclusion à trancher avec la table `sites`

**Mise en œuvre** (`src/lidar_arch/data/building_mask.py`, étape `masque_bati` de `dvc.yaml`) : GeoTIFF `uint8` par dalle sur la grille exacte du MNT (1 = exclu), mosaïque `.vrt`. Marge lue sur les dalles voisines (tampon + fermeture) → masque continu aux raccords.

| Paramètre | Valeur | Justification |
|-----------|--------|---------------|
| Fermeture morphologique | 1 m | Provisoire, à valider (voir décision « Masque bâti : sources externes… ») |
| Emprise minimale | 10 m² | Provisoire, à valider (voir décision « Masque bâti : sources externes… ») |
| Tampon | 10 m | Provisoire, à valider — sera calibré par la mesure (voir décision « Masque bâti : sources externes… ») |

---

## 2026-11 — MNT de référence : interpolation TIN linéaire, dalle par dalle avec tampon

**Décision** : le MNT 0.5m est interpolé par TIN linéaire (triangulation de Delaunay, `scipy`) des points sol IGN (classes 2 + 65), dalle par dalle, puis assemblé en mosaïque virtuelle `.vrt`. Code : `src/lidar_arch/data/dtm.py`, paramètres dans `src/lidar_arch/constants.py`.

**Pourquoi TIN plutôt que binning + remplissage ou IDW (PDAL)** :
- Méthode de référence des MNT IGN (RGE ALTI) : résultat comparable aux produits officiels
- Interpolation exacte entre points mesurés → préserve les ruptures de pente (talus, remparts, fossés)
- Comble naturellement les trous sous végétation, sans lissage arbitraire (`fillnodata`) ni artefacts en « bulles » (IDW)
- Pas de binaire PDAL à ajouter à l'image : `scipy` + `rasterio` (wheels avec GDAL intégré)

**Paramètres** :
| Paramètre | Valeur | Justification |
|-----------|--------|---------------|
| Résolution | 0.5 m | Décision 2026-11 (MNT de référence) |
| Tampon dalles voisines | 20 m | Triangulation continue aux raccords → pas de couture visible ; lecture spatiale COPC (seule la bande utile est lue) |
| Décimation | moyenne par cellule de 0.5 m | 10-13 pts sol/m² → ~4 pts/m² : mémoire de la triangulation ÷ ~3 (14 M → ~4,5 M points par dalle), bruit de mesure réduit, sans perte à la résolution du MNT |
| Arête max des triangles TIN | 20 m | Triangle plus long → nodata : supprime les triangles géants sur l'Étang de Berre et les points sol isolés sur l'eau ; les trous intérieurs (bâtiments, garrigue dense, < ~15 m) restent comblés. Remplace un premier essai « distance au point le plus proche ≤ 10 m » : chaque point isolé sur l'eau créait un disque plat de 20 m de diamètre (constaté dans QGIS sur la dalle 0860_6265) |
| Nodata | -9999 | Convention GDAL/QGIS |

**Mosaïque `.vrt` plutôt qu'un GeoTIFF unique** : 54 km² à 0.5 m = ~216 M pixels ; le `.vrt` référence les 54 GeoTIFF sans dupliquer les données, ouvrable directement dans QGIS. Les dalles déjà générées sont conservées (reprise après interruption, `--overwrite` pour forcer). Chaque GeoTIFF embarque des aperçus internes (÷2 à ÷16, moyenne hors nodata, ~+33 % de taille) : vue d'ensemble fluide dans QGIS, utilisés automatiquement via le `.vrt`. Choix fait dans le pipeline plutôt que des pyramides `.ovr` construites à la main sur le `.vrt` (à refaire après chaque `dvc repro`).

---

## 2026-11 — Dev Container non-root (utilisateur `ubuntu`, uid 1000)

**Constat** : le Dev Container tournait en root. Le workspace étant un montage du dossier WSL2, tout fichier créé dans le container (objets `.git`, `.venv`, caches, `.duckdb`, fichiers de tests) appartenait à `root` côté hôte. Un commit fait ensuite depuis WSL2 (ou VS Code hors container) échouait : `insufficient permission for adding an object to repository database .git/objects`.

**Décision** : la session VS Code tourne en `ubuntu` (uid 1000, utilisateur fourni par l'image `ubuntu:24.04`, même uid que l'utilisateur WSL2 par défaut).
- `Dockerfile` (stage dev) : `/app/.venv` installé par `ubuntu` ; `ENTRYPOINT` [`docker/dev-entrypoint.sh`](../docker/dev-entrypoint.sh) exécuté en root au démarrage.
- L'entrypoint lit le GID du socket Docker monté (variable selon la machine : 989 sur ce WSL2, 0 avec Docker Desktop) et y ajoute `ubuntu` → minikube et `docker` utilisables sans root.
- `devcontainer.json` : `"remoteUser": "ubuntu"` ; `"overrideCommand": false` (sinon VS Code remplace l'`ENTRYPOINT` de l'image par `/bin/sh` et le script ne s'exécute jamais — piège rencontré au premier essai) + `CMD ["sleep", "infinity"]` dans l'image ; `"init": true` ; volumes minikube/kube renommés `lidar-minikube-ubuntu` / `lidar-kube-ubuntu` (les anciens contenaient un état root, chemins `/root/...` codés dans le kubeconfig).
- `minikube start` sans `--force` ; `git config safe.directory` supprimé (plus de conflit de propriétaire).
- `post-start.sh` applique aussi les manifests K8s (`kubectl apply`, idempotent) → un cluster neuf est redéployé automatiquement.
---

## 2026-11 — MNT : référence 0.5m en Phase 1, multi-échelle déplacé en Phase 2

**Décision** : la Phase 1 produit un seul MNT de référence à 0.5m (pleine étendue, validé dans QGIS). Les autres échelles sont dérivées en Phase 2, uniquement celles requises par les indicateurs morphologiques. Amende la décision « Résolution MNT : multi-échelle » (2026-04).

**Pourquoi** :
- Validation isolée : un défaut du MNT (trous sous végétation, raccords de dalles) doit être détecté avant le calcul des indicateurs, sinon impossible de savoir si une anomalie vient du MNT ou de l'indicateur
- Les échelles utiles dépendent des indicateurs (fenêtres TPI, rayon SVF, taille des structures) → choix possible seulement en Phase 2
- 0.25m : densité de points sol sous couvert végétal souvent insuffisante → risque de bruit d'interpolation, à confirmer avant de générer sur toute l'étendue
- Évite de produire et stocker des rasters pleine étendue inutilisés

---

## 2026-11 — Orchestration pipeline : Prefect au lieu de Airflow

**Décision** : Prefect pour l'orchestration des pipelines (téléchargement → traitement → entraînement → évaluation).

**Pourquoi pas Airflow** :
- Setup lourd : serveur dédié, base de données, scheduler, workers séparés — Docker Compose de 5+ services
- DAGs verbeux, config YAML, debugging difficile (logs dispersés)
- Kubernetes Executor = très lourd pour minikube local
- Standard des grandes équipes data (Spotify, Airbnb) — surdimensionné à l'échelle de ce projet

**Pourquoi Prefect** :
- `pip install prefect` + `prefect server start` → pipeline opérationnel en 10 minutes
- Décorateurs Python natifs (`@flow`, `@task`) — stack trace normale, debugging simple
- 1 agent léger sur minikube suffit
- Écosystème actif, en forte adoption depuis 2022

---

## 2026-07 — DVC remote : Google Drive au lieu de GCS ; Terraform gère GitHub

**Constat** : un compte GCP nécessite un moyen de paiement. GCS était le seul service GCP utilisé en Phase 0-5. Contrainte retenue : aucun coût d'infrastructure, projet reproductible sans compte payant.

**Décision** :
- **DVC remote** → Google Drive (`dvc[gdrive]`, 15 Go gratuits, OAuth, sans compte payant). Même usage : `dvc push` envoie les dalles .laz sur Drive, `dvc pull` les récupère.
- **Terraform** → gère le repo GitHub (branch protection sur `main` + secret OAuth DVC dans Actions) au lieu du bucket GCS.
- **Bucket GCS** → code conservé dans une config Terraform séparée `terraform/gcs/`, non appliquée par défaut. Un `count` conditionnel dans la config principale ne suffisait pas : le provider `google` exige des credentials GCP même sans ressource à créer.
- **CI → Drive** : compte de service `dvc-ci` (lecteur du dossier Drive), clé JSON dans le secret `GDRIVE_CREDENTIALS_DATA`. Le token OAuth utilisateur expire après 7 jours tant que l'app OAuth est en mode « Test ».

**Terraform conservé** : branch protection et secrets CI restent déclarés en IaC, sans infrastructure payante.

---

## 2026-07 — Phase 6 : Hugging Face Spaces au lieu de GKE

**Constat** : les crédits GCP de 300$ expirent après 90 jours. GKE coûte ~50-100€/mois après l'essai — incompatible avec la contrainte « aucun coût d'infrastructure ». Un VPS Hetzner ajoutait une deuxième infrastructure à maintenir sans valeur ajoutée réelle.

**Décision** : Hugging Face Spaces uniquement pour la démo, Google Drive (DVC) pour les données (voir décision « DVC remote »).

| Composant | Avant (GKE) | Après |
|---|---|---|
| Démo modèle | API sur GKE | **Hugging Face Spaces** (gratuit, permanent) |
| MLflow résultats | Pod K8s sur GKE | **`reports/` sur GitHub** (figures + metrics.json) |
| PostGIS prod | Cloud SQL GCP | **Supprimé** — DuckDB suffisant au volume actuel |
| Données | GCS | **Google Drive via DVC** (gratuit) |
| IaC | Terraform GCP complet | **Terraform GitHub** (GCS optionnel dans `terraform/gcs/`) |

**Pourquoi HF Spaces suffit** : les résultats MLflow sont déjà exposés via `reports/phase3/` et `reports/phase4/` commitées dans Git — on peut observer les métriques sans accéder à une UI MLflow. La démo Gradio sur HF Spaces est gratuite, permanente, indexée par les moteurs de recherche et utilisable sans installation.

**Minikube** : conservé pour le développement local (MLflow, Prometheus, Grafana) — mêmes manifests K8s, sans cluster payant.

**Ce qu'on perd** : MLflow public en temps réel, PostGIS en prod. Ce qu'on gagne : zéro infrastructure à maintenir, démo accessible en permanence, stack maintenable à l'échelle du projet.

---

## 2026-06 — CI : tests sur runner GitHub Actions, pas dans le container Docker

**Décision** : Le CI exécute `ruff`, `mypy` et `pytest` directement sur le runner `ubuntu-24.04` via `uv sync --frozen`, et build l'image Docker séparément en fin de pipeline.

**Pourquoi pas dans le container** :
- Build Docker trop lent à chaque push (résolution + installation de ~200 packages)
- Cache uv natif GitHub Actions beaucoup plus efficace que le cache Docker
- Tests actuels (Phase 0) n'utilisent pas les libs système (GDAL, PROJ, libspatialindex) → risque de divergence nul pour l'instant

**Limite acceptée** : divergence possible entre l'environnement CI (libs système GitHub) et le container (libs système Dockerfile). Acceptable tant que les tests sont purement Python.

**Migration prévue en Phase 1** : dès que les tests touchent GDAL ou laspy sur des données réelles, migrer vers `docker build` + `docker run pytest` dans le CI pour garantir la fidélité de l'environnement.

---

## 2026-06 — Abandon re-classification CSF : classification IGN conservée avec classe 65

**Constat** : Tests visuels dans QGIS montrent que CSF (threshold=0.1m) produit
un résultat similaire à IGN Sol + classe 65, mais avec des trous en zone intérieure
(threshold trop agressif, points sol légitimes rejetés).

**Décision** : Conserver la classification IGN telle quelle, y compris la classe 65.

**Pourquoi garder la classe 65** : correspond aux zones de marais salants (salins
de l'Étang de Berre). Activité humaine historique attestée → vestiges archéologiques
possibles. Exclure ces points serait une perte d'information.

**Gestion des artefacts côtiers** : masque spatial sur l'emprise Saint-Blaise lors
de la génération du MNT. Les dalles côtières problématiques sortent naturellement
du périmètre d'intérêt archéologique.

**`pipeline.py` supprimé** — classification IGN utilisée directement, sans re-traitement.

---

## 2026-06 — Re-classification sol : PDAL CSF plutôt que classification IGN

**Constat** : Analyse visuelle de la dalle `LHD_FXX_0860_6265` révèle que la
classe Sol IGN contient des artefacts côtiers : points dans l'eau de l'Étang de
Berre, plage mélangée à des affleurements aquatiques. Ces erreurs propagent du
bruit dans le MNT et rendraient la détection archéologique peu fiable.

**Décision** : Ignorer la classe Sol IGN. Re-classifier le sol indépendamment
avec PDAL filtre CSF (Cloth Simulation Filter) via `src/lidar_arch/data/pipeline.py`.
PDAL utilisé via CLI subprocess (`pdal pipeline --stdin`) — le package PyPI `pdal`
nécessite une compilation CMake absente dans l'image de base.

**Pourquoi CSF et pas SMRF** :
- CSF préserve mieux les micro-reliefs archéologiques sur terrain accidenté
- SMRF plus adapté aux terrains plats uniformes (marais, plaines agricoles)
- Saint-Blaise = promontoire calcaire avec pentes → CSF plus approprié

**Paramètres retenus** :
| Paramètre | Valeur | Justification |
|-----------|--------|---------------|
| `threshold` | 0.1 m | Serré pour préserver structures < 50 cm (murets, fossés) |
| `window` | 10 m | Taille max non-sol : arbres garrigue, petits bâtiments |
| `resolution` | 0.5 m | Cohérent avec résolution MNT principale |
| `smooth` | True | Post-traitement pentes (paramètre PDAL 2.6 : `smooth`, pas `slope`) |

---

## 2026-06 — Version de la classification IGN des dalles téléchargées

**Constat** : Les 54 dalles (source : imagerie.esrifrance.fr) utilisent la spec IGN **pré-2024-09-09**.
La version actuelle du DC_LiDAR_HD_1-0.pdf (màj 2024-09-09) mentionne "suppression de la classe 65",
mais la classe 65 ("Points aberrants") est bien présente dans les données.

**Décision** : Conserver la classification telle quelle — les données sont valides, simplement classifiées
selon l'ancienne spec. Le dictionnaire `CLASSIFICATIONS` du projet reflète cette version.

**Référence spec actuelle** : `data/reference/lidar/DC_LiDAR_HD_1-0.pdf`

---

## 2026-04 — Périmètre v1 : Saint-Blaise uniquement

**Décision** : Le projet v1 se concentre sur Saint-Blaise (Saint-Mitre-les-Remparts, 13).
Miouvin et Abri Cornille = élargissements potentiels en v2.

**Pourquoi Saint-Blaise** :
- Sites bien documentés (remparts massifs ~6m hauteur = ground truth fiable)
- Couverture IGN LiDAR HD disponible (54 dalles téléchargées, 5.23 Go)

**Emprise du site — dalles IGN concernées** :
- `LHD_FXX_0860_6265` — partie centrale/nord (Ville basse, remparts archaïques et hellénistiques)
- `LHD_FXX_0860_6264` — partie sud (Tour I, Saillant sud, carrière principale)
- Emprise estimée : ~800m N-S × ~400m E-W (à affiner dans QGIS en Phase 1)

**Référence cartographique** :
- `data/reference/saint_blaise/plan_archeologique.jpg` — plan archéologique détaillé
- Source : Bulletin de Correspondance Hellénique — https://journals.openedition.org/bch/822
- Rôle : ground truth pour l'annotation des labels ML (table `sites` DuckDB)
- Structures massives → validation plus facile du pipeline avant micro-structures

**Pourquoi pas Miouvin en v1** :
- Murets en pierres sèches (~0.5m) → micro-structures, plus difficiles à valider
- Sera testé en v2 une fois le pipeline validé sur Saint-Blaise

**Pourquoi pas Abri Cornille** :
- Abri sous roche, intrinsèquement peu adapté à la détection LiDAR aérienne

---

## 2026-04 — Approche ML : raster avant nuage de points

**Décision** : Classification sur rasters MNT + dérivés (pas PointNet en v1).

**Pourquoi** :
- Plus simple (2D vs 3D)
- RandomForest/XGBoost suffisants pour valider le concept
- Moins gourmand en données annotées
- Littérature archéologique majoritairement sur rasters

**Évolution prévue** :
- Si résultats insuffisants → patches CNN sur rasters
- Si beaucoup de données → PointNet++ sur nuages de points

---

## 2026-04 — uv vs conda/venv

**Décision** : **uv** comme gestionnaire de dépendances.

**Pourquoi** :
- 10-100× plus rapide que pip
- Lockfile déterministe (`uv.lock`) → reproductibilité CI/CD
- Gère Python lui-même (pas besoin de pyenv séparé)
- Compatible `pyproject.toml` standard

**Conda écarté** : lourd, lent, orienté exploration data science.
**venv écarté** : pas de lockfile fiable natif.

---

## 2026-04 — Notebooks : exploration uniquement

**Décision** : notebooks pour la phase exploratoire initiale, jamais en prod.

**Pourquoi** :
- Non testables unitairement
- Versioning Git difficile (JSON avec outputs)
- Non réutilisables comme modules
- Dès qu'un traitement est validé → converti en `.py` dans `src/`

---

## 2026-04 — BentoML vs Seldon Core

**Décision** : **BentoML** pour le serving.

**Pourquoi** :
- Seldon Core : opérateur K8s et CRDs, lourd à opérer pour un seul modèle
- BentoML intégration native MLflow → packaging → API → container → K8s
- Couvre packaging, API et containerisation sans surcomplexité opérationnelle

---

## 2026-04 — CNN : ResNet18 + EfficientNet-B0

**Décision** : ResNet18 baseline, EfficientNet-B0 challenger.

**Pourquoi ResNet18 et pas ResNet50+** :
- Patches 64×64 simples (MNT, pente, TPI) → features peu complexes
- ResNet50+ = overfitting probable avec peu de données annotées
- ResNet18 (11M params) suffisant, entraînement rapide sur RTX 5070 Ti

**Pourquoi EfficientNet-B0** :
- Meilleur ratio performance/paramètres que ResNet18
- Weights ImageNet pré-entraînés disponibles via torchvision

---

## 2026-04 — Stack Python vs R

**Décision** : Python principal, R en lecture seule pour comprendre les papers.

**Pourquoi** :
- Python = écosystème de référence ML/MLOps (PyTorch, scikit-learn, MLflow)
- lidR (R) très utilisé en archéologie LiDAR mais pas nécessaire en production
- laspy + pdal couvrent les mêmes besoins en Python

---

## 2026-04 — Résolution MNT : multi-échelle (0.25m / 0.5m / 1m)

**Décision** : Générer le MNT à trois résolutions selon l'usage.

| Résolution | Usage |
|-----------|-------|
| **0.5m** | MNT principal pour la détection |
| **0.25m** | Micro-structures (zoom haute résolution) |
| **1m** | Contexte régional, vue d'ensemble |

**Pourquoi pas 1m seul** :
- IGN LiDAR HD ~10 pts/m² → résolution native ~0.3m exploitable
- À 1m, un muret de 0.5m devient 1 pixel → information perdue
- Fossés défensifs (1-3m), structures domestiques (2-4m) mal résolus à 1m

**Impact stockage** (1km² compressé GeoTIFF) :
- 1m → ~1M pixels
- 0.5m → ~4M pixels
- 0.25m → ~16M pixels

Reste gérable sur SSD 1To.