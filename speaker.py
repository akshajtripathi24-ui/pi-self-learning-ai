#!/usr/bin/env python3
"""🔊 Smart speaker mode (feature 395): talk to Pi AI with a USB microphone and a speaker on the Pi, no phone needed.

    python3 speaker.py                 (setup-speaker.sh sets it up and starts it on every boot)

It listens all the time for "Hey Pi" (Whisper runs on the Pi: nothing you say leaves it). Then:
  🔔 a short beep: it heard you
  🎤 it writes down your question (say it in the same breath, or after the beep)
  🤖 Pi AI answers it (through its API, like any other app, with your API key)
  🔊 Piper reads the answer aloud on the speaker (a Bluetooth speaker works)
  ✋ start talking while it speaks, and it stops to listen
Anything that doesn't start with "Hey Pi" is ignored and not kept.

Settings: ~/.config/pi-ai/speaker.json  {"url": "http://127.0.0.1:8100", "key": "piai-...", "keep_awake": true, "interrupt": true}
"""
import io
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CONF = os.path.expanduser("~/.config/pi-ai/speaker.json")
VOICE = os.environ.get("VOICE_DIR", os.path.expanduser("~/voice"))
RATE, CHUNK = 16000, 800                      # 16 kHz mono, 50 ms chunks
WAKE = re.compile(r"^\s*(?:hey|hi|hay|okay|ok|a)[\s,.!-]+(?:pi|pie|py|pye|p)\b[\s,.!?-]*(.*)$", re.I)
HINT = "Hey Pi, set a timer. Hey Pi, what's the weather?"   # (helps Whisper hear "Pi": without it, "Hey Pi" came out as "Hi")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def mic_cmd():
    """The command that streams raw 16 kHz mono 16-bit sound from the microphone (MIC_CMD to choose another)."""
    if os.environ.get("MIC_CMD"):
        return os.environ["MIC_CMD"].split()
    if shutil.which("parecord"):
        return ["parecord", "--raw", "--format=s16le", "--rate=%d" % RATE, "--channels=1", "--latency-msec=50"]
    return ["arecord", "-q", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw"]


def play_cmd(path):
    if os.environ.get("PLAY_CMD"):
        return os.environ["PLAY_CMD"].split() + [path]
    for exe in ("pw-play", "paplay"):                 # (PipeWire/PulseAudio: a paired Bluetooth speaker is the default output)
        if shutil.which(exe):
            return [exe, path]
    return ["aplay", "-q", path]


def level(chunk):
    n = len(chunk) // 2
    if not n:
        return 0.0
    s = struct.unpack("<%dh" % n, chunk[:n * 2])
    return math.sqrt(sum(x * x for x in s) / n) / 32768.0


def wav_bytes(pcm, rate=RATE):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return b.getvalue()


def tone(freq=880, ms=120, vol=0.25):
    n = int(RATE * ms / 1000)
    return wav_bytes(b"".join(struct.pack("<h", int(vol * 32767 * math.sin(2 * math.pi * freq * i / RATE) * min(1, i / 200, (n - i) / 200))) for i in range(n)))


class Speaker:
    def __init__(self, cfg):
        self.cfg = cfg
        from faster_whisper import WhisperModel                    # loaded once (a few seconds), not for every question
        d = os.path.join(VOICE, "whisper-base.en")
        self.stt = WhisperModel(d if os.path.isdir(d) else "base.en", device="cpu", compute_type="int8",
                                cpu_threads=max(1, (os.cpu_count() or 4) - 1), download_root=VOICE)
        try:
            from piper_tts import PiperVoice
        except ImportError:
            from piper import PiperVoice
        self.tts = PiperVoice.load(os.path.join(VOICE, "en_US-lessac-medium.onnx"))
        from piai_client import PiAI
        self.ai = PiAI(cfg.get("url", "http://127.0.0.1:8100"), cfg["key"]).chat()   # (one conversation, so follow-ups work)
        self.mic = subprocess.Popen(mic_cmd(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.lock = threading.Lock()
        self.recent = []                                            # the last 0.6 s of loudness, for talking over it
        self.player = None
        self.last_sound = time.time()
        self.floor = None

    def read(self):
        c = self.mic.stdout.read(CHUNK * 2)
        if not c:
            raise RuntimeError("the microphone stopped (is the USB mic plugged in?)")
        return c

    def calibrate(self):
        lv = [level(self.read()) for _ in range(20)]               # 1 second of the room
        self.floor = max(0.003, sorted(lv)[len(lv) // 2])
        self.th = max(0.012, self.floor * 3)
        log("room noise %.4f, listening above %.4f" % (self.floor, self.th))

    def listen(self, max_s=15, wait_s=None):
        """Waits for speech, then records until 1.1 s of quiet. (pcm, True) or (b"", False) if nobody spoke within wait_s."""
        pre, rec, loud, quiet, t0, spoke = [], [], 0, 0, time.time(), False
        while True:
            c = self.read()
            lv = level(c)
            if not spoke:
                pre = (pre + [c])[-6:]                             # 0.3 s before you started, so the first word isn't cut off
                loud = loud + 1 if lv > self.th else 0
                if loud >= 3:
                    spoke, rec = True, pre[:]
                elif wait_s and time.time() - t0 > wait_s:
                    return b"", False
                self.keep_awake()
            else:
                rec.append(c)
                quiet = quiet + 1 if lv < self.th else 0
                if quiet >= 22 or len(rec) * CHUNK / RATE > max_s:
                    return b"".join(rec), True

    def write_down(self, pcm, wake=True):
        import numpy as np
        audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0
        segs, _ = self.stt.transcribe(audio, language="en", beam_size=1, vad_filter=True, initial_prompt=HINT if wake else None)
        return " ".join(s.text.strip() for s in segs).strip()

    def play(self, wav, interrupt=False):
        """Plays a WAV; returns True if you talked over it (and it stopped)."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(wav)
            path = f.name
        cut = False
        try:
            self.player = subprocess.Popen(play_cmd(path), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            recent = []
            while self.player.poll() is None:
                lv = level(self.read())                            # (keeps reading the mic, so it doesn't fall behind)
                if interrupt and self.cfg.get("interrupt", True):
                    recent = (recent + [lv > self.th * 1.8])[-12:]
                    if len(recent) == 12 and sum(recent) >= 6:     # loud for half of the last 0.6 s: you're talking
                        self.player.terminate()
                        cut = True
                        log("✋ interrupted")
                        break
        finally:
            self.player = None
            self.last_sound = time.time()
            os.unlink(path)
        return cut

    def say(self, text, interrupt=True):
        text = re.sub(r"```.*?```", " (there's code on the screen) ", text, flags=re.S)
        text = re.sub(r"[*_#>`|]|🛟|⚠️", " ", text)
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
        text = " ".join(text.split())[:900]
        b = io.BytesIO()
        with wave.open(b, "wb") as w:
            self.tts.synthesize_wav(text, w)
        return self.play(b.getvalue(), interrupt)

    def keep_awake(self):
        """Many Bluetooth speakers switch off after a few minutes of silence (and then cut off the first word): a quiet
        moment of silence every 4 minutes keeps them on."""
        if self.cfg.get("keep_awake", True) and time.time() - self.last_sound > 240:
            self.play(wav_bytes(b"\0\0" * RATE), interrupt=False)

    def run(self):
        self.calibrate()
        log("👂 ready: say \"Hey Pi\"")
        while True:
            pcm, _ = self.listen()
            text = self.write_down(pcm)
            m = WAKE.match(text)
            if not m:
                continue                                           # (not for Pi AI: ignored, and nothing is kept)
            question = m.group(1).strip()
            self.play(tone(), interrupt=False)                     # 🔔 heard you
            if len(question) < 3:
                pcm, spoke = self.listen(wait_s=6)
                if not spoke:
                    continue
                question = self.write_down(pcm, wake=False)
                if len(question) < 3:
                    continue
            log("❓", question)
            try:
                answer = self.ai.say(question)
            except Exception as e:
                answer = "Sorry, I couldn't reach Pi AI just now. %s" % str(e)[:120]
            log("💬", answer[:120])
            if self.say(answer):                                   # ✋ you talked over it: listen right away
                pcm, spoke = self.listen(wait_s=6)
                if spoke:
                    q2 = self.write_down(pcm, wake=False)
                    if len(q2) >= 3:
                        log("❓", q2)
                        try:
                            self.say(self.ai.say(q2))
                        except Exception as e:
                            self.say("Sorry, I couldn't reach Pi AI just now.")


def main():
    try:
        with open(CONF) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        sys.exit("No settings yet: run  bash setup-speaker.sh  (it asks for an API key from Pi AI's Settings → API keys)")
    if not cfg.get("key"):
        sys.exit("No API key in %s (make one in Pi AI's Settings → API keys)" % CONF)
    while True:
        try:
            Speaker(cfg).run()
        except KeyboardInterrupt:
            return
        except Exception as e:
            log("⚠️", e, "(starting again in 10 s)")
            time.sleep(10)


if __name__ == "__main__":
    main()
