"use strict";
/* Maestro local app: one page, no framework. The server is maestro/app/server.py. */

const TEXT = {
  en: {
    studio: "Studio", sounds: "Sounds", connect: "Connect AI", language: "Language", quit: "Quit",
    offline: "Maestro is not running any more. Open it again to continue.",
    quitDone: "Maestro has stopped. You can close this page.",
    openFile: "Open score", paste: "Paste score", examples: "Examples", earlier: "Earlier renders",
    noRenders: "Nothing yet. Your renders appear here.", problems: "Problems in this score",
    performance: "Performance", tempo: "Tempo (BPM)", seed: "Seed", newSeed: "New", takes: "Takes", updateAsk: "Check for a new version", updateAuto: "Check once a day", updateNone: "This is the newest version.", updateFailed: "No answer from GitHub. Try again later.", updateNew: "New version, open the download page:", loop: "Seamless loop", loopNote: "This render repeats without a gap.", reset: "Undo changes",
    render: "Render", rendering: "Rendering", cancel: "Cancel",
    seedNote: "The seed decides the small human differences. The same seed always gives the same performance.",
    download: "Download", dlWav: "Mix (WAV)", dlPerf: "Performance (MIDI)", dlMidi: "Score (MIDI)",
    dlXml: "Sheet music (MusicXML)", dlJson: "Score (JSON)", openFolder: "Open folder",
    play: "Play", pause: "Pause", mute: "Mute", solo: "Solo", position: "Position", take: "Take",
    bars: "bars", bar: "bar", length: "length", synth: "Built-in synth. Install a free sample library under Sounds for real instruments.",
    partSynth: "Some tracks use the built-in synth.", loadingStems: "Loading the stems",
    stemsHint: "Use M and S in the overview to mute or solo instruments.", noStems: "The stems could not be loaded.",
    noStemFiles: "This render has no stems.", changed: "The settings have changed since this render.",
    soundsIntro: "Maestro works without downloads, using its built-in synth. For real instruments, install a free sample library. Nothing is downloaded until you press the button.",
    install: "Download", installed: "Installed", recommended: "Recommended", licence: "Licence", website: "Website",
    downloading: "Downloading", samplesFolder: "Libraries are stored in",
    connectIntro: "Let an AI assistant write scores and render them on this computer through the Model Context Protocol (MCP).",
    file: "File", copy: "Copy", copied: "Copied", tryIt: "Then ask, for example",
    pasteTitle: "Paste a JSON score", useScore: "Use this score",
  },
  zh: {
    studio: "工作台", sounds: "音色", connect: "连接 AI", language: "语言", quit: "退出",
    offline: "Maestro 已经停止运行，请重新打开应用。",
    quitDone: "Maestro 已停止，可以关闭这个页面。",
    openFile: "打开乐谱", paste: "粘贴乐谱", examples: "示例", earlier: "以前的渲染",
    noRenders: "还没有。渲染结果会出现在这里。", problems: "乐谱里的问题",
    performance: "演奏", tempo: "速度（BPM）", seed: "随机种子", newSeed: "换一个", takes: "遍数", updateAsk: "检查新版本", updateAuto: "每天自动检查一次", updateNone: "已是最新版本。", updateFailed: "没有连上 GitHub，请稍后再试。", updateNew: "有新版本，打开下载页：", loop: "无缝循环", loopNote: "这一版可以首尾无缝循环。", reset: "撤销修改",
    render: "渲染", rendering: "正在渲染", cancel: "取消",
    seedNote: "随机种子决定细小的人为差别。相同的种子总是得到相同的演奏。",
    download: "下载", dlWav: "混音（WAV）", dlPerf: "演奏（MIDI）", dlMidi: "原谱（MIDI）",
    dlXml: "五线谱（MusicXML）", dlJson: "乐谱（JSON）", openFolder: "打开文件夹",
    play: "播放", pause: "暂停", mute: "静音", solo: "独奏", position: "位置", take: "第",
    bars: "小节", bar: "小节", length: "时长", synth: "现在用的是内置合成音色。在“音色”里安装免费采样库，就能换成真实乐器。",
    partSynth: "有的轨道用的是内置合成音色。", loadingStems: "正在载入分轨",
    stemsHint: "用一览表里的 M 和 S 让乐器静音或独奏。", noStems: "分轨载入失败。",
    noStemFiles: "这次渲染没有分轨。", changed: "这次渲染之后，设置有改动。",
    soundsIntro: "不下载任何东西也能用，Maestro 自带合成音色。想要真实乐器，可以安装免费采样库。按下按钮之前不会下载任何内容。",
    install: "下载", installed: "已安装", recommended: "推荐", licence: "授权", website: "网页",
    downloading: "正在下载", samplesFolder: "采样库保存在",
    connectIntro: "通过 MCP（Model Context Protocol），让 AI 助手在这台电脑上写谱并渲染。",
    file: "文件", copy: "复制", copied: "已复制", tryIt: "然后可以这样说",
    pasteTitle: "粘贴 JSON 乐谱", useScore: "使用这份乐谱",
  },
};

