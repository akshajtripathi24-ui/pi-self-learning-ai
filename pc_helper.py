#!/usr/bin/env python3
"""🖥️ PC helper: your computer writes down the smart speaker's questions, about 3x faster than the Pi.

    python pc_helper.py                      (setup-pc-helper.ps1 installs it and starts it when you log in)
    python pc_helper.py --model medium.en    (a bigger model: on an i7-8700 it took 4.5 s a question instead of 1.6 s)

The Pi still listens for "Hey Pi" itself, so what people say in the room never leaves the Pi. Only the question after
"Hey Pi" is sent here, written down, and sent back; nothing is saved. Only computers on your home network can use it.

It tells the Pi where it is by announcing itself on your home network every 20 s (a UDP broadcast on port 8151, with no
secrets in it), so you don't type in any addresses, and it keeps working if the PC's address changes. If the PC is off or
asleep, the Pi writes the question down itself.
"""
import ipaddress
import json
import re
import os
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

PORT, ANNOUNCE_PORT = 8150, 8151
HERE = os.path.dirname(os.path.abspath(__file__))
MODEL = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "small.en"
LOCK = threading.Lock()
STATE = {"model": None, "done": 0}
TRAIN = {"state": "idle"}                     # 🧠 the nightly helper-brain training (pc_trainer.py), one at a time
TRAIN_DIR = os.path.join(HERE, "training")


