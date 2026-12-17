# Projet LiDAR Archéologie — contexte Claude Code

## Objectif
Révéler les traces anciennes du relief (jusqu'au XIXe siècle inclus) à partir du LiDAR HD de
l'IGN, et estimer pour chacune la probabilité qu'elle soit historique.
- **Grand public** : carte du relief cliquable + agent (LangGraph + RAG) qui explique les sites
  connus — nature, période, sources citées. Aucune anomalie inconnue publiée.
- **Professionnels** : détection d'anomalies, tri connu / cartographié IGN / moderne / inconnu.
  P(historique) calibré et relecture : v2.
- **v1** : les 56 dalles de Saint-Blaise (Saint-Mitre-les-Remparts, 13), gel fin janvier 2027,
  sans coût d'infrastructure. Ordre : agent sur sites connus (S1–S3), puis détection (S4–S5).

→ Planning : `meta/ROADMAP.md` · Choix : `meta/DECISIONS.md` (« 2026-12 — Recentrage »).

## Règles impératives
- **Aucune coordonnée d'anomalie inconnue dans un fichier versionné, un log ou un rapport** ;
  aucune image d'anomalie inconnue, même sans coordonnées (modèle de menace, `DECISIONS.md`).
- Détections, cartes de score, labels, poids, artefacts MLflow : remote DVC privé, jamais Git.
- Secrets (`.env`, `.streamlit/secrets.toml`, `.dvc/config.local`) jamais commités.
- Corpus RAG public : textes sous licence ouverte ou Creative Commons non commerciale (CC BY-NC,
  CC BY-NC-SA) uniquement, licence notée par document et affichée à chaque citation.
- Lien externe écrit seulement après vérification (HTTP 200), sinon marqué « à vérifier ».
- Paquets installés dans le Dev Container (`uv`), jamais sur WSL2.

## Stack
- **Environnement** : Windows 11 + WSL2 Ubuntu 24.04, Dev Container (utilisateur `ubuntu`),
  GPU RTX 5070 Ti 12 Go (CUDA), Python 3.12, uv
- **Qualité** : ruff (lint + format), mypy strict, pytest + pytest-cov
- **Données** : laspy, scipy, rasterio, geopandas ; `rvt-py` (SVF, openness, relief local, pente)
- **Détection** : relief local, puis Isolation Forest (scikit-learn) **ou** autoencodeur (PyTorch)
- **Agent** : LangGraph ; outils exposés par un serveur **MCP** (SDK Python `mcp`, consommé via
  `langchain-mcp-adapters`) ; LLM Ministral 3 14B par Ollama (conteneur Docker, local), servi aussi
  à la vitrine par un tunnel quand le poste est allumé ; embeddings `multilingual-e5-small` (`fastembed`)
- **Vitrine** : Streamlit Community Cloud (carte et fiches, à toute heure) + agent servi depuis le
  poste (`DECISIONS.md`, « Vitrine : montage mixte »)
- **Base** : DuckDB (`dalles`, `sites`, `monuments`, `objets_ign`, `detections`, `chunks`,
  `mentions_lieu`, `mentions_periode` ; extension `fts` ; `vss` et `spatial` si besoin)
- **MLOps** : DVC (`dvc repro` ; Google Drive public + privé), MLflow 3 (traçage, évaluation de
  l'agent ; PostgreSQL sur minikube)
- **Infrastructure** : Docker, Kubernetes (minikube local : MLflow, Prometheus, Grafana),
  Terraform (GitHub : protection de `main`, secret CI), GitHub Actions
- **Retirés** : Prefect, BentoML, Evidently (v2), Hugging Face Spaces, bucket GCS

→ Architecture : `meta/ARCHITECTURE.md` · Sources : `meta/DATA.md` · Concepts : `meta/THEORY.md`
· Termes : `meta/GLOSSARY.md`.

## Structure
```
lidar/
├── CLAUDE.md, README.md        ← racine obligatoire
├── pyproject.toml, uv.lock     ← uv + ruff + mypy + pytest
├── dvc.yaml, dvc.lock          ← chaîne de données
├── Dockerfile, docker/, .devcontainer/, .github/workflows/
├── meta/                       ← ROADMAP, ARCHITECTURE, DATA, DECISIONS, THEORY, GLOSSARY
├── src/lidar_arch/             ← data/ (MNT, masque), db/ (DuckDB), rag/ (corpus), agent/ (serveur
│                                 MCP), evaluation/ (métriques)
├── tests/                      ← pytest
├── explore/                    ← notebooks d'exploration (figures), checklist QGIS
├── data/                       ← raw (DVC), reference (Git), external, processed (non versionnés)
├── k8s/                        ← MLflow, Prometheus, Grafana (minikube)
└── terraform/                  ← GitHub
```

## Conventions de code
- PEP8 strict (ruff), type hints (mypy strict), docstrings NumPy
- Opérations vectorielles numpy/pandas (pas de boucles Python)
- Fonctions courtes, nommage explicite
- Pas de nombres magiques → `src/lidar_arch/constants.py`
- `explore/` et notebooks : exploration uniquement → `.py` dans `src/` dès validation