const $ = (id) => document.getElementById(id);
const clone = (x) => JSON.parse(JSON.stringify(x));
let lang = localStorage.getItem("maestro-lang") || (navigator.language.toLowerCase().startsWith("zh") ? "zh" : "en");
const t = (key) => TEXT[lang][key];

const S = {
  app: null, raw: null, source: "", check: null, edits: { emotions: {}, tempo: null, seed: null },
  result: null, resultKey: "", take: 0, job: null, download: null, stopped: false,
};

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (k in node && k !== "list") node[k] = v;
    else node.setAttribute(k, v);
  }
  node.append(...children.filter((c) => c !== null && c !== undefined));
  return node;
}

async function api(path, body) {
  const options = { headers: { "X-Maestro-Lang": lang } };
  if (body !== undefined) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, options);
  } catch (e) {
    $("offline").hidden = false;
    throw e;
  }
  if (!S.stopped) $("offline").hidden = true;
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function show(id, message) {
  $(id).hidden = !message;
  $(id).textContent = message || "";
}

const clock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/* ---------------------------------------------------------------- score and its edits */
function sectionDef(raw, name, create) {
  if (Array.isArray(raw.sections)) {
    let d = raw.sections.find((s) => s.name === name);
    if (!d && create) raw.sections.push((d = { name }));
    return d;
  }
  if (!raw.sections && create) raw.sections = {};
  if (create && !raw.sections[name]) raw.sections[name] = {};
  return raw.sections ? raw.sections[name] : undefined;
}

/* The score with the changes made in the page. */
function effective() {
  const raw = clone(S.raw);
  for (const [name, preset] of Object.entries(S.edits.emotions)) {
    const def = sectionDef(raw, name, true);
    const old = def.emotion !== undefined ? def.emotion : raw.emotion;
    def.emotion = old && typeof old === "object" ? { ...old, preset } : preset;
  }
  if (S.edits.tempo) {
    const ratio = S.edits.tempo / (raw.tempo || 100);
    raw.tempo = S.edits.tempo;
    const defs = Array.isArray(raw.sections) ? raw.sections : Object.values(raw.sections || {});
    for (const d of defs) if (d.tempo) d.tempo = Math.min(400, Math.max(20, Math.round(d.tempo * ratio * 10) / 10));
  }
  if (S.edits.seed !== null) raw.seed = S.edits.seed;
  return raw;
}

const edited = () => Object.keys(S.edits.emotions).length > 0 || S.edits.tempo !== null || S.edits.seed !== null;

async function loadScore(score, source, result = null) {
  const data = await api("/api/check", { score });
  player.stop();
  S.raw = data.score;
  S.source = source;
  S.check = data.check;
  S.edits = { emotions: {}, tempo: null, seed: null };
  S.take = 0;
  $("loop").checked = data.score.loop === true;
  setResult(result);
  show("job-error", "");
  drawAll();
}

