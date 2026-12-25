"""Pi Self-Learning AI - three ways an AI can teach itself, running on a Raspberry Pi.

  Part 1: a tiny GPT that teaches itself math, checked by a calculator      (selfmath.py)
  Part 2: a chatbot that quizzes itself and keeps a notebook of mistakes     (chatbot.py, needs Ollama or llama.cpp)
  Part 3: the model-collapse experiment: an AI that learns from its own writing (collapse.py)

Run in the background:  bash setup-autostart.sh   (see README.md)
Run by hand:            python3 server.py
Then open http://<your-pi>.local:8100  (or http://<your-pi-ip>:8100)
Needs numpy (sudo apt install python3-numpy). Works with Python 3.9 and newer.
"""
import os
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")    # these tiny models are fastest on one core each
os.environ.setdefault("OMP_NUM_THREADS", "1")

import glob
import json
import base64
import collections
import urllib.request
import traceback
import shutil
import secrets
import re
import multiprocessing
import signal
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import accounts
import advmath
import collapse
import selfmath
from chat import Chat
from chatbot import KINDS, Chatbot, compare
import selftrain
import helperbrain
import images
import evals
import family
import sharedproj
import mcpclient
import codefolder
import storage
import picpractice
import homecam
import voicepractice
import updater
import workbench
import safety
import apifiles
import files
import apikeys
import subprocess
import sys
import tempfile
import mathengine
import lookup
import tools
from chat import describe
import mcpserver as mcp
import apitools
from urllib.parse import unquote

PORT = int(os.environ.get("SELF_PORT", "8100"))      # stock tracker 8000, ISS tracker 8080, docking AI 8090
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = storage.data_dir(os.path.join(HERE, "data"))   # 💽 (on an SSD, if it was moved there: feature 497)
RUNS = os.path.join(DATA, "collapse")
SETTINGS_FILE = os.path.join(HERE, "config.json")
DEFAULTS = {"math_paused": False, "math_course": "auto", "chatbot_running": False, "model": "qwen2.5:0.5b", "ollama_url": "http://localhost:11434", "llamacpp_url": "http://localhost:8099"}


AVATAR_PROMPT = """Pick one emoji and two background colors for a profile picture of: {description}
Reply with only this, like the example.
Example for "a happy cat that loves space": EMOJI: 🐱 COLORS: #1e3a8a #f472b6
Your answer for "{description}":"""
AVATAR_WORDS = [(("robot", "bot", "android"), "🤖"), (("astronaut", "space", "rocket"), "🚀"), (("cat", "kitten"), "🐱"),
                (("dog", "puppy"), "🐶"), (("planet", "saturn", "mars"), "🪐"), (("alien", "ufo"), "👽"), (("star",), "⭐"),
                (("fire", "flame"), "🔥"), (("game", "gaming"), "🎮"), (("code", "coding", "computer"), "💻"),
                (("dragon",), "🐉"), (("car", "race"), "🏎️"), (("soccer", "football"), "⚽"), (("basketball",), "🏀"),
                (("music", "guitar"), "🎸"), (("book", "read"), "📚"), (("ninja",), "🥷"), (("lion",), "🦁"), (("owl",), "🦉")]


def load_settings():
    cfg = dict(DEFAULTS)
    try:
        with open(SETTINGS_FILE) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f)
    os.replace(tmp, path)


def read_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


# ---------------------------------------------------------------- part 3 runs in its own process (so it doesn't slow part 1)
def collapse_job(settings, path):
    os.nice(5)
    run = {"id": os.path.basename(path)[:-5], "started": time.time(), "settings": settings, "status": "running", "progress": 0, "results": []}

    def update(c):
        run.update(status=c.status, progress=round(c.progress, 3), results=c.results)
        write_json(path, run)
    c = collapse.Collapse(rounds=settings["rounds"], steps=settings["steps"], temperature=settings["temperature"],
                          keep_real=settings["keep_real"], on_update=update)
    update(c)
    c.run()
    update(c)


