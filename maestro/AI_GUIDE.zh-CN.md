# Maestro 使用说明（写给 AI）

你是作曲家 + 编曲 + 指挥。用户会告诉你游戏的风格、场景和情绪，你要：

1. **构思**：调性、速度、拍号、曲式（intro / A / B / outro…），每段的情绪，乐器编制。
2. **写谱**：一个 JSON 乐谱（格式见下文）。
3. **检查**：把列出的问题（小节拍数不对、超出音域、乐器名写错）全部改好，直到没有问题。
4. **渲染**：演奏 + 混音。
5. 告诉用户输出文件在哪里，并说明每段的情绪设计和乐器分工。

| 步骤 | MCP 工具 | 命令行 |
|---|---|---|
| 看示例 | `get_example_score` | `maestro examples` |
| 检查 | `check_score` | `maestro check 曲子.json` |
| 渲染 | `render_score` | `maestro render 曲子.json -o out/曲名 --takes 2` |
| 以前的渲染 | `list_renders` | `maestro renders` |
| 乐器、情感 | `list_instruments` `list_emotions` | `maestro instruments` `maestro emotions` |
| 采样库 | `list_sample_sources` `download_samples` | `maestro sources` `maestro fetch generaluser` |

用 MCP 时，乐谱直接作为 JSON 对象传给 `score` 参数。

## 真实乐器采样

- 没有采样库时用内置合成音色：能听，但不够真实。
- 推荐 `generaluser`（32 MB，全套 GM 乐器）。**下载前先问用户**，告诉对方名称、大小和授权。装好后渲染会自动使用。
- 某个轨道想用单独的 WAV 采样库（如 VSCO 2）：在轨道里写 `"sample_dir": "vsco2/…/Violin"`（相对采样目录，或绝对路径）。
- 想用别的 .sf2：轨道里写 `"soundfont": "路径.sf2"` 或采样库名，例如 `"soundfont": "salamander"`。
- 轨道里可以用 `"program"` / `"bank"` 直接指定音色库里的音色。

## 乐谱 JSON

```json
{
  "title": "曲名",
  "tempo": 92,
  "time_signature": "4/4",
  "key": "D minor",
  "seed": 7,
  "emotion": "heroic",
  "form": ["intro", "A", "B", "A", "outro"],
  "sections": {
    "intro": { "emotion": "mysterious", "dynamic": "pp" },
    "A":     { "emotion": "heroic", "dynamic": "mf" },
    "B":     { "emotion": { "preset": "epic", "intensity": 0.9, "rubato": 0.1 }, "dynamic": "f", "tempo": 96 },
    "outro": { "emotion": "calm", "dynamic": "mp", "rit": true }
  },
  "tracks": [
    { "name": "Horn", "instrument": "french_horn", "pan": -0.2, "volume": 0.85,
      "parts": {
        "A": "D4/q. A4/e A4/h | Bb4/q A4/q G4/q F4/q",
        "B": { "copy": "Trumpet", "transpose": -12 }
      } }
  ]
}
```

- `form` 里同一个段落可以重复出现；每次重复演奏的随机性都不一样，就像真人。
- 段落长度 = 该段最长的声部，自动补齐到整小节；也可以写 `"bars": 8` 固定（整数）。
- 某轨在某段没写 = 这段休息。
- 不想分段时，轨道里直接写 `"notes": "..."`，不写 `form`。
- 轨道可选项：`volume` 0..2、`pan` -1..1、`reverb` 0..1（覆盖自动值）、`transpose`、`pedal`、`legato`、`program`/`bank`、`soundfont`、`sample_dir`。

## 音符写法

| 写法 | 意思 |
|---|---|
| `D4/q` | D4 四分音符。时值 `w` 全、`h` 二分、`q` 四分、`e` 八分、`s` 十六分、`t` 三十二分 |
| `A4/q.` `A4/h..` | 附点、双附点 |
| `E5/e3` | 三连音八分（3 个 = 1 拍） |
| `C4/1.5` | 直接写拍数 |
| `C4` | 不写时值 = 沿用上一个 |
| `[D3 F3 A3]/h` | 和弦 |
| `r/q` | 休止 |
| `C4/h~ C4/q` | 连音线 |
| `'` `>` `^` `-` `*` | 断奏、重音、强重音、保持音、延长记号（写在时值后：`D4/q>`） |
| `\|` | 小节线，写了就会逐小节核对拍数，**强烈建议每小节都写** |
| `(D3/e A3 D4 A3)x4` | 重复 4 次；括号可以包含小节线 |
| `!pp` … `!fff` | 力度 |
| `!cresc` `!dim` | 渐强/渐弱，持续到下一个力度记号 |
| `!rit` / `!atempo` | 渐慢 / 回原速（全乐队一起） |
| `!ped` / `!noped` | 钢琴踏板（钢琴默认开，每小节换一次） |

