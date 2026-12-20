"""Maestro MCP 服务器（stdio，JSON-RPC 2.0，零依赖）。

让任何支持 MCP 的大模型客户端（Claude Desktop、Claude Code、Cursor…）都能用 Maestro 作曲：
    maestro mcp                # pip install 之后
    python3 -m maestro mcp     # 直接从源码运行

stdout 只用来传协议消息，所有日志都写到 stderr。
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import traceback

from . import __version__, api, emotion, sources
from .theory import INSTRUMENTS

PKG = os.path.dirname(os.path.abspath(__file__))
PROTOCOLS = ["2025-06-18", "2025-03-26", "2024-11-05"]

INSTRUCTIONS = (
    "Maestro 把 JSON 乐谱演奏成带情感、像真人的音乐，并导出 WAV、分轨、MIDI 和 MusicXML 五线谱。"
    "第一次使用时先调用 get_guide 读写谱规则，再调用 get_example_score 看一首完整示例。"
    "流程：写谱 → check_score 直到没有问题 → render_score。"
    "download_samples 会下载几十到几百 MB 的文件，调用前必须先征得用户同意。"
)

SCORE_SCHEMA = {
    "description": "乐谱：JSON 对象（推荐），也可以是 JSON 字符串或服务器上的 .json 文件路径。格式见 get_guide。",
    "anyOf": [{"type": "object"}, {"type": "string"}],
}

TOOLS = [
    {
        "name": "get_guide",
        "description": "读取完整的写谱指南：JSON 乐谱格式、音符写法、乐器、情感预设、编曲建议。写谱前先读一次。",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_example_score",
        "description": "返回一首完整的示例主题曲乐谱（D 小调，24 小节，11 个声部，四段情绪），可以照着它的结构写。",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "check_score",
        "description": "检查乐谱：每小节拍数、乐器音域、段落长度、语法错误，并返回时长和段落×乐器一览。"
                       "ok 为 false 时请按 problems 修改后再检查。",
        "inputSchema": {"type": "object", "properties": {"score": SCORE_SCHEMA}, "required": ["score"]},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "render_score",
        "description": "让虚拟乐队真人化演奏乐谱并混音。输出总混音 WAV、分轨 WAV、演奏版 MIDI、原谱 MIDI、"
                       "MusicXML 五线谱。返回各文件的绝对路径。一首 1 分钟的曲子每遍大约 10–20 秒。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "score": SCORE_SCHEMA,
                "output_dir": {"type": "string",
                               "description": "输出目录。默认 $MAESTRO_OUTPUT 或 ~/Music/Maestro/<曲名>-<时间>"},
                "takes": {"type": "integer", "minimum": 1, "maximum": 5, "default": 1,
                          "description": "录几遍，每遍的随机演奏细节不同"},
                "seed": {"type": "integer", "description": "随机种子；不写就用乐谱里的 seed"},
                "stems": {"type": "boolean", "default": True, "description": "是否导出分轨"},
            },
            "required": ["score"],
        },
    },
    {
        "name": "list_instruments",
        "description": "列出可用乐器名（含音域、GM 音色号）。传 soundfont 路径则列出该音色库里的全部音色。",
        "inputSchema": {"type": "object", "properties": {"soundfont": {"type": "string"}}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "list_emotions",
        "description": "列出情感预设及其演奏参数（速度、弹性速度、力度、颤音、混响等）。",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "list_sample_sources",
        "description": "列出可下载的免费真实乐器采样库（大小、授权、来源），以及哪些已经装好。",
        "inputSchema": {"type": "object", "properties": {}},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "download_samples",
        "description": "下载一个真实乐器采样库到采样目录。文件很大（31 MB 到约 1 GB），"
                       "调用前必须先把名称、来源、大小告诉用户并得到同意。没有采样时会用内置合成音色。",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string", "enum": list(sources.SOURCES)}},
            "required": ["name"],
        },
        "annotations": {"openWorldHint": True},
    },
]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def _safe(name):
    return re.sub(r"[^\w\-]+", "_", name, flags=re.UNICODE).strip("_")[:60] or "untitled"


def _installed():
    d = sources.samples_dir()
    out = {}
    for k in sources.SOURCES:
        p = os.path.join(d, k)
        out[k] = os.path.isdir(p) and any(os.scandir(p))
    return out


def call_tool(name, args):
    if name == "get_guide":
        with open(os.path.join(PKG, "AI_GUIDE.md"), encoding="utf-8") as f:
            return f.read()
    if name == "get_example_score":
        with open(os.path.join(PKG, "examples", "hero_theme.json"), encoding="utf-8") as f:
            return f.read()
    if name == "check_score":
        return api.check(args["score"])
    if name == "render_score":
        score = args["score"]
        out = args.get("output_dir")
        if not out:
            title = "untitled"
            try:
                raw = json.loads(score) if isinstance(score, str) and score.lstrip().startswith("{") else score
                if isinstance(raw, dict):
                    title = raw.get("title", title)
            except ValueError:
                pass
            root = os.environ.get("MAESTRO_OUTPUT") or os.path.join(os.path.expanduser("~"), "Music", "Maestro")
            out = os.path.join(root, f"{_safe(title)}-{time.strftime('%Y%m%d-%H%M%S')}")
        r = api.render(score, out, seed=args.get("seed"), takes=int(args.get("takes", 1)),
                       stems=bool(args.get("stems", True)), log=log)
        if not r["using_real_samples"]:
            r["hint"] = "当前用的是内置合成音色。征得用户同意后调用 download_samples(name='generaluser')（31 MB）可换成真实乐器。"
        return r
    if name == "list_instruments":
        if args.get("soundfont"):
            from .sf2 import SoundFont
            sf = SoundFont.open(args["soundfont"])
            return [{"bank": b, "program": p, "name": n} for b, p, n in sf.list_presets()]
        return {k: {"family": v["family"], "gm_program": v["program"],
                    "range": f"{v['range'][0]}–{v['range'][1]}"} for k, v in INSTRUMENTS.items()}
    if name == "list_emotions":
        return {"presets": emotion.PRESETS, "defaults": emotion.BASE,
                "usage": '"emotion": "sad" 或 {"preset": "sad", "intensity": 0.6, "rubato": 0.4}'}
    if name == "list_sample_sources":
        inst = _installed()
        return {"samples_dir": sources.samples_dir(),
                "sources": {k: {**v, "installed": inst[k]} for k, v in sources.SOURCES.items()}}
    if name == "download_samples":
        path = sources.fetch(args["name"], log=log)
        return {"installed_to": path}
    raise KeyError(f"未知工具 {name}")


def handle(msg):
    method = msg.get("method")
    mid = msg.get("id")
    if mid is None:          # 通知（如 notifications/initialized），不回复
        return None
    if method == "initialize":
        want = (msg.get("params") or {}).get("protocolVersion")
        return {"protocolVersion": want if want in PROTOCOLS else PROTOCOLS[0],
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "maestro", "title": "Maestro 游戏配乐", "version": __version__},
                "instructions": INSTRUCTIONS}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        p = msg.get("params") or {}
        try:
            res = call_tool(p.get("name"), p.get("arguments") or {})
            text = res if isinstance(res, str) else json.dumps(res, ensure_ascii=False, indent=2)
            return {"content": [{"type": "text", "text": text}], "isError": False}
        except Exception as e:  # 工具错误要作为结果返回给模型，让它能改正
            log(traceback.format_exc())
            return {"content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}], "isError": True}
    raise LookupError(method)


def serve():
    log(f"maestro MCP 服务器 v{__version__} 已启动（采样目录 {sources.samples_dir()}）")
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            _send({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            continue
        try:
            result = handle(msg)
            if result is not None:
                _send({"jsonrpc": "2.0", "id": msg["id"], "result": result})
        except LookupError as e:
            _send({"jsonrpc": "2.0", "id": msg.get("id"),
                   "error": {"code": -32601, "message": f"Method not found: {e}"}})
        except Exception as e:
            log(traceback.format_exc())
            _send({"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32603, "message": str(e)}})
    return 0


def _send(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    sys.exit(serve())
