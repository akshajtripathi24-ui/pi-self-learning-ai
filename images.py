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
        self.describer = None                             # describes a picture with the vision model (set by the server)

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
    def add(self, owner, prompt, style="none", size="square", quality="better", seed=None, original=None, chat=None, improve=False,
            negative="", init=None, strength=0.6, group=None, night=False, palette=None, kind=None):
        """negative: things to leave out (feature 117). init: a picture to start from (PNG bytes): a remix, a photo or a sketch
        (features 120, 123, 124), with strength 0 (keep it) to 1 (ignore it). night: wait until 10 pm (feature 136).
        palette: colours as hex codes (feature 144). group: the 4 variations of one prompt (feature 119)."""
        prompt = " ".join(str(prompt).split())[:400]
        negative = " ".join(str(negative or "").split())[:200]
        if palette:
            import picedit
            prompt = (prompt + picedit.palette_words([str(x) for x in palette]))[:450]
        if len(prompt) < 3:
            raise ValueError("Describe the picture first.")
        style = style if style in STYLES else "none"
        size = size if size in SIZES else "square"
        quality = quality if quality in QUALITY else "better"
        why = blocked(prompt, style) or (blocked(original, style) if original else None)
        if init is not None:
            try:
                from PIL import Image
                im = Image.open(io.BytesIO(init)).convert("RGB")
                if im.width * im.height > 40_000_000:
                    raise ValueError
            except Exception:
                raise ValueError("That starting picture couldn't be read. Use a PNG or JPG.")
        if why:
            raise ValueError(why)
        ok, why = self.ready()
        if not ok:
            raise ValueError(why)
        with self.lock:
            waiting = sum(1 for j in self.queue if j["owner"] == owner)
            if waiting >= (8 if group else 3):
                raise ValueError("You already have %d pictures waiting. Wait for one to finish first." % waiting)
            if len(self.queue) >= MAX_QUEUE + (4 if group or night else 0):
                raise ValueError("The picture queue is full. Try again in a few minutes.")
            job = {"id": secrets.token_hex(8), "owner": owner, "prompt": prompt, "asked": original or prompt, "style": style,
                   "size": size, "quality": quality, "steps": QUALITY[quality],
                   "seed": int(seed) if str(seed or "").isdigit() else random.randrange(1, 2 ** 31),
                   "status": "waiting", "step": 0, "time": time.time(), "chat": chat, "improve": improve, "negative": negative,
                   "init": init, "strength": max(0.1, min(0.95, float(strength or 0.6))), "group": group, "night": bool(night), "kind": kind,
                   "from_picture": init is not None}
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
                                      "seconds", "adult", "paused_for", "negative", "group", "night", "kind", "check")}
        j["from_picture"] = bool(job.get("from_picture"))
        j["preview"] = bool(job.get("preview_at"))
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
        info = {k: job.get(k) for k in ("id", "prompt", "asked", "style", "size", "quality", "steps", "seed", "time", "seconds", "negative", "group", "kind", "check")}
        info["from_picture"] = bool(job.get("from_picture"))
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
               "-n", "blurry, low quality, distorted, text, watermark, nsfw, nude" + (", " + job["negative"] if job.get("negative") else ""),
               "--steps", str(job["steps"]), "--cfg-scale", "1.0", "-W", str(w), "-H", str(h),
               "--seed", str(job["seed"]), "-o", out, "-t", str(max(1, (os.cpu_count() or 4) - 1))]
        taesd = os.path.join(SD_DIR, "taesd.safetensors")
        if job["quality"] != "best" and os.path.exists(taesd):   # the tiny decoder: 5 s instead of 43 s, almost the same picture
            cmd += ["--taesd", taesd]
        init_path = None
        if job.get("init") is not None:                        # 🔁 start from a picture: fitted to the size first
            from PIL import Image, ImageOps
            init_path = os.path.join(self.folder, "init-%s.png" % job["id"])
            ImageOps.fit(Image.open(io.BytesIO(job["init"])).convert("RGB"), (w, h), Image.LANCZOS).save(init_path)
            cmd += ["-i", init_path, "--strength", "%.2f" % job["strength"]]
            if job["steps"] < 4:
                cmd[cmd.index("--steps") + 1] = "4"            # (starting from a picture skips some steps, so it needs a few more)
                job["steps"] = 4
        prev = os.path.join(self.folder, "preview-%s.png" % job["id"])
        if os.path.exists(taesd) and job["steps"] > 1:          # 👀 a rough preview after each step (feature 113)
            cmd += ["--preview", "tae", "--preview-path", prev, "--preview-interval", "1"]
            if "--taesd" not in cmd:
                cmd += ["--taesd", taesd, "--taesd-preview-only"]
        job["preview_path"] = prev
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
                if os.path.exists(prev):
                    job["preview_at"] = os.path.getmtime(prev)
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
        for p_ in (init_path, prev):
            if p_ and os.path.exists(p_):
                os.remove(p_)
        job["preview_at"] = None
        if job["status"] == "cancelled":
            return None
        if code != 0 or not os.path.exists(out):
            raise RuntimeError("The picture engine stopped (code %s): %s" % (code, " ".join(log[-3:])[-300:]))
        with open(out, "rb") as f:
            png = f.read()
        os.remove(out)
        job["seconds"] = round(time.time() - t0)
        return png

    MATCH_STOP = set("a an the of in on with and or at by for to from is are very small big little cute cool beautiful realistic detailed "
                     "picture photo image drawing style colour color palette background bright dark light sunset sunny scene "
                     "high quality sharp focus natural lighting how what why when where who does did can answer question short long make "
                     "draw show showing illustration soft glowing vibrant clear each".split())

    def match_check(self, job, png):
        """The vision model describes the picture, and Python checks the main things asked for are in the description."""
        try:
            said = (self.describer(png) or "").lower()
        except Exception as e:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Picture check didn't work:", repr(e)[:200], flush=True)
            return None
        if not said:
            return None
        asked = job["prompt"] if job.get("kind") == "answer" else (job.get("asked") or job["prompt"])   # (a picture of an answer: check the description)
        want = [w for w in re.findall(r"[a-z]{3,}", asked.lower()) if w not in self.MATCH_STOP][:6]
        stem = lambda w: re.sub(r"(?:es|s)$", "", w)
        found = [w for w in want if stem(w) in said]
        ok = not want or len(found) >= max(1, len(want) // 4)          # (it catches pictures that are clearly wrong, not small misses)
        return {"ok": ok, "said": said[:300], "found": found, "missing": [w for w in want if w not in found]}

    def preview(self, owner, job_id):
        job = self.jobs.get(job_id)
        if not job or job["owner"] != owner or not job.get("preview_at"):
            return None
        try:
            with open(job["preview_path"], "rb") as f:
                return f.read()
        except OSError:
            return None

    def set_meta(self, owner, pid, fav=None, folder=None):
        """⭐ favourites and 📁 folders in the gallery (feature 132)."""
        if not re.fullmatch(r"[0-9a-f]{16}", pid or ""):
            return False
        if owner in self.memory and pid in self.memory[owner]:
            info, png = self.memory[owner][pid]
        elif owner in self.keys:
            path = os.path.join(self.folder, owner, pid + ".json")
            if not os.path.exists(path):
                return False
            with open(path) as f:
                info = json.loads(unlock(self.keys[owner], base64.b64decode(json.load(f)["blob"]), pid + "/info"))
        else:
            return False
        if fav is not None:
            info["fav"] = bool(fav)
        if folder is not None:
            info["folder"] = " ".join(str(folder).split())[:30] or None
        if owner in self.memory and pid in self.memory[owner]:
            self.memory[owner][pid] = (info, png)
        else:
            with open(path, "w") as f:
                json.dump({"blob": base64.b64encode(lock(self.keys[owner], json.dumps(info).encode(), pid + "/info")).decode()}, f)
        return True

    def keep(self, owner, png, prompt, kind):
        """A picture made from another one (bigger, with text, an icon…), saved in the gallery like a new picture."""
        job = {"id": secrets.token_hex(8), "prompt": prompt, "asked": prompt, "style": "none", "size": "square", "quality": "better", "steps": 0,
               "seed": 0, "time": time.time(), "seconds": 0, "kind": kind}
        if kind in ("bigger", "text", "thumbnail"):          # (cropping or resizing can lose the "AI-made" label: it goes back on)
            png = stamp(png)
        self.save(owner, job, png)
        return job["id"]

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
                day = 7 <= time.localtime().tm_hour < 22
                job = next((j for j in self.queue if not (j.get("night") and day)), None)   # 🌙 night jobs wait until 10 pm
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
                        if self.describer and job.get("init") is None:       # 👁️ does it show what was asked? (feature 142)
                            job["status"] = "checking what it shows"
                            check = self.match_check(job, png)
                            if check and not check["ok"] and not job.get("retried"):
                                job["retried"], job["seed"], job["step"] = True, random.randrange(1, 2 ** 31), 0
                                job["first_check"] = check
                                png2 = self.draw(job)
                                if png2 is not None and self.checker.adult_chance(png2) < 0.5:
                                    png = png2
                                    check = self.match_check(job, png) or check
                                    check["retried"] = True
                            job["check"] = check
                        self.save(job["owner"], job, stamp(png))
                        job["status"] = "done"
            except Exception as e:
                job["status"], job["error"] = "error", str(e)[:300]
            finally:
                job["running"] = False
                job["init"] = None                                # (the starting picture isn't kept in memory)
                with self.lock:
                    self.queue = deque(x for x in self.queue if x is not job)
