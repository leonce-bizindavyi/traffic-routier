"""Charge le graphe statique et une photographie (graphes nommés) dans Apache Jena Fuseki."""
import os

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.datasets.services.replay import parse_step
from apps.knowledge_graph.namespaces import G_INFERRED, G_OBS, G_PRED, G_STATIC, G_VERIF
from apps.knowledge_graph.services.snapshot import get_snapshot


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--time", default=None, help="Instant ISO, par exemple 2012-06-13T07:45")

    def handle(self, *args, **options):
        ds = get_snapshot(parse_step(options["time"])).dataset
        auth = (os.environ.get("FUSEKI_USER", "admin"), os.environ.get("FUSEKI_PASSWORD", ""))
        for uri in (G_STATIC, G_OBS, G_PRED, G_INFERRED, G_VERIF):
            graph = ds.graph(uri)
            try:
                res = requests.put(f"{settings.FUSEKI_URL}/data", params={"graph": str(uri)}, auth=auth, timeout=60,
                                   data=graph.serialize(format="nt").encode(), headers={"Content-Type": "application/n-triples"})
                res.raise_for_status()
            except requests.RequestException as exc:
                raise CommandError(f"Fuseki a refusé {uri} : {exc}")
            self.stdout.write(f"{uri} : {len(graph)} triplets")
