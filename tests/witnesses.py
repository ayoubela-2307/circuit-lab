"""Downloads eleven public schematics, written by other tools than ours, into ``out/witnesses`` (outside the repository).

Usage: ``python tests/witnesses.py``. Each file is requested and checked by its git hash.
"""
import base64
import hashlib
import json
import urllib.request
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1] / "out" / "witnesses"
STORAGE, LOGIC = "Storage-Catalog/Archive", "mattbatwings/Logical-Redstone-Archive"
FILES = {
    "OIP004_simple_unstackable_filter.litematic": (STORAGE, "84c706f3b51431bb00db06bc362808995b21abc8"),
    "OIP001_stack_type_sorter.litematic": (STORAGE, "d95aa265f1f19c9c7191840d5a90f3c052ee0ee9"),
    "FL003_1.13_Simple_1x_Loader_with_Filter.litematic": (STORAGE, "e9c0209d765dbf17d0546c6fd49b10019b27a8e2"),
    "SSU001_Heilz_SFS_precision_loading_1.21.4.litematic": (STORAGE, "2fad20f6ed80b85101535048cdc163f842597561"),
    "US001_CommandLeo_1.20_Ultimate_Unstackable_Sorter_Guide.litematic":
        (STORAGE, "1476c59f2c778a7f1cd4f34d558c0be6a5ba1a85"),
    "LFF003_hex_d_latch.schem": (LOGIC, "6e61fe9102cda67b06a730f51fceb78d03342910"),
    "OTHERSEQ003_config_clock.schem": (LOGIC, "0929be1b15621fc59a341b5949ae4bd0e37f4f57"),
    "LFF005_tff_pistonless.schem": (LOGIC, "cf86ef76f86bf019b1a7c13456b43b9df60601fd"),
    "ADD009_16bit_cca.schem": (LOGIC, "e66390c3db6c98882279f52a978a52964ce11de1"),
    "MULTIPY008_10_Bit_Redstone_Multiplier.litematic": (LOGIC, "bbf2824c463c4cf56e14e29628157a6f84650f9a"),
    "OTHERARITH001_coslut.schem": (LOGIC, "8d5b075497fb3c726efcd32d714cde1527a713ff"),
}


def fingerprint(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def main() -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, (repo, sha) in FILES.items():
        path = FOLDER / name
        if path.exists() and fingerprint(path.read_bytes()) == sha:
            continue
        with urllib.request.urlopen(f"https://api.github.com/repos/{repo}/git/blobs/{sha}", timeout=60) as answer:
            data = base64.b64decode(json.load(answer)["content"])
        if fingerprint(data) != sha:
            raise SystemExit(f"{name}: unexpected hash, file not kept")
        path.write_bytes(data)
        print(f"{name}: {len(data)} bytes")


if __name__ == "__main__":
    main()
