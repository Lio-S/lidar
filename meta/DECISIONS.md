# Décisions techniques

Les entrées dépassées sont condensées et renvoient à celle qui les remplace.

## 2026-12 — Table `sites` minimale : 9 Monuments historiques et rempart hellénistique

**Décision** : la table `sites` est remplie par `python -m lidar_arch.db.sites` (idempotent, hors DVC comme `dalles`) depuis les emprises AC1, l'export Mérimée et un fichier versionné, `data/reference/saint_blaise/sites_manuels.csv`.
- **id texte** : référence Mérimée (`PA00081436`) ou `SB-…` pour les sites ajoutés à la main ; `detections.site_id` suit. Remplace l'entier interne : la référence Mérimée est stable et se lit telle quelle dans les réponses de l'agent et dans `arkeopen_correspondance.csv`.
- **Période** : `debut` / `fin` en années (négatives avant J.-C., sans année 0), `periode_texte` (texte de la source) et `periode_source`. Mérimée ne donne que des siècles de construction (`11e s.;12e s.;Moyen Age`) : seuls les siècles sont convertis, les mots de période attendent PACTOLS (S2). Pour l'oppidum, Mérimée donne « 4e s.;5e s. » (parties protégées en 1943), pas la durée d'occupation : la chronologie complète vient du corpus RAG. Remplace `epoque`.
- **Géométrie** : WKT Lambert 93, distances calculées par shapely (`sites_proches`). Pas d'extension DuckDB `spatial` pour une dizaine de sites : rien à télécharger, CI hors ligne.
- **Rempart hellénistique** (`SB-REMPART-HELLENISTIQUE`) : tracé sur l'ombrage multidirectionnel du MNT 0,5 m, du saillant sud à l'extrémité nord, et identifié et daté (IIe s. av. J.-C.) par la légende du plan du BCH. Le plan seul ne suffit pas : un calage global sur quatre repères (chapelle Saint-Blaise, ruine voisine, bergerie) laisse 10 à 40 m d'écart sur le rempart, qui se lit nettement sur le MNT. 444 m tracés (*Gallia* 2026 : plus de 450 m ; dépliant : plus de 400 m), décrochements et tours simplifiés ; confiance `moyenne`. Géoréférencement des plans : toujours en S4.
- **`visible_mnt`** reste vide jusqu'au contrôle de S4.

---

## 2026-12 — Recentrage : détection non supervisée, agent sur les sites connus

**Constat** : le plan précédent (ML supervisé puis CNN et PointNet++, démo Gradio sur Hugging Face Spaces) reposait sur trop peu d'exemples, tous pris sur un site fouillé depuis 1935 ; les Spaces Gradio/Docker sont devenus payants ; Prefect, BentoML et Evidently n'avaient pas d'usage réel à cette échelle.

