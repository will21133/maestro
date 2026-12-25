<p align="center">
  <img src="../maestro/app/static/icon.svg" width="88" height="88" alt="Maestro 图标">
</p>

<h1 align="center">Maestro</h1>

<p align="center">
  <b>让 AI 助手给你的游戏写配乐，再像真人一样演奏出来。</b><br>
  免费开源。Mac 和 Windows 应用、命令行、Python 包、MCP 服务器。
</p>

<p align="center">
  <a href="https://github.com/will21133/maestro/releases/latest">下载</a> ·
  <a href="#试听">试听</a> ·
  <a href="#接入-claudecursor-等-ai-助手mcp">AI / MCP</a> ·
  <a href="#常见问题">常见问题</a> ·
  <a href="../README.md">English</a>
</p>

![Maestro 应用界面](images/app.jpg)

## 这是什么

Maestro 把**文字乐谱变成可以直接用的游戏音乐**。Claude 这样的大模型用 JSON 写谱，Maestro 让虚拟乐队演奏，用真实乐器的采样发声，混音，然后导出：

- 总**混音**和每件乐器的**分轨**（WAV）
- 演奏版和原谱 **MIDI**
- **五线谱**（MusicXML，MuseScore、Sibelius、Dorico 都能打开）

大模型负责它擅长的：旋律、和声、曲式、配器。Maestro 负责它做不到的：时间、力度和声音。全部在自己的电脑上运行，结果可以改到每一个音。

**适合谁：**需要原创音乐的独立开发者和小团队，做游戏的学生、Game Jam 队伍，以及想快速出小样、再拿分轨和 MIDI 去 DAW 里继续做的作曲者。

## 试听

五首都是自带的示例乐谱，只用免费的 GeneralUser GS 采样库（32 MB）渲染。

| 曲子 | 情绪 | 音频 | 乐谱 |
|---|---|---|---|
| Ashen Crown | 英雄主题曲，管弦乐 | [m4a](audio/hero_theme.m4a) | [JSON](../maestro/examples/hero_theme.json) |
| Lantern Village | 温暖的村庄圆舞曲 | [m4a](audio/lantern_village.m4a) | [JSON](../maestro/examples/lantern_village.json) |
| Iron Tide | 快速的战斗音乐 | [m4a](audio/iron_tide.m4a) | [JSON](../maestro/examples/iron_tide.json) |
| The Drowned Library | 神秘的地下城 | [m4a](audio/drowned_library.m4a) | [JSON](../maestro/examples/drowned_library.json) |
| Bamboo Rain | 平静，古筝、笛子和二胡 | [m4a](audio/bamboo_rain.m4a) | [JSON](../maestro/examples/bamboo_rain.json) |

## 安装

### Mac 和 Windows 应用

