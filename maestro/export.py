"""导出：MIDI（乐谱版 + 真人演奏版）和 MusicXML 谱子（MuseScore / Sibelius / Dorico 能打开）。"""
from __future__ import annotations

import struct
from xml.sax.saxutils import escape

from .theory import DRUM_NAMES, parse_key

PPQ = 480


# ================================================================ MIDI
def _vlq(n):
    n = int(n)
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


def _track_chunk(events):
    """events: [(tick, bytes)]"""
    events.sort(key=lambda e: (e[0], e[1][0] & 0xF0 == 0x90))
    data, last = b"", 0
    for tick, msg in events:
        data += _vlq(max(0, tick - last)) + msg
        last = max(last, tick)
    data += _vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + data


def _meta_text(kind, text):
    b = text.encode("utf-8")
    return bytes([0xFF, kind]) + _vlq(len(b)) + b


def _write_midi(path, tracks, tempo_bpm, ts=(4, 4)):
    """tracks: [(name, channel, program, [(start_tick, end_tick, pitch, vel)])]"""
    tempo_us = int(60_000_000 / tempo_bpm)
    import math
    head = [(0, b"\xff\x51\x03" + tempo_us.to_bytes(3, "big")),
            (0, bytes([0xFF, 0x58, 4, ts[0], int(math.log2(ts[1])), 24, 8]))]
    chunks = [_track_chunk(head)]
    for name, ch, prog, notes in tracks:
        ev = [(0, _meta_text(0x03, name))]
        if ch != 9:
            ev.append((0, bytes([0xC0 | ch, prog & 0x7F])))
        for s, e, p, v in notes:
            ev.append((int(s), bytes([0x90 | ch, p & 0x7F, max(1, min(127, int(v)))])))
            ev.append((int(max(e, s + 1)), bytes([0x80 | ch, p & 0x7F, 0])))
        chunks.append(_track_chunk(ev))
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ))
        for c in chunks:
            f.write(c)


def _channels(score):
    ch, out = 0, {}
    for t in score.tracks:
        if t.is_drums:
            out[t.name] = 9
        else:
            out[t.name] = ch % 16
            ch += 1
            if ch == 9:
                ch += 1
    return out


def write_score_midi(score, path):
    chans = _channels(score)
    tracks = []
    for t in score.tracks:
        notes = [(n.beat * PPQ, (n.beat + n.dur) * PPQ, p.midi, n.dyn) for n in t.notes for p in n.pitches]
        prog = t.program if t.program is not None else t.info["program"]
        tracks.append((t.name, chans[t.name], prog, notes))
    _write_midi(path, tracks, score.tempo, score.time_sig)


def write_performance_midi(score, perf, path):
    """真人演奏版：时间轴按秒（120 BPM 下 1 秒 = 960 tick），DAW 里拖进去就是演奏好的样子。"""
    chans = _channels(score)
    tps = PPQ * 2
    tracks = []
    for t in score.tracks:
        notes = [((p.t + 0.25) * tps, (p.t + 0.25 + p.dur) * tps, p.pitch, p.vel) for p in perf.get(t.name, [])]
        prog = t.program if t.program is not None else t.info["program"]
        tracks.append((t.name, chans[t.name], prog, notes))
    _write_midi(path, tracks, 120.0, score.time_sig)


# ================================================================ MusicXML
DIV = 48
VALUES = [  # (时值 division, 类型, 附点, 三连音)
    (192, "whole", 0, False), (144, "half", 1, False), (96, "half", 0, False),
    (72, "quarter", 1, False), (64, "half", 0, True), (48, "quarter", 0, False),
    (36, "eighth", 1, False), (32, "quarter", 0, True), (24, "eighth", 0, False),
    (18, "16th", 1, False), (16, "eighth", 0, True), (12, "16th", 0, False),
    (8, "16th", 0, True), (6, "32nd", 0, False), (3, "64th", 0, False),
]
DRUM_DISPLAY = {36: ("F", 4, None), 35: ("F", 4, None), 38: ("C", 5, None), 40: ("C", 5, None),
                37: ("C", 5, "x"), 39: ("D", 5, "x"), 42: ("G", 5, "x"), 44: ("D", 4, "x"),
                46: ("G", 5, "circle-x"), 49: ("A", 5, "x"), 57: ("B", 5, "x"), 51: ("F", 5, "x"),
                50: ("E", 5, None), 48: ("D", 5, None), 47: ("D", 5, None), 45: ("B", 4, None),
                43: ("A", 4, None), 41: ("G", 4, None), 54: ("E", 5, "x"), 56: ("E", 5, "triangle")}


