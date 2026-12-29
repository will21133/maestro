"""Maestro as an MCP server: JSON-RPC 2.0 over stdin and stdout, no dependencies.

    maestro mcp                # after installation
    python3 -m maestro mcp     # from the source code

Standard output carries protocol messages only. All logs go to standard error.
"""
from __future__ import annotations

import json
import os
import queue
import sys
import threading
import traceback

from . import __version__, api, sources
from .i18n import T
from .paths import output_root, resource, samples_dir
from .theory import INSTRUMENTS

PROTOCOLS = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]


def instructions():
    return T(
        "Maestro performs a JSON score like a human ensemble and exports WAV, stems, MIDI and MusicXML sheet music. "
        "Before writing the first score, call get_guide for the notation rules and get_example_score for a complete "
        "example. Then: write the score, call check_score until it reports no problems, call render_score, and tell "
        "the user where the files are. download_samples downloads 32 MB to about 1 GB: name the library, its size and "
        "licence and get the user's agreement first.",
        "Maestro 把 JSON 乐谱演奏成带情感、像真人的音乐，并导出 WAV、分轨、MIDI 和 MusicXML 五线谱。"
        "第一次写谱前先调用 get_guide 读规则，再调用 get_example_score 看完整示例。"
        "流程：写谱 → check_score 直到没有问题 → render_score → 告诉用户文件在哪里。"
        "download_samples 会下载 32 MB 到约 1 GB 的文件，调用前必须说明名称、大小和授权，并征得用户同意。")


