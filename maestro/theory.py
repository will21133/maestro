"""Music theory basics: pitch, note values, key signatures, instruments, drum names."""
from __future__ import annotations

import re

NOTE_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
ACC = {"": 0, "#": 1, "##": 2, "x": 2, "b": -1, "bb": -2, "s": 1}
PITCH_RE = re.compile(r"^([A-Ga-g])(##|#|x|bb|b|s)?(-?\d)$")

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]


class Pitch:
    __slots__ = ("midi", "step", "alter", "octave")

    def __init__(self, midi: int, step: str, alter: int, octave: int):
        self.midi, self.step, self.alter, self.octave = midi, step, alter, octave

    def name(self) -> str:
        acc = {0: "", 1: "#", 2: "##", -1: "b", -2: "bb"}[self.alter]
        return f"{self.step}{acc}{self.octave}"

    def transposed(self, semis: int, prefer_flats: bool) -> "Pitch":
        if semis % 12 == 0:
            return Pitch(self.midi + semis, self.step, self.alter, self.octave + semis // 12)
        return pitch_from_midi(self.midi + semis, prefer_flats)


def parse_pitch(s: str) -> Pitch | None:
    m = PITCH_RE.match(s)
    if not m:
        return None
    step = m.group(1).upper()
    alter = ACC[m.group(2) or ""]
    octave = int(m.group(3))
    midi = 12 * (octave + 1) + NOTE_PC[step] + alter
    return Pitch(midi, step, alter, octave)


def pitch_from_midi(midi: int, prefer_flats: bool = False) -> Pitch:
    names = FLAT_NAMES if prefer_flats else SHARP_NAMES
    n = names[midi % 12]
    return parse_pitch(f"{n}{midi // 12 - 1}")


def midi_to_hz(m: float) -> float:
    return 440.0 * 2.0 ** ((m - 69.0) / 12.0)


# ---------------------------------------------------------------- note values (in quarter notes)
DUR_BASE = {"w": 4.0, "h": 2.0, "q": 1.0, "e": 0.5, "s": 0.25, "t": 0.125}

# ---------------------------------------------------------------- key signatures
MAJOR_FIFTHS = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
                "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5, "Gb": -6, "Cb": -7}
MINOR_FIFTHS = {"A": 0, "E": 1, "B": 2, "F#": 3, "C#": 4, "G#": 5, "D#": 6, "A#": 7,
                "D": -1, "G": -2, "C": -3, "F": -4, "Bb": -5, "Eb": -6, "Ab": -7}
SCALES = {"major": [0, 2, 4, 5, 7, 9, 11], "minor": [0, 2, 3, 5, 7, 8, 10]}


def is_key(key) -> bool:
    return bool(re.match(r"^([A-Ga-g])(#|b)?\s*(major|minor|maj|min|m)?$", str(key).strip(), re.I))


def parse_key(key: str):
    """'D minor' / 'Eb major' / 'F#m' -> (tonic_pc, mode, fifths)"""
    key = (key or "C major").strip()
    m = re.match(r"^([A-Ga-g])(#|b)?\s*(major|minor|maj|min|m)?$", key, re.I)
    if not m:
        return 0, "major", 0
    tonic = m.group(1).upper() + (m.group(2) or "")
    mode = (m.group(3) or "major").lower()
    mode = "minor" if mode in ("minor", "min", "m") else "major"
    table = MINOR_FIFTHS if mode == "minor" else MAJOR_FIFTHS
    fifths = table.get(tonic, 0)
    pc = (NOTE_PC[tonic[0]] + ACC.get(tonic[1:], 0)) % 12
    return pc, mode, fifths


# ---------------------------------------------------------------- dynamics (MIDI velocity)
DYNAMICS = {"ppp": 22, "pp": 34, "p": 48, "mp": 62, "mf": 76, "f": 90, "ff": 104, "fff": 118}

# ---------------------------------------------------------------- drum names (General MIDI keys)
DRUMS = {
    "kick": 36, "kick2": 35, "snare": 38, "snare2": 40, "rim": 37, "clap": 39,
    "hat": 42, "phat": 44, "ohat": 46, "crash": 49, "crash2": 57, "ride": 51,
    "china": 52, "splash": 55, "tom1": 50, "tom2": 48, "tom3": 47, "tom4": 45,
    "ftom": 43, "ftom2": 41, "tamb": 54, "cowbell": 56, "shaker": 70,
}
DRUM_NAMES = {v: k for k, v in DRUMS.items()}

# ---------------------------------------------------------------- instruments
# program: General MIDI program; family: playing habits; model: built-in synth used without samples
# range: sounding range, used by the checker
def _i(program, family, model, lo, hi, **kw):
    d = dict(program=program, family=family, model=model, range=(lo, hi))
    d.update(kw)
    return d


INSTRUMENTS = {
    # keyboards
    "piano": _i(0, "keys", "piano", "A0", "C8", pedal=True),
    "bright_piano": _i(1, "keys", "piano", "A0", "C8", pedal=True),
    "electric_piano": _i(4, "keys", "epiano", "E1", "G7", pedal=True),
    "harpsichord": _i(6, "keys", "pluck", "F1", "F6"),
    "celesta": _i(8, "mallet", "celesta", "C4", "C8"),
    "glockenspiel": _i(9, "mallet", "glock", "G5", "C8"),
    "music_box": _i(10, "mallet", "musicbox", "C4", "C8"),
    "vibraphone": _i(11, "mallet", "vibes", "F3", "F6"),
    "marimba": _i(12, "mallet", "marimba", "C2", "C7"),
    "organ": _i(19, "keys", "organ", "C2", "C7"),
    # plucked
    "nylon_guitar": _i(24, "pluck", "pluck", "E2", "B5"),
    "guitar": _i(25, "pluck", "pluck", "E2", "B5"),
    "electric_guitar": _i(27, "pluck", "pluck", "E2", "D6"),
    "acoustic_bass": _i(32, "bass", "bass", "E1", "G4"),
    "bass": _i(33, "bass", "bass", "E1", "G4"),
    "harp": _i(46, "pluck", "harp", "C1", "G7"),
    "pizzicato": _i(45, "pluck", "pizz", "C2", "C7"),
    "guzheng": _i(107, "pluck", "harp", "D2", "D6", alias="koto"),
    "koto": _i(107, "pluck", "harp", "D2", "D6"),
    "pipa": _i(106, "pluck", "pluck", "A2", "D6", alias="shamisen"),
    "shamisen": _i(106, "pluck", "pluck", "A2", "D6"),
    "sitar": _i(104, "pluck", "pluck", "C3", "C6"),
    # strings
    "violin": _i(40, "strings", "strings", "G3", "E7", voices=1),
    "viola": _i(41, "strings", "strings", "C3", "E6", voices=1),
    "cello": _i(42, "strings", "strings", "C2", "A5", voices=2),
    "contrabass": _i(43, "strings", "strings", "E1", "G4", voices=2),
    "tremolo_strings": _i(44, "strings", "strings", "C2", "C7", voices=3, tremolo=True),
    "strings": _i(48, "strings", "strings", "C2", "C7", voices=3),
    "slow_strings": _i(49, "strings", "strings", "C2", "C7", voices=3, slow=True),
    "erhu": _i(110, "strings", "strings", "D4", "D7", voices=1),
    # voices
    "choir": _i(52, "choir", "choir", "E2", "C6", vowel="ah"),
    "voice_oohs": _i(53, "choir", "choir", "E2", "C6", vowel="oo"),
    # brass
    "trumpet": _i(56, "brass", "brass", "F#3", "D6"),
    "trombone": _i(57, "brass", "brass", "E2", "F5", dark=0.2),
    "tuba": _i(58, "brass", "brass", "D1", "F4", dark=0.4),
    "french_horn": _i(60, "brass", "brass", "B1", "F5", dark=0.45),
    "horn": _i(60, "brass", "brass", "B1", "F5", dark=0.45),
    "brass": _i(61, "brass", "brass", "E2", "C6", voices=2),
    # woodwind
    "oboe": _i(68, "woodwind", "oboe", "Bb3", "A6"),
    "english_horn": _i(69, "woodwind", "oboe", "E3", "C6"),
    "bassoon": _i(70, "woodwind", "bassoon", "Bb1", "E5"),
    "clarinet": _i(71, "woodwind", "clarinet", "D3", "Bb6"),
    "piccolo": _i(72, "woodwind", "flute", "D5", "C8"),
    "flute": _i(73, "woodwind", "flute", "C4", "D7"),
    "recorder": _i(74, "woodwind", "flute", "C5", "D7"),
    "pan_flute": _i(75, "woodwind", "flute", "C4", "C7", breath=0.2),
    "shakuhachi": _i(77, "woodwind", "flute", "D4", "D7", breath=0.3),
    "dizi": _i(73, "woodwind", "flute", "A4", "C7", breath=0.18),
    "tin_whistle": _i(78, "woodwind", "flute", "D5", "D7"),
    # percussion
    "timpani": _i(47, "timpani", "timpani", "C2", "C4"),
    "taiko": _i(116, "drums_pitched", "taiko", "C1", "C4"),
    "drums": _i(0, "drums", "drums", "B0", "C7", bank=128),
    "percussion": _i(0, "drums", "drums", "B0", "C7", bank=128),
    # synths
    "pad": _i(89, "synth", "pad", "C1", "C8"),
    "synth_lead": _i(81, "synth", "lead", "C2", "C8"),
    "synth_bass": _i(38, "bass", "bass", "C1", "C5"),
    # the sound chip of an old console; always built in, also when a sample library is installed
    "chip_square": _i(80, "synth", "chip", "C2", "C8", chip=True, duty=0.5),
    "chip_pulse": _i(80, "synth", "chip", "C2", "C8", chip=True, duty=0.25),
    "chip_thin": _i(80, "synth", "chip", "C2", "C8", chip=True, duty=0.125),
    "chip_triangle": _i(38, "synth", "chip", "C1", "C7", chip=True, duty=0),
    "chip_drums": _i(0, "drums", "chip_drums", "B0", "C7", bank=128, chip=True),
}

# Chinese names are accepted as well
ALIASES = {
    "钢琴": "piano", "竖琴": "harp", "小提琴": "violin", "中提琴": "viola", "大提琴": "cello",
    "低音提琴": "contrabass", "弦乐": "strings", "合唱": "choir", "小号": "trumpet",
    "长号": "trombone", "大号": "tuba", "圆号": "french_horn", "长笛": "flute",
    "双簧管": "oboe", "单簧管": "clarinet", "巴松": "bassoon", "定音鼓": "timpani",
    "太鼓": "taiko", "鼓": "drums", "架子鼓": "drums", "吉他": "guitar", "贝斯": "bass",
    "古筝": "guzheng", "琵琶": "pipa", "二胡": "erhu", "笛子": "dizi", "尺八": "shakuhachi",
    "钟琴": "glockenspiel", "钢片琴": "celesta", "八音盒": "music_box", "管风琴": "organ",
    "方波": "chip_square", "脉冲波": "chip_pulse", "三角波": "chip_triangle", "8位鼓": "chip_drums",
    "铜管": "brass", "拨弦": "pizzicato", "铺底": "pad",
}


def lookup_instrument(name: str):
    key = (name or "").strip()
    key = ALIASES.get(key, key).lower().replace(" ", "_").replace("-", "_")
    return key, INSTRUMENTS.get(key)
