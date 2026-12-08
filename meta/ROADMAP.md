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

| Sem. | Dates | Contenu | Critère de sortie |
|------|-------|---------|-------------------|
| S1 🔄 | 7–13 déc. | Mise à jour des docs (½ journée au plus). Table `sites` minimale : 9 MH (Mérimée), emprises AC1, rempart principal. Corpus RAG **sous licence ouverte uniquement** (notices Mérimée, Wikipédia, articles en libre accès), licence notée par document. Indexation DuckDB (`fts` + `vss`). ArkeOpen (2 h max, sinon S4) : export CSV de Saint-Blaise ; périodes, types et bibliographie rattachés aux entités `sites` par une table de correspondance versionnée ; **coordonnées ArkeOpen jamais utilisées** comme géométrie ni comme positifs | requête `sites` et recherche RAG testées (`pytest`) ; chaque enregistrement ArkeOpen rattaché ou exclu avec motif |
| S2 ⬜ | 14–20 déc. | Serveur MCP, 3 outils : `sites` (requête spatiale), Mérimée / AC1, BD TOPO. Agent LangGraph + API Mistral, réponses avec sources. Traçage MLflow 3 | l'agent répond avec sources sur 10 sites connus |
| S3 ⬜ | 21 déc.–3 janv. | Jeu d'évaluation (~30 questions) : fidélité des citations, période, refus hors sujet, **refus de toute localisation d'anomalie inconnue**. Métriques agent (latence, tokens, erreurs) vers Prometheus si le scrape depuis minikube marche sous WSL2 (sinon traces MLflow seules). Vitrine Streamlit en ligne : carte du relief (ombrage multidirectionnel tiré du MNT, emprise des 55 dalles, fichiers allégés pour Streamlit Cloud), clic → agent (outils interrogés par point + rayon). Optionnel, premier à sauter si S3 déborde : Mistral vs Ollama sur le même jeu | **démo en ligne + rapport d'évaluation** ; clic sur 5 sites connus → explication sourcée |
| S4 ⬜ | 4–10 janv. | Table `sites` complète depuis *Gallia* 2026 Fig. 1 (géoréférencée), avec `visible_mnt`. Masque bâti BD TOPO + AC1, tampon fixe documenté (surface utile du gain). Couches `rvt-py` multi-échelle ; test des visualisations sur 5 structures connues. Référence « relief local » | gain de la référence mesuré |
| S5 ⬜ | 11–17 janv. | Une méthode (Isolation Forest **ou** autoencodeur) ; tri connu / IGN / moderne / inconnu. Outil MCP « contexte d'une détection », **local uniquement** | courbes de gain comparées ; une figure |
| S6 ⬜ | 18–24 janv. | README final (résultats, figure, lien démo, section « Au-delà de l'archéologie »). Courte vidéo filtrée sur les sites connus. Gel | projet figé |

Détail S4 (géoréférencement, QGIS, polynomiale 1, EPSG:2154, points de calage sur le MNT
ombré, `.points` versionnés) : Fig. 1 *Gallia* 2026 (plan principal), plan du BCH (remparts
par période), plan de visite 2012 (nord vers la gauche ; 20 points numérotés). Contrôles :
enceinte près de 5 ha, rempart hellénistique > 450 m, face C de la tour méridionale 14,90 m
(`explore/controle_qgis.md`, section 2).

## Actions manuelles

- **S1** : compte Mistral (plan Experiment, entraînement désactivé), clé dans `.env`.
- **S3** : Streamlit Community Cloud relié à GitHub, clé Mistral dans les secrets Streamlit.
- **S4** : dossier Drive privé du second remote DVC (avant la première sortie de détection).
- **Hors planning** : Remonter le temps (missions couvrant Saint-Mitre : dates, échelles,
  clichés antérieurs à 1935 ?) ; contacts LidArchéo (Rémi Landois, ARTEHIS) / SRA PACA.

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
