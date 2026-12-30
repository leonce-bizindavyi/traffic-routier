# Projet 21 — Prédiction du trafic routier et exploration sémantique du réseau

Application web qui prévoit la vitesse du trafic sur les autoroutes de Los Angeles et explique ses alertes.
Elle combine un **réseau de neurones sur graphe** (PyTorch) et un **graphe de connaissances** (RDF, OWL, SPARQL, SHACL).

Master 1 — Systèmes d'information et intelligence artificielle, Université du Burundi, 2025-2026.

Documentation : [comprendre le projet en profondeur](docs/COMPRENDRE_LE_PROJET.md), [présentation en images](docs/PRESENTATION.md) et [guide du développeur](docs/GUIDE_DEVELOPPEUR.md).

## Lancer l'application

Le dépôt contient tout le nécessaire à la démonstration : modèle entraîné, graphe et trois jours de données.

**Backend** (Python 3.12 ou plus récent), depuis `backend/` :

```
python -m venv env
env\Scripts\activate            # Linux et macOS : source env/bin/activate
pip install -r requirements.txt
python manage.py runserver
```

**Frontend** (Node 20.19 ou plus récent), depuis `frontend/` :

```
npm install
npm run dev
```

- Application : http://localhost:3000
- L'onglet Explorer utilise Mapbox : copiez `frontend/.env.example` vers `frontend/.env` et ajoutez votre jeton public.
- Documentation de l'API : http://localhost:8000/api/docs/

**Avec Docker** : copiez `.env.example` vers `.env`, choisissez une clé, puis `docker compose up --build` et ouvrez http://localhost:8080.

**Tests**, depuis `backend/` : `python -m pytest`

## Trois graphes à ne pas confondre

| Graphe | Contenu | Rôle |
|---|---|---|
| Graphe routier | 207 capteurs, 1 515 liens pondérés par la distance | Matrice utilisée par le GNN |
| Graphe de connaissances | Les mêmes capteurs et liens en RDF, plus mesures, prédictions et faits déduits | Requêtes, règles, preuves, provenance |
| Graphe de calcul | Opérations de PyTorch | Apprentissage |

Les deux premiers sont construits à partir du même fichier de distances (`apps/forecasting/ml/graph.py`).

## Données

