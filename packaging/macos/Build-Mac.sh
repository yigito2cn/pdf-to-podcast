#!/bin/bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_ROOT="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
BUILD_ENV="$SCRIPT_DIR/.build-venv"
DIST_DIR="$SCRIPT_DIR/dist"
BUILD_DIR="$SCRIPT_DIR/build"
STAGING_DIR=""

cleanup() {
    if [[ -n "$STAGING_DIR" && -d "$STAGING_DIR" ]]; then
        rm -rf -- "$STAGING_DIR"
    fi
}
trap cleanup EXIT

fail() {
    printf "Mac uygulamasi olusturulamadi: %s\n" "$1" >&2
    exit 1
}

if [[ "$(uname -s)" != "Darwin" ]]; then
    fail "Bu betigi macOS'ta calistirin."
fi

PYTHON_BIN="${PYTHON:-python3.12}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    fail "Python 3.12 bulunamadi. Homebrew ile python@3.12 kurun."
fi
if ! "$PYTHON_BIN" -c \
    'import sys, tkinter; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)' \
    >/dev/null 2>&1; then
    fail "Python 3.12 ve Tkinter gerekli. Homebrew ile python@3.12 ve python-tk@3.12 kurun."
fi

ARCHITECTURE="$(uname -m)"
case "$ARCHITECTURE" in
    arm64)
        DMG_ARCHITECTURE="AppleSilicon"
        ;;
    x86_64)
        DMG_ARCHITECTURE="Intel"
        ;;
    *)
        fail "Desteklenmeyen Mac islemci mimarisi: $ARCHITECTURE"
        ;;
esac

if [[ ! -x "$BUILD_ENV/bin/python" ]]; then
    "$PYTHON_BIN" -m venv "$BUILD_ENV"
fi
"$BUILD_ENV/bin/python" -m pip install --disable-pip-version-check \
    -r "$PROJECT_ROOT/requirements.txt" \
    -r "$SCRIPT_DIR/build-requirements.txt"

mkdir -p "$DIST_DIR" "$BUILD_DIR"
rm -rf -- "$DIST_DIR/PDFToPodcast" "$DIST_DIR/PDF to Podcast.app"
"$BUILD_ENV/bin/python" -m PyInstaller \
    --noconfirm \
    --clean \
    --distpath "$DIST_DIR" \
    --workpath "$BUILD_DIR" \
    "$SCRIPT_DIR/PDFToPodcast.spec"

APP_BUNDLE="$DIST_DIR/PDF to Podcast.app"
if [[ ! -d "$APP_BUNDLE" ]]; then
    fail "PyInstaller .app paketi olusturmadi."
fi

STAGING_DIR="$(mktemp -d "${TMPDIR:-/tmp}/pdf-to-podcast-dmg.XXXXXX")"
cp -R "$APP_BUNDLE" "$STAGING_DIR/"
ln -s /Applications "$STAGING_DIR/Applications"
cat > "$STAGING_DIR/Install.txt" <<'EOF'
PDF to Podcast - macOS

1. Drag "PDF to Podcast.app" onto the Applications shortcut.
2. Open Applications and launch PDF to Podcast. On first launch, Control-click
   the app and choose Open if macOS warns that it is not notarized.
3. FFmpeg is required for audio/video processing. If Homebrew is installed,
   open Terminal and run: brew install ffmpeg
4. Enter your Gemini API key in the app. Packaged versions save it in macOS
   Keychain; the Groq key is optional. Its key page is linked in the app.

Copyright (C) 2026 Yigit Ozcan
Support: yigit.ozcan1992@outlook.com

The app is built for the Mac architecture named in this disk image's filename.
EOF

DMG_PATH="$DIST_DIR/PDFToPodcast-macOS-$DMG_ARCHITECTURE.dmg"
rm -f -- "$DMG_PATH"
hdiutil create \
    -volname "PDF to Podcast" \
    -srcfolder "$STAGING_DIR" \
    -ov \
    -format UDZO \
    "$DMG_PATH"

printf "\n.app: %s\nDMG:  %s\n" "$APP_BUNDLE" "$DMG_PATH"
