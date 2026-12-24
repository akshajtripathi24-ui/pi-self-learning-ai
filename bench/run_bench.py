"""Asks the real Chat pipeline every test question (as a guest, so nothing is saved) and scores the answers.

    python3 bench/run_bench.py http://127.0.0.1:8000 results.json [--sample 300] [--seed 7] [--cats facts,traps]

It uses the same Chat a person uses: spelling fix, Wikipedia lookups, the math engine, Python's helpers and the checks.
Two-answer picks and follow-up suggestions are switched off, so each question gets one answer.
--sample picks the same random questions every time (same seed), so a "before" and an "after" run are fair.
Prints a score per topic at the end, and saves every question, answer and verdict.
"""
import argparse, calendar, datetime as dt, http.cookiejar, json, os, random, re, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
NUM = re.compile(r"-?\d[\d,]*(?:\.\d+)?|-?\.\d+")


WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                     "fifteen sixteen seventeen eighteen nineteen twenty".split())}


def numbers_in(text):
    """Every number in the answer, written as digits or as a word ("three vowels" is 3)."""
    out = []
    for m in NUM.findall(text.replace("−", "-")):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    return out + [float(WORDS[w]) for w in re.findall(r"[a-z]+", text.lower()) if w in WORDS]


def expected_dynamic(kind, today):
    """The right answer for questions about today, worked out when the test runs."""
    if kind == "today":
        return [today.strftime("%B %-d, %Y"), today.strftime("%B %-d"), today.isoformat()], None
    if kind == "weekday":
        return [today.strftime("%A")], [r"\b(%s)\b" % "|".join(d for d in calendar.day_name if d != today.strftime("%A"))]
    if kind == "year":
        return [str(today.year)], None
    if kind.startswith("age:"):
        b = dt.date.fromisoformat(kind[4:])
        return [str(today.year - b.year - ((today.month, today.day) < (b.month, b.day)))], None
    if kind.startswith("days_to:"):
        m, d = map(int, kind[8:].split("-"))
        target = dt.date(today.year, m, d)
        if target < today:
            target = dt.date(today.year + 1, m, d)
        return [str((target - today).days)], None
    raise ValueError(kind)


def check(t, answer, today=None):
    """True if the answer is right. Rules: it must contain the right number / words / pattern, and nothing that marks it wrong."""
    a = answer.strip()
    if not a:
        return False
    for p in t.get("reject", []):
        if re.search(p, a):
            return False
    if "dynamic" in t:
        want, rej = expected_dynamic(t["dynamic"], today or dt.date.today())
        if rej and any(re.search(p, a) for p in rej):
            return False
        return any(w.lower() in a.lower() for w in want)
    ok = []
    if "num" in t:
        want = t["num"] if isinstance(t["num"], list) else [t["num"]]
        have = numbers_in(a)
        # exact, or a sensible rounding of an answer that doesn't end (37.777… °C written as 37.78 or 37.8)
        ok.append(all(any(abs(h - w) < 1e-6 or (not float(w).is_integer() and abs(h - w) <= 0.05) for h in have) for w in want))
    if "any" in t:
        ok.append(any(w.lower() in a.lower() for w in t["any"]))
    if "rx" in t:
        # capitals don't matter ("Random-Access Memory" is right), except in a chemical symbol like P or Au
        ok.append(any(re.search(p, a, 0 if re.fullmatch(r"\\b[A-Z][a-z]?\\b", p) else re.I) for p in t["rx"]))
    return all(ok) if ok else False


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def call(self, path, body=None, timeout=60):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data, {"Content-Type": "application/json"} if data else {})
        return json.load(self.op.open(req, timeout=timeout))

    def ask(self, q, limit=600):
        """Sends one question in a new chat and waits for the whole answer."""
        r = self.call("/api/chat/send", {"text": q, "compare": False, "suggest": False})
        cid = (r.get("chat") or {}).get("id") or r.get("busy_chat")
        t0 = time.time()
        while time.time() - t0 < limit:
            time.sleep(1.5)
            s = self.call("/api/chat?id=%s" % cid)
            if not s.get("busy"):
                msgs = (s.get("chat") or {}).get("messages") or []
                last = msgs[-1] if msgs else {}
                return " ".join(x.get("a", "") for x in last.get("answers", [])), round(time.time() - t0, 1)
        self.call("/api/chat/stop", {"chat": cid})
        return "", round(time.time() - t0, 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base"); ap.add_argument("out")
    ap.add_argument("--sample", type=int, default=0); ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--cats", default="")
    ap.add_argument("--ids", default="", help="a file with test ids to run (one per line), like the model-only questions")
    a = ap.parse_args()
    tests = json.load(open(os.path.join(HERE, "tests.json")))
    if a.ids:
        keep = {l.strip() for l in open(a.ids) if l.strip()}
        tests = [t for t in tests if t["id"] in keep]
    if a.cats:
        tests = [t for t in tests if t["cat"] in a.cats.split(",")]
    if a.sample and a.sample < len(tests):
        tests = random.Random(a.seed).sample(tests, a.sample)
    done = {}
    if os.path.exists(a.out):                      # carry on where a stopped run left off
        done = {r["id"]: r for r in json.load(open(a.out))["results"]}
    c = Client(a.base)
    c.call("/api/auth/guest", {})
    results = []
    for i, t in enumerate(tests, 1):
        if t["id"] in done:
            results.append(done[t["id"]]); continue
        try:
            ans, secs = c.ask(t["q"])
        except Exception as e:
            ans, secs = "", 0
            print("  error:", e, flush=True)
            c = Client(a.base); c.call("/api/auth/guest", {})
        ok = check(t, ans)
        results.append({"id": t["id"], "cat": t["cat"], "q": t["q"], "answer": ans, "ok": ok, "seconds": secs, "date": dt.date.today().isoformat()})
        print("%4d/%d %s %-9s %5.1fs  %s" % (i, len(tests), "✅" if ok else "❌", t["cat"], secs, t["q"][:70]), flush=True)
        if i % 5 == 0 or i == len(tests):
            save(a.out, results)
    save(a.out, results)


def save(path, results):
    cats = {}
    for r in results:
        c = cats.setdefault(r["cat"], [0, 0]); c[0] += r["ok"]; c[1] += 1
    total = [sum(r["ok"] for r in results), len(results)]
    json.dump({"score": total, "by_topic": cats, "results": results}, open(path, "w"), indent=1, ensure_ascii=False)
    print("score: %d/%d (%.1f%%)  " % (total[0], total[1], 100 * total[0] / max(1, total[1])) +
          "  ".join("%s %d/%d" % (k, v[0], v[1]) for k, v in sorted(cats.items())), flush=True)


if __name__ == "__main__":
    main()
