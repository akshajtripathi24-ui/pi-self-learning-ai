"""Part 6: self-training. The AI quizzes itself on Wikipedia, checks every answer, and learns from the checked ones.

How it learns (honestly): the model's own brain (its weights) can't be retrained on a Pi. What it can do is keep a
MEMORY of facts it checked against Wikipedia, and use them when you ask about the same thing. Nothing goes into the
memory unless it was checked: the answer has to be written, word for word, in the Wikipedia article.

One practice round:
  1. Pick a topic (the weakest ones come up most) and a Wikipedia article about it.
  2. The teacher (the same AI) writes a question about the article, with the answer copied from it.
  3. The checker (Python) throws the question out unless the answer really is in the article, word for word.
  4. The student (the same AI, without the article) answers. Python marks it right or wrong.
  5. The checked fact goes into the memory. A wrong answer also goes in the mistake notebook, and is asked again
     after 1, 3, 7 and 30 days (like flashcards), this time with the memory, to see that the memory fixed it.
Every 40 new facts, a new memory version is tested before it's kept (see exam()).
"""
import datetime
import json
import os
import random
import re
import threading
import time
from collections import deque

import lookup
from chatbot import Interrupted, pi_temperature

# Topic packs: each one is some search words. A round picks one word, searches Wikipedia, and takes a random result.
PACKS = {
    "space": ["planet", "moon of Jupiter", "spacecraft", "space telescope", "comet", "constellation", "astronaut", "galaxy", "Mars rover"],
    "science": ["chemical element", "physics law", "scientist", "invention", "mineral", "unit of measurement", "electricity"],
    "biology": ["mammal", "bird species", "human organ", "dinosaur", "insect", "tree species", "cell biology"],
    "geography": ["capital city", "river", "mountain", "island country", "desert", "lake", "US state"],
    "history": ["ancient civilization", "world war battle", "empire", "explorer", "US president", "revolution", "castle"],
    "technology": ["computer", "programming language", "video game console", "smartphone", "internet history", "microprocessor"],
    "robotics": ["robot", "industrial robot", "humanoid robot", "Raspberry Pi", "Arduino", "sensor", "electric motor"],
    "ai": ["artificial intelligence", "machine learning", "neural network", "chatbot", "computer vision", "Alan Turing"],
    "sports": ["Olympic sport", "football club", "tennis player", "FIFA World Cup", "basketball team"],
    "art": ["painting", "composer", "musical instrument", "novel", "sculpture", "architect"],
}
TOPICS = list(PACKS) + ["traps"]
KINDS = ["who", "what", "when", "where", "how many", "which"]          # question variety: one type each round
LEVELS = {1: "an easy question about the main fact in the first sentence",
          2: "a medium question about a fact in the first paragraph",
          3: "a hard question about a detail later in the text"}
LEVEL_CHARS = {1: 400, 2: 900, 3: 1800}
REPEAT_DAYS = [1, 3, 7, 30]                 # spaced repetition: ask a mistake again after this many days
FRESH_DAYS = 30                             # facts are checked against Wikipedia again after 30 days
VERSION_EVERY = 40                          # a new memory version (and its exam) every 40 new facts
MAX_FACTS = 5000
DEFAULTS = {"enabled": False, "packs": ["space", "science", "biology", "geography", "history", "technology", "robotics", "ai", "traps"],
            "custom": "", "hours": "any", "strict": True, "goal": None, "heat": 78}
PROBLEMS = {                                       # 📓 the training log, in the build log's style (feature 47): problem -> what it did
    "busy": ("Wikipedia was busy or the internet was down", "waited 5 minutes before asking again"),
    "short": ("the article it picked was too short, or a list of meanings", "skipped it and picked another"),
    "bad": ("the AI wrote a question the checker didn't trust", "threw the question out"),
    "repeat": ("the AI wrote a question almost the same as one it already had", "threw it out (the no-repeat filter)"),
    "judge": ("the answer was in the article, but not as the answer to that question", "threw the question out"),
    "hot": ("the Pi got hot", "rested until it cooled down"),
    "crash": ("something broke in the middle of a round", "wrote down the error and waited 15 seconds"),
    "held": ("too many facts didn't come from real text", "held the new one back until there are more checked Wikipedia facts (collapse guard)"),
}

TEACHER = """Here is part of an encyclopedia article about "{title}":

{text}

Write {level}. It must be a "{kind}" question if possible. Rules:
- Someone who hasn't read the text must understand the question, so say the full name ("{title}"), never "the text" or "it".
- The answer must be 1 to 6 words, copied exactly from the text.
- Don't put the answer in the question.

Reply in exactly this format:
QUESTION: ...
ANSWER: ..."""
JUDGE = """This text is from the article "{title}":
{text}

Question: {q}
Proposed answer: {a}

Does the text say that "{a}" is the answer to exactly this question? Be strict: if the text is about something else (for example a different thing in the sentence), say NO. Reply with only YES or NO."""
STUDENT = "Answer this question in a few words. If you're not sure, give your best guess.\n\n{memory}Question: {q}\nAnswer:"
MEMORY_NOTE = "Facts you checked before (they're true):\n{facts}\n\n"

WORD = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
LITTLE = set("a an the of to in on at by for from with and or is are was were be it its as that this".split())
GENERIC = {"law", "laws", "list", "history", "theory", "effect", "system", "species", "language", "series", "film", "band",
           "river", "lake", "mount", "city", "state", "county", "island", "university", "company", "inc", "ltd", "the"}
