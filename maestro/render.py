"""Turns a performance into sound: choose the source, render every note, pan, reverb, master."""
from __future__ import annotations

import glob
import os

import numpy as np

from . import synth
from .i18n import T
from .sf2 import SF2Instrument, SoundFont, highpass, lowpass
from .wavlib import WavFolderInstrument, write_wav

SR = 44100
TARGET_LUFS = -16.0        # usual level for music in games and on streaming services
PRE = 0.25     # silence at the start (seconds), room for grace notes and early entries

REVERB_FAMILY = {"drums": 0.55, "drums_pitched": 0.8, "bass": 0.5, "keys": 0.9, "strings": 1.15,
                 "choir": 1.3, "brass": 1.0, "woodwind": 1.0, "pluck": 1.0, "mallet": 1.1,
                 "timpani": 0.9, "synth": 1.0}
DRUM_PAN = {42: 0.3, 44: 0.3, 46: 0.3, 49: -0.35, 57: 0.4, 51: 0.35, 50: -0.25, 48: -0.1,
            47: 0.05, 45: 0.15, 43: 0.3, 41: 0.35, 54: 0.4, 56: -0.3}


class Cancelled(Exception):
    """The user stopped the render."""


def find_default_soundfont():
    """The largest installed General MIDI SoundFont. Single-instrument libraries only count if alone."""
    from .paths import samples_dir
    files = sorted(glob.glob(os.path.join(glob.escape(samples_dir()), "**", "*.sf2"), recursive=True),
                   key=lambda p: (-os.path.getsize(p), p))
    usable = []
    for path in files:
        try:
            sf = SoundFont.open(path)
        except (ValueError, OSError):
            continue
        if sum(1 for bank, _ in sf.presets if bank == 0) >= 100:
            return path
        usable.append(path)
    return usable[0] if usable else None


class Backend:
    def __init__(self, track, default_sf, sr):
        self.track, self.sr = track, sr
        self.kind, self.inst = "synth", None
        self.desc = T(f"built-in synth ({track.info['model']})", f"内置合成（{track.info['model']}）")
        if track.sample_dir:
            self.inst = WavFolderInstrument(track.sample_dir)
            self.kind = "wav"
            self.desc = T(f"WAV samples {self.inst.name} ({len(self.inst.samples)} files)",
                          f"WAV 采样 {self.inst.name}（{len(self.inst.samples)} 个文件）")
            return
        # The sounds of an old console are not in a sample library, unless the score names one
        sf_path = track.soundfont or (None if track.info.get("chip") else default_sf)
        if sf_path and track.soundfont != "none":
            try:
                sf = SoundFont.open(sf_path)
                bank = track.bank if track.bank is not None else track.info.get("bank", 0)
                prog = track.program if track.program is not None else track.info["program"]
                self.inst = SF2Instrument(sf, bank, prog)
                self.kind = "sf2"
                self.desc = f"{os.path.basename(sf_path)}: {self.inst.name}"
            except KeyError as e:
                self.desc += f" ({e.args[0]})"

    def render(self, pn, rng):
        if self.inst is not None:
            return self.inst.render(pn, self.sr, rng)
        return synth.render(self.track.info["model"], pn, self.sr, self.track.info, rng)


def _pan(y, p):
    a = (np.clip(p, -1, 1) + 1) * np.pi / 4
    return np.vstack([y * np.cos(a), y * np.sin(a)])


def make_ir(rt, sr, rng, size=1.0):
    n = int(min(rt * 1.2, 6) * sr)
    t = np.arange(n) / sr
    ir = np.zeros((2, n), dtype=np.float32)
    pre = int(0.018 * size * sr)
    for c in range(2):
        nz = rng.normal(0, 1, n).astype(np.float32)
        dark = lowpass(nz, 3500, sr)
        bright = highpass(nz, 3500, sr)
        tail = dark * 10 ** (-3 * t / rt) + 0.5 * bright * 10 ** (-3 * t / (rt * 0.45))
        tail *= np.clip(t / 0.06, 0, 1)
        ir[c, pre:] = tail[: n - pre]
        for _ in range(12):       # early reflections
            d = int(rng.uniform(0.005, 0.08) * sr) + pre
            if d < n:
                ir[c, d] += rng.uniform(0.2, 0.6) * rng.choice([-1, 1])
    ir /= np.sqrt(np.sum(ir ** 2, axis=1, keepdims=True)) + 1e-9
    return ir


def _fft_size(n):
    """Smallest size >= n made of small primes, which is often much less than the next power of two."""
    best = 1 << int(np.ceil(np.log2(n)))
    for odd in (9, 5, 3, 15):
        size = odd << max(0, int(np.ceil(np.log2(n / odd))))
        if size >= n:
            best = min(best, size)
    return best


def _fftconv(x, h):
    nfft = _fft_size(len(x) + len(h) - 1)
    return np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(h, nfft), nfft)[:len(x)].astype(np.float32)


