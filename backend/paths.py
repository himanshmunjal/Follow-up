"""Shared paths for the API, workers, and local tools."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"
RUNTIME = ROOT / "runtime"
