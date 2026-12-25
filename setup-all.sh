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
# (new in 2.0, build log #131-#133)
step "Arduino compiler (avr-gcc, the Arduino core, avrdude)" sudo apt-get install -y gcc-avr avr-libc arduino-core-avr avrdude
# (Slic3r was removed from Debian "trixie", the newest Raspberry Pi OS: PrusaSlicer is used there instead)
step "3D printer slicer (for G-code)" bash -c "command -v slic3r >/dev/null || command -v prusa-slicer >/dev/null || sudo apt-get install -y slic3r 2>/dev/null || sudo apt-get install -y prusa-slicer"
step "Offline Wikipedia reader (libzim)" bash -c "python3 -c 'import libzim' 2>/dev/null || pip3 install --break-system-packages libzim"
step "STEP files for CAD (CadQuery's OpenCascade)" bash -c "python3 -c 'import OCP' 2>/dev/null || pip3 install --break-system-packages cadquery-ocp"
step "pytest (for the /code helper's tests)" bash -c "python3 -c 'import pytest' 2>/dev/null || sudo apt-get install -y python3-pytest"

# 2. The AI model server (llama.cpp): only built if it isn't there yet (a long build)
if systemctl list-unit-files 2>/dev/null | grep -q '^llamaserver\.service' && grep -q "llama-args" /etc/systemd/system/llamaserver.service; then
  step "AI model server (already set up, restarting it)" sudo systemctl restart llamaserver
elif systemctl list-unit-files 2>/dev/null | grep -q '^llamaserver\.service'; then
  # (set up before auto-tune: re-run its setup, which skips the long build and the download if they're done, to update the service)
  MEM_GB=$(awk '/MemTotal/ {print int($2/1048576)}' /proc/meminfo)
  MODEL=$([ "$(getconf LONG_BIT)" = "64" ] && [ "$MEM_GB" -ge 7 ] && echo 2b || echo "")
  step "AI model server (updating its settings for auto-tune)" bash setup-llamacpp.sh $MODEL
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
if [ -s "$HOME/voice/en_US-lessac-medium.onnx" ] && python3 -c "import faster_whisper, piper" 2>/dev/null && [ -f "$HOME/voice/.multilingual-ok" ]; then
  OK+=("Voice (already set up)")
else
  step "Voice (Whisper and Piper)" bash setup-voice.sh
fi

# 3a. Smart speaker mode (feature 395): if a USB microphone is plugged in, it's set up here too. In a terminal it asks you
#     to pick your Bluetooth speaker (the first time) and paste an API key; then it starts on every boot.
if grep -qi "usb" /proc/asound/cards 2>/dev/null; then
  step "Smart speaker (a USB microphone is plugged in)" bash setup-speaker.sh
else
  OK+=("Smart speaker skipped (no USB microphone plugged in: plug one in and run this again)")
fi

# 3a2. A camera for "take a picture" / "what do you see?" (feature 176): a USB webcam (like a Logitech one) or the Pi camera.
#      The tool is installed either way; the feature stays off until you turn it on in Settings → Smart home & camera.
step "Webcam tool (fswebcam)" sudo apt-get install -y fswebcam v4l-utils
if ls /dev/video* >/dev/null 2>&1 && fswebcam -q --no-banner -r 640x480 /tmp/pi-ai-camera-test.jpg 2>/dev/null && [ -s /tmp/pi-ai-camera-test.jpg ]; then
  OK+=("Camera found and it took a test picture (turn it on in Settings → Smart home & camera)")
  rm -f /tmp/pi-ai-camera-test.jpg
elif command -v rpicam-still >/dev/null 2>&1 && rpicam-still -n -t 500 -o /tmp/pi-ai-camera-test.jpg >/dev/null 2>&1; then
  OK+=("Pi camera found and it took a test picture (turn it on in Settings → Smart home & camera)")
  rm -f /tmp/pi-ai-camera-test.jpg
else
  OK+=("No camera found (plug in a USB webcam and run this again, if you want \"take a picture\")")
fi

# 3b. Offline Wikipedia: Simple English Wikipedia without pictures (about 1 GB), if there's room and you don't have one yet.
#     (SKIP_WIKI=1 bash setup-all.sh skips it. Bigger ones, like all of English Wikipedia, are at library.kiwix.org: put them in ~/kiwix)
mkdir -p "$HOME/kiwix"
if [ -z "$SKIP_WIKI" ] && ! ls "$HOME/kiwix"/*.zim >/dev/null 2>&1; then
  FREE_GB=$(df -BG --output=avail "$HOME" | tail -1 | tr -dc 0-9)
  if [ "${FREE_GB:-0}" -ge 8 ]; then
    # (the list moved to lb.download.kiwix.org, so -L follows the redirect; and the files are named "en-simple", with a hyphen)
    ZIM=$(curl -sL https://download.kiwix.org/zim/wikipedia/ | grep -oE 'wikipedia_en[-_]simple_all_nopic_[0-9-]+\.zim' | sort -u | tail -1)
    if [ -n "$ZIM" ]; then
      # (only renamed once the whole file is downloaded: if it stops halfway, running this again carries on where it stopped)
      step "Offline Wikipedia ($ZIM, about 1 GB)" bash -c 'wget -c -q --show-progress -O "$1.part" "https://download.kiwix.org/zim/wikipedia/$2" && mv "$1.part" "$1"' _ "$HOME/kiwix/$ZIM" "$ZIM"
    else
      BAD+=("Offline Wikipedia (couldn't find the newest file: download one from library.kiwix.org into ~/kiwix)")
    fi
  else
    OK+=("Offline Wikipedia skipped (less than 8 GB free: put a .zim file in ~/kiwix yourself)")
  fi
fi

# 4. Check the code can start before starting it (a missing package shows up here, with its name)
step "Checking the AI's code loads" python3 -c "import speaker, chat, files, images, makefiles, analyze, convert, pcb, threed, apikeys, selftrain, arduino, kiwix, smallbrains, builds, sharedproj, voicepractice, mcpclient, codefolder, homecam, storage, autotune, picpractice; print('All the parts load.')"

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
