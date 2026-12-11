"""Central configuration: paths, random seed and the chronological split."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
UPLOADS = ROOT / "data" / "uploads"
PROCESSED = ROOT / "data" / "processed"
OUT = ROOT / "outputs"
FIG = OUT / "figures"

SEED = 42

# Superstore: train Jan 2014 - Dec 2016 (36 months), test Jan - Dec 2017 (12 months)
SS_FILE = "Sample - Superstore.csv"
SS_TRAIN_END = "2016-12-31"

# Online Retail II: aggregated to daily revenue; test period includes the Nov-Dec peak
R2_TRAIN_END = "2011-07-31"
R2_NAMES = ["online_retail_II.xlsx", "online_retail_II.csv", "Online Retail II.xlsx"]

# One-off ("bulk") orders = orders above this quantile of order value
BULK_QUANTILE = 0.99
