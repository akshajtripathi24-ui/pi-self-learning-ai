#!/bin/bash
# Sets up voice (features 381-395) on the Pi: Piper reads answers aloud, and Whisper writes down what you say.
# Both run on the Pi: nothing you say is sent anywhere. About 210 MB in ~/voice. Takes a few minutes.
#
#   bash setup-voice.sh
#
# Piper (MIT) with the Lessac voice (en_US-lessac-medium, made from the Blizzard 2013 Lessac recordings: free for
# non-commercial use). Whisper (MIT) as faster-whisper, the "base.en" model.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
VOICE="$HOME/voice"
mkdir -p "$VOICE"
sudo apt install -y ffmpeg
pip3 install --break-system-packages piper-tts faster-whisper 2>/dev/null || pip3 install piper-tts faster-whisper
cd "$VOICE"
for f in en_US-lessac-medium.onnx en_US-lessac-medium.onnx.json; do
  [ -s "$f" ] || wget -q --show-progress -O "$f" "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/$f"
done
echo "Downloading the Whisper model (about 145 MB) and testing both..."
echo "Hello! This is Pi AI, talking from the Raspberry Pi." | python3 "$HERE/voice_worker.py" tts "$VOICE/test.wav"
python3 "$HERE/voice_worker.py" stt "$VOICE/test.wav"
echo "Downloading Whisper's multilingual model too (about 145 MB), for language practice (Spanish, French, German...)"
python3 -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8', download_root='$VOICE')" && touch "$VOICE/.multilingual-ok"
rm -f "$VOICE/test.wav"
echo
echo "Done. Restart the AI so it finds the voice:  sudo systemctl restart selflearning"
