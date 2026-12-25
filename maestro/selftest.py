"""maestro selftest: renders a short piece in a temporary folder and uses the app and the MCP server once.

The build runs it on the finished programs of every platform.
"""
from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import wave

from . import __version__, api
from .connect import command

SCORE = {"title": "Self-test", "tempo": 120, "form": ["A"], "tracks": [
    {"name": "Piano", "instrument": "piano", "parts": {"A": "C4/q E4 G4 C5 | [C4 E4 G4]/w"}},
    {"name": "Violin", "instrument": "violin", "parts": {"A": "r/w | G4/h C5/h"}},
    {"name": "Drums", "instrument": "drums", "parts": {"A": "[kick hat]/q hat snare hat | crash/w"}}]}


def _render(folder):
    out = os.path.join(folder, "render")
    r = api.render(SCORE, out, log=lambda *a: None)
    take = r["takes"][0]
    with wave.open(take["mix_wav"]) as w:
        assert w.getframerate() == 44100 and w.getnchannels() == 2 and w.getnframes() > 4 * 44100
    assert len(take["stems"]) == 3 and all(os.path.getsize(p) > 1000 for p in take["stems"].values())
    assert -40 < take["loudness_lufs"] < -15, take["loudness_lufs"]
    for path, head in ((r["score_midi"], b"MThd"), (take["performance_midi"], b"MThd"), (r["score_musicxml"], b"<?xml")):
        with open(path, "rb") as f:
            assert f.read(len(head)) == head
    return f"{take['duration_s']} s, {take['loudness_lufs']} LUFS"


def _app(folder):
    from .app.server import create
    app = create(0)
    threading.Thread(target=app.serve_forever, daemon=True).start()
    try:
        for path, expect in (("/", b"<!doctype html>"), ("/app.js", b""), ("/app.css", b""), ("/api/state", b"{")):
            conn = http.client.HTTPConnection("127.0.0.1", app.port, timeout=20)
            conn.request("GET", path)
            res = conn.getresponse()
            data = res.read()
            assert res.status == 200 and data.lower().startswith(expect) and data, path
            conn.close()
    finally:
        app.shutdown()
        app.server_close()
    return app.url


def _mcp(folder):
    exe, args, env = command()
    calls = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                 "protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "selftest", "version": "1"}}},
             {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
             {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
              "params": {"name": "check_score", "arguments": {"score": SCORE}}}]
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1", **env)
    p = subprocess.run([exe, *args], input="\n".join(map(json.dumps, calls)) + "\n", capture_output=True,
                       encoding="utf-8", timeout=120, env=env)
    replies = {m["id"]: m["result"] for m in map(json.loads, p.stdout.splitlines()) if "id" in m}
    assert replies[1]["serverInfo"]["version"] == __version__
    assert json.loads(replies[3]["content"][0]["text"])["ok"] is True
    return f"{len(replies[2]['tools'])} tools"


def main(log=None):
    lines, ok = [f"Maestro {__version__}, {sys.platform}, Python {sys.version.split()[0]}"], True
    with tempfile.TemporaryDirectory(prefix="maestro-selftest-") as folder:
        for name, fn in (("render", _render), ("app", _app), ("mcp", _mcp)):
            try:
                lines.append(f"ok    {name}: {fn(folder)}")
            except Exception as e:
                ok = False
                lines.append(f"FAIL  {name}: {type(e).__name__}: {e}")
    lines.append("selftest passed" if ok else "selftest failed")
    text = "\n".join(lines) + "\n"
    if log:             # the windowed program on Windows has no console
        with open(log, "w", encoding="utf-8") as f:
            f.write(text)
    print(text, end="")
    return 0 if ok else 1
