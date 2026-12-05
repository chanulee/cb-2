#!/usr/bin/env bash
# Sets up Bloom on an NVIDIA Jetson Orin Nano Super (Ubuntu), on top of Jetson Server.
# Safe to run again: every step skips what is already there.
#
#   ./install.sh [--yes] [--skip-flash] [--skip-models] [--autostart]
#
#   --yes           take Jetson Server's recommended choices without its menu
#   --skip-flash    do not offer to flash the Pond over USB-C
#   --skip-models   do not build whisper.cpp or download models
#   --autostart     start Bloom (and the LLM) whenever the Jetson starts, even headless
#
# Jetson Server (github.com/chanulee/jetson-server) is the platform: it runs the LLM, the
# website, power and SSH settings, and its own updates. Bloom is an app on it: Garden (the
# Pond's server) and speech to text, turned on and off with `bloom on` / `bloom off`.
set -euo pipefail

GARDEN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA="${BLOOM_DATA_DIR:-$HOME/.local/share/bloom}"
LEGACY="${BLOOM_SCRATCH_DIR:-$HOME/.gemini/antigravity/scratch}"    # the earlier g4q4 setup
REPO="${BLOOM_GITHUB_REPO:-chanulee/cb-2}"
JS_REPO="${JS_REPO:-https://github.com/chanulee/jetson-server.git}"
case "${BLOOM_LLM:-qwen}" in      # qwen: better questions. gemma: about twice as fast.
    gemma) LLM_MODEL="gemma-4-E2B-it-Q4_K_M.gguf"; LLM_REPO="unsloth/gemma-4-E2B-it-GGUF"; LLM_SIZE="3.1 GB" ;;
    *)     LLM_MODEL="Qwen3.5-4B-Q4_K_M.gguf";     LLM_REPO="unsloth/Qwen3.5-4B-GGUF";     LLM_SIZE="2.7 GB" ;;
esac
LLM_MODEL_URL="https://huggingface.co/$LLM_REPO/resolve/main/$LLM_MODEL"
STT_MODEL="${BLOOM_STT_MODEL:-base.en}"

YES=0; SKIP_FLASH=0; SKIP_MODELS=0; AUTOSTART=0
for argument in "$@"; do
    case "$argument" in
        --yes|-y) YES=1 ;;
        --skip-flash) SKIP_FLASH=1 ;;
        --skip-models) SKIP_MODELS=1 ;;
        --autostart) AUTOSTART=1 ;;
        -h|--help) sed -n '2,13p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown option: $argument" >&2; exit 2 ;;
    esac
done

if [ "$EUID" -eq 0 ]; then
    echo "Run this as your normal user, not with sudo. It asks for your password when needed." >&2
    exit 1
fi

TOTAL=8; STEP=0
step() { STEP=$((STEP + 1)); printf '\n\033[1;36m[%d/%d] %s\033[0m\n' "$STEP" "$TOTAL" "$1"; }
note() { printf '      %s\n' "$1"; }
warn() { printf '\033[1;33m      %s\033[0m\n' "$1"; }
first_existing() { for path in "$@"; do [ -e "$path" ] && { echo "$path"; return 0; }; done; return 1; }
HAS_DESKTOP=0; { [ -e /usr/bin/gnome-shell ] || [ -e /usr/bin/startplasma-x11 ] || [ -e /usr/bin/xfce4-session ]; } && HAS_DESKTOP=1

mkdir -p "$DATA/models" "$DATA/firmware" "$DATA/logs"

# ---------------------------------------------------------------------------------
step "System packages"
PACKAGES=(build-essential cmake git curl python3-venv avahi-daemon avahi-utils)
MISSING=()
for package in "${PACKAGES[@]}"; do
    dpkg -s "$package" >/dev/null 2>&1 || MISSING+=("$package")
done
if [ "${#MISSING[@]}" -gt 0 ]; then
    note "Installing: ${MISSING[*]}"
    sudo apt-get update
    sudo apt-get install -y "${MISSING[@]}"
else
    note "Already installed."
fi

# ---------------------------------------------------------------------------------
step "Jetson Server (the LLM and the platform Bloom runs on)"
# An existing install is wherever the `llm` command points; otherwise ~/jetson-server.
JS_DIR=""
if [ -L "$HOME/.local/bin/llm" ]; then
    JS_DIR="$(cd "$(dirname "$(readlink -f "$HOME/.local/bin/llm")")/.." && pwd)"
fi
JS_INSTALLED=0
[ -n "$JS_DIR" ] && [ -f "$HOME/.config/jetson-server/config.env" ] && JS_INSTALLED=1
if [ -z "$JS_DIR" ]; then
    JS_DIR="${JS_DIR_OVERRIDE:-$HOME/jetson-server}"
    if [ ! -d "$JS_DIR/.git" ]; then
        note "Downloading Jetson Server to $JS_DIR"
        git clone --depth 1 "$JS_REPO" "$JS_DIR"
    fi
