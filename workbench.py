"""🧪 Prompt workbench and evaluations (features 688, 689).

The workbench sends one prompt straight to the model, with the settings you pick (system prompt, temperature, length,
fast or smart model), and shows the answer, the time and the speed. No checking, tools or lookups: it shows what the
model itself does with your prompt, so you can compare settings.

An evaluation runs one prompt template ("Translate to French: {input}") on many examples and scores each answer against
the answer you expect (it must contain it, or match it exactly, ignoring case and punctuation at the ends). It runs in
the background, one example at a time, and people chatting go first.
"""
import re
import threading
import time

MAX_EXAMPLES = 50


def _norm(t):
    return re.sub(r"\s+", " ", str(t or "")).strip().strip(".!?,;:\"'").lower()


def score_one(answer, expected, how):
    a, e = _norm(answer), _norm(expected)
    if not e:
        return False
    if how == "exact":
        return a == e
    return re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(e), a) is not None


class Workbench:
    def __init__(self, lab):
        self.lab, self.lock, self.runs = lab, threading.Lock(), {}

    def _ask(self, system, prompt, temperature, max_tokens, smart):
        llm = self.lab.bot.llm
        ok, why = llm.check()
        if not ok:
            raise RuntimeError("The AI model isn't running: %s" % why)
        msgs = ([{"role": "system", "content": system[:4000]}] if system.strip() else []) + [{"role": "user", "content": prompt[:6000]}]
        t0 = time.time()
        self.lab.bot.hold_until = time.time() + 60
        if smart:
            with llm.smart():
                text = llm.chat(msgs, max_tokens=max_tokens, temperature=temperature)
                model = llm.used()
        else:
            text = llm.chat(msgs, max_tokens=max_tokens, temperature=temperature)
            model = llm.used()
        sec = time.time() - t0
        return {"text": text.strip(), "seconds": round(sec, 1), "words": len(text.split()),
                "speed": round(len(text.split()) / sec, 1) if sec > 0 else None, "model": model}

    @staticmethod
    def settings(body):
        try:
            temp = min(max(float(body.get("temperature", 0.4)), 0.0), 1.5)
            mt = min(max(int(body.get("max_tokens") or 300), 16), 1500)
        except (TypeError, ValueError):
            raise ValueError("Temperature must be a number from 0 to 1.5, and length a whole number.")
        return str(body.get("system") or ""), temp, mt, bool(body.get("smart"))

    def run(self, body):
        prompt = str(body.get("prompt") or "")
        if not prompt.strip():
            raise ValueError("Type a prompt first.")
        if self.lab.chat.busy:
            raise RuntimeError("Pi AI is answering a chat right now. Try again in a moment.")
        system, temp, mt, smart = self.settings(body)
        return self._ask(system, prompt, temp, mt, smart)

    def start_eval(self, owner, body):
        template = str(body.get("template") or "")
        if "{input}" not in template:
            raise ValueError("The prompt template needs {input} where each example goes.")
        rows = []
        for line in str(body.get("examples") or "").splitlines():
            if "=>" in line:
                i, e = line.split("=>", 1)
                if i.strip() and e.strip():
                    rows.append({"input": i.strip()[:500], "expected": e.strip()[:200]})
        if len(rows) < 2:
            raise ValueError("Add at least 2 examples, one per line, like: 2 + 2 => 4")
        rows = rows[:MAX_EXAMPLES]
        how = "exact" if body.get("match") == "exact" else "contains"
        system, temp, mt, smart = self.settings(body)
        with self.lock:
            r = self.runs.get(owner)
            if r and not r["done"]:
                raise ValueError("An evaluation is already running.")
            run = self.runs[owner] = {"done": False, "rows": rows, "results": [], "how": how, "started": time.time(), "stop": False}
        threading.Thread(target=self._eval, args=(run, template, system, temp, mt, smart), daemon=True).start()
        return self.view(owner)

    def _eval(self, run, template, system, temp, mt, smart):
        try:
            for r in run["rows"]:
                if run["stop"]:
                    break
                while self.lab.chat.busy:
                    time.sleep(2)
                try:
                    got = self._ask(system, template.replace("{input}", r["input"]), temp, mt, smart)
                    run["results"].append({"input": r["input"], "expected": r["expected"], "got": got["text"][:400], "seconds": got["seconds"],
                                           "ok": score_one(got["text"], r["expected"], run["how"])})
                except Exception as e:
                    run["results"].append({"input": r["input"], "expected": r["expected"], "got": "⚠️ " + str(e)[:200], "ok": False})
        finally:
            run["done"] = True

    def view(self, owner):
        r = self.runs.get(owner)
        if not r:
            return {"running": False, "results": []}
        ok = sum(1 for x in r["results"] if x["ok"])
        return {"running": not r["done"], "n": len(r["rows"]), "finished": len(r["results"]), "passed": ok, "how": r["how"],
                "score": round(100 * ok / len(r["results"])) if r["results"] else None, "results": r["results"]}

    def stop(self, owner):
        r = self.runs.get(owner)
        if r:
            r["stop"] = True
