# Roadmap — LiDAR Archéologie

Planning v1 : du 7 décembre 2026 au gel fin janvier 2027, sur les 55 dalles de Saint-Blaise.
Justifications : `DECISIONS.md` (« 2026-12 — Recentrage »). Statuts : ✅ fait · 🔄 en cours · ⬜ à faire.

## Acquis

- **Phase 0 — infrastructure** ✅ : Dev Container non-root, CI GitHub Actions (ruff → mypy →
  pytest → build Docker), DVC sur Google Drive, Terraform GitHub (protection de `main`, secret
  CI ; jeton GitHub valable jusqu'au 2027-03-19), minikube (MLflow + PostgreSQL, Prometheus,
  Grafana), schéma DuckDB.
- **Données** ✅ : 55 dalles IGN (5,31 Go, `dvc pull`) ; MNT de référence 0,5 m (TIN,
  `dvc repro`, validé dans QGIS) ; table `dalles` ; masque bâti provisoire (classe 6 + tampon
  10 m) ; inventaires BD TOPO 2023-03-15, Mérimée (9 Monuments historiques dans l'emprise) et
  AC1 (9/9 emprises) ; contrôle QGIS du masque (`explore/controle_qgis.md`).
- **Évaluation** ✅ : `src/lidar_arch/evaluation/metriques.py` (courbe et gain de Kvamme,
  kappa de Cohen), testé.

## Planning v1

| Sem. | Dates | Thème | Critère de sortie |
|------|-------|-------|-------------------|
| S1 🔄 | 7–13 déc. | Sites connus, corpus RAG | requête `sites` et recherche RAG testées (`pytest`) ; chaque enregistrement ArkeOpen rattaché ou exclu avec motif |
| S2 ⬜ | 14–20 déc. | Serveur MCP, agent | l'agent répond avec sources sur 10 sites connus |
| S3 ⬜ | 4–10 janv. | Évaluation de l'agent, vitrine | **démo en ligne + rapport d'évaluation** ; clic sur 5 sites connus → explication sourcée |
| S4 ⬜ | 11–17 janv. | Sites complets, couches RVT, référence | gain de la référence mesuré |
| S5 ⬜ | 18–24 janv. | Détection et tri | courbes de gain comparées ; une figure |
| S6 ⬜ | 25–31 janv. | Finitions, gel | projet figé |

Chaque tâche a un livrable vérifiable (fichier, table, test ou mesure). *Manuel* : action hors
code, faite par le porteur du projet.

### S1 — Sites connus, corpus RAG 🔄

- [x] Docs mises à jour pour le recentrage
- [ ] Compte Mistral (plan Experiment, entraînement désactivé), clé dans `.env` — *manuel*
- [x] Schéma `sites` révisé : id stable, nom, type, géométrie Lambert 93, période `debut` /
  `fin` + source, source, confiance ; `visible_mnt` vide jusqu'en S4
- [x] `src/lidar_arch/db/sites.py` : 9 Monuments historiques (Mérimée) avec leurs emprises AC1,
  remplissage idempotent comme `dalles`
- [x] Rempart principal de l'oppidum : géométrie Lambert 93 et source (rempart hellénistique,
  `sites_manuels.csv` ; contrôle QGIS : `explore/controle_qgis.md`, 1.8)
- [x] Requête spatiale `sites` (point + rayon → sites connus), testée
- [ ] Corpus RAG **sous licence ouverte uniquement** (notices Mérimée, Wikipédia, articles en
  libre accès) : liste versionnée, lien vérifié et licence par document
- [ ] Table `chunks` : découpage en passages, embeddings, index `fts` + `vss`
- [ ] Recherche RAG (plein texte + vectorielle), testée
- [ ] ArkeOpen (2 h max, sinon S4) : export CSV de Saint-Blaise ; périodes, types et
  bibliographie rattachés à `sites` dans `arkeopen_correspondance.csv`, ou exclus avec motif ;
  **coordonnées ArkeOpen jamais utilisées** comme géométrie ni comme positifs

### S2 — Serveur MCP, agent ⬜

- [ ] `mentions_lieu` (passage → site) et `mentions_periode` (passage → intervalle PACTOLS,
  chaque borne avec sa source)
