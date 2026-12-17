# Roadmap — LiDAR Archéologie

Planning v1 : du 7 décembre 2026 au gel fin janvier 2027, sur les 56 dalles de Saint-Blaise.
Justifications : `DECISIONS.md` (« 2026-12 — Recentrage »). Statuts : ✅ fait · 🔄 en cours · ⬜ à faire.

## Acquis

- **Phase 0 — infrastructure** ✅ : Dev Container non-root, CI GitHub Actions (ruff → mypy →
  pytest → build Docker), DVC sur Google Drive, Terraform GitHub (protection de `main`, secret
  CI ; jeton GitHub valable jusqu'au 2027-03-19), minikube (MLflow + PostgreSQL, Prometheus,
  Grafana), schéma DuckDB.
- **Données** ✅ : 56 dalles IGN (5,44 Go, `dvc pull`) ; MNT de référence 0,5 m (TIN,
  `dvc repro`, validé dans QGIS) ; table `dalles` ; masque bâti provisoire (classe 6 + tampon
  2 m) ; inventaires BD TOPO 2023-03-15, Mérimée (9 Monuments historiques dans l'emprise) et
  AC1 (9/9 emprises) ; contrôle QGIS du masque (`explore/controle_qgis.md`).
- **Évaluation** ✅ : `src/lidar_arch/evaluation/metriques.py` (courbe et gain de Kvamme,
  kappa de Cohen), testé.

## Planning v1

| Sem. | Dates | Thème | Critère de sortie |
|------|-------|-------|-------------------|
| S1 🔄 | 7–13 déc. | Sites connus, corpus RAG | requête `sites` et recherche RAG testées (`pytest`) ; chaque enregistrement ArkeOpen rattaché ou exclu avec motif |
| S2 ⬜ | 14–20 déc. | Sites de la Fig. 1, serveur MCP, agent | l'agent répond avec sources sur 10 sites connus, en disant ce qui est visible et ce qui reste enfoui |
| S3 ⬜ | 4–10 janv. | Évaluation de l'agent, vitrine | **démo en ligne + rapport d'évaluation** ; clic sur 5 sites connus → fiche sourcée à toute heure, explication de l'agent (visible et encore enfoui) quand le poste est allumé |
| S4 ⬜ | 11–17 janv. | Sites complets, couches RVT, référence | gain de la référence mesuré |
| S5 ⬜ | 18–24 janv. | Détection et tri | courbes de gain comparées ; une figure |
| S6 ⬜ | 25–31 janv. | Finitions, gel | projet figé |

Chaque tâche a un livrable vérifiable (fichier, table, test ou mesure). *Manuel* : action hors
code.

### S1 — Sites connus, corpus RAG 🔄

- [x] Docs mises à jour pour le recentrage
- [x] Compte Mistral, clé dans `.env` — *manuel* ; l'API est payante depuis 2026-12 : utilisée seulement
  si la vitrine rédige en direct (S3, `DECISIONS.md`, « Modèles en local »)
- [x] Schéma `sites` révisé : id stable, nom, type, géométrie Lambert 93, période `debut` /
  `fin` + source, source, confiance ; `visible_mnt` vide jusqu'en S4
- [x] `src/lidar_arch/db/sites.py` : 9 Monuments historiques (Mérimée) avec leurs emprises AC1,
  remplissage idempotent comme `dalles`
- [x] Rempart principal de l'oppidum : géométrie Lambert 93 et source (trois phases,
  `sites_manuels.csv` ; contrôle QGIS : `explore/controle_qgis.md`, 2.1)
- [x] Requête spatiale `sites` (point + rayon → sites connus), testée
- [x] Liste versionnée des textes du corpus RAG, licence par document : 36 textes (`sources.csv`,
  colonne `corpus`), licences ouvertes ou CC non commerciales
- [x] Sept premiers textes téléchargés dans un navigateur et déposés dans
  `data/reference/corpus/` (`DATA.md`, « Corpus RAG ») — *manuel*
- [x] Pages Wikipédia utiles ajoutées à la liste : 13 pages (oppidum, Saint-Mitre, Fos-sur-Mer et son
  château, cinq étangs, Maritima, Avatiques, fosses mariennes, Henri Rolland), version citée par lien
  permanent, texte par `python -m lidar_arch.rag.wikipedia` (`DECISIONS.md`, « Wikipédia ») ; 7 de leurs
  images ajoutées à `images.csv`, rattachées au site, à la commune ou au département
- [x] Table `chunks` : découpage en passages, embeddings `multilingual-e5-small` en local, index `fts`
  + recherche vectorielle exacte (`DECISIONS.md`, « Recherche RAG ») ; 471 passages des 21 textes présents
