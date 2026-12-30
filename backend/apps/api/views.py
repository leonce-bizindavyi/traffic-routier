import json
import math

import numpy as np
from django.conf import settings
from django.http import HttpResponse
from rdflib import Graph
from rest_framework import serializers
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.datasets.services.replay import get_replay, parse_horizon, parse_step
from apps.explanations.services.explain import explain, neighbors
from apps.explanations.services.simulator import simulate
from apps.forecasting.ml.dataset import HORIZON_INDEX
from apps.forecasting.services.predictor import get_model
from apps.knowledge_graph.namespaces import D, TR, bind
from apps.knowledge_graph.services import sparql
from apps.knowledge_graph.services.audit import audit
from apps.knowledge_graph.services.snapshot import base_graph, get_snapshot


def metrics() -> dict:
    return json.loads(settings.METRICS_PATH.read_text(encoding="utf-8"))


def speed(value) -> float | None:
    return round(float(value), 1) if value > 0 else None


def check_sensor(sensor_id: str) -> int:
    if not str(sensor_id).isdigit():
        raise ValidationError({"sensor_id": "L'identifiant d'un capteur est numérique."})
    return get_replay().index_of(sensor_id)


class HealthView(APIView):
    """État du service, du graphe et du modèle."""

    def get(self, request):
        _, ck = get_model()
        return Response({"status": "healthy", "static_triples": len(base_graph()), "sensors": len(ck["sensor_ids"]),
                         "model": {"name": "DiffusionSTGNN", "parameters": ck["n_params"], "epoch": ck["epoch"],
                                   "val_mae": round(ck["val_mae"], 3)}})


class ReplayView(APIView):
    """Période de relecture disponible."""

    def get(self, request):
        r = get_replay()
        return Response({"start": r.time(r.origins[0]).isoformat(), "end": r.time(r.origins[-1]).isoformat(),
                         "default": settings.REPLAY_DEFAULT_TIME, "step_minutes": 5, "unit": "mph",
                         "threshold": settings.CONGESTION_THRESHOLD})


class TimelineView(APIView):
    """Nombre de capteurs mesurés sous le seuil de congestion, à chaque pas de la relecture."""

    def get(self, request):
        r = get_replay()
        speeds = r.speeds[r.origins[0]:r.origins[-1] + 1]
        congested = ((speeds > 0) & (speeds < settings.CONGESTION_THRESHOLD)).sum(axis=1)
        return Response({"step_minutes": 5, "sensors": len(r.sensor_ids), "congested": congested.tolist()})


class NetworkView(APIView):
    """État de tous les capteurs à un instant : mesure, prédiction et réalité à l'horizon choisi."""

    def get(self, request):
        r, step = get_replay(), parse_step(request.query_params.get("t"))
        horizon = parse_horizon(request.query_params.get("horizon"))
        k, limit, g = HORIZON_INDEX[horizon], settings.CONGESTION_THRESHOLD, base_graph()
        now, pred, real = r.speeds[step], r.forecast(step)[k], r.speeds[step + k + 1]
        sensors = []
        for i, sid in enumerate(r.sensor_ids):
            s = D[f"sensor/{sid}"]
            sensors.append({"id": sid, "latitude": float(g.value(s, TR.latitude)),
                            "longitude": float(g.value(s, TR.longitude)), "speed": speed(now[i]),
                            "predicted": round(float(pred[i]), 1), "actual": speed(real[i])})
        ok, known = now > 0, real > 0
        return Response({
            "time": r.time(step).isoformat(), "horizon": horizon, "sensors": sensors,
            "summary": {
                "measured": int(ok.sum()), "total": len(now),
                "mean_speed": round(float(now[ok].mean()), 1) if ok.any() else None,
                "congested": int((ok & (now < limit)).sum()), "predicted_congested": int((pred < limit).sum()),
                "mae": round(float(np.abs(pred - real)[known].mean()), 2) if known.any() else None,
            }})


class AlertsView(APIView):
    """Faits déduits par les règles R1 à R5 à un instant."""

    def get(self, request):
        step = parse_step(request.query_params.get("t"))
        snap = get_snapshot(step)
        alerts = sparql.run(snap.dataset, sparql.named_query("q5"))["results"]
        return Response({"time": get_replay().time(step).isoformat(), "rules": snap.counts,
                         "inferred_triples": len(snap.inferred), "corroborated": alerts})


class NeighborsView(APIView):
    """Voisins routiers d'un capteur, avec le sens de circulation quand il est établi."""

    def get(self, request, sensor_id):
        check_sensor(sensor_id)
        return Response(neighbors(sensor_id))


