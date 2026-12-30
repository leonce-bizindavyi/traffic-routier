from django.conf import settings
from django.core.management.base import BaseCommand

from apps.knowledge_graph.namespaces import TR
from apps.knowledge_graph.services.static_graph import build_static_graph, owl_closure


class Command(BaseCommand):
    help = "Construit le graphe statique (capteurs, liens) puis sa fermeture OWL RL"

    def handle(self, *args, **options):
        settings.KG_DIR.mkdir(parents=True, exist_ok=True)
        static = build_static_graph()
        static.serialize(settings.KG_DIR / "static.ttl", format="turtle")
        closure = owl_closure(static)
        closure.serialize(settings.KG_DIR / "owl_inferred.ttl", format="turtle")
        links = len(list(static.triples((None, TR.connectedTo, None))))
        direct = len(list(static.triples((None, TR.directlyUpstreamOf, None))))
        upstream = len(list(closure.triples((None, TR.upstreamOf, None))))
        self.stdout.write(f"static.ttl : {len(static)} triplets, {links} liens, {direct} liens orientés")
        self.stdout.write(f"owl_inferred.ttl : {len(closure)} triplets déduits, dont {upstream} relations amont")
