"""Entraîne DiffusionSTGNN sur METR-LA. Le point de contrôle gardé est le meilleur en validation."""
import json
import time

import numpy as np
import torch
from django.conf import settings
from django.core.management.base import BaseCommand

from apps.forecasting.ml.architecture import DiffusionSTGNN
from apps.forecasting.ml.dataset import future, history, load_traffic, split_origins
from apps.forecasting.ml.graph import gaussian_adjacency, load_distances
from apps.forecasting.ml.metrics import masked_mae_loss


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--name", default="stgnn")
        parser.add_argument("--no-graph", action="store_true", help="Ablation : aucun échange entre capteurs")
        parser.add_argument("--epochs", type=int, default=30)
        parser.add_argument("--stop-after", type=int, default=0, help="Arrête après N époques sans changer le programme du taux d'apprentissage")
        parser.add_argument("--batch-size", type=int, default=64)
        parser.add_argument("--lr", type=float, default=2e-3)
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--threads", type=int, default=0)
        parser.add_argument("--resume", action="store_true",
                            help="Repart du point de contrôle existant, pour --epochs époques de plus")
        parser.add_argument("--max-batches", type=int, default=0, help="Limite par époque (essai rapide)")

    def handle(self, *args, **o):
        torch.manual_seed(o["seed"])
        rng = np.random.default_rng(o["seed"])
        if o["threads"]:
            torch.set_num_threads(o["threads"])
        device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        data = load_traffic(settings.DATA_RAW_DIR / "metr-la.h5")
        adj = gaussian_adjacency(load_distances(settings.DATA_RAW_DIR / "distances_la_2012.csv", data.sensor_ids))
        origins = split_origins(len(data.speeds))
        # Normalisation calculée sur la période d'entraînement seulement
        known = data.speeds[: origins["train"][-1] + 1]
        known = known[known > 0]
        model = DiffusionSTGNN(adj, known.mean(), known.std(), use_graph=not o["no_graph"]).to(device)
        n_params = sum(p.numel() for p in model.parameters())

        out = settings.MODEL_DIR / f"{o['name']}.pt"
        log, best, done = [], float("inf"), 0
        if o["resume"]:
            saved = torch.load(out, map_location=device, weights_only=False)
            model.load_state_dict(saved["state"])
            best, done = saved["val_mae"], saved["epoch"]
            log = json.loads(out.with_suffix(".json").read_text())["log"][:done]
            # Autre ordre de tirage que lors du premier passage
            rng = np.random.default_rng(o["seed"] + done)

        tod, dow = data.time_of_day, data.day_of_week
        bs = o["batch_size"]
        steps = len(origins["train"]) // bs
        if o["max_batches"]:
            steps = min(steps, o["max_batches"])
        opt = torch.optim.AdamW(model.parameters(), lr=o["lr"], weight_decay=1e-4)
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, o["lr"], total_steps=steps * o["epochs"], pct_start=0.1)

        def batch(idx):
            return (torch.from_numpy(history(data.speeds, idx)).to(device),
                    torch.from_numpy(tod[idx]).to(device), torch.from_numpy(dow[idx]).to(device))

        out.parent.mkdir(parents=True, exist_ok=True)
        self.stdout.write(f"{o['name']} | {device} | {n_params} paramètres | {steps} lots/époque")
        for epoch in range(done + 1, done + (o["stop_after"] or o["epochs"]) + 1):
            t0, total = time.time(), 0.0
            model.train()
            order = rng.permutation(origins["train"])
            for i in range(steps):
                idx = order[i * bs:(i + 1) * bs]
                opt.zero_grad(set_to_none=True)
                loss = masked_mae_loss(model(*batch(idx)), torch.from_numpy(future(data.speeds, idx)).to(device))
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0)
                opt.step()
                sched.step()
                total += loss.item()
            model.eval()
            err = cnt = 0.0
            with torch.no_grad():
                for i in range(0, len(origins["val"]), 128):
                    idx = origins["val"][i:i + 128]
                    y = torch.from_numpy(future(data.speeds, idx)).to(device)
                    mask = y > 0
                    err += (torch.abs(model(*batch(idx)) - y) * mask).sum().item()
                    cnt += mask.sum().item()
            val = err / cnt
            log.append({"epoch": epoch, "train_mae": round(total / steps, 4), "val_mae": round(val, 4),
                        "seconds": round(time.time() - t0, 1)})
            if val < best:
                best = val
                torch.save({
                    "state": model.state_dict(), "config": model.config, "epoch": epoch, "val_mae": val,
                    "seed": o["seed"], "sensor_ids": data.sensor_ids, "n_params": n_params,
                }, out)
            out.with_suffix(".json").write_text(json.dumps({
                "name": o["name"], "n_params": n_params, "epochs": done + o["epochs"], "resumed_from": done, "batch_size": bs, "lr": o["lr"],
                "seed": o["seed"], "device": str(device), "best_val_mae": round(best, 4), "log": log}, indent=1))
            self.stdout.write(f"époque {epoch}/{done + o['epochs']} train {total / steps:.3f} val {val:.3f} "
                              f"(meilleur {best:.3f}) {time.time() - t0:.0f}s")
            self.stdout.flush()
