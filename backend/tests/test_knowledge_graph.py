"""Règles, fermeture OWL RL, provenance et validation SHACL."""
import numpy as np
import pytest
from rdflib import RDF, Graph

from apps.datasets.services.replay import get_replay, parse_step
from apps.forecasting.management.commands.evaluate_model import rule_signals
from apps.knowledge_graph.namespaces import G_INFERRED, G_VERIF, PROV, SOSA, TR
from apps.knowledge_graph.services import sparql
from apps.knowledge_graph.services.audit import audit
from apps.knowledge_graph.services.snapshot import base_graph, get_snapshot, hypothesis_sensors, queue_hypotheses

STEP = 104


@pytest.fixture(scope="module")
def snap():
    return get_snapshot(STEP)


def sensors_with(graph, kind, now=None):
    return {str(graph.value(f, TR.atSensor)).rsplit("/", 1)[-1] for f in graph.subjects(RDF.type, kind)
            if now is None or str(graph.value(f, TR.atTime)) == now}


def test_owl_closure_is_transitive_and_inverse():
    g = base_graph()
    up = set(g.subject_objects(TR.upstreamOf))
    assert len(up) == 1157
    assert all((a, d) in up for a, b in up for d in g.objects(b, TR.upstreamOf))
    assert {(b, a) for a, b in up} == set(g.subject_objects(TR.downstreamOf))
    assert len(set(g.subjects(RDF.type, SOSA.Sensor))) == 207


def test_sparql_rules_equal_vectorised_rules(snap):
    """Les scores des règles sont calculés en NumPy : on vérifie l'égalité avec les règles SPARQL."""
    r = get_replay()
    index = {s: i for i, s in enumerate(r.sensor_ids)}
    down = np.zeros((207, 207), dtype=bool)
    for a, b in base_graph().subject_objects(TR.directlyUpstreamOf):
        down[index[a.rsplit("/", 1)[-1]], index[b.rsplit("/", 1)[-1]]] = True
    now, persistent, propagation = rule_signals(r.speeds, np.array([STEP]), down, 40)
    ids = np.array(r.sensor_ids)
    moment = r.time(STEP).isoformat()
    assert sensors_with(snap.inferred, TR.CongestionEvent, moment) == set(ids[now[0]])
    persisting = {f for f in snap.inferred.subjects(RDF.type, TR.PersistentCongestion)}
    assert {str(snap.inferred.value(f, TR.atSensor)).rsplit("/", 1)[-1] for f in persisting} == set(ids[persistent[0]])
    assert sensors_with(snap.inferred, TR.PropagationHypothesis) == set(ids[propagation[0]])
    assert now.any() and persistent.any() and propagation.any()


def test_corroborated_alerts_cite_model_and_rule(snap):
    alerts = list(snap.inferred.subjects(RDF.type, TR.CorroboratedAlert))
    assert alerts
    for a in alerts:
        kinds = {k for p in snap.inferred.objects(a, PROV.wasDerivedFrom) for k in snap.inferred.objects(p, RDF.type)}
        assert {TR.PredictedCongestion, TR.PropagationHypothesis} <= kinds


def test_rules_never_use_future_measurements(snap):
    future = set(snap.dataset.graph(G_VERIF).subjects())
    used = set(snap.dataset.graph(G_INFERRED).objects(None, PROV.wasDerivedFrom))
    assert future and not future & used


def test_missing_measurements_are_not_loaded():
    r = get_replay()
    step = next(s for s in r.origins if (r.speeds[s] == 0).any())
    speeds = [float(v) for v in get_snapshot(step).dataset.objects(None, SOSA.hasSimpleResult)]
    assert min(speeds) > 0


@pytest.mark.parametrize("query_id", list(sparql.CATALOG))
def test_competency_questions_return_results(snap, query_id):
    assert sparql.run(snap.dataset, sparql.named_query(query_id))["count"] > 0


def test_shacl_accepts_the_graph_and_detects_errors():
    assert audit(STEP, False)["conforms"]
    bad = audit(STEP, True)
    assert not bad["conforms"]
    assert len({v["focus_node"] for v in bad["violations"]}) == 3


def test_default_time_is_valid():
    assert parse_step(None) == STEP
    assert isinstance(base_graph(), Graph)


def test_light_rules_equal_full_snapshot(snap):
    """La simulation n'exécute que R1 et R3 : ses hypothèses doivent être celles du graphe complet."""
    r = get_replay()
    light = queue_hypotheses(r.speeds[STEP - 11:STEP + 1], r.time(STEP), r.sensor_ids)
    assert light and light == hypothesis_sensors(snap.inferred)
