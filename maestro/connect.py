"""Ready-made settings for connecting AI clients to the MCP server of this very installation."""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys

from .i18n import T
from .paths import FROZEN, source_checkout


def command():
    """(executable, arguments, environment) that start this installation as an MCP server."""
    if FROZEN:
        exe = sys.executable
        cli = os.path.join(os.path.dirname(exe), "maestro-cli.exe")     # the console program on Windows
        return (cli if os.path.isfile(cli) else exe), ["mcp"], {}
    root = source_checkout()
    script = os.path.join(os.path.dirname(sys.executable), "maestro.exe" if os.name == "nt" else "maestro")
    if not os.path.isfile(script):
        script = shutil.which("maestro") if not root else None
    if script:
        return os.path.abspath(script), ["mcp"], {}
    return sys.executable, ["-m", "maestro", "mcp"], {"PYTHONPATH": root} if root else {}


def _desktop_config():
    if sys.platform == "darwin":
        return "~/Library/Application Support/Claude/claude_desktop_config.json"
    if sys.platform == "win32":
        return "%APPDATA%\\Claude\\claude_desktop_config.json"
    return "~/.config/Claude/claude_desktop_config.json"


def info() -> dict:
    exe, args, env = command()
    entry = {"command": exe, "args": args, **({"env": env} if env else {})}
    config = json.dumps({"mcpServers": {"maestro": entry}}, indent=2, ensure_ascii=False)
    words = ["claude", "mcp", "add", "--scope", "user", "maestro"]
    for k, v in env.items():
        words += ["--env", f"{k}={v}"]
    words += ["--", exe, *args]
    line = subprocess.list2cmdline(words) if sys.platform == "win32" else shlex.join(words)
    warning = ""
    if FROZEN and sys.platform == "darwin" and ("/AppTranslocation/" in exe or exe.startswith("/Volumes/")):
        warning = T("Maestro is running from the disk image. Move it to the Applications folder and open it there "
                    "first; otherwise the settings below stop working.",
                    "Maestro 正在从磁盘映像里运行。请先把它拖到“应用程序”文件夹再打开，否则下面的配置会失效。")
    return {
        "warning": warning,
        "clients": [
            {"id": "claude-code", "title": "Claude Code", "text": line,
             "help": T("Run this command in a terminal.", "在终端里运行这条命令。")},
            {"id": "claude-desktop", "title": "Claude Desktop", "text": config, "file": _desktop_config(),
             "help": T("Settings, Developer, Edit Config. Add this to the file, then restart Claude Desktop.",
                       "设置 → 开发者 → 编辑配置。把下面的内容加进文件，然后重启 Claude Desktop。")},
            {"id": "cursor", "title": "Cursor", "text": config, "file": "~/.cursor/mcp.json",
             "help": T("Add this to the file. Other MCP clients use the same format.",
                       "把下面的内容加进文件。其他支持 MCP 的客户端格式相同。")},
        ],
        "prompt": T("Write a calm theme for the village in my pixel-art game, about one minute, with flute and "
                    "guitar. Check the score and render it with Maestro.",
                    "给我的像素风游戏里的村庄写一首平静的主题曲，一分钟左右，用长笛和吉他。用 Maestro 检查乐谱并渲染。"),
    }