def _split(d):
    out = []
    while d >= 3:
        for v in VALUES:
            if v[0] <= d:
                out.append(v)
                d -= v[0]
                break
    return out


def _note_xml(pitch, v, *, chord=False, rest=False, tie_start=False, tie_stop=False,
              arts=(), dyn=None, drum=False, fermata=False, measure_rest=False, dur_override=None):
    x = []
    if dyn:
        x.append(f'<direction placement="below"><direction-type><dynamics><{dyn}/></dynamics>'
                 f'</direction-type></direction>')
    x.append("<note>")
    if chord:
        x.append("<chord/>")
    if rest:
        x.append('<rest measure="yes"/>' if measure_rest else "<rest/>")
    elif drum:
        step, octv, _ = DRUM_DISPLAY.get(pitch.midi, ("C", 5, None))
        x.append(f"<unpitched><display-step>{step}</display-step><display-octave>{octv}</display-octave></unpitched>")
    else:
        alt = f"<alter>{pitch.alter}</alter>" if pitch.alter else ""
        x.append(f"<pitch><step>{pitch.step}</step>{alt}<octave>{pitch.octave}</octave></pitch>")
    x.append(f"<duration>{dur_override or v[0]}</duration>")
    if tie_stop:
        x.append('<tie type="stop"/>')
    if tie_start:
        x.append('<tie type="start"/>')
    x.append("<voice>1</voice>")
    if not measure_rest:
        x.append(f"<type>{v[1]}</type>" + "<dot/>" * v[2])
        if v[3]:
            x.append("<time-modification><actual-notes>3</actual-notes><normal-notes>2</normal-notes></time-modification>")
    if drum and not rest:
        nh = DRUM_DISPLAY.get(pitch.midi, (0, 0, None))[2]
        if nh:
            x.append(f"<notehead>{nh}</notehead>")
    nots = []
    if tie_stop:
        nots.append('<tied type="stop"/>')
    if tie_start:
        nots.append('<tied type="start"/>')
    am = {"staccato": "<staccato/>", "accent": "<accent/>", "marcato": "<strong-accent/>", "tenuto": "<tenuto/>"}
    a = "".join(am[k] for k in arts if k in am)
    if a:
        nots.append(f"<articulations>{a}</articulations>")
    if fermata:
        nots.append("<fermata/>")
    if nots:
        x.append("<notations>" + "".join(nots) + "</notations>")
    x.append("</note>")
    return "".join(x)


