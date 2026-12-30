"""Mesure tous les modèles sur le jeu de test complet et écrit resources/metrics/benchmarks.json.

Toutes les valeurs affichées par l'application viennent de ce fichier. Les réglages (décalages de seuil)
sont choisis sur la validation, jamais sur le test.
"""
import hashlib
import json
from datetime import date
from pathlib import Path

import numpy as np
import torch
from django.conf import settings
from django.core.management.base import BaseCommand

from apps.forecasting.ml.architecture import GCNGRU
from apps.forecasting.ml.dataset import HORIZON_INDEX, STEPS_PER_DAY, future, history, load_traffic, split_origins
from apps.forecasting.ml.graph import directed_edges, gaussian_adjacency, load_distances
from apps.forecasting.ml.metrics import detection_metrics, regression_metrics
from apps.forecasting.services.predictor import load_checkpoint

THRESHOLDS = (30, 40, 50)
OFFSETS = np.arange(-6, 10.5, 1.0)


def run_model(name, data, origins):
    model, ck = load_checkpoint(name)
    tod, dow, out = data.time_of_day, data.day_of_week, []
    with torch.no_grad():
        for i in range(0, len(origins), 128):
            idx = origins[i:i + 128]
            out.append(model(torch.from_numpy(history(data.speeds, idx)), torch.from_numpy(tod[idx]),
                             torch.from_numpy(dow[idx])).numpy())
    return np.clip(np.concatenate(out), 0, 100), ck


def run_v0(data, origins, train_end):
    state = torch.load(settings.MODEL_DIR / "v0_gcngru.pt", map_location="cpu", weights_only=True)
    model = GCNGRU()
    model.load_state_dict(state)
    known = data.speeds[:train_end]
    known = known[known > 0]
    mean, std, out = known.mean(), known.std(), []
    with torch.no_grad():
        for i in range(0, len(origins), 64):
            idx = origins[i:i + 64]
            x = (history(data.speeds, idx) - mean) / std
            tod = history((data.time_of_day / STEPS_PER_DAY)[:, None].repeat(x.shape[2], 1).astype(np.float32), idx)
            out.append(model(torch.from_numpy(np.stack([x, tod], -1).astype(np.float32))).numpy() * std + mean)
    return np.concatenate(out)


def historical_average(data, train_end, origins):
    """Moyenne par capteur, jour de semaine et créneau de 5 min, sur l'entraînement seulement."""
    slot = data.day_of_week * STEPS_PER_DAY + data.time_of_day
    n = data.speeds.shape[1]
    total, count = np.zeros((7 * STEPS_PER_DAY, n)), np.zeros((7 * STEPS_PER_DAY, n))
    np.add.at(total, slot[:train_end], data.speeds[:train_end])
    np.add.at(count, slot[:train_end], data.speeds[:train_end] > 0)
    overall = total.sum(0) / count.sum(0)
    profile = np.where(count > 0, total / np.maximum(count, 1), overall)
    return profile[slot[origins[:, None] + np.arange(1, 13)]].astype(np.float32)


def rule_signals(speeds, origins, downstream, threshold):
    """Équivalent vectorisé des règles R1 à R3 (l'égalité avec SPARQL est vérifiée par les tests)."""
    slow = (speeds > 0) & (speeds < threshold)
    now, before = slow[origins], slow[origins - 3]
    propagation = ((now.astype(np.float32) @ downstream.T.astype(np.float32)) > 0) & ~now
    return now, now & before, propagation


def best_offset(pred, support, truth, valid, threshold):
    scores = [(detection_metrics((pred < threshold + d) & support, truth & support, valid & support)["f1"], -abs(d), d)
              for d in OFFSETS]
    return float(max(scores)[2])


