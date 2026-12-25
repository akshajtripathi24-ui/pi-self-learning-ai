"""⚙️ Auto-tune (feature 499): at night, find the fastest llama.cpp settings that still answer correctly.

It starts a second, temporary copy of the AI server on another port (the normal one keeps running), and for each set of
settings (how many CPU cores it uses, and how big a batch of words it reads at once):
  1. it measures how fast it reads a long prompt and how fast it writes (tokens a second),
  2. it asks 6 questions with known answers (temperature 0), and the settings only count if every answer is still right.
The fastest settings that pass are saved in ~/.config/pi-ai/llama-args, which the AI server uses from its next start
(setup-llamacpp.sh reads that file). Nothing is changed if no setting is both faster and still right.
"""
import json
import os
import subprocess
import time
import urllib.request

ARGS_FILE = os.path.expanduser("~/.config/pi-ai/llama-args")
CHECKS = [("What is the capital of France? Answer in one word.", ["paris"]),
          ("What is 7 times 8? Answer with just the number.", ["56"]),
          ("What is the chemical formula of water? Answer briefly.", ["h2o", "h₂o"]),
          ("Which planet is the largest in our solar system? Answer in one word.", ["jupiter"]),
          ("In what year did World War II end? Answer with just the year.", ["1945"]),
          ("What gas do plants take in from the air to make food? Answer in a few words.", ["carbon dioxide", "co2", "co₂"])]
LONG = ("Read this and then say OK. " + "The Raspberry Pi is a small computer made in the United Kingdom. " * 40)


def _post(port, path, body, timeout=300):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def _up(port, wait=180):
    t0 = time.time()
    while time.time() - t0 < wait:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=2) as r:
                if b"ok" in r.read():
                    return True
        except Exception:
            time.sleep(1)
    return False


def measure(port):
    """(prompt tokens/s, writing tokens/s, how many of the 6 checks were right)."""
    r = _post(port, "/completion", {"prompt": LONG, "n_predict": 1, "cache_prompt": False, "temperature": 0})
    read = r["timings"]["prompt_per_second"]
    r = _post(port, "/completion", {"prompt": "Write three sentences about the Moon.", "n_predict": 64, "cache_prompt": False, "temperature": 0, "seed": 1})
    write = r["timings"]["predicted_per_second"]
    right = 0
    for q, ok in CHECKS:
        a = _post(port, "/v1/chat/completions", {"messages": [{"role": "user", "content": q}], "max_tokens": 24, "temperature": 0, "seed": 1,
                                                 "chat_template_kwargs": {"enable_thinking": False}})["choices"][0]["message"]["content"].lower()
        right += any(x in a for x in ok)
    return round(read, 1), round(write, 1), right


def candidates(cores):
    ts = sorted({max(1, cores - 2), max(1, cores - 1), cores})
    return [["-t", str(t)] for t in ts] + [["-t", str(max(1, cores - 1)), "-ub", "256"], ["-t", str(max(1, cores - 1)), "-ub", "128"]]


def run(server_bin, model, port=8097, extra=(), cores=None, log=print):
    cores = cores or os.cpu_count() or 4
    results = []
    cands = candidates(cores)
    if current() not in cands:
        cands.insert(0, current())
    for args in cands:
        p = subprocess.Popen([server_bin, "-m", model, "--host", "127.0.0.1", "--port", str(port), "-c", "2048", "--jinja"] + list(extra) + args,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if not _up(port):
                log("⚠️ %s didn't start" % " ".join(args))
                continue
            read, write, right = measure(port)
            results.append({"args": args, "read": read, "write": write, "right": right})
            log("%-14s reads %6.1f tok/s, writes %5.1f tok/s, %d/6 right" % (" ".join(args), read, write, right))
        finally:
            p.terminate()
            try:
                p.wait(20)
            except subprocess.TimeoutExpired:
                p.kill()
        time.sleep(2)
    good = [r for r in results if r["right"] == len(CHECKS)]       # (only settings that got every check right)
    # what matters most on a Pi is how long you wait: writing a 100-word answer after reading a ~600-token prompt
    score = lambda r: 600 / max(r["read"], 0.1) + 130 / max(r["write"], 0.1)
    best = min(good, key=score) if good else None
    now = current()
    base = next((r for r in results if r["args"] == now), None)
    if best and base and base in good and score(best) > score(base) * 0.95:
        best = base                                                 # (not at least 5% faster: keep what it uses now)
    return {"results": results, "best": best, "seconds_per_answer": {(" ".join(r["args"])): round(score(r), 1) for r in results}, "time": time.time()}


def current():
    try:
        with open(ARGS_FILE) as f:
            return f.read().split()
    except OSError:
        return ["-t", "3"]


def model_path():
    try:
        with open(os.path.expanduser("~/.config/pi-ai/llama-model")) as f:
            p = f.read().strip()
            if os.path.exists(p):
                return p
    except OSError:
        pass
    import glob
    ms = [m for m in glob.glob(os.path.expanduser("~/models/*.gguf")) if "0.5b" not in m and "mmproj" not in m]
    return max(ms, key=os.path.getmtime) if ms else None


def save(best):
    os.makedirs(os.path.dirname(ARGS_FILE), exist_ok=True)
    with open(ARGS_FILE, "w") as f:
        f.write(" ".join(best["args"]) + "\n")
    return ARGS_FILE
