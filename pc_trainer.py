#!/usr/bin/env python3
"""🧠 Nightly helper-brain training on the PC (feature 9): fine-tunes a small 0.5B model with LoRA on Pi AI's checked
answers, then turns it into one GGUF file the Pi's llama.cpp can run.

The Pi sends the training set at night (pc_helper.py's /train). This file does the work:
  1. LoRA: small extra layers are trained on top of Qwen2.5-0.5B-Instruct; the model itself isn't changed.
  2. The training set is at least half real text (sentences from Wikipedia), never only answers it wrote itself: the
     "collapse guard" (feature 13), from the collapse experiment.
  3. The extra layers are merged in and saved as a GGUF file (8-bit, about 530 MB) for the Pi to download and test.
     The Pi keeps it only if it does better on questions it never practised (features 10 to 12).

    python pc_trainer.py train data.json out_dir        (what the helper runs)
"""
import json
import math
import os
import random
import subprocess
import sys
import time
import urllib.request
import zipfile

BASE = "Qwen/Qwen2.5-0.5B-Instruct"
HERE = os.path.dirname(os.path.abspath(__file__))
SYSTEM = "You are Pi AI's helper brain. Answer in one short, correct sentence."
# Replay (#157): everyday questions the ORIGINAL model answers before training; its own answers are mixed into the
# training so it keeps practising what it already knew. Tested on Akshaj's PC with his Pi's 35 real facts:
#   2 rounds (what it did first): 20% of the facts remembered on the Pi's exam, so it was undone;
#   12 rounds, no replay: 100% of the facts, but general questions fell from 5 of 6 to 3 of 6 (it forgot things);
#   8 rounds with replay: 97% of the facts, and 10 of 12 general questions (9 of 12 before training).
# (None of these are in the general questions it was tested on.)
REPLAY_Q = ["What is the capital of Italy?", "How many days are in a week?", "What color is the sky on a clear day?",
            "Who was the first person to walk on the Moon?", "What is the freezing point of water in Celsius?",
            "What is the tallest mountain in the world?", "What do bees make?", "How many hours are in a day?",
            "What is the capital of Germany?", "Which animal is known as the king of the jungle?",
            "What is H2O?", "Who invented the telephone?", "What is the longest river in Africa?", "How many sides does a triangle have?",
            "What is the capital of Canada?", "What does a thermometer measure?", "Which organ pumps blood around the body?",
            "What is the opposite of hot?", "What language is spoken in Brazil?", "What is the largest mammal?",
            "What is a resistor used for in a circuit?", "What does CPU stand for?", "What is the capital of Australia?",
            "How many minutes are in an hour?", "What is the closest star to Earth?", "What is photosynthesis?",
            "Who wrote the theory of relativity?", "What is the capital of Spain?", "What does an Arduino do?",
            "What is the speed of light?", "Which metal is liquid at room temperature?", "What is the main gas in Earth's air?",
            "What is the capital of Egypt?", "How many planets are in our solar system?", "What is gravity?"]


