# src/paths.py
# One place for every folder path, so scripts, notebooks and the app all agree
# no matter which folder they are started from.
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]   # src/paths.py -> src -> project root

RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"
MODELS_DIR = ROOT / "models"
REPORTS_DIR = ROOT / "reports"
FIGURES_DIR = REPORTS_DIR / "figures"

# Git does not store empty folders, so a fresh clone may be missing some of these.
for folder in (RAW_DIR, PROCESSED_DIR, MODELS_DIR, REPORTS_DIR, FIGURES_DIR):
    folder.mkdir(parents=True, exist_ok=True)