OPEN_Q = re.compile(r"\b(?:profession|known for|famous for|described as|"
                    r"best known|significance|importance|why)\b", re.I)
BAD_Q = re.compile(r"\b(?:the (?:text|passage|article|paragraph|excerpt)|mentioned above|according to (?:the )?text)\b", re.I)


def norm(text):
    return " ".join(w for w in WORD.findall((text or "").lower().replace(",", "")) if w not in LITTLE)


def has(big, small):
    """Is the phrase in the text, as whole words? ("art" isn't in "start".)"""
    small = norm(small)
    return bool(small) and re.search(r"(?:^| )%s(?: |$)" % re.escape(small), norm(big)) is not None


def words(text):
    return {w for w in WORD.findall((text or "").lower()) if w not in LITTLE and (len(w) > 2 or w[0].isdigit())}   # (numbers count: Apollo 11 isn't Apollo 13)


def stem(w):
    for end in ("ing", "ed", "es", "s"):
        if len(w) > len(end) + 3 and w.endswith(end):
            return w[:-len(end)]
    return w


def is_right(reply, answer):
    """Is the student's reply right? The answer (from the article) has to be in it: all of it, or for a longer answer,
    all its numbers and at least 3/4 of its words (so "the Atlantic" counts for "Atlantic Ocean")."""
    r, a = norm(reply), norm(answer)
    if not a:
        return False
    if re.search(r"(?:^| )%s(?: |$)" % re.escape(a), r):
        return True
    nums_a = re.findall(r"\d+(?:\.\d+)?", a)
    if nums_a and not all(n in re.findall(r"\d+(?:\.\d+)?", r) for n in nums_a):
        return False
    aw, rw = {stem(w) for w in a.split() if not w.isdigit()}, {stem(w) for w in r.split()}
    if not aw:
        return bool(nums_a)
    return len(aw) >= 2 and len(aw & rw) / len(aw) >= 0.75 or (len(aw) == 1 and aw <= rw and not nums_a and len(r.split()) <= 12)


def parse_teacher(text, title, article, strict=True):
    """The teacher's question and answer, if they pass every check (else ValueError with the reason)."""
    q = re.search(r"QUESTION:\s*(.+)", text or "")
    a = re.search(r"ANSWER:\s*(.+)", text or "")
    if not q or not a:
        raise ValueError("it didn't use the QUESTION / ANSWER format")
    q, a = q.group(1).strip(), a.group(1).strip().strip('."\'*')
    if not q.endswith("?") or not 10 <= len(q) <= 220:
        raise ValueError("that isn't a proper question")
    if not 1 <= len(a.split()) <= 6:
        raise ValueError("the answer should be 1 to 6 words")
    if not has(article, a):
        raise ValueError('the answer "%s" isn\'t in the article, so it can\'t be checked' % a)
    if has(q, a):
        raise ValueError("the question gives away the answer")
    kind = q.lower()
    months = r"January|February|March|April|May|June|July|August|September|October|November|December|century|BC|AD"
    if kind.startswith(("when", "what year", "in what year", "in which year")) and not re.search(r"\d|" + months, a):
        raise ValueError('a "when" question needs a date or year as its answer, not "%s"' % a)
    if kind.startswith(("how many", "how much", "how long", "how tall", "how far", "how old")) and not re.search(
            r"\d|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozen|hundred|thousand|million|billion|single)\b", a, re.I):
        raise ValueError('a "how many" question needs a number as its answer, not "%s"' % a)
    if kind.startswith(("who ", "whom ")) and not re.search(r"[A-Z]", a):
        raise ValueError('a "who" question needs a name as its answer, not "%s"' % a)
    whois = re.match(r"\s*(?:who|what) (?:is|was|are|were) (.+?)\?$", q, re.I)
    if OPEN_Q.search(q) or (whois and {stem(w) for w in words(whois.group(1))} <= {stem(w) for w in words(title)} | {"s"}):
        raise ValueError("the question is too open to mark fairly (it asks to describe something)")
    if BAD_Q.search(q):
        raise ValueError('it says "the text", but the student won\'t see the text')
    if strict:      # the question has to name what it's about: most of the title's own words ("Kirchhoff" AND "circuit")
        tw = {stem(w) for w in words(short(title))} - GENERIC or {stem(w) for w in words(short(title))}
        if len(tw & {stem(w) for w in words(q)}) < min(2, len(tw)):
            raise ValueError("the question doesn't say what it's about (%s)" % short(title))
    return q, a


def short(title):
    """The title without Wikipedia's (brackets): "Grok (chatbot)" is just "Grok"."""
    return re.sub(r"\s*\(.*?\)", "", title).strip() or title


def sentence_with(article, answer, before=False):
    """The sentence in the article that holds the answer (it goes in the memory, so the chat can use it).
    With before=True, the sentence before it too ("She was born in 1815" needs to know who "she" is)."""
    sents = lookup.SENTENCE.split(article.replace("\n", " "))
    for i, s in enumerate(sents):
        if has(s, answer):
            return ((sents[i - 1].strip() + " ") if before and i else "") + s.strip()[:400]
    return ""


NUMBER_WORDS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve".split())}


