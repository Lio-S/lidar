"""Constantes du projet (pas de magic numbers dans le code).

Justifications : `meta/DECISIONS.md`.
"""

from pathlib import Path

# --- Chemins ---------------------------------------------------------------
RAW_LIDAR_DIR = Path("data/raw/lidar/saint_blaise")
DTM_DIR = Path("data/processed/dtm")
DTM_VRT_NAME = "mnt_saint_blaise.vrt"
# Relief ombré des cartes (notebooks) : lumière du nord-ouest à 45°, convention cartographique
OMBRAGE_AZIMUT_DEG = 315.0
OMBRAGE_HAUTEUR_DEG = 45.0
BUILDING_MASK_DIR = Path("data/processed/masque_bati")
BUILDING_MASK_VRT_NAME = "masque_bati_saint_blaise.vrt"
EXTERNAL_DIR = Path("data/external")
# Nom sous lequel le projet s'annonce aux services web, sans adresse personnelle : la Géoplateforme
# refuse (403) le nom par défaut de Python, Wikipédia demande un nom explicite
USER_AGENT = "lidar-arch/1.0"
BDTOPO_DIR = EXTERNAL_DIR / "bdtopo"
# Première édition BD TOPO publiée après la fin du vol LiDAR (2022-09-01), voir DATA.md
BDTOPO_EDITION = "BDTOPO_3-3_TOUSTHEMES_GPKG_LAMB93_D013_2023-03-15"
# GeoPackage de cette édition dans BDTOPO_DIR (archive IGN décompressée telle quelle)
BDTOPO_GPKG_GLOB = "*_D013-ED2023-03-15.gpkg"
MERIMEE_DIR = EXTERNAL_DIR / "merimee"
# Export Mérimée (data.gouv.fr), base mise à jour en continu : date d'export dans le nom, voir DATA.md
MERIMEE_CSV = MERIMEE_DIR / "merimee_2026-11-26.csv"
MERIMEE_SEP = "|"
# Emprises des Monuments historiques de l'emprise : générateurs AC1 (explore/04_ac1.py, WGS84)
AC1_GEOJSON = EXTERNAL_DIR / "ac1" / "ac1_generateurs_emprise.geojson"
# Sites hors Mérimée (géométrie Lambert 93 en WKT, période et sources), versionnés
SITES_MANUELS = Path("data/reference/saint_blaise/sites_manuels.csv")
# Masque bâti : terrains de sport à exclure, sites à protéger (explore/08_zones_masque.ipynb), versionné
MASQUE_ZONES_CSV = Path("data/reference/saint_blaise/masque_zones.csv")
# Ensemble de chaque Monument historique : la commune ne suffit pas, l'oppidum et le village de
# Saint-Mitre-les-Remparts ont chacun leur rempart et leur édifice « Saint-Blaise »
ENSEMBLES_MONUMENTS = {
    "PA00081436": "Saint-Blaise",  # oppidum
    "PA00081434": "Saint-Blaise",  # chapelle Saint-Blaise
    "PA00081520": "Village de Saint-Mitre",  # église Saint-Blaise
    "PA00081435": "Village de Saint-Mitre",  # chapelle Saint-Michel, à 274 m de l'enceinte
    "PA00125714": "Village de Saint-Mitre",  # ancienne maison des consuls
    "PA00125715": "Village de Saint-Mitre",  # enceinte de la ville
    "PA00081275": "Fos-sur-Mer",  # chapelle Notre-Dame de la Mer
    "PA00081276": "Fos-sur-Mer",  # église Saint-Sauveur
    "PA00081277": "Fos-sur-Mer",  # remparts
}
# Registre des sources citées, et images des sites (métadonnées, aucun fichier image) : DATA.md
SOURCES_CSV = Path("data/reference/saint_blaise/sources.csv")
IMAGES_CSV = Path("data/reference/saint_blaise/images.csv")
# Routes antiques supposées (Itiner-e) : carte et agent, jamais vérité terrain
ITINERAIRES_CSV = Path("data/reference/saint_blaise/itineraires.csv")
# ArkeOpen → table `sites` : rattachement ou exclusion motivée (attributs seulement, voir DATA.md)
ARKEOPEN_CORRESPONDANCE = Path("data/reference/saint_blaise/arkeopen_correspondance.csv")

