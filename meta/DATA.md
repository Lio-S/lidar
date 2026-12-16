# Sources et conventions données

Liens vérifiés le 2026-12-10 (réponse HTTP 200), sauf mention « à vérifier ». Un code 200 ne suffit
pas : OpenEdition répond 200 même quand son filtre anti-robots masque la page. Les sources
**citées dans la vitrine** ont leur registre, `data/reference/saint_blaise/sources.csv` (table
`sources`), où « vérifiée » veut dire contenu **et** licence lus.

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
| Servitudes AC1 (API Carto, module GPU) | `https://apicarto.ign.fr/api/gpu/generateur-sup-s` ; conditions : https://www.geoportail-urbanisme.gouv.fr/cgu/ | Licence Ouverte | extraites 2026-11-29 | emprises des monuments | utilisée |
| ArkeOpen (API GraphQL `https://arkeopen.org/gql/v1/graphql`) | https://arkeopen.org ; 6 bases dans l'emprise, DOI dans `sources.csv` (`arkeopen-…`) | par base : CC BY-NC 4.0, une en CC BY-NC-SA 4.0 | requête 2026-12-14 | attributs de `sites` (périodes, types, bibliographie) | utilisée |
| POP, base Mémoire (photographies des Monuments historiques) | https://pop.culture.gouv.fr | notices Licence Ouverte 2.0 ; photographies sous droits | extraites 2026-12-10 | `images` (métadonnées et lien) | utilisée |
| Wikimedia Commons | https://commons.wikimedia.org/wiki/Category:Oppidum_de_Saint-Blaise ; images des 13 pages Wikipédia du corpus | par image : CC BY 2.0 ou 4.0, CC BY-SA 3.0 ou 4.0, domaine public | extraites 2026-12-10 et 2026-12-14 | `images` (affichables avec auteur et licence) | utilisée |
| POP, base Joconde (collections des musées de France) | https://pop.culture.gouv.fr ; plaque de Carle Naudot : https://pop.culture.gouv.fr/notice/joconde/M0903000872 | notices Licence Ouverte 2.0 ; images : demande au musée | 2026-12-14 | `images` (lien seulement) | utilisée |
| MyProvence (Provence Tourisme) | https://www.myprovence.fr/article/visite-saint-blaise | reproduction interdite | 2026-12-10 | `images` (lien seulement) | utilisée |
| ZPPA | DRAC PACA : https://www.culture.gouv.fr/regions/drac-provence-alpes-cote-d-azur/politique-et-actions-culturelles/archeologie/zones-de-presomption-de-prescription-archeologique ; Atlas des patrimoines http://atlas.patrimoines.culture.fr (à vérifier : 503) | à vérifier | — | outil agent | v2 |
| PACTOLS (Frantiq) | https://pactols.frantiq.fr | à vérifier | — | normalisation des périodes | prévue (S1–S2) |
| PeriodO | https://perio.do | à vérifier | — | définitions de périodes sourcées | prévue |
| Nakala : annexe de l'article de *Gallia* 2026 (six planches de la tour méridionale) | https://doi.org/10.34847/nkl.b00bl53w | CC BY-SA 4.0 | 2026-09-15 | `images` (affichables) | utilisée |
| Nakala (Huma-Num), autres dépôts | https://nakala.fr ; API : https://api.nakala.fr/doc ; habitats de hauteur de Provence (L. Bernard, CC BY 4.0) : https://doi.org/10.34847/nkl.d4b0l808 | propre à chaque dépôt | — | attributs de `sites`, corpus RAG | v2 |
| Wikipédia (13 pages) | https://fr.wikipedia.org ; lien permanent de chaque page (`oldid`) dans `sources.csv` | CC BY-SA 4.0 | versions de 2020 à 2026, vérifiées 2026-12-14 | corpus RAG | utilisée |
| *Gallia* 2026 (S. Duval, tour méridionale) | https://doi.org/10.4000/16rey | texte CC BY-SA 4.0 ; illustrations sous droits | 2026 | `sites`, corpus RAG (texte) | utilisée |
| Bessac 1980, Fig. 2 (plan du rempart, d'après H. Rolland) | https://www.persee.fr/doc/dam_0184-1068_1980_num_3_1_898 | CC BY-NC-SA 3.0 | 1980 | `sites` : identification des voies à ornières | utilisée |
| Arcelin 1984, Fig. 1 (plan photogrammétrique de l'oppidum, 1978) | https://www.persee.fr/doc/ran_0557-7705_1984_num_17_1_1244 | CC BY-NC-SA 3.0 | 1984 | `sites` : peut remplacer le plan du BCH pour le rempart et Castelveyre | candidate |
| BD ORTHO (IGN) | https://www.data.gouv.fr/datasets/bd-ortho-r ; flux `https://data.geopf.fr/wms-r/wms`, couche `ORTHOIMAGERY.ORTHOPHOTOS` | Licence Ouverte 2.0 | consultée 2026-12-11 | `sites` : Tholon, nécropole, voies à ornières | utilisée |
| Itiner-e | https://itiner-e.org/about ; export : https://itiner-e.org/route-segments/download | CC BY 4.0 (page du projet) | export 2026-12-11 | `itineraires` : route Arles – Maritima | utilisée |
| Plan du BCH | https://journals.openedition.org/bch/822 | **à vérifier** (page derrière un filtre anti-robots) | — | `sites` : identification et datation des remparts | utilisée |
| Dépliant de visite 2012 | — | sous droits (CA du Pays de Martigues) | 2012 | `sites`, chiffres de contrôle | utilisée, hors Git |
| Aire funéraire d'Ugium (PUP, OpenEdition Books) | https://books.openedition.org/pup/68643 (à vérifier : filtre anti-robots) | licence OpenEdition Books (Crossref) | 2023 | lecture seulement | **écartée** du corpus |
| Revue Piermattei et al. 2026 (photos aériennes historiques) | https://doi.org/10.1109/MGRS.2025.3645144 (à vérifier : IEEE répond 202 aux scripts) | article CC BY 4.0 (Crossref), données GPL-3.0 | 2026 | référence | référence |
| Patriarche | — | — | — | — | **écartée** (non ouverte) ; v2 via un partenaire |
| Cadastre napoléonien (AD 13) | à vérifier pour Saint-Mitre | — | — | relecture | v2 |

## LiDAR HD — dalles de Saint-Blaise

- **56 dalles** (5,44 Go), Lambert 93. 55 forment le rectangle X 857 000 – 867 000, Y 6 261 000 –
  6 267 000 ; `0866_6261` est ajoutée au sud-est, pour Tholon (Y 6 260 000 – 6 261 000). Les 5 trous
  du coin nord-est (`0863_6267`, `0864_6267`, `0865_6267`, `0866_6266`, `0866_6267`) sont sur
  l'étang de Berre (80 000 à 140 000 points chacune) et ne sont pas téléchargés.
- **Nommage** : `LHD_FXX_<xmin km>_<ymax km>_PTS_C_LAMB93_IGN69.copc.laz` (`PTS_C` = classé) ;
  `…_PTS_LAMB93…` (sans `C`) pour l'édition 2025.
- **Vol** (heure GPS des points) : 2021-06-13 → 2022-09-01 ; `0857_6263` : 2021-06-13 →
  2021-07-10 (même mission `21LHD7OQ`). Fichiers COPC créés le 2023-07-21 (54 dalles) et le
  2025-07-28 (`0857_6263`, `0866_6261`).
- **Éditions** : 54 dalles d'origine (PDAL 2.5.2, classification antérieure au 2024-09) ; l'ancien
  stockage OVH de `download.py` répond 401 → seule source : `dvc pull`. `0857_6263` : édition
  Géoplateforme 2025-03-12 (PDAL 2.8.2, `IGN_AUTO_V5`), 15 267 225 points, 79 199 757 octets,
  MD5 `995ccaa82edd2d5b5ce2b0be744b71bb`, lien dans `download.py` (`GEOPF_EDITIONS`) trouvé par
  le WFS Géoplateforme (couche `IGNF_LIDAR-HD_METADONNEE:metadata`, champ `url_npl`).
  `0866_6261` : même édition, 22 325 595 points, 136 527 281 octets, MD5
  `2dfebd63b5cd3dcd0082b8c5c5de4615`, vols du 2021-06-13 et du 2021-10-17.
- **Points virtuels** (classe 66, spécification actuelle) : 264 dans `0866_6261`, sans heure GPS (une
  heure nulle se lit « 2011-09-14 »). Hors classes de sol, donc sans effet sur le MNT.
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
Inventaire : `explore/02_bdtopo_inventaire.ipynb`. Table `objets_ign` (outil de l'agent) :
`python -m lidar_arch.db.objets_ign`, après `dalles`. Toponymes à retirer : liste privée
`data/external/prive/toponymes_exclus.txt`, un nom par ligne, `#` pour un commentaire.

**Mérimée** : fichier remplacé à chaque mise à jour de la base (date d'export dans le nom,
constante `MERIMEE_CSV`) ; export utilisé : MD5 `ff4de08728cf18f125619f694787d02c`,
100 222 717 octets. Séparateur `|`, 78 colonnes, 46 785 notices (2 278 sans coordonnées) ;
`coordonnees_au_format_WGS84` (`lat,lon`), `COG_Insee_lors_de_la_protection` (codes séparés
par `;`). Analyse : `explore/03_merimee.ipynb`. Table `monuments` (notices et emprises AC1) :
`python -m lidar_arch.db.monuments`, après `sites`.
```bash
curl -f -o data/external/merimee/merimee_2026-11-26.csv \
  https://ministere-culture.s3.sbg.io.cloud.ovh.net/POP/merimee.csv
```

**AC1** : le **générateur** de la servitude est la géométrie du monument (l'assiette de 500 m
n'est pas utilisée) ; son nom contient l'identifiant agrégé Mérimée (ex. `I0XDOM`). Variantes
`-l` (lignes) et `-p` (points), paramètre `geom` (GeoJSON WGS84). Extraction :
`explore/04_ac1.ipynb` (`RAFRAICHIR = True` pour interroger de nouveau le service) →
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
  Fig. 1, plan du site (topographie OPSIA), **plan principal**, calé (`….points`) —
  https://journals.openedition.org/gallia/docannexe/image/10024/img-1.jpg ; Fig. 2, tour
  méridionale (faces C 14,90 m, D 10,65 m, E 10,35 m, F 10,50 m) —
  https://journals.openedition.org/gallia/docannexe/image/10024/img-2.jpg. Contrôles : enceinte
  de près de 5 ha, muraille hellénistique de plus de 450 m. Chronologie : première muraille fin
  VIIe s. av. J.-C., réfection hellénistique, castrum de Castelveyre XIe–XIVe s.
- **`sites_manuels.csv`** : sites absents de Mérimée, une ligne par site (colonnes de la table
  `sites`, dont l'ensemble ; celui des Monuments historiques est dans `ENSEMBLES_MONUMENTS` ; géométrie en WKT Lambert 93, sources de la période et de la géométrie ; `source` : référence courte, transmise à l'agent, détaillée dans ce fichier) ; contrôlé par
  `tests/test_sites.py`. Aujourd'hui : rempart de l'oppidum, Castelveyre, voies à ornières,
  nécropole (zone large), agglomération antique de Tholon (`DECISIONS.md`, « Table `sites` minimale »).
- **`masque_zones.csv`** : zones ajoutées au masque, une par ligne (`role` : `exclusion` ou `protection`,
  nature, source, géométrie en WKT Lambert 93). Terrains de sport de la BD TOPO et emprise AC1 de l'oppidum
  (Licence Ouverte), sites de `sites_manuels.csv`. Produit par `explore/08_zones_masque.ipynb`, à relancer si
  l'un de ces tracés change ; contrôlé par `tests/test_building_mask.py`.
- **`sources.csv`** (table `sources`) : 67 sources, avec auteur, adresse, licence, texte admis ou non
  dans le corpus RAG (`corpus`), date de vérification.
  - 49 admises au corpus : 13 pages Wikipédia et 36 publications, ces dernières « à vérifier » tant que
    le texte n'est pas téléchargé (8 le sont).
  - 18 citées hors corpus (fiches, images, itinéraire, données, 6 bases ArkeOpen) ; une seule reste à
    vérifier, le plan du BCH (auteur, figure, licence).
- **`itineraires.csv`** (table `itineraires`) : routes antiques supposées, une ligne à ce jour. Identifiant
  Itiner-e, certitude, période, tracé en Lambert 93. Contrôle : `tests/test_itineraires.py`.
- **`images.csv`** (table `images`) : 216 images, **métadonnées seulement** (lieu, sujet, type,
  légende, année de prise de vue ou vide, auteur, source, repère, adresses, licence). Lieu le plus
  précis connu : site (211 images, 10 sites), sinon commune (code INSEE, 2), sinon département seul
  (3 : étangs partagés entre communes, carte des peuples). 80 sont sous licence libre, donc
  affichables. Sources : Commons 74, Nakala 6 (affichables) ; POP 84, *Gallia* 38, dépliant 7,
  MyProvence 5, plan du BCH 1, Joconde 1 (lien seulement). Contrôle : `tests/test_images.py`.
- **`arkeopen_correspondance.csv`** : 39 enregistrements ArkeOpen (`<base>-<identifiant>`) ;
  11 rattachés à un site de `sites` (référence Mérimée, `SB-…` ou `MA-…`), 28 exclus avec motif.
  Contrôle : `tests/test_arkeopen_correspondance.py` (site connu, base présente dans `sources.csv`).

## Images des sites — collecte

`explore/05_images.ipynb` (`RAFRAICHIR = True`) interroge Commons (référence
Mérimée et catégories) et POP pour chaque Monument historique, et écrit des **candidats** dans
`data/external/images/candidats.csv`. Site, sujet et légende sont ensuite relus à la main : POP range
par exemple un plan des fouilles de Saint-Blaise avec l'enceinte du village. Les images des pages
Wikipédia du corpus ont été relues de la même façon (2026-12-14) : licence lue sur la page Commons de
chaque fichier, et sur la notice d'origine quand elle est citée. Aucun fichier image
n'est téléchargé ni versionné.

Sans image à ce jour : Castelveyre, voies à ornières, ancienne maison des consuls, Tholon.

## ArkeOpen — source d'attributs

- Données ouvertes d'ArkeoGIS. `explore/11_arkeopen.ipynb` (`RAFRAICHIR = True`)
  interroge l'API GraphQL sur l'union des 56 dalles et écrit les **attributs** (base, nom, commune,
  datations, caractéristiques, bibliographie) dans `data/external/arkeopen/sites_emprise.json`
  (hors Git). La position sert seulement au serveur pour choisir les enregistrements : la requête
  ne demande aucune coordonnée.
- 39 enregistrements, 6 bases : enceintes RD-MED (515) et AFEAF (551), villae (517, 548), villes et
  habitats (518), agglomérations de Ph. Jullien (680). Licence et DOI de chaque base dans
  `sources.csv` (`arkeopen-<base>`, `corpus` = non) ; DOI vérifiés le 2026-12-14. Pour l'AFEAF,
  Nakala indique CC BY 4.0 et ArkeOpen CC BY-NC 4.0 : la plus restrictive est retenue.
- Positions **imprécises** (précision choisie par le contributeur) et parfois fausses : La Roque
  d'Odor et les fosses mariennes sont placées au village de Fos ; la commune de Tholon est
  « MOUGINS » ; la base AFEAF inverse nom et commune.
- **Doublons** : une ligne par phase ou caractéristique (Saint-Blaise : 9 lignes dans 2 bases), et
  les mêmes villae dans les bases 517 et 548.
- Seuls les attributs servent (périodes, types, bibliographie), via la table de
  correspondance. **Coordonnées ArkeOpen jamais utilisées** comme géométrie ni comme positifs.
- Anciens exports CSV d'ArkeoGIS : supprimés le 2026-12-15, à ne pas reprendre. Celui de L. Bernard
  est en Lambert III (EPSG:27563) avec X et Y inversés, celui de l'AFEAF inverse nom et commune.

## Sites de publications — accès et licences

Testés le 2026-12-10. « Script » : ce que le site laisse lire à un programme.

| Site | Script | Licence des textes | Apport |
|------|--------|--------------------|--------|
| HAL (https://hal.science) | oui : API https://api.archives-ouvertes.fr/search/ et PDF | par document ; « autorisation HAL » = lecture et citation seulement (https://about.hal.science/hal-authorisation-v1/) | le plus riche : environ 25 documents en accès libre sur le secteur |
| Persée (https://www.persee.fr) | pages et PDF : non (`robots.txt`) ; métadonnées : oui, https://data.persee.fr/explorer/sparql-endpoint/ | CC BY-NC-SA 3.0 pour les articles relevés | 28 publications retenues, de 1937 à 2002 ; à télécharger dans un navigateur |
| OpenEdition Journals et Books | pages : non (filtre anti-robots) ; métadonnées : https://metadata.openedition.org/oai | par revue, lue dans Crossref (`https://api.crossref.org/works/<DOI>`) | *Gallia*, chroniques d'*Archéologie médiévale*, Trément 1999 |
| Nakala | oui : API | par dépôt | une annexe utile (*Gallia* 2026) |
| Wikimedia Commons, POP | oui | voir le tableau des sources | images, notices |
| IEEE Xplore | non (réponse 202 vide) | par article | méthode seulement, rien sur le secteur |
| Gallica, Dolia (Inrap) | non (403) | — | à consulter dans un navigateur |
| Atlas des patrimoines, archives13.fr | pas de réponse | — | à réessayer |

### Publications relevées, hors corpus

Licence lue dans HAL. Les publications **admises** dans le corpus sont dans `sources.csv`.

| Publication | Sujet | Lien | Licence |
|-------------|-------|------|---------|
| Chausserie-Laprée, Valenciano 2019 | fosses du premier âge du Fer sur l'oppidum | https://hal.science/hal-02481487 | CC BY-NC-ND 4.0 |
| Trément 1994 (thèse, 462 pages) | occupation du sol autour des étangs de Saint-Blaise | https://hal.science/tel-04239901 | autorisation HAL |
| Trément 1996 | Les Soires, synthèse | https://shs.hal.science/halshs-01839281 | autorisation HAL |
| Trément 1989 | Les Emplaniers, projet de fouille | https://hal.science/hal-04696384 | autorisation HAL |
| Trément, Brien-Poitevin 1990 | Les Clapières, dépotoir de la fin de l'Antiquité | https://shs.hal.science/halshs-01839484 | autorisation HAL |
| Leveau, Turci, Panneau, *RAN* 54-55 | villas d'Arles, Aix et Marseille ; carte de l'étang de Berre (Fig. 4) | https://hal.science/hal-04541935 | tous droits réservés |

**Travaux de M. Valenciano sur Ugium et Castelveyre** : sa thèse (2015, https://theses.fr/2015AIXM3065)
n'est pas accessible en ligne, et ses 11 rapports d'opération (2010 à 2023) n'ont qu'une notice sur HAL.
Un rapport remis à l'État est consultable librement par toute personne qui le demande à la DRAC
([note du ministère, 4 avril 2025](https://www.culture.gouv.fr/Media/Thematiques/Archeologie/images-et-fichiers-pdf-page-par-page/page-media-la-documentation-archeologique/la-documentation-archeologique-regime-juridique-conservation-et-communication)),
mais le lire ne donne pas le droit de le mettre dans le corpus : il faut l'accord de l'auteur.

**Bilans scientifiques régionaux (DRAC PACA)** : notices annuelles des fouilles, en PDF gratuit, dont
celles de Saint-Blaise par M. Valenciano. Exemple :
[bilan 2018](https://www.culture.gouv.fr/Media/Regions/Drac-Paca/Files/Ressources/Bilan-scientifique-regional/Bilan-scientifique-regional-PACA-2018),
p. 125-126. Reproduction soumise à l'autorisation de la DRAC : à lire et à citer en lien, hors corpus.

Les Soires, Les Emplaniers et Les Clapières sont dans les 56 dalles : candidats pour compléter `sites`
en S4. Aux Soires, le bâtiment est sous 0,70 m de colluvions et en partie sous la route (Trément 1996) :
aucune trace attendue sur le MNT. Les Emplaniers : site partiellement détruit (Trément 1989). Copies de
travail des PDF de HAL : `data/external/hal/` (hors Git).

## Corpus RAG

Textes sous **licence ouverte ou Creative Commons non commerciale** (`DECISIONS.md`, « Corpus RAG »),
licence et date notées par document : notices Mérimée et POP, 13 pages Wikipédia, texte de *Gallia* 2026, et
32 publications de 1937 à 2017 (`sources.csv`, colonne `corpus`). Jamais indexés : figures *Gallia*,
dépliant 2012, textes sous droits, licences ND, « autorisation HAL ».

**Téléchargement à la main** : Persée et OpenEdition refusent les programmes. Ouvrir chaque lien dans un
navigateur, enregistrer le PDF dans `data/reference/corpus/` (ignoré par Git) sous le nom `<id>.pdf` (ex. `bessac1980.pdf`),
puis passer la ligne à « vérifiée » avec la date. Huit textes sont déjà présents (2026-12-11).
Les notices d'*Archéologie médiévale* (1 à 2 pages) n'ont pas de PDF : copier le texte dans `<id>.txt`.

**Wikipédia** : `python -m lidar_arch.rag.wikipedia` écrit `<id>.txt` pour chaque page de `sources.csv`
(adresse `https://fr.wikipedia.org/w/index.php?title=…&oldid=…`), par l'API et sans les sections de
renvoi ou hors sujet. L'API ne sert que la version courante : si une page a changé depuis la version
citée, rien n'est écrit. Un texte déjà présent n'est pas retéléchargé (`--force` pour le faire).

- `--verifier` liste les pages modifiées depuis la version citée, avec le lien qui montre les
  changements ; rien n'est écrit (code de sortie 1 si une page a changé).
- Après relecture des changements, `--maj ID [ID ...]` reporte la version courante dans `sources.csv`
  (lien permanent, année, date de vérification, remarque) et écrit le texte. Relancer ensuite
  `python -m lidar_arch.db.images` et `python -m lidar_arch.db.chunks`.

**Indexation** : `python -m lidar_arch.db.images` (table `sources`), puis `python -m lidar_arch.db.chunks`.
Seuls les textes admis sont lus ; un texte admis sans fichier est signalé ; seuls les passages
nouveaux ou modifiés sont recalculés. Le modèle d'embeddings (`intfloat/multilingual-e5-small`,
licence MIT) est téléchargé au premier lancement dans `data/external/modeles/` (hors Git). Essai
d'une question : `python -m lidar_arch.rag.recherche "question"`.

## Remotes DVC

| Remote | Contenu | Accès |
|--------|---------|-------|
| `gdrive` (public) | `data/raw/lidar/` (5,44 Go) | lecture pour tous, `dvc pull` sans compte |
| privé (S4) | annotations, labels de relecture, table `detections`, cartes de score, modèles | propriétaire seulement |

Non poussé, régénérable par `dvc repro` : `data/processed/` (MNT, masque, couches RVT), base
DuckDB. Accès contributeur et OAuth : `README.md`, « Contribuer ».

## Ce qui ne va jamais sur GitHub (ni sur le Drive public)

- Secrets : clés API, `.env`, `.streamlit/secrets.toml`, `.dvc/config.local`, état Terraform.
- Labels de relecture, table `detections`, cartes de score, comptes d'anomalies inconnues par
  dalle.
- Poids entraînés (autoencodeur, classifieur), artefacts MLflow.
- Textes sous droits (l'index RAG public ne contient que des textes sous licence ouverte ou CC non commerciale),
  figures *Gallia*.
- Toute image d'anomalie inconnue, même sans coordonnées.
- Liste des toponymes retirés de la BD TOPO (`data/external/prive/`).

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