let checkTimer = 0;
function scoreChanged() {
  clearTimeout(checkTimer);
  $("reset").hidden = !edited();
  checkTimer = setTimeout(async () => {
    const raw = S.raw;
    const data = await api("/api/check", { score: effective() });
    if (raw !== S.raw) return;
    S.check = data.check;
    drawScore();
    drawResult();
  }, 250);
}

/* ---------------------------------------------------------------- drawing */
function drawTexts() {
  document.documentElement.lang = lang === "zh" ? "zh-Hans" : "en";
  document.querySelectorAll("[data-t]").forEach((n) => { n.textContent = t(n.dataset.t); });
  $("lang").value = lang;
  $("seek").setAttribute("aria-label", t("position"));
  $("take").setAttribute("aria-label", t("take"));
}

function drawExamples() {
  $("examples").replaceChildren(...S.app.examples.map((e) => el("li", {},
    el("button", {
      type: "button", "aria-current": S.source === "example:" + e.id,
      onclick: guard(async () => loadScore((await api("/api/examples/" + e.id)).score, "example:" + e.id)),
    }, el("strong", {}, e.title), el("small", {}, e.description)))));
}

async function drawRenders() {
  const { renders } = await api("/api/renders");
  $("renders").replaceChildren(...(renders.length ? renders.map((r) => el("li", {},
    el("button", {
      type: "button", "aria-current": S.result !== null && S.result.id === r.id,
      onclick: guard(() => openRender(r.id)),
    }, el("strong", {}, r.title), el("small", {}, `${r.created.replace("T", " ").slice(0, 16)}, ${clock(r.duration_s)}`)))
  ) : [el("li", { class: "empty" }, t("noRenders"))]));
}

function drawScore() {
  const c = S.check;
  $("work").hidden = !c;
  if (!c) return;
  show("score-error", c.fatal ? c.problems[0] : "");
  document.querySelectorAll(".timeline-box, .settings").forEach((n) => { n.hidden = c.fatal; });
  $("render").disabled = S.job !== null;
  if (c.fatal) {
    $("title").textContent = String(S.raw.title || "");
    $("meta").textContent = "";
    $("problems").hidden = true;
    return;
  }
  $("title").textContent = c.title;
  $("meta").textContent = [c.key, c.time_signature, `${Math.round(c.tempo)} BPM`,
    `${t("length")} ${clock(c.duration_s)}`].join(lang === "zh" ? "，" : ", ");
  $("problems").hidden = c.problems.length === 0;
  $("problems").querySelector("ul").replaceChildren(...c.problems.map((p) => el("li", {}, p)));
  if (document.activeElement !== $("tempo")) $("tempo").value = c.tempo;
  if (document.activeElement !== $("seed")) $("seed").value = c.seed;
  $("reset").hidden = !edited();
  drawSections();
  drawTimeline();
}

function drawSections() {
  const seen = new Map();
  for (const s of S.check.sections) if (!seen.has(s.name)) seen.set(s.name, s);
  const box = $("sections");
  if (box.contains(document.activeElement) && box.children.length === seen.size) return;
  box.replaceChildren(...[...seen.values()].map((s) => {
    const select = el("select", {
      onchange: (e) => { S.edits.emotions[s.name] = e.target.value; scoreChanged(); },
    }, ...S.app.emotions.map((e) => el("option", { value: e.id }, e.label)));
    select.value = s.emotion || "neutral";
    return el("label", {}, el("span", {}, `${s.name}, ${s.bars} ${s.bars === 1 ? t("bar") : t("bars")}`), select);
  }));
}

