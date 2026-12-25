"""Parses the text notation and assembles a whole piece.

Notes (one word per note, separated by spaces):
  D4/q          quarter note D4. Values: w whole, h half, q quarter, e eighth, s 16th, t 32nd
  A4/q.         dotted            q..  double-dotted
  E5/e3         eighth triplet    numbers work too: C4/1.5 = 1.5 beats
  [D3 F3 A3]/h  chord
  r/q           rest
  C4            no value = same value as the note before
  C4/q~ C4/e    tie (to the next note of the same pitch)
  suffixes: ' staccato  > accent  ^ marcato  - tenuto  * fermata
  |             bar line (optional; when present the checker counts the beats of every bar)
  (D3/e A3 D4 A3)x4   repeat 4 times
  !pp !p !mp !mf !f !ff  dynamics    !cresc !dim (until the next dynamic)
  !rit slow down (to the end of the section)   !atempo   !ped / !noped
Drum tracks can use drum names: kick snare hat ohat crash ride tom1 tom2 tom3 ftom clap ...
"""
from __future__ import annotations

import difflib
import json
import math
import os
import re
from dataclasses import dataclass, field

from . import emotion as emo
from .i18n import T
from .theory import (DRUMS, DUR_BASE, DYNAMICS, INSTRUMENTS, Pitch, is_key, lookup_instrument,
                     parse_key, parse_pitch)

ART_CHARS = "'>^-*~"

# Limits that keep a wrong score from filling the memory or the disk.
MAX_TRACKS = 64
MAX_NOTES = 60_000
MAX_SECTIONS = 200
MAX_BEATS = 4000
MAX_TEXT = 400_000


@dataclass
class Note:
    beat: float                 # position in the piece, in quarter notes
    dur: float                  # length in quarter notes
    pitches: list               # [Pitch]
    arts: set = field(default_factory=set)
    dyn: float = 76.0           # written dynamic as MIDI velocity
    dyn_mark: str | None = None  # dynamic mark written before this note (for the sheet music)
    pedal: bool = False
    tie_next: bool = False


@dataclass
class Track:
    name: str
    instrument: str
    info: dict
    notes: list
    volume: float = 0.8
    pan: float = 0.0
    reverb: float | None = None
    program: int | None = None
    bank: int | None = None
    soundfont: str | None = None
    sample_dir: str | None = None
    legato: bool = True
    is_drums: bool = False


@dataclass
class Section:
    name: str
    start: float
    end: float
    emotion: dict
    dynamic: str
    tempo: float
    rit: bool


@dataclass
class Score:
    title: str
    tempo: float
    beats_per_bar: float
    time_sig: tuple
    key: str
    seed: int
    sections: list
    tracks: list
    total_beats: float
    rit_marks: list            # [(start_beat, end_beat)]
    fermatas: list             # [(beat, dur)]
    warnings: list
    raw: dict


class ParseError(ValueError):
    """The score cannot be used. The message says what to change."""


# ---------------------------------------------------------------- text -> notes
def _expand_repeats(text: str) -> str:
    pat = re.compile(r"\(([^()]*)\)(?:[x\*×](\d+))?")
    for _ in range(50):
        size = sum(len(m.group(1)) * int((m.group(2) or "1")[:9]) for m in pat.finditer(text))
        if size > MAX_TEXT or len(text) > MAX_TEXT:
            raise ParseError(T("a part is too long; check the repeat counts", "这一段太长了，请检查重复次数"))
        new = pat.sub(lambda m: " " + " ".join([m.group(1)] * int(m.group(2) or 1)) + " ", text)
        if new == text:
            break
        text = new
    if "(" in text or ")" in text:
        raise ParseError(T("brackets do not match; repeats are written (…)x4", "括号没有配对，重复要写成 (…)x次数"))
    return text


def _tokenize(text: str) -> list:
    text = _expand_repeats(text)
    if text.count("[") != text.count("]"):
        raise ParseError(T("a chord bracket is not closed; chords are written [D3 F3 A3]/h",
                           "和弦的方括号没有配对，和弦要写成 [D3 F3 A3]/h"))
    # spaces inside chords become commas so that the text can be split on spaces
    text = re.sub(r"\[([^\]]*)\]", lambda m: "[" + ",".join(m.group(1).split()) + "]", text)
    text = text.replace("|", " | ")
    return text.split()


