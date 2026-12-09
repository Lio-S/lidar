# Sources et conventions données

Liens vérifiés le 2026-12-08 (réponse HTTP 200), sauf mention « à vérifier ».

## Sources

| Source | Lien | Licence | Édition / date | Usage | Statut |
|--------|------|---------|----------------|-------|--------|
| Nuages de points LiDAR HD (IGN) | https://cartes.gouv.fr/telechargement/IGNF_NUAGES-DE-POINTS-LIDAR-HD | Licence Ouverte 2.0 | 2023 ; 2025-03-12 (`0857_6263`) | MNT | utilisée |
| Descriptif de contenu LiDAR HD | https://data.geopf.fr/annexes/ressources/documentation/DC_LiDAR_HD_1-0.pdf | — | mis à jour 2024-09-09 | classes | utilisée (copie `data/reference/lidar/`) |
| MNT LiDAR HD 50 cm | https://cartes.gouv.fr/telechargement/IGNF_MNT-LIDAR-HD | Licence Ouverte 2.0 | — | passage au département | v2 |
| Ombrage MNT LiDAR HD (WMTS) | couche `IGNF_LIDAR-HD_MNT_ELEVATION.ELEVATIONGRIDCOVERAGE.SHADOW` ; doc https://cartes.gouv.fr/aide/fr/guides-utilisateur/utiliser-les-services-de-la-geoplateforme/diffusion/ | à vérifier | — | vitrine (alternative à l'ombrage tiré du MNT) | accès sans clé à vérifier |
| Photos aériennes historiques (WMTS) | https://data.geopf.fr/annexes/ressources/wmts/orthohisto.xml (`ORTHOIMAGERY.ORTHOPHOTOS.1950-1965`, `.1965-1980`, `.1980-1995`…) | à vérifier | par millésime | relecture | v2 ; **1950–1965 ne couvre pas Saint-Blaise** → repli par millésime |
| Remonter le temps (clichés, carte d'État-Major) | https://remonterletemps.ign.fr/ | — | — | relecture | consultation |
| BD TOPO | https://data.geopf.fr/telechargement/resource/BDTOPO?zone=D013&format=GPKG ; `construction_lineaire` : https://bdtopoexplorer.ign.fr/construction_lineaire | Licence Ouverte 2.0 | v3.3, 2023-03-15 | masque bâti, tri, outil agent | utilisée |
| Monuments historiques (Mérimée) | https://www.data.gouv.fr/datasets/immeubles-proteges-au-titre-des-monuments-historiques-2 | Licence Ouverte 2.0 | export 2026-11-26 | `sites`, corpus RAG, outil agent | utilisée |
| Servitudes AC1 (API Carto, module GPU) | `https://apicarto.ign.fr/api/gpu/generateur-sup-s` | non vérifiée | extraites 2026-11-29 | emprises des monuments | utilisée |
| ArkeOpen | https://arkeopen.org | propre à chaque base | export S1 | attributs de `sites` (périodes, types, bibliographie) | prévue (S1) |
| POP (plateforme ouverte du patrimoine) | https://pop.culture.gouv.fr | — | — | positionnement de la vitrine | consultation |
| ZPPA | DRAC PACA : https://www.culture.gouv.fr/regions/drac-provence-alpes-cote-d-azur/politique-et-actions-culturelles/archeologie/zones-de-presomption-de-prescription-archeologique ; Atlas des patrimoines http://atlas.patrimoines.culture.fr (à vérifier : 503) | à vérifier | — | outil agent | v2 |
| PACTOLS (Frantiq) | https://pactols.frantiq.fr | à vérifier | — | normalisation des périodes | prévue (S1–S2) |
| PeriodO | https://perio.do | à vérifier | — | définitions de périodes sourcées | prévue |
| Nakala (Huma-Num) | https://nakala.fr ; API : https://api.nakala.fr/doc | propre à chaque dépôt | — | corpus RAG | v2 |
| Wikipédia | — | CC BY-SA 4.0 | date de consultation par page | corpus RAG | prévue (S1) |
| *Gallia* 2026 (S. Duval, tour méridionale) | https://doi.org/10.4000/16rey | texte CC BY-SA 4.0 ; illustrations sous droits | 2026 | `sites`, corpus RAG (texte) | utilisée |
| Plan du BCH | https://journals.openedition.org/bch/822 | **à vérifier** (page derrière un filtre anti-robots) | — | `sites` : identification et datation des remparts | utilisée |
| Dépliant de visite 2012 | — | sous droits (CA du Pays de Martigues) | 2012 | `sites`, chiffres de contrôle | utilisée, hors Git |
| Aire funéraire d'Ugium (PUP, OpenEdition Books) | https://books.openedition.org/pup/68643 (à vérifier : filtre anti-robots) | à vérifier | 2023 | corpus RAG | candidate |
| Revue Piermattei et al. 2026 (photos aériennes historiques) | https://doi.org/10.1109/MGRS.2025.3645144 (à vérifier : IEEE répond 202 aux scripts) | données GPL-3.0 | 2026 | référence | référence |
| Patriarche | — | — | — | — | **écartée** (non ouverte) ; v2 via un partenaire |
| Cadastre napoléonien (AD 13) | à vérifier pour Saint-Mitre | — | — | relecture | v2 |

## LiDAR HD — dalles de Saint-Blaise

- **55 dalles** (5,31 Go), Lambert 93, X 857 000 – 866 000, Y 6 262 000 – 6 267 000. Les 5 trous
  du coin nord-est (`0863_6267`, `0864_6267`, `0865_6267`, `0866_6266`, `0866_6267`) sont sur
  l'étang de Berre (80 000 à 140 000 points chacune) et ne sont pas téléchargés.
- **Nommage** : `LHD_FXX_<xmin km>_<ymax km>_PTS_C_LAMB93_IGN69.copc.laz` (`PTS_C` = classé) ;
  `…_PTS_LAMB93…` (sans `C`) pour l'édition 2025.
- **Vol** (heure GPS des points) : 2021-06-13 → 2022-09-01 ; `0857_6263` : 2021-06-13 →
  2021-07-10 (même mission `21LHD7OQ`). Fichiers COPC créés le 2023-07-21 (54 dalles) et le
  2025-07-28 (`0857_6263`).
- **Éditions** : 54 dalles d'origine (PDAL 2.5.2, classification antérieure au 2024-09) ; l'ancien
  stockage OVH de `download.py` répond 401 → seule source : `dvc pull`. `0857_6263` : édition
  Géoplateforme 2025-03-12 (PDAL 2.8.2, `IGN_AUTO_V5`), 15 267 225 points, 79 199 757 octets,
  MD5 `995ccaa82edd2d5b5ce2b0be744b71bb`, lien dans `download.py` (`GEOPF_EDITIONS`) trouvé par
  le WFS Géoplateforme (couche `IGNF_LIDAR-HD_METADONNEE:metadata`, champ `url_npl`).
- Format commun : LAS 1.4, format de point 6, précision 1 cm, COPC, Lambert 93 (RGF93 v1).
- Espace disque local : ~30 Go après MNT et couches dérivées.

## Données externes (`data/external/`, non versionnées)

Règle : édition **la plus proche après la fin du vol** (2022-09-01).

**BD TOPO** v3.3 du 2023-03-15, département 13, GeoPackage (343 Mo, MD5 annoncé
`798a721f3e59f15f59d6a2fdc0c0c63d`), à extraire dans `data/external/bdtopo/` :
```bash
mkdir -p data/external/bdtopo && cd data/external/bdtopo
curl -LO https://data.geopf.fr/telechargement/download/BDTOPO/BDTOPO_3-3_TOUSTHEMES_GPKG_LAMB93_D013_2023-03-15/BDTOPO_3-3_TOUSTHEMES_GPKG_LAMB93_D013_2023-03-15.7z
```
Inventaire : `uv run python explore/02_bdtopo_inventaire.py`.

**Mérimée** : fichier remplacé à chaque mise à jour de la base (date d'export dans le nom,
constante `MERIMEE_CSV`) ; export utilisé : MD5 `ff4de08728cf18f125619f694787d02c`,
100 222 717 octets. Séparateur `|`, 78 colonnes, 46 785 notices (2 278 sans coordonnées) ;
`coordonnees_au_format_WGS84` (`lat,lon`), `COG_Insee_lors_de_la_protection` (codes séparés
par `;`). Analyse : `explore/03_merimee.py`.
```bash
curl -f -o data/external/merimee/merimee_2026-11-26.csv \
  https://ministere-culture.s3.sbg.io.cloud.ovh.net/POP/merimee.csv
```

**AC1** : le **générateur** de la servitude est la géométrie du monument (l'assiette de 500 m
n'est pas utilisée) ; son nom contient l'identifiant agrégé Mérimée (ex. `I0XDOM`). Variantes
`-l` (lignes) et `-p` (points), paramètre `geom` (GeoJSON WGS84). Extraction :
`uv run python explore/04_ac1.py > explore/reports/ac1.txt` →
`data/external/ac1/ac1_generateurs_emprise.geojson`, date dans chaque objet (`extrait_le`).

## Références de Saint-Blaise (`data/reference/saint_blaise/`)

- **Plan du BCH** (`plan_archeologique.jpg`) : remparts par période (archaïque VIIe–Ve s. av.
  J.-C., hellénistique IIe s. av. J.-C., tardo-antique Ve–VIIe s., médiéval IXe–XIVe s.), ville
  haute / basse ; nord en haut, barre de 50 m = 165 pixels (0,303 m par pixel), **non
  géoréférencé**. Licence à vérifier (voir tableau). Sert à identifier et dater le rempart de
  `sites_manuels.csv` ; la géométrie, elle, est lue sur le MNT.
- **Dépliant 2012** (ignoré par Git) : plan de visite, nord vers la gauche, 20 points légendés ;
  habitat de 5,5 ha, rempart grec de plus de 400 m, classé MH depuis 1943. Bibliographie
  citée : Bouloumié 1984 ; Trément 1999 (DAF n° 74) ; Chausserie-Laprée 2005 (Errance).
- ***Gallia* 2026**, Duval S., « La tour méridionale de la fortification hellénistique de
  Saint-Blaise… », *Gallia* 83, p. 127-163 (article : https://journals.openedition.org/gallia/10024).
  Fichiers ignorés par Git sauf nos `.points`, originaux à télécharger depuis un navigateur :
  Fig. 1, plan du site (topographie OPSIA), **plan principal à géoréférencer** —
  https://journals.openedition.org/gallia/docannexe/image/10024/img-1.jpg ; Fig. 2, tour
  méridionale (faces C 14,90 m, D 10,65 m, E 10,35 m, F 10,50 m) —
  https://journals.openedition.org/gallia/docannexe/image/10024/img-2.jpg. Contrôles : enceinte
  de près de 5 ha, muraille hellénistique de plus de 450 m. Chronologie : première muraille fin
  VIIe s. av. J.-C., réfection hellénistique, castrum de Castelveyre XIe–XIVe s.
- **`sites_manuels.csv`** : sites absents de Mérimée, une ligne par site (colonnes de la table
  `sites`, géométrie en WKT Lambert 93, sources de la période et de la géométrie) ; contrôlé par
  `tests/test_sites.py`. Aujourd'hui : rempart hellénistique (`DECISIONS.md`, « Table `sites`
  minimale »).
- **`arkeopen_correspondance.csv`** : identifiant ArkeOpen → identifiant `sites` (référence
  Mérimée ou `SB-…`), ou exclusion avec motif (`tests/test_arkeopen_correspondance.py`).

## ArkeOpen — source d'attributs

- Données ouvertes d'ArkeoGIS : chaque base a sa licence et son DOI, notés à l'export ; export
  brut de Saint-Blaise versionné par DVC.
- Positions **imprécises** (précision choisie par le contributeur, parfois un centroïde) et
  **doublons** (un même site dans plusieurs bases, une ligne par période ou caractéristique).
- Seuls les attributs servent (périodes, types, bibliographie), via la table de
  correspondance. **Coordonnées ArkeOpen jamais utilisées** comme géométrie ni comme positifs.

## Corpus RAG

Textes sous **licence ouverte uniquement** (notices Mérimée, Wikipédia, articles en libre
accès, texte de *Gallia* 2026), licence et date notées par document. Jamais indexés : figures
*Gallia*, dépliant 2012, textes sous droits.

## Remotes DVC

| Remote | Contenu | Accès |
|--------|---------|-------|
| `gdrive` (public) | `data/raw/lidar/` (5,31 Go) | lecture pour tous, `dvc pull` sans compte |
| privé (S4) | annotations, labels de relecture, table `detections`, cartes de score, modèles | propriétaire seulement |

Non poussé, régénérable par `dvc repro` : `data/processed/` (MNT, masque, couches RVT), base
DuckDB. Accès contributeur et OAuth : `README.md`, « Contribuer ».

## Ce qui ne va jamais sur GitHub (ni sur le Drive public)

- Secrets : clés API, `.env`, `.streamlit/secrets.toml`, `.dvc/config.local`, état Terraform.
- Labels de relecture, table `detections`, cartes de score, comptes d'anomalies inconnues par
  dalle.
- Poids entraînés (autoencodeur, classifieur), artefacts MLflow.
- Textes sous droits (l'index RAG public ne contient que des textes sous licence libre),
  figures *Gallia*.
- Toute image d'anomalie inconnue, même sans coordonnées.

## Stockage local

```
data/
├── raw/lidar/saint_blaise/   ← dalles .copc.laz (DVC public)
├── reference/                ← spécifications IGN, plans, .points, correspondance ArkeOpen (Git, sauf documents sous droits)
├── external/                 ← BD TOPO, Mérimée, AC1 : retéléchargeables, édition notée ici
├── processed/                ← dtm/, masque_bati/, couches RVT (régénérables) ; scores/ (privé)
└── annotations/              ← labels de relecture (v2, DVC privé)
```

Coordonnées : stockage en Lambert 93 (EPSG:2154), affichage web en WGS84 (EPSG:4326),
conversion avec `pyproj` ou `rasterio`.
