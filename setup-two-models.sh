#!/bin/bash
# Two models on ONE port: the smart 4B for writing, explaining, code and files, and the fast 2B for quick questions
# and the background jobs (titles, practice, self-training). Pi AI picks one for every answer and shows which
# (🧠 4B or ⚡ 2B). It uses llama.cpp's "router" mode: one server on port 8099 holds both models, and each request
# names the one it wants.
#
#   bash setup-two-models.sh
#
# Needs a Pi 5 with 8 GB or more (the two use about 4.5 GB together). Downloads about 3.8 GB the first time.
# To go back to one model:  bash setup-llamacpp.sh 4b   (or 2b)
set -e
cd "$(dirname "$0")"
MEM_GB=$(awk '/MemTotal/ {print int($2/1048576)}' /proc/meminfo)
if [ "$MEM_GB" -lt 7 ]; then
  echo "Two models need a Pi with 8 GB or more (this one has about $MEM_GB GB). Use one model: bash setup-llamacpp.sh 2b"
  exit 1
fi

echo "════════ llama.cpp and the 4B (the smart one) ════════"
bash setup-llamacpp.sh 4b                       # builds llama.cpp if needed and downloads the 4B
echo
echo "════════ The 2B (the fast one) ════════"
wget -c -O "$HOME/models/qwen3.5-2b-q4_0.gguf" "https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/resolve/main/Qwen3.5-2B-Q4_0.gguf"

# The router's folder: one entry per model, named by what it's for. The smart one is a folder, so its vision part
# (mmproj) can sit next to it: the router finds it there by itself and loads it with the model.
ROUTER="$HOME/models/pi-ai"
mkdir -p "$ROUTER/smart"
rm -f "$ROUTER/smart.gguf"                       # (the older layout, before vision)
ln -sf "$HOME/models/qwen3.5-4b-q4_0.gguf" "$ROUTER/smart/qwen3.5-4b-q4_0.gguf"
if [ -s "$HOME/models/qwen3.5-4b-mmproj-f16.gguf" ]; then
  ln -sf "$HOME/models/qwen3.5-4b-mmproj-f16.gguf" "$ROUTER/smart/mmproj-qwen3.5-4b-f16.gguf"
fi
ln -sf "$HOME/models/qwen3.5-2b-q4_0.gguf" "$ROUTER/fast.gguf"

sudo tee /etc/systemd/system/llamaserver.service > /dev/null << SERVICE
[Unit]
Description=llama.cpp with two models (smart 4B and fast 2B) for Pi Self-Learning AI
After=network.target

[Service]
User=$USER
ExecStart=$HOME/llama.cpp/build/bin/llama-server --models-dir $ROUTER --models-max 2 --host 127.0.0.1 --port 8099 -t 3 -c 4096 --jinja
Restart=always
RestartSec=10
Nice=5

[Install]
WantedBy=multi-user.target
SERVICE
if systemctl list-unit-files | grep -q '^llamafast\.service'; then   # (an older two-port setup: not needed any more)
  sudo systemctl disable --now llamafast
fi
sudo systemctl daemon-reload
sudo systemctl restart llamaserver

echo
echo "Loading both models (the first time takes about half a minute)..."
for m in fast smart; do
  for i in $(seq 1 60); do
    if curl -s -m 120 http://127.0.0.1:8099/v1/chat/completions -H "Content-Type: application/json" \
         -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"Hi\"}],\"max_tokens\":3,\"chat_template_kwargs\":{\"enable_thinking\":false}}" \
         | grep -q choices; then echo "  ✅ $m model ready"; break; fi
    sleep 2
  done
done
sudo systemctl restart selflearning
echo
echo "Done! One port (8099), two models: 🧠 the 4B for writing and explaining, ⚡ the 2B for quick questions."
echo "Each answer shows which one wrote it, next to how long it took."
