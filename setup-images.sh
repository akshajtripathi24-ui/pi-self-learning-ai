#!/bin/bash
# Sets up making pictures (part 7) on a Raspberry Pi 5 with 64-bit Raspberry Pi OS:
#   1. builds stable-diffusion.cpp (the picture version of llama.cpp) for this board,
#   2. downloads SD-Turbo (about 2 GB): a small, fast picture model from Stability AI, 8-bit version,
#   3. downloads the picture checker (about 87 MB): Falconsai's adult-content checker, 8-bit ONNX (Apache 2.0),
#   4. installs onnxruntime and Pillow (to run the checker and add the "AI-made" label).
# Everything goes in ~/sd. Building takes about 10 to 15 minutes on a Pi 5.
#
#   bash setup-images.sh
#
# Powered by Stability AI. SD-Turbo is under the Stability AI Community License: free for personal, non-commercial use.
# By downloading it, you agree to it: https://huggingface.co/stabilityai/sd-turbo/blob/main/LICENSE.md
set -e
SD_VERSION=43c763e8e1ea88b6fa50a0fa32d420c58ae027ff      # the exact version that was tested
if [ "$(getconf LONG_BIT)" != "64" ]; then
  echo "Making pictures needs a 64-bit Raspberry Pi OS (like on a Pi 5)."; exit 1
fi
MEM_GB="$(awk '/MemTotal/ {printf "%d", $2 / 1000000}' /proc/meminfo)"
if [ "$MEM_GB" -lt 7 ]; then
  echo "Note: making pictures works best with 8 GB of memory or more (it uses about 3 GB while it draws)."
fi
BOARD="$(tr -d '\0' 2>/dev/null < /proc/device-tree/model || uname -m)"
SD="$HOME/sd"
mkdir -p "$SD/bin" "$SD/nsfw"

sudo apt update
sudo apt install -y git cmake build-essential wget python3-pil poppler-utils openscad
pip3 install --break-system-packages onnxruntime 2>/dev/null || pip3 install onnxruntime

if [ ! -x "$SD/bin/sd-cli" ] || [ "$(cat "$SD/bin/built-for.txt" 2>/dev/null)" != "$BOARD" ]; then
  echo "Building stable-diffusion.cpp for: $BOARD"
  rm -rf "$SD/src" && mkdir -p "$SD/src" && cd "$SD/src"
  git init -q
  git remote add origin https://github.com/leejet/stable-diffusion.cpp
  git fetch -q --depth 1 origin $SD_VERSION
  git checkout -q FETCH_HEAD
  git submodule update -q --init --recursive --depth 1
  cmake -B build -DCMAKE_BUILD_TYPE=Release
  cmake --build build --config Release -j "$(nproc)"
  cp build/bin/sd-cli "$SD/bin/sd-cli" 2>/dev/null || cp build/bin/sd "$SD/bin/sd-cli"
  echo "$BOARD" > "$SD/bin/built-for.txt"
fi

cd "$SD"
if [ ! -s sd_turbo-q8_0.gguf ]; then
  echo "Downloading SD-Turbo (about 2 GB)..."
  wget -q --show-progress -O sd_turbo-q8_0.gguf.part "https://huggingface.co/Green-Sky/SD-Turbo-GGUF/resolve/main/sd_turbo-f16-q8_0.gguf"
  mv sd_turbo-q8_0.gguf.part sd_turbo-q8_0.gguf
fi
if [ ! -s taesd.safetensors ]; then
  echo "Downloading the fast picture decoder (about 10 MB)..."
  wget -q -O taesd.safetensors "https://huggingface.co/madebyollin/taesd/resolve/main/diffusion_pytorch_model.safetensors"
fi
if [ ! -s nsfw/model_int8.onnx ]; then
  echo "Downloading the picture checker (about 87 MB)..."
  for f in onnx/model_int8.onnx config.json preprocessor_config.json; do
    wget -q -O "nsfw/$(basename $f)" "https://huggingface.co/onnx-community/nsfw_image_detection-ONNX/resolve/main/$f"
  done
fi
cat > NOTICE.txt <<'NOTE'
This Stability AI Model is licensed under the Stability AI Community License, Copyright (c) Stability AI Ltd. All Rights Reserved.
The model file is SD-Turbo by Stability AI, converted to the GGUF format (8-bit) by Green-Sky on Hugging Face. It was not changed by this project.
The picture checker is Falconsai/nsfw_image_detection (Apache 2.0), as an 8-bit ONNX file from onnx-community.
The fast decoder is TAESD by madebyollin (MIT).
NOTE
echo
echo "Done. Restart the AI so it finds the picture engine:  sudo systemctl restart selflearning"
echo "Then open the 🎨 Images page, or type \"draw a robot on Mars\" in the Chat."
