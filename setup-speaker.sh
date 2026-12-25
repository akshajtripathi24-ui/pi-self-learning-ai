#!/bin/bash
# 🔊 Smart speaker mode (feature 395): a USB microphone and a speaker (a Bluetooth one works) on the Pi.
#
#   bash setup-speaker.sh                     (pairs a Bluetooth speaker if you haven't, asks for an API key, starts it on every boot)
#   bash setup-speaker.sh AA:BB:CC:DD:EE:FF   (pairs that Bluetooth speaker)
#
# Needs voice set up first (bash setup-voice.sh, which setup-all.sh runs). Safe to run again.
HERE="$(cd "$(dirname "$0")" && pwd)"
CONF="$HOME/.config/pi-ai/speaker.json"
mkdir -p "$HOME/.config/pi-ai" "$HOME/.config/systemd/user" "$HOME/.config/pipewire/pipewire.conf.d" "$HOME/.config/wireplumber/wireplumber.conf.d"

echo "════════ Sound tools ════════"
sudo apt-get install -y alsa-utils pulseaudio-utils pipewire-pulse wireplumber bluez >/dev/null && echo "✅ installed"

echo "════════ The microphone ════════"
if arecord -l 2>/dev/null | grep -qi "usb"; then echo "✅ found a USB microphone"; else echo "⚠️  No USB microphone found: plug it in and run this again."; fi

