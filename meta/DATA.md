# Sources et conventions données

## IGN LiDAR HD

### Téléchargement
1. Créer un compte sur https://geoservices.ign.fr
2. Carte de couverture : https://macarte.ign.fr/carte/mThSup/diffusionMNxLiDARHD
3. Cliquer sur la dalle souhaitée → lien de téléchargement
4. Format : `.copc.laz` (nuages classés) ou `.laz` (bruts)

### Nommage des dalles
`LHD_FXX_XXXX_XXXX_PTS_C_LAMB93_IGN69.copc.laz`
- `PTS_C` = nuage classé
- `PTS_B` = nuage brut
- Coordonnées en Lambert 93 (km)

### Zone Saint-Blaise
Coordonnées réelles (Lambert 93) — 55 dalles (54 d'origine + `0857_6263`, ajoutée en 2026-11), 5.31 Go :
- X : 857 000 - 866 000
- Y : 6 262 000 - 6 267 000

Dalles couvrant le site archéologique principal :
- `LHD_FXX_0860_6265` — Ville basse, remparts nord
- `LHD_FXX_0860_6264` — Tour I, Saillant sud, carrières
→ Emprise estimée ~800m N-S × ~400m E-W (à affiner QGIS Phase 1)

### Dates
- Période de vol (heure GPS des points, 54 dalles d'origine) : **2021-06-13 → 2022-09-01** ; `0857_6263` : 2021-06-13 → 2021-07-10 (métadonnées IGN, même mission `21LHD7OQ`)
- Création des fichiers COPC (en-tête LAS) : 2023-07-21 (54 dalles d'origine) ; 2025-07-28 (`0857_6263`)
- 15 mois d'écart → probablement plusieurs missions : la date de vol diffère selon les dalles

### Éditions
- 54 dalles d'origine : nom `…_PTS_C_…`, fichiers créés par PDAL 2.5.2, classification pré-2024-09 (voir DECISIONS.md). L'ancien stockage OVH (`download.py`) répond 401 depuis 2026-11 → seule source : `dvc pull`
- `0857_6263` (oubliée dans la liste d'origine, ajoutée le 2026-11-29) : édition Géoplateforme **2025-03-12**, seule encore diffusée — nom `…_PTS_…` (sans `C`), fichier créé par PDAL 2.8.2, classification `IGN_AUTO_V5` ; 15 267 225 points, 79 199 757 octets, MD5 `995ccaa82edd2d5b5ce2b0be744b71bb`. Lien dans `download.py` (`GEOPF_EDITIONS`), trouvé par le WFS de la Géoplateforme (couche `IGNF_LIDAR-HD_METADONNEE:metadata`, champ `url_npl`)
- Même format pour toutes : LAS 1.4, format de point 6, précision 1 cm, COPC, Lambert 93 (RGF93 v1)
- Les 5 trous du coin nord-est de la grille (`0863_6267`, `0864_6267`, `0865_6267`, `0866_6266`, `0866_6267`) ne sont pas téléchargés : dalles presque vides (80 000 à 140 000 points chacune, contre 15 à 24 millions sur terre), sur l'étang de Berre

### Espace disque estimé
- 55 dalles .laz compressées : 5.31 Go (téléchargées)
- Après décompression + MNT multi-résolution : ~30 Go (local uniquement)

### Stratégie DVC remote (Google Drive 15 Go gratuit)
Seules les données **non-reproductibles** sont pushées sur Drive :

| Données | DVC remote | Raison |
|---|---|---|
| `data/raw/lidar/` (5.31 Go) | ✅ pushé | Non reproductible sans re-télécharger IGN |
| `data/annotations/` (labels ML) | ✅ pushé | Travail manuel, non reproductible |
| `data/processed/` (MNT, features) | ❌ local | Régénérable via `dvc repro` depuis raw (étapes dans `dvc.yaml`) |
| `data/processed/patches/` (CNN) | ❌ local | Régénérable depuis processed |

→ 15 Go Drive suffisant pour ce projet. Un collaborateur fait `dvc pull` (raw) puis `dvc repro` (pipeline) pour regénérer les données processed localement.

### Accès au remote DVC selon le profil

| Profil | Accès Drive | Procédure |
|---|---|---|
| Exécuter / tester (lecture seule) | Dossier public "lecture" | `dvc pull` sans auth |
| Contributeur (push données) | Invitation Drive "Éditeur" | OAuth personnel + credentials DVC |
| Propriétaire | Accès complet | OAuth + `gdrive_client_id/secret` dans `.dvc/config.local` (voir ci-dessous) |

**Configurer l'accès propriétaire** (dans le container) — sans ces réglages, DVC utilise son application OAuth par défaut, que Google bloque (« Cette application est bloquée ») :
```bash
dvc remote modify --local gdrive gdrive_client_id 'ID_CLIENT'
dvc remote modify --local gdrive gdrive_client_secret 'CODE_SECRET'
dvc remote modify --local gdrive gdrive_user_credentials_file .dvc/tmp/gdrive-user-credentials.json
```
- ID client et code secret : console Google Cloud → API et services → Identifiants → client OAuth « Application de bureau »
- `--local` écrit dans `.dvc/config.local` et le jeton va dans `.dvc/tmp/` : tous deux ignorés par Git, dans le dossier monté depuis WSL → conservés quand le container est reconstruit (le home du container, lui, est perdu)
- Application en mode « Test » : le jeton expire au bout de 7 jours, `dvc push` rouvre alors la connexion dans le navigateur

**Rendre le dossier public (lecture)** : Drive → dossier `lidar/` → Partager → "Tout le monde avec le lien" → Lecteur.

---

## Données archéologiques de référence

### Saint-Blaise — Plan archéologique
- Fichier : `data/reference/saint_blaise/plan_archeologique.jpg`
- Source : Bulletin de Correspondance Hellénique — https://journals.openedition.org/bch/822
- Contenu : remparts (archaïque, hellénistique, tardo-antique, médiéval), ville basse, ville haute, structures par période
- Rôle : ground truth pour annotation des labels ML
- Géométrie : orienté au nord, barre d'échelle 50 m, courbes de niveau cotées ; **non géoréférencé** (le `.aux.xml` ne contient que des métadonnées EXIF/XMP)

### Saint-Blaise — Plan de visite (dépliant 2012)
- Fichier : `data/reference/saint_blaise/depliant_visite_2012.pdf` (ignoré par Git : photos et maquette sous droits — Communauté d'Agglomération du Pays de Martigues, conception ville de Martigues)
- Contenu : plan de visite (p. 3) avec 20 points numérotés et légendés (p. 4 : portes, poternes, église paléochrétienne, puits-citerne, tombes rupestres, voie à ornières, carrières, silos, mur d'enceinte de Castelveyre daté de 1231), courbes de niveau, repères modernes (D51, piste DFCI, bergerie Graille, ancien canal de Martigues, clôture) ; **nord vers la gauche**
- Chiffres de contrôle (texte) : habitat dans un triangle de 5,5 ha ; rempart grec en ligne brisée de plus de 400 m (3 tours, 3 saillants, 11 courtines larges de 2 à 3 m) ; habitat dégagé sur ~7 000 m² ; classé Monument historique depuis 1943
- Bibliographie citée : Bouloumié 1984 (*Histoire et Archéologie, Les dossiers* n° 84) ; Trément 1999, *Archéologie d'un paysage. Les étangs de Saint-Blaise* (DAF n° 74) ; Chausserie-Laprée 2005, *Martigues, terre gauloise* (Errance)
- Rôle : points et attributs (nom, période) pour la table `sites`, structures hors enceinte ; chiffres de contrôle du géoréférencement

### Saint-Blaise — Gallia 2026 (S. Duval, tour méridionale)
- Référence : Duval S., « La tour méridionale de la fortification hellénistique de Saint-Blaise à Saint-Mitre-les-Remparts (Bouches-du-Rhône) », *Gallia* 83, 2026, p. 127-163 — https://doi.org/10.4000/16rey (article : https://journals.openedition.org/gallia/10024)
- Droits, tels qu'affichés : « Le texte seul est utilisable sous licence CC BY-SA 4.0. Les autres éléments (illustrations, fichiers annexes importés) sont susceptibles d'être soumis à des autorisations d'usage spécifiques. » → fichiers ignorés par Git (sauf nos `.points`)
- Fichiers (`data/reference/saint_blaise/`), originaux à télécharger depuis un navigateur (le site filtre les robots) :
  - `La tour méridionale de Saint-Blaise.pdf` : impression de la page web (figures en vignettes de 480 px de large)
  - `gallia_2026_duval_fig1_plan_site.jpg` — **Fig. 1, plan du site** (topographie OPSIA ; DAO S. Duval, ville de Martigues), 1082 × 1389 px : https://journals.openedition.org/gallia/docannexe/image/10024/img-1.jpg
  - `gallia_2026_duval_tour_meridionale.jpg` — **Fig. 2, plan de la tour méridionale** (« tour sud » sur la Fig. 1 ; topographie V. Canut, relevé et DAO S. Duval), 1105 × 1264 px : https://journals.openedition.org/gallia/docannexe/image/10024/img-2.jpg
- Fig. 1 : nord en haut, barre d'échelle 50 m, courbes de niveau, **pas de grille de coordonnées** ; remparts par période (primitif, hellénistique, tardo-antique), tours I et II, tour méridionale, porte principale, poternes, voie à ornières, zones d'extraction de blocs, carrière, fronts de taille, nécropole rupestre tardo-antique, village médiéval de Castelveyre, bergerie, sources → **plan principal à géoréférencer** (plus récent et plus complet que le plan du BCH)
- Fig. 2 : échelle 5 m ; longueurs des faces de la tour méridionale : C 14,90 m, D 10,65 m, E 10,35 m, F 10,50 m
- Chiffres de contrôle (texte) : enceinte de « près de 5 ha » (dépliant 2012 : 5,5 ha) ; muraille hellénistique « longue de plus de 450 m » (dépliant et résumé anglais : plus de 400 m)
- Chronologie (texte) : première muraille dès la fin du VIIe s. av. J.-C. ; réfection hellénistique (rempart « de type grec ») ; castrum de Castelveyre du XIe au XIVe s., à l'extrémité nord du relief (Chausserie-Laprée *et al.* dir. 2024)
- Rôle : géoréférencement du site (Fig. 1), contrôle fin (Fig. 2), emprises et périodes pour la table `sites`

### Patriarche (Ministère Culture)
Base nationale des sites archéologiques — accès chercheurs.
Alternative publique : https://data.culture.gouv.fr

### Géoportail IGN
Couche "Patrimoine culturel" — sites classés visibles.

### OpenStreetMap
Tag `historic=archaeological_site` — données contributives.

---

## Conventions stockage local

- `data/reference/` : **documents** de référence (spécifications IGN, plans du site) et notre travail dessus (points de calage `.points`) — versionnés dans Git, sauf documents sous droits (ignorés un par un dans `.gitignore`)
- `data/external/` : **jeux de données** publics retéléchargeables par une commande (édition ou date d'extraction notée ci-dessous) — ignorés par Git

```
data/
├── raw/
│   └── lidar/
│       └── saint_blaise/    ← dalles .laz originales (DVC)
├── reference/
│   ├── lidar/               ← spécifications IGN LiDAR HD (Git)
│   └── saint_blaise/        ← plan du BCH + points de calage (Git) ; dépliant 2012, Gallia 2026 (ignorés, droits)
├── external/
│   ├── ac1/                 ← emprises des Monuments historiques (servitudes AC1), extraites le 2026-11-29 (non versionné)
│   ├── bdtopo/              ← BD TOPO 2023-03-15, D013 (non versionné, voir « Données externes »)
│   └── merimee/             ← export Mérimée 2026-11-26 + points Lambert 93 dérivés (non versionné)
├── processed/
│   ├── dtm/                 ← MNT .tif 0.5m par dalle + mosaïque .vrt (non versionné)
│   ├── masque_bati/         ← masque d'exclusion bâti .tif (uint8, grille du MNT) + .vrt (non versionné)
│   ├── features/            ← rasters dérivés (pente, TPI...)
│   └── patches/             ← patches 64x64 pour CNN
└── annotations/
    ├── positive/             ← zones archéologiques confirmées
    └── negative/             ← zones sans structures
```

## Données externes

Données publiques retéléchargeables, non versionnées (`data/external/`, ignoré par Git).
Règle : prendre l'édition **la plus proche après la fin du vol LiDAR** (cohérence de date).

### BD TOPO (IGN) — masque bâti et couche de protection
- Édition retenue : **v3.3 du 2023-03-15** (première après le 2022-09-01), département 13, GeoPackage Lambert 93
- Téléchargement (343 Mo, archive `.7z`, MD5 annoncé `798a721f3e59f15f59d6a2fdc0c0c63d`) :
  ```bash
  mkdir -p data/external/bdtopo && cd data/external/bdtopo
  curl -LO https://data.geopf.fr/telechargement/download/BDTOPO/BDTOPO_3-3_TOUSTHEMES_GPKG_LAMB93_D013_2023-03-15/BDTOPO_3-3_TOUSTHEMES_GPKG_LAMB93_D013_2023-03-15.7z
  ```
  puis extraire (7-Zip sous Windows) dans `data/external/bdtopo/`
- Autres éditions : https://data.geopf.fr/telechargement/resource/BDTOPO?zone=D013&format=GPKG
- Inventaire sur l'emprise : `uv run python explore/02_bdtopo_inventaire.py`

### Monuments historiques (Ministère de la Culture, base Mérimée)
- https://www.data.gouv.fr/datasets/immeubles-proteges-au-titre-des-monuments-historiques-2
- Points uniquement (pas d'emprise), certains sans coordonnées : liste à contrôler, pas un masque
- Export utilisé : `data/external/merimee/merimee_2026-11-26.csv` (non versionné), lien de la ressource donné par l'API data.gouv.fr :
  ```bash
  curl -f -o data/external/merimee/merimee_2026-11-26.csv \
    https://ministere-culture.s3.sbg.io.cloud.ovh.net/POP/merimee.csv
  ```
  MD5 `ff4de08728cf18f125619f694787d02c`, 100 222 717 octets, Licence Ouverte 2.0. Le fichier est **remplacé à chaque mise à jour** de la base : un nouveau téléchargement donnera un autre MD5 (date de l'export dans le nom, constante `MERIMEE_CSV`)
- Format : séparateur `|`, 78 colonnes, 46 785 notices (2 278 sans coordonnées) ; coordonnées `lat,lon` WGS84 dans `coordonnees_au_format_WGS84`, code INSEE dans `COG_Insee_lors_de_la_protection` (plusieurs codes séparés par `;` pour les monuments à cheval sur des communes)
- Analyse : `explore/03_merimee.py` (rapport `explore/reports/merimee.txt`, points Lambert 93 pour QGIS dans `data/external/merimee/merimee_emprise_l93.gpkg`)

### Emprises des Monuments historiques (servitudes AC1, Géoportail de l'urbanisme)
- Servitude d'utilité publique AC1 = protection d'un Monument historique. Son **générateur** est la géométrie du monument lui-même (l'assiette, périmètre de 500 m, n'est pas utilisée)
- Accès : API Carto IGN, module GPU — `https://apicarto.ign.fr/api/gpu/generateur-sup-s` (surfaces ; `-l` lignes, `-p` points), paramètre `geom` (GeoJSON WGS84)
- Lien avec Mérimée : le nom du générateur contient l'identifiant agrégé de la notice (`Identifiant_Agregee`, ex. `I0XDOM` pour l'enceinte de Saint-Mitre)
- Extraction : `PYTHONPATH=src python3 explore/04_ac1.py > explore/reports/ac1.txt` (ou `uv run python …` dans le container) → `data/external/ac1/ac1_generateurs_emprise.geojson` (WGS84), date d'extraction dans chaque objet (`extrait_le`)
- Service consulté en direct, sans édition datée : les 9 générateurs de l'emprise sont numérisés depuis le RGE, source datée 2018-01-01 (`datesrcgen`) — antérieure au vol, sans conséquence pour des monuments
- Conditions de réutilisation : non vérifiées

## Système de coordonnées
- **Stockage** : Lambert 93 (EPSG:2154) — système natif IGN
- **Visualisation** : WGS84 (EPSG:4326) pour affichage web
- Conversion avec `pyproj` ou `rasterio`