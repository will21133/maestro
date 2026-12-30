"""Built-in sounds for when no sample library is installed: physical models and additive synthesis.

They are less realistic than samples, but the tool works right after installation. Once a SoundFont
is installed it is used instead. All functions return mono float32.
"""
from __future__ import annotations

import numpy as np

from .sf2 import highpass, lowpass
from .theory import midi_to_hz

TABLE = 4096
_tables = {}


def _wavetable(kind, f, bright, sr, extra=0.0):
    nyq = sr * 0.45
    kmax = int(max(1, min(60, nyq / f)))
    # Everything that shapes the table is in the key, so a render never depends on earlier renders.
    bright = round(bright * 20) / 20
    key = (kind, kmax, bright, extra, round(f, 1) if kind in ("choir", "oboe", "bassoon") else 0)
    if key in _tables:
        return _tables[key]
    k = np.arange(1, kmax + 1)
    if kind == "saw":
        a = 1.0 / k * np.exp(-k * (1 - bright) * 0.12)
    elif kind == "brass":
        a = 1.0 / k ** (1.35 - 0.7 * bright) * np.exp(-k * (1 - bright) * 0.08)
    elif kind == "clarinet":
        a = np.where(k % 2 == 1, 1.0 / k, 0.12 / k) * np.exp(-k * (1 - bright) * 0.15)
    elif kind == "oboe":
        fk = k * f
        a = (1.0 / k ** 0.6) * (0.35 + np.exp(-((fk - 1400) / 700) ** 2)) * np.exp(-k * (1 - bright) * 0.1)
    elif kind == "bassoon":
        fk = k * f
        a = (1.0 / k ** 0.7) * (0.3 + np.exp(-((fk - 500) / 300) ** 2)) * np.exp(-k * (1 - bright) * 0.1)
    elif kind == "flute":
        a = np.array([1.0, 0.35, 0.12, 0.05, 0.02] + [0.0] * 60)[:kmax] * (0.6 + 0.4 * bright)
        a[0] = 1.0
    elif kind == "choir":
        fk = k * f
        F = [(800, 1150, 2900), (350, 600, 2400)][int(extra)]
        form = (np.exp(-((fk - F[0]) / 130) ** 2) + 0.6 * np.exp(-((fk - F[1]) / 160) ** 2)
                + 0.25 * np.exp(-((fk - F[2]) / 220) ** 2))
        a = (0.15 / k + form) * np.exp(-k * (1 - bright) * 0.05)
    elif kind == "organ":
        a = np.zeros(kmax)
        for h, v in [(1, 1), (2, 0.8), (3, 0.5), (4, 0.4), (6, 0.2), (8, 0.15)]:
            if h <= kmax:
                a[h - 1] = v
    elif kind == "square":
        a = np.where(k % 2 == 1, 1.0 / k, 0.0)
    else:
        a = np.zeros(kmax)
        a[0] = 1
    x = np.arange(TABLE) / TABLE
    tab = (a[:, None] * np.sin(2 * np.pi * k[:, None] * x[None, :])).sum(axis=0)
    tab = (tab / (np.max(np.abs(tab)) + 1e-9)).astype(np.float32)
    _tables[key] = tab
    return tab


def _phase(f, n, sr, pn, rng, scoop=0.0):
    t = np.arange(n) / sr
    cents = np.full(n, pn.detune)
    if pn.vibrato > 0:
        ramp = np.clip((t - 0.2) / 0.4, 0, 1)
        cents += pn.vibrato * ramp * np.sin(2 * np.pi * pn.vib_rate * t + rng.uniform(0, 6.3))
    if scoop:
        cents += scoop * np.exp(-t / 0.035)
    inst = f * 2 ** (cents / 1200)
    return np.cumsum(inst) / sr, t


def _lookup(tab, cycles):
    p = (cycles % 1.0) * TABLE
    i = p.astype(np.int64)
    fr = (p - i).astype(np.float32)
    return tab[i] * (1 - fr) + tab[(i + 1) % TABLE] * fr


def _adsr(t, dur, a, d, s, r):
    env = np.where(t < a, t / max(a, 1e-4), s + (1 - s) * np.exp(-(t - a) / max(d, 1e-4)))
    off = t >= dur
    if off.any():
        i = np.argmax(off)
        lvl = env[i]
        env[off] = lvl * np.exp(-(t[off] - dur) / max(r / 4.6, 1e-4))
    return env.astype(np.float32)