def _parse_dur(s: str) -> float:
    m = re.match(r"^([whqest]|\d+(?:\.\d+)?)(\.*)(3)?$", s)
    if not m:
        raise ParseError(T(f"unknown note value '{s}' (use w h q e s t, dots, or a number of beats)",
                           f"看不懂的时值 '{s}'（可用 w h q e s t、附点或拍数）"))
    base = DUR_BASE.get(m.group(1))
    if base is None:
        base = float(m.group(1))
    d, add = base, base
    for _ in m.group(2):
        add /= 2
        d += add
    if m.group(3):
        d *= 2.0 / 3.0
    if not 1 / 32 <= d <= MAX_BEATS:
        raise ParseError(T(f"note value '{s}' is out of range", f"时值 '{s}' 超出范围"))
    return d


def _parse_element(elem: str, drums: bool, transpose: int, flats: bool) -> list:
    if elem.lower() in ("r", "rest", "-"):
        return []
    parts = elem[1:-1].split(",") if elem.startswith("[") else [elem]
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if drums and p.lower() in DRUMS:
            pt = Pitch(DRUMS[p.lower()], "X", 0, 0)
        elif drums and p.isdigit():
            pt = Pitch(int(p), "X", 0, 0)
        else:
            pt = parse_pitch(p)
            if pt is None:
                raise ParseError(T(
                    f"unknown pitch '{p}' (examples: C4 F#3 Bb5{', or a drum name: kick snare hat' if drums else ''})",
                    f"看不懂的音高 '{p}'（例子：C4 F#3 Bb5{'，或鼓件名 kick/snare/hat' if drums else ''}）"))
            if transpose:
                pt = pt.transposed(transpose, flats)
        if not 0 <= pt.midi <= 127:
            raise ParseError(T(f"pitch '{p}' is outside the MIDI range", f"音高 '{p}' 超出 MIDI 范围"))
        if all(q.midi != pt.midi for q in out):
            out.append(pt)
    if not out:
        raise ParseError(T("empty chord []", "空的和弦 []"))
    return out


def _bar_problem(label, bar_no, length, expected):
    return T(f"{label} bar {bar_no} has {length:.4g} beats, expected {expected:g}",
             f"{label} 第{bar_no}小节有 {length:.4g} 拍，应为 {expected:g} 拍")


