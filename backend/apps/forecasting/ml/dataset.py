"""Accès à METR-LA : matrice brute, découpage officiel DCRNN et fenêtres glissantes."""
from dataclasses import dataclass
from pathlib import Path

import numpy as np

SEQ_LEN = 12
HORIZON = 12
STEPS_PER_DAY = 288
HORIZON_INDEX = {15: 2, 30: 5, 60: 11}


@dataclass
class Traffic:
    speeds: np.ndarray      # (T, N) en mph ; 0 = valeur manquante
    times: np.ndarray       # (T,) datetime64[ns]
    sensor_ids: list

    @property
    def time_of_day(self) -> np.ndarray:
        day = self.times.astype("datetime64[D]")
        return ((self.times - day) / np.timedelta64(5, "m")).astype(np.int64)

    @property
    def day_of_week(self) -> np.ndarray:
        # 1970-01-01 est un jeudi ; 0 = lundi
        return (self.times.astype("datetime64[D]").astype(np.int64) + 3) % 7


def load_traffic(h5_path: Path) -> Traffic:
    import tables

    with tables.open_file(str(h5_path)) as h5:
        node = h5.root._f_list_nodes()[0]
        speeds = node.block0_values.read().astype(np.float32)
        times = node.axis1.read().astype("datetime64[ns]")
        ids = [x.decode() if isinstance(x, bytes) else str(x) for x in node.axis0.read()]
    return Traffic(speeds, times, ids)


def split_origins(n_steps: int) -> dict:
    """Indices t (dernière observation connue) par partition, comme DCRNN : 70/10/20 chronologique."""
    n = n_steps - SEQ_LEN - HORIZON + 1
    n_test, n_train = round(n * 0.2), round(n * 0.7)
    origins = np.arange(n) + SEQ_LEN - 1
    return {
        "train": origins[:n_train],
        "val": origins[n_train:n - n_test],
        "test": origins[n - n_test:],
    }


def history(speeds: np.ndarray, origins: np.ndarray) -> np.ndarray:
    """(B,) -> (B, 12, N)"""
    return speeds[np.asarray(origins)[:, None] + np.arange(-SEQ_LEN + 1, 1)]


def future(speeds: np.ndarray, origins: np.ndarray) -> np.ndarray:
    """(B,) -> (B, 12, N)"""
    return speeds[np.asarray(origins)[:, None] + np.arange(1, HORIZON + 1)]
