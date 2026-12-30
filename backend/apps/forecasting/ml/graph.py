"""Construction du graphe routier à partir des distances entre capteurs (formule DCRNN)."""
import csv
from pathlib import Path

import numpy as np

THRESHOLD = 0.1
# Un lien A->B est dit « orienté » si le trajet retour B->A est au moins 5 fois plus long :
# sur autoroute, revenir en arrière impose de sortir puis de changer de chaussée.
DIRECTION_RATIO = 5.0


def load_sensor_ids(path: Path) -> list:
    return Path(path).read_text().strip().split(",")


def load_distances(path: Path, sensor_ids: list) -> np.ndarray:
    """Matrice (N, N) des distances routières en mètres ; inf si inconnue."""
    index = {s: i for i, s in enumerate(sensor_ids)}
    dist = np.full((len(sensor_ids),) * 2, np.inf, dtype=np.float32)
    with open(path, newline="") as fh:
        rows = csv.reader(fh)
        next(rows)
        for src, dst, cost in rows:
            if src in index and dst in index:
                dist[index[src], index[dst]] = float(cost)
    return dist


def gaussian_adjacency(dist: np.ndarray, threshold: float = THRESHOLD) -> np.ndarray:
    std = dist[np.isfinite(dist)].std()
    adj = np.exp(-np.square(dist / std))
    adj[adj < threshold] = 0.0
    return adj.astype(np.float32)


def directed_edges(dist: np.ndarray, adj: np.ndarray, ratio: float = DIRECTION_RATIO) -> np.ndarray:
    """Masque booléen des liens A->B dont le sens de circulation est établi par l'asymétrie des distances."""
    mask = (adj > 0) & (dist.T >= ratio * dist)
    np.fill_diagonal(mask, False)
    return mask & (dist > 0)


def transition(adj: np.ndarray) -> np.ndarray:
    """Matrice de marche aléatoire D^-1 A."""
    degree = adj.sum(1, keepdims=True)
    return np.divide(adj, degree, out=np.zeros_like(adj), where=degree > 0)
