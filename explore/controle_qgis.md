# Contrôle QGIS — masque bâti, couche de protection, plans du site

À remplir au fil du contrôle : cocher `[x]`, compléter **Constat** et **Choix**.
Les décisions qui en sortent sont reportées dans `meta/DECISIONS.md`
(section « Masque bâti », tableau de répartition).

Rappel : `masque_final = exclusion ET NON protection`. Un objet qui n'est ni exclu ni
protégé reste du terrain normal dans le dataset ; la protection n'agit que là où elle
recouvre une exclusion. Périmètre chronologique v1 : structures **antérieures à 1800**.

---

## 0. Préparer le projet

Chemins depuis Windows : préfixe `\\wsl.localhost\Ubuntu-24.04\home\zelion\lidar\`.

- [ ] SCR du projet : EPSG:2154
- [ ] MNT `data\processed\dtm\mnt_saint_blaise.vrt` — Symbologie → « Ombrage », « Multidirectionnel » coché (ou RVT)
- [ ] Masque provisoire `data\processed\masque_bati\masque_bati_saint_blaise.vrt` — dalle `0857_6262` seulement ; 1 = rouge 50 %, 0 = transparent
- [ ] AC1 (emprises des Monuments historiques) `data\external\ac1\ac1_generateurs_emprise.geojson` — contour épais, étiquette `titre`
- [ ] Mérimée (points) `data\external\merimee\merimee_emprise_l93.gpkg` — étiquette `titre`
- [ ] BD TOPO `data\external\bdtopo\1_DONNEES_LIVRAISON_2023-03-00245\BDT_3-3_GPKG_LAMB93_D013-ED2023-03-15\BDT_3-3_GPKG_LAMB93_D013-ED2023-03-15.gpkg` :
  - [ ] `batiment`, filtre : `"nature" IN ('Chapelle','Eglise','Tour, donjon','Fort, blockhaus, casemate','Arène ou théâtre antique')`
  - [ ] `construction_lineaire`, filtre : `"nature" IN ('Mur','Ruines','Mur de soutènement')` — style Catégorisé sur `coalesce("nature_detaillee", "nature")`
- [ ] Projet enregistré hors du dépôt

Aller à un point : taper `x,y` dans la case « Coordonnée » de la barre d'état → Entrée, échelle ~1:2000.

---

## 1. Contrôles

### 1.1 Château de l'Hauture — `0857_6262`
- [ ] Fait
- Aller à : `857547,6261894`
- Regarder : le polygone AC1 « Remparts » et les 3 lignes BD TOPO « Rempart » suivent-ils le mur visible sur l'ombrage ? Que couvre le masque rouge (château, enceinte, cimetière) ?
- Constat :
- Choix :

### 1.2 Oppidum Saint-Blaise — `0860_6265`
- [ ] Fait
- Aller à : `860469,6264488` (point Mérimée) ; chapelle `860497,6264685`
- Regarder :
  - polygone AC1 de l'oppidum (26,4 ha) : couvre-t-il tout ce qui est lisible sur l'ombrage ?
  - les 30 « Ruines » BD TOPO couvrent-elles les structures visibles ?
  - « Mur de pierres sèches » de 100 m à `860431,6264634` et « Mur » à `860493,6264649` : rempart antique ou clôture moderne ?
  - Castelveyre (castrum des XIe–XIVe s., extrémité nord du relief, Fig. 1 Gallia) : dans le polygone AC1 ? (la chapelle y est ; le polygone va ~230 m plus au nord)
- Constat :
- Choix (pierres sèches de l'oppidum) :

### 1.3 Enceinte de Saint-Mitre — `0862_6264`
- [ ] Fait
- Aller à : `862996,6263569` ; l'enceinte AC1 (3 morceaux, ~320 m de mur) est au nord du point
- Regarder : les morceaux AC1 se lisent-ils sur l'ombrage ? Le reste du tracé (rue du Tour de Ville, rue du Barri) est-il visible ? Portes protégées : porte d'Istres (nord), porte des Esperettes, poterne sud, portail de Martigues. Ne pas confondre avec l'église Saint-Blaise (`862980,6263586`)
- Constat :
- Choix (AC1 seul, ou compléter le tracé à la main) :

### 1.4 Chapelles, églises, maison des consuls — emprises AC1
- [ ] Fait
- Aller à : Saint-Sauveur `857611,6261896` ; Notre-Dame de la Mer `857593,6261228` ; chapelle Saint-Michel `863049,6263280` ; église Saint-Blaise `862980,6263586` ; maison des consuls `862983,6263644`
- Regarder : le polygone AC1 coïncide-t-il avec le bâtiment BD TOPO et avec le relief ?
- Constat :
- Choix :

### 1.5 Murs de pierres sèches hors oppidum
- [ ] Fait
- Aller à : `865386,6261834` ; `864598,6262167` ; `861036,6266270`
- Regarder : enclos, terrasses agricoles, limites de parcelles ? Datation possible (avant / après 1800) ?
- Constat :
- Choix (exclusion / aucune) :

### 1.6 Murs de soutènement (97 sur l'emprise)
- [ ] Fait
- Aller à : `863637,6261735` ; `864538,6263599` ; `860876,6266206`
- Regarder : talus de route, terrasse, aménagement de rive ?
- Constat :
- Choix (exclusion / aucune) :

### 1.7 Routes et voie ferrée
- [ ] Fait
- Aller à : une route en remblai ou déblai au choix, puis la voie ferrée
- Regarder : signature sur l'ombrage (talus, fossés) ; largeur affectée de part et d'autre
- Constat :
- Choix (exclusion + largeur, ou aucune) :

### Déjà décidé (pas de contrôle nécessaire)
- Blockhaus `0858_6263` (`858250,6262928`, `858281,6262910`) : **exclusion** (XXe s. probable, hors période)
- Arène `0857_6262` (`857785,6261088`) : **exclusion** (arènes modernes)

---

## 2. Géoréférencer les plans du site

Méthode commune : Raster → Géoréférenceur ; transformation Polynomiale 1 ; SCR cible EPSG:2154 ;
sortie GeoTIFF LZW à côté de l'image (`…_l93.tif`, régénérable, ignoré par Git) ;
« Enregistrer les points GCP » coché (`….points`, **versionné**). 6 à 10 points répartis sur
tout le plan, non alignés, sur des repères nets (pas de courbes de niveau, pas de bords de
feuille). Pour chaque point : clic sur le plan, puis « Depuis le canevas de la carte » → clic
sur l'ombrage. Relever les résidus, refaire les points aberrants.

### 2.1 Plan du site — Gallia 2026, Fig. 1 (plan principal)

Fichier : `data\reference\saint_blaise\gallia_2026_duval_fig1_plan_site.jpg` (nord en haut, barre d'échelle 50 m, pas de grille de coordonnées).

- [ ] Points de calage, par exemple : chapelle Saint-Blaise (près de « village médiéval de Castelveyre » ; emprise AC1 vers `860497,6264685`), tour II, tour I, tour méridionale (« tour sud » sur la figure), saillant Ψ au nord-est, bâtiment de la bergerie, rebord de la falaise ouest
- [ ] Barre d'échelle mesurée sur le plan géoréférencé : doit faire 50 m
- [ ] Rempart hellénistique et enceinte numérisés dans une couche temporaire, mesurés (`$length`, `$area`)
- [ ] Face C de la tour méridionale mesurée sur le plan géoréférencé (Fig. 2 : 14,90 m)

- Nombre de points :
- Erreur moyenne (m) :
- Barre d'échelle mesurée (m) :
- Longueur du rempart hellénistique (attendu > 450 m ; dépliant : > 400 m) :
- Surface enclose (attendu près de 5 ha ; dépliant : 5,5 ha) :
- Face C de la tour méridionale (attendu 14,90 m) :
- Remarques :

### 2.2 Plan du BCH (complément : remparts par période)

Fichier : `data\reference\saint_blaise\plan_archeologique.jpg` (nord en haut, barre d'échelle 50 m).

- [ ] Calé sur l'ombrage, ou sur la Fig. 1 géoréférencée (mêmes tours et saillants)
- [ ] Barre d'échelle mesurée : doit faire 50 m
- [ ] Écart avec la Fig. 1 sur les remparts : quelques mètres au plus ?

- Nombre de points :
- Erreur moyenne (m) :
- Écart avec la Fig. 1 (m) :
- Remarques :

---

## 3. Plan de visite 2012 (après la Fig. 1)

- [x] Dépliant dans `data\reference\saint_blaise\depliant_visite_2012.pdf` (ignoré par Git : droits)
- [ ] Exporter la page 3 (plan) en image
- [ ] Géoréférencer sur la Fig. 1 géoréférencée (**nord vers la gauche**)
- [ ] Repérer les 20 points numérotés absents de la Fig. 1 (tombes rupestres, silos, puits-citerne, mur d'enceinte de Castelveyre de 1231…)

- Remarques :

---

## 4. Après l'ajout de la dalle `0857_6263`

- [ ] Raccords du MNT avec `0857_6262`, `0858_6262`, `0858_6263`, `0858_6264`, `0857_6264` : pas de marche ni de couture visible
- Constat :