class Command(BaseCommand):
    help = __doc__

    def handle(self, *args, **options):
        h5 = settings.DATA_RAW_DIR / "metr-la.h5"
        data = load_traffic(h5)
        origins = split_origins(len(data.speeds))
        train_end = origins["train"][-1] + 1
        test, val = origins["test"], origins["val"]
        y, y_val = future(data.speeds, test), future(data.speeds, val)

        preds, val_pred, training = {}, None, {}
        preds["persistence"] = np.repeat(data.speeds[test][:, None], 12, 1)
        preds["historical"] = historical_average(data, train_end, test)
        preds["v0"] = run_v0(data, test, train_end)
        for name in ("stgnn_nograph", "stgnn"):
            if not (settings.MODEL_DIR / f"{name}.pt").exists():
                self.stdout.write(f"{name} absent : ignoré")
                continue
            preds[name], ck = run_model(name, data, test)
            training[name] = {"parameters": ck["n_params"], "best_epoch": ck["epoch"], "seed": ck["seed"],
                              "val_mae": round(ck["val_mae"], 3),
                              "history": json.loads((settings.MODEL_DIR / f"{name}.json").read_text())["log"]}
        val_pred, _ = run_model("stgnn", data, val)
        ref = Path(settings.DCRNN_PREDICTIONS)
        if ref.exists():
            with np.load(ref) as z:
                if not np.allclose(z["truth"][:, :len(test)].transpose(1, 0, 2), y, atol=0.01):
                    raise SystemExit("Les prédictions DCRNN ne correspondent pas au jeu de test.")
                preds["dcrnn"] = z["prediction"][:, :len(test)].transpose(1, 0, 2)

        forecasting = {n: {str(h): regression_metrics(p[:, k], y[:, k]) for h, k in HORIZON_INDEX.items()}
                       for n, p in preds.items()}
        for n, m in forecasting.items():
            self.stdout.write(f"{n:15s} " + "  ".join(f"{h}min MAE {v['mae']}" for h, v in m.items()))

        dist = load_distances(settings.DATA_RAW_DIR / "distances_la_2012.csv", data.sensor_ids)
        downstream = directed_edges(dist, gaussian_adjacency(dist))
        detection = {}
        for thr in THRESHOLDS:
            now, persistent, prop = rule_signals(data.speeds, test, downstream, thr)
            now_v, persistent_v, prop_v = rule_signals(data.speeds, val, downstream, thr)
            rule, rule_v = persistent | prop, persistent_v | prop_v
            measured = data.speeds[test] > 0
            for h, k in HORIZON_INDEX.items():
                truth, valid = y[:, k] < thr, y[:, k] > 0
                truth_v, valid_v, pv = y_val[:, k] < thr, y_val[:, k] > 0, val_pred[:, k]
                everywhere = np.ones_like(truth_v)
                d_all = best_offset(pv, everywhere, truth_v, valid_v, thr)
                d_rule = best_offset(pv, rule_v, truth_v, valid_v, thr)
                d_none = best_offset(pv, ~rule_v, truth_v, valid_v, thr)
                p = preds["stgnn"][:, k]
                alerts = {"rules": rule, "gnn": p < thr, "gnn_tuned": p < thr + d_all,
                          "hybrid": np.where(rule, p < thr + d_rule, p < thr + d_none),
                          "corroborated": rule & (p < thr)}
                if "dcrnn" in preds:
                    alerts["dcrnn"] = preds["dcrnn"][:, k] < thr
                onset = valid & measured & ~now
                detection[f"{thr}-{h}"] = {
                    "threshold": thr, "horizon": h,
                    "offsets": {"gnn_tuned": d_all, "with_rule": d_rule, "without_rule": d_none},
                    "all": {n: detection_metrics(a, truth, valid) for n, a in alerts.items()},
                    "onset": {n: detection_metrics(a, truth, onset) for n, a in alerts.items()},
                }
        for scope in ("all", "onset"):
            self.stdout.write(f"40 mph, 30 min, {scope} : " +
                              str({n: v["f1"] for n, v in detection["40-30"][scope].items()}))

        zero = data.speeds == 0
        settings.METRICS_PATH.parent.mkdir(parents=True, exist_ok=True)
        settings.METRICS_PATH.write_text(json.dumps({
            "generated": date.today().isoformat(), "unit": "mph",
            "dataset": {
                "name": "METR-LA", "source": "https://github.com/liyaguang/DCRNN",
                "sha256": hashlib.sha256(h5.read_bytes()).hexdigest(),
                "sensors": len(data.sensor_ids), "steps": len(data.speeds),
                "start": str(data.times[0])[:16], "end": str(data.times[-1])[:16],
                "missing_percent": round(float(zero.mean() * 100), 2),
                "missing_percent_test": round(float((y[:, 0] == 0).mean() * 100), 2),
                "license": "Code DCRNN : MIT. Licence des données non précisée par la source.",
                "limits": "Données de 2012 ; 0 code une valeur manquante ; vitesses plafonnées à 70 mph ; "
                          "sens de circulation déduit des distances, non fourni.",
                "samples": {k: len(v) for k, v in origins.items()},
            },
            "training": training, "forecasting": forecasting, "detection": detection,
        }, indent=1, ensure_ascii=False), encoding="utf-8")
        self.stdout.write(f"Écrit : {settings.METRICS_PATH}")