fi
MODELS_DIR="$(/usr/bin/python3 -c "import sys; sys.path.insert(0, '$JS_DIR/lib'); import jetson_common as jc; print(jc.load_config()['MODELS_DIR'])")"
mkdir -p "$MODELS_DIR"
# Bloom's model goes into Jetson Server's model folder before Jetson Server is installed:
# its installer then finds a model and downloads no other one.
if [ "$SKIP_MODELS" -eq 1 ]; then
    note "Model download skipped."
elif [ -f "$MODELS_DIR/$LLM_MODEL" ]; then
    note "Model: $MODELS_DIR/$LLM_MODEL"
elif found="$(first_existing "$DATA/models/$LLM_MODEL" "$LEGACY/models/$LLM_MODEL")"; then
    note "Moving $LLM_MODEL from $(dirname "$found") into Jetson Server's model folder"
    mv "$found" "$MODELS_DIR/$LLM_MODEL"
else
    note "Downloading $LLM_MODEL ($LLM_SIZE) into $MODELS_DIR"
    curl -L --fail --continue-at - -o "$MODELS_DIR/$LLM_MODEL.part" "$LLM_MODEL_URL"
    mv "$MODELS_DIR/$LLM_MODEL.part" "$MODELS_DIR/$LLM_MODEL"
fi
if [ "${BLOOM_LLM:-qwen}" = gemma ]; then
    /usr/bin/python3 - "$LLM_MODEL" <<'PY'
import json, pathlib, sys
path = pathlib.Path("~/.config/bloom/garden.json").expanduser()
data = json.loads(path.read_text()) if path.is_file() else {}
data.setdefault("llm", {})["model"] = sys.argv[1]
path.parent.mkdir(parents=True, exist_ok=True); path.write_text(json.dumps(data, indent=2) + "\n"); path.chmod(0o600)
PY
fi
if [ "$JS_INSTALLED" -eq 1 ]; then
    note "Already installed in $JS_DIR. Its updates: Jetson Control > Updates, or: llm update"
else
    note "Running Jetson Server's installer. It builds llama.cpp (about 30 min) and asks a few questions."
    if [ "$YES" -eq 1 ] || [ ! -r /dev/tty ]; then
        bash "$JS_DIR/install.sh" --yes
    else
        bash "$JS_DIR/install.sh" < /dev/tty
    fi
fi

# ---------------------------------------------------------------------------------
step "CUDA compiler and swap"
export PATH="/usr/local/cuda/bin:$PATH"
if [ "$SKIP_MODELS" -eq 0 ] && ! command -v nvcc >/dev/null; then
    for package in cuda-toolkit-13-2 cuda-toolkit-12-6 cuda-toolkit; do
        if apt-cache show "$package" >/dev/null 2>&1; then
            note "Installing $package"
            sudo apt-get install -y "$package" && break
        fi
    done
fi
if command -v nvcc >/dev/null; then
    GPU_FLAGS=(-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=87)
    note "CUDA found: $(nvcc --version | tail -1)"
else
    GPU_FLAGS=()
    warn "No CUDA compiler found. Speech to text will be built for the CPU and be slow."
fi
SWAP_MB="$(free -m | awk '/^Swap:/ {print $2}')"
if [ "$SKIP_MODELS" -eq 0 ] && [ "${SWAP_MB:-0}" -lt 6000 ] && [ ! -f /swapfile ]; then
    note "Creating an 8 GB swap file so loading the model cannot run out of memory"
    sudo fallocate -l 8G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile >/dev/null
    sudo swapon /swapfile
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
else
    note "Swap: ${SWAP_MB:-0} MB"
fi

# ---------------------------------------------------------------------------------
step "Speech to text (whisper.cpp + $STT_MODEL)"
if [ "$SKIP_MODELS" -eq 1 ]; then
    note "Skipped."
else
    if found="$(first_existing "$DATA/whisper.cpp/build/bin/whisper-server" "$LEGACY/whisper.cpp/build/bin/whisper-server")"; then
        note "whisper-server: $found"
    else
        note "Building whisper.cpp. This takes about 10 minutes."
        [ -d "$DATA/whisper.cpp/.git" ] || git clone --depth 1 https://github.com/ggml-org/whisper.cpp.git "$DATA/whisper.cpp"
        cmake -S "$DATA/whisper.cpp" -B "$DATA/whisper.cpp/build" -DCMAKE_BUILD_TYPE=Release "${GPU_FLAGS[@]}"
        cmake --build "$DATA/whisper.cpp/build" --target whisper-server --parallel "$(nproc)"
    fi
    if found="$(first_existing "$DATA/models/ggml-$STT_MODEL.bin" "$DATA/whisper.cpp/models/ggml-$STT_MODEL.bin" "$LEGACY/whisper.cpp/models/ggml-$STT_MODEL.bin")"; then
        note "Model: $found"
    else
        note "Downloading ggml-$STT_MODEL.bin"
        curl -L --fail --continue-at - -o "$DATA/models/ggml-$STT_MODEL.bin.part" \
            "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-$STT_MODEL.bin"
        mv "$DATA/models/ggml-$STT_MODEL.bin.part" "$DATA/models/ggml-$STT_MODEL.bin"
    fi