function drawTimeline() {
  const c = S.check;
  const label = Object.fromEntries(S.app.emotions.map((e) => [e.id, e.label]));
  const total = c.sections.reduce((n, s) => n + s.bars, 0);
  const starts = new Set();
  let at = 0;
  const head = el("div", { class: "t-head" });
  for (const s of c.sections) {
    starts.add(at);
    at += s.bars;
    const box = el("div", { class: "t-sec", title: `${s.name}, ${label[s.emotion]}, ${s.dynamic}` },
      el("span", {}, s.name), el("small", {}, label[s.emotion]));
    box.style.width = `${(100 * s.bars) / total}%`;
    head.append(box);
  }
  const nodes = [el("div", { class: "t-label" }), head];
  for (const [name, row] of Object.entries(c.grid)) {
    const toggle = (kind, text) => el("button", {
      type: "button", title: `${t(kind)}: ${name}`, "aria-label": `${t(kind)}: ${name}`,
      "aria-pressed": player[kind].has(name), disabled: !stemUrl(name), onclick: () => player.toggle(kind, name),
    }, text);
    const instrument = c.tracks[name].instrument.replace(/_/g, " ");
    nodes.push(el("div", { class: "t-label" }, el("span", { class: "name", title: `${name}, ${instrument}` }, name),
      toggle("mute", "M"), toggle("solo", "S")));
    nodes.push(el("div", { class: "t-row" + (player.audible(name) ? "" : " off") }, ...row.map((v, i) => {
      const cell = el("div", { class: "cell" + (v ? " on" : "") + (starts.has(i) ? " first" : "") });
      if (v) cell.style.opacity = String(0.25 + 0.75 * v);
      return cell;
    })));
  }
  const line = el("div", { class: "t-line", id: "line" });
  const area = el("div", { class: "t-area" + (S.result ? " live" : ""), id: "area",
    onclick: (e) => {
      if (!S.result) return;
      const box = e.currentTarget.getBoundingClientRect();
      player.seek(barToTime(((e.clientX - box.left) / box.width) * barCount()));
    } }, line);
  line.hidden = !S.result;
  $("timeline").replaceChildren(area, ...nodes);
  for (const n of $("timeline").children) if (n !== area) n.style.gridColumn = n.classList.contains("t-label") ? "1" : "2";
  let r = 1;
  for (let i = 0; i < nodes.length; i += 2, r++) { nodes[i].style.gridRow = r; nodes[i + 1].style.gridRow = r; }
  area.style.gridRow = `1 / span ${r - 1}`;
  drawTime();
}

function drawResult() {
  const r = S.result;
  $("result").hidden = !r;
  if (!r) return;
  const m = r.render;
  const take = m.takes[S.take];
  const url = (path) => fileUrl(path) + "?download";
  $("dl-wav").href = url(take.mix);
  $("dl-perf").href = url(take.performance_midi);
  $("dl-midi").href = url(m.score_midi);
  $("dl-xml").href = url(m.musicxml);
  $("dl-json").href = url(m.score);
  $("take").hidden = m.takes.length < 2;
  $("take").replaceChildren(...m.takes.map((x, i) => el("option", { value: i },
    lang === "zh" ? `第 ${i + 1} 遍（种子 ${x.seed}）` : `Take ${i + 1} (seed ${x.seed})`)));
  $("take").value = S.take;
  $("length").textContent = clock(take.audio_s);
  $("seek").max = take.audio_s;
  drawNote();
  drawTime();
}

function drawNote(message) {
  const take = S.result.render.takes[S.take];
  const kinds = Object.values(take.sound_sources);
  const notes = [];
  if (S.resultKey !== JSON.stringify(effective())) notes.push(t("changed"));
  if (message) notes.push(message);
  else notes.push(Object.keys(take.stems).length ? t("stemsHint") : t("noStemFiles"));
  if (take.loop) notes.push(t("loopNote"));
  if (!take.using_real_samples) notes.push(t("synth"));
  else if (kinds.some((k) => /built-in synth|内置合成/.test(k))) notes.push(t("partSynth"));
  $("listen-note").textContent = notes.join(" ");
}

function drawAll() {
  drawUpdate();
  drawExamples();
  drawRenders().catch(() => {});
  drawScore();
  drawResult();
}