def log(*a):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + " ".join(str(x) for x in a)
    print(line, flush=True)
    try:
        with open(os.path.join(HERE, "helper.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def home_network(ip):
    """Only computers on your home network (192.168.x.x, 10.x.x.x, 172.16-31.x.x) and this PC itself."""
    try:
        a = ipaddress.ip_address(ip)
        return a.is_private or a.is_loopback
    except ValueError:
        return False


def write_down(pcm, prefix=None, hint=None):
    import numpy as np
    audio = np.frombuffer(pcm[: len(pcm) // 2 * 2], np.int16).astype(np.float32) / 32768.0
    rms = float(np.sqrt((audio ** 2).mean())) if len(audio) else 0.0
    if rms > 0:
        audio = np.clip(audio * (0.08 / max(rms, 1e-4)), -1, 1).astype(np.float32)
    with LOCK:                                                     # (one at a time: they'd only slow each other down)
        segs, _ = STATE["model"].transcribe(audio, language="en", beam_size=1, vad_filter=False, without_timestamps=True,
                                            condition_on_previous_text=False, initial_prompt=hint or None, prefix=prefix or None)
        segs = list(segs)
    return " ".join(s.text.strip() for s in segs).strip(), min((s.avg_logprob for s in segs), default=-9.0)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not home_network(self.client_address[0]):
            return self.send(403, {"error": "only for your home network"})
        path = urlparse(self.path).path
        if path == "/health":
            return self.send(200, {"ok": STATE["model"] is not None, "model": MODEL, "done": STATE["done"], "can_train": can_train()})
        if path == "/train/status":
            return self.send(200, TRAIN)
        if path == "/train/result":                                 # the new helper brain (a GGUF file, about 530 MB)
            f = os.path.join(TRAIN_DIR, "helper-brain.gguf")
            if TRAIN.get("state") != "done" or not os.path.exists(f):
                return self.send(404, {"error": "no finished helper brain"})
            size, start = os.path.getsize(f), 0
            m = re.match(r"bytes=(\d+)-$", self.headers.get("Range") or "")
            if m and int(m.group(1)) < size:                        # (the Pi picks up where a stalled download stopped)
                start = int(m.group(1))
                self.send_response(206)
                self.send_header("Content-Range", "bytes %d-%d/%d" % (start, size - 1, size))
            else:
                self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(size - start))
            self.end_headers()
            with open(f, "rb") as fh:
                fh.seek(start)
                while True:
                    chunk = fh.read(1 << 20)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
            return
        self.send(404, {"error": "unknown"})

    def start_training(self):
        if TRAIN.get("state") in ("starting", "loading", "training", "saving"):
            return self.send(409, {"error": "already training", **TRAIN})
        if not can_train():
            return self.send(503, {"error": "the training tools aren't installed: run setup-pc-helper.ps1 again"})
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= 20_000_000:
            return self.send(400, {"error": "send the training set as JSON (up to 20 MB)"})
        try:
            data = json.loads(self.rfile.read(n))
            assert isinstance(data.get("facts"), list) and isinstance(data.get("real"), list)
        except (ValueError, AssertionError):
            return self.send(400, {"error": "bad training set"})
        start_training_job(data)
        log("🧠 training a helper brain for %s: %d facts, %d real sentences" % (self.client_address[0], len(data["facts"]), len(data["real"])))
        return self.send(200, {"started": True})

    def do_POST(self):
        if not home_network(self.client_address[0]):
            return self.send(403, {"error": "only for your home network"})
        u = urlparse(self.path)
        if u.path == "/train":
            return self.start_training()
        if u.path != "/transcribe":
            return self.send(404, {"error": "unknown"})
        if STATE["model"] is None:
            return self.send(503, {"error": "still loading the model"})
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= 16000 * 2 * 30:                            # (raw 16 kHz mono 16-bit sound, at most 30 s)
            return self.send(400, {"error": "send up to 30 s of 16 kHz mono 16-bit sound"})
        pcm = self.rfile.read(n)
        q = parse_qs(u.query)
        t = time.time()
        try:
            text, sure = write_down(pcm, (q.get("prefix") or [None])[0], (q.get("hint") or [None])[0])
        except Exception as e:
            log("⚠️ couldn't write it down:", e)
            return self.send(500, {"error": str(e)[:200]})
        STATE["done"] += 1
        took = time.time() - t
        log("wrote down a question for %s in %.1f s" % (self.client_address[0], took))   # (not what was said)
        self.send(200, {"text": text, "sure": sure, "seconds": round(took, 2), "model": MODEL})


def can_train():
    """Whether this PC has the training tools (setup-pc-helper.ps1 installs them)."""
    try:
        import importlib.util
        return all(importlib.util.find_spec(m) for m in ("torch", "transformers", "peft"))
    except Exception:
        return False


def start_training_job(data):
    os.makedirs(TRAIN_DIR, exist_ok=True)
    with open(os.path.join(TRAIN_DIR, "data.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)
    TRAIN.clear()
    TRAIN.update(state="starting", started=time.time(), version=data.get("version"))

    def run():
        import subprocess
        # (its own process: when it ends, all its memory is given back; and it uses only half the cores, so the PC stays usable)
        p = subprocess.Popen([sys.executable, os.path.join(HERE, "pc_trainer.py"), "train", os.path.join(TRAIN_DIR, "data.json"), TRAIN_DIR],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                             env=dict(os.environ, TRAIN_MINUTES=str(data.get("minutes", 180)), HF_HUB_DISABLE_PROGRESS_BARS="1",
                                      HF_HUB_DISABLE_SYMLINKS_WARNING="1", PYTHONWARNINGS="ignore"))
        for line in p.stdout:
            try:
                TRAIN.update(json.loads(line))
            except ValueError:
                pass
        err = p.stderr.read()
        if p.wait() != 0 or TRAIN.get("state") != "done":
            TRAIN.update(state="failed", error=(err or "it stopped")[-300:])
            log("🧠 training failed:", (err or "")[-200:])
        else:
            log("🧠 trained a helper brain: %s examples, %s s" % (TRAIN.get("examples"), TRAIN.get("seconds")))
        TRAIN["finished"] = time.time()
    threading.Thread(target=run, daemon=True).start()


def announce():
    """Tells the Pi where this PC is, every 20 s (no secrets in it)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    msg = ("PI-AI-HELPER %d %s" % (PORT, MODEL)).encode()
    while True:
        if STATE["model"] is not None:
            try:
                s.sendto(msg, ("255.255.255.255", ANNOUNCE_PORT))
            except OSError:
                pass
        time.sleep(20)


def main():
    threading.Thread(target=announce, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log("loading %s..." % MODEL)
    from faster_whisper import WhisperModel
    STATE["model"] = WhisperModel(MODEL, device="cpu", compute_type="int8", cpu_threads=max(1, min(6, (os.cpu_count() or 4) // 2)),
                                  download_root=os.path.join(HERE, "models"))
    log("ready: the Pi's smart speaker can send its questions here (port %d)" % PORT)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
