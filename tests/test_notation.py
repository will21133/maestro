import json
import os
import tempfile
import unittest

from maestro import api, notation
from maestro.notation import ParseError, load_score

from . import one_track, score


def notes(text, **changes):
    return load_score(one_track(text, **changes)).tracks[0].notes


class Notation(unittest.TestCase):
    def test_values(self):
        got = [n.dur for n in notes("C4/w C4/h C4/q C4/e C4/s C4/t C4/q. C4/h.. C4/1.5 C4")]
        self.assertEqual(got, [4, 2, 1, .5, .25, .125, 1.5, 3.5, 1.5, 1.5])

    def test_triplets_fill_a_beat(self):
        n = notes("C4/e3 D4 E4 F4/q")
        self.assertAlmostEqual(n[3].beat, 1.0)

    def test_pitches_chords_rests(self):
        n = notes("[C4 Eb4 F#4]/q r/q B3/q C-1/q")
        self.assertEqual([p.midi for p in n[0].pitches], [60, 63, 66])
        self.assertEqual([x.beat for x in n], [0, 2, 3])
        self.assertEqual(n[2].pitches[0].midi, 0)

    def test_ties_articulations_repeats(self):
        n = notes("C4/h~ C4/q D4/q>' | (E4/e F4)x4")
        self.assertEqual((n[0].dur, len(n)), (3, 10))
        self.assertEqual(n[1].arts, {"accent", "staccato"})

    def test_hairpin(self):
        n = notes("!p !cresc C4/q D4 E4 F4 | !f G4/w")
        v = [x.dyn for x in n]
        self.assertEqual((v[0], v[-1]), (48, 90))
        self.assertEqual(v, sorted(v))

    def test_copy_and_transpose(self):
        sc = load_score(score())
        horn, violin = sc.tracks[2].notes, sc.tracks[1].notes
        self.assertEqual(horn[0].pitches[0].midi, violin[-3].pitches[0].midi - 12)

    def test_bar_check(self):
        r = api.check(one_track("C4/q D4 E4 | C4/w"))
        self.assertFalse(r["ok"])
        self.assertIn("bar 1 has 3 beats, expected 4", r["problems"][0])

    def test_range_and_unknown_names(self):
        s = score()
        s["tracks"][1]["parts"]["A"] = "C3/w"
        s["tracks"][0]["instrument"] = "pianno"
        s["tracks"][0]["parts"]["C"] = "C4/w"
        text = "\n".join(api.check(s)["problems"])
        for part in ("outside the range of violin", "did you mean piano", "'C' is never played"):
            self.assertIn(part, text)

    def test_same_track_names_stay_apart(self):
        s = one_track("C4/w")
        s["tracks"].append(dict(s["tracks"][0]))
        self.assertEqual([t.name for t in load_score(s).tracks], ["P", "P 2"])

    def test_chinese_names(self):
        s = one_track("D5/w", emotion="悲伤")
        s["tracks"][0]["instrument"] = "二胡"
        sc = load_score(s)
        self.assertEqual((sc.tracks[0].instrument, sc.sections[0].emotion["_name"]), ("erhu", "sad"))

    def test_examples_have_no_problems(self):
        for e in api.list_examples():
            with self.subTest(e["id"]):
                r = api.check(api.get_example(e["id"]))
                self.assertEqual(r["problems"], [])
                self.assertEqual(r["title"], e["title"])
                self.assertTrue(40 < r["duration_s"] < 120)


class BadInput(unittest.TestCase):
    def test_every_mistake_gives_a_clear_error(self):
        cases = [
            ("", "file not found"), ("{", "not valid JSON"), ("[1]", "JSON object"), (5, "JSON object"), ({}, "tracks"),
            ({"tracks": []}, "tracks"), ({"tracks": [5]}, "track 1"), ({"tracks": [{"name": "A"}]}, "notes"),
            (one_track("H4/q"), "unknown pitch 'H4'"), (one_track("C4/z"), "note value"), (one_track("C4/0"), "out of range"),
            (one_track("(C4/q"), "brackets"), (one_track("[C4 E4/q"), "chord bracket"), (one_track("[]/q"), "empty chord"),
            (one_track("/q"), "no pitch"), (one_track("C99/q"), "unknown pitch"), (one_track("G9/q A9/q"), "MIDI range"),
            (one_track("(((((C4/s)x999)x999)x999)x999)x999"), "too long"), (one_track("C4/4000 C4/4000"), "too long"),
            (one_track("r/w"), "no notes"), (one_track("C4/q", tempo="fast"), "tempo"), (one_track("C4/q", tempo=0), "tempo"),
            (one_track("C4/q", tempo=float("nan")), "tempo"), (one_track("C4/q", time_signature="4"), "time_signature"),
            (one_track("C4/q", time_signature="4/0"), "time_signature"), (one_track("C4/q", seed=-1), "seed"),
            (one_track("C4/q", emotion="angry"), "unknown emotion 'angry'"), (one_track("C4/q", emotion=[1]), "emotion"),
            (one_track("C4/q", emotion={"preset": "sad", "rubato": "a"}), "rubato"),
            (score(form="AB"), "form"), (score(form=[1]), "form"), (score(sections=[{}]), "sections"),
            (score(tracks=[{"name": "A", "instrument": "piano", "notes": "C4/q"}]), "parts"),
            (score(tracks=[{"name": "A", "parts": {"A": {"copy": "X"}}}]), "does not exist"),
            (score(tracks=[{"name": "A", "parts": {"A": 5}}]), "string of notes"),
        ]
        for key, value in (("volume", "x"), ("pan", 7), ("program", 200), ("soundfont", "none.sf2"), ("sample_dir", "/nowhere")):
            s = one_track("C4/q")
            s["tracks"][0][key] = value
            cases.append((s, key))
        for source, expected in cases:
            with self.subTest(expected=expected, source=str(source)[:80]):
                with self.assertRaises(ParseError) as e:
                    load_score(source)
                self.assertIn(expected, str(e.exception))
                r = api.check(source)
                self.assertTrue(r["fatal"] and not r["ok"] and r["problems"])

    def test_sources(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.json")
            with open(path, "w", encoding="utf-8-sig") as f:
                json.dump(one_track("C4/q"), f)
            for source in (path, json.dumps(one_track("C4/q")), one_track("C4/q")):
                self.assertEqual(notation.load_score(source).title, "One")


if __name__ == "__main__":
    unittest.main()
