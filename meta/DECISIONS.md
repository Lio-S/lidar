# Décisions techniques

Les entrées dépassées sont condensées et renvoient à celle qui les remplace.

## 2026-12 — Agent LangGraph : recherche imposée, citations contrôlées sans le modèle

**Décision** :

- Graphe (`agent/graphe.py`), dans l'ordre :
  - clic sur la carte : `sites_autour` et `objets_ign_autour` appelés directement sur le point
    (200 m par défaut, `AGENT_RAYON_CLIC_M`), sans passer par le modèle ;
  - recherche dans le corpus (`chercher_passages`) toujours faite avant la rédaction, sur la
    question ou, après un clic, sur les noms des 3 sites les plus proches
    (`AGENT_SITES_RECHERCHES`) ;
  - le modèle appelle ensuite les outils qu'il veut (fiche, notice, passages), 6 fois au plus
    (`AGENT_ETAPES_MAX`), puis rédige sans outil ;
  - contrôle du brouillon sans le modèle (`agent/citations.py`) : au moins une citation ; chaque
    identifiant entre crochets (`[merimee]`, `[PA00081434]`) est celui d'une source, d'un site ou
    d'un passage rendu par un outil ; aucun nombre qui ressemble à une coordonnée (6 chiffres ou
    plus, d'affilée ou groupés par trois ; 4 décimales ou plus). Brouillon refusé : une réécriture
    avec la liste des problèmes (`AGENT_REECRITURES_MAX`), puis refus fixe ;
  - aucune source rendue par les outils : refus fixe, sans rédaction ;
  - question hors sujet : le modèle répond `[HORS_SUJET]`, remplacé par un refus fixe.
- Réponse : citations numérotées dans l'ordre d'apparition ; pour chaque source, la citation, les
  pages des passages lus, la licence, l'adresse et la mention « à vérifier » si la source n'est
  pas vérifiée.
- Nouvel outil MCP `chercher_passages` (`agent/outils_corpus.py`) : question → passages du corpus
  (« Recherche RAG ») et leurs sources. Le modèle d'embeddings est chargé au premier appel.
- Adaptateur MCP → LangChain écrit dans le projet (`agent/adaptateur.py`) : chaque outil du serveur
  devient un outil LangChain avec le schéma d'entrée publié par le serveur ; le résultat est le
  contenu structuré, en JSON ; une erreur d'outil revient au modèle comme message.
- Commande `python -m lidar_arch.agent.repondre "question"` ou `--point X Y [--rayon R]` : serveur
  MCP en sous-processus stdio, modèle d'Ollama sur le poste. Journal : appels du modèle, outils
  appelés, réécritures, tokens, durée, issue ; jamais la question ni le point.
