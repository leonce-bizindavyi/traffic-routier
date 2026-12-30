"""Explication d'une prédiction : contribution des voisins (occlusion) et preuve symbolique (chaîne de règles)."""
from datetime import timedelta

import numpy as np
from rdflib import RDF, RDFS

from apps.datasets.services.replay import get_replay
from apps.forecasting.ml.dataset import HORIZON_INDEX
from apps.forecasting.services.predictor import predict
from apps.knowledge_graph.namespaces import D, PROV, SOSA, TR
from apps.knowledge_graph.services.snapshot import base_graph, get_snapshot

# Du plus précis au plus général, pour afficher la classe la plus parlante
KINDS = (TR.CorroboratedAlert, TR.PredictedCongestion, TR.PropagationHypothesis, TR.PersistentCongestion,
         TR.CongestionEvent, TR.Prediction, TR.SpeedObservation)


def neighbors(sensor_id: str) -> list[dict]:
    g, s, found = base_graph(), D[f"sensor/{sensor_id}"], {}
    for link in g.subjects(TR.linkFrom, s):
        _add_link(g, found, link, g.value(link, TR.linkTo), "out")
    for link in g.subjects(TR.linkTo, s):
        _add_link(g, found, link, g.value(link, TR.linkFrom), "in")
    for uri, item in found.items():
        if (uri, TR.directlyUpstreamOf, s) in g:
            item["direction"] = "upstream"
        elif (s, TR.directlyUpstreamOf, uri) in g:
            item["direction"] = "downstream"
        else:
            item["direction"] = "nearby"
    return sorted(found.values(), key=lambda n: -n["weight"])


def _add_link(g, found, link, other, side):
    weight = float(g.value(link, TR.weight))
    if other not in found or weight > found[other]["weight"]:
        found[other] = {"id": str(g.value(other, TR.sensorId)), "weight": round(weight, 3),
                        "distance_m": float(g.value(link, TR.distanceMeters)), "link": side}


def occlusion(step: int, sensor_id: str, horizon: int, top: int = 6) -> list[dict]:
    """Effet, en mph, du masquage de chaque voisin (mesures remplacées par « manquant »)."""
    r = get_replay()
    target, k = r.index_of(sensor_id), HORIZON_INDEX[horizon]
    near = neighbors(sensor_id)
    if not near:
        return []
    base = r.speeds[step - 11:step + 1]
    batch = np.repeat(base[None], len(near) + 1, axis=0)
    for i, n in enumerate(near, start=1):
        batch[i, :, r.index_of(n["id"])] = 0.0
    out = predict(batch, r.time(step))[:, k, target]
    ranked = [{**n, "effect_mph": round(float(out[0] - out[i]), 2)} for i, n in enumerate(near, start=1)]
    return sorted(ranked, key=lambda n: -abs(n["effect_mph"]))[:top]


def _node(ds, uri, depth=0) -> dict:
    g = base_graph()
    types = set(ds.objects(uri, RDF.type))
    kind = next((k for k in KINDS if k in types), None)
    sensor = ds.value(uri, TR.atSensor) or ds.value(uri, TR.forSensor) or ds.value(uri, SOSA.madeBySensor)
    value = ds.value(uri, SOSA.hasSimpleResult) or ds.value(uri, TR.predictedSpeed)
    time = ds.value(uri, TR.atTime) or ds.value(uri, TR.targetTime) or ds.value(uri, SOSA.resultTime)
    horizon = ds.value(uri, TR.horizonMinutes)
    return {
        "uri": str(uri),
        "kind": str(kind).split("#")[-1] if kind else None,
        "label": str(g.value(kind, RDFS.label)) if kind else str(uri),
        "sensor_id": str(ds.value(sensor, TR.sensorId)) if sensor else None,
        "time": str(time) if time else None,
        "horizon": int(horizon) if horizon is not None else None,
        "speed": float(value) if value is not None else None,
        "rules": sorted(str(g.value(rule, RDFS.label)) for rule in ds.objects(uri, TR.usedRule)),
        "premises": [_node(ds, p, depth + 1) for p in sorted(ds.objects(uri, PROV.wasDerivedFrom))] if depth < 5 else [],
    }


def proofs(step: int, sensor_id: str, horizon: int) -> list[dict]:
    """Faits déduits au capteur, avec toutes leurs prémisses jusqu'aux mesures et aux prédictions."""
    ds = get_snapshot(step).dataset
    s, now = D[f"sensor/{sensor_id}"], get_replay().time(step)
    order = {k: i for i, k in enumerate(KINDS)}
    kept = []
    for uri in set(ds.subjects(TR.atSensor, s)):
        types = set(ds.objects(uri, RDF.type))
        h = ds.value(uri, TR.horizonMinutes)
        if h is not None and int(h) != horizon:
            continue
        if TR.CongestionEvent in types and str(ds.value(uri, TR.atTime)) != now.isoformat():
            continue
        kept.append((min(order[t] for t in types if t in order), uri))
    kept.sort()
    # Un fait déjà cité comme prémisse d'un autre n'est pas répété
    cited = {p for _, u in kept for p in ds.objects(u, PROV.wasDerivedFrom)}
    return [_node(ds, uri) for _, uri in kept if uri not in cited]


def explain(step: int, sensor_id: str, horizon: int) -> dict:
    r = get_replay()
    i, k = r.index_of(sensor_id), HORIZON_INDEX[horizon]
    moment = r.time(step)
    observed, actual = float(r.speeds[step, i]), float(r.speeds[step + k + 1, i])
    return {
        "sensor_id": str(sensor_id),
        "time": moment.isoformat(),
        "target_time": (moment + timedelta(minutes=horizon)).isoformat(),
        "horizon": horizon,
        "observed_speed": round(observed, 1) if observed > 0 else None,
        "predicted_speed": round(float(r.forecast(step)[k, i]), 1),
        "actual_speed": round(actual, 1) if actual > 0 else None,
        "occlusion": occlusion(step, sensor_id, horizon),
        "proofs": proofs(step, sensor_id, horizon),
    }
