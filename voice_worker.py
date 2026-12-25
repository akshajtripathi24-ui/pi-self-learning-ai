"""Voice, on the Pi (features 381-395). Run by the server as a separate program, so the voice models only use memory
while they're working:

    python3 voice_worker.py tts OUT.wav          (the text comes on stdin)  -> a WAV file, read aloud by Piper
    python3 voice_worker.py stt IN.audio         -> the words, on stdout, written down by Whisper

Piper (MIT) speaks with the Lessac voice (en_US-lessac-medium). Whisper (MIT) runs as faster-whisper, "base.en" in 8-bit.
Nothing is sent anywhere: both run on the Pi.
"""
import os
import sys
import wave

VOICE_DIR = os.environ.get("VOICE_DIR", os.path.expanduser("~/voice"))


def tts(out):
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice
    voice = PiperVoice.load(os.path.join(VOICE_DIR, "en_US-lessac-medium.onnx"))
    text = sys.stdin.read().strip()[:3000]
    with wave.open(out, "wb") as w:
        voice.synthesize_wav(text, w)


def stt(path, lang="en", hint=None):
    """English uses the English-only model (more accurate); other languages (feature 391) the multilingual "base" model."""
    from faster_whisper import WhisperModel
    name = "base.en" if lang == "en" else "base"
    model_dir = os.path.join(VOICE_DIR, "whisper-" + name)
    model = WhisperModel(model_dir if os.path.isdir(model_dir) else name, device="cpu", compute_type="int8",
                         cpu_threads=max(1, (os.cpu_count() or 4) - 1), download_root=VOICE_DIR)
    # the recording (WebM, Ogg, MP4 or WAV, whatever the browser made) turned into 16 kHz mono sound by ffmpeg
    import subprocess
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", path, "-t", "120", "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, timeout=60).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    if audio.size < 1600:
        return
    # (a hint like "Hey Pi," helps Whisper hear a name it doesn't know: without it, "Hey Pi" came out as "Hi")
    segments, _ = model.transcribe(audio, language=lang, beam_size=1, vad_filter=True, initial_prompt=hint or None)
    print(" ".join(s.text.strip() for s in segments).strip())


if __name__ == "__main__":
    {"tts": tts, "stt": stt}[sys.argv[1]](*sys.argv[2:5])
