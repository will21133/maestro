import json
import os
import tempfile
import unittest
from pathlib import Path

import numpy as np

from maestro import api, notation, perform, render, sources
from maestro.wavlib import read_wav, write_wav

from . import one_track, score


def quiet(*a):
    pass


def files(folder):
    return sorted(os.path.relpath(os.path.join(r, f), folder).replace(os.sep, "/") for r, _, fs in os.walk(folder) for f in fs)


class Timing(unittest.TestCase):
    def test_time_always_moves_forward(self):
        for e in api.list_examples():
            sc = notation.load_score(api.get_example(e["id"]))
            for seed in (1, 2):
                tmap, perf, rep = perform.perform(sc, seed)
                self.assertTrue(np.all(np.diff(tmap.times) > 0))
                for notes in perf.values():
                    self.assertTrue(all(n.dur > 0 and 1 <= n.vel <= 127 and n.t > -0.25 for n in notes))

    def test_duration_is_close_to_the_tempo(self):
        plain = {"preset": "neutral", "rubato": 0}
        sc = notation.load_score(one_track("(C4/q D4 E4 F4 |)x16", emotion=plain, sections={"main": {"rit": False}}))
        self.assertAlmostEqual(perform.perform(sc)[2]["duration_s"], 32, delta=1.5)

    def test_emotions_change_the_performance(self):
        text = "(C4/q D4 E4 F4 |)x8"
        sad, battle = (perform.perform(notation.load_score(one_track(text, emotion=e)))[2] for e in ("sad", "battle"))
        self.assertGreater(sad["duration_s"], battle["duration_s"])
        self.assertLess(sad["tracks"]["P"]["avg_velocity"], battle["tracks"]["P"]["avg_velocity"])

    def test_no_robotic_grid(self):
        sc = notation.load_score(one_track("(C4/q D4 E4 F4 |)x8"))
        steps = np.diff([n.t for n in perform.perform(sc)[1]["P"]])
        self.assertGreater(np.std(steps), 0.003)
        self.assertLess(np.std(steps), 0.15)


