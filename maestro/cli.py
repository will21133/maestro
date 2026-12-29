"""Command line: maestro <command>. Without a command the packaged programs open the app."""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__, api, emotion, sources
from .i18n import T
from .paths import FROZEN
from .theory import INSTRUMENTS


def _score_arg(value):
    """A file, or the name of a bundled example."""
    if not os.path.exists(value) and value in [e["id"] for e in api.list_examples()]:
        return api.get_example(value)
    return value


def _progress(f):
    if sys.stderr.isatty():
        sys.stderr.write(f"\r  {f * 100:3.0f}% " + ("\n" if f >= 1 else ""))
        sys.stderr.flush()


def cmd_check(args):
    r = api.check(_score_arg(args.score))
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif r["fatal"]:
        print(T("Error: ", "错误：") + r["problems"][0])
    else:
        lo, hi = r["tempo_range_bpm"]
        print(r["overview"])
        print("\n" + T(f"Duration about {r['duration_s']} s, tempo {lo} to {hi} BPM",
                       f"时长约 {r['duration_s']} 秒，速度范围 {lo}–{hi} BPM"))
        if r["problems"]:
            print("\n" + T("Problems:", "问题："))
            for p in r["problems"]:
                print("  - " + p)
        else:
            print(T("No problems found.", "没有发现问题。"))
    return 1 if r["fatal"] else (0 if r["ok"] else 2)


def cmd_render(args):
    score = _score_arg(args.score)
    stem = os.path.splitext(os.path.basename(args.score))[0]
    r = api.render(score, args.out or api.safe_name(stem) + "_out", seed=args.seed, takes=args.takes,
                   soundfont=args.soundfont, stems=not args.no_stems, loop=args.loop or None, progress=_progress)
    for w in r["warnings"]:
        print(T("Warning: ", "注意：") + w)
    for t in r["takes"]:
        print(f"{t['mix_wav']}  ({t['duration_s']} s, {t['loudness_lufs']} LUFS)")
    print(r["score_musicxml"])
    if not r["using_real_samples"]:
        print(T("Some tracks use the built-in synth. For real instruments: maestro fetch generaluser (32 MB)",
                "有轨道用的是内置合成音色。下载真实乐器采样：maestro fetch generaluser（32 MB）"))
    return 0


def cmd_instruments(args):
    if args.soundfont:
        from .sf2 import SoundFont
        path = sources.find_library(args.soundfont)
        if not path:
            raise ValueError(T(f"SoundFont not found: {args.soundfont}", f"找不到 SoundFont：{args.soundfont}"))
        for b, p, n in SoundFont.open(path).list_presets():
            print(f"bank {b:>3}  program {p:>3}  {n}")
        return 0
    for k, v in INSTRUMENTS.items():
        print(f"{k:<16} {v['family']:<14} GM {v['program']:>3}  {v['range'][0]} - {v['range'][1]}")
    return 0


def cmd_emotions(args):
    for k, v in emotion.PRESETS.items():
        print(f"{k:<11} " + (", ".join(f"{a}={b:g}" for a, b in v.items()) or T("(defaults)", "(默认)")))
    print("\n" + T('Fine tuning: {"preset": "sad", "intensity": 0.6, "rubato": 0.4}',
                   '微调写法：{"preset": "sad", "intensity": 0.6, "rubato": 0.4}'))
    return 0


def cmd_renders(args):
    for r in api.list_renders():
        print(f"{r['created']}  {r['duration_s']:>6.1f} s  {r['title']}\n  {r['output_dir']}")
    return 0


