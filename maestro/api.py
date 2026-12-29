"""The functions behind the command line, the MCP server and the app. They return plain dicts."""
from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import time

from . import __version__, emotion, export, notation, perform
from .i18n import T
from .notation import ParseError
from .paths import output_root, resource
from .render import PRE, SR, Cancelled, render_mix
from .theory import parse_pitch
from .wavlib import write_wav

MANIFEST = "render.json"       # marks a folder as a Maestro render and lists its files
MAX_TAKES = 8
MAX_SECONDS = 30 * 60

__all__ = ["check", "render", "list_renders", "get_render", "list_examples", "get_example", "ParseError", "Cancelled",
           "RenderError"]


class RenderError(Exception):
    """The render was refused or failed. The message says why."""


# ---------------------------------------------------------------- examples
def list_examples() -> list:
    """The bundled scores, simplest first. Each has a title and a short description in both languages."""
    with open(resource("examples", "index.json"), encoding="utf-8") as f:
        index = json.load(f)
    return [{"id": e["id"], "title": e["title"], "description": T(e["en"], e["zh"])} for e in index]


def get_example(name) -> dict:
    ids = [e["id"] for e in list_examples()]
    if name not in ids:
        raise ParseError(T(f"there is no example '{name}'. Available: {', '.join(ids)}",
                           f"没有示例 '{name}'，可选：{', '.join(ids)}"))
    with open(resource("examples", name + ".json"), encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------- check
def _problems(sc) -> list:
    problems = list(sc.warnings)
    for t in sc.tracks:
        if not t.notes:
            problems.append(T(f"[{t.name}] has no notes", f"[{t.name}] 没有任何音符"))
        if t.is_drums:
            continue
        lo, hi = (parse_pitch(x).midi for x in t.info["range"])
        bad = {p.midi: p.name() for n in t.notes for p in n.pitches if not lo <= p.midi <= hi}
        if bad:
            names = ", ".join(bad[k] for k in sorted(bad)[:8])
            problems.append(T(
                f"[{t.name}] outside the range of {t.instrument} ({t.info['range'][0]} to {t.info['range'][1]}): {names}",
                f"[{t.name}] 超出 {t.instrument} 音域 {t.info['range'][0]}–{t.info['range'][1]}：{names}"))
    return problems


def check(score) -> dict:
    """Never raises for a wrong score: {"ok": False, "fatal": True, "problems": [...]}."""
    try:
        sc = notation.load_score(score)
        _, _, rep = perform.perform(sc)
        if rep["duration_s"] > MAX_SECONDS:
            raise ParseError(_too_long(rep["duration_s"]))
    except (ValueError, OSError) as e:
        return {"ok": False, "fatal": True, "problems": [str(e)]}
    problems = _problems(sc)
    bpb = sc.beats_per_bar
    return {
        "ok": not problems,
        "fatal": False,
        "problems": problems,
        "title": sc.title,
        "key": sc.key,
        "tempo": sc.tempo,
        "seed": sc.seed,
        "time_signature": f"{sc.time_sig[0]}/{sc.time_sig[1]}",
        "duration_s": rep["duration_s"],
        "tempo_range_bpm": rep["tempo_range_bpm"],
        "sections": [{"name": s.name, "bars": int(round((s.end - s.start) / bpb)), "emotion": s.emotion.get("_name"),
                      "dynamic": s.dynamic, "tempo": s.tempo} for s in sc.sections],
        "tracks": {t.name: {"instrument": t.instrument, "family": t.info["family"],
                            "notes": sum(len(n.pitches) for n in t.notes)} for t in sc.tracks},
        "overview": export.text_overview(sc),
        "grid": export.grid(sc),
    }


def _too_long(seconds):
    return T(f"the piece is {seconds / 60:.0f} minutes long, the limit is {MAX_SECONDS // 60}",
             f"曲子长 {seconds / 60:.0f} 分钟，上限 {MAX_SECONDS // 60} 分钟")


# ---------------------------------------------------------------- render
def safe_name(title) -> str:
    return re.sub(r"[^\w\-]+", "_", str(title), flags=re.UNICODE).strip("_")[:60] or "untitled"


def default_output(title) -> str:
    """A new folder in the output folder: <title>-<date>-<time>."""
    base = os.path.join(output_root(), f"{safe_name(title)}-{time.strftime('%Y%m%d-%H%M%S')}")
    out, n = base, 2
    while os.path.exists(out):
        out, n = f"{base}-{n}", n + 1
    return out


def _write_json(path, data):
    with open(path, "w", encoding="utf-8", errors="backslashreplace") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _listing(folder):
    return sorted(os.path.relpath(os.path.join(root, fn), folder).replace(os.sep, "/")
                  for root, _, files in os.walk(folder) for fn in files)


def _check_target(out):
    """A render may go into a new or empty folder, or replace an earlier render, but not touch other files."""
    if os.path.exists(out) and not os.path.isdir(out):
        raise RenderError(T(f"the output path is a file: {out}", f"输出路径是一个文件：{out}"))
    if os.path.isdir(out) and any(not fn.startswith(".") for fn in os.listdir(out)):
        old = os.path.exists(os.path.join(out, MANIFEST)) or (
            os.path.exists(os.path.join(out, "score.json")) and os.path.exists(os.path.join(out, "score.musicxml")))
        if not old:
            raise RenderError(T(f"the output folder contains other files: {out}. Choose a new or empty folder.",
                                f"输出文件夹里有别的文件：{out}。请换一个新的或空的文件夹。"))


def _publish(work, out):
    """Moves the finished render into place."""
    if not os.path.isdir(out):
        for attempt in range(10):
            try:
                return os.replace(work, out)
            except PermissionError:        # on Windows a virus scanner may still be reading the new files
                if attempt == 9:
                    raise
                time.sleep(0.3)
    old = _read_manifest(out)
    for rel in (old or {}).get("files", []):          # only files that Maestro wrote itself
        path = os.path.join(out, *rel.split("/"))
        if os.path.realpath(path).startswith(os.path.realpath(out) + os.sep) and os.path.isfile(path):
            os.remove(path)
    for rel in _listing(work):
        dest = os.path.join(out, *rel.split("/"))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        os.replace(os.path.join(work, *rel.split("/")), dest)
    for root, _, _ in list(os.walk(out, topdown=False)):
        if root != out and not os.listdir(root):
            os.rmdir(root)


def render(score, out_dir: str | None = None, seed: int | None = None, takes: int = 1, soundfont: str | None = None,
           stems: bool = True, log=print, progress=None, cancelled=None, loop: bool | None = None) -> dict:
    """Performs and mixes a score. The folder appears only when everything has been written.
    With loop (default: what the score says), the piece can be repeated without a gap or a click."""
    progress = progress or (lambda f: None)
    sc = notation.load_score(score)
    if isinstance(takes, bool) or not isinstance(takes, int) or not 1 <= takes <= MAX_TAKES:
        raise RenderError(T(f"'takes' must be a whole number from 1 to {MAX_TAKES}", f"'takes' 必须是 1 到 {MAX_TAKES} 的整数"))
    if loop is None:
        loop = sc.raw.get("loop") is True
    if seed is None:
        seed = sc.seed
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed <= 2 ** 53:
        raise RenderError(T("'seed' must be a whole number, 0 or larger", "'seed' 必须是不小于 0 的整数"))
    if soundfont:
        from .sources import find_library
        found = find_library(soundfont)
        if not found:
            raise RenderError(T(f"SoundFont not found: {soundfont}", f"找不到 SoundFont：{soundfont}"))
        soundfont = found
    seconds = perform.perform(sc, seed, loop)[2]["duration_s"]
    if seconds > MAX_SECONDS:
        raise RenderError(_too_long(seconds))
    out = os.path.abspath(os.path.expanduser(out_dir)) if out_dir else default_output(sc.title)
    _check_target(out)

    parent = os.path.dirname(out)
    top = parent                       # the first folder that we have to create, to clean up after a failure
    while not os.path.isdir(os.path.dirname(top)) and os.path.dirname(top) != top:
        top = os.path.dirname(top)
    created = not os.path.isdir(parent)
    try:
        os.makedirs(parent, exist_ok=True)
        work = tempfile.mkdtemp(prefix=".maestro-", dir=parent)
    except OSError as e:
        raise RenderError(T(f"cannot write to {parent}: {e.strerror}", f"无法写入 {parent}：{e.strerror}")) from None
    try:
        os.chmod(work, 0o755)
        manifest = _render_into(sc, work, seed, takes, soundfont, stems, log, progress, cancelled, loop)
        _publish(work, out)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        if created:
            _remove_empty(top)
        raise
    shutil.rmtree(work, ignore_errors=True)
    progress(1.0)
    log(T(f"Done: {out}", f"完成：{out}"))
    return _result(out, manifest, sc)


def _remove_empty(folder):
    for root, _, _ in list(os.walk(folder, topdown=False)):
        try:
            os.rmdir(root)
        except OSError:
            pass


def _render_into(sc, work, seed, takes, soundfont, stems, log, progress, cancelled, loop=False):
    _write_json(os.path.join(work, "score.json"), sc.raw)
    export.write_score_midi(sc, os.path.join(work, "score.mid"))
    export.write_musicxml(sc, os.path.join(work, "score.musicxml"))
    with open(os.path.join(work, "overview.txt"), "w", encoding="utf-8") as f:
        f.write(export.text_overview(sc) + "\n")
    bpb, entries = sc.beats_per_bar, []
    for i in range(takes):
        sub = f"take{i + 1}/" if takes > 1 else ""
        folder = os.path.join(work, sub)
        os.makedirs(folder, exist_ok=True)
        t0 = time.time()
        log(T(f"Take {i + 1} of {takes}, seed {seed + i}", f"第 {i + 1} 遍，共 {takes} 遍，随机种子 {seed + i}"))
        tmap, perf, rep = perform.perform(sc, seed + i, loop)
        mix, info = render_mix(sc, perf, tmap, stems_dir=os.path.join(folder, "stems") if stems else None,
                               soundfont=soundfont, seed=seed + i, log=log, cancelled=cancelled, loop=loop,
                               progress=lambda f, i=i: progress((i + f) / takes))
        write_wav(os.path.join(folder, "mix.wav"), mix, SR, loop)
        export.write_performance_midi(sc, perf, os.path.join(folder, "performance.mid"))
        stem_files = info.pop("stem_files")
        rep.update(info, render_seconds=round(time.time() - t0, 1), engine=__version__)
        _write_json(os.path.join(folder, "report.json"), rep)
        n_bars = int(round(sc.total_beats / bpb))
        entries.append({
            "seed": seed + i, "mix": sub + "mix.wav", "performance_midi": sub + "performance.mid",
            "report": sub + "report.json", "stems": {k: sub + "stems/" + v for k, v in stem_files.items()},
            "duration_s": rep["duration_s"], "audio_s": round(mix.shape[1] / SR, 3),
            "loop": bool(loop), "loudness_lufs": rep["loudness_lufs"], "peak_dbfs": rep["peak_dbfs"],
            "sound_sources": rep["sound_sources"], "using_real_samples": rep["using_real_samples"],
            "bar_times": [round((0 if loop else PRE) + float(tmap.time(b * bpb)), 3) for b in range(n_bars + 1)],
        })
    manifest = {"maestro": __version__, "title": sc.title, "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "score": "score.json", "musicxml": "score.musicxml", "score_midi": "score.mid", "takes": entries}
    manifest["files"] = _listing(work) + [MANIFEST]
    _write_json(os.path.join(work, MANIFEST), manifest)
    return manifest


def _result(out, m, sc=None):
    """The manifest with absolute paths, as MCP clients and scripts need it."""
    def full(rel):
        return os.path.join(out, *rel.split("/"))
    r = {"output_dir": out, "title": m["title"], "created": m["created"],
         "score_json": full(m["score"]), "score_musicxml": full(m["musicxml"]), "score_midi": full(m["score_midi"]),
         "using_real_samples": all(t["using_real_samples"] for t in m["takes"]),
         "takes": [{"seed": t["seed"], "mix_wav": full(t["mix"]), "performance_midi": full(t["performance_midi"]),
                    "stems": {k: full(v) for k, v in t["stems"].items()}, "duration_s": t["duration_s"], "loop": t.get("loop", False),
                    "loudness_lufs": t["loudness_lufs"], "sound_sources": t["sound_sources"]} for t in m["takes"]]}
    if sc is not None:
        r["warnings"] = sc.warnings
    return r


# ---------------------------------------------------------------- earlier renders
def _read_manifest(folder):
    try:
        with open(os.path.join(folder, MANIFEST), encoding="utf-8") as f:
            m = json.load(f)
        assert isinstance(m["title"], str) and isinstance(m["files"], list) and m["takes"]
        return m
    except (OSError, ValueError, KeyError, TypeError, AssertionError):
        return None


def list_renders(limit=50) -> list:
    """Renders in the output folder, newest first."""
    root = output_root()
    try:
        names = [e.name for e in os.scandir(root) if e.is_dir() and not e.name.startswith(".")]
    except OSError:
        return []
    out = []
    for name in names:
        m = _read_manifest(os.path.join(root, name))
        if m:
            out.append({"id": name, "output_dir": os.path.join(root, name), "title": m["title"],
                        "created": m["created"], "takes": len(m["takes"]), "duration_s": m["takes"][0]["duration_s"],
                        "seeds": [t["seed"] for t in m["takes"]]})
    out.sort(key=lambda r: (r["created"], r["id"]), reverse=True)
    return out[:limit]


def get_render(render_id):
    """The manifest of one render in the output folder, or None."""
    if not isinstance(render_id, str) or not render_id or render_id != os.path.basename(render_id) \
            or render_id.startswith(".") or "\\" in render_id:
        return None
    return _read_manifest(os.path.join(output_root(), render_id))


def emotions() -> dict:
    return {"presets": emotion.PRESETS, "defaults": emotion.BASE,
            "usage": T('"emotion": "sad", or {"preset": "sad", "intensity": 0.6, "rubato": 0.4}',
                       '"emotion": "sad"，或 {"preset": "sad", "intensity": 0.6, "rubato": 0.4}')}