def parse_part(text: str, offset: float, beats_per_bar: float, start_dyn: str,
               drums: bool = False, transpose: int = 0, flats: bool = False,
               pedal_default: bool = False, label: str = ""):
    """Returns (notes, length_beats, warnings, rit_marks, fermatas)."""
    notes, warnings, rits, ferm = [], [], [], []
    cursor = 0.0
    last_dur = 1.0
    dyn_name = start_dyn
    dyn_val = float(DYNAMICS.get(start_dyn, 76))
    pending_mark = None
    hairpin = None          # (kind, start_index, start_val)
    hairpins = []           # (kind, i0, i1, v0, v1)
    pedal = pedal_default
    bar_start, bar_no = 0.0, 1
    rit_start = None

    def close_hairpin(target_val, i_end):
        nonlocal hairpin
        if hairpin:
            kind, i0, v0 = hairpin
            hairpins.append((kind, i0, i_end, v0, target_val))
            hairpin = None

    for tok in _tokenize(text):
        if tok == "|":
            length = cursor - bar_start
            if abs(length - beats_per_bar) > 1e-6 and cursor > 0:
                warnings.append(_bar_problem(label, bar_no, length, beats_per_bar))
            bar_start = cursor
            bar_no += 1
            continue
        if tok.startswith("!"):
            d = tok[1:].lower()
            if d in DYNAMICS:
                close_hairpin(float(DYNAMICS[d]), len(notes))
                dyn_name, dyn_val, pending_mark = d, float(DYNAMICS[d]), d
            elif d in ("cresc", "dim", "decresc"):
                close_hairpin(dyn_val, len(notes))
                hairpin = ("cresc" if d == "cresc" else "dim", len(notes), dyn_val)
            elif d == "rit":
                rit_start = offset + cursor
            elif d in ("atempo", "a_tempo"):
                if rit_start is not None:
                    rits.append((rit_start, offset + cursor))
                    rit_start = None
            elif d in ("ped", "pedal"):
                pedal = True
            elif d in ("noped", "nopedal"):
                pedal = False
            else:
                warnings.append(T(f"{label} unknown command '{tok}'", f"{label} 未知指令 '{tok}'"))
            continue

        if "/" in tok:
            elem, rest = tok.split("/", 1)
            m = re.match(r"^(.*?)([" + re.escape(ART_CHARS) + r"]*)$", rest)
            if not elem:
                raise ParseError(T(f"no pitch before '{tok}'", f"'{tok}' 前面没有音高"))
            dur_s, art_s = m.group(1), m.group(2)
            dur = _parse_dur(dur_s) if dur_s else last_dur
        else:
            m = re.match(r"^(.*?)([" + re.escape(ART_CHARS.replace("-", "")) + r"]*)$", tok)
            elem, art_s = m.group(1), m.group(2)
            dur = last_dur
        last_dur = dur
        pitches = _parse_element(elem, drums, transpose, flats)
        arts = set()
        for ch in art_s:
            arts.add({"'": "staccato", ">": "accent", "^": "marcato", "-": "tenuto",
                      "*": "fermata", "~": "tie"}[ch])
        if pitches:
            # a tie: merge with the note before
            prev = notes[-1] if notes else None
            if (prev and prev.tie_next and abs(prev.beat + prev.dur - (offset + cursor)) < 1e-6
                    and sorted(p.midi for p in prev.pitches) == sorted(p.midi for p in pitches)):
                prev.dur += dur
                prev.tie_next = "tie" in arts
                prev.arts |= arts - {"tie"}
            else:
                n = Note(offset + cursor, dur, pitches, arts - {"tie"}, dyn_val, pending_mark,
                         pedal, "tie" in arts)
                pending_mark = None
                notes.append(n)
            if "fermata" in arts:
                ferm.append((offset + cursor, dur))
        cursor += dur

    if bar_start < cursor - 1e-6 and bar_no > 1:
        length = cursor - bar_start
        if abs(length - beats_per_bar) > 1e-6:
            warnings.append(_bar_problem(label, bar_no, length, beats_per_bar))
    if hairpin:
        kind = hairpin[0]
        close_hairpin(hairpin[2] + (16 if kind == "cresc" else -16), len(notes))
    for kind, i0, i1, v0, v1 in hairpins:
        span = notes[i0:i1]
        if not span:
            continue
        b0 = span[0].beat
        b1 = notes[i1].beat if i1 < len(notes) else span[-1].beat + span[-1].dur
        for n in span:
            u = (n.beat - b0) / max(b1 - b0, 1e-6)
            n.dyn = v0 + (v1 - v0) * u
    if rit_start is not None:
        rits.append((rit_start, None))
    return notes, cursor, warnings, rits, ferm


# ---------------------------------------------------------------- the whole piece
def _fail(en, zh):
    raise ParseError(T(en, zh))


def _num(value, what, lo=None, hi=None, default=None):
    """A number inside its limits, or a clear error."""
    if value is None and default is not None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        _fail(f"'{what}' must be a number, not {value!r}", f"'{what}' 必须是数字，不能是 {value!r}")
    if (lo is not None and value < lo) or (hi is not None and value > hi):
        _fail(f"'{what}' must be between {lo:g} and {hi:g} (is {value:g})",
              f"'{what}' 必须在 {lo:g} 到 {hi:g} 之间（现在是 {value:g}）")
    return value


def _clean(text, limit):
    """One line of text without control characters or broken Unicode."""
    text = str(text or "").encode("utf-8", "replace").decode("utf-8")
    return re.sub(r"[\x00-\x1f\x7f]+", " ", text).strip()[:limit]


def _time_signature(ts):
    if isinstance(ts, str):
        m = re.match(r"^\s*(\d+)\s*/\s*(\d+)\s*$", ts)
        ts = [int(m.group(1)), int(m.group(2))] if m else None
    if (not isinstance(ts, (list, tuple)) or len(ts) != 2 or not all(type(x) is int for x in ts)
            or not 1 <= ts[0] <= 32 or ts[1] not in (1, 2, 4, 8, 16, 32)):
        _fail('\'time_signature\' must look like "4/4", "3/4" or "6/8"',
              '\'time_signature\' 要写成 "4/4"、"3/4"、"6/8" 这样')
    return tuple(ts)


def _emotion(spec, where, warnings):
    try:
        e = emo.resolve(spec)
    except ValueError as err:
        raise ParseError(f"{where}: {err}") from None
    for k in emo.unknown_keys(spec):
        warnings.append(T(f"{where}: unknown emotion parameter '{k}' is ignored",
                          f"{where}：未知的情感参数 '{k}'，已忽略"))
    return e