def parser():
    ap = argparse.ArgumentParser(
        prog="maestro", description=T("Game music from JSON scores: humanised performance, real samples, mix, "
                                      "stems, MIDI and sheet music.",
                                      "用 JSON 乐谱做游戏配乐：真人化演奏、真实采样、混音、分轨、MIDI 和五线谱。"))
    ap.add_argument("--version", action="version", version=f"maestro {__version__}")
    sub = ap.add_subparsers(dest="cmd", metavar="command")
    p = sub.add_parser("app", help=T("open the app in the browser", "在浏览器里打开应用"))
    p.add_argument("--port", type=int, default=5988)
    p.add_argument("--no-browser", action="store_true", help=T("only start the server", "只启动服务器"))
    p.add_argument("--background", action="store_true", help=argparse.SUPPRESS)
    sub.add_parser("quit", help=T("stop the app if it runs in the background", "停止在后台运行的应用"))
    sub.add_parser("mcp", help=T("run as an MCP server on stdin/stdout, for Claude, Cursor and other AI clients",
                                 "以 MCP 服务器方式运行（stdio），给 Claude、Cursor 等客户端用"))
    p = sub.add_parser("check", help=T("check a score: beats per bar, ranges, sections", "检查乐谱（小节拍数、音域、段落）"))
    p.add_argument("score", help=T("score file or example name", "乐谱文件或示例名"))
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("render", help=T("perform and mix a score: WAV, stems, MIDI, MusicXML",
                                        "演奏并混音，输出 WAV / 分轨 / MIDI / MusicXML"))
    p.add_argument("score", help=T("score file or example name", "乐谱文件或示例名"))
    p.add_argument("-o", "--out", help=T("output folder (default: <score>_out)", "输出文件夹（默认 <乐谱名>_out）"))
    p.add_argument("--seed", type=int, help=T("random seed", "随机种子"))
    p.add_argument("--takes", type=int, default=1, help=T("number of different performances", "录几遍（每遍随机性不同）"))
    p.add_argument("--soundfont", help=T("a .sf2 file or library name", "指定 .sf2 或采样库名"))
    p.add_argument("--loop", action="store_true", help=T("for background music that repeats: the end leads back to the start without a gap", "用作循环的背景音乐：结尾无缝接回开头"))
    p.add_argument("--no-stems", action="store_true", help=T("do not write stems", "不导出分轨"))
    sub.add_parser("renders", help=T("list earlier renders in the output folder", "列出输出目录里以前的渲染"))
    sub.add_parser("examples", help=T("list the example scores", "列出示例乐谱"))
    p = sub.add_parser("instruments", help=T("list instruments, or the presets of a SoundFont", "列出乐器，或某个音色库里的音色"))
    p.add_argument("--soundfont")
    sub.add_parser("emotions", help=T("list emotion presets", "列出情感预设"))
    sub.add_parser("sources", help=T("list free sample libraries", "列出可下载的免费采样库"))
    p = sub.add_parser("fetch", help=T("download a sample library", "下载采样库"))
    p.add_argument("name", help=", ".join(sources.SOURCES))
    sub.add_parser("connect", help=T("show the settings for AI clients", "显示 AI 客户端的配置"))
    p = sub.add_parser("selftest", help=T("check that this installation works", "检查安装是否正常"))
    p.add_argument("--log", help=argparse.SUPPRESS)
    return ap


def run(a):
    if a.cmd == "app":
        from .app.server import main as app_main
        return app_main(port=a.port, browser=not a.no_browser, background=a.background)
    if a.cmd == "quit":
        from .app.launcher import stop
        print(T("Maestro has stopped.", "Maestro 已停止。") if stop() else T("Maestro is not running.", "Maestro 没有在运行。"))
        return 0
    if a.cmd == "mcp":
        from .mcp_server import serve
        return serve()
    if a.cmd == "selftest":
        from .selftest import main as selftest
        return selftest(a.log)
    if a.cmd == "sources":
        print(sources.list_sources())
    elif a.cmd == "examples":
        for e in api.list_examples():
            print(f"{e['id']:<18} {e['description']}")
    elif a.cmd == "fetch":
        sources.fetch(a.name, progress=_progress)
    elif a.cmd == "connect":
        from .connect import info
        for c in info()["clients"]:
            print(f"{c['title']}\n  {c['help']}{'  ' + c['file'] if 'file' in c else ''}\n\n{c['text']}\n")
    else:
        return {"check": cmd_check, "render": cmd_render, "renders": cmd_renders, "instruments": cmd_instruments,
                "emotions": cmd_emotions}[a.cmd](a)
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    for stream in (sys.stdout, sys.stderr):        # Windows consoles may not be UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    argv = [a for a in argv if not a.startswith("-psn_")]        # added by old versions of macOS
    if not argv and FROZEN:
        from .app.launcher import launch
        return launch()
    ap = parser()
    a = ap.parse_args(argv)
    if not a.cmd:
        ap.print_help()
        return 0
    try:
        return run(a)
    except (ValueError, OSError, api.RenderError, sources.DownloadError) as e:
        print(T("Error: ", "错误：") + str(e), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
