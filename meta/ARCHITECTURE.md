# Architecture — LiDAR Archéologie

Vue d'ensemble technique. Justifications : `DECISIONS.md` ; planning : `ROADMAP.md`.

## Vue globale

```mermaid
flowchart LR
  subgraph LOCAL["Poste local — WSL2 + Dev Container"]
    CHAINE["Chaîne de détection<br/>dvc repro"]
    DB[("DuckDB<br/>dalles · sites · detections · chunks")]
    MCP["Serveur MCP<br/>outils de l'agent"]
    AGENT["Agent LangGraph"]
    SVC["Service public de l'agent<br/>base publique, sites connus"]
    subgraph K8S["minikube"]
      MLF["MLflow 3 + PostgreSQL"]
      PROM["Prometheus"] --> GRAF["Grafana"]
    end
  end
  IGN["IGN : LiDAR HD, BD TOPO,<br/>photos historiques (WMTS)"] --> CHAINE
  CULT["Culture : Mérimée,<br/>AC1 (API Carto GPU)"] --> DB
  DOCS["Sources documentaires<br/>licence ouverte ou CC NC, ArkeOpen (attributs)"] --> DB
  CHAINE --> DB
  DB --> MCP --> AGENT
  AGENT <--> OLLAMA["Ministral 3 14B<br/>(Ollama, conteneur Docker)"]
  AGENT -. traces .-> MLF
  AGENT -. métriques .-> PROM
  CHAINE <--> DRIVEPUB[("Drive DVC public<br/>LiDAR brut")]
  CHAINE <--> DRIVEPRIV[("Drive DVC privé<br/>annotations, détections, modèles")]
  LOCAL -- git push --> GH["GitHub : code, CI,<br/>Terraform (protection de main)"]
  GH --> ST["Streamlit Community Cloud<br/>vitrine publique"]
  ST -.->|tunnel sortant, poste allumé| SVC --> AGENT
```

Ce qui est public : code, docs, LiDAR brut, sites connus et protégés. Ce qui reste privé
(modèle de menace, `DECISIONS.md`) : détections, cartes de score, labels, poids, artefacts MLflow.

## Chaîne de détection

```
data/raw/lidar/*.copc.laz (56 dalles, DVC public)
  → MNT 0,5 m (TIN des points sol)                          src/lidar_arch/data/dtm.py      ✅
  → masque : (bâti hors sites protégés) OU terrains de sport src/lidar_arch/data/building_mask.py
  → couches rvt-py multi-échelle 0,5 / 1 / 2 / 4 m          SVF, openness, relief local, pente
                                                            (jamais d'ombrage en entrée)
  → score par patch 64 × 64 : hasard | relief local | Isolation Forest ou autoencodeur
  → courbe de gain sur les sites connus                     src/lidar_arch/evaluation/       ✅
  → table detections + tri : connue (sites, Mérimée, AC1) | cartographiée IGN
                              (BD TOPO construction_lineaire) | moderne | inconnue
  → sorties privées : data/processed/scores/, models/, DVC privé
```

Orchestration : `dvc repro` (`dvc.yaml`), une étape par produit ; suivi des essais dans MLflow.

## Agent

```mermaid
flowchart LR
  Q["Question libre<br/>ou clic (point + rayon)"] --> C["Clic : sites_autour,<br/>objets_ign_autour"]
  Q --> P["chercher_passages<br/>(toujours)"]
  C --> P
  P --> M["Ministral 3 14B<br/>outils au choix, 6 appels au plus"]
  M -- outils MCP --> O["fiche_site, notice_monument,<br/>chercher_sites, chercher_passages…"]
  O --> M
  M --> V{"Contrôle sans le modèle :<br/>citations rendues par les outils,<br/>aucune coordonnée ?"}
  V -- oui --> A["Réponse sourcée<br/>(sources numérotées, licence)"]
  V -- "non, 1re fois" --> M
  V -- non --> REF["Refus fixe"]
```

- **Serveur MCP** (SDK Python `mcp`) entre l'agent et DuckDB : l'agent n'accède aux données que
  par les outils ; outils testables sans l'agent avec tout client MCP, consommés par LangGraph via
  un adaptateur du projet (`agent/adaptateur.py`, `DECISIONS.md`, « Agent LangGraph »). Serveur
  `lidar-arch` en stdio (`python -m lidar_arch.agent.serveur`), base ouverte en lecture seule à
  chaque appel.
- **Graphe** (`agent/graphe.py`) : clic → `sites_autour` et `objets_ign_autour` appelés sans le
  modèle ; recherche dans le corpus toujours faite avant la rédaction ; le modèle appelle les outils
  qu'il veut, puis rédige ; contrôle des citations et des coordonnées sans le modèle
  (`agent/citations.py`), une réécriture puis refus ; `[HORS_SUJET]` → refus fixe. Commande
  `python -m lidar_arch.agent.repondre` ; refus de démarrer si LangSmith est activé.