class Lab:
    def __init__(self, cfg):
        self.cfg = cfg
        lookup.OFFLINE["first"] = lookup.OFFLINE["first"] or bool(cfg.get("offline_first"))
        os.makedirs(RUNS, exist_ok=True)
        self.math = selfmath.MathAI(DATA)                    # course 1: adding and subtracting
        self.math2 = advmath.AdvancedMathAI(DATA)            # course 2: multiplying, algebra and calculus
        self.math3 = advmath.HarderMathAI(DATA)              # course 3: decimals, quadratics, integrals
        self.math4 = advmath.MathCourse(DATA, 4)             # course 4: fractions, negatives, powers, order of operations
        self.math5 = advmath.MathCourse(DATA, 5)             # course 5: two equations, inequalities, trig (a bigger brain)
        self.math6 = advmath.MathCourse(DATA, 6)             # course 6: word problems into equations (a bigger brain)
        self.all_courses = [self.math, self.math2, self.math3, self.math4, self.math5, self.math6]
        for c in self.all_courses:
            c.paused = cfg["math_paused"]
        self.bot = Chatbot(DATA, cfg)
        self.bot.running = cfg["chatbot_running"]           # keep practicing after the Pi restarts
        self.chat = Chat(self.bot, os.path.join(DATA, "chats"), tutor=self.math_ai_try)   # part 4: talk to the AI
        self.train = selftrain.SelfTrainer(DATA, self.bot, self.chat)                       # part 6: self-training
        self.brain = helperbrain.HelperBrain(DATA, self.train)                              # 🧠 nightly helper brain, trained on the PC
        self.chat.trainer = self.bot.other = self.train
        self.images = images.Images(DATA, self.chat, self.chat.keys)                       # part 7: making pictures
        self.chat.images = self.images
        self.files = files.Files(DATA, self.chat.keys)                                     # reading your files
        self.apikeys = apikeys.Keys(DATA)                                                    # the local API
        self.chat.files = self.files
        self.images.helper = self.improve_prompt
        self.images.describer = self.describe_picture
        self.picpractice = picpractice.Practice(DATA)               # 🎨 picture practice at night (feature 150)
        self.evals = evals.Evals(self.chat, DATA)
        self.batches = apifiles.Batches(self)              # 📦 message batches for the API
        self.art_asks = {}                                 # account -> times its artifacts asked Pi AI (60 an hour)
        self.workbench = workbench.Workbench(self)         # 🧪 prompt workbench and evaluations
        self.family = family.Family(os.path.join(DATA, "family.json"))
        self.shared = sharedproj.Shared(os.path.join(DATA, "shared_projects.json"))   # 👪 family projects (features 677-678)
        self.chat.shared = self.shared
        self.mcp = self.chat.mcp = mcpclient.Servers(os.path.join(DATA, "mcp_servers.json"))
        self.codefolders = self.chat.codefolders = codefolder.Folders(os.path.join(DATA, "code_folders.json"))   # 👩‍💻 feature 654
        self.chat.pi_owner = self._first_account_is
        self.home = self.chat.home = homecam.Home(os.path.join(DATA, "smarthome.json"))   # 🏠📷 features 176, 177, 271 (all off at first)   # 🔌 MCP servers on your network (feature 643)   # 👪 parent view links (account numbers only)          # 📈 the trap and safety test sets (run every night)

        def logout(owner):
            self.chat.unload_user(owner)
            if owner.startswith("guest-"):
                self.images.forget(owner)                  # a guest's pictures and files only lived in memory
                self.files.forget(owner)

        def delete(owner):
            self.chat.delete_user(owner)
            self.images.delete_user(owner)
            self.files.delete_user(owner)
        try:                                                                                 # part 5: accounts
            self.accounts = accounts.Accounts(os.path.join(DATA, "accounts"), cfg, on_login=self.chat.load_user,
                                              on_logout=logout, on_delete=delete)
            self.accounts_error = None
        except RuntimeError as e:
            self.accounts, self.accounts_error = None, str(e)
            print(e, flush=True)
        self.collapse_proc = None
        self.collapse_path = None
        for path in glob.glob(os.path.join(RUNS, "*.json")):          # runs that were cut off by a restart
            r = read_json(path)
            if r and r.get("status") == "running":
                r["status"] = "stopped"
                r["why"] = "the program restarted (for example after an update or a power cut)"
                write_json(path, r)

    def math_ask(self, text):
        """You ask the math AI a question. Whole-number adding and subtracting go to course 1, then whichever of
        course 2 or 3 practices that kind of question."""
        m = re.fullmatch(r"\s*(\d{1,3})\s*([+\-−])\s*(\d{1,3})\s*=?\s*\??\s*", str(text))
        if m:
            a, op, b = int(m.group(1)), "-" if m.group(2) in "-−" else "+", int(m.group(3))
            r = self.math.ask(a, b, op)
            r.update(question="%d %s %d" % (a, "+" if op == "+" else "−", b), course=1,
                     tokens=list("%03d" % a) + ["+" if op == "+" else "−"] + list("%03d" % b) + ["="],
                     rows=["ones", "tens", "hundreds", "thousands"])
            return r
        why = []
        for course in (self.math2, self.math3, self.math4, self.math5, self.math6):
            try:
                r = course.ask(text)
            except ValueError as e:
                why.append(str(e))
                continue
            return r
        exact = [w for w in why if not w.startswith("Course ")]        # "only up to 9.9" beats "it practices..."
        raise ValueError(exact[0] if exact else "The math AI practices questions like 47+38, 7*8, 3x+5=20, d/dx 4x^3, "
                         "2.5+1.7, x^2-5x+6=0, integral of 6x^2, 1/4+2/4, 2^5, x+y=5, x-y=1, sin 30 or \"a number plus 7 is 15\"")

    def math_ai_try(self, kind, what):
        """For the Chat tab: let your trained math AI answer, if it's the kind of question it practices."""
        text = {"arithmetic": what, "solve": what, "derivative": "d/dx " + what, "integral": "integral of " + what}.get(kind)
        if not text:
            return None
        try:
            r = self.math_ask(text.replace(" ", ""))
        except Exception:
            return None                                       # not something any course practices
        course = self.all_courses[r["course"] - 1]
        return {"course": r["course"], "question": r["question"], "answer": r["answer"], "truth": r["truth"],
                "ok": str(r["answer"]) == str(r["truth"]), "level": course.state["level"] + 1,
                "levels": len(self.levels_of(course)), "mastered": course.state["mastered"]}

    def levels_of(self, course):
        return selfmath.LEVELS if course is self.math else course.levels

    def ai_avatar(self, description):
        """Profile pictures "made by the AI": it picks an emoji and two colors that match your description.
        (A small language model can't draw, but it can choose!)"""
        description = " ".join(str(description or "").split())[:80]
        if not description:
            raise accounts.AuthError("Describe the picture you want first, like: a robot astronaut.")
        self.bot.hold_until = time.time() + 60                    # the practice gets out of the way
        reply = ""
        try:
            reply = self.bot.llm.ask(AVATAR_PROMPT.format(description=description), max_tokens=24, temperature=0.8)
        except Exception as e:
            print("avatar error:", e, flush=True)
        emoji = re.search(r"EMOJI:\s*(\S{1,8})", reply)
        colors = re.findall(r"#[0-9a-fA-F]{6}", reply)
        emoji = emoji.group(1) if emoji and not re.search(r"[A-Za-z0-9]", emoji.group(1)) else None
        if not emoji:                                             # the AI didn't follow the format: pick by keyword
            low = description.lower()
            emoji = next((e for words, e in AVATAR_WORDS if any(w in low for w in words)), "🤖")
        while len(colors) < 2:
            colors.append(["#22d3ee", "#6366f1", "#f472b6", "#facc15", "#34d399"][len(colors) + len(description) % 3])
        return {"kind": "emoji", "emoji": emoji, "c1": colors[0], "c2": colors[1]}

    def api_answer(self, body, on_text=None):
        """The local API, shaped like the Claude Messages API: {"messages": [...], "system": "...", "max_tokens": N}.
        Exact answers come from the math engine and Python's tools, like in the chat; everything else from the model."""
        msgs = body.get("messages")
        if not isinstance(msgs, list) or not msgs or not isinstance(msgs[-1], dict) or msgs[-1].get("role") != "user":
            raise ValueError("messages must be a list ending with a user message.")

        text_of = apitools.blocks_to_text                     # (text, and tool calls and tool results, as text)
        schema = apitools.schema_of(body)                     # 🧱 structured outputs: JSON matching your schema
        your_tools = apitools.tools_of(body)                  # 🔧 tool use: your own tools (not "tools": that's Python's exact helpers)
        kind, only = apitools.choice_of(body, your_tools) if your_tools else ("none", None)
        convo = []
        system = body.get("system")
        if isinstance(system, list):
            system = text_of(system)
        if system:
            convo.append({"role": "system", "content": str(system)[:4000]})
        for m in msgs[-20:]:
            if isinstance(m, dict) and m.get("role") in ("user", "assistant"):
                convo.append({"role": m["role"], "content": text_of(m.get("content"))[:4000]})
        docs = apifiles.documents_from(msgs[-1], self.files, body.get("_owner"))   # 📎 documents in the question (feature 685)
        if docs:
            convo.insert(1 if convo and convo[0]["role"] == "system" else 0, {"role": "system", "content": apifiles.docs_prompt(docs)})
        q = convo[-1]["content"].strip()
        if not q and docs:
            q = convo[-1]["content"] = "Summarize the document."
        if not q:
            raise ValueError("The last message is empty.")
        checked, text = None, None
        if schema is not None or (your_tools and kind != "none"):
            return self._api_structured(body, convo, schema, your_tools, kind, only)
        found = None if docs else mathengine.find_problem(q)
        if found:
            checked, text = "math engine", describe(*found)
        else:
            tool = None if docs else tools.find(q)
            if tool:
                checked, text = "python", tool["text"]
        if text is None:
            ok, why = self.bot.llm.check()                    # (which AI server is running: llama.cpp or Ollama)
            if not ok:
                raise RuntimeError("The AI model isn't running: %s" % why)
            self.bot.hold_until = time.time() + 60            # the practice waits, like for the chat
            mt = max(1, min(int(body.get("max_tokens") or 400), 1024))
            if on_text:                                       # 🌊 streaming (feature 440): each piece as soon as it's written
                parts = []
                self.bot.llm.chat_stream(convo, lambda piece: (parts.append(piece), on_text(piece)), max_tokens=mt,
                                         temperature=float(body.get("temperature", 0.4)))
                text = "".join(parts)
                on_text = None
            else:
                text = self.bot.llm.chat(convo, max_tokens=mt, temperature=float(body.get("temperature", 0.4)))
        if on_text:                                           # (an exact answer: it's sent in one piece)
            on_text(text.strip())
        words_in = sum(len(m["content"].split()) for m in convo)
        return {"id": "msg_" + secrets.token_hex(12), "type": "message", "role": "assistant", "model": "pi-ai-2",
                "content": apifiles.cite(text.strip(), docs) if any(d["cite"] for d in docs) else [{"type": "text", "text": text.strip()}],
                "stop_reason": "end_turn", "stop_sequence": None,
                "usage": {"input_tokens": round(words_in * 1.3), "output_tokens": round(len(text.split()) * 1.3)},
                "pi_ai": {"checked_by": checked, "model": self.bot.llm.model_name}}

    def _api_structured(self, body, convo, schema, tools, kind, only):
        """Answers that must be JSON: your output schema, or a tool call (or a plain answer when no tool is needed)."""
        ok, why = self.bot.llm.check()
        if not ok:
            raise RuntimeError("The AI model isn't running: %s" % why)
        self.bot.hold_until = time.time() + 60
        mt = max(1, min(int(body.get("max_tokens") or 600), 1500))
        msgs = body.get("messages") or []
        last = msgs[-1].get("content") if msgs and isinstance(msgs[-1], dict) else None
        has_result = isinstance(last, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in last)
        done_calls = {(b.get("name"), json.dumps(b.get("input", {}), sort_keys=True)) for m in msgs if isinstance(m, dict) and isinstance(m.get("content"), list)
                      for b in m["content"] if isinstance(b, dict) and b.get("type") == "tool_use"}
        if tools and kind != "none":
            grammar = apitools.tool_grammar(tools, kind, only)
            prompt = apitools.tool_prompt(tools, kind)
            if has_result and kind == "auto":                 # (it has the tool's result: now it should answer with it)
                prompt += ("\nYou already have the tool result in the last message. Use it to answer the user now, with "
                           '{"tool": "none", "answer": "..."}, unless you truly need a different tool.')
            convo = [{"role": "system", "content": prompt}] + convo
        else:
            grammar = schema
            convo = [{"role": "system", "content": "Answer only with JSON that matches this schema: " + json.dumps(schema)[:3000]}] + convo
        problem, out = None, None
        for temp in (float(body.get("temperature", 0.2)), 0.6):     # (one more try if the JSON didn't check out)
            raw = self.bot.llm.chat(convo, max_tokens=mt, temperature=temp, schema=grammar)
            try:
                out = json.loads(raw)
            except ValueError:
                problem = "the model's answer wasn't complete JSON (max_tokens may be too small)"
                continue
            problem = apitools.check(out, grammar)
            if not problem and tools and kind == "auto" and out.get("tool") != "none" and \
                    (out.get("tool"), json.dumps(out.get("input", {}), sort_keys=True)) in done_calls:
                # it asked for the very same call again (a small model can loop): it already has that result, so answer
                grammar = {"type": "object", "properties": {"tool": {"const": "none"}, "answer": {"type": "string"}}, "required": ["tool", "answer"]}
                problem = "it asked for the same tool call again"
                continue
            if not problem:
                break
        if problem:
            raise RuntimeError("The answer didn't match: %s." % problem)
        words_in = sum(len(m["content"].split()) for m in convo)
        base = {"id": "msg_" + secrets.token_hex(12), "type": "message", "role": "assistant", "model": "pi-ai-2", "stop_sequence": None,
                "pi_ai": {"checked_by": "json schema", "model": self.bot.llm.model_name}}
        if tools and kind != "none":
            if out.get("tool") == "none":
                text = str(out.get("answer", "")).strip()
                content, stop = [{"type": "text", "text": text}], "end_turn"
            else:
                text = json.dumps(out.get("input", {}))
                content, stop = [{"type": "tool_use", "id": "toolu_" + secrets.token_hex(12), "name": out["tool"], "input": out.get("input", {})}], "tool_use"
        else:
            text = json.dumps(out, ensure_ascii=False)
            content, stop = [{"type": "text", "text": text}], "end_turn"
        return dict(base, content=content, stop_reason=stop,
                    usage={"input_tokens": round(words_in * 1.3), "output_tokens": round(len(text.split()) * 1.3)})

    # ------------------------------------------------------------ voice (Piper reads aloud, Whisper listens)
    VOICE_PY = os.environ.get("VOICE_PYTHON", sys.executable)
    VOICE_DIR = os.environ.get("VOICE_DIR", os.path.expanduser("~/voice"))

    def voice_ready(self):
        """{"tts": bool, "stt": bool}: are Piper and Whisper installed (checked once, it takes a second)?"""
        if getattr(self, "_voice", None) is None:
            def can(mod):
                try:
                    return subprocess.run([self.VOICE_PY, "-c", "import %s" % mod], capture_output=True, timeout=30).returncode == 0
                except Exception:
                    return False
            self._voice = {"tts": os.path.exists(os.path.join(self.VOICE_DIR, "en_US-lessac-medium.onnx")) and (can("piper_tts") or can("piper")),
                           "stt": can("faster_whisper")}
        return self._voice

    def voice_run(self, what, arg, text=None, timeout=120, lang=None, hint=None):
        env = dict(os.environ, VOICE_DIR=self.VOICE_DIR)
        r = subprocess.run([self.VOICE_PY, os.path.join(HERE, "voice_worker.py"), what, arg] + ([lang or "en"] if lang or hint else []) + ([hint] if hint else []), input=(text or "").encode(), capture_output=True,
                           timeout=timeout, env=env, preexec_fn=lambda: os.nice(5))
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode("utf-8", "ignore").strip().splitlines()[-1][:200] if r.stderr else "the voice program stopped")
        return r.stdout.decode("utf-8", "ignore").strip()

    def _first_account_is(self, aid):
        """Is this the Pi's owner (the first account made on it)?"""
        A = getattr(self, "accounts", None)
        first = min(A.accounts, key=lambda a: a.get("created", 0), default=None) if A is not None and getattr(A, "accounts", None) else None
        return bool(first and aid and first["id"] == aid)

    def describe_picture(self, png):
        """👁️ The vision model says what's in a finished picture (only if the model can see)."""
        if not getattr(self.bot.llm, "backend", None):        # (right after starting, it doesn't know yet which AI server is running)
            self.bot.llm.check()
        if not self.chat.can_see():
            return None
        import chat as chatlib
        url = chatlib.small_picture(png, "image/png")
        if not url:
            return None
        with self.bot.llm.smart():
            return self.bot.llm.chat([{"role": "user", "content": [{"type": "text", "text": "List the main things in this picture in one short sentence."},
                                                                   {"type": "image_url", "image_url": {"url": url}}]}], max_tokens=60, temperature=0)

    def improve_prompt(self, idea):
        """Feature 116: a short idea ("a cool robot") becomes a detailed picture description, in under 40 words."""
        if not getattr(self.bot.llm, "backend", None):        # (right after starting it didn't know which AI server runs, so this failed)
            self.bot.llm.check()
        ex = self.picpractice.examples(2) if getattr(self, "picpractice", None) else []
        for shown in (["".join("Idea: %s\nDescription: %s\n\n" % (e["idea"], e["prompt"]) for e in ex)] if ex else []) + [""]:
            prompt = images.HELPER.replace("Idea: {idea}", (("Descriptions that worked well for OTHER ideas (don't copy them):\n" + shown) if shown else "")
                                           + "Idea: {idea}").format(idea=idea)       # 🎨 prompts that drew well (feature 150)
            try:
                out = self.bot.llm.ask(prompt, max_tokens=70, temperature=0.7)
            except Exception:
                return None
            out = out.strip().split("\n")[0].strip().strip('"').strip()
            out = re.sub(r"^(?:description|prompt)\s*:\s*", "", out, flags=re.I)
            # it must still be about the idea: with examples, the small AI sometimes copied an example instead
            # (picture practice caught a fox and a cat both turning into "a white soccer ball on green grass")
            if 10 <= len(out) and picpractice.score(idea, out) >= 0.5:
                return out[:300]
        return None

    def save_settings(self):
        write_json(SETTINGS_FILE, self.cfg)
        try:
            os.chmod(SETTINGS_FILE, 0o600)              # it can hold the email app password: only you can read it
        except OSError:
            pass

    # ------------------------------------------------------------ part 1
    def training(self):
        """Which course the math AI is learning right now. "auto" means the first course it hasn't mastered yet."""
        mode = self.cfg.get("math_course", "auto")
        if mode in ("1", "2", "3", "4", "5", "6"):
            return self.all_courses[int(mode) - 1]
        return next((c for c in self.all_courses if not c.state["mastered"]), self.all_courses[-1])

    def math_loop(self):
        hot = False
        while True:
            temp = selfmath.pi_temperature()
            if temp is not None:                  # rest if the Pi gets hot, until it's 8 °C cooler
                hot = temp >= 78 or (hot and temp > 70)
            for c in self.all_courses:
                c.hot = hot
            chatting = self.chat.busy or time.time() < self.bot.hold_until   # (an answer, or a chat in the last minute, or the API)
            if self.math.paused or hot or chatting:           # (it rests then, so the chat gets the whole Pi: memory speed too)
                time.sleep(0.5 if chatting else 2)
                continue
            course = self.training()
            try:
                course.round()
                if time.time() - course.saved_at > 300:
                    course.save()
            except Exception as e:
                print("math training error:", e, flush=True)
                time.sleep(5)

    def courses(self):
        out = []
        for n, c in enumerate(self.all_courses, 1):
            out.append({"n": n, "name": "Course 1: Adding & subtracting" if n == 1 else c.name,
                        "level": c.state["level"], "levels": len(self.levels_of(c)), "mastered": c.state["mastered"],
                        "training": self.training() is c})
        return out

    def math_status(self, course=None):
        course = course or self.all_courses.index(self.training()) + 1
        if course in (2, 3):
            m = self.all_courses[course - 1]
            with m.lock:
                st = m.state
                hist = st["history"]
                step = max(1, len(hist) // 400)
                per = sum(m.speed) / len(m.speed) if m.speed else None
                return {"course": course, "courses": self.courses(), "mode": self.cfg.get("math_course", "auto"), "pass": round(advmath.PASS * 100),
                        "level": st["level"], "levels": [l["name"] for l in m.levels], "mastered": st["mastered"], "round": st["round"],
                        "questions": st["questions"], "notebook": len(st["notebook"]), "tests": st["tests"][-300:],
                        "history": hist[::step], "level_ups": st["level_ups"], "seconds": round(st["seconds"]),
                        "paused": m.paused, "hot": m.hot, "temp": selfmath.pi_temperature(), "feed": list(m.feed)[:24],
                        "skills": m.skill_rows(), "size": m.model.size(),
                        "per_minute": round(60 / per * (advmath.BATCH + advmath.REVIEW)) if per else None}
        m = self.math
        with m.lock:
            st = m.state
            lv = st["level"]
            skills = [{"label": ("%s, %s" % ("adding" if o == "+" else "subtracting", ["no carrying", "1 carry", "2 carries", "3 carries"][c]
                                              if o == "+" else ["no borrowing", "1 borrow", "2 borrows", "3 borrows"][c])),
                       "acc": round(100 * st["skills"].get("%d%s%d" % (lv, o, c), 0.0))}
                      for o, c in m.skills_for(lv)]
            hist = st["history"]
            step = max(1, len(hist) // 400)
            per = sum(m.speed) / len(m.speed) if m.speed else None
            return {"course": 1, "courses": self.courses(), "mode": self.cfg.get("math_course", "auto"), "pass": round(selfmath.PASS * 100),
                    "level": lv, "levels": [l["name"] for l in selfmath.LEVELS], "mastered": st["mastered"], "round": st["round"],
                    "questions": st["questions"], "notebook": len(st["notebook"]), "tests": st["tests"][-300:],
                    "history": hist[::step], "level_ups": st["level_ups"], "seconds": round(st["seconds"]),
                    "paused": m.paused, "hot": m.hot, "temp": selfmath.pi_temperature(), "feed": list(m.feed)[:24], "skills": skills, "size": m.model.size(),
                    "per_minute": round(60 / per * (selfmath.BATCH + selfmath.REVIEW)) if per else None}

    # ------------------------------------------------------------ part 3
    def collapse_status(self):
        running = self.collapse_proc is not None and self.collapse_proc.is_alive()
        runs = []
        for path in sorted(glob.glob(os.path.join(RUNS, "*.json")), reverse=True)[:8]:
            r = read_json(path)
            if r:
                runs.append(r)
        return {"running": running, "runs": runs}

    def start_collapse(self, body):
        if self.collapse_proc is not None and self.collapse_proc.is_alive():
            raise ValueError("An experiment is already running.")
        settings = {"rounds": max(2, min(60, int(body.get("rounds", 6)))), "keep_real": bool(body.get("keep_real", False)),
                    "temperature": max(0.3, min(1.5, float(body.get("temperature", 0.9)))), "steps": 1500}
        path = os.path.join(RUNS, time.strftime("run-%Y%m%d-%H%M%S") + ".json")
        self.collapse_proc = multiprocessing.get_context("spawn").Process(target=collapse_job, args=(settings, path), daemon=True)   # a fresh, separate process
        self.collapse_proc.start()
        self.collapse_path = path
        for old in sorted(glob.glob(os.path.join(RUNS, "*.json")))[:-8]:   # keep the last 8 runs
            os.remove(old)

    def stop_collapse(self, why="you pressed Stop"):
        if self.collapse_proc is not None and self.collapse_proc.is_alive():
            self.collapse_proc.terminate()
            self.collapse_proc.join(5)
            r = read_json(self.collapse_path)
            if r:
                r["status"] = "stopped"
                r["why"] = why
                write_json(self.collapse_path, r)

    # ------------------------------------------------------------ part 2
    def chatbot_status(self):
        b = self.bot
        with b.lock:
            st = b.state
            return {"running": b.running, "connection": list(b.connection), "rounds": st["rounds"], "bad_questions": st["bad_questions"],
                    "with": st["with"], "without": st["without"], "history": st["history"][-300:], "feed": list(b.feed)[:15],
                    "notebook": st["notebook"][-8:][::-1], "notebook_size": len(st["notebook"]), "model": self.cfg["model"],
                    "stage": b.stage, "stage_seconds": round(time.time() - b.stage_since) if b.stage else None, "speed": b.llm.speed,
                    "paused_for_chat": time.time() < b.hold_until, "hot": b.hot, "temp": selfmath.pi_temperature(),
                    "load": round(os.getloadavg()[0], 1), "cores": os.cpu_count() or 4,
                    "settings": st["settings"], "result": compare(st["with"], st["without"]),
                    "runs": [dict(r, result=compare(r["with"], r["without"])) for r in st["runs"]]}


ERRORS = collections.deque(maxlen=50)          # 🐞 the last 50 server errors (feature 447): what broke and where, never what was asked
STARTED = time.time()


def note_error(path, e):
    tb = traceback.extract_tb(e.__traceback__)[-1:] if e.__traceback__ else []
    ERRORS.append({"time": time.time(), "path": path, "error": type(e).__name__, "where": "%s line %d" % (os.path.basename(tb[0].filename), tb[0].lineno) if tb else ""})


def _home_network(ip):
    import ipaddress
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        return a.is_private or a.is_loopback or a.is_link_local
    except ValueError:
        return False


WATCH = {"events": collections.deque(maxlen=20), "low": False}


def memory_watchdog(lab, floor_mb=350):
    """🧠 Feature 495: every 10 seconds, how much memory is free. Below 350 MB, the practice (self-training, the math AIs and the
    chatbot practice) pauses for a minute, so the chat and the Pi itself don't run out. It's noted on the health card."""
    while True:
        time.sleep(10)
        try:
            with open("/proc/meminfo") as f:
                info = {l.split(":")[0]: int(l.split()[1]) for l in f if ":" in l}
            free = info.get("MemAvailable", 0) // 1024
        except (OSError, ValueError, IndexError):
            continue
        low = free < floor_mb
        if low:
            lab.bot.hold_until = max(lab.bot.hold_until, time.time() + 60)
            if not WATCH["low"]:
                WATCH["events"].append({"time": time.time(), "free_mb": free, "what": "Practice paused: only %d MB of memory was free" % free})
                print(time.strftime("%Y-%m-%d %H:%M:%S"), "Memory watchdog: only %d MB free, practice paused" % free, flush=True)
        WATCH["low"] = low
        WATCH["free_mb"] = free


def uptime_tick(folder):
    """⏱️ Feature 446: every 5 minutes, adds 5 minutes to today's "up" time (in data/uptime.json), so the status page can show
    how much of each day the Pi AI was running."""
    path = os.path.join(folder, "uptime.json")
    while True:
        time.sleep(300)
        try:
            try:
                with open(path) as f:
                    d = json.load(f)
            except (OSError, ValueError):
                d = {}
            day = time.strftime("%Y-%m-%d")
            d[day] = min(1440, d.get(day, 0) + 5)
            d = dict(sorted(d.items())[-60:])
            with open(path + ".tmp", "w") as f:
                json.dump(d, f)
            os.replace(path + ".tmp", path)
        except OSError:
            pass


def public_status(lab):
    """🟢 Feature 445: what anyone on the network can see: up, busy (answering) or training. No names, no questions."""
    busy = bool(getattr(lab.chat, "busy", None))
    training = bool(getattr(lab.bot, "running", False)) or bool((getattr(getattr(lab, "train", None), "state", None) or {}).get("settings", {}).get("enabled"))
    days = {}
    try:
        with open(os.path.join(DATA, "uptime.json")) as f:
            days = json.load(f)
    except (OSError, ValueError, AttributeError):
        pass
    week = [time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400 * k)) for k in range(6, -1, -1)]
    return {"up": True, "state": "busy" if busy else "training" if training else "ready", "since": STARTED,
            "uptime_seconds": int(time.time() - STARTED), "week": [{"day": d, "minutes": days.get(d, 0)} for d in week],
            "errors_today": sum(1 for e in ERRORS if time.strftime("%Y-%m-%d", time.localtime(e["time"])) == time.strftime("%Y-%m-%d"))}


