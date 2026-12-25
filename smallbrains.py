"""🧠 Tiny brains trained on YOUR chats (features 21, 22 and 23).

  🧭 Router: guesses which tool a question needs (Wikipedia, math, Python, a picture, or just chat) from the words in it.
     A small numpy model (softmax regression on hashed words and letter groups), trained on which tool really answered
     your past questions. It's used to start looking things up early, while your spelling is still being fixed.
  ✏️ Spelling: learns your own typos from your messages and the fixed versions ("teh" → "the"). When every misspelled
     word in a new message is one it has seen, it fixes them itself, instantly, instead of asking the AI (5-8 s on a Pi).
  🏷️ Titles: learns which words of a first question end up in your chat titles (the ones you renamed count 3 times), and
     writes a title from the question's best few words, instantly, instead of asking the AI.

Your chats are encrypted, so these brains are never saved to disk: they're trained in memory when you sign in, and again
after every 10 new messages. Each brain only switches itself on once it's been tested on chats it didn't learn from.
"""
import difflib
import random
import re
import time
import zlib

import numpy as np

ROUTES = ["wikipedia", "math", "python", "image", "chat"]
DIM = 4096
STOP = set("a an the of to in on for and or is are was were be what who how why when where which do does did can could "
           "would should i me my you your it its this that with about please tell explain give show".split())


# ------------------------------------------------------------------ 🧭 the router
def _feats(text):
    t = text.lower()
    words = re.findall(r"[a-z0-9]+|[+\-*/=^?]", t)
    keys = words + [a + " " + b for a, b in zip(words, words[1:])] + ["#" + t[i:i + 3] for i in range(max(0, len(t) - 2))]
    v = np.zeros(DIM, np.float32)
    for k in keys:
        v[zlib.crc32(k.encode()) % DIM] += 1.0
    n = np.linalg.norm(v)
    return v / n if n else v


def route_of(ans):
    """Which tool really answered (the label the router learns)."""
    by = (ans.get("checked_by") or "").lower()
    if ans.get("image") or ans.get("picture") or ans.get("made_image"):
        return "image"
    if ans.get("tool") in ("math", "solve", "arith", "calc") or by == "python" and ans.get("checked") == "exact" and not ans.get("tool"):
        return "math"
    if by == "python" or ans.get("tool"):
        return "python"
    if ans.get("sources") or by == "source":
        return "wikipedia"
    return "chat"


