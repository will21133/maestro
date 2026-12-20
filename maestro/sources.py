"""免费、可商用（或注明出处即可）的真实乐器采样库清单 + 下载器。"""
from __future__ import annotations

import os
import shutil
import sys
import tarfile
import urllib.request
import zipfile

SOURCES = {
    "generaluser": dict(
        title="GeneralUser GS 2.0（全套 GM 乐器，体积小，音质均衡）",
        url="https://github.com/mrbumpy409/GeneralUser-GS/raw/main/GeneralUser-GS.sf2",
        size="31 MB", format="sf2", license="GeneralUser GS License（可自由用于音乐制作，包括商用）",
        page="https://github.com/mrbumpy409/GeneralUser-GS", recommended=True),
    "musescore": dict(
        title="MuseScore General（全套 GM 乐器，管弦乐更好听）",
        url="https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf2",
        size="206 MB", format="sf2", license="MIT",
        page="https://musescore.org/en/handbook/3/soundfonts-and-sfz-files"),
    "salamander": dict(
        title="Salamander Grand Piano（雅马哈 C5 三角钢琴，多力度层）",
        url="https://freepats.zenvoid.org/Piano/SalamanderGrandPiano/SalamanderGrandPiano-SF2-V3+20200602.tar.xz",
        size="296 MB", format="tar.xz（内含 sf2）", license="CC-BY 3.0（需署名 Alexander Holm）",
        page="https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html"),
    "vsco2": dict(
        title="VSCO-2 Community Edition（真实管弦乐团单音 WAV 采样）",
        url="https://github.com/sgossner/VSCO-2-CE/archive/refs/heads/master.zip",
        size="约 1 GB", format="zip（WAV 文件夹，用 sample_dir 指向具体乐器目录）", license="CC0（公有领域）",
        page="https://github.com/sgossner/VSCO-2-CE"),
    "sso": dict(
        title="Sonatina Symphonic Orchestra（管弦乐团 WAV 采样）",
        url="https://github.com/peastman/sso/archive/refs/heads/master.zip",
        size="约 500 MB", format="zip（WAV 文件夹）", license="CC Sampling Plus 1.0",
        page="https://github.com/peastman/sso"),
}


def samples_dir():
    """采样库位置：环境变量 MAESTRO_SAMPLES，否则是项目根目录下的 samples/。"""
    d = os.environ.get("MAESTRO_SAMPLES") or os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")
    os.makedirs(d, exist_ok=True)
    return d


def list_sources():
    out = []
    for k, s in SOURCES.items():
        star = "  ★ 推荐先装这个" if s.get("recommended") else ""
        out.append(f"{k:<12} {s['title']}{star}\n{'':<12} 大小 {s['size']} · 格式 {s['format']}\n"
                   f"{'':<12} 授权 {s['license']}\n{'':<12} {s['page']}")
    return "\n\n".join(out)


def fetch(name, log=print):
    if name not in SOURCES:
        raise SystemExit(f"没有 '{name}'，可选：{', '.join(SOURCES)}")
    s = SOURCES[name]
    dest_dir = os.path.join(samples_dir(), name)
    os.makedirs(dest_dir, exist_ok=True)
    fn = os.path.basename(s["url"].split("?")[0])
    if name in ("vsco2", "sso"):
        fn = f"{name}.zip"
    dest = os.path.join(dest_dir, fn)
    if not os.path.exists(dest):
        log(f"下载 {s['title']}\n  来源 {s['url']}\n  大小 {s['size']}")
        tmp = dest + ".part"
        with urllib.request.urlopen(s["url"]) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total:
                    sys.stderr.write(f"\r  {done / 1e6:7.1f} / {total / 1e6:.1f} MB")
                else:
                    sys.stderr.write(f"\r  {done / 1e6:7.1f} MB")
        sys.stderr.write("\n")
        shutil.move(tmp, dest)
    if dest.endswith(".zip"):
        log("  解压 …")
        with zipfile.ZipFile(dest) as z:
            for m in z.namelist():
                target = os.path.realpath(os.path.join(dest_dir, m))
                if not target.startswith(os.path.realpath(dest_dir) + os.sep):
                    raise SystemExit(f"压缩包里有可疑路径：{m}")
            z.extractall(dest_dir)
        os.remove(dest)
    elif dest.endswith((".tar.xz", ".tar.gz", ".tgz")):
        log("  解压 …")
        with tarfile.open(dest) as t:
            for m in t.getmembers():
                target = os.path.realpath(os.path.join(dest_dir, m.name))
                if not target.startswith(os.path.realpath(dest_dir) + os.sep) or m.issym() or m.islnk():
                    raise SystemExit(f"压缩包里有可疑路径：{m.name}")
            t.extractall(dest_dir)
        os.remove(dest)
    log(f"完成 → {dest_dir}")
    return dest_dir
