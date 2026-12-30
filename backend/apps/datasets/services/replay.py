"""Relecture de trois journées réelles du jeu de test, avec les prédictions associées.

Le fichier resources/demo/replay.npz suffit à faire tourner l'application sans les données brutes.
"""
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache

import numpy as np
from django.conf import settings
from rest_framework.exceptions import NotFound, ValidationError

from apps.forecasting.ml.dataset import HORIZON, HORIZON_INDEX, SEQ_LEN


@dataclass(frozen=True)
class Replay:
    speeds: np.ndarray        # (T, N) mph, 0 = manquant
    times: np.ndarray         # (T,) datetime64[s]
    sensor_ids: tuple
    predictions: np.ndarray   # (O, 12, N) ; l'origine o correspond au pas o + 11
    reference: np.ndarray     # idem, prédictions publiées de DCRNN

    @property
    def origins(self):
        return range(SEQ_LEN - 1, len(self.times) - HORIZON)

    def index_of(self, sensor_id: str) -> int:
        try:
            return self.sensor_ids.index(str(sensor_id))
        except ValueError:
            raise NotFound(f"Capteur {sensor_id} inconnu dans METR-LA.")

    def time(self, step: int) -> datetime:
        return self.times[step].astype(object)

    def forecast(self, step: int) -> np.ndarray:
        return self.predictions[step - SEQ_LEN + 1]

    def dcrnn(self, step: int) -> np.ndarray:
        return self.reference[step - SEQ_LEN + 1]


@lru_cache(maxsize=1)
def get_replay() -> Replay:
    with np.load(settings.REPLAY_PATH) as z:
        return Replay(z["speeds"].astype(np.float32), z["times"], tuple(str(s) for s in z["sensor_ids"]),
                      z["predictions"].astype(np.float32), z["reference"].astype(np.float32))


def parse_step(value: str | None) -> int:
    """Convertit un instant ISO en indice de relecture (arrondi aux 5 minutes inférieures)."""
    replay = get_replay()
    if not value:
        value = settings.REPLAY_DEFAULT_TIME
    try:
        moment = np.datetime64(datetime.fromisoformat(value).replace(tzinfo=None), "s")
    except ValueError:
        raise ValidationError({"t": "Instant invalide : utilisez le format 2012-06-13T07:45."})
    step = int((moment - replay.times[0]) // np.timedelta64(300, "s"))
    if step not in replay.origins:
        first, last = replay.time(replay.origins[0]), replay.time(replay.origins[-1])
        raise ValidationError({"t": f"Instant hors de la relecture ({first:%Y-%m-%dT%H:%M} à {last:%Y-%m-%dT%H:%M})."})
    return step


def parse_horizon(value) -> int:
    try:
        horizon = int(value or 30)
    except ValueError:
        horizon = 0
    if horizon not in HORIZON_INDEX:
        raise ValidationError({"horizon": "L'horizon doit être 15, 30 ou 60."})
    return horizon
