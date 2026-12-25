"""Free sample libraries of real instruments: the list, the downloader, and how a score finds them."""
from __future__ import annotations

import glob
import os
import shutil
import ssl
import tarfile
import urllib.error
import urllib.request
import zipfile

from . import __version__
from .i18n import T
from .paths import samples_dir

SOURCES = {
    "generaluser": dict(
        title="GeneralUser GS 2.0", mb=32, exact=True, format="sf2", recommended=True,
        about=("All 128 General MIDI instruments and drum kits. Small, even quality.",
               "全套 128 种 GM 乐器和鼓组，体积小，音质均衡。"),
        license=("GeneralUser GS License 2.0: free for your own music, private or commercial",
                 "GeneralUser GS License 2.0：可自由用于自己的音乐，含商用"),
        url="https://github.com/mrbumpy409/GeneralUser-GS/raw/main/GeneralUser-GS.sf2",
        page="https://github.com/mrbumpy409/GeneralUser-GS"),
    "musescore": dict(
        title="MuseScore General", mb=216, exact=True, format="sf2",
        about=("All 128 General MIDI instruments, larger samples.", "全套 128 种 GM 乐器，采样更大。"),
        license=("MIT", "MIT"),
        url="https://ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/MuseScore_General.sf2",
        page="https://musescore.org/en/handbook/3/soundfonts-and-sfz-files"),
    "salamander": dict(
        title="Salamander Grand Piano V3", mb=310, exact=True, format="tar.xz (sf2)",
        about=('Yamaha C5 grand piano only. In a score: "soundfont": "salamander" on the piano track.',
               '只有雅马哈 C5 三角钢琴。在乐谱的钢琴轨道写 "soundfont": "salamander" 使用。'),
        license=("CC BY 3.0: credit Alexander Holm", "CC BY 3.0：需署名 Alexander Holm"),
        url="https://freepats.zenvoid.org/Piano/SalamanderGrandPiano/SalamanderGrandPiano-SF2-V3+20200602.tar.xz",
        page="https://freepats.zenvoid.org/Piano/acoustic-grand-piano.html"),
    "vsco2": dict(
        title="VSCO 2 Community Edition", mb=1000, exact=False, format="zip (wav)",
        about=('Orchestra as single WAV notes. In a score: "sample_dir": "vsco2/…/Violin" on a track.',
               '管弦乐团的单音 WAV。在轨道里写 "sample_dir": "vsco2/…/Violin" 使用。'),
        license=("CC0 (public domain)", "CC0（公有领域）"),
        url="https://github.com/sgossner/VSCO-2-CE/archive/refs/heads/master.zip",
        page="https://github.com/sgossner/VSCO-2-CE"),
    "sso": dict(
        title="Sonatina Symphonic Orchestra", mb=500, exact=False, format="zip (wav)",
        about=('Orchestra as single WAV notes. In a score: "sample_dir": "sso/…" on a track.',
               '管弦乐团的单音 WAV。在轨道里写 "sample_dir": "sso/…" 使用。'),
        license=("CC Sampling Plus 1.0", "CC Sampling Plus 1.0"),
        url="https://github.com/peastman/sso/archive/refs/heads/master.zip",
        page="https://github.com/peastman/sso"),
}


class DownloadError(Exception):
    pass


class DownloadCancelled(DownloadError):
    pass


def size_text(s) -> str:
    n = f"{s['mb'] / 1000:g} GB" if s["mb"] >= 1000 else f"{s['mb']} MB"
    return n if s["exact"] else T("about ", "约 ") + n


def installed(name) -> bool:
    folder = os.path.join(samples_dir(), name)
    return any(fn.lower().endswith((".sf2", ".wav")) for _, _, files in os.walk(folder) for fn in files)


def describe() -> dict:
    """The libraries as plain data in the current language."""
    return {k: {"title": s["title"], "description": T(*s["about"]), "size": size_text(s), "format": s["format"],
                "license": T(*s["license"]), "page": s["page"], "url": s["url"],
                "recommended": bool(s.get("recommended")), "installed": installed(k)}
            for k, s in SOURCES.items()}


def list_sources() -> str:
    out = []
    for k, s in describe().items():
        marks = [T("recommended", "推荐")] * s["recommended"] + [T("installed", "已安装")] * s["installed"]
        out.append(f"{k:<12} {s['title']}{' (' + ', '.join(marks) + ')' if marks else ''}\n"
                   f"{'':<12} {s['description']}\n"
                   f"{'':<12} {s['size']}, {s['format']}, {s['license']}\n{'':<12} {s['page']}")
    return "\n\n".join(out)