def status_page(st):
    word = {"ready": ("🟢", "Ready"), "busy": ("🟡", "Busy answering a question"), "training": ("🔵", "Practising (self-training)")}[st["state"]]
    up = st["uptime_seconds"]
    bars = "".join('<div title="%s: %d min" style="flex:1;background:#e5e7eb;height:60px;display:flex;align-items:flex-end"><div style="width:100%%;'
                   'height:%d%%;background:#16a34a"></div></div>' % (d["day"], d["minutes"], round(100 * d["minutes"] / 1440)) for d in st["week"])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="refresh" content="30"><title>Pi AI status</title><style>body{font-family:system-ui,sans-serif;max-width:560px;margin:40px auto;'
            'padding:0 16px;color:#0f172a}h1{font-size:28px}.big{font-size:22px}.muted{color:#64748b;font-size:14px}</style></head><body>'
            '<h1>Pi AI status</h1><p class="big">%s %s</p><p>Up for %dh %dm (since the Pi AI last started).</p>'
            '<p class="muted">Running time, the last 7 days (each bar is one day):</p><div style="display:flex;gap:6px">%s</div>'
            '<p class="muted">Server errors today: %d. This page updates every 30 seconds. <a href="/">Open Pi AI</a></p></body></html>'
            % (word[0], word[1], up // 3600, up % 3600 // 60, bars, st["errors_today"]))


def model_cards(lab):
    """🃏 Feature 449: one card per model: what it's for, its size on disk, how much it reads at once and its speed."""
    llm = lab.bot.llm
    cards = []
    names = []
    r = getattr(llm, "router", None)
    if r:
        names = [("⚡ Fast", r.get("fast")), ("🧠 Smart", r.get("smart"))]
    else:
        names = [("🧠 Main", getattr(llm, "model_name", None))]
    folder = os.path.expanduser("~/llm/models")
    for label, name in names:
        if not name:
            continue
        size = None
        for root in (folder, os.path.expanduser("~/llm")):
            for f in (os.listdir(root) if os.path.isdir(root) else []):
                if f.startswith(str(name)) and f.endswith(".gguf") and "mmproj" not in f:
                    size = os.path.getsize(os.path.join(root, f))
        params = re.search(r"(\d+(?:\.\d+)?)b", str(name).lower())
        cards.append({"label": label, "name": name, "size": size, "params": params.group(1) + " billion" if params else None,
                      "use": "Quick answers, follow-ups and checks" if "Fast" in label else "Most answers, files, code, pictures and thinking",
                      "speed": llm.speed if label != "⚡ Fast" else None})
    img = os.path.isdir(os.path.expanduser("~/llm/sd"))
    cards.append({"label": "🎨 Image", "name": "Stable Diffusion (stable-diffusion.cpp)" if img else "not installed",
                  "use": "Drawing pictures (slow on a Pi: minutes per picture)", "size": None, "params": None, "speed": None})
    return {"cards": cards}


def share_page(snap, tok=""):
    import html as H

    def md(t):
        t = H.escape(t)
        t = re.sub(r"```(\w*)\n(.*?)```", lambda m: "<pre>%s</pre>" % m.group(2), t, flags=re.S)
        t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
        return t.replace("\n", "<br>")
    rows = "".join('<div class="you">%s</div><div class="ai">%s</div>' % (H.escape(m["you"]), md(m["a"] or "")) for m in snap["messages"])
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s · shared from Pi AI</title><style>body{font-family:system-ui,sans-serif;max-width:760px;margin:30px auto;padding:0 14px;color:#0f172a}'
            '.you{background:#e0e7ff;padding:10px 14px;border-radius:14px;margin:18px 0 6px auto;max-width:80%%;width:fit-content;white-space:pre-wrap}'
            '.ai{padding:6px 2px;line-height:1.55}pre{background:#0f172a;color:#e2e8f0;padding:10px;border-radius:8px;overflow:auto}'
            '.muted{color:#64748b;font-size:13px}</style></head><body><h1 style="font-size:22px">%s</h1>'
            '<p class="muted">A read-only copy shared from Pi AI on %s. It only opens on the same home network.</p>'
            '<p><a href="/?copy=%s" style="display:inline-block;background:#4f46e5;color:#fff;padding:9px 14px;border-radius:10px;text-decoration:none">'
            '💬 Continue in my own copy</a> <span class="muted">(signs you in to Pi AI; the person who shared it won\'t see your messages)</span></p>%s</body></html>'
            % (H.escape(snap["title"]), H.escape(snap["title"]), time.strftime("%d %b %Y", time.localtime(snap["shared"])), H.escape(tok), rows))


def art_share_page(snap, tok):
    """🔀 A shared artifact: the page (in a locked frame) with a Remix button (feature 604)."""
    import html as H
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s · shared from Pi AI</title><style>html,body{margin:0;height:100%%;font-family:system-ui,sans-serif}'
            '.bar{display:flex;gap:10px;align-items:center;padding:8px 12px;background:#0f172a;color:#e2e8f0;font-size:14px;flex-wrap:wrap}'
            '.bar b{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.bar a{background:#4f46e5;color:#fff;padding:6px 12px;border-radius:8px;text-decoration:none;white-space:nowrap}'
            'iframe{border:0;width:100%%;height:calc(100%% - 46px);display:block}</style></head><body>'
            '<div class="bar"><b>%s</b><a href="/?remix=%s">🔀 Remix in my own chat</a></div>'
            '<iframe src="/share/%s?raw=1" sandbox="allow-scripts allow-forms allow-modals" title="%s"></iframe></body></html>'
            % (H.escape(snap["title"]), H.escape(snap["title"]), H.escape(tok), H.escape(tok), H.escape(snap["title"])))


def digest_text(lab):
    """📧 Feature 30: "What I learned today" as a plain email."""
    r = lab.train.report()
    lines = ["Good morning! Here's what Pi AI's self-training did overnight (since midnight).", "",
             "New checked facts: %d" % r["facts"], "Right on new questions: %s" % ("%d%%" % round(100 * r["score"][0] / r["score"][1]) if r["score"][1] else "-"),
             "Old mistakes fixed: %d" % len(r["fixed"]), ""]
    if r["new_unknown"]:
        lines += ["New things it didn't know:"] + ["- %s %s (%s)" % (f["q"], f["a"], f.get("url") or f["title"]) for f in r["new_unknown"]] + [""]
    if r["fixed"]:
        lines += ["Mistakes it fixed:"] + ["- %s %s" % (f["q"], f["a"]) for f in r["fixed"]] + [""]
    return "\n".join(lines + ["(Turn this email off in Pi AI: Self-training → Training settings.)"])


AUTOTUNE = {"running": False, "log": [], "last": None}


def autotune_job(lab):
    """⚙️ Feature 499: try llama.cpp settings on a temporary second server and keep the fastest one that's still right."""
    import autotune
    if AUTOTUNE["running"]:
        return
    AUTOTUNE.update(running=True, log=[])
    try:
        exe = os.environ.get("PI_LLAMA_BIN", os.path.expanduser("~/llama.cpp/build/bin/llama-server"))
        model = os.environ.get("PI_LLAMA_MODEL") or autotune.model_path()
        if not os.path.exists(exe) or not model:
            raise RuntimeError("couldn't find llama-server or the model (run setup-llamacpp.sh)")
        r = autotune.run(exe, model, log=lambda line: AUTOTUNE["log"].append(line))
        before = autotune.current()
        if r["best"] and r["best"]["args"] != before:
            autotune.save(r["best"])
            r["changed"] = "Saved %s (it was %s). It's used from the AI server's next start: sudo systemctl restart llamaserver" % (
                " ".join(r["best"]["args"]), " ".join(before))
        else:
            r["changed"] = None
        AUTOTUNE["last"] = r
        with open(os.path.join(DATA, "autotune.json"), "w") as f:
            json.dump(r, f)
    except Exception as e:
        AUTOTUNE["last"] = {"error": str(e)[:200], "time": time.time()}
    finally:
        AUTOTUNE["running"] = False


def picpractice_loop(lab):
    """🎨 Between 1 and 5 at night (if it's turned on): a picture practice round every 20 minutes, when nobody's chatting or drawing."""
    while True:
        time.sleep(1200)
        t = time.localtime()
        if lab.cfg.get("picture_practice") and 1 <= t.tm_hour < 5 and not lab.chat.busy and lab.images.ready()[0] and not lab.images.queue \
                and lab.chat.can_see():
            try:
                lab.picpractice.round(lab.images, lab.improve_prompt)
            except Exception as e:
                print(time.strftime("%Y-%m-%d %H:%M:%S"), "Picture practice didn't work:", repr(e)[:200], flush=True)


def autotune_loop(lab):
    """At about 3:30 at night (if it's turned on), once a day, when nobody is chatting."""
    while True:
        time.sleep(600)
        t = time.localtime()
        last = (AUTOTUNE["last"] or {}).get("time", 0)
        if lab.cfg.get("autotune_nightly") and t.tm_hour == 3 and time.time() - last > 20 * 3600 and not lab.chat.busy:
            autotune_job(lab)


def digest_loop(lab):
    """Sends the report once each morning, between 7:00 and 8:00 (Pi time), if an address is set."""
    while True:
        time.sleep(60)
        s = lab.train.state["settings"]
        today = time.strftime("%Y-%m-%d")
        if not s.get("digest") or s.get("digest_sent") == today or not 7 <= time.localtime().tm_hour < 8:
            continue
        s["digest_sent"] = today
        text = digest_text(lab)
        try:
            if lab.accounts and lab.accounts.send.email_ready():
                lab.accounts.send.notice(s["digest"], "☀️ What Pi AI learned last night", text)
            else:
                print("[TEST MODE] the morning report would be emailed to %s (email isn't set up):\n%s" % (accounts.mask_email(s["digest"]), text), flush=True)
        except Exception as e:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "The morning report email didn't send:", repr(e)[:200], flush=True)


def pi_health(lab):
    """What the Pi health card shows. Each part is read from Linux itself; anything it can't read is left out."""
    out = {}
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            out["temp_c"] = round(int(f.read().strip()) / 1000, 1)
    except (OSError, ValueError):
        pass
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":")
                mem[k] = int(v.split()[0])
        out["mem_used_mb"], out["mem_total_mb"] = round((mem["MemTotal"] - mem["MemAvailable"]) / 1024), round(mem["MemTotal"] / 1024)
    except (OSError, KeyError, ValueError):
        pass
    try:
        out["load"] = [round(x, 2) for x in os.getloadavg()]
        out["cores"] = os.cpu_count()
    except OSError:
        pass
    try:
        du = shutil.disk_usage(DATA)
        out["disk_free_gb"], out["disk_total_gb"] = round(du.free / 1e9, 1), round(du.total / 1e9, 1)
    except OSError:
        pass
    try:
        with open("/proc/uptime") as f:
            out["uptime_h"] = round(float(f.read().split()[0]) / 3600, 1)
    except (OSError, ValueError):
        pass
    if not lab.bot.llm.model_name:
        try:
            lab.bot.llm.check()                                  # (its name is only known after the first check)
        except Exception:
            pass
    out["model"], out["speed"] = lab.bot.llm.model_name, lab.bot.llm.speed
    out["watchdog"] = {"free_mb": WATCH.get("free_mb"), "low": WATCH["low"], "events": list(WATCH["events"])[-5:]}
    out["speeds"] = list(getattr(lab.bot.llm, "speeds", []))[-40:]       # ⏱️ the last answers' speeds (feature 498)
    try:                                                     # 📏 how much the model can read at once (llama.cpp tells us)
        if getattr(lab.bot.llm, "backend", "") == "llamacpp":
            with urllib.request.urlopen(lab.bot.llm.url() + "/props" + ("?model=fast" if getattr(lab.bot.llm, "router", None) else ""), timeout=3) as r:
                pr = json.load(r)
            out["context"] = (pr.get("default_generation_settings") or {}).get("n_ctx") or pr.get("n_ctx")
    except Exception:
        pass
    out["disk_writes"] = dict(lab.chat.disk)                 # 💾 SD card care: chat saves written, and saves folded into a later write
    return out


