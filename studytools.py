"""Study helpers where Python does the exact part (features 693, 698, 700).

    plan(q)            "make a study plan for my science test on Friday: cells, atoms, forces"  -> an exact day-by-day plan
    grade(text)        the reading level (Flesch-Kincaid grade) of some text, counted by Python
    level_wanted(q)    "rewrite this for age 8: ..." -> (target grade, the text)
    compare(a, b)      the differences between two documents, line by line (Python's difflib)
"""
import datetime
import difflib
import re

import tools

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


# ---------------------------------------------------------------- 📅 study plan (feature 700)
def _when(text, today):
    t = text.lower()
    m = re.search(r"\bin\s+(\d{1,3})\s+days?\b", t)
    if m:
        return today + datetime.timedelta(days=int(m.group(1)))
    if re.search(r"\btomorrow\b", t):
        return today + datetime.timedelta(days=1)
    m = re.search(r"\bin\s+(a|one|two|three|\d)\s+weeks?\b", t)
    if m:
        n = {"a": 1, "one": 1, "two": 2, "three": 3}.get(m.group(1)) or int(m.group(1))
        return today + datetime.timedelta(days=7 * n)
    m = re.search(r"\b(next\s+)?(%s)\b" % "|".join(WEEKDAYS), t)
    if m:
        ahead = (WEEKDAYS.index(m.group(2)) - today.weekday()) % 7 or 7
        return today + datetime.timedelta(days=ahead + (7 if m.group(1) and ahead < 7 else 0))
    m = re.search(r"(%s\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?|\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?%s(?:,?\s+\d{4})?|\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2})"
                  % (tools.MONTH_RE, tools.MONTH_RE), t)
    if m:
        return tools._parse_date(m.group(1), today, future=True)
    return None


def _topics(q):
    if ":" in q:                                          # "...on Friday: cells, atoms, forces"
        t = q.split(":", 1)[1]
    else:
        m = re.search(r"\b(?:topics?|covers?|covering|chapters?|units?|on|about)\b\s*[:\-]?\s*(.+)$", q, re.I)
        if not m:
            return []
        t = m.group(1)
    t = re.sub(r"\b(?:test|exam|quiz)\b.*?\b(?:on|is|in)\b\s+(?:%s|next\s+\w+|tomorrow|in\s+\d+\s+\w+)[^,:]*" % "|".join(WEEKDAYS), "", t, flags=re.I)
    parts = re.split(r"\s*(?:,|;|\band\b|&|\+)\s*", t)
    out = []
    for p in parts:
        p = re.sub(r"^(?:the|my)\s+", "", p.strip(" .!?"), flags=re.I)
        if 2 <= len(p) <= 60 and not re.fullmatch(r"(?:%s|tomorrow|next week)" % "|".join(WEEKDAYS), p, re.I) and p.lower() not in [x.lower() for x in out]:
            out.append(p)
    return out[:12]


