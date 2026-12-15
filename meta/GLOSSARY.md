# Glossaire — LiDAR Archéologie

Définitions courtes. Concepts détaillés : `THEORY.md` ; sources et liens : `DATA.md`.

## Données et SIG

| Terme | Description |
|-------|-------------|
| **LiDAR HD** | Programme IGN de couverture LiDAR aérienne (≥ 10 points/m²), dalles de 1 km × 1 km. |
| **Nuage de points / classification** | Points XYZ mesurés par le laser, chacun avec une classe (sol, végétation, bâtiment…). |
| **`.copc.laz`** | Nuage compressé et indexé (Cloud Optimized Point Cloud) : lecture partielle d'une zone. |
| **MNT / MNS** | Modèle numérique de terrain (sol nu) / de surface (toits, canopée). |
| **Nodata** | Pixel sans valeur (eau, grand trou sans point sol). |
| **GeoTIFF / `.vrt`** | Raster géoréférencé / mosaïque virtuelle qui référence plusieurs GeoTIFF sans les copier. |
| **GeoPackage / FlatGeobuf** | Formats vecteur en un fichier (SQLite / binaire en flux). |
| **Lambert 93 (EPSG:2154) / WGS84 (EPSG:4326) / IGN69** | Projection française en mètres / système mondial en degrés / altitudes françaises. |
| **QGIS, GDAL** | SIG libre ; bibliothèque de lecture et conversion des données géographiques. |
| **BD TOPO** | Base topographique vectorielle de l'IGN (bâti, routes, constructions linéaires…). |
| **Mérimée** | Base des immeubles protégés au titre des Monuments historiques (ministère de la Culture). |
| **AC1** | Servitude de protection d'un Monument historique ; son générateur donne l'emprise du monument. |
| **ZPPA** | Zone de présomption de prescription archéologique : zone fixée par arrêté du préfet de région où les travaux peuvent donner lieu à des prescriptions archéologiques ; pas une servitude d'urbanisme. |
| **ArkeOpen** | Données ouvertes d'ArkeoGIS (bases de sites archéologiques) ; positions de précision variable. |

## Visualisation du relief

| Terme | Description |
|-------|-------------|
| **RVT / `rvt-py`** | Relief Visualization Toolbox (extension QGIS et bibliothèque Python) : calcule les couches ci-dessous. |
| **Ombrage (hillshade)** | Relief éclairé par une source simulée ; multidirectionnel = plusieurs sources. Pour l'affichage seulement (biais directionnel). |
| **Pente** | Gradient du MNT. |
| **Relief local** | MNT moins MNT lissé : micro-reliefs débarrassés de la topographie générale. |
| **SVF** | Sky View Factor : part du ciel visible depuis chaque pixel. |
| **Openness** | Ouverture angulaire, positive (bosses) ou négative (creux). |
| **VAT** | Visualization for Archaeological Topography : mélange de plusieurs couches RVT en une image, pour l'interprétation visuelle. |
| **Chablis** | Arbre déraciné : la souche arrachée laisse une butte et une cuvette accolées, piège classique de la détection. |

## Détection et évaluation

| Terme | Description |
|-------|-------------|
| **Anomalie** | Zone dont le relief s'écarte de son voisinage ; candidate, pas encore une structure. |
| **Patch** | Fenêtre carrée de raster (64 × 64 pixels) traitée comme une unité. |
| **Isolation Forest** | Méthode non supervisée qui isole chaque point par des coupes aléatoires ; un point vite isolé est anormal. |
| **Autoencodeur** | Réseau qui compresse puis reconstruit son entrée ; une forte erreur de reconstruction signale une anomalie. |
| **Embedding** | Vecteur qui résume un patch ou un texte ; des objets proches ont des vecteurs proches. |
| **Gain de Kvamme** | `G = 1 − pa/ps` : part des structures connues retrouvées (`ps`) rapportée à la part de surface retenue (`pa`). |
| **Précision@k** (v2) | Part des `k` premières anomalies inconnues jugées anthropiques à la relecture. |
| **Kappa de Cohen** (v2) | Accord entre deux relectures au-delà du hasard. |
| **P(historique)** (v2) | Probabilité calibrée qu'une anomalie soit une trace humaine ancienne. |

## Agent

| Terme | Description |
|-------|-------------|
| **RAG** | Retrieval-Augmented Generation : le LLM répond à partir de passages retrouvés dans un corpus, qu'il cite. |
| **LangGraph** | Bibliothèque qui décrit un agent comme un graphe d'étapes (récupération, rédaction, vérification). |
| **MCP** | Model Context Protocol : protocole qui expose des outils à un agent ; un serveur MCP les définit une seule fois. |
| **Mistral / Ollama** | Modèles de langage de Mistral AI, dont certains à poids ouverts (téléchargeables) / outil qui exécute un LLM en local. |
| **BM25** | Score de recherche plein texte : favorise les mots rares de la question présents dans le passage. |
| **RRF** | Reciprocal Rank Fusion : fusion de plusieurs classements, chaque document gagnant 1 / (k + rang) par classement. |
| **Lien permanent (`oldid`)** | Adresse d'une version précise d'une page Wikipédia, qui ne change pas quand la page est modifiée. |
| **PACTOLS** | Thésaurus de Frantiq pour l'archéologie (sujets, lieux, périodes…). |
| **PeriodO** | Répertoire de définitions de périodes, chacune avec sa source et ses bornes. |

## Relecture des anomalies (v2)

| Terme | Description |
|-------|-------------|
| **artefact_mnt** | Forme créée par le traitement des données, pas par le terrain : facettes triangulaires (trou de points sol), raccord de dalles, bâtiment ou arbre classé à tort en sol, pic isolé. |
| **naturel** | Forme explicable sans intervention humaine : affleurement, ravine, doline, éboulis, berge, chablis, terrier. |
| **anthropique_recent** | Forme humaine avec un indice d'origine XXe–XXIe : absente sur une photo ancienne puis présente, régularité mécanique, lien avec un équipement moderne, objet actif BD TOPO. |
| **anthropique_ancien** | Forme humaine sans indice d'origine XXe : déjà à l'état de vestige sur la plus ancienne photo, ou invisible sur les photos, reliefs émoussés. Zone grise 1900–1950 assumée. |
| **indecidable** | Au moins deux catégories restent plausibles ; on note lesquelles (ex. `naturel/ancien`). |
| **Niveau de preuve `ecran`** | Jugement sur écran (relecture). |
| **Niveau de preuve `terrain`** | Observation sur place, depuis un chemin ou avec accord du propriétaire, sans ramasser ni creuser. |
| **Niveau de preuve `archeologue`** | Sondage ou diagnostic, uniquement avec autorisation de l'État (code du patrimoine, art. L531-1). |

## Outils du projet

| Terme | Description |
|-------|-------------|
| **uv** | Gestionnaire de dépendances Python (lockfile `uv.lock`). |
| **DVC** | Versioning des gros fichiers ; remotes Google Drive public et privé ; `dvc repro` relance les étapes. |
| **MLflow** | Suivi des essais, traçage et évaluation de l'agent (3.x). |
| **DuckDB** | Base SQL embarquée ; extensions `spatial`, `fts` (plein texte), `vss` (vecteurs). |
| **Streamlit** | Bibliothèque d'applications web en Python ; Community Cloud héberge la vitrine. |
| **Prometheus / Grafana** | Collecte de métriques / tableaux de bord (minikube local). |
| **Docker, Kubernetes (minikube), Terraform** | Conteneurs, orchestration locale, infrastructure décrite en code (GitHub). |
