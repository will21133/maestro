"""HTTP server of the local app.

It listens on 127.0.0.1 only. Other web pages cannot use it: the Host header must be this address, requests
that change something need the right Origin and a JSON body, and files are served only from the lists that
Maestro wrote into its own render folders.
"""
from __future__ import annotations

import json
import os
import re
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .. import __version__, api, connect, emotion, i18n, sources, updates
from ..i18n import T
from ..paths import data_dir, output_root, resource, samples_dir
from .jobs import Busy, Jobs

PORT = 5988
MAX_BODY = 6_000_000
IDLE_SECONDS = 15 * 60          # the app started by double-click stops when no page has used it for so long
STATIC = {"/": ("index.html", "text/html"), "/app.css": ("app.css", "text/css"),
          "/app.js": ("app.js", "text/javascript"), "/icon.svg": ("icon.svg", "image/svg+xml")}
TYPES = {".wav": "audio/wav", ".mid": "audio/midi", ".musicxml": "application/vnd.recordare.musicxml+xml",
         ".json": "application/json", ".txt": "text/plain; charset=utf-8"}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "media-src 'self' blob:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def state_file():
    return os.path.join(data_dir(), "app.json")


class App(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"      # on Windows this would allow two servers on one port

    def __init__(self, port, background=False):
        self.jobs, self.background, self.last_used = Jobs(), background, time.monotonic()
        super().__init__(("127.0.0.1", port), Handler)
        self.port = self.server_address[1]
        self.hosts = {f"127.0.0.1:{self.port}", f"localhost:{self.port}"}
        self.url = f"http://127.0.0.1:{self.port}/"

    def server_bind(self):
        # HTTPServer also looks up the full host name here, which can take many seconds on some networks
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)

    def quit(self):
        for job in self.jobs.active():
            job.cancel.set()
        threading.Thread(target=self.shutdown, daemon=True).start()

    def watch_idle(self, poll=20):
        while True:
            time.sleep(poll)
            if not self.jobs.active() and time.monotonic() - self.last_used > IDLE_SECONDS:
                return self.quit()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Maestro"
    sys_version = ""
    timeout = 120

    # ------------------------------------------------------------ plumbing
    def log_message(self, *args):
        pass

    def do_GET(self):
        self._run("GET")

    def do_HEAD(self):
        self._run("GET")

    def do_POST(self):
        self._run("POST")

    def _run(self, method):
        self.server.last_used = time.monotonic()
        i18n.set_lang(self.headers.get("X-Maestro-Lang"))
        try:
            self._guard(method)
            url = urlsplit(self.path)
            if method == "GET" and url.path in STATIC:
                name, kind = STATIC[url.path]
                with open(resource("app", "static", name), "rb") as f:
                    return self._send(200, f.read(), kind + "; charset=utf-8")
            if method == "GET" and url.path.startswith("/files/"):
                return self._file(url)
            body = self._body() if method == "POST" else None
            for m, pattern, fn in ROUTES:
                match = re.fullmatch(pattern, url.path)
                if m == method and match:
                    result = fn(self.server, body, *(unquote(g) for g in match.groups()))
                    return self._json(200, result)
            raise HttpError(404, T("not found", "找不到"))
        except HttpError as e:
            self._fail(e.status, str(e))
        except Busy as e:
            self._fail(409, str(e))
        except (ValueError, api.RenderError, sources.DownloadError) as e:
            self._fail(400, str(e))
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            traceback.print_exc()
            self._fail(500, f"{type(e).__name__}: {e}")

    def _guard(self, method):
        h = self.headers
        if h.get("Host", "").lower() not in self.server.hosts:
            raise HttpError(403, "wrong Host header")
        origin = h.get("Origin")
        if origin is not None and origin.lower() not in {"http://" + x for x in self.server.hosts}:
            raise HttpError(403, "requests from other web pages are not allowed")
        if h.get("Sec-Fetch-Site") in ("cross-site", "same-site") and urlsplit(self.path).path != "/":
            raise HttpError(403, "requests from other web pages are not allowed")
        if method == "POST" and h.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            raise HttpError(415, "the body must be application/json")

    def _body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if self.headers.get("Transfer-Encoding") or length < 0:
            raise HttpError(411, "Content-Length is required")
        if length > MAX_BODY:
            raise HttpError(413, T("the score is too large", "乐谱太大"))
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, RecursionError):
            raise HttpError(400, T("this is not valid JSON", "JSON 格式错误")) from None
        if not isinstance(body, dict):
            raise HttpError(400, "the body must be a JSON object")
        return body

    def _headers(self, status, kind, length, extra=()):
        self.send_response(status)
        for k, v in (("Content-Type", kind), ("Content-Length", str(length)), ("X-Content-Type-Options", "nosniff"),
                     ("Cross-Origin-Resource-Policy", "same-origin"), ("Referrer-Policy", "no-referrer"),
                     ("Content-Security-Policy", CSP), ("Cache-Control", "no-store"), *extra):
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()

    def _send(self, status, data, kind, extra=()):
        self._headers(status, kind, len(data), extra)
        if self.command != "HEAD":
            self.wfile.write(data)

    def _json(self, status, obj):
        self._send(status, json.dumps(obj).encode("ascii"), "application/json")

    def _fail(self, status, message):
        self.close_connection = True          # an unread body must not be taken for the next request
        try:
            self._json(status, {"error": message})
        except OSError:
            pass

    # ------------------------------------------------------------ files of a render, with ranges
    def _file(self, url):
        parts = [unquote(p) for p in url.path[len("/files/"):].split("/", 1)]
        manifest = api.get_render(parts[0]) if len(parts) == 2 else None
        if not manifest or parts[1] not in manifest["files"]:
            raise HttpError(404, T("not found", "找不到"))
        folder = os.path.realpath(os.path.join(output_root(), parts[0]))
        path = os.path.realpath(os.path.join(folder, *parts[1].split("/")))
        ext = os.path.splitext(path)[1].lower()
        if not path.startswith(folder + os.sep) or ext not in TYPES or not os.path.isfile(path):
            raise HttpError(404, T("not found", "找不到"))
        size = os.path.getsize(path)
        start, end, status = 0, size - 1, 200
        extra = [("Accept-Ranges", "bytes")]
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
        if m and m.group(0) != "bytes=-":
            if m.group(1):
                start, end = int(m.group(1)), min(size - 1, int(m.group(2) or size))
            else:
                start = max(0, size - int(m.group(2)))
            if start > end or start >= size:
                return self._send(416, b"", TYPES[ext], [("Content-Range", f"bytes */{size}")])
            status = 206
            extra.append(("Content-Range", f"bytes {start}-{end}/{size}"))
        if "download" in parse_qs(url.query, keep_blank_values=True):
            name = f"{api.safe_name(manifest['title'])}-{parts[1].replace('/', '-')}"
            extra.append(("Content-Disposition", f"attachment; filename*=UTF-8''{quote(name)}"))
        self._headers(status, TYPES[ext], end - start + 1, extra)
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                chunk = f.read(min(left, 1 << 18))
                if not chunk:
                    self.close_connection = True
                    break
                self.wfile.write(chunk)
                left -= len(chunk)