在 [Releases](https://github.com/will21133/maestro/releases/latest) 下载，不需要装 Python。

| 系统 | 文件 |
|---|---|
| Apple 芯片的 Mac（M1 及以后），macOS 14 或更高 | `Maestro-…-macOS-arm64.dmg` |
| Intel 芯片的 Mac，macOS 14 或更高 | `Maestro-…-macOS-x86_64.dmg` |
| Windows 10 / 11，64 位 | `Maestro-…-Windows-x64-setup.exe`，或免安装的 `.zip` |

程序没有购买开发者证书签名，所以第一次打开时系统会警告：

- **Mac：**把 Maestro 拖到“应用程序”，打开一次，然后在“系统设置 → 隐私与安全性”里点**仍要打开**。
- **Windows：**点**更多信息**，再点**仍要运行**。

Maestro 会在浏览器里打开一个页面。页面由你电脑上的程序提供，别的电脑访问不到。

### Python 包

适合 Linux，或者已经装了 Python 3.9 以上的人。唯一的依赖是 numpy。

```bash
pip install git+https://github.com/will21133/maestro
maestro app
```

## 快速上手

1. 打开 Maestro，选一个示例，或打开 AI 助手写好的乐谱。
2. 看一览表：哪件乐器在哪一段演奏。乐谱有问题会列在下面。
3. 改某一段的情感、速度或随机种子，按**渲染**。
4. 试听，用 **M** 和 **S** 让单件乐器静音或独奏。
5. 下载 WAV、MIDI、MusicXML，或打开文件夹拿全部文件。

不下载任何东西时用的是内置合成音色。想要真实乐器，在**音色**页面安装 GeneralUser GS（32 MB）。

命令行也一样：

```bash
maestro fetch generaluser                         # 真实乐器，32 MB，只需一次
maestro check my_theme.json                       # 检查小节拍数、音域、结构
maestro render my_theme.json -o theme --takes 3   # 录三遍不同的演奏
```

## 接入 Claude、Cursor 等 AI 助手（MCP）

Maestro 自带 [MCP](https://modelcontextprotocol.io) 服务器。助手会先读写谱指南，然后写谱、检查、改错、渲染。之后直接用大白话提要求就行：“B 段再悲伤一点”“前奏只留弦乐”。

应用的**连接 AI** 页面里有针对你这次安装的现成配置，复制即可；`maestro connect` 会打印同样的内容。

**Claude Code**（Python 包）

```bash
claude mcp add --scope user maestro -- maestro mcp
```

**Claude Code**（Mac 应用）

```bash
claude mcp add --scope user maestro -- /Applications/Maestro.app/Contents/MacOS/Maestro mcp
```

**Claude Desktop、Cursor 等**

```json
{
  "mcpServers": {
    "maestro": {
      "command": "/Applications/Maestro.app/Contents/MacOS/Maestro",
      "args": ["mcp"]
    }
  }
}
```

Windows 上的命令是 `C:\\Users\\<用户名>\\AppData\\Local\\Programs\\Maestro\\maestro-cli.exe`。

然后可以这样说：*“给我的像素风游戏里的村庄写一首平静的主题曲，一分钟左右，用长笛和吉他。用 Maestro 检查乐谱并渲染。”*

| 工具 | 作用 |
|---|---|
| `get_guide` | 写谱指南：格式、音符写法、乐器、情感、编曲建议 |
| `get_example_score` | 一首完整的示例乐谱 |
| `check_score` | 检查小节拍数、音域、结构，返回时长和一览 |
| `render_score` | 演奏 + 混音，返回全部文件路径 |
| `list_renders` | 以前的渲染和文件 |
| `list_instruments`、`list_emotions` | 乐谱里能用的乐器和情感 |
| `list_sample_sources`、`download_samples` | 免费采样库，下载前助手必须先问你 |

## 乐谱格式

```json
{
  "title": "Ashen Crown", "tempo": 92, "key": "D minor",
  "form": ["intro", "A", "B", "outro"],
  "sections": {
    "intro": { "emotion": "mysterious", "dynamic": "pp" },
    "B": { "emotion": "epic", "dynamic": "f" }
  },
  "tracks": [
    { "name": "Horn", "instrument": "french_horn",
      "parts": { "A": "D4/q. A4/e A4/h | Bb4/q A4/q G4/q F4/q" } }
  ]
}
```

完整规则见[写谱指南](../maestro/AI_GUIDE.zh-CN.md)，AI 助手读的就是同一份。

## “像真人”具体做了什么

- 全乐队共用一条会呼吸的速度曲线：乐句里推拉，句尾放松，段尾渐慢，延长记号停住
- 每个乐手有自己的抢拍/拖拍习惯；弦乐、铜管起音比钢琴慢一点
- 力度跟着力度记号、强拍、乐句弧线和旋律轮廓走
- 钢琴、竖琴和弦自下而上微微琶音，最高音突出
- 颤音、细微的音准偏差、倚音、军鼓的鬼音
- 13 种情感预设，每段单独设置，可以微调
- 随机细节由种子决定：种子和音色相同，演奏就相同；换个种子就是另一遍

## 和其他方案比较

| | Maestro | AI 音频生成 | DAW + 采样库 | 聊天机器人写 MIDI |
|---|---|---|---|---|
| 得到什么 | 混音、分轨、MIDI、五线谱 | 成品音频 | 什么都能做 | 死板对齐的音符 |
| 改一个音、一件乐器 | 直接改乐谱 | 通常要重新生成 | 可以 | 要换别的软件 |
| 真实度 | 采样乐器里不错，受采样库限制 | 往往很高，还有人声 | 最高，但要技术和时间 | 看播放器 |
| 带歌词的人声 | 没有 | 很多都有 | 有 | 没有 |
| 门槛 | 会描述就行 | 会描述就行 | 要练几个月 | 一些 |
| 离线 | 可以（写谱的 AI 助手除外） | 大多不行 | 可以 | 部分 |
| 价格 | 免费开源 | 常要订阅 | 免费到昂贵 | 免费 |

一句话：想要带人声的成品录音，选音频生成；会用 DAW 又要完全掌控，选 DAW；想要能改、能拆成分轨、不用录音棚的音乐，选 Maestro。

## 局限

- 作曲质量取决于大模型和你的要求。Maestro 检查的是拍数和音域，不是品味。
- 没有带歌词的演唱，也不能放录音轨。
- 还不能自动做无缝循环：结尾会渐慢，混响会自然消失。
- 音色不错，但比不上昂贵的专业采样库。可以换别的 SoundFont（`.sf2`）或单音 WAV 文件夹，或把 `performance.mid` 放进 DAW 用更好的音源。
- 没有实现 SoundFont 的调制器和滤波包络，所以有的音色比 FluidSynth 里简单。

## 常见问题

**免费吗？** 免费。代码是 MIT 授权，没有账号、订阅和跟踪。

**能用在商业游戏里吗？** Maestro 对你的音乐不主张任何权利。请另外看两份授权：所用采样库的授权（见下表），以及写谱的 AI 服务的条款。

**要联网吗？** 只有下载采样库和使用 AI 助手时需要。Maestro 自己不发送任何数据。

**要懂乐理吗？** 不用。你描述场景，助手写谱。懂的话也可以自己写、自己改。

**支持哪些模型？** 任何支持 MCP 的客户端。不支持 MCP 的，把[写谱指南](../maestro/AI_GUIDE.zh-CN.md)发给模型，让它写 JSON，再粘贴到应用里。

**渲染要多久？** 五首示例每首一分钟左右，在 Apple 芯片的 Mac 上每遍大约需要 5–15 秒处理器时间。

**文件在哪里？** 在用户文件夹的 `Music/Maestro`（“音乐”文件夹）里，每次渲染一个文件夹。用环境变量 `MAESTRO_OUTPUT` 可以改位置。采样库在用户数据文件夹，或 `MAESTRO_SAMPLES` 指定的位置。

**怎么关闭？** 按页面上的**退出**。Mac 和 Windows 应用在关掉页面大约 15 分钟后也会自己停止。如果是在终端里用 `maestro app` 启动的，在终端按 Ctrl+C。

**怎么切换语言？** 默认跟随系统。`MAESTRO_LANG=zh` 或 `MAESTRO_LANG=en` 可以指定，应用右上角也能切换。

## 采样库和授权

采样库不包含在 Maestro 里，点一下或运行 `maestro fetch <名称>` 安装。

| 名称 | 采样库 | 大小 | 授权 |
|---|---|---|---|
| `generaluser` | [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS)，作者 S. Christian Collins | 32 MB | 自定许可：个人和商业音乐都可免费使用 |
| `musescore` | [MuseScore General](https://musescore.org/en/handbook/3/soundfonts-and-sfz-files) | 216 MB | MIT |
| `salamander` | [Salamander Grand Piano](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html)，作者 Alexander Holm | 310 MB | CC BY 3.0（需署名） |
| `vsco2` | [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) | 约 1 GB | CC0 |
| `sso` | [Sonatina Symphonic Orchestra](https://github.com/peastman/sso) | 约 500 MB | CC Sampling Plus 1.0 |

## 授权

代码：[MIT](../LICENSE)。引用请用 [CITATION.cff](../CITATION.cff)。
