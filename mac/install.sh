#!/usr/bin/env bash
# Bloom 2, set up from a Mac. Paste this one line into Terminal:
#
#   curl -fsSL https://raw.githubusercontent.com/chanulee/cb-2/main/mac/install.sh | bash
#
# It downloads Bloom to ~/cb-2 (or updates it), adds the `bloom` command, and starts
# `bloom setup`, which finds the Jetson, installs Garden and the models on it over SSH,
# takes an optional Gemini API key, flashes the Pond and checks the whole chain.
# Nothing model-related is installed on the Mac. Safe to run again.
set -euo pipefail

REPO_URL="${BLOOM_REPO_URL:-https://github.com/chanulee/cb-2.git}"
BRANCH="${BLOOM_BRANCH:-main}"
TARGET="${BLOOM_HOME:-$HOME/cb-2}"

say() { printf '\033[1;36m%s\033[0m\n' "$1"; }
fail() { printf '\033[1;31m%s\033[0m\n' "$1" >&2; exit 1; }

[ "$(uname -s)" = "Darwin" ] || fail "This is the Mac setup. On the Jetson itself, use install.sh from the repository root."
for tool in git python3 ssh rsync; do
    command -v "$tool" >/dev/null || fail "'$tool' is missing. Install Apple's command line tools: xcode-select --install"
done

here="$(cd "$(dirname "${BASH_SOURCE[0]:-.}")/.." 2>/dev/null && pwd || true)"
if [ -n "$here" ] && [ -x "$here/mac/bloom" ]; then
    TARGET="$here"                          # run from inside a checkout: use it as it is
elif [ -d "$TARGET/.git" ]; then
    say "Updating $TARGET"
    git -C "$TARGET" pull --ff-only || echo "Could not update; continuing with the copy that is there."
else
    say "Downloading Bloom to $TARGET"
    git clone --depth 1 --branch "$BRANCH" "$REPO_URL" "$TARGET"
fi
[ -x "$TARGET/mac/bloom" ] || fail "$TARGET has no mac/bloom. Is BLOOM_BRANCH ($BRANCH) the right branch?"

# Put `bloom` on the PATH: the first folder that is on it and writable without sudo.
LINKED=""
for folder in /opt/homebrew/bin /usr/local/bin "$HOME/.local/bin" "$HOME/bin"; do
    case ":$PATH:" in *":$folder:"*) ;; *) continue ;; esac
    if [ -d "$folder" ] && [ -w "$folder" ]; then
        ln -sf "$TARGET/mac/bloom" "$folder/bloom" && LINKED="$folder/bloom" && break
    fi
done
if [ -n "$LINKED" ]; then
    say "Command added: bloom  ($LINKED)"
    BLOOM="bloom"
else
    BLOOM="$TARGET/mac/bloom"
    echo "No writable folder on your PATH; use the full path: $BLOOM"
fi

if [ "${BLOOM_NO_SETUP:-0}" = "1" ]; then
    echo "Next: $BLOOM setup"
elif [ -r /dev/tty ]; then
    echo
    "$TARGET/mac/bloom" setup < /dev/tty || { echo; echo "Setup stopped. Run it again any time: $BLOOM setup"; exit 1; }
else
    echo "No terminal to ask questions on. Next: $BLOOM setup"
fi
