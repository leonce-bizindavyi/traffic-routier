from rdflib import Namespace, URIRef

TR = Namespace("https://example.org/traffic#")
D = Namespace("https://example.org/traffic/id/")
SOSA = Namespace("http://www.w3.org/ns/sosa/")
GEO = Namespace("http://www.opengis.net/ont/geosparql#")
PROV = Namespace("http://www.w3.org/ns/prov#")

_G = "https://example.org/traffic/graph/"
G_STATIC = URIRef(_G + "static")
G_OBS = URIRef(_G + "observations")
G_PRED = URIRef(_G + "predictions")
G_INFERRED = URIRef(_G + "inferred")
G_VERIF = URIRef(_G + "verification")


def bind(graph):
    for prefix, ns in (("tr", TR), ("d", D), ("sosa", SOSA), ("geo", GEO), ("prov", PROV)):
        graph.bind(prefix, ns)
    return graph
