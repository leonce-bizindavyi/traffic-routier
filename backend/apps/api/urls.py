from django.urls import path

from apps.api import views

urlpatterns = [
    path("health/", views.HealthView.as_view()),
    path("replay/", views.ReplayView.as_view()),
    path("timeline/", views.TimelineView.as_view()),
    path("network/", views.NetworkView.as_view()),
    path("alerts/", views.AlertsView.as_view()),
    path("sensors/<str:sensor_id>/neighbors/", views.NeighborsView.as_view()),
    path("sensors/<str:sensor_id>/series/", views.SeriesView.as_view()),
    path("sensors/<str:sensor_id>/rdf/", views.RdfView.as_view()),
    path("sensors/<str:sensor_id>/explain/", views.ExplainView.as_view()),
    path("sparql/", views.SparqlView.as_view()),
    path("sparql/<str:query_id>/", views.NamedSparqlView.as_view()),
    path("simulation/", views.SimulationView.as_view()),
    path("benchmarks/", views.BenchmarksView.as_view()),
    path("governance/", views.GovernanceView.as_view()),
]
