"""命令行入口：python3 -m maestro <命令>"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import api, emotion, sources
from .theory import INSTRUMENTS


def cmd_check(args):
    r = api.check(args.score)
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif r.get("fatal"):
        print("✗ " + r["problems"][0])
        return 1
    else:
        print(r["overview"])
        print(f"\n时长约 {r['duration_s']} 秒，速度范围 {r['tempo_range_bpm'][0]}–{r['tempo_range_bpm'][1]} BPM")
        if r["problems"]:
            print(f"\n⚠ {len(r['problems'])} 个问题：")
            for p in r["problems"]:
                print("  - " + p)
        else:
            print("\n✓ 没发现问题")
    return 1 if r.get("fatal") else (0 if r["ok"] else 2)


def cmd_render(args):
    base = args.out or os.path.splitext(os.path.basename(args.score))[0] + "_out"
    r = api.render(args.score, base, seed=args.seed, takes=args.takes, soundfont=args.soundfont,
                   stems=not args.no_stems)
    for w in r["warnings"]:
        print("⚠ " + w)
    print(f"\n谱子：{base}/score.musicxml   乐谱 MIDI：{base}/score.mid")
    if not r["using_real_samples"]:
        print("提示：现在用的是内置合成音色。运行 `python3 -m maestro fetch generaluser` 下载真实乐器采样（31 MB）后重新渲染即可。")
    return 0


def cmd_instruments(args):
    if args.soundfont:
        from .sf2 import SoundFont
        sf = SoundFont.open(args.soundfont)
        for b, p, n in sf.list_presets():
            print(f"bank {b:>3}  program {p:>3}  {n}")
        return 0
    for k, v in INSTRUMENTS.items():
        print(f"{k:<16} {v['family']:<14} GM {v['program']:>3}  音域 {v['range'][0]}–{v['range'][1]}")
    return 0


def cmd_emotions(args):
    for k, v in emotion.PRESETS.items():
        diff = ", ".join(f"{a}={b:g}" for a, b in v.items())
        print(f"{k:<11} {diff or '(默认)'}")
    print("\n参数说明见 maestro/emotion.py 顶部注释；可以写 {\"preset\": \"sad\", \"intensity\": 0.6, \"rubato\": 0.4} 微调")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="maestro", description="游戏主题曲：写谱 → 真人化演奏 → 真实采样渲染 → 混音")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check", help="检查乐谱（小节拍数、音域、段落）")
    p.add_argument("score")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("render", help="演奏并混音，输出 WAV / 分轨 / MIDI / MusicXML")
    p.add_argument("score")
    p.add_argument("-o", "--out")
    p.add_argument("--seed", type=int)
    p.add_argument("--takes", type=int, default=1, help="录几遍（每遍随机性不同）")
    p.add_argument("--soundfont", help="指定 .sf2；默认用 samples/ 里最大的那个")
    p.add_argument("--no-stems", action="store_true")
    p = sub.add_parser("instruments", help="列出乐器名；加 --soundfont 列出音色库里的音色")
    p.add_argument("--soundfont")
    sub.add_parser("emotions", help="列出情感预设")
    sub.add_parser("sources", help="列出可下载的免费真实乐器采样库")
    p = sub.add_parser("fetch", help="下载采样库到 samples/")
    p.add_argument("name")
    sub.add_parser("mcp", help="以 MCP 服务器方式运行（stdio），给 Claude / Cursor 等大模型客户端用")
    a = ap.parse_args(argv)
    if a.cmd == "mcp":
        from .mcp_server import serve
        return serve()
    if a.cmd == "check":
        return cmd_check(a)
    if a.cmd == "render":
        return cmd_render(a)
    if a.cmd == "instruments":
        return cmd_instruments(a)
    if a.cmd == "emotions":
        return cmd_emotions(a)
    if a.cmd == "sources":
        print(sources.list_sources())
        return 0
    if a.cmd == "fetch":
        sources.fetch(a.name)
        return 0


if __name__ == "__main__":
    sys.exit(main())
