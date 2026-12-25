#!/bin/bash
# Builds llama.cpp, downloads a chat model, and runs it in the background on port 8099 for the chatbot and the Chat tab.
# Works on a Pi 4 (32-bit or 64-bit Raspberry Pi OS) and a Pi 5 (64-bit). It builds for the board it's on, and if you
# move the SD card to a different board, running it again builds it again for that board.
#
#   bash setup-llamacpp.sh          the small 0.5B model (about 490 MB): the one to use on a Pi 4
#   bash setup-llamacpp.sh 1.5b     3 times bigger and smarter (about 1.1 GB): great on a Pi 5
#   bash setup-llamacpp.sh 3b       6 times bigger (about 2 GB): Pi 5 with 8 GB or more
#   bash setup-llamacpp.sh 2b       the fast new one: Qwen3.5 2B from 2026 (about 1.2 GB). 64-bit Raspberry Pi OS.
#                                   About 2 times faster than the 4B, so it's the one to use for quick answers on a Pi 5.
#   bash setup-llamacpp.sh 4b       the newest and smartest: Qwen3.5 4B from 2026 (about 2.6 GB). Pi 5 with 8 GB or more,
#                                   64-bit Raspberry Pi OS. Smarter and newer than the 3B, but it writes more slowly.
# The 2B and 4B use "Q4_0" files: llama.cpp rearranges those for the Pi's processor as it loads them, so they write about
# 30% faster than the "Q4_K_M" files (tested: the 4B went from 6.6 to 8.7 words a second on a test computer).
#
# The 3B gets a helper: the tiny 0.5B model (about 430 MB more) guesses the next few words, and the 3B checks them all
# at once. The 3B still decides every word, so the answers stay the same, just written faster. To leave it out:
#   HELPER=no bash setup-llamacpp.sh 3b
#
# Building takes about 30 minutes on a Pi 4 and about 10 on a Pi 5. Tip: stop the Docking AI first
# (sudo systemctl stop dockingai), so the build gets all the memory and processor.
set -e
SIZE="${1:-0.5b}"
case "$SIZE" in
  0.5b|1.5b|2b|3b|4b) ;;
  *) echo "Use: bash setup-llamacpp.sh 0.5b   or   1.5b   or   2b   or   3b   or   4b"; exit 1 ;;
esac
LLAMA_VERSION=5fddd0b99888a90260736e0f734fa8e160064e03      # the exact version that was tested (it runs the 4B too)
BITS="$(getconf LONG_BIT)"                                   # 32 or 64: what kind of programs this Raspberry Pi OS runs
if { [ "$SIZE" = "4b" ] || [ "$SIZE" = "2b" ]; } && [ "$BITS" != "64" ]; then
  echo "The $SIZE needs a 64-bit Raspberry Pi OS (like on a Pi 5). On this Pi, use 0.5b, 1.5b or 3b."; exit 1
fi
BOARD="$(tr -d '\0' 2>/dev/null < /proc/device-tree/model || uname -m), ${BITS}-bit"
MEM_GB="$(awk '/MemTotal/ {printf "%d", $2 / 1000000}' /proc/meminfo)"
STAMP="$HOME/llama.cpp/build/built-for.txt"                  # which board it was built for
echo "This is a $BOARD system with about $MEM_GB GB of memory."
if { [ "$SIZE" = "3b" ] || [ "$SIZE" = "4b" ]; } && [ "$MEM_GB" -lt 7 ]; then
  echo "Note: the $SIZE model works best with 8 GB or more. It will still run, but it may be slow."
fi

sudo apt update
sudo apt install -y git cmake build-essential wget

if [ ! -x "$HOME/llama.cpp/build/bin/llama-server" ] || [ "$(cat "$STAMP" 2>/dev/null)" != "$BOARD" ]; then
  echo "Building llama.cpp for this board: $BOARD"
  rm -rf "$HOME/llama.cpp"
  mkdir -p "$HOME/llama.cpp" && cd "$HOME/llama.cpp"
  git init -q
  git remote add origin https://github.com/ggml-org/llama.cpp
  git fetch -q --depth 1 origin $LLAMA_VERSION
  git checkout -q FETCH_HEAD
  COMMON="-DLLAMA_OPENSSL=OFF -DLLAMA_USE_PREBUILT_UI=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DCMAKE_BUILD_TYPE=Release"
  if [ "$BITS" = "64" ]; then
    # 64-bit (like a Pi 5 with 64-bit Raspberry Pi OS): use every feature this processor has. A Pi 5's processor has
    # extra instructions for the exact kind of math AI models do, so this makes it a lot faster.
    cmake -B build -DGGML_NATIVE=ON $COMMON
  else
    # 32-bit (like our Pi 4): build it as a 32-bit program. (On a Pi with a 64-bit kernel and 32-bit programs, it
    # would otherwise think it's 64-bit and fail.) These flags turn on the Pi 4's fast NEON math instructions.
    FLAGS="-mcpu=cortex-a72 -mfpu=neon-fp-armv8 -mfloat-abi=hard"
    cmake -B build -DCMAKE_SYSTEM_NAME=Linux -DCMAKE_SYSTEM_PROCESSOR=armv7l -DGGML_NATIVE=OFF $COMMON \
          -DCMAKE_C_FLAGS="$FLAGS" -DCMAKE_CXX_FLAGS="$FLAGS"
  fi
  JOBS=2                                                     # 2 at a time, so it doesn't run out of memory...
  if [ "$MEM_GB" -ge 7 ]; then JOBS=4; fi                    # ...or 4 with plenty of memory (much faster)
  echo "Building llama.cpp. This is the slow part (about 30 minutes on a Pi 4, about 10 on a Pi 5)..."
  cmake --build build --target llama-server -j$JOBS
  echo "$BOARD" > "$STAMP"