def write_musicxml(score, path):
    _, mode, fifths = parse_key(score.key)
    bar_div = int(round(score.beats_per_bar * DIV))
    n_bars = int(round(score.total_beats / score.beats_per_bar))
    sec_at_bar = {int(round(s.start / score.beats_per_bar)): s.name for s in score.sections}
    parts_xml, plist = [], []

    for pi, tr in enumerate(score.tracks):
        pid = f"P{pi + 1}"
        plist.append(f'<score-part id="{pid}"><part-name>{escape(tr.name)}</part-name></score-part>')
        # 把音符切到每个小节里
        bars = [[] for _ in range(n_bars)]
        for n in tr.notes:
            s = int(round(n.beat * DIV))
            e = int(round((n.beat + n.dur) * DIV))
            first = True
            while s < e:
                b = s // bar_div
                if b >= n_bars:
                    break
                be = min(e, (b + 1) * bar_div)
                bars[b].append((s - b * bar_div, be - s, n, first, be < e))
                first = False
                s = be
        if tr.is_drums:
            clef = "<clef><sign>percussion</sign><line>2</line></clef>"
        else:
            ps = [p.midi for n in tr.notes for p in n.pitches]
            avg = sum(ps) / len(ps) if ps else 64
            clef = "<clef><sign>F</sign><line>4</line></clef>" if avg < 57 else "<clef><sign>G</sign><line>2</line></clef>"
        measures = []
        for bi in range(n_bars):
            m = [f'<measure number="{bi + 1}">']
            if bi == 0:
                key_xml = "" if tr.is_drums else f"<key><fifths>{fifths}</fifths><mode>{mode}</mode></key>"
                m.append(f"<attributes><divisions>{DIV}</divisions>{key_xml}"
                         f"<time><beats>{score.time_sig[0]}</beats><beat-type>{score.time_sig[1]}</beat-type></time>"
                         f"{clef}</attributes>")
                if pi == 0:
                    m.append(f'<direction placement="above"><direction-type><words font-weight="bold">'
                             f'{escape(score.title)}</words></direction-type></direction>')
                    m.append(f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit>'
                             f'<per-minute>{int(score.tempo)}</per-minute></metronome></direction-type>'
                             f'<sound tempo="{int(score.tempo)}"/></direction>')
            if pi == 0 and bi in sec_at_bar:
                m.append(f'<direction placement="above"><direction-type><rehearsal>{escape(sec_at_bar[bi])}'
                         f'</rehearsal></direction-type></direction>')
            items = sorted(bars[bi], key=lambda x: x[0])
            if not items:
                m.append(_note_xml(None, (bar_div, "whole", 0, False), rest=True, measure_rest=True,
                                   dur_override=bar_div))
            cur = 0
            for off, d, n, first, cont in items:
                if off < cur:          # 同一轨里重叠的音（不该出现）：截掉
                    d -= cur - off
                    off = cur
                    if d <= 0:
                        continue
                if off > cur:
                    for v in _split(off - cur):
                        m.append(_note_xml(None, v, rest=True))
                pieces = _split(d)
                for k, v in enumerate(pieces):
                    tie_stop = (not first) or k > 0
                    tie_start = cont or k < len(pieces) - 1
                    for ci, p in enumerate(sorted(n.pitches, key=lambda p: p.midi)):
                        m.append(_note_xml(
                            p, v, chord=ci > 0, tie_start=tie_start, tie_stop=tie_stop,
                            arts=n.arts if (first and k == 0) else (),
                            dyn=n.dyn_mark if (first and k == 0 and ci == 0) else None,
                            drum=tr.is_drums, fermata="fermata" in n.arts and k == len(pieces) - 1 and not cont))
                cur = off + sum(v[0] for v in pieces)
            if items and cur < bar_div:
                for v in _split(bar_div - cur):
                    m.append(_note_xml(None, v, rest=True))
            if bi == n_bars - 1:
                m.append('<barline location="right"><bar-style>light-heavy</bar-style></barline>')
            m.append("</measure>")
            measures.append("".join(m))
        parts_xml.append(f'<part id="{pid}">' + "".join(measures) + "</part>")

    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 3.1 Partwise//EN" '
           '"http://www.musicxml.org/dtds/partwise.dtd">\n'
           '<score-partwise version="3.1">'
           f"<work><work-title>{escape(score.title)}</work-title></work>"
           "<part-list>" + "".join(plist) + "</part-list>" + "".join(parts_xml) + "</score-partwise>\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write(xml)


# ================================================================ 文本谱（给人/AI 快速看）
def text_overview(score):
    lines = [f"{score.title}  |  {score.key}  |  {score.time_sig[0]}/{score.time_sig[1]}  |  ♩={score.tempo:g}",
             ""]
    bpb = score.beats_per_bar
    n_bars = int(round(score.total_beats / bpb))
    hdr = "".ljust(16)
    for s in score.sections:
        b0 = int(round(s.start / bpb))
        b1 = int(round(s.end / bpb))
        hdr += f"[{s.name}:{s.emotion.get('_name', '-')}]".ljust((b1 - b0) * 2)
    lines.append(hdr)
    for t in score.tracks:
        row = [" "] * n_bars
        for n in t.notes:
            b = int(n.beat // bpb)
            if b < n_bars:
                row[b] = "█"
        lines.append(f"{t.name[:15]:<16}" + "".join(c + " " for c in row))
    return "\n".join(lines)
