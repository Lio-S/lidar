"""Initialisation du schéma DuckDB — tables dalles, sites, sources, images, itineraires, monuments,
objets_ign, chunks, detections."""

from pathlib import Path

import duckdb

from lidar_arch.constants import EMBEDDING_DIM

DB_PATH = Path("data/lidar_arch.duckdb")

_TABLES = [
    """
    CREATE TABLE IF NOT EXISTS dalles (
        id              INTEGER PRIMARY KEY,           -- stable, dérivé du nom : 0860_6265 → 8606265
        nom             VARCHAR NOT NULL UNIQUE,       -- nom IGN, ex : LHD_FXX_0860_6265_PTS_C_LAMB93_IGN69.copc.laz
        code            VARCHAR NOT NULL UNIQUE,       -- XXXX_YYYY (km Lambert 93 du coin haut-gauche)
        bloc            VARCHAR NOT NULL DEFAULT 'OQ', -- bloc IGN (OQ = Bouches-du-Rhône)
        x_min           DOUBLE  NOT NULL,              -- emprise Lambert 93 (mètres)
        y_min           DOUBLE  NOT NULL,
        x_max           DOUBLE  NOT NULL,
        y_max           DOUBLE  NOT NULL,
        z_min           DOUBLE,                        -- altitudes extrêmes (en-tête LAS, IGN69)
        z_max           DOUBLE,
        nb_points       BIGINT,                        -- tous points, toutes classes
        nb_sol          BIGINT,                        -- classe 2
        nb_classe_65    BIGINT,                        -- classe 65 (salins, conservée dans le sol)
        nb_vegetation   BIGINT,                        -- classes 3 + 4 + 5
        nb_batiment     BIGINT,                        -- classe 6 (→ masque d'exclusion bâti)
        nb_eau          BIGINT,                        -- classe 9 (dalles côtières)
        densite_sol     DOUBLE,                        -- points sol (2 + 65) par m²
        taille_mo       DOUBLE,                        -- taille du .copc.laz en Mo
        chemin_laz      VARCHAR,                       -- relatif à la racine du projet (WSL2 = container)
        chemin_mnt      VARCHAR,                       -- GeoTIFF MNT 0.5 m, null si non généré
        pct_nodata_mnt  DOUBLE,                        -- % de pixels nodata du MNT (eau, grands trous)
        statut          VARCHAR DEFAULT 'en_attente',  -- en_attente | telecharge | mnt_genere
        date_maj        TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sites (
        id               VARCHAR PRIMARY KEY,  -- référence Mérimée (PA…) ou SB-… (sites_manuels.csv)
        nom              VARCHAR NOT NULL,
        ensemble         VARCHAR NOT NULL,     -- Saint-Blaise, Fos-sur-Mer, Martigues…
        type             VARCHAR,              -- dénomination de la source : chapelle, oppidum, rempart…
        debut            INTEGER,              -- année, négative avant J.-C. ; null si non datée
        fin              INTEGER,
        periode_texte    VARCHAR,              -- datation telle que donnée par la source
        periode_source   VARCHAR,
        geometrie_wkt    VARCHAR NOT NULL,     -- emprise ou tracé en WKT, Lambert 93
        geometrie_source VARCHAR,
        source           VARCHAR NOT NULL,     -- notice ou document de référence du site
        confiance        VARCHAR NOT NULL DEFAULT 'haute',
        visible_mnt      BOOLEAN,              -- lisible sur le MNT : null tant que non contrôlé (S4)
        notes            VARCHAR,
        CHECK (debut IS NULL OR fin IS NULL OR debut <= fin),
        CHECK (confiance IN ('haute', 'moyenne', 'faible'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS sources (
        id           VARCHAR PRIMARY KEY,  -- ex : gallia2026, merimee
        titre        VARCHAR NOT NULL,
        auteur       VARCHAR NOT NULL,
        annee        INTEGER,              -- publication ou édition ; null si mise à jour en continu
        url          VARCHAR,              -- null si document imprimé
        licence      VARCHAR NOT NULL,
        corpus       BOOLEAN NOT NULL,     -- texte admis dans le corpus RAG (licence ouverte ou CC NC)
        statut       VARCHAR NOT NULL,     -- vérifiée : contenu et licence lus (pas seulement HTTP 200)
        verifiee_le  DATE,
        remarque     VARCHAR,
        CHECK (statut IN ('vérifiée', 'à vérifier')),
        CHECK ((statut = 'vérifiée') = (verifiee_le IS NOT NULL))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS images (
        id          VARCHAR PRIMARY KEY,   -- source:repère, ex : commons:…, gallia2026:fig-01
        site_id     VARCHAR REFERENCES sites(id),  -- null si l'image ne montre pas un site connu
        commune     VARCHAR,               -- code INSEE ; null si l'image couvre plusieurs communes
        departement VARCHAR NOT NULL,      -- code du département
        sujet       VARCHAR NOT NULL,      -- partie du site montrée : tour sud, chapelle, nécropole…
        type        VARCHAR NOT NULL,      -- voir CHECK
        legende     VARCHAR NOT NULL,
        annee       INTEGER,               -- prise de vue ou dessin ; null si la source ne la donne pas
        auteur      VARCHAR,               -- crédit donné par la source ; null si absent
        source_id   VARCHAR NOT NULL REFERENCES sources(id),
        repere      VARCHAR NOT NULL,      -- figure, page, notice ou nom de fichier dans la source
        page_url    VARCHAR,               -- page qui présente l'image ; null si document imprimé
        image_url   VARCHAR,
        licence     VARCHAR NOT NULL,      -- licence libre, ou « droits réservés », « à vérifier »
        affichable  BOOLEAN NOT NULL,      -- licence libre ; sinon la vitrine ne montre qu'un lien
        consulte_le DATE NOT NULL,
        CHECK (type IN ('photo', 'photo aérienne', 'plan', 'coupe', 'dessin', 'graphique',
                        'carte', 'peinture')),
        -- lieu le plus précis connu : un site est dans une commune, une commune dans le département
        CHECK (site_id IS NULL OR commune IS NOT NULL),
        CHECK (commune IS NULL OR starts_with(commune, departement)),
        -- les licences CC BY-SA imposent de citer l'auteur et la source
        CHECK (NOT affichable OR (auteur IS NOT NULL AND page_url IS NOT NULL))
    )
    """,
    """
    -- Routes supposées : carte et agent seulement, ni vérité terrain ni exclusion d'apprentissage
    CREATE TABLE IF NOT EXISTS itineraires (
        id             VARCHAR PRIMARY KEY,  -- source:identifiant, ex : itinere:28931
        nom            VARCHAR NOT NULL,
        type           VARCHAR,
        certitude      VARCHAR NOT NULL,     -- Itiner-e : Certain, Conjectured, Hypothetical
        periode_texte  VARCHAR,
        periode_source VARCHAR,
        source_id      VARCHAR NOT NULL REFERENCES sources(id),
        notes          VARCHAR,
        geometrie_wkt  VARCHAR NOT NULL,     -- tracé en WKT, Lambert 93
        CHECK (certitude IN ('certain', 'supposé', 'hypothétique'))
    )
    """,
    """
    -- Notices Mérimée des Monuments historiques de `sites`, pour l'outil notice_monument
    CREATE TABLE IF NOT EXISTS monuments (
        id                   VARCHAR PRIMARY KEY REFERENCES sites(id),  -- référence Mérimée
        titre                VARCHAR NOT NULL,
        protection           VARCHAR NOT NULL,  -- classé MH, inscrit MH, … partiellement
        dates_protection     VARCHAR NOT NULL,  -- « 1943/09/16 : classé MH », texte de la notice
        precision_protection VARCHAR,           -- parties protégées, parcelles, arrêté
        statut_juridique     VARCHAR,           -- propriétaire : commune, État, propriété privée
        observations         VARCHAR,
        historique           VARCHAR,
        siecles              VARCHAR,           -- campagne principale de construction
        domaine              VARCHAR,
        mise_a_jour          DATE,              -- dernière mise à jour de la notice
        notice_url           VARCHAR NOT NULL,  -- page POP de la notice
        emprise_m2           DOUBLE NOT NULL,   -- surface de l'emprise AC1
        emprise_source       VARCHAR NOT NULL   -- servitude AC1 et date d'extraction
    )
    """,
    """
    -- Objets de la BD TOPO sur les dalles (couches BDTOPO_COUCHES), pour l'outil objets_ign_autour
    CREATE TABLE IF NOT EXISTS objets_ign (
        id            VARCHAR PRIMARY KEY,  -- identifiant BD TOPO (cleabs)
        couche        VARCHAR NOT NULL,     -- table de la BD TOPO, ex : construction_lineaire
        nature        VARCHAR,
        toponyme      VARCHAR,              -- null si la couche ou l'objet n'a pas de nom
        precision_m   DOUBLE,               -- précision planimétrique annoncée par l'IGN
        geometrie_wkt VARCHAR NOT NULL,     -- WKT 2D, Lambert 93
        x_min         DOUBLE NOT NULL,      -- rectangle englobant : premier tri, avant shapely
        y_min         DOUBLE NOT NULL,
        x_max         DOUBLE NOT NULL,
        y_max         DOUBLE NOT NULL
    )
    """,
    f"""
    -- Passages des textes du corpus RAG (sources.corpus) : lien vers la source pour la licence
    CREATE TABLE IF NOT EXISTS chunks (
        id               VARCHAR PRIMARY KEY,  -- <source_id>:<rang sur 4 chiffres>, ex : rolland1963:0003
        source_id        VARCHAR NOT NULL REFERENCES sources(id),
        rang             INTEGER NOT NULL,     -- ordre du passage dans le document, à partir de 0
        page_debut       INTEGER,              -- page du fichier (1 = première, couverture comprise) ;
        page_fin         INTEGER,              -- null pour un texte brut (.txt), sans pages
        imprimee_debut   INTEGER,              -- pagination de la publication ; null si non retrouvée
        imprimee_fin     INTEGER,
        texte            VARCHAR NOT NULL,
        empreinte        VARCHAR NOT NULL,     -- SHA-256 du texte : embedding recalculé s'il change
        embedding        FLOAT[{EMBEDDING_DIM}],  -- null tant que non calculé
        modele           VARCHAR,              -- modèle de l'embedding
        CHECK (page_debut <= page_fin),
        CHECK ((page_debut IS NULL) = (page_fin IS NULL)),
        CHECK ((embedding IS NULL) = (modele IS NULL))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS detections (
        id             INTEGER PRIMARY KEY,               -- identifiant interne
        run_id         VARCHAR,                           -- UUID du run MLflow associé (métriques + hyperparamètres)
        dalle_id       INTEGER REFERENCES dalles(id),     -- dalle sur laquelle la structure a été détectée
        site_id        VARCHAR REFERENCES sites(id),      -- site archéologique correspondant, null si non validé
        x_centroid     DOUBLE,                            -- centroïde X du polygone détecté, en LAMB93
        y_centroid     DOUBLE,                            -- centroïde Y du polygone détecté, en LAMB93
        geometrie_wkt  VARCHAR,                           -- contour de la détection en WKT POLYGON LAMB93
        score          DOUBLE,                            -- score de confiance du modèle [0.0 – 1.0]
        modele         VARCHAR,                           -- nom du modèle utilisé, ex : 'RandomForest_v1'
        date_detection TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        vrai_positif   BOOLEAN                            -- validation terrain : TRUE | FALSE | NULL (non encore vérifié)
    )
    """,
]


def init_db(db_path: Path = DB_PATH) -> duckdb.DuckDBPyConnection:
    """Ouvre la base (créée si besoin) et crée les tables qui manquent ; renvoie la connexion.

    Les tables déjà présentes ne sont pas modifiées (``CREATE TABLE IF NOT EXISTS``) : un
    changement de schéma demande de supprimer la table, ou la base, puis de la remplir à nouveau.

    Parameters
    ----------
    db_path : Path
        Fichier de la base ; ses dossiers sont créés si besoin.

    Returns
    -------
    duckdb.DuckDBPyConnection
        Connexion en écriture, à fermer par l'appelant.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = duckdb.connect(str(db_path))
    for ddl in _TABLES:
        conn.execute(ddl)
    return conn


if __name__ == "__main__":
    conn = init_db()
    tables = conn.execute("SHOW TABLES").fetchall()
    print("Tables créées :", [t[0] for t in tables])
    conn.close()
