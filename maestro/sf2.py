"""SoundFont (.sf2) reader and sample player in plain numpy (no fluidsynth)."""
from __future__ import annotations

import struct

import numpy as np

from .i18n import T

# generator numbers
G_START, G_END, G_LSTART, G_LEND = 0, 1, 2, 3
G_START_C, G_END_C, G_LSTART_C, G_LEND_C = 4, 12, 45, 50
G_FC, G_PAN = 8, 17
G_ATTACK, G_HOLD, G_DECAY, G_SUSTAIN, G_RELEASE = 34, 35, 36, 37, 38
G_INSTRUMENT, G_KEYRANGE, G_VELRANGE = 41, 43, 44
G_ATTEN, G_COARSE, G_FINE, G_SAMPLE, G_MODES, G_SCALE, G_ROOT = 48, 51, 52, 53, 54, 56, 58

DEFAULTS = {G_FC: 13500, G_ATTACK: -12000, G_HOLD: -12000, G_DECAY: -12000, G_SUSTAIN: 0,
            G_RELEASE: -12000, G_ATTEN: 0, G_COARSE: 0, G_FINE: 0, G_SCALE: 100, G_ROOT: -1,
            G_PAN: 0, G_MODES: 0}
NON_ADDITIVE = {G_KEYRANGE, G_VELRANGE, G_SAMPLE, G_INSTRUMENT, G_MODES, G_ROOT, 46, 47, 57,
                G_START, G_END, G_LSTART, G_LEND, G_START_C, G_END_C, G_LSTART_C, G_LEND_C}


def _tc(v):
    return 2.0 ** (v / 1200.0)


class Zone:
    __slots__ = ("klo", "khi", "vlo", "vhi", "g", "sh")

    def __init__(self, klo, khi, vlo, vhi, g, sh):
        self.klo, self.khi, self.vlo, self.vhi, self.g, self.sh = klo, khi, vlo, vhi, g, sh

    def get(self, k):
        return self.g.get(k, DEFAULTS.get(k, 0))