def plan(q, today=None):
    """A study plan, or None if this isn't a request for one. Returns {"text", "days"} or {"ask": "..."}."""
    if not re.search(r"\b(?:study|revision)\s+(?:plan|schedule)\s+(?:for|before)\b|\b(?:make|create|give|build|write|need|want)\b.{0,20}"
                     r"\b(?:study|revision)\s+(?:plan|schedule)\b|\bplan\s+(?:my\s+)?(?:studying|revision)\b", q or "", re.I) \
            or re.match(r"^\s*(?:what|how|why|is|are|does|do)\b", q or "", re.I):
        return None
    today = today or datetime.date.today()
    test = _when(q, today)
    topics = _topics(q if ":" in q else re.sub(r"^.*?\b(?:for|before)\b", "", q, count=1, flags=re.I))
    assumed = []
    if not test:          # (no date: a week from today, and it says so, instead of asking: "decide it yourself", #159)
        test = today + datetime.timedelta(days=7)
        assumed.append("the test is in a week (%s)" % test.strftime("%A, %B %-d"))
    days = (test - today).days
    if days < 1:
        return {"ask": "📅 That date is today or already past (%s). Which day is the test?" % tools._date_text(test)}
    if not topics:        # (topics that work for any subject)
        topics = ["your class notes", "key words and definitions", "practice problems", "past quizzes and homework mistakes"]
        assumed.append("general topics, since you didn't list any")
    study_days = [today + datetime.timedelta(days=k) for k in range(days)]          # today .. the day before the test
    rows = []
    if len(study_days) == 1:
        rows.append((study_days[0], "Go over everything: " + ", ".join(topics) + ". Then a practice quiz."))
    else:
        learn = study_days[:-1]                                                        # the last day is for review
        per = [[] for _ in learn]
        for i, tp in enumerate(topics):                    # spread evenly: topic i starts on day i * days / topics
            per[i * len(learn) // len(topics)].append(tp)
        seen, turn = [], 0
        for d, tps in zip(learn, per):
            if tps:
                back = (" + quick review: " + ", ".join(seen[-2:])) if seen else ""
                rows.append((d, "Learn: " + ", ".join(tps) + back))
                seen += tps
            else:                                          # a practice day: take turns with what you've learned so far
                pick = seen[turn % len(seen)]
                turn += 1
                rows.append((d, "Practice questions on " + pick + (" (or take a rest day)" if len(learn) > 6 and turn % 3 == 0 else "")))
        rows.append((study_days[-1], "Review everything (" + ", ".join(topics) + "), then a practice test. Sleep well!"))
    table = "| Day | Date | What to do |\n|---|---|---|\n" + "\n".join("| %d | %s | %s |" % (k + 1, d.strftime("%a %b ") + str(d.day), what)
                                                                    for k, (d, what) in enumerate(rows))
    text = ("📅 **Your study plan:** %d topic%s, %d day%s until the test on **%s**.\n\n%s\n\n**Test day (%s):** a quick look at your notes, "
            "breakfast, and you're ready.\n\n*Python worked out the dates and spread the topics evenly; the last day is for review.*" % (
                len(topics), "" if len(topics) == 1 else "s", days, "" if days == 1 else "s", test.strftime("%A, %B ") + str(test.day),
                table, test.strftime("%a %b ") + str(test.day)))
    if assumed:
        text = "*I assumed %s. Tell me the real %s to change it, like: study plan for my science test on Friday: cells, atoms, forces.*\n\n" % (
            " and ".join(assumed), "day and topics" if len(assumed) > 1 else "day" if "week" in assumed[0] else "topics") + text
    return {"text": text, "days": rows}


# ---------------------------------------------------------------- 📖 reading level (feature 698)
def _syllables(word):
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    return max(1, len(re.findall(r"[aeiouy]{1,2}", w)))


def grade(text):
    """The Flesch-Kincaid grade level: about the school grade that can read it (age is roughly grade + 5)."""
    text = re.sub(r"[#*_`>|]", " ", text or "")
    sentences = max(1, len(re.findall(r"[.!?]+(?:\s|$)", text)) or 1)
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", text)
    if len(words) < 5:
        return None
    syl = sum(_syllables(w) for w in words)
    return round(max(0.0, 0.39 * len(words) / sentences + 11.8 * syl / len(words) - 15.59), 1)


AGES = {"5": 0, "6": 1, "7": 2, "8": 3, "9": 4, "10": 5, "11": 6, "12": 7, "13": 8, "14": 9}


def level_wanted(q):
    """("rewrite this for age 8: ...") -> (target grade, label, the text), or None."""
    m = re.match(r"^\s*(?:please\s+)?(?:re-?write|simplify|explain|make)\s+(?:this|it|the\s+text|the\s+following)?\s*(?:so\s+)?(?:for|that)?\s*(?:an?\s+)?"
                 r"(?:(?:age|an?\s+)?\s*(\d{1,2})[-\s]?(?:year[-\s]?old|years?\s+old)?|(?:age\s+)?(\d{1,2})|(adults?|grown-?ups?|a\s+kid|kids|a\s+child|children))\s*"
                 r"(?:can\s+(?:read|understand)\s+(?:it)?)?\s*[:\-]\s*(.{40,})$", q or "", re.I | re.S)
    if not m:
        return None
    age = m.group(1) or m.group(2)
    if age:
        if age not in AGES:
            return None
        return AGES[age], "age %s" % age, m.group(4).strip()
    who = m.group(3).lower()
    return (9, "adults (plain, clear writing)", m.group(4).strip()) if who.startswith(("adult", "grown")) else (3, "a kid (about age 8)", m.group(4).strip())


# ---------------------------------------------------------------- 🆚 compare two documents (feature 693)
def compare(name_a, text_a, name_b, text_b, limit=40):
    """The changes from document A to B, by sentence, counted exactly by Python."""
    def units(t):
        t = re.sub(r"\s+", " ", t or "").strip()
        return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", t) if s.strip()]
    a, b = units(text_a), units(text_b)
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    added, removed, changed = [], [], []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "insert":
            added += b[j1:j2]
        elif op == "delete":
            removed += a[i1:i2]
        elif op == "replace":
            for k in range(max(i2 - i1, j2 - j1)):
                old = a[i1 + k] if i1 + k < i2 else None
                new = b[j1 + k] if j1 + k < j2 else None
                if old and new and difflib.SequenceMatcher(a=old.split(), b=new.split()).ratio() >= 0.4:
                    changed.append((old, new))
                elif old and new:                          # (mostly different: really one removed and another added)
                    removed.append(old)
                    added.append(new)
                elif new:
                    added.append(new)
                else:
                    removed.append(old)
    same = round(100 * sm.ratio())
    out = ["🆚 **%s → %s**: %d%% the same. %d sentence%s changed, %d added, %d removed (counted by Python, sentence by sentence)." % (
        name_a, name_b, same, len(changed), "" if len(changed) == 1 else "s", len(added), len(removed))]

    def words(old, new):                                   # show just the words that changed
        ow, nw = old.split(), new.split()
        parts = []
        for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=ow, b=nw).get_opcodes():
            if op == "equal":
                parts.append(" ".join(nw[j1:j2]) if j2 - j1 <= 6 else " ".join(nw[j1:j1 + 3]) + " … " + " ".join(nw[j2 - 3:j2]))
            else:
                parts.append(("~~%s~~ " % " ".join(ow[i1:i2]) if i2 > i1 else "") + ("**%s**" % " ".join(nw[j1:j2]) if j2 > j1 else ""))
        return " ".join(p for p in parts if p).strip()
    if changed:
        out.append("\n**Changed:**\n" + "\n".join("- %s" % words(o, n) for o, n in changed[:limit]))
    if added:
        out.append("\n**Added:**\n" + "\n".join("- %s" % s[:300] for s in added[:limit]))
    if removed:
        out.append("\n**Removed:**\n" + "\n".join("- ~~%s~~" % s[:300] for s in removed[:limit]))
    if not (changed or added or removed):
        out.append("\nThey're the same, word for word (apart from spacing).")
    return "\n".join(out)


