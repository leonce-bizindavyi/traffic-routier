# Prédire et expliquer les embouteillages de Los Angeles

**Projet 21 — Prédiction du trafic routier et exploration sémantique du réseau**
Master 1 SIIA, Université du Burundi

Notre application prédit la vitesse du trafic jusqu'à une heure à l'avance sur 207 capteurs d'autoroute. Elle explique aussi
chaque alerte, étape par étape, jusqu'aux mesures qui l'ont déclenchée.

![Écran de supervision : carte des capteurs, indicateurs et courbe de prédiction](images/supervision.png)

## Le problème

Un réseau de neurones prédit bien le trafic, mais il ne dit pas pourquoi. Un graphe de connaissances explique bien, mais il ne prédit
pas. Nous avons réuni les deux :

| Partie | Rôle | Technologies |
|---|---|---|
| Réseau de neurones sur graphe (GNN) | Prédire les vitesses à 15, 30 et 60 minutes | PyTorch |
| Graphe de connaissances | Décrire le réseau, raisonner et justifier | RDF, OWL, SPARQL, SHACL, PROV-O |
| Application web | Explorer, simuler et contrôler | Django, React |

## Les données

Nous utilisons **METR-LA**, un jeu de données public de référence, dans la version fournie avec le modèle DCRNN.

- 207 capteurs sur les autoroutes de Los Angeles
- Une mesure de vitesse toutes les 5 minutes, du 1er mars au 27 juin 2012
- 34 272 instants, dont 8,1 % de valeurs manquantes, exclues des calculs
- 70 % pour l'entraînement, 10 % pour la validation, 20 % pour le test, dans l'ordre du temps

L'application rejoue trois journées réelles du jeu de test : les 13, 14 et 15 juin 2012.

## Résultats : prédire la vitesse

Erreur moyenne (MAE) en mph sur 6 850 séquences de test. Plus petit = meilleur.

| Modèle | 15 min | 30 min | 60 min |
|---|---|---|---|
| Répéter la dernière mesure | 4,02 | 5,09 | 6,80 |
| Moyenne historique | 4,19 | 4,19 | 4,19 |
| Première version du projet | 4,82 | 5,30 | 6,11 |
| Notre modèle sans graphe | 2,84 | 3,24 | 3,65 |
| **Notre modèle avec graphe** | **2,73** | **3,09** | **3,51** |
| DCRNN (référence) | 2,77 | 3,19 | 3,77 |

- L'erreur à 30 minutes baisse de **41,7 %** par rapport à notre première version.
- Notre modèle fait un peu mieux que les prédictions DCRNN aux trois horizons.
- Le graphe routier réduit l'erreur : 3,09 avec, contre 3,24 sans, à 30 minutes.

![Écran d'évaluation : chiffres clés, tableau des erreurs et courbe d'apprentissage](images/evaluation.png)

## Résultats : détecter les congestions

Une congestion est une vitesse sous 40 mph. Le score F1 mesure la qualité des alertes à 30 minutes (1 = parfait).

| Méthode | F1 |
|---|---|
| Règles seules | 0,672 |
| GNN seul | 0,823 |
| GNN et règles | 0,825 |
| DCRNN | 0,822 |

Les règles n'améliorent presque pas ce score. Leur apport est ailleurs : elles **justifient** les alertes. Quand une règle et le GNN sont
d'accord, l'alerte est juste dans 89,1 % des cas, contre 86,1 % pour le GNN seul. En échange, elle repère moins de congestions
(64,7 % contre 78,8 %).

![Tableau comparant les règles, le GNN et leur combinaison](images/detection.png)

## Pourquoi cette prédiction ?

Prenons le capteur 764766, le 13 juin à 07:45. Il roule encore à 40,4 mph. Le GNN prévoit 35,4 mph à 08:15 ; la vitesse mesurée
ensuite sera de 38,1 mph. La congestion annoncée a bien eu lieu.

![Arbre de preuve, influence des voisins et voisinage dans le graphe](images/explication.png)

L'écran donne deux explications :

1. **Le raisonnement.** Le capteur 717486, juste en aval, est congestionné depuis au moins 15 minutes. La file peut donc remonter jusqu'à
   764766. Le GNN prévoit aussi une congestion : les deux concordent, et une alerte corroborée est émise.
2. **L'influence des voisins.** On masque un voisin, puis on regarde de combien la prédiction change. Ici, 717486 la fait baisser de
   1,11 mph.

### Les cinq règles

| Règle | Si… | Alors… |
|---|---|---|
| R1 | la vitesse mesurée est sous 40 mph | congestion observée |
| R2 | la congestion était déjà là 15 minutes plus tôt | congestion installée |
| R3 | un capteur fluide est juste en amont d'une congestion | remontée de file possible |
| R4 | le GNN prédit une vitesse sous 40 mph | congestion prédite |
| R5 | R3 et R4 concordent | alerte corroborée |

## Et si le trafic ralentissait ici ?

On impose une vitesse à un capteur, puis le GNN et les règles sont relancés. Avec 10 mph imposés au capteur 764766, sa vitesse prédite
passe de 35,4 à 20,6 mph. Les capteurs voisins 717489 et 717490 ralentissent aussi, de 2,7 et 1,6 mph.

![Simulation d'un ralentissement et effet sur les capteurs voisins](images/simulation.png)

## Interroger le graphe

Six questions sont prêtes en SPARQL, et chacun peut écrire la sienne. Ici : quelles alertes sont soutenues à la fois par le GNN et par
une règle ?

![Requête SPARQL et ses résultats](images/sparql.png)

## Contrôler la qualité

Les contraintes SHACL vérifient environ 25 600 triplets. Pour prouver que le contrôle fonctionne, on ajoute trois éléments faux, dont
un capteur placé à Bujumbura. Les cinq erreurs qu'ils contiennent sont détectées.

![Cinq violations SHACL détectées](images/qualite.png)

## Explorer la carte

La carte montre les capteurs de Los Angeles à l'heure choisie, avec recherche et géolocalisation.

![Carte des capteurs de Los Angeles](images/explorer-los-angeles.png)

Elle affiche aussi le Burundi, avec ses 18 provinces d'avant la réforme de 2025. Aucune donnée de trafic n'y est disponible pour l'instant.

![Carte des provinces du Burundi](images/explorer-burundi.png)

## Limites

- Les données datent de 2012 : l'application rejoue le passé, elle n'est pas en temps réel.
- Le modèle a été entraîné 5 époques avec une seule graine aléatoire. L'apport du graphe reste à confirmer sur plusieurs essais.
- Nous comparons avec le fichier de prédictions fourni avec DCRNN_PyTorch. Nous n'avons pas réentraîné DCRNN.
- Le sens de circulation n'est pas fourni par METR-LA : il est déduit des distances entre capteurs.
- La simulation montre la réaction du modèle, pas la physique du trafic.

## Suite possible

1. Entraîner plus longtemps, avec plusieurs graines aléatoires.
2. Brancher un flux de mesures en direct.
3. Installer des capteurs à Bujumbura et réentraîner le modèle sur ces données.

## Conclusion

Le projet réunit une prédiction précise et une explication vérifiable. Chaque alerte peut être suivie jusqu'aux mesures de départ, et chaque
score affiché vient d'une évaluation reproductible.

Pour le fonctionnement interne, voir le [guide technique](GUIDE_DEVELOPPEUR.md).