def _ks(f, n, sr, decay, bright, rng):
    """Karplus-Strong string in blocks, made at a sample rate that divides the period, then resampled."""
    N = max(2, int(round(sr / f)))
    sr2 = N * f
    n2 = int(n * sr2 / sr) + N + 2
    y = np.zeros(n2, dtype=np.float32)
    exc = rng.uniform(-1, 1, N).astype(np.float32)
    exc = lowpass(exc, 800 + 9000 * bright, sr2) * 2
    y[:N] = exc
    rho = decay ** (1.0 / f)
    s = 0.35 + 0.15 * bright
    i = N
    while i < n2:
        j = min(i + N, n2)
        m = j - i
        a = y[i - N:i - N + m]
        b = y[i - N - 1:i - N - 1 + m] if i - N - 1 >= 0 else np.concatenate([[0], y[:m - 1]])
        y[i:j] = rho * ((1 - s) * a + s * b)
        i = j
    src = np.arange(n) * (sr2 / sr)
    return np.interp(src, np.arange(n2), y).astype(np.float32)


def render(model, pn, sr, info, rng):
    f = midi_to_hz(pn.pitch)
    b = pn.brightness
    amp = (pn.vel / 127.0) ** 1.6
    soft = pn.attack_soft

    if model == "piano":
        tau = float(np.clip(4.0 * 2 ** (-(pn.pitch - 40) / 16), 0.35, 9))
        rel = 0.18
        n = int((pn.dur + rel + 0.05) * sr)
        t = np.arange(n) / sr
        B = 0.00012 * 2 ** ((pn.pitch - 60) / 22)
        y = np.zeros(n)
        for k in range(1, 17):
            fk = k * f * np.sqrt(1 + B * k * k)
            if fk > sr * 0.45:
                break
            ak = 1.0 / k ** (1.3 - 0.5 * b) * np.exp(-k * (1 - b) * 0.25)
            tk = tau / (1 + 0.35 * k)
            env = 0.65 * np.exp(-t / (tk * 0.22)) + 0.35 * np.exp(-t / tk)
            y += ak * env * (np.sin(2 * np.pi * fk * t) + 0.7 * np.sin(2 * np.pi * fk * 1.0004 * t + k))
        ham = rng.normal(0, 1, min(n, int(0.01 * sr)))
        ham = lowpass(ham.astype(np.float32), 2000 + 4000 * b, sr) * np.linspace(1, 0, len(ham))
        y[:len(ham)] += ham * 0.4 * b
        off = t >= pn.dur
        y[off] *= np.exp(-(t[off] - pn.dur) / 0.06)
        return (y * amp * 0.22).astype(np.float32)

    if model == "epiano":
        n = int((pn.dur + 0.4) * sr)
        t = np.arange(n) / sr
        y = np.sin(2 * np.pi * f * t) * np.exp(-t / 2.5) + 0.3 * b * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t / 0.8)
        y += 0.15 * b * np.sin(2 * np.pi * f * 7.0 * t) * np.exp(-t / 0.05)
        y *= _adsr(t, pn.dur, 0.002, 10, 1, 0.3)
        return (y * amp * 0.35).astype(np.float32)

    if model in ("celesta", "glock", "musicbox", "vibes", "marimba"):
        ratios = {"celesta": [(1, 1, 1.2), (2, .25, .5), (3, .1, .3), (4.1, .08, .2)],
                  "glock": [(1, 1, 2.0), (2.71, .3, .8), (5.15, .15, .4), (8.43, .08, .2)],
                  "musicbox": [(1, 1, 1.5), (3.01, .25, .5), (5.9, .1, .2)],
                  "vibes": [(1, 1, 2.5), (4.0, .3, .6), (10.0, .05, .2)],
                  "marimba": [(1, 1, .5), (3.9, .25, .1), (9.8, .08, .04)]}[model]
        ring = max(r[2] for r in ratios)
        n = int((max(pn.dur, ring * 0.8) + ring) * sr)
        t = np.arange(n) / sr
        y = np.zeros(n)
        for r, a, d in ratios:
            if f * r < sr * 0.45:
                y += a * (0.5 + 0.5 * b) ** (r > 1) * np.sin(2 * np.pi * f * r * t) * np.exp(-t / d)
        if model == "vibes":
            y *= 1 + 0.25 * np.sin(2 * np.pi * 5.5 * t)
        y *= np.clip(t / 0.001, 0, 1)
        return (y * amp * 0.3).astype(np.float32)

    if model in ("pluck", "harp", "pizz", "bass"):
        decay = {"pluck": 0.25, "harp": 0.4, "pizz": 0.05, "bass": 0.3}[model]
        ring = {"pluck": 3.0, "harp": 4.0, "pizz": 0.6, "bass": 2.0}[model]
        length = pn.dur + 0.15 if model in ("pizz", "bass", "pluck") else max(pn.dur, ring)
        n = int((min(length, ring) + 0.2) * sr)
        y = _ks(f, n, sr, decay ** (1 / 1.0), b if model != "bass" else b * 0.5, rng)
        t = np.arange(n) / sr
        if model in ("pluck", "bass", "pizz"):
            off = t >= pn.dur
            y[off] *= np.exp(-(t[off] - pn.dur) / 0.05)
        if model == "bass":
            y += 0.5 * np.sin(2 * np.pi * f * t) * np.exp(-t / 1.5) * _adsr(t, pn.dur, 0.005, 9, 1, 0.08)
        y[-int(0.01 * sr):] *= np.linspace(1, 0, int(0.01 * sr))
        return (y * amp * 0.5).astype(np.float32)

    if model == "strings":
        voices = int(info.get("voices", 3))
        slow = info.get("slow", False)
        a = (0.07 if not pn.accent else 0.02) + soft * 0.3 + (0.15 if slow else 0)
        if pn.staccato:
            a = 0.01
        rel = 0.25 + soft * 0.25
        n = int((pn.dur + rel) * sr)
        y = np.zeros(n, dtype=np.float32)
        tab = _wavetable("saw", f, b, sr)
        for v in range(voices):
            det = 0 if voices == 1 else (v - (voices - 1) / 2) * 7 + rng.normal(0, 2)
            pv = type(pn)(**{**pn.__dict__, "detune": pn.detune + det})
            cyc, t = _phase(f, n, sr, pv, rng)
            y += _lookup(tab, cyc + rng.random())
        y /= np.sqrt(voices)
        t = np.arange(n) / sr
        bow = highpass(rng.normal(0, 1, n).astype(np.float32), 2500, sr) * 0.03 * b
        y += bow
        if info.get("tremolo"):
            y *= 0.75 + 0.25 * np.sin(2 * np.pi * 11 * t + rng.random() * 6)
        y *= _adsr(t, pn.dur, a, 0.6, 0.85, rel)
        y = lowpass(y, 1500 + 9000 * b, sr)
        return (y * amp * 0.12).astype(np.float32)

    if model == "choir":
        voices = 4
        vowel = 1 if info.get("vowel") == "oo" else 0
        a = 0.18 + soft * 0.3
        rel = 0.4
        n = int((pn.dur + rel) * sr)
        tab = _wavetable("choir", f, b, sr, vowel)
        y = np.zeros(n, dtype=np.float32)
        for v in range(voices):
            pv = type(pn)(**{**pn.__dict__, "detune": pn.detune + rng.normal(0, 9)})
            cyc, t = _phase(f, n, sr, pv, rng)
            y += _lookup(tab, cyc + rng.random())
        t = np.arange(n) / sr
        y = y / 2 + lowpass(rng.normal(0, 1, n).astype(np.float32), 3000, sr) * 0.02
        y *= _adsr(t, pn.dur, a, 1.0, 0.9, rel)
        return (y * amp * 0.11).astype(np.float32)

    if model == "brass":
        dark = info.get("dark", 0.0)
        bb = float(np.clip(b - dark * 0.5, 0.05, 1))
        voices = int(info.get("voices", 1))
        a = (0.045 if not pn.accent else 0.02) + soft * 0.12
        rel = 0.18
        n = int((pn.dur + rel) * sr)
        t = np.arange(n) / sr
        env = _adsr(t, pn.dur, a, 0.3, 0.8, rel)
        dark_tab = _wavetable("brass", f, bb * 0.35, sr)
        br_tab = _wavetable("brass", f, min(1, bb + 0.2), sr)
        y = np.zeros(n, dtype=np.float32)
        for v in range(voices):
            pv = type(pn)(**{**pn.__dict__, "detune": pn.detune + (v * 6 - 3 if voices > 1 else 0)})
            cyc, _ = _phase(f, n, sr, pv, rng, scoop=-25 * (1 - pn.accent * 0.5))
            mixw = np.clip(env * (0.4 + 0.8 * bb), 0, 1)
            y += _lookup(dark_tab, cyc) * (1 - mixw) + _lookup(br_tab, cyc) * mixw
        y = y * env / np.sqrt(voices)
        return (y * amp * 0.45).astype(np.float32)

    if model in ("oboe", "clarinet", "bassoon", "flute"):
        kind = model
        breath = info.get("breath", 0.06 if model == "flute" else 0.025)
        a = 0.03 + soft * 0.1 + (0.02 if model == "flute" else 0)
        rel = 0.12
        n = int((pn.dur + rel) * sr)
        cyc, t = _phase(f, n, sr, pn, rng)
        y = _lookup(_wavetable(kind, f, b, sr), cyc)
        noise = rng.normal(0, 1, n).astype(np.float32)
        noise = lowpass(highpass(noise, f * 0.8, sr), f * 3 + 2000, sr)
        y = y + noise * breath * 3
        chiff = np.exp(-t / 0.03) * 0.3 * (model == "flute")
        y += noise * chiff
        y *= _adsr(t, pn.dur, a, 0.5, 0.9, rel)
        return (y * amp * 0.3).astype(np.float32)

    if model == "organ":
        n = int((pn.dur + 0.08) * sr)
        cyc, t = _phase(f, n, sr, pn, rng)
        tab = _wavetable("organ", f, b, sr)
        y = _lookup(tab, cyc) + 0.5 * _lookup(tab, cyc * 1.0015)
        y *= _adsr(t, pn.dur, 0.01, 1, 1, 0.08)
        return (y * amp * 0.15).astype(np.float32)

    if model in ("pad", "lead"):
        rel = 1.0 if model == "pad" else 0.15
        n = int((pn.dur + rel) * sr)
        tab = _wavetable("saw", f, b * (0.5 if model == "pad" else 1), sr)
        y = np.zeros(n, dtype=np.float32)
        nv = 4 if model == "pad" else 2
        for v in range(nv):
            pv = type(pn)(**{**pn.__dict__, "detune": pn.detune + (v - nv / 2) * 8})
            cyc, t = _phase(f, n, sr, pv, rng)
            y += _lookup(tab, cyc + rng.random())
        t = np.arange(n) / sr
        y *= _adsr(t, pn.dur, 0.5 + soft if model == "pad" else 0.01, 1, 0.9, rel)
        if model == "pad":
            y = lowpass(y, 800 + 4000 * b, sr)
        return (y * amp * 0.12).astype(np.float32)

    if model == "timpani":
        n = int((max(pn.dur, 1.2) + 0.5) * sr)
        t = np.arange(n) / sr
        fsw = f * (1 + 0.04 * np.exp(-t / 0.05))
        ph = np.cumsum(fsw) / sr
        y = np.zeros(n)
        for r, a_, d in [(1, 1, 1.6), (1.5, .5, .9), (1.98, .3, .6), (2.44, .15, .4)]:
            y += a_ * np.sin(2 * np.pi * r * ph) * np.exp(-t / d)
        hit = lowpass(rng.normal(0, 1, n).astype(np.float32), 600 + 1500 * b, sr) * np.exp(-t / 0.03)
        y += hit * 0.6
        return (y * amp * 0.28).astype(np.float32)

    if model == "taiko":
        n = int(1.4 * sr)
        t = np.arange(n) / sr
        f0 = 45 + (pn.pitch - 36) * 2.5
        ph = np.cumsum(f0 * (1 + 0.8 * np.exp(-t / 0.04))) / sr
        y = np.sin(2 * np.pi * ph) * np.exp(-t / 0.45)
        y += 0.4 * np.sin(2 * np.pi * ph * 2.3) * np.exp(-t / 0.15)
        hit = lowpass(rng.normal(0, 1, n).astype(np.float32), 1200 + 2000 * b, sr) * np.exp(-t / 0.05)
        y += hit * 0.7
        return (y * amp * 0.28).astype(np.float32)

    if model == "drums":
        return _drum(pn.pitch, amp, b, sr, rng)

    if model == "chip":
        return _chip(f, pn, amp, sr, float(info["duty"]))

    if model == "chip_drums":
        return _chip_drum(pn.pitch, amp, sr, rng)

    # unknown model: plain sine
    n = int((pn.dur + 0.1) * sr)
    cyc, t = _phase(f, n, sr, pn, rng)
    return (np.sin(2 * np.pi * cyc) * _adsr(t, pn.dur, 0.01, 1, 1, 0.1) * amp * 0.3).astype(np.float32)


