"""Inférence en direct avec le point de contrôle entraîné."""
from datetime import datetime
from functools import lru_cache

import numpy as np
import torch
from django.conf import settings

from apps.forecasting.ml.architecture import DiffusionSTGNN


def load_checkpoint(name: str):
    ck = torch.load(settings.MODEL_DIR / f"{name}.pt", map_location="cpu", weights_only=True)
    n = len(ck["sensor_ids"])
    model = DiffusionSTGNN(np.eye(n, dtype=np.float32), 0.0, 1.0, **ck["config"])
    model.load_state_dict(ck["state"])  # strict : toute incompatibilité lève une erreur
    return model.eval(), ck


@lru_cache(maxsize=1)
def get_model():
    return load_checkpoint("stgnn")


def predict(histories: np.ndarray, moment: datetime) -> np.ndarray:
    """histories : (B, 12, N) en mph (0 = manquant), toutes à l'instant `moment`. Retourne (B, 12, N)."""
    model, _ = get_model()
    b = len(histories)
    slot = (moment.hour * 60 + moment.minute) // 5
    with torch.no_grad():
        out = model(torch.from_numpy(np.ascontiguousarray(histories, dtype=np.float32)),
                    torch.full((b,), slot, dtype=torch.long),
                    torch.full((b,), moment.weekday(), dtype=torch.long))
    return np.clip(out.numpy(), 0.0, 100.0)