/* ---------------------------------------------------------------- results and playing */
const fileUrl = (path) => `/files/${encodeURIComponent(S.result.id)}/${path.split("/").map(encodeURIComponent).join("/")}`;
const stemUrl = (name) => {
  const path = S.result && S.result.render.takes[S.take].stems[name];
  return path ? fileUrl(path) : null;
};

function setResult(result) {
  S.result = result;
  S.resultKey = result ? JSON.stringify(result.score) : "";
  player.load();
}

async function openRender(id) {
  const r = await api("/api/renders/" + encodeURIComponent(id));
  if (r.score) await loadScore(r.score, "render:" + id, r);
}

const barTimes = () => S.result.render.takes[S.take].bar_times;
const barCount = () => barTimes().length - 1;
function barToTime(bar) {
  const b = barTimes();
  const i = Math.min(b.length - 2, Math.max(0, Math.floor(bar)));
  return b[i] + (b[i + 1] - b[i]) * Math.min(1, Math.max(0, bar - i));
}
function timeToBar(time) {
  const b = barTimes();
  if (time >= b[b.length - 1]) return b.length - 1;
  let i = 0;
  while (i < b.length - 2 && b[i + 1] <= time) i++;
  return i + Math.min(1, Math.max(0, (time - b[i]) / (b[i + 1] - b[i])));
}

/* The mix is streamed by an audio element. Muting or soloing loads the stems and plays them in sync. */
const player = {
  audio: new Audio(), ctx: null, stems: null, stemMode: false, playing: false, offset: 0, startedAt: 0,
  mute: new Set(), solo: new Set(), loading: 0,

  load() {
    this.stop();
    this.stems = null;
    this.stemMode = false;
    this.mute.clear();
    this.solo.clear();
    this.loading++;
    this.offset = 0;
    if (S.result) this.audio.src = fileUrl(S.result.render.takes[S.take].mix);
    else this.audio.removeAttribute("src");
  },
  loops() { return !!(S.result && S.result.render.takes[S.take].loop); },
  length() { return S.result ? S.result.render.takes[S.take].audio_s : 0; },
  time() {
    if (!this.playing) return this.offset;
    let now = this.stemMode ? this.offset + this.ctx.currentTime - this.startedAt : this.audio.currentTime;
    if (this.loops() && now > 0) now %= this.length();
    return Math.min(this.length(), Math.max(0, now));
  },
  audible(name) { return this.solo.size ? this.solo.has(name) : !this.mute.has(name); },
  async play() {
    if (this.playing || !S.result) return;
    if (this.offset >= this.length() - 0.05) this.offset = 0;
    // An audio element leaves a gap when it repeats; decoded sound does not
    if (this.loops() && !this.stems && Object.keys(S.result.render.takes[S.take].stems).length) await this.loadStems();
    if (this.playing) return;
    this.audio.loop = this.loops();
    if (this.stemMode) {
      await this.ctx.resume();
      this.startedAt = this.ctx.currentTime + 0.05;
      for (const s of this.stems.values()) {
        s.node = this.ctx.createBufferSource();
        s.node.buffer = s.buffer;
        s.node.connect(s.gain);
        s.node.loop = this.loops();
        s.node.start(this.startedAt, this.offset);
      }
      this.playing = true;
    } else {
      this.audio.currentTime = this.offset;
      this.playing = true;
      try { await this.audio.play(); } catch (e) { this.playing = false; }
    }
    $("play").classList.toggle("on", this.playing);
    drawTime();
  },
  pause() {
    if (!this.playing) return;
    this.offset = this.time();
    this.playing = false;
    this.audio.pause();
    if (this.stems) for (const s of this.stems.values()) if (s.node) { s.node.stop(); s.node.disconnect(); s.node = null; }
    $("play").classList.remove("on");
    drawTime();
  },
  stop() { this.pause(); this.offset = 0; },
  seek(time) {
    const was = this.playing;
    this.pause();
    this.offset = Math.min(this.length(), Math.max(0, time));
    if (was) this.play();
    drawTime();
  },
  async toggle(kind, name) {
    const set = this[kind];
    if (set.has(name)) set.delete(name); else set.add(name);
    drawTimeline();
    if (!this.stems && !(await this.loadStems())) return;
    for (const [n, s] of this.stems) s.gain.gain.setTargetAtTime(this.audible(n) ? 1 : 0, this.ctx.currentTime, 0.015);
  },
  async loadStems() {
    const ticket = ++this.loading;
    const paths = Object.keys(S.result.render.takes[S.take].stems);
    this.ctx = this.ctx || new AudioContext();
    // Decoded sound needs 8 bytes per frame; long pieces with many stems are decoded at half the rate.
    const large = this.length() * paths.length * this.ctx.sampleRate * 8 > 900e6;
    const decoder = large ? new OfflineAudioContext(2, 1, 22050) : this.ctx;
    const stems = new Map();
    try {
      for (const [i, name] of paths.entries()) {
        drawNote(`${t("loadingStems")} ${i + 1}/${paths.length}`);
        const res = await fetch(stemUrl(name));
        if (!res.ok) throw new Error(res.statusText);
        const buffer = await decoder.decodeAudioData(await res.arrayBuffer());
        if (ticket !== this.loading) return false;
        const gain = this.ctx.createGain();
        gain.gain.value = this.audible(name) ? 1 : 0;
        gain.connect(this.ctx.destination);
        stems.set(name, { buffer, gain, node: null });
      }
    } catch (e) {
      if (ticket === this.loading) { this.mute.clear(); this.solo.clear(); drawTimeline(); drawNote(t("noStems")); }
      return false;
    }
    const was = this.playing;
    this.pause();
    this.stems = stems;
    this.stemMode = true;
    for (const [n, s] of stems) s.gain.gain.value = this.audible(n) ? 1 : 0;
    if (was) await this.play();
    drawNote();
    return true;
  },
};
player.audio.preload = "metadata";

