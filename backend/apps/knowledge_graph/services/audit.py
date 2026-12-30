"""Validation SHACL réelle (pySHACL) du graphe statique et d'une photographie."""
from decimal import Decimal
from functools import lru_cache

from django.conf import settings
from pyshacl import validate
from rdflib import RDF, SH, XSD, Graph, Literal

from apps.knowledge_graph.namespaces import D, PROV, SOSA, TR
from apps.knowledge_graph.services.snapshot import get_snapshot


def _with_violations(data: Graph) -> Graph:
    """Ajoute trois erreurs volontaires pour vérifier que la validation les détecte."""
    bad = D["sensor/TEST-BUJUMBURA"]
    data.add((bad, RDF.type, TR.LoopDetector))
    data.add((bad, TR.sensorId, Literal("TEST-BUJUMBURA")))
    data.add((bad, TR.latitude, Literal(Decimal("-3.38"))))
    data.add((bad, TR.longitude, Literal(Decimal("29.36"))))
    obs = D["obs/TEST"]
    data.add((obs, RDF.type, TR.SpeedObservation))
    data.add((obs, SOSA.madeBySensor, D["sensor/773869"]))
    data.add((obs, SOSA.resultTime, Literal("2012-06-13T07:45:00", datatype=XSD.dateTime)))
    data.add((obs, SOSA.hasSimpleResult, Literal(Decimal("0.0"))))
    fact = D["event/TEST"]
    data.add((fact, RDF.type, TR.CongestionEvent))
    data.add((fact, TR.atSensor, D["sensor/773869"]))
    data.add((fact, TR.usedRule, TR.R1))
    return data


@lru_cache(maxsize=8)
def audit(step: int, inject: bool) -> dict:
    data = Graph()
    for s, p, o, _ in get_snapshot(step).dataset.quads():
        data.add((s, p, o))
    if inject:
        _with_violations(data)
    shapes = Graph().parse(settings.SHAPES_PATH, format="turtle")
    conforms, report, _ = validate(data, shacl_graph=shapes, inference="none", advanced=False)
    violations = [{
        "focus_node": str(report.value(r, SH.focusNode)),
        "path": str(report.value(r, SH.resultPath) or ""),
        "message": str(report.value(r, SH.resultMessage) or ""),
        "value": str(report.value(r, SH.value) or ""),
    } for r in report.subjects(RDF.type, SH.ValidationResult)]
    checked = {str(c).split("#")[-1]: len(set(data.subjects(RDF.type, c)))
               for c in sorted(set(shapes.objects(None, SH.targetClass)))}
    return {"conforms": bool(conforms), "injected": inject, "triples": len(data), "checked": checked,
            "violations": sorted(violations, key=lambda v: v["focus_node"])}