- [x] Recherche RAG (plein texte + vectorielle, fusion RRF), testée (`pytest`) ; 14 questions de visiteur :
  bonne source parmi les 5 premiers passages pour les 14 (`explore/10_embeddings_rag.ipynb`),
  Wikipédia comprise
- [x] ArkeOpen (2 h max, sinon S4) : requête GraphQL sur les 56 dalles, attributs seulement
  (`explore/11_arkeopen.ipynb`) ; 39 enregistrements de 6 bases, 11 rattachés à `sites` dans
  `arkeopen_correspondance.csv`, 28 exclus avec motif (sites absents de `sites`, candidats S4) ;
  licences et DOI des bases dans `sources.csv` ; **coordonnées ArkeOpen jamais utilisées** comme
  géométrie ni comme positifs

### S2 — Sites de la Fig. 1, serveur MCP, agent ⬜

Géoréférencement (S2 et S4) : QGIS, polynomiale 1, EPSG:2154, points de calage sur le MNT
ombré, `.points` versionnés.

- [x] Fig. 1 *Gallia* 2026 géoréférencée (plan principal) : 19 points, erreur moyenne 1,2 m, barre
  de 50 m mesurée à 50,2 m
- [x] Trois sites ajoutés à `sites_manuels.csv` : village médiéval de Castelveyre, voies à
  ornières, nécropole rupestre (tombe par tombe) ; géométrie, période et source pour chacun
- [x] Voies à ornières et nécropole : tracés publiés refaits depuis des sources libres, tombes gardées en local
- [x] Route antique Arles – Maritima (Itiner-e, CC BY 4.0), table `itineraires`
- [ ] Tracés des sites contrôlés dans QGIS (`explore/controle_qgis.md`, 2.1 à 2.3) — *manuel*
- [x] Chaque site rattaché à un ensemble : Saint-Blaise (6), Village de Saint-Mitre (4), Fos-sur-Mer (3),
  Martigues (1)
- [x] Dalle `0866_6261` et site de Tholon ajoutés (`DECISIONS.md`, « Dalle `0866_6261` »)
- [x] Dalle `0866_6261` envoyée sur le Drive public (56 dalles présentes, MD5 de la
  nouvelle vérifié)
- [x] Raccords du MNT avec la nouvelle dalle contrôlés dans QGIS
- [x] Tables `sources` et `images` : sources (licence, date de vérification), 209 images des sites
  connus (métadonnées), dont 74 sous licence libre
- [ ] Plan du BCH : auteur, numéro de figure et licence lus dans un navigateur, reportés dans
  `sources.csv` — *manuel*
- [ ] `mentions_lieu` (passage → site) et `mentions_periode` (passage → intervalle PACTOLS,
  chaque borne avec sa source)
- [x] Serveur MCP (SDK `mcp`), outil `sites` (requête spatiale, images et sources du site), testé seul :
  `chercher_sites`, `sites_autour`, `fiche_site` (`src/lidar_arch/agent/`), testés en mémoire et en
  sous-processus stdio
- [x] Outil MCP Mérimée / AC1 (notice, protection, emprise), testé seul : `notice_monument`,
  table `monuments` (9 notices)
