#!/bin/bash
# Sets up EVERYTHING for Pi Self-Learning AI 2.0 in one go, then starts it and checks the web page opens.
#
#   cd ~/selflearning && git pull && bash setup-all.sh
#
# Safe to run again any time (after every git pull): anything already done is skipped. Takes 10-30 minutes the first time
# (KiCad and the voice models are big downloads), a minute or two after that.
# One step failing doesn't stop the rest: there's a list of what worked at the end.

DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR" || exit 1
OK=()
BAD=()
step() {                       # step "name" command...  (runs it, remembers if it worked)
  echo
  echo "════════ $1 ════════"
  if "${@:2}"; then OK+=("$1"); else BAD+=("$1"); echo "⚠️  $1 didn't work (the rest carries on)."; fi
}

# 1. Packages: reading and making files, spreadsheets and charts, 3D models, voice, circuit boards
step "System packages" sudo apt-get update
step "Python packages, PDF, 3D, sound and KiCad" sudo apt-get install -y git python3-pip python3-numpy python3-cryptography \
  python3-pil python3-docx python3-openpyxl python3-reportlab python3-pandas python3-matplotlib poppler-utils openscad ffmpeg \
  kicad kicad-footprints pandoc
step "LibreOffice (converting office files and PDFs)" sudo apt-get install -y --no-install-recommends libreoffice-writer libreoffice-calc libreoffice-impress
step "PowerPoint files (python-pptx)" bash -c "python3 -c 'import pptx' 2>/dev/null || pip3 install --break-system-packages python-pptx"
step "QR codes, chess, PDF tables (segno, python-chess, pdfplumber)" bash -c "python3 -c 'import segno, chess, pdfplumber' 2>/dev/null || pip3 install --break-system-packages segno chess pdfplumber"

# 2. The AI model server (llama.cpp): only built if it isn't there yet (a long build)
if systemctl list-unit-files 2>/dev/null | grep -q '^llamaserver\.service'; then
  step "AI model server (already set up, restarting it)" sudo systemctl restart llamaserver
else
  MEM_GB=$(awk '/MemTotal/ {print int($2/1048576)}' /proc/meminfo)
  MODEL=$([ "$(getconf LONG_BIT)" = "64" ] && [ "$MEM_GB" -ge 7 ] && echo 2b || echo "")      # Pi 5: the 2B model; Pi 4: the small one
  step "AI model server (llama.cpp: a long build, 10-30 minutes)" bash setup-llamacpp.sh $MODEL
fi

if systemctl list-unit-files 2>/dev/null | grep -q '^llamafast\.service'; then
  step "Fast model (2B, already set up, restarting it)" sudo systemctl restart llamafast
fi

# 3. Pictures and voice (both skip what's already done)
step "Pictures (SD-Turbo)" bash setup-images.sh
if [ -s "$HOME/voice/en_US-lessac-medium.onnx" ] && python3 -c "import faster_whisper, piper" 2>/dev/null; then
  OK+=("Voice (already set up)")
else
  step "Voice (Whisper and Piper)" bash setup-voice.sh
fi

# 4. Check the code can start before starting it (a missing package shows up here, with its name)
step "Checking the AI's code loads" python3 -c "import chat, files, images, makefiles, analyze, convert, pcb, threed, apikeys, selftrain; print('All the parts load.')"

# 5. Start it, and start it on every boot
step "Starting the AI (and on every boot)" bash setup-autostart.sh

# 6. Does the web page open?
echo
echo "════════ Checking the web page ════════"
UP=""
for i in $(seq 1 30); do
  if curl -s -o /dev/null -m 3 http://127.0.0.1:8100/; then UP=1; break; fi
  sleep 2
done
IP="$(hostname -I 2>/dev/null | awk '{print $1}')"

echo
echo "════════════════════════════════════════"
for s in "${OK[@]}"; do echo "✅ $s"; done
for s in "${BAD[@]}"; do echo "❌ $s"; done
echo
if [ -n "$UP" ]; then
  echo "🎉 It's running! Open one of these on your phone or computer (on the same Wi-Fi):"
  echo "     http://$(hostname).local:8100"
  [ -n "$IP" ] && echo "     http://$IP:8100"
else
  echo "❌ The web page isn't answering. Here's the end of the AI's log (send a photo of this):"
  echo
  journalctl -u selflearning -n 30 --no-pager
fi
