# LiDAR Archéologie — Saint-Blaise

Révéler les traces anciennes du relief (jusqu'au XIXe siècle inclus) à partir du LiDAR HD de
l'IGN, et estimer pour chacune la probabilité qu'elle soit historique.

- **Grand public** : une carte du relief cliquable ; au clic, un agent explique ce qui est connu
  autour du point (nature, période), sources citées. S'il n'y a rien de connu, il le dit.
- **Professionnels** : détection d'anomalies du relief, tri connu / cartographié IGN / moderne /
  inconnu. Probabilité d'être historique et relecture : v2.
- **v1** : les 56 dalles de Saint-Blaise (Saint-Mitre-les-Remparts, 13), gel fin janvier 2027.
  Aucune anomalie inconnue n'est publiée.

**Démo** : en ligne fin S3, le 10 janvier 2027 (Streamlit Community Cloud).

**Existant** : [Archistoire](https://www.culture.gouv.fr/thematiques/architecture/actualites-de-l-architecture/archistoire-une-appli-et-bientot-12-parcours-architecture-contemporaine-remarquable-acr)
(CAUE, parcours pour visiteurs), [POP](https://pop.culture.gouv.fr) / Mérimée (patrimoine
protégé) et [ArkeOpen](https://arkeopen.org) (chercheurs, requêtes par filtres). Ce projet ajoute
les questions libres, les sources citées et la lecture du relief sous la végétation.

```mermaid
flowchart LR
  L[LiDAR HD IGN] --> M[MNT 0,5 m] --> R[Couches RVT] --> D[Détection non supervisée] --> T[Tri : connu / IGN / moderne / inconnu]
  M --> O[Ombrage multidirectionnel] --> V[Vitrine Streamlit]
  S[Mérimée, AC1, BD TOPO, sites, corpus ouvert] --> P[Serveur MCP] --> A[Agent LangGraph + Mistral] --> V
  T -. privé .-> X[(DVC privé)]
```

## Résultats

À venir : rapport d'évaluation de l'agent (S3), courbes de gain des méthodes de détection (S5).

## Démarrage

```bash
git clone https://github.com/Lio-S/lidar && cd lidar
```

Ouvrir dans VS Code → **Reopen in Container**. Le container tourne en utilisateur `ubuntu`
(uid 1000) ; au démarrage, minikube, MLflow (http://localhost:5000), Grafana
(http://localhost:3000) et Prometheus (http://localhost:9090) sont lancés. Container créé avant
le passage en non-root : voir `meta/DECISIONS.md`, « Dev Container non-root ».

```bash
dvc pull          # dalles LiDAR (5,44 Go, Drive public en lecture)
dvc repro         # MNT de référence 0,5 m et masque bâti (dvc.yaml)
uv run pytest     # vérifie l'installation
```

## Contribuer

`main` est protégée : toute modification passe par une Pull Request, fusionnable si la CI
(`ruff → mypy → pytest → notebooks → build`) est verte.

Notebooks (`explore/`) : Git n'enregistre pas leurs sorties, sauf pour un notebook marqué
`sorties_versionnees` (données connues et publiées seulement ; `meta/DECISIONS.md`, « Notebooks »).
Relance : `uv run jupyter nbconvert --to notebook --execute --inplace explore/<notebook>.ipynb`.
Le Dev Container configure ce filtre ; pour un clone ouvert hors du conteneur :

```bash
git config filter.sans-sorties.clean "python3 src/lidar_arch/sorties_notebook.py"
git config filter.sans-sorties.smudge cat
git config filter.sans-sorties.required true
```

```bash
git switch main && git pull
git switch -c <type>/<sujet>                 # ex. docs/roadmap, feat/agent
uv run ruff check . && uv run ruff format --check . && uv run mypy src/ && uv run pytest
git add <fichiers> && git commit -m "Description courte"
git push -u origin <type>/<sujet> && gh pr create --fill
gh pr merge --squash --delete-branch         # une fois la CI verte
```

**Données** : jamais par Git. Après modification de `data/` : `dvc add`, `dvc push`, puis
commiter le `.dvc` mis à jour. Ce qui ne va jamais sur GitHub : `meta/DATA.md`.

**Accès en écriture au Drive DVC** (contributeur : accès Éditeur au dossier ; propriétaire :
client OAuth « Application de bureau » de la console Google Cloud). Sans ces réglages, DVC
utilise son application OAuth par défaut, que Google bloque :
```bash
dvc remote modify --local gdrive gdrive_client_id 'ID_CLIENT'
dvc remote modify --local gdrive gdrive_client_secret 'CODE_SECRET'
dvc remote modify --local gdrive gdrive_user_credentials_file .dvc/tmp/gdrive-user-credentials.json
```
`--local` écrit dans `.dvc/config.local`, et le jeton va dans `.dvc/tmp/` : ignorés par Git,
conservés quand le container est reconstruit. Application en mode « Test » : le jeton expire
au bout de 7 jours et DVC répond `invalid_grant`. Supprimer alors le jeton : `dvc push` rouvre la
connexion dans le navigateur.
```bash
rm .dvc/tmp/gdrive-user-credentials.json
```

## Structure

```
├── meta/        # ROADMAP, ARCHITECTURE, DATA (sources), DECISIONS (historique des choix), THEORY, GLOSSARY
├── src/         # code (lidar_arch : data, db, rag, agent, evaluation)
├── tests/       # pytest
├── explore/     # notebooks d'exploration, checklist QGIS
├── data/        # raw (DVC), reference (Git), external et processed (non versionnés)
├── k8s/         # MLflow, Prometheus, Grafana (minikube)
└── terraform/   # GitHub (protection de main, secret CI)
```

Historique : le projet visait d'abord une classification supervisée ; il est passé en décembre
2026 à une détection non supervisée et à un agent sur les sites connus (`meta/DECISIONS.md`).
Sources et licences : `meta/DATA.md`.

## Licence

MIT
