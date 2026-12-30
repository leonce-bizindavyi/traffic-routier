# Guide du développeur

Ce guide explique comment le projet fonctionne et comment le modifier. Pour l'installation, voir le [README](../README.md). Pour une
visite en images, voir la [présentation](PRESENTATION.md).

## Vue d'ensemble

L'application rejoue trois jours de trafic (13 au 15 juin 2012) sur 207 capteurs de Los Angeles. À chaque instant, elle combine les
prédictions d'un GNN avec des règles SPARQL sur un graphe RDF.

```mermaid
flowchart LR
  raw[METR-LA<br/>data/raw] --> train[train_model] --> ckpt[checkpoints/stgnn.pt]
  raw --> eval[evaluate_model] --> bench[metrics/benchmarks.json]
  ckpt --> eval
  raw --> replay[build_replay] --> npz[demo/replay.npz]
  ckpt --> replay
  raw --> kg[build_kg] --> ttl[kg/*.ttl]
  npz --> api[API Django]
  ttl --> api
  ckpt --> api
  bench --> api
  api --> ui[Interface React]
```

À gauche, les commandes hors ligne. À droite, ce qui tourne pendant l'utilisation. **L'application n'a besoin que des fichiers de
`backend/resources/`**, tous présents dans Git : ni base de données, ni données brutes.

## Organisation du code

| Dossier | Contenu |
|---|---|
| `backend/apps/api/` | Routes et vues REST |
| `backend/apps/datasets/services/replay.py` | Lecture de `replay.npz`, conversion heure → pas de temps |
| `backend/apps/forecasting/ml/` | Données, graphe, architecture et métriques |
| `backend/apps/forecasting/services/predictor.py` | Inférence avec le modèle entraîné |
| `backend/apps/forecasting/management/commands/` | `train_model`, `evaluate_model`, `build_replay` |
| `backend/apps/knowledge_graph/services/` | Graphe statique, photographie RDF, SPARQL, SHACL |
| `backend/apps/explanations/services/` | Preuves, occlusion et simulation |
| `backend/resources/` | Ontologie, règles, requêtes, modèles, scores, relecture |
| `frontend/src/components/` | Un fichier par écran ou panneau |
| `frontend/src/lib/` | Client d'API, état partagé, formats, graphiques |

## Données

METR-LA contient 34 272 pas de 5 minutes, en mph. **La valeur 0 signifie « manquant »**, jamais « à l'arrêt ». Tout nouveau calcul doit
l'exclure : les métriques, la perte d'entraînement et le graphe RDF le font déjà.

`split_origins` découpe les séquences dans l'ordre du temps, comme DCRNN : 23 974 pour l'entraînement, 3 425 pour la validation, 6 850
pour le test. La normalisation n'utilise que la période d'entraînement.

Deux fichiers ne sont pas dans Git et ne servent qu'à entraîner, évaluer ou reconstruire la relecture :

- `backend/data/raw/metr-la.h5`, à télécharger depuis les liens du dépôt [DCRNN](https://github.com/liyaguang/DCRNN) ;
- les prédictions DCRNN (`.npz`), dont le chemin se règle avec `DCRNN_PREDICTIONS` dans `backend/.env`.

### Graphe routier

Le poids entre deux capteurs suit la formule de DCRNN : `exp(-(distance / écart-type)²)`, mis à zéro sous 0,1. On obtient 1 515 liens.

METR-LA ne donne pas le sens du trafic. `directed_edges` considère un lien comme orienté quand le trajet retour est au moins 5 fois plus
long (`DIRECTION_RATIO`). C'est une heuristique, qui donne 278 liens orientés.

## Modèle

`DiffusionSTGNN` ([architecture.py](../backend/apps/forecasting/ml/architecture.py)) reçoit 12 pas (une heure) et prédit les 12 suivants,
pour tous les capteurs à la fois.

1. **Encodage** : les 12 vitesses normalisées et 12 indicateurs de présence donnent 48 valeurs par capteur.
2. **Identités apprises** : capteur, créneau de 5 minutes et jour de la semaine, 24 valeurs chacun. Total : 120.
3. **Deux blocs de diffusion** : chaque bloc propage l'information à 2 pas sur trois matrices (graphe aller, graphe retour, adjacence
   apprise), puis applique un petit réseau dense.
