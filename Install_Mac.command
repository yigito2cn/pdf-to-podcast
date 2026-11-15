#!/bin/bash
set -Eeuo pipefail

PROJECT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
PYTHON_FORMULA="python@3.12"
TK_FORMULA="python-tk@3.12"
CURRENT_STEP="baslangic"
BREW_INSTALLER=""

pause_before_exit() {
    if [[ -t 0 ]]; then
        printf "\nKapatmak icin Enter'a basin..."
        read -r _ || true
    fi
}

show_error() {
    local exit_code="$1"
    trap - ERR
    printf "\n\nKurulum '%s' adiminda basarisiz oldu (kod %s).\n" \
        "$CURRENT_STEP" "$exit_code"
    printf "Internet baglantisini ve ekrandaki macOS uyarilarini kontrol edin.\n"
    printf "Daha fazla yardim icin README.md dosyasindaki macOS bolumune bakin.\n"
    pause_before_exit
    exit "$exit_code"
}

cleanup() {
    if [[ -n "$BREW_INSTALLER" && -f "$BREW_INSTALLER" ]]; then
        rm -f -- "$BREW_INSTALLER"
    fi
}

trap 'show_error $?' ERR
trap cleanup EXIT

resolve_brew() {
    if command -v brew >/dev/null 2>&1; then
        command -v brew
        return 0
    fi

    if [[ -x /opt/homebrew/bin/brew ]]; then
        printf "%s\n" "/opt/homebrew/bin/brew"
        return 0
    fi
    if [[ -x /usr/local/bin/brew ]]; then
        printf "%s\n" "/usr/local/bin/brew"
        return 0
    fi
    return 1
}

ensure_command_line_tools() {
    if /usr/bin/xcode-select -p >/dev/null 2>&1; then
        return
    fi

    printf "\nIlk kurulum icin Apple Command Line Tools gerekiyor.\n"
    printf "Bir macOS penceresi acilirse Install'a basin ve tamamlanmasini bekleyin.\n"
    /usr/bin/xcode-select --install >/dev/null 2>&1 || true

    local attempts=0
    while ! /usr/bin/xcode-select -p >/dev/null 2>&1; do
        if [[ "$attempts" -ge 180 ]]; then
            printf "\nKurulum penceresini tamamlayip Install_Mac.command dosyasini tekrar acin.\n"
            return 1
        fi
        if (( attempts % 6 == 0 )); then
            printf "."
        fi
        sleep 10
        attempts=$((attempts + 1))
    done
    printf "\nApple Command Line Tools hazir.\n"
}

printf "=============================================\n"
printf " PDF to Podcast - Mac ilk kurulum\n"
printf "=============================================\n"

if [[ "$(uname -s)" != "Darwin" ]]; then
    printf "Bu kurulum dosyasi yalnizca macOS icindir.\n"
    pause_before_exit
    exit 1
fi

if [[ ! -f "$PROJECT_DIR/requirements.txt" || ! -f "$PROJECT_DIR/podcast_gui.py" ]]; then
    printf "Proje dosyalari bulunamadi. Bu dosyayi cikartilmis proje klasorunden acin.\n"
    pause_before_exit
    exit 1
fi

if ! command -v curl >/dev/null 2>&1; then
    printf "macOS'ta curl bulunamadi. Sistem yoneticinizden destek alin.\n"
    pause_before_exit
    exit 1
fi

CURRENT_STEP="Apple Command Line Tools kontrolu"
ensure_command_line_tools

BREW_BIN="$(resolve_brew || true)"
if [[ -z "$BREW_BIN" ]]; then
    printf "\nBu uygulama Homebrew kullanarak Python, Tkinter ve FFmpeg kuracak.\n"
    printf "Homebrew'un resmi kurulum betigi indirilecek; Mac yonetici parolasi sorulabilir.\n"
    printf "Parola yazarken ekranda karakter gorunmemesi normaldir.\n"
    printf "Devam etmek icin Enter'a basin, iptal etmek icin Q yazin: "
    read -r answer
    case "$answer" in
        q|Q)
            printf "Kurulum iptal edildi.\n"
            exit 0
            ;;
    esac

    CURRENT_STEP="Homebrew kurulumu"
    BREW_INSTALLER="$(mktemp -t pdf-to-podcast-homebrew.XXXXXX)"
    curl --fail --location --silent --show-error \
        "https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh" \
        --output "$BREW_INSTALLER"
    /bin/bash "$BREW_INSTALLER"
    rm -f -- "$BREW_INSTALLER"
    BREW_INSTALLER=""
    hash -r
    BREW_BIN="$(resolve_brew)"