- [x] Outil MCP BD TOPO (objets cartographiés autour d'un point), testé seul : `objets_ign_autour`,
  table `objets_ign` (18 432 objets), liste privée de toponymes retirés
- [x] Ollama et un modèle Mistral à poids ouverts sur la RTX 5070 Ti : `ministral-3:14b` (Apache 2.0,
  Q4_K_M, 9,1 Go), Ollama dans Docker (`docker/ollama.sh`), 16 384 tokens de contexte entièrement sur
  le GPU ; appels d'outils parfois écrits en texte, à reconnaître dans l'agent (`DECISIONS.md`,
  « Modèle local »)
- [x] Agent LangGraph : outils MCP (`langchain-mcp-adapters`) + recherche RAG → rédaction
  par le modèle local → contrôle (sources citées, aucune anomalie inconnue) → réponse ou refus :
  adaptateur du projet (`mcp` 2.x), outil `chercher_passages`, recherche imposée avant la
  rédaction, contrôle des citations sans le modèle ; fidélité aux sources évaluée en S3
  (`DECISIONS.md`, « Agent LangGraph »)
- [ ] Traçage MLflow 3 (`mlflow.langchain.autolog()`) vers le MLflow de minikube, **traces
  privées** : refus de démarrer si l'adresse de suivi n'est pas locale, test à l'appui
  (`DECISIONS.md`, « Traces de l'agent »)
- [ ] 10 sites connus interrogés : réponses sourcées vérifiées

### S3 — Évaluation de l'agent, vitrine ⬜

Montage mixte (`DECISIONS.md`, « Vitrine : montage mixte ») : carte et fiches sur Streamlit Community
Cloud à toute heure, agent servi depuis le poste quand il est allumé.

- [ ] Jeu d'évaluation versionné (~30 questions) : fidélité des citations, période, refus hors
  sujet, **refus de toute localisation d'anomalie inconnue**
- [ ] Évaluation `mlflow.genai.evaluate()` et rapport d'évaluation (métriques et questions, aucune
  trace brute)
- [ ] Métriques de l'agent (latence, tokens, erreurs ; `prometheus_client`) et job de scrape
  Prometheus via `host.minikube.internal` ; si le scrape ne marche pas sous WSL2, traces MLflow
  seules
- [ ] Fond de carte : ombrage multidirectionnel tiré du MNT, emprise des 56 dalles, fichiers
  allégés pour Streamlit Cloud
- [ ] Base publique de la vitrine : tables publiques seulement (sites, monuments, sources, images,
  itinéraires, passages qui citent un site), allégée pour Streamlit Cloud ; moyen de la livrer à
  choisir
- [ ] Application Streamlit : carte cliquable → fiche sans rédaction, à toute heure ; agent appelé
  s'il répond, sinon fiche seule avec « agent hors ligne » ; questions libres seulement si l'agent
  répond
- [ ] Fiche d'un site : images libres affichées avec auteur et licence, les autres en lien ; passages
  qui citent le site ; sources de la fiche et liste complète des sources
- [ ] Service de l'agent sur le poste : question, ou point + rayon → réponse sourcée ; base publique,
  outils des sites connus seulement ; jeton partagé avec la vitrine, limite de débit ; aucun traçage
  MLflow des requêtes
- [ ] Tunnel sortant vers le service, aucun port ouvert sur la box : Cloudflare Tunnel ou Tailscale
  Funnel, conditions et gratuité à vérifier ; compte — *manuel*
- [ ] Streamlit Community Cloud relié à GitHub, adresse du service et jeton dans les secrets Streamlit
  — *manuel*
- [ ] Démo en ligne : clic sur 5 sites connus → fiche sourcée à toute heure ; explication de l'agent,
  visible et encore enfoui, quand le poste est allumé
- [ ] Capture de la vitrine publiée, mise à jour automatiquement : workflow GitHub Actions (à chaque
  fusion dans `main` et chaque semaine), Playwright dans la CI seulement, app réveillée si elle est
  en veille ; image poussée sur une branche `captures` (`main` est protégée) et affichée dans le
  README. Vitrine publiée seulement, jamais l'ébauche (tombes de la Fig. 1 de *Gallia*)

### S4 — Sites complets, couches RVT, référence ⬜

- [ ] Dossier Drive privé et second remote DVC, avant la première sortie de détection —
  *manuel*
- [ ] Plan du BCH géoréférencé (remparts par période), si sa licence le permet
- [ ] Plan de visite 2012 géoréférencé (nord vers la gauche ; 20 points numérotés)
- [ ] Contrôles : enceinte près de 5 ha, rempart hellénistique > 450 m, face C de la tour
  méridionale 14,90 m (`explore/controle_qgis.md`, 1.8 et 3.1)
- [ ] Table `sites` complète depuis les plans géoréférencés (carrières, rempart médiéval…), avec
  `visible_mnt`
- [ ] Sites publiés de l'emprise à examiner : Les Soires, Les Clapières, Les Emplaniers (Trément,
  HAL ; `DATA.md`, « Publications relevées »). Sites non aménagés pour la visite : avis du SRA avant de
  les localiser dans la vitrine
- [x] Masque : terrains de sport exclus, oppidum, rempart, Castelveyre et Tholon protégés
  (`explore/08_zones_masque.ipynb`)
- [ ] Masque : reste de la BD TOPO (bâtiments, cimetières, réservoirs), Hauture, Saint-Mitre, chapelle
  Saint-Michel ; tampon de 2 m à revoir pour la BD TOPO et les couches à 4 m (`DECISIONS.md`) ; surface
  utile du gain
- [ ] Tombes lues sur la Fig. 1 de *Gallia* (`data/external/gallia2026/`) placées sur le remote DVC privé
- [ ] Couches `rvt-py` 0,5 / 1 / 2 / 4 m (SVF, openness, relief local, pente) dans `dvc.yaml`
- [ ] Visualisations testées sur 5 structures connues
- [ ] Courbes de gain du hasard et de la référence « relief local »

### S5 — Détection et tri ⬜

