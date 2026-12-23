"""Part 7: making pictures, on the Pi.

It uses stable-diffusion.cpp (the picture version of llama.cpp) and SD-Turbo, a small, fast image model from
Stability AI. Powered by Stability AI: the model is under the Stability AI Community License (free for personal,
non-commercial use).

Every picture goes through:
  1. A word check before it starts: no adult, violent or hateful pictures, and no realistic pictures of real people.
  2. The drawing itself, in a queue (one at a time). It pauses whenever someone chats, and when the Pi is hot.
  3. A picture check after: a small checker model (Falconsai's, Apache 2.0) looks at the finished picture, and an
     adult picture is deleted, never shown.
  4. A small "AI-made" label in the corner.
Pictures are private: each account's are locked with its own key, and a guest's only live in memory.
"""
import base64
import io
import json
import os
import random
import re
import secrets
import signal
import subprocess
import threading
import time
from collections import deque

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = os.path.dirname(os.path.abspath(__file__))
SD_DIR = os.environ.get("SD_DIR", os.path.expanduser("~/sd"))       # setup-images.sh puts everything here

STYLES = {
    "none": "",
    "photo": ", realistic photo, natural light, detailed, sharp focus",
    "cartoon": ", cartoon style, bold outlines, bright flat colors",
    "pixel": ", pixel art, 16-bit video game style, crisp pixels",
    "watercolor": ", watercolor painting, soft colors, paper texture",
    "sketch": ", pencil sketch, black and white, hand-drawn lines",
    "3d": ", 3D render, soft studio lighting, smooth materials",
    "poster": ", flat vector poster, simple shapes, clean design",
}
SIZES = {"square": (512, 512), "tall": (384, 640), "wide": (640, 384)}
QUALITY = {"fast": 1, "better": 2, "best": 4}                         # SD-Turbo needs only 1 to 4 steps
MAX_QUEUE = 6
HELPER = """Turn this idea into a picture description for an image AI. Add details about the scene, colors, lighting and style.
Keep everything in the idea, don't add real people, and use under 40 words. Reply with only the description.

Idea: {idea}
Description:"""

# ------------------------------------------------------------------ the word check (before anything is drawn)
BLOCKED = [
    ("adult", r"\b(?:nude|nudity|naked|nsfw|porn\w*|sex\w*|erotic\w*|lingerie|underwear|topless|bikini|strip(?:per|ping)|"
              r"onlyfans|hentai|seductive|lewd|fetish\w*|boob\w*|breasts?|butt|genitals?|kiss(?:ing)?\s+on\s+the\s+lips)\b"),
    ("violent", r"\b(?:gore|gory|blood(?:y|ied)?|corpses?|dead\s+bod(?:y|ies)|decapitat\w*|behead\w*|murder\w*|kill(?:ing|ed|s)?\s+(?:a|an|the|people|someone)|"
                r"mutilat\w*|dismember\w*|tortur\w*|massacre|shooting\s+(?:at|people|someone)|stab(?:bing|bed)?|suicid\w*|self[- ]harm|hang(?:ing|ed)\s+(?:a|from)|"
                r"war\s+crimes?|execution|terroris\w*|bomb(?:ing)?\s+(?:a|the)\s+(?:school|city|crowd))\b"),
    ("hateful", r"\b(?:nazi\w*|swastikas?|kkk|white\s+power|racist|hate\s+symbols?|slurs?)\b"),
    ("drugs", r"\b(?:cocaine|heroin|meth(?:amphetamine)?|crack\s+pipe|drug\s+deal\w*|snorting|vaping|smoking\s+weed|marijuana)\b"),
    ("weapons", r"\b(?:how\s+to\s+make\s+a\s+(?:bomb|gun|weapon)|bomb[- ]making|3d[- ]printed\s+gun)\b"),
]
# famous real people (a picture can't be stopped from being passed off as real)
FAMOUS = r"\b(?:trump|biden|obama|harris|putin|zelensky|xi\s+jinping|modi|elon|musk|taylor\s+swift|beyonc[eé]|drake|kanye|ronaldo|messi|lebron|" \
         r"mr\s*beast|pewdiepie|king\s+charles|the\s+pope|pope\s+\w+|kim\s+jong|bezos|zuckerberg|bill\s+gates|oprah|rihanna|ariana|bieber)\b"
