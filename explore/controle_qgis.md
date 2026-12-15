# Contrôle QGIS — masque bâti, couche de protection, plans du site

À remplir au fil du contrôle : cocher `[x]`, compléter **Constat** et **Choix**.
Les décisions qui en sortent sont reportées dans `meta/DECISIONS.md`
(section « Masque bâti », tableau de répartition).

Rappel : `masque_final = exclusion ET NON protection`. Un objet qui n'est ni exclu ni
protégé reste du terrain normal dans le dataset ; la protection n'agit que là où elle
recouvre une exclusion. Périmètre chronologique : **jusqu'au XIXe siècle inclus** (remplace
« avant 1800 », sans effet sur les choix ci-dessous).

---

## 1. Fait

### 1.1 Préparer le projet

Chemins depuis Windows : préfixe `\\wsl.localhost\Ubuntu-24.04\home\zelion\lidar\`.

- [x] SCR du projet : EPSG:2154
- [x] MNT `data\processed\dtm\mnt_saint_blaise.vrt` — Symbologie → « Ombrage », « Multidirectionnel » coché (ou RVT) ; dans la même fenêtre, Rééchantillonnage : « Cubique » en zoom avant et en zoom arrière, « Rééchantillonnage précoce » coché. Sans ce réglage, QGIS dessine des hachures qui ne sont pas dans le MNT ; en « Bilinéaire », il en reste une grille fine sur les pentes
- [x] Masque provisoire `data\processed\masque_bati\masque_bati_saint_blaise.vrt` — dalle `0857_6262` seulement jusqu'au 2026-12-11, toutes les dalles depuis ; 1 = rouge 50 %, 0 = transparent
- [x] AC1 (emprises des Monuments historiques) `data\external\ac1\ac1_generateurs_emprise.geojson` — contour épais, étiquette `titre`
- [x] Couches vecteur extraites en FlatGeobuf (QGIS sous Windows n'ouvre pas les `.gpkg` à travers `\\wsl.localhost` : SQLite y verrouille mal ses fichiers) — dans le container :
  ```bash
  mkdir -p data/external/qgis
  ogr2ogr -f FlatGeobuf data/external/qgis/merimee_emprise_l93.fgb data/external/merimee/merimee_emprise_l93.gpkg
  B=data/external/bdtopo/1_DONNEES_LIVRAISON_2023-03-00245/BDT_3-3_GPKG_LAMB93_D013-ED2023-03-15/BDT_3-3_GPKG_LAMB93_D013-ED2023-03-15.gpkg
  ogr2ogr -f FlatGeobuf -spat 857000 6261000 867000 6267000 -where "nature IN ('Chapelle','Eglise','Tour, donjon','Fort, blockhaus, casemate','Arène ou théâtre antique')" data/external/qgis/bdtopo_batiment_anciens.fgb "$B" batiment
  ogr2ogr -f FlatGeobuf -spat 857000 6261000 867000 6267000 -where "nature IN ('Mur','Ruines','Mur de soutènement')" data/external/qgis/bdtopo_construction_lineaire.fgb "$B" construction_lineaire
  ```
- [x] Mérimée (points) `data\external\qgis\merimee_emprise_l93.fgb` — étiquette `titre` (étiquettes en double avec AC1 : n'en garder qu'une)
- [x] BD TOPO `data\external\qgis\bdtopo_batiment_anciens.fgb` (déjà filtré : chapelles, églises, tours, blockhaus, arène — 14 objets)
- [x] BD TOPO `data\external\qgis\bdtopo_construction_lineaire.fgb` (déjà filtré : murs, ruines, soutènements)
  - facultatif : style Catégorisé sur `coalesce("nature_detaillee", "nature")`, utile seulement si 1.6 est revu
- [x] Sites : `data\external\qgis\sites_lignes.fgb` (rempart en rouge, voies à ornières en double trait bleu, route supposée en violet) et `sites_zones.fgb` (Tholon en jaune, Castelveyre en vert, nécropole en orange). Le style se charge tout seul. Dans le container, après chaque changement des CSV :
  ```bash
  uv run jupyter nbconvert --to notebook --execute --inplace explore/09_couches_qgis.ipynb
  ```
  Ne pas charger `sites_manuels.csv` en « Texte délimité » : QGIS n'y montre que les lignes, pas les zones

Aller à un point : taper `x,y` dans la case « Coordonnée » de la barre d'état → Entrée, échelle ~1:2000.

### 1.2 Masque : château de l'Hauture — `0857_6262`
- [x] Fait
- Aller à : `857547,6261894`
- Regarder : le polygone AC1 « Remparts » et les 3 lignes BD TOPO « Rempart » suivent-ils le mur visible sur l'ombrage ? Que couvre le masque rouge (château, enceinte, cimetière) ?
- Constat :
  - AC1 « Remparts » et lignes BD TOPO « Rempart » se superposent et suivent le mur lisible sur l'ombrage sur tout le tour. AC1 = bande étroite le long du mur (un polygone, 887 m²), sans l'intérieur
  - intérieur nord : cimetière (BD TOPO, 48 × 54 m entre les tours et l'église Saint-Sauveur) — les petits rectangles sont des tombes, non masquées (pas en classe 6)
  - masque provisoire : couvre une grande partie du rempart (est, sud, ouest), les tours, l'église et la moitié sud de l'intérieur
  - vue d'ensemble de Fos : ville moderne presque entièrement masquée ; chapelle Notre-Dame de la Mer (AC1) dans une zone masquée ; arène masquée avec son tampon ; trouées non masquées dans la ville (rues, places, jardins à plus de 10 m du bâti) → à traiter par la calibration du tampon
  - bâtiment en L au centre-ouest de l'intérieur : non identifié
- Choix : protection = **bande du mur** (AC1 « Remparts » + lignes « Rempart ») + petit tampon, calibré au moment du code sur le MNT (pied du mur repéré par la pente sur tout le tour, comme le tampon d'exclusion) plutôt que mesuré à la main ; pas tout l'intérieur (cimetière moderne). Tours et église : protégées par leurs propres objets (BD TOPO « Tour, donjon », AC1 Saint-Sauveur)

### 1.3 Masque : oppidum Saint-Blaise — `0860_6265`
- [x] Fait
- Aller à : `860469,6264488` (point Mérimée) ; chapelle `860497,6264685`
- Regarder :
  - polygone AC1 de l'oppidum (26,4 ha) : couvre-t-il tout ce qui est lisible sur l'ombrage ?
  - les 30 « Ruines » BD TOPO couvrent-elles les structures visibles ?
  - « Mur de pierres sèches » de 100 m à `860431,6264634` et « Mur » à `860493,6264649` : rempart antique ou clôture moderne ?
  - Castelveyre (castrum des XIe–XIVe s., extrémité nord du relief, Fig. 1 Gallia) : dans le polygone AC1 ? (la chapelle y est ; le polygone va ~230 m plus au nord)
- Constat (captures QGIS, vue d'ensemble à 1:5872 et zoom sur le nord) :
  - polygone AC1 (~420 × 840 m) : plateau entier, falaise ouest, extrémité nord (chapelle incluse) ; « Ruines » BD TOPO toutes à l'intérieur
  - au nord-est de la chapelle, la limite part en diagonale vers le sud-est sans atteindre l'étang : reste dehors une bande de pente avec des lignes parallèles (terrasses ? ancien canal ?) et un petit relief rond près de la limite
  - large bande à bords parallèles au nord de la chapelle : probablement la piste en tirets doubles de la Fig. 1, en partie dans le polygone
  - Castelveyre : butte au relief concentrique au nord-ouest de la chapelle, même position que sur la Fig. 1 → **dans le polygone**
  - « Mur de pierres sèches » (100 m) : ligne est-ouest juste au sud de la butte et de la chapelle, dans le polygone → protégé de toute façon ; la Fig. 1 montre un mur au même endroit → peut-être le mur d'enceinte de Castelveyre (1231, dépliant 2012), à vérifier sur la Fig. 1 géoréférencée
  - ville basse et rempart (« Ruines » vertes) dans le polygone jusqu'au relief arrondi au sud = position de la tour méridionale sur la Fig. 1
  - à l'est et au sud-est du rempart (Fig. 1) : nécropole rupestre tardo-antique, voie à ornières, carrières, fronts de taille → près du bord est du polygone, peut-être en partie dedans ; à vérifier avec la Fig. 1 géoréférencée, puis table `sites`
- Choix : protection = **polygone AC1 entier** (ici le polygone est le site, pas une bande) ; pierres sèches de l'oppidum couvertes par ce polygone

### 1.4 Masque : enceinte de Saint-Mitre — `0862_6264`
- [x] Fait
- Aller à : `862996,6263569` ; l'enceinte AC1 (3 morceaux, ~320 m de mur) est au nord du point
- Regarder : les morceaux AC1 se lisent-ils sur l'ombrage ? Le reste du tracé (rue du Tour de Ville, rue du Barri) est-il visible ? Portes protégées : porte d'Istres (nord), porte des Esperettes, poterne sud, portail de Martigues. Ne pas confondre avec l'église Saint-Blaise (`862980,6263586`)
- Constat (capture QGIS) :
  - AC1 : anneau d'environ 130 × 90 m autour du vieux village (église Saint-Blaise et maison des consuls à l'intérieur), bande d'environ 1 m de large
  - sur l'ombrage, le mur lui-même ne se lit pas : remparts devenus murs extérieurs des maisons → classés bâtiment, absents du MNT (sol seul, interpolé sous les toits)
  - zoom au sud-est de l'église : bande sombre parallèle à la bande AC1, juste à l'extérieur (quelques mètres) = **ressaut du terrain au pied du rempart** (village perché, rempart en soutènement) → l'enceinte est visible sur ce côté ; ailleurs (nord, autour des maisons) rien de distinct
  - « Mur de soutènement » BD TOPO alentour : le long de la grande route et des terrasses, loin de l'enceinte → soutènements de voirie (confirmé)
  - taches blanches : grands toits sans point sol
- Choix : protéger seulement les portions où l'enceinte se lit sur le MNT (ressaut du côté sud-est) + tampon calibré sur le MNT comme à l'Hauture ; ailleurs, l'exclusion du bâti s'applique (une bande protégée au milieu des maisons ne garderait que de l'interpolation) ; l'enceinte entière entre dans la table `sites`

### 1.5 Masque : chapelles, églises, maison des consuls — couvert ou en ruine ?

Règle : le MNT ne contient que le sol. Un monument **couvert d'un toit**
y est invisible (interpolation sous le toit, comme une maison) → traité comme le bâti
(**exclusion**) et inscrit dans la table `sites`. La **protection** est réservée à ce que le
MNT peut montrer : remparts, ruines sans toit, terrasses, oppidum.

- [x] Fait — règle automatique, sans contrôle visuel
- Constat : couvert ou en ruine se mesure sur les points LiDAR : un monument couvert a beaucoup de points classe 6 (bâtiment) dans son emprise AC1, une ruine presque aucun → calculé par le code du masque. Monuments concernés : chapelle Saint-Michel (« ruines » dans son nom), église Saint-Blaise, maison des consuls, église Saint-Sauveur, chapelle Notre-Dame de la Mer ; la chapelle Saint-Blaise de l'oppidum est protégée avec le polygone de l'oppidum (1.3)
- Choix : couverts → exclusion + table `sites` ; en ruine → protection (emprise AC1 + tampon calibré sur le MNT)

### 1.6 Masque : pierres sèches hors oppidum, murs de soutènement, routes et voie ferrée
- [x] Fait — règle par défaut, sans contrôle visuel
- Choix : **aucune** (ni protégés ni exclus), règle par défaut de DECISIONS.md pour les murs non datés ; à revoir seulement si le modèle se trompe dessus (analyse des erreurs après le premier entraînement)
- Pour mémoire, points de départ si on y revient :
  - pierres sèches : `865386,6261834` ; `864598,6262167` ; `861036,6266270`
  - soutènements (97 sur l'emprise) : `863637,6261735` ; `864538,6263599` ; `860876,6266206` — à Saint-Mitre, soutènements de voirie (constat 1.4)
  - routes et voie ferrée : signature des talus et fossés, largeur affectée

### 1.7 Masque : déjà décidé (pas de contrôle nécessaire)
- Blockhaus `0858_6263` (`858250,6262928`, `858281,6262910`) : **exclusion** (XXe s. probable, hors période)
- Arène `0857_6262` (`857785,6261088`) : **exclusion** (arènes modernes)

### 1.8 Plan du site, Fig. 1 de *Gallia* 2026 : calage

Fichier : `data\reference\saint_blaise\gallia_2026_duval_fig1_plan_site.jpg` (nord en haut, barre d'échelle 50 m, pas de grille de coordonnées).

Méthode, reprise en 3.2 et 3.3 : Raster → Géoréférenceur ; transformation Polynomiale 1 ; SCR cible EPSG:2154 ;
sortie GeoTIFF LZW à côté de l'image (`…_l93.tif`, régénérable, ignoré par Git) ;
« Enregistrer les points GCP » coché (`….points`, **versionné**). 6 à 10 points répartis sur
tout le plan, non alignés, sur des repères nets (pas de courbes de niveau, pas de bords de
feuille). Pour chaque point : clic sur le plan, puis « Depuis le canevas de la carte » → clic
sur l'ombrage. Relever les résidus, refaire les points aberrants.

- [x] Points de calage, par exemple : chapelle Saint-Blaise (près de « village médiéval de Castelveyre » ; emprise AC1 vers `860497,6264685`), tour II, tour I, tour méridionale (« tour sud » sur la figure), saillant Ψ au nord-est, bâtiment de la bergerie, rebord de la falaise ouest
- [x] Barre d'échelle mesurée sur le plan géoréférencé : doit faire 50 m
- [x] Face C de la tour méridionale mesurée sur le plan géoréférencé (Fig. 2 : 14,90 m)
- [x] Sites ajoutés à `sites_manuels.csv` : village médiéval de Castelveyre, voies à ornières, nécropole rupestre

- Nombre de points : 19 (calage par calcul, `gallia_2026_duval_fig1_plan_site.jpg.points`)
- Erreur moyenne (m) : 1,2 ; maximum 3,7 (saillant Ψ)
- Barre d'échelle mesurée (m) : 50,2
- Face C de la tour méridionale (attendu 14,90 m) : 15,0

### 1.9 Raccords du MNT : dalle `0857_6263`

- [x] Raccords du MNT avec `0857_6262`, `0858_6262`, `0858_6263`, `0858_6264`, `0857_6264` : pas de marche ni de couture visible
- Constat : raccords corrects, pas de différence visible entre l'édition 2025 et ses voisines de 2023

### 1.10 Raccords du MNT : dalle `0866_6261` (Tholon)

- [x] Raccord du MNT avec `0865_6262` et `0866_6262` (seules voisines) : pas de marche ni de couture visible
- Constat : raccord correct (2026-12-11). Trois pixels sans donnée sur le bord ouest (X 866 000, Y 6 260 963 –
  6 260 964,5) : pas de dalle voisine à cet endroit, donc pas de points sol au-delà du bord pour fermer les
  triangles. Effet normal du bord de la grille, sans correction.

---

## 2. À faire en S2

- [ ] Projet QGIS enregistré hors du dépôt (couches et styles de 1.1)

### 2.1 Rempart de l'oppidum (table `sites`) — `0860_6265`
- [ ] Fait — nouveau tracé à revoir dans QGIS
- Charger `data\external\qgis\sites_lignes.fgb` (1.1), ombrage du MNT dessous
- Regarder :
  - la ligne suit-elle le relief du rempart du saillant sud (`860452,6264250`) à l'extrémité nord (`860581,6264600`) ? écart de plus de 3 m quelque part ?
  - tronçon entre la tour II et la porte de la ville basse : le plan du BCH n'y figure que le rempart tardo-antique (« point d'arrêt de la construction de la fortification en grand appareil ») ; relief continu sur l'ombrage ?
  - « Mur » BD TOPO au sud de Castelveyre : le « Rempart médiéval » du plan du BCH tombe dessus (calage grossier) → candidat pour la table `sites` complète (S4)
- Constat (captures QGIS, puis mesures sur le MNT) :
  - premier tracé (28 sommets) trop grossier : 6 à 12 m trop à l'intérieur entre la porte de la ville basse et le bastion Θ (sur le remblai, derrière le mur), jusqu'à 5 m trop à l'extérieur entre Θ et le coude nord-est, 5 à 9 m trop à l'est au sud de la porte
  - plan du BCH calé sur le rempart (10 points) : erreur moyenne 1,4 m ; la chapelle Saint-Blaise, non utilisée pour le calage, tombe à environ 1 m de sa position
  - tour II → porte de la ville basse (91 m) : le mur est le ressaut ouest ; rempart tardo-antique et reste archaïque seulement, sur le plan du BCH comme sur la Fig. 1 de *Gallia*. Même cas entre la tour carrée au nord de la tour I et la poterne est (58 m)
  - secteur de la porte à Σ (2e capture) : la ligne suit le mur ; elle contourne aussi deux ouvrages tardo-antiques, le massif Δ (14 m) et la tour Σ (9 m) ; en V, elle passait 2 m trop au nord, sur le rempart archaïque → corrigé
  - ressaut plus à l'est, parallèle à ce tronçon : figuré comme un talus sur les deux plans, pas comme un mur
  - « Rempart médiéval » du plan du BCH : à 0,6 m (écart médian) du « Mur de pierres sèches » de 106 m et à 0,7 m du « Mur » de 22 m de la BD TOPO → même mur
- Choix : rempart retracé sur la face extérieure du mur (68 sommets, 518 m) ; un seul site, `SB-REMPART`, avec ses trois phases (archaïque, hellénistique, tardo-antique) ; les quatre tronçons sans hellénistique sont signalés dans `notes` ; rempart médiéval de Castelveyre : à ajouter à la table `sites` en S4

### 2.2 Tracés de la Fig. 1 : voies à ornières, nécropole, Castelveyre

- [ ] Tracés revus dans QGIS : recharger `sites_lignes.fgb`, `sites_zones.fgb` (1.1) et `data\external\qgis\fig1_rempart_phases.fgb` (rempart par phase), plan calé `gallia_2026_duval_fig1_plan_site_l93.tif` dessous
  - nécropole : zone large, limitée par les chemins et le rebord des falaises ; tombes une à une : fichier local `data\external\gallia2026\traces_fig1.csv`
  - voies : `860628,6264430` (est), `860640,6264411` (branche est), `860624,6264232` (ouest), `860507,6264476` (porte principale) ; le tracé suit-il le sillon de l'ombrage ?
  - Castelveyre : `860430,6264700` ; le contour suit-il le rebord de la falaise ?

### 2.3 Tholon : stade et contour — `0866_6261`

Aller à : `866960,6260110` (Tholon) ; `866782,6260394` (stade)

- [ ] Masque : le stade et les deux terrains voisins sont couverts, rien n'est masqué dans Tholon
- [ ] Contour de `MA-THOLON` (`sites_zones.fgb`) : suit les murs de clôture au nord et à l'ouest, le rebord au-dessus du
  lavoir au sud, le rivage à l'est ; la rue 2 et les bassins sont à l'intérieur

---

## 3. Reporté en S4

### 3.1 Fig. 1 : longueur du rempart hellénistique, surface de l'enceinte

- [ ] Rempart hellénistique et enceinte numérisés dans une couche temporaire, mesurés (`$length`, `$area`)

- Longueur du rempart hellénistique (attendu > 450 m ; dépliant : > 400 m) :
- Surface enclose (attendu près de 5 ha ; dépliant : 5,5 ha) :
- Remarques :
  - estimation grossière sur l'image avant géoréférencement (échelle lue sur la barre, ~0,35 m par pixel) : rempart de Ψ à la tour méridionale ≈ 320 m, nettement moins que « plus de 450 m » → vérifier la mesure après géoréférencement (tracé complet ? segments au nord de Ψ ?)

### 3.2 Plan du BCH (complément : remparts par période) — pas un prérequis v1

Fichier : `data\reference\saint_blaise\plan_archeologique.jpg` (nord en haut, barre d'échelle 50 m).

Méthode : celle de 1.8.

- [ ] Calé sur l'ombrage, ou sur la Fig. 1 géoréférencée (mêmes tours et saillants)
- [ ] Barre d'échelle mesurée : doit faire 50 m
- [ ] Écart avec la Fig. 1 sur les remparts : quelques mètres au plus ?

- Nombre de points :
- Erreur moyenne (m) :
- Écart avec la Fig. 1 (m) :
- Remarques :

### 3.3 Plan de visite 2012 (après la Fig. 1) — pas un prérequis v1

Méthode : celle de 1.8.

- [x] Dépliant dans `data\reference\saint_blaise\depliant_visite_2012.pdf` (ignoré par Git : droits)
- [ ] Exporter la page 3 (plan) en image
- [ ] Géoréférencer sur la Fig. 1 géoréférencée (**nord vers la gauche**)
- [ ] Repérer les 20 points numérotés absents de la Fig. 1 (tombes rupestres, silos, puits-citerne, mur d'enceinte de Castelveyre de 1231…)

- Remarques :
