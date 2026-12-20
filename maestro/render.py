"""把演奏渲染成声音并混音：选音源 → 逐音渲染 → 声像 → 混响 → 母带。"""
from __future__ import annotations

import glob
import os

import numpy as np

from . import synth
from .sf2 import SF2Instrument, SoundFont, highpass, lowpass
from .wavlib import WavFolderInstrument

SR = 44100
PRE = 0.25     # 开头留白（秒），给倚音和提前的音

REVERB_FAMILY = {"drums": 0.55, "drums_pitched": 0.8, "bass": 0.5, "keys": 0.9, "strings": 1.15,
                 "choir": 1.3, "brass": 1.0, "woodwind": 1.0, "pluck": 1.0, "mallet": 1.1,
                 "timpani": 0.9, "synth": 1.0}
DRUM_PAN = {42: 0.3, 44: 0.3, 46: 0.3, 49: -0.35, 57: 0.4, 51: 0.35, 50: -0.25, 48: -0.1,
            47: 0.05, 45: 0.15, 43: 0.3, 41: 0.35, 54: 0.4, 56: -0.3}

def find_default_soundfont():
    from .sources import samples_dir
    for d in [samples_dir()]:
        files = sorted(glob.glob(os.path.join(d, "**", "*.sf2"), recursive=True),
                       key=lambda p: -os.path.getsize(p))
        if files:
            return files[0]
    return None


class Backend:
    def __init__(self, track, default_sf, sr):
        self.track = track
        self.kind = "synth"
        self.desc = f"内置合成（{track.info['model']}）"
        self.inst = None
        self.sr = sr
        if track.sample_dir:
            self.inst = WavFolderInstrument(track.sample_dir)
            self.kind, self.desc = "wav", f"WAV 采样库 {track.sample_dir}（{len(self.inst.samples)} 个采样）"
            return
        sf_path = track.soundfont or default_sf
        if sf_path and track.soundfont != "none":
            try:
                sf = SoundFont.open(sf_path)
                bank = track.bank if track.bank is not None else track.info.get("bank", 0)
                prog = track.program if track.program is not None else track.info["program"]
                self.inst = SF2Instrument(sf, bank, prog)
                self.kind = "sf2"
                self.desc = f"SoundFont {os.path.basename(sf_path)} → {self.inst.name}"
            except (KeyError, ValueError) as e:
                self.desc += f"（SoundFont 不可用：{e}）"

    def render(self, pn, rng):
        if self.kind in ("sf2", "wav"):
            return self.inst.render(pn, self.sr)
        y = synth.render(self.track.info["model"], pn, self.sr, self.track.info, rng)
        return y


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
        for _ in range(12):       # 早期反射
            d = int(rng.uniform(0.005, 0.08) * sr) + pre
            if d < n:
                ir[c, d] += rng.uniform(0.2, 0.6) * rng.choice([-1, 1])
    ir /= np.sqrt(np.sum(ir ** 2, axis=1, keepdims=True)) + 1e-9
    return ir


def _fftconv(x, h):
    n = len(x) + len(h) - 1
    nfft = 1 << int(np.ceil(np.log2(n)))
    return np.fft.irfft(np.fft.rfft(x, nfft) * np.fft.rfft(h, nfft), nfft)[:len(x)].astype(np.float32)


