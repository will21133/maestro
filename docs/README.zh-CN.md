# Maestro：AI 写谱的游戏配乐工具

想给游戏配乐，但不会作曲，也没有预算请人：让 AI 助手写谱，Maestro 用真实乐器的采样把它演奏出来。免费，Mac 和 Windows 都能用。

[**下载**](https://github.com/will21133/maestro/releases/latest) · [English](../README.md)

![Maestro 界面：每件乐器在哪一段演奏、每段的情绪，以及渲染好的成品](images/app.jpg)

先听再往下看。这几首是软件自带的。管弦乐那几首只用了免费的 32 MB 音色库，8-bit 的两首连音色库都不用装：

| 曲子 | 情绪 | 音频 | 乐谱 |
|---|---|---|---|
| Ashen Crown | 英雄主题曲，管弦乐 | [m4a](audio/hero_theme.m4a) | [JSON](../maestro/examples/hero_theme.json) |
| Lantern Village | 温暖的村庄圆舞曲 | [m4a](audio/lantern_village.m4a) | [JSON](../maestro/examples/lantern_village.json) |
| Iron Tide | 快速的战斗音乐 | [m4a](audio/iron_tide.m4a) | [JSON](../maestro/examples/iron_tide.json) |
| The Drowned Library | 神秘的地下城 | [m4a](audio/drowned_library.m4a) | [JSON](../maestro/examples/drowned_library.json) |
| Bamboo Rain | 平静，古筝、笛子和二胡 | [m4a](audio/bamboo_rain.m4a) | [JSON](../maestro/examples/bamboo_rain.json) |
| Pocket Meadow | 轻快的 8-bit 平台跳跃，可循环 | [m4a](audio/pocket_meadow.m4a) | [JSON](../maestro/examples/pocket_meadow.json) |
| Last Continue | 8-bit 头目战，可循环 | [m4a](audio/last_continue.m4a) | [JSON](../maestro/examples/last_continue.json) |

导出的有混音、每件乐器单独一轨（WAV）、MIDI 和五线谱（MusicXML）。嫌长笛吵，就去掉长笛；哪一小节不对，就改那一小节。这是它和“直接生成一段录音”的服务最大的区别。

## 怎么用

1. 告诉 Claude 这样的助手你要什么：“给像素风游戏的村庄写一首平静的主题，一分钟左右，用长笛和吉他。”它写好乐谱，并用 Maestro 检查。
2. 打开乐谱，看到每件乐器在哪一段演奏，有错也会列出来。
3. 改某一段的情绪或整首的速度，点**渲染**，然后听。**M** 是静音，**S** 是只听这一件。
4. 把文件放进游戏，或者把 MIDI 拿到别的音乐软件里继续改。

要用真实乐器的声音，先在**音色**页装一次 GeneralUser GS（32 MB）。不装的话，听到的是简单的内置合成器。8-bit 音色一直是内置的。

## 先知道这些

- 作曲质量取决于大模型和你的要求。Maestro 检查的是拍数和音域，不是品味。
- 没有带歌词的演唱，也不能放录音轨。
- 勾选“无缝循环”后，整首曲子可以首尾相接地重复。只播一次的前奏需要单独做成一首。
- 音色不错，但比不上昂贵的专业采样库。可以换别的 SoundFont（`.sf2`）或单音 WAV 文件夹，或把 `performance.mid` 放进 DAW 用更好的音源。
- 没有实现 SoundFont 的调制器和滤波包络，所以有的音色比 FluidSynth 里简单。

想马上要一段带人声的成品，音频生成服务更合适；会用 DAW 的话，自己做控制得更细。Maestro 适合介于两者之间的人。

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

## 配合 AI 助手

Maestro 自带 MCP 服务器，助手可以自己写谱、检查、渲染。[怎么连接](ai-assistants.zh-CN.md)。不用 MCP 也行：把[写谱指南](../maestro/AI_GUIDE.zh-CN.md)发给任意大模型，让它写出 JSON，再粘贴到应用里。

## 常见问题

**免费吗？** 免费。代码是 MIT 授权，没有账号、订阅和跟踪。

**能用在商业游戏里吗？** Maestro 对你的音乐不主张任何权利。请另外看两份授权：所用采样库的授权（见下表），以及写谱的 AI 服务的条款。

**要联网吗？** 只有下载采样库和使用 AI 助手时需要。Maestro 自己不发送任何数据；你让它检查新版本时，它只向 GitHub 问版本号。

**要懂乐理吗？** 不用。你描述场景，助手写谱。懂的话也可以自己写、自己改。

**支持哪些模型？** 任何支持 MCP 的客户端。不支持 MCP 的，把[写谱指南](../maestro/AI_GUIDE.zh-CN.md)发给模型，让它写 JSON，再粘贴到应用里。

**渲染要多久？** 五首示例每首一分钟左右，在 Apple 芯片的 Mac 上每遍大约需要 5–15 秒处理器时间。

**文件在哪里？** 在用户文件夹的 `Music/Maestro`（“音乐”文件夹）里，每次渲染一个文件夹。用环境变量 `MAESTRO_OUTPUT` 可以改位置。采样库在用户数据文件夹，或 `MAESTRO_SAMPLES` 指定的位置。

**怎么关闭？** 按页面上的**退出**。Mac 和 Windows 应用在关掉页面大约 15 分钟后也会自己停止。如果是在终端里用 `maestro app` 启动的，在终端按 Ctrl+C。

**怎么切换语言？** 默认跟随系统。`MAESTRO_LANG=zh` 或 `MAESTRO_LANG=en` 可以指定，应用右上角也能切换。

<details>
<summary><b>乐谱长什么样，怎么演奏出来</b></summary>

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

- 全乐队共用一条会呼吸的速度曲线：乐句里推拉，句尾放松，段尾渐慢，延长记号停住
- 每个乐手有自己的抢拍/拖拍习惯；弦乐、铜管起音比钢琴慢一点
- 力度跟着力度记号、强拍、乐句弧线和旋律轮廓走
- 钢琴、竖琴和弦自下而上微微琶音，最高音突出
- 颤音、细微的音准偏差、倚音、军鼓的鬼音
- 13 种情感预设，每段单独设置，可以微调
- 随机细节由种子决定：种子和音色相同，演奏就相同；换个种子就是另一遍

</details>

<details>
<summary><b>音色库和许可</b></summary>

采样库不包含在 Maestro 里，点一下或运行 `maestro fetch <名称>` 安装。

| 名称 | 采样库 | 大小 | 授权 |
|---|---|---|---|
| `generaluser` | [GeneralUser GS](https://github.com/mrbumpy409/GeneralUser-GS)，作者 S. Christian Collins | 32 MB | 自定许可：个人和商业音乐都可免费使用 |
| `musescore` | [MuseScore General](https://musescore.org/en/handbook/3/soundfonts-and-sfz-files) | 216 MB | MIT |
| `salamander` | [Salamander Grand Piano](https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html)，作者 Alexander Holm | 310 MB | CC BY 3.0（需署名） |
| `vsco2` | [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) | 约 1 GB | CC0 |
| `sso` | [Sonatina Symphonic Orchestra](https://github.com/peastman/sso) | 约 500 MB | CC Sampling Plus 1.0 |

</details>

## 怎么做出来的

我是学生，开发时大量借助了 AI 编程工具，提交记录里都看得到。示例乐谱也是 AI 写的，这个软件本来就是干这个的。

## 许可证

代码：[MIT](../LICENSE)。引用请用 [CITATION.cff](../CITATION.cff)。
