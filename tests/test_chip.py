"""The sounds of an old console: exactly in time, no sample library needed, and a clean loop."""
import unittest

import numpy as np

from maestro import api, notation, perform, render, synth
from maestro.theory import INSTRUMENTS


def chip_score(**k):
    return {"title": "t", "tempo": 120, "loop": True, "emotion": {"preset": "battle", "rubato": 0},
            "tracks": [{"name": "L", "instrument": "chip_square", "notes": "A4/q A4 A4 A4 | A4/q A4 A4 A4"},
                       {"name": "D", "instrument": "chip_drums", "notes": "kick/q snare kick snare | kick/q snare kick snare"}], **k}


class Chip(unittest.TestCase):
    def play(self, raw, loop=True):
        sc = notation.load_score(raw)
        tmap, perf, rep = perform.perform(sc, None, loop)
        return sc, tmap, perf, rep

    def test_exactly_in_time(self):
        for raw in (chip_score(), api.get_example("pocket_meadow"), api.get_example("last_continue")):
            sc, tmap, perf, rep = self.play(raw)
            low, high = rep["tempo_range_bpm"]
            self.assertAlmostEqual(low, high, delta=0.11)
            for tr in sc.tracks:
                self.assertEqual(len(perf[tr.name]), sum(len(n.pitches) for n in tr.notes))      # nothing added
                want = sorted(float(tmap.time(n.beat)) for n in tr.notes for _ in n.pitches)
                got = sorted(p.t for p in perf[tr.name])
                self.assertLess(max(abs(a - b) for a, b in zip(want, got)), 0.02)

    def test_pitch_and_level(self):
        rng = np.random.default_rng(0)
        for name in ("chip_square", "chip_pulse", "chip_thin", "chip_triangle"):
            for midi in (45, 69, 93):
                pn = perform.PerfNote(0, 1.0, midi, 90, 0, 0, 5, 0.6, 0)
                y = synth.render(INSTRUMENTS[name]["model"], pn, 44100, INSTRUMENTS[name], rng)
                self.assertTrue(np.all(np.isfinite(y)))
                self.assertLess(np.max(np.abs(y)), 1)
                self.assertLess(abs(float(np.mean(y[2000:40000]))), 0.02)
                x = y[4410:4410 + 32768] * np.hanning(32768)
                f = np.argmax(np.abs(np.fft.rfft(x))) * 44100 / 32768
                self.assertAlmostEqual(f / (440 * 2 ** ((midi - 69) / 12)), 1, delta=0.012, msg=f"{name} {midi}")

    def test_no_whistling_from_high_notes(self):
        """Tones that do not belong to the note (aliasing) stay far below it."""
        pn = perform.PerfNote(0, 1.4, 88, 100, 0, 0, 5, 0.6, 0)
        y = synth.render("chip", pn, 44100, INSTRUMENTS["chip_square"], np.random.default_rng(0))
        s = np.abs(np.fft.rfft(y[13230:13230 + 32768] * np.blackman(32768)))
        fr = np.fft.rfftfreq(32768, 1 / 44100)
        f0 = 440 * 2 ** ((88 - 69) / 12)
        other = (np.abs(fr / f0 - np.round(fr / f0)) * f0 > 25) & (fr > 100) & (fr < 8000)
        self.assertLess(20 * np.log10(s[other].max() / s.max()), -38)

    def test_every_drum(self):
        for key in range(35, 82):
            pn = perform.PerfNote(0, 0.1, key, 100)
            y = synth.render("chip_drums", pn, 44100, INSTRUMENTS["chip_drums"], np.random.default_rng(key))
            self.assertTrue(np.all(np.isfinite(y)) and 0.02 < np.max(np.abs(y)) < 1.2, key)

    def test_built_in_although_a_library_is_installed(self):
        sc = notation.load_score(chip_score())
        self.assertEqual(render.Backend(sc.tracks[0], "/does/not/matter.sf2", 44100).kind, "synth")

    def test_examples_loop_and_are_not_called_unreal(self):
        for name in ("pocket_meadow", "last_continue"):
            sc, tmap, perf, _ = self.play(api.get_example(name))
            self.assertTrue(sc.raw.get("loop"))
            mix, info = render.render_mix(sc, perf, tmap, log=lambda *_: None, loop=True)
            self.assertTrue(info["using_real_samples"])      # nothing to install, so no hint to install something
            self.assertAlmostEqual(mix.shape[1] / 44100, float(tmap.time(sc.total_beats)), delta=0.01)
            m = mix.mean(axis=0)
            self.assertLess(abs(m[0] - m[-1]), np.quantile(np.abs(np.diff(m)), 0.9999))


if __name__ == "__main__":
    unittest.main()