def render_mix(score, perf, tmap, out_dir=None, sr=SR, soundfont=None, stems=True, log=print, seed=0):
    rng = np.random.default_rng([seed, 99])
    default_sf = soundfont or find_default_soundfont()
    end_t = max([p.t + p.dur for ps in perf.values() for p in ps] + [tmap.time(score.total_beats)])
    rt = max(s.emotion["reverb_time"] for s in score.sections)
    N = int((end_t + PRE + rt + 1.0) * sr)
    master = np.zeros((2, N), dtype=np.float32)
    stems_mem = {}
    backends = {}
    ir = make_ir(rt, sr, rng)

    # 每个段落的混响量（按时间插值）
    sec_times = [(tmap.time(s.start), s.emotion["reverb"]) for s in score.sections]

    def reverb_amount(t):
        amt = sec_times[0][1]
        for st, a in sec_times:
            if t >= st:
                amt = a
        return amt

    for track in score.tracks:
        notes = perf.get(track.name, [])
        if not notes:
            continue
        be = Backend(track, default_sf, sr)
        backends[track.name] = be.desc
        log(f"  · {track.name:<14} {len(notes):>4} 个音  ← {be.desc}")
        buf = np.zeros((2, N), dtype=np.float32)
        wet = np.zeros((2, N), dtype=np.float32)
        fam = track.info["family"]
        rv_track = track.reverb
        for pn in notes:
            y = be.render(pn, rng)
            if y.ndim == 1:
                p = DRUM_PAN.get(pn.pitch, 0.0) if track.is_drums else 0.0
                if fam in ("strings", "choir") and len(notes) > 1:
                    p += rng.normal(0, 0.05)
                y = _pan(y, p)
            i0 = int((pn.t + PRE) * sr)
            if i0 < 0:
                y = y[:, -i0:]
                i0 = 0
            i1 = min(N, i0 + y.shape[1])
            seg = y[:, : i1 - i0]
            buf[:, i0:i1] += seg
            amt = rv_track if rv_track is not None else reverb_amount(pn.t) * REVERB_FAMILY.get(fam, 1.0)
            wet[:, i0:i1] += seg * amt
        # 轨道声像（立体声平衡）+ 音量 + 这条轨的混响
        p = float(np.clip(track.pan, -1, 1))
        gl, gr = np.cos((p + 1) * np.pi / 4) * np.sqrt(2), np.sin((p + 1) * np.pi / 4) * np.sqrt(2)
        g = track.volume
        for c, gc in ((0, gl), (1, gr)):
            buf[c] = (buf[c] + _fftconv(wet[c], ir[c]) * 0.9) * (gc * g)
        del wet
        master += buf
        if out_dir and stems:
            stems_mem[track.name] = buf.astype(np.float16)
        del buf

    log("  · 母带处理 …")
    mix = _master(master, sr)
    del master
    peak_gain = getattr(_master, "last_gain", 1.0)

    if out_dir and stems:
        sd = os.path.join(out_dir, "stems")
        os.makedirs(sd, exist_ok=True)
        from .wavlib import write_wav
        for name, s in stems_mem.items():
            safe = "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)
            write_wav(os.path.join(sd, f"{safe}.wav"), _trim(s.astype(np.float32) * peak_gain, sr), sr)
    return _trim(mix, sr), backends


def _trim(x, sr):
    lvl = np.abs(x).max(axis=0)
    nz = np.nonzero(lvl > 1e-4)[0]
    if len(nz):
        x = x[:, : min(x.shape[1], nz[-1] + int(0.2 * sr))]
    fade = min(int(0.05 * sr), x.shape[1])
    x[:, -fade:] *= np.linspace(1, 0, fade)
    return x


def _master(x, sr):
    # 轻柔的总线压缩：RMS 超过阈值的部分 2:1
    hop = 1024
    n = x.shape[1]
    frames = int(np.ceil(n / hop))
    pad = np.pad(x, ((0, 0), (0, frames * hop - n)))
    rms = np.sqrt(np.mean(pad.reshape(2, frames, hop) ** 2, axis=(0, 2)) + 1e-12)
    ref = np.percentile(rms[rms > 1e-5], 95) if np.any(rms > 1e-5) else 1.0
    thr = ref * 0.5
    over = np.maximum(rms / thr, 1.0)
    gain = over ** (-0.5)
    k = 12
    gain = np.convolve(np.pad(gain, (k, k), mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="same")[k:-k]
    g = np.interp(np.arange(n), np.arange(frames) * hop + hop / 2, gain).astype(np.float32)
    y = x * g
    peak = np.max(np.abs(y)) + 1e-9
    norm = 0.89 / peak
    y = np.tanh(y * norm * 1.05) / np.tanh(1.05)
    _master.last_gain = float(norm * g.mean())
    return y.astype(np.float32)
