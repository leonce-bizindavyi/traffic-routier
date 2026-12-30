"""Photographie sémantique du réseau à un instant t.

Quatre graphes nommés sont ajoutés au graphe statique :
  observations  : mesures de la dernière heure (pas de 15 min), sans les valeurs manquantes ;
  predictions   : sorties du GNN à +15, +30 et +60 min, avec leur provenance ;
  inferred      : faits déduits par les règles R1 à R5 ;
  verification  : vitesses réellement mesurées ensuite. Les règles ne les voient jamais.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache

import numpy as np
from django.conf import settings
from rdflib import RDF, XSD, Dataset, Graph, Literal, URIRef

from apps.datasets.services.replay import get_replay
from apps.forecasting.ml.dataset import HORIZON_INDEX
from apps.knowledge_graph.namespaces import D, G_INFERRED, G_OBS, G_PRED, G_STATIC, G_VERIF, PROV, SOSA, TR, bind
from apps.knowledge_graph.services.static_graph import dec, load_ontology

RULES = ("r1_congestion", "r2_persistence", "r3_propagation", "r4_predicted", "r5_corroboration")


@dataclass(frozen=True)
class Snapshot:
    dataset: Dataset
    inferred: Graph
    counts: dict


@lru_cache(maxsize=1)
def base_graph() -> Graph:
    g = load_ontology()
    g.parse(settings.KG_DIR / "static.ttl", format="turtle")
    g.parse(settings.KG_DIR / "owl_inferred.ttl", format="turtle")
    return g


@lru_cache(maxsize=None)
def rule_text(name: str) -> str:
    return (settings.SPARQL_DIR / "rules" / f"{name}.rq").read_text(encoding="utf-8")


def stamp(moment: datetime) -> str:
    return moment.strftime("%Y%m%d%H%M")


def when(moment: datetime) -> Literal:
    return Literal(moment.isoformat(), datatype=XSD.dateTime)


def add_observations(g: Graph, ids, values: np.ndarray, moment: datetime):
    t = when(moment)
    for sid, v in zip(ids, values):
        if v <= 0:      # 0 = valeur manquante dans METR-LA
            continue
        o = D[f"obs/{sid}/{stamp(moment)}"]
        g.add((o, RDF.type, TR.SpeedObservation))
        g.add((o, SOSA.madeBySensor, D[f"sensor/{sid}"]))
        g.add((o, SOSA.resultTime, t))
        g.add((o, SOSA.hasSimpleResult, dec(v, 2)))


def add_predictions(g: Graph, ids, forecast: np.ndarray, origin: datetime, run: URIRef):
    g.add((run, RDF.type, TR.ModelRun))
    for h, k in HORIZON_INDEX.items():
        target = when(origin + timedelta(minutes=h))
        for sid, v in zip(ids, forecast[k]):
            p = D[f"prediction/{sid}/{stamp(origin)}/h{h}"]
            g.add((p, RDF.type, TR.Prediction))
            g.add((p, TR.forSensor, D[f"sensor/{sid}"]))
            g.add((p, TR.forecastOrigin, when(origin)))
            g.add((p, TR.targetTime, target))
            g.add((p, TR.horizonMinutes, Literal(h)))
            g.add((p, TR.predictedSpeed, dec(v, 2)))
            g.add((p, PROV.wasGeneratedBy, run))


def apply_rules(work: Graph, rules=RULES) -> tuple[Graph, dict]:
    """Applique les règles dans l'ordre ; chaque règle voit les conclusions des précédentes."""
    inferred, counts = bind(Graph()), {}
    for name in rules:
        derived = work.query(rule_text(name)).graph
        counts[name] = len(set(derived.subjects(RDF.type)))
        for triple in derived:
            work.add(triple)
            inferred.add(triple)
    return inferred, counts


def rule_inputs(history: np.ndarray, moment: datetime, ids, threshold=None) -> tuple[Graph, Graph]:
    """Mesures à t et t-15, et contexte (seuil, instants) : tout ce que R1, R2 et R3 lisent sur l'état du trafic."""
    recent, context = Graph(), Graph()
    for back in (0, 3):
        add_observations(recent, ids, history[11 - back], moment - timedelta(minutes=5 * back))
    context.add((TR.policy, TR.congestionThreshold, dec(threshold or settings.CONGESTION_THRESHOLD, 1)))
    context.add((TR.snapshot, TR.atTime, when(moment)))
    context.add((TR.snapshot, TR.previousTime, when(moment - timedelta(minutes=15))))
    return recent, context


@lru_cache(maxsize=1)
def road_directions() -> Graph:
    """Les règles n'ont besoin que des orientations du graphe statique, pas de ses liens."""
    g = Graph()
    for triple in base_graph().triples((None, TR.directlyUpstreamOf, None)):
        g.add(triple)
    return g


def queue_hypotheses(history: np.ndarray, moment: datetime, ids) -> set[str]:
    """Capteurs où R3 suppose une remontée de file, sans construire la photographie complète."""
    recent, context = rule_inputs(history, moment, ids)
    inferred, _ = apply_rules(recent + context + road_directions(), ("r1_congestion", "r3_propagation"))
    return hypothesis_sensors(inferred)


def hypothesis_sensors(graph: Graph) -> set[str]:
    return {str(s).rsplit("/", 1)[-1] for h in graph.subjects(RDF.type, TR.PropagationHypothesis)
            for s in graph.objects(h, TR.atSensor)}


def build_snapshot(history: np.ndarray, forecast: np.ndarray, moment: datetime, ids, threshold=None,
                   truth: dict | None = None) -> Snapshot:
    """history : (12, N) jusqu'à `moment` inclus ; forecast : (12, N)."""
    recent, context = rule_inputs(history, moment, ids, threshold)
    observations, predictions = Graph(), Graph()
    for back in (6, 9):     # Le reste de l'heure sert aux requêtes, pas aux règles
        add_observations(observations, ids, history[11 - back], moment - timedelta(minutes=5 * back))
    observations += recent
    add_predictions(predictions, ids, forecast, moment, D["run/stgnn"])
    inferred, counts = apply_rules(recent + predictions + context + road_directions())

    verification = Graph()
    for target, values in (truth or {}).items():
        add_observations(verification, ids, values, target)

    ds = bind(Dataset(default_union=True))
    for uri, parts in ((G_STATIC, (base_graph(), context)), (G_OBS, (observations,)), (G_PRED, (predictions,)),
                       (G_INFERRED, (inferred,)), (G_VERIF, (verification,))):
        named = ds.graph(uri)
        named.addN((s, p, o, named) for part in parts for s, p, o in part)
    return Snapshot(ds, inferred, counts)


@lru_cache(maxsize=12)
def get_snapshot(step: int) -> Snapshot:
    r = get_replay()
    moment = r.time(step)
    truth = {moment + timedelta(minutes=h): r.speeds[step + k + 1] for h, k in HORIZON_INDEX.items()}
    return build_snapshot(r.speeds[step - 11:step + 1], r.forecast(step), moment, r.sensor_ids, truth=truth)
