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
        if urlparse(self.path).path == "/health":
            return self.send(200, {"ok": STATE["model"] is not None, "model": MODEL, "done": STATE["done"]})
        self.send(404, {"error": "unknown"})

    def do_POST(self):
        if not home_network(self.client_address[0]):
            return self.send(403, {"error": "only for your home network"})
        u = urlparse(self.path)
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