# --- Dalles IGN LiDAR HD ---------------------------------------------------
# Nom : LHD_FXX_<xmin km>_<ymax km>_PTS_C_LAMB93_IGN69.copc.laz (coin haut-gauche) ;
# PTS_LAMB93 (sans C) : édition 2025 de la Géoplateforme (0857_6263, 0866_6261, voir DECISIONS.md)
TILE_GLOB = "LHD_FXX_*.copc.laz"
TILE_SIZE_M = 1000.0
KM_TO_M = 1000.0
CRS_EPSG = 2154  # Lambert 93
WGS84_EPSG = 4326

# Classes sol retenues : 2 = Sol, 65 = points des salins (voir DECISIONS.md, 2026-06)
GROUND_CLASSES = (2, 65)

# Classification IGN (spec pré-2024-09, voir DECISIONS.md) — utilisée pour la table `dalles`
CLASS_SOL = 2
CLASS_65 = 65
VEGETATION_CLASSES = (3, 4, 5)  # basse, moyenne, haute
CLASS_BATIMENT = 6
CLASS_EAU = 9
LAS_CLASS_COUNT = 256  # classification LAS sur 8 bits
BYTES_PER_MB = 1024 * 1024
LAS_CHUNK_POINTS = 5_000_000  # lecture par blocs : mémoire bornée sur les dalles denses

# --- Base DuckDB -------------------------------------------------------------
IGN_BLOC = "OQ"
# id stable d'une dalle : XXXX_YYYY → XXXX × 10⁴ + YYYY (ex. 0860_6265 → 8606265)
TILE_ID_FACTOR = 10_000
# Période d'un site en années (négatives avant J.-C., sans année 0) : Ne siècle → [100(N−1)+1, 100N]
ANNEES_PAR_SIECLE = 100
# Coordonnées Lambert 93 des géométries de `sites` arrondies au centimètre
WKT_DECIMALES = 2

# Licences qui autorisent l'affichage dans la vitrine, avec l'auteur et la source ; toute autre
# image n'est montrée que par un lien vers sa page
LICENCES_LIBRES = {
    "CC BY 2.0": "https://creativecommons.org/licenses/by/2.0",
    "CC BY 4.0": "https://creativecommons.org/licenses/by/4.0",
    "CC BY-SA 3.0": "https://creativecommons.org/licenses/by-sa/3.0",
    "CC BY-SA 4.0": "https://creativecommons.org/licenses/by-sa/4.0",
    "domaine public": "https://creativecommons.org/publicdomain/mark/1.0",
}
LICENCES_LIEN_SEUL = ("droits réservés", "à vérifier")
# Lieu d'une image : site connu, sinon commune (code INSEE), sinon département seul (image qui
# couvre plusieurs communes) ; codes vérifiés sur geo.api.gouv.fr
DEPARTEMENT = "13"
COMMUNES = {
    "13039": "Fos-sur-Mer",
    "13047": "Istres",
    "13056": "Martigues",
    "13077": "Port-de-Bouc",
    "13098": "Saint-Mitre-les-Remparts",
}

