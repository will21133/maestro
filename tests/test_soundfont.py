"""The SoundFont reader, tested with small files made here."""
import os
import struct
import tempfile
import unittest

import numpy as np

from maestro import api, render
from maestro.sf2 import SF2Instrument, SoundFont
from maestro.wavlib import read_wav

from . import one_track

ROOT_KEY = 57       # the sample is an A3, 220 Hz
RATE = 22050


def make_sf2(path, presets, extra_size=0):
    """A valid SoundFont with one looped sine wave. presets: [(name, bank, program)]"""
    loop = 4410                                     # 0.2 s, exactly 44 periods of 220 Hz
    wave = (np.sin(2 * np.pi * 220 * np.arange(loop + 100) / RATE) * 20000).astype("<i2").tobytes()
    smpl = wave + bytes(92) + bytes(extra_size)

    def chunk(cid, data):
        return cid + struct.pack("<I", len(data)) + data + bytes(len(data) % 2)

    def name(s):
        return s.encode()[:19].ljust(20, b"\0")
    n = len(presets)
    phdr = b"".join(name(p) + struct.pack("<HHHIII", prog, bank, i, 0, 0, 0) for i, (p, bank, prog) in enumerate(presets))
    phdr += name("EOP") + struct.pack("<HHHIII", 0, 0, n, 0, 0, 0)
    pbag = b"".join(struct.pack("<HH", i, 0) for i in range(n + 1))
    pgen = struct.pack("<HH", 41, 0) * n + bytes(4)                                         # instrument 0
    inst = name("Sine") + struct.pack("<H", 0) + name("EOI") + struct.pack("<H", 1)
    ibag = struct.pack("<HHHH", 0, 0, 2, 0)
    igen = struct.pack("<HH", 54, 1) + struct.pack("<HH", 53, 0) + bytes(4)                 # loop, sample 0
    shdr = name("sine") + struct.pack("<IIIIIBbHH", 0, loop + 100, 0, loop, RATE, ROOT_KEY, 0, 0, 1)
    shdr += name("EOS") + bytes(26)
    mod = bytes(10)
    pdta = b"".join(chunk(c, d) for c, d in ((b"phdr", phdr), (b"pbag", pbag), (b"pmod", mod), (b"pgen", pgen), (b"inst", inst),
                                             (b"ibag", ibag), (b"imod", mod), (b"igen", igen), (b"shdr", shdr)))
    body = b"sfbk" + b"".join(chunk(b"LIST", d) for d in (
        b"INFO" + chunk(b"ifil", struct.pack("<HH", 2, 1)), b"sdta" + chunk(b"smpl", smpl), b"pdta" + pdta))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", len(body)) + body)


def frequency(path):
    x = read_wav(path)[0].mean(axis=0)[20000:52768]
    return np.argmax(np.abs(np.fft.rfft(x * np.hanning(len(x))))) * 44100 / len(x)


class SoundFonts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(SoundFont._cache.clear)          # on Windows an open file cannot be deleted
        self.old = os.environ["MAESTRO_SAMPLES"]
        self.addCleanup(os.environ.__setitem__, "MAESTRO_SAMPLES", self.old)
        os.environ["MAESTRO_SAMPLES"] = os.path.join(self.tmp.name, "samples")

    def path(self, *parts):
        return os.path.join(self.tmp.name, "samples", *parts)

    def render(self, **track):
        s = one_track("A4/w")
        s["tracks"][0].update({"instrument": "flute", **track})
        r = api.render(s, os.path.join(self.tmp.name, "out"), log=lambda *a: None)
        return r["takes"][0]

    def test_presets_and_pitch(self):
        make_sf2(self.path("x", "tiny.sf2"), [("Flute", 0, 73), ("Kit", 128, 0)])
        sf = SoundFont.open(self.path("x", "tiny.sf2"))
        self.assertEqual(sf.list_presets(), [(0, 73, "Flute"), (128, 0, "Kit")])
        with self.assertRaises(KeyError):
            SF2Instrument(sf, 0, 5)
        take = self.render()
        self.assertEqual(take["sound_sources"], {"P": "tiny.sf2: Flute"})
        self.assertAlmostEqual(frequency(take["mix_wav"]), 440, delta=3)

    def test_complete_library_is_preferred(self):
        make_sf2(self.path("salamander", "piano.sf2"), [("Piano", 0, 0)], extra_size=500_000)
        make_sf2(self.path("generaluser", "gm.sf2"), [(f"P{i}", 0, i) for i in range(128)])
        self.assertEqual(render.find_default_soundfont(), self.path("generaluser", "gm.sf2"))
        self.assertEqual(self.render()["sound_sources"], {"P": "gm.sf2: P73"})
        named = self.render(instrument="piano", soundfont="salamander")
        self.assertEqual(named["sound_sources"], {"P": "piano.sf2: Piano"})
        missing = self.render(soundfont="salamander")["sound_sources"]["P"]
        self.assertIn("built-in synth", missing)
        self.assertIn("no bank 0 program 73", missing)

    def test_damaged_files(self):
        for i, data in enumerate((b"", b"RIFF", b"RIFF\0\0\0\0sfbk", b"RIFF\0\0\0\0WAVE" + bytes(100))):
            path = self.path(f"{i}.sf2")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
            with self.assertRaises(ValueError):
                SoundFont.open(path)
        self.assertIsNone(render.find_default_soundfont())