class SoundFont:
    _cache = {}

    @classmethod
    def open(cls, path):
        if path not in cls._cache:
            cls._cache[path] = cls(path)
        return cls._cache[path]

    def __init__(self, path):
        self.path = path
        with open(path, "rb") as f:
            data = f.read(12)
            if data[:4] != b"RIFF" or data[8:12] != b"sfbk":
                raise ValueError(T(f"{path} is not a SoundFont 2 file", f"{path} 不是 SoundFont 2 文件"))
            chunks = {}
            pos = 12
            f.seek(0, 2)
            size = f.tell()
            while pos < size - 8:
                f.seek(pos)
                cid, clen = struct.unpack("<4sI", f.read(8))
                if cid == b"LIST":
                    ltype = f.read(4)
                    sub = pos + 12
                    end = pos + 8 + clen
                    while sub < end - 8:
                        f.seek(sub)
                        sid, slen = struct.unpack("<4sI", f.read(8))
                        chunks[sid] = (sub + 8, slen)
                        sub += 8 + slen + (slen & 1)
                pos += 8 + clen + (clen & 1)
            missing = [c.decode() for c in (b"smpl", b"phdr", b"pbag", b"pgen", b"inst", b"ibag", b"igen", b"shdr")
                       if c not in chunks]
            if missing:
                raise ValueError(T(f"{path} is damaged or incomplete (no {', '.join(missing)})",
                                   f"{path} 已损坏或不完整（缺少 {', '.join(missing)}）"))
            smpl_off, smpl_len = chunks[b"smpl"]
            self.samples = np.memmap(path, dtype="<i2", mode="r", offset=smpl_off, shape=(smpl_len // 2,))

            def read(cid):
                o, ln = chunks[cid]
                f.seek(o)
                return f.read(ln)

            def records(cid, fmt):
                size = struct.calcsize(fmt)
                raw = read(cid)
                return list(struct.iter_unpack(fmt, raw[:len(raw) // size * size]))

            phdr = records(b"phdr", "<20sHHHIII")
            pbag = records(b"pbag", "<HH")
            pgen_raw = read(b"pgen")
            inst = records(b"inst", "<20sH")
            ibag = records(b"ibag", "<HH")
            igen_raw = read(b"igen")
            shdr_raw = read(b"shdr")

        def gens(raw):
            out = []
            for i in range(0, len(raw) - 3, 4):
                oper = struct.unpack("<H", raw[i:i + 2])[0]
                if oper in (G_KEYRANGE, G_VELRANGE):
                    val = (raw[i + 2], raw[i + 3])
                elif oper in (G_INSTRUMENT, G_SAMPLE):
                    val = struct.unpack("<H", raw[i + 2:i + 4])[0]
                else:
                    val = struct.unpack("<h", raw[i + 2:i + 4])[0]
                out.append((oper, val))
            return out

        pgen, igen = gens(pgen_raw), gens(igen_raw)
        self.shdr = []
        for i in range(0, len(shdr_raw) - 45, 46):
            name, start, end, ls, le, rate, orig, corr, link, stype = struct.unpack(
                "<20sIIIIIBbHH", shdr_raw[i:i + 46])
            self.shdr.append(dict(name=name.split(b"\0")[0].decode("latin-1"), start=start, end=end,
                                  ls=ls, le=le, rate=rate, orig=orig, corr=corr, type=stype))

        def zones_of(bags, i0, i1, genlist):
            res = []
            for bi in range(i0, i1):
                g0, g1 = bags[bi][0], bags[bi + 1][0]
                d = dict(genlist[g0:g1])
                res.append(d)
            return res

        self.instruments = []
        for ii in range(len(inst) - 1):
            zs = zones_of(ibag, inst[ii][1], inst[ii + 1][1], igen)
            glob = {}
            out = []
            for k, z in enumerate(zs):
                if G_SAMPLE not in z:
                    if k == 0:
                        glob = z
                    continue
                m = dict(glob)
                m.update(z)
                out.append(m)
            self.instruments.append(out)

        self.presets = {}
        self.preset_names = {}
        for pi in range(len(phdr) - 1):
            name, prog, bank, bag0 = phdr[pi][:4]
            bag1 = phdr[pi + 1][3]
            zs = zones_of(pbag, bag0, bag1, pgen)
            glob, zones = {}, []
            for k, pz in enumerate(zs):
                if G_INSTRUMENT not in pz:
                    if k == 0:
                        glob = pz
                    continue
                pm = dict(glob)
                pm.update(pz)
                pk = pm.get(G_KEYRANGE, (0, 127))
                pv = pm.get(G_VELRANGE, (0, 127))
                for iz in self.instruments[pm[G_INSTRUMENT]]:
                    ik = iz.get(G_KEYRANGE, (0, 127))
                    iv = iz.get(G_VELRANGE, (0, 127))
                    klo, khi = max(pk[0], ik[0]), min(pk[1], ik[1])
                    vlo, vhi = max(pv[0], iv[0]), min(pv[1], iv[1])
                    if klo > khi or vlo > vhi:
                        continue
                    g = dict(iz)
                    for op, v in pm.items():
                        if op not in NON_ADDITIVE:
                            g[op] = g.get(op, DEFAULTS.get(op, 0)) + v
                    sh = self.shdr[iz[G_SAMPLE]]
                    zones.append(Zone(klo, khi, vlo, vhi, g, sh))
            self.presets[(bank, prog)] = zones
            self.preset_names[(bank, prog)] = name.split(b"\0")[0].decode("latin-1").strip()

    def list_presets(self):
        return sorted((b, p, n) for (b, p), n in self.preset_names.items())

    def find(self, bank, program):
        if (bank, program) in self.presets:
            return self.presets[(bank, program)]
        if bank >= 120:   # drum kits: bank 128, 127 or 120, depending on the library
            for b in (128, 127, 120):
                if (b, program) in self.presets:
                    return self.presets[(b, program)]
            for b in (128, 127, 120):
                kits = sorted(k for k in self.presets if k[0] == b)
                if kits:
                    return self.presets[kits[0]]
            return None
        return self.presets.get((0, program))


class SF2Instrument:
    """One SoundFont preset. render() returns stereo (2, n)."""

    def __init__(self, sf: SoundFont, bank: int, program: int):
        self.sf = sf
        self.zones = sf.find(bank, program)
        if not self.zones:
            raise KeyError(T(f"the SoundFont has no bank {bank} program {program}",
                             f"SoundFont 里没有 bank {bank} program {program}"))
        self.name = sf.preset_names.get((bank, program), f"{bank}:{program}")

    def render(self, pn, sr, rng, release_scale=1.0):
        key, vel = int(pn.pitch), int(round(pn.vel))
        zs = [z for z in self.zones if z.klo <= key <= z.khi and z.vlo <= vel <= z.vhi]
        if not zs:
            zs = [z for z in self.zones if z.klo <= key <= z.khi]
        if not zs:
            best = min(self.zones, key=lambda z: min(abs(key - z.klo), abs(key - z.khi)))
            zs = [best]
        outs = []
        for z in zs:
            outs.append(self._zone(z, pn, key, sr, rng, release_scale))
        n = max(o.shape[1] for o in outs)
        out = np.zeros((2, n), dtype=np.float32)
        for o in outs:
            out[:, :o.shape[1]] += o
        return out

    def _zone(self, z, pn, key, sr, rng, release_scale):
        sh = z.sh
        start = sh["start"] + z.get(G_START) + 32768 * z.get(G_START_C)
        end = sh["end"] + z.get(G_END) + 32768 * z.get(G_END_C)
        ls = sh["ls"] + z.get(G_LSTART) + 32768 * z.get(G_LSTART_C) - start
        le = sh["le"] + z.get(G_LEND) + 32768 * z.get(G_LEND_C) - start
        data = np.asarray(self.sf.samples[start:end], dtype=np.float32) / 32768.0
        if len(data) < 4:
            return np.zeros((2, 1), dtype=np.float32)
        loop = z.get(G_MODES) in (1, 3) and 0 <= ls < le <= len(data) and le - ls > 8
        root = z.get(G_ROOT)
        root = sh["orig"] if root < 0 else root
        if root > 127:
            root = 60
        cents = (key - root) * z.get(G_SCALE) + z.get(G_COARSE) * 100 + z.get(G_FINE) + sh["corr"] + pn.detune
        step0 = 2.0 ** (cents / 1200.0) * sh["rate"] / sr

        A = max(_tc(z.get(G_ATTACK)), 0.001) + pn.attack_soft * 0.08
        H = _tc(z.get(G_HOLD)) if z.get(G_HOLD) > -12000 else 0.0
        D = _tc(z.get(G_DECAY)) if z.get(G_DECAY) > -12000 else 0.0
        S_db = min(max(z.get(G_SUSTAIN), 0), 1440) / 10.0
        R = float(np.clip(_tc(z.get(G_RELEASE)), 0.03, 4.0)) * release_scale
        tail = min(R * 0.7, 3.0)
        n = int((pn.dur + tail) * sr) + 1
        if not loop:
            n = min(n, int((len(data) - 2) / step0))
        n = max(n, 2)
        t = np.arange(n, dtype=np.float64) / sr

        if pn.vibrato > 0:
            ramp = np.clip((t - 0.18) / 0.35, 0, 1)
            vib = pn.vibrato * np.sin(2 * np.pi * pn.vib_rate * t + rng.uniform(0, 6.28)) * ramp
            step = step0 * 2.0 ** (vib / 1200.0)
            pos = np.concatenate([[0.0], np.cumsum(step)[:-1]])
        else:
            pos = np.arange(n) * step0
        if loop:
            over = pos >= le
            pos[over] = ls + np.mod(pos[over] - ls, le - ls)
        pos = np.minimum(pos, len(data) - 2)
        i = pos.astype(np.int64)
        fr = (pos - i).astype(np.float32)
        y = data[i] * (1 - fr) + data[i + 1] * fr

        # volume envelope (linear in dB)
        env_db = np.zeros(n)
        if D > 0:
            dd = np.clip((t - A - H) / D, 0, None) * 100.0
            env_db = -np.minimum(dd, S_db)
        env = 10 ** (env_db / 20.0)
        env *= np.clip(t / A, 0, 1)
        off = int(pn.dur * sr)
        if off < n:
            lvl = env[off] if off < n else 0
            tr = t[off:] - t[off]
            env[off:] = lvl * 10 ** (-5.0 * tr / R)
        att = z.get(G_ATTEN) * 0.4
        gain = 10 ** (-att / 200.0) * (pn.vel / 127.0) ** 1.3
        y = y * (env * gain).astype(np.float32)

        # quieter notes are darker, as on real instruments
        fc = 400 + 15000 * pn.brightness ** 2
        if fc < 14000 and n > 64:
            y = lowpass(y, fc, sr)
        pan = np.clip(z.get(G_PAN) / 500.0, -1, 1)
        a = (pan + 1) * np.pi / 4
        return np.vstack([y * np.cos(a), y * np.sin(a)]).astype(np.float32)


def lowpass(x, fc, sr, order=2):
    nfft = 1 << int(np.ceil(np.log2(len(x) + 1)))
    X = np.fft.rfft(x, nfft)
    f = np.fft.rfftfreq(nfft, 1 / sr)
    X *= 1.0 / np.sqrt(1 + (f / fc) ** (2 * order))
    return np.fft.irfft(X, nfft)[:len(x)].astype(np.float32)


def highpass(x, fc, sr, order=2):
    nfft = 1 << int(np.ceil(np.log2(len(x) + 1)))
    X = np.fft.rfft(x, nfft)
    f = np.fft.rfftfreq(nfft, 1 / sr)
    X *= 1.0 / np.sqrt(1 + (fc / np.maximum(f, 1e-3)) ** (2 * order))
    return np.fft.irfft(X, nfft)[:len(x)].astype(np.float32)