# --- Corpus RAG (DATA.md, « Corpus RAG ») ----------------------------------------
# Textes admis (`sources.csv`, colonne `corpus`), enregistrés à la main sous <id>.pdf ou <id>.txt
CORPUS_DIR = Path("data/reference/corpus")
# Passage : quelques paragraphes, assez court pour une citation précise (~300 tokens)
PASSAGE_CIBLE = 1200  # caractères : un passage se termine à la première fin de phrase au-delà
PASSAGE_MAX = (
    1800  # caractères : une phrase plus longue (tableau, liste) est coupée entre deux mots
)
RECOUVREMENT = 200  # caractères au plus : dernières phrases reprises au début du passage suivant
PASSAGE_MIN = 300  # caractères : un dernier passage plus court est rattaché au précédent
# Couverture ajoutée par Persée en page 1 : retirée, sa pagination (« pp. 81-89 ») est lue
COUVERTURE_PERSEE = "Citer ce document"
# Modèle d'embeddings ouvert, exécuté en local (DECISIONS.md, « Recherche RAG », « Vitrine : montage
# mixte ») ; téléchargé au premier usage, hors Git
EMBEDDING_MODELE = "intfloat/multilingual-e5-small"
EMBEDDING_DIM = 384
EMBEDDING_PREFIXES = ("query: ", "passage: ")  # (question, passage), attendus par les modèles E5
EMBEDDING_ONNX = "onnx/model.onnx"  # export ONNX du dépôt Hugging Face
EMBEDDING_LOT = 16  # passages par lot de calcul
MODELES_DIR = EXTERNAL_DIR / "modeles"
FTS_STEMMER = "french"
# Mots vides de l'index plein texte (articles, prépositions, pronoms, élisions)
MOTS_VIDES = (
    "a au aux avec ce ces c d dans de des du elle en et eux il ils j je l la le les leur lui m "
    "ma mais me mes n ne nos notre nous on ou par pas pour qu que qui s sa se ses son sur t ta "
    "te tes un une vos votre vous y à été être est sont était"
).split()
# Fusion des classements plein texte et vectoriel (Reciprocal Rank Fusion, Cormack et al. 2009)
RRF_K = 60
RAG_PROFONDEUR = 20  # candidats lus dans chaque classement avant fusion
RAG_RESULTATS = 5
# Pages Wikipédia du corpus : texte brut de la version citée (oldid dans `sources.csv`)
WIKIPEDIA_HOTE = "fr.wikipedia.org"
WIKIPEDIA_API = f"https://{WIKIPEDIA_HOTE}/w/api.php"
WIKIPEDIA_PAUSE_S = 2.0  # entre deux pages : l'API répond 429 à des requêtes rapprochées
WIKIPEDIA_DELAI_S = 30.0  # attente maximale d'une réponse
# Réponse 429 (trop de requêtes) : nouvel essai après l'attente demandée par le serveur, à défaut
# celle-ci ; un client sans adresse de contact est limité plus vite
WIKIPEDIA_ESSAIS = 3
WIKIPEDIA_ATTENTE_S = 10.0
# Sections retirées avec leurs sous-sections : renvois, listes et sujets étrangers au passé du lieu
WIKIPEDIA_SECTIONS_EXCLUES = frozenset(
    {
        "Notes et références",
        "Notes",
        "Références",
        "Voir aussi",
        "Annexes",
        "Bibliographie",
        "Articles connexes",
        "Pages liées",
        "Liens externes",
        "Galerie",
        "Photographies des vestiges actuels",
        "Publications",
        "Distinctions",
        "Communes limitrophes",
        "Climat",
        "Urbanisme",
        "Politique et administration",
        "Équipements et services publics",
        "Population et société",
        "Économie",
        "Tourisme et activités",
        "Visite",
        "Personnalités liées à la commune",
        "Héraldique",
        "Flore et faune de l'étang",
        "Faune et flore de l'étang",
        "Protections administratives",
        "Organisation administrative",
    }
)

# --- Outils de l'agent (serveur MCP) -------------------------------------------
# Fiche d'un site : images envoyées au modèle, les affichables d'abord ; le total est donné
IMAGES_PAR_FICHE = 10
# Recherche de sites par mots : les mots plus courts sont ignorés (« de », « la », « l' »)
MOT_RECHERCHE_LONGUEUR_MIN = 3
# Page publique d'une notice Mérimée. POP répond 200 même pour une notice absente : liens vérifiés
# le 2026-12-16 par le titre de la page, égal à celui de la notice pour les 9 monuments
POP_NOTICE_URL = "https://pop.culture.gouv.fr/notice/merimee/{reference}"
# Couches de la BD TOPO lues dans la table `objets_ign`, avec le libellé donné à l'agent : lieux
# nommés, constructions, relief et eau, et ce qui signale le moderne (bâti, routes, stades)
BDTOPO_COUCHES = {
    "batiment": "bâtiment",
    "construction_lineaire": "construction linéaire",
    "construction_ponctuelle": "construction ponctuelle",
    "construction_surfacique": "construction surfacique",
    "cimetiere": "cimetière",
    "reservoir": "réservoir",
    "terrain_de_sport": "terrain de sport",
    "ligne_orographique": "ligne de relief",
    "troncon_de_route": "route ou chemin",
    "troncon_de_voie_ferree": "voie ferrée",
    "zone_d_activite_ou_d_interet": "lieu d'activité ou d'intérêt",
    "zone_d_habitation": "lieu habité",
    "lieu_dit_non_habite": "lieu-dit",
    "detail_orographique": "relief nommé",
    "plan_d_eau": "plan d'eau",
    "detail_hydrographique": "point d'eau",
}
# Objets seulement comptés par l'outil, jamais listés un à un (des milliers de maisons et de
# tronçons) : couches entières, et bâtiments de ces natures
BDTOPO_COUCHES_COMPTEES = ("troncon_de_route", "troncon_de_voie_ferree")
BDTOPO_BATIMENTS_COMPTES = ("Indifférenciée", "Industriel, agricole ou commercial", "Serre")
OBJETS_IGN_MAX = 20  # objets listés au plus, du plus proche au plus loin
# Sources citées par les outils (identifiants de `sources.csv`)
SOURCES_MONUMENT = ("merimee", "gpu-ac1")  # notice, emprise protégée
SOURCE_BDTOPO = "ign-bdtopo"
# Toponymes retirés de `objets_ign` (un par ligne) : liste privée, hors Git, car la nommer dans le
# dépôt désignerait les lieux qu'elle protège (DECISIONS.md, « Outils Mérimée et BD TOPO »)
TOPONYMES_EXCLUS = EXTERNAL_DIR / "prive" / "toponymes_exclus.txt"

