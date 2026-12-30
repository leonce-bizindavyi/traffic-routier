"""Prépare resources/demo/replay.npz : trois jours du jeu de test avec les prédictions du modèle et de DCRNN."""
import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand

from apps.forecasting.management.commands.evaluate_model import run_model
from apps.forecasting.ml.dataset import HORIZON, SEQ_LEN, load_traffic, split_origins


class Command(BaseCommand):
    help = __doc__

    def handle(self, *args, **options):
        data = load_traffic(settings.DATA_RAW_DIR / "metr-la.h5")
        test = split_origins(len(data.speeds))["test"]
        first = int(np.searchsorted(data.times, np.datetime64("2012-06-13T00:00")))
        origins = np.arange(first, first + 3 * 288)
        predictions, _ = run_model("stgnn", data, origins)
        with np.load(settings.DCRNN_PREDICTIONS) as z:
            reference = z["prediction"][:, origins - test[0]].transpose(1, 0, 2)
        lo, hi = origins[0] - SEQ_LEN + 1, origins[-1] + HORIZON + 1
        settings.REPLAY_PATH.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(settings.REPLAY_PATH, speeds=data.speeds[lo:hi], times=data.times[lo:hi].astype("datetime64[s]"),
                            sensor_ids=np.array(data.sensor_ids), predictions=predictions.astype(np.float16),
                            reference=reference.astype(np.float16))
        self.stdout.write(f"{settings.REPLAY_PATH} : {settings.REPLAY_PATH.stat().st_size / 1e6:.1f} Mo")