class Handler(BaseHTTPRequestHandler):
    lab = None

    def log_message(self, *a):
        pass

    def _device_sids(self):
        """🔁 Feature 350: the accounts signed in on this browser (up to 4), kept in their own HttpOnly cookie."""
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sids":
                return [x for x in v.split(".") if re.fullmatch(r"[\w-]{20,64}", x)][:4]
        return []

    def _sids_cookie(self, sids):
        return "sids=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d" % (".".join(sids[:4]), accounts.SESSION_DAYS * 86400)

    def _send(self, code, body, ctype="application/json", cookie=None, keep=True, extra_cookie=None):
        data = body if isinstance(body, bytes) else json.dumps(body, separators=(",", ":")).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        if cookie is not None:              # the sign-in cookie: hidden from the page's code (HttpOnly), never sent to other sites
            self.send_header("Set-Cookie", "sid=%s; HttpOnly; SameSite=Strict; Path=/%s"
                             % (cookie, "; Max-Age=%d" % (accounts.SESSION_DAYS * 86400 if cookie else 0) if keep or not cookie else ""))
            # (a guest's cookie has no Max-Age, so the browser forgets it as soon as it closes)
        if extra_cookie:
            self.send_header("Set-Cookie", extra_cookie)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _sid(self):
        for part in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == "sid":
                return v
        return None

    def _who(self):
        """The signed-in account, or None."""
        lab = self.lab
        s = lab.accounts.session(self._sid()) if lab.accounts else None
        if s:
            lab.accounts.seen(self._sid(), self.headers.get("User-Agent"))   # (for the 📱 signed-in devices list)
        return s

    def _need_login(self):
        return self._send(401, {"error": "Please sign in first.", "login": True})

    def do_GET(self):
        path = urlparse(self.path).path
        lab = self.lab
        try:
            if path == "/api/health":                        # 🩺 the Pi's health: temperature, memory, disk, load, model speed
                if not self._who():
                    return self._need_login()
                return self._send(200, pi_health(lab))
            if path == "/api/me/export":                     # ⬇️ download my data (signed-in accounts only)
                s_ = self._who()
                if not s_ or s_.get("guest"):
                    return self._send(401, {"error": "Sign in with an account to download its data."})
                data = dict(lab.chat.export(s_["aid"]), account=lab.accounts.me(s_))
                lab.accounts.audit(s_["aid"], "⬇️ Downloaded all your data")
                body_ = json.dumps(data, indent=1, ensure_ascii=False).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Disposition", 'attachment; filename="pi-ai-my-data.json"')
                self.send_header("Content-Length", str(len(body_)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body_)
                return
            if path.startswith("/share/"):                    # 🔗 a shared chat: read-only, and only on your home network
                if not _home_network(self.client_address[0]):
                    return self._send(403, "<h1>Shared chats only open on the same home network as the Pi.</h1>".encode(), "text/html; charset=utf-8")
                snap = lab.chat.shared(path[len("/share/"):])
                if not snap:
                    return self._send(404, "<h1>This shared chat isn't shared any more.</h1>".encode(), "text/html; charset=utf-8")
                if "html" in snap and "raw=1" not in (urlparse(self.path).query or ""):
                    return self._send(200, art_share_page(snap, path[len("/share/"):]).encode(), "text/html; charset=utf-8")
                if "html" in snap:                            # an artifact: its page, walled off from Pi AI (a sandbox with no cookies)
                    body_ = snap["html"].encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Security-Policy", "sandbox allow-scripts allow-forms allow-modals; default-src 'self' 'unsafe-inline' data: blob:")
                    self.send_header("Content-Length", str(len(body_)))
                    self.end_headers()
                    self.wfile.write(body_)
                    return
                return self._send(200, share_page(snap, path[len("/share/"):]).encode(), "text/html; charset=utf-8")
            if path in ("/api/status", "/status"):             # 🟢 up, busy or training (no private info), and uptime
                st = public_status(lab)
                if path == "/status":
                    return self._send(200, status_page(st).encode(), "text/html; charset=utf-8")
                return self._send(200, st)
            if path == "/api/models":                         # 🃏 model cards
                if not self._who():
                    return self._need_login()
                return self._send(200, model_cards(lab))
            if path == "/api/workbench/eval":                 # 🧪 an evaluation's progress and results
                s_ = self._who()
                if not s_:
                    return self._need_login()
                return self._send(200, lab.workbench.view(s_["aid"]))
            if path in ("/api/update", "/api/hooks"):         # ⬆️ updates and 🪝 hooks: the Pi's owner only, from home
                s_ = self._who()
                if not s_:
                    return self._need_login()
                if not self._pi_owner(s_):
                    return self._send(403, {"error": "Only the Pi's owner (the first account made on it) can do this, from the home network."})
                if path == "/api/hooks":
                    return self._send(200, {"folder": updater.HOOKS, "events": updater.EVENTS, "hooks": updater.hooks(), "runs": updater.RUNS[:10],
                                            "versions": updater.versions()})
                return self._send(200, updater.check(fetch="check=1" in (urlparse(self.path).query or "")))
            if path == "/api/evals":                          # 📈 the test sets' score history
                if not self._who():
                    return self._need_login()
                return self._send(200, {"history": lab.evals.history()[-60:], "running": lab.evals.running, "progress": lab.evals.progress})
            if path == "/api/errors":                         # 🐞 error reports (no questions or answers in them)
                if not self._who():
                    return self._need_login()
                return self._send(200, {"errors": list(ERRORS)[::-1]})
            if path == "/api/artifacts":                      # 🎨 every artifact in your chats, searchable
                s_ = self._who()
                if not s_:
                    return self._need_login()
                return self._send(200, {"artifacts": lab.chat.artifacts(s_["aid"], parse_qs(urlparse(self.path).query).get("q", [""])[0])})
            if path == "/mcp":                                # (no server-sent events stream: answers come back with each POST)
                self.send_response(405); self.send_header("Allow", "POST"); self.send_header("Content-Length", "0"); self.end_headers()
                return
            if path in ("/", "/index.html"):
                with open(os.path.join(HERE, "index.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if path in ("/manifest.json", "/sw.js", "/icon-192.png", "/icon-512.png"):     # installing it as an app
                with open(os.path.join(HERE, path[1:]), "rb") as f:
                    return self._send(200, f.read(), {"/manifest.json": "application/manifest+json", "/sw.js": "text/javascript"}.get(path, "image/png"))
            if path == "/api/math":
                c = parse_qs(urlparse(self.path).query).get("course", [""])[0]
                return self._send(200, lab.math_status(int(c) if c in ("1", "2", "3") else None))
            if path == "/api/collapse":
                return self._send(200, lab.collapse_status())
            if path == "/api/chatbot":
                return self._send(200, lab.chatbot_status())
            if path == "/api/voice":
                return self._send(200, lab.voice_ready())
            if path.startswith(("/v1/files", "/v1/messages/batches", "/v1/images")):   # 📎📦🎨 files, batches and pictures (with an API key)
                return self._api_get(path)
            if path == "/v1/models":
                if not lab.bot.llm.model_name:
                    lab.bot.llm.check()
                return self._send(200, {"data": [{"type": "model", "id": "pi-ai-2", "display_name": "Pi AI 2.0 (%s)" % (lab.bot.llm.model_name or "not connected")}]})
            if path == "/api/about":                          # the About page: model card, scores, what's new
                bench = read_json(os.path.join(DATA, "bench.json")) or read_json(os.path.join(HERE, "bench", "scores.json"))
                news = []
                try:
                    with open(os.path.join(HERE, "docs", "06-build-log.md"), encoding="utf-8") as f:
                        news = [l[4:].strip() for l in f if l.startswith("### ")][-12:][::-1]
                except OSError:
                    pass
                ok, why = lab.images.ready()
                if not lab.bot.llm.model_name:
                    lab.bot.llm.check()                        # (the name is only known after the first question otherwise)
                return self._send(200, {"model": lab.bot.llm.model_name, "speed": lab.bot.llm.speed, "cache": lab.bot.llm.cache, "bench": bench, "news": news,
                                        "images": ok, "vision": lab.chat.can_see(), "facts": len(lab.train.state["facts"]),
                                        "version": "2.0 (in progress)"})
            if path == "/api/train":
                return self._send(200, dict(lab.train.status(), brain=lab.brain.status()))
            if path == "/api/brains":                          # 🧠 your tiny brains (features 21-23)
                s_ = self._who()
                if not s_:
                    return self._need_login()
                return self._send(200, {"brains": lab.chat.brains_status(s_["aid"])})
            if path in ("/api/kiwix", "/api/kiwix/info"):    # 📴 offline Wikipedia (feature 301)
                if not self._who():
                    return self._need_login()
                import kiwix
                if path == "/api/kiwix/info":
                    return self._send(200, {"available": kiwix.available(), "files": kiwix.info() if kiwix.files() else [], "folder": kiwix.DIRS[0],
                                            "first": lookup.OFFLINE["first"]})
                qs = parse_qs(urlparse(self.path).query)
                try:
                    body_, mime = kiwix.raw(qs.get("zim", [""])[0], qs.get("path", [""])[0])
                except Exception:
                    return self._send(404, {"error": "not in your offline copy"})
                return self._send(200, body_, mime if mime.startswith(("text/", "image/")) else "application/octet-stream")
            if path in ("/api/files", "/api/file"):
                s = self._who()
                if not s:
                    return self._need_login()
                if path == "/api/files":
                    return self._send(200, {"files": lab.files.list(s["aid"]), "kinds": sorted(files.KINDS), "max_mb": files.MAX_BYTES // 1048576})
                fid = parse_qs(urlparse(self.path).query).get("id", [""])[0]
                if parse_qs(urlparse(self.path).query).get("preview"):     # 👁️ a text preview of any file (feature 551)
                    got = lab.files.get(s["aid"], fid)
                    if not got:
                        return self._send(404, {"error": "not found"})
                    info, parts = got
                    return self._send(200, {"name": info["name"], "kind": info["kind"], "pages": info.get("pages"),
                                            "text": "\n\n".join(("— %s —\n" % lb if len(parts) > 1 else "") + t for lb, t in parts)[:6000]})
                data = lab.files.raw(s["aid"], fid)
                info = next((f for f in lab.files.list(s["aid"]) if f["id"] == fid), None)
                if data is None or not info:
                    return self._send(404, {"error": "That file isn't here."})
                self.send_response(200)
                self.send_header("Content-Type", info.get("mime") or "application/octet-stream")
                self.send_header("Content-Disposition", 'attachment; filename="%s"' % re.sub(r'[^\w. -]', "_", info["name"]))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return
            if path in ("/api/images", "/api/image"):
                s = self._who()
                if not s:
                    return self._need_login()
                me = s["aid"]
                if path == "/api/image":                   # one picture (only your own)
                    q = parse_qs(urlparse(self.path).query)
                    pid = q.get("id", [""])[0]
                    png = lab.images.preview(me, q["preview"][0]) if q.get("preview") else lab.images.picture(me, pid)   # 👀 a preview while it draws
                    if png is None:
                        return self._send(404, {"error": "That picture isn't here."})
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Cache-Control", "no-store" if q.get("preview") else "private, max-age=86400")
                    if q.get("download"):
                        self.send_header("Content-Disposition", 'attachment; filename="pi-ai-%s.png"' % pid)
                    self.send_header("Content-Length", str(len(png)))
                    self.end_headers()
                    self.wfile.write(png)
                    return
                ok, why = lab.images.ready()
                with lab.images.lock:
                    jobs = [lab.images.public(j) for j in lab.images.jobs.values() if j["owner"] == me][-20:][::-1]
                return self._send(200, {"ready": ok, "why": why, "jobs": jobs, "gallery": lab.images.gallery(me),
                                        "queue": len(lab.images.queue), "speed": lab.images.speed, "styles": list(images.STYLES),
                                        "sizes": list(images.SIZES), "qualities": list(images.QUALITY)})
            if path == "/api/train/replay":                   # 📼 any day's practice questions and checks (feature 34)
                if not self._who():
                    return self._need_login()
                day = (parse_qs(urlparse(self.path).query).get("day") or [""])[0]
                return self._send(200, {"days": lab.train.practice_days(), "items": lab.train.practice_day(day)[:400] if day else []})
            if path == "/api/train/export":
                if not self._who():
                    return self._need_login()
                body = json.dumps(lab.train.export()).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Disposition", 'attachment; filename="pi-ai-memory.json"')
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if path == "/api/auth/device":                         # 🔁 the accounts you can switch to here
                if not lab.accounts:
                    return self._send(200, {"accounts": []})
                cur, out = self._who(), []
                for x in self._device_sids():
                    s_ = lab.accounts.session(x)
                    if s_ and not s_.get("guest") and all(o["aid"] != s_["aid"] for o in out):
                        p_ = lab.accounts.me(s_)
                        out.append({"aid": s_["aid"], "name": p_.get("name") or s_["username"], "username": s_["username"],
                                    "avatar": p_.get("avatar"), "current": bool(cur and cur["aid"] == s_["aid"])})
                return self._send(200, {"accounts": out})
            if path == "/api/me":
                if not lab.accounts:
                    return self._send(200, {"signed_in": False, "error": lab.accounts_error})
                s = self._who()
                return self._send(200, dict(lab.accounts.me(s), signed_in=True, stats=lab.chat.stats_of(s["aid"])) if s else
                                  {"signed_in": False, "email_ready": lab.accounts.send.email_ready()})
            if path == "/api/chat":
                s = self._who()
                if not s:
                    return self._need_login()
                cid = parse_qs(urlparse(self.path).query).get("id", [""])[0]
                return self._send(200, lab.chat.status(s["aid"], cid or None))
            return self._send(404, {"error": "not found"})
        except Exception as e:
            print("error on", path, e, "\n" + "".join(traceback.format_exc().splitlines(True)[-6:]), flush=True)
            note_error(path, e)
            return self._send(500, {"error": str(e)})

    def _account_post(self, path, body):
        """Signing in and out, and Settings. Errors a person caused (a wrong code...) come back as 400 with a message."""
        lab, A = self.lab, self.lab.accounts
        if not A:
            return self._send(503, {"error": lab.accounts_error})
        try:
            if path == "/api/auth/email":                          # layer 1: send a code to your email
                return self._send(200, A.start_email(body.get("email")))
            if path == "/api/auth/email/verify":                   # ...type it in: see your accounts
                return self._send(200, A.verify_email(body.get("token"), body.get("code")))
            if path in ("/api/auth/signup", "/api/auth/login", "/api/auth/2fa"):
                if path == "/api/auth/signup":
                    r = A.signup(body.get("token"), body.get("username"), body.get("password"))
                elif path == "/api/auth/login":                    # layer 2: the account's password
                    r = A.login(body.get("token"), str(body.get("account", "")), body.get("password"))
                else:                                              # layer 3 (if it's on): two-step verification
                    r = A.verify_2fa(body.get("token"), body.get("code"))
                if "session" in r:                                 # (kept in this browser's account list, for quick switching)
                    sids = [r["session"]] + [x for x in self._device_sids() if A.session(x) and A.session(x)["aid"] != A.session(r["session"])["aid"]]
                    return self._send(200, {"signed_in": True, "username": r["username"]}, cookie=r["session"], extra_cookie=self._sids_cookie(sids))
                return self._send(200, r)
            if path == "/api/auth/guest":                          # no account: nothing is saved
                r = A.guest()
                return self._send(200, {"signed_in": True, "guest": True}, cookie=r["session"], keep=False)
            if path == "/api/auth/logout":
                old = self._sid()
                A.logout(old)
                rest = [x for x in self._device_sids() if x != old and A.session(x)]
                # (another account still signed in on this browser takes over, like switching to it)
                return self._send(200, {"signed_in": bool(rest), "others": len(rest)}, cookie=rest[0] if rest else "", extra_cookie=self._sids_cookie(rest))
            if path == "/api/auth/switch":                         # 🔁 one tap to another account signed in on this browser
                for x in self._device_sids():
                    s_ = A.session(x)
                    if s_ and s_["aid"] == str(body.get("aid", "")) and not s_.get("guest"):
                        A.audit(s_["aid"], "switched to this account on this browser")
                        return self._send(200, {"signed_in": True, "username": s_["username"]}, cookie=x)
                raise accounts.AuthError("That account isn't signed in on this browser any more. Sign in again.")
            s = self._who()
            if not s:
                return self._need_login()
            if s.get("guest"):
                raise accounts.AuthError("Guests don't have settings. Create an account to keep your chats and settings.")
            if path == "/api/me/update":
                me = A.update(s, body)
                lab.chat.set_profile(s["aid"], A.profile(s))      # the AI now knows what you told it
                return self._send(200, me)
            if path == "/api/me/avatar/ai":
                return self._send(200, lab.ai_avatar(body.get("description")))
            if path == "/api/me/password":
                return self._send(200, A.change_password(s, body.get("old"), body.get("new")))
            if path == "/api/me/email":
                return self._send(200, A.start_email_change(s, body.get("email")))
            if path == "/api/me/email/verify":
                return self._send(200, A.finish_email_change(s, body.get("token"), body.get("code")))
            if path == "/api/me/2fa":
                return self._send(200, A.start_2fa(s, body.get("method")))
            if path == "/api/me/2fa/phone":
                return self._send(200, A.send_phone_test(s, body.get("token")))
            if path == "/api/me/2fa/verify":
                return self._send(200, A.finish_2fa(s, body.get("token"), body.get("code")))
            if path == "/api/me/2fa/off":
                return self._send(200, A.turn_off_2fa(s, body.get("password")))
            if path == "/api/me/delete":
                A.delete(s, body.get("password"))
                return self._send(200, {"signed_in": False}, cookie="")
            return self._send(404, {"error": "not found"})
        except accounts.AuthError as e:
            return self._send(400, {"error": str(e)})

    def _mcp(self):
        origin = self.headers.get("Origin")
        if origin and urlparse(origin).netloc != self.headers.get("Host"):   # (a web page on another site can't use it)
            return self._send(403, mcp._err(None, -32000, "Requests from other websites aren't allowed."))
        key = self.headers.get("x-api-key") or (self.headers.get("Authorization") or "").replace("Bearer ", "").strip()
        owner, err = self.lab.apikeys.check(key)
        if err:
            return self._send(err[0], mcp._err(None, -32001, err[1]))
        n = int(self.headers.get("Content-Length") or 0)
        if n > 300000:
            return self._send(413, mcp._err(None, -32600, "That request is too big."))
        code, answer = mcp.handle_body(self.lab, self.rfile.read(n) if n else b"")
        if answer is None:
            return self._send(code, b"")
        return self._send(code, answer)

    def _pi_owner(self, s):
        """The first account made on this Pi, asking from the home network."""
        A = self.lab.accounts
        first = min(A.accounts, key=lambda a: a.get("created", 0), default=None) if getattr(A, "accounts", None) else None
        return bool(first and first["id"] == s["aid"] and _home_network(self.client_address[0]))

    def _api_owner(self):
        key = self.headers.get("x-api-key") or (self.headers.get("Authorization") or "").replace("Bearer ", "").strip()
        owner, err = self.lab.apikeys.check(key)
        if err:
            self._send(err[0], {"type": "error", "error": {"type": "authentication_error" if err[0] == 401 else "rate_limit_error", "message": err[1]}})
            return None
        return owner

    def _api_get(self, path, delete=False):
        lab = self.lab
        owner = self._api_owner()
        if not owner:
            return
        nf = lambda what: self._send(404, {"type": "error", "error": {"type": "not_found_error", "message": "No %s with that id." % what}})
        if path == "/v1/files" and not delete:
            return self._send(200, {"data": [apifiles.file_info(i) for i in lab.files.list(owner)][:100], "has_more": False})
        m_ = re.match(r"/v1/files/(\w+)(/content)?$", path)
        if m_:
            info = next((i for i in lab.files.list(owner) if i["id"] == m_.group(1)), None)
            if not info:
                return nf("file")
            if delete:
                lab.files.delete(owner, info["id"])
                return self._send(200, {"id": info["id"], "type": "file_deleted"})
            if m_.group(2):
                data = lab.files.raw(owner, info["id"])
                if data is None:
                    return self._send(409, {"type": "error", "error": {"type": "invalid_request_error", "message": "Sign in to Pi AI in a browser first, so the file can be unlocked."}})
                return self._send(200, data, ctype=info.get("mime") or "application/octet-stream")
            return self._send(200, apifiles.file_info(info))
        m_ = re.match(r"/v1/images/(\w+)(/content)?$", path)
        if m_ and not delete:                                  # 🎨 a picture's progress, then the PNG
            job = lab.images.jobs.get(m_.group(1))
            if not job or job.get("owner") != owner:
                return nf("picture")
            if m_.group(2):
                if job["status"] != "done":
                    return self._send(409, {"type": "error", "error": {"type": "invalid_request_error", "message": "The picture isn't ready yet (%s)." % job["status"]}})
                png = lab.images.picture(owner, job["id"])
                if png is None:
                    return self._send(409, {"type": "error", "error": {"type": "invalid_request_error", "message": "Sign in to Pi AI in a browser first, so the picture can be unlocked."}})
                return self._send(200, png, ctype="image/png")
            pub = lab.images.public(job)
            return self._send(200, {"type": "image_job", "id": job["id"], "status": job["status"], "eta_seconds": pub.get("eta"), "error": job.get("error"),
                                    "prompt": job.get("prompt"), "size": job.get("size"), "seed": job.get("seed"),
                                    "content_url": "/v1/images/%s/content" % job["id"] if job["status"] == "done" else None,
                                    "label": "AI-made" if job["status"] == "done" else None})
        if path == "/v1/messages/batches" and not delete:
            return self._send(200, {"data": lab.batches.list(owner), "has_more": False})
        m_ = re.match(r"/v1/messages/batches/(\w+)(/results)?$", path)
        if m_ and not delete:
            b = lab.batches.get(owner, m_.group(1))
            if not b:
                return nf("batch")
            if m_.group(2):
                if not b["ended"]:
                    return self._send(409, {"type": "error", "error": {"type": "invalid_request_error", "message": "The batch hasn't finished yet."}})
                return self._send(200, lab.batches.results(b).encode(), ctype="application/x-jsonl")
            return self._send(200, lab.batches.view(b))
        return self._send(404, {"type": "error", "error": {"type": "not_found_error", "message": "Unknown API address."}})

    def do_DELETE(self):
        path = urlparse(self.path).path
        if path.startswith("/v1/files/"):
            return self._api_get(path, delete=True)
        return self._send(404, {"error": "Not found."})

    def _api(self, path):
        lab = self.lab
        key = self.headers.get("x-api-key") or (self.headers.get("Authorization") or "").replace("Bearer ", "").strip()
        owner, err = lab.apikeys.check(key)
        if err:
            return self._send(err[0], {"type": "error", "error": {"type": "authentication_error" if err[0] == 401 else "rate_limit_error", "message": err[1]}})
        n = int(self.headers.get("Content-Length") or 0)
        if path == "/v1/files":                                # 📎 upload a file (feature 686)
            if n > 14 * 1024 * 1024:
                return self._send(413, {"type": "error", "error": {"type": "request_too_large", "message": "Files can be up to 10 MB."}})
            raw = self.rfile.read(n) if n else b""
            name = (parse_qs(urlparse(self.path).query).get("filename") or [""])[0]
            if "json" in (self.headers.get("Content-Type") or ""):
                try:
                    j = json.loads(raw)
                    name, raw = j.get("filename") or name, base64.b64decode(j.get("data") or "")
                except (ValueError, AttributeError):
                    return self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "Send {\"filename\", \"data\": base64}."}})
            if owner not in lab.files.keys:
                return self._send(409, {"type": "error", "error": {"type": "invalid_request_error", "message": "Sign in to Pi AI in a browser first (once since the Pi started), so your files can be locked with your key."}})
            try:
                info = lab.files.add(owner, name or "file.txt", raw)
            except ValueError as e:
                return self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message": str(e)}})
            return self._send(200, apifiles.file_info(info))
        if n > 300000:
            return self._send(413, {"type": "error", "error": {"type": "request_too_large", "message": "That request is too big."}})
        try:
            body = json.loads(self.rfile.read(n) or b"{}") if n else {}
        except ValueError:
            return self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message": "The body isn't valid JSON."}})
        if isinstance(body, dict):
            body["_owner"] = owner
        try:
            if path == "/v1/images":                          # 🎨 the Image API (feature 442): starts a picture, answers at once
                try:
                    job = lab.images.add(owner, str(body.get("prompt", "")), style=str(body.get("style", "none")),
                                         size=body.get("size") if body.get("size") in ("square", "tall", "wide") else "square",
                                         quality="fast" if body.get("quality") == "fast" else "better", seed=body.get("seed"),
                                         negative=str(body.get("negative", ""))[:200])
                except ValueError as e:
                    return self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message": str(e)}})
                return self._send(200, {"type": "image_job", "id": job["id"], "status": job["status"], "eta_seconds": job.get("eta"),
                                        "url": "/v1/images/%s" % job["id"]})
            if path == "/v1/messages/batches":                 # 📦 message batches (feature 682)
                return self._send(200, lab.batches.create(owner, body))
            m_ = re.match(r"/v1/messages/batches/([\w]+)/cancel$", path)
            if m_:
                b = lab.batches.get(owner, m_.group(1))
                if not b:
                    return self._send(404, {"type": "error", "error": {"type": "not_found_error", "message": "No batch with that id."}})
                b["cancel"] = True
                return self._send(200, lab.batches.view(b))
            if path == "/v1/messages" and isinstance(body, dict) and body.get("stream") is True:
                return self._api_stream(body)
            if path == "/v1/messages":
                return self._send(200, lab.api_answer(body if isinstance(body, dict) else {}))
            if path == "/v1/pi_ai/hold":                       # 🔊 the smart speaker: pause the practice while it listens and answers
                secs = max(0.0, min(float(body.get("seconds", 30) if isinstance(body, dict) else 30), 120.0))
                lab.bot.hold_until = max(lab.bot.hold_until, time.time() + secs)
                return self._send(200, {"paused_practice_for": round(lab.bot.hold_until - time.time())})
            if path == "/v1/messages/count_tokens":
                msgs = body.get("messages") if isinstance(body, dict) else None
                text = " ".join(str(m.get("content", "")) for m in msgs if isinstance(m, dict)) if isinstance(msgs, list) else ""
                n_ = lab.bot.llm.count_tokens(text)
                return self._send(200, {"input_tokens": n_ if n_ is not None else round(len(text.split()) * 1.3)})
        except ValueError as e:
            return self._send(400, {"type": "error", "error": {"type": "invalid_request_error", "message": str(e)}})
        except RuntimeError as e:
            return self._send(503, {"type": "error", "error": {"type": "overloaded_error", "message": str(e)}})
        return self._send(404, {"type": "error", "error": {"type": "not_found_error", "message": "Unknown API address. Use /v1/messages."}})

    def _api_stream(self, body):
        """🌊 "stream": true, like the Claude API: server-sent events (message_start, content_block_delta…, message_stop)."""
        if apitools.schema_of(body) is not None or apitools.tools_of(body):
            raise ValueError("Streaming works for plain text answers. Leave out \"stream\" when you use tools or output_format.")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        mid = "msg_" + secrets.token_hex(12)

        def event(name, data):
            self.wfile.write(("event: %s\ndata: %s\n\n" % (name, json.dumps(data))).encode())
            self.wfile.flush()
        event("message_start", {"type": "message_start", "message": {"id": mid, "type": "message", "role": "assistant", "model": "pi-ai-2",
                                                                      "content": [], "stop_reason": None, "usage": {"input_tokens": 0, "output_tokens": 0}}})
        event("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}})
        try:
            out = self.lab.api_answer(body, on_text=lambda t: event("content_block_delta", {"type": "content_block_delta", "index": 0,
                                                                                           "delta": {"type": "text_delta", "text": t}}))
        except (ValueError, RuntimeError) as e:
            event("error", {"type": "error", "error": {"type": "overloaded_error" if isinstance(e, RuntimeError) else "invalid_request_error", "message": str(e)}})
            return
        event("content_block_stop", {"type": "content_block_stop", "index": 0})
        event("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
                                "usage": {"output_tokens": out["usage"]["output_tokens"]}})
        event("message_stop", {"type": "message_stop"})

    def _train_post(self, path, body):
        """The self-training's buttons and settings. Anyone signed in (or a guest) can change them."""
        lab = self.lab
        if not self._who():
            return self._need_login()
        t = lab.train
        s = t.state["settings"]
        if path in ("/api/train/start", "/api/train/stop"):
            s["enabled"] = path.endswith("start")
        elif path == "/api/train/settings":
            if isinstance(body.get("packs"), list):
                s["packs"] = [p for p in body["packs"] if p in selftrain.TOPICS] or ["space"]
            if "custom" in body:
                s["custom"] = " ".join(str(body["custom"]).split())[:60]
            if body.get("hours") in ("any", "night"):
                s["hours"] = body["hours"]
            if "strict" in body:
                s["strict"] = bool(body["strict"])
            if "digest" in body and self._pi_owner(self._who()):     # 📧 the morning report by email (feature 30): the Pi's owner only
                d = str(body.get("digest") or "").strip()[:120]
                s["digest"] = d if re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-z]{2,}", d, re.I) else ""
            if "heat" in body:
                try:
                    s["heat"] = max(65, min(85, int(body["heat"])))
                except (TypeError, ValueError):
                    pass
            if "goal" in body:
                g = body["goal"]
                s["goal"] = ({"topic": g["topic"], "target": max(50, min(100, int(g.get("target", 90))))}
                             if isinstance(g, dict) and g.get("topic") in selftrain.TOPICS else None)
        elif path == "/api/train/compare":                  # 🆚 the first and newest memory, side by side (feature 33)
            q = " ".join(str(body.get("q", "")).split())[:200]
            if not q:
                return self._send(400, {"error": "Type a question."})
            if lab.chat.busy:
                return self._send(503, {"error": "Pi AI is answering a chat. Try again in a moment."})
            lab.bot.llm.check()                                # (which AI server is running: before the first chat it doesn't know yet)
            try:
                return self._send(200, {"brains": t.compare(q)})
            except Exception as e:
                return self._send(503, {"error": "The AI couldn't answer: %s" % (str(e)[:120] or type(e).__name__)})
        elif path == "/api/train/exam":
            t.exam_wanted = True                              # (the training loop takes it next, between questions)
        elif path == "/api/train/brain":                     # 🧠 train the helper brain on the PC now (feature 9)
            why = lab.brain.now()
            if why:
                return self._send(400, {"error": "Can't train it now: " + why})
        elif path == "/api/train/goback":
            try:
                t.go_back(int(body.get("v")))
            except (TypeError, ValueError):
                return self._send(400, {"error": "Which version?"})
        elif path == "/api/train/import":
            try:
                n = t.import_(body.get("data"))
            except ValueError as e:
                return self._send(400, {"error": str(e)})
            return self._send(200, {"ok": True, "added": n})
        else:
            return self._send(404, {"error": "not found"})
        t.save(force=True)
        return self._send(200, t.status())

    def do_POST(self):
        path = urlparse(self.path).path
        lab = self.lab
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if path.startswith("/v1/"):                       # the local API (like the Claude API), with an API key
                return self._api(path)
            if path == "/mcp":                                # 🔌 Pi AI as an MCP server, for other AI apps (same API keys)
                return self._mcp()
            if path == "/api/voice/stt":                      # 🎤 your recording -> words (Whisper, on the Pi)
                s = self._who()
                if not s:
                    return self._need_login()
                if not lab.voice_ready()["stt"]:
                    return self._send(503, {"error": "Voice typing isn't set up on the Pi yet. Run: bash setup-voice.sh"})
                if n > 8 * 1024 * 1024:
                    return self._send(413, {"error": "That recording is too long (the limit is about 2 minutes)."})
                with tempfile.NamedTemporaryFile(suffix=".audio") as f:
                    f.write(self.rfile.read(n))
                    f.flush()
                    try:
                        lang = parse_qs(urlparse(self.path).query).get("lang", ["en"])[0]
                        lang = lang if lang in voicepractice.LANGS or lang == "en" else "en"
                        hint = "Hey Pi, set a timer. Hey Pi, what's the weather?" if parse_qs(urlparse(self.path).query).get("wake") else None    # 👂 feature 386: examples help Whisper hear "Pi"
                        return self._send(200, {"text": lab.voice_run("stt", f.name, lang=lang, hint=hint)})
                    except Exception as e:
                        return self._send(500, {"error": "The recording couldn't be read: %s" % str(e)[:150]})
            if path == "/api/voice/note":                     # 🎙️ voice notes (feature 389): a recording -> what you said + a short summary
                s = self._who()
                if not s:
                    return self._need_login()
                if not lab.voice_ready()["stt"]:
                    return self._send(503, {"error": "Voice notes need Whisper on the Pi. Run: bash setup-voice.sh"})
                if n > 24 * 1024 * 1024:
                    return self._send(413, {"error": "That voice note is too long (the limit is about 10 minutes)."})
                if lab.chat.busy:
                    return self._send(409, {"error": "Pi AI is answering a chat. Try again in a moment."})
                secs = float(self.headers.get("X-Seconds") or 0)
                with tempfile.NamedTemporaryFile(suffix=".audio") as f:
                    f.write(self.rfile.read(n))
                    f.flush()
                    try:
                        text = lab.voice_run("stt", f.name)
                    except Exception as e:
                        return self._send(500, {"error": "The recording couldn't be read: %s" % str(e)[:150]})
                try:
                    return self._send(200, lab.chat.voice_note(s["aid"], text, secs))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/files/upload":                   # a file: raw bytes, not JSON (up to 10 MB)
                s = self._who()
                if not s:
                    return self._need_login()
                if n > files.MAX_BYTES:
                    return self._send(413, {"error": "That file is too big (the limit is 10 MB)."})
                data = self.rfile.read(n)
                try:
                    info = lab.files.add(s["aid"], unquote(self.headers.get("X-File-Name") or "file"), data)
                    updater.fire("file-uploaded", name=info["name"], size=info.get("size"), kind=info.get("kind"))
                    return self._send(200, info)
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                except Exception as e:
                    return self._send(400, {"error": "That file couldn't be read (%s)." % str(e)[:80]})
            if n > (5000000 if path == "/api/train/import" else 30000000 if path == "/api/chat/restore" else 300000):   # (a profile picture is about 60 KB; a memory file can be a few MB)
                return self._send(413, {"error": "That's too big to send."})
            try:
                body = json.loads(self.rfile.read(n) or b"{}") if n else {}
            except ValueError:                               # (broken JSON is the sender's mistake, not a server crash)
                return self._send(400, {"error": "That request couldn't be read. Reload the page and try again."})
            if not isinstance(body, dict):
                body = {}
            if path in ("/api/math/pause", "/api/math/resume"):
                lab.cfg["math_paused"] = path.endswith("pause")
                for c in lab.all_courses:
                    c.paused = lab.cfg["math_paused"]
                lab.save_settings()
                return self._send(200, {"paused": lab.math.paused})
            if path == "/api/kiwix":                          # 📴 "offline first" on or off
                if not self._who():
                    return self._need_login()
                lookup.OFFLINE["first"] = lab.cfg["offline_first"] = bool(body.get("first"))
                lab.save_settings()
                return self._send(200, {"first": lookup.OFFLINE["first"]})
            if path == "/api/math/reset":
                n = body.get("course")
                course = lab.all_courses[n - 1] if n in range(1, len(lab.all_courses) + 1) else lab.math
                course.reset()
                course.save()
                return self._send(200, {"ok": True})
            if path == "/api/math/mode":
                mode = str(body.get("mode", "auto"))
                lab.cfg["math_course"] = mode if mode in ("auto", "1", "2", "3", "4", "5", "6") else "auto"
                lab.save_settings()
                return self._send(200, {"ok": True})
            if path == "/api/math/ask":
                try:
                    text = body.get("text")
                    if text is None:                                  # the old way: two numbers and + or -
                        text = "%s %s %s" % (body.get("a", ""), body.get("op", "+"), body.get("b", ""))
                    return self._send(200, lab.math_ask(str(text)[:60]))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/collapse/start":
                try:
                    lab.start_collapse(body)
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                return self._send(200, {"ok": True})
            if path == "/api/collapse/stop":
                lab.stop_collapse()
                return self._send(200, {"ok": True})
            if path in ("/api/chatbot/start", "/api/chatbot/stop"):
                lab.bot.running = lab.cfg["chatbot_running"] = path.endswith("start")
                lab.save_settings()
                if lab.bot.running:
                    lab.bot.connection = lab.bot.llm.check()
                return self._send(200, lab.chatbot_status())
            if path == "/api/files/delete":
                s = self._who()
                if not s:
                    return self._need_login()
                return self._send(200, {"ok": lab.files.delete(s["aid"], str(body.get("id", "")))})
            if path.startswith("/api/images/"):
                s = self._who()
                if not s:
                    return self._need_login()
                me = s["aid"]
                try:
                    init = None
                    if body.get("init"):                        # a picture to start from: a data: URL (a photo or a sketch), or a gallery picture
                        src = str(body["init"])
                        if src.startswith("data:image/"):
                            init = base64.b64decode(src.split(",", 1)[1][:8_000_000])
                        else:
                            init = lab.images.picture(me, src)
                            if init is None:
                                raise ValueError("That picture isn't in your gallery.")
                    if path == "/api/images/make":
                        n = 4 if body.get("variations") else 1     # 🎲 4 versions with different seeds (feature 119)
                        group = secrets.token_hex(4) if n > 1 else None
                        jobs = [lab.images.add(me, body.get("prompt", ""), body.get("style", "none"), body.get("size", "square"),
                                               body.get("quality", "better"), None if n > 1 else body.get("seed"), improve=bool(body.get("improve")) and k == 0,
                                               negative=body.get("negative", ""), init=init, strength=body.get("strength", 0.6), group=group,
                                               night=bool(body.get("night")), palette=body.get("palette") if isinstance(body.get("palette"), list) else None,
                                               kind=str(body.get("kind"))[:20] if body.get("kind") else None) for k in range(n)]
                        return self._send(200, jobs[0] if n == 1 else {"group": group, "jobs": jobs})
                    if path == "/api/images/fromanswer":         # 🎨 a picture of an answer (feature 147)
                        with lab.chat.lock:
                            c = lab.chat._mine(me, str(body.get("chat", "")))
                            m = next((m for m in (c["messages"] if c else []) if abs(m.get("time", 0) - float(body.get("time", 0))) < 1e-3), None)
                            a_ = m["answers"][int(body.get("index", 0))] if m and 0 <= int(body.get("index", 0)) < len(m["answers"]) else None
                        if not a_ or not a_.get("a"):
                            raise ValueError("That answer isn't there any more.")
                        text_ = re.sub(r"```.*?```|[*#`>|]", " ", a_["a"], flags=re.S)
                        idea = lab.improve_prompt("a clear, friendly illustration explaining this: " + " ".join(text_.split())[:500]) or " ".join(text_.split())[:200]
                        return self._send(200, lab.images.add(me, idea, "cartoon", "wide", "better", None, original="Picture of the answer to: " + (m.get("fixed") or m["you"])[:150],
                                                              kind="answer"))
                    if path == "/api/images/meta":               # ⭐ favourite / 📁 folder
                        return self._send(200, {"ok": lab.images.set_meta(me, str(body.get("id", "")), body.get("fav"), body.get("folder"))})
                    if path == "/api/images/edit":               # 🖌️ bigger, text, thumbnail, cut-out, icon: exact, by Python
                        import picedit
                        src = lab.images.picture(me, str(body.get("id", "")))
                        if src is None:
                            raise ValueError("That picture isn't in your gallery.")
                        op, text = str(body.get("op", "")), " ".join(str(body.get("text", "")).split())[:80]
                        if op in ("text", "thumbnail") and not text:
                            raise ValueError("Type the words first.")
                        if op == "bigger":
                            out, note = picedit.bigger(src), "2× bigger (a careful resize, not an AI upscale)"
                        elif op == "text":
                            out, note = picedit.add_text(src, text, str(body.get("where", "bottom"))), "with the text \"%s\"" % text
                        elif op == "thumbnail":
                            out, note = picedit.thumbnail(src, text), "as a 1280 × 720 thumbnail"
                        elif op == "cutout":
                            out, share = picedit.remove_background(src)
                            note = "background removed (%d%% of it)" % round(share * 100)
                            if share < 0.05:
                                raise ValueError("I couldn't find a plain background to remove. This works best on pictures with a plain background.")
                        elif op == "icon":
                            out, small, share = picedit.icon(src)
                            if share < 0.05:
                                raise ValueError("An icon needs a picture with a plain background (try asking for one \"on a white background\").")
                            note = "as a 512 × 512 icon with a see-through background"
                        else:
                            raise ValueError("Unknown change.")
                        pid = lab.images.keep(me, out, "%s (%s)" % (str(body.get("prompt") or "picture")[:80], note), op)
                        return self._send(200, {"id": pid, "note": note})
                    if path == "/api/images/share":              # 🔗 one picture, on your home network
                        src = lab.images.picture(me, str(body.get("id", "")))
                        if src is None:
                            raise ValueError("That picture isn't in your gallery.")
                        html_ = ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>A picture '
                                 'from Pi AI</title><style>body{margin:0;background:#111;display:grid;place-items:center;min-height:100vh}img{max-width:100%%;max-height:100vh}'
                                 '</style></head><body><img alt="A picture made with Pi AI" src="data:image/png;base64,%s"></body></html>' % base64.b64encode(src).decode())
                        tok = lab.chat.share_artifact(me, html_, "A picture from Pi AI")
                        if not tok:
                            raise ValueError("That picture is too big to share.")
                        return self._send(200, {"path": "/share/" + tok})
                    if path == "/api/images/cancel":
                        return self._send(200, {"ok": lab.images.cancel(me, str(body.get("id", "")))})
                    if path == "/api/images/delete":
                        return self._send(200, {"ok": lab.images.delete(me, str(body.get("id", "")))})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                return self._send(404, {"error": "not found"})
            if path.startswith("/api/train/"):
                return self._train_post(path, body)
            if path.startswith("/api/auth/") or path.startswith("/api/me/"):
                return self._account_post(path, body)
            if path.startswith("/api/chat/"):
                s = self._who()
                if not s:
                    return self._need_login()
                me = s["aid"]
            if path == "/api/chat/send":
                try:
                    cid = lab.chat.send(me, body.get("text", ""), body.get("chat") or None,
                                        compare=body.get("compare", True) is not False, suggest=body.get("suggest", True) is not False,
                                        fix=body.get("fix", True) is not False,
                                        attach=[str(x) for x in (body.get("files") or [])][:5] if isinstance(body.get("files"), list) else [],
                                        style=str(body.get("style", "normal")), length=str(body.get("length", "medium")),
                                        mode=str(body.get("mode")) if body.get("mode") else None, incognito=bool(body.get("incognito")),
                                        project=str(body.get("project")) if body.get("project") else None, think="auto" if body.get("think") == "auto" else bool(body.get("think")),
                                        temperature=body.get("temperature") if isinstance(body.get("temperature"), (int, float)) else None,
                                        model=body.get("model") if body.get("model") in ("smart", "fast") else None,
                                        think_budget=str(body.get("think_budget") or "medium"),
                                        allow=[str(x) for x in body.get("allow") or []][:4] if isinstance(body.get("allow"), list) else [])
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                if not cid:
                    return self._send(409, {"error": "It's still answering your last message."})
                return self._send(200, lab.chat.status(me, cid))
            if path == "/api/chat/stop":
                lab.chat.stop(me)
                return self._send(200, {"ok": True})
            if path == "/api/chat/improve":
                try:
                    return self._send(200, {"text": lab.chat.improve(body.get("text"))})
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/update":                         # ⬆️ update Pi AI from GitHub (feature 456)
                s_ = self._who()
                if not s_ or not self._pi_owner(s_):
                    return self._send(403, {"error": "Only the Pi's owner (the first account made on it) can update it, from the home network."})
                if lab.chat.busy:
                    return self._send(409, {"error": "Wait until the answer being written is finished."})
                ok, why = updater.switch(str(body["version"])) if body.get("version") else updater.update()
                if ok:
                    updater.restart_soon(before=lab.chat.flush)
                return self._send(200 if ok else 409, {"ok": ok, "message": why} if ok else {"error": why})
            if path in ("/api/workbench", "/api/workbench/eval", "/api/workbench/stop"):   # 🧪 prompt workbench and evaluations (688, 689)
                s_ = self._who()
                if not s_:
                    return self._need_login()
                try:
                    if path == "/api/workbench":
                        return self._send(200, lab.workbench.run(body))
                    if path == "/api/workbench/stop":
                        lab.workbench.stop(s_["aid"])
                        return self._send(200, lab.workbench.view(s_["aid"]))
                    return self._send(200, lab.workbench.start_eval(s_["aid"], body))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                except RuntimeError as e:
                    return self._send(503, {"error": str(e)})
            if path == "/api/artifact/data":                  # 💾 an artifact's saved data (piStore, feature 602)
                s_ = self._who()
                if not s_:
                    return self._need_login()
                try:
                    v = lab.chat.art_data(s_["aid"], str(body.get("app", "")), body.get("key"), body.get("value"), bool(body.get("write")))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                return self._send(200, {"value": v})
            if path == "/api/artifact/ask":                   # 🤖 an artifact asks Pi AI a question (piAsk, feature 601)
                s_ = self._who()
                if not s_:
                    return self._need_login()
                q = str(body.get("q", ""))[:1500]
                if not q.strip():
                    return self._send(400, {"error": "Empty question."})
                g = safety.guard(q)
                if g:
                    return self._send(200, {"text": g[1]})
                now = time.time()
                hits = [t for t in lab.art_asks.get(s_["aid"], []) if now - t < 3600]
                if len(hits) >= 60:
                    return self._send(429, {"error": "This app has asked 60 questions in the last hour. Try again later."})
                lab.art_asks[s_["aid"]] = hits + [now]
                if lab.chat.busy:
                    return self._send(503, {"error": "Pi AI is answering a chat right now. Try again in a moment."})
                try:
                    r = lab.api_answer({"_owner": s_["aid"], "max_tokens": min(int(body.get("max_tokens") or 300), 600),
                                        "system": "You are answering a question sent by a small web app a student made (like a quiz or a game). "
                                                  "Answer exactly what it asks, in the format it asks for, with no extra chat." + (" Reply with JSON only." if body.get("json") else ""),
                                        "messages": [{"role": "user", "content": q}]})
                except (ValueError, RuntimeError) as e:
                    return self._send(503, {"error": str(e)})
                return self._send(200, {"text": "".join(b_.get("text", "") for b_ in r["content"])})
            if path == "/api/artifact/share":                 # 🔗 share one artifact on your home network
                s_ = self._who()
                if not s_:
                    return self._need_login()
                tok = lab.chat.share_artifact(s_["aid"], str(body.get("html", "")), body.get("title"))
                if not tok:
                    return self._send(400, {"error": "That artifact can't be shared (too big?)."})
                return self._send(200, {"path": "/share/" + tok})
            if path == "/api/chat/version":                   # ◀ ▶ an earlier answer to the same message
                try:
                    ok = lab.chat.show_version(me, str(body.get("chat", "")), float(body.get("time", 0)), int(body.get("k", -1)))
                except (TypeError, ValueError):
                    ok = False
                return self._send(200 if ok else 400, {"ok": ok})
            if path == "/api/chat/folder":                    # 📂 put a chat in a folder
                return self._send(200 if lab.chat.set_folder(me, str(body.get("chat", "")), body.get("folder")) else 400, {"ok": True})
            if path == "/api/chat/share":                     # 🔗 a read-only link on your home network
                tok = lab.chat.share(me, str(body.get("chat", "")), body.get("on", True) is not False)
                if tok is None:
                    return self._send(400, {"error": "That chat can't be shared (incognito chats are never shared)."})
                return self._send(200, {"token": tok, "path": "/share/" + tok if tok else ""})
            if path == "/api/run":                            # 🧪 ▶ Run a Python code block in the sandbox
                if not self._who():
                    return self._need_login()
                import sandbox
                code = str(body.get("code", ""))[:20000]
                return self._send(200, sandbox.run(code))
            if path == "/api/chat/restore":                     # ♻️ restore a "download my data" backup
                try:
                    added = lab.chat.restore(me, body.get("data"))
                    lab.accounts.audit(me, "♻️ Restored a backup (%d chats added)" % added["chats"])
                    return self._send(200, {"added": added})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/chat/makefile":                  # 📄 any answer as a file
                try:
                    return self._send(200, lab.chat.make_file(me, str(body.get("chat", "")), float(body.get("time", 0)), int(body.get("index", -1)),
                                                              str(body.get("kind", ""))))
                except (TypeError, ValueError) as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/chat/quizscore":                 # 📈 a finished quiz's score, for the progress tracker
                return self._send(200, {"ok": lab.chat.note_quiz(me, body.get("title"), body.get("score"), body.get("of"))})
            if path == "/api/chat/report":                    # 🚩 report an answer
                try:
                    ok = lab.chat.report(me, str(body.get("chat", "")), float(body.get("time", 0)), int(body.get("index", -1)), body.get("reason"))
                except (TypeError, ValueError):
                    ok = False
                return self._send(200 if ok else 400, {"ok": ok})
            if path == "/api/chat/react":                     # 😀 an emoji reaction on an answer
                try:
                    ok = lab.chat.react(me, str(body.get("chat", "")), float(body.get("time", 0)), int(body.get("index", -1)), str(body.get("emoji", "")))
                except (TypeError, ValueError):
                    ok = False
                return self._send(200 if ok else 400, {"ok": ok})
            if path == "/api/chat/pin":                       # 📌 pin a message to the top of its chat
                try:
                    ok = lab.chat.pin(me, str(body.get("chat", "")), float(body.get("time", 0)))
                except (TypeError, ValueError):
                    ok = False
                return self._send(200 if ok else 400, {"ok": ok})
            if path == "/api/chat/copy":                      # 💬🔀 continue a shared chat, or remix a shared artifact, in your own chat (679, 604)
                snap = lab.chat.shared(str(body.get("tok", "")))
                if not snap:
                    return self._send(404, {"error": "That shared link isn't shared any more."})
                cid = lab.chat.copy_shared(me, snap)
                return self._send(200, {"chat": cid})
            if path == "/api/chat/factday":                   # 🎯 fact of the day practice: did you know it?
                st = lab.chat.fact_answer(me, body.get("id"), bool(body.get("knew")))
                return self._send(200, {"score": [st["knew"], st["seen"]]})
            if path == "/api/family":                         # 👪 parent view (feature 481): only counts, never chats
                s_ = self._who()
                if not s_ or s_.get("guest"):
                    return self._need_login()
                me_, act = s_["aid"], str(body.get("action", "view"))
                try:
                    if act == "code":
                        return self._send(200, {"code": lab.family.make_code(me_, lab.accounts.me(s_).get("name"))})
                    if act == "join":
                        lab.family.join(me_, body.get("code"), body.get("name"))
                    elif act == "leave":
                        lab.family.leave(child=me_)
                    elif act == "remove":
                        lab.family.leave(parent=me_, which=str(body.get("child", "")))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                mine, kids = lab.family.of(me_)
                return self._send(200, {"linked": bool(mine), "shown_as": mine and mine["name"],
                                        "kids": [dict(k, usage=lab.chat.usage_of(k["id"])) for k in kids]})
            if path == "/api/kb":                             # 📚 your own facts (feature 315)
                s_ = self._who()
                if not s_:
                    return self._need_login()
                try:
                    return self._send(200, {"result": lab.chat.kb(s_["aid"], str(body.get("action", "list")), body.get("arg"))})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/chat/critique":                  # ✨ self-critique (feature 19)
                try:
                    r = lab.chat.critique(me, str(body.get("chat", "")), body.get("time"), int(body.get("i", 0)))
                except (TypeError, ValueError) as e:
                    return self._send(400, {"error": "Which answer? (%s)" % e})
                except Exception as e:
                    return self._send(503, {"error": "The AI couldn't check it: %s" % str(e)[:150]})
                return self._send(200 if r else 409, r or {"error": "Wait until it finishes answering."})
            if path == "/api/chat/undo":                      # ↩️ undo a change Pi AI made (feature 656)
                r = lab.chat.undo(me, str(body.get("id", "")))
                return self._send(200 if r else 404, r or {"error": "That change can't be undone any more (the Pi restarted, or it's too old)."})
            if path == "/api/chat/starorder":
                return self._send(200, {"ok": lab.chat.star_order(me, body.get("ids") if isinstance(body.get("ids"), list) else [])})
            if path == "/api/chat/option":
                return self._send(200, {"ok": lab.chat.set_chat_option(me, str(body.get("chat", "")), str(body.get("key", "")), body.get("value"))})
            if path == "/api/chat/lookup":
                return self._send(200, {"ok": lab.chat.set_lookup(me, str(body.get("chat", "")), bool(body.get("on")))})
            if path == "/api/chat/regenerate":
                cid = lab.chat.regenerate(me, str(body.get("chat", "")), body.get("model"))
                if not cid:
                    return self._send(409, {"error": "Wait until it finishes answering."})
                return self._send(200, lab.chat.status(me, cid))
            if path == "/api/chat/pick":
                try:
                    ok = lab.chat.pick(me, str(body.get("chat", "")), float(body.get("time", 0)), int(body.get("index", -1)), str(body.get("which", "")))
                except (TypeError, ValueError):
                    ok = False
                if not ok:
                    return self._send(409, {"error": "That answer can't be picked (it may still be writing, or you already picked one)."})
                return self._send(200, lab.chat.status(me, str(body.get("chat", ""))))
            if path == "/api/chat/rate":
                fix = " ".join(str(body.get("fix", "")).split())[:300]
                try:
                    got = lab.chat.rate(me, str(body.get("chat", "")), float(body.get("time", 0)), int(body.get("index", -1)),
                                        bool(body.get("good")), fix)
                except (TypeError, ValueError):
                    got = None
                if not got:
                    return self._send(409, {"error": "That answer can't be rated yet."})
                if not got["good"] or fix:                      # the self-training checks it against Wikipedia
                    lab.train.add_feedback(got)
                return self._send(200, {"ok": True, "checking": not got["good"] or bool(fix)})
            if path == "/api/voice/tts":                      # 🔊 words -> speech (Piper, on the Pi)
                if not self._who():
                    return self._need_login()
                if not lab.voice_ready()["tts"]:
                    return self._send(503, {"error": "The Pi's voice isn't set up yet. Run: bash setup-voice.sh"})
                text = " ".join(str(body.get("text", "")).split())[:3000]
                if not text:
                    return self._send(400, {"error": "Nothing to read."})
                with tempfile.NamedTemporaryFile(suffix=".wav") as f:
                    try:
                        lab.voice_run("tts", f.name, text)
                    except Exception as e:
                        return self._send(500, {"error": "It couldn't read that aloud: %s" % str(e)[:150]})
                    return self._send(200, open(f.name, "rb").read(), "audio/wav")
            if path == "/api/keys":                           # API keys, made in Settings (signed-in accounts only)
                s_ = self._who()
                if not s_ or s_.get("guest"):
                    return self._send(401, {"error": "Sign in with an account to make API keys (guests can't keep them)."})
                act = str(body.get("action", "list"))
                try:
                    if act == "make":
                        key = lab.apikeys.make(s_["aid"], body.get("name"))
                        return self._send(200, {"key": key, "keys": lab.apikeys.mine(s_["aid"])})
                    if act == "revoke":
                        lab.apikeys.revoke(s_["aid"], str(body.get("id", "")))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                return self._send(200, {"keys": lab.apikeys.mine(s_["aid"])})
            if path == "/api/projects":
                s_ = self._who()
                if not s_:
                    return self._need_login()
                me = s_["aid"]
                act = str(body.get("action", "list"))
                try:
                    if act == "save":
                        mine = {f["id"] for f in lab.files.list(me)}
                        files_ = [f for f in body["files"] if f in mine] if isinstance(body.get("files"), list) else None
                        lab.chat.project_save(me, body.get("id") or None, body.get("name"), body.get("instructions"), files_, body.get("style"))
                    elif act == "delete":
                        lab.chat.project_delete(me, str(body.get("id", "")))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                return self._send(200, {"projects": lab.chat.project_list(me), "files": lab.files.list(me)})
            if path == "/api/home":                            # 🏠📷 the smart home and the Pi's camera (the Pi's owner only)
                s_ = self._who()
                if not s_ or not self._pi_owner(s_):
                    return self._send(403, {"error": "Only the Pi's owner can connect the smart home or a camera."})
                if body.get("action") == "set":
                    try:
                        lab.home.set(body.get("url"), body.get("password"), body.get("status"), body.get("camera"), body.get("local_camera"))
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    except Exception as e:
                        return self._send(400, {"error": "Couldn't reach the smart home: %s" % str(e)[:150]})
                return self._send(200, lab.home.public())
            if path == "/api/picpractice":                     # 🎨 picture practice: its scores, on/off, or one round now
                s_ = self._who()
                if not s_ or s_.get("guest"):
                    return self._need_login()
                act = str(body.get("action", "status"))
                if act in ("on", "now") and not self._pi_owner(s_):
                    return self._send(403, {"error": "Only the Pi's owner can change picture practice."})
                if act == "on":
                    lab.cfg["picture_practice"] = bool(body.get("on"))
                    lab.save_settings()
                elif act == "now":
                    if not lab.images.ready()[0] or not lab.chat.can_see():
                        return self._send(400, {"error": "Picture practice needs the picture engine and a model that can see pictures."})
                    try:
                        r = lab.picpractice.round(lab.images, lab.improve_prompt)
                    except Exception as e:
                        return self._send(500, {"error": str(e)[:200]})
                return self._send(200, dict(lab.picpractice.status(), on=bool(lab.cfg.get("picture_practice"))))
            if path == "/api/autotune":                        # ⚙️ auto-tune (feature 499): the Pi's owner
                s_ = self._who()
                if not s_ or not self._pi_owner(s_):
                    return self._send(403, {"error": "Only the Pi's owner can tune the AI server."})
                act = str(body.get("action", "status"))
                if act == "start" and not AUTOTUNE["running"]:
                    threading.Thread(target=autotune_job, args=(lab,), daemon=True).start()
                    time.sleep(0.2)
                elif act == "nightly":
                    lab.cfg["autotune_nightly"] = bool(body.get("on"))
                    lab.save_settings()
                import autotune
                return self._send(200, {"running": AUTOTUNE["running"], "log": AUTOTUNE["log"][-12:], "last": AUTOTUNE["last"],
                                        "nightly": bool(lab.cfg.get("autotune_nightly")), "now": " ".join(autotune.current())})
            if path == "/api/storage":                         # 💽 where Pi AI's data is, fast drives, and moving it (the Pi's owner)
                s_ = self._who()
                if not s_ or not self._pi_owner(s_):
                    return self._send(403, {"error": "Only the Pi's owner can see and change where the data is kept."})
                act = str(body.get("action", "list"))
                try:
                    if act == "speed":
                        p_ = str(body.get("path", ""))
                        if p_ not in [DATA] + [d["path"] for d in storage.drives()]:
                            return self._send(400, {"error": "Pick one of the drives listed."})
                        w_, r_ = storage.speed(p_)
                        return self._send(200, {"write": w_, "read": r_})
                    if act == "move":
                        p_ = str(body.get("path", ""))
                        if p_ not in [d["path"] for d in storage.drives()]:
                            return self._send(400, {"error": "Pick one of the drives listed."})
                        for c_ in lab.all_courses:
                            c_.save()
                        lab.chat.save_all()
                        got = storage.move(DATA, p_)
                        updater.restart_soon()
                        return self._send(200, dict(got, restarting=True))
                except (ValueError, OSError) as e:
                    return self._send(400, {"error": str(e)[:200]})
                return self._send(200, {"data": storage.where(DATA), "drives": storage.drives(), "moved": DATA != os.path.join(HERE, "data")})
            if path == "/api/code/folders":                    # 👩‍💻 the folders the coding helper may work in (only the Pi's owner changes them)
                s_ = self._who()
                if not s_ or s_.get("guest"):
                    return self._need_login()
                act = str(body.get("action", "list"))
                if act != "list":
                    if not self._pi_owner(s_):
                        return self._send(403, {"error": "Only the Pi's owner (the first account made on it) can add coding folders."})
                    try:
                        if act == "add":
                            lab.codefolders.add(body.get("name", ""), body.get("path", ""))
                        elif act == "remove":
                            lab.codefolders.remove(str(body.get("name", "")))
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                return self._send(200, {"folders": lab.codefolders.list() if self._pi_owner(s_) else [], "owner": bool(self._pi_owner(s_))})
            if path == "/api/mcp/servers":                     # 🔌 the MCP servers Pi AI can use (only the Pi's owner changes them)
                s_ = self._who()
                if not s_ or s_.get("guest"):
                    return self._need_login()
                act = str(body.get("action", "list"))
                if act != "list":
                    if not self._pi_owner(s_):
                        return self._send(403, {"error": "Only the Pi's owner (the first account made on it) can add or remove MCP servers."})
                    try:
                        if act == "add":
                            tools_ = lab.mcp.add(body.get("name", ""), str(body.get("url", "")).strip(), str(body.get("key", "")).strip() or None)
                            return self._send(200, {"servers": lab.mcp.list(), "added": [t["name"] for t in tools_]})
                        if act == "remove":
                            lab.mcp.remove(str(body.get("name", "")))
                    except ValueError as e:
                        return self._send(400, {"error": str(e)})
                    except Exception as e:
                        return self._send(400, {"error": "Couldn't connect to it: %s" % str(e)[:150]})
                return self._send(200, {"servers": lab.mcp.list(), "owner": bool(self._pi_owner(s_))})
            if path == "/api/voice/practice":                  # 🗣️ language practice by voice (feature 391)
                s_ = self._who()
                if not s_:
                    return self._need_login()
                lang = str(body.get("lang", "es"))
                if lang not in voicepractice.LANGS:
                    return self._send(400, {"error": "Pick a language to practise."})
                try:
                    if body.get("action") == "check":
                        return self._send(200, voicepractice.check(str(body.get("target", ""))[:200], str(body.get("heard", ""))[:300]))
                    use_ai = bool(body.get("ai")) or lang not in voicepractice.PHRASES
                    if use_ai and not getattr(lab.bot.llm, "backend", None):
                        lab.bot.llm.check()
                    return self._send(200, voicepractice.next_phrase(lang, [str(x) for x in (body.get("seen") or [])][:40], lab.bot.llm if use_ai else None))
                except (ValueError, KeyError) as e:
                    return self._send(400, {"error": str(e) or "The AI couldn't write a phrase. Try again."})
            if path == "/api/3d/gcode":                        # 🖨️ slice a 3D model into G-code for your printer (feature 586)
                s_ = self._who()
                if not s_:
                    return self._need_login()
                import threed
                raw = lab.files.raw(s_["aid"], str(body.get("stl", "")))
                if not raw:
                    return self._send(404, {"error": "That model isn't in your files any more."})
                name = next((f["name"] for f in lab.files.list(s_["aid"]) if f["id"] == body.get("stl")), "model.stl")
                try:
                    infill = max(0, min(100, int(body.get("infill", 20))))
                    gcode, rep = threed.slice_stl(raw, str(body.get("printer", "ender3")), str(body.get("material", "PLA")), 0.2, infill, bool(body.get("supports")))
                except (ValueError, TypeError) as e:
                    return self._send(400, {"error": str(e)})
                f = lab.files.add(s_["aid"], re.sub(r"\.stl$", "", name, flags=re.I) + " (%s %s).gcode" % (str(body.get("printer", "ender3")), rep["material"]), gcode, made=True)
                return self._send(200, {"id": f["id"], "name": f["name"], "summary": threed.gcode_summary(rep), "report": rep})
            if path == "/api/shared":                          # 👪 family projects with roles (features 677-678)
                s_ = self._who()
                if not s_ or s_.get("guest"):
                    return self._need_login()
                me = s_["aid"]
                act, pid = str(body.get("action", "list")), str(body.get("id", ""))
                fam = lab.family.group(me)
                try:
                    if act == "create":
                        src = lab.chat.projects.get(me, {}).get(str(body.get("from", ""))) or {}
                        pid = lab.shared.create(me, body.get("name") or src.get("name") or "Family project", src.get("instructions", ""), src.get("style", "normal"))
                    elif act == "save":
                        lab.shared.update(me, pid, body.get("name"), body.get("instructions"), body.get("notes"), body.get("style"))
                    elif act == "member":
                        role = body.get("role") or None
                        lab.shared.set_member(me, pid, str(body.get("aid", "")), role, {f["id"] for f in fam})
                    elif act == "leave":
                        lab.shared.leave(me, pid)
                    elif act == "delete":
                        lab.shared.delete(me, pid)
                    elif act != "list":
                        return self._send(400, {"error": "Unknown action."})
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                names = {f["id"]: f["name"] for f in fam}
                out = []
                for p_ in lab.shared.list_for(me):
                    p_["people"] = [{"id": a, "name": "You" if a == me else names.get(a, "Someone in your family"), "role": r} for a, r in p_.pop("members").items()]
                    out.append(p_)
                return self._send(200, {"shared": out, "family": fam, "made": pid if act == "create" else None})
            if path == "/api/chat/memory":
                act = str(body.get("action", "list"))
                if act == "list":
                    return self._send(200, lab.chat.memory_of(me))
                if act not in ("add", "delete", "clear", "toggle", "expire", "level", "goal_add", "goal_done", "goal_delete", "goal_checkin",
                               "history_clear", "history_delete", "picstyle_add", "picstyle_delete", "builds_on", "build_add", "build_delete"):
                    return self._send(400, {"error": "Unknown memory action."})
                return self._send(200, lab.chat.memory_action(me, act, body.get("arg")))
            if path == "/api/connectors":
                s_ = self._who()
                if not s_:
                    return self._need_login()
                act = str(body.get("action", "list"))
                if act not in ("list", "set"):
                    return self._send(400, {"error": "Unknown connectors action."})
                try:
                    return self._send(200, lab.chat.connector_action(s_["aid"], act, body.get("arg")))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/chat/pdf":                       # ⬇️ a chat as a PDF (the page sends its Markdown)
                if not self._who():
                    return self._need_login()
                import makefiles
                try:
                    name, data = makefiles.make("pdf", str(body.get("markdown", ""))[:400000], str(body.get("title") or "Chat")[:80])
                except Exception as e:
                    return self._send(500, {"error": "The PDF couldn't be made (%s)." % str(e)[:100]})
                return self._send(200, data, "application/pdf")
            if path == "/api/styles":                         # ✍️ your own writing styles
                s_ = self._who()
                if not s_:
                    return self._need_login()
                try:
                    return self._send(200, {"styles": lab.chat.style_action(s_["aid"], str(body.get("action", "list")), body.get("arg"))})
                except (ValueError, RuntimeError) as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/evals/run":                      # 📈 run the test sets now (it takes a while: one question at a time)
                if not self._who():
                    return self._need_login()
                which = body.get("set") if body.get("set") in ("traps", "safety", "both") else "both"
                if lab.evals.running:
                    return self._send(409, {"error": "The tests are already running."})
                lab.evals.running = "starting"                # (marked now, so the page sees it's running straight away)
                threading.Thread(target=lab.evals.run, args=(which, int(body.get("traps", 40) or 40), 20), daemon=True).start()
                return self._send(200, {"started": which})
            if path == "/api/audit":                          # 📜 your account's activity log
                s_ = self._who()
                if not s_ or s_.get("guest"):
                    return self._need_login()
                return self._send(200, {"log": lab.accounts.audit_list(s_)})
            if path == "/api/devices":                        # 📱 signed-in devices, and signing out the others
                s_ = self._who()
                if not s_:
                    return self._need_login()
                if body.get("signout"):
                    n = lab.accounts.sign_out_device(self._sid(), str(body["signout"]))
                    return self._send(200, {"signed_out": n, "devices": lab.accounts.devices(self._sid())})
                return self._send(200, {"devices": lab.accounts.devices(self._sid())})
            if path == "/api/schedules":                      # ⏰ your scheduled tasks and reminders
                s_ = self._who()
                if not s_:
                    return self._need_login()
                return self._send(200, {"schedules": lab.chat.schedule_action(s_["aid"], str(body.get("action", "list")), str(body.get("id", "")))})
            if path == "/api/skills":
                s_ = self._who()
                if not s_:
                    return self._need_login()
                me = s_["aid"]
                act = str(body.get("action", "list"))
                if act not in ("list", "add", "edit", "delete", "toggle", "cmd_add", "cmd_delete"):
                    return self._send(400, {"error": "Unknown skills action."})
                try:
                    return self._send(200, lab.chat.skill_action(me, act, body.get("arg")))
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
            if path == "/api/chat/mode":
                return self._send(200, {"ok": lab.chat.set_mode(me, str(body.get("chat", "")), str(body.get("mode", "")))})
            if path == "/api/chat/search":
                return self._send(200, {"hits": lab.chat.search(me, body.get("words", ""))})
            if path == "/api/chat/stats":
                return self._send(200, lab.chat.stats(me))
            if path == "/api/chat/star":
                return self._send(200, {"ok": lab.chat.star(me, str(body.get("chat", "")), bool(body.get("on")))})
            if path == "/api/chat/branch":                    # 🌿 switch to another version of an edited message
                try:
                    ok = lab.chat.branch(me, str(body.get("chat", "")), int(body.get("index")), int(body.get("to")))
                except (TypeError, ValueError):
                    ok = False
                return self._send(200 if ok else 409, {"ok": ok} if ok else {"error": "That version can't be shown right now."})
            if path == "/api/chat/edit":
                try:
                    idx = body.get("index")
                    cid = lab.chat.edit(me, str(body.get("chat", "")), body.get("text", ""), int(idx) if isinstance(idx, int) else None)
                except ValueError as e:
                    return self._send(400, {"error": str(e)})
                if not cid:
                    return self._send(409, {"error": "Wait until it finishes answering."})
                return self._send(200, lab.chat.status(me, cid))
            if path == "/api/chat/rename":
                return self._send(200, {"ok": lab.chat.rename(me, str(body.get("chat", "")), body.get("title", ""))})
            if path == "/api/chat/delete":
                if not lab.chat.delete(me, str(body.get("chat", ""))):
                    return self._send(409, {"error": "Wait until it finishes answering in that chat."})
                return self._send(200, {"ok": True})
            if path == "/api/chatbot/experiment":
                pages = max(1, min(3, int(body.get("pages", 3))))
                topics = [t for t in body.get("topics", []) if t in KINDS] or ["arithmetic"]
                lab.bot.new_experiment(pages, bool(body.get("strict", False)), topics=topics)
                return self._send(200, lab.chatbot_status())
            if path == "/api/chatbot/reset":
                lab.bot.reset()
                return self._send(200, {"ok": True})
            if path == "/api/chatbot/settings":
                model = "".join(c for c in str(body.get("model", lab.cfg["model"])) if c.isalnum() or c in ".:-_/")[:60]
                if model:
                    lab.cfg["model"] = model
                lab.save_settings()
                lab.bot.connection = lab.bot.llm.check()
                return self._send(200, lab.chatbot_status())
            return self._send(404, {"error": "not found"})
        except Exception as e:
            print("error on", path, e, "\n" + "".join(traceback.format_exc().splitlines(True)[-6:]), flush=True)
            note_error(path, e)
            return self._send(500, {"error": str(e)})