fi

# ---------------------------------------------------------------------------------
step "The bloom command and its service"
chmod +x "$GARDEN_DIR/bin/bloom" "$GARDEN_DIR/launcher/start.sh"
mkdir -p "$HOME/.local/bin"
ln -sf "$GARDEN_DIR/bin/bloom" "$HOME/.local/bin/bloom"
"$GARDEN_DIR/bin/bloom" unit
rm -f "$HOME/.config/autostart/bloom-garden.desktop"     # older installs started Garden at login
if [ "$AUTOSTART" -eq 1 ]; then
    "$GARDEN_DIR/bin/bloom" boot on
fi
note "bloom on | off | status | logs | boot on|off | update   (in ~/.local/bin; open a new terminal if 'bloom' is not found)"

# ---------------------------------------------------------------------------------
step "Desktop launcher"
if [ "$HAS_DESKTOP" -eq 0 ]; then
    note "No desktop on this Jetson; use the bloom command."
else
    DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
    write_launcher() {   # write_launcher <file>
        mkdir -p "$(dirname "$1")"
        sed -e "s|@START@|$GARDEN_DIR/launcher/start.sh|g" -e "s|@ICON@|$GARDEN_DIR/launcher/bloom.svg|g" \
            -e "s|@ARGS@||g" "$GARDEN_DIR/launcher/bloom-garden.desktop.in" > "$1"
        chmod +x "$1"
    }
    write_launcher "$HOME/.local/share/applications/bloom-garden.desktop"
    write_launcher "$DESKTOP_DIR/bloom-garden.desktop"
    # GNOME only runs a desktop icon on double-click after it is marked as trusted.
    gio set "$DESKTOP_DIR/bloom-garden.desktop" metadata::trusted true 2>/dev/null || true
    note "Icon: $DESKTOP_DIR/bloom-garden.desktop  (double-click to turn Bloom on)"
fi

# ---------------------------------------------------------------------------------
step "Pond firmware"
if [ ! -x "$DATA/venv/bin/python" ]; then
    python3 -m venv "$DATA/venv"
fi
"$DATA/venv/bin/pip" install --quiet --upgrade pip esptool esp-idf-nvs-partition-gen
# Keep a copy of the newest released image on Garden: this is what Pond updates to over Wi-Fi.
if curl -L --fail --silent --show-error -o "$DATA/firmware/pond.bin.part" \
        "https://github.com/$REPO/releases/latest/download/bloom-pond.bin"; then
    mv "$DATA/firmware/pond.bin.part" "$DATA/firmware/pond.bin"
    note "Latest released firmware saved for over-the-air updates."
else
    rm -f "$DATA/firmware/pond.bin.part"
    warn "No released firmware could be downloaded from github.com/$REPO."
fi
if [ "$SKIP_FLASH" -eq 1 ]; then
    note "Flashing skipped. Later: $GARDEN_DIR/flash_pond.py"
elif [ -r /dev/tty ]; then
    "$DATA/venv/bin/python" "$GARDEN_DIR/flash_pond.py" --ask < /dev/tty \
        || warn "The Pond was not flashed. Try again later with: $DATA/venv/bin/python $GARDEN_DIR/flash_pond.py"
else
    note "No terminal to ask questions on. Flash later with: $DATA/venv/bin/python $GARDEN_DIR/flash_pond.py"
fi

# ---------------------------------------------------------------------------------
step "Turn Bloom on"
"$GARDEN_DIR/bin/bloom" on || warn "Bloom did not start; see: bloom logs"
PORT="$(/usr/bin/python3 -c "import sys; sys.path.insert(0, '$GARDEN_DIR'); from bloom_garden import config; print(config.load()['port'])" 2>/dev/null || echo 8775)"
cat <<DONE

Bloom is installed, on top of Jetson Server.
  Dashboard    http://$(hostname).local:$PORT
  Bloom        bloom on | off | status | logs | boot on|off | update
  Jetson       llm status, Jetson Control, or http://$(hostname).local/ (Jetson Hub)
  Settings     ~/.config/bloom/garden.json
The Pond finds Garden by itself when both are on the same Wi-Fi. Press its button and speak.
DONE