fi
"$HOME/llama.cpp/build/bin/llama-server" --version

mkdir -p "$HOME/models"
EXTRA_ARGS=""
if [ "$SIZE" = "4b" ] || [ "$SIZE" = "2b" ]; then
  # Qwen3.5 4B or 2B (Apache 2.0), as a GGUF file made by Unsloth. They can "think" out loud before answering. On a Pi
  # that takes minutes, so Pi AI switches it off in every request, except when you press 🤔 Think in the chat.
  NAME="${SIZE^^}"                                           # 4B or 2B
  MODEL="$HOME/models/qwen3.5-$SIZE-q4_0.gguf"
  wget -c -O "$MODEL" "https://huggingface.co/unsloth/Qwen3.5-$NAME-GGUF/resolve/main/Qwen3.5-$NAME-Q4_0.gguf"
  if [ "$SIZE" = "4b" ] && [ -f "$HOME/models/qwen3.5-4b-q4_k_m.gguf" ]; then   # the older, slower 4B file: replaced
    rm -f "$HOME/models/qwen3.5-4b-q4_k_m.gguf"
    echo "Deleted the old 4B file (qwen3.5-4b-q4_k_m.gguf, 2.7 GB): the Q4_0 one replaces it."
  fi
  EXTRA_ARGS="--jinja"                                       # (thinking is switched on or off per message)
  # 👁️ the vision part: lets it see pictures you attach (about 0.7 GB more). VISION=no to leave it out.
  if [ "${VISION:-yes}" != "no" ]; then
    MMPROJ="$HOME/models/qwen3.5-$SIZE-mmproj-f16.gguf"
    wget -c -O "$MMPROJ" "https://huggingface.co/unsloth/Qwen3.5-$NAME-GGUF/resolve/main/mmproj-F16.gguf"
    EXTRA_ARGS="$EXTRA_ARGS --mmproj $MMPROJ"
  fi
else
  MODEL="$HOME/models/qwen2.5-$SIZE-instruct-q4_k_m.gguf"
  REPO="Qwen2.5-${SIZE%b}B-Instruct-GGUF"
  wget -c -O "$MODEL" "https://huggingface.co/Qwen/$REPO/resolve/main/qwen2.5-$SIZE-instruct-q4_k_m.gguf"
fi

# The 3B's helper ("speculative decoding"): the 0.5B guesses 3 words ahead, and the 3B checks all 3 in one go, which
# costs it about the same as writing 1. Right guesses are kept, and the first wrong one is replaced by the 3B's own word.
# Tested: the same 8 answers word for word, written about 19% faster. --spec-type is needed: with only -md, llama.cpp
# loads the helper but never uses it.
HELPER_ARGS=""
if [ "$SIZE" = "3b" ] && [ "${HELPER:-yes}" != "no" ]; then
  HELPER_MODEL="$HOME/models/qwen2.5-0.5b-instruct-q4_0.gguf"
  wget -c -O "$HELPER_MODEL" "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_0.gguf"
  HELPER_ARGS="-md $HELPER_MODEL --spec-type draft-simple"
fi

CTX=2048                                                     # how much text it can read at once (in tokens)
if [ "$MEM_GB" -ge 7 ]; then CTX=4096; fi                    # more memory: longer chats fit

PORT="${PORT:-8099}"                                         # (PORT=8098 SERVICE=llamafast: a second, fast model)
# ⚙️ auto-tune (feature 499) needs to know which model this is, and saves its best settings in llama-args (used below)
mkdir -p "$HOME/.config/pi-ai"
if [ "$PORT" = "8099" ]; then echo "$MODEL" > "$HOME/.config/pi-ai/llama-model"; fi
SERVICE_NAME="${SERVICE:-llamaserver}"
sudo tee /etc/systemd/system/$SERVICE_NAME.service > /dev/null << SERVICE
[Unit]
Description=llama.cpp chat model for Pi Self-Learning AI
After=network.target

[Service]
User=$USER
ExecStart=/bin/bash -c 'exec $HOME/llama.cpp/build/bin/llama-server -m $MODEL --host 127.0.0.1 --port $PORT -c $CTX $HELPER_ARGS $EXTRA_ARGS \$\$(cat $HOME/.config/pi-ai/llama-args 2>/dev/null || echo -t 3)'
Restart=always
RestartSec=10
Nice=5

[Install]
WantedBy=multi-user.target
SERVICE
sudo systemctl daemon-reload
sudo systemctl enable $SERVICE_NAME
sudo systemctl restart $SERVICE_NAME
echo
echo "Done! The $SIZE chat model is starting on port $PORT (give it a minute to load)."
if [ -n "$HELPER_ARGS" ]; then echo "It has the 0.5B helper, to write faster (same answers)."; fi
echo "Check it:  curl http://127.0.0.1:$PORT/health"