METR-LA, publié avec [DCRNN](https://github.com/liyaguang/DCRNN) (Li et al., ICLR 2018) : 207 capteurs, 34 272 pas de 5 minutes,
du 1er mars au 27 juin 2012, vitesses en mph.

- 8,1 % des valeurs sont manquantes et codées 0. Elles sont exclues de l'apprentissage, des métriques et du graphe RDF.
- Découpage chronologique 70 / 10 / 20 %, identique à DCRNN.
- Le code DCRNN est sous licence MIT ; la source ne précise pas la licence des données.
- `adj_mx.pkl` avait été abîmé par la conversion des fins de ligne de Git sous Windows. Il a été réparé et `.gitattributes` évite la récidive.

## Modèle

`DiffusionSTGNN` (196 984 paramètres) reçoit une heure de mesures et prévoit l'heure suivante. Il combine des identités apprises
(capteur, créneau horaire, jour), une diffusion dans les deux sens du graphe routier, comme DCRNN, et une adjacence apprise,
comme Graph WaveNet.

## Résultats

Erreur absolue moyenne (MAE, en mph) sur les 6 850 fenêtres de test, valeurs manquantes exclues :

| Modèle | 15 min | 30 min | 60 min |
|---|---|---|---|
| Persistance | 4,02 | 5,09 | 6,80 |
| Moyenne historique | 4,19 | 4,19 | 4,19 |
| Ancien modèle du projet (GCN-GRU) | 4,82 | 5,30 | 6,11 |
| Notre modèle sans graphe | 2,84 | 3,24 | 3,65 |
| **Notre modèle avec graphe** | 2,73 | 3,09 | 3,51 |
| DCRNN (référence) | 2,77 | 3,19 | 3,77 |

Les deux variantes ont été entraînées 5 époques (2 puis 3 après reprise) avec la même graine. Retirer le graphe augmente l'erreur de 0,11 à 0,14 mph.
Cette variante a aussi moins de paramètres (131 100), et une seule graine a été testée : l'écart est un indice, pas une preuve.
Notre modèle fait un peu mieux que DCRNN en MAE aux trois horizons. La comparaison porte sur le fichier de prédictions fourni avec
DCRNN_PyTorch : nous n'avons pas réentraîné DCRNN nous-mêmes.

Détection de congestion (vitesse sous 40 mph dans 30 minutes), score F1 :

| Méthode | Tous les cas | Débuts de congestion |
|---|---|---|
| Règles seules | 0,672 | 0,223 |
| GNN seul | 0,823 | 0,478 |
| GNN, seuil ajusté | 0,826 | 0,506 |
| GNN et règles | 0,825 | 0,503 |
| Alertes corroborées (R5) | 0,750 | 0,230 |
| DCRNN | 0,822 | 0,500 |

À ce seuil, les règles n'améliorent presque pas la détection : leur apport principal est l'explication des alertes.

## Web sémantique

L'ontologie (`resources/ontology/traffic.ttl`) étend SOSA, GeoSPARQL et PROV-O.

**OWL RL.** `tr:directlyUpstreamOf` est une sous-propriété de `tr:upstreamOf`, transitive et d'inverse `tr:downstreamOf`.
278 liens directs donnent 1 157 relations d'amont. Le sens du trafic n'est pas fourni par METR-LA : un lien est dit orienté quand
le trajet retour est au moins 5 fois plus long. C'est une heuristique.

**Règles SPARQL CONSTRUCT** (`resources/sparql/rules/`) :

| Règle | Conclusion |
|---|---|
| R1 | Vitesse mesurée sous 40 mph : congestion observée |
| R2 | Congestion maintenant et 15 minutes plus tôt : congestion installée |
| R3 | Capteur fluide juste en amont d'une congestion : remontée de file possible |
| R4 | Vitesse prédite par le GNN sous 40 mph : congestion prédite |
| R5 | R3 et R4 d'accord sur un capteur : alerte corroborée |

Chaque fait déduit cite ses prémisses avec `prov:wasDerivedFrom`, ce qui permet d'afficher sa preuve complète.
Les vitesses mesurées après l'instant choisi sont dans un graphe nommé séparé, jamais utilisé par les règles.

**SHACL** (`resources/ontology/shapes.ttl`) contrôle capteurs, liens, mesures, prédictions et faits déduits.

## Reproduire les résultats

Placez `metr-la.h5` dans `backend/data/raw/` et indiquez `DCRNN_PREDICTIONS` dans `backend/.env` (voir `.env.example`).

```
python manage.py build_kg
python manage.py train_model --name stgnn --epochs 15 --stop-after 2
python manage.py train_model --name stgnn_nograph --no-graph --epochs 15 --stop-after 2
python manage.py train_model --name stgnn --resume --epochs 3 --lr 0.0015
python manage.py train_model --name stgnn_nograph --no-graph --resume --epochs 3 --lr 0.0015
python manage.py evaluate_model
python manage.py build_replay
```

Sans `--stop-after`, l'entraînement va au bout des 15 époques. Un GPU est utilisé s'il est disponible.
`python manage.py load_fuseki` charge une photographie du graphe dans Apache Jena Fuseki (`docker compose --profile fuseki up`).

## Limites

- Relecture de données de 2012, pas de flux en direct.
- Entraînement court : 5 époques, une seule graine aléatoire.
- La simulation montre la réaction du modèle à une mesure modifiée, pas la physique du trafic.
- Le fichier de prédictions DCRNN vient de DCRNN_PyTorch ; les conditions exactes de sa production ne sont pas documentées.
# traffic-routier
# traffic-routier
