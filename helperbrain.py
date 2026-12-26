"""🧠 Nightly helper-brain training (feature 9), with the PC doing the heavy work.

Every night at 1 am (or when you press "Train it now"), if the PC helper (pc_helper.py) is on and there are at least
20 checked facts:
  1. the Pi sends the PC its checked facts (never your own "about you" ones) with the real Wikipedia sentences they came
     from, at least half real text (the collapse guard, feature 13);
  2. the PC fine-tunes a small 0.5B model on them with LoRA (pc_trainer.py, about 10 minutes for a few hundred facts on
     an i7) and turns it into one GGUF file (about 530 MB);
  3. the Pi downloads it and gives it an exam with llama.cpp: facts it learned, and held-out questions it never practised;
  4. it's kept only if it remembers at least 60% of what it learned and doesn't do worse on the held-out questions than
     the last kept version (features 10 to 12: test before keeping, automatic undo, versions).
Only the newest kept version is stored (each is about 530 MB).
"""
import datetime
import json
import os
import random
import shutil
import socket
import subprocess
import threading
import time
import urllib.request

import selftrain

PORT = 8096                                   # (the exam's own llama.cpp, only while it's taking the exam)
SYSTEM = "You are Pi AI's helper brain. Answer in one short, correct sentence."
LLAMA = os.path.expanduser("~/llama.cpp/build/bin/llama-server")


