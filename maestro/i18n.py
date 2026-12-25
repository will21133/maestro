"""Two languages, no catalogue files: every message is written as T("English", "中文").

The language is chosen in this order: set_lang() for the current request, the MAESTRO_LANG
environment variable, the system language, English.
"""
from __future__ import annotations

import os
import subprocess
import sys
from contextvars import ContextVar

_current: ContextVar = ContextVar("maestro_lang", default=None)
_system = None


def normalise(tag) -> str | None:
    """'zh_CN.UTF-8', 'zh-Hans' -> 'zh'; 'en-GB' -> 'en'; anything unknown -> None."""
    tag = str(tag or "").strip().lower()
    if tag.startswith("zh"):
        return "zh"
    if tag.startswith("en"):
        return "en"
    return None


def _detect() -> str:
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var, "")
        if value and value.split(".")[0] not in ("C", "POSIX"):
            return normalise(value) or "en"
    try:
        if sys.platform == "darwin":
            out = subprocess.run(["/usr/bin/defaults", "read", "-g", "AppleLanguages"],
                                 capture_output=True, text=True, timeout=3).stdout
            for line in out.splitlines():
                tag = line.strip(' ",()')
                if tag:
                    return normalise(tag) or "en"
        elif sys.platform == "win32":
            import ctypes
            primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
            return "zh" if primary == 0x04 else "en"
    except Exception:
        pass
    return "en"


def lang() -> str:
    global _system
    chosen = _current.get() or normalise(os.environ.get("MAESTRO_LANG"))
    if chosen:
        return chosen
    if _system is None:
        _system = _detect()
    return _system


def set_lang(tag) -> None:
    """Set the language for the current thread or request (None = back to the default)."""
    _current.set(normalise(tag))


def T(en: str, zh: str) -> str:
    return zh if lang() == "zh" else en