echo "════════ The Bluetooth speaker ════════"
MAC="$1"
if [ -z "$MAC" ] && ! bluetoothctl devices Paired 2>/dev/null | grep -q .; then
  if [ -t 0 ]; then
    echo "Put your Bluetooth speaker in pairing mode now (usually: hold its Bluetooth button until it flashes). Looking for 20 seconds..."
    bluetoothctl --timeout 20 scan on >/dev/null 2>&1
    mapfile -t FOUND < <(bluetoothctl devices | grep -v "^$" | sed 's/^Device //')
    if [ ${#FOUND[@]} -eq 0 ]; then echo "⚠️  Nothing found. Check it's in pairing mode and run this again."; else
      for i in "${!FOUND[@]}"; do echo "  $((i+1))) ${FOUND[$i]}"; done
      read -r -p "Which one is your speaker? (number, or Enter to skip) " PICK
      [ -n "$PICK" ] && MAC="$(echo "${FOUND[$((PICK-1))]}" | awk '{print $1}')"
    fi
  else
    echo "ℹ️  No Bluetooth speaker paired yet. Run  bash setup-speaker.sh  yourself to pick one (or a wired/USB speaker works too)."
  fi
fi
if [ -n "$MAC" ]; then
  bluetoothctl pair "$MAC" && bluetoothctl trust "$MAC" && bluetoothctl connect "$MAC" && echo "✅ paired and connected: $MAC (it reconnects by itself)"
fi

echo "════════ Which microphone ════════"
# A webcam has a microphone too (usually on top of the screen, farther away). Use a USB microphone that isn't a webcam's, unless
# you choose one:  PI_AI_MIC=<name from: pactl list short sources> bash setup-all.sh
MIC_SRC="$PI_AI_MIC"
if [ -z "$MIC_SRC" ]; then
  MIC_SRC=$(pactl list short sources 2>/dev/null | awk '{print $2}' | grep -i "usb" | grep -v "monitor" | grep -viE "webcam|cam|c9[0-9][0-9]|brio" | head -1)
  [ -z "$MIC_SRC" ] && MIC_SRC=$(pactl list short sources 2>/dev/null | awk '{print $2}' | grep -i "usb" | grep -v "monitor" | head -1)
fi
if [ -n "$MIC_SRC" ]; then
  echo "✅ using: $MIC_SRC"
  OTHERS=$(pactl list short sources 2>/dev/null | awk '{print $2}' | grep -v "monitor\|pi-ai\|$MIC_SRC" | grep -i "usb")
  [ -n "$OTHERS" ] && echo "   (not using: $OTHERS)"
else
  echo "⚠️  No USB microphone found."
fi

echo "════════ Echo cancelling (so it doesn't hear itself) ════════"
cat > "$HOME/.config/pipewire/pipewire.conf.d/60-pi-ai-echo-cancel.conf" << ECHO
# Pi AI smart speaker: cancels the speaker's own sound from the microphone (PipeWire's built-in echo canceller)
context.modules = [
  { name = libpipewire-module-echo-cancel
    args = {
      library.name = aec/libspa-aec-webrtc
      capture.props  = { node.name = "pi-ai-capture" ${MIC_SRC:+target.object = \"$MIC_SRC\"} }
      source.props   = { node.name = "pi-ai-mic", node.description = "Pi AI microphone (echo cancelled)" }
      sink.props     = { node.name = "pi-ai-speaker", node.description = "Pi AI speaker (echo cancelled)" }
      playback.props = { node.name = "pi-ai-playback" }
    }
  }
]
ECHO
# Speakers never go to sleep between sounds: a Bluetooth speaker takes a moment to wake up, which delayed answers and cut off their start
cat > "$HOME/.config/wireplumber/wireplumber.conf.d/51-pi-ai-no-suspend.conf" << 'AWAKE'
# Pi AI smart speaker: don't suspend speakers when they're quiet (WirePlumber 0.5)
monitor.bluez.rules = [
  { matches = [ { node.name = "~bluez_output.*" } ]
    actions = { update-props = { session.suspend-timeout-seconds = 0 } } }
]
monitor.alsa.rules = [
  { matches = [ { node.name = "~alsa_output.*" } ]
    actions = { update-props = { session.suspend-timeout-seconds = 0 } } }
]
AWAKE
systemctl --user restart pipewire pipewire-pulse wireplumber 2>/dev/null; sleep 3
# The USB microphone's volume: 60% to start (90% made Akshaj's K66 clip: too loud, words came out wrong). The speaker turns it
# down when a recording clips and up when it's very quiet, and saves it here, so running this again keeps that.
MICVOL=$(cat "$HOME/.config/pi-ai/mic-volume" 2>/dev/null | tr -dc 0-9); MICVOL=${MICVOL:-60}
[ -n "$MIC_SRC" ] && pactl set-source-volume "$MIC_SRC" "$MICVOL%" && echo "✅ microphone volume $MICVOL%: $MIC_SRC"
# Restarting the sound system disconnects Bluetooth, and a speaker doesn't always reconnect by itself: reconnect it now
for BTMAC in $(bluetoothctl devices Paired 2>/dev/null | awk '/^Device/ {print $2}'); do
  bluetoothctl connect "$BTMAC" >/dev/null 2>&1 || true
done
sleep 3
BT_SINK=$(pactl list short sinks 2>/dev/null | awk '{print $2}' | grep "^bluez_output" | head -1)
if [ -n "$BT_SINK" ]; then
  pactl set-default-sink "$BT_SINK"; echo "✅ Bluetooth speaker connected: $BT_SINK"
else
  echo "⚠️  No Bluetooth speaker connected: turn it on (and in pairing mode if it's new), then run this again."
fi
if pactl list short sources 2>/dev/null | grep -q pi-ai-mic; then
  # (your speaker stays the default; the speaker program plays through the echo canceller itself. Before, the echo
  #  canceller was made the default speaker, so if Bluetooth dropped, the answers had nowhere real to go)
  pactl set-default-source pi-ai-mic; echo "✅ echo cancelling on"
else
  [ -n "$MIC_SRC" ] && pactl set-default-source "$MIC_SRC"
  echo "ℹ️  Echo cancelling isn't available on this system: keep the speaker a metre or more from the microphone."
fi

echo "════════ Your API key ════════"
if [ -s "$CONF" ] && grep -q '"key": "piai-' "$CONF"; then echo "✅ already set"; else
  if [ -t 0 ]; then
    echo "In Pi AI, open Settings → API keys, make a key called \"speaker\", and paste it here:"
    read -r KEY
    printf '{"url": "http://127.0.0.1:8100", "key": "%s", "keep_awake": true, "interrupt": true}\n' "$KEY" > "$CONF"; chmod 600 "$CONF"
    echo "✅ saved in $CONF"
  else
    echo "ℹ️  Run  bash setup-speaker.sh  yourself to add an API key."
  fi
fi

echo "════════ The more accurate speech model (about 460 MB, once) ════════"
# (it writes down your question after "Hey Pi": far fewer words misheard than the quick model). Downloaded and then loaded as two
# steps, and any error is shown: the first version hid the error and guessed "no internet?", which was wrong on Akshaj's Pi.
FREE_MB=$(df -BM --output=avail "$HOME" | tail -1 | tr -dc 0-9)
HAVE=$(python3 -c "from faster_whisper import download_model; download_model('small.en', cache_dir='$HOME/voice', local_files_only=True); print(1)" 2>/dev/null)
[ -s "$HOME/voice/whisper-small.en/model.bin" ] && HAVE=1          # (downloaded by hand with wget)
if [ -z "$HAVE" ] && [ "${FREE_MB:-0}" -lt 700 ]; then
  echo "⚠️  Only ${FREE_MB} MB free on the SD card: it needs about 700 MB. It uses the quicker model until there's room."
else
  GOT="$HAVE"
  # wget first, straight from Hugging Face's file links: on Akshaj's Pi the Hugging Face Python library couldn't download
  # anything ("TypeError: process() takes no keyword arguments", a clash between httpx2 and the Pi's older brotli package)
  if [ -z "$GOT" ]; then
    mkdir -p "$HOME/voice/whisper-small.en"
    for F in config.json tokenizer.json vocabulary.txt model.bin; do
      wget -q --show-progress -c -O "$HOME/voice/whisper-small.en/$F.part" "https://huggingface.co/Systran/faster-whisper-small.en/resolve/main/$F" \
        && mv "$HOME/voice/whisper-small.en/$F.part" "$HOME/voice/whisper-small.en/$F" || { echo "  (wget couldn't get $F)"; break; }
    done
    [ -s "$HOME/voice/whisper-small.en/model.bin" ] && GOT=1
  fi
  for TRY in 1 2 3; do                                         # (if wget didn't work: the Hugging Face library)
    [ -n "$GOT" ] && break                                     # (already downloaded)
    if python3 -c "from faster_whisper import download_model; print('  downloaded:', download_model('small.en', cache_dir='$HOME/voice'))" 2> /tmp/pi-ai-small.err; then
      GOT=1; break
    fi
    echo "  (try $TRY didn't work: $(tail -1 /tmp/pi-ai-small.err | cut -c1-150))"; sleep 10
  done
  if [ -z "$GOT" ]; then
    echo "⚠️  Couldn't download it. The error was:"; tail -4 /tmp/pi-ai-small.err | sed 's/^/     /'
    echo "   It uses the quicker model until you run this again."
  elif python3 -c "from faster_whisper import WhisperModel; import os; f='$HOME/voice/whisper-small.en'; WhisperModel(f if os.path.isfile(f + '/model.bin') else 'small.en', device='cpu', compute_type='int8', download_root='$HOME/voice')" 2> /tmp/pi-ai-small.err; then
    echo "✅ small.en ready"
  else
    echo "⚠️  Downloaded, but it couldn't load. The error was:"; tail -4 /tmp/pi-ai-small.err | sed 's/^/     /'
    echo "   Memory free right now: $(free -m | awk '/Mem:/ {print $7}') MB (it needs about 500 MB)."
  fi
fi

echo "════════ Starting it (and on every boot) ════════"
cat > "$HOME/.config/systemd/user/pi-ai-speaker.service" << SERVICE
[Unit]
Description=Pi AI smart speaker (USB microphone + speaker)
After=pipewire.service pipewire-pulse.service

[Service]
ExecStart=/usr/bin/python3 $HERE/speaker.py
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
SERVICE
sudo loginctl enable-linger "$USER"                   # (so it runs after a reboot, without anyone logging in)
systemctl --user daemon-reload
if [ -s "$CONF" ]; then
  systemctl --user enable pi-ai-speaker >/dev/null 2>&1; systemctl --user restart pi-ai-speaker && echo "✅ running. Say \"Hey Pi, what's the capital of France?\"" && \
    echo "   (its log:  journalctl --user -u pi-ai-speaker -f )"
else
  echo "ℹ️  Not started yet: it needs an API key first."
fi