# ---------------------------------------------------------------- ✍️ a writing style from a sample (feature 633)
STYLE_PROMPT = ("Describe the WRITING STYLE of the sample as 3 to 5 short instructions for a writer who wants to write like this: tone, "
                "how it talks to the reader, word choice, sentence rhythm and formatting habits. Don't mention the sample's topic, "
                "names or facts. Write only the instructions, one per line, starting with a verb.")


def style_stats(sample):
    """What Python can measure about a writing sample."""
    words = re.findall(r"[A-Za-z][A-Za-z'-]*", sample)
    sentences = [x for x in re.split(r"(?<=[.!?])\s+", sample.strip()) if re.search(r"[A-Za-z]", x)]
    per = round(len(words) / max(1, len(sentences)))
    notes = ["Sentences: about %d words each." % per, "Reading level: about grade %s." % grade(sample)]
    if re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", sample):
        notes.append("Uses emoji now and then.")
    ex = sample.count("!") / max(1, len(sentences))
    if ex > 0.25:
        notes.append("Uses exclamation marks often.")
    if sum(1 for x in sentences if x.endswith("?")) / max(1, len(sentences)) > 0.2:
        notes.append("Asks the reader questions.")
    if re.search(r"\b(?:I|I'm|my|me)\b", sample) and len(re.findall(r"\b(?:I|I'm|my|me)\b", sample)) / max(1, len(words)) > 0.02:
        notes.append("Writes in the first person (I, my).")
    return notes


