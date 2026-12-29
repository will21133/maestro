"""Is there a newer version? Asked only when the user clicks, or once a day when they switched that on.
The request goes to GitHub, carries nothing but the name of the app, and nothing is downloaded or installed."""
from __future__ import annotations

import json
import os
import re
import time
import urllib.request

from . import __version__
from .paths import data_dir

PAGE = "https://github.com/will21133/maestro/releases/latest"
API = "https://api.github.com/repos/will21133/maestro/releases/latest"
DAY = 24 * 3600


def _file():
    return os.environ.get("MAESTRO_UPDATES") or os.path.join(data_dir(), "updates.json")


def _load():
    try:
        with open(_file(), encoding="utf-8") as f:
            s = json.load(f)
        latest = s.get("latest")
        return {"auto": s.get("auto") is True, "asked": float(s.get("asked") or 0),
                "latest": latest if isinstance(latest, str) and re.fullmatch(r"\d+\.\d+\.\d+", latest) else None}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"auto": False, "asked": 0.0, "latest": None}


def _save(s):
    try:
        os.makedirs(os.path.dirname(_file()), exist_ok=True)
        with open(_file(), "w", encoding="utf-8") as f:
            json.dump(s, f)
    except OSError:
        pass


def _numbers(v):
    return [int(x) for x in re.findall(r"\d+", v)[:3]]


def _state(s, failed=False):
    return {"version": __version__, "auto": s["auto"], "latest": s["latest"], "failed": failed,
            "newer": bool(s["latest"]) and _numbers(s["latest"]) > _numbers(__version__)}


def _ask():
    req = urllib.request.Request(API, headers={"User-Agent": "maestro", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=8) as r:
        return json.loads(r.read(1 << 20))["tag_name"]


def check(ask=None):
    s, failed = _load(), False
    try:
        tag = str((ask or _ask)()).lstrip("v")
        if not re.fullmatch(r"\d+\.\d+\.\d+", tag):
            raise ValueError(tag)
        s["latest"] = tag
    except (OSError, ValueError, KeyError, TypeError):
        failed = True
    s["asked"] = time.time()
    _save(s)
    return _state(s, failed)


def get(ask=None):
    """What is known. Asks only when switched on and the last question is a day old."""
    s = _load()
    return check(ask) if s["auto"] and abs(time.time() - s["asked"]) >= DAY else _state(s)


def set_auto(on, ask=None):
    s = _load()
    s["auto"] = bool(on)
    _save(s)
    return check(ask) if on else _state(s)
