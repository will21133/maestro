"""What a double-click does: start the app in the background if it is not running, then open the page.

The visible program ends at once, so a second double-click always works. The background server stops by
itself some time after the last page has been closed, or with "Quit" in the page.
"""
from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import time

from .. import __version__
from ..i18n import T
from ..paths import data_dir
from .server import open_browser, state_file


def _request(port, method, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request(method, path, body="{}" if method == "POST" else None,
                     headers={"Content-Type": "application/json"})
        return json.loads(conn.getresponse().read())
    finally:
        conn.close()


def running():
    """The port and version of the background app, or None."""
    try:
        with open(state_file(), encoding="utf-8") as f:
            port = int(json.load(f)["port"])
        info = _request(port, "GET", "/api/ping")
        return (port, info["version"]) if info.get("app") == "maestro" else None
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        return None


def stop() -> bool:
    """Asks the background app to quit and waits for it. True if it was running."""
    found = running()
    if not found:
        return False
    try:
        _request(found[0], "POST", "/api/quit")
    except (OSError, ValueError, http.client.HTTPException):
        pass
    end = time.monotonic() + 10
    while os.path.exists(state_file()) and time.monotonic() < end:
        time.sleep(0.1)
    return True


def launch():
    found = running()
    if found and found[1] != __version__:          # an older version is still running after an update
        stop()
        found = None
    if not found:
        os.makedirs(data_dir(), exist_ok=True)
        log = os.path.join(data_dir(), "app.log")
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1", PYTHONUTF8="1")
        options = {"start_new_session": True}
        if sys.platform == "win32":
            options = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP}
        with open(log, "w", encoding="utf-8") as f:
            child = subprocess.Popen([sys.executable, "app", "--background", "--no-browser"], stdin=subprocess.DEVNULL,
                                     stdout=f, stderr=f, env=env, cwd=os.path.expanduser("~"), **options)
        end = time.monotonic() + 60
        while not found and time.monotonic() < end and child.poll() is None:
            time.sleep(0.2)
            found = running()
        if not found:
            _alert(T(f"Maestro could not start. Details: {log}", f"Maestro 无法启动，详情见：{log}"))
            return 1
    open_browser(f"http://127.0.0.1:{found[0]}/")
    return 0


def _alert(text):
    print(text, file=sys.stderr)
    if sys.platform == "darwin":
        script = "on run argv\ndisplay alert \"Maestro\" message (item 1 of argv)\nend run"
        subprocess.run(["/usr/bin/osascript", "-e", script, text], capture_output=True)
    elif sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Maestro", 0x10)
