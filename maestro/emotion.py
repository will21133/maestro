"""Emotion presets: words such as "heroic" or "sad" become performance parameters.

  tempo_scale      tempo multiplier (0.9 = 10 % slower)
  rubato           0..1, natural push and pull inside a phrase
  jitter_ms        random timing error of each note (standard deviation, ms)
  drift_ms         slow drift of a player ahead of or behind the beat
  vel_offset       overall loudness offset (MIDI velocity)
  vel_spread       random loudness variation of each note
  accent           how strongly downbeats and accents are played
  phrase_arc       loudness arc of a phrase: rise, peak, fall
  legato           connection of notes (> 1 = notes overlap)
  vibrato_cents    vibrato depth in cents
  vibrato_rate     vibrato rate in Hz
  brightness       tone brightness 0..1
  reverb           reverb amount 0..1
  reverb_time      reverb time in seconds
  swing            0..1
  ornament         chance of a grace note at the top of a phrase
  intonation_cents random tuning error (nobody plays perfectly in tune)
  attack_soft      softness of the attack 0..1
"""
from __future__ import annotations

from .i18n import T

BASE = dict(
    tempo_scale=1.0, rubato=0.25, jitter_ms=8.0, drift_ms=6.0, vel_offset=0.0,
    vel_spread=6.0, accent=1.0, phrase_arc=0.5, legato=1.0, vibrato_cents=12.0,
    vibrato_rate=5.5, brightness=0.6, reverb=0.22, reverb_time=2.0, swing=0.0,
    ornament=0.0, intonation_cents=3.0, attack_soft=0.0,
)

PRESETS = {
    "neutral": {},
    "heroic": dict(rubato=0.15, jitter_ms=6, vel_offset=10, accent=1.3, phrase_arc=0.6,
                   vibrato_cents=14, brightness=0.78, reverb=0.25, reverb_time=2.4),
    "epic": dict(tempo_scale=0.98, rubato=0.18, vel_offset=16, accent=1.45, phrase_arc=0.65,
                 vibrato_cents=16, brightness=0.85, reverb=0.32, reverb_time=3.2, jitter_ms=6),
    "battle": dict(tempo_scale=1.05, rubato=0.05, jitter_ms=4, vel_offset=18, accent=1.6,
                   phrase_arc=0.3, legato=0.9, brightness=0.9, reverb=0.2, reverb_time=1.8),
    "sad": dict(tempo_scale=0.9, rubato=0.55, vel_offset=-12, vel_spread=5, accent=0.6,
                phrase_arc=0.8, legato=1.12, vibrato_cents=18, vibrato_rate=5.0,
                brightness=0.4, reverb=0.35, reverb_time=2.8, ornament=0.08, attack_soft=0.4),
    "romantic": dict(tempo_scale=0.95, rubato=0.6, vel_offset=-2, accent=0.8, phrase_arc=0.9,
                     legato=1.1, vibrato_cents=20, brightness=0.55, reverb=0.3,
                     reverb_time=2.6, ornament=0.1, attack_soft=0.25),
    "calm": dict(tempo_scale=0.95, rubato=0.3, vel_offset=-14, accent=0.5, phrase_arc=0.5,
                 legato=1.08, vibrato_cents=8, brightness=0.42, reverb=0.3, reverb_time=2.5,
                 attack_soft=0.5),
    "mysterious": dict(tempo_scale=0.92, rubato=0.35, vel_offset=-16, accent=0.5,
                       phrase_arc=0.4, vibrato_cents=6, brightness=0.35, reverb=0.45,
                       reverb_time=4.0, attack_soft=0.5),
    "tense": dict(tempo_scale=1.04, rubato=0.1, jitter_ms=5, vel_offset=4, accent=1.4,
                  phrase_arc=0.3, legato=0.9, vibrato_cents=22, vibrato_rate=6.5,
                  brightness=0.7, reverb=0.2),
    "dark": dict(tempo_scale=0.93, rubato=0.25, vel_offset=-4, accent=1.1, brightness=0.3,
                 reverb=0.35, reverb_time=3.5, vibrato_cents=10),
    "joyful": dict(tempo_scale=1.04, rubato=0.15, vel_offset=4, accent=1.2, legato=0.95,
                   vibrato_cents=10, brightness=0.75, reverb=0.2, swing=0.05),
    "playful": dict(tempo_scale=1.05, rubato=0.2, accent=1.3, legato=0.85, swing=0.15,
                    brightness=0.7, reverb=0.18, ornament=0.05),
    "nostalgic": dict(tempo_scale=0.94, rubato=0.45, vel_offset=-8, accent=0.7, phrase_arc=0.75,
                      legato=1.08, vibrato_cents=14, brightness=0.45, reverb=0.33,
                      reverb_time=2.8, ornament=0.06, attack_soft=0.3),
}

ZH = {"英雄": "heroic", "史诗": "epic", "战斗": "battle", "悲伤": "sad", "浪漫": "romantic",
      "平静": "calm", "神秘": "mysterious", "紧张": "tense", "黑暗": "dark", "欢快": "joyful",
      "俏皮": "playful", "怀旧": "nostalgic", "中性": "neutral"}


# Values outside these limits would break the performance (for example tempo_scale 0).
LIMITS = dict(
    tempo_scale=(0.4, 2.0), rubato=(0, 1), jitter_ms=(0, 60), drift_ms=(0, 60), vel_offset=(-60, 60),
    vel_spread=(0, 30), accent=(0, 3), phrase_arc=(0, 2), legato=(0.2, 1.5), vibrato_cents=(0, 100),
    vibrato_rate=(0.5, 12), brightness=(0, 1), reverb=(0, 1), reverb_time=(0.2, 6), swing=(0, 1),
    ornament=(0, 1), intonation_cents=(0, 50), attack_soft=(0, 1),
)

LABELS_ZH = {v: k for k, v in ZH.items()}


def resolve(spec) -> dict:
    """spec: "sad", {"preset": "sad", "intensity": 0.7, "rubato": 0.4} or None. Raises ValueError."""
    if spec is None:
        return dict(BASE)
    if isinstance(spec, str):
        spec = {"preset": spec}
    if not isinstance(spec, dict):
        raise ValueError(T('an emotion must be a preset name or an object such as {"preset": "sad"}',
                           '情感要写预设名，或 {"preset": "sad"} 这样的对象'))
    name = str(spec.get("preset", "neutral")).strip()
    name = ZH.get(name, name.lower())
    if name not in PRESETS:
        raise ValueError(T(f"unknown emotion '{name}'. Available: {', '.join(PRESETS)}",
                           f"未知情感预设 '{name}'，可选：{', '.join(PRESETS)}"))
    k = _number("intensity", spec.get("intensity", 1.0), 0.0, 2.0)
    preset = PRESETS[name]
    out = {}
    for key, v in BASE.items():
        out[key] = v + k * (preset.get(key, v) - v)
        if key in spec:
            out[key] = spec[key]
        out[key] = _number(key, out[key], *LIMITS[key])
    out["_name"] = name
    return out


def unknown_keys(spec) -> list:
    if not isinstance(spec, dict):
        return []
    return [k for k in spec if k not in BASE and k not in ("preset", "intensity")]


def _number(key, value, lo, hi) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise ValueError(T(f"emotion parameter '{key}' must be a number", f"情感参数 '{key}' 必须是数字"))
    return float(min(max(value, lo), hi))