# ---------------------------------------------------------------- 💡 brainstorm, then rank (feature 697)
BRAINSTORM = re.compile(r"^\s*(?:please\s+)?(?:brainstorm|give\s+me\s+(?:some\s+)?ideas?\s+(?:for|about|on)|come\s+up\s+with\s+(?:some\s+)?ideas?\s+(?:for|about))\s*:?\s*(.{3,300})$", re.I | re.S)
BRAINSTORM_SCHEMA = {"type": "object", "properties": {"ideas": {"type": "array", "minItems": 5, "maxItems": 8, "items": {
    "type": "object", "properties": {"idea": {"type": "string"}, "why": {"type": "string"},
                                    "impact": {"type": "integer", "minimum": 1, "maximum": 5}, "effort": {"type": "integer", "minimum": 1, "maximum": 5}},
    "required": ["idea", "why", "impact", "effort"]}}}, "required": ["ideas"]}


def brainstorm_topic(q):
    m = BRAINSTORM.match(q or "")
    return m.group(1).strip(" ?.") if m else None


def rank_ideas(topic, ideas):
    """Python ranks the ideas: score = impact x 2 - effort (more good, less work first), ties keep the AI's order."""
    seen, clean = set(), []
    for it in ideas:
        key = re.sub(r"\W+", " ", it["idea"].lower()).strip()
        if key and key not in seen:
            seen.add(key)
            clean.append(it)
    ranked = sorted(enumerate(clean), key=lambda x: (-(x[1]["impact"] * 2 - x[1]["effort"]), x[0]))
    def cut(t, n):                                         # (at a word, not in the middle of one)
        t = " ".join(t.replace("|", "/").split())
        return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    rows = "\n".join("| %d | %s | %s | %s | %s | **%d** |" % (k + 1, cut(it["idea"], 100), cut(it["why"], 140),
                                                            "⭐" * it["impact"], "🔨" * it["effort"], it["impact"] * 2 - it["effort"])
                     for k, (_, it) in enumerate(ranked))
    return ("💡 **%d ideas for: %s**, best first\n\n| # | Idea | Why | Impact | Effort | Score |\n|---|---|---|---|---|---|\n%s\n\n"
            "*The AI rated impact and effort (1 to 5); Python worked out the score (impact × 2 − effort) and sorted them, so "
            "big wins that are easy come first. The ratings are the AI's guesses, so trust your own judgement too.*") % (len(ranked), topic, rows)


# ---------------------------------------------------------------- 🧐 check an argument for weak spots (feature 699)
ARGUE = re.compile(r"^\s*(?:please\s+)?(?:check|find|look\s+for|what\s+are)\s+(?:the\s+)?(?:weak\s+spots|weaknesses|holes|flaws|problems)\s+(?:in|of)\s+"
                   r"(?:my|this|the)\s+(?:argument|essay|reasoning|paragraph|claim)\s*:?\s*(.{60,})$|"
                   r"^\s*(?:please\s+)?(?:check|critique)\s+(?:my|this)\s+argument\s*:?\s*(.{60,})$", re.I | re.S)
ARGUE_SCHEMA = {"type": "object", "properties": {
    "claim": {"type": "string"}, "strongest_point": {"type": "string"},
    "weak_spots": {"type": "array", "minItems": 1, "maxItems": 5, "items": {"type": "object", "properties": {
        "quote": {"type": "string"}, "problem": {"type": "string"}, "fix": {"type": "string"}}, "required": ["quote", "problem", "fix"]}}},
    "required": ["claim", "strongest_point", "weak_spots"]}


def argument_text(q):
    m = ARGUE.match(q or "")
    return (m.group(1) or m.group(2)).strip() if m else None


