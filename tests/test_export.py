import os
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET

from maestro import api, export, notation, perform

from . import one_track, score


def read_midi(path):
    """A strict reader: [(tick, status, data)] for every track. Fails on any malformed byte."""
    with open(path, "rb") as f:
        raw = f.read()
    assert raw[:4] == b"MThd"
    length, fmt, count, ppq = struct.unpack(">IHHH", raw[4:14])
    assert (length, fmt) == (6, 1)
    pos, tracks = 14, []
    for _ in range(count):
        assert raw[pos:pos + 4] == b"MTrk"
        size = struct.unpack(">I", raw[pos + 4:pos + 8])[0]
        data, pos = raw[pos + 8:pos + 8 + size], pos + 8 + size
        i, tick, events = 0, 0, []

        def vlq(i):
            v = 0
            while True:
                v = v << 7 | data[i] & 127
                i += 1
                if data[i - 1] < 128:
                    return v, i
        while i < len(data):
            delta, i = vlq(i)
            tick += delta
            status = data[i]
            i += 1
            if status == 0xFF:
                kind = data[i]
                n, i = vlq(i + 1)
                events.append((tick, 0xFF00 | kind, data[i:i + n]))
                i += n
            else:
                assert 0x80 <= status < 0xF0
                n = 1 if status & 0xF0 in (0xC0, 0xD0) else 2
                assert all(b < 128 for b in data[i:i + n])
                events.append((tick, status, data[i:i + n]))
                i += n
        assert events[-1][1] == 0xFF2F and i == len(data)
        tracks.append(events)
    assert pos == len(raw)
    return ppq, tracks


def note_pairs(events):
    """Every note-on must have its note-off."""
    on, out = {}, []
    for tick, status, d in events:
        if status & 0xF0 == 0x90:
            assert (status, d[0]) not in on, "a note starts twice"
            on[status, d[0]] = tick
        elif status & 0xF0 == 0x80:
            start = on.pop((status + 0x10, d[0]))
            assert tick > start
            out.append((start, tick, d[0]))
    assert not on, "a note never ends"
    return sorted(out)


class Midi(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "x.mid")

    def test_score_midi_is_exactly_the_score(self):
        for raw in [score()] + [api.get_example(e["id"]) for e in api.list_examples()]:
            sc = notation.load_score(raw)
            export.write_score_midi(sc, self.path)
            ppq, tracks = read_midi(self.path)
            self.assertEqual(len(tracks), len(sc.tracks) + 1)
            for t, events in zip(sc.tracks, tracks[1:]):
                want = sorted((round(n.beat * ppq), p.midi) for n in t.notes for p in n.pitches)
                self.assertEqual([(a, p) for a, _, p in note_pairs(events)], want)

    def test_tempo_and_markers(self):
        export.write_score_midi(notation.load_score(score()), self.path)
        head = read_midi(self.path)[1][0]
        tempos = [(t, round(6e7 / int.from_bytes(d, "big"))) for t, s, d in head if s == 0xFF51]
        self.assertEqual(tempos, [(0, 140), (4 * 480, 150)])
        self.assertEqual([d for _, s, d in head if s == 0xFF06], [b"A", b"B"])
        self.assertIn((0, 0xFF59, bytes([255, 1])), head)       # D minor: one flat, minor

    def test_performance_midi_has_the_performed_times(self):
        sc = notation.load_score(score())
        _, perf, _ = perform.perform(sc)
        export.write_performance_midi(sc, perf, self.path)
        _, tracks = read_midi(self.path)
        for t, events in zip(sc.tracks, tracks[1:]):
            first = min(p.t for p in perf[t.name]) + 0.25
            self.assertAlmostEqual(note_pairs(events)[0][0] / 960, first, delta=0.002)

    def test_melodic_tracks_never_use_the_drum_channel(self):
        s = one_track("C4/w")
        s["tracks"] = [dict(s["tracks"][0], name=f"T{i}") for i in range(40)]
        self.assertNotIn(9, export._channels(notation.load_score(s)).values())


NOTE_ORDER = ["chord", "pitch", "unpitched", "rest", "duration", "tie", "instrument", "voice", "type", "dot",
              "time-modification", "notehead", "notations"]


class MusicXml(unittest.TestCase):
    def write(self, raw):
        sc = notation.load_score(raw)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.musicxml")
            export.write_musicxml(sc, path)
            return sc, ET.parse(path).getroot()

    def test_structure(self):
        odd = one_track("C4/e3 D4 E4 F4/s3 G4 A4 r/e | C4/1.3 D4/0.4 E4/0.3 [C4 E4]/2 | C4/w~ | C4/w | C4/t3 D4 E4 F4/3.75")
        waltz = one_track("C4/h. | D4/e r/e E4/h", time_signature="3/4")
        seven = one_track("C4/e D4 E4 F4 G4 A4 B4 | C5/3.5", time_signature="7/8")
        for raw in [score(), odd, waltz, seven] + [api.get_example(e["id"]) for e in api.list_examples()]:
            sc, root = self.write(raw)
            self.assertEqual(root.tag, "score-partwise")
            self.assertEqual([p.get("id") for p in root.iter("score-part")], [p.get("id") for p in root.iter("part")])
            instruments = {i.get("id") for i in root.iter("score-instrument")}
            for track, part in zip(sc.tracks, root.iter("part")):
                measures = part.findall("measure")
                self.assertEqual(len(measures), round(sc.total_beats / sc.beats_per_bar))
                for m in measures:
                    total = 0
                    for n in m.findall("note"):
                        order = [NOTE_ORDER.index(c.tag) for c in n]
                        self.assertEqual(order, sorted(order))
                        if n.find("chord") is None:
                            total += int(n.find("duration").text)
                        if n.find("instrument") is not None:
                            self.assertIn(n.find("instrument").get("id"), instruments)
                    self.assertEqual(total, round(sc.beats_per_bar * 48), (sc.title, track.name, m.get("number")))
                starts = len([n for n in part.iter("note") if n.find("rest") is None and not
                              [t for t in n.findall("tie") if t.get("type") == "stop"]])
                self.assertEqual(starts, sum(len(n.pitches) for n in track.notes))

    def test_ties_match(self):
        _, root = self.write(one_track("C4/w~ | C4/h D4/2.5~ D4/1.5 r/h"))
        kinds = [t.get("type") for t in root.iter("tie")]
        self.assertEqual(kinds.count("start"), kinds.count("stop"))
        self.assertGreater(len(kinds), 0)

    def test_special_characters(self):
        s = one_track("C4/w", title="A <b> & \u0001 \ud800 竹雨")
        s["tracks"][0]["name"] = 'X"<&'
        _, root = self.write(s)
        self.assertIn("A <b> &", root.find("work/work-title").text)
        self.assertEqual(root.find("part-list/score-part/part-name").text, 'X"<&')


class Overview(unittest.TestCase):
    def test_grid(self):
        sc = notation.load_score(score())
        g = export.grid(sc)
        self.assertEqual(list(g), ["Piano", "Violin", "Horn", "Drums"])
        self.assertEqual([bool(v) for v in g["Horn"]], [False, True])
        self.assertIn("[A:calm]", export.text_overview(sc))
