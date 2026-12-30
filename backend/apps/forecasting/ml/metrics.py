import numpy as np
import torch


def masked_mae_loss(pred: torch.Tensor, true: torch.Tensor) -> torch.Tensor:
    """MAE qui ignore les valeurs manquantes (codées 0)."""
    mask = (true > 0).float()
    return (torch.abs(pred - true) * mask).sum() / mask.sum().clamp(min=1.0)


def regression_metrics(pred: np.ndarray, true: np.ndarray) -> dict:
    mask = true > 0
    if not mask.any():
        return {"mae": None, "rmse": None, "mape": None}
    p, t = pred[mask].astype(np.float64), true[mask].astype(np.float64)
    err = np.abs(p - t)
    return {
        "mae": round(float(err.mean()), 3),
        "rmse": round(float(np.sqrt((err ** 2).mean())), 3),
        "mape": round(float((err / t).mean() * 100), 2),
    }


def detection_metrics(alert: np.ndarray, truth: np.ndarray, valid: np.ndarray) -> dict:
    a, t = alert[valid], truth[valid]
    tp, fp, fn = int((a & t).sum()), int((a & ~t).sum()), int((~a & t).sum())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3),
            "tp": tp, "fp": fp, "fn": fn}