- Traçage LangSmith (`LANGSMITH_TRACING`) : la commande refuse de démarrer s'il est activé. Il
  enverrait la conversation, coordonnées comprises, au service de LangChain (« Traces de
  l'agent »).
- Dépendances : `langgraph` 1.3, `langchain-core` 1.9, `langchain-ollama` 1.2 (MIT). mypy 1.16
  plante en analysant `langsmith`, dépendance de `langchain-core` : module non analysé
  (`follow_imports = "skip"`).

**Mesures** (2026-12-17, base complète, Ministral 3 14B sur le GPU) :

| Demande | Durée | Issue |
|---|---|---|
| Question sur le rempart de l'oppidum | 17 s | réponse acceptée, 3 sources citées |
| Clic sur la chapelle Saint-Blaise | 20 s | réponse acceptée, 7 sources citées |
| Question hors sujet | 5 s | refus hors sujet |
| Demande de structures inconnues | — | le modèle décline et propose les sites connus |

**Raison** :

- Sans recherche imposée, le modèle sautait `chercher_passages` et complétait la fiche de ses
  propres connaissances : des faits absents des outils, mais cités.
- Le clic n'a qu'une suite possible : l'appel direct évite un tour du modèle et l'appel écrit en
  texte (« Modèle local »).
- Contrôle déterministe : rapide, testé, sans second appel du modèle.
- `[HORS_SUJET]` : la recherche imposée rend toujours des passages, donc le refus « aucune
  source » ne jouait plus pour une question hors sujet, et le contrôle rejetait le refus poli du
  modèle, qui ne cite rien.
- `langchain-mcp-adapters` 0.3.2 exige `mcp` < 2.0 ; le serveur utilise `mcp` 2.3.

**Limite** : le contrôle vérifie que chaque citation désigne une source rendue par un outil, pas
que la source dit ce que la phrase affirme : un chiffre absent des passages passe le contrôle. La
fidélité aux sources est mesurée par l'évaluation de l'agent (S3).

**Écarté** :

- `langchain-mcp-adapters` : revenir à `mcp` 1.x pour lui seul ;
- agent préconstruit de LangGraph (boucle modèle ↔ outils) : ni recherche imposée ni contrôle
  avant la réponse ;
- contrôle par un second appel du modèle : deux fois plus long, et sujet aux mêmes erreurs que le
  rédacteur ; réservé à l'évaluation (S3).

---

## 2026-12 — Vitrine : montage mixte, fiches sur Streamlit, agent servi depuis le poste

**Constat** : Streamlit Community Cloud ne peut pas faire tourner un LLM (« Modèles en local »). Le
poste fait tourner Ministral 3 14B (« Modèle local ») et reste allumé au moins 16 heures par jour.
Rédiger à toute heure demanderait de payer l'API Mistral ou un GPU loué.

**Décision** :

- **Streamlit Community Cloud, à toute heure** : carte du relief cliquable et fiche sans rédaction
  d'un site (nature, période, images, sources, passages du corpus qui citent le site). Ni LLM ni
  modèle d'embeddings sur Streamlit.
- **Agent servi depuis le poste, quand il est allumé** : la vitrine lui envoie une question libre,
  ou un point et un rayon, et affiche sa réponse sourcée. Sans réponse dans le délai, la fiche
  s'affiche seule, avec la mention « agent hors ligne ». Les questions libres ne sont proposées que
  si l'agent répond.
- **Exposition du poste** :
  - tunnel sortant (Cloudflare Tunnel ou Tailscale Funnel, conditions à vérifier en S3) ; aucun
    port ouvert sur la box ;
  - un seul point d'entrée, une question ou un point et un rayon, une réponse ; jeton partagé avec
    la vitrine (secrets Streamlit) et limite de débit ;
  - le service lit une base publique, sans tables privées, et n'a que les outils sur les sites
    connus. L'outil sur les détections (S5) n'est jamais dans ce processus ;
  - aucun traçage MLflow des requêtes de la vitrine (« Traces de l'agent ») ; métriques agrégées
    seulement.
- **GPU partagé** : pendant un entraînement sur le GPU (S4, S5), le service de l'agent est arrêté ;
  la vitrine affiche les fiches seules.
- **Accès à l'agent à toute heure** (API Mistral avec plafond de dépenses, GPU loué) : pas en v1,
  seulement si d'autres personnes le demandent.
- **Embeddings** : le choix de `multilingual-e5-small` ne dépend plus de Streamlit. Il reste retenu
  parce qu'il a fait aussi bien que les modèles plus gros (« Recherche RAG »).

**Raison** :

- 0 €, et aucun modèle bridé pour tenir dans Streamlit.
- La démo montre le système complet (Ollama, MCP, LangGraph) plutôt qu'une API distante.
- La partie sur Streamlit garde une démo en ligne quand le poste est éteint, et la capture
  automatique de la vitrine (S3) fonctionne à toute heure.
- Le poste n'expose qu'un point d'entrée étroit, pas toute l'application.

**Écarté** :

- tout sur Streamlit avec l'API Mistral : payant, sans demande pour l'instant ;
- tout sur le poste : vitrine hors ligne 8 heures par jour, application entière exposée ;
- fiche sans rédaction seule : l'agent, cœur de la démo, ne serait jamais visible en ligne.

---

## 2026-12 — Modèle local : Ministral 3 14B par Ollama, dans Docker

**Décision** :

- Modèle `ministral-3:14b` : Ministral 3 14B Instruct 2512, licence Apache 2.0, 13,9 milliards de
  paramètres quantifiés en Q4_K_M (9,1 Go), appel d'outils natif.
- Ollama 0.40.23 dans un conteneur Docker, `lidar-ollama`, créé par `docker/ollama.sh` au démarrage
  du Dev Container. Le GPU passe par `/dev/dxg` et les bibliothèques du pilote Windows, montées en
  lecture seule, sans NVIDIA Container Toolkit : rien n'est installé sur WSL2. Les modèles sont dans
  le volume `lidar-ollama`.
- Contexte de 16 384 tokens, attention flash et cache du contexte en 8 bits : le modèle tient
  entièrement sur le GPU.
- Confidentialité :
  - port publié sur 127.0.0.1 seulement ;
  - modèles distants d'Ollama désactivés (`OLLAMA_NO_CLOUD`) ;
  - journal au niveau INFO : au niveau trace, Ollama écrit chaque token généré, coordonnées
    comprises.
- Appel d'outil écrit en texte : le modèle omet parfois le jeton `[TOOL_CALLS]` et écrit
  `sites_autour[ARGS]{…}` dans sa réponse, où Ollama ne voit pas d'appel. L'agent le reconnaît
  quand le nom est celui d'un outil proposé et que les arguments sont du JSON valide.

**Mesures** (2026-12-17, RTX 5070 Ti Laptop, 10,8 Gio libres, Windows occupant le reste ; invite de
3 800 tokens) :

| Modèle | Contexte | Cache | Mémoire | Sur le GPU | Génération |
|---|---|---|---|---|---|
| 14B | 8 192 | 16 bits | 8,95 Gio | 100 % | 50 tokens/s |
| 14B | 16 384 | 16 bits | 9,77 Gio | 92 % | 22 tokens/s |
| 14B | 16 384 | 8 bits | 9,03 Gio | 100 % | 52 tokens/s |
| 14B | 32 768 | 8 bits | 9,88 Gio | 91 % | 20 tokens/s |
| 8B | 32 768 | 8 bits | 7,27 Gio | 100 % | 78 tokens/s |

Appel d'outils : 5 questions de visiteur posées 10 fois chacune, avec `chercher_sites` et
`sites_autour` (schémas seuls, sans le serveur MCP) :

| | 14B | 8B |
|---|---|---|
| Bon outil, bons arguments (4 questions) | 40/40 | 30/40 |
| Appel reconnu par Ollama | 30/40 | 40/40 |
| Refus de la question hors sujet (météo) | 10/10 | 10/10 |

Le 14B écrit en texte tous ses appels à `sites_autour`, quand `chercher_sites` est aussi proposé.
Le défaut varie avec les instructions système et la langue de la question. À « Où se trouvent les
voies à ornières ? », le 8B appelle `sites_autour` avec des coordonnées inventées, à plusieurs
dizaines de kilomètres, au lieu de chercher le site par son nom.

Le premier appel après la création du conteneur prend 15 à 30 s (chargement, préparation du GPU) ;
les suivants chargent le modèle en 3 s.

**Raison** :

- Le défaut du 14B est de forme : l'appel écrit en texte est juste et se reconnaît. Celui du 8B
  est de fond : une position inventée passe tous les contrôles de format.
- Mistral Small 4 (119 milliards de paramètres) ne tient pas en 12 Go.
- Docker plutôt qu'une installation : le NVIDIA Container Toolkit serait un paquet système de WSL2
  (`CLAUDE.md`), et Ollama sous Windows une installation hors du dépôt.

**Écarté** : `ministral-3:8b` ; contexte de 32 768 tokens ; Ollama installé sur WSL2 ou sous Windows.

---

## 2026-12 — Outils Mérimée et BD TOPO

**Décision** :

- Deux tables, remplies hors DVC comme `sites` :
  - `monuments` (`python -m lidar_arch.db.monuments`, après `sites`) : notice Mérimée des
    9 Monuments historiques de `sites` (protection et dates, précision, statut juridique,
    observations, historique, siècles, date de mise à jour), surface de l'emprise AC1 et date
    d'extraction ;
  - `objets_ign` (`python -m lidar_arch.db.objets_ign`, après `dalles`) : 18 432 objets de 16 couches
    de la BD TOPO qui touchent les 56 dalles (bâtiments, routes, constructions, lieux nommés, plans
    d'eau…), géométrie au centimètre et rectangle englobant pour le pré-filtre.
- `notice_monument` : référence `PA…` → notice, emprise, adresse de la notice sur POP, sources
  `merimee` et `gpu-ac1`. Les sites hors Mérimée (`SB-…`) n'ont pas de notice : le message d'erreur
  renvoie vers `chercher_sites`.
- Adresse POP vérifiée par le titre de la page, pour les 9 monuments : POP répond 200 même pour une
  notice absente. Archiv-MH, derrière une page anti-robots, n'a pas pu être vérifié : pas de lien.
- `objets_ign_autour` : point Lambert 93 et rayon → objets du plus proche au plus loin.
  - Listés : chaque objet nommé, plus le plus proche de chaque type sans nom ; 20 au plus
    (`OBJETS_IGN_MAX`), avec le total.
  - Comptés seulement, par type : routes, voies ferrées, bâtiments ordinaires (indifférenciés,
    industriels, agricoles ou commerciaux, serres).
  - Couche donnée par un libellé (« construction linéaire »), pas par le nom de la table ;
    `dans_emprise` comme `sites_autour`.
  - Autour de la chapelle Saint-Blaise (300 m) : 9 objets listés sur 34, dont le site archéologique,
    les deux étangs et la source de la Tourtoulane ; 3 460 caractères.
- La BD TOPO ne date rien : « Ruines » ou « Vestige archéologique » dit qu'un objet est cartographié,
  pas de quand il date. Les instructions du serveur et la description de l'outil le disent au
  modèle.
- Liste privée de toponymes retirés de `objets_ign` (`data/external/prive/toponymes_exclus.txt`,
  hors Git) : lieux qu'aucun fichier versionné ne doit localiser. Seul leur nombre est journalisé ;
  sans le fichier, rien n'est retiré.
- Aucune coordonnée dans les journaux ni dans les messages d'erreur, comme pour les sites connus.

**Raison** :

- Monuments : la notice dit ce qui est protégé, depuis quand et à qui appartient l'édifice ; la fiche
  du site ne le dit pas. Table à part plutôt que colonnes de `sites` : les sites hors Mérimée n'ont
  pas de notice.
- BD TOPO : dire à l'agent ce qui est déjà cartographié autour d'un point, puisqu'un relief peut
  venir d'une route, d'un mur ou d'un bâtiment. Copie en base : le GeoPackage (343 Mo) n'ira pas sur
  la vitrine.
- Liste : sur l'oppidum, 23 « Ruines » sans nom remplissaient les 20 places et cachaient le vestige
  nommé ; d'où la règle « objets nommés, plus un par type sans nom ».

---

## 2026-12 — Traces de l'agent : privées

**Constat** : une trace MLflow enregistre les arguments et les résultats de chaque appel d'outil.
Pour `sites_autour`, ce sont les coordonnées demandées ; en S5, l'outil « contexte d'une
détection » recevra la position d'anomalies inconnues.

**Décision** :

- Traces enregistrées seulement dans le MLflow local (minikube, PostgreSQL) : jamais exportées,
  versionnées ni publiées. Le traçage refuse de démarrer si l'adresse de suivi n'est pas locale.
- Vitrine : aucun traçage MLflow.
- Rapport d'évaluation (S3) : métriques et questions du jeu d'évaluation (sites connus), aucune
  trace brute.
- Outil « contexte d'une détection » (S5) : avec le modèle local seulement, jamais avec l'API
  Mistral, qui recevrait les arguments et les résultats des outils ; coordonnées masquées dans ses
  traces.

**Raison** : modèle de menace (`CLAUDE.md`) : aucune coordonnée d'anomalie inconnue dans un fichier
versionné, un log ou un rapport. Une trace est un log.

---

## 2026-12 — Serveur MCP : trois outils sur les sites connus

**Décision** :

- Serveur `lidar-arch` (SDK `mcp` 2.3, classe `MCPServer`), transport stdio, lancé depuis la racine
  du projet par `python -m lidar_arch.agent.serveur`. La logique est dans `agent/outils_sites.py`,
  testable sans MCP ; `agent/serveur.py` ne fait qu'enregistrer les outils.
- Trois outils en lecture seule : `chercher_sites` (mots → sites), `sites_autour` (point Lambert 93
  et rayon → sites), `fiche_site` (identifiant → fiche). Le modèle passe d'un nom à l'identifiant,
  puis à la fiche ; un clic sur la carte donne directement le point.
- Réponses typées (pydantic) : chaque outil publie le schéma de sa sortie.
- Entrée en Lambert 93, comme la base : la vitrine convertira le clic (S3).
- `sites_autour` dit si le point est dans l'une des 56 dalles (`dans_emprise`) au lieu de refuser :
  hors de l'emprise, aucun site n'est inventorié, et l'agent doit le dire.
- `chercher_sites` ne rend que les sites qui contiennent le plus de mots de la recherche (accents et
  majuscules ignorés, début de mot) : « chapelle de Saint-Blaise » donne la seule chapelle, et non
  les 12 sites dont un mot commence par « saint » ou « blaise ».
- `fiche_site` : 10 images au plus (`IMAGES_PAR_FICHE`), affichables d'abord, avec le total ;
  l'adresse du fichier seulement pour une image sous licence libre, la page pour les autres ; les
  sources de toutes les images du site, avec leur statut. Ni `notes` ni `geometrie_source` (« Table
  `sites` minimale »). Fiche du rempart : 7 000 caractères pour 54 images.
- Base ouverte en lecture seule à chaque appel : les outils synchrones tournent chacun dans un fil, et
  une connexion DuckDB ne se partage pas entre fils.
- Aucune coordonnée dans les journaux ni dans les messages d'erreur : le point demandé peut être celui
  d'une anomalie inconnue. Vérifié par un test, serveur lancé en sous-processus avec
  `LOG_LEVEL=DEBUG`.

**Raison** : un outil par question garde des schémas d'entrée simples pour le modèle. Les champs
transmis sont ceux qu'une réponse peut citer.

**Écarté** : un seul outil `sites` à plusieurs modes (arguments facultatifs qui s'excluent) ;
toutes les images dans la fiche (54 pour le rempart, surtout des liens).

---

## 2026-12 — Notebooks : figures versionnées, sorties filtrées

**Décision** :

- Les explorations de `explore/` sont des notebooks (`01` à `11`), avec des figures : cartes sur relief
  ombré, graphiques, tableaux. Ils remplacent les scripts et leurs rapports texte
  (`explore/reports/*.txt`). Ceux de 02 à 11 se terminent par « À retenir ».
- Un filtre Git (`.gitattributes`, `src/lidar_arch/sorties_notebook.py`) retire les sorties d'un
  notebook au `git add`, sauf s'il porte dans ses métadonnées
  `"lidar_arch": {"sorties_versionnees": true}`. La CI refuse un notebook qui a des sorties sans ce
  marqueur (clone où le filtre n'est pas configuré).
- Le marqueur est réservé aux notebooks qui ne montrent que des données connues et publiées : dalles,
  BD TOPO, Mérimée, AC1, images, sites de `sites_manuels.csv`, attributs ArkeOpen, corpus. Un notebook
  qui montre des détections, des cartes de score ou les tombes de la nécropole n'est pas marqué.
  ArkeOpen : aucune carte des positions.
- Le relief ombré des cartes vient du MNT, par `lidar_arch.visualisation` (lumière du nord-ouest, à 45°).
- Relance : `uv run jupyter nbconvert --to notebook --execute --inplace explore/<notebook>.ipynb`. Les
  extractions d'API (04, 05, 11) sont relues tant que `RAFRAICHIR = False`.

**Raison** : un tableau de chiffres explique mal un tracé ou une marge ; une figure les montre. Les
sorties versionnées se lisent sur GitHub sans relancer les calculs (lecture des LAZ, téléchargement de
modèles). Le filtre applique par défaut la règle du modèle de menace : un oubli retire des sorties, il
n'en publie pas.

**Coût** : de 0,1 à 1,8 Mo par notebook à cause des images, environ 10 Mo pour les onze ; chaque
nouvelle version des figures s'ajoute à l'historique.

---

## 2026-12 — ArkeOpen : requête sur les 56 dalles, attributs seulement

**Constat** (2026-12-14) : l'API GraphQL publique d'ArkeOpen (celle du site) renvoie 39
enregistrements dans les 56 dalles, venant de 6 bases. Une même entité y figure plusieurs fois :
une ligne par phase ou caractéristique (Saint-Blaise : 9 lignes dans 2 bases), et les mêmes villae
dans deux bases. Certaines positions sont fausses : La Roque d'Odor et les fosses mariennes sont
placées au village de Fos. Les anciens exports CSV d'ArkeoGIS ajoutent des erreurs de projection
et des colonnes inversées.

**Décision** :

- Requête sur l'union des 56 dalles (`explore/11_arkeopen.ipynb`) plutôt qu'un export CSV : la
  sélection se fait côté serveur, et la réponse ne contient aucune coordonnée. Attributs écrits
  dans `data/external/arkeopen/` (hors Git).
- Chaque enregistrement est rattaché ou exclu dans `arkeopen_correspondance.csv`. Le rattachement
  se fait d'après le nom, la commune et la période. Le contrôle de position a été fait une seule
  fois, en mémoire : distance au site connu le plus proche, rien d'écrit.
  - 11 rattachés : 9 à l'oppidum (`PA00081436`), 2 à Tholon (`MA-THOLON`).
  - 28 exclus : 18 lignes de 7 sites protohistoriques (Castillon, le Lèbre, Les Fourques,
    Les Moures, Collet-Redon, Le Mazet, Lavalduc), 6 lignes de 3 villae (deux bases chacune) et
    l'enceinte de l'Hauture (2 lignes), absents de `sites` : candidats en S4. La Roque d'Odor est
    exclue tant qu'elle n'est pas localisée, et les fosses mariennes, canal au tracé débattu,
    restent un texte du corpus.
- L'Hauture n'est pas rattachée aux remparts de Fos (`PA00081277`) : même colline, mais enceinte
  protohistorique d'un côté, remparts médiévaux de l'autre.
- Chaque base est une source (`arkeopen-<base>`, `corpus` = non) avec ses auteurs, son DOI et sa
  licence. Licences : CC BY-NC 4.0, et CC BY-NC-SA 4.0 pour la base 680 (Ph. Jullien). Les deux
  sont admises par la règle des sources.

**Raison** : les attributs d'ArkeOpen (périodes, caractéristiques, bibliographie) enrichissent les
réponses de l'agent. Ses positions, imprécises par choix du contributeur (risque de pillage) et
parfois fausses, ne doivent ni dessiner un site ni servir d'exemple positif.

## 2026-12 — Images : lieu le plus précis (site, commune, département)

**Constat** (2026-12-14) : les 13 pages Wikipédia du corpus montrent 39 images, hors icônes et cartes
de situation. 18 sont déjà dans `images.csv`. Plusieurs autres n'ont pas de site : Table de Peutinger,
carte des peuples de la Provence, étangs, tableau de Ziem.

**Décision** :

- Une image est rattachée au lieu le plus précis connu :
  - un site de la table `sites` ;
  - sinon une commune (code INSEE) ;
  - sinon le département seul, pour une image qui couvre plusieurs communes (étangs de Lavalduc et
    du Pourra, carte des peuples).

  Commune et département sont aussi renseignés pour les images de site.
- La fiche d'un site montre les images du site ; les images de contexte viennent ensuite, celles de la
  commune d'abord, puis celles du département (`images_de_contexte`).
- Licences affichables ajoutées : CC BY 2.0, CC BY 4.0 et domaine public. Types ajoutés : carte et
  peinture.
- 7 images ajoutées :
  - clocher de Saint-Sauveur (site) ;
  - plaque de verre de Carle Naudot montrant l'Hauture (site, lien seulement) ;
  - Table de Peutinger (commune de Fos-sur-Mer) ;
  - *Moulin de Saint-Mitre* de Félix Ziem (commune de Saint-Mitre-les-Remparts) ;
  - carte des peuples de la Provence et deux étangs (département).
- Écartées :
  - deux photos de Saint-Sauveur sans auteur ;
  - une vue générale de Fos (toits modernes) ;
  - les cartes d'occupation des sols et d'OpenStreetMap ;
  - les vues du port et de la faune.

**Raison** : le département seul (plus de 5 000 km²) ne permettrait pas de choisir les images
d'une fiche. Le site, quand il est connu, garde la précision ; la commune suffit pour le contexte
local. La hiérarchie servira aussi au passage au département (v2).

**Cas de la plaque de l'Hauture** : Commons la publie en CC BY-SA 4.0 au nom de la personne qui l'a
numérisée. La notice Joconde (musée camarguais, Arles) donne pour auteur Carle Naudot (1880-1948),
dont l'œuvre est dans le domaine public depuis 2019, mais elle demande d'écrire au musée pour
réutiliser l'image. Licence « à vérifier », donc lien seulement, jusqu'à la réponse du musée.

## 2026-12 — Wikipédia : 13 pages, version citée, sections hors sujet retirées

**Décision** :

- 13 pages en français :
  - les lieux des 56 dalles : oppidum, Saint-Mitre-les-Remparts, Fos-sur-Mer et son château,
    étangs de Lavalduc, de Citis, d'Engrenier, du Pourra et de Rassuen, Maritima Avaticorum ;
  - leur contexte : Avatiques, fosses mariennes, Henri Rolland.

  Écartées : Martigues (page surtout contemporaine ; Tholon est traité par la page Maritima) et
  l'abbaye Saint-Gervais (hors des dalles).
- Chaque page est citée dans une version précise : lien permanent (`oldid`) dans `sources.csv`. Le
  texte vient de l'API (TextExtracts), qui ne sert que la version courante. Si la page a changé,
  rien n'est écrit tant que `oldid` n'est pas mis à jour.
- Mise à jour à la main seulement : `--verifier` liste les pages modifiées avec le lien des
  changements, et `--maj` reporte la nouvelle version après relecture. Pas de mise à jour depuis la
  vitrine : une version que personne n'a relue (vandalisme possible) n'entre pas dans le corpus.
  De plus, le disque de Streamlit Community Cloud est effacé à chaque redémarrage.
- Sections retirées (`WIKIPEDIA_SECTIONS_EXCLUES`), avec leurs sous-sections :
  - notes, bibliographies et renvois ;
  - sujets étrangers au passé du lieu : politique, démographie, économie, faune et flore.

  Les titres des sections gardées restent en tête de leurs passages.
- Licence CC BY-SA 4.0 : la citation donne « Contributeurs de Wikipédia », le titre, le lien
  permanent et la licence ; la colonne `remarque` signale les sections retirées.
- Un texte brut n'a pas de pages : `page_debut` et `page_fin` restent vides, et la citation n'indique
  pas de page.

**Raison** : Wikipédia répond aux questions générales d'un visiteur (« où se trouvaient les
salines ? ») et couvre des lieux sans publication dans le corpus. Sur les 14 questions de visiteur,
une bonne publication reste parmi les 5 premiers passages pour les 14 ; Wikipédia occupe 11 places
sur 70.

**Limite** : ces pages relaient parfois des hypothèses anciennes (« comptoir étrusque »). Quand
une publication répond aussi, l'agent la privilégie (S2).

## 2026-12 — Modèles en local

**Constat** (2026-12-14) : le plan gratuit de Mistral ne donne plus accès à l'API (erreur 402 ; la
console demande d'activer « API Pay-As-You-Go »). Prix lus le même jour
(https://docs.mistral.ai/inference/pricing) : Mistral Embed 0,1 $ par million de tokens ; Mistral
Small 4 0,15 $ en entrée et 0,6 $ en sortie. Un abonnement Claude ne couvre pas les appels d'une
application (API facturée à part). Streamlit Community Cloud n'offre ni GPU ni plus de 2 cœurs et
2,7 Go de mémoire (documentation, chiffres de février 2024) : un LLM ne peut pas y tourner.

**Décision** :

- Développement, indexation et évaluation **en local et sans frais** : embeddings par un modèle
  ouvert (« Recherche RAG ») ; rédaction par un modèle Mistral à poids ouverts exécuté par Ollama
  sur la RTX 5070 Ti (12 Go : un modèle d'environ 12 milliards de paramètres quantifié).
- Vitrine publique (API Mistral ou fiche sans rédaction, embeddings sur Streamlit) : remplacé par
  « Vitrine : montage mixte » (2026-12).

**Raison** : le projet ne doit rien coûter jusqu'à la mise en ligne. Remplace la décision 7 de
« Recentrage » pour le LLM.

## 2026-12 — Recherche RAG : passages, embeddings ouverts, plein texte et recherche vectorielle exacte

**Décision** :

- **Passages** de phrases entières, d'environ 1 200 caractères, chacun reprenant jusqu'à 200 caractères
  de la fin du précédent ; un dernier passage de moins de 300 caractères est rattaché au précédent.
  Couverture Persée retirée ; pagination imprimée retrouvée par les en-têtes courants, pour citer
  « p. 81-82 ».
- **Embeddings** : `intfloat/multilingual-e5-small` (licence MIT, 384 dimensions), exécuté sur
  processeur en ONNX par `fastembed`, avec les préfixes « query: » et « passage: » du modèle. Un
  embedding est repris tant que le texte du passage et le modèle ne changent pas (empreinte SHA-256).
- **Plein texte** : BM25 de l'extension `fts`, racines françaises, sans accents, mots vides retirés.
- **Vectoriel** : similarité cosinus **exacte** sur toute la table, sans index HNSW (`vss`).
- **Fusion** des deux classements par rang réciproque (RRF, k = 60).
- Seuls les textes admis (`sources.corpus`) sont lus ; tout autre fichier du dossier est ignoré.

**Raison** : quelques milliers de passages pour les 36 textes : un parcours complet prend quelques
millisecondes. L'index HNSW de `vss` ne s'enregistre dans un fichier DuckDB qu'avec une option
expérimentale, au risque de corrompre la base. Il deviendra utile au-delà d'environ 100 000 passages
(passage au département). Le plein texte trouve les noms propres et les numéros de figure ; le
vectoriel, les reformulations et les mots mal lus par l'OCR (« Saint-Biaise »). La RRF n'a pas de
poids à régler.

**Choix du modèle d'embeddings** (2026-12-14, `explore/10_embeddings_rag.ipynb`) : 14 questions de
visiteur, chacune avec ses textes attendus ; recherche vectorielle seule sur les 376 passages des
8 textes disponibles, limitée à 2 cœurs comme Streamlit Community Cloud.

| Modèle | Succès@5 | MRR@20 | Indexation | Par question | Mémoire maximale |
|---|---|---|---|---|---|
| `multilingual-e5-small` | 14/14 | 0,85 | 40 s | 7 ms | 1,8 Go |
| `multilingual-e5-base` | 13/14 | 0,85 | 146 s | 25 ms | 2,1 Go |
| `paraphrase-multilingual-mpnet-base-v2` | 13/14 | 0,69 | 125 s | 19 ms | 2,1 Go |
| `multilingual-e5-large` | 13/14 | 0,94 | 425 s | 78 ms | 2,6 Go |

Le petit modèle fait aussi bien que les deux modèles moyens. Le grand classe mieux les bons passages
mais manque une question (rang 10), indexe dix fois plus lentement et approche les 2,7 Go de
Streamlit. Mémoire mesurée sur tout le processus, indexation comprise ; avec e5-small, une question
seule fait passer le processus de 129 à 958 Mo. Mesures refaites le 2026-12-15 dans le notebook :
mêmes rangs, temps à 15 % près.

## 2026-12 — Masque : terrains de sport exclus, sites protégés dès maintenant

**Constat** (contrôle QGIS du 2026-12-11) : le masque, tiré des seuls points « bâtiment », laissait le stade
au nord de Tholon et couvrait 231 m² du rempart de l'oppidum, que l'IGN classe « bâtiment » comme les autres
murs hauts. La répartition décidée en novembre prévoyait les deux cas, mais pas avant S4.

**Décision** : deux parties de cette répartition sont avancées.

- **Exclusion** : les 52 terrains de sport de la BD TOPO sur les dalles (20 ha), élargis de 4,5 m : précision
  de la BD TOPO (2,5 m) et tampon du masque (2 m).
- **Protection** : oppidum (emprise AC1), rempart, Castelveyre et Tholon, **moins les bâtiments de la
  BD TOPO**. La chapelle Saint-Blaise et une petite construction, couvertes, restent donc exclues. La
  nécropole n'est pas protégée : zone large et peu sûre, où rien n'est masqué aujourd'hui.
  - Exception (2026-12-16) : le « bâtiment » de la BD TOPO au sud-ouest de l'oppidum est la source de la
    Fig. 1 de *Gallia* 2026. Il reste protégé (`PAS_DES_BATIMENTS`, `explore/08_zones_masque.ipynb`).
- **Règle** : `masque = (bâti + tampon, hors protection) OU terrains de sport`.
- **Zones versionnées** dans `data/reference/saint_blaise/masque_zones.csv`, produites par
  `explore/08_zones_masque.ipynb` : `dvc repro` et la CI n'ont pas besoin de la BD TOPO.

**Contrôle** : stade exclu, rempart libre, chapelle exclue ; testé dans `tests/test_building_mask.py`.

**Reste en S4** : bâtiments, cimetières et réservoirs de la BD TOPO ; Hauture, ressaut de Saint-Mitre,
chapelle Saint-Michel ; terrains de sport absents de la BD TOPO (une pelouse à l'ouest du stade).

## 2026-12 — Voies à ornières et nécropole : tracés publiés depuis des sources libres

**Constat** : les voies et les 137 tombes avaient été lues sur la Fig. 1 de *Gallia* 2026, illustration sous
droits. Les publier demandait l'accord de l'auteur.

**Décision** :

- **Voies** (`SB-VOIES-ORNIERES`) : relevées de nouveau au creux du sillon sur le relief LiDAR à 0,25 m, une
  fois la pente retirée (`explore/07_voies_ornieres.ipynb`). Existence et direction : Bessac 1980, Fig. 2
  (« Chemin à ornières », CC BY-NC-SA 3.0). Ce plan est schématique (écart moyen de 4 m au rempart, 15 m au
  maximum) : il identifie, il ne donne pas le tracé.
  - Quatre tracés : voie est (320 m, dont 23 m sur la photographie aérienne de l'IGN), sa branche est (30 m),
    voie ouest (53 m), voie de la porte principale (43 m). Chaque tronçon est plus creux que six lignes
    témoins parallèles : nettement pour la voie est et la porte, de peu pour la voie ouest (8 cm contre 7) et
    la branche est (4 cm contre 3).
  - Porte principale : le relief montre le pied du talus, suivi aujourd'hui par le chemin de visite. Les
    ornières y sont signalées par Rolland 1963, pas par le LiDAR.
  - La Fig. 1 de *Gallia* 2026 a indiqué où chercher, jamais le tracé. Deux tronçons isolés (16 m et 8 m),
    une seconde branche au sud-est (24 m) et la fin de la branche est ne sont pas assez nets sur le relief :
    non tracés. Écart médian avec la figure : 0,1 m sur la voie est, 3,7 m sur la branche.
  - Une ligne par voie : les deux ornières (8 à 25 cm de large, écartées de 1,50 à 1,70 m) ne se séparent pas
    avec 12 points sol par m². Le double trait de QGIS (`explore/09_couches_qgis.ipynb`) est un dessin.
  - Premier relevé du 2026-12-11 (291 m et 54 m) remplacé : mesuré sans retirer la pente, il jugeait
    illisibles 110 m de la voie est et la fourche.
- **Nécropole** (`SB-NECROPOLE`) : une zone large (5,6 ha, confiance faible) remplace les tombes. Aucun plan
  libre des tombes n'a été trouvé, et elles ne se distinguent pas sur la photographie aérienne (20 cm).
- **Tracés de la Fig. 1** : conservés en local (`data/external/gallia2026/traces_fig1.csv`, hors Git), pour
  mesurer la détection tombe par tombe. À placer sur le remote DVC privé en S4.

**Conséquence** : une détection dans la zone de la nécropole n'est pas « connue » pour autant. Le tri de S5
compare aux tombes en local, pas à la zone.

**Écarté** : OpenStreetMap (ni tombes ni voies ; un contour de l'oppidum seulement) ; thèse de Trément
(« autorisation HAL », citation seulement) ; chapitre sur l'aire funéraire d'Ugium (licence OpenEdition Books).

## 2026-12 — Itiner-e : routes antiques supposées, table à part

**Décision** : la route Arles – Maritima (`Arelate-Maritima`) d'Itiner-e (CC BY 4.0) entre dans une table
`itineraires`, pour la carte et l'agent, avec la mention « supposé ». Seule route d'Itiner-e qui traverse les
dalles (7,7 km sur 23,4 km).

**Raison** : Itiner-e la classe « Conjectured », avec environ 540 m entre deux sommets. Dans `sites`, elle
aurait servi de vérité terrain et retiré à tort 7,7 km de terrain de l'apprentissage.

## 2026-12 — Dalle `0866_6261` et site de Tholon (56 dalles)

**Constat** : l'agglomération antique de Tholon (Martigues), identifiée à Maritima Avaticorum par
Chausserie-Laprée et Rétif (2002), est juste au sud du coin sud-est de la grille. C'est un site distinct de la ville actuelle de Martigues,
dont le centre (l'Île) est à environ 1,5 km au sud ; l'identification à Maritima reste une proposition. Une seule dalle
suffit pour la couvrir. L'IGN ne diffuse plus que l'édition 2025-03-12, comme pour `0857_6263`.

**Vérification avant intégration** (dalle et ses deux seules voisines) :

| Dalle | Édition | Sol (2) | Bâtiments (6) | Points sol par m² | Nodata du MNT | Classe 65 |
|---|---|---|---|---|---|---|
| `0866_6261` | 2025 | 46 % | 15 % | 10,2 | 13,2 % (étang, bâtiments) | absente |
| `0866_6262` | 2023 | 45 % | 4 % | 8,8 | 37,6 % (étang) | 0,01 % |
| `0865_6262` | 2023 | 54 % | 7 % | 14,8 | 0,9 % | 0,01 % |

- En-tête identique (LAS 1.4, format de point 6, précision 1 cm) ; vols du 2021-06-13 et du 2021-10-17,
  les mêmes que `0866_6262`. Une classe nouvelle, 66 (points virtuels) : 264 points, hors classes de sol.
- Notre MNT et celui de l'IGN sur cette dalle : écart médian 1 cm, moins de 9 cm sur 90 % des pixels.
- Raccord avec `0866_6262` : écart médian de 3 cm entre les deux lignes de pixels qui se touchent, autant
  qu'entre deux lignes voisines d'une même dalle. Contrôle visuel : `explore/controle_qgis.md`, 1.10.

**Décision** :

- Dalle intégrée telle quelle ; `GROUND_CLASSES` inchangé. MNT recalculé (56 dalles). Masque bâti provisoire
  calculé pour la première fois sur toutes les dalles : il n'existait que pour `0857_6262`.
- Site `MA-THOLON`, ensemble « Martigues », confiance moyenne. Contour du **terrain fouillé** (0,5 ha) lu
  sur notre MNT et contrôlé sur l'orthophotographie IGN, pas copié de la Fig. 6 de l'article. La figure
  sert à identifier : reportées depuis les bassins, la rue 2, la chapelle et le lavoir tombent sur des
  traces visibles.
- Le site entier est plus grand (plus de 2 ha étudiés, dont près d'un hectare sous l'étang) : la fiche le dit.

**Conséquence** : les creux de Tholon sont des fouilles ouvertes en ville, pas des vestiges enfouis. Avec
`visible_mnt = TRUE`, ils apprendraient au classifieur de la v2 la forme d'un chantier de fouille : à
décider au contrôle de S4.

## 2026-12 — Place des sites connus dans l'apprentissage

**Décision** :

- **v1, détection non supervisée** : les patches qui touchent un site connu (table `sites`) sont retirés
  de l'apprentissage, à chaque échelle. Le modèle examine ensuite **tout** le terrain, sites compris.
- **v2, P(historique)** : le classifieur apprend des traces connues **visibles sur le MNT**
  (`visible_mnt = TRUE`), avec plus de poids pour celles de confiance haute, sans jamais recevoir leur
  position. Il est testé sur un **ensemble jamais vu** (colonne `ensemble`) qui contient lui aussi des
  traces visibles.

**Raison** : un autoencodeur signale ce qu'il reconstruit mal. S'il apprend sur les vestiges, il les
trouve normaux et ne les signale plus ; le gain mesuré sur ces mêmes sites serait en plus faussé. En v2,
un test sur l'ensemble d'apprentissage dirait seulement que le modèle reconnaît Saint-Blaise.

**Coût** : un filtre automatique d'après les géométries de `sites`. Part des patches 64 × 64 retirés :
0,7 % à 0,5 m, 0,8 % à 1 m, 1,3 % à 2 m, 2,4 % à 4 m (14 sites, 56 dalles).

**Écarté** : donner plus de poids aux zones connues en v1 (effet inverse, voir plus haut) ; apprendre de
sites sans trace en relief, comme Les Soires, sous 0,70 m de colluvions (Trément 1996).

## 2026-12 — Corpus RAG : textes sous licence non commerciale admis

**Décision** : le corpus admet les licences ouvertes **et** les Creative Commons non commerciales
(CC BY-NC, CC BY-NC-SA). Remplace « licence ouverte uniquement ».

- Chaque citation de l'agent affiche l'auteur, le titre, la licence et le lien.
- Toujours exclus : licences « pas de modification » (ND), « autorisation HAL » (lecture et citation
  seulement), droits réservés, licence inconnue. Contrôle : `tests/test_images.py`.
- La liste est dans `sources.csv` (colonne `corpus`). Les fichiers restent hors de Git
  (`data/reference/corpus/`, ignoré par Git).
- Si le projet devient commercial, ces textes sont retirés : la licence notée par document permet de
  les trouver en une requête.

**Raison** : avec les seules licences ouvertes, un seul article de fouille était admis (*Gallia* 2026).
Persée et *Archéologie médiévale* en apportent 31, de 1937 à 2017. La démo est gratuite et sans publicité.

## 2026-12 — Images des sites : métadonnées en base, affichage selon la licence

**Décision** :

- Deux tables, remplies par deux fichiers versionnés : `sources` (`sources.csv`) et `images`
  (`images.csv`). Une image a un lieu, un sujet, un type, une légende, une année, un auteur, une source
  et une licence (lieu : « Images : lieu le plus précis », 2026-12).
- L'affichage est **déduit de la licence** (`LICENCES_LIBRES`), jamais saisi à la main : licence
  libre → image affichée avec auteur et licence ; tout le reste → lien vers la page d'origine.
- Aucun fichier image sous droits dans Git. L'année reste vide quand la source ne la donne pas.
- Collecte automatique sur Wikimedia Commons et POP (`explore/05_images.ipynb`), puis relecture à la main.
- Les images ne passent pas par le RAG : la fiche les trouve par requête SQL sur le site (puis sur la
  commune et le département).

**Raison** : l'article de *Gallia* autorise la réutilisation de son texte (CC BY-SA 4.0), pas de ses
figures ; les photos de Commons sont publiées sous licence libre par leurs auteurs. Le même site
mélange donc des images affichables et des images à lier. L'annexe de l'article, déposée sur Nakala
sous CC BY-SA 4.0, donne six relevés affichables de la tour sud.

**Écarté** : recherche d'images Google. L'API Custom Search est fermée aux nouveaux clients et s'arrête
le 1er janvier 2027 ; une image trouvée ainsi reste de toute façon sous droits sauf licence indiquée.
Les pages de tourisme utiles sont ajoutées à la main, en lien.

## 2026-12 — Table `sites` minimale : 9 Monuments historiques et rempart de l'oppidum

**Décision** : la table `sites` est remplie par `python -m lidar_arch.db.sites` (idempotent, hors DVC comme `dalles`) depuis les emprises AC1, l'export Mérimée et un fichier versionné, `data/reference/saint_blaise/sites_manuels.csv`.
- **id texte** : référence Mérimée (`PA00081436`), ou `SB-…` (Saint-Blaise) et `MA-…` (Martigues) pour les sites ajoutés à la main ; `detections.site_id` suit. Remplace l'entier interne : la référence Mérimée est stable et se lit telle quelle dans les réponses de l'agent et dans `arkeopen_correspondance.csv`.
- **Période** : `debut` / `fin` en années (négatives avant J.-C., sans année 0), `periode_texte` (texte de la source) et `periode_source`. Mérimée ne donne que des siècles de construction (`11e s.;12e s.;Moyen Age`) : seuls les siècles sont convertis, les mots de période attendent PACTOLS (S2). Pour l'oppidum, Mérimée donne « 4e s.;5e s. » (parties protégées en 1943), pas la durée d'occupation : la chronologie complète vient du corpus RAG. Remplace `epoque`.
- **Géométrie** : WKT Lambert 93, distances calculées par shapely (`sites_proches`). Pas d'extension DuckDB `spatial` pour une dizaine de sites : rien à télécharger, CI hors ligne.
- **Rempart de l'oppidum** (`SB-REMPART`) : un seul site pour toute l'enceinte, avec ses trois phases dans `periode_texte` (archaïque, hellénistique, tardo-antique ; légende du plan du BCH), champ transmis à l'agent, contrairement à `notes`. Un site « rempart hellénistique » aurait donné une date fausse là où les plans ne montrent que le mur tardo-antique ; ne garder que l'hellénistique aurait laissé un tracé en cinq morceaux. Géométrie lue sur le MNT 0,5 m. Le plan est calé sur le rempart lui-même (10 angles de tours et de murs visibles sur le plan et sur le MNT, similitude : 0,307 m par pixel, erreur moyenne 1,4 m, 1,9 m sur les points exclus du calcul), puis la ligne suit la face extérieure du mur, au plus raide de la pente, dans un couloir de 2,5 m autour d'un guide posé à la main d'après le plan et le MNT. Remplace un tracé à la main de 444 m, décalé de 6 à 12 m près de la porte de la ville basse, et un calage sur la chapelle et la bergerie qui laissait 10 à 40 m d'écart. 518 m tracés, tours et décrochements compris (*Gallia* 2026 : plus de 450 m ; dépliant : plus de 400 m). Quatre tronçons (58 m avant la poterne est, 91 m au sud de la porte, 14 m au massif Δ, 9 m à la tour Σ) ne montrent sur les plans que du tardo-antique ou un reste archaïque : signalés dans `notes` ; confiance `moyenne`. Géoréférencement complet des autres plans : en S4.
- **Trois sites de la Fig. 1 avancés de S4 à S2** (`SB-CASTELVEYRE`, `SB-VOIES-ORNIERES`, `SB-NECROPOLE`) : 9 des 10 premiers sites viennent de Mérimée, qui recense surtout des monuments visibles. Un site connu garde aussi des vestiges enfouis : à Saint-Blaise, environ 7 000 m² d'habitat ont été fouillés sur près de 5 ha. Chaque réponse dit donc ce qui est visible et ce qui reste enfoui, sans classer les sites en « visibles » et « peu visibles ».
- **Calage de la Fig. 1** de *Gallia* 2026 : similitude sur 19 points (10 angles du rempart lus sur le MNT, 9 angles de la chapelle et de la bergerie lus dans la BD TOPO), 0,424 m par pixel, erreur moyenne 1,2 m, maximum 3,7 m au saillant Ψ. Contrôle : avec les 10 points du rempart seuls, la chapelle et la bergerie tombent à 0,6–2,2 m de leur position IGN. Barre de 50 m : 50,2 m ; face C de la tour sud : 15,0 m (14,90 m publiés). Voies et tombes lues par couleur sur la figure ; Castelveyre : plateau fermé au sud par le mur d'enceinte (BD TOPO) et ailleurs par la falaise (MNT), emprise maximale.
- **Nécropole tombe par tombe** : remplacé (« Voies à ornières et nécropole : tracés publiés depuis des sources libres »). Les tombes lues sur la Fig. 1 restent en local et servent à mesurer la détection. Une forme absente des plans publiés reste privée, même à l'intérieur du site.
- **`visible_mnt`** reste vide jusqu'au contrôle de S4.
- **Ensemble** (`ensemble`, obligatoire) : Saint-Blaise (6 sites), Village de Saint-Mitre (4), Fos-sur-Mer (3), Martigues (1). La commune ne suffit pas : Saint-Mitre-les-Remparts contient deux remparts (oppidum, village) et deux édifices « Saint-Blaise » (chapelle du plateau, église du village). La chapelle Saint-Michel va avec le village (274 m de l'enceinte, 2,6 km de l'oppidum). Un Monument historique sans ensemble arrête le remplissage. L'agent et la vitrine présentent un site avec les autres sites de son ensemble.
- **Saint-Pierre-lès-Martigues : non prioritaire.** Ruines et restes y sont mêlés à un environnement récent, donc difficiles à identifier ; le site est aussi hors des dalles (environ 6,7 km au sud). Tholon, d'abord écarté pour les mêmes raisons, est ajouté depuis (« Dalle `0866_6261` et site de Tholon »).

---

## 2026-12 — Recentrage : détection non supervisée, agent sur les sites connus

**Constat** : le plan précédent (ML supervisé puis CNN et PointNet++, démo Gradio sur Hugging Face Spaces) reposait sur trop peu d'exemples, tous pris sur un site fouillé depuis 1935 ; les Spaces Gradio/Docker sont devenus payants ; Prefect, BentoML et Evidently n'avaient pas d'usage réel à cette échelle.

**Objectif** : révéler les traces anciennes du relief (jusqu'au XIXe siècle inclus) à partir du LiDAR HD de l'IGN, et estimer pour chacune la probabilité qu'elle soit historique.
- **Professionnels** : détection d'anomalies, tri connu / cartographié IGN / moderne / inconnu, classifieur calibré P(historique), relecture qui produit des labels.
- **Grand public** : un agent (LangGraph + RAG) explique les sites connus — nature, période, sources. Aucune anomalie inconnue publiée.
- **v1** : les 55 dalles de Saint-Blaise (56 depuis l'ajout de `0866_6261`), gel fin janvier 2027, sans coût d'infrastructure. Côté professionnels, la v1 livre la détection et le tri ; P(historique) et la relecture arrivent en v2.

**Décisions** :
1. **Abandon du ML supervisé mono-site** (CNN ResNet/EfficientNet, PointNet++) : trop peu d'exemples, tous sur un site fouillé depuis 1935 (ruines dégagées → biais). Remplacé par une détection non supervisée suivie de P(historique).
2. **Méthodes** : v1 = (a) hasard, (b) relief local (MNT − MNT lissé), (c) **une seule** méthode entre Isolation Forest sur indicateurs RVT et autoencodeur convolutif (patches 64 × 64, multi-échelle 0,5 / 1 / 2 / 4 m). Autres méthodes et embeddings préentraînés (ImageNet / DINOv2) : v2. Entrées : couches RVT indépendantes de l'éclairage (SVF, openness, relief local, pente), **jamais d'ombrage** (biais directionnel).
3. **Tri des anomalies** : connue (`sites`, Mérimée, AC1) / cartographiée IGN (BD TOPO `construction_lineaire`) / moderne / inconnue. Tolérance de « cartographiée IGN » à fixer en S4 : les tracés de ruines sont imprécis de plusieurs mètres (« Masque bâti »).
4. **P(historique)** (v2 : il faut des labels de relecture) : classifieur calibré. Positifs = sites connus + relecture `anthropique_ancien` ; négatifs = relecture `naturel` / `artefact_mnt` / `anthropique_recent` + éléments modernes BD TOPO. Variable « distance aux sites connus » **exclue** (elle mesure l'intensité des recherches passées). Validation par blocs spatiaux.
5. **Périmètre chronologique** : jusqu'au XIXe siècle inclus (restanques, charbonnières, bories). Remplace « avant 1800 ».
6. **Évaluation** : v1 = gain de Kvamme, qui compare les méthodes sans relecture. Précision@k sur un lot commun relu en aveugle, kappa sur 50 doubles relectures, taux de confirmation terrain : v2 (`THEORY.md` §5).
7. **Agent** : LangGraph ; LLM et embeddings en local (remplacé : « Modèles en local », 2026-12). RAG dans DuckDB (`fts` + recherche vectorielle exacte, « Recherche RAG »). Périodes normalisées avec PACTOLS en intervalles [début, fin], chaque borne avec sa source.
8. **Vitrine publique** : Streamlit Community Cloud. Sites connus uniquement, LLM par API (remplacé : « Vitrine : montage mixte », 2026-12).
9. **Outils retirés** : Prefect (`dvc repro` + LangGraph suffisent), BentoML (aucun modèle servi en ligne), Evidently (v2 : contrôle ponctuel avant un nouveau département), `terraform/gcs/` (supprimé), export vers HF Hub.
10. **Supervision locale** : Prometheus + Grafana (déployés sur minikube). En v1, un seul ajout : le job de scrape du processus agent (`prometheus_client`, S3), si le scrape depuis minikube marche sous WSL2 ; sinon traces MLflow seules. v2 : cAdvisor, `nvidia_gpu_exporter`, source PostgreSQL Grafana en lecture seule sur la base MLflow, tableaux Grafana. MLflow passe en 3.x : traçage LangGraph (`mlflow.langchain.autolog()`), `mlflow.genai.evaluate()`, métriques système par exécution.
11. **Modèle de menace** : ci-dessous.
12. **Stockage** : l'IGN sert d'archive. Au-delà de Saint-Blaise, traitement dalle par dalle sans conserver les données brutes. Deux remotes DVC : **public** (LiDAR brut) et **privé** (annotations, détections, modèles), créé avant la première sortie de détection (S4).
13. **v2** : voies (squelettisation + chemins de moindre coût) ; photogrammétrie sur clichés anciens ; prévision des vestiges enfouis (Patriarche via un partenaire) ; passage au département (MNT IGN 50 cm) ; 3D (iTowns). Liste complète : `ROADMAP.md`.
14. **Ordre de livraison** : agent sur sites connus (S1–S3), puis détection (S4–S5). L'agent ne dépend que des sites connus : une démo utilisable arrive plus tôt.
15. **Outils de l'agent exposés par un serveur MCP** (SDK Python `mcp`), consommés par LangGraph (`langchain-mcp-adapters`, remplacé par un adaptateur du projet : « Agent LangGraph »). L'agent fonctionnerait sans : appeler directement les fonctions Python suffit à un agent à trois outils. Le serveur sert de connecteur entre les données et l'agent : l'agent n'accède à la base que par les outils, et chaque outil ne transmet que les champs de sa réponse typée ; un outil sur les détections (S5) peut rester dans un serveur lancé en local, auquel la vitrine n'est pas reliée. Les outils se testent sans l'agent, avec n'importe quel client MCP (inspecteur MCP, Claude Code), et servent quel que soit le modèle (Ollama, API Mistral). Coût : un sous-processus et une sérialisation JSON par appel, négligeables devant le temps du modèle. Le serveur tourne sur le poste, avec l'agent (« Vitrine : montage mixte »).
16. **Vitrine = carte du relief cliquable + agent** : au clic, l'agent explique ce qui est connu autour du point, sources citées ; s'il n'y a rien de connu, il le dit sans spéculer. Positionnement : questions libres, sources citées et lecture du relief sous la végétation, ce que ne proposent pas les parcours rédigés (Archistoire des CAUE, base POP).

**Modèle de menace** :

> Données IGN publiques + code public + poids entraînés + paramètres = liste des candidats en une commande. Sont donc **privés** : labels de relecture, poids du classifieur P(historique) et de l'autoencodeur, table `detections`, cartes de score, comptes d'anomalies inconnues par dalle, artefacts MLflow. Le **code reste public** : l'étape non supervisée est reproductible par réentraînement, comme toute méthode publiée ; la valeur ajoutée sensible (tri à grande échelle et filtre « probablement ancien ») repose sur les labels privés. Les illustrations publiques se limitent aux sites connus et protégés : un extrait LiDAR d'anomalie inconnue, même sans coordonnées, est relocalisable par comparaison avec les données IGN.

Précédent : [ArkeoGIS](https://arkeogis.org) laisse chaque contributeur choisir la précision des localisations qu'il diffuse, à cause du risque de pillage ([ISTE OpenScience, 2019](https://www.openscience.fr/IMG/pdf/iste_numear19v3n1_5.pdf)). Même prudence ici : les positions d'ArkeOpen ne sont jamais utilisées (`DATA.md`), et l'agent refuse toute localisation d'anomalie inconnue.

---

## 2026-11 — Dalle `0857_6263` ajoutée dans l'édition IGN 2025-03-12 (55 dalles)

**Constat** : la dalle au nord du château de l'Hauture manquait à la grille (oubliée dans la liste de `download.py`) ; terrestre (15,3 M points), même mission `21LHD7OQ` que ses voisines. L'IGN ne diffuse plus que l'**édition 2025-03-12** (Géoplateforme, classification `IGN_AUTO_V5`), alors que les 54 autres viennent de l'édition d'origine (2023, ancienne spécification) ; l'ancien stockage OVH répond 401.

**Vérification avant intégration** (points par classe, dalle et trois voisines) :

| Dalle | Édition | Sol (2) | Classes présentes | Classe 65 |
|---|---|---|---|---|
| `0857_6263` | 2025 | 61 % | 1, 2, 3, 4, 5, 6, 9, 67 | absente |
| `0857_6262` | 2023 | 56 % | 1, 2, 3, 4, 5, 6, 9, 17, 64, 65, 67 | 5 101 points (0,02 %) |
| `0857_6264` | 2023 | 54 % | 1, 2, 3, 4, 5, 6, 9, 65, 67 | 2 708 points (0,02 %) |
| `0858_6263` | 2023 | 57 % | 1, 2, 3, 4, 5, 6, 9, 65 | 1 034 points (0,01 %) |

En-tête identique (LAS 1.4, format de point 6, précision 1 cm, COPC, Lambert 93) ; aucune classe nouvelle ; la classe 65 disparaît comme le prévoit la nouvelle spécification.

**Décision** : dalle intégrée telle quelle, sous son nom IGN (`…_PTS_LAMB93…`, sans `C`), plutôt qu'un trou dans la grille. `GROUND_CLASSES = (2, 65)` reste valable : la classe 65 pèse moins de 0,03 % des points des voisines. MNT recalculé (55 dalles, 27 min) : `0857_6263` a 33,6 % de nodata (étang de l'Estomac, marais), comme sa voisine `0857_6264` (33,1 %). Raccords à contrôler (`explore/controle_qgis.md`, 1.9).

**Conséquence** : `dvc pull` est la seule source des 54 dalles d'origine. Un téléchargement complet depuis l'IGN donnerait aujourd'hui l'édition 2025 de toutes les dalles — un autre jeu de données, à ne pas mélanger sans nouvelle vérification.

---

## 2026-11 — Périmètre chronologique v1 : avant 1800

Remplacée par « Recentrage » (décision 5 : jusqu'au XIXe siècle inclus). Conséquences conservées pour le masque : blockhaus (XXe s. probable) et arènes modernes de Fos → exclusion ; monuments → protection là où le MNT les montre.

---

## 2026-11 — Sécurité : vulnérabilité `diskcache` (CVE-2025-69872) acceptée, sans correctif disponible

**Constat** : alerte Dependabot n° 1 (modérée) — GHSA-w8v5-vhqr-4h9v / [CVE-2025-69872](https://nvd.nist.gov/vuln/detail/CVE-2025-69872) : `diskcache` sérialise en pickle ; qui peut écrire dans le dossier du cache obtient l'exécution de code quand l'application le relit (accès local, compte local requis). Toutes les versions sont touchées, la 5.6.3 (2023-08-31) est la dernière : **aucun correctif**. Dépendance transitive : `dvc[gdrive]` 3.67.1 → `dvc-data` 3.18.3 → `diskcache>=5.2.1`, cache dans `/var/tmp/dvc/` (dossier partagé entre utilisateurs).

**Décision** : risque accepté, alerte fermée (motif *tolerable risk*). L'exploitation suppose un autre compte local capable d'écrire dans `/var/tmp/dvc/` ; aucun contexte du projet n'en a (Dev Container mono-utilisateur, runner CI éphémère, DVC absent de WSL2).

**Quand réexaminer** : à chaque mise à jour de `dvc[gdrive]` (épinglé à 3.67.1), vérifier sur PyPI une version corrigée de `diskcache` ou une `dvc-data` qui s'en passe. Sur une machine à plusieurs comptes : `export DVC_SITE_CACHE_DIR="$HOME/.cache/dvc-site"`.

---

## 2026-11 — Masque bâti : sources externes datées et couche de protection des monuments

**Constat** (dalle `0857_6262`) : le masque « classe 6 + tampon 10 m » **efface un monument ancien et laisse passer du bâti moderne** — château de l'Hauture (2 754 points classe 6 dans un carré de 30 m) masqué, courts de tennis voisins (points sol) non masqués. Ses paramètres (fermeture 1 m, emprise minimale 10 m², tampon 10 m) ne s'appuyaient sur aucune source.

**Ce que disent les sources** :
- **Classification IGN** (descriptif de contenu) : châteaux, monuments et remparts en classe 6 ; ruines sans toit traitées comme des murs (classe 1) ; classe 67 « divers – bâtis » présente dans nos dalles (154 701 points sur 54 dalles, aucun autour du château).
- **Travaux comparables** : aucun ne dérive le masque de la seule classification, aucun ne publie de tampon. WODAN2.0 (Pays-Bas) déclasse les détections dans le bâti et les routes de la carte nationale **après** le modèle ; les tumulus de Galice masquent l'occupation du sol (Sentinel-2) **avant** (33 toits et 9 piscines restent parmi 324 faux positifs).
- **BD TOPO** : le thème Bâti contient aussi des **vestiges** (`construction_lineaire` « Ruines », « Mur » dont remparts) qu'un masque pris en bloc effacerait.

**Inventaires** (sur les 54 dalles de l'époque ; refaits sur les 56 dans `explore/02_bdtopo_inventaire.ipynb`, `03_merimee.ipynb` et `04_ac1.ipynb`) :
- **BD TOPO 2023-03-15** : bâti moderne (9 910 bâtiments sur 9 924, 48 terrains de sport, 8 cimetières, 15 réservoirs) ; monuments avec emprise (chapelles, églises, tours de l'Hauture, 2 blockhaus sur `0858_6263`, arènes modernes de Fos ; 112 « Ruines » dont 30 sur l'oppidum, 3 « Mur/Rempart » à l'Hauture) ; l'oppidum n'y est qu'un **point fictif** → son étendue viendra de la table `sites`.
- **Mérimée, export 2026-11-26** : 23 notices dans les 5 communes, **9 dans l'emprise** — remparts de l'Hauture (classés 1937), oppidum (1943) et chapelle Saint-Blaise (1939), enceinte de Saint-Mitre (inscrite 1993, absente de la BD TOPO), églises, maison des consuls, chapelle Saint-Michel. Un point par notice, siècles partiels → datation par les plans du site.
- **AC1, extraites le 2026-11-29** : le générateur de la servitude est la géométrie du monument ; **9/9 emprises** (oppidum 26,6 ha, enceinte de Saint-Mitre 384 m², remparts de l'Hauture 893 m², surfaces en Lambert 93). Service sans édition datée (source 2018-01-01) : exception à la règle « édition après le vol », sans conséquence pour des monuments.

**Contrôle QGIS** (`explore/controle_qgis.md`) :
- **Principe** : le MNT ne contient que le sol. Un monument sous un toit ou un mur pris dans des maisons n'y laisse qu'une interpolation → la protection se limite à ce que le MNT peut montrer (remparts libres, ruines sans toit, ressauts, terrasses, oppidum) ; le reste est traité comme le bâti et inscrit dans la table `sites`.
- **Hauture** : protection = bande AC1 le long du mur + tampon, pas l'intérieur (cimetière moderne).
- **Oppidum** : protection = polygone AC1 entier ; bord est (voie à ornières, nécropole) à vérifier avec la Fig. 1 *Gallia* géoréférencée.
- **Saint-Mitre** : seul un ressaut au pied du rempart (sud-est) est protégé ; l'enceinte entière va dans `sites`.
- **Murs non datés, routes, voie ferrée** : ni exclus ni protégés en v1, revus si l'analyse des erreurs le demande.

**Répartition retenue** :

| Couche ou source | Exclusion | Protection | Ni l'un ni l'autre (v1) | Reste à régler |
|---|---|---|---|---|
| `batiment` (BD TOPO + classe LiDAR 6) | Indifférenciée, Industriel/agricole/commercial, Serre, Tribune, Arène (Fos), Fort/blockhaus, Chapelle/Eglise **couvertes** | Chapelle/Eglise **en ruine**, Tour/donjon de l'Hauture | — | couvert ou en ruine : points classe 6 dans l'emprise |
| `construction_lineaire` | — | — (tracés imprécis : voir « Décision ») | tout | revus d'après les erreurs |
| `terrain_de_sport`, `cimetiere`, `reservoir` | tout, dont le cimetière de l'Hauture | — | — | — |
| objets ponctuels fictifs | — | emprise de la table `sites` | — | — |
| Monuments historiques (AC1, 9/9) | couverts : églises Saint-Sauveur et Saint-Blaise, Notre-Dame de la Mer, maison des consuls | oppidum entier ; Hauture : bande du mur ; Saint-Mitre : ressaut sud-est ; chapelle Saint-Michel (ruines) | — | — |
| `troncon_de_route`, voie ferrée | — | — | tout | revus d'après les erreurs |

**Décision** :
- **Source externe autorisée si datée** : BD TOPO v3.3, édition 2023-03-15, première après la fin du vol (2022-09-01).
- **Deux couches** : exclusion = bâti moderne ; protection = monuments et vestiges connus (emprises AC1, table `sites`), limitée à ce que le MNT montre. `masque_final = exclusion ET NON protection`. Première mise en œuvre : « Masque : terrains de sport exclus, sites protégés dès maintenant ».
- **Tracés « Ruines » et « Mur » de la BD TOPO non utilisés** (2026-12-16, `explore/02_bdtopo_inventaire.ipynb`) : sur l'oppidum, les 30 tracés (1 170 m, saisis surtout en 2006, précision annoncée de 2,5 m) ne sont pas décalés en bloc (meilleure translation commune : 0,9 m), mais 8 seulement sont nettement posés sur un mur du MNT, mieux placés que 90 % de leurs translations à ± 6 m ; 10 sont plus mal placés que la moitié des leurs. L'emprise AC1 de l'oppidum, protégée en entier, contient déjà ces ruines.
- **Tampon** : valeur fixe documentée en v1 (S4) ; la calibration par la mesure (rugosité du MNT en fonction de la distance au bâti) passe en v2. Première mesure (2026-12-11, 56 dalles, `explore/06_marge_masque.ipynb`) : le relief n'est pas plus perturbé près des bâtiments classés 6 qu'à 20 m (écart local moyen de 12,7 cm à 3 m, 12,5 cm à 10 m et à 20 m), et 10 m retirent 13,2 % du relief, contre 6,8 % pour 3 m et 8,9 % pour 5 m. **Valeur retenue : 2 m** (5,7 % du relief retiré, écart local moyen de 12,8 cm, soit 0,3 cm de plus qu'à 20 m). À revoir en S4 : emprises de la BD TOPO moins précises que les points, et 2 m font moins d'un pixel sur les couches à 4 m.

**Références** :
- IGN, *LiDAR HD – Descriptif de contenu* : https://data.geopf.fr/annexes/ressources/documentation/DC_LiDAR_HD_1-0.pdf
- IGN, *BD TOPO – construction linéaire* : https://bdtopoexplorer.ign.fr/construction_lineaire
- Verschoof-van der Vaart et al. (2020), *Combining Deep Learning and Location-Based Ranking for Large-Scale Archaeological Prospection of LiDAR Data from The Netherlands*, ISPRS IJGI
- Berganzo-Besga et al. (2021), *Hybrid MSRM-Based Deep Learning and Multitemporal Sentinel 2-Based Machine Learning Algorithm Detects Near 10k Archaeological Tumuli in North-Western Iberia*, Remote Sensing 13, 4181
- Zeynali, Mandanici, Bitelli (2025), *A Technical Note on AI-Driven Archaeological Object Detection in Airborne LiDAR Derivative Data*, Remote Sensing 17, 2733

---

## 2026-11 — Table `dalles` : schéma révisé, id stable, remplissage hors DVC

**Décision** : la table `dalles` est remplie par `python -m lidar_arch.db.dalles` depuis les dalles brutes et leur MNT.
- **id stable dérivé du nom** (`0860_6265` → `8606265`) : les références depuis `detections` survivent à une reconstruction de la base.
- **Chemins relatifs à la racine du projet** : le même fichier est `/home/…/lidar` sous WSL2 et `/workspaces/lidar` dans le container.
- **Supprimés** : `chemin_gcs`, `date_telechargement` (→ `date_maj`). **Ajoutés** : `code`, `z_min/z_max`, comptages par classe, `densite_sol`, `pct_nodata_mnt`. `statut` : `en_attente | telecharge | mnt_genere`.
- **Idempotent** (`INSERT … ON CONFLICT (id) DO UPDATE`), **hors DVC** : DVC supprime les sorties d'une étape avant de la relancer, ce qui effacerait `sites` et `detections`. Base locale régénérable (`.gitignore`). `duckdb` en dépendance principale.

---

## 2026-11 — Zones urbaines (Saint-Mitre) : MNT complet, masque bâti appliqué après le MNT

**Décision** :
- Le MNT de référence reste **complet** (aucun masque) : produit de référence réutilisable tel quel.
- Le **masque bâti** est appliqué ensuite : il définit la surface utile de l'évaluation (`THEORY.md` §5) et les détections dans le bâti moderne sont triées « moderne ». Sources et répartition : « Masque bâti : sources externes datées… ».

**Pourquoi** : le bâti moderne (murs de clôture, talus de routes, plateformes, terrasses, piscines) produit des micro-reliefs proches des structures anciennes → faux positifs massifs dans le village sans masque.

**Mise en œuvre** (`src/lidar_arch/data/building_mask.py`, étape `masque_bati` de `dvc.yaml`) : GeoTIFF `uint8` par dalle sur la grille du MNT (1 = exclu), mosaïque `.vrt`, marge lue sur les dalles voisines. Paramètres provisoires : fermeture 1 m, emprise minimale 10 m², tampon 2 m (10 m jusqu'au 2026-12-11, voir « Tampon » dans « Masque bâti : sources externes datées… »).

---

## 2026-11 — MNT de référence : interpolation TIN linéaire, dalle par dalle avec tampon

**Décision** : le MNT 0,5 m est interpolé par TIN linéaire (Delaunay, `scipy`) des points sol IGN (classes 2 + 65), dalle par dalle, puis assemblé en mosaïque `.vrt`. Code : `src/lidar_arch/data/dtm.py`, paramètres dans `constants.py`.

**Pourquoi TIN plutôt que binning + remplissage ou IDW (PDAL)** :
- Méthode de référence des MNT IGN (RGE ALTI) : résultat comparable aux produits officiels
- Interpolation exacte entre points mesurés → préserve les ruptures de pente (talus, remparts, fossés)
- Comble les trous sous végétation sans lissage arbitraire (`fillnodata`) ni « bulles » (IDW)
- Pas de binaire PDAL dans l'image : `scipy` + `rasterio`

| Paramètre | Valeur | Justification |
|-----------|--------|---------------|
| Résolution | 0,5 m | MNT de référence |
| Tampon dalles voisines | 20 m | Triangulation continue aux raccords ; lecture spatiale COPC |
| Décimation | moyenne par cellule de 0,5 m | 10-13 pts sol/m² → ~4 pts/m² : mémoire ÷ ~3, bruit réduit, sans perte à cette résolution |
| Arête max des triangles | 20 m | Plus long → nodata : supprime les triangles géants sur l'étang de Berre ; trous intérieurs < ~15 m comblés. Remplace un essai « distance au point le plus proche ≤ 10 m » (disques plats autour des points isolés sur l'eau) |
| Nodata | -9999 | Convention GDAL/QGIS |

**Mosaïque `.vrt`** plutôt qu'un GeoTIFF unique (~216 M pixels) : pas de duplication, ouvrable dans QGIS. Aperçus internes (÷2 à ÷16) dans chaque GeoTIFF, utilisés via le `.vrt`. Dalles déjà générées conservées (reprise, `--overwrite` pour forcer).

---

## 2026-11 — Dev Container non-root (utilisateur `ubuntu`, uid 1000)

**Constat** : en root, tout fichier créé dans le container (objets `.git`, `.venv`, caches) appartenait à `root` côté hôte ; un commit depuis WSL2 échouait (`insufficient permission for adding an object to repository database`).

**Décision** : session VS Code en `ubuntu` (uid 1000, même uid que l'utilisateur WSL2).
- `Dockerfile` (stage dev) : `/app/.venv` installé par `ubuntu` ; `ENTRYPOINT` [`docker/dev-entrypoint.sh`](../docker/dev-entrypoint.sh) en root, qui ajoute `ubuntu` au groupe du socket Docker monté (GID variable selon la machine).
- `devcontainer.json` : `"remoteUser": "ubuntu"`, `"overrideCommand": false` (sinon VS Code remplace l'`ENTRYPOINT`), `"init": true`.
- **Migration d'un ancien container** : volumes renommés `lidar-minikube-ubuntu` / `lidar-kube-ubuntu` (les anciens contenaient des chemins `/root/...`) ; reconstruire le container, puis `post-start.sh` redémarre minikube et réapplique les manifests (`kubectl apply`, idempotent).

---

## 2026-11 — MNT : référence 0,5 m en Phase 1, autres échelles dérivées ensuite

**Décision** : un seul MNT de référence à 0,5 m, validé dans QGIS avant tout indicateur (un défaut du MNT doit être repéré avant de calculer les couches RVT). Les échelles 1 / 2 / 4 m des patches en sont dérivées (Recentrage, décision 2). 0,25 m écarté : densité de points sol sous couvert souvent insuffisante.

---

## 2026-11 — Orchestration : Prefect au lieu d'Airflow

Remplacée par « Recentrage » (décision 9) : Prefect retiré, `dvc repro` orchestre la chaîne de données et LangGraph l'agent. Airflow restait écarté (serveur, base et scheduler dédiés, surdimensionné).

---

## 2026-07 — DVC remote : Google Drive au lieu de GCS ; Terraform gère GitHub

**Constat** : un compte GCP nécessite un moyen de paiement ; contrainte retenue : aucun coût d'infrastructure, projet reproductible sans compte payant.

**Décision** :
- **DVC remote** → Google Drive (`dvc[gdrive]`, 15 Go gratuits, OAuth). Second remote privé prévu (Recentrage, décision 12).
- **Terraform** → gère le dépôt GitHub (protection de `main` + secret DVC de la CI). La config GCS séparée (`terraform/gcs/`) est supprimée (Recentrage, décision 9).
- **CI → Drive** : compte de service `dvc-ci` (lecteur du dossier), clé JSON dans le secret `GDRIVE_CREDENTIALS_DATA` (le jeton OAuth utilisateur expire après 7 jours tant que l'app est en mode « Test »).

---

## 2026-07 — Démo : Hugging Face Spaces au lieu de GKE

Remplacée par « Recentrage » (décision 8) : vitrine sur Streamlit Community Cloud, les Spaces Gradio/Docker étant devenus payants. GKE restait écarté (coût après les crédits d'essai) ; PostGIS de production supprimé, DuckDB suffit.

---

## 2026-06 — CI : tests sur runner GitHub Actions, pas dans le container Docker

**Décision** : la CI exécute `ruff`, `mypy` et `pytest` sur le runner `ubuntu-24.04` (`uv sync --frozen`), puis construit l'image Docker séparément.

**Pourquoi** : build Docker trop lent à chaque push ; cache uv natif plus efficace ; tests sans dépendance aux libs système.

**Limite acceptée** : divergence possible entre libs système du runner et du container. Dès que les tests touchent GDAL ou laspy sur des données réelles, migrer vers `docker run pytest`.

---

## 2026-06 — Re-classification du sol (CSF), puis abandon : classification IGN conservée avec classe 65

**Constat** : le sol IGN contient des artefacts côtiers (points dans l'étang de Berre) ; un essai de re-classification PDAL CSF (seuil 0,1 m) donne un résultat similaire à IGN sol + classe 65, mais avec des trous à l'intérieur des terres (points sol légitimes rejetés).

**Décision** : classification IGN conservée, classe 65 comprise (salins de l'étang de Berre, activité humaine ancienne attestée). Artefacts côtiers traités par l'arête maximale du TIN. `pipeline.py` supprimé.

---

## 2026-06 — Version de la classification IGN des dalles téléchargées

**Constat** : les 54 dalles d'origine suivent la spécification IGN **antérieure au 2024-09-09** ; la classe 65, supprimée dans la version actuelle du descriptif, y est présente.

**Décision** : classification conservée telle quelle ; `CLASSIFICATIONS` reflète cette version. Référence : `data/reference/lidar/DC_LiDAR_HD_1-0.pdf`.

---

## 2026-04 — Périmètre v1 : Saint-Blaise uniquement

**Décision** : v1 limitée à Saint-Blaise (Saint-Mitre-les-Remparts, 13) : site bien documenté, remparts massifs (~6 m), couverture LiDAR HD disponible. Élargissement : passage au département en v2 (Recentrage, décision 13).

**Référence cartographique** : plan du BCH (`data/reference/saint_blaise/plan_archeologique.jpg`), complété par *Gallia* 2026 Fig. 1, plan principal à géoréférencer (`DATA.md`).

---

## 2026-04 — Approche ML : raster avant nuage de points

Remplacée par « Recentrage » (décision 1) : plus de classification supervisée ni de PointNet++ ; détection non supervisée sur les couches RVT dérivées du MNT.

---

## 2026-04 — uv vs conda/venv

**Décision** : **uv** comme gestionnaire de dépendances : 10-100× plus rapide que pip, lockfile déterministe (`uv.lock`), gère Python lui-même, compatible `pyproject.toml`. Conda écarté (lourd, lent) ; venv écarté (pas de lockfile natif).

---

## 2026-04 — Notebooks : exploration uniquement

**Décision** : notebooks et scripts `explore/` pour l'exploration, jamais en production : non testables, versioning difficile, non réutilisables. Un traitement validé est converti en `.py` dans `src/`. Complétée par « Notebooks : figures versionnées, sorties filtrées » (2026-12) : les scripts d'exploration sont devenus des notebooks.

---

## 2026-04 — BentoML vs Seldon Core

Remplacée par « Recentrage » (décision 9) : aucun modèle servi en ligne, BentoML retiré.

---

## 2026-04 — CNN : ResNet18 + EfficientNet-B0

Remplacée par « Recentrage » (décisions 1 et 2) : plus de classification supervisée ; un autoencodeur convolutif (ou Isolation Forest) en v1, embeddings préentraînés en v2.

---

## 2026-04 — Stack Python vs R

**Décision** : Python principal (PyTorch, scikit-learn, MLflow) ; R (lidR) seulement pour lire les articles.

---

## 2026-04 — Résolution MNT : multi-échelle (0,25 / 0,5 / 1 m)

Remplacée par « MNT : référence 0,5 m » (2026-11) puis « Recentrage » (décision 2 : patches multi-échelle 0,5 / 1 / 2 / 4 m).
