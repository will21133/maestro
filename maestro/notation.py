"""乐谱文本解析 + 整首曲子的组装。

音符写法（一个音符 = 一个词，用空格分开）：
  D4/q        D4 四分音符        时值：w 全 h 二分 q 四分 e 八分 s 十六分 t 三十二分
  A4/q.       附点四分           q..  双附点
  E5/e3       三连音八分         数字也行：C4/1.5 = 1.5 拍
  [D3 F3 A3]/h  和弦
  r/q         休止
  C4          不写时值 = 沿用上一个时值
  C4/q~ C4/e  连音线（~ 连到下一个同音高的音）
  后缀：' 断奏  > 重音  ^ 强重音  - 保持音  * 延长记号
  |           小节线（可选，写了会帮你检查每小节拍数对不对）
  (D3/e A3 D4 A3)x4   重复 4 次
  !pp !p !mp !mf !f !ff  力度    !cresc !dim 渐强/渐弱（到下一个力度记号）
  !rit 渐慢（到段落结束）   !atempo 回原速   !ped / !noped 踏板开/关
鼓轨可以直接写鼓件名：kick snare hat ohat crash ride tom1 tom2 tom3 ftom clap ...
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field

from . import emotion as emo
from .theory import (DRUMS, DUR_BASE, DYNAMICS, Pitch, lookup_instrument, parse_key,
                     parse_pitch)

ART_CHARS = "'>^-*~"


@dataclass
class Note:
    beat: float                 # 起始拍（四分音符 = 1 拍），整首曲子的绝对位置
    dur: float                  # 时值（拍）
    pitches: list               # [Pitch]
    arts: set = field(default_factory=set)
    dyn: float = 76.0           # 记谱力度（MIDI 力度）
    dyn_mark: str | None = None  # 这个音前面写了的力度记号（导出谱子用）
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


class ParseError(Exception):
    pass


# ---------------------------------------------------------------- 文本 -> 音符
def _expand_repeats(text: str) -> str:
    pat = re.compile(r"\(([^()]*)\)(?:[x\*×](\d+))?")
    for _ in range(50):
        new = pat.sub(lambda m: " " + " ".join([m.group(1)] * int(m.group(2) or 1)) + " ", text)
        if new == text:
            break
        text = new
    if "(" in text or ")" in text:
        raise ParseError("括号没有配对，重复要写成 (…)x次数")
    return text


def _tokenize(text: str) -> list:
    text = _expand_repeats(text)
    # 和弦里的空格换成逗号，方便按空格切
    text = re.sub(r"\[([^\]]*)\]", lambda m: "[" + ",".join(m.group(1).split()) + "]", text)
    text = text.replace("|", " | ")
    return text.split()


def _parse_dur(s: str) -> float:
    m = re.match(r"^([whqest]|\d+(?:\.\d+)?)(\.*)(3)?$", s)
    if not m:
        raise ParseError(f"看不懂的时值 '{s}'")
    base = DUR_BASE.get(m.group(1))
    if base is None:
        base = float(m.group(1))
    d, add = base, base
    for _ in m.group(2):
        add /= 2
        d += add
    if m.group(3):
        d *= 2.0 / 3.0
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
            n = DRUMS[p.lower()]
            out.append(Pitch(n, "X", 0, 0))
            continue
        if drums and p.isdigit():
            out.append(Pitch(int(p), "X", 0, 0))
            continue
        pt = parse_pitch(p)
        if pt is None:
            raise ParseError(f"看不懂的音高 '{p}'（例子：C4 F#3 Bb5{'，或鼓件名 kick/snare/hat' if drums else ''}）")
        if transpose:
            pt = pt.transposed(transpose, flats)
        out.append(pt)
    return out


def parse_part(text: str, offset: float, beats_per_bar: float, start_dyn: str,
               drums: bool = False, transpose: int = 0, flats: bool = False,
               pedal_default: bool = False, label: str = ""):
    """返回 (notes, length_beats, warnings, rit_marks, fermatas)"""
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
                warnings.append(f"{label} 第{bar_no}小节有 {length:g} 拍，应为 {beats_per_bar:g} 拍")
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
                warnings.append(f"{label} 未知指令 '{tok}'")
            continue

        if "/" in tok:
            elem, rest = tok.split("/", 1)
            m = re.match(r"^(.*?)([" + re.escape(ART_CHARS) + r"]*)$", rest)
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
            # 连音线：和上一个音合并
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
            warnings.append(f"{label} 第{bar_no}小节有 {length:g} 拍，应为 {beats_per_bar:g} 拍")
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


# ---------------------------------------------------------------- 整首曲子
def load_score(path_or_dict) -> Score:
    if isinstance(path_or_dict, dict):
        raw = path_or_dict
    else:
        with open(path_or_dict, "r", encoding="utf-8") as f:
            raw = json.load(f)
    title = raw.get("title", "Untitled")
    tempo = float(raw.get("tempo", 100))
    ts = raw.get("time_signature", [4, 4])
    if isinstance(ts, str):
        ts = [int(x) for x in ts.split("/")]
    beats_per_bar = ts[0] * 4.0 / ts[1]
    key = raw.get("key", "C major")
    _, mode, fifths = parse_key(key)
    flats = fifths < 0
    seed = int(raw.get("seed", 1))
    global_emo = emo.resolve(raw.get("emotion"))
    sec_defs = raw.get("sections", {})
    if isinstance(sec_defs, list):
        sec_defs = {s["name"]: s for s in sec_defs}
    form = raw.get("form")
    warnings = []

    track_defs = raw.get("tracks", [])
    if not track_defs:
        raise ParseError("乐谱里没有 tracks")
    by_name = {t.get("name", t.get("instrument")): t for t in track_defs}

    def part_text(tdef, sec):
        if not form:
            return tdef.get("notes", ""), 0
        p = tdef.get("parts", {}).get(sec)
        if p is None:
            return None, 0
        if isinstance(p, dict) and "copy" in p:
            src = by_name.get(p["copy"])
            if src is None:
                raise ParseError(f"轨道 {tdef.get('name')} 的 {sec} 段要复制的轨道 '{p['copy']}' 不存在")
            txt = src.get("parts", {}).get(p.get("section", sec), "")
            if isinstance(txt, dict):
                raise ParseError("copy 不能套 copy")
            return txt, int(p.get("transpose", 0))
        return p, 0

    # 先算每段的长度
    sec_names = form or ["main"]
    sec_len = {}
    for s in dict.fromkeys(sec_names):
        sd = sec_defs.get(s, {})
        if "bars" in sd:
            sec_len[s] = sd["bars"] * beats_per_bar
            continue
        longest = 0.0
        for t in track_defs:
            txt, _ = part_text(t, s)
            if txt:
                info = lookup_instrument(t.get("instrument", ""))[1] or {}
                _, ln, _, _, _ = parse_part(txt, 0, beats_per_bar, "mf",
                                            drums=info.get("family") == "drums")
                longest = max(longest, ln)
        sec_len[s] = math.ceil(longest / beats_per_bar - 1e-6) * beats_per_bar if longest else beats_per_bar

    sections, cursor = [], 0.0
    for i, s in enumerate(sec_names):
        sd = sec_defs.get(s, {})
        e = emo.resolve(sd["emotion"]) if "emotion" in sd else dict(global_emo)
        sections.append(Section(s, cursor, cursor + sec_len[s], e, sd.get("dynamic", raw.get("dynamic", "mf")),
                                float(sd.get("tempo", tempo)),
                                bool(sd.get("rit", i == len(sec_names) - 1))))
        cursor += sec_len[s]
    total = cursor

    tracks, rit_marks, fermatas = [], [], []
    for t in track_defs:
        name = t.get("name") or t.get("instrument", "track")
        iname, info = lookup_instrument(t.get("instrument", name))
        if info is None:
            warnings.append(f"轨道 {name}: 未知乐器 '{t.get('instrument')}'，先当作 piano")
            iname, info = "piano", dict(lookup_instrument("piano")[1])
        drums = info["family"] == "drums"
        notes = []
        for sec in sections:
            txt, tr = part_text(t, sec.name)
            if not txt:
                continue
            ns, ln, w, r, fm = parse_part(
                txt, sec.start, beats_per_bar, sec.dynamic, drums=drums,
                transpose=tr + int(t.get("transpose", 0)), flats=flats,
                pedal_default=bool(t.get("pedal", info.get("pedal", False))),
                label=f"[{name}/{sec.name}]")
            if ln > sec.end - sec.start + 1e-6:
                w.append(f"[{name}/{sec.name}] 长度 {ln:g} 拍，超出了段落长度 {sec.end - sec.start:g} 拍")
            warnings.extend(w)
            rit_marks.extend([(a, b if b is not None else sec.end) for a, b in r])
            fermatas.extend(fm)
            notes.extend(ns)
        tracks.append(Track(
            name=name, instrument=iname, info=info, notes=notes,
            volume=float(t.get("volume", 0.8)), pan=float(t.get("pan", 0.0)),
            reverb=t.get("reverb"), program=t.get("program"), bank=t.get("bank"),
            soundfont=t.get("soundfont"), sample_dir=t.get("sample_dir"),
            legato=bool(t.get("legato", info["family"] in ("strings", "brass", "woodwind", "choir", "synth"))),
            is_drums=drums))

    return Score(title, tempo, beats_per_bar, tuple(ts), key, seed, sections, tracks, total,
                 rit_marks, fermatas, warnings, raw)