def read_score(source) -> dict:
    """source: a dict, a JSON string or the path of a .json file. Returns the raw score object."""
    if isinstance(source, dict):
        return source
    if not isinstance(source, (str, bytes, os.PathLike)):
        _fail("a score must be a JSON object, a JSON string or a file path",
              "乐谱必须是 JSON 对象、JSON 字符串或文件路径")
    text = source.decode("utf-8", "replace") if isinstance(source, bytes) else str(source)
    if not text.lstrip("\ufeff \t\r\n").startswith(("{", "[")):
        path = os.path.expanduser(text.strip())
        if not path or len(path) > 4000 or not os.path.isfile(path):
            _fail(f"file not found: {text[:200]}", f"找不到文件：{text[:200]}")
        if os.path.getsize(path) > 5_000_000:
            _fail("this file is too large to be a score", "文件太大，不是乐谱")
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            text = f.read()
    try:
        raw = json.loads(text.lstrip("\ufeff"))
    except json.JSONDecodeError as e:
        _fail(f"this is not valid JSON: {e.msg}, line {e.lineno}, column {e.colno}",
              f"JSON 格式错误：第 {e.lineno} 行第 {e.colno} 列，{e.msg}")
    except RecursionError:
        _fail("this JSON is nested too deeply", "JSON 嵌套太深")
    if not isinstance(raw, dict):
        _fail("a score must be a JSON object with 'tracks'", "乐谱必须是带有 'tracks' 的 JSON 对象")
    return raw