def examples(data):
    """(question, answer) pairs: the checked facts, plus real Wikipedia sentences as "Tell me about…" (at least half)."""
    facts = [(f["q"], f["a"] if len(f["a"].split()) > 3 else "%s." % f["a"].rstrip(".")) for f in data.get("facts", [])
             if f.get("q") and f.get("a")]
    real = [("Tell me a fact about %s." % r["title"], r["text"]) for r in data.get("real", []) if r.get("title") and r.get("text")]
    random.Random(1).shuffle(real)
    if real and len(real) < len(facts):                          # (the collapse guard: never less than half real text.
        real = (real * (len(facts) // len(real) + 1))[: len(facts)]   #  Real sentences are repeated: it used to drop facts
    elif not real:                                               #  instead, so one of 35 was never taught, #157)
        facts = []
    out = facts + real
    random.Random(2).shuffle(out)
    return out


def converter():
    """llama.cpp's convert_hf_to_gguf.py (and its gguf-py), downloaded once."""
    d = os.path.join(HERE, "llama.cpp-convert")
    script = None
    for root, _, files in os.walk(d) if os.path.isdir(d) else []:
        if "convert_hf_to_gguf.py" in files:
            script = os.path.join(root, "convert_hf_to_gguf.py")
            break
    if not script:
        os.makedirs(d, exist_ok=True)
        z = os.path.join(d, "llama.cpp.zip")
        urllib.request.urlretrieve("https://codeload.github.com/ggml-org/llama.cpp/zip/refs/heads/master", z)
        with zipfile.ZipFile(z) as zf:
            # (the converter, the gguf-py it uses, and its conversion/ folder: newer llama.cpp splits the converter up)
            keep = [n for n in zf.namelist() if n.split("/", 1)[-1].startswith(("convert_hf_to_gguf.py", "gguf-py/", "conversion/"))
                    or (n.count("/") == 1 and n.endswith(".py"))]
            zf.extractall(d, keep)
        os.remove(z)
        return converter()
    return script


def train(data_path, out_dir, minutes=180, epochs=8, status=None):     # (8 rounds: 2 was far too few to remember, #157)
    import torch
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer

    def say(**kw):
        if status is not None:
            status.update(kw)
        print(json.dumps(kw), flush=True)

    with open(data_path, encoding="utf-8") as f:
        data = json.load(f)
    pairs = examples(data)
    if len(pairs) < 20:
        raise ValueError("Only %d examples: it needs at least 20 to be worth training." % len(pairs))
    os.makedirs(out_dir, exist_ok=True)
    torch.manual_seed(0)
    torch.set_num_threads(max(1, min(6, (os.cpu_count() or 4) // 2)))
    say(state="loading", examples=len(pairs))
    tok = AutoTokenizer.from_pretrained(BASE, cache_dir=os.path.join(HERE, "models"))
    model = AutoModelForCausalLM.from_pretrained(BASE, dtype=torch.float32, cache_dir=os.path.join(HERE, "models"))
    model.eval()
    replay = []
    for q in REPLAY_Q:                                           # (replay: the original model's own answers, see above)
        p = tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}], tokenize=False, add_generation_prompt=True)
        ids = tok(p, return_tensors="pt")
        with torch.no_grad():
            g = model.generate(**ids, max_new_tokens=40, do_sample=False)
        replay.append((q, tok.decode(g[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()))
    pairs = pairs + [(q, a) for q, a in replay if a]
    model.train()
    model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=0.05, task_type="CAUSAL_LM",
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))

    def encode(q, a):
        prompt = tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}],
                                         tokenize=False, add_generation_prompt=True)
        p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
        a_ids = tok(a + tok.eos_token, add_special_tokens=False)["input_ids"]
        ids = (p_ids + a_ids)[:192]
        labels = ([-100] * len(p_ids) + a_ids)[:192]            # (it only learns the answer, not the question)
        return ids, labels

    rows = [encode(q, a) for q, a in pairs]
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=2e-4)
    batch = 8
    steps = epochs * math.ceil(len(rows) / batch)
    t0, step = time.time(), 0
    model.train()
    for ep in range(epochs):
        random.Random(ep).shuffle(rows)
        for i in range(0, len(rows), batch):
            part = rows[i:i + batch]
            n = max(len(r[0]) for r in part)
            ids = torch.tensor([r[0] + [tok.pad_token_id] * (n - len(r[0])) for r in part])
            lab = torch.tensor([r[1] + [-100] * (n - len(r[1])) for r in part])
            att = torch.tensor([[1] * len(r[0]) + [0] * (n - len(r[0])) for r in part])
            loss = model(input_ids=ids, attention_mask=att, labels=lab).loss
            loss.backward()
            opt.step()
            opt.zero_grad()
            step += 1
            say(state="training", step=step, steps=steps, loss=round(float(loss), 3), seconds=round(time.time() - t0))
            if time.time() - t0 > minutes * 60:                    # (stops in time for the morning)
                break
        if time.time() - t0 > minutes * 60:                        # (and doesn't start another round: it used to)
            break
    say(state="saving", steps_done=step, seconds=round(time.time() - t0))
    merged = model.merge_and_unload()
    hf_dir = os.path.join(out_dir, "hf")
    merged.save_pretrained(hf_dir, safe_serialization=True)
    tok.save_pretrained(hf_dir)
    return to_gguf(hf_dir, out_dir, step, len(pairs), t0, say)


def to_gguf(hf_dir, out_dir, step=0, n=0, t0=None, say=lambda **k: print(json.dumps(k))):
    gguf = os.path.join(out_dir, "helper-brain.gguf")
    t0 = t0 or time.time()
    script = converter()
    env = dict(os.environ, PYTHONPATH=os.path.join(os.path.dirname(script), "gguf-py"))
    p = subprocess.run([sys.executable, script, hf_dir, "--outfile", gguf, "--outtype", "q8_0"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    if p.returncode or not os.path.exists(gguf):
        raise RuntimeError("converting to GGUF failed: " + (p.stderr or p.stdout)[-300:])
    say(state="done", steps_done=step, examples=n, seconds=round(time.time() - t0), mb=round(os.path.getsize(gguf) / 1e6))
    return gguf


def compare(hf_dir, questions):
    """The trained model's answers next to the original's, for a quick look."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(BASE, cache_dir=os.path.join(HERE, "models"))
    out = {}
    for name, path in (("original", BASE), ("trained", hf_dir)):
        m = AutoModelForCausalLM.from_pretrained(path, dtype=torch.float32, cache_dir=os.path.join(HERE, "models"))
        for q in questions:
            p = tok.apply_chat_template([{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}], tokenize=False, add_generation_prompt=True)
            ids = tok(p, return_tensors="pt")
            g = m.generate(**ids, max_new_tokens=30, do_sample=False)
            out.setdefault(q, {})[name] = tok.decode(g[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    return out


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "compare":
        for q, a in compare(os.path.join(sys.argv[2], "hf"), sys.argv[3:]).items():
            print("Q: %s\n   original: %s\n   trained:  %s" % (q, a["original"], a["trained"]))
    elif len(sys.argv) >= 3 and sys.argv[1] == "convert":           # (just the GGUF step, for a model already trained)
        to_gguf(os.path.join(sys.argv[2], "hf"), sys.argv[2], say=lambda **k: print(json.dumps(k)))
    elif len(sys.argv) >= 4 and sys.argv[1] == "train":
        train(sys.argv[2], sys.argv[3], minutes=float(os.environ.get("TRAIN_MINUTES", "180")))
    else:
        print(__doc__)