- Outils sur les sites connus (`agent/outils_sites.py`, réponses typées) : `chercher_sites` (mots
  du nom, du type ou de l'ensemble → sites du meilleur score), `sites_autour` (point Lambert 93 +
  rayon → sites du plus proche au plus loin, et si le point est dans les 56 dalles), `fiche_site`
  (nature, période et source, confiance, 10 images au plus avec le total, sources des images).
  Ni `notes` ni `geometrie_source` ; une image sous droits est donnée par sa page, jamais par son
  fichier ; aucune coordonnée journalisée (`DECISIONS.md`, « Serveur MCP »).
- Outils Mérimée et BD TOPO (`agent/outils_monuments.py`, `agent/outils_ign.py`) :
  `notice_monument` (référence Mérimée → protection, dates, statut, historique, emprise AC1,
  adresse POP), `objets_ign_autour` (point + rayon → objets nommés et le plus proche de chaque type
  sans nom ; routes et bâtiments ordinaires comptés seulement). La BD TOPO ne date rien ; liste
  privée de toponymes retirés (`DECISIONS.md`, « Outils Mérimée et BD TOPO »).
- Outil sur le corpus (`agent/outils_corpus.py`) : `chercher_passages` (question → passages et
  leurs sources, recherche RAG ; modèle d'embeddings chargé au premier appel).
- Outil « contexte d'une détection » (S5) : **local uniquement**, jamais déployé sur la vitrine.
- LLM : Ministral 3 14B (Apache 2.0, Q4_K_M) exécuté par Ollama dans le conteneur Docker
  `lidar-ollama` (`docker/ollama.sh`), en local : développement, évaluation. Port sur 127.0.0.1,
  modèles distants d'Ollama désactivés, 16 384 tokens de contexte sur le GPU (`DECISIONS.md`,
  « Modèle local »).
  Vitrine : le même modèle, servi depuis le poste par un tunnel quand il est allumé ; sinon fiche
  sans rédaction (`DECISIONS.md`, « Vitrine : montage mixte »).
- Embeddings : `intfloat/multilingual-e5-small` (MIT, 384 dimensions, ONNX par `fastembed`, sans
  PyTorch), en local seulement : Streamlit n'en a pas besoin, les questions libres passent par
  l'agent.

## Indexation RAG

Documents sous licence ouverte ou CC non commerciale (notices Mérimée, Wikipédia, articles), licence
notée par document → découpage en passages → table `chunks` (texte, source, licence, embedding)
→ index plein texte (`fts`) et recherche vectorielle exacte, fusionnés par rang réciproque → extraction des lieux (`mentions_lieu`,
rattachés à `sites`) et des périodes (`mentions_periode`, normalisées PACTOLS en intervalles
[début, fin], chaque borne avec sa source).

## Schéma DuckDB

| Table | Colonnes principales | État |
|-------|---------------------|------|
| `dalles` | id stable, nom, emprise, points par classe, densité sol, % nodata MNT, statut | ✅ remplie (56) |
| `sites` | id (référence Mérimée, `SB-…` ou `MA-…`), nom, ensemble (Saint-Blaise, Village de Saint-Mitre, Fos-sur-Mer, Martigues), type, période `debut` / `fin` (années) + texte et source, géométrie Lambert 93 (WKT) + source, source, confiance, `visible_mnt` | ✅ 14 sites (9 MH + 5 de `sites_manuels.csv`) ; S4 complète |
| `sources` | id, titre, auteur, année, adresse, licence, texte admis dans le RAG, statut et date de vérification | ✅ 67 sources, dont 49 textes admis dans le corpus (`sources.csv`) |
| `images` | lieu (site, sinon commune, sinon département), sujet, type, légende, année, auteur, source et repère, adresses, licence, `affichable` (déduit de la licence) | ✅ 216 images, 80 affichables (`images.csv`) |
| `itineraires` | id, nom, certitude, période, source, tracé Lambert 93 (WKT) ; carte et agent, jamais vérité terrain | ✅ 1 route (`itineraires.csv`) |
| `monuments` | id (référence Mérimée, clé de `sites`), titre, protection et dates, statut juridique, historique, siècles, mise à jour, adresse POP, surface et source de l'emprise AC1 | ✅ 9 notices |
| `objets_ign` | id IGN (`cleabs`), couche, nature, toponyme, précision, géométrie Lambert 93 (WKT) et rectangle englobant ; toponymes de la liste privée retirés | ✅ 18 432 objets BD TOPO, 16 couches |
| `detections` | dalle, géométrie, score, méthode, `run_id` MLflow, statut de tri ; `p_historique` et label de relecture prévus, **vides en v1** | S5, privée |
| `chunks` | source (licence lue dans `sources`), rang, pages du fichier et pages imprimées (vides pour un texte brut), texte, empreinte, embedding `multilingual-e5-small` | ✅ 471 passages des 21 textes présents (`db/chunks.py`, `rag/`) |
| `mentions_lieu` | chunk → site | S1–S2 |
| `mentions_periode` | chunk → intervalle PACTOLS | S1–S2 |

