import http.client
import json
import os
import threading
import time
import unittest

from maestro import api
from maestro.app import server

from . import one_track, score


class App(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = server.create(0)
        threading.Thread(target=cls.app.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.app.shutdown()
        cls.app.server_close()

    def request(self, method, path, body=None, headers=None):
        h = {"Host": f"127.0.0.1:{self.app.port}"}
        if body is not None:
            body = body if isinstance(body, (str, bytes)) else json.dumps(body)
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        conn = http.client.HTTPConnection("127.0.0.1", self.app.port, timeout=60)
        conn.request(method, path, body, {k: v for k, v in h.items() if v is not None})
        res = conn.getresponse()
        data = res.read()
        conn.close()
        return res, data

    def json(self, method, path, body=None, status=200, **kw):
        res, data = self.request(method, path, body, **kw)
        self.assertEqual(res.status, status, data)
        return json.loads(data)

    def wait(self, job):
        end = time.time() + 120
        while job["state"] == "running" and time.time() < end:
            time.sleep(0.05)
            job = self.json("GET", "/api/jobs/" + job["id"])
        return job

    def test_page(self):
        for path, kind in (("/", "text/html"), ("/app.js", "text/javascript"), ("/app.css", "text/css"), ("/icon.svg", "image/svg+xml")):
            res, data = self.request("GET", path)
            self.assertEqual((res.status, res.headers["Content-Type"].split(";")[0]), (200, kind))
            self.assertIn("default-src 'none'", res.headers["Content-Security-Policy"])
            self.assertTrue(data)

    def test_page_texts_exist_in_both_languages(self):
        import re
        static = os.path.join(os.path.dirname(server.__file__), "static")
        with open(os.path.join(static, "index.html"), encoding="utf-8") as f:
            used = set(re.findall(r'data-t="(\w+)"', f.read()))
        with open(os.path.join(static, "app.js"), encoding="utf-8") as f:
            js = f.read()
        used |= set(re.findall(r'\bt\("(\w+)"\)', js))
        en, zh = (set(re.findall(r'(\w+): "', part)) for part in js.split("const $")[0].split("  zh: {"))
        self.assertEqual(en - {"en"}, zh)
        self.assertEqual(used - en, set())

    def test_other_pages_are_refused(self):
        me = f"127.0.0.1:{self.app.port}"
        for headers, body, status in [
            ({"Host": "evil.example"}, None, 403), ({"Host": f"evil.example:{self.app.port}"}, None, 403),
            ({"Origin": "https://evil.example"}, {}, 403), ({"Origin": "null"}, {}, 403), ({"Origin": "http://127.0.0.1:1"}, {}, 403),
            ({"Sec-Fetch-Site": "cross-site"}, None, 403), ({"Sec-Fetch-Site": "same-site"}, None, 403),
            ({"Content-Type": "text/plain"}, {}, 415), ({"Content-Type": "application/x-www-form-urlencoded"}, "a=1", 415),
        ]:
            with self.subTest(headers):
                method, path = ("GET", "/api/state") if body is None else ("POST", "/api/check")
                self.assertEqual(self.request(method, path, body, headers)[0].status, status)
        self.json("POST", "/api/check", {"score": score()}, headers={"Origin": "http://" + me, "Sec-Fetch-Site": "same-origin"})
        self.json("GET", "/api/ping", headers={"Host": f"localhost:{self.app.port}"})

    def test_bad_requests(self):
        for method, path, body, status in [
            ("GET", "/nothing", None, 404), ("GET", "/api/check", None, 404), ("POST", "/api/check", "{", 400),
            ("POST", "/api/check", "[]", 400), ("POST", "/api/check", {}, 400), ("POST", "/api/check", {"score": "/etc/passwd"}, 400),
            ("POST", "/api/render", {"score": one_track("H4/q")}, 400), ("GET", "/api/examples/..%2Findex", None, 400),
            ("GET", "/api/jobs/x", None, 404), ("GET", "/api/renders/..", None, 404), ("POST", "/api/samples", {"name": "x"}, 400),
            ("POST", "/api/open", {"render": "../.."}, 404),
        ]:
            with self.subTest(path=path, body=body):
                self.assertTrue(self.json(method, path, body, status)["error"])
        self.assertEqual(self.request("PUT", "/api/check")[0].status, 501)

    def test_languages(self):
        en, zh = (self.json("GET", "/api/state", headers={"X-Maestro-Lang": x}) for x in ("en", "zh-CN"))
        self.assertEqual([e["label"] for e in en["emotions"]][1], "heroic")
        self.assertEqual([e["label"] for e in zh["emotions"]][1], "英雄")

    def test_render_play_and_download(self):
        job = self.wait(self.json("POST", "/api/render", {"score": score(), "seed": 5, "takes": 1}))
        self.assertEqual((job["state"], job["progress"]), ("done", 1.0), job)
        rid = job["result"]["render"]
        self.assertIn(rid, [r["id"] for r in self.json("GET", "/api/renders")["renders"]])
        one = self.json("GET", "/api/renders/" + rid)
        take = one["render"]["takes"][0]
        self.assertEqual((take["seed"], len(take["bar_times"]), one["score"]["title"]), (5, 3, "Test & Piece"))
        base = f"/files/{rid}/"
        res, data = self.request("GET", base + take["mix"])
        self.assertEqual((res.status, res.headers["Content-Type"], data[:4]), (200, "audio/wav", b"RIFF"))
        res, part = self.request("GET", base + take["mix"], headers={"Range": "bytes=100-199"})
        self.assertEqual((res.status, part), (206, data[100:200]))
        self.assertEqual(res.headers["Content-Range"], f"bytes 100-199/{len(data)}")
        self.assertEqual(self.request("GET", base + take["mix"], headers={"Range": "bytes=-10"})[1], data[-10:])
        self.assertEqual(self.request("GET", base + take["mix"], headers={"Range": f"bytes={len(data)}-"})[0].status, 416)
        res, xml = self.request("GET", base + "score.musicxml?download")
        self.assertIn("attachment", res.headers["Content-Disposition"])
        self.assertTrue(xml.startswith(b"<?xml"))
        secret = os.path.join(api.output_root(), "secret.txt")
        with open(secret, "w") as f:
            f.write("x")
        for path in (f"/files/{rid}/../secret.txt", f"/files/{rid}/%2e%2e%2fsecret.txt", "/files/../secret.txt", "/files/secret.txt",
                     f"/files/{rid}//etc/passwd", f"/files/{rid}/..%5csecret.txt", "/files/%2e%2e/%2e%2e"):
            self.assertEqual(self.request("GET", path)[0].status, 404, path)

    def test_open_folder(self):
        opened = []
        original, server.open_folder = server.open_folder, opened.append
        try:
            self.json("POST", "/api/open", {})
        finally:
            server.open_folder = original
        self.assertEqual(opened, [api.output_root()])

    def test_cancel_and_one_at_a_time(self):
        before = api.list_renders()
        job = self.json("POST", "/api/render", {"score": one_track("(C4/s D4 E4 F4)x400")})
        self.json("POST", "/api/render", {"score": score()}, 409)
        self.json("POST", f"/api/jobs/{job['id']}/cancel", {})
        self.assertEqual(self.wait(job)["state"], "cancelled")
        self.assertEqual(api.list_renders(), before)
        self.assertEqual([f for f in os.listdir(api.output_root()) if f.startswith(".maestro")] if before else [], [])

    def test_unused_background_app_stops(self):
        app, limit = server.create(0, background=True), server.IDLE_SECONDS
        try:
            server.IDLE_SECONDS = 0.3
            started = time.monotonic()
            threading.Thread(target=app.watch_idle, args=(0.05,), daemon=True).start()
            app.serve_forever(poll_interval=0.05)          # returns when the app stops itself
            self.assertGreaterEqual(time.monotonic() - started, 0.25)
        finally:
            server.IDLE_SECONDS = limit
            app.server_close()

    def test_port_fallback(self):
        second = server.create(self.app.port)
        self.assertNotEqual(second.port, self.app.port)
        second.server_close()