4. **Sortie** : une couche linéaire donne les 12 vitesses.

| | |
|---|---|
| Entrée et sortie | `(lot, 12, 207)` en mph |
| Paramètres | 196 984 (131 100 avec `--no-graph`) |
| Perte | MAE masquée (valeurs manquantes ignorées) |
| Optimiseur | AdamW, OneCycleLR, lots de 64 |
| Entraînement livré | 2 époques, puis 3 après `--resume` ; graine 42 |

`GCNGRU`, dans le même fichier, est la première version du projet. Elle sert seulement de point de comparaison.

## Graphe de connaissances

### Graphe statique

`build_kg` écrit deux fichiers dans `resources/kg/` : `static.ttl` (capteurs, liens) et `owl_inferred.ttl` (faits déduits par OWL RL).
La relation `tr:upstreamOf` est transitive : 278 liens directs donnent 1 157 relations d'amont.

### Photographie d'un instant

`get_snapshot(step)` ([snapshot.py](../backend/apps/knowledge_graph/services/snapshot.py)) construit un `Dataset` RDF avec cinq graphes nommés :

| Graphe | Contenu |
|---|---|
| Statique | Ontologie, capteurs, liens |
| Observations | Mesures de la dernière heure, une toutes les 15 minutes |
| Prédictions | Sorties du GNN à +15, +30 et +60 minutes |
| Déductions | Faits produits par les règles R1 à R5 |
| Vérification | Vitesses mesurées **après** l'instant choisi |

Les règles ne reçoivent jamais le graphe de vérification. Un test le garantit : gardez cette séparation, sinon les explications
utiliseraient le futur.

### Règles

Les règles sont des requêtes `CONSTRUCT` dans `resources/sparql/rules/`, exécutées dans l'ordre. Chacune voit les conclusions des
précédentes et cite ses prémisses avec `prov:wasDerivedFrom`.

Pour ajouter une règle :

1. créez `r6_nom.rq` dans `resources/sparql/rules/` ;
2. ajoutez `"r6_nom"` à `RULES` dans `snapshot.py` ;
3. déclarez la classe produite et la règle, avec leur `rdfs:label`, dans `resources/ontology/traffic.ttl` ;
4. ajoutez la classe à `KINDS` dans `explain.py` pour qu'elle apparaisse dans les preuves ;
5. ajoutez une forme SHACL dans `shapes.ttl` et un test.

## Explications et simulation

- **Preuves** (`proofs`) : remonte les liens `prov:wasDerivedFrom`, du fait déduit jusqu'aux mesures.
- **Occlusion** (`occlusion`) : remplace les mesures d'un voisin par « manquant » et mesure l'effet sur la prédiction, en mph.
- **Simulation** (`simulate`) : impose une vitesse sur les 4 derniers pas d'un capteur, puis relance le GNN et les règles R1 et R3. Elle décrit
  la réaction du modèle, pas la physique du trafic.

## API

Base : `/api/v1/`. Documentation interactive : http://localhost:8000/api/docs/

| Méthode et route | Paramètres | Réponse |
|---|---|---|
| `GET health/` | | État du service et du modèle |
| `GET replay/` | | Période disponible, seuil |
| `GET timeline/` | | Capteurs congestionnés à chaque pas |
| `GET network/` | `t`, `horizon` | Tous les capteurs : mesuré, prédit, réel |
| `GET alerts/` | `t` | Alertes de l'instant |
| `GET sensors/{id}/neighbors/` | | Voisins routiers |
| `GET sensors/{id}/series/` | `t` | Une heure mesurée, une heure prédite |
| `GET sensors/{id}/explain/` | `t`, `horizon` | Preuves et occlusion |
| `GET sensors/{id}/rdf/` | `t`, `format` | Turtle ou JSON-LD |
| `GET sparql/`, `GET sparql/{q1…q6}/` | `t` | Catalogue, ou résultat d'une question |
| `POST sparql/` | `query`, `t` | Résultat d'une requête libre |
| `POST simulation/` | `sensor_id`, `speed`, `horizon`, `t` | Avant et après |
| `GET benchmarks/` | | Contenu de `benchmarks.json` |
| `GET governance/` | `t`, `inject` | Rapport SHACL et fiche des données |

