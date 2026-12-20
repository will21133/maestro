# Maestro · 让大模型给你的游戏写配乐

大模型写谱 → 虚拟乐队**像真人一样**演奏（情感、弹性速度、随机误差）→ 真实乐器采样渲染 → 混音 → 导出五线谱。

带一个 **MCP 服务器**：在 Claude、Cursor 等支持 MCP 的客户端里，直接说"给我的像素风冒险游戏写一首主题曲"就能出歌。

- 只依赖 Python 3.9+ 和 numpy，不需要 fluidsynth / ffmpeg / DAW
- 真实乐器：读取 SoundFont（.sf2）和单音 WAV 采样库，一条命令下载免费采样
- 输出：总混音 WAV、分轨 WAV、演奏版 MIDI、原谱 MIDI、MusicXML 五线谱（MuseScore 可打开）

## 安装

```bash
git clone <仓库地址> maestro && cd maestro
pip install -e .
maestro fetch generaluser      # 下载真实乐器采样（31 MB，可选但强烈推荐）
```

不想安装也可以：在仓库目录里用 `python3 -m maestro …` 代替 `maestro …`。

## 在大模型里用（MCP）

**Claude Code**

```bash
claude mcp add maestro -- maestro mcp
```

**Claude Desktop / Cursor 等**（在 MCP 配置文件里加）

```json
{
  "mcpServers": {
    "maestro": {
      "command": "maestro",
      "args": ["mcp"],
      "env": { "MAESTRO_OUTPUT": "/Users/你/Music/Maestro" }
    }
  }
}
```

如果客户端找不到 `maestro` 命令，把 `command` 换成 `python3`，`args` 换成 `["-m", "maestro", "mcp"]`，并把仓库路径加进 `env` 的 `PYTHONPATH`。

| 工具 | 作用 |
|---|---|
| `get_guide` | 写谱指南（格式、乐器、情感、编曲建议） |
| `get_example_score` | 一首完整示例主题曲 |
| `check_score` | 检查小节拍数、音域、语法 |
| `render_score` | 演奏 + 混音，返回输出文件路径 |
| `list_instruments` / `list_emotions` | 乐器和情感预设 |
| `list_sample_sources` / `download_samples` | 免费采样库（下载前模型会先征求你同意） |

环境变量：`MAESTRO_OUTPUT` 输出目录（默认 `~/Music/Maestro`），`MAESTRO_SAMPLES` 采样库目录（默认仓库里的 `samples/`）。

## 命令行

```bash
maestro check  maestro/examples/hero_theme.json
maestro render maestro/examples/hero_theme.json -o out/hero --takes 2
maestro instruments | maestro emotions | maestro sources
```

## 乐谱长什么样

```json
{
  "title": "Ashen Crown", "tempo": 92, "key": "D minor",
  "form": ["intro", "A", "B", "outro"],
  "sections": { "intro": { "emotion": "mysterious", "dynamic": "pp" },
                "B": { "emotion": "epic", "dynamic": "f" } },
  "tracks": [
    { "name": "Horn", "instrument": "french_horn",
      "parts": { "A": "D4/q. A4/e A4/h | Bb4/q A4/q G4/q F4/q" } }
  ]
}
```

完整规则见 [maestro/AI_GUIDE.md](maestro/AI_GUIDE.md)，完整示例见 [maestro/examples/hero_theme.json](maestro/examples/hero_theme.json)。

## "像真人"具体做了什么

- 全乐队共用一条会呼吸的速度曲线：乐句里推拉，句尾放松，段尾渐慢，延长记号停住
- 每个乐手有自己的抢拍/拖拍习惯；弦乐、铜管、合唱起音比钢琴慢
- 力度：渐强渐弱、强拍、乐句弧线、旋律轮廓、随机波动
- 钢琴/竖琴和弦自下而上微琶音，最高音突出；钢琴踏板
- 颤音、细微音准偏差、倚音装饰、鼓的鬼音和踩镲强弱
- 12 种情感预设（英雄、史诗、战斗、悲伤、浪漫、平静、神秘、紧张、黑暗、欢快、俏皮、怀旧），可按段落设置、混合微调
- `--takes N` 录多遍，每遍随机细节不同

## 模块

| 文件 | 作用 |
|---|---|
| `maestro/notation.py` | 乐谱文本解析、段落/曲式组装、八度叠加 copy |
| `maestro/emotion.py` | 情感预设 → 演奏参数 |
| `maestro/perform.py` | 真人化演奏引擎 |
| `maestro/sf2.py` | 纯 numpy 的 SoundFont 读取与采样播放 |
| `maestro/wavlib.py` | WAV 读写、单音 WAV 采样库 |
| `maestro/synth.py` | 没有采样时的后备音源 |
| `maestro/render.py` | 渲染、声像、卷积混响、母带 |
| `maestro/export.py` | MIDI、MusicXML |
| `maestro/api.py` | 命令行和 MCP 共用接口 |
| `maestro/mcp_server.py` | MCP 服务器（stdio，零依赖） |

## 授权

代码：MIT（见 [LICENSE](LICENSE)）。

采样库**不包含在仓库里**，由用户自行下载，各自遵循原作者的授权：

| 采样库 | 授权 |
|---|---|
| GeneralUser GS | 作者自定许可：可自由用于音乐制作（含商用），可修改、可放进软件项目 |
| MuseScore General | MIT |
| Salamander Grand Piano | CC-BY 3.0（需署名 Alexander Holm） |
| VSCO-2 Community Edition | CC0 |
| Sonatina Symphonic Orchestra | CC Sampling Plus 1.0 |

用 Maestro 渲染出来的音乐归你所有，可以用在自己的游戏里。
