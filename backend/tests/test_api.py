import json

import pytest
from django.conf import settings
from rest_framework.test import APIClient

A = "/api/v1/"
SENSOR = "773869"


@pytest.fixture
def api():
    return APIClient()


@pytest.mark.parametrize("url", [
    "health/", "replay/", "timeline/", "network/", "alerts/", f"sensors/{SENSOR}/neighbors/", f"sensors/{SENSOR}/series/",
    f"sensors/{SENSOR}/explain/", f"sensors/{SENSOR}/rdf/", "sparql/", "sparql/q3/", "benchmarks/", "governance/"])
def test_endpoints_answer(api, url):
    assert api.get(A + url).status_code == 200


@pytest.mark.parametrize("url,status", [
    ("sensors/abc/series/", 422), ("sensors/999/series/", 404), ("network/?t=hier", 422),
    ("network/?t=2020-01-01T00:00", 422), ("network/?horizon=7", 422), ("sparql/q99/", 404)])
def test_invalid_input_gives_clear_errors(api, url, status):
    res = api.get(A + url)
    assert res.status_code == status and res.data["details"]


def test_network_uses_real_sensors_and_future_truth(api):
    d = api.get(A + "network/", {"t": "2012-06-13T07:45", "horizon": 30}).data
    assert len(d["sensors"]) == 207
    later = api.get(A + "network/", {"t": "2012-06-13T08:15"}).data
    assert [s["actual"] for s in d["sensors"]] == [s["speed"] for s in later["sensors"]]
    assert [s["predicted"] for s in d["sensors"]] != [s["actual"] for s in d["sensors"]]


def test_simulation_changes_the_prediction(api):
    d = api.post(A + "simulation/", {"sensor_id": SENSOR, "speed": 8}, format="json").data
    assert d["epicenter"]["after"] < d["epicenter"]["before"]
    assert api.post(A + "simulation/", {"sensor_id": SENSOR, "speed": "abc"}, format="json").status_code == 422


@pytest.mark.parametrize("query", [
    "SELECT * { SERVICE <http://example.com/> { ?s ?p ?o } }", "SELECT * FROM <http://example.com/x> { ?s ?p ?o }",
    "INSERT DATA { <a:a> <a:b> <a:c> }", "n'importe quoi", ""])
def test_sparql_rejects_unsafe_or_invalid_queries(api, query):
    assert api.post(A + "sparql/", {"query": query}, format="json").status_code == 422


def test_sparql_limits_rows(api):
    d = api.post(A + "sparql/", {"query": "SELECT * { ?s ?p ?o }"}, format="json").data
    assert d["count"] == 500 and d["truncated"]


def test_displayed_scores_come_from_the_metrics_file(api):
    assert api.get(A + "benchmarks/").json() == json.loads(settings.METRICS_PATH.read_text(encoding="utf-8"))


def test_timeline_matches_network_summary(api):
    """La courbe de la journée et l'indicateur affiché doivent compter les mêmes capteurs."""
    counts = api.get(A + "timeline/").data["congested"]
    start = api.get(A + "replay/").data["start"]
    first = api.get(A + f"network/?t={start}").data["summary"]["congested"]
    peak = api.get(A + "network/?t=2012-06-13T07:45").data["summary"]["congested"]
    assert counts[0] == first and counts[93] == peak
