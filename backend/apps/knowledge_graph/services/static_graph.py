"""Graphe statique : capteurs, liens routiers et fermeture OWL RL de la relation amont/aval."""
import csv
from decimal import Decimal

import numpy as np
import owlrl
from django.conf import settings
from rdflib import RDF, RDFS, Graph, Literal

from apps.forecasting.ml.graph import directed_edges, gaussian_adjacency, load_distances, load_sensor_ids
from apps.knowledge_graph.namespaces import D, GEO, SOSA, TR, bind


def dec(value, digits=4) -> Literal:
    return Literal(Decimal(f"{float(value):.{digits}f}"))


def load_ontology() -> Graph:
    return Graph().parse(settings.ONTOLOGY_PATH, format="turtle")


def build_static_graph() -> Graph:
    raw = settings.DATA_RAW_DIR
    ids = load_sensor_ids(raw / "graph_sensor_ids.txt")
    dist = load_distances(raw / "distances_la_2012.csv", ids)
    adj = gaussian_adjacency(dist)
    oriented = directed_edges(dist, adj)
    with open(raw / "graph_sensor_locations.csv", newline="") as fh:
        position = {r["sensor_id"]: (r["latitude"], r["longitude"]) for r in csv.DictReader(fh)}

    g = bind(Graph())
    for sid in ids:
        s, geom = D[f"sensor/{sid}"], D[f"geometry/{sid}"]
        lat, lon = position[sid]
        g.add((s, RDF.type, TR.LoopDetector))
        g.add((s, TR.sensorId, Literal(sid)))
        g.add((s, SOSA.observes, TR.Speed))
        g.add((s, TR.latitude, Literal(Decimal(lat))))
        g.add((s, TR.longitude, Literal(Decimal(lon))))
        g.add((s, GEO.hasGeometry, geom))
        g.add((geom, RDF.type, GEO.Geometry))
        g.add((geom, GEO.asWKT, Literal(f"POINT({lon} {lat})", datatype=GEO.wktLiteral)))
    for i, j in zip(*np.nonzero(adj)):
        if i == j:
            continue
        a, b = D[f"sensor/{ids[i]}"], D[f"sensor/{ids[j]}"]
        link = D[f"link/{ids[i]}-{ids[j]}"]
        g.add((link, RDF.type, TR.Link))
        g.add((link, TR.linkFrom, a))
        g.add((link, TR.linkTo, b))
        g.add((link, TR.weight, dec(adj[i, j])))
        g.add((link, TR.distanceMeters, dec(dist[i, j], 1)))
        g.add((a, TR.connectedTo, b))
        if oriented[i, j]:
            g.add((a, TR.directlyUpstreamOf, b))
    return g


def owl_closure(static: Graph) -> Graph:
    """Faits nouveaux déduits par OWL RL : sous-classes, transitivité amont et relation inverse aval."""
    work = load_ontology()
    for predicate in (RDF.type, TR.directlyUpstreamOf):
        for s, p, o in static.triples((None, predicate, None)):
            if predicate == TR.directlyUpstreamOf or o == TR.LoopDetector:
                work.add((s, p, o))
    owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(work)
    new = bind(Graph())
    for predicate in (TR.upstreamOf, TR.downstreamOf):
        for t in work.triples((None, predicate, None)):
            new.add(t)
    for s in work.subjects(RDF.type, SOSA.Sensor):
        new.add((s, RDF.type, SOSA.Sensor))
    return new


def label_of(ontology: Graph, uri) -> str:
    return str(ontology.value(uri, RDFS.label) or uri)