- [ ] Choix entre Isolation Forest et autoencodeur, noté dans `DECISIONS.md`
- [ ] Patches qui touchent un site connu retirés de l'apprentissage (filtre automatique, testé), puis
  notés avec le reste du terrain (`DECISIONS.md`, « Place des sites connus »)
- [ ] Score par patch 64 × 64, exécutions suivies dans MLflow, sorties sur le remote privé
- [ ] Table `detections` et tri connu / cartographié IGN / moderne / inconnu (tolérance de « cartographié IGN » à fixer : tracés BD TOPO imprécis de plusieurs mètres, `DECISIONS.md`, « Masque bâti »)
- [ ] Critère « moderne probable » : marche nette, droite et de hauteur régulière, à 5 m au plus du
  masque bâti ou en bord de route BD TOPO (essai sur un muret : `explore/12_murs_modernes.ipynb`) ;
  seuils à valider sur d'autres murets connus ; critère du tri, jamais ajouté au masque (une
  restanque du XIXe siècle ou un mur restauré peuvent être aussi nets)
- [ ] Courbes de gain comparées (hasard, relief local, méthode retenue) ; une figure limitée
  aux sites connus
- [ ] Outil MCP « contexte d'une détection », **local uniquement** : avec le modèle local seulement,
  jamais l'API Mistral ni dans le service de la vitrine ; coordonnées masquées dans les traces

### S6 — Finitions, gel ⬜

- [ ] README final : résultats, figure, lien démo, section « Au-delà de l'archéologie »
- [ ] Courte vidéo filtrée sur les sites connus
- [ ] Gel de la v1

## Hors planning

- Remonter le temps : missions couvrant Saint-Mitre (dates, échelles, clichés antérieurs à
  1935 ?).
- Contacts LidArchéo (Rémi Landois, ARTEHIS) / SRA PACA.
- Saint-Pierre-lès-Martigues : non prioritaire, et hors des 56 dalles (`DECISIONS.md`,
  « Table `sites` minimale »).

## Points ouverts

- Travaux de M. Valenciano sur Ugium et Castelveyre (thèse 2015, rapports 2010 à 2023) : hors
  corpus sans l'accord de l'auteur ; rapports consultables à la DRAC PACA.
- Figures de l'article de *Gallia* 2026 et photos du dépliant, sous droits : lien seulement (Nakala : déjà
  libre, CC BY-SA 4.0 ; HAL `hal-05750431` : notice en CC BY-NC-ND 4.0). Les tracés publiés n'en dépendent
  plus (`DECISIONS.md`, « Voies à ornières et nécropole »).
- CI : exécuter `pytest` dans le container Docker dès que les tests lisent des données réelles
  (`DECISIONS.md`, « CI »).
- Licence du plan du BCH (`plan_archeologique.jpg`) : à vérifier sur OpenEdition ; si « tous
  droits réservés », le retirer de Git.

## v2

- Autres méthodes de détection et embeddings préentraînés (ImageNet / DINOv2)
- P(historique) calibré : apprentissage sur les traces visibles (`visible_mnt`), pondérées par leur
  confiance, sans leur position ; test sur un ensemble de sites jamais vu
- Interface pro de relecture, lot commun relu en aveugle, kappa, confirmation terrain
- Agent à toute heure, si d'autres personnes le demandent : API Mistral avec plafond de dépenses ou
  GPU loué ; modèle local vs API sur le jeu d'évaluation
- cAdvisor, `nvidia_gpu_exporter`, tableaux Grafana (dont source PostgreSQL MLflow)
- Photos historiques par millésime, Nakala, ZPPA
- Voies (squelettisation + chemins de moindre coût) ; photogrammétrie sur clichés anciens
- Prévision des vestiges enfouis (Patriarche via un partenaire) ; 3D (iTowns)
- Passage au département (MNT IGN 50 cm) :
  - à relancer tel quel : MNT et masque (`dvc repro`), table `dalles`, marge du masque
    (`explore/06_marge_masque.ipynb`), terrains de sport (`explore/08_zones_masque.ipynb`, sur les dalles de la
    table `dalles`)
  - à adapter : sites à protéger (`PROTEGES` dans `explore/08_zones_masque.ipynb`), liste des dalles (56 noms écrits à la main dans `download.py`, à remplacer par une requête
    WFS sur l'emprise), ensembles des Monuments historiques (9 références écrites à la main)
  - à ne pas refaire à la main : tracés de `sites_manuels.csv`, propres à Saint-Blaise ; ailleurs, Mérimée,
    AC1 et BD TOPO seulement
- Evidently (contrôle ponctuel avant un nouveau département)
