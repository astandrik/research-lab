"""Local, explicitly selected source data."""
import hashlib
from .core import ROOT, STATE, local

HOME = STATE / "index"
LOCK = ROOT / "catalog/p1-public.json"


def digest(path):
    with local(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()