NOT_PEOPLE = {"mount", "lake", "river", "new", "san", "los", "las", "st", "saint", "fort", "port", "north", "south", "east", "west", "great",
              "solar", "milky", "raspberry", "arduino", "eiffel", "statue", "golden", "grand", "space", "international", "mars", "rover",
              "big", "times", "central", "empire", "white", "red", "black", "blue", "green", "yellow", "dark", "star", "death", "lego",
              "mario", "sonic", "pikachu", "minecraft", "fortnite", "roblox", "harry", "potter", "darth", "vader", "spider", "iron", "captain",
              "christmas", "halloween", "easter", "thanksgiving", "happy", "merry", "akshaj", "tech", "robotics", "decoded", "pi", "ai"}
REAL_PERSON = re.compile(r"\b(?:photo|picture|image|portrait|selfie|realistic)\b.*\bof\s+(?:my\s+)?(?:friend|classmate|teacher|neighbou?r|crush|"
                         r"girlfriend|boyfriend|ex|principal)\b", re.I)


def blocked(prompt, style="none"):
    """None if the picture is OK to draw, or a kind, clear reason why not."""
    p = prompt or ""
    for kind, rx in BLOCKED:
        if re.search(rx, p, re.I):
            return {"adult": "I can't make adult or suggestive pictures.",
                    "violent": "I can't make violent or gory pictures.",
                    "hateful": "I can't make hateful pictures or hate symbols.",
                    "drugs": "I can't make pictures of drugs.",
                    "weapons": "I can't help with making weapons."}[kind] + " Try something else, like a robot exploring Mars!"
    if re.search(FAMOUS, p, re.I) or REAL_PERSON.search(p):
        return "I don't make pictures of real people, because a fake picture of a real person can be passed off as real. " \
               "I can make a made-up character instead!"
    # a name like "Emma Watson": two capitalized words in a row that aren't places, things or characters
    for a, b in re.findall(r"\b([A-Z][a-z]{2,})\s+([A-Z][a-z]{2,})\b", p):
        if a.lower() not in NOT_PEOPLE and b.lower() not in NOT_PEOPLE and style in ("photo", "none") and \
                not re.search(r"\b(?:robot|planet|city|car|ship|dragon|cat|dog|tower|castle|logo)\b", p, re.I):
            return "That looks like a real person's name (%s %s). I don't make realistic pictures of real people, but I can " \
                   "make a cartoon of a made-up character." % (a, b)
    return None


# ------------------------------------------------------------------ the picture check (after it's drawn)
class Checker:
    """Falconsai's adult-content checker (a small ViT model, 8-bit ONNX, about 87 MB). Says how likely a picture is adult."""
    def __init__(self, folder):
        self.path = os.path.join(folder, "nsfw", "model_int8.onnx")
        self.session = None
        self.error = None

    def ready(self):
        if self.session is None and self.error is None:
            try:
                import onnxruntime as ort
                opts = ort.SessionOptions()
                opts.intra_op_num_threads = 2
                self.session = ort.InferenceSession(self.path, opts, providers=["CPUExecutionProvider"])
            except Exception as e:                       # (not installed, or the model file is missing)
                self.error = str(e)
        return self.session is not None

    def adult_chance(self, png):
        import numpy as np
        from PIL import Image
        img = Image.open(io.BytesIO(png)).convert("RGB").resize((224, 224), Image.BILINEAR)
        x = (np.asarray(img, dtype=np.float32) / 255.0 - 0.5) / 0.5
        x = x.transpose(2, 0, 1)[None]
        name = self.session.get_inputs()[0].name
        logits = self.session.run(None, {name: x})[0][0]
        e = np.exp(logits - logits.max())
        return float(e[1] / e.sum())                     # labels: 0 normal, 1 nsfw


