#!/usr/bin/env bash
# Build Maestro.app and the macOS disk image for the architecture of the current Python.
#   PYTHON=.venv/bin/python bash scripts/make-dmg.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
cd "$ROOT"
VERSION="$("$PYTHON" -c 'import maestro; print(maestro.__version__)')"
ARCH="$("$PYTHON" -c 'import platform; print(platform.machine())')"
APP="$ROOT/dist/Maestro.app"
OUT="$ROOT/dist/Maestro-${VERSION}-macOS-${ARCH}.dmg"

"$PYTHON" scripts/make_icon.py build
"$PYTHON" -m PyInstaller --noconfirm --log-level WARN packaging/maestro.spec
rm -rf "$ROOT/dist/Maestro"
# Ad-hoc signature: the app is not notarised, but its files are sealed.
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$OUT"
hdiutil create -volname "Maestro" -srcfolder "$STAGE" -ov -format UDZO -quiet "$OUT"
echo "$OUT"