class Render(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def render(self, raw, name="out", **kw):
        return api.render(raw, os.path.join(self.dir, name), log=quiet, **kw)

    def test_files_and_manifest(self):
        r = self.render(score(), takes=2)
        self.assertEqual(files(r["output_dir"]), sorted(
            ["overview.txt", "render.json", "score.json", "score.mid", "score.musicxml"]
            + [f"take{i}/{f}" for i in (1, 2) for f in (
                "mix.wav", "performance.mid", "report.json", "stems/Drums.wav", "stems/Horn.wav", "stems/Piano.wav",
                "stems/Violin.wav")]))
        self.assertEqual([t["seed"] for t in r["takes"]], [3, 4])
        self.assertFalse(r["using_real_samples"])
        with open(r["score_json"], encoding="utf-8") as f:
            self.assertEqual(json.load(f), score())
        a, b = (read_wav(t["mix_wav"])[0] for t in r["takes"])
        self.assertFalse(a.shape == b.shape and np.array_equal(a, b))

    def test_same_seed_same_sound(self):
        paths = [self.render(score(), n, seed=9)["output_dir"] for n in ("a", "b")]
        for name in ("mix.wav", "performance.mid", "stems/Violin.wav"):
            a, b = (Path(p, name).read_bytes() for p in paths)
            self.assertEqual(a, b, name)

    def test_level(self):
        raws = [score(), one_track("C3/w"), one_track("(C6/s)x32", emotion="battle"), one_track("[C2 G2 C3 E3 G3 C4 E4]/w^")]
        for i, raw in enumerate(raws):
            r = self.render(raw, str(i))
            x, sr = read_wav(r["takes"][0]["mix_wav"])
            self.assertEqual((sr, x.shape[0]), (44100, 2))
            self.assertLess(np.abs(x).max(), 0.99)                     # no clipping
            level = render.loudness(x)
            self.assertAlmostEqual(level, r["takes"][0]["loudness_lufs"], delta=0.2)
            self.assertTrue(-30 < level < -15.8, level)
            self.assertTrue(level > -16.2 or np.abs(x).max() > 0.85)   # quieter only if the peaks leave no room
            self.assertLess(np.abs(x[:, -20:]).max(), 0.01)            # it fades to silence
            for path in r["takes"][0]["stems"].values():
                self.assertLess(np.abs(read_wav(path)[0]).max(), 0.99)

    def test_stems_add_up_to_the_mix(self):
        r = self.render(score())["takes"][0]
        mix = read_wav(r["mix_wav"])[0]
        total = sum(read_wav(p)[0] for p in r["stems"].values())
        self.assertEqual(mix.shape, total.shape)
        self.assertGreater(np.corrcoef(mix.ravel(), total.ravel())[0, 1], 0.99)

    def test_loudness_meter(self):
        # BS.1770: a 997 Hz sine at 0 dBFS in one channel reads -3.01 LUFS
        x = np.zeros((2, 5 * 48000))
        x[0] = np.sin(2 * np.pi * 997 * np.arange(x.shape[1]) / 48000)
        self.assertAlmostEqual(render.loudness(x, 48000), -3.01, delta=0.05)

    def test_every_built_in_sound(self):
        from maestro.theory import INSTRUMENTS
        tracks = [{"name": k, "instrument": k, "notes": ("kick/e snare hat ohat crash ride tom1 clap" if v["family"] == "drums"
                   else f"{v['range'][0]}/q {v['range'][1]}/q")} for k, v in INSTRUMENTS.items()]
        r = self.render({"title": "All", "tempo": 200, "tracks": tracks})
        for name, path in r["takes"][0]["stems"].items():
            peak = np.abs(read_wav(path)[0]).max()
            self.assertTrue(np.isfinite(peak) and peak > 0.001, name)

    def test_nothing_is_written_on_failure(self):
        target = os.path.join(self.dir, "new", "deep")
        bad = [(one_track("H4/q"), {}, notation.ParseError), (score(), {"takes": 0}, api.RenderError),
               (score(), {"seed": -1}, api.RenderError), (score(), {"soundfont": "missing"}, api.RenderError),
               (score(), {"cancelled": lambda: True}, api.Cancelled)]
        broken = os.path.join(self.dir, "broken.sf2")
        with open(broken, "wb") as f:
            f.write(b"RIFF\0\0\0\0sfbk")
        bad.append((score(), {"soundfont": broken}, ValueError))
        for raw, kw, error in bad:
            with self.subTest(kw), self.assertRaises(error):
                api.render(raw, target, log=quiet, **kw)
            self.assertEqual(os.listdir(self.dir), ["broken.sf2"])

    def test_other_files_are_never_touched(self):
        keep = os.path.join(self.dir, "docs")
        os.makedirs(keep)
        with open(os.path.join(keep, "thesis.txt"), "w") as f:
            f.write("x")
        with self.assertRaises(api.RenderError):
            api.render(score(), keep, log=quiet)
        self.assertEqual(files(self.dir), ["docs/thesis.txt"])

    def test_replacing_a_render(self):
        out = self.render(score(), takes=2)["output_dir"]
        with open(os.path.join(out, "mine.txt"), "w") as f:
            f.write("x")
        self.render(score(), stems=False)
        self.assertEqual(files(out), ["mine.txt", "mix.wav", "overview.txt", "performance.mid", "render.json", "report.json",
                                      "score.json", "score.mid", "score.musicxml"])

    def test_list_renders(self):
        r = api.render(one_track("C4/w", title="竹雨 / Rain"), log=quiet)
        found = api.list_renders()
        self.assertEqual(found[0]["output_dir"], r["output_dir"])
        self.assertEqual(found[0]["title"], "竹雨 / Rain")
        self.assertIsNotNone(api.get_render(found[0]["id"]))
        for bad in ("", ".", "..", "../x", "a/b", "a\\b", None, 5, "missing"):
            self.assertIsNone(api.get_render(bad))

    def test_wav_folder_instrument(self):
        folder = os.path.join(self.dir, "Violin")
        os.makedirs(folder)
        t = np.arange(44100) / 44100
        write_wav(os.path.join(folder, "Violin_A4.wav"), 0.5 * np.sin(2 * np.pi * 440 * t), 44100)
        s = one_track("A4/q")
        s["tracks"][0]["sample_dir"] = folder
        r = self.render(s)
        self.assertTrue(r["using_real_samples"])
        x = read_wav(r["takes"][0]["mix_wav"])[0][0][12000:28384]
        self.assertAlmostEqual(np.argmax(np.abs(np.fft.rfft(x * np.hanning(len(x))))) * 44100 / len(x), 440, delta=4)


class Samples(unittest.TestCase):
    def test_list(self):
        for k, s in sources.describe().items():
            self.assertTrue(s["license"] and s["size"] and s["page"].startswith("https://"), k)
            self.assertFalse(s["installed"])

    def test_archives_cannot_leave_their_folder(self):
        import zipfile
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.zip")
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("../evil.txt", "x")
            os.makedirs(os.path.join(d, "dest"))
            with self.assertRaises(sources.DownloadError):
                sources._unpack(path, os.path.join(d, "dest"), lambda: False)
            self.assertEqual(files(d), ["a.zip"])

    def test_failed_download_leaves_nothing(self):
        old = sources.SOURCES["generaluser"]
        self.addCleanup(sources.SOURCES.__setitem__, "generaluser", old)
        sources.SOURCES["generaluser"] = dict(old, url="http://127.0.0.1:9/x.sf2")
        with self.assertRaises(sources.DownloadError):
            sources.fetch("generaluser", log=quiet)
        self.assertEqual(files(os.environ["MAESTRO_SAMPLES"]), [])


class Loops(unittest.TestCase):
    """A loop has to sound the same at its seam as anywhere else."""

    setUp = Render.setUp
    render = Render.render

    def test_wrap_is_what_repeating_sounds_like(self):
        rng = np.random.default_rng(1)
        x = rng.normal(0, 1, (2, 1000))
        for n, start in ((300, 40), (999, 0), (1000, 10), (1500, 700)):
            rounds = 12
            line = np.zeros((2, n * rounds + 2000))
            for k in range(rounds):
                line[:, k * n:k * n + 1000] += x
            middle = line[:, start + 6 * n:start + 7 * n]
            np.testing.assert_allclose(render._wrap(x, start, n), middle, atol=1e-9)

    def test_no_gap_and_no_click(self):
        r = self.render(score(loop=True))
        take = r["takes"][0]
        self.assertTrue(take["loop"])
        mix, sr = read_wav(take["mix_wav"])
        mix = np.atleast_2d(mix) if mix.shape[0] <= 2 else mix.T
        n = mix.shape[1]
        # exactly as long as the bars, to one sample
        self.assertLess(abs(n - take["duration_s"] * sr), 0.011 * sr)
        for path in [take["mix_wav"], *take["stems"].values()]:
            x, _ = read_wav(path)
            x = np.atleast_2d(x) if x.shape[0] <= 2 else x.T
            self.assertEqual(x.shape[1], n)
            # bend of the wave (second difference) at the seam against everywhere else
            bend = np.abs(np.diff(np.concatenate([x[:, -4:], x, x[:, :4]], axis=1), n=2, axis=1)).max(axis=0)
            seam = max(bend[:8].max(), bend[-8:].max())
            self.assertLessEqual(seam, np.percentile(bend, 99.9) + 2e-3, path)
        # the last notes ring over the beginning: no silence there, unlike in a normal render
        start = np.sqrt(np.mean(mix[:, : sr // 100] ** 2))
        plain, _ = read_wav(self.render(score(), "plain")["takes"][0]["mix_wav"])
        plain = np.atleast_2d(plain) if plain.shape[0] <= 2 else plain.T
        self.assertGreater(start, 10 * np.sqrt(np.mean(plain[:, : sr // 100] ** 2)))

    def test_loop_points_in_the_file(self):
        path = self.render(one_track("(C4/q D4 E4 G4 |)x2"), loop=True)["takes"][0]["mix_wav"]
        data = Path(path).read_bytes()
        self.assertEqual(int.from_bytes(data[4:8], "little"), len(data) - 8)
        i = data.index(b"smpl", len(data) - 100)
        self.assertEqual(int.from_bytes(data[i + 4:i + 8], "little"), len(data) - i - 8)
        first, last = (int.from_bytes(data[i + 8 + 36 + k:i + 12 + 36 + k], "little") for k in (8, 12))
        self.assertEqual((first, last), (0, read_wav(path)[0].size // 2 - 1))

    def test_no_slowing_down_at_the_end(self):
        sc = notation.load_score(one_track("(C4/q D4 E4 G4 |)x7 C4/h !rit D4/h*"))
        plain, loop = (perform.perform(sc, loop=v)[0] for v in (False, True))
        self.assertLess(plain.bpm[-30], 0.75 * np.median(plain.bpm))
        self.assertGreater(loop.bpm[-30], 0.9 * np.median(loop.bpm))
        sc = notation.load_score(score())
        t = perform.perform(sc, loop=True)[0]
        end = int(round(sc.total_beats * perform.GRID))
        self.assertLess(abs(t.bpm[end - 1] - t.bpm[0]) / t.bpm[0], 0.12)
