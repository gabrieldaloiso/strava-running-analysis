"""Running analysis pipeline. Paths shared by every module."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW = DATA / "raw"
STAGING = DATA / "staging"
EXPORTS = DATA / "exports"
DB_PATH = DATA / "strava.duckdb"
