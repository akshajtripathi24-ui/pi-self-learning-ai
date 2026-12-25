"""🏠📷 The smart home and the Pi's camera (features 176, 177 and 271). Everything here is OFF until the Pi's owner turns it on.

  📷 "take a picture" / "what do you see?": a photo from a camera on THIS Pi (the Pi camera with rpicam-still, or a USB
     webcam with fswebcam or ffmpeg). The vision model says what's in it.
  🏠 "what does the smart-home camera see?": the same, with the camera of the Pi Smart Home project (its /api/camera/live).
  🔒 "is the door locked?", "is the alarm on?", "are the lights on?": read from the smart home's /api/state and answered
     by Python (no AI guessing). Only those fields are read: nothing else from the smart home (like its settings or its
     phone-alert topic) is ever passed to the AI or shown.

The smart home's address must be on your network, and its house password is kept on this Pi (data/smarthome.json,
readable only by Pi AI's user). It can only READ: it never locks, unlocks, arms or switches anything.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import urllib.request
from http.cookiejar import CookieJar

import mcpclient

ASK_DOOR = re.compile(r"\b(?:is|are|did\s+i\s+(?:lock|leave))\b.{0,30}\b(?:(?:front|back|my|our|the)\s+door|door|lock|alarm|security|lights?|floodlight)\b|"
                      r"\b(?:door|alarm|security|lights?)\s+(?:status|locked|unlocked|on|off|armed)\b", re.I)
ASK_HOME_CAM = re.compile(r"\b(?:smart[\s-]?home|home|house|door|front|security)\s+cam(?:era)?\b|\bwhat(?:'s|\s+is|\s+does)\b.{0,25}\bcam(?:era)?\s+see\b", re.I)
ASK_CAM = re.compile(r"^\s*(?:take\s+a\s+(?:picture|photo|snapshot)|what\s+(?:do|can)\s+you\s+see|look\s+(?:at\s+the\s+camera|around)|snapshot)\b", re.I)


class Home:
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        try:
            with open(path) as f:
                self.cfg = json.load(f)
        except (OSError, ValueError):
            self.cfg = {}
        self.cfg.setdefault("status", False)
        self.cfg.setdefault("camera", False)
        self.cfg.setdefault("local_camera", False)
        self.jar = None

    def _save(self):
        with open(self.path + ".tmp", "w") as f:
            json.dump(self.cfg, f)
        os.chmod(self.path + ".tmp", 0o600)
        os.replace(self.path + ".tmp", self.path)

    def public(self):
        c = self.cfg
        return {"url": c.get("url"), "has_password": bool(c.get("password")), "status": c["status"], "camera": c["camera"],
                "local_camera": c["local_camera"], "camera_tool": camera_tool()}

    def set(self, url=None, password=None, status=None, camera=None, local_camera=None):
        with self.lock:
            if url is not None:
                url = str(url).strip().rstrip("/")
                if url and not mcpclient.local_only(url + "/"):
                    raise ValueError("Only a smart home on your own network can be connected (like http://192.168.1.30:8070).")
                self.cfg["url"] = url or None
            if password:
                self.cfg["password"] = str(password)
            for k, v in (("status", status), ("camera", camera), ("local_camera", local_camera)):
                if v is not None:
                    self.cfg[k] = bool(v)
            self.jar = None
            self._save()
        if url or password:
            self.state()                                   # (check it really works)

    def _open(self, path, body=None, timeout=10):
        if not self.cfg.get("url"):
            raise ValueError("No smart home is connected (Settings → Smart home).")
        if self.jar is None:
            self.jar = CookieJar()
            op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
            req = urllib.request.Request(self.cfg["url"] + "/api/login", json.dumps({"password": self.cfg.get("password", "")}).encode(),
                                         {"Content-Type": "application/json"})
            try:
                op.open(req, timeout=timeout).read()
            except urllib.error.HTTPError as e:
                self.jar = None
                raise ValueError("The smart home didn't accept the house password." if e.code in (400, 401, 403) else "The smart home said %d." % e.code)
            self.op = op
        try:
            with self.op.open(self.cfg["url"] + path, timeout=timeout) as r:
                return r.read(), r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            if e.code == 401:                              # (signed out: sign in again once)
                self.jar = None
                return self._open(path, body, timeout)
            raise

    def state(self):
        """Only the safe fields."""
        raw, _ = self._open("/api/state")
        st = json.loads(raw)
        sec = st.get("security") or {}
        L = st.get("lights") or {}
        # (the Pi Smart Home's lights: the night light, the floodlight and the lamp; "color" and "brightness" are the lamp's settings)
        return {"door": st.get("door"), "alarm": sec.get("state"),
                "lights": {"night light": bool(L.get("night")), "floodlight": bool(L.get("flood")), "lamp": bool(L.get("lamp_on"))},
                "sensors": {k: v for k, v in (st.get("sensors") or {}).items() if k in ("temp", "humidity", "motion")},
                "test": bool(st.get("test"))}

    def camera_jpg(self):
        raw, kind = self._open("/api/camera/live")
        if not kind.startswith("image/"):
            raise ValueError("The smart home's camera isn't ready.")
        return raw


def say_state(st, q):
    """A plain answer from the state, by Python."""
    out = []
    low = q.lower()
    if re.search(r"door|lock", low) or not re.search(r"alarm|security|light", low):
        out.append("🔒 The door is **%s**." % (st["door"] or "unknown"))
    if re.search(r"alarm|security", low) or not re.search(r"door|lock|light", low):
        names = {"disarmed": "off (disarmed)", "armed": "on (armed)", "arming": "turning on (counting down)", "triggered": "GOING OFF", "entry": "counting down (someone came in)"}
        out.append("🚨 The alarm is **%s**." % names.get(st["alarm"], st["alarm"] or "unknown"))
    if re.search(r"light", low):
        on = [k for k, v in st["lights"].items() if v]
        out.append("💡 " + ("**On:** %s." % ", ".join(on) if on else "All the lights are **off**."))
    if re.search(r"temp|warm|cold|hot|humid", low) and st["sensors"].get("temp") is not None:
        out.append("🌡️ It's **%.1f °C** inside%s." % (st["sensors"]["temp"], (", %d%% humidity" % st["sensors"]["humidity"]) if st["sensors"].get("humidity") is not None else ""))
    if st.get("test"):
        out.append("*(The smart home is in test mode, with pretend parts.)*")
    return "\n".join(out)


def camera_tool():
    # (a USB webcam shows up as /dev/video0: fswebcam first then. rpicam-still is installed on every Pi but only
    # works with a Pi camera module)
    order = ("fswebcam", "rpicam-still", "libcamera-still") if os.path.exists("/dev/video0") else ("rpicam-still", "libcamera-still", "fswebcam")
    for exe in order:
        if shutil.which(exe):
            return exe
    if shutil.which("ffmpeg") and os.path.exists("/dev/video0"):
        return "ffmpeg"
    return None


def snapshot():
    """A JPEG from a camera on this Pi."""
    exe = camera_tool()
    if not exe:
        raise ValueError("No camera found on this Pi. Connect a Pi camera (or a USB webcam) and try again.")
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "snap.jpg")
        cmd = {"rpicam-still": ["rpicam-still", "-n", "-t", "800", "--width", "1280", "--height", "960", "-o", out],
               "libcamera-still": ["libcamera-still", "-n", "-t", "800", "--width", "1280", "--height", "960", "-o", out],
               # (a USB webcam like a Logitech C920: 1280x720 is one of its sizes, and the first frames are often dark while it
               #  adjusts to the light, so it skips 20 of them first)
               "fswebcam": ["fswebcam", "-q", "-S", "20", "-r", "1280x720", "--no-banner", out],
               "ffmpeg": ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "v4l2", "-i", "/dev/video0", "-frames:v", "1", out]}[exe]
        p = subprocess.run(cmd, capture_output=True, timeout=30)
        if p.returncode or not os.path.exists(out):
            raise ValueError("The camera didn't take a picture: %s" % (p.stderr.decode("utf-8", "replace").strip()[-150:] or "no picture"))
        with open(out, "rb") as f:
            return f.read()