- [ ] Serveur MCP (SDK `mcp`), outil `sites` (requête spatiale), testé seul
- [ ] Outil MCP Mérimée / AC1 (notice, protection, emprise), testé seul
- [ ] Outil MCP BD TOPO (objets cartographiés autour d'un point), testé seul
- [ ] Agent LangGraph : outils MCP (`langchain-mcp-adapters`) + recherche RAG → rédaction
  Mistral → contrôle (sources citées, aucune anomalie inconnue) → réponse ou refus
- [ ] Traçage MLflow 3 (`mlflow.langchain.autolog()`) vers le MLflow de minikube
- [ ] 10 sites connus interrogés : réponses sourcées vérifiées

### S3 — Évaluation de l'agent, vitrine ⬜

- [ ] Jeu d'évaluation versionné (~30 questions) : fidélité des citations, période, refus hors
  sujet, **refus de toute localisation d'anomalie inconnue**
- [ ] Évaluation `mlflow.genai.evaluate()` et rapport d'évaluation
- [ ] Métriques de l'agent (latence, tokens, erreurs ; `prometheus_client`) et job de scrape
  Prometheus via `host.minikube.internal` ; si le scrape ne marche pas sous WSL2, traces MLflow
  seules
- [ ] Fond de carte : ombrage multidirectionnel tiré du MNT, emprise des 55 dalles, fichiers
  allégés pour Streamlit Cloud
- [ ] Application Streamlit : carte cliquable → agent (outils interrogés par point + rayon)
- [ ] Streamlit Community Cloud relié à GitHub, clé Mistral dans les secrets Streamlit —
  *manuel*
- [ ] Démo en ligne : clic sur 5 sites connus → explication sourcée
- [ ] Optionnel, premier à sauter si S3 déborde : Mistral vs Ollama sur le même jeu

### S4 — Sites complets, couches RVT, référence ⬜

Géoréférencement : QGIS, polynomiale 1, EPSG:2154, points de calage sur le MNT ombré, `.points`
versionnés.

- [ ] Dossier Drive privé et second remote DVC, avant la première sortie de détection —
  *manuel*
- [ ] Fig. 1 *Gallia* 2026 géoréférencée (plan principal)
- [ ] Plan du BCH géoréférencé (remparts par période), si sa licence le permet
- [ ] Plan de visite 2012 géoréférencé (nord vers la gauche ; 20 points numérotés)
- [ ] Contrôles : enceinte près de 5 ha, rempart hellénistique > 450 m, face C de la tour
  méridionale 14,90 m (`explore/controle_qgis.md`, section 2)
- [ ] Table `sites` complète depuis les plans géoréférencés, avec `visible_mnt`
- [ ] Masque bâti BD TOPO + AC1, tampon fixe documenté ; surface utile du gain
- [ ] Couches `rvt-py` 0,5 / 1 / 2 / 4 m (SVF, openness, relief local, pente) dans `dvc.yaml`
- [ ] Visualisations testées sur 5 structures connues
- [ ] Courbes de gain du hasard et de la référence « relief local »

### S5 — Détection et tri ⬜

- [ ] Choix entre Isolation Forest et autoencodeur, noté dans `DECISIONS.md`
- [ ] Score par patch 64 × 64, exécutions suivies dans MLflow, sorties sur le remote privé
- [ ] Table `detections` et tri connu / cartographié IGN / moderne / inconnu
- [ ] Courbes de gain comparées (hasard, relief local, méthode retenue) ; une figure limitée
  aux sites connus
- [ ] Outil MCP « contexte d'une détection », **local uniquement**

### S6 — Finitions, gel ⬜

- [ ] README final : résultats, figure, lien démo, section « Au-delà de l'archéologie »
- [ ] Courte vidéo filtrée sur les sites connus
- [ ] Gel de la v1

## Hors planning

- Remonter le temps : missions couvrant Saint-Mitre (dates, échelles, clichés antérieurs à
  1935 ?).
- Contacts LidArchéo (Rémi Landois, ARTEHIS) / SRA PACA.

## Points ouverts

- CI : exécuter `pytest` dans le container Docker dès que les tests lisent des données réelles
  (`DECISIONS.md`, « CI »).
- Licence du plan du BCH (`plan_archeologique.jpg`) : à vérifier sur OpenEdition ; si « tous
  droits réservés », le retirer de Git.

## v2

- Autres méthodes de détection et embeddings préentraînés (ImageNet / DINOv2)
- P(historique) calibré
- Interface pro de relecture, lot commun relu en aveugle, kappa, confirmation terrain
- Ollama vs Mistral (si non fait en S3)
- cAdvisor, `nvidia_gpu_exporter`, tableaux Grafana (dont source PostgreSQL MLflow)
- Photos historiques par millésime, Nakala, ZPPA
- Calibration du tampon du masque bâti par la rugosité du MNT
- Voies (squelettisation + chemins de moindre coût) ; photogrammétrie sur clichés anciens
- Prévision des vestiges enfouis (Patriarche via un partenaire) ; 3D (iTowns)
- Passage au département (MNT IGN 50 cm)
- Evidently (contrôle ponctuel avant un nouveau département)
