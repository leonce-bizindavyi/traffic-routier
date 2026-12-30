"""Simulation contrefactuelle : on impose une vitesse au capteur sur les 15 dernières minutes, puis on
relance le GNN et les règles. Le résultat décrit la réponse du modèle, pas une vérité physique."""
import numpy as np

from apps.datasets.services.replay import get_replay
from apps.forecasting.ml.dataset import HORIZON_INDEX
from apps.forecasting.services.predictor import predict
from apps.knowledge_graph.services.snapshot import queue_hypotheses


def simulate(step: int, sensor_id: str, speed: float, horizon: int, top: int = 12) -> dict:
    r = get_replay()
    i, k, moment = r.index_of(sensor_id), HORIZON_INDEX[horizon], r.time(step)
    base = r.speeds[step - 11:step + 1]
    altered = base.copy()
    altered[-4:, i] = speed
    before, after = predict(np.stack([base, altered]), moment)
    delta = after[k] - before[k]
    order = [int(j) for j in np.argsort(-np.abs(delta)) if j != i][:top]

    was, now = queue_hypotheses(base, moment, r.sensor_ids), queue_hypotheses(altered, moment, r.sensor_ids)

    def row(j):
        return {"sensor_id": r.sensor_ids[j], "before": round(float(before[k, j]), 1),
                "after": round(float(after[k, j]), 1), "delta": round(float(delta[j]), 1),
                "rule_hypothesis": r.sensor_ids[j] in now}

    return {
        "sensor_id": str(sensor_id), "time": moment.isoformat(), "horizon": horizon, "injected_speed": speed,
        "observed_speed": round(float(base[-1, i]), 1) if base[-1, i] > 0 else None,
        "epicenter": row(i),
        "impacted": [row(j) for j in order if abs(delta[j]) >= 0.1],
        "new_hypotheses": sorted(now - was),
        "note": "Réponse du modèle à une mesure modifiée ; ce n'est pas une simulation physique du trafic.",
    }
