"""Helpers shared by the tests that launch the real game."""
import copy
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

DATA = Path(__file__).resolve().parent / "data"


def case(name: str) -> dict:
    return json.loads((DATA / f"{name}.json").read_text(encoding="utf-8"))


def variant(name: str, new_id: str) -> dict:
    result = copy.deepcopy(case(name))
    result["id"] = new_id
    return result


def out_dir(test_class) -> Path:
    """Output folder with a deliberately awkward name: spaces and accents."""
    tmp = tempfile.TemporaryDirectory()
    test_class.addClassCleanup(tmp.cleanup)
    return Path(tmp.name) / "trial of the café door"