function drawTime() {
  if (!S.result) return;
  const now = player.time();
  $("time").textContent = clock(now);
  $("seek").value = now;
  $("seek").setAttribute("aria-valuetext", clock(now));
  $("play").setAttribute("aria-label", player.playing ? t("pause") : t("play"));
  const line = $("line");
  if (line) line.style.left = `${(100 * timeToBar(now)) / barCount()}%`;
}

function tick() {
  if (player.playing) {
    if (!player.loops() && player.time() >= player.length() - 0.02) { player.pause(); player.offset = player.length(); }
    drawTime();
  }
  requestAnimationFrame(tick);
}

/* ---------------------------------------------------------------- background jobs */
async function follow(job, prefix, onDone) {
  const box = prefix === "job" ? $("job") : $("download-job");
  const what = prefix === "job" ? "rendering" : "downloading";
  box.hidden = false;
  $(prefix + "-cancel").disabled = false;
  show(prefix + "-error", "");
  while (job.state === "running") {
    $(prefix + "-text").textContent = `${t(what)} ${Math.floor(job.progress * 100)}%`;
    $(prefix + "-step").textContent = job.step;
    $(prefix + "-bar").value = job.progress;
    await new Promise((r) => setTimeout(r, 400));
    try { job = await api("/api/jobs/" + job.id); } catch (e) { job = { state: "failed", error: e.message }; }
  }
  box.hidden = true;
  if (job.state === "failed") show(prefix + "-error", job.error);
  if (job.state === "done") await onDone(job.result);
}

async function followRender(job, key) {
  S.job = job;
  $("render").disabled = true;
  await follow(job, "job", async (result) => {
    const r = await api("/api/renders/" + encodeURIComponent(result.render));
    if (key === undefined || S.source !== key) { drawRenders(); return; }     // another score is open now
    S.take = 0;
    setResult(r);
    drawRenders();
    drawScore();
    drawResult();
    $("result").scrollIntoView({ block: "nearest" });
  });
  S.job = null;
  drawScore();
}

async function followDownload(job) {
  S.download = job;
  drawSources();
  await follow(job, "download", async () => {});
  S.download = null;
  S.app = await api("/api/state");
  drawSources();
}

