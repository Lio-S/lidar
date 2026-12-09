"""Initialisation du schéma DuckDB — tables dalles, sites, detections."""

from pathlib import Path

import duckdb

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
    """Crée les tables si elles n'existent pas et retourne la connexion."""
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