def find_library(value, folder=False):
    """Resolves "soundfont" / "sample_dir" of a track: a path, a path inside samples/, or a library name."""
    value = os.path.expanduser(value)
    inside = value.replace("\\", "/")
    inside = inside[len("samples/"):] if inside.startswith("samples/") else inside
    for path in (value, os.path.join(samples_dir(), inside)):
        if folder and os.path.isdir(path):
            return os.path.abspath(path)
        if not folder and os.path.isfile(path):
            return os.path.abspath(path)
        if not folder and os.path.isdir(path):
            found = sorted(glob.glob(os.path.join(glob.escape(path), "**", "*.sf2"), recursive=True),
                           key=lambda p: -os.path.getsize(p))
            if found:
                return os.path.abspath(found[0])
    return None


def _ssl_context():
    """The system certificates. A packaged Python on macOS may not know where they are."""
    ctx = ssl.create_default_context()
    if not ctx.cert_store_stats().get("x509_ca"):
        for path in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt"):
            if os.path.isfile(path):
                ctx.load_verify_locations(path)
                break
    return ctx


def fetch(name, log=print, progress=None, cancelled=None) -> str:
    """Downloads one library into the samples folder and returns its path. Nothing is left behind on failure."""
    progress = progress or (lambda f: None)
    cancelled = cancelled or (lambda: False)
    if name not in SOURCES:
        raise DownloadError(T(f"there is no library '{name}'. Available: {', '.join(SOURCES)}",
                              f"没有 '{name}'，可选：{', '.join(SOURCES)}"))
    s = SOURCES[name]
    final = os.path.join(samples_dir(), name)
    if installed(name):
        log(T(f"{s['title']} is already installed: {final}", f"{s['title']} 已经装好：{final}"))
        return final
    root = samples_dir()
    os.makedirs(root, exist_ok=True)
    need = s["mb"] * 1_000_000 * (3 if s["format"] != "sf2" else 1.1)
    if shutil.disk_usage(root).free < need:
        raise DownloadError(T(f"not enough free disk space: about {need / 1e9:.1f} GB is needed",
                              f"磁盘空间不够：大约需要 {need / 1e9:.1f} GB"))
    work = os.path.join(root, f".{name}.partial-{os.getpid()}")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    archive = s["format"] != "sf2"
    try:
        file = os.path.join(work, os.path.basename(s["url"]))
        log(T(f"Downloading {s['title']} ({size_text(s)})\n  from {s['url']}\n  licence: {T(*s['license'])}",
              f"下载 {s['title']}（{size_text(s)}）\n  来源 {s['url']}\n  授权 {T(*s['license'])}"))
        _download(s, file, lambda f: progress(f * (0.8 if archive else 1.0)), cancelled)
        if archive:
            log(T("  unpacking", "  解压"))
            _unpack(file, work, cancelled)
            os.remove(file)
        elif not _is_soundfont(file):
            raise DownloadError(T("the downloaded file is not a SoundFont", "下载到的文件不是 SoundFont"))
        shutil.rmtree(final, ignore_errors=True)      # an empty or incomplete folder of an earlier version
        os.replace(work, final)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    progress(1.0)
    log(T(f"Installed: {final}", f"完成：{final}"))
    return final


def _is_soundfont(path):
    with open(path, "rb") as f:
        head = f.read(12)
    return head[:4] == b"RIFF" and head[8:12] == b"sfbk"


def _download(s, file, progress, cancelled):
    req = urllib.request.Request(s["url"], headers={"User-Agent": f"maestro/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=60, context=_ssl_context()) as r, open(file, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                if cancelled():
                    raise DownloadCancelled(T("download cancelled", "已取消下载"))
                chunk = r.read(1 << 18)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                progress(min(1.0, done / (total or s["mb"] * 1e6)))
    except (urllib.error.URLError, OSError) as e:
        raise DownloadError(T(f"the download failed: {getattr(e, 'reason', e)}",
                              f"下载失败：{getattr(e, 'reason', e)}")) from None
    if total and done != total:
        raise DownloadError(T(f"the download is incomplete ({done} of {total} bytes)",
                              f"下载不完整（{done} / {total} 字节）"))


def _unpack(file, dest, cancelled):
    root = os.path.realpath(dest) + os.sep

    def check(name):
        if cancelled():
            raise DownloadCancelled(T("download cancelled", "已取消下载"))
        if not os.path.realpath(os.path.join(dest, name)).startswith(root):
            raise DownloadError(T(f"unsafe path in the archive: {name}", f"压缩包里有可疑路径：{name}"))

    try:
        if zipfile.is_zipfile(file):
            with zipfile.ZipFile(file) as z:
                for m in z.infolist():
                    check(m.filename)
                    z.extract(m, dest)
        else:
            with tarfile.open(file) as t:
                for m in t:
                    check(m.name)
                    if m.isfile() or m.isdir():      # links and devices are skipped
                        t.extract(m, dest)
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, OSError) as e:
        raise DownloadError(T(f"the archive is damaged: {e}", f"压缩包已损坏：{e}")) from None
