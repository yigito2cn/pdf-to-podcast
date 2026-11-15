#!/bin/bash
set -Eeuo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
VENV_PYTHON="$PROJECT_DIR/.venv/bin/python"

pause_before_exit() {
    if [[ -t 0 ]]; then
        printf "\nKapatmak icin Enter'a basin..."
        read -r _ || true
    fi
}

fail() {
    printf "\n%s\n" "$1"
    pause_before_exit
    exit 1
}

if [[ "$(uname -s)" != "Darwin" ]]; then
    fail "Bu baslatici yalnizca macOS icindir."
fi

if [[ -x /opt/homebrew/bin/brew ]]; then
    eval "$(/opt/homebrew/bin/brew shellenv)"
elif [[ -x /usr/local/bin/brew ]]; then
    eval "$(/usr/local/bin/brew shellenv)"
elif command -v brew >/dev/null 2>&1; then
    eval "$(brew shellenv)"
fi

if [[ ! -x "$VENV_PYTHON" ]]; then
    fail "Ilk kurulum tamamlanmamis. Once Install_Mac.command dosyasini acin."
fi
if ! "$VENV_PYTHON" -c "import tkinter" >/dev/null 2>&1; then
    fail "Tkinter bulunamadi. Install_Mac.command dosyasini tekrar calistirin."
fi
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
    fail "FFmpeg bulunamadi. Install_Mac.command dosyasini tekrar calistirin."
fi

exec "$VENV_PYTHON" "$PROJECT_DIR/podcast_gui.py"