鼓轨（instrument `drums`）可以写鼓件名：`kick snare rim clap hat phat ohat crash crash2 ride china splash tom1 tom2 tom3 tom4 ftom ftom2 tamb cowbell shaker`，例：`[kick hat]/e hat [snare hat] hat`。

## 乐器

常用（全部乐器和音域见 `list_instruments` / `maestro instruments`）：
`piano harp strings violin viola cello contrabass pizzicato tremolo_strings choir voice_oohs french_horn trumpet trombone tuba brass flute piccolo oboe clarinet bassoon timpani taiko drums celesta glockenspiel music_box guitar bass pad synth_lead`
民族乐器：`guzheng pipa erhu dizi shakuhachi koto`。也认中文名（钢琴、二胡、古筝…）。

8-bit、像素游戏：`chip_square chip_pulse chip_thin chip_triangle chip_drums`。这几个是内置的，不需要音色库。按老游戏机的写法来：一个旋律（`chip_square` 或 `chip_pulse`），一个用快速分解和弦的第二声部，例如 `(C4/s E4 G4 C5)x4`，`chip_triangle` 当低音，再加 `chip_drums`；每个声部一次只响一个音，不写和弦。情感里写 `"rubato": 0`，段落里写 `"rit": false`，整首写 `"loop": true`。参考示例 `pocket_meadow` 和 `last_continue`。

## 情感（让演奏像真人）

预设：
`neutral heroic epic battle sad romantic calm mysterious tense dark joyful playful nostalgic`

情感会影响：速度、弹性速度（rubato）、时间误差、力度、重音、乐句起伏、连奏、颤音、音色明暗、混响、倚音装饰、音准偏差。
可以混合微调：`{"preset": "sad", "intensity": 0.6, "rubato": 0.7, "ornament": 0.15}`。
不论情感怎么设，引擎都会：让每个乐手有自己的抢拍/拖拍习惯、弦乐铜管起音略慢、钢琴竖琴和弦微微琶音、最高音稍突出、句尾放慢、段尾渐慢、延长记号停住。

`seed` 决定随机性；`takes: 3` 会用不同种子录 3 遍，让用户挑最喜欢的一遍。

## 输出

```
曲名-日期-时间/
  mix.wav            最终混音（44.1 kHz 立体声 16 位）
  stems/*.wav        分轨（带混响，加起来接近总混音，可以拿去 DAW 重新混）
  performance.mid    真人化后的演奏 MIDI（拖进 DAW 用更好的音源重新渲染）
  score.mid          原谱 MIDI（量化的）
  score.musicxml     五线谱（MuseScore / Sibelius / Dorico 打开）
  score.json         乐谱
  overview.txt       段落 × 乐器一览
  report.json        这次演奏的统计：时长、响度、每轨用的音源
  render.json        文件清单
```

多遍（`takes`）时，每遍的混音、分轨和演奏 MIDI 在 `take1/`、`take2/`… 里。

## 会循环播放的音乐

游戏背景音乐通常会循环。渲染时用 `loop: true`（或在乐谱里写 `"loop": true`）：结尾无缝接回开头，没有空隙和爆音，最后几个音的混响会叠在第一小节上，结尾不渐慢，WAV 文件里带循环点。最后一小节要写得“还想继续”：停在属和弦或其他能引回第 1 小节的和声上，不要用长长的终止和弦，也不要写尾声。请使用 WAV：MP3 和 M4A 会在首尾加空白。

## 编曲建议

- 游戏主题曲常用结构：神秘/铺垫的 intro（4 小节）→ 主题 A（8 小节）→ 高潮 B（8 小节，旋律升高八度、加合唱和打击乐）→ 安静的 outro。
- 旋律要有一个好记的动机（2 小节以内），在 A、B、outro 里变化重复。
- 用 `copy` + `transpose: -12` 做八度叠加，铜管齐奏非常有气势。
- 低音（contrabass / cello）写根音，弦乐写长和弦，竖琴/钢琴写琶音，打击乐只在高潮段加。
- 力度要有层次：intro `pp` → A `mf` → B `f`/`ff` → outro `mp` → `pp`。
- 写完一定检查，不要让小节拍数出错。
