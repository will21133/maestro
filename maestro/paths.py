"""Where Maestro keeps things: package files, sample libraries, renders."""
from __future__ import annotations

import os
import sys

PKG = os.path.dirname(os.path.abspath(__file__))
FROZEN = bool(getattr(sys, "frozen", False))


def resource(*parts) -> str:
    return os.path.join(PKG, *parts)


def source_checkout() -> str | None:
    """The repository folder when Maestro runs from a git clone, otherwise None."""
    root = os.path.dirname(PKG)
    return root if not FROZEN and os.path.isfile(os.path.join(root, "pyproject.toml")) else None


def data_dir() -> str:
    """Per-user folder for data that is not music."""
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support/Maestro")
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        return os.path.join(base, "Maestro")
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "maestro")


def samples_dir() -> str:
    """MAESTRO_SAMPLES, or samples/ in a source checkout, or a folder in the user's data folder."""
    env = os.environ.get("MAESTRO_SAMPLES")
    if env:
        return os.path.abspath(os.path.expanduser(env))
    root = source_checkout()
    return os.path.join(root, "samples") if root else os.path.join(data_dir(), "samples")


def output_root() -> str:
    """MAESTRO_OUTPUT, or ~/Music/Maestro."""
    env = os.environ.get("MAESTRO_OUTPUT")
    return os.path.abspath(os.path.expanduser(env or os.path.join("~", "Music", "Maestro")))
