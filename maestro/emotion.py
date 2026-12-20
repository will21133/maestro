"""情感预设：把"英雄 / 悲伤 / 紧张"这类词翻译成演奏参数。

每个参数的含义：
  tempo_scale     速度倍率（0.9 = 慢 10%）
  rubato          弹性速度 0..1，乐句里自然地推/拉
  jitter_ms       每个音的随机时间偏差（标准差，毫秒）
  drift_ms        演奏者整体"抢/拖"的慢速漂移
  vel_offset      整体力度偏移（MIDI 力度）
  vel_spread      每个音的随机力度波动
  accent          强拍、重音的强调程度
  phrase_arc      乐句内"起-高潮-落"的力度弧线
  legato          连奏程度（>1 音与音互相重叠）
  vibrato_cents   揉弦/颤音深度（音分）
  vibrato_rate    颤音速度（Hz）
  brightness      音色明亮度 0..1
  reverb          混响量 0..1
  reverb_time     混响时长（秒）
  swing           摇摆感 0..1
  ornament        在乐句高点随机加倚音的概率
  intonation_cents 音准的随机偏差（真人不会绝对准）
  attack_soft     起音柔和程度 0..1
"""
from __future__ import annotations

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


def resolve(spec, parent: dict | None = None) -> dict:
    """spec 可以是 "sad"、{"preset": "sad", "intensity": 0.7, "rubato": 0.4} 或 None。"""
    base = dict(parent) if parent else dict(BASE)
    if spec is None:
        return base
    if isinstance(spec, str):
        spec = {"preset": spec}
    name = ZH.get(spec.get("preset", "neutral"), spec.get("preset", "neutral"))
    if name not in PRESETS:
        raise ValueError(f"未知情感预设 '{name}'，可选：{', '.join(PRESETS)}")
    k = float(spec.get("intensity", 1.0))
    preset = PRESETS[name]
    out = dict(BASE)
    for key, v in BASE.items():
        target = preset.get(key, v)
        out[key] = v + k * (target - v)
    for key, v in spec.items():
        if key in BASE:
            out[key] = float(v)
    out["_name"] = name
    return out
