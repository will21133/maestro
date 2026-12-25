import json
import os
import subprocess
import sys
import tempfile
import unittest

from maestro import __version__

from . import one_track, score

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Mcp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def talk(self, *messages, lang="en"):
        """Starts the server as a client does, sends all messages and returns (replies by id, all messages)."""
        lines = "".join((m if isinstance(m, str) else json.dumps({"jsonrpc": "2.0", **m})) + "\n" for m in messages)
        env = dict(os.environ, MAESTRO_LANG=lang, MAESTRO_OUTPUT=os.path.join(self.tmp.name, "output"), PYTHONPATH=ROOT)
        p = subprocess.run([sys.executable, "-m", "maestro", "mcp"], input=lines.encode(), capture_output=True, env=env,
                           cwd=self.tmp.name, timeout=300)
        self.assertEqual(p.returncode, 0, p.stderr.decode())
        out = [json.loads(line) for line in p.stdout.decode().splitlines()]
        return {m["id"]: m for m in out if "id" in m}, out

    def call(self, name, args=None, **kw):
        r = self.talk({"id": 1, "method": "tools/call", "params": {"name": name, "arguments": args or {}}}, **kw)[0][1]
        return r["result"]["isError"], r["result"]["content"][0]["text"]

    def test_protocol(self):
        init = {"clientInfo": {"name": "t", "version": "1"}, "capabilities": {}}
        r, out = self.talk(
            {"id": 1, "method": "initialize", "params": dict(init, protocolVersion="2025-06-18")},
            {"id": 2, "method": "initialize", "params": dict(init, protocolVersion="1999-01-01")},
            {"method": "notifications/initialized"}, {"id": "x", "method": "ping"}, {"id": 3, "method": "tools/list"},
            {"id": 4, "method": "no/such"}, {"id": 5, "method": "tools/call", "params": {"name": "nothing"}},
            "this is not json", '"text"', '{"id": 9, "method": "ping"}')
        self.assertEqual(r[1]["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(r[2]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(r[1]["result"]["serverInfo"]["version"], __version__)
        self.assertEqual(r["x"]["result"], {})
        self.assertEqual((r[4]["error"]["code"], r[5]["error"]["code"]), (-32601, -32602))
        self.assertEqual([m["error"]["code"] for m in out if m.get("id", 0) is None], [-32700, -32600, -32600])
        for t in r[3]["result"]["tools"]:
            self.assertTrue(t["description"].isascii(), t["name"])
            self.assertEqual(t["inputSchema"]["type"], "object")

    def test_chinese(self):
        r = self.talk({"id": 1, "method": "tools/list"}, lang="zh")[0][1]
        self.assertIn("写谱指南", json.dumps(r, ensure_ascii=False))
        self.assertIn("乐谱", self.call("get_guide", lang="zh")[1])
        self.assertIn("看不懂的音高", self.call("check_score", {"score": one_track("H4/q")}, lang="zh")[1])

    def test_wrong_arguments(self):
        s = score()
        for name, args, expected in [
            ("check_score", {}, "'score' is missing"), ("check_score", {"score": 5}, "type"), ("check_score", [1], "object"),
            ("check_score", {"score": s, "foo": 1}, "unknown argument 'foo'"), ("render_score", {"score": s, "takes": 99}, "range"),
            ("render_score", {"score": s, "takes": True}, "type"), ("render_score", {"score": s, "seed": "a"}, "type"),
            ("render_score", {"score": one_track("H4/q")}, "unknown pitch"), ("render_score", {"score": "/no/file.json"}, "file not found"),
            ("render_score", {"score": s, "output_dir": ROOT}, "other files"),
            ("get_example_score", {"name": "x"}, "must be one of"), ("list_renders", {"id": "../.."}, "no render"),
            ("list_instruments", {"soundfont": "x"}, "not found"), ("download_samples", {"name": "generaluser"}, "missing"),
            ("download_samples", {"name": "generaluser", "user_agreed": False}, "ask the user"),
        ]:
            with self.subTest(name=name, expected=expected):
                error, text = self.call(name, args)
                self.assertTrue(error)
                self.assertIn(expected, text)
                self.assertNotIn("Traceback", text)
        self.assertEqual(os.listdir(self.tmp.name), [])          # nothing was written

    def test_compose_and_render(self):
        s = score()
        r, out = self.talk(
            {"id": 1, "method": "tools/call", "params": {"name": "get_guide"}},
            {"id": 2, "method": "tools/call", "params": {"name": "get_example_score", "arguments": {"name": "iron_tide"}}},
            {"id": 3, "method": "tools/call", "params": {"name": "check_score", "arguments": {"score": json.dumps(s)}}},
            {"id": 4, "method": "tools/call", "params": {"name": "render_score", "arguments": {"score": s},
                                                         "_meta": {"progressToken": "p"}}},
            {"id": 5, "method": "tools/call", "params": {"name": "list_renders"}})
        texts = {i: r[i]["result"]["content"][0]["text"] for i in range(1, 6)}
        self.assertIn("render_score", texts[1])
        self.assertEqual(json.loads(texts[2])["title"], "Iron Tide")
        self.assertTrue(json.loads(texts[3])["ok"])
        result = json.loads(texts[4])
        take = result["takes"][0]
        for path in [result["score_musicxml"], result["score_midi"], take["mix_wav"], take["performance_midi"], *take["stems"].values()]:
            self.assertTrue(os.path.isabs(path) and os.path.getsize(path) > 100, path)
        self.assertEqual(json.loads(texts[5])["renders"][0]["output_dir"], result["output_dir"])
        steps = [m["params"]["progress"] for m in out if m.get("method") == "notifications/progress"]
        self.assertEqual(steps, sorted(set(steps)))
        self.assertGreater(len(steps), 3)

    def test_cancel(self):
        long = one_track("(C4/s D4 E4 F4)x400")
        r, _ = self.talk({"id": 1, "method": "tools/call", "params": {"name": "render_score", "arguments": {"score": long}}},
                         {"method": "notifications/cancelled", "params": {"requestId": 1}}, {"id": 2, "method": "ping"})
        self.assertEqual(list(r), [2])
        self.assertEqual(os.listdir(self.tmp.name), [])