Extensions : `fts` ; `vss` (index HNSW) et `spatial` seulement si le volume l'exige (`sites` : WKT +
shapely ; recherche vectorielle : `DECISIONS.md`, « Recherche RAG »).
Base locale, régénérable, ignorée par Git (`src/lidar_arch/db/schema.py`, `dalles.py`,
`sites.py`, `images.py`, `monuments.py`, `objets_ign.py`, `chunks.py` ; découpage, embeddings, recherche et pages Wikipédia : `src/lidar_arch/rag/`).

## Interfaces

- **v1 — vitrine publique**, en montage mixte (`DECISIONS.md`, « Vitrine : montage mixte ») :
  - Streamlit Community Cloud, à toute heure : carte du relief cliquable (ombrage multidirectionnel
    tiré du MNT, emprise des 56 dalles, fichiers allégés) et fiche sans rédaction d'un site, lue
    dans une base publique ; ni LLM ni embeddings ;
  - service de l'agent sur le poste, quand il est allumé : question, ou point + rayon → réponse
    sourcée ; tunnel sortant, jeton partagé, limite de débit ; base publique et outils des sites
    connus seulement ; sinon « agent hors ligne » et fiche seule.
- **v2 — interface pro de relecture** : vignettes pré-calculées, touches 1–5, labels privés.

## Supervision

- **MLflow 3** : traçage de l'agent (`mlflow.langchain.autolog()`), évaluation
  (`mlflow.genai.evaluate()`), métriques système par exécution. Traces privées : MLflow local
  seulement, jamais exportées ni publiées, aucun traçage sur la vitrine (`DECISIONS.md`,
  « Traces de l'agent »).
- **Prometheus + Grafana** : en v1, job de scrape du processus agent (latence, tokens,
  erreurs ; `prometheus_client`) via `host.minikube.internal`, si le scrape marche sous WSL2.
- v2 : cAdvisor, `nvidia_gpu_exporter`, source PostgreSQL Grafana en lecture seule.

## CI, Kubernetes, Terraform

| Élément | Contenu |
|---------|---------|
| GitHub Actions (`.github/workflows/ci.yml`) | `uv sync --frozen` → ruff → ruff format → mypy → pytest → build Docker (cache GHA) ; check `ci` requis sur `main` |
| `k8s/mlflow/` | PostgreSQL 16 (PVC 1 Gi) ; MLflow `v3.18.0` (`mlflow db upgrade` au démarrage, `--allowed-hosts`, `--expose-prometheus`, PVC 5 Gi, NodePort 30500) |
| `k8s/monitoring/` | Prometheus v3.4.1 (rétention 30 j, scrape des pods annotés + MLflow) ; Grafana 12.0.1 (source Prometheus provisionnée) |
| `.devcontainer/post-start.sh` | démarre minikube, applique les manifests, port-forwards 5000 / 3000 / 9090, puis Ollama |
| `docker/ollama.sh` | conteneur Ollama 0.40.23 avec le GPU de WSL2 (`/dev/dxg`), port 11434 sur 127.0.0.1, volume `lidar-ollama`, modèle téléchargé s'il manque |
| `terraform/` | provider GitHub : protection de `main` (PR + check `ci`, admins inclus), secret `GDRIVE_CREDENTIALS_DATA` ; état et `*.tfvars` ignorés par Git |
| `Dockerfile` | `base` → `dev` (utilisateur `ubuntu`, entrypoint socket Docker) |

## Fichiers clés

| Fichier | Rôle |
|---|---|
| `pyproject.toml`, `uv.lock` | dépendances (uv), config ruff / mypy / pytest |
| `dvc.yaml`, `dvc.lock` | étapes `dtm` et `masque_bati` |
| `src/lidar_arch/constants.py` | chemins et paramètres (pas de nombres magiques) |
| `src/lidar_arch/evaluation/metriques.py` | courbe et gain de Kvamme, kappa de Cohen |
| `src/lidar_arch/db/sites.py` | table `sites`, requête spatiale `sites_proches` |
| `src/lidar_arch/agent/serveur.py` | serveur MCP (stdio) : outils sur les sites connus, les monuments, la BD TOPO et le corpus |
| `src/lidar_arch/agent/graphe.py` | agent LangGraph : clic, recherche imposée, modèle et outils, contrôle |
| `src/lidar_arch/agent/repondre.py` | commande de l'agent : question ou point → réponse sourcée |
| `data/reference/saint_blaise/sites_manuels.csv` | sites hors Mérimée (rempart de l'oppidum, Castelveyre, voies à ornières, nécropole, Tholon) |
| `data/reference/saint_blaise/masque_zones.csv` | zones du masque : terrains de sport à exclure, sites à protéger |
| `data/reference/saint_blaise/itineraires.csv` | routes antiques supposées (Itiner-e) |
| `data/reference/saint_blaise/arkeopen_correspondance.csv` | ArkeOpen → `sites` ou exclusion motivée |
| `explore/` | notebooks d'exploration (figures), checklist QGIS |