def _norm(t):
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", (t or "").lower())).strip()


def check_argument(text, result):
    """Keeps only weak spots whose quote really is in the text (Python checks it), and writes the answer."""
    body = _norm(text)
    kept, dropped = [], 0
    for w in result["weak_spots"]:
        q = _norm(w["quote"])
        words = q.split()
        found = q and (q in body or (len(words) >= 4 and difflib.SequenceMatcher(a=q, b=body).find_longest_match(0, len(q), 0, len(body)).size >= 0.8 * len(q)))
        if found:
            kept.append(w)
        else:
            dropped += 1
    lines = ["🧐 **Your main claim:** %s" % result["claim"], "", "💪 **Strongest point:** %s" % result["strongest_point"], ""]
    if kept:
        lines.append("**Weak spots** (each quote checked by Python: it's really in your text):")
        for k, w in enumerate(kept, 1):
            lines += ["", "%d. > %s" % (k, w["quote"].strip()), "   - **Problem:** %s" % w["problem"], "   - **Try:** %s" % w["fix"]]
    else:
        lines.append("I couldn't find a weak spot I could point to in your exact words.")
    if dropped:
        lines += ["", "*(%d more weak spot%s left out, because the AI quoted words that aren't in your text.)*" % (dropped, "" if dropped == 1 else "s")]
    return "\n".join(lines)


# ---------------------------------------------------------------- 💭 a short summary of long thinking (feature 619)
CONCLUDE = re.compile(r"(?:^(?:so|therefore|thus|hence|finally)\b|\b(?:that means|this means|which means|the answer is|answer:|in total|"
                      r"it must be|that gives|we get|equals?|i(?:'ll| will) (?:go with|answer))\b)", re.I)
META = re.compile(r"\b(?:constraints?|instructions?|prompt|guidelines?|rules?|tone|format|sentence count|role|task|note|date|today|"
                  r"student(?:'s)? name|the user|system|draft(?:ing)?|output|sentences?|friendly|jokes?|offers?|hallucinat\w*)\b", re.I)


def think_summary(text, most=3):
    """2 or 3 lines from long thinking: its real reasoning steps (conclusions and calculations), word for word, picked by
    Python. Lines where the model only re-reads its instructions are skipped."""
    if len(text or "") < 600:
        return None
    units = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*•]+|\d+[.)])\s*", "", line).replace("**", "").strip()
        for part in re.split(r"(?<=[.!?])\s+", line):
            part = part.strip()
            if 12 <= len(part) <= 300 and not part.endswith(":"):
                units.append(part)
    if len(units) < 4:
        return None

    def worth(u):
        if META.search(u):
            return 0
        return (2 if CONCLUDE.search(u) else 0) + (2 if re.search(r"\d", u) and re.search(r"=|×|÷|\bper\b|\btimes\b", u) else 0)
    picked, seen = [], set()
    for i, u in enumerate(units):                          # (a step it repeated counts once: its last time)
        if worth(u) >= 2:
            key = re.sub(r"\W+", " ", re.sub(r"^\d+\)\s*", "", u.lower())).strip()
            if key in seen:
                picked = [j for j in picked if re.sub(r"\W+", " ", re.sub(r"^\d+\)\s*", "", units[j].lower())).strip() != key]
            seen.add(key)
            picked.append(i)
    keep = picked[-most:]
    if not keep:                                           # (no real conclusion or calculation: no summary, rather than a useless one)
        return None
    return {"points": [units[i] for i in keep], "steps": len(units)}


# ---------------------------------------------------------------- 📄 summarize a document into bullets with page numbers (feature 695)
SUMMARY_ASK = re.compile(r"\b(?:summari[sz]e|summary|key\s+points|main\s+points|bullet\s+points|tl;?dr)\b", re.I)
PAGES_SCHEMA = {"type": "object", "properties": {"points": {"type": "array", "minItems": 3, "maxItems": 8, "items": {
    "type": "object", "properties": {"point": {"type": "string"}, "page": {"type": "integer", "minimum": 1}}, "required": ["point", "page"]}}},
    "required": ["points"]}
