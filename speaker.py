"""🔊 Smart speaker mode (feature 395): talk to Pi AI with a USB microphone and a speaker on the Pi, no phone needed.

    python3 speaker.py                 (setup-all.sh sets it up and starts it on every boot)
    python3 speaker.py --debug         (also shows what it heard: stop the service first,  systemctl --user stop pi-ai-speaker)

It listens all the time for "Hey Pi" (Whisper runs on the Pi: nothing you say leaves it). Then:
  🔔 a short beep: it heard you
  🎤 it writes down your question (say it in the same breath, or after the beep)
  🤖 Pi AI answers it (through its API, like any other app, with your API key), a sentence at a time
  🔊 Piper reads each sentence aloud as soon as it's written (a Bluetooth speaker works)
  ✋ start talking while it speaks, and it stops to listen (only with echo cancelling on, so it can't interrupt itself)
Anything that doesn't start with "Hey Pi" is ignored and not kept.

Settings: ~/.config/pi-ai/speaker.json  {"url": "http://127.0.0.1:8100", "key": "piai-...", "keep_awake": true, "interrupt": true}
"""
import collections
import io
import json
import math
import os
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CONF = os.path.expanduser("~/.config/pi-ai/speaker.json")
VOICE = os.environ.get("VOICE_DIR", os.path.expanduser("~/voice"))
RATE, CHUNK = 16000, 800                      # 16 kHz mono, 50 ms chunks
MIN_TH = 0.002                                # (the quietest sound that counts as talking: a USB mic across the room is quiet)
# "Hey Pi" anywhere in the first few words, the way Whisper writes it down ("Hey Pi", "Hey, pie", "Hi Pi", "A pie", "Hey P.I."…)
WAKE = re.compile(r"\b(?:hey|hi|hay|heyy|okay|ok|a|eh)[\s,.!-]+(?:pi|pie|pies|py|pye|pai|p\.\s?i\.?|p)(?=\W|$)[\s,.!?-]*(.*)$", re.I | re.S)
HINT = "Hey Pi, set a timer. Hey Pi, what's the weather?"   # (helps Whisper hear "Pi": without it, "Hey Pi" came out as "Hi")
SPOKEN = ("You are Pi AI, a voice assistant on a Raspberry Pi, answering out loud. Answer in one to three short, plain sentences, "
          "like you'd say them. No lists, no markdown, no emoji, no code.")
DEBUG = "--debug" in sys.argv
NEAR = {"hey", "hi", "hay", "a", "ok", "okay", "eh", "pi", "pie", "py", "pye", "bye", "buy", "pay", "happy", "hippie", "high", "hapi", "pipe"}
LONE = {"pi", "pie", "py", "pye"}                 # (a recording of only "Pi." means the soft "Hey" before it was lost)
# Below this, it asks you to say it again. My first cut-off (-0.15) came from computer voices; a real voice scores lower even
# when it's heard right (Akshaj's "what's robotics?" was heard exactly at -0.30, and it asked him to say it again), so it only
# asks again when it's very unsure. (Real recorded voices, in an earlier test: below -0.5 was always wrong.)
SURE = -0.5


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def wake(text):
    """The question after "Hey Pi", or None if it wasn't for Pi AI."""
    for m in WAKE.finditer(text):
        if m.start() > 25:
            break
        if m.group(0)[:2].lower() in ("a ", "a,", "a!", "a.") and text[:m.start()].strip(" .,!?"):
            continue                                   # ("a pie" only counts right at the start: "I baked a pie…" isn't for Pi AI)
        return m.group(1).strip()
    return None


def usb_mic():
    """The USB microphone's name (not a webcam's), straight from the Pi's sound system."""
    if not shutil.which("pactl"):
        return None
    names = [l.split("\t")[1] for l in subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True).stdout.splitlines() if "\t" in l]
    usb = [n for n in names if "usb" in n.lower() and "monitor" not in n and not re.search(r"webcam|cam|c9\d\d|brio", n, re.I)]
    return usb[0] if usb else None


VOLUME_FILE = os.path.expanduser("~/.config/pi-ai/mic-volume")


def mic_volume(change=0):
    """The USB mic's volume (%), changed by `change` (kept between 25% and 90%) and saved for the setup. On Akshaj's Pi the
    setup's 90% made almost every recording clip (too loud for the mic: the tops of the voice cut off), and words came out
    wrong: "what's robotics?" became "what's up?"."""
    dev = usb_mic()
    if not dev or os.environ.get("MIC_CMD"):
        return None
    out = subprocess.run(["pactl", "get-source-volume", dev], capture_output=True, text=True).stdout
    m = re.search(r"(\d+)%", out)
    cur = int(m.group(1)) if m else 60
    if change:
        new = max(25, min(90, cur + change))
        if new != cur:
            subprocess.run(["pactl", "set-source-volume", dev, "%d%%" % new])
            try:
                os.makedirs(os.path.dirname(VOLUME_FILE), exist_ok=True)
                with open(VOLUME_FILE, "w") as f:
                    f.write(str(new))
            except OSError:
                pass
        return new
    return cur


