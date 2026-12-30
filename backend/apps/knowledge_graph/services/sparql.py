"""Exécution de requêtes SPARQL en lecture seule sur une photographie du graphe."""
import re
from itertools import islice

from django.conf import settings
from rdflib import Literal
from rest_framework.exceptions import NotFound, ValidationError

MAX_ROWS = 500
CATALOG = {
    "q1": ("Inventaire des capteurs", "Où sont les capteurs, et combien ont-ils de voisins routiers ?", ["GeoSPARQL", "sosa:Sensor"]),
    "q2": ("Amont transitif", "Quels capteurs ont le plus long tronçon en amont ?", ["OWL RL", "tr:upstreamOf"]),
    "q3": ("Congestions en cours", "Quelles congestions sont en cours, et lesquelles sont installées ?", ["Règles R1, R2"]),
    "q4": ("Erreurs du modèle", "Où le modèle se trompe-t-il le plus à +30 min ?", ["Graphes nommés"]),
    "q5": ("Alertes corroborées", "Quelles alertes sont soutenues à la fois par le GNN et par une règle ?", ["Neuro-symbolique", "PROV-O"]),
    "q6": ("Évolution du réseau", "Comment la vitesse moyenne a-t-elle évolué sur la dernière heure ?", ["Agrégation"]),
}
# SERVICE et FROM feraient émettre au serveur des requêtes vers d'autres machines
_FORBIDDEN = re.compile(r"\b(SERVICE|FROM|LOAD|INSERT|DELETE|CLEAR|DROP|CREATE|COPY|MOVE|ADD)\b", re.I)
_IGNORED = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'|<[^>\s]*>|#[^\n]*')


def named_query(query_id: str) -> str:
    if query_id not in CATALOG:
        raise NotFound(f"Requête {query_id} inconnue ({', '.join(CATALOG)}).")
    return (settings.SPARQL_DIR / "queries" / f"{query_id}.rq").read_text(encoding="utf-8")


def _plain(term):
    if term is None:
        return None
    if isinstance(term, Literal):
        value = term.toPython()
        return value if isinstance(value, (bool, int, str)) else (
            round(float(value), 2) if hasattr(value, "__float__") else str(value))
    return str(term)


def run(dataset, query: str) -> dict:
    found = _FORBIDDEN.search(_IGNORED.sub(" ", query))
    if found:
        raise ValidationError({"query": f"Mot-clé {found.group(1).upper()} interdit : lecture locale seulement."})
    try:
        res = dataset.query(query)
        if res.type == "ASK":
            return {"columns": ["réponse"], "results": [{"réponse": bool(res.askAnswer)}], "count": 1, "truncated": False}
        if res.type in ("CONSTRUCT", "DESCRIBE"):
            columns = ["sujet", "prédicat", "objet"]
            rows = [dict(zip(columns, map(_plain, t))) for t in islice(res.graph, MAX_ROWS + 1)]
        else:
            columns = [str(v) for v in res.vars]
            rows = [{c: _plain(v) for c, v in zip(columns, row)} for row in islice(res, MAX_ROWS + 1)]
    except Exception as exc:
        raise ValidationError({"query": f"Requête invalide : {str(exc)[:300]}"})
    return {"columns": columns, "results": rows[:MAX_ROWS], "count": min(len(rows), MAX_ROWS),
            "truncated": len(rows) > MAX_ROWS}