/* ---------------------------------------------------------------- the other pages */
function drawSources() {
  $("samples-folder").textContent = S.app.samples;
  $("sources").replaceChildren(...Object.entries(S.app.sources).map(([id, s]) => el("li", {},
    el("div", {},
      el("strong", {}, s.title), s.recommended ? el("span", { class: "muted" }, "  " + t("recommended")) : null,
      el("p", {}, s.description),
      el("p", { class: "muted small" }, `${s.size}. ${t("licence")}: ${s.license}. `,
        el("a", { href: s.page, target: "_blank", rel: "noreferrer" }, t("website")))),
    s.installed ? el("span", { class: "muted" }, t("installed"))
      : el("button", { type: "button", disabled: S.download !== null, "aria-label": `${t("install")}: ${s.title}`,
        onclick: guard(async () => followDownload(await api("/api/samples", { name: id })), "download-error") },
      `${t("install")} (${s.size})`))));
}

function copyButton(button, text) {
  button.onclick = async () => {
    try { await navigator.clipboard.writeText(text); } catch (e) {
      const area = el("textarea", { value: text });
      document.body.append(area);
      area.select();
      document.execCommand("copy");
      area.remove();
    }
    button.textContent = t("copied");
    setTimeout(() => { button.textContent = t("copy"); }, 1500);
  };
  return button;
}

function drawConnect() {
  const c = S.app.connect;
  show("connect-warning", c.warning);
  $("clients").replaceChildren(...c.clients.map((x) => el("section", { class: "client" },
    el("h2", {}, x.title), el("p", {}, x.help),
    x.file ? el("p", { class: "muted small" }, t("file") + ": ", el("code", {}, x.file)) : null,
    el("div", { class: "code" }, el("pre", {}, x.text), copyButton(el("button", { type: "button" }, t("copy")), x.text)))));
  $("prompt").textContent = c.prompt;
  copyButton($("copy-prompt"), c.prompt);
}

