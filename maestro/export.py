"""Exports: MIDI (as written and as performed), MusicXML sheet music, text overview."""
from __future__ import annotations

import math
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
    data, last = bytearray(), 0
    for tick, msg in events:
        data += _vlq(max(0, tick - last)) + msg
        last = max(last, tick)
    data += _vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + bytes(data)


def _meta_text(kind, text):
    b = str(text).encode("utf-8", "replace")
    return bytes([0xFF, kind]) + _vlq(len(b)) + b


def _write_midi(path, tracks, head):
    """tracks: [(name, channel, program, [(start_tick, end_tick, pitch, vel)])]; head: [(tick, meta event)]"""
    chunks = [_track_chunk(head)]
    for name, ch, prog, notes in tracks:
        ev = [(0, _meta_text(0x03, name)), (0, bytes([0xC0 | ch, prog & 0x7F]))]
        ends = {}          # pitch -> index of its last note, so that a repeated note is not cut by the old one
        cut = []
        for s, e, p, v in sorted((max(0, int(round(s))), int(round(e)), p, v) for s, e, p, v in notes):
            if p in ends and cut[ends[p]][1] > s:
                cut[ends[p]][1] = s
            ends[p] = len(cut)
            cut.append([s, max(e, s + 1), p, v])
        for s, e, p, v in cut:
            if e <= s:     # two identical notes at the same moment
                continue
            ev.append((s, bytes([0x90 | ch, p & 0x7F, max(1, min(127, int(v)))])))
            ev.append((e, bytes([0x80 | ch, p & 0x7F, 0])))
        chunks.append(_track_chunk(ev))
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ))
        for c in chunks:
            f.write(c)


def _tempo(bpm):
    return b"\xff\x51\x03" + min(int(round(60_000_000 / bpm)), 0xFFFFFF).to_bytes(3, "big")


def _channels(score):
    """Drums on channel 10, everything else on the other 15 channels in turn."""
    free = [c for c in range(16) if c != 9]
    out, k = {}, 0
    for t in score.tracks:
        if t.is_drums:
            out[t.name] = 9
        else:
            out[t.name] = free[k % 15]
            k += 1
    return out


def _program(t):
    return t.program if t.program is not None else t.info["program"]


def write_score_midi(score, path):
    """The piece exactly as written: on the grid, with section markers and section tempos."""
    chans = _channels(score)
    _, mode, fifths = parse_key(score.key)
    head = [(0, _meta_text(0x03, score.title)),
            (0, bytes([0xFF, 0x58, 4, score.time_sig[0], int(math.log2(score.time_sig[1])), 24, 8])),
            (0, bytes([0xFF, 0x59, 2, fifths & 0xFF, mode == "minor"]))]
    last = None
    for s in score.sections:
        tick = int(round(s.start * PPQ))
        head.append((tick, _meta_text(0x06, s.name)))
        if s.tempo != last:
            head.append((tick, _tempo(s.tempo)))
            last = s.tempo
    tracks = [(t.name, chans[t.name], _program(t),
               [(n.beat * PPQ, (n.beat + n.dur) * PPQ, p.midi, n.dyn) for n in t.notes for p in n.pitches])
              for t in score.tracks]
    _write_midi(path, tracks, head)


def write_performance_midi(score, perf, path):
    """The humanised performance. The file runs at 120 BPM, so 960 ticks are exactly one second."""
    chans = _channels(score)
    tps = PPQ * 2
    head = [(0, _meta_text(0x03, score.title)), (0, _tempo(120))]
    tracks = [(t.name, chans[t.name], _program(t),
               [((p.t + 0.25) * tps, (p.t + 0.25 + p.dur) * tps, p.pitch, p.vel) for p in perf.get(t.name, [])])
              for t in score.tracks]
    _write_midi(path, tracks, head)


# ================================================================ MusicXML
DIV = 48
VALUES = [  # (divisions, type, dots, triplet)
    (192, "whole", 0, False), (144, "half", 1, False), (96, "half", 0, False),
    (72, "quarter", 1, False), (64, "half", 0, True), (48, "quarter", 0, False),
    (36, "eighth", 1, False), (32, "quarter", 0, True), (24, "eighth", 0, False),
    (18, "16th", 1, False), (16, "eighth", 0, True), (12, "16th", 0, False),
    (8, "16th", 0, True), (6, "32nd", 0, False), (4, "32nd", 0, True), (3, "64th", 0, False),
    (2, "64th", 0, True),
]
DRUM_DISPLAY = {36: ("F", 4, None), 35: ("F", 4, None), 38: ("C", 5, None), 40: ("C", 5, None),
                37: ("C", 5, "x"), 39: ("D", 5, "x"), 42: ("G", 5, "x"), 44: ("D", 4, "x"),
                46: ("G", 5, "circle-x"), 49: ("A", 5, "x"), 57: ("B", 5, "x"), 51: ("F", 5, "x"),
                50: ("E", 5, None), 48: ("D", 5, None), 47: ("D", 5, None), 45: ("B", 4, None),
                43: ("A", 4, None), 41: ("G", 4, None), 54: ("E", 5, "x"), 56: ("E", 5, "triangle")}


def _split(d):
    """Splits a length into printable note values. The lengths always add up exactly to d."""
    out = []
    while d > 0:
        for v in VALUES:
            if v[0] <= d:
                out.append(v)
                d -= v[0]
                break
        else:                 # a remainder of one division: add it to the last piece
            if out:
                out[-1] = (out[-1][0] + d,) + out[-1][1:]
            else:
                out.append((d, "64th", 0, True))
            d = 0
    return out


