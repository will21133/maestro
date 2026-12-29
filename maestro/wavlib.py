"""WAV input and output, and instruments made of a folder of single notes (VSCO-2, Iowa and others).

A file is recognised by the note in its name: Violin_C4.wav, cello-A#2-ff.wav, Horn_Eb3_v2.wav.
pp/p/mp/mf/f/ff or v1/v2/v3 in the name are treated as dynamic layers.
"""
from __future__ import annotations

import os
import re
import struct
import wave

import numpy as np

from .i18n import T
from .theory import parse_pitch
from .sf2 import lowpass


def read_wav(path):
    """Returns (float32 array (channels, n), rate). Reads 8/16/24/32-bit integer and float PCM."""
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError(T(f"{path} is not a WAV file", f"{path} 不是 WAV"))
    pos, fmt, data = 12, None, None
    while pos < len(raw) - 8:
        cid, ln = struct.unpack("<4sI", raw[pos:pos + 8])
        body = raw[pos + 8:pos + 8 + ln]
        if cid == b"fmt ":
            fmt = struct.unpack("<HHIIHH", body[:16])
        elif cid == b"data":
            data = body
        pos += 8 + ln + (ln & 1)
    if fmt is None or data is None:
        raise ValueError(T(f"{path} is damaged", f"{path} 已损坏"))
    tag, ch, sr, _, _, bits = fmt
    if tag == 0xFFFE:
        tag = 3 if bits == 32 and len(data) % 4 == 0 and _looks_float(data) else 1
    if tag == 3:
        x = np.frombuffer(data, dtype="<f4" if bits == 32 else "<f8").astype(np.float32)
    elif bits == 16:
        x = np.frombuffer(data[:len(data) // 2 * 2], dtype="<i2").astype(np.float32) / 32768
    elif bits == 24:
        b = np.frombuffer(data[:len(data) // 3 * 3], dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float32) / (1 << 23)
    elif bits == 32:
        x = np.frombuffer(data[:len(data) // 4 * 4], dtype="<i4").astype(np.float32) / 2 ** 31
    elif bits == 8:
        x = (np.frombuffer(data, dtype=np.uint8).astype(np.float32) - 128) / 128
    else:
        raise ValueError(T(f"{bits}-bit WAV files are not supported", f"不支持 {bits} 位 WAV"))
    x = x[: len(x) // ch * ch].reshape(-1, ch).T
    return x, sr


def _looks_float(data):
    a = np.frombuffer(data[:4000], dtype="<f4")
    return np.all(np.isfinite(a)) and np.max(np.abs(a)) <= 4.0


def write_wav(path, x, sr, loop=False):
    """x: (channels, n) or (n,), -1..1. Writes 16-bit PCM. With loop, the whole file is marked as a loop,
    which game engines such as Godot read from the file."""
    x = np.atleast_2d(x)
    y = np.clip(x.T, -1, 1)
    pcm = (y * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(x.shape[0])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    if loop:
        smpl = struct.pack("<9I", 0, 0, int(1e9 / sr), 60, 0, 0, 0, 1, 0) + struct.pack("<6I", 0, 0, 0, x.shape[1] - 1, 0, 0)
        with open(path, "r+b") as f:
            f.seek(0, 2)
            f.write(b"smpl" + struct.pack("<I", len(smpl)) + smpl)
            size = f.tell()
            f.seek(4)
            f.write(struct.pack("<I", size - 8))


DYN_TOK = {"ppp": 1, "pp": 2, "p": 3, "mp": 4, "mf": 5, "f": 6, "ff": 7, "fff": 8}
NOTE_IN_NAME = re.compile(r"(?<![A-Za-z])([A-G])(#|b|s|sharp)?(-?\d)(?![0-9])")


class WavFolderInstrument:
    def __init__(self, folder):
        self.folder = folder
        self.samples = []        # (midi, layer, path)
        for root, _, files in os.walk(folder):
            for fn in sorted(files):
                if not fn.lower().endswith(".wav"):
                    continue
                stem = os.path.splitext(fn)[0]
                m = None
                for m in NOTE_IN_NAME.finditer(stem):
                    pass
                if not m:
                    continue
                acc = {"#": "#", "s": "#", "sharp": "#", "b": "b"}.get(m.group(2) or "", "")
                p = parse_pitch(f"{m.group(1)}{acc}{m.group(3)}")
                if p is None:
                    continue
                layer = 0
                low = stem.lower()
                for tok in re.split(r"[^a-z0-9]+", low):
                    if tok in DYN_TOK:
                        layer = DYN_TOK[tok]
                    elif re.fullmatch(r"v\d+", tok):
                        layer = int(tok[1:])
                self.samples.append((p.midi, layer, os.path.join(root, fn)))
        if not self.samples:
            raise ValueError(T(f"{folder} has no WAV files with a note in the name (such as Violin_C4.wav)",
                               f"{folder} 里找不到文件名带音名的 WAV（例如 Violin_C4.wav）"))
        self.layers = sorted({s[1] for s in self.samples})
        self._cache = {}
        self.name = os.path.basename(os.path.normpath(folder))

    def _load(self, path, sr):
        if path not in self._cache:
            x, ssr = read_wav(path)
            if x.shape[0] == 1:
                x = np.vstack([x, x])
            x = x[:2]
            # cut the silence at the start
            lvl = np.abs(x).max(axis=0)
            thr = lvl.max() * 0.01
            nz = np.nonzero(lvl > thr)[0]
            if len(nz):
                x = x[:, max(0, nz[0] - int(0.003 * ssr)):]
            self._cache[path] = (x, ssr)
        return self._cache[path]

    def render(self, pn, sr, rng, release_scale=1.0):
        key = int(pn.pitch)
        L = len(self.layers)
        want = self.layers[min(L - 1, int(pn.vel / 128 * L))]
        cands = [s for s in self.samples if s[1] == want] or self.samples
        midi, _, path = min(cands, key=lambda s: (abs(s[0] - key), s[0] < key))
        x, ssr = self._load(path, sr)
        ratio = 2 ** ((key - midi + pn.detune / 100) / 12) * ssr / sr
        rel = 0.35 * release_scale
        n = int(min((pn.dur + rel) * sr, (x.shape[1] - 2) / ratio))
        n = max(n, 2)
        t = np.arange(n) / sr
        if pn.vibrato > 0:
            ramp = np.clip((t - 0.18) / 0.35, 0, 1)
            vib = pn.vibrato * np.sin(2 * np.pi * pn.vib_rate * t + rng.uniform(0, 6.28)) * ramp
            step = ratio * 2 ** (vib / 1200)
            pos = np.concatenate([[0.0], np.cumsum(step)[:-1]])
        else:
            pos = np.arange(n) * ratio
        pos = np.minimum(pos, x.shape[1] - 2)
        i = pos.astype(np.int64)
        fr = (pos - i).astype(np.float32)
        y = x[:, i] * (1 - fr) + x[:, i + 1] * fr
        env = np.ones(n, dtype=np.float32)
        a = int((0.002 + pn.attack_soft * 0.08) * sr)
        if a > 1:
            env[:a] = np.linspace(0, 1, a)
        off = int(pn.dur * sr)
        if off < n:
            env[off:] *= np.exp(-(t[off:] - t[off]) / (rel / 4))
        g = (pn.vel / 127) ** 1.4 if L <= 1 else (pn.vel / 127) ** 0.8
        y = y * env * g
        fc = 400 + 15000 * pn.brightness ** 2
        if fc < 14000:
            y = np.vstack([lowpass(y[0], fc, sr), lowpass(y[1], fc, sr)])
        return y.astype(np.float32)
