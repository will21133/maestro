"""Run with: python -m unittest"""
import atexit
import os
import tempfile

# English messages, and never the real folders of the person who runs the tests.
os.environ["MAESTRO_LANG"] = "en"
os.environ["MAESTRO_NO_BROWSER"] = "1"
_home = tempfile.TemporaryDirectory(prefix="maestro-tests-")
atexit.register(_home.cleanup)
os.environ["MAESTRO_OUTPUT"] = os.path.join(_home.name, "output")
os.environ["MAESTRO_UPDATES"] = os.path.join(_home.name, "updates.json")
os.environ["MAESTRO_SAMPLES"] = os.path.join(_home.name, "samples")


def score(**changes):
    """A short score with every family of instruments. Renders in about a second with the built-in synth."""
    s = {
        "title": "Test & Piece", "tempo": 140, "time_signature": "4/4", "key": "D minor", "seed": 3,
        "form": ["A", "B"],
        "sections": {"A": {"emotion": "calm", "dynamic": "mp"}, "B": {"emotion": "epic", "dynamic": "f", "tempo": 150}},
        "tracks": [
            {"name": "Piano", "instrument": "piano", "parts": {"A": "[D3 F3 A3]/h r/q. D4/e", "B": "D4/e3 E4 F4 G4/q A4/h"}},
            {"name": "Violin", "instrument": "violin", "pan": -0.4, "parts": {"A": "A4/h. D5/q~", "B": "D5/q E5 F5/h*"}},
            {"name": "Horn", "instrument": "french_horn", "parts": {"B": {"copy": "Violin", "transpose": -12}}},
            {"name": "Drums", "instrument": "drums", "parts": {"B": "[kick hat]/e hat [snare hat] hat kick/q snare"}},
        ],
    }
    s.update(changes)
    return s


def one_track(notes, **changes):
    s = {"title": "One", "tempo": 120, "tracks": [{"name": "P", "instrument": "piano", "notes": notes}]}
    s.update(changes)
    return s