FRAME = 60          # an old console changes the volume of a note 60 times a second, in 15 steps


def _steps(env, t):
    """The envelope as such a chip can play it. The edges are softened a little, against clicks."""
    held = env[np.minimum((np.floor(t * FRAME) / FRAME * (len(t) / (t[-1] + 1e-9))).astype(np.int64), len(t) - 1)]
    held = np.round(held * 15) / 15
    k = 32
    return np.convolve(np.concatenate([np.zeros(k - 1), held]), np.ones(k) / k, "valid")


def _pulse(cyc, step, duty):
    """A pulse wave whose edges are rounded over two samples (PolyBLEP), so that high notes do not whistle."""
    def blep(p):
        up, down = p < step, p > 1 - step
        x, y = p / step, (p - 1) / step
        return np.where(up, x + x - x * x - 1, np.where(down, y * y + y + y + 1, 0))
    p = cyc % 1.0
    y = np.where(p < duty, 1.0, -1.0) + blep(p) - blep((p - duty) % 1.0)
    return y - (2 * duty - 1)


def _chip(f, pn, amp, sr, duty):
    rel = 0.03
    n = int((pn.dur + rel + 0.01) * sr)
    t = np.arange(n) / sr
    cents = pn.vibrato * 1.6 * np.clip((t - 0.18) / 0.1, 0, 1) * np.sin(2 * np.pi * 6 * t)
    inst = f * 2 ** (cents / 1200) / sr
    cyc = np.cumsum(inst)
    if duty:
        env = np.where(t < pn.dur, 0.62 + 0.38 * np.exp(-t / 0.09), 0)
        y = _pulse(cyc, inst, duty) * _steps(env, t) * 0.17
    else:                # the triangle has 16 levels and no volume control: loud or silent
        p = cyc % 1.0
        y = np.round((4 * np.abs(p - 0.5) - 1) * 7.5 + 0.5) / 7.5 - 0.5 / 7.5
        y = lowpass(y.astype(np.float32), 12000, sr) * _steps(np.where(t < pn.dur, 1.0, 0), t) * 0.3
    return (y * amp).astype(np.float32)


