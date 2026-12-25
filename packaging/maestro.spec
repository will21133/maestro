# PyInstaller recipe. Run from the repository root:
#   python scripts/make_icon.py build && pyinstaller --noconfirm packaging/maestro.spec
#
# macOS:   dist/Maestro.app         one program: double-click opens the app, "Maestro mcp" serves MCP
# Windows: dist/Maestro/Maestro.exe      the app, without a console window
#          dist/Maestro/maestro-cli.exe  the command line and the MCP server
import os
import sys

ROOT = os.path.dirname(SPECPATH)
sys.path.insert(0, ROOT)
from maestro import __version__

data = [(os.path.join(ROOT, "maestro", "AI_GUIDE*.md"), "maestro"),
        (os.path.join(ROOT, "maestro", "examples", "*.json"), "maestro/examples"),
        (os.path.join(ROOT, "maestro", "app", "static", "*"), "maestro/app/static"),
        (os.path.join(ROOT, "LICENSE"), ".")]
icon = os.path.join(ROOT, "build", "icon.icns" if sys.platform == "darwin" else "icon.ico")

a = Analysis([os.path.join(SPECPATH, "entry.py")], pathex=[ROOT], datas=data,
             hiddenimports=["secrets"],          # numpy.random needs it, but PyInstaller cannot see that
             excludes=["tkinter", "unittest", "pydoc", "PIL", "setuptools", "pip", "numpy.f2py", "numpy.testing"])
pyz = PYZ(a.pure)


def program(name, console):
    return EXE(pyz, a.scripts, exclude_binaries=True, name=name, console=console, icon=icon, upx=False)


programs = [program("Maestro", console=sys.platform != "darwin" and sys.platform != "win32")]
if sys.platform == "win32":
    programs.append(program("maestro-cli", console=True))
files = COLLECT(*programs, a.binaries, a.datas, name="Maestro", upx=False)

if sys.platform == "darwin":
    app = BUNDLE(files, name="Maestro.app", icon=icon, bundle_identifier="io.github.will21133.maestro",
                 version=__version__,
                 info_plist={"CFBundleDisplayName": "Maestro", "LSMinimumSystemVersion": "14.0",
                             "LSApplicationCategoryType": "public.app-category.music",
                             "NSHumanReadableCopyright": "MIT licence", "NSHighResolutionCapable": True,
                             "CFBundleLocalizations": ["en", "zh-Hans"]})