class Router:
    def __init__(self):
        self.W, self.ready, self.accuracy, self.examples = None, False, None, 0

    def fit(self, pairs, epochs=60, lr=2.0):
        X = np.stack([_feats(q) for q, _ in pairs]) if pairs else np.zeros((0, DIM), np.float32)
        y = np.array([ROUTES.index(r) for _, r in pairs], int)
        W = np.zeros((DIM, len(ROUTES)), np.float32)
        for _ in range(epochs):
            z = X @ W
            z -= z.max(1, keepdims=True)
            p = np.exp(z)
            p /= p.sum(1, keepdims=True)
            p[np.arange(len(y)), y] -= 1
            W -= lr * (X.T @ p) / max(1, len(y)) + 1e-4 * W
        return W

    def train(self, pairs):
        self.examples = len(pairs)
        if len(pairs) < 20 or len({r for _, r in pairs}) < 2:
            self.ready = False
            return
        rnd = random.Random(7)
        pairs = pairs[:]
        rnd.shuffle(pairs)
        cut = max(5, len(pairs) // 5)                     # tested on a fifth it didn't learn from
        test, learn = pairs[:cut], pairs[cut:]
        W = self.fit(learn)
        right = sum(ROUTES[int(np.argmax(_feats(q) @ W))] == r for q, r in test)
        self.accuracy = right / len(test)
        self.W = self.fit(pairs)
        self.ready = self.accuracy >= 0.7

    def guess(self, text):
        """(route, confidence), or (None, 0) if it isn't trained (or tested well) yet."""
        if not self.ready:
            return None, 0.0
        z = _feats(text) @ self.W
        p = np.exp(z - z.max())
        p /= p.sum()
        k = int(np.argmax(p))
        return ROUTES[k], float(p[k])


# ------------------------------------------------------------------ ✏️ the spelling brain
def typo_pairs(typed, fixed):
    """Words you misspelled and how they were fixed, found by lining the two messages up."""
    a, b = re.findall(r"[A-Za-z']+", typed), re.findall(r"[A-Za-z']+", fixed)
    out = []
    sm = difflib.SequenceMatcher(None, [w.lower() for w in a], [w.lower() for w in b], autojunk=False)
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "replace" and i2 - i1 == j2 - j1:
            for w, r in zip(a[i1:i2], b[j1:j2]):
                if w.lower() != r.lower() and difflib.SequenceMatcher(None, w.lower(), r.lower()).ratio() >= 0.6 and len(w) >= 2:
                    out.append((w.lower(), r.lower()))
    return out


class Speller:
    def __init__(self):
        self.map, self.ready, self.accuracy, self.examples = {}, False, None, 0

    def train(self, pairs):
        """pairs: (what you typed, what it was fixed to)."""
        counts = {}
        for typed, fixed in pairs:
            for w, r in typo_pairs(typed, fixed):
                counts.setdefault(w, {}).setdefault(r, 0)
                counts[w][r] += 1
        # a typo that was fixed to different words ("there"/"their") isn't learned: it depends on the sentence
        self.map = {w: max(rs, key=rs.get) for w, rs in counts.items() if len(rs) == 1 or max(rs.values()) >= 3 * sorted(rs.values())[-2]}
        self.examples = sum(sum(rs.values()) for rs in counts.values())
        # tested: each fix it knows, learned from the other messages only
        right = total = 0
        for i, (typed, fixed) in enumerate(pairs[:200]):
            tp = typo_pairs(typed, fixed)
            if not tp:
                continue
            others = {}
            for j, (t2, f2) in enumerate(pairs):
                if j != i:
                    for w, r in typo_pairs(t2, f2):
                        others.setdefault(w, r)
            for w, r in tp:
                if w in others:
                    total += 1
                    right += others[w] == r
        self.accuracy = right / total if total else None
        self.ready = bool(self.map) and (self.accuracy is None or self.accuracy >= 0.9)

    def fix(self, text, is_word):
        """(fixed text, True) if every misspelled word is one it knows; (text, False) otherwise. is_word(w) says if a word
        is spelled right (the AI model's own word list)."""
        if not self.ready:
            return text, False
        unknown = False

        def swap(m):
            nonlocal unknown
            w = m.group(0)
            r = self.map.get(w.lower())
            if r:
                return r.capitalize() if w[:1].isupper() else r
            if len(w) >= 3 and not w[:1].isupper() and not is_word(w):
                unknown = True
            return w
        out = re.sub(r"[A-Za-z']+", swap, text)
        return out, not unknown


# ------------------------------------------------------------------ 🏷️ the title brain
def _words(t):
    return re.findall(r"[A-Za-z0-9][A-Za-z0-9'+#.-]*", t)


class Titler:
    def __init__(self):
        self.w, self.ready, self.score, self.examples = {}, False, None, 0

    def _learn(self, pairs):
        w = {}
        for q, title, weight in pairs:
            tw = {x.lower() for x in _words(title)}
            for x in {x.lower() for x in _words(q)}:
                w.setdefault(x, [0.0, 0.0])
                w[x][0] += weight * (x in tw)
                w[x][1] += weight
        return {k: (a + 0.2) / (n + 1.0) for k, (a, n) in w.items()}

    def _make(self, q, w):
        ws = _words(q)
        best, best_s = None, -1.0
        for n in (2, 3, 4):
            for i in range(0, max(1, len(ws) - n + 1)):
                span = ws[i:i + n]
                if not span or span[0].lower() in STOP or span[-1].lower() in STOP:
                    continue
                s = sum(w.get(x.lower(), 0.15 if x.lower() not in STOP else 0.0) for x in span) / len(span) + 0.02 * n
                if s > best_s:
                    best, best_s = span, s
        if not best:
            return None
        return " ".join(x if (x[:1].isupper() or any(c.isdigit() for c in x)) else x.capitalize() for x in best)

    def train(self, pairs):
        """pairs: (first question, title, weight)."""
        self.examples = len(pairs)
        if len(pairs) < 15:
            self.ready = False
            return
        rnd = random.Random(3)
        pairs = pairs[:]
        rnd.shuffle(pairs)
        cut = max(5, len(pairs) // 5)
        w = self._learn(pairs[cut:])
        scores = []
        for q, title, _ in pairs[:cut]:                  # word overlap with the title you kept, on chats it didn't learn from
            made = {x.lower() for x in _words(self._make(q, w) or "")}
            real = {x.lower() for x in _words(title)} - STOP
            scores.append(len(made & real) / len(made | real) if made | real else 0)
        self.score = sum(scores) / len(scores)
        self.w = self._learn(pairs)
        self.ready = self.score >= 0.5

    def title(self, q):
        return self._make(q, self.w) if self.ready else None


# ------------------------------------------------------------------ all three, for one person
class Brains:
    def __init__(self):
        self.router, self.speller, self.titler = Router(), Speller(), Titler()
        self.trained_at, self.messages_then, self.seconds = None, 0, None

    def train(self, chats):
        """chats: this person's chats (dicts with "messages", "title", "renamed")."""
        t0 = time.time()
        routes, typos, titles, n = [], [], [], 0
        for c in chats:
            msgs = [m for m in c.get("messages", []) if m.get("answers")]
            n += len(msgs)
            for m in msgs:
                a = next((x for x in m["answers"] if x.get("a")), None)
                if a and m.get("you") and not m.get("files"):
                    routes.append((m.get("fixed") or m["you"], route_of(a)))
                if m.get("you") and m.get("fixed") and m["fixed"] != m["you"] and m.get("fix_by") != "brain":
                    typos.append((m["you"], m["fixed"]))
            if msgs and c.get("titled") and c.get("title"):
                titles.append((msgs[0].get("fixed") or msgs[0].get("you", ""), c["title"], 3.0 if c.get("renamed") else 1.0))
        self.router.train(routes)
        self.speller.train(typos)
        self.titler.train(titles)
        self.trained_at, self.messages_then, self.seconds = time.time(), n, round(time.time() - t0, 2)

    def status(self):
        r, s, t = self.router, self.speller, self.titler
        pct = lambda x: None if x is None else round(100 * x)
        return {"trained_at": self.trained_at, "seconds": self.seconds,
                "router": {"examples": r.examples, "tested": pct(r.accuracy), "on": r.ready},
                "speller": {"examples": s.examples, "words": len(s.map), "tested": pct(s.accuracy), "on": s.ready},
                "titler": {"examples": t.examples, "tested": pct(t.score), "on": t.ready}}