def loudness_check(pcm):
    """'clip' if the recording was too loud for the mic, 'quiet' if very quiet, else None."""
    import numpy as np
    a = np.abs(np.frombuffer(pcm[: len(pcm) // 2 * 2], np.int16).astype(np.int32))
    if len(a) < 1600:
        return None
    # A voice that's too loud clips at many moments across its words; a click (the recording starting, a USB pop) is one
    # moment. The first check counted any click, so on Akshaj's Pi it kept turning the mic down until his voice was too quiet.
    frames = a[: len(a) // 160 * 160].reshape(-1, 160)               # 10 ms pieces
    if int(((frames >= 32000).sum(1) >= 2).sum()) >= 8:
        return "clip"
    return "quiet" if np.percentile(a, 99.9) < 3000 else None


def mic_cmd(device=None):
    """The command that streams raw 16 kHz mono 16-bit sound from the microphone (MIC_CMD to choose another)."""
    if os.environ.get("MIC_CMD"):
        return os.environ["MIC_CMD"].split()
    if shutil.which("parecord"):
        return ["parecord", "--raw", "--format=s16le", "--rate=%d" % RATE, "--channels=1", "--latency-msec=50"] + (["--device=" + device] if device else [])
    return ["arecord", "-q", "-f", "S16_LE", "-r", str(RATE), "-c", "1", "-t", "raw"]


SINK = None                                       # the echo canceller's speaker input ("pi-ai-speaker"), when there is one


def play_cmd(path):
    if os.environ.get("PLAY_CMD"):
        return os.environ["PLAY_CMD"].split() + [path]
    # (through the echo canceller when there is one; it passes the sound on to your normal speaker, a paired Bluetooth one)
    if shutil.which("pw-play"):
        return ["pw-play"] + (["--target", SINK] if SINK else []) + [path]
    if shutil.which("paplay"):
        return ["paplay"] + (["--device=" + SINK] if SINK else []) + [path]
    return ["aplay", "-q", path]


def sound_out():
    """(what's connected, where the sound goes) and reconnects a paired Bluetooth speaker if it dropped. (On Akshaj's Pi the
    answers were made and "played", but nothing came out: the setup restarts the sound system, which disconnects Bluetooth,
    and many speakers also switch themselves off when they're quiet.)"""
    if os.environ.get("PLAY_CMD") or not shutil.which("pactl"):
        return True, "test speaker"
    run = lambda *c: subprocess.run(list(c), capture_output=True, text=True, timeout=20).stdout
    sinks = [l.split("\t")[1] for l in run("pactl", "list", "short", "sinks").splitlines() if "\t" in l]
    real = [x for x in sinks if not x.startswith("pi-ai")]
    bt = [x for x in real if x.startswith("bluez")]
    if not bt and shutil.which("bluetoothctl"):
        paired = [l.split()[1] for l in run("bluetoothctl", "devices", "Paired").splitlines() if l.startswith("Device ")]
        for mac in paired:
            log("🔈 the Bluetooth speaker isn't connected: reconnecting %s…" % mac)
            try:
                run("bluetoothctl", "connect", mac)
            except subprocess.TimeoutExpired:
                pass
        if paired:
            time.sleep(3)
            sinks = [l.split("\t")[1] for l in run("pactl", "list", "short", "sinks").splitlines() if "\t" in l]
            real = [x for x in sinks if not x.startswith("pi-ai")]
            bt = [x for x in real if x.startswith("bluez")]
            if bt:
                run("pactl", "set-default-sink", bt[0])            # (your speaker is where the sound goes)
    return bool(bt), (bt or real or ["nothing"])[0]


def level(chunk):
    """How loud a 50 ms chunk is, leaving out low rumble (fans, hum): voices are mostly higher-pitched. (Each sample minus 0.95
    of the one before is a simple filter that keeps the high sounds and drops the low ones.)"""
    import numpy as np
    a = np.frombuffer(chunk[: len(chunk) // 2 * 2], np.int16).astype(np.float32) / 32768.0
    if len(a) < 2:
        return 0.0
    d = a[1:] - 0.95 * a[:-1]
    return float(np.sqrt((d * d).mean()))


def wav_bytes(pcm, rate=RATE):
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    return b.getvalue()


def tone(freq=880, ms=120, vol=0.25):
    n = int(RATE * ms / 1000)
    return wav_bytes(b"".join(struct.pack("<h", int(vol * 32767 * math.sin(2 * math.pi * freq * i / RATE) * min(1, i / 200, (n - i) / 200))) for i in range(n)))


def for_speaking(text):
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    for sym, word in (("×", " times "), ("÷", " divided by "), (" = ", " equals "), ("≈", " about "), ("√", " the square root of "),
                      ("°C", " degrees Celsius"), ("°F", " degrees Fahrenheit"), ("°", " degrees"), ("%", " percent"), ("^2", " squared")):
        text = text.replace(sym, word)                  # (math reads as words: the voice skipped "×")
    text = re.sub(r"(\d) \* (\d)", r"\1 times \2", text)
    text = re.sub(r"(\d) - (\d)", r"\1 minus \2", text)
    text = re.sub(r"(\d) \+ (\d)", r"\1 plus \2", text)
    text = re.sub(r"[*_#>`|~]|🛟|⚠️|📴|❓|🙋", " ", text)
    return " ".join(text.split())


class Mic(threading.Thread):
    """Reads the microphone ALL the time, into a queue. (Before, nothing read it while it was writing down what you said or
    waiting for the AI: the sound backed up, the oldest was lost, and then it was listening to sound from seconds ago.)"""

    def __init__(self, device=None, channel=None):
        super().__init__(daemon=True)
        cmd = mic_cmd(device)
        # (one channel of a stereo mic: on some USB mics the two are opposite, and mixed together they cancel the voice)
        self.pick = {"left": 0, "right": 1}.get(channel) if "--channels=1" in cmd else None
        if self.pick is not None:
            cmd = [("--channels=2" if c == "--channels=1" else c) for c in cmd]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.q = queue.Queue(maxsize=600)              # (30 s at most)
        self.start()

    def run(self):
        import numpy as np
        while True:
            c = self.proc.stdout.read(CHUNK * (4 if self.pick is not None else 2))
            if not c:
                self.q.put(None)
                return
            if self.pick is not None:
                c = np.frombuffer(c[: len(c) // 4 * 4], np.int16).reshape(-1, 2)[:, self.pick].copy().tobytes()
            try:
                self.q.put_nowait(c)
            except queue.Full:
                self.q.get_nowait(); self.q.put_nowait(c)

    def read(self):
        c = self.q.get()
        if c is None:
            raise RuntimeError("the microphone stopped (is the USB mic plugged in?)")
        return c

    def flush(self):
        while True:
            try:
                if self.q.get_nowait() is None:
                    raise RuntimeError("the microphone stopped (is the USB mic plugged in?)")
            except queue.Empty:
                return


class Speaker:
    def __init__(self, cfg):
        self.cfg = cfg
        from faster_whisper import WhisperModel                    # loaded once (a few seconds), not for every question
        d = os.path.join(VOICE, "whisper-base.en")
        threads = max(1, (os.cpu_count() or 4) - 1)
        self.stt = WhisperModel(d if os.path.isdir(d) else "base.en", device="cpu", compute_type="int8",
                                cpu_threads=threads, download_root=VOICE)
        # 🎯 a bigger, more accurate model writes down the QUESTION once it's heard "Hey Pi". Tested on real recorded speech made
        # to sound like a USB mic across a room: base.en got 34% of the words wrong, small.en 22.5% (and 4% instead of 9% up close)
        self.stt_q = None
        name = cfg.get("question_model", "small.en")
        if name and name != "base.en":
            try:
                folder = os.path.join(VOICE, "whisper-" + name)          # (downloaded by hand with wget: see docs/17)
                src = folder if os.path.isfile(os.path.join(folder, "model.bin")) else name
                self.stt_q = WhisperModel(src, device="cpu", compute_type="int8", cpu_threads=threads, download_root=VOICE)
            except Exception as e:
                log("ℹ️  couldn't load the %s model (%s): using base.en for questions too" % (name, str(e)[:80]))
        try:
            from piper_tts import PiperVoice
        except ImportError:
            from piper import PiperVoice
        self.tts = PiperVoice.load(os.path.join(VOICE, "en_US-lessac-medium.onnx"))
        self.url, self.key = cfg.get("url", "http://127.0.0.1:8100").rstrip("/"), cfg["key"]
        self.history = []                                           # (one conversation, so follow-ups work)
        # "listen_through": "usb_mic" in speaker.json listens to the USB mic directly, not through the echo canceller (whose
        # noise cleaning can muddy a voice: python3 speaker.py --test-mic compares the two). Talking over it is off then.
        self.direct = (cfg.get("listen_through") == "usb_mic" or cfg.get("mic_channel") in ("left", "right")) and not os.environ.get("MIC_CMD")
        device = usb_mic() if self.direct else None
        if self.direct:
            log("🎙️  listening to the USB mic directly: %s" % device)
        self.mic = Mic(device, cfg.get("mic_channel"))
        self.idle = collections.deque(maxlen=100)                   # the room's last 5 s (while not recording), to keep up with its noise
        self.th = MIN_TH
        self.heard_over = []
        self.sure = 0.0
        self.where = "Pi"
        self.pc, self.pc_bad_until = (None, 0), 0
        if cfg.get("pc_helper", "auto") == "auto" and not os.environ.get("PLAY_CMD"):
            threading.Thread(target=self.listen_for_pc, daemon=True).start()
        self.echo, self.echo_boost, self.answer_t0 = [], 1.0, time.time()
        self.last_sound = time.time()
        # ✋ talking over it only works with echo cancelling: without it, it hears its own voice and stops itself
        if os.environ.get("PLAY_CMD"):
            echo = True                                             # (a test speaker)
        elif shutil.which("pactl"):
            echo = b"pi-ai-mic" in subprocess.run(["pactl", "list", "short", "sources"], capture_output=True).stdout
        else:
            echo = False
        self.can_interrupt = self.cfg.get("interrupt", True) and echo and not self.direct
        if self.cfg.get("interrupt", True) and not echo:
            log("ℹ️  echo cancelling isn't on, so talking over it is off (it would hear itself and stop)")

    def room(self, lv):
        """Keeps the "someone's talking" level above the room's noise. Every sound counts here, not only ones already under the
        level: before, only those did, so the level could never go up. With a fan on, the noise counted as talking, recordings
        didn't end (15 s of fan), and a short "Hey Pi" got lost in them."""
        self.idle.append(lv)
        if len(self.idle) % 10 == 0 or len(self.idle) < 20:
            q = sorted(self.idle)
            # (the middle of the room's loudness: a short word can't move it. A first try also used the loud moments, and the
            #  "Pi" in "Hey Pi" pushed the level up while it was being said, so "Pi" stopped counting as talking)
            self.th = max(MIN_TH, q[len(q) // 2] * 3)

    def calibrate(self):
        for _ in range(20):                                         # 1 second of the room
            self.room(level(self.mic.read()))
        log("listening above %.4f (it keeps adjusting to the room's noise)" % self.th)

    def listen(self, max_s=15, wait_s=None, already=None):
        """Waits for speech, then records until 0.8 s of quiet. (pcm, True) or (b"", False) if nobody spoke within wait_s.
        already: sound you'd started saying before (talking over an answer), so the start of your question isn't lost."""
        pre, rec, recent, quiet, t0, spoke, levels = [], list(already or []), [], 0, time.time(), bool(already), []
        while True:
            c = self.mic.read()
            lv = level(c)
            if not spoke:
                pre = (pre + [c])[-20:]                            # 1 s before you started, so a soft "Hey" isn't cut off
                recent = (recent + [lv > self.th])[-4:]
                self.room(lv)
                if sum(recent) >= 3:                               # (3 of 4 loud moments: "Pi" is short)
                    spoke, rec = True, pre[:]
                    if self.cfg.get("pause_practice", True):
                        self.hold(30)                              # (someone's talking: let Whisper have the processor)
                elif wait_s and time.time() - t0 > wait_s:
                    return b"", False
                else:
                    self.keep_awake()
            else:
                rec.append(c)
                levels.append(lv)
                # quiet = under the level, OR close to the quietest part of this recording: if a fan or the TV started, the
                # level was set before it and the noise counted as talking, so recordings ran the full 15 s (and "Hey Pi" in
                # them was missed). The quietest moments of a recording are the room's noise: speech is clearly louder.
                floor = sorted(levels)[len(levels) // 10] if len(levels) >= 20 else 0
                quiet = quiet + 1 if lv < max(self.th, floor * 2) else 0
                if quiet >= 16 or len(rec) * CHUNK / RATE > max_s:
                    self.last_levels = levels
                    return b"".join(rec), True

    def write_down(self, pcm, wake_hint=True, accurate=False, starts_with=None):
        """The words, and how sure Whisper was (self.sure: its lowest average log-probability; near 0 is sure).
        starts_with: words we already know it starts with ("Hey Pi,"): the model only has to work out the rest."""
        import numpy as np
        audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0
        rms = float(np.sqrt((audio ** 2).mean())) if len(audio) else 0.0
        if rms > 0:                                                # (the same loudness every time: a far-away voice is quiet)
            audio = np.clip(audio * (0.08 / max(rms, 1e-4)), -1, 1).astype(np.float32)
        self.where = "Pi"
        if accurate:
            got = self.ask_pc(pcm, starts_with, HINT if wake_hint else None)
            if got is not None:
                return got
        model = self.stt_q if accurate and self.stt_q else self.stt
        # (no vad_filter: it could throw away a softly spoken "Hey Pi"; the loudness check already found the speech.
        #  The "Hey Pi" hint helps hear "Pi", but made the rest a little less accurate: so it's only used to listen for "Hey Pi")
        segs, _ = model.transcribe(audio, language="en", beam_size=1, vad_filter=False, without_timestamps=True,
                                   condition_on_previous_text=False, initial_prompt=HINT if wake_hint else None, prefix=starts_with)
        segs = list(segs)
        self.sure = min((s.avg_logprob for s in segs), default=-9.0)
        return " ".join(s.text.strip() for s in segs).strip()

    def is_echo(self, chunks, spoken):
        """Is what the mic heard while it spoke just its own voice? It writes down the last 1.5 s and compares the words with
        what it's saying. (A Bluetooth speaker plays a fraction of a second late, and the echo cancelling can't fully remove
        it: on Akshaj's Pi it interrupted itself and then answered its own words, "I'm pretty well.")"""
        heard = self.write_down(b"".join(chunks), wake_hint=False).lower()
        words = re.findall(r"[a-z']+", heard)
        if not words:
            return True                                            # (no words at all: not a person talking)
        said = set(re.findall(r"[a-z']+", spoken.lower()))
        # (words it ISN'T saying: short words like "what", "is", "the" are in its answers too, so counting the words that
        #  matched said "62% its own words" for "sun emits all colors. what is the cat?", half echo, half you)
        new = [w for w in words if w not in said and w not in ("um", "uh", "oh", "ah", "hmm")]
        if DEBUG:
            log("   (heard %r while speaking: %d new words)" % (heard[:60], len(new)))
        return not (len(new) >= 2 and len(new) >= len(words) / 4)

    def play(self, wav, interrupt=False, spoken=""):
        """Plays a WAV; returns True if you talked over it (and it stopped). spoken: the words it's saying (to tell its own
        echo from you)."""
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            f.write(wav)
            path = f.name
        cut = False
        try:
            self.mic.flush()
            player = subprocess.Popen(play_cmd(path), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            t0, recent = time.time(), []
            self.heard_over = collections.deque(maxlen=40)          # (the last 2 s: the start of what you said over it)
            while player.poll() is None:
                c = self.mic.read()                                # (keeps reading the mic while it speaks)
                self.heard_over.append(c)
                lv = level(c)
                if not (interrupt and self.can_interrupt):
                    continue
                self.echo.append(lv)                               # how loud its own voice is in the mic, over the whole answer
                # (not just the first 0.6 s, as before: a Bluetooth speaker is still silent then, so the echo measured as nothing)
                if time.time() - self.answer_t0 < 1.5 or len(self.echo) < 30:
                    continue
                e = sorted(self.echo)
                # (1.5x its own echo: lower than before, because the words are checked too, so its own voice can't stop it)
                need = max(self.th * 3, e[len(e) // 2] * 1.5 * self.echo_boost)
                recent = (recent + [lv > need])[-16:]
                if len(recent) == 16 and sum(recent) >= 11:        # clearly louder than its own voice for most of 0.8 s
                    for _ in range(14):                            # (0.7 s more, so more of what you're saying is in it)
                        self.heard_over.append(self.mic.read())
                    if self.is_echo(list(self.heard_over), spoken):
                        log("   (it heard itself, not you: kept talking)")
                        self.echo_boost *= 1.5                     # (its echo is louder than it thought: you need to be louder)
                        recent = []
                        continue
                    player.terminate()
                    cut = True
                    log("✋ interrupted")
                    break
        finally:
            self.last_sound = time.time()
            os.unlink(path)
        if not cut:
            time.sleep(0.5)                                        # (a Bluetooth speaker is still playing the last word)
            self.mic.flush()
        return cut

    def play_now(self, wav):
        """Plays without waiting (the beep), so your question goes to the AI at the same time."""
        def run():
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                f.write(wav)
            try:
                subprocess.run(play_cmd(f.name), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10)
            finally:
                os.unlink(f.name)
        self.last_sound = time.time()
        threading.Thread(target=run, daemon=True).start()

    def speech(self, text):
        b = io.BytesIO()
        with wave.open(b, "wb") as w:
            self.tts.synthesize_wav(text, w)
        return b.getvalue()

    def ask(self, question, on_sentence, stop):
        """Asks Pi AI with "stream": true and hands over each sentence as soon as it's written."""
        self.history.append({"role": "user", "content": question})
        body = {"messages": self.history[-12:], "system": SPOKEN, "max_tokens": 220, "stream": True}
        req = urllib.request.Request(self.url + "/v1/messages", json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "x-api-key": self.key})
        full, buf = "", ""
        with urllib.request.urlopen(req, timeout=300) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                d = json.loads(line[5:])
                if d.get("type") == "error":
                    raise RuntimeError(d.get("error", {}).get("message", "error"))
                if d.get("type") == "content_block_delta":
                    t = d.get("delta", {}).get("text", "")
                    full += t
                    buf += t
                    while True:
                        m = re.search(r"^(.{12,}?[.!?])\s+", buf, re.S)  # (a whole sentence: speak it while the rest is written)
                        if not m:
                            break
                        on_sentence(m.group(1))
                        buf = buf[m.end():]
                if stop.is_set():
                    break
        if buf.strip() and not stop.is_set():
            on_sentence(buf)
        self.history.append({"role": "assistant", "content": full.strip() or "(no answer)"})
        return full

    def answer(self, question):
        """Speaks the answer a sentence at a time. Returns True if you talked over it."""
        if time.time() - getattr(self, "last_out_check", 0) > 60:
            self.last_out_check = time.time()
            ok, where = sound_out()
            if not ok and where != "test speaker":
                log("⚠️  no Bluetooth speaker connected: this answer goes to %s" % where)
        sentences, stop, t0 = queue.Queue(), threading.Event(), time.time()
        self.echo, self.echo_boost, self.answer_t0 = [], 1.0, None

        def fetch():
            try:
                self.ask(question, sentences.put, stop)
            except Exception as e:
                log("⚠️  Pi AI:", str(e)[:150])
                if self.history and self.history[-1]["role"] == "user":
                    self.history.pop()
                sentences.put("Sorry, I couldn't reach Pi AI just now.")
            finally:
                sentences.put(None)
        threading.Thread(target=fetch, daemon=True).start()
        first, said = True, []
        while True:
            s = sentences.get()
            if s is None:
                break
            text = for_speaking(s)
            if not text:
                continue
            wav = self.speech(text)
            if first:
                log("🗣️  first words %.1f s after the question" % (time.time() - t0))
                first = False
            said.append(text)
            if self.answer_t0 is None:
                self.answer_t0 = time.time()
            if self.play(wav, interrupt=True, spoken=" ".join(said)):
                stop.set()
                return True
        log("💬", " ".join(said)[:150])
        return False

    def listen_for_pc(self):
        """🖥️ Listens for the PC helper (pc_helper.py) announcing itself on the home network, every 20 s."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", 8151))
        except OSError as e:
            log("ℹ️  can't listen for a PC helper:", e)
            return
        while True:
            try:
                data, addr = s.recvfrom(256)
            except OSError:
                time.sleep(5)
                continue
            parts = data.decode("utf-8", "replace").split()
            if len(parts) >= 2 and parts[0] == "PI-AI-HELPER" and parts[1].isdigit():
                url = "http://%s:%s" % (addr[0], parts[1])
                if url != self.pc[0]:
                    log("🖥️  found the PC helper at %s (%s): it will write the questions down" % (url, " ".join(parts[2:3])))
                self.pc = (url, time.time())

    def ask_pc(self, pcm, prefix, hint):
        """The question written down on the PC (text), or None to do it on the Pi: no helper, or it didn't answer in time."""
        setting = self.cfg.get("pc_helper", "auto")
        if setting == "off":
            return None
        url, seen = (setting, time.time()) if setting.startswith("http") else self.pc
        if not url or time.time() - seen > 70 or time.time() < self.pc_bad_until:
            return None
        q = urllib.parse.urlencode({k: v for k, v in (("prefix", prefix), ("hint", hint)) if v})
        try:
            req = urllib.request.Request(url + "/transcribe" + ("?" + q if q else ""), pcm, {"Content-Type": "application/octet-stream"})
            out = json.load(urllib.request.urlopen(req, timeout=10))
        except Exception as e:
            log("🖥️  the PC helper didn't answer (%s): writing it down on the Pi for the next minute" % str(e)[:60])
            self.pc_bad_until = time.time() + 60
            return None
        self.sure, self.where = float(out.get("sure", -9.0)), "PC"
        return str(out.get("text", "")).strip()

    def hold(self, seconds=30):
        """Pauses Pi AI's self-training practice: it runs the AI model nonstop, and on Akshaj's Pi that made writing a question
        down take 9 s instead of about 1. (The chat already pauses it the same way.) Sent at most every 10 s, in the background."""
        if time.time() - getattr(self, "last_hold", 0) < 10 and seconds <= 30:
            return
        self.last_hold = time.time()

        def send():
            try:
                req = urllib.request.Request(self.url + "/v1/pi_ai/hold", json.dumps({"seconds": seconds}).encode(),
                                             {"Content-Type": "application/json", "x-api-key": self.key})
                urllib.request.urlopen(req, timeout=5).read()
            except Exception:
                pass                                               # (an older Pi AI without it: carry on)
        threading.Thread(target=send, daemon=True).start()

    def keep_awake(self):
        """Many Bluetooth speakers switch off after a few minutes of silence (and then cut off the first word): a quiet
        moment of silence every 4 minutes keeps them on."""
        if self.cfg.get("keep_awake", True) and time.time() - self.last_sound > 240:
            # (a very quiet hiss, too quiet to hear: many speakers switch off when they detect no sound at all, even if
            #  something is "playing" pure silence)
            import random
            self.play(wav_bytes(b"".join(struct.pack("<h", random.randint(-12, 12)) for _ in range(RATE))), interrupt=False)
            if time.time() - getattr(self, "last_out_check", 0) > 600:
                self.last_out_check = time.time()
                ok, where = sound_out()
                if not ok:
                    log("⚠️  no Bluetooth speaker connected: answers go to %s" % where)

    def gain(self, pcm, may_raise=True):
        """Turns the mic down when a recording clips, and up after 3 very quiet "Hey Pi" recordings in a row."""
        if self.cfg.get("auto_volume", True) is False:
            return
        what = loudness_check(pcm)
        if what == "clip":
            self.quiet_n = 0
            self.clip_n = getattr(self, "clip_n", 0) + 1
            cur = mic_volume()
            if self.clip_n >= 2 and cur and cur > 50:              # (2 in a row, and never below 50%: it went to 30%, too quiet)
                self.clip_n = 0
                v = mic_volume(max(50, cur - 10) - cur)
                log("🎚️  too loud for the mic twice (clipping): mic volume down to %d%%" % v)
        elif what == "quiet" and may_raise:
            self.clip_n = 0
            self.quiet_n = getattr(self, "quiet_n", 0) + 1
            if self.quiet_n >= 3:
                self.quiet_n = 0
                v = mic_volume(+10)
                if v:
                    log("🎚️  very quiet 3 times: mic volume up to %d%%" % v)
        else:
            self.quiet_n = 0
            self.clip_n = 0

    def hear_wake(self, pcm):
        """(question or None, what it heard). The quick model listens for "Hey Pi"; if what it heard was nearly that ("Hey.",
        "Pi.", "Hi pie", a few words), the careful model gets a second listen, with the same hint."""
        text = self.write_down(pcm)
        q = wake(text)
        if q is not None:
            return q, text, False
        words = [w.strip(",.!?;:'\"").lower() for w in text.split()]
        if words and set(words) <= LONE:                            # just "Pi." or "Pie!": the "Hey" was lost
            return "", text, False
        if self.stt_q and (len(words) <= 4 or any(w in NEAR for w in words[:3])):
            text2 = self.write_down(pcm, accurate=True)
            if self.sure < -0.45:                                   # (Whisper can imagine the hint's words in near-silence)
                return None, text, False
            q = wake(text2)
            if q is not None or (text2 and set(w.strip(",.!?;:'\"").lower() for w in text2.split()) <= LONE):
                return q or "", text2, True
        return None, text, False

    def question_after_beep(self, already=None):
        pcm, spoke = self.listen(wait_s=6, already=already)
        if not spoke:
            log("(no question after the beep)")
            self.sure = 0.0
            return ""
        text = self.write_down(pcm, wake_hint=False, accurate=True)
        self.sure += 0.10                                          # (see SURE)
        q = wake(text)                                             # (in case you said "Hey Pi" again)
        if q is None:
            q = re.sub(r"^(?:(?:hey|hi|okay|ok|um|uh)[\s,.!-]+)+", "", text, flags=re.I)   # ("Hey, hi, why is the sky blue?")
        return q

    def run(self):
        global SINK
        if not os.environ.get("PLAY_CMD") and shutil.which("pactl"):
            SINK = "pi-ai-speaker" if "pi-ai-speaker" in subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True).stdout else None
        ok, where = sound_out()
        log("🔈 answers play on: %s%s" % (where, " (through the echo canceller)" if SINK else ""))
        if not ok and where != "test speaker":
            log("⚠️  no Bluetooth speaker connected. Turn it on (it reconnects by itself, or run: bash setup-all.sh)")
        self.last_out_check = time.time()
        self.calibrate()
        log("👂 ready: say \"Hey Pi\"")
        while True:
            pcm, _ = self.listen()
            t = time.time()
            question, text, second = self.hear_wake(pcm)
            # (up only for "Hey Pi" recordings: quiet room sounds that weren't for it kept turning the mic up to 90%, and
            #  then Akshaj's voice clipped, so it went down again, over and over)
            self.gain(pcm, may_raise=question is not None)
            if question is None and not text.strip(" .,!?"):          # (no words at all: it was the room's noise, so learn it now)
                for lv in getattr(self, "last_levels", []):
                    self.room(lv)
            if question is None:
                words = text.lower().split()
                # (only when it sounded like "Hey Pi": everything else people say in the room is not written down. A first
                #  version also showed any short sentence, and Akshaj's log filled with what people in his room said)
                near = any(w.strip(",.!?") in NEAR - {"a", "ok", "okay", "bye", "buy", "high"} for w in words[:2])
                log("(ignored %.1f s of sound: no \"Hey Pi\"%s)" % (len(pcm) / 2 / RATE,
                    (": heard " + repr(text[:60])) if (DEBUG or near) and text else ""))     # (what it nearly heard, to see what it mishears)
                continue
            if second:
                log("   (heard on a second listen: %r)" % text[:60])
            self.play_now(tone())                                  # 🔔 heard you (while the question is written down properly)
            if self.cfg.get("pause_practice", True):
                self.hold(90)
            log("🎤 heard \"Hey Pi\" (%.1f s)" % (time.time() - t))
            sure = None
            if len(question) >= 3 and self.stt_q:
                t = time.time()
                # (it starts with "Hey Pi": the quick model heard that. Told so, the careful model got 12 of 12 right up close and
                #  6 of 12 across a room in a test; without it, it often misheard "Hey Pi" itself, as "Hey Polly" or "Take five")
                better = wake(self.write_down(pcm, wake_hint=False, accurate=True, starts_with="Hey Pi,"))
                if better and len(better) >= 3:
                    if DEBUG and better != question:
                        log("   (the quick model heard %r)" % question)
                    question, sure = better, self.sure
                log("   writing the question down carefully took %.1f s on the %s (sure-ness %.2f)" % (time.time() - t, self.where, self.sure))
            if len(question) < 3:
                question = self.question_after_beep()
                sure = self.sure
                if len(question) < 3:
                    continue
            if sure is not None and sure < SURE:                   # ❓ not sure what you said: ask, don't answer something else
                log("❓ not sure (%.2f): %r" % (sure, question))
                self.play(self.speech("Sorry, I didn't catch that. Could you say it again?"))
                again = self.question_after_beep()
                if len(again) < 3:
                    continue
                if self.sure < SURE:                               # (still not sure: say what it heard, so you know)
                    self.play(self.speech("I think you asked: " + for_speaking(again)))
                question = again
            log("❓", question)
            if self.answer(question):                              # ✋ you talked over it: listen right away
                q2 = self.question_after_beep(already=list(self.heard_over))
                if len(q2) >= 3:
                    log("❓", q2)
                    self.answer(q2)
            self.mic.flush()                                       # (don't listen to what was recorded while it spoke)


def test_sound():
    """python3 speaker.py --test-sound : where the sound goes, and says "Can you hear me?" there."""
    global SINK
    if shutil.which("pactl"):
        out = subprocess.run(["pactl", "list", "short", "sinks"], capture_output=True, text=True).stdout
        print("Speakers the Pi has:\n" + "".join("  " + l.split("\t")[1] + "\n" for l in out.splitlines() if "\t" in l))
        print("Default:", subprocess.run(["pactl", "get-default-sink"], capture_output=True, text=True).stdout.strip())
        SINK = "pi-ai-speaker" if "pi-ai-speaker" in out else None
    ok, where = sound_out()
    print("Bluetooth speaker connected:" , "yes, " + where if ok else "NO (answers would go to %s)" % where)
    try:
        from piper_tts import PiperVoice
    except ImportError:
        from piper import PiperVoice
    v = PiperVoice.load(os.path.join(VOICE, "en_US-lessac-medium.onnx"))
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        v.synthesize_wav("This is Pi AI. Can you hear me?", w)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        f.write(b.getvalue())
    plain = ["pw-play", f.name] if shutil.which("pw-play") else (["paplay", f.name] if shutil.which("paplay") else ["aplay", "-q", f.name])
    for name, cmd in (("through the echo canceller", play_cmd(f.name)), ("straight to the default speaker", plain)):
        print("Playing", name, "...")
        subprocess.run(cmd)
        if not SINK:
            break
        time.sleep(1)
    os.unlink(f.name)
    print("Did you hear \"Can you hear me?\" (once or twice)? If not, check the speaker is on and connected.")


def level_up(mics):
    """Sets the mic volume from your own voice: you say "Hey Pi, testing one two three", it measures how loud you are (the
    loudest 0.1%, ignoring single clicks) and sets the volume so your voice reaches about half of what the mic can take.
    (The Pi's volume % is a cube: 2x the % is 8x as loud.) Also checks the USB mic's two channels."""
    import numpy as np
    dev = usb_mic()
    if not dev or os.environ.get("MIC_CMD"):
        return
    for attempt in range(3):
        v = mic_volume()
        print("\nMic volume %d%%. At GO, say: \"Hey Pi, testing one two three\"" % v)
        time.sleep(1.5)
        print("   GO!")
        pr = subprocess.Popen(["parecord", "--raw", "--format=s16le", "--rate=%d" % RATE, "--channels=2", "--device=" + dev],
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        time.sleep(5)
        pr.terminate()
        st = np.frombuffer(pr.stdout.read()[: -4 or None], np.int16)
        st = st[: len(st) // 2 * 2].reshape(-1, 2).astype(np.float32)[int(RATE * 0.3):]   # (not the first 0.3 s: a start-up click)
        if len(st) < RATE:
            print("   (recorded nothing)")
            return
        left, right = st[:, 0], st[:, 1]
        if attempt == 0 and left.std() > 50 and right.std() > 50:
            c = float(np.corrcoef(left, right)[0, 1])
            print("   the mic's two channels: left %d, right %d, alike %.2f" % (np.percentile(np.abs(left), 99.9), np.percentile(np.abs(right), 99.9), c))
            if c < -0.3:
                print("   ⚠️  its two channels are opposite: mixed together they cancel your voice out. The speaker will use only the left one.")
                cfg_set("mic_channel", "left")                     # (and straight from the mic: the echo canceller mixes them too)
        mono = (left + right) / 2 if left.std() > 50 and right.std() > 50 else (left if left.std() >= right.std() else right)
        loud = float(np.percentile(np.abs(mono), 99.9)) / 32768
        clipped = loudness_check(mono.astype(np.int16).tobytes()) == "clip"
        if clipped:
            new = mic_volume(-20)
            print("   too loud (clipping): volume down to %d%%, once more" % new)
            continue
        if loud < 0.02:
            print("   I hardly heard you. Check the mic is pointing at you, then run this again.")
            return
        want = int(round(v * (0.5 / loud) ** (1 / 3)))           # (to reach about half of what the mic can take)
        new = mic_volume(max(25, min(90, want)) - v)
        print("   your voice reached %d%% of what the mic can take: volume set to %d%%" % (loud * 100, new))
        return


def cfg_set(key, value):
    try:
        with open(CONF) as f:
            cfg = json.load(f)
        cfg[key] = value
        with open(CONF, "w") as f:
            json.dump(cfg, f, indent=1)
    except (OSError, ValueError):
        pass


def test_mic():
    """python3 speaker.py --test-mic : read 5 sentences out loud. Each is recorded through the echo-cancelled microphone (what
    the speaker uses) AND straight from the USB microphone at the same time, written down with the accurate model, and scored:
    so you can see, on your own Pi, how many words each gets right, and whether the echo canceller muddies your voice."""
    import numpy as np
    from faster_whisper import WhisperModel
    sentences = ["Hey Pi, what's robotics?", "Hey Pi, how does an Arduino work?", "Hey Pi, why is the sky blue?",
                 "Hey Pi, what's the capital of France?", "Hey Pi, tell me a joke about robots."]
    mics = []
    if os.environ.get("MIC_CMD"):
        mics = [("test microphone", os.environ["MIC_CMD"].split())]
    elif shutil.which("parecord") and shutil.which("pactl"):
        names = [l.split("\t")[1] for l in subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True).stdout.splitlines() if "\t" in l]
        usb = [n for n in names if "usb" in n.lower() and "monitor" not in n and not re.search(r"webcam|cam|c9\d\d|brio", n, re.I)]
        rec = lambda dev: ["parecord", "--raw", "--format=s16le", "--rate=%d" % RATE, "--channels=1", "--device=" + dev]
        if "pi-ai-mic" in names:
            mics.append(("echo-cancelled mic (what the speaker uses)", rec("pi-ai-mic")))
        if usb:
            mics.append(("the USB mic directly (%s)" % usb[0][:40], rec(usb[0])))
    if not mics:
        mics = [("microphone", mic_cmd())]
    stopped = False
    if not os.environ.get("MIC_CMD") and subprocess.run(["systemctl", "--user", "is-active", "--quiet", "pi-ai-speaker"]).returncode == 0:
        subprocess.run(["systemctl", "--user", "stop", "pi-ai-speaker"])      # (so it doesn't answer while you read)
        stopped = True
    try:
        print("Loading the speech model...")
        folder = os.path.join(VOICE, "whisper-small.en")
        model = WhisperModel(folder if os.path.isfile(os.path.join(folder, "model.bin")) else "small.en", device="cpu",
                             compute_type="int8", cpu_threads=max(1, (os.cpu_count() or 4) - 1), download_root=VOICE)
        words = lambda t: re.findall(r"[a-z0-9']+", t.lower().replace("what is", "what's"))
        score = {m[0]: [0, 0] for m in mics}
        print("\nSit where you'd normally talk to it.")
        level_up(mics)
        print("\nNow read each sentence when it says GO. (Each recording is 6 seconds.)\n")
        for sent in sentences:
            print("Next:  \"%s\"" % sent)
            time.sleep(2)
            print("   GO!")
            procs = [subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) for _, cmd in mics]
            time.sleep(6)
            for pr in procs:
                pr.terminate()
            clipped = False
            for (name, _), pr in zip(mics, procs):
                pcm = pr.stdout.read()
                a = np.frombuffer(pcm[: len(pcm) // 2 * 2], np.int16).astype(np.float32) / 32768.0
                if not len(a):
                    print("   %-45s (recorded nothing)" % name)
                    continue
                peak, rms = float(np.abs(a).max()), float(np.sqrt((a ** 2).mean()))
                a = np.clip(a * (0.08 / max(rms, 1e-4)), -1, 1).astype(np.float32)
                segs, _ = model.transcribe(a, language="en", beam_size=1, vad_filter=False, without_timestamps=True,
                                           condition_on_previous_text=False, prefix="Hey Pi,")
                heard = " ".join(x.text.strip() for x in segs).strip()
                ref, hyp = words(sent), words(heard)
                right = sum(1 for w in ref if w in hyp)
                score[name][0] += right; score[name][1] += len(ref)
                lc = loudness_check(pcm)
                clipped = clipped or lc == "clip"
                note = " (very quiet: move closer)" if lc == "quiet" else (" (too loud: it's clipping)" if lc == "clip" else "")
                print("   %-45s heard %-42r %d/%d words%s" % (name, heard[:42], right, len(ref), note))
            print()                                                 # (the volume stays where your voice set it: turning it down
                                                                    #  after each "clip" went to 30% on Akshaj's Pi, too quiet)
        print("Words heard right:")
        for name, (r, n) in score.items():
            print("   %-45s %d of %d (%d%%)" % (name, r, n, 100 * r // max(n, 1)))
        v = mic_volume()
        if v:
            print("\nMic volume now: %d%% (saved; the speaker keeps adjusting it)" % v)
        print("\nSend a photo of this, so the speaker can be set up for your room.")
    finally:
        if stopped:
            subprocess.run(["systemctl", "--user", "start", "pi-ai-speaker"])


USAGE = """Pi AI smart speaker
  python3 speaker.py               run it (normally it runs by itself: systemctl --user status pi-ai-speaker)
  python3 speaker.py --test-sound  where the sound goes, and says "Can you hear me?"
  python3 speaker.py --test-mic    read 5 sentences: how many words it hears right
  python3 speaker.py --debug       run it here, showing everything it hears"""


def only_one():
    """Only one speaker at a time: two would both listen, both answer, and both change the mic volume. (Akshaj typed
    --test-sound- by mistake, which started a second speaker next to the one already running.)"""
    import fcntl
    path = os.path.expanduser("~/.config/pi-ai/speaker.lock")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("The speaker is already running (as the service, by itself). To run it here instead, stop that first:\n"
                 "  systemctl --user stop pi-ai-speaker\nand start it again afterwards:  systemctl --user start pi-ai-speaker")
    return f


def main():
    known = {"--test-sound", "--test-mic", "--debug"}
    odd = [a for a in sys.argv[1:] if a not in known]
    if odd:
        sys.exit("I don't know %s.\n\n%s" % (" ".join(odd), USAGE))
    if "--test-sound" in sys.argv:
        return test_sound()
    if "--test-mic" in sys.argv:
        return test_mic()
    lock = only_one()
    try:
        with open(CONF) as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        sys.exit("No settings yet: run  bash setup-all.sh  (it asks for an API key from Pi AI's Settings → API keys)")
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