- `t` est une heure locale de Los Angeles, par exemple `2012-06-13T07:45`. `horizon` vaut 15, 30 ou 60.
- Une erreur renvoie `{"error", "status_code", "details"}`, avec le code 422 pour une entrée invalide et 404 pour un élément inconnu.
- SPARQL est en lecture seule, limité à 500 lignes. `SERVICE` et `FROM` sont bloqués, car ils feraient appeler d'autres serveurs.

## Interface

React 19 et Vite, sans bibliothèque de composants.

- `lib/store.jsx` partage l'instant, l'horizon, le capteur et l'onglet. L'onglet est dans l'URL (`#live`, `#benchmarks`…).
- `lib/api.js` fournit `useApi(route, params)` : il annule la requête précédente et garde les anciennes données pendant le chargement.
- `MapPanel.jsx` utilise Leaflet et OpenStreetMap. `ExploreMap.jsx` utilise Mapbox et demande `VITE_MAPBOX_TOKEN` dans `frontend/.env`.
- `index.css` contient tout le style. Les couleurs vives sont réservées aux données ; leur définition est dans `lib/format.js`.

Pour ajouter un écran : créez le composant, ajoutez-le à `VIEWS` dans `App.jsx` (composant) et à `VIEWS` dans `Header.jsx` (nom, icône,
titre).

## Entraîner et reconstruire

Depuis `backend/`, avec l'environnement Python actif :

| Vous avez changé… | Lancez |
|---|---|
| le graphe routier ou l'ontologie | `build_kg` |
| le modèle ou l'entraînement | `train_model`, puis `evaluate_model`, puis `build_replay` |
| une règle, une requête ou une forme SHACL | rien : redémarrez le serveur |

Les commandes exactes de l'entraînement livré sont dans le [README](../README.md#reproduire-les-résultats). Sur un processeur à 2 cœurs, une
époque a pris de 5 à 15 minutes selon la charge de la machine.

Attention : `train_model --name stgnn` remplace le modèle livré. Pour un essai, utilisez un autre `--name`.

## Tests

Depuis `backend/` : `python -m pytest`. Les 51 tests vérifient notamment que :

- la matrice d'adjacence est identique à celle de DCRNN ;
- les règles SPARQL donnent le même résultat que leur version vectorisée, utilisée pour l'évaluation ;
- les règles n'utilisent jamais une mesure future ;
- le modèle en direct redonne les prédictions enregistrées ;
- SHACL accepte le graphe et détecte les erreurs ajoutées.

Le frontend n'a pas de tests automatiques. Vérifiez au moins `npm run lint` et `npm run build`.

## Pièges connus

- **Redémarrez le serveur** après avoir remplacé un modèle, la relecture ou un fichier de `resources/` : ils sont gardés en mémoire.
- **Le premier calcul d'un instant est lent** (environ 10 secondes, plus si la machine est chargée). La photographie est ensuite en cache,
  pour les 12 derniers instants.
- **Fichiers binaires sous Windows** : `.gitattributes` empêche Git de convertir leurs fins de ligne. Sans lui, `adj_mx.pkl` devient illisible.
- **Sécurité** : l'API n'a pas d'authentification. Ne l'exposez pas telle quelle sur Internet.
- **Non testé** : l'image Docker et le chargement dans Fuseki (`load_fuseki`) n'ont pas encore été essayés.