def _chip_drum(key, amp, sr, rng):
    """Drums of a noise channel, with a short falling tone below for the drums that need weight."""
    def noise(n, rate):
        # one random level is held for several samples: that gives the noise its pitch
        held = rng.choice([-1.0, 1.0], int(n * rate / sr) + 2)
        return held[(np.arange(n) * rate / sr).astype(np.int64)]

    def drop(n, hi, lo, fall):
        t = np.arange(n) / sr
        return 2 * np.abs(2 * (np.cumsum(lo + (hi - lo) * np.exp(-t / fall)) / sr % 1.0) - 1) - 1

    #         seconds, noise rate, noise decay, noise level, tone (from, to, fall, decay, level)
    kinds = {"kick": (0.22, 2200, 0.012, 0.5, (260, 45, 0.028, 0.09, 1.3)),
             "snare": (0.24, 9000, 0.065, 0.75, (330, 160, 0.02, 0.04, 0.6)),
             "hat": (0.07, 22000, 0.014, 0.34, None), "ohat": (0.26, 20000, 0.08, 0.34, None),
             "crash": (0.9, 14000, 0.28, 0.5, None), "tom": (0.26, 3000, 0.01, 0.3, (0, 0, 0.06, 0.1, 1.0))}
    kind = ("kick" if key in (35, 36) else "snare" if key in (37, 38, 39, 40) else "ohat" if key == 46 else
            "crash" if key in (49, 52, 55, 57) else "tom" if key in (41, 43, 45, 47, 48, 50) else "hat")
    length, rate, decay, level, tone = kinds[kind]
    n = int(length * sr)
    t = np.arange(n) / sr
    y = noise(n, rate) * _steps(np.exp(-t / decay), t) * level
    if tone:
        hi, lo, fall, ring, loud = tone
        if kind == "tom":
            lo = {41: 70, 43: 85, 45: 105, 47: 125, 48: 150, 50: 180}[key]
            hi = lo * 2.2
        y = y + drop(n, hi, lo, fall) * _steps(np.exp(-t / ring), t) * loud
    y[-64:] *= np.linspace(1, 0, 64)
    return (y * amp * 0.4).astype(np.float32)