def tools():
    score = {
        "description": T(
            "The score: a JSON object (preferred), the same as a JSON string, or the path of a .json file on this "
            "computer. get_guide explains the format.",
            "乐谱：JSON 对象（推荐），也可以是 JSON 字符串或本机 .json 文件的路径。格式见 get_guide。"),
        "anyOf": [{"type": "object"}, {"type": "string"}],
    }
    examples = [e["id"] for e in api.list_examples()]
    read = {"readOnlyHint": True, "openWorldHint": False}
    return [
        {"name": "get_guide", "title": T("Composition guide", "写谱指南"),
         "description": T("The complete guide to writing a score: JSON format, notation, instruments, emotions and "
                          "arranging advice. Read it once before writing a score.",
                          "完整的写谱指南：JSON 格式、音符写法、乐器、情感和编曲建议。写谱前先读一次。"),
         "inputSchema": _schema({}), "annotations": read},
        {"name": "get_example_score", "title": T("Example score", "示例乐谱"),
         "description": T("Returns a complete example score to learn the structure from. Examples: ",
                          "返回一首完整的示例乐谱，可以照着它的结构写。可选：")
         + "; ".join(f"{e['id']} ({e['description']})" for e in api.list_examples()),
         "inputSchema": _schema({"name": {"type": "string", "enum": examples, "default": "hero_theme"}}),
         "annotations": read},
        {"name": "check_score", "title": T("Check a score", "检查乐谱"),
         "description": T("Checks a score without rendering: beats per bar, instrument ranges, section lengths and "
                          "syntax. Also returns the duration and an overview of sections and instruments. If ok is "
                          "false, fix everything in problems and check again.",
                          "只检查、不渲染：每小节拍数、乐器音域、段落长度、语法，并返回时长和段落×乐器一览。"
                          "ok 为 false 时请按 problems 修改后再检查。"),
         "inputSchema": _schema({"score": score}, ["score"]), "annotations": read},
        {"name": "render_score", "title": T("Render a score", "渲染乐谱"),
         "description": T("Performs the score with a virtual ensemble and mixes it. Writes the mix and the stems as "
                          "WAV, the performance and the plain score as MIDI, and MusicXML sheet music, and returns "
                          "their absolute paths. A one-minute piece usually takes 10 to 30 seconds per take. If it "
                          "fails, nothing is written.",
                          "让虚拟乐队真人化演奏乐谱并混音。写出总混音和分轨 WAV、演奏版和原谱 MIDI、MusicXML 五线谱，"
                          "返回它们的绝对路径。一分钟的曲子每遍通常 10–30 秒。失败时不会写任何文件。"),
         "inputSchema": _schema({
             "score": score,
             "output_dir": {"type": "string", "description": T(
                 "A new or empty folder, or the folder of an earlier render to replace. Default: a new folder "
                 "<title>-<date> in the output folder (MAESTRO_OUTPUT or ~/Music/Maestro).",
                 "新的或空的文件夹，或要替换的旧渲染文件夹。默认在输出目录（MAESTRO_OUTPUT 或 ~/Music/Maestro）里新建 <曲名>-<时间>。")},
             "takes": {"type": "integer", "minimum": 1, "maximum": api.MAX_TAKES, "default": 1, "description": T(
                 "Number of performances. Each has different random details.", "录几遍，每遍的随机演奏细节不同。")},
             "seed": {"type": "integer", "minimum": 0, "description": T(
                 "Random seed. The same seed gives the same performance. Default: the seed in the score.",
                 "随机种子，相同的种子得到相同的演奏。默认用乐谱里的 seed。")},
             "stems": {"type": "boolean", "default": True, "description": T(
                 "Also write one WAV per track.", "是否导出每个轨道的 WAV。")},
             "loop": {"type": "boolean", "description": T(
                 "For music that repeats, such as background music in a game: the end leads back to the start without "
                 "a gap, a click or a lost reverb, there is no slowing down at the end, and the WAV files carry loop "
                 "points. The score should end on a harmony that leads back to its first bar. Default: \"loop\" in the "
                 "score, else false.",
                 "用于会循环播放的音乐，例如游戏背景音乐：结尾无缝接回开头，没有空隙和爆音，混响不会断，结尾不渐慢，"
                 "WAV 里带循环点。乐谱最后的和声应能自然接回第一小节。默认按乐谱里的 \"loop\"，否则为 false。")},
         }, ["score"]),
         "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False}},
        {"name": "list_renders", "title": T("Earlier renders", "以前的渲染"),
         "description": T("Lists the renders in the output folder, newest first, with title, date, duration and "
                          "folder. With id, returns all file paths of that render.",
                          "列出输出目录里的渲染结果（新的在前）：曲名、时间、时长和文件夹。传 id 则返回那一次的全部文件路径。"),
         "inputSchema": _schema({"id": {"type": "string"},
                                 "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 20}}),
         "annotations": read},
        {"name": "list_instruments", "title": T("Instruments", "乐器"),
         "description": T("Lists the instrument names with range and General MIDI program. With soundfont (a path or "
                          "library name) it lists the presets of that SoundFont instead.",
                          "列出可用乐器名（含音域、GM 音色号）。传 soundfont（路径或采样库名）则列出该音色库里的全部音色。"),
         "inputSchema": _schema({"soundfont": {"type": "string"}}), "annotations": read},
        {"name": "list_emotions", "title": T("Emotions", "情感"),
         "description": T("Lists the emotion presets and what they change: tempo, rubato, dynamics, vibrato, reverb "
                          "and more.", "列出情感预设及其演奏参数（速度、弹性速度、力度、颤音、混响等）。"),
         "inputSchema": _schema({}), "annotations": read},
        {"name": "list_sample_sources", "title": T("Sample libraries", "采样库"),
         "description": T("Lists the free libraries of real instrument samples with size, licence and web page, and "
                          "which of them are installed.", "列出可下载的免费真实乐器采样库（大小、授权、网页），以及哪些已经装好。"),
         "inputSchema": _schema({}), "annotations": read},
        {"name": "download_samples", "title": T("Download samples", "下载采样库"),
         "description": T("Downloads one sample library (32 MB to about 1 GB). First tell the user its name, size and "
                          "licence and get their agreement. Without samples Maestro uses its built-in synth.",
                          "下载一个采样库（32 MB 到约 1 GB）。调用前必须先把名称、大小、授权告诉用户并得到同意。"
                          "没有采样时会用内置合成音色。"),
         "inputSchema": _schema({
             "name": {"type": "string", "enum": list(sources.SOURCES)},
             "user_agreed": {"type": "boolean", "description": T(
                 "true only if the user has agreed to this download.", "只有用户已经同意这次下载才能写 true。")},
         }, ["name", "user_agreed"]),
         "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True}},
    ]


def _schema(properties, required=()):
    s = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        s["required"] = list(required)
    return s


class ToolError(Exception):
    """A mistake in the call. The message goes back to the model."""


TYPES = {"string": str, "integer": int, "boolean": bool, "object": dict}


def validate(args, schema):
    """Checks the arguments against the (small) schemas above."""
    if not isinstance(args, dict):
        raise ToolError(T("the arguments must be an object", "参数必须是对象"))
    props = schema["properties"]
    for k in schema.get("required", []):
        if args.get(k) is None:
            raise ToolError(T(f"the argument '{k}' is missing", f"缺少参数 '{k}'"))
    for k, v in args.items():
        if k not in props:
            known = ", ".join(props) or T("none", "无")
            raise ToolError(T(f"unknown argument '{k}'. Available: {known}", f"未知参数 '{k}'，可用：{known}"))
        if v is None:
            continue
        p = props[k]
        kinds = [o["type"] for o in p["anyOf"]] if "anyOf" in p else [p["type"]]
        if not any(isinstance(v, TYPES[t]) and not (t == "integer" and isinstance(v, bool)) for t in kinds):
            want = " / ".join(kinds)
            raise ToolError(T(f"the argument '{k}' must be of type {want}", f"参数 '{k}' 的类型必须是 {want}"))
        if "enum" in p and v not in p["enum"]:
            raise ToolError(T(f"'{k}' must be one of: {', '.join(p['enum'])}", f"'{k}' 可选：{', '.join(p['enum'])}"))
        if ("minimum" in p and v < p["minimum"]) or ("maximum" in p and v > p["maximum"]):
            lo, hi = p.get("minimum", "-"), p.get("maximum", "-")
            raise ToolError(T(f"'{k}' is out of range ({lo} to {hi})", f"'{k}' 超出范围（{lo} 到 {hi}）"))


def guide() -> str:
    with open(resource(T("AI_GUIDE.md", "AI_GUIDE.zh-CN.md")), encoding="utf-8") as f:
        return f.read()


def call_tool(name, args, progress=None, cancelled=None):
    args = {k: v for k, v in args.items() if v is not None}
    if name == "get_guide":
        return guide()
    if name == "get_example_score":
        return api.get_example(args.get("name", "hero_theme"))
    if name == "check_score":
        r = api.check(args["score"])
        r.pop("grid", None)          # the text overview says the same in fewer words
        return r
    if name == "render_score":
        r = api.render(args["score"], args.get("output_dir"), seed=args.get("seed"), takes=args.get("takes", 1),
                       stems=args.get("stems", True), loop=args.get("loop"), log=log, progress=progress, cancelled=cancelled)
        if not r["using_real_samples"]:
            r["hint"] = T("Some tracks use the built-in synth. For real instruments, ask the user and then call "
                          "download_samples with name 'generaluser' (32 MB).",
                          "有轨道用的是内置合成音色。征得用户同意后调用 download_samples，name 写 'generaluser'（32 MB），可换成真实乐器。")
        return r
    if name == "list_renders":
        if "id" in args:
            m = api.get_render(args["id"])
            if not m:
                raise ToolError(T(f"there is no render '{args['id']}' in {output_root()}",
                                  f"{output_root()} 里没有渲染 '{args['id']}'"))
            return api._result(os.path.join(output_root(), args["id"]), m)
        return {"output_folder": output_root(), "renders": api.list_renders(args.get("limit", 20))}
    if name == "list_instruments":
        if args.get("soundfont"):
            from .sf2 import SoundFont
            path = sources.find_library(args["soundfont"])
            if not path:
                raise ToolError(T(f"SoundFont not found: {args['soundfont']}", f"找不到 SoundFont：{args['soundfont']}"))
            return [{"bank": b, "program": p, "name": n} for b, p, n in SoundFont.open(path).list_presets()]
        return {k: {"family": v["family"], "gm_program": v["program"], "range": f"{v['range'][0]}–{v['range'][1]}"}
                for k, v in INSTRUMENTS.items()}
    if name == "list_emotions":
        return api.emotions()
    if name == "list_sample_sources":
        return {"samples_folder": samples_dir(), "sources": sources.describe()}
    if name == "download_samples":
        if not args["user_agreed"]:
            raise ToolError(T("ask the user first, then call this again with user_agreed = true",
                              "请先征得用户同意，再用 user_agreed = true 调用"))
        return {"installed_to": sources.fetch(args["name"], log=log, progress=progress, cancelled=cancelled)}
    raise ToolError(name)


# ---------------------------------------------------------------- protocol
def log(*a):
    print(*a, file=sys.stderr, flush=True)


class RpcError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Server:
    """Reads requests in one thread and runs tool calls in another, so pings and cancellation always work."""

    def __init__(self, stdin, stdout):
        self.stdin, self.stdout = stdin, stdout
        self.lock = threading.Lock()
        self.jobs = queue.Queue()
        self.running = {}          # request id -> Event that cancels it

    def send(self, obj):
        text = json.dumps(obj, ensure_ascii=True) + "\n"
        with self.lock:
            try:
                self.stdout.write(text)
                self.stdout.flush()
            except (OSError, ValueError):       # the client has gone away
                for event in list(self.running.values()):
                    event.set()

    def reply(self, mid, result=None, error=None):
        msg = {"jsonrpc": "2.0", "id": mid}
        msg.update({"error": error} if error else {"result": result})
        self.send(msg)

    def serve(self):
        worker = threading.Thread(target=self._work, daemon=True)
        worker.start()
        log(T(f"Maestro MCP server {__version__} is ready. Output: {output_root()}  Samples: {samples_dir()}",
              f"Maestro MCP 服务器 {__version__} 已就绪。输出：{output_root()}  采样：{samples_dir()}"))
        for line in self.stdin:
            if line.strip():
                self._read(line)
        self.jobs.put(None)          # finish what was asked, then stop
        worker.join()
        return 0

    def _read(self, line):
        try:
            msg = json.loads(line)
        except (ValueError, RecursionError):
            return self.reply(None, error={"code": -32700, "message": "Parse error"})
        for m in msg if isinstance(msg, list) and msg else [msg]:
            self._dispatch(m)

    def _dispatch(self, msg):
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return self.reply(None, error={"code": -32600, "message": "Invalid Request"})
        method, mid = msg.get("method"), msg.get("id")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}
        if method is None:           # a response; this server sends no requests
            return None
        if mid is None:
            if method == "notifications/cancelled":
                event = self.running.get(repr(params.get("requestId")))
                if event:
                    event.set()
            return None
        try:
            if method == "tools/call":
                known = {t["name"]: t for t in tools()}
                if params.get("name") not in known:
                    raise RpcError(-32602, f"Unknown tool: {params.get('name')}. Available: {', '.join(known)}")
                event = self.running[repr(mid)] = threading.Event()
                self.jobs.put((mid, params, known[params["name"]]["inputSchema"], event))
                return None
            return self.reply(mid, self._handle(method, params))
        except RpcError as e:
            return self.reply(mid, error={"code": e.code, "message": str(e)})
        except Exception as e:
            log(traceback.format_exc())
            return self.reply(mid, error={"code": -32603, "message": f"Internal error: {e}"})

    @staticmethod
    def _handle(method, params):
        if method == "initialize":
            want = params.get("protocolVersion")
            return {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "maestro", "title": "Maestro", "version": __version__},
                    "instructions": instructions()}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": tools()}
        raise RpcError(-32601, f"Method not found: {method}")

    def _work(self):
        while True:
            job = self.jobs.get()
            if job is None:
                return
            mid, params, schema, event = job
            token = (params.get("_meta") or {}).get("progressToken") if isinstance(params.get("_meta"), dict) else None
            last = [-1]

            def progress(f):
                percent = int(f * 100)
                if token is not None and percent > last[0]:
                    last[0] = percent
                    self.send({"jsonrpc": "2.0", "method": "notifications/progress",
                               "params": {"progressToken": token, "progress": percent, "total": 100}})
            try:
                if event.is_set():
                    continue
                args = params.get("arguments")
                args = {} if args is None else args
                validate(args, schema)
                res = call_tool(params["name"], args, progress, event.is_set)
                text = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False, indent=1)
                result = {"content": [{"type": "text", "text": text}], "isError": False}
            except Exception as e:       # errors go back to the model as a result, so that it can correct them
                expected = (ToolError, ValueError, api.RenderError, api.Cancelled, sources.DownloadError)
                if not isinstance(e, expected):
                    log(traceback.format_exc())
                    e = f"{type(e).__name__}: {e}"
                result = {"content": [{"type": "text", "text": str(e) or "cancelled"}], "isError": True}
            finally:
                self.running.pop(repr(mid), None)
            if not event.is_set():       # a cancelled request gets no answer
                self.reply(mid, result)


def serve():
    for stream, options in ((sys.stdin, {"errors": "replace"}), (sys.stdout, {"newline": "\n"}), (sys.stderr, {})):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", **options)
    out, sys.stdout = sys.stdout, sys.stderr       # nothing else may write into the protocol
    try:
        return Server(sys.stdin, out).serve()
    except KeyboardInterrupt:
        return 130
    finally:
        sys.stdout = out


if __name__ == "__main__":
    sys.exit(serve())