def stem_filenames(names):
    """One safe and unique file name per track."""
    out, used = {}, set()
    for name in names:
        base = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)[:60] or "track"
        fn, n = base, 2
        while fn.lower() in used:
            fn, n = f"{base}_{n}", n + 1
        used.add(fn.lower())
        out[name] = fn + ".wav"
    return out


def render_mix(score, perf, tmap, stems_dir=None, sr=SR, soundfont=None, log=print, seed=0,
               progress=None, cancelled=None, loop=False):
    """Returns (stereo mix, info). With stems_dir, one WAV per track is written there.
    With loop, the sound ends exactly where it begins again: what rings on after the end is heard at the start."""
    progress = progress or (lambda f: None)
    cancelled = cancelled or (lambda: False)
    rng = np.random.default_rng([seed, 99])
    default_sf = soundfont or find_default_soundfont()
    end_t = max([p.t + p.dur for ps in perf.values() for p in ps] + [tmap.time(score.total_beats)])
    rt = max(s.emotion["reverb_time"] for s in score.sections)
    N = int((end_t + PRE + rt + 1.0) * sr)
    ir = make_ir(rt, sr, rng)
    round_n = int(round(float(tmap.time(score.total_beats)) * sr)) if loop else 0
    if loop:
        N = int((end_t + PRE + 1.0) * sr) + ir.shape[1]
    master = np.zeros((2, round_n if loop else N), dtype=np.float32)
    # the reverb amount of each section, by time
    sec_times = np.array([tmap.time(s.start) for s in score.sections])
    sec_amount = [s.emotion["reverb"] for s in score.sections]

    tracks = [t for t in score.tracks if perf.get(t.name)]
    total = sum(len(perf[t.name]) for t in tracks) or 1
    done, sources, real, raw_stems = 0, {}, False, {}
    files = stem_filenames([t.name for t in tracks])
    try:
        for ti, track in enumerate(tracks):
            notes = perf[track.name]
            be = Backend(track, default_sf, sr)
            trng = np.random.default_rng([seed, ti, 101])
            sources[track.name] = be.desc
            real = real or be.kind != "synth" or bool(track.info.get("chip"))
            log(f"  {track.name:<16} {len(notes):>4} " + T("notes", "个音") + f"  {be.desc}")
            buf = np.zeros((2, N), dtype=np.float32)
            wet = np.zeros((2, N), dtype=np.float32)
            fam = track.info["family"]
            for pn in notes:
                if cancelled():
                    raise Cancelled()
                y = be.render(pn, trng)
                if y.ndim == 1:
                    p = DRUM_PAN.get(pn.pitch, 0.0) if track.is_drums else 0.0
                    if fam in ("strings", "choir") and len(notes) > 1:
                        p += trng.normal(0, 0.05)
                    y = _pan(y, p)
                i0 = int((pn.t + PRE) * sr)
                if i0 < 0:
                    y = y[:, -i0:]
                    i0 = 0
                i1 = min(N, i0 + y.shape[1])
                seg = y[:, : i1 - i0]
                buf[:, i0:i1] += seg
                if track.reverb is not None:
                    amt = track.reverb
                else:
                    amt = sec_amount[max(0, int(np.searchsorted(sec_times, pn.t, "right")) - 1)]
                    amt *= 0.2 if track.info.get("chip") else REVERB_FAMILY.get(fam, 1.0)
                wet[:, i0:i1] += seg * amt
                done += 1
                progress(0.92 * done / total)
            # balance, volume and the reverb of this track
            p = float(np.clip(track.pan, -1, 1))
            gains = np.cos((p + 1) * np.pi / 4) * np.sqrt(2), np.sin((p + 1) * np.pi / 4) * np.sqrt(2)
            for c in (0, 1):
                if cancelled():
                    raise Cancelled()
                buf[c] = (buf[c] + _fftconv(wet[c], ir[c]) * 0.9) * (gains[c] * track.volume)
            del wet
            if loop:
                buf = _wrap(buf, int(PRE * sr), round_n)
            master += buf
            if stems_dir:            # the final level is known only after mastering
                os.makedirs(stems_dir, exist_ok=True)
                raw_stems[track.name] = os.path.join(stems_dir, files[track.name] + ".npy")
                np.save(raw_stems[track.name], buf)
            del buf

        log("  " + T("mastering", "母带处理"))
        mix, gain = _master(master, sr, loop)
        del master
        # All pieces come out equally loud. Quiet ones with high peaks stay below the target: no hard limiting.
        level = loudness(mix, sr)
        trim = np.float32(min(1.0, 10 ** ((TARGET_LUFS - level) / 20)))
        mix *= trim
        gain = gain * trim
        level += 20 * float(np.log10(trim))
        length = round_n if loop else _trimmed_length(mix, sr)
        finish = (lambda x: x) if loop else (lambda x: _fade(x, length, sr))
        if raw_stems:
            # Stems follow the gain of the bus compressor, so that together they sound like the mix.
            peak = 0.0
            for path in raw_stems.values():
                peak = max(peak, float(np.max(np.abs(np.load(path, mmap_mode="r") * gain))))
            gain = gain * min(1.12, 0.98 / max(peak, 1e-9))
            for i, (name, path) in enumerate(raw_stems.items()):
                if cancelled():
                    raise Cancelled()
                write_wav(os.path.join(stems_dir, files[name]), finish(np.load(path) * gain), sr, loop)
                os.remove(path)
                progress(0.93 + 0.06 * (i + 1) / len(raw_stems))
    finally:
        for path in raw_stems.values():
            if os.path.exists(path):
                os.remove(path)
    mix = finish(mix)
    info = {"sound_sources": sources, "using_real_samples": real, "stem_files": files if stems_dir else {},
            "loudness_lufs": round(level, 1),
            "peak_dbfs": round(20 * np.log10(float(np.max(np.abs(mix))) + 1e-9), 1)}
    return mix, info