def numbers(text):
    """Every number in the text, small ones and words too ("two" is 2)."""
    t = (text or "").lower().replace(",", "")
    out = {float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", t)}
    return out | {float(NUMBER_WORDS[w]) for w in re.findall(r"[a-z]+", t) if w in NUMBER_WORDS}


def made_up_numbers(answer, text, question=""):
    """Numbers in the answer that aren't in the article or the question (strict: 5 moons is caught, even though it's small)."""
    known = numbers(text) | numbers(question)
    return sorted(("%g" % n) for n in numbers(answer) - known if not any(abs(n - k) <= max(abs(k) * 0.006, 0.5) for k in known))


def trap_question(rng):
    """A trick question that small AIs often get wrong, with Python's exact answer."""
    kind = rng.choice(["letters", "decimals", "backwards", "weekday", "multiply"])
    if kind == "letters":
        w = rng.choice(["strawberry", "mississippi", "bookkeeper", "banana", "committee", "assessment", "raspberry", "nevertheless",
                        "parallel", "occurrence", "balloon", "coffee", "tomorrow", "possession", "engineering"])
        ch = rng.choice(sorted(set(w)))
        return "How many times does the letter '%s' appear in the word '%s'? Answer with a number." % (ch, w), str(w.count(ch))
    if kind == "decimals":
        a = rng.randint(1, 20)
        x, y = "%d.%d" % (a, rng.randint(10, 19)), "%d.%d" % (a, rng.randint(2, 9))
        return "Which number is bigger: %s or %s?" % ((x, y) if rng.random() < 0.5 else (y, x)), str(max(float(x), float(y)))
    if kind == "backwards":
        w = rng.choice(["robot", "planet", "python", "sensor", "rocket", "orange", "garden", "silver", "puzzle"])
        return "Spell the word '%s' backwards, letter by letter." % w, w[::-1]
    if kind == "weekday":
        d = datetime.date(rng.randint(1950, 2030), rng.randint(1, 12), rng.randint(1, 28))
        return "What day of the week was %s?" % d.strftime("%B %-d, %Y"), d.strftime("%A")
    a, b = rng.randint(12, 99), rng.randint(12, 99)
    return "What is %d times %d?" % (a, b), str(a * b)


def trap_right(reply, answer):
    if re.fullmatch(r"[a-z]+", answer) and len(answer) >= 5 and not answer[0].isupper():   # spelled backwards
        letters = re.sub(r"[^a-z]", "", reply.lower())
        return answer in letters
    if re.fullmatch(r"\d+(?:\.\d+)?", answer):
        nums = re.findall(r"\d+(?:\.\d+)?", reply.replace(",", ""))
        return bool(nums) and float(nums[-1]) == float(answer) if "." not in answer else answer in nums   # (the last number: "47 times 38 is 1786")
    return answer.lower() in reply.lower()


def today(t=None):
    return time.strftime("%Y-%m-%d", time.localtime(t or time.time()))


class SelfTrainer:
    def __init__(self, data_dir, bot, chat=None):
        self.file = os.path.join(data_dir, "selftrain.json")
        self.days_dir = os.path.join(data_dir, "practice")
        self.bot, self.chat = bot, chat
        self.lock = threading.Lock()
        self.rng = random.Random()
        self.feed = deque(maxlen=40)          # practice replay: the newest rounds, for the web page
        self.stage, self.stage_since = None, 0
        self.hot = False
        self.status_note = ""
        self.saved_at = 0
        self.exam_wanted = False              # you pressed "Test it now"
        self.wiki_last = self.wiki_after = 0  # being polite to Wikipedia
        try:
            with open(self.file) as f:
                self.state = json.load(f)
        except (OSError, ValueError):
            self.state = {}
        st = self.state
        st.setdefault("settings", {})
        for k, v in DEFAULTS.items():
            st["settings"].setdefault(k, v)
        for k, v in (("facts", []), ("mistakes", []), ("exam_pool", []), ("versions", []), ("days", {}), ("recent", {}),
                     ("levels", {}), ("log", []), ("feedback", []), ("rounds", 0), ("bad_questions", 0), ("next_id", 1),
                     ("fixed", []), ("goal_done", None)):
            st.setdefault(k, v)

    def _feed(self, item):
        """The practice feed: the newest 40 for the page, and every one kept on disk by day (practice replay, feature 34)."""
        self.feed.appendleft(item)
        try:
            os.makedirs(self.days_dir, exist_ok=True)
            with open(os.path.join(self.days_dir, today() + ".jsonl"), "a") as f:
                f.write(json.dumps(item) + "\n")
            files = sorted(os.listdir(self.days_dir))
            for old in files[:-60]:                       # (60 days are kept)
                os.remove(os.path.join(self.days_dir, old))
        except OSError:
            pass
        kind = {"wait": "busy", "skip": "short", "bad": "bad"}.get(item.get("kind"))
        if kind:
            why = item.get("why", "")
            self.problem("repeat" if "almost like" in why else "judge" if "really say" in why else kind, why)

    def practice_days(self):
        try:
            return sorted((f[:-6] for f in os.listdir(self.days_dir) if f.endswith(".jsonl")), reverse=True)
        except OSError:
            return []

    def practice_day(self, day):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day or ""):
            return []
        try:
            with open(os.path.join(self.days_dir, day + ".jsonl")) as f:
                return [json.loads(l) for l in f if l.strip()][::-1]
        except (OSError, ValueError):
            return []

    def problem(self, kind, detail=""):
        """📓 One more time it ran into this problem (counted, with the latest example)."""
        with self.lock:
            pr = self.state.setdefault("problems", {})
            p = pr.setdefault(kind, {"count": 0, "first": time.time()})
            p["count"] += 1
            p["last"], p["example"] = time.time(), str(detail)[:200]

    def real_share(self, locked=False):
        """🧱 Collapse guard (feature 13): the share of its facts that come from real Wikipedia text.
        (locked=True: the caller already holds self.lock, which can't be taken twice.)"""
        if not locked:
            with self.lock:
                return self.real_share(locked=True)
        fs = self.state["facts"]
        return sum(1 for f in fs if f.get("sentence")) / len(fs) if fs else 1.0

    def compare(self, q):
        """🆚 Brain comparison (feature 33): the same question with its first memory version and with the newest."""
        st = self.state
        newest = len(st["versions"]) + 1
        out = []
        for label, top in (("v1 (its first memory)" if st["versions"] else "no memory yet", 1 if st["versions"] else 0), ("newest (v%d)" % newest, newest)):
            with self.lock:
                pool = [f for f in st["facts"] if f["version"] <= top]
            reply, used = self.student(q, with_memory=top > 0, pool=pool, for_you=True)
            out.append({"brain": label, "reply": reply, "facts": [{"q": f["q"], "a": f["a"], "title": f["title"]} for f in used]})
        return out

    # ------------------------------------------------------------ saving
    def save(self, force=False):
        if not force and time.time() - self.saved_at < 60:          # power-safe: saved at least every minute
            return
        tmp = self.file + ".tmp"
        with self.lock:
            data = json.dumps(self.state)
        with open(tmp, "w") as f:
            f.write(data)
        os.replace(tmp, self.file)
        self.saved_at = time.time()

    def log(self, text):
        with self.lock:
            self.state["log"] = (self.state["log"] + [{"time": time.time(), "text": text}])[-200:]

    # ------------------------------------------------------------ what to practice
    def score(self, topic, last=20):
        r = self.state["recent"].get(topic, [])[-last:]
        return (sum(r) / len(r)) if r else None

    def pick_topic(self):
        """Weak-topic finder: the lower its recent score, the more often a topic comes up. A learning goal comes first
        until it's reached. Your own topic ("volcanoes") comes up a third of the time."""
        s = self.state["settings"]
        goal = s.get("goal")
        if goal and goal.get("topic") in TOPICS and self.state["goal_done"] != goal:
            sc = self.score(goal["topic"], 30)
            if sc is None or len(self.state["recent"].get(goal["topic"], [])) < 30 or sc * 100 < goal.get("target", 90):
                return goal["topic"]
            with self.lock:
                self.state["goal_done"] = goal
            self.log("🎯 Goal reached: %d%% on %s." % (round(sc * 100), goal["topic"]))
        if s.get("custom") and self.rng.random() < 1 / 3:
            return "custom"
        packs = [p for p in s.get("packs", []) if p in TOPICS] or ["space"]
        weights = [1.15 - (self.score(p) if self.score(p) is not None else 0.5) for p in packs]
        return self.rng.choices(packs, weights)[0]

    def level(self, topic):
        return self.state["levels"].get(topic, 1)

    def adjust_level(self, topic):
        """Difficulty levels: up a level at 90% (last 20 at this level), down a level under 50%."""
        r = self.state["recent"].get(topic, [])
        if len(r) < 20 or self.state.get("level_since", {}).get(topic, 0) > len(r) - 20:
            return
        sc = sum(r[-20:]) / 20
        lv = self.level(topic)
        new = lv + 1 if sc >= 0.9 and lv < 3 else lv - 1 if sc < 0.5 and lv > 1 else lv
        if new != lv:
            with self.lock:
                self.state["levels"][topic] = new
                self.state.setdefault("level_since", {})[topic] = len(r)
            self.log("%s %s moved to level %d (%d%% on the last 20)." % ("⬆️" if new > lv else "⬇️", topic, new, round(sc * 100)))

    # ------------------------------------------------------------ the memory
    def recall(self, question, n=3, title=None, pool=None):
        """Checked facts that fit this question: they share 2 or more important words with it, including a word of
        the fact's article title (so a fact about Mars isn't used for a question about Jupiter)."""
        qw = {stem(w) for w in words(question)}
        found = []
        with self.lock:
            for f in (self.state["facts"] if pool is None else pool):
                tw = {stem(w) for w in words(f["title"])}
                same = bool(title) and f["title"] == title
                # a word of the fact's title has to be in the question, and every number in the title too
                # ("Apollo 13" doesn't fit a question about Apollo 11)
                if not same and (not tw & qw or any(w[0].isdigit() for w in tw - qw)):
                    continue
                fw = {stem(w) for w in words(f["q"] + " " + f["title"] + " " + f.get("sentence", ""))}
                overlap = len(qw & fw)
                if overlap >= 2:
                    found.append((overlap + (5 if same else 0), f["time"], f))
        found.sort(key=lambda x: (-x[0], -x[1]))
        return [f for _, _, f in found[:n]]

    def memory_note(self, question):
        """For the chat: the checked facts that fit, as a note for the AI (and the titles, to show under the answer)."""
        facts = self.recall(question)
        if not facts:
            return "", []
        note = "\nFacts that were checked against Wikipedia earlier (true; use them only if they answer the question):\n" + "\n".join(
            "- %s" % (f.get("sentence") or "%s %s" % (f["q"], f["a"])) for f in facts)
        return note, [{"title": f["title"], "url": f.get("url")} for f in facts]

    def is_repeat(self, q):
        """No-repeat filter: a question almost the same as one it already has is thrown out."""
        qw = words(q)
        with self.lock:
            for f in self.state["facts"][-1500:] + self.state["exam_pool"]:
                fw = words(f["q"])
                if qw and len(qw & fw) / len(qw | fw) > 0.6:
                    return True
        return False

    def add_fact(self, fact):
        if not fact.get("sentence") and self.state["facts"] and self.real_share() < 0.5 + 1 / max(2, len(self.state["facts"])):
            with self.lock:                                  # 🧱 collapse guard: held back until there's more real text
                self.state.setdefault("held", []).append(fact)
                self.state["held"] = self.state["held"][-500:]
            self.problem("held", fact.get("q", ""))
            return 0
        with self.lock:
            st = self.state
            fact.update(id=st["next_id"], time=time.time(), checked_at=time.time(), version=len(st["versions"]) + 1)
            st["next_id"] += 1
            st["facts"].append(fact)
            if len(st["facts"]) > MAX_FACTS:
                st["facts"] = st["facts"][-MAX_FACTS:]
            new = sum(1 for f in st["facts"] if f["version"] == len(st["versions"]) + 1)
        if fact.get("sentence") and self.state.get("held") and self.real_share() > 0.55:   # room again: one held fact comes back
            with self.lock:
                back = self.state["held"].pop(0)
            self.add_fact(back)
        return new

    # ------------------------------------------------------------ asking the AI
    def _ask(self, prompt, tokens, temp, for_you=False):
        """Chat always gets the Pi first: if you send a message, this question is dropped (Interrupted).
        (for_you: you asked for it yourself, like the brain comparison, so it isn't dropped.)"""
        waiting = lambda: time.time() < self.bot.hold_until or (self.chat is not None and self.chat.busy)
        return self.bot.llm.ask(prompt, max_tokens=tokens, temperature=temp, stop=None if for_you else waiting)

    def student(self, q, with_memory=False, title=None, pool=None, for_you=False):
        mem = ""
        used = []
        if with_memory:
            used = self.recall(q, 3, title, pool)
            if used:
                mem = MEMORY_NOTE.format(facts="\n".join("- " + (f.get("sentence") or "%s %s" % (f["q"], f["a"])) for f in used))
        return self._ask(STUDENT.format(memory=mem, q=q), 40, 0.1, for_you).strip().split("\n")[0][:200], used

    # ------------------------------------------------------------ Wikipedia
    def article(self, topic):
        """A random article for this topic: (title, url, text)."""
        term = self.state["settings"]["custom"] if topic == "custom" else self.rng.choice(PACKS[topic])
        cache = self.state.setdefault("searches", {})
        if term in cache and time.time() - cache[term][0] < 7 * 86400:       # one search gives 50 articles for a week
            hits = cache[term][1]                                            # (Wikipedia's search is its busiest part)
        else:
            self.polite()
            found = lookup._get({"action": "query", "list": "search", "srsearch": term, "srlimit": 50, "srnamespace": 0}, 8)
            hits = [h["title"] for h in found.get("query", {}).get("search", []) if not h["title"].startswith("List of")]
            with self.lock:
                cache[term] = [time.time(), hits]
                for k in sorted(cache, key=lambda k: cache[k][0])[:-60]:
                    del cache[k]
        if not hits:
            raise ValueError("Wikipedia found nothing for %s" % term)
        title = self.rng.choice(hits)
        return self.page(title)

    def polite(self):
        """At most one Wikipedia request every 10 seconds, and a 5-minute break after "too many requests"."""
        wait = max(self.wiki_after, self.wiki_last + 10) - time.time()
        if wait > 0:
            self.stage = "waiting to be polite to Wikipedia"
            time.sleep(wait)
        self.wiki_last = time.time()

    def page(self, title):
        self.polite()
        data = lookup._query({"titles": title, "exchars": "2500"}, 8)
        pages = data.get("pages", [])
        if not pages or not lookup._usable(pages[0]) or len(pages[0].get("extract", "")) < 200:
            raise ValueError("the article %s was too short or a list of meanings" % title)
        p = pages[0]
        text = re.sub(r"\n==.*?==\n", "\n", p["extract"]).strip()
        return p["title"], lookup.PAGE + p["title"].replace(" ", "_"), text

    # ------------------------------------------------------------ one round
    def round(self):
        st = self.state
        if self.exam_wanted:
            self.exam_wanted = False
            return self.exam(manual=True)
        due = self.due_mistake()
        if due:
            return self.requiz(due)
        if self.state["feedback"] and any(not f.get("done") for f in st["feedback"]):
            return self.check_feedback()
        stale = self.stale_fact()
        if stale:
            return self.refresh(stale)
        topic = self.pick_topic()
        if topic == "traps":
            return self.trap_round()
        t0 = time.time()
        lv = self.level(topic)
        kind = self.rng.choice(KINDS)
        self.stage, self.stage_since = "reading Wikipedia", time.time()
        try:
            title, url, text = self.article(topic)
        except OSError as e:                                   # offline, or Wikipedia is busy: not the AI's fault
            if "429" in str(e) or "busy" in str(e):
                self.wiki_after = time.time() + 300
            self._feed({"kind": "wait", "topic": topic, "why": "Wikipedia: " + str(e)[:160], "time": time.time()})
            return
        except ValueError as e:
            self._feed({"kind": "skip", "topic": topic, "why": str(e)[:200], "time": time.time()})
            return
        part = text[:LEVEL_CHARS[lv]]
        self.stage, self.stage_since = "writing a question", time.time()
        teacher = self._ask(TEACHER.format(title=short(title), text=part, level=LEVELS[lv], kind=kind), 120, 0.8)
        try:
            q, a = parse_teacher(teacher, title, part, st["settings"].get("strict", True))
            if self.is_repeat(q):
                raise ValueError("it already has a question almost like this one")
        except ValueError as e:
            with self.lock:
                st["bad_questions"] += 1
            self._feed({"kind": "bad", "topic": topic, "title": title, "why": str(e), "text": teacher.strip()[:300],
                                  "time": time.time()})
            return
        # the second check: the answer is in the article, but does the article really say it answers THIS question?
        # ("When was Jupiter discovered?" 1610: that's when its moons were discovered.) Tested: 9 of 10 right.
        self.stage, self.stage_since = "checking the question", time.time()
        judged = self._ask(JUDGE.format(title=short(title), text=sentence_with(part, a, before=True), q=q, a=a), 4, 0)
        if not judged.strip().upper().startswith("YES"):
            with self.lock:
                st["bad_questions"] += 1
            self._feed({"kind": "bad", "topic": topic, "title": title, "why": 'the article doesn\'t really say "%s" answers "%s"' % (a, q),
                                  "time": time.time()})
            return
        sentence = sentence_with(part, a)
        fact = {"q": q, "a": a, "title": title, "url": url, "topic": topic, "level": lv, "sentence": sentence}
        if self.rng.random() < 0.2 and len(st["exam_pool"]) < 60:       # held out: never in the memory, only for exams
            with self.lock:
                st["exam_pool"].append(fact)
            self._feed({"kind": "exam", "topic": topic, "title": title, "q": q, "time": time.time()})
            return
        self.stage, self.stage_since = "answering without the article", time.time()
        reply, _ = self.student(q)
        ok = is_right(reply, a)
        fact["known"] = ok
        new = self.add_fact(fact)
        with self.lock:
            if not ok:
                st["mistakes"].append({"fact": fact["id"], "q": q, "a": a, "wrong": reply, "title": title, "url": url,
                                       "topic": topic, "step": 0, "due": time.time() + REPEAT_DAYS[0] * 86400, "time": time.time()})
                st["mistakes"] = st["mistakes"][-1000:]
            self.count(topic, ok)
            st["rounds"] += 1
        self._feed({"kind": "quiz", "topic": topic, "level": lv, "title": title, "url": url, "q": q, "a": a,
                              "reply": reply, "ok": ok, "seconds": round(time.time() - t0), "time": time.time()})
        self.adjust_level(topic)
        if new >= VERSION_EVERY:
            self.exam()

    def count(self, topic, ok):
        st = self.state
        st["recent"].setdefault(topic, []).append(1 if ok else 0)
        st["recent"][topic] = st["recent"][topic][-100:]
        day = st["days"].setdefault(today(), {})
        d = day.setdefault(topic, [0, 0])
        d[0] += ok
        d[1] += 1
        if len(st["days"]) > 120:
            for k in sorted(st["days"])[:-120]:
                del st["days"][k]

    def trap_round(self):
        """Trick questions: letter counts, 9.11 vs 9.9, weekdays, big multiplication. Python knows the answers.
        (The chat already hands these to Python; this shows why, and tracks how often the AI alone gets them.)"""
        q, a = trap_question(self.rng)
        self.stage, self.stage_since = "answering a trick question", time.time()
        reply = self._ask("Answer in a few words.\n\nQuestion: %s\nAnswer:" % q, 40, 0.1).strip().split("\n")[0][:200]
        ok = trap_right(reply, a)
        with self.lock:
            self.count("traps", ok)
            self.state["rounds"] += 1
        self._feed({"kind": "quiz", "topic": "traps", "q": q, "a": a, "reply": reply, "ok": ok, "time": time.time(),
                              "title": "Python checked it"})

    # ------------------------------------------------------------ flashcards
    def due_mistake(self):
        now = time.time()
        with self.lock:
            due = [m for m in self.state["mistakes"] if m["due"] <= now and m["step"] < len(REPEAT_DAYS)]
        return min(due, key=lambda m: m["due"]) if due else None

    def requiz(self, m):
        """Spaced repetition: ask an old mistake again, this time with the memory. Right: wait longer for the next time
        (1, 3, 7, 30 days), then it's learned. Wrong: back to 1 day."""
        self.stage, self.stage_since = "re-asking an old mistake", time.time()
        reply, used = self.student(m["q"], with_memory=True, title=m["title"])
        ok = is_right(reply, m["a"])
        with self.lock:
            m["step"] = m["step"] + 1 if ok else 0
            m["last"] = reply
            if m["step"] < len(REPEAT_DAYS):
                m["due"] = time.time() + REPEAT_DAYS[m["step"]] * 86400
            if ok:
                m["fixed_at"] = time.time()
            if ok and m["step"] >= len(REPEAT_DAYS):
                self.state["fixed"] = (self.state["fixed"] + [{"q": m["q"], "a": m["a"], "time": time.time()}])[-300:]
            self.state.setdefault("requiz", [0, 0])
            self.state["requiz"][0] += ok
            self.state["requiz"][1] += 1
        self._feed({"kind": "requiz", "topic": m["topic"], "title": m["title"], "q": m["q"], "a": m["a"], "reply": reply,
                              "ok": ok, "step": m["step"], "memory": len(used), "time": time.time()})

    # ------------------------------------------------------------ fact freshness
    def stale_fact(self):
        old = time.time() - FRESH_DAYS * 86400
        with self.lock:
            for f in self.state["facts"]:
                if f.get("checked_at", 0) < old and f.get("url"):
                    return f
        return None

    def refresh(self, f):
        """Wikipedia can change: a fact older than 30 days is checked again, and removed if the article no longer says it."""
        self.stage, self.stage_since = "re-checking an old fact", time.time()
        try:
            _, _, text = self.page(f["title"])
        except ValueError:
            text = ""
        except OSError:
            with self.lock:
                f["checked_at"] = time.time() - (FRESH_DAYS - 1) * 86400        # no internet: try again tomorrow
            return
        with self.lock:
            if text and has(text, f["a"]):
                f["checked_at"] = time.time()
                keep = True
            else:
                self.state["facts"] = [x for x in self.state["facts"] if x is not f]
                keep = False
        if not keep:
            self.log('🗑️ Removed an old fact: Wikipedia\'s "%s" article no longer says "%s".' % (f["title"], f["a"]))
        self._feed({"kind": "fresh", "title": f["title"], "q": f["q"], "a": f["a"], "ok": keep, "time": time.time()})

    # ------------------------------------------------------------ learning from you
    def add_feedback(self, item):
        with self.lock:
            self.state["feedback"] = (self.state["feedback"] + [dict(item, time=time.time())])[-300:]

    def check_feedback(self):
        """👎 and "That's wrong": the question is looked up on Wikipedia. A correction you typed is learned only if
        Wikipedia says it too (the important words and every number in it are in the article)."""
        with self.lock:
            f = next(x for x in self.state["feedback"] if not x.get("done"))
        self.stage, self.stage_since = "checking your feedback", time.time()
        try:
            looked = lookup.lookup(f["q"])
        except Exception:
            looked = None
        result = "couldn't look it up"
        if looked:
            text = looked["text"]
            if f.get("fix"):
                fw = {stem(w) for w in words(f["fix"])} - {stem(w) for w in words(f["q"])}
                tw = {stem(w) for w in words(text)}
                ok = bool(fw) and len(fw & tw) / len(fw) >= 0.75 and not made_up_numbers(f["fix"], text)
                if ok:
                    self.add_fact({"q": f["q"], "a": f["fix"][:120], "title": looked["title"], "url": looked["url"], "topic": "you",
                                   "level": 0, "known": False, "sentence": f["fix"][:300], "from_you": True})
                    result = "learned: Wikipedia agrees"
                else:
                    result = "not learned: Wikipedia didn't say that"
            else:
                bad = made_up_numbers(f.get("a", ""), text, f["q"])
                result = ("you were right: the numbers %s aren't in Wikipedia" % ", ".join(bad) if bad else
                          "Wikipedia agrees with its numbers, so the problem may be in the wording")
        with self.lock:
            f["done"], f["result"] = True, result
        self.log("💬 Your feedback on \"%s\": %s." % (f["q"][:80], result))
        self._feed({"kind": "feedback", "q": f["q"], "fix": f.get("fix"), "result": result, "time": time.time()})

    # ------------------------------------------------------------ versions and exams
    def exam(self, manual=False):
        """Test before keeping. The new memory version must:
          1. still answer the facts it learned (the forgetting test: up to 30 of them, 85% or more), and
          2. not do worse on held-out questions it never practiced (more than 10 points below the last version).
        If it fails, the new facts are taken out again (automatic undo)."""
        st = self.state
        n = len(st["versions"]) + 1
        self.stage, self.stage_since = "taking the exam for memory v%d" % n, time.time()
        with self.lock:
            learned = [f for f in st["facts"] if f.get("topic") != "you"]
            sample = self.rng.sample(learned, min(30, len(learned)))
            held = list(st["exam_pool"])[-20:]
        right = sum(is_right(self.student(f["q"], True, f["title"])[0], f["a"]) for f in sample)
        held_right = sum(is_right(self.student(f["q"], True)[0], f["a"]) for f in held)
        remember = right / len(sample) if sample else 1
        held_score = held_right / len(held) if held else None
        last = next((v for v in reversed(st["versions"]) if v.get("kept")), None)
        worse = held_score is not None and last and last.get("held") is not None and held_score < last["held"] - 0.10
        kept = remember >= 0.85 and not worse
        with self.lock:
            facts_now = sum(1 for f in st["facts"] if f["version"] <= n)
            if not kept:
                st["facts"] = [f for f in st["facts"] if f["version"] != n]
                facts_now = len(st["facts"])
            st["versions"].append({"v": n, "time": time.time(), "remember": round(remember, 3), "held": None if held_score is None else round(held_score, 3),
                                   "facts": facts_now, "kept": kept, "manual": manual})
        why = "kept" if kept else ("undone: it remembered only %d%%" % round(remember * 100) if remember < 0.85 else
                                   "undone: held-out score fell from %d%% to %d%%" % (round(last["held"] * 100), round(held_score * 100)))
        try:
            import updater
            updater.fire("training-version", version=n, remembered=round(remember * 100), kept="yes" if kept else "no")
        except Exception:
            pass
        self.log("🧠 Memory v%d: remembered %d%% of %d learned facts%s, %s." % (
            n, round(remember * 100), len(sample), "" if held_score is None else ", %d%% on %d held-out questions" % (round(held_score * 100), len(held)), why))
        self.save(force=True)

    def go_back(self, v):
        """Reset to an earlier memory version: the facts learned after it are removed."""
        with self.lock:
            before = len(self.state["facts"])
            self.state["facts"] = [f for f in self.state["facts"] if f["version"] <= v]
            removed = before - len(self.state["facts"])
            self.state["versions"] = [x for x in self.state["versions"] if x["v"] <= v]
        self.log("↩️ Went back to memory v%d (%d newer facts removed)." % (v, removed))
        self.save(force=True)
        return removed

    # ------------------------------------------------------------ export and import (copy its learning to another Pi)
    def export(self):
        with self.lock:
            return {"kind": "pi-self-learning-ai memory", "exported": time.time(),
                    "facts": [f for f in self.state["facts"] if not f.get("from_you")], "versions": self.state["versions"]}

    def import_(self, data):
        if not isinstance(data, dict) or data.get("kind") != "pi-self-learning-ai memory":
            raise ValueError("That isn't a memory file from this AI.")
        have = {norm(f["q"]) for f in self.state["facts"]}
        added = 0
        for f in data.get("facts", [])[:MAX_FACTS]:
            if not isinstance(f, dict) or not all(isinstance(f.get(k), str) for k in ("q", "a", "title")):
                continue
            if norm(f["q"]) in have:
                continue
            self.add_fact({k: str(f.get(k, ""))[:400] for k in ("q", "a", "title", "url", "topic", "sentence")} | {"known": False, "imported": True})
            added += 1
        self.log("📥 Imported %d facts." % added)
        self.save(force=True)
        return added

    # ------------------------------------------------------------ reports
    def report(self):
        """'What I learned today': new facts, fixed mistakes and scores since midnight."""
        st = self.state
        midnight = time.mktime(datetime.date.today().timetuple())
        with self.lock:
            new = [f for f in st["facts"] if f["time"] >= midnight]
            fixed = [m for m in st["mistakes"] if m.get("fixed_at", 0) >= midnight]
            day = st["days"].get(today(), {})
        return {"facts": len(new), "new_unknown": [{"q": f["q"], "a": f["a"], "title": f["title"], "url": f.get("url")} for f in new if not f.get("known")][-8:],
                "fixed": [{"q": m["q"], "a": m["a"]} for m in fixed][-8:],
                "score": [sum(v[0] for v in day.values()), sum(v[1] for v in day.values())], "topics": day}

    def status(self):
        st = self.state
        with self.lock:
            topics = {t: {"score": self.score(t), "level": self.level(t), "answered": len(st["recent"].get(t, []))}
                      for t in TOPICS + ["custom"] if st["recent"].get(t) or t in st["settings"]["packs"]}
            curve = [{"day": d, "topics": v} for d, v in sorted(st["days"].items())[-30:]]
            out = {"enabled": st["settings"]["enabled"], "settings": st["settings"], "rounds": st["rounds"], "bad_questions": st["bad_questions"],
                   "facts": len(st["facts"]), "mistakes_open": sum(1 for m in st["mistakes"] if m["step"] < len(REPEAT_DAYS)),
                   "due": sum(1 for m in st["mistakes"] if m["step"] < len(REPEAT_DAYS) and m["due"] <= time.time()),
                   "learned": len(st["fixed"]), "requiz": st.get("requiz", [0, 0]), "exam_pool": len(st["exam_pool"]),
                   "versions": st["versions"][-20:][::-1], "topics": topics, "curve": curve, "log": st["log"][-25:][::-1],
                   "feedback": [f for f in st["feedback"] if f.get("done")][-5:][::-1], "goal_done": st["goal_done"] == st["settings"].get("goal") and st["goal_done"] is not None,
                   "packs": TOPICS, "real_share": round(self.real_share(locked=True), 3) if st["facts"] else None, "held": len(st.get("held", [])),
                   "problems": sorted(({"kind": k, "problem": PROBLEMS[k][0], "did": PROBLEMS[k][1], **v} for k, v in st.get("problems", {}).items() if k in PROBLEMS),
                                      key=lambda x: -x["count"])}
        out.update(feed=list(self.feed)[:25], stage=self.stage, stage_seconds=round(time.time() - self.stage_since) if self.stage else None,
                   hot=self.hot, temp=pi_temperature(), note=self.status_note, report=self.report())
        return out

    # ------------------------------------------------------------ the loop
    def can_train(self):
        """Quiet hours and Pi safety: only when switched on, nobody is chatting, the Chatbot practice isn't mid-question,
        the Pi is cool enough (rests at 78 °C until it's 70 °C), and, with "night only", between 10 pm and 7 am."""
        s = self.state["settings"]
        if not s["enabled"]:
            return "switched off"
        if s.get("hours") == "night" and 7 <= datetime.datetime.now().hour < 22:
            return "waiting for the night (10 pm to 7 am)"
        if time.time() < self.bot.hold_until or (self.chat is not None and self.chat.busy):
            return "waiting: someone is chatting (chat always goes first)"
        if self.bot.stage:
            return "waiting for the Chatbot practice to finish its question"
        temp = pi_temperature()
        if temp is not None:
            lim = int(s.get("heat") or 78)                 # 🌡️ your heat limit (feature 50): rests there, until 8 °C cooler
            was = self.hot
            self.hot = temp >= lim or (self.hot and temp > lim - 8)
            if self.hot and not was:
                self.problem("hot", "%s °C" % temp)
        if self.hot:
            return "resting: the Pi is hot (%s °C)" % temp
        return None

    def run(self):
        while True:
            why = self.can_train()
            self.status_note = why or "training"
            if why:
                self.save()
                time.sleep(2)
                continue
            if not self.bot.llm.check()[0]:
                self.status_note = "waiting for the AI model to start"
                time.sleep(10)
                continue
            try:
                self.round()
            except Interrupted:
                pass                                     # you sent a chat message: this round is dropped
            except Exception as e:
                self.log("⚠️ %s" % str(e)[:200])
                self.problem("crash", repr(e)[:200])
                time.sleep(15)
            finally:
                self.stage = None
            self.save()
            time.sleep(1)