fi

if [[ -z "$BREW_BIN" ]]; then
    printf "Homebrew bulunamadi. README.md dosyasindaki yardim bolumune bakin.\n"
    pause_before_exit
    exit 1
fi

eval "$("$BREW_BIN" shellenv)"

CURRENT_STEP="Python 3.12, Tkinter ve FFmpeg kurulumu"
printf "\nPython 3.12, Tkinter ve FFmpeg kontrol ediliyor/kuruluyor...\n"
"$BREW_BIN" install "$PYTHON_FORMULA" "$TK_FORMULA" ffmpeg

PYTHON_BIN="$("$BREW_BIN" --prefix "$PYTHON_FORMULA")/bin/python3.12"
if [[ ! -x "$PYTHON_BIN" ]]; then
    printf "Homebrew Python bulunamadi: %s\n" "$PYTHON_BIN"
    exit 1
fi
if ! "$PYTHON_BIN" -c "import tkinter" >/dev/null 2>&1; then
    printf "Python 3.12 icin Tkinter yuklenemedi.\n"
    exit 1
fi
if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v ffprobe >/dev/null 2>&1; then
    printf "FFmpeg veya ffprobe PATH icinde bulunamadi.\n"
    exit 1
fi

VENV_DIR="$PROJECT_DIR/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"
if [[ -e "$VENV_DIR" ]]; then
    if [[ ! -x "$VENV_PYTHON" ]] || \
        ! "$VENV_PYTHON" -c \
            'import sys, tkinter; raise SystemExit(0 if sys.version_info[:2] == (3, 12) else 1)' \
            >/dev/null 2>&1; then
        BACKUP_ROOT="$HOME/Library/Application Support/PDF to Podcast/venv-backups"
        mkdir -p "$BACKUP_ROOT"
        BACKUP_DIR="$BACKUP_ROOT/.venv-$(date +%Y%m%d-%H%M%S)"
        mv "$VENV_DIR" "$BACKUP_DIR"
        printf "\nEski sanal ortam silinmedi; su klasore tasindi:\n%s\n" "$BACKUP_DIR"
    fi
fi

CURRENT_STEP="Proje sanal ortami kurulumu"
if [[ ! -x "$VENV_PYTHON" ]]; then
    "$PYTHON_BIN" -m venv "$VENV_DIR"
fi

CURRENT_STEP="Python bagimliliklari kurulumu"
printf "\nProje kutuphaneleri kuruluyor. Bu adim birkac dakika surebilir...\n"
"$VENV_PYTHON" -m pip install --disable-pip-version-check --upgrade pip
"$VENV_PYTHON" -m pip install --disable-pip-version-check \
    -r "$PROJECT_DIR/requirements.txt"

if ! "$VENV_PYTHON" -c "import tkinter" >/dev/null 2>&1; then
    printf "Kurulan sanal ortamda Tkinter acilamadi.\n"
    exit 1
fi

printf "\nKurulum tamamlandi.\n"
printf "Simdi Google hesabinizla Gemini API anahtari olusturmaniz gerekiyor.\n"
printf "Acilan sayfada Create API key secin ve anahtari kopyalayin.\n"
printf "Anahtari Terminal'e yazmayin; birazdan uygulamadaki Gemini alanina yapistirin.\n"
printf "Groq anahtari istege baglidir; ilk kullanimda bos birakabilirsiniz.\n"
printf "\nGoogle AI Studio aciliyor...\n"
if ! open "https://aistudio.google.com/apikey"; then
    printf "Sayfa otomatik acilmadi. Tarayicida https://aistudio.google.com/apikey adresini acin.\n"
fi
printf "\nAnahtari kopyaladiktan sonra bu pencereye donup Enter'a basin.\n"
printf "Ardindan uygulamada PDF'nizi ve sayfa araligini secip Gemini anahtarini yapistirin.\n"
read -r -p "Uygulamayi acmak icin Enter'a basin: " _

CURRENT_STEP="PDF to Podcast GUI baslatma"
exec "$VENV_PYTHON" "$PROJECT_DIR/podcast_gui.py"