class SeriesView(APIView):
    """Une heure observée, une heure prédite, et la réalité mesurée ensuite."""

    def get(self, request, sensor_id):
        i, r, step = check_sensor(sensor_id), get_replay(), parse_step(request.query_params.get("t"))
        clock = lambda s: r.time(s).strftime("%H:%M")  # noqa: E731
        return Response({
            "sensor_id": sensor_id, "time": r.time(step).isoformat(), "unit": "mph",
            "observed": [{"minutes": 5 * (s - step), "clock": clock(s), "speed": speed(r.speeds[s, i])}
                         for s in range(step - 11, step + 1)],
            "forecast": [{"minutes": 5 * (k + 1), "clock": clock(step + k + 1),
                          "predicted": round(float(r.forecast(step)[k, i]), 1),
                          "dcrnn": round(float(r.dcrnn(step)[k, i]), 1),
                          "actual": speed(r.speeds[step + k + 1, i])} for k in range(12)]})


class RdfView(APIView):
    """Sous-graphe RDF réel d'un capteur (Turtle ou JSON-LD)."""

    def get(self, request, sensor_id):
        check_sensor(sensor_id)
        fmt = request.query_params.get("format", "turtle")
        types = {"turtle": "text/turtle", "json-ld": "application/ld+json"}
        if fmt not in types:
            raise ValidationError({"format": "Formats disponibles : turtle, json-ld."})
        ds = get_snapshot(parse_step(request.query_params.get("t"))).dataset
        s, out = D[f"sensor/{sensor_id}"], bind(Graph())
        for triple in ds.triples((s, None, None)):
            out.add(triple)
        for subject in {D[f"geometry/{sensor_id}"], *ds.subjects(None, s)}:
            if "/sensor/" not in str(subject):
                for triple in ds.triples((subject, None, None)):
                    out.add(triple)
        return HttpResponse(out.serialize(format=fmt), content_type=f"{types[fmt]}; charset=utf-8")


class ExplainView(APIView):
    """Explication d'une prédiction : occlusion des voisins et chaîne de règles."""

    def get(self, request, sensor_id):
        check_sensor(sensor_id)
        return Response(explain(parse_step(request.query_params.get("t")), sensor_id,
                                parse_horizon(request.query_params.get("horizon"))))


class SparqlView(APIView):
    """GET : catalogue des questions. POST {query, t} : requête libre en lecture seule."""

    def get(self, request):
        return Response([{"id": q, "title": t, "question": d, "tags": tags, "query": sparql.named_query(q)}
                         for q, (t, d, tags) in sparql.CATALOG.items()])

    def post(self, request):
        query = request.data.get("query")
        if not isinstance(query, str) or not query.strip() or len(query) > 10_000:
            raise ValidationError({"query": "Fournissez une requête SPARQL de 10 000 caractères au plus."})
        return Response(sparql.run(get_snapshot(parse_step(request.data.get("t"))).dataset, query))


class NamedSparqlView(APIView):
    """Exécute une des questions Q1 à Q6."""

    def get(self, request, query_id):
        query = sparql.named_query(query_id.lower())
        return Response(sparql.run(get_snapshot(parse_step(request.query_params.get("t"))).dataset, query))


class SimulationInput(serializers.Serializer):
    sensor_id = serializers.RegexField(r"^\d+$")
    speed = serializers.FloatField(min_value=1, max_value=70)
    horizon = serializers.ChoiceField(choices=list(HORIZON_INDEX), default=30)
    t = serializers.CharField(required=False)

    def validate_speed(self, value):
        if not math.isfinite(value):
            raise serializers.ValidationError("Vitesse invalide.")
        return value


class SimulationView(APIView):
    """Simulation contrefactuelle d'un ralentissement."""

    def post(self, request):
        form = SimulationInput(data=request.data)
        form.is_valid(raise_exception=True)
        v = form.validated_data
        check_sensor(v["sensor_id"])
        return Response(simulate(parse_step(v.get("t")), v["sensor_id"], v["speed"], int(v["horizon"])))


class BenchmarksView(APIView):
    """Métriques mesurées par la commande evaluate_model."""

    def get(self, request):
        return Response(metrics())


class GovernanceView(APIView):
    """Validation SHACL réelle et fiche du jeu de données."""

    def get(self, request):
        inject = request.query_params.get("inject", "false").lower() == "true"
        m = metrics()
        return Response({"shacl": audit(parse_step(request.query_params.get("t")), inject),
                         "dataset": m["dataset"], "training": m["training"]})