class HelperBrain:
    def __init__(self, data_dir, train):
        self.dir = os.path.join(data_dir, "helper-brain")
        os.makedirs(self.dir, exist_ok=True)
        self.file = os.path.join(self.dir, "brain.json")
        self.train = train
        self.pc = (None, 0)
        self.busy = False
        self.note = ""
        try:
            with open(self.file) as f:
                self.state = json.load(f)
        except (OSError, ValueError):
            self.state = {}
        self.state.setdefault("versions", [])
        self.state.setdefault("active", None)
        self.state.setdefault("last_night", None)
        threading.Thread(target=self._listen, daemon=True).start()
        threading.Thread(target=self._nightly, daemon=True).start()

    def _save(self):
        with open(self.file + ".tmp", "w") as f:
            json.dump(self.state, f, indent=1)
        os.replace(self.file + ".tmp", self.file)

    def _listen(self):
        """The PC helper announces itself on the home network every 20 s (the smart speaker listens the same way)."""
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", 8151))
        except OSError:
            return
        while True:
            try:
                data, addr = s.recvfrom(256)
            except OSError:
                time.sleep(5)
                continue
            parts = data.decode("utf-8", "replace").split()
            if len(parts) >= 2 and parts[0] == "PI-AI-HELPER" and parts[1].isdigit():
                self.pc = ("http://%s:%s" % (addr[0], parts[1]), time.time())

    def pc_url(self):
        url, seen = self.pc
        return url if url and time.time() - seen < 70 else None

    def training_set(self, version):
        with self.train.lock:
            facts = [f for f in self.train.state["facts"] if f.get("topic") != "you" and not f.get("from_you")]
        real, seen = [], set()
        for f in facts:
            t = (f.get("sentence") or "").strip()
            if t and t not in seen:
                seen.add(t)
                real.append({"title": f.get("title", ""), "text": t[:400]})
        return {"facts": [{"q": f["q"], "a": f["a"]} for f in facts], "real": real, "version": version, "minutes": 120}

    def _get(self, url, timeout=30):
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.load(r)

    def status(self):
        return {"busy": self.busy, "note": self.note, "pc": self.pc_url(), "active": self.state["active"],
                "last_error": self.state.get("last_error"),
                "versions": self.state["versions"][-10:][::-1], "last_night": self.state["last_night"]}

    def now(self):
        """Starts a training run now (in the background). Returns why not, or None."""
        if self.busy:
            return "it's already training"
        if not self.pc_url():
            return "the PC helper isn't on (run setup-pc-helper.ps1 on a PC on the same Wi-Fi, and keep it on)"
        threading.Thread(target=self.run_once, args=("you pressed Train it now",), daemon=True).start()
        return None

    def _nightly(self):
        while True:
            time.sleep(300)
            today = datetime.date.today().isoformat()
            if datetime.datetime.now().hour == 1 and self.state["last_night"] != today and not self.busy:
                self.state["last_night"] = today
                self._save()
                if self.pc_url():
                    self.run_once("the nightly training")

    def run_once(self, why):
        self.busy = True
        try:
            self._run(why)
        except Exception as e:
            self.note = "stopped: %s" % str(e)[:200]
            self.state["last_error"] = {"time": time.time(), "text": self.note}
            self._save()
            self.train.log("🧠 Helper brain: %s" % self.note)
        finally:
            self.busy = False

    def _run(self, why):
        url = self.pc_url()
        if not url:
            raise RuntimeError("the PC helper isn't on")
        n = (max([v["v"] for v in self.state["versions"]] or [0])) + 1
        data = self.training_set(n)
        if len(data["facts"]) < 20:
            raise RuntimeError("only %d checked facts so far: it needs at least 20" % len(data["facts"]))
        if shutil.disk_usage(self.dir).free < 800e6:
            raise RuntimeError("less than 800 MB free on the SD card for the new helper brain")
        self.note = "sending %d facts and %d real sentences to the PC" % (len(data["facts"]), len(data["real"]))
        req = urllib.request.Request(url + "/train", json.dumps(data).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            json.load(r)
        t0 = time.time()
        while True:                                                # (about 10 minutes for a few hundred facts on an i7)
            time.sleep(30)
            st = self._get(url + "/train/status")
            self.note = "training on the PC: %s %s/%s" % (st.get("state"), st.get("step", "-"), st.get("steps", "-"))
            if st.get("state") == "done":
                break
            if st.get("state") == "failed":
                raise RuntimeError("the PC couldn't train it: %s" % str(st.get("error"))[-150:])
            if time.time() - t0 > 4 * 3600:
                raise RuntimeError("the training took more than 4 hours")
        self.note = "downloading the new helper brain"
        path = os.path.join(self.dir, "v%d.gguf" % n)
        self._download(url + "/train/result", path)
        self.note = "the exam"
        remember, held, n_learned, n_held = self.exam(path)
        last = next((v for v in reversed(self.state["versions"]) if v.get("kept")), None)
        worse = last is not None and held is not None and last.get("held") is not None and held < last["held"] - 0.05
        kept = remember >= 0.6 and not worse
        rec = {"v": n, "time": time.time(), "why": why, "facts": len(data["facts"]), "real": len(data["real"]),
               "remember": round(remember, 3), "held": None if held is None else round(held, 3), "kept": kept,
               "train_seconds": st.get("seconds")}
        self.state["versions"].append(rec)
        if kept:
            old = self.state["active"]
            self.state["active"] = path
            if old and old != path and os.path.exists(old):
                os.remove(old)                                     # (only the newest kept one: each is about 530 MB)
        else:
            os.remove(path)                                        # (automatic undo: the last kept one stays)
        self._save()
        res = "kept" if kept else ("undone: it remembered only %d%%" % round(remember * 100) if remember < 0.6 else
                                   "undone: held-out questions fell from %d%% to %d%%" % (round(last["held"] * 100), round(held * 100)))
        self.note = "v%d %s" % (n, res)
        self.train.log("🧠 Helper brain v%d (trained on the PC from %d facts and %d real sentences): remembered %d%% of %d learned facts%s, %s." % (
            n, len(data["facts"]), len(data["real"]), round(remember * 100), n_learned,
            "" if held is None else ", %d%% on %d held-out questions" % (round(held * 100), n_held), res))

    def _download(self, url, path):
        """Downloads the new helper brain (about 530 MB), picking up where it stopped when the Wi-Fi stalls.
        (On Akshaj's PC the Wi-Fi sent only 0.4 MB/s, so it takes over 20 minutes, and the first real try stopped with
        "timed out" when the connection stalled for 2 minutes: it used to give up and throw the whole download away.)"""
        part = path + ".part"
        if os.path.exists(part):
            os.remove(part)                                        # (a half download from an older try is a different brain)
        have, total, last_have, tries = 0, None, -1, 0
        while total is None or have < total:
            if have == last_have:
                tries += 1                                         # (no progress since the last try)
                if tries > 10:
                    raise RuntimeError("the download from the PC kept stalling (%d of %s MB): is the PC's Wi-Fi weak?" % (
                        have // 1000000, "?" if total is None else total // 1000000))
            else:
                tries = 0
            last_have = have
            req = urllib.request.Request(url, headers={"Range": "bytes=%d-" % have} if have else {})
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    if have and r.status != 206:
                        have = 0                                   # (an old PC helper that can't resume: start over)
                    cr = r.headers.get("Content-Range") or ""
                    total = int(cr.rsplit("/", 1)[1]) if "/" in cr else have + int(r.headers.get("Content-Length") or 0)
                    with open(part, "ab" if have else "wb") as f:
                        while True:
                            chunk = r.read(1 << 20)
                            if not chunk:
                                break
                            f.write(chunk)
                            have += len(chunk)
                            self.note = "downloading the new helper brain: %d / %d MB" % (have // 1000000, total // 1000000)
            except OSError as e:                                   # (timeouts and dropped connections)
                self.note = "the Wi-Fi stalled at %d MB (%s): picking up where it stopped" % (have // 1000000, str(e)[:60])
                time.sleep(10)
        os.replace(part, path)

    def exam(self, path):
        """(share of learned facts it answers right, share of held-out questions right or None, how many of each)."""
        if not os.path.exists(LLAMA):
            raise RuntimeError("llama.cpp isn't built on this Pi (bash setup-all.sh)")
        with self.train.lock:
            learned = [f for f in self.train.state["facts"] if f.get("topic") != "you" and not f.get("from_you")]
            held = list(self.train.state["exam_pool"])[-20:]
        sample = random.Random(len(learned)).sample(learned, min(20, len(learned)))
        # (--reasoning-budget 0: no "thinking" first, which used up the whole answer on a thinking model in a test)
        p = subprocess.Popen([LLAMA, "-m", path, "--host", "127.0.0.1", "--port", str(PORT), "-c", "1024", "-t", "3", "--jinja", "--reasoning-budget", "0"],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(120):
                try:
                    if self._get("http://127.0.0.1:%d/health" % PORT, 2).get("status") == "ok":
                        break
                except Exception:
                    pass
                if p.poll() is not None:
                    raise RuntimeError("the exam's llama.cpp couldn't open the new helper brain")
                time.sleep(1)
            else:
                raise RuntimeError("the exam's llama.cpp didn't start within 2 minutes")

            def ask(q):
                body = {"messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}], "max_tokens": 40, "temperature": 0,
                        "chat_template_kwargs": {"enable_thinking": False}}
                req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % PORT, json.dumps(body).encode(), {"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=180) as r:      # (the Pi may be busy answering a question too)
                    return json.load(r)["choices"][0]["message"]["content"]
            right = sum(selftrain.is_right(ask(f["q"]), f["a"]) for f in sample)
            held_right = sum(selftrain.is_right(ask(f["q"]), f["a"]) for f in held)
        finally:
            p.terminate()
            p.wait(timeout=30)
        return (right / len(sample) if sample else 0.0, held_right / len(held) if held else None, len(sample), len(held))
