"""Portable entry point. Resolve imports from this checkout only."""
from pathlib import Path
import sys

if sys.version_info < (3, 11):
    raise SystemExit('Select Python 3.11 or later in PATH.')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from labcore.cli import run

if __name__ == "__main__":
    raise SystemExit(run())
