"""Données, graphe routier, modèle et métriques. Aucune donnée brute volumineuse n'est requise."""
import pickle

import numpy as np
import pytest
import torch
from django.conf import settings

from apps.datasets.services.replay import get_replay
from apps.forecasting.ml.architecture import DiffusionSTGNN
from apps.forecasting.ml.dataset import split_origins
from apps.forecasting.ml.graph import directed_edges, gaussian_adjacency, load_distances, load_sensor_ids
from apps.forecasting.ml.metrics import detection_metrics, masked_mae_loss, regression_metrics
from apps.forecasting.services.predictor import predict

RAW = settings.DATA_RAW_DIR


@pytest.fixture(scope="module")
def road():
    ids = load_sensor_ids(RAW / "graph_sensor_ids.txt")
    dist = load_distances(RAW / "distances_la_2012.csv", ids)
    return ids, dist, gaussian_adjacency(dist)


def test_adjacency_equals_official_dcrnn_matrix(road):
    ids, _, adj = road
    with open(RAW / "adj_mx.pkl", "rb") as fh:
        official_ids, _, official = pickle.load(fh, encoding="latin1")
    assert ids == official_ids
    np.testing.assert_allclose(adj, official, atol=1e-5)
    assert (adj > 0).sum() - len(ids) == 1515


def test_directed_edges_have_no_cycle(road):
    _, dist, adj = road
    reach = directed_edges(dist, adj)
    for _ in range(9):
        reach = reach | ((reach.astype(np.float32) @ reach.astype(np.float32)) > 0)
    assert not np.diag(reach).any()


def test_splits_are_chronological_and_disjoint():
    s = split_origins(34272)
    assert [len(s[k]) for k in ("train", "val", "test")] == [23974, 3425, 6850]
    assert s["train"][-1] < s["val"][0] and s["val"][-1] < s["test"][0]


def test_missing_values_are_ignored_by_metrics():
    pred, true = np.array([10.0, 50.0]), np.array([0.0, 40.0])
    assert regression_metrics(pred, true) == {"mae": 10.0, "rmse": 10.0, "mape": 25.0}
    assert masked_mae_loss(torch.tensor(pred), torch.tensor(true)).item() == 10.0


def test_detection_metrics():
    m = detection_metrics(np.array([1, 1, 0, 0], bool), np.array([1, 0, 1, 0], bool), np.ones(4, bool))
    assert (m["precision"], m["recall"], m["f1"]) == (0.5, 0.5, 0.5)


@pytest.mark.parametrize("use_graph", [True, False])
def test_graph_is_the_only_exchange_between_sensors(use_graph):
    torch.manual_seed(0)
    adj = np.ones((5, 5), dtype=np.float32)
    model = DiffusionSTGNN(adj, 50, 10, use_graph=use_graph).eval()
    x = torch.full((1, 12, 5), 60.0)
    altered = x.clone()
    altered[..., 0] = 10.0
    t = torch.zeros(1, dtype=torch.long)
    with torch.no_grad():
        gap = (model(x, t, t) - model(altered, t, t))[0, :, 1:].abs().max().item()
    assert (gap > 1e-4) == use_graph


def test_live_inference_matches_stored_predictions():
    r = get_replay()
    step = 104
    out = predict(r.speeds[None, step - 11:step + 1], r.time(step))[0]
    np.testing.assert_allclose(out, r.forecast(step), atol=0.05)
