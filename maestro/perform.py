""""Pretend to really play it": turns a rigid score into one performance with feeling and small errors.

  - one tempo curve for the whole ensemble: section emotion sets the tempo, rubato inside phrases,
    slowing down at section ends and !rit, fermatas hold
  - every player drifts slowly ahead or behind, every note has a random error, and every instrument
    has its own attack delay (strings and brass speak later than a piano)
  - loudness: written dynamics, hairpins, strong beats, phrase arc, melodic contour, randomness
  - chords: piano and harp roll slightly from the bottom, the top note is a little louder
  - lengths: overlapping legato, staccato, pedal, random variation
  - vibrato, intonation, softness of the attack, grace notes, ghost notes and hi-hat accents
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .theory import SCALES, parse_key

GRID = 24  # resolution of the tempo curve: points per beat

LAG_MS = {"strings": 18, "brass": 12, "woodwind": 8, "choir": 22, "keys": 0, "pluck": 2,
          "mallet": 0, "bass": 4, "timpani": 2, "drums": 0, "drums_pitched": 0, "synth": 0}
JITTER_SCALE = {"drums": 0.45, "drums_pitched": 0.6, "keys": 0.8, "mallet": 0.8, "strings": 1.2,
                "choir": 1.3, "brass": 1.0, "woodwind": 1.0, "pluck": 0.9, "bass": 0.8,
                "timpani": 0.7, "synth": 0.4}
VIBRATO_SCALE = {"strings": 1.0, "choir": 0.8, "woodwind": 0.45, "brass": 0.35, "synth": 0.3}
INTONATION = {"strings", "woodwind", "brass", "choir"}


@dataclass
class PerfNote:
    t: float
    dur: float
    pitch: int
    vel: float
    detune: float = 0.0
    vibrato: float = 0.0
    vib_rate: float = 5.5
    brightness: float = 0.6
    attack_soft: float = 0.0
    staccato: bool = False
    accent: bool = False


class TempoMap:
    def __init__(self, score, rng, loop=False):
        n = int(np.ceil(score.total_beats * GRID)) + 2
        beats = np.arange(n) / GRID
        bpm = np.full(n, score.tempo)
        for s in score.sections:
            m = (beats >= s.start) & (beats < s.end)
            bpm[m] = s.tempo * s.emotion["tempo_scale"]
        bpm[beats >= score.sections[-1].end] = bpm[min(n - 1, int(score.sections[-1].end * GRID) - 1)]
        # smooth change between sections (about 2 beats)
        k = 2 * GRID
        if loop:        # the end leads back to the beginning, also in tempo
            m = int(round(score.total_beats * GRID))
            around = np.convolve(np.pad(bpm[:m], (k, k), mode="wrap"), np.ones(k) / k, mode="same")[k:-k]
            bpm = np.resize(around, n)
        else:
            pad = np.pad(bpm, (k, k), mode="edge")
            bpm = np.convolve(pad, np.ones(k) / k, mode="same")[k:-k]

        factor = np.ones(n)
        bar = score.beats_per_bar
        for s in score.sections:
            r = s.emotion["rubato"]
            phrase = 2 * bar
            p0 = s.start
            while p0 < s.end - 1e-6:
                p1 = min(p0 + phrase, s.end)
                m = (beats >= p0) & (beats < p1)
                u = (beats[m] - p0) / (p1 - p0)
                push = rng.normal(1.0, 0.015 * r)
                # move forward in the first half of a phrase, relax at its end
                f = push * (1 + r * 0.045 * (np.sin(np.pi * u) - 0.4)) * (1 - r * 0.07 * _smooth(0.72, 1.0, u))
                factor[m] *= f
                p0 = p1
            if s.rit and not (loop and s is score.sections[-1]):
                span = min(2 * bar, s.end - s.start)
                m = (beats >= s.end - span) & (beats < s.end)
                u = (beats[m] - (s.end - span)) / span
                factor[m] *= 1 - (0.22 + 0.25 * r) * u ** 1.6
        at_end = score.total_beats - 1e-6        # a loop has no ending: no slowing down, no last fermata
        for a, b in score.rit_marks:
            if loop and b >= at_end:
                continue
            m = (beats >= a) & (beats < b)
            u = (beats[m] - a) / max(b - a, 1e-6)
            factor[m] *= 1 - 0.3 * u ** 1.5
        fmask = np.zeros(n, dtype=bool)
        for b, d in score.fermatas:     # a fermata written in several parts counts once
            if not (loop and b + d >= at_end):
                fmask |= (beats >= b) & (beats < b + d)
        factor[fmask] *= 0.55
        factor = np.maximum(factor, 0.35)
        # very slow drift of the whole ensemble (an orchestra is not a metronome)
        drift = _smooth_noise(rng, n, GRID * 8) * 0.012
        if all(t.info.get("chip") for t in score.tracks):       # but a sound chip is
            drift *= 0
        factor *= 1 + drift
        self.beats = beats
        self.bpm = bpm * factor
        dt = (1.0 / GRID) * 60.0 / self.bpm
        self.times = np.concatenate([[0.0], np.cumsum(dt)[:-1]])

    def time(self, beat):
        return np.interp(beat, self.beats, self.times)


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _smooth_noise(rng, n, width):
    x = rng.normal(0, 1, n + 2 * width)
    w = np.hanning(width * 2 + 1)
    y = np.convolve(x, w / w.sum(), mode="same")[width:width + n]
    return y / (np.std(y) + 1e-9)


def _section_at(score, beat):
    for s in score.sections:
        if s.start - 1e-9 <= beat < s.end:
            return s
    return score.sections[-1]


def _phrases(notes, bar):
    """Splits at rests of a beat or more, or every 4 bars. Gives each note its (position 0..1, mean pitch)."""
    out = [None] * len(notes)
    if not notes:
        return out
    groups, cur = [], [0]
    for i in range(1, len(notes)):
        prev = notes[i - 1]
        gap = notes[i].beat - (prev.beat + prev.dur)
        if gap >= 1.0 - 1e-6 or notes[i].beat - notes[cur[0]].beat >= 4 * bar:
            groups.append(cur)
            cur = []
        cur.append(i)
    groups.append(cur)
    for g in groups:
        b0 = notes[g[0]].beat
        b1 = notes[g[-1]].beat + notes[g[-1]].dur
        mean = np.mean([max(p.midi for p in notes[i].pitches) for i in g])
        for i in g:
            out[i] = ((notes[i].beat - b0) / max(b1 - b0, 1e-6), mean)
    return out


def perform(score, seed: int | None = None, loop: bool = False):
    """Returns (tempo_map, {track name: [PerfNote]}, report). The same seed gives the same result."""
    seed = score.seed if seed is None else seed
    rng = np.random.default_rng(seed)
    tmap = TempoMap(score, rng, loop)
    tonic, mode, _ = parse_key(score.key)
    scale = {(tonic + s) % 12 for s in SCALES[mode]}
    bar = score.beats_per_bar
    result, report = {}, {"seed": seed, "tracks": {}}

    for ti, track in enumerate(score.tracks):
        trng = np.random.default_rng([seed, ti, 7])
        fam = track.info["family"]
        lag = LAG_MS.get(fam, 0) / 1000.0
        jscale = JITTER_SCALE.get(fam, 1.0)
        chip = bool(track.info.get("chip"))       # a sound chip is always exactly in time
        if chip:
            lag = jscale = 0.0
        n_grid = len(tmap.beats)
        player_drift = _smooth_noise(trng, n_grid, GRID * 4)   # this player's own rushing and dragging
        phr = _phrases(track.notes, bar)
        onsets = {round(n.beat * 4) for n in track.notes}
        perf, ornaments = [], 0

        for i, note in enumerate(track.notes):
            sec = _section_at(score, note.beat)
            e = sec.emotion
            beat = note.beat
            frac = beat % 1.0
            if e["swing"] > 0 and abs(frac - 0.5) < 1e-6:
                beat += e["swing"] * 0.1667
            drift_s = 0.0 if chip else np.interp(beat, tmap.beats, player_drift) * e["drift_ms"] / 1000.0
            t0 = tmap.time(beat) + lag * (1 - 0.6 * ("accent" in note.arts or "marcato" in note.arts)) \
                + drift_s + trng.normal(0, e["jitter_ms"] * jscale / 1000.0)
            t_end = tmap.time(note.beat + note.dur)
            dur = t_end - tmap.time(note.beat)

            # ---- length
            nxt = track.notes[i + 1] if i + 1 < len(track.notes) else None
            touching = nxt is not None and abs(nxt.beat - (note.beat + note.dur)) < 1e-6
            if "staccato" in note.arts:
                dur *= 0.42
            elif "tenuto" in note.arts:
                dur *= 1.0
            elif track.legato and touching:
                dur *= max(0.9, e["legato"]) + 0.03
            else:
                dur *= 0.9 if fam not in ("keys", "pluck", "mallet") else 0.96
            dur *= trng.normal(1.0, 0.035)
            if note.pedal:
                bar_end = (np.floor(note.beat / bar + 1e-9) + 1) * bar
                dur = max(dur, tmap.time(bar_end) - t0 - 0.03)
            dur = max(dur, 0.03)

            # ---- loudness
            vel = note.dyn + e["vel_offset"]
            pos = note.beat % bar
            if abs(pos) < 1e-6:
                vel += 5 * e["accent"]
            elif abs(pos - bar / 2) < 1e-6 and bar >= 4:
                vel += 2.5 * e["accent"]
            elif abs(note.beat % 1.0) > 1e-6:
                vel -= 2.5 * e["accent"]
            if "accent" in note.arts:
                vel += 13 * e["accent"]
            if "marcato" in note.arts:
                vel += 19 * e["accent"]
            u, mean_pitch = phr[i]
            top = max(p.midi for p in note.pitches)
            if not track.is_drums:
                vel += e["phrase_arc"] * 11 * (np.sin(np.pi * u) - 0.35)
                vel += float(np.clip(0.35 * (top - mean_pitch), -7, 7))
            vel += trng.normal(0, e["vel_spread"])
            if track.is_drums and top in (42, 44, 46) and abs(note.beat % 1.0) > 1e-6:
                vel -= 9   # off-beat hi-hats are lighter
            vel = float(np.clip(vel, 6, 127))

            # ---- tone
            vib = e["vibrato_cents"] * VIBRATO_SCALE.get(fam, 0.0) * trng.uniform(0.7, 1.3)
            if dur < 0.25:
                vib *= dur / 0.25
            bright = float(np.clip(e["brightness"] + (vel - 76) / 127 * 0.6, 0.05, 1.0))
            soft = e["attack_soft"] * (0.3 if "accent" in note.arts or "marcato" in note.arts else 1.0)

            pitches = sorted(note.pitches, key=lambda p: p.midi)
            roll = fam in ("keys", "pluck", "mallet") and len(pitches) > 1
            for k, p in enumerate(pitches):
                if roll:
                    off = k * trng.uniform(0.003, 0.009) * (1 + e["rubato"])
                else:
                    off = trng.normal(0, 0.004) if len(pitches) > 1 else 0.0
                v = vel + (4 if (k == len(pitches) - 1 and len(pitches) > 1) else trng.normal(0, 2.5) - 1.5 * (len(pitches) > 1))
                det = trng.normal(0, e["intonation_cents"]) if fam in INTONATION else 0.0
                perf.append(PerfNote(t0 + off, dur - off * 0.5, p.midi, float(np.clip(v, 6, 127)), det,
                                     vib, e["vibrato_rate"] * trng.uniform(0.92, 1.08), bright, soft,
                                     "staccato" in note.arts, "accent" in note.arts))

            # ---- ornament: now and then a grace note from below, before a long note near the top
            if (not track.is_drums and len(pitches) == 1 and note.dur >= 1.0 and 0.25 < u < 0.85
                    and top >= mean_pitch and trng.random() < e["ornament"]):
                g = top - 1
                while g % 12 not in scale and g > top - 3:
                    g -= 1
                perf.append(PerfNote(t0 - 0.075, 0.09, g, max(vel - 14, 10), 0, 0, 5, bright, 0))
                ornaments += 1

        # ---- drums: random ghost notes
        if track.is_drums and not chip:
            for note in list(track.notes):
                if 38 in [p.midi for p in note.pitches] and note.beat % 1.0 < 1e-6:
                    q = round((note.beat - 0.25) * 4)
                    if q not in onsets and trng.random() < 0.12 + 0.3 * _section_at(score, note.beat).emotion["swing"]:
                        t = tmap.time(note.beat - 0.25) + trng.normal(0, 0.004)
                        perf.append(PerfNote(t, 0.08, 38, float(trng.uniform(18, 30))))
                        onsets.add(q)

        perf.sort(key=lambda p: p.t)
        result[track.name] = perf
        if perf:
            report["tracks"][track.name] = {
                "notes": len(perf),
                "avg_velocity": round(float(np.mean([p.vel for p in perf])), 1),
                "ornaments_added": ornaments,
            }
    report["duration_s"] = round(float(tmap.time(score.total_beats)), 2)
    report["tempo_range_bpm"] = [round(float(tmap.bpm.min()), 1), round(float(tmap.bpm.max()), 1)]
    return tmap, result, report