def load_score(source) -> Score:
    raw = read_score(source)
    warnings = []
    title = _clean(raw.get("title"), 200) or "Untitled"
    tempo = float(_num(raw.get("tempo"), "tempo", 20, 400, default=100))
    ts = _time_signature(raw.get("time_signature", "4/4"))
    beats_per_bar = ts[0] * 4.0 / ts[1]
    key = str(raw.get("key") or "C major")
    if not is_key(key):
        warnings.append(T(f"unknown key '{key}', C major is used (examples: D minor, Eb major)",
                          f"看不懂的调号 '{key}'，先当作 C major（例子：D minor、Eb major）"))
        key = "C major"
    flats = parse_key(key)[2] < 0
    seed = int(_num(raw.get("seed"), "seed", 0, 2 ** 53, default=1))
    global_emo = _emotion(raw.get("emotion"), "emotion", warnings)

    sec_defs = raw.get("sections") or {}
    if isinstance(sec_defs, list):
        if not all(isinstance(s, dict) and s.get("name") for s in sec_defs):
            _fail("every entry of 'sections' needs a 'name'", "'sections' 里的每一项都要有 'name'")
        sec_defs = {str(s["name"]): s for s in sec_defs}
    if not isinstance(sec_defs, dict) or not all(isinstance(s, dict) for s in sec_defs.values()):
        _fail("'sections' must be an object of section settings", "'sections' 必须是段落设置的对象")
    form = raw.get("form")
    if form is not None:
        if not isinstance(form, list) or not form or not all(isinstance(s, str) and s for s in form):
            _fail('\'form\' must be a list of section names, such as ["intro", "A", "B"]',
                  '\'form\' 必须是段落名的列表，例如 ["intro", "A", "B"]')
        if len(form) > MAX_SECTIONS:
            _fail(f"'form' has more than {MAX_SECTIONS} entries", f"'form' 超过 {MAX_SECTIONS} 段")

    track_defs = raw.get("tracks")
    if not isinstance(track_defs, list) or not track_defs:
        _fail("the score has no 'tracks'", "乐谱里没有 'tracks'")
    if len(track_defs) > MAX_TRACKS:
        _fail(f"more than {MAX_TRACKS} tracks", f"轨道超过 {MAX_TRACKS} 条")
    names, by_name = [], {}
    for i, t in enumerate(track_defs):
        if not isinstance(t, dict):
            _fail(f"track {i + 1} must be an object", f"第 {i + 1} 条轨道必须是对象")
        base = name = _clean(t.get("name") or t.get("instrument"), 80) or f"Track {i + 1}"
        n = 2
        while name in by_name:
            name, n = f"{base} {n}", n + 1
        if name != base:
            warnings.append(T(f"two tracks are called '{base}'; the second one is now '{name}'",
                              f"有两条轨道都叫 '{base}'，后一条改名为 '{name}'"))
        names.append(name)
        by_name[name] = t
        parts = t.get("parts")
        if parts is not None and not isinstance(parts, dict):
            _fail(f"[{name}] 'parts' must be an object: section name -> notes",
                  f"[{name}] 'parts' 必须是对象：段落名 → 音符")
        if form and not parts:
            _fail(f"[{name}] the score has a 'form', so this track needs 'parts' (section name -> notes)",
                  f"[{name}] 乐谱写了 'form'，所以这条轨道要写 'parts'（段落名 → 音符）")
        if not form and not isinstance(t.get("notes"), str):
            _fail(f"[{name}] needs 'notes', or give the score a 'form' and the track 'parts'",
                  f"[{name}] 缺少 'notes'；或者给乐谱写 'form'、给轨道写 'parts'")
        for sec in parts or {}:
            if form and sec not in form:
                warnings.append(T(f"[{name}] part '{sec}' is never played because it is not in 'form'",
                                  f"[{name}] 的 '{sec}' 段不在 'form' 里，不会被演奏"))
    for sec in sec_defs:
        if form and sec not in form:
            warnings.append(T(f"section '{sec}' is not in 'form'", f"段落 '{sec}' 不在 'form' 里"))

    def part_text(name, sec):
        tdef = by_name[name]
        if not form:
            return tdef["notes"], 0
        p = tdef["parts"].get(sec)
        if p is None or isinstance(p, str):
            return p, 0
        if not isinstance(p, dict) or not isinstance(p.get("copy"), str):
            _fail(f'[{name}/{sec}] must be a string of notes or {{"copy": "Track", "transpose": -12}}',
                  f'[{name}/{sec}] 要写音符字符串，或 {{"copy": "轨道名", "transpose": -12}}')
        src = by_name.get(p["copy"])
        if src is None:
            _fail(f"[{name}/{sec}] copies the track '{p['copy']}', which does not exist",
                  f"[{name}/{sec}] 要复制的轨道 '{p['copy']}' 不存在")
        txt = (src.get("parts") or {}).get(p.get("section", sec), "")
        if not isinstance(txt, str):
            _fail(f"[{name}/{sec}] copies a part that is itself a copy", f"[{name}/{sec}] copy 不能套 copy")
        if not txt:
            warnings.append(T(f"[{name}/{sec}] copies an empty part of '{p['copy']}'",
                              f"[{name}/{sec}] 复制的 '{p['copy']}' 那一段是空的"))
        return txt, int(_num(p.get("transpose"), f"{name}/{sec}/transpose", -60, 60, default=0))

    infos = {}
    for name in names:
        t = by_name[name]
        given = t.get("instrument") or t.get("name") or ""
        iname, info = lookup_instrument(str(given))
        if info is None:
            hint = difflib.get_close_matches(iname, INSTRUMENTS, 3, 0.5)
            warnings.append(T(
                f"[{name}] unknown instrument '{given}', piano is used"
                + (f" (did you mean {', '.join(hint)}?)" if hint else ""),
                f"[{name}] 未知乐器 '{given}'，先当作 piano" + (f"（是不是 {', '.join(hint)}？）" if hint else "")))
            iname, info = "piano", INSTRUMENTS["piano"]
        infos[name] = (iname, info)

    # the length of each section: the longest part, rounded up to full bars
    sec_names = form or ["main"]
    sec_len = {}
    for s in dict.fromkeys(sec_names):
        bars = sec_defs.get(s, {}).get("bars")
        if bars is not None:
            if type(_num(bars, f"sections/{s}/bars", 1, 1000)) is not int:
                _fail(f"'sections/{s}/bars' must be a whole number", f"'sections/{s}/bars' 必须是整数")
            sec_len[s] = bars * beats_per_bar
            continue
        longest, seen = 0.0, len(warnings)
        for name in names:
            txt, _ = part_text(name, s)
            if txt:
                try:
                    ln = parse_part(txt, 0, beats_per_bar, "mf", drums=infos[name][1]["family"] == "drums")[1]
                except ParseError as e:
                    raise ParseError(f"[{name}/{s}] {e}") from None
                longest = max(longest, ln)
        del warnings[seen:]          # they are reported once, below
        if not longest:
            warnings.append(T(f"section '{s}' has no notes", f"段落 '{s}' 没有任何音符"))
        sec_len[s] = max(1, math.ceil(longest / beats_per_bar - 1e-6)) * beats_per_bar

    sections, cursor = [], 0.0
    for i, s in enumerate(sec_names):
        sd = sec_defs.get(s, {})
        e = _emotion(sd["emotion"], f"sections/{s}", warnings) if sd.get("emotion") is not None else dict(global_emo)
        dyn = str(sd.get("dynamic") or raw.get("dynamic") or "mf").lower()
        if dyn not in DYNAMICS:
            warnings.append(T(f"section '{s}': unknown dynamic '{dyn}', mf is used",
                              f"段落 '{s}'：未知力度 '{dyn}'，先当作 mf"))
            dyn = "mf"
        sections.append(Section(s, cursor, cursor + sec_len[s], e, dyn,
                                float(_num(sd.get("tempo"), f"sections/{s}/tempo", 20, 400, default=tempo)),
                                bool(sd.get("rit", i == len(sec_names) - 1))))
        cursor += sec_len[s]
    total = cursor
    if total > MAX_BEATS:
        _fail(f"the piece is too long ({total:g} beats, the limit is {MAX_BEATS})",
              f"曲子太长（{total:g} 拍，上限 {MAX_BEATS} 拍）")

    tracks, rit_marks, fermatas, count = [], [], [], 0
    for name in names:
        t = by_name[name]
        iname, info = infos[name]
        drums = info["family"] == "drums"
        transpose = int(_num(t.get("transpose"), f"{name}/transpose", -60, 60, default=0))
        notes, seen = [], set()
        for sec in sections:
            txt, tr = part_text(name, sec.name)
            if not txt:
                continue
            label = f"[{name}/{sec.name}]"
            try:
                ns, ln, w, r, fm = parse_part(
                    txt, sec.start, beats_per_bar, sec.dynamic, drums=drums, transpose=tr + transpose,
                    flats=flats, pedal_default=bool(t.get("pedal", info.get("pedal", False))), label=label)
            except ParseError as e:
                raise ParseError(f"{label} {e}") from None
            if ln > sec.end - sec.start + 1e-6:
                w.append(T(f"{label} is {ln:g} beats long, but the section has only {sec.end - sec.start:g}",
                           f"{label} 长度 {ln:g} 拍，超出了段落长度 {sec.end - sec.start:g} 拍"))
                ns = [n for n in ns if n.beat < sec.end - 1e-6]
                for n in ns:
                    n.dur = min(n.dur, sec.end - n.beat)
            if sec.name not in seen:     # a repeated section reports its problems once
                warnings.extend(w)
                seen.add(sec.name)
            rit_marks.extend([(a, b if b is not None else sec.end) for a, b in r])
            fermatas.extend(fm)
            notes.extend(ns)
            count += sum(len(n.pitches) for n in ns)
            if count > MAX_NOTES:
                _fail(f"more than {MAX_NOTES} notes", f"音符超过 {MAX_NOTES} 个")
        soundfont, sample_dir = (_library_path(t.get(k), f"{name}/{k}") for k in ("soundfont", "sample_dir"))
        reverb, program, bank = t.get("reverb"), t.get("program"), t.get("bank")
        tracks.append(Track(
            name=name, instrument=iname, info=info, notes=notes,
            volume=float(_num(t.get("volume"), f"{name}/volume", 0, 2, default=0.8)),
            pan=float(_num(t.get("pan"), f"{name}/pan", -1, 1, default=0.0)),
            reverb=None if reverb is None else float(_num(reverb, f"{name}/reverb", 0, 1)),
            program=None if program is None else int(_num(program, f"{name}/program", 0, 127)),
            bank=None if bank is None else int(_num(bank, f"{name}/bank", 0, 16383)),
            soundfont=soundfont, sample_dir=sample_dir,
            legato=bool(t.get("legato", info["family"] in ("strings", "brass", "woodwind", "choir", "synth"))),
            is_drums=drums))
    if not count:
        _fail("the score has no notes", "乐谱里没有任何音符")

    warnings = list(dict.fromkeys(warnings))
    return Score(title, tempo, beats_per_bar, ts, key, seed, sections, tracks, total,
                 rit_marks, fermatas, warnings, raw)


def _library_path(value, what):
    """The path of a SoundFont or a folder of WAV samples that a track asks for."""
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        _fail(f"'{what}' must be a path", f"'{what}' 必须是路径")
    if what.endswith("/soundfont") and value == "none":
        return value
    from .sources import find_library
    path = find_library(value, folder=what.endswith("/sample_dir"))
    if path is None:
        _fail(f"'{what}': '{value}' was not found", f"'{what}'：找不到 '{value}'")
    return path