# --- Modèle local de l'agent (Ollama, docker/ollama.sh) ------------------------------
# Conteneur publié sur 127.0.0.1 seulement (DECISIONS.md, « Modèle local »)
OLLAMA_URL = "http://127.0.0.1:11434"
# Ministral 3 14B (Apache 2.0), Q4_K_M, 9,1 Go ; même valeur que MODELE dans docker/ollama.sh
OLLAMA_MODELE = "ministral-3:14b"
# Contexte en tokens : entièrement sur le GPU de 12 Go avec le cache en 8 bits ; au-delà, une
# partie du modèle passe sur le processeur et la génération est deux fois plus lente
OLLAMA_CONTEXTE = 16_384
# Valeur conseillée pour ce modèle (paramètres de ministral-3:14b) : réponses peu variables
LLM_TEMPERATURE = 0.15

# --- Agent LangGraph (agent.graphe) ------------------------------------------------------
# Appels du modèle avec ses outils, au plus ; ensuite, il rédige avec ce que les outils ont rendu
AGENT_ETAPES_MAX = 6
# Réécritures demandées par le contrôle des citations avant le refus
AGENT_REECRITURES_MAX = 1
# Rayon autour d'un point cliqué sur la carte (outils sites_autour et objets_ign_autour)
AGENT_RAYON_CLIC_M = 200.0
# Sites les plus proches d'un clic dont l'agent cherche les passages dans le corpus
AGENT_SITES_RECHERCHES = 3

# --- MNT de référence ------------------------------------------------------
DTM_RESOLUTION_M = 0.5
# Tampon lu sur les dalles voisines : évite les artefacts TIN aux raccords de dalles
TILE_BUFFER_M = 20.0
# Décimation : moyenne des points sol par cellule (= pixel) avant triangulation
DECIMATION_CELL_M = DTM_RESOLUTION_M
# Triangle TIN avec une arête plus longue → nodata (plans d'eau, points isolés sur l'eau)
MAX_TIN_EDGE_M = 20.0
DTM_NODATA = -9999.0
# Aperçus internes des GeoTIFF (affichage QGIS fluide en vue d'ensemble) : 2000 px → 125 px
DTM_OVERVIEW_FACTORS = (2, 4, 8, 16)

# --- Masque d'exclusion bâti (appliqué au dataset Phase 3, voir DECISIONS.md) ------
# Même grille que le MNT (0.5 m, dalle par dalle) : superposable pixel à pixel
# Fermeture : relie les pixels de toit vides (densité ~2-3 points/pixel)
BUILDING_CLOSING_M = 1.0
# Emprise plus petite → points isolés mal classés (rochers, murets), écartés
MIN_BUILDING_AREA_M2 = 10.0
# Tampon autour du bâti : au-delà de 2 m, le relief n'est pas plus perturbé qu'à 20 m (DECISIONS.md)
BUILDING_BUFFER_M = 2.0
MASK_EXCLUDED = 1  # valeur des pixels exclus (0 = conservé)
# Classes LiDAR lues comme bâti — classe 67 à ajouter si présente dans les dalles (voir DECISIONS.md)
BUILDING_CLASSES = (CLASS_BATIMENT,)

# --- Évaluation (définitions : meta/THEORY.md §5) ---------------------------------
# Structure connue « retrouvée » si au moins cette part de son emprise est dans la surface retenue
SEUIL_EMPRISE = 0.3
# Budget de surface par défaut du gain de Kvamme : 5 % de la surface utile (hors masque bâti)
BUDGET_SURFACE = 0.05
# Kappa de Cohen minimal avant d'utiliser des labels de relecture (v2)
KAPPA_MIN = 0.6