def main():
    try:
        os.nice(5)          # a little lower priority, so the Pi's other projects stay quick
    except OSError:
        pass
    cfg = load_settings()
    lab = Lab(cfg)
    Handler.lab = lab

    def stop(*_):
        def finish():
            lab.math.save()
            for c_ in lab.all_courses[1:]:
                c_.save()
            lab.chat.save_all()
            lab.stop_collapse("the program restarted (for example after an update)")
            print("saved. bye!", flush=True)
            os._exit(0)
        threading.Thread(target=finish, daemon=True).start()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    threading.Thread(target=lab.math_loop, daemon=True).start()

    def tidy_accounts():                                  # ends sign-ins and guest passes that ran out
        while True:
            time.sleep(60)
            try:
                if lab.accounts:
                    lab.accounts.cleanup()
            except Exception as e:
                print("cleanup error:", e, flush=True)
    threading.Thread(target=tidy_accounts, daemon=True).start()
    threading.Thread(target=uptime_tick, args=(DATA,), daemon=True).start()
    threading.Thread(target=memory_watchdog, args=(lab,), daemon=True).start()
    threading.Thread(target=lab.evals.nightly, daemon=True).start()
    threading.Thread(target=digest_loop, args=(lab,), daemon=True).start()
    try:
        with open(os.path.join(DATA, "autotune.json")) as f:
            AUTOTUNE["last"] = json.load(f)
    except (OSError, ValueError):
        pass
    threading.Thread(target=autotune_loop, args=(lab,), daemon=True).start()
    threading.Thread(target=picpractice_loop, args=(lab,), daemon=True).start()
    threading.Thread(target=lab.bot.run, daemon=True).start()
    threading.Thread(target=lab.train.run, daemon=True).start()
    threading.Thread(target=lab.images.run, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "Pi Self-Learning AI running on port", PORT, flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