**Objectif** : révéler les traces anciennes du relief (jusqu'au XIXe siècle inclus) à partir du LiDAR HD de l'IGN, et estimer pour chacune la probabilité qu'elle soit historique.
- **Professionnels** : détection d'anomalies, tri connu / cartographié IGN / moderne / inconnu, classifieur calibré P(historique), relecture qui produit des labels.
- **Grand public** : un agent (LangGraph + RAG) explique les sites connus — nature, période, sources. Aucune anomalie inconnue publiée.
- **v1** : les 55 dalles de Saint-Blaise, gel fin janvier 2027, sans coût d'infrastructure. Côté professionnels, la v1 livre la détection et le tri ; P(historique) et la relecture arrivent en v2.

**Décisions** :
1. **Abandon du ML supervisé mono-site** (CNN ResNet/EfficientNet, PointNet++) : trop peu d'exemples, tous sur un site fouillé depuis 1935 (ruines dégagées → biais). Remplacé par une détection non supervisée suivie de P(historique).
2. **Méthodes** : v1 = (a) hasard, (b) relief local (MNT − MNT lissé), (c) **une seule** méthode entre Isolation Forest sur indicateurs RVT et autoencodeur convolutif (patches 64 × 64, multi-échelle 0,5 / 1 / 2 / 4 m). Autres méthodes et embeddings préentraînés (ImageNet / DINOv2) : v2. Entrées : couches RVT indépendantes de l'éclairage (SVF, openness, relief local, pente), **jamais d'ombrage** (biais directionnel).
3. **Tri des anomalies** : connue (`sites`, Mérimée, AC1) / cartographiée IGN (BD TOPO `construction_lineaire`) / moderne / inconnue.
4. **P(historique)** (v2 : il faut des labels de relecture) : classifieur calibré. Positifs = sites connus + relecture `anthropique_ancien` ; négatifs = relecture `naturel` / `artefact_mnt` / `anthropique_recent` + éléments modernes BD TOPO. Variable « distance aux sites connus » **exclue** (elle mesure l'intensité des recherches passées). Validation par blocs spatiaux.
5. **Périmètre chronologique** : jusqu'au XIXe siècle inclus (restanques, charbonnières, bories). Remplace « avant 1800 ».
6. **Évaluation** : v1 = gain de Kvamme, qui compare les méthodes sans relecture. Précision@k sur un lot commun relu en aveugle, kappa sur 50 doubles relectures, taux de confirmation terrain : v2 (`THEORY.md` §5).
7. **Agent** : LangGraph + API Mistral (plan gratuit « Experiment », entraînement désactivé dans Admin Console → Privacy). Comparaison avec un LLM local (Ollama) : optionnelle en S3, sinon v2. RAG dans DuckDB (`fts` + `vss` + spatial). Périodes normalisées avec PACTOLS en intervalles [début, fin], chaque borne avec sa source.
8. **Vitrine publique** : Streamlit Community Cloud. Sites connus uniquement, LLM par API.
9. **Outils retirés** : Prefect (`dvc repro` + LangGraph suffisent), BentoML (aucun modèle servi en ligne), Evidently (v2 : contrôle ponctuel avant un nouveau département), `terraform/gcs/` (supprimé), export vers HF Hub.
10. **Supervision locale** : Prometheus + Grafana (déployés sur minikube). En v1, un seul ajout : le job de scrape du processus agent (`prometheus_client`, S3), si le scrape depuis minikube marche sous WSL2 ; sinon traces MLflow seules. v2 : cAdvisor, `nvidia_gpu_exporter`, source PostgreSQL Grafana en lecture seule sur la base MLflow, tableaux Grafana. MLflow passe en 3.x : traçage LangGraph (`mlflow.langchain.autolog()`), `mlflow.genai.evaluate()`, métriques système par exécution.
11. **Modèle de menace** : ci-dessous.
12. **Stockage** : l'IGN sert d'archive. Au-delà de Saint-Blaise, traitement dalle par dalle sans conserver les données brutes. Deux remotes DVC : **public** (LiDAR brut) et **privé** (annotations, détections, modèles), créé avant la première sortie de détection (S4).
13. **v2** : voies (squelettisation + chemins de moindre coût) ; photogrammétrie sur clichés anciens ; prévision des vestiges enfouis (Patriarche via un partenaire) ; passage au département (MNT IGN 50 cm) ; 3D (iTowns). Liste complète : `ROADMAP.md`.
14. **Ordre de livraison** : agent sur sites connus (S1–S3), puis détection (S4–S5). L'agent ne dépend que des sites connus : une démo utilisable arrive plus tôt.
15. **Outils de l'agent exposés par un serveur MCP** (SDK Python `mcp`), consommés par LangGraph (`langchain-mcp-adapters`) : outils définis une seule fois, testables seuls.
16. **Vitrine = carte du relief cliquable + agent** : au clic, l'agent explique ce qui est connu autour du point, sources citées ; s'il n'y a rien de connu, il le dit sans spéculer. Positionnement : questions libres, sources citées et lecture du relief sous la végétation, ce que ne proposent pas les parcours rédigés (Archistoire des CAUE, base POP).

**Modèle de menace** :

> Données IGN publiques + code public + poids entraînés + paramètres = liste des candidats en une commande. Sont donc **privés** : labels de relecture, poids du classifieur P(historique) et de l'autoencodeur, table `detections`, cartes de score, comptes d'anomalies inconnues par dalle, artefacts MLflow. Le **code reste public** : l'étape non supervisée est reproductible par réentraînement, comme toute méthode publiée ; la valeur ajoutée sensible (tri à grande échelle et filtre « probablement ancien ») repose sur les labels privés. Les illustrations publiques se limitent aux sites connus et protégés : un extrait LiDAR d'anomalie inconnue, même sans coordonnées, est relocalisable par comparaison avec les données IGN.

Précédent : [ArkeoGIS](https://arkeogis.org) laisse chaque contributeur choisir la précision des localisations qu'il diffuse, à cause du risque de pillage ([ISTE OpenScience, 2019](https://www.openscience.fr/IMG/pdf/iste_numear19v3n1_5.pdf)). Même prudence ici : les positions d'ArkeOpen ne sont jamais utilisées (`DATA.md`), et l'agent refuse toute localisation d'anomalie inconnue.

---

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

**Décision** : dalle intégrée telle quelle, sous son nom IGN (`…_PTS_LAMB93…`, sans `C`), plutôt qu'un trou dans la grille. `GROUND_CLASSES = (2, 65)` reste valable : la classe 65 pèse moins de 0,03 % des points des voisines. MNT recalculé (55 dalles, 27 min) : `0857_6263` a 33,6 % de nodata (étang de l'Estomac, marais), comme sa voisine `0857_6264` (33,1 %). Raccords à contrôler (`explore/controle_qgis.md`, section 4).

**Conséquence** : `dvc pull` est la seule source des 54 dalles d'origine. Un téléchargement complet depuis l'IGN donnerait aujourd'hui l'édition 2025 de toutes les dalles — un autre jeu de données, à ne pas mélanger sans nouvelle vérification.

---

## 2026-11 — Périmètre chronologique v1 : avant 1800

Remplacée par « Recentrage » (décision 5 : jusqu'au XIXe siècle inclus). Conséquences conservées pour le masque : blockhaus (XXe s. probable) et arènes modernes de Fos → exclusion ; monuments → protection là où le MNT les montre.

---

## 2026-11 — Sécurité : vulnérabilité `diskcache` (CVE-2025-69872) acceptée, sans correctif disponible

**Constat** : alerte Dependabot n° 1 (modérée) — GHSA-w8v5-vhqr-4h9v / [CVE-2025-69872](https://nvd.nist.gov/vuln/detail/CVE-2025-69872) : `diskcache` sérialise en pickle ; qui peut écrire dans le dossier du cache obtient l'exécution de code quand l'application le relit (accès local, compte local requis). Toutes les versions sont touchées, la 5.6.3 (2023-08-31) est la dernière : **aucun correctif**. Dépendance transitive : `dvc[gdrive]` 3.67.1 → `dvc-data` 3.18.3 → `diskcache>=5.2.1`, cache dans `/var/tmp/dvc/` (dossier partagé entre utilisateurs).

**Décision** : risque accepté, alerte fermée (motif *tolerable risk*). L'exploitation suppose un autre compte local capable d'écrire dans `/var/tmp/dvc/` ; aucun contexte du projet n'en a (Dev Container mono-utilisateur, runner CI éphémère, DVC absent de WSL2).

**Quand réexaminer** : à chaque mise à jour de `dvc[gdrive]` (épinglé à 3.67.1), vérifier sur PyPI une version corrigée de `diskcache` ou une `dvc-data` qui s'en passe. Sur une machine à plusieurs comptes : `export DVC_SITE_CACHE_DIR="$HOME/.cache/dvc-site"`.

---

## 2026-11 — Masque bâti : sources externes datées et couche de protection des monuments

**Constat** (dalle `0857_6262`) : le masque « classe 6 + tampon 10 m » **efface un monument ancien et laisse passer du bâti moderne** — château de l'Hauture (2 754 points classe 6 dans un carré de 30 m) masqué, courts de tennis voisins (points sol) non masqués. Ses paramètres (fermeture 1 m, emprise minimale 10 m², tampon 10 m) ne s'appuyaient sur aucune source.

**Ce que disent les sources** :
- **Classification IGN** (descriptif de contenu) : châteaux, monuments et remparts en classe 6 ; ruines sans toit traitées comme des murs (classe 1) ; classe 67 « divers – bâtis » présente dans nos dalles (154 701 points sur 54 dalles, aucun autour du château).
- **Travaux comparables** : aucun ne dérive le masque de la seule classification, aucun ne publie de tampon. WODAN2.0 (Pays-Bas) déclasse les détections dans le bâti et les routes de la carte nationale **après** le modèle ; les tumulus de Galice masquent l'occupation du sol (Sentinel-2) **avant** (33 toits et 9 piscines restent parmi 324 faux positifs).
- **BD TOPO** : le thème Bâti contient aussi des **vestiges** (`construction_lineaire` « Ruines », « Mur » dont remparts) qu'un masque pris en bloc effacerait.

**Inventaires** (rapports dans `explore/reports/`) :
- **BD TOPO 2023-03-15** (`bdtopo_inventaire.txt`) : bâti moderne (9 910 bâtiments sur 9 924, 48 terrains de sport, 8 cimetières, 15 réservoirs) ; monuments avec emprise (chapelles, églises, tours de l'Hauture, 2 blockhaus sur `0858_6263`, arènes modernes de Fos ; 112 « Ruines » dont 30 sur l'oppidum, 3 « Mur/Rempart » à l'Hauture) ; l'oppidum n'y est qu'un **point fictif** → son étendue viendra de la table `sites`.
- **Mérimée, export 2026-11-26** (`merimee.txt`) : 23 notices dans les 5 communes, **9 dans l'emprise** — remparts de l'Hauture (classés 1937), oppidum (1943) et chapelle Saint-Blaise (1939), enceinte de Saint-Mitre (inscrite 1993, absente de la BD TOPO), églises, maison des consuls, chapelle Saint-Michel. Un point par notice, siècles partiels → datation par les plans du site.
- **AC1, extraites le 2026-11-29** (`ac1.txt`) : le générateur de la servitude est la géométrie du monument ; **9/9 emprises** (oppidum 26,4 ha, enceinte de Saint-Mitre 382 m², remparts de l'Hauture 887 m²). Service sans édition datée (source 2018-01-01) : exception à la règle « édition après le vol », sans conséquence pour des monuments.

**Contrôle QGIS** (`explore/controle_qgis.md`) :
- **Principe** : le MNT ne contient que le sol. Un monument sous un toit ou un mur pris dans des maisons n'y laisse qu'une interpolation → la protection se limite à ce que le MNT peut montrer (remparts libres, ruines sans toit, ressauts, terrasses, oppidum) ; le reste est traité comme le bâti et inscrit dans la table `sites`.
- **Hauture** : protection = bande AC1 le long du mur + tampon, pas l'intérieur (cimetière moderne).
- **Oppidum** : protection = polygone AC1 entier ; bord est (voie à ornières, nécropole) à vérifier avec la Fig. 1 *Gallia* géoréférencée.
- **Saint-Mitre** : seul un ressaut au pied du rempart (sud-est) est protégé ; l'enceinte entière va dans `sites`.
- **Murs non datés, routes, voie ferrée** : ni exclus ni protégés en v1, revus si l'analyse des erreurs le demande.

**Répartition retenue** :

| Couche ou source | Exclusion | Protection | Ni l'un ni l'autre (v1) | Reste à régler |
|---|---|---|---|---|
| `batiment` (BD TOPO + classe LiDAR 6) | Indifférenciée, Industriel/agricole/commercial, Serre, Tribune, Arène (Fos), Fort/blockhaus, Chapelle/Eglise **couvertes** | Chapelle/Eglise **en ruine**, Tour/donjon de l'Hauture | — | couvert ou en ruine : points classe 6 dans l'emprise |
| `construction_lineaire` | — | Ruines, Mur/Rempart (lignes + tampon) | Mur de pierres sèches, Mur de soutènement | revus d'après les erreurs |
| `terrain_de_sport`, `cimetiere`, `reservoir` | tout, dont le cimetière de l'Hauture | — | — | — |
| objets ponctuels fictifs | — | emprise de la table `sites` | — | — |
| Monuments historiques (AC1, 9/9) | couverts : églises Saint-Sauveur et Saint-Blaise, Notre-Dame de la Mer, maison des consuls | oppidum entier ; Hauture : bande du mur ; Saint-Mitre : ressaut sud-est ; chapelle Saint-Michel (ruines) | — | — |
| `troncon_de_route`, voie ferrée | — | — | tout | revus d'après les erreurs |

**Décision** :
- **Source externe autorisée si datée** : BD TOPO v3.3, édition 2023-03-15, première après la fin du vol (2022-09-01).
- **Deux couches** : exclusion = bâti moderne ; protection = monuments et vestiges connus (BD TOPO « Ruines » / « Rempart », emprises AC1, table `sites`), limitée à ce que le MNT montre. `masque_final = exclusion ET NON protection`.
- **Tampon** : valeur fixe documentée en v1 (S4) ; la calibration par la mesure (rugosité du MNT en fonction de la distance au bâti) passe en v2.

**Références** :
- IGN, *LiDAR HD – Descriptif de contenu* : https://data.geopf.fr/annexes/ressources/documentation/DC_LiDAR_HD_1-0.pdf
- IGN, *BD TOPO – construction linéaire* : https://bdtopoexplorer.ign.fr/construction_lineaire
- Verschoof-van der Vaart et al. (2020), *Combining Deep Learning and Location-Based Ranking for Large-Scale Archaeological Prospection of LiDAR Data from The Netherlands*, ISPRS IJGI
- Berganzo-Besga et al. (2021), *Hybrid MSRM-Based Deep Learning and Multitemporal Sentinel 2-Based Machine Learning Algorithm Detects Near 10k Archaeological Tumuli in North-Western Iberia*, Remote Sensing 13, 4181
- Zeynali, Mandanici, Bitelli (2025), *A Technical Note on AI-Driven Archaeological Object Detection in Airborne LiDAR Derivative Data*, Remote Sensing 17, 2733

---

## 2026-11 — Table `dalles` : schéma révisé, id stable, remplissage hors DVC

**Décision** : la table `dalles` est remplie par `python -m lidar_arch.db.dalles` depuis les dalles brutes et leur MNT.
- **id stable dérivé du nom** (`0860_6265` → `8606265`) : les références depuis `detections` survivent à une reconstruction de la base.
- **Chemins relatifs à la racine du projet** : le même fichier est `/home/…/lidar` sous WSL2 et `/workspaces/lidar` dans le container.
- **Supprimés** : `chemin_gcs`, `date_telechargement` (→ `date_maj`). **Ajoutés** : `code`, `z_min/z_max`, comptages par classe, `densite_sol`, `pct_nodata_mnt`. `statut` : `en_attente | telecharge | mnt_genere`.
- **Idempotent** (`INSERT … ON CONFLICT (id) DO UPDATE`), **hors DVC** : DVC supprime les sorties d'une étape avant de la relancer, ce qui effacerait `sites` et `detections`. Base locale régénérable (`.gitignore`). `duckdb` en dépendance principale.

---

## 2026-11 — Zones urbaines (Saint-Mitre) : MNT complet, masque bâti appliqué après le MNT

**Décision** :
- Le MNT de référence reste **complet** (aucun masque) : produit de référence réutilisable tel quel.
- Le **masque bâti** est appliqué ensuite : il définit la surface utile de l'évaluation (`THEORY.md` §5) et les détections dans le bâti moderne sont triées « moderne ». Sources et répartition : « Masque bâti : sources externes datées… ».

**Pourquoi** : le bâti moderne (murs de clôture, talus de routes, plateformes, terrasses, piscines) produit des micro-reliefs proches des structures anciennes → faux positifs massifs dans le village sans masque.

**Mise en œuvre** (`src/lidar_arch/data/building_mask.py`, étape `masque_bati` de `dvc.yaml`) : GeoTIFF `uint8` par dalle sur la grille du MNT (1 = exclu), mosaïque `.vrt`, marge lue sur les dalles voisines. Paramètres provisoires : fermeture 1 m, emprise minimale 10 m², tampon 10 m.

---

## 2026-11 — MNT de référence : interpolation TIN linéaire, dalle par dalle avec tampon

**Décision** : le MNT 0,5 m est interpolé par TIN linéaire (Delaunay, `scipy`) des points sol IGN (classes 2 + 65), dalle par dalle, puis assemblé en mosaïque `.vrt`. Code : `src/lidar_arch/data/dtm.py`, paramètres dans `constants.py`.

**Pourquoi TIN plutôt que binning + remplissage ou IDW (PDAL)** :
- Méthode de référence des MNT IGN (RGE ALTI) : résultat comparable aux produits officiels
- Interpolation exacte entre points mesurés → préserve les ruptures de pente (talus, remparts, fossés)
- Comble les trous sous végétation sans lissage arbitraire (`fillnodata`) ni « bulles » (IDW)
- Pas de binaire PDAL dans l'image : `scipy` + `rasterio`

| Paramètre | Valeur | Justification |
|-----------|--------|---------------|
| Résolution | 0,5 m | MNT de référence |
| Tampon dalles voisines | 20 m | Triangulation continue aux raccords ; lecture spatiale COPC |
| Décimation | moyenne par cellule de 0,5 m | 10-13 pts sol/m² → ~4 pts/m² : mémoire ÷ ~3, bruit réduit, sans perte à cette résolution |
| Arête max des triangles | 20 m | Plus long → nodata : supprime les triangles géants sur l'étang de Berre ; trous intérieurs < ~15 m comblés. Remplace un essai « distance au point le plus proche ≤ 10 m » (disques plats autour des points isolés sur l'eau) |
| Nodata | -9999 | Convention GDAL/QGIS |

**Mosaïque `.vrt`** plutôt qu'un GeoTIFF unique (~216 M pixels) : pas de duplication, ouvrable dans QGIS. Aperçus internes (÷2 à ÷16) dans chaque GeoTIFF, utilisés via le `.vrt`. Dalles déjà générées conservées (reprise, `--overwrite` pour forcer).

---

## 2026-11 — Dev Container non-root (utilisateur `ubuntu`, uid 1000)

**Constat** : en root, tout fichier créé dans le container (objets `.git`, `.venv`, caches) appartenait à `root` côté hôte ; un commit depuis WSL2 échouait (`insufficient permission for adding an object to repository database`).

**Décision** : session VS Code en `ubuntu` (uid 1000, même uid que l'utilisateur WSL2).
- `Dockerfile` (stage dev) : `/app/.venv` installé par `ubuntu` ; `ENTRYPOINT` [`docker/dev-entrypoint.sh`](../docker/dev-entrypoint.sh) en root, qui ajoute `ubuntu` au groupe du socket Docker monté (GID variable selon la machine).
- `devcontainer.json` : `"remoteUser": "ubuntu"`, `"overrideCommand": false` (sinon VS Code remplace l'`ENTRYPOINT`), `"init": true`.
- **Migration d'un ancien container** : volumes renommés `lidar-minikube-ubuntu` / `lidar-kube-ubuntu` (les anciens contenaient des chemins `/root/...`) ; reconstruire le container, puis `post-start.sh` redémarre minikube et réapplique les manifests (`kubectl apply`, idempotent).

---

## 2026-11 — MNT : référence 0,5 m en Phase 1, autres échelles dérivées ensuite

**Décision** : un seul MNT de référence à 0,5 m, validé dans QGIS avant tout indicateur (un défaut du MNT doit être repéré avant de calculer les couches RVT). Les échelles 1 / 2 / 4 m des patches en sont dérivées (Recentrage, décision 2). 0,25 m écarté : densité de points sol sous couvert souvent insuffisante.

---

## 2026-11 — Orchestration : Prefect au lieu d'Airflow

Remplacée par « Recentrage » (décision 9) : Prefect retiré, `dvc repro` orchestre la chaîne de données et LangGraph l'agent. Airflow restait écarté (serveur, base et scheduler dédiés, surdimensionné).

---

## 2026-07 — DVC remote : Google Drive au lieu de GCS ; Terraform gère GitHub

**Constat** : un compte GCP nécessite un moyen de paiement ; contrainte retenue : aucun coût d'infrastructure, projet reproductible sans compte payant.

**Décision** :
- **DVC remote** → Google Drive (`dvc[gdrive]`, 15 Go gratuits, OAuth). Second remote privé prévu (Recentrage, décision 12).
- **Terraform** → gère le dépôt GitHub (protection de `main` + secret DVC de la CI). La config GCS séparée (`terraform/gcs/`) est supprimée (Recentrage, décision 9).
- **CI → Drive** : compte de service `dvc-ci` (lecteur du dossier), clé JSON dans le secret `GDRIVE_CREDENTIALS_DATA` (le jeton OAuth utilisateur expire après 7 jours tant que l'app est en mode « Test »).

---

## 2026-07 — Démo : Hugging Face Spaces au lieu de GKE

Remplacée par « Recentrage » (décision 8) : vitrine sur Streamlit Community Cloud, les Spaces Gradio/Docker étant devenus payants. GKE restait écarté (coût après les crédits d'essai) ; PostGIS de production supprimé, DuckDB suffit.

---

## 2026-06 — CI : tests sur runner GitHub Actions, pas dans le container Docker

**Décision** : la CI exécute `ruff`, `mypy` et `pytest` sur le runner `ubuntu-24.04` (`uv sync --frozen`), puis construit l'image Docker séparément.

**Pourquoi** : build Docker trop lent à chaque push ; cache uv natif plus efficace ; tests sans dépendance aux libs système.

**Limite acceptée** : divergence possible entre libs système du runner et du container. Dès que les tests touchent GDAL ou laspy sur des données réelles, migrer vers `docker run pytest`.

---

## 2026-06 — Re-classification du sol (CSF), puis abandon : classification IGN conservée avec classe 65

**Constat** : le sol IGN contient des artefacts côtiers (points dans l'étang de Berre) ; un essai de re-classification PDAL CSF (seuil 0,1 m) donne un résultat similaire à IGN sol + classe 65, mais avec des trous à l'intérieur des terres (points sol légitimes rejetés).

**Décision** : classification IGN conservée, classe 65 comprise (salins de l'étang de Berre, activité humaine ancienne attestée). Artefacts côtiers traités par l'arête maximale du TIN. `pipeline.py` supprimé.

---

## 2026-06 — Version de la classification IGN des dalles téléchargées

**Constat** : les 54 dalles d'origine suivent la spécification IGN **antérieure au 2024-09-09** ; la classe 65, supprimée dans la version actuelle du descriptif, y est présente.

**Décision** : classification conservée telle quelle ; `CLASSIFICATIONS` reflète cette version. Référence : `data/reference/lidar/DC_LiDAR_HD_1-0.pdf`.

---

## 2026-04 — Périmètre v1 : Saint-Blaise uniquement

**Décision** : v1 limitée à Saint-Blaise (Saint-Mitre-les-Remparts, 13) : site bien documenté, remparts massifs (~6 m), couverture LiDAR HD disponible. Élargissement : passage au département en v2 (Recentrage, décision 13).

**Référence cartographique** : plan du BCH (`data/reference/saint_blaise/plan_archeologique.jpg`), complété par *Gallia* 2026 Fig. 1, plan principal à géoréférencer (`DATA.md`).

---

## 2026-04 — Approche ML : raster avant nuage de points

Remplacée par « Recentrage » (décision 1) : plus de classification supervisée ni de PointNet++ ; détection non supervisée sur les couches RVT dérivées du MNT.

---

## 2026-04 — uv vs conda/venv

**Décision** : **uv** comme gestionnaire de dépendances : 10-100× plus rapide que pip, lockfile déterministe (`uv.lock`), gère Python lui-même, compatible `pyproject.toml`. Conda écarté (lourd, lent) ; venv écarté (pas de lockfile natif).

---

## 2026-04 — Notebooks : exploration uniquement

**Décision** : notebooks et scripts `explore/` pour l'exploration, jamais en production : non testables, versioning difficile, non réutilisables. Un traitement validé est converti en `.py` dans `src/`.

---

## 2026-04 — BentoML vs Seldon Core

Remplacée par « Recentrage » (décision 9) : aucun modèle servi en ligne, BentoML retiré.

---

## 2026-04 — CNN : ResNet18 + EfficientNet-B0

Remplacée par « Recentrage » (décisions 1 et 2) : plus de classification supervisée ; un autoencodeur convolutif (ou Isolation Forest) en v1, embeddings préentraînés en v2.

---

## 2026-04 — Stack Python vs R

**Décision** : Python principal (PyTorch, scikit-learn, MLflow) ; R (lidR) seulement pour lire les articles.

---

## 2026-04 — Résolution MNT : multi-échelle (0,25 / 0,5 / 1 m)

Remplacée par « MNT : référence 0,5 m » (2026-11) puis « Recentrage » (décision 2 : patches multi-échelle 0,5 / 1 / 2 / 4 m).