def _note_xml(pitch, v, *, chord=False, rest=False, tie_start=False, tie_stop=False,
              arts=(), dyn=None, drum=False, fermata=False, measure_rest=False, drum_part=None):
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
    x.append(f"<duration>{v[0]}</duration>")
    if tie_stop:
        x.append('<tie type="stop"/>')
    if tie_start:
        x.append('<tie type="start"/>')
    if drum and not rest:
        x.append(f'<instrument id="{drum_part}-I{pitch.midi}"/>')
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


def _score_part(pid, tr, channel):
    """The part with its sound, so that notation programs play it with the right instrument."""
    x = [f'<score-part id="{pid}"><part-name>{_xml(tr.name)}</part-name>']
    if tr.is_drums:
        keys = sorted({p.midi for n in tr.notes for p in n.pitches}) or [38]
        x += [f'<score-instrument id="{pid}-I{k}"><instrument-name>{DRUM_NAMES.get(k, f"drum {k}")}'
              f'</instrument-name></score-instrument>' for k in keys]
        x += [f'<midi-instrument id="{pid}-I{k}"><midi-channel>10</midi-channel>'
              f'<midi-unpitched>{k + 1}</midi-unpitched></midi-instrument>' for k in keys]
    else:
        x.append(f'<score-instrument id="{pid}-I1"><instrument-name>{tr.instrument.replace("_", " ")}'
                 f'</instrument-name></score-instrument><midi-instrument id="{pid}-I1">'
                 f'<midi-channel>{channel + 1}</midi-channel><midi-program>{_program(tr) + 1}</midi-program>'
                 f'</midi-instrument>')
    return "".join(x) + "</score-part>"


def _xml(text):
    """Escaped text without characters that XML 1.0 does not allow."""
    return escape("".join(c for c in str(text) if c in "\t\n\r" or 0x20 <= ord(c) < 0xD800 or 0xE000 <= ord(c)
                          and ord(c) not in (0xFFFE, 0xFFFF)))


def write_musicxml(score, path):
    _, mode, fifths = parse_key(score.key)
    bar_div = int(round(score.beats_per_bar * DIV))
    n_bars = int(round(score.total_beats / score.beats_per_bar))
    first_tempo = score.sections[0].tempo
    tempo_at_bar, last = {}, first_tempo
    for sec in score.sections:
        if sec.tempo != last:
            last = tempo_at_bar[int(round(sec.start / score.beats_per_bar))] = sec.tempo
    sec_at_bar = {int(round(s.start / score.beats_per_bar)): s.name for s in score.sections}
    parts_xml, plist = [], []
    chans = _channels(score)

    for pi, tr in enumerate(score.tracks):
        pid = f"P{pi + 1}"
        plist.append(_score_part(pid, tr, chans[tr.name]))
        # cut the notes at the bar lines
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
                             f'{_xml(score.title)}</words></direction-type></direction>')
                    m.append(f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit>'
                             f'<per-minute>{first_tempo:g}</per-minute></metronome></direction-type>'
                             f'<sound tempo="{first_tempo:g}"/></direction>')
            if pi == 0 and bi in sec_at_bar:
                m.append(f'<direction placement="above"><direction-type><rehearsal>{_xml(sec_at_bar[bi])}'
                         f'</rehearsal></direction-type></direction>')
            if pi == 0 and bi in tempo_at_bar:
                q = tempo_at_bar[bi]
                m.append(f'<direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit>'
                         f'<per-minute>{q:g}</per-minute></metronome></direction-type><sound tempo="{q:g}"/></direction>')
            items = sorted(bars[bi], key=lambda x: x[0])
            if not items:
                m.append(_note_xml(None, (bar_div, "whole", 0, False), rest=True, measure_rest=True))
            cur = 0
            for off, d, n, first, cont in items:
                if off < cur:          # overlapping notes in one track should not happen: cut them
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
                            drum=tr.is_drums, drum_part=pid, fermata="fermata" in n.arts and k == len(pieces) - 1 and not cont))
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
           f"<work><work-title>{_xml(score.title)}</work-title></work>"
           "<part-list>" + "".join(plist) + "</part-list>" + "".join(parts_xml) + "</score-partwise>\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write(xml)


# ================================================================ overview
def grid(score):
    """Per track, the loudness 0..1 of every bar (0 = silent). Used by the app and the text overview."""
    bpb = score.beats_per_bar
    n_bars = int(round(score.total_beats / bpb))
    out = {}
    for t in score.tracks:
        row = [0.0] * n_bars
        for n in t.notes:
            for b in range(int(n.beat / bpb + 1e-9), min(n_bars, int(math.ceil((n.beat + n.dur) / bpb - 1e-9)))):
                row[b] = max(row[b], round(min(1.0, max(0.1, n.dyn / 118)), 2))
        out[t.name] = row
    return out


def text_overview(score):
    """Sections x instruments as text, for people and language models."""
    lines = [f"{score.title}  |  {score.key}  |  {score.time_sig[0]}/{score.time_sig[1]}  |  ♩={score.tempo:g}", ""]
    bpb = score.beats_per_bar
    cells = {name: "".join("█ " if v else "· " for v in row) for name, row in grid(score).items()}
    hdr, bars = " " * 16, []
    for s in score.sections:
        b0, b1 = int(round(s.start / bpb)), int(round(s.end / bpb))
        label = f"[{s.name}:{s.emotion.get('_name', '-')}]"
        width = max((b1 - b0) * 2, len(label) + 1)
        hdr += label.ljust(width)
        bars.append((b0, b1, width))
    lines.append(hdr.rstrip())
    for name, row in cells.items():
        lines.append((f"{name[:15]:<16}" + "".join(row[a * 2:b * 2].ljust(w) for a, b, w in bars)).rstrip())
    return "\n".join(lines)
