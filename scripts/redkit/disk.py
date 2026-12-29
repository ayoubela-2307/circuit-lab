"""Disk space, and writing without half-made files."""
import os
import shutil
import tempfile
from pathlib import Path


class DiskFull(Exception):
    """Not enough free space to go on safely."""


def require_free(path: str, min_gb: float) -> float:
    free = shutil.disk_usage(path)[2] / 1024**3
    if free < min_gb:
        raise DiskFull(f"{path}: {free:.1f} GB free, at least {min_gb:g} needed")
    return free


def replace(target: Path, data: bytes) -> None:
    """Writes next to it then replaces at once: stopping halfway leaves the old file intact."""
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=target.parent)
    try:
        with open(handle, "wb") as output:
            output.write(data)
            output.flush()
            os.fsync(output.fileno())
        os.replace(name, target)
    except BaseException:
        os.unlink(name)
        raise