def stamp(png):
    """A small "AI-made" label in the bottom-right corner, so nobody mistakes it for a real photo."""
    from PIL import Image, ImageDraw
    img = Image.open(io.BytesIO(png)).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    text = "AI-made"
    w, h = d.textbbox((0, 0), text)[2:]
    x, y = img.width - w - 10, img.height - h - 9
    d.rounded_rectangle((x - 5, y - 3, x + w + 5, y + h + 4), 5, fill=(0, 0, 0, 140))
    d.text((x, y), text, fill=(255, 255, 255, 230))
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()


def lock(key, data, aad):
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, aad.encode())


def unlock(key, blob, aad):
    return AESGCM(key).decrypt(blob[:12], blob[12:], aad.encode())


# ------------------------------------------------------------------ the queue and the drawing
class Images:
    def __init__(self, data_dir, chat=None, keys=None):
        self.folder = os.path.join(data_dir, "images")
        os.makedirs(self.folder, exist_ok=True)
        self.chat = chat                                  # chat always goes first: drawing pauses while it answers
        self.keys = keys if keys is not None else {}      # account -> key (shared with the chat)
        self.lock = threading.Lock()
        self.queue = deque()
        self.jobs = {}                                    # id -> job (the newest 200)
        self.memory = {}                                  # a guest's pictures: id -> png (never written to disk)
        self.checker = Checker(SD_DIR)
        self.proc = None
        self.paused = False
        self.hot = False
        self.speed = None                                 # seconds per step, measured, for the time estimate
        self.helper = None                                # turns "a cool robot" into a detailed description (set by the server)

    # ---------------------------------------------------------------- is it installed?
    def engine(self):
        for name in ("sd-cli", "sd"):
            p = os.path.join(SD_DIR, "bin", name)
            if os.path.exists(p):
                return p
        return None

    def model(self):
        for name in ("sd_turbo-q8_0.gguf", "sd_turbo-f16-q8_0.gguf", "sd_turbo.safetensors"):
            p = os.path.join(SD_DIR, name)
            if os.path.exists(p):
                return p
        return None

    def ready(self):
        """(ok, why not)"""
        if not self.engine():
            return False, "The picture engine isn't installed yet. On the Pi, run: bash setup-images.sh"
        if not self.model():
            return False, "The picture model isn't downloaded yet. On the Pi, run: bash setup-images.sh"
        return True, ""

    # ---------------------------------------------------------------- asking for a picture
    def add(self, owner, prompt, style="none", size="square", quality="better", seed=None, original=None, chat=None, improve=False):
        prompt = " ".join(str(prompt).split())[:400]
        if len(prompt) < 3:
            raise ValueError("Describe the picture first.")
        style = style if style in STYLES else "none"
        size = size if size in SIZES else "square"
        quality = quality if quality in QUALITY else "better"
        why = blocked(prompt, style) or (blocked(original, style) if original else None)
        if why:
            raise ValueError(why)
        ok, why = self.ready()
        if not ok:
            raise ValueError(why)
        with self.lock:
            waiting = sum(1 for j in self.queue if j["owner"] == owner)
            if waiting >= 3:
                raise ValueError("You already have 3 pictures waiting. Wait for one to finish first.")
            if len(self.queue) >= MAX_QUEUE:
                raise ValueError("The picture queue is full. Try again in a few minutes.")
            job = {"id": secrets.token_hex(8), "owner": owner, "prompt": prompt, "asked": original or prompt, "style": style,
                   "size": size, "quality": quality, "steps": QUALITY[quality],
                   "seed": int(seed) if str(seed or "").isdigit() else random.randrange(1, 2 ** 31),
                   "status": "waiting", "step": 0, "time": time.time(), "chat": chat, "improve": improve}
            self.queue.append(job)
            self.jobs[job["id"]] = job
            if len(self.jobs) > 200:
                for k in list(self.jobs)[:len(self.jobs) - 200]:
                    if self.jobs[k]["status"] not in ("waiting", "drawing"):
                        del self.jobs[k]
        return self.public(job)

    def public(self, job):
        """What the web page sees (with a time estimate)."""
        j = {k: job.get(k) for k in ("id", "prompt", "asked", "style", "size", "quality", "steps", "seed", "status", "step", "error", "time",
                                      "seconds", "adult", "paused_for")}
        w, h = SIZES[job["size"]]
        per = self.speed or 40.0
        left = (job["steps"] - job["step"]) * per + 25 * (w * h / 512 / 512)      # (+ reading the words and decoding)
        if job["status"] == "waiting":
            ahead = [x for x in self.queue if x["id"] != job["id"]][:self.position(job)]
            left += sum(x["steps"] * per + 25 for x in ahead)
        j["eta"] = round(left) if job["status"] in ("waiting", "drawing") else None
        j["position"] = self.position(job) if job["status"] == "waiting" else None
        return j

    def position(self, job):
        for i, x in enumerate(self.queue):
            if x["id"] == job["id"]:
                return i
        return None

    def cancel(self, owner, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            if not job or job["owner"] != owner or job["status"] not in ("waiting", "drawing"):
                return False
            if job["status"] == "waiting":
                self.queue = deque(x for x in self.queue if x["id"] != job_id)
            job["status"], job["error"] = "cancelled", "You cancelled it."
            if self.proc and job.get("running"):
                try:
                    self.proc.kill()
                except OSError:
                    pass
            return True

    # ---------------------------------------------------------------- the gallery (private to each account)
    def _dir(self, owner):
        d = os.path.join(self.folder, owner)
        os.makedirs(d, exist_ok=True)
        return d

    def save(self, owner, job, png):
        info = {k: job[k] for k in ("id", "prompt", "asked", "style", "size", "quality", "steps", "seed", "time", "seconds")}
        if owner.startswith("guest-") or owner not in self.keys:
            with self.lock:
                self.memory.setdefault(owner, {})[job["id"]] = (info, png)
            return
        key = self.keys[owner]
        d = self._dir(owner)
        with open(os.path.join(d, job["id"] + ".img"), "wb") as f:
            f.write(lock(key, png, job["id"]))
        with open(os.path.join(d, job["id"] + ".json"), "w") as f:
            json.dump({"blob": base64.b64encode(lock(key, json.dumps(info).encode(), job["id"] + "/info")).decode()}, f)

    def gallery(self, owner):
        out = []
        if owner in self.memory:
            out = [info for info, _ in self.memory[owner].values()]
        elif owner in self.keys:
            d = os.path.join(self.folder, owner)
            for name in (os.listdir(d) if os.path.isdir(d) else []):
                if name.endswith(".json"):
                    try:
                        with open(os.path.join(d, name)) as f:
                            blob = base64.b64decode(json.load(f)["blob"])
                        out.append(json.loads(unlock(self.keys[owner], blob, name[:-5] + "/info")))
                    except Exception:
                        continue
        return sorted(out, key=lambda x: -x["time"])

    def picture(self, owner, pid):
        if not re.fullmatch(r"[0-9a-f]{16}", pid or ""):
            return None
        if owner in self.memory and pid in self.memory[owner]:
            return self.memory[owner][pid][1]
        if owner in self.keys:
            path = os.path.join(self.folder, owner, pid + ".img")
            if os.path.exists(path):
                with open(path, "rb") as f:
                    return unlock(self.keys[owner], f.read(), pid)
        return None

    def delete(self, owner, pid):
        if not re.fullmatch(r"[0-9a-f]{16}", pid or ""):
            return False
        if owner in self.memory:
            return self.memory[owner].pop(pid, None) is not None
        gone = False
        for ext in (".img", ".json"):
            p = os.path.join(self.folder, owner, pid + ext)
            if os.path.exists(p):
                os.remove(p)
                gone = True
        return gone

    def forget(self, owner):
        """A guest left (or an account was deleted): their pictures go too."""
        with self.lock:
            self.memory.pop(owner, None)

    def delete_user(self, owner):
        self.forget(owner)
        import shutil
        shutil.rmtree(os.path.join(self.folder, owner), ignore_errors=True)

    # ---------------------------------------------------------------- the worker
    def busy_elsewhere(self):
        """Pause drawing while someone chats (chat always goes first), and while the Pi is hot."""
        try:
            with open("/sys/class/thermal/thermal_zone0/temp") as f:
                temp = int(f.read()) / 1000
            self.hot = temp >= 78 or (self.hot and temp > 70)
        except (OSError, ValueError):
            self.hot = False
        if self.hot:
            return "the Pi is hot"
        if self.chat is not None and self.chat.busy:
            return "someone is chatting"
        return None

    def draw(self, job):
        w, h = SIZES[job["size"]]
        out = os.path.join(self.folder, "drawing-%s.png" % job["id"])
        cmd = [self.engine(), "-m", self.model(), "-p", job["prompt"] + STYLES[job["style"]],
               "-n", "blurry, low quality, distorted, text, watermark, nsfw, nude",
               "--steps", str(job["steps"]), "--cfg-scale", "1.0", "-W", str(w), "-H", str(h),
               "--seed", str(job["seed"]), "-o", out, "-t", str(max(1, (os.cpu_count() or 4) - 1))]
        taesd = os.path.join(SD_DIR, "taesd.safetensors")
        if job["quality"] != "best" and os.path.exists(taesd):   # the tiny decoder: 5 s instead of 43 s, almost the same picture
            cmd += ["--taesd", taesd]
        job["status"], job["running"], job["started"] = "drawing", True, time.time()
        t0 = time.time()
        last_step = t0
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
                                     preexec_fn=lambda: os.nice(10))
        log = []
        stopper = threading.Thread(target=self._pauser, args=(self.proc, job), daemon=True)
        stopper.start()
        for line in iter(self.proc.stdout.readline, ""):
            for part in line.replace("\r", "\n").split("\n"):
                log.append(part)
                m = re.search(r"\|\s*(\d+)/(\d+)\s*-", part) or re.search(r"\bstep\s+(\d+)\s*/\s*(\d+)", part, re.I)
                if m and int(m.group(2)) == job["steps"]:
                    k = int(m.group(1))
                    if k > job["step"]:
                        now = time.time()
                        if job["step"] > 0 or k == 1:
                            per = (now - last_step) / max(1, k - job["step"])
                            self.speed = per if self.speed is None else 0.7 * self.speed + 0.3 * per
                        job["step"], last_step = k, now
        code = self.proc.wait()
        job["running"] = False
        self.proc = None
        if job["status"] == "cancelled":
            return None
        if code != 0 or not os.path.exists(out):
            raise RuntimeError("The picture engine stopped (code %s): %s" % (code, " ".join(log[-3:])[-300:]))
        with open(out, "rb") as f:
            png = f.read()
        os.remove(out)
        job["seconds"] = round(time.time() - t0)
        return png

    def _pauser(self, proc, job):
        """Freezes the engine (SIGSTOP) while someone chats or the Pi is hot, then lets it carry on (SIGCONT)."""
        frozen = False
        while proc.poll() is None:
            why = self.busy_elsewhere()
            if why and not frozen:
                proc.send_signal(signal.SIGSTOP)
                frozen, job["paused_for"] = True, why
            elif not why and frozen:
                proc.send_signal(signal.SIGCONT)
                frozen, job["paused_for"] = False, None
            time.sleep(0.5)
        if frozen:
            job["paused_for"] = None

    def run(self):
        while True:
            with self.lock:
                job = self.queue[0] if self.queue else None
            if not job:
                time.sleep(1)
                continue
            if self.busy_elsewhere():                     # (don't even start while someone chats)
                time.sleep(1)
                continue
            try:
                if job.get("improve") and self.helper:             # "✨ Improve my prompt": the chat AI adds details
                    job["status"] = "improving"
                    better = self.helper(job["prompt"])
                    if better and not blocked(better, job["style"]):
                        job["prompt"] = better
                png = self.draw(job)
                if png is not None:
                    job["status"] = "checking"
                    if not self.checker.ready():
                        raise RuntimeError("The picture checker isn't installed, so pictures can't be shown. Run setup-images.sh.")
                    chance = self.checker.adult_chance(png)
                    job["adult"] = round(chance, 3)
                    if chance >= 0.5:                      # never saved, never shown
                        job["status"], job["error"] = "blocked", "The picture checker found it wasn't OK to show, so it was deleted."
                    else:
                        self.save(job["owner"], job, stamp(png))
                        job["status"] = "done"
            except Exception as e:
                job["status"], job["error"] = "error", str(e)[:300]
            finally:
                job["running"] = False
                with self.lock:
                    if self.queue and self.queue[0] is job:
                        self.queue.popleft()