def _wrap(x, start, n):
    """Winds a recording around a circle of n samples. What comes before `start` is heard at the end of the round."""
    out = np.zeros((x.shape[0], n), dtype=x.dtype)
    pos = -start % n
    i = 0
    while i < x.shape[1]:
        k = min(n - pos, x.shape[1] - i)
        out[:, pos:pos + k] += x[:, i:i + k]
        i, pos = i + k, 0
    return out


def _trimmed_length(x, sr):
    nz = np.nonzero(np.abs(x).max(axis=0) > 1e-4)[0]
    return min(x.shape[1], int(nz[-1]) + int(0.2 * sr)) if len(nz) else x.shape[1]


def _fade(x, length, sr):
    x = x[:, :length]
    n = min(int(0.05 * sr), x.shape[1])
    x[:, -n:] *= np.linspace(1, 0, n, dtype=np.float32)
    return x


def _master(x, sr, loop=False):
    """Gentle bus compression (2:1 above a threshold), peak level and soft clipping. Returns (mix, gain curve)."""
    hop = 1024
    n = x.shape[1]
    frames = int(np.ceil(n / hop))
    if loop:        # frames that fit the round exactly, so that the gain joins up as well
        edges = np.linspace(0, n, frames + 1).astype(int)
        rms = np.sqrt(np.add.reduceat(np.mean(x ** 2, axis=0), edges[:-1]) / np.diff(edges) + 1e-12)
    else:
        pad = np.pad(x, ((0, 0), (0, frames * hop - n)))
        rms = np.sqrt(np.mean(pad.reshape(2, frames, hop) ** 2, axis=(0, 2)) + 1e-12)
    ref = np.percentile(rms[rms > 1e-5], 95) if np.any(rms > 1e-5) else 1.0
    thr = ref * 0.5
    over = np.maximum(rms / thr, 1.0)
    gain = over ** (-0.5)
    k = 12
    gain = np.convolve(np.pad(gain, (k, k), mode="wrap" if loop else "edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:-k]
    if loop:
        g = np.interp(np.arange(n), (edges[:-1] + edges[1:]) / 2, gain, period=n).astype(np.float32)
    else:
        g = np.interp(np.arange(n), np.arange(frames) * hop + hop / 2, gain).astype(np.float32)
    y = x * g
    norm = 0.89 / (float(np.max(np.abs(y))) + 1e-9)
    y = np.tanh(y * norm * 1.05) / np.tanh(1.05)
    return y.astype(np.float32), g * np.float32(norm)


def loudness(x, sr=SR):
    """Integrated loudness in LUFS (ITU-R BS.1770: K-weighting, 400 ms blocks, two gates)."""
    n = x.shape[1]
    block, hop = int(0.4 * sr), int(0.1 * sr)
    if n < block:
        return -70.0
    # the two K-weighting filters as magnitude responses, taken from their published 48 kHz coefficients
    nfft = _fft_size(n + sr)
    w = np.exp(-2j * np.pi * np.minimum(np.fft.rfftfreq(nfft, 1 / sr), 23999) / 48000)
    h = ((1.53512485958697 - 2.69169618940638 * w + 1.19839281085285 * w ** 2)
         / (1 - 1.69065929318241 * w + 0.73248077421585 * w ** 2)
         * (1 - 2 * w + w ** 2) / (1 - 1.99004745483398 * w + 0.99007225036621 * w ** 2))
    power = np.zeros(n)
    for c in range(x.shape[0]):
        power += np.fft.irfft(np.fft.rfft(x[c], nfft) * np.abs(h), nfft)[:n] ** 2
    cum = np.concatenate([[0.0], np.cumsum(power)])
    starts = np.arange(0, n - block + 1, hop)
    z = (cum[starts + block] - cum[starts]) / block
    lk = -0.691 + 10 * np.log10(z + 1e-12)
    z = z[lk > -70]
    if not len(z):
        return -70.0
    rel = -0.691 + 10 * np.log10(z.mean()) - 10
    z = z[-0.691 + 10 * np.log10(z) > rel]
    return float(-0.691 + 10 * np.log10(z.mean()))