# ---------------------------------------------------------------- the API
def _ping(app, body):
    return {"app": "maestro", "version": __version__}


def _state(app, body):
    return {
        "version": __version__, "output": output_root(), "samples": samples_dir(), "max_takes": api.MAX_TAKES,
        "emotions": [{"id": k, "label": T(k, emotion.LABELS_ZH.get(k, k))} for k in emotion.PRESETS],
        "examples": api.list_examples(), "sources": sources.describe(), "jobs": [j.data() for j in app.jobs.active()],
        "connect": connect.info(),
    }


def _example(app, body, name):
    return {"score": api.get_example(name)}


def _check(app, body):
    raw = api.notation.read_score(_score(body))
    return {"score": raw, "check": api.check(raw)}


def _score(body):
    score = body.get("score")
    if isinstance(score, str) and not score.lstrip("\ufeff \t\r\n").startswith("{"):
        raise HttpError(400, T("this is not a score: it must be a JSON object", "这不是乐谱：需要 JSON 对象"))
    if not isinstance(score, (dict, str)):
        raise HttpError(400, T("the score is missing", "缺少乐谱"))
    return score


def _render(app, body):
    raw = api.notation.read_score(_score(body))
    result = api.check(raw)
    if result["fatal"]:
        raise HttpError(400, result["problems"][0])
    return app.jobs.render(raw, body.get("seed"), body.get("takes", 1), bool(body.get("stems", True)),
                           bool(body["loop"]) if "loop" in body else None).data()


