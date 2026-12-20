"""命令行和 MCP 服务器共用的接口。所有函数都返回普通 dict，日志走 log 回调。"""
from __future__ import annotations

import json
import os
import time

from . import export, notation, perform
from .theory import parse_pitch


def _load(score):
    """score 可以是 dict、JSON 字符串或文件路径。"""
    if isinstance(score, str) and score.lstrip().startswith("{"):
        score = json.loads(score)
    return notation.load_score(score)


def check(score) -> dict:
    try:
        sc = _load(score)
    except (notation.ParseError, ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
        return {"ok": False, "fatal": True, "problems": [f"乐谱有错：{e}"]}
    problems = list(sc.warnings)
    for t in sc.tracks:
        if not t.notes:
            problems.append(f"[{t.name}] 没有任何音符")
        if t.is_drums:
            continue
        lo, hi = (parse_pitch(x).midi for x in t.info["range"])
        bad = sorted({p.name() for n in t.notes for p in n.pitches if not lo <= p.midi <= hi})
        if bad:
            problems.append(f"[{t.name}] 超出 {t.instrument} 音域 {t.info['range'][0]}–{t.info['range'][1]}："
                            f"{', '.join(bad[:8])}")
    _, _, rep = perform.perform(sc)
    return {
        "ok": not problems,
        "problems": problems,
        "duration_s": rep["duration_s"],
        "tempo_range_bpm": rep["tempo_range_bpm"],
        "sections": [dict(name=s.name, bars=(s.end - s.start) / sc.beats_per_bar,
                          emotion=s.emotion.get("_name")) for s in sc.sections],
        "tracks": {t.name: {"instrument": t.instrument, "notes": len(t.notes)} for t in sc.tracks},
        "overview": export.text_overview(sc),
    }


def render(score, out_dir: str, seed: int | None = None, takes: int = 1, soundfont: str | None = None,
           stems: bool = True, log=print) -> dict:
    from .render import render_mix
    from .wavlib import write_wav

    sc = _load(score)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "score.json"), "w", encoding="utf-8") as f:
        json.dump(sc.raw, f, ensure_ascii=False, indent=2)
    first = seed if seed is not None else sc.seed
    seeds = [first + k for k in range(max(1, int(takes)))]
    result = {"output_dir": os.path.abspath(out_dir), "warnings": sc.warnings, "takes": [],
              "score_musicxml": os.path.abspath(os.path.join(out_dir, "score.musicxml")),
              "score_midi": os.path.abspath(os.path.join(out_dir, "score.mid"))}
    export.write_score_midi(sc, os.path.join(out_dir, "score.mid"))
    export.write_musicxml(sc, os.path.join(out_dir, "score.musicxml"))
    with open(os.path.join(out_dir, "overview.txt"), "w", encoding="utf-8") as f:
        f.write(export.text_overview(sc) + "\n")

    for i, sd in enumerate(seeds):
        out = out_dir if len(seeds) == 1 else os.path.join(out_dir, f"take{i + 1}")
        os.makedirs(out, exist_ok=True)
        t0 = time.time()
        log(f"▶ 演奏 take {i + 1}（随机种子 {sd}）")
        tmap, perf, rep = perform.perform(sc, sd)
        mix, backends = render_mix(sc, perf, tmap, out_dir=out, soundfont=soundfont, stems=stems,
                                   seed=sd, log=log)
        write_wav(os.path.join(out, "mix.wav"), mix, 44100)
        export.write_performance_midi(sc, perf, os.path.join(out, "performance.mid"))
        rep["sound_sources"] = backends
        rep["render_seconds"] = round(time.time() - t0, 1)
        with open(os.path.join(out, "report.json"), "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        log(f"  ✓ {out}/mix.wav （{rep['duration_s']} 秒，用时 {rep['render_seconds']} 秒）")
        result["takes"].append({
            "seed": sd, "mix_wav": os.path.abspath(os.path.join(out, "mix.wav")),
            "performance_midi": os.path.abspath(os.path.join(out, "performance.mid")),
            "stems_dir": os.path.abspath(os.path.join(out, "stems")) if stems else None,
            "duration_s": rep["duration_s"], "sound_sources": backends,
        })
    result["using_real_samples"] = any(not v.startswith("内置合成")
                                       for t in result["takes"] for v in t["sound_sources"].values())
    return result
