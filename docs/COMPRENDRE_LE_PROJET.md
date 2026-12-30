# Comprendre le projet en profondeur

Ce document explique le projet depuis zéro : chaque notion, chaque écran et chaque chiffre. Il complète la
[présentation](PRESENTATION.md), plus courte, et le [guide du développeur](GUIDE_DEVELOPPEUR.md), consacré au code.

**Pressé ? Lisez les parties 1, 6 et 9.**

1. [L'idée générale](#1-lidée-générale)
2. [Les données](#2-les-données)
3. [Le graphe routier](#3-le-graphe-routier)
4. [Le réseau de neurones](#4-le-réseau-de-neurones)
5. [Le graphe de connaissances](#5-le-graphe-de-connaissances)
6. [Une alerte suivie de bout en bout](#6-une-alerte-suivie-de-bout-en-bout)
7. [Les écrans, un par un](#7-les-écrans-un-par-un)
8. [Comprendre les scores](#8-comprendre-les-scores)
9. [Questions fréquentes](#9-questions-fréquentes)
10. [Glossaire](#10-glossaire)

## 1. L'idée générale

Un embouteillage se propage. Quand une voie rapide bloque à un endroit, les voitures s'accumulent derrière, et le tronçon précédent
ralentit à son tour. Pour prédire le trafic à un endroit, il faut donc regarder aussi ses voisins.

Le projet répond à deux questions :

- **Que va-t-il se passer ?** Un réseau de neurones sur graphe (GNN) prédit les vitesses de l'heure suivante.
- **Pourquoi ?** Un graphe de connaissances applique des règles lisibles et garde la preuve de chaque conclusion.

Cette alliance s'appelle une approche **neuro-symbolique** : « neuro » pour le réseau de neurones, « symbolique » pour les règles.

Le trajet d'une information est le suivant :

1. les capteurs mesurent des vitesses ;
2. le GNN prédit la suite ;
3. mesures et prédictions entrent dans le graphe de connaissances ;
4. les règles en tirent des conclusions ;
5. l'application affiche la prédiction, l'alerte et sa preuve.

## 2. Les données

**METR-LA** contient les vitesses de 207 capteurs placés sur les autoroutes de Los Angeles, du 1er mars au 27 juin 2012. Une mesure est
prise toutes les 5 minutes, soit 288 par jour et 34 272 en tout, pour chaque capteur.

Les vitesses sont en miles par heure (mph) : 40 mph ≈ 64 km/h et 65 mph ≈ 105 km/h.

**Le piège du zéro.** Dans ce fichier, 0 veut dire « mesure manquante », pas « voiture à l'arrêt ». Cela concerne 8,1 % des valeurs. Si on
les gardait, le modèle apprendrait de faux embouteillages. Elles sont donc exclues partout.

**Le découpage.** On sépare les données dans l'ordre du temps :

| Partie | Séquences | À quoi elle sert |
|---|---|---|
| Entraînement (70 %) | 23 974 | Le modèle apprend |
| Validation (10 %) | 3 425 | On choisit la meilleure version |
| Test (20 %) | 6 850 | On mesure le score final |

Pourquoi ne pas mélanger ? Parce que 08:00 et 08:05 se ressemblent beaucoup. Si l'un servait à apprendre et l'autre à tester, le score
serait trop flatteur. Ici, le test porte sur des semaines que le modèle n'a jamais vues.

## 3. Le graphe routier

Un **graphe** est un ensemble de points reliés par des traits. Ici, les points sont les capteurs et les traits sont des liens routiers.

**Le poids d'un lien** dit à quel point deux capteurs sont proches par la route :

```
poids = exp( -(distance / 2584)² )
```

2 584 mètres est l'écart-type des distances du réseau. Exemple réel, du capteur 764766 au capteur 717486 : la distance est de 654 m, donc
`exp(-(654 / 2584)²) = 0,94`. C'est un lien très fort.

Sous 0,1, le lien est supprimé. Cela revient à couper au-delà d'environ 3,9 km. Il reste **1 515 liens**.

**Le sens du trafic** n'est pas fourni. On le devine grâce aux distances : de 764766 à 717486 il y a 654 m, mais 6 034 m dans l'autre
sens, car il faut sortir de l'autoroute et faire demi-tour. Quand le retour est au moins 5 fois plus long, on conclut que le trafic va de
l'un vers l'autre. On obtient **278 liens orientés**.

> **Amont et aval.** Les voitures vont de l'amont vers l'aval, comme l'eau d'une rivière. Un bouchon, lui, remonte vers l'amont.

## 4. Le réseau de neurones

### Ce qu'il reçoit et ce qu'il donne

Il reçoit les 12 dernières mesures de chaque capteur (une heure). Il donne les 12 suivantes (une heure).

### Comment il calcule

**Étape 1 : lire l'historique.** Les 12 vitesses, avec 12 indicateurs « présente ou manquante », sont résumées en 48 nombres.

**Étape 2 : ajouter le contexte.** Le modèle apprend une petite fiche de 24 nombres pour chaque capteur, chaque créneau de 5 minutes et chaque
jour de la semaine. Il sait ainsi qu'un lundi à 08:00 ne ressemble pas à un dimanche à 03:00.

**Étape 3 : diffuser.** Chaque capteur reçoit l'information de ses voisins, d'autant plus que le lien est fort. Exemple simplifié : B a deux
voisins, A à 60 mph (poids 0,5) et C à 20 mph (poids 0,9). L'information reçue par B est :

```
(0,5 × 60 + 0,9 × 20) / (0,5 + 0,9) = 34,3 mph
```

B « sent » que C est bloqué. Dans le vrai modèle, ce sont des résumés appris qui circulent, pas les vitesses elles-mêmes. La diffusion se
fait sur deux pas, donc aussi avec les voisins des voisins, et sur trois graphes :

- le graphe routier dans le sens aller ;
- le graphe routier dans le sens retour ;
- un graphe **appris**, qui relie des capteurs au comportement lié même s'ils sont éloignés.

Les deux premiers viennent de l'idée de **DCRNN**, le troisième de **Graph WaveNet**.

**Étape 4 : prédire.** Une dernière couche donne les 12 vitesses futures.

### Comment il apprend

Le modèle prédit, compare avec la réalité, puis corrige légèrement ses 196 984 paramètres. Une **époque** est un passage complet sur les
données d'entraînement. Le modèle livré a fait 5 époques, et son erreur de validation est passée de 3,23 à 2,83 mph.

### L'expérience sans graphe

Pour savoir si le graphe sert vraiment, on entraîne le même modèle sans aucun échange entre capteurs. C'est une **ablation**. À 30 minutes,
l'erreur passe de 3,09 à 3,24 mph : le graphe aide.

## 5. Le graphe de connaissances

### RDF : tout écrire en triplets

Chaque information est une phrase de trois mots : sujet, relation, objet.

```turtle
capteur:764766   tr:directlyUpstreamOf   capteur:717486 .
```

« Le capteur 764766 est directement en amont du capteur 717486. » À 07:45, le graphe complet compte environ 25 600 triplets.

### L'ontologie : définir le vocabulaire

L'ontologie dit ce qui existe : des capteurs, des liens, des observations, des prédictions, des congestions. Elle réutilise des vocabulaires
standards : **SOSA** pour les capteurs et les mesures, **GeoSPARQL** pour les positions, **PROV-O** pour l'origine des informations.

### OWL : déduire des faits nouveaux

La relation « en amont de » est déclarée **transitive** : si A est en amont de B, et B en amont de C, alors A est en amont de C. La machine
complète seule : 278 liens directs donnent **1 157** relations.

### Les règles : raisonner sur le trafic

| Règle | Si… | Alors… | À 07:45 |
|---|---|---|---|
| R1 | vitesse mesurée sous 40 mph | congestion observée | 105 * |
| R2 | déjà congestionné 15 minutes plus tôt | congestion installée | 48 |
| R3 | capteur fluide juste en amont d'une congestion | remontée de file possible | 27 |
| R4 | vitesse prédite sous 40 mph | congestion prédite | 173 ** |
| R5 | R3 et R4 d'accord | alerte corroborée | 9 ** |

\* Aux deux instants utilisés, 07:30 et 07:45. \*\* En tout, pour les trois horizons (15, 30 et 60 minutes).

Voici le cœur de R3, écrit en SPARQL :

```sparql
?ev a tr:CongestionEvent ; tr:atTime ?t ; tr:atSensor ?s .   # un capteur ?s est congestionné
?up tr:directlyUpstreamOf ?s .                               # ?up est juste avant lui
FILTER NOT EXISTS { ?own tr:atSensor ?up ; tr:atTime ?t ; a tr:CongestionEvent . }   # ?up roule encore
```

### PROV-O : garder la preuve

Chaque conclusion cite ce dont elle vient avec `prov:wasDerivedFrom`. En suivant ces liens, on remonte de l'alerte jusqu'aux mesures.

### SHACL : vérifier la qualité

SHACL est une liste de contrôles : une vitesse est entre 0 et 100 mph (0 exclu), un capteur est dans la région de Los Angeles, tout fait
déduit cite une preuve.

### Pas de triche avec le futur

Comme on rejoue le passé, on connaît la suite. Les vitesses futures sont donc rangées dans un graphe séparé, que les règles ne lisent
jamais. Un test automatique le vérifie.

## 6. Une alerte suivie de bout en bout

**Le 13 juin 2012 à 07:45, capteur 764766.**

| Étape | Ce qui se passe |
|---|---|
| Mesure | 764766 roule à 40,4 mph : juste au-dessus du seuil, donc pas congestionné |
| R1 et R2 | 717486, son voisin en aval, est congestionné à 07:30 (32,1 mph) et à 07:45 |
| R3 | 764766 est juste en amont : la file peut remonter jusqu'à lui |
| GNN et R4 | Le modèle prévoit 35,4 mph à 08:15 : congestion prédite |
| R5 | Les deux raisonnements concordent : **alerte corroborée** |
| Réalité | À 08:15, on mesure 38,1 mph : l'alerte était juste |

L'écran affiche exactement cette chaîne, à gauche :

![Preuve de l'alerte et influence des voisins](images/explication.png)

**À droite, l'influence des voisins.** Le raisonnement par règles n'explique pas le GNN lui-même. Pour cela, on cache un voisin et on
recalcule. Avec 717486, la prédiction est plus basse de 1,11 mph que sans lui. Ce voisin pousse donc vers la congestion. Cette méthode
s'appelle l'**occlusion**.

Les deux explications désignent le même coupable, 717486, par deux chemins différents.

## 7. Les écrans, un par un

### Supervision

![Écran de supervision](images/supervision.png)

- **La courbe rouge en haut** montre le nombre de capteurs congestionnés pendant la journée. On voit la pointe du matin et celle du soir, plus
  forte. On peut glisser le curseur ou lancer la lecture.
- **+15, +30, +60 min** choisit l'horizon de prédiction.
- **L'état des capteurs** : 55 congestionnés, 14 ralentis (entre 40 et 50 mph), 134 fluides, 4 sans mesure.
- **L'erreur du modèle** (4,28 mph) concerne cet instant précis. Elle dépasse la moyenne du test (3,09), car l'heure de pointe est plus difficile à prédire.
- **La carte** affiche le mesuré, le prédit ou le réel. Un clic choisit un capteur.
- **La courbe du capteur** : bleu pour le mesuré, orange pour le prédit, vert pointillé pour ce qui s'est vraiment passé.

### Explorer

![Carte des capteurs](images/explorer-los-angeles.png)

Une grande carte pour chercher un capteur, changer de fond ou se localiser. L'onglet Burundi montre les 18 anciennes provinces, sans
trafic, car aucune mesure n'est disponible.

### Simulation

![Simulation d'un ralentissement](images/simulation.png)

On se demande : « et si ça bloquait ici ? » On impose 10 mph à 764766. Sa prédiction à 30 minutes passe de 35,4 à 20,6 mph, et ses voisins
changent aussi. C'est la réaction du **modèle**, pas une preuve de ce qui arriverait sur la route.

### Évaluation

![Scores des modèles](images/evaluation.png)

Tous les scores du projet, calculés sur le jeu de test. La partie 8 explique comment les lire.

### SPARQL

![Requête SPARQL](images/sparql.png)

| Question | Ce qu'elle montre |
|---|---|
| Q1 Inventaire des capteurs | Les positions et les liens |
| Q2 Amont transitif | La déduction OWL |
| Q3 Congestions en cours | Les règles R1 et R2 |
| Q4 Erreurs du modèle | Les plus grands écarts entre prédit et réel |
| Q5 Alertes corroborées | L'accord entre le GNN et les règles |
| Q6 Évolution du réseau | La vitesse moyenne sur une heure |

### Qualité

![Violations SHACL](images/qualite.png)

Le graphe normal est conforme. En cochant la case, on ajoute trois éléments faux : un capteur à Bujumbura, une vitesse de 0 et une congestion
sans preuve. Ils provoquent cinq erreurs, car le capteur en cause trois à lui seul (latitude, longitude, géométrie absente).

## 8. Comprendre les scores

### Prédire la vitesse

- **MAE** : l'erreur moyenne. Si on prédit 50 et 30 alors que la réalité est 47 et 35, les erreurs sont 3 et 5, donc MAE = 4.
- **RMSE** : comme la MAE, mais les grosses erreurs comptent davantage.
- **MAPE** : l'erreur en pourcentage de la vitesse réelle.

| À 30 minutes | MAE | RMSE | MAPE |
|---|---|---|---|
| Moyenne historique | 4,19 | 7,85 | 13,0 % |
| Notre modèle sans graphe | 3,24 | 6,61 | 9,4 % |
| **Notre modèle avec graphe** | **3,09** | **6,22** | **8,7 %** |
| DCRNN | 3,19 | 6,56 | 8,7 % |

La **moyenne historique** prédit la vitesse habituelle pour ce jour et cette heure. Un modèle qui ne la bat pas ne sert à rien. C'était le cas
de notre première version (5,30).

### Détecter une congestion

- **Précision** : parmi les alertes émises, combien sont justes ?
- **Rappel** : parmi les vraies congestions, combien sont trouvées ?
- **F1** : une note unique qui équilibre les deux.

Pour le GNN seul, à 40 mph et 30 minutes : 121 121 alertes justes, 19 552 fausses et 32 609 congestions manquées.

```
précision = 121 121 / (121 121 + 19 552) = 86,1 %
rappel    = 121 121 / (121 121 + 32 609) = 78,8 %
```

| Méthode | F1, tous les cas | F1, débuts de congestion |
|---|---|---|
| Règles seules | 0,672 | 0,223 |
| GNN seul | 0,823 | 0,478 |
| GNN, seuil réglé | 0,826 | 0,506 |
| GNN et règles | 0,825 | 0,503 |
| DCRNN | 0,822 | 0,500 |

**Les débuts de congestion** sont les cas où le capteur roule encore bien. Ils sont plus durs, mais plus utiles : prévenir d'un bouchon déjà
là n'aide personne.

**Ce qu'il faut en retenir :** les règles n'améliorent pas la détection par rapport à un simple réglage du seuil. Leur valeur est
l'explication, et la fiabilité des alertes confirmées (89,1 % de précision, mais seulement 64,7 % de rappel).

## 9. Questions fréquentes

**Est-ce du temps réel ?**
Non. L'application rejoue trois jours réels de juin 2012. Avec un flux de capteurs, le même modèle pourrait prédire en direct.

**Le modèle est-il meilleur que DCRNN ?**
Son erreur moyenne est un peu plus basse que celle du fichier de prédictions fourni avec DCRNN_PyTorch. DCRNN n'a pas été réentraîné ici, et
notre modèle n'a été testé qu'avec une seule graine aléatoire. On ne peut donc pas affirmer qu'il est meilleur en général.

**Le graphe est-il vraiment utile ?**
L'erreur baisse de 0,11 à 0,14 mph selon l'horizon. C'est encourageant, mais il faudrait répéter l'essai avec plusieurs graines. La version
sans graphe a aussi moins de paramètres.

**Pourquoi garder les règles si elles n'améliorent pas le score ?**
Parce qu'un opérateur doit pouvoir comprendre et vérifier une alerte avant d'agir.

**Pourquoi un graphe RDF plutôt qu'une base de données classique ?**
Il permet de déduire des faits (OWL), d'écrire des règles lisibles, de garder leurs preuves et d'utiliser des vocabulaires standards.

**Pourquoi 40 mph comme seuil ?**
C'est un choix du projet pour des autoroutes où l'on roule en général au-dessus de 60 mph. L'écran Évaluation donne aussi les scores à 30 et 50 mph.

**Peut-on l'utiliser au Burundi ?**
La méthode, oui. Le modèle, non : il a appris les habitudes de Los Angeles. Il faudrait des capteurs ou des données GPS, un graphe des routes et un
nouvel entraînement.

**Quelles sont les principales limites ?**
Des données de 2012, un entraînement court (5 époques), une seule graine et un sens du trafic deviné à partir des distances.

## 10. Glossaire

| Mot | Sens |
|---|---|
| **Ablation** | Retirer une partie du modèle pour mesurer son utilité |
| **Amont / aval** | Avant / après, dans le sens du trafic |
| **Corroborée** | Confirmée par deux raisonnements différents |
| **DCRNN** | Modèle de prévision du trafic publié avec METR-LA, notre référence |
| **Diffusion** | Circulation de l'information entre capteurs voisins |
| **Époque** | Un passage complet sur les données d'entraînement |
| **GNN** | Réseau de neurones qui travaille sur un graphe |
| **Graine aléatoire** | Nombre qui fixe le hasard, pour refaire le même essai |
| **Horizon** | Distance dans le futur : 15, 30 ou 60 minutes |
| **Occlusion** | Cacher une donnée pour mesurer son influence |
| **Ontologie** | Vocabulaire formel d'un domaine |
| **Persistance** | Méthode simple : prédire que rien ne change |
| **Triplet** | Phrase RDF : sujet, relation, objet |