def _job(app, body, job_id):
    job = app.jobs.get(job_id)
    if not job:
        raise HttpError(404, T("not found", "找不到"))
    return job.data()


def _cancel(app, body, job_id):
    job = app.jobs.get(job_id)
    if not job:
        raise HttpError(404, T("not found", "找不到"))
    job.cancel.set()
    return job.data()


def _renders(app, body):
    return {"renders": api.list_renders()}


def _one_render(app, body, render_id):
    m = api.get_render(render_id)
    if not m:
        raise HttpError(404, T("this render no longer exists", "这个渲染已经不存在"))
    folder = os.path.join(output_root(), render_id)
    try:
        score = api.notation.read_score(os.path.join(folder, "score.json"))
    except (ValueError, OSError):
        score = None
    return {"id": render_id, "folder": folder, "render": m, "score": score}


def _open(app, body):
    render_id = body.get("render")
    if render_id is None:
        folder = output_root()
        os.makedirs(folder, exist_ok=True)
    elif api.get_render(render_id):
        folder = os.path.join(output_root(), render_id)
    else:
        raise HttpError(404, T("this render no longer exists", "这个渲染已经不存在"))
    open_folder(folder)
    return {"opened": folder}


def _install(app, body):
    name = body.get("name")
    if not isinstance(name, str) or name not in sources.SOURCES:
        raise HttpError(400, T("unknown library", "未知采样库"))
    return app.jobs.download(name).data()


def _update(app, body):
    return updates.get()


def _update_ask(app, body):
    return updates.set_auto(body["auto"]) if isinstance(body.get("auto"), bool) else updates.check()


def _quit(app, body):
    app.quit()
    return {}


ROUTES = [
    ("GET", r"/api/ping", _ping), ("GET", r"/api/state", _state), ("GET", r"/api/examples/([^/]+)", _example),
    ("POST", r"/api/check", _check), ("POST", r"/api/render", _render), ("GET", r"/api/jobs/([^/]+)", _job),
    ("POST", r"/api/jobs/([^/]+)/cancel", _cancel), ("GET", r"/api/renders", _renders),
    ("GET", r"/api/renders/([^/]+)", _one_render), ("POST", r"/api/open", _open),
    ("GET", r"/api/update", _update), ("POST", r"/api/update", _update_ask),
    ("POST", r"/api/samples", _install), ("POST", r"/api/quit", _quit),
]


def open_folder(path):
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", path])
    elif sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_browser(url):
    if os.environ.get("MAESTRO_NO_BROWSER"):
        return
    if sys.platform == "darwin":
        subprocess.Popen(["/usr/bin/open", url])
    elif sys.platform == "win32":
        os.startfile(url)
    else:
        webbrowser.open(url)


def create(port=PORT, background=False) -> App:
    """Starts listening on the port, or on one of the next ones if it is in use."""
    for p in [*range(port, port + 10), 0]:
        try:
            return App(p, background)
        except (OSError, OverflowError):
            if p == 0:
                raise
    raise OSError("no free port")


def main(port=PORT, browser=True, background=False):
    app = create(port, background)
    if background:
        os.makedirs(data_dir(), exist_ok=True)
        with open(state_file(), "w", encoding="utf-8") as f:
            json.dump({"port": app.port, "pid": os.getpid(), "version": __version__}, f)
        threading.Thread(target=app.watch_idle, daemon=True).start()
    print(T(f"Maestro is running at {app.url}  (stop with Ctrl+C)", f"Maestro 已启动：{app.url}（按 Ctrl+C 停止）"), flush=True)
    if browser:
        open_browser(app.url)
    try:
        app.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        for job in app.jobs.active():
            job.cancel.set()
    end = time.monotonic() + 5           # let a cancelled render remove its files
    while app.jobs.active() and time.monotonic() < end:
        time.sleep(0.1)
    app.server_close()
    if background:
        try:
            os.remove(state_file())
        except OSError:
            pass
    return 0