def _drum(key, amp, b, sr, rng):
    def noise(n):
        return rng.normal(0, 1, n).astype(np.float32)

    if key in (35, 36):
        n = int(0.6 * sr)
        t = np.arange(n) / sr
        ph = np.cumsum(48 + 110 * np.exp(-t / 0.035)) / sr
        y = np.sin(2 * np.pi * ph) * np.exp(-t / 0.28)
        y[:int(0.004 * sr)] += noise(int(0.004 * sr)) * 0.3
        return (y * amp * 0.9).astype(np.float32)
    if key in (38, 40):
        n = int(0.4 * sr)
        t = np.arange(n) / sr
        tone = np.sin(2 * np.pi * np.cumsum(185 + 60 * np.exp(-t / 0.01)) / sr) * np.exp(-t / 0.07)
        sn = highpass(noise(n), 1500, sr) * np.exp(-t / (0.12 + 0.06 * b))
        return ((tone * 0.6 + sn * 0.7) * amp * 0.6).astype(np.float32)
    if key == 37:
        n = int(0.08 * sr)
        t = np.arange(n) / sr
        y = np.sin(2 * np.pi * 1700 * t) * np.exp(-t / 0.012) + highpass(noise(n), 2000, sr) * np.exp(-t / 0.008)
        return (y * amp * 0.4).astype(np.float32)
    if key == 39:
        n = int(0.35 * sr)
        t = np.arange(n) / sr
        env = sum(np.where(t >= d, np.exp(-(t - d) / 0.008), 0) for d in (0, 0.01, 0.021)) + 0.5 * np.exp(-t / 0.12) * (t > 0.03)
        y = lowpass(highpass(noise(n), 900, sr), 3000, sr) * env
        return (y * amp * 0.6).astype(np.float32)
    if key in (42, 44, 46):
        dec = {42: 0.045, 44: 0.03, 46: 0.35}[key]
        n = int((dec * 5 + 0.05) * sr)
        t = np.arange(n) / sr
        y = highpass(noise(n), 7000, sr) * np.exp(-t / dec)
        return (y * amp * 0.35).astype(np.float32)
    if key in (49, 57, 52, 55):
        n = int(3.0 * sr)
        t = np.arange(n) / sr
        y = highpass(noise(n), 3500, sr) * (0.7 * np.exp(-t / 1.2) + 0.3 * np.exp(-t / 0.15))
        for fr in (3200, 4870, 6110):
            y += 0.05 * np.sin(2 * np.pi * fr * t + rng.random() * 6) * np.exp(-t / 0.8)
        return (y * amp * 0.35).astype(np.float32)
    if key in (51, 53, 59):
        n = int(1.5 * sr)
        t = np.arange(n) / sr
        y = highpass(noise(n), 5000, sr) * np.exp(-t / 0.7) * 0.5 + 0.2 * np.sin(2 * np.pi * 3500 * t) * np.exp(-t / 0.5)
        return (y * amp * 0.3).astype(np.float32)
    if key in (41, 43, 45, 47, 48, 50):
        f = {41: 70, 43: 85, 45: 105, 47: 125, 48: 150, 50: 180}[key]
        n = int(0.8 * sr)
        t = np.arange(n) / sr
        ph = np.cumsum(f * (1 + 0.5 * np.exp(-t / 0.05))) / sr
        y = np.sin(2 * np.pi * ph) * np.exp(-t / 0.3) + lowpass(noise(n), 2000, sr) * np.exp(-t / 0.02) * 0.4
        return (y * amp * 0.7).astype(np.float32)
    if key == 54:
        n = int(0.3 * sr)
        t = np.arange(n) / sr
        y = highpass(noise(n), 6000, sr) * np.exp(-t / 0.08)
        return (y * amp * 0.35).astype(np.float32)
    if key == 56:
        n = int(0.4 * sr)
        t = np.arange(n) / sr
        y = (np.sign(np.sin(2 * np.pi * 540 * t)) + np.sign(np.sin(2 * np.pi * 800 * t))) * np.exp(-t / 0.08)
        return (lowpass(y.astype(np.float32), 3000, sr) * amp * 0.15).astype(np.float32)
    n = int(0.2 * sr)
    t = np.arange(n) / sr
    return (highpass(noise(n), 3000, sr) * np.exp(-t / 0.05) * amp * 0.3).astype(np.float32)