function view() {
  const name = ["studio", "sounds", "connect"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "studio";
  document.querySelectorAll(".view").forEach((v) => { v.hidden = v.id !== name; });
  document.querySelectorAll("nav button").forEach((b) => {
    if (b.dataset.view === name) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
}

/* Shows an error in the page instead of losing it. */
function guard(fn, where = "job-error") {
  return async (...args) => {
    try { await fn(...args); } catch (e) {
      if (where === "job-error") $("work").hidden = false;
      show(where, e.message);
    }
  };
}

async function setLanguage(next) {
  lang = next;
  localStorage.setItem("maestro-lang", lang);
  drawTexts();
  S.app = await api("/api/state");
  if (S.raw) S.check = (await api("/api/check", { score: effective() })).check;
  drawAll();
  drawSources();
  drawConnect();
}

/* ---------------------------------------------------------------- events */
function connectEvents() {
  document.querySelectorAll("nav button").forEach((b) => b.addEventListener("click", () => { location.hash = b.dataset.view; }));
  addEventListener("hashchange", view);
  $("lang").onchange = guard((e) => setLanguage(e.target.value));
  $("quit").onclick = async () => {
    player.stop();
    S.stopped = true;
    try { await api("/api/quit", {}); } catch (e) { /* it has already stopped */ }
    document.querySelectorAll("main, nav, .top-end").forEach((n) => { n.hidden = true; });
    show("offline", t("quitDone"));
  };

  $("open-file").onclick = () => $("file").click();
  $("file").onchange = guard(async (e) => {
    const file = e.target.files[0];
    e.target.value = "";
    if (file) await loadScore(await file.text(), "file");
  });
  $("paste").onclick = () => { show("paste-error", ""); $("paste-dialog").showModal(); };
  $("paste-cancel").onclick = () => $("paste-dialog").close();
  $("paste-ok").onclick = guard(async () => {
    await loadScore($("paste-text").value, "paste");
    $("paste-dialog").close();
  }, "paste-error");

  $("tempo").oninput = (e) => {
    const v = Number(e.target.value);
    if (v >= 20 && v <= 400) { S.edits.tempo = v; scoreChanged(); }
  };
  const setSeed = (v) => {
    if (Number.isSafeInteger(v) && v >= 0) { S.edits.seed = v; scoreChanged(); }
  };
  $("seed").oninput = (e) => { if (e.target.value !== "") setSeed(Number(e.target.value)); };
  $("new-seed").onclick = () => { const v = 1 + Math.floor(Math.random() * 9999); $("seed").value = v; setSeed(v); };
  for (const id of ["tempo", "seed"]) $(id).onblur = () => drawScore();
  $("reset").onclick = () => { S.edits = { emotions: {}, tempo: null, seed: null }; scoreChanged(); };

  $("render").onclick = guard(async () => {
    show("job-error", "");
    const score = effective();
    const job = await api("/api/render", { score, seed: score.seed ?? S.check.seed, takes: Number($("takes").value), loop: $("loop").checked });
    await followRender(job, S.source);
  });
  $("job-cancel").onclick = guard(async () => { $("job-cancel").disabled = true; await api(`/api/jobs/${S.job.id}/cancel`, {}); });
  $("download-cancel").onclick = guard(async () => { $("download-cancel").disabled = true; await api(`/api/jobs/${S.download.id}/cancel`, {}); }, "download-error");

  $("play").onclick = () => (player.playing ? player.pause() : player.play());
  $("seek").oninput = (e) => player.seek(Number(e.target.value));
  $("take").onchange = (e) => { S.take = Number(e.target.value); player.load(); drawTimeline(); drawResult(); };
  $("open-folder").onclick = guard(() => api("/api/open", { render: S.result.id }));
  addEventListener("keydown", (e) => {
    if (e.code === "Space" && S.result && !$("studio").hidden && !/^(BUTTON|INPUT|SELECT|TEXTAREA|A)$/.test(e.target.tagName)) {
      e.preventDefault();
      $("play").click();
    }
  });
}

let update = null;
function drawUpdate(asked = false) {
  if (!update) return;
  $("version").textContent = `Maestro ${update.version}`;
  $("update-new").hidden = !update.newer;
  $("update-new").textContent = `${t("updateNew")} ${update.latest}`;
  $("update-ask").hidden = update.newer;
  $("update-note").textContent = asked && !update.newer ? t(update.failed ? "updateFailed" : "updateNone") : "";
  if (asked || update.auto || update.newer) $("update-auto-row").hidden = false;
  $("update-auto").checked = update.auto;
}
async function askUpdate(body) {
  $("update-ask").disabled = $("update-auto").disabled = true;
  try { update = await api("/api/update", body); drawUpdate(true); } catch (e) { $("update-note").textContent = t("updateFailed"); }
  $("update-ask").disabled = $("update-auto").disabled = false;
}

async function start() {
  $("update-ask").onclick = () => askUpdate({});
  $("update-auto").onchange = (e) => askUpdate({ auto: e.target.checked });
  api("/api/update").then((u) => { update = u; drawUpdate(); }).catch(() => {});
  drawTexts();
  view();
  connectEvents();
  S.app = await api("/api/state");
  $("takes").replaceChildren(...[1, 2, 3, 5, 8].filter((n) => n <= S.app.max_takes).map((n) => el("option", { value: n }, n)));
  drawSources();
  drawConnect();
  drawExamples();
  drawRenders().catch(() => {});
  const first = S.app.examples[0];
  await loadScore((await api("/api/examples/" + first.id)).score, "example:" + first.id);
  for (const job of S.app.jobs) (job.kind === "render" ? followRender(job) : followDownload(job)).catch(() => {});
  setInterval(() => { if (!S.stopped) api("/api/ping").catch(() => {}); }, 30000);
  requestAnimationFrame(tick);
}

start().catch((e) => { if ($("offline").hidden) { $("work").hidden = false; show("job-error", e.message); } });