_STOP = set("this that with from they them their there have has were was are and the for not but you your into about which when what will would "
            "could should than then also just like more most some such only other over very each many much been being".split())


def _content(t):
    return {w for w in re.findall(r"[a-z0-9]+", (t or "").lower()) if len(w) >= 4 and w not in _STOP}


def paged_text(parts, budget=6000):
    """The pages of a document, shortened evenly to fit a small model: (text for the AI, {page: full text}, shortened?)."""
    pages = {}
    for label, text in parts:
        m = re.fullmatch(r"page\s+(\d+)", label or "", re.I)
        if m:
            pages[int(m.group(1))] = (pages.get(int(m.group(1)), "") + " " + text).strip()
    if len(pages) < 2:
        return None
    each = max(200, budget // len(pages))
    cut = any(len(t) > each for t in pages.values())
    return "\n\n".join("[Page %d]\n%s" % (n, t[:each]) for n, t in sorted(pages.items())), pages, cut


def check_pages(points, pages):
    """Each point must match the page it names (shared key words). A wrong page number is corrected; a point that
    matches no page is left out. Returns (kept points, how many corrected, how many left out)."""
    kept, fixed, dropped = [], 0, 0
    for p in points:
        words = _content(p["point"])
        if not words:
            dropped += 1
            continue
        score = {n: len(words & _content(t)) / len(words) for n, t in pages.items()}
        best = max(score, key=lambda n: (score[n], -n))
        if score.get(p["page"], 0) >= 0.3:
            kept.append(p)
        elif score[best] >= 0.3:
            kept.append({"point": p["point"], "page": best})
            fixed += 1
        else:
            dropped += 1
    return kept, fixed, dropped


# ---------------------------------------------------------------- 🧩 breaking a hard problem into small steps (feature 242)
import ast as _ast
import operator as _op

_OPS = {_ast.Add: _op.add, _ast.Sub: _op.sub, _ast.Mult: _op.mul, _ast.Div: _op.truediv, _ast.Pow: _op.pow, _ast.USub: _op.neg, _ast.Mod: _op.mod}


def safe_calc(expr):
    """Plain arithmetic only (+ - * / ** %, brackets, numbers), worked out exactly by Python; anything else is refused."""
    expr = str(expr).replace("×", "*").replace("÷", "/").replace("^", "**").replace(",", "")
    if len(expr) > 120 or not re.fullmatch(r"[\d\s.+\-*/%()]+", expr):
        raise ValueError("not plain arithmetic")
    def ev(n):
        if isinstance(n, _ast.Expression):
            return ev(n.body)
        if isinstance(n, _ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, _ast.BinOp) and type(n.op) in _OPS:
            a, b = ev(n.left), ev(n.right)
            if isinstance(n.op, _ast.Pow) and abs(b) > 50:
                raise ValueError("too big")
            return _OPS[type(n.op)](a, b)
        if isinstance(n, _ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        raise ValueError("not plain arithmetic")
    v = ev(_ast.parse(expr, mode="eval"))
    return int(v) if isinstance(v, float) and v.is_integer() else round(v, 6) if isinstance(v, float) else v


BREAKDOWN_SCHEMA = {"type": "object", "properties": {"steps": {"type": "array", "minItems": 2, "maxItems": 5, "items": {
    "type": "object", "properties": {"question": {"type": "string"}, "calc": {"type": "string"}}, "required": ["question", "calc"]}}},
    "required": ["steps"]}


def run_breakdown(steps):
    """Each small step's arithmetic, done by Python. Returns [(question, calc, result or None)]."""
    out = []
    for st in steps[:5]:
        try:
            out.append((str(st.get("question", ""))[:160], str(st.get("calc", ""))[:120], safe_calc(st.get("calc", ""))))
        except (ValueError, SyntaxError, ZeroDivisionError, TypeError, OverflowError):
            out.append((str(st.get("question", ""))[:160], str(st.get("calc", ""))[:120], None))
    return out
