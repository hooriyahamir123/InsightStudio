"""Reproducible batch pipeline: python src/pipeline.py --seed 42
Cleans the data, runs every model with the chronological protocol and writes tables + figures to outputs/."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from src import config, quality
from src.engine import Superstore
from src.util import jsonable


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", default=str(config.RAW / config.SS_FILE), help="Superstore CSV")
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    config.SEED = a.seed
    for d in (config.PROCESSED, config.OUT, config.FIG):
        Path(d).mkdir(parents=True, exist_ok=True)
    ss = Superstore(a.file)
    ss.df.to_csv(Path(config.PROCESSED) / "superstore_clean.csv", index=False)
    pd.DataFrame(ss.quality()["cleaning_log"]).to_csv(Path(config.OUT) / "cleaning_log.csv", index=False)
    rows = []
    for t in ss.meta()["targets"]:
        for m in ss.forecast(t)["metrics"]:
            rows.append(dict(target=t, model=m["model"], mae=round(m["mae"], 2), rmse=round(m["rmse"], 2), vs_baseline=round(m["vs_baseline"], 4)))
    pd.DataFrame(rows).to_csv(Path(config.OUT) / "model_comparison.csv", index=False)
    fc = ss.forecast("Total")
    plt.figure(figsize=(10, 4))
    plt.plot(pd.to_datetime(fc["history"]["dates"]), fc["history"]["values"], color="#111", label="Actual")
    plt.plot(pd.to_datetime(fc["test"]["dates"]), fc["test"]["preds"][fc["best"]], color="#2F5BEA", label="Best model (hold-out)")
    plt.plot(pd.to_datetime(fc["future"]["dates"]), fc["future"]["values"], color="#E69F00", label="Forecast")
    plt.legend(); plt.title("Total monthly sales"); plt.tight_layout()
    plt.savefig(Path(config.FIG) / "forecast_total.png", dpi=150); plt.close()
    tr = ss.truth()
    res = dict(seed=a.seed, rows_clean=int(len(ss.df)), best_total_model=fc["best"], criterion=fc["criterion"], truth_meter=tr,
               segments=dict(k=ss.segments()["k"], silhouette=ss.segments()["silhouette"], ari_min=min(ss.segments()["ari"])))
    (Path(config.OUT) / "results.json").write_text(json.dumps(jsonable(res), indent=2))
    print("Done. Outputs in", config.OUT)


if __name__ == "__main__":
    main()
