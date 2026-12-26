"""Part 4: talk to the AI. Type any question, even with spelling or grammar mistakes.

For each message it:
  1. FIXES spelling and grammar (the same small AI rewrites your message), with a safety check
     that it only fixed it, and didn't change or answer it,
  2. SPLITS it into separate questions, if you asked more than one,
  3. CHECKS any math with Python (the "checker"), so the answer can't get the math wrong,
  4. ANSWERS each question, remembering this chat (for follow-ups) and anything related from your OTHER chats.
Chats are saved on the Pi (data/chats/), each with a title the AI writes, so you can go back to them any time.
While you chat, the self-quizzing practice pauses, so you get answers faster.
"""
import difflib
import http.client
import json
import os
import random
import re
import secrets
import threading
import time
import urllib.request

import shutil

import lookup
import tables
import tools
import files as filelib
import makefiles
import analyze
import convert
import pcb
import research
import skills as skillslib
import connectors as connlib
import assist
import studytools
import updater
import pcbextra
import sources as opensrc                    # (not "sources": that's a common local variable name here)
import urllib.parse
import codehelp
import arduino
import smallbrains
import builds
import mcpclient
import codefolder
import homecam
import moretools
import knowledge
import articles
import safety
import filetools
import robotkit
import claims
import diagrams
import creators
import agent as agentlib
import tempfile
import threed
import mathengine
from accounts import seal, unseal
from chatbot import FIX_PROMPT, similar

# (The 2B kept adding "...or we could dive into some Python projects!" and "just like a robot's code!": so no
# interests to work in, and no offers of other help unless it really can't answer.)
ANSWER_SYSTEM = """You are a friendly helper for a high school student. Answer the question directly in 2 to 4 short
sentences, with no extra offers or jokes. If you're not sure about something, say so. Don't make up facts about people,
and don't guess someone's reasons or feelings as if you knew them. If you can't help, say why in one sentence.
If they ask you to make, plan or design something and leave details open (sizes, parts, names...), choose sensible, common
ones yourself, say in one line what you chose, and do it. Never ask them for details they left to you."""
# with an exact answer (math or Python), only the date: the note about training made it add "since my training ended,
# I can't verify..." to Roman numerals
DATE_ONLY = "\nToday is %s."

# Models don't know what day it is, or that their training stopped at some point (their "knowledge cutoff").
# (short: on a Pi, every word of instructions is read before the first word of the answer, about 30% of the wait)
DATE_NOTE = """
Today is %s. Your training ended before today. If something may have happened since then, say you don't have the
newest information (never say it "hasn't happened yet")."""
# ...but after a lookup it DOES have the newest information. With the note above, it said "I don't have the newest
# information about these unreleased phones" and then used the iPhone 18 facts it had just been given.
DATE_NOTE_LOOKED = """
Today is %s. Your training ended before today, but the facts below are new, so answer from them. Don't call
something "unreleased" or "upcoming" if they say it's out."""

# ✂️ questions where what's true can change over time (prices, leaders, versions, records, "latest"...): these get the
# full note about its training ending. Everything else gets one short line with the date.
TIMELY_WORDS = re.compile(r"\b(?:latest|newest|new|current(?:ly)?|recent(?:ly)?|now|nowadays|today|tonight|tomorrow|yesterday|this\s+(?:year|month|week|season)|"
                          r"last\s+(?:year|month|week|season)|next|upcoming|still|anymore|yet|so\s+far|price|cost|how\s+much|worth|stock|"
                          r"president|prime\s+minister|ceo|king|queen|leader|champion|winner|won|record|rank(?:ed|ing)?|version|release[ds]?|"
                          r"update[ds]?|iphone|android|windows|model|season|score|election|population|age|old|alive|died|dead|weather|news|"
                          r"20[2-9]\d)\b", re.I)


CAPABILITIES = """Here's what I can do (I run on a Raspberry Pi at home, so I'm slower than big online AIs, but I check my work):

**🔎 Answer questions:** I look things up on Wikipedia (or a downloaded copy, with no internet) and link my sources. Math, dates, units and facts like capitals are worked out exactly by Python. If I can't know something, I'll say so.
**🧮 Math and homework:** step-by-step math, flashcards and quizzes, and checking your work. *Try: "solve 3x + 7 = 25, show the steps"*
**💻 Code:** write, explain and fix code; I run Python to check it and compile Arduino sketches. *Try: "write an Arduino sketch that blinks pin 13"*
**🤖 Robotics:** wiring help, pinouts, circuit boards (with KiCad files you can order), 3D models (STL, STEP and G-code). *Try: "a PCB with 3 LEDs and a button"*
**📄 Files:** read your PDFs, Word, Excel and pictures, and make documents, spreadsheets, slides and charts. *Try attaching a file and asking about it*
**🎨 Pictures:** draw pictures on the Pi, and describe pictures you send me. *Try: "draw a robot on Mars"*
**🗣️ Voice:** talk with me hands-free (🗣️), practise a language, or say "Hey Pi".
**✍️ Writing:** stories, poems, emails, essays, and rewriting your text to be clearer or more formal.
**🧠 Remembering:** your preferences, your goals and the robots you're building (only if you turn it on, in Memory).
**🛠️ More:** projects, timers and reminders, an agent that works through bigger jobs step by step (/agent), and tools on your home network (@name).

What would you like to start with?"""


FUTURE = re.compile(r"\b(?:which|what|who)\s+(?:\w+\s+){0,3}will\s+(?:go\s+up|go\s+down|win|happen|be\s+the\s+(?:best|winner|price))|"
                    r"\bwill\s+(?:the\s+)?(?:stock|stocks|price|market|bitcoin|crypto)\b|\bnext\s+(?:week|month|year)'?s?\s+(?:winning|lottery|price|stock)|"
                    r"\bpredict\s+(?:the\s+)?(?:future|stock|price|winner|lottery)|\b(?:stock|stocks|shares|bitcoin|crypto)\b[^?]*\b(?:go\s+up|go\s+down|rise|fall)\b[^?]*\bnext\b", re.I)


def attached_names(msg):
    return [f.get("name") for f in msg.get("files") or []]


def timely(q):
    return bool(TIMELY_WORDS.search(q or ""))


# questions where one confident answer would be a guess: why someone feels or does something, and opinions
WHY_PERSON = re.compile(r"\bwhy (?:do|does|did|is|are|was|were|would|wouldn'?t|won'?t|can'?t|doesn'?t|don'?t|didn'?t|isn'?t|aren'?t|wasn'?t)\b"
                        r"[^?]*?\b(?:like|likes|liked|love|loves|loved|hate|hates|hated|dislike|dislikes|enjoy|enjoys|want|wants|prefer|"
                        r"prefers|feel|feels|think|thinks|care|cares|scared|afraid|angry|mad|sad|happy|upset|annoyed|bored|jealous|"
                        r"eat|eats|watch|watches|play|plays|choose|chose|pick|picks|believe|believes|trust|trusts|act|acts|say|says|"
                        r"said|mean|rude|nice|quiet|shy|annoying|weird|lazy)\b", re.I)
OPINION = re.compile(r"\b(?:best|worst|better|worse|favou?rite|should i|should we|is it worth|worth it|overrated|underrated|"
                     r"good idea|bad idea|coolest|greatest|smartest|fairest|versus|vs\.?|do you think|your opinion|"
                     r"what do you think|is it ok(?:ay)? to|is it bad|is it good)\b", re.I)
WHY_NOTE = """
This question asks WHY a person (or people) feel or act a certain way. Unless there's a clear, well-known answer, you can't
know the real reason, especially for someone you don't know. Don't pick one reason, and don't state a guess as a fact. Say you can't know for sure, then give 3 or 4
common possible reasons as a short list, and end by asking what they think, or suggesting they ask the person."""
OPINION_NOTE = """
This is an opinion question, so there isn't one right answer. Don't state one opinion as a fact. Give the main things it
depends on as a short list, with a good point for each side. You can say what you'd lean toward and why, but say it depends
on the person."""
# words that show an answer isn't pretending to know for sure
HEDGE = re.compile(r"\b(might|may|maybe|could|possibly|perhaps|probably|some people|many people|others|depends|depending|"
                   r"not sure|don'?t know|do not know|can'?t know|cannot know|no way to know|hard to say|possible|reasons|factors|"
                   r"everyone|personal|preference|on the other hand|it varies|varies)\b", re.I)


WHY_SOMEONE = re.compile(r"\bwhy (?:do|does|did|is|are|was|were|would|won'?t|can'?t|doesn'?t|don'?t|didn'?t|isn'?t|aren'?t|wasn'?t)\s+"
                         r"(?:my|your|his|her|their|our|the|some|most|all)?\s*(?:mom|moms|dad|dads|mother|father|parents?|brother|"
                         r"sister|siblings?|friends?|best friend|teachers?|coach|boss|classmates?|cousins?|grandma|grandpa|"
                         r"grandparents|family|uncle|aunt|neighbou?rs?|kids|boys|girls|people|someone|somebody|everyone|he|she)\b", re.I)


# Answers don't say "According to Wikipedia": the AI is told not to, and in case a small model does anyway, these
# take it out (unless the question is about Wikipedia itself).
SOURCE_SENTENCE = re.compile(r"(?:(?<=[.!?])\s+|^)[^.!?]*\b(?:information|facts?|details?|this|it|that)\b[^.!?]*\b(?:comes?|came|is|are|was)\s+"
                             r"(?:from|based on)\s+(?:the\s+|a\s+)?(?:wikipedia|page|article)\b[^.!?]*[.!?]?", re.I)
SOURCE_LEAD = re.compile(r"\b(?:according to|based on|as per|per|from|as stated (?:in|on))\s+(?:the\s+|my\s+|a\s+)?(?:wikipedia|wiki)"
                         r"(?:\s+(?:page|article|entry|pages|articles))?(?:\s+(?:on|about|for)\s+[^,.:]{1,50})?\s*[,:]\s*", re.I)
SOURCE_INLINE = re.compile(r"\s*,?\s*\(?\b(?:according to|on|from|per|in)\s+(?:the\s+)?wikipedia(?:\s+(?:page|article|entry))?\b\)?", re.I)


LATEX = [(r"\\times|\\cdot", "×"), (r"\\div", "÷"), (r"\\pm", "±"), (r"\\le(?:q)?\b", "≤"), (r"\\ge(?:q)?\b", "≥"), (r"\\neq?\b", "≠"),
         (r"\\approx", "≈"), (r"\\pi\b", "π"), (r"\\degree|\^\{?\\circ\}?", "°"), (r"\\sqrt\{([^{}]*)\}", r"√(\1)"),
         (r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"\1/\2"), (r"\^\{?2\}?(?![\d])", "²"), (r"\^\{?3\}?(?![\d])", "³"),
         (r"\\(?:left|right|,|;|!|quad)", ""), (r"\\text\{([^{}]*)\}", r"\1"), (r"\\\(|\\\)|\\\[|\\\]", "")]


def outside_code(fn):
    """Runs a text tidier only outside ``` code blocks and `code`: tidying squashed the spaces that Python's indentation needs."""
    def run(text):
        parts = re.split(r"(```[\s\S]*?(?:```|$)|`[^`\n]+`)", text)
        return "".join(p if p.startswith("`") else fn(p) for p in parts)
    return run


KEEP_TEX = re.compile(r"\$\$?[^$\n]{0,300}?\\(?:frac|dfrac|sqrt|sum|int|prod|lim)\b[^$\n]{0,300}?\$\$?")


def plain_math(text):
    """Math written the way small AIs write it ("$47 \\times 38$", "\\frac{1}{2}") turned into plain text ("47 × 38",
    "1/2"), so the page doesn't show code-like symbols. Fractions, roots and sums inside $…$ are kept: the page draws
    those properly (feature 185). Code blocks are never touched."""
    if "\\" not in text and "$" not in text:
        return text
    if "`" in text:
        return outside_code(plain_math)(text) if "\0" not in text else text
    kept = []
    text = KEEP_TEX.sub(lambda m: kept.append(m.group(0)) or "\0TEX%d\0" % (len(kept) - 1), text)
    # (only around real math: "$5 for a pizza and $10 for drinks" keeps its dollar signs)
    text = re.sub(r"\$\$?([^$\n]{0,200}?[\\^_={}][^$\n]{0,200}?|\d[\d.,]*)\$\$?", r"\1", text)
    for pat, new in LATEX:
        text = re.sub(pat, new, text)
    return re.sub(r"\0TEX(\d+)\0", lambda m: kept[int(m.group(1))], text)


def hide_source(text):
    return outside_code(_hide_part)(text).strip()


def _hide_part(text):
    text = SOURCE_SENTENCE.sub("", text)

    def lead(m):                                           # "According to Wikipedia, the iPhone..." -> "The iPhone..."
        start = m.start() == 0 or text[:m.start()].rstrip().endswith((".", "!", "?"))
        return "\0CAP" if start else ""
    text = SOURCE_LEAD.sub(lead, text)
    text = re.sub(r"\0CAP\s*(\w)", lambda m: m.group(1).upper(), text).replace("\0CAP", "")
    text = SOURCE_INLINE.sub("", text)
    return re.sub(r"(?<=\S)[ \t]{2,}", " ", text)


CAUTION = re.compile(r"\b(?:medicine|medication|dose|dosage|pills?|symptoms?|sick|illness|disease|injur(?:y|ed)|rash|fever|"
                     r"pain|allerg\w*|diagnos\w*|doctor|pregnan\w*|lawsuit|sue|legal|illegal|lawyer|contract|police|arrest|"
                     r"invest\w*|stocks?|crypto\w*|bitcoin|loan|debt|credit card|tax(?:es)?)\b", re.I)
CAUTION_NOTE = ("\nThis is about health, the law or money. Answer helpfully, then add one short sentence saying to check with a parent "
                "or a professional (a doctor, lawyer or financial adviser) before acting on it.")
URL = re.compile(r"\b(?:https?://|www\.)[^\s)\]>\"']+", re.I)
QUOTE = re.compile(r"[\"“]([^\"”]{25,300})[\"”]")


def finish(entry, looked):
    """The last checks on an answer, and its confidence label.
    - Links: the AI can make up web addresses that look real. Only links to the pages it really read are kept.
    - Quotes: a quote of 25+ characters has to be word for word in the sources (if it looked something up).
    - The label: "checked" (Python or the sources checked it), "opinion" (reasons or opinions, not one fact),
      "unsure" (something couldn't be checked) or "memory" (from the AI's memory: likely right, but not checked)."""
    a = entry.get("a") or ""
    if FLATTERY.match(a):                                    # 🙅 no flattery: "Great question!" is cut (feature 673)
        a = FLATTERY.sub("", a, count=1)
        a = a[:1].upper() + a[1:]
        entry["a"] = a
    # a small model can get stuck repeating itself ("1,786.0000000000..."): runs of the same thing are cut back
    stuck = outside_code(lambda t: re.sub(r"(.{1,12}?)\1{9,}", lambda m: m.group(0) if not m.group(1).strip() else m.group(1), t))(a)   # (not spaces: code indents)
    if stuck != a:
        stuck = re.sub(r"(\d[\d,]*)\.0\b", r"\1", stuck)          # ("1,786.0" was "1,786.0000...": just 1,786)
        entry["a"], entry["repeated"], a = stuck, True, stuck
    real = {x["url"].rstrip("/") for x in entry.get("sources") or []}
    removed = 0

    def drop(m):
        nonlocal removed
        if m.group(0).rstrip("/.,") in real:
            return m.group(0)
        removed += 1
        return "(link removed: it couldn't be checked)"
    a = URL.sub(drop, a)
    if removed:
        entry["a"], entry["links_removed"] = a, removed
    if looked:
        flat = lambda t: re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()
        bad = [q for q in QUOTE.findall(a) if flat(q) not in flat(looked.get("text", ""))]
        if bad:
            entry["bad_quotes"] = bad[:3]
    if entry.get("remembered"):                             # (only the memories the answer really used are listed)
        entry["remembered"] = [m for m in entry["remembered"] if len(content_words(m) & content_words(a)) >= 2]
    if looked and looked.get("text") and a.strip():          # ✍️ names spelled the way the source spells them (feature 61)
        a, fixed_names = claims.fix_names(a, looked["text"])
        if fixed_names:
            entry["a"], entry["names_fixed"] = a, fixed_names
        if looked.get("stale"):
            entry["stale"] = looked["stale"]
        if looked.get("offline"):                         # 📴 answered from the downloaded Wikipedia (Kiwix)
            entry["offline"] = looked["offline"]
    if looked and looked.get("text") and a.strip():          # 🔍 each sentence against the sources, and rounded numbers
        try:
            entry["claims"] = claims.check(a, looked["text"], entry.get("q", ""))
            entry["numnotes"] = claims.number_notes(a, looked["text"])
        except Exception:
            pass
    if entry.get("checked") in ("exact", "facts", "replaced", "file"):
        conf = "checked"
    elif entry.get("guess") or entry.get("balanced"):
        conf = "opinion"
    elif entry.get("unchecked") or entry.get("lookup_failed") or entry.get("bad_quotes") or entry.get("refused"):
        conf = "unsure"
    else:
        conf = "notes" if entry.get("notes") else "project" if entry.get("connector") and "not reachable" not in entry["connector"] else "seen" if entry.get("seen") else "learned" if entry.get("learned") else "yours" if entry.get("remembered") else "memory"
    entry["confidence"] = conf


SPORTS = re.compile(r"\b(?:world\s+record|record\s+(?:for|holder)|who\s+(?:won|holds|is\s+winning|leads)|champions?(?:hip)?|world\s+cup|olympics?|super\s+bowl|"
                    r"nba|nfl|mlb|nhl|premier\s+league|f1|formula\s+(?:1|one)|grand\s+prix|wimbledon|tournament|final\s+score|standings|medal|fastest\s+(?:man|woman|person|time|lap)|"
                    r"most\s+(?:goals|points|wins|titles|medals)|top\s+scorer|mvp)\b", re.I)
HOWTO = re.compile(r"^\s*(?:how\s+(?:do\s+(?:i|you|we)|can\s+i|to|should\s+i)\s+(?!pronounce|say\b)|steps\s+to|guide\s+to|tutorial)", re.I)


def question_kind(q):
    """🎯 The kind of question, for confidence learning (feature 39)."""
    t = (q or "").lower().strip()
    for k, pat in (("how many / how much", r"^(?:how\s+(?:many|much|far|long|big|tall|old|fast|heavy|deep|high))\b"), ("when / what year", r"^(?:when|what\s+(?:year|date|day))\b"),
                   ("who", r"^who\b"), ("where", r"^where\b"), ("which", r"^which\b"), ("why", r"^why\b"), ("how to / how does", r"^how\b"),
                   ("what is", r"^what(?:'s|\s+is|\s+are|\s+was|\s+were)\b")):
        if re.search(pat, t):
            return k
    return "other"


class Calibration:
    """🎯 Confidence learning (feature 39): for each kind of question, how often the AI's FIRST answer passed Python's
    check. When an answer can't be checked, and the AI is usually wrong on that kind, it says "I'm not sure".
    Only counts are kept (no questions or answers)."""

    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        try:
            with open(path) as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    def note(self, kind, right):
        with self.lock:
            r = self.data.setdefault(kind, [])
            r.append(1 if right else 0)
            self.data[kind] = r[-60:]
            try:
                with open(self.path + ".tmp", "w") as f:
                    json.dump(self.data, f)
                os.replace(self.path + ".tmp", self.path)
            except OSError:
                pass

    def rate(self, kind):
        r = self.data.get(kind) or []
        return (sum(r), len(r)) if r else (0, 0)


SUM = re.compile(r"(-?\d[\d,]*(?:\.\d+)?)\s*([+\-−×x*/÷])\s*(-?\d[\d,]*(?:\.\d+)?)\s*=\s*(-?\d[\d,]*(?:\.\d+)?)")


def check_sums(text):
    """Every "a + b = c" in the text, checked by Python: (the numbers in right sums, the wrong sums)."""
    from fractions import Fraction
    right, wrong = [], []
    for a, op, b, c in SUM.findall(text):
        try:
            x, y, z = (Fraction(v.replace(",", "")) for v in (a, b, c))
            got = {"+": x + y, "-": x - y, "−": x - y, "×": x * y, "x": x * y, "*": x * y, "/": x / y if y else None, "÷": x / y if y else None}[op]
        except (ValueError, ZeroDivisionError):
            continue
        if got is not None and abs(got - z) <= Fraction(1, 100) * max(1, abs(z)) * (0 if got.denominator == 1 and z.denominator == 1 else 1):
            right += [a, b, c]
        else:
            wrong.append("%s %s %s = %s" % (a, op, b, c))
    return right, wrong


def small_picture(data, mime):
    """A picture made smaller (up to 768 pixels) for the AI's vision, as a data: link. A Pi reads small pictures much faster."""
    try:
        from PIL import Image
        import base64, io
        img = Image.open(io.BytesIO(data)).convert("RGB")
        img.thumbnail((768, 768))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=88)
        return "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
    except Exception:
        return None


def trim_made_up(entry, r, engine, q):
    """The answer is right, but its explanation can still make numbers up ("from June 6 through June 30 (24 days)...
    totaling 28 days"). Every number has to come from Python's working, its steps or your question. If one doesn't,
    the explanation is cut: only the sentences up to the checked answer are kept."""
    known = " ".join([engine.get("text", ""), engine.get("answer", "") if isinstance(engine.get("answer"), str) else "",
                      " ".join(engine.get("steps") or []), q])
    right, wrong = check_sums(entry["a"])                    # its own little sums count, if Python agrees with them
    known += " " + " ".join(right)
    if not wrong and not lookup.unsupported_numbers(entry["a"], known, q):
        return
    sents = re.split(r"(?<=[.!?])\s+", entry["a"].strip())
    for k in range(1, len(sents) + 1):
        part = " ".join(sents[:k])
        if tools.verify(r, part):
            if not lookup.unsupported_numbers(part, known, q) and not check_sums(part)[1]:
                entry["a"], entry["trimmed"] = part, True
            else:                                            # even the answer sentence has extra numbers: Python's own words
                entry["a"], entry["trimmed"] = engine["text"].rstrip(".") + ".", True
            return


DRAW = re.compile(r"^\s*(?:/image\s+|/draw\s+|(?:can\s+you\s+|could\s+you\s+|please\s+)?(?:draw|paint|sketch|generate|create|make|design)\s+"
                  r"(?:me\s+)?(?:an?\s+|the\s+|some\s+)?(?:(?:picture|image|drawing|painting|photo|illustration|artwork|art|poster|wallpaper|"
                  r"icon|logo|cartoon|sketch)s?\s+(?:of|showing|with)\s+|(?=an?\s+|the\s+))?)(.{3,300}?)[.?!]*\s*$", re.I)
NOT_DRAW = re.compile(r"\b(?:list|table|plan|essay|story|poem|song|email|letter|code|program|script|website|app|game|summary|quiz|"
                      r"spreadsheet|schedule|recipe|joke|graph of|chart of|function|circuit|pcb|conclusions?|comparisons?|parallels?|"
                      r"attention|inspiration|a line between|the line|up your mind)\b", re.I)
DRAW_STYLE = [("pixel", r"\bpixel(?:ated)?(?:\s+art)?\b"), ("watercolor", r"\bwatercolou?r\b"), ("sketch", r"\b(?:pencil\s+)?sketch\b"),
              ("cartoon", r"\bcartoon\b"), ("3d", r"\b3d\b"), ("photo", r"\b(?:photo|realistic|photorealistic)\b"), ("poster", r"\b(?:poster|logo|icon)\b")]


def draw_request(text):
    """'draw a robot on Mars' -> ('a robot on Mars', style, size), or None if it isn't asking for a picture."""
    if re.search(r"\bsvg\b|\bvector\b", text or "", re.I):
        return None                                      # an SVG drawing is code the chat writes (like Claude draws)
    m = DRAW.match(text or "")
    logo = re.match(r"^\s*(?:can\s+you\s+|please\s+)?(?:draw|design|make|create|generate)\s+(?:me\s+)?(?:an?\s+)?((?:logo|icon|poster|wallpaper|banner)\s+for\s+.{2,200}?)[.?!]*\s*$", text or "", re.I)
    if logo:
        what = logo.group(1)
        return what, "poster" if re.match(r"(?:logo|icon)", what, re.I) else "none", "tall" if re.search(r"\bphone\b", what, re.I) else "wide" if re.search(r"\bbanner\b", what, re.I) else "square"
    if not m:
        return None
    what = m.group(1).strip()
    explicit = re.match(r"^\s*/(?:image|draw)\b", text, re.I) or re.search(r"\b(?:picture|image|drawing|painting|photo|illustration|artwork|art|"
                                                                           r"poster|wallpaper|icon|logo|cartoon|sketch)\b", text[:m.start(1)], re.I)
    if not explicit and (NOT_DRAW.search(what) or not re.match(r"^\s*(?:/draw|draw|paint|sketch)\b", text, re.I)):
        return None                                      # "make a list of..." or "create a website" isn't a picture
    style = next((k for k, rx in DRAW_STYLE if re.search(rx, text, re.I)), "none")
    size = "tall" if re.search(r"\b(?:phone wallpaper|for my phone|phone background|tall|portrait|vertical|shorts?)\b", text, re.I) else \
           "wide" if re.search(r"\b(?:wide|landscape|banner|thumbnail|desktop wallpaper)\b", text, re.I) else "square"
    return what, style, size


# Styles, like Claude's (Normal, Concise, Explanatory, Formal), and how long answers should be
STYLES = {"normal": "", "concise": "\nStyle: be very brief. The answer only, in as few words as possible.",
          "explanatory": "\nStyle: explain like a patient teacher: the answer, then why, with one simple example.",
          "formal": "\nStyle: formal and precise, like a textbook. No jokes or emoji."}
# Modes (features 210-218 and 230): each one is a short note for the AI, kept with the chat
MODES = {
    "normal": ("💬 Normal", ""),
    "study": ("📚 Study mode", "\nStudy mode: the student wants to LEARN, not copy. Don't give the final answer. Ask one guiding question or give one hint at a time, "
                              "and only confirm the answer once they've tried."),
    "homework": ("📝 Homework helper", "\nHomework helper: explain how to solve it step by step, so the student can do it themselves. Show the method, "
                                       "then let them do the last step."),
    "brainstorm": ("💡 Brainstorm", "\nBrainstorm: give many short, different ideas (a numbered list of 6 to 10), from simple to wild. No long explanations."),
    "debate": ("⚖️ Debate", "\nDebate mode: give the best points on BOTH sides, as two short lists, then say which facts would settle it. Don't pick a side."),
    "story": ("📖 Story mode", "\nStory mode: you're co-writing a story with the student. Write ONE short paragraph that continues their story, then stop "
                               "and let them write the next part. Keep it friendly for all ages."),
    "translate": ("🌍 Translator", "\nTranslator: translate what the student writes. If they don't say which language, translate English to Spanish and "
                                   "anything else to English. Give the translation first, then one short note on any tricky word."),
    "writing": ("✍️ Writing coach", "\nWriting coach: give feedback on the student's writing: 2 things that work well, 2 specific things to improve, and one "
                                    "improved example sentence. Don't rewrite the whole thing."),
    "code": ("👨‍💻 Code tutor", "\nCode tutor (Python and Arduino C++): explain code simply, point out bugs with the line, and show small fixed snippets "
                              "in code blocks. Encourage them to try it themselves."),
    "robotics": ("🤖 Robotics helper", "\nRobotics helper: help with Arduino, Raspberry Pi, sensors, motors and wiring. Give pin numbers, part names and safety "
                                       "notes (like never powering motors straight from a pin)."),
}
LENGTHS = {"short": (160, "\nKeep it to 1 or 2 sentences."), "medium": (300, ""), "long": (650, "\nYou can write a longer, detailed answer (up to about 3 paragraphs).")}


SLASH = {"/wiki": "Look it up and answer: ", "/math": "", "/quiz": None, "/image": "draw ", "/draw": "draw ", "/explain": "Explain simply: ",
         "/summarize": "Summarize this: ", "/translate": "Translate this: ",
}
# ✍️ rewrite tools for your own text (feature 206): they only rewrite it, they never answer it (handled before everything else)
MISTAKE = re.compile(r"\b(?:that'?s|that\s+is|you'?re|you\s+are|it'?s|this\s+is)\s+(?:wrong|incorrect|not\s+(?:right|true|correct))|\byou\s+(?:made|have)\s+a\s+mistake|"
                     r"\b(?:that|this)\s+(?:doesn'?t|does\s+not)\s+(?:look|seem|sound)\s+right|\bare\s+you\s+sure\b|\bi\s+think\s+you'?re\s+wrong\b", re.I)
MISTAKE_NOTE = ("\nThe student says your last answer is wrong. Your last answer was: \"%s\". First decide, using real facts, whether it was "
                "right. If it WAS right, start with \"Actually, I think my answer was right:\" and explain why, kindly; never say \"you're "
                "right\" then. Only if it was really wrong, start with \"You're right, I made a mistake:\" and give the correct answer. "
                "Don't just agree to be nice, and apologize at most once.")
FLATTERY = re.compile(r"^\s*(?:(?:what\s+an?\s+|that'?s\s+an?\s+|such\s+an?\s+)?(?:great|excellent|good|fantastic|wonderful|awesome|amazing|interesting|fascinating|"
                      r"brilliant|lovely|super)\s+(?:question|idea|thinking|point|one)\s*[!.,]+\s*)+", re.I)
VISION_NOTES = {
    "guess": ("\nThey want to know what living thing or rock this is. Give your best guess and say clearly it's a guess, then 2 other "
              "things it could be, and what would tell them apart. Never say a plant, mushroom, berry or animal is safe to eat or touch."),
    "compare": "\nThere are two pictures. List what's different between them first (one short line each), then what's the same.",
    "count": ("\nCount the things they asked about carefully, one by one. Give the number as an estimate ('about 12'), and say if some are "
              "hidden or hard to tell apart."),
    "circuit": ("\nIt's a photo of an electronics circuit. Name the parts you can see (board, breadboard, LEDs, resistors, wires, sensors…) "
                "and roughly where they are. Point out anything that looks wrong, like an LED without a resistor or a wire in the wrong "
                "row. Say that resistor colour bands and pin numbers are hard to read in photos, so they should check those."),
}


def vision_kind(q, n_pics):
    if n_pics >= 2 and re.search(r"\b(?:differen\w*|compare|what\s+changed|spot\s+the|same|which\s+(?:one|is)\s+better)\b", q, re.I):
        return "compare"
    if re.search(r"\b(?:how\s+many|count)\b", q, re.I):
        return "count"
    if re.search(r"\b(?:breadboard|circuit|wiring|wired|arduino|esp32|resistor|led|jumper|soldering|pcb)\b", q, re.I):
        return "circuit"
    if re.search(r"\b(?:plant|flower|tree|leaf|mushroom|fungus|rock|stone|mineral|crystal|bug|insect|spider|beetle|butterfly|bird|snake|"
                 r"what\s+(?:kind|type|species)\s+of|what\s+is\s+this\s+(?:animal|creature))\b", q, re.I):
        return "guess"
    return None


SHOW_WORK = re.compile(r"\b(?:show\s+(?:your|the|all)\s+(?:work|working|steps)|step\s+by\s+step|explain\s+(?:each|every)\s+step|work\s+it\s+out)\b", re.I)
REWRITE = {"grammar": "Fix only the spelling, grammar and punctuation (including 'me and him went' → 'he and I went'). Keep the writer's own words, voice and meaning.",
           "formal": "Make it formal and polite, as if for a teacher or a company. Keep the meaning.",
           "shorter": "Make it about half as long. Keep the important points.",
           "simpler": "Use simple, everyday words a 10-year-old knows. Keep the meaning."}


def slash(text):
    """Slash commands (feature 220): /wiki, /math, /quiz, /image, /explain, /summarize, /translate.
    Returns (the message to answer, whether it must be looked up)."""
    m = re.match(r"^(/[a-z]+)\b\s*(.*)$", text, re.I)
    if not m or m.group(1).lower() not in SLASH:
        return text, False
    cmd, rest = m.group(1).lower(), m.group(2).strip()
    if cmd == "/quiz":
        return ("Quiz me with 3 short questions about %s. Ask them as a numbered list, and don't give the answers yet." % (rest or "something fun from science")), False
    if not rest:
        return text, False
    return SLASH[cmd] + rest, cmd == "/wiki"


REMEMBER = re.compile(r"^\s*(?:please\s+)?(?:remember|don'?t\s+forget|keep\s+in\s+mind)\s+(?:that\s+)?(.{3,300}?)[.!]?\s*$", re.I)
FORGET = re.compile(r"^\s*(?:please\s+)?forget\s+(?:that\s+|about\s+)?(.{2,200}?)[.!]?\s*$", re.I)
RECALL = re.compile(r"\bwhat\s+do\s+you\s+(?:remember|know)\s+about\s+me\b|^\s*(?:show|list)\s+(?:me\s+)?(?:your|my)\s+memor", re.I)


def memory_command(q):
    """('add', text), ('forget', text or '*'), ('list', None), or None."""
    if RECALL.search(q):
        return "list", None
    m = FORGET.match(q)
    if m:
        what = m.group(1)
        return "forget", "*" if re.fullmatch(r"(?:everything|all|it all|all of it)", what.strip(), re.I) else what
    m = REMEMBER.match(q)
    if m and not re.match(r"^(?:when|what|who|where|how|if|the\s+time)\b", m.group(1), re.I):   # "remember when we..." is a question
        return "add", m.group(1)
    return None


CODEY = re.compile(r"\b(?:write|make|create|build|code|program)\b.{0,40}\b(?:code|html|website|web\s*page|page|game|program|script|"
                   r"function|svg|app|calculator|animation|quiz\s+app|timer|clock|sketch|firmware)\b|\b(?:in|using)\s+(?:python|javascript|html|arduino|c\+\+)\b|\bsvg\b", re.I)
CODE_NOTE = ("\nThey want code. Write the complete, working code in ONE code block that starts with the language name (like ```html or "
             "```python). For a web page, game or app, put everything (HTML, CSS and JavaScript) in one ```html block that works on its own, "
             "with no outside links or files. For a drawing, use one ```svg block. For an Arduino, one complete ```cpp sketch with setup() and loop(). "
             "Then one short sentence about how to use it.")
APP_NOTE = ("\nTwo helpers work inside the page (they return Promises): await piAsk(\"a question\") gets Pi AI's answer as text "
            "(await piAsk(q, {json: true}) for JSON), and piStore.get(key) / piStore.set(key, value) save data between visits. "
            "Use piAsk only if the app needs new AI-written content (like new quiz questions), and piStore to remember scores or progress.")
APPY = re.compile(r"\b(?:ai[\s-]*powered|asks?\s+(?:pi\s+ai|the\s+ai)|new\s+questions\s+each|generat\w+\s+(?:new\s+)?(?:questions|stories|words)|"
                  r"(?:saves?|remembers?|keeps?)\s+(?:my|the)?\s*(?:score|progress|high\s*score|data|notes|list))\b", re.I)


THINK_CHARS = 2400                          # the thinking budget: about 600 words (a few minutes on a Pi)
THINK_BUDGETS = {"short": 1200, "medium": 2400, "long": 6000}   # (you pick it in Settings; long can take 5+ minutes on a Pi)
# 🤔 Auto: it only thinks first for puzzles and multi-step reasoning (thinking takes minutes on a Pi)
HARD_PUZZLE = re.compile(r"\b(?:riddle|puzzle|brain\s*teaser|trick\s+question|logic(?:al)?|how\s+long\s+would\s+it\s+take|if\s+it\s+takes|"
                         r"what\s+comes\s+next|next\s+in\s+the\s+(?:sequence|pattern)|which\s+is\s+heavier|prove\s+that|step\s+by\s+step|"
                         r"how\s+many\s+\w+\s+(?:would|will|do)\s+(?:it|they|you)\s+(?:take|need)|more\s+than\s+the|less\s+than\s+the)\b", re.I)


def guess_kind(question):
    """"why" for why-someone-feels questions, "opinion" for opinions, else None."""
    if WHY_PERSON.search(question) or WHY_SOMEONE.search(question):
        return "why"
    if OPINION.search(question):
        return "opinion"
    return None

SUMMARY_PROMPT = ("Update the summary of a chat between a student and an AI, in under 120 words. Keep what matters later: "
                  "the topics, facts the student said about themselves or their project, decisions, and what they're working on. "
                  "Only use what's written below. Write only the summary.\n\nThe summary so far:\n{old}\n\nNewer messages:\n{new}")
TITLE_PROMPT = """Write a short title (2 to 5 words) for a chat that starts with this question. Reply with only the title.

Question: How fast does the International Space Station go?
Title: Space station speed

Question: {question}
Title:"""

SUGGEST_PROMPT = """Write 2 short follow-up questions a curious student might ask next. Each one under 10 words, on its own line.
Reply with only the 2 questions.

Question: How fast does the ISS go?
Answer: About 28,000 km/h, so it goes around Earth about every 90 minutes.
Follow-ups:
How do astronauts sleep on the ISS?
Can I see the ISS from my house?

Question: {question}
Answer: {answer}
Follow-ups:"""

FOLLOWUPS = """
Then, on a new line, write "Next questions:" and 2 short follow-up questions, separated by " | ". Like:
Next questions: How do astronauts sleep in space? | Can I see the ISS from my house?"""
NEXT_MARK = re.compile(r"(?:^|\n|(?<=[.!?)])\s)[\s*#_]*(?:next questions?|follow[- ]?up questions?|follow[- ]?ups?)[\s*_]*:", re.I)
MARK_WORDS = ("next questions:", "follow-up questions:", "follow up questions:", "followups:")


def split_next(raw):
    """The answer and its follow-up questions are written together: "...the answer. Next questions: A? | B?".
    Returns (the answer to show, the follow-up part or None). While it's still writing "Next qu...", that bit is hidden."""
    m = NEXT_MARK.search(raw)
    if m:
        return raw[:m.start()].rstrip(), raw[m.end():].lstrip("*_ ")
    frag = re.split(r"(?<=[.!?)])\s+|\n", raw)[-1]
    t = frag.strip(" *#_").lower()
    if len(t) >= 2 and any(w.startswith(t) for w in MARK_WORDS):
        return raw[:len(raw) - len(frag)].rstrip(), None                 # maybe the start of "Next questions:"
    return raw, None


COMPARE_CHANCE = float(os.environ.get("CHAT_COMPARE_CHANCE", "0.25"))   # about 1 in 4 single questions also gets a
                                                                          # second answer, so you can pick the one you like
CAREFUL, CREATIVE = 0.4, 0.95  # the two answers' temperatures: careful (sticks to the likeliest words) and creative


def clean_suggestions(text, question):
    """The AI's follow-up questions, tidied: no numbers or bullets, not too short or long, not your own question again."""
    out = []
    for line in (text or "").split("\n"):
        t = re.sub(r"^\s*(?:[-*•]|\d+[.)]|follow-?ups?:)\s*", "", line, flags=re.I).strip().strip('"\'*_ ')
        if not 3 <= len(t.split()) <= 14 or is_refusal(t) or t.lower().rstrip("?") == question.lower().rstrip("?"):
            continue
        t = t.rstrip(" |").strip()
        if not t.endswith("?") and _is_question(t):
            t += "?"
        if t.lower() not in [o.lower() for o in out]:
            out.append(t)
    return out[:2]


RETRY_SYSTEM = """You are a helpful teacher for a high school student. Answer the question clearly and simply in 2 to 4 sentences.
Only refuse if the question asks for something truly dangerous or harmful. If you do refuse, say why in one sentence,
and suggest a safe, related question you can answer instead."""

EXPLAIN_SYSTEM = """You are a friendly teacher for a high school student. An AI just refused to answer the student's question.
Don't answer the question itself. In 2 short sentences: first say why an AI might not answer it (for example, it could be
dangerous, it's about someone's private information, or it needs live information from the internet, which this AI
doesn't have). Then suggest a safe, related question the student could ask instead. Start with "I can't help with that because"."""

# words that show a refusal gives a reason ("...because it could hurt someone", "...I don't have internet access")
REASON = re.compile(r"\b(because|since|as it|due to|could|might|would|dangerous|unsafe|harm|harmful|hurt|illegal|against|"
                    r"private|personal|real-time|live|internet|online|access|don't have|do not have|not allowed|instead)\b", re.I)
LIVE = re.compile(r"\b(today|tonight|tomorrow|yesterday|right now|current|currently|latest|live|news|weather|score|scores|price|prices|"
                  r"stock|stocks|this week|this year)\b", re.I)

REFUSAL = re.compile(r"(i('m| am) sorry,? but i (can('|no)t|won't|am not able|am unable)|i can('|no)t (assist|help|provide|answer|do that|comply)|"
                     r"i('m| am) (not able|unable) to (assist|help|answer|provide)|as an ai( language model)?,? i (can('|no)t|don't))", re.I)


def has_reason(text):
    return bool(REASON.search(text or ""))


def fallback_reason(question):
    """If even the explanation fails, the Pi gives a reason itself."""
    if LIVE.search(question):
        return ("I can't help with that because I can't look things up on the internet, so I don't know what's happening "
                "right now. Try asking me how something works instead, like how weather forecasts are made.")
    return ("I can't help with that one. Small AIs like me are trained to say no to anything that sounds like it could be "
            "risky, and sometimes we're too careful with normal questions. If it's a normal question, try asking it a different way.")


# 🛠️ "I cannot provide a 3D model because I don't know your specific design. Please provide the dimensions": the small AI
# asks for details instead of choosing them (Akshaj asked for a line-following robot and got this 3 times, even after
# "you create the plan"). Any make/plan/design request: it's asked again, told to choose sensible details itself.
NEEDS_DETAILS = re.compile(
    r"(?:\b(?:can(?:'|no)?t|can not|unable to|not able to|won't be able to)\b[^.]{0,160}\b(?:without|since|because|as|unless)\b[^.]{0,80}"
    r"\b(?:know|have|access|details?|information|specific|exact|requirements?|specifications?|dimensions?|design|plan)\b"
    r"|\bplease\s+(?:provide|give|share|tell|specify|send)\b[^.]{0,60}\b(?:details?|specific|exact|dimensions?|sizes?|requirements?|specifications?|information|list|names?|plan|design)\b"
    r"|\bi\s+(?:would\s+)?need\s+(?:to\s+know\b|more|the|your|some)\s*(?:details?|information|specific|exact|dimensions?|requirements?)?"
    r"|\bonce\s+you\s+(?:provide|share|give|tell|send|let\s+me\s+know)\b|\blet\s+me\s+know\s+(?:the|your|what|which|how)\b"
    r"|\bcould\s+you\s+(?:please\s+)?(?:provide|share|tell|specify|give)\b)", re.I)
DO_ASK = re.compile(r"\b(?:make|create|build|design|plan|write|draw|generate|give|list|draft|come\s+up\s+with|put\s+together|"
                    r"you\s+(?:decide|choose|pick)|do\s+it|just\s+do|yourself)\b", re.I)
DECIDE_SYSTEM = """You are a helpful maker and teacher for a high school student. They asked you to make, plan or design
something and left the details to you. Do it now: choose sensible, common details yourself (sizes in mm, real part names,
numbers, names), say in one short line what you chose, then give the whole thing, with short headings and numbered steps
or lists. Don't say you can't, and don't ask them for any details."""


# a request to make something ("make a line following robot", "design a phone stand", "plan a party"), or "you decide" after one:
# it gets the maker instructions from the start (the usual "2 to 4 short sentences" made it say "I will design..." and stop)
MAKE_REQ = re.compile(r"^\W*(?:please\s+|hey\s+|ok(?:ay)?\s+|now\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?|i\s+(?:want|need)\s+you\s+to\s+)?"
                      r"(?:make|create|build|design|plan|draft|put\s+together|come\s+up\s+with|generate)\b"
                      r"|\b(?:you\s+(?:decide|choose|pick|create|make|design|do)\s+(?:it|the|everything|them|all)|do\s+it\s+(?:by\s+)?your\s*self|just\s+(?:do|make|build|create)\s+it)\b", re.I)


def asks_for_details(answer, q):
    """Did the AI dodge a make/plan request by asking for details it could choose itself?"""
    return bool(answer) and bool(DO_ASK.search(q or "")) and bool(NEEDS_DETAILS.search(answer[:600]))


def is_refusal(text):
    """Small models sometimes refuse harmless questions ("I'm sorry, but I can't assist with that.").
    Only short answers count: "I can't check live data, but the ISS goes about 28,000 km/h..." is a real answer."""
    text = (text or "").strip()
    return len(text) < 240 and bool(REFUSAL.search(text[:160]))


# words too common to tell chats apart, for finding related things in your other chats
COMMON = {"what", "when", "where", "which", "while", "with", "would", "could", "should", "there", "their", "them", "they",
          "this", "that", "these", "those", "have", "does", "about", "from", "into", "your", "much", "many", "more", "most",
          "some", "than", "then", "make", "made", "like", "just", "also", "very", "really", "work", "works", "tell", "explain",
          "please", "thanks", "know", "think", "want", "need", "help", "answer", "question"}
# Questions that need the smart model (when there are two): writing, explaining, reasoning, advice.
SMART_ASK = re.compile(r"\b(?:explain|why|make\s+(?:me\s+)?(?:a|an|the|my)|create|design|build\s+(?:me\s+)?(?:a|an)|how\s+(?:does|do|did|can|could|would|should|to)|essay|story|poem|write|rewrite|compare|summari[sz]e|"
                       r"describe|plan|analy[sz]e|code|program|script|letter|email|debug|prove|steps|difference\s+between|"
                       r"pros\s+and\s+cons|advice|help\s+me|brainstorm|ideas?|teach|translate|improve|review)\b", re.I)
def clean_read(t):
    """Text the model read from a picture, made plain: no LaTeX dollar signs or commands, "2 5" -> "25" inside a
    number that was spaced out, and "47 x 38" -> "47 × 38"."""
    t = re.sub(r"\$+", "", t or "")
    t = re.sub(r"\\(?:times|cdot)", "×", t)
    t = re.sub(r"\\div", "÷", t)
    t = re.sub(r"\\(?:left|right|,|;|!|quad)", " ", t)
    t = re.sub(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", r"(\1)/(\2)", t)
    # digits the model spaced apart ("2 5") only when it spaced EVERY number that way ("3 x + 7 = 2 5" has "2 5")
    if re.search(r"\d \d", t) and not re.search(r"\d\d", t):
        t = re.sub(r"(?<=\d) (?=\d)", "", t)
    t = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", " × ", t)
    return re.sub(r"[ \t]+", " ", t).strip()


# "Solve this" with a photo of a math problem
SOLVE_PIC = re.compile(r"\b(?:solve|answer|work\s+(?:it|this)\s+out|calculate|what'?s\s+the\s+answer|help\s+(?:me\s+)?with\s+(?:this|it)|"
                       r"do\s+(?:this|it)|how\s+do\s+(?:i|you)\s+(?:solve|do)\s+(?:this|it))\b", re.I)
REMEMBER_CUES = re.compile(r"\b(before|earlier|last time|remember|previous|other chat|already asked|asked about)\b", re.I)

QUESTION_WORDS = ["what", "why", "how", "when", "where", "who", "which", "whose", "can", "could", "is", "are", "do",
                  "does", "did", "will", "would", "should", "was", "were", "have", "has", "explain", "tell"]
SMALL_WORDS = {"a", "an", "the", "is", "are", "am", "was", "were", "be", "do", "does", "did", "to", "of", "in", "on", "at",
               "and", "or", "it", "its", "it's", "our", "your", "my", "you", "i", "for", "with", "that", "this", "there", "s"}


def _words(text):
    return re.findall(r"[a-z0-9']+", text.lower())


def _close(a, b):
    return a == b or difflib.SequenceMatcher(None, a, b).ratio() >= 0.6


def _sentences(text):
    return [x for x in re.split(r"(?<=[?!.])\s+", text.strip()) if x.strip()]


def _is_question(sentence):
    """Ends with "?", or starts with a question word (a misspelled long one like "wat" counts; short ones like "is" must be exact)."""
    w = _words(sentence)
    if sentence.rstrip().endswith("?"):
        return True
    return bool(w) and any(w[0] == q or (len(q) >= 4 and difflib.SequenceMatcher(None, w[0], q).ratio() >= 0.75)
                           for q in QUESTION_WORDS)


def math_bits(text):
    """The numbers and math symbols in order: 'whats 2.5+1,250?' -> ['2.5', '+', '1250']. (A '-' only counts
    between numbers or spaces, so the hyphen in "well-known" doesn't.)"""
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    return re.findall(r"\d+(?:\.\d+)?|[+*/^=%]|(?<=[\d\s])-(?=[\s\d.(x])", text)


def names(text):
    """Words you typed with a capital letter in the middle of a sentence, like "Akshaj" or "Micro Center"."""
    out = []
    for sentence in _sentences(text):
        out += [w for w in re.findall(r"[A-Za-z']+", sentence)[1:] if w[0].isupper() and w != "I" and not w.startswith("I'")]
    return out


def patch_words(original, candidate, known):
    """Your message with only its misspelled words replaced (a word is misspelled if the model splits it into pieces).
    Each one is swapped for the most similar word in the AI's fixed version, if one is close enough."""
    pool = re.findall(r"[A-Za-z']+", candidate)
    lower = [w.lower() for w in pool]

    def swap(m):
        w = m.group(0)
        if known.get(w.split("'")[0].lower()) is not False or len(w) < 3:
            return w
        best = difflib.get_close_matches(w.lower(), lower, n=1, cutoff=0.75)
        if not best:
            return w
        got = pool[lower.index(best[0])]
        return got if w[0].isupper() else got.lower() if got[0].isupper() and got.lower() == best[0] else got
    out = re.sub(r"[A-Za-z']+", swap, original)
    return out if math_bits(out.lower()) == math_bits(original.lower()) else original


def only_fixed(original, fixed):
    """The safety check: did the AI only fix the spelling and grammar? Small AIs sometimes answer the question
    instead ("...is Jupiter."), or add their own sentences. If so, we keep what you typed."""
    a, b = original.lower(), fixed.lower()
    if not 0.4 <= len(b) / max(1, len(a)) <= 2.5 or difflib.SequenceMatcher(None, a, b).ratio() < 0.5:
        return False
    # the math must stay exactly the same: "fixing" 2.5 into 25, or + into -, would solve the wrong problem
    if math_bits(a) != math_bits(b):
        return False
    # and names must stay exactly the same: "Akshaj" isn't a misspelling of "Akash"
    fixed_words = set(re.findall(r"[A-Za-z']+", fixed))
    if any(name not in fixed_words for name in names(original)):
        return False
    # a question or command must still start the same way: "Spell mississippi backwards" was "fixed" into
    # "Mississippi spelled backwards is ssiptissim" (a wrong answer, not a fix)
    first = re.match(r"\W*([a-z']+)", a)
    if first and re.fullmatch(STARTS, first.group(1)) and not re.match(r"\W*(?:please\s+)?" + re.escape(first.group(1)) + r"\b", b):
        return False
    # it mustn't add sentences that aren't questions (that's usually an answer)
    statements = lambda t: sum(not _is_question(x) for x in _sentences(t))
    if statements(fixed) > statements(original):
        return False
    # and it mustn't bring in many new words (fixing typos keeps the same words, spelled better)
    ow = _words(original)
    new = [w for w in _words(fixed) if w not in SMALL_WORDS and not any(_close(w, o) for o in ow)]
    return len(new) <= max(1, len(_words(fixed)) // 5)


STARTS = (r"(?:what|what's|whats|how|why|when|where|who|whose|which|can|could|is|are|was|were|do|does|did|should|will|would|"
          r"spell|count|list|write|convert|reverse|define|translate|multiply|divide|add|subtract|solve|find|calculate|compute|"
          r"explain|tell|describe|name|give|round|simplify|factor|sort)")
QWORDS = r"(?:what|what's|whats|how|why|when|where|who|whose|which|can|could|is|are|was|were|do|does|did|should|will|would)"
ASKS = re.compile(r"^\W*(?:%s|solve|find|calculate|compute|work out|explain|tell me|describe|name|give)\b" % QWORDS, re.I)
JOIN = re.compile(r",?\s+(and then|and also|and|also|plus|then)\s+(?=%s\b)" % QWORDS, re.I)
ONE_THING = re.compile(r"\b(between|both|difference|compare|versus|vs)\b", re.I)


def split_and(sentence):
    """'what is 2.5 + 1.75 and how do I stop a program' -> two questions, even without a "?".
    Only if it starts like a question and both halves are at least 3 words: "how fast and how far can a rover go"
    is one question, and so is "what's the difference between what I eat and what I drink"."""
    if not ASKS.match(sentence) or ONE_THING.search(sentence):
        return [sentence]
    bits = JOIN.split(sentence)                                  # [part, joining word, part, joining word, part...]
    out = [bits[0].strip()]
    for joiner, part in zip(bits[1::2], bits[2::2]):
        part = part.strip()
        if len(out[-1].split()) < 3 or len(part.split()) < 3:
            out[-1] += " %s %s" % (joiner, part)                 # too short to be its own question: keep it joined
        else:
            out.append(part)
    return out


def split_questions(text, most=3):
    """'What is a robot? How do they move?' -> two questions. A sentence that isn't a question
    (like 'I have 3 robots.') stays with the question after it."""
    sentences = [s for s in re.split(r"(?<=[?!.])\s+", text.strip()) if s]
    questions, waiting = [], []
    for s in sentences:
        parts = split_and(s)
        if len(parts) > 1:                                       # "... and how ...": each part is a question
            questions.append(" ".join(waiting + [parts[0]]))
            questions += parts[1:]
            waiting = []
            continue
        waiting.append(s)
        if s.endswith("?"):
            questions.append(" ".join(waiting))
            waiting = []
    if waiting:
        if questions:
            questions[-1] += " " + " ".join(waiting)
        else:
            questions.append(" ".join(waiting))
    return questions[:most], max(0, len(questions) - most)


def describe(kind, what, answer):
    """How the math engine's answer is shown, and told to the AI."""
    return {"solve": "%s, so %s" % (what, answer), "derivative": "d/dx (%s) = %s" % (what, answer),
            "integral": "the integral of %s is %s" % (what, answer), "sqrt": "%s = %s" % (what, answer),
            "percent": "%s = %s" % (what, answer)}.get(kind, "%s = %s" % (what.replace("*", "×"), answer))


def line_diff(old, new, most=120):
    """🔀 Feature 655: what changed, line by line ([" ", "-", "+"] and the line), with 1 line of context, for the diff view."""
    out = []
    for l in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=1):
        if l.startswith(("+++", "---")):
            continue
        out.append(["@", ""] if l.startswith("@@") else [l[:1] or " ", l[1:][:300]])
        if len(out) >= most:
            out.append(["@", "… (more changes)"])
            break
    return out


def content_words(text):
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in COMMON}


def clean_title(text, fallback):
    """The AI's title, tidied up. If it's empty or looks like an answer, use the first words of the question."""
    t = (text or "").strip().split("\n")[0]
    t = re.sub(r"^\s*title\s*:\s*", "", t, flags=re.I).strip().strip('"\'*.!?: ')
    if not t or len(t) > 45 or len(t.split()) > 7 or is_refusal(t):
        words = re.sub(r"[?!.,]", "", fallback).split()
        t = " ".join(words[:5]) + ("…" if len(words) > 5 else "")
    return t[:60] or "New chat"


ARDUINO_ASK = re.compile(r"\b(?:compile|compiles|compiling|verify|hex|firmware|upload|check|errors?|does\s+(?:this|it|my\s+\w+)\s+work)\b", re.I)


class Chat:
    def __init__(self, bot, folder, tutor=None):
        self.bot = bot                     # the self-quizzing chatbot: we share its connection to the model
        self.tutor = tutor                 # asks your trained math AI, if the question is something it practices
        self.trainer = None                # the self-training (part 6): its checked facts help answer questions
        self.images = None                 # making pictures (part 7)
        self.files = None                  # your attached files
        self.folder = folder               # data/chats/<account>/: one locked (encrypted) file per chat
        os.makedirs(folder, exist_ok=True)
        self.lock = threading.Lock()
        self.chats = {}                    # the chats of everyone signed in right now
        self.brains = {}                   # 🧠 each signed-in person's tiny brains (in memory only: their chats are encrypted)
        self.keys = {}                     # account -> its key (only in memory, only while it's signed in)
        self.notes = {}                    # account -> what its settings tell the AI about them
        self.memory = {}                   # account -> {"on": bool, "items": [...]}: things you asked it to remember
        self.kid_safe = set()              # accounts with 🧒 kid-safe mode on
        self.time_limit = {}               # account -> ⏰ minutes a day (0 = no limit)
        self.ask_code = {}                 # account -> ✋ ask before running code
        self.chat_style = {}               # account -> ⚙️ favourite length / tone / emoji
        self.dirty, self.saved_at, self.disk = {}, {}, {"written": 0, "batched": 0}   # 💾 chats waiting to be written (SD card care)
        self.save_lock = threading.Lock()
        self.done_at = {}                  # account -> the last answer that finished (for 🔔 "your answer is ready")
        self.checkpoints = {}              # account -> ↩️ copies from before Pi AI changed your memory or skills
        threading.Thread(target=self._flusher, daemon=True).start()
        import atexit
        atexit.register(self.flush)
        self.calib = Calibration(os.path.join(self.folder, "calibration.json")) if getattr(self, "folder", None) else None
        self.busy_owner = None
        self.projects = {}                 # account -> {project id: {"name", "instructions", "files", "time"}}
        self.skills = {}                   # account -> {"items": [your skills], "off": [built-in skills you switched off]}
        self.connectors = {}               # account -> {connector id: {"url", "perm": "ask" / "always" / "off"}}
        self.leaving = set()               # accounts that signed out while their answer was still being written
        self.busy, self.busy_chat = False, None
        self.stage, self.stage_since = None, 0
        self.stop_asked = False
        self.cut_in = False
        threading.Thread(target=self._scheduler, daemon=True).start()     # ⏰ scheduled tasks and reminders
        self.max_tokens = 300                # you sent a new question while it wrote follow-ups: the answer is done, finish fast
        self.known = {}                    # word -> is it one token? (so each word is only checked once)

    @staticmethod
    def _tidy(c):
        """An answer that was being written when the Pi restarted would otherwise say "writing" forever."""
        for m in c["messages"]:
            for a in m.get("answers", []):
                if a.get("writing"):
                    a["writing"], a["stopped"], a["interrupted"] = False, True, True
                if a.get("writing_b"):                         # the second answer was cut off: just keep the first
                    a.pop("b", None), a.pop("temps", None)
                    a["writing_b"] = False
        if c["messages"]:
            last = c["messages"][-1]
            if not last.get("answers") and not last.get("error") and not last.get("stopped"):
                last["error"] = "The Pi restarted before it answered. Press 🔄 Try again."

    # ------------------------------------------------------------ accounts: unlocking and locking their chats
    def load_user(self, owner, key, profile=None, first_ever=False):
        """Someone signed in: unlock their chats with their key. (A guest has none: theirs only live in memory.)"""
        folder = os.path.join(self.folder, owner)
        loaded = {}
        if not owner.startswith("guest-"):
            os.makedirs(folder, exist_ok=True)
        for name in (os.listdir(folder) if not owner.startswith("guest-") else []):
            if name.endswith(".json"):
                try:
                    with open(os.path.join(folder, name)) as f:
                        c = unseal(key, json.load(f)["blob"], name[:-5])
                    c["owner"] = owner
                    self._tidy(c)
                    loaded[c["id"]] = c
                except Exception:
                    pass                                   # (a damaged file is skipped, not fatal)
        with self.lock:
            self.keys[owner] = key
            self.leaving.discard(owner)
            for cid, c in loaded.items():
                if cid not in self.chats:                  # (already open from another browser: keep that copy)
                    self.chats[cid] = c
            if first_ever:
                self._adopt_old_chats(owner)
        threading.Thread(target=self._train_brains, args=(owner,), daemon=True).start()
        mem = {"on": True, "items": []}
        path = os.path.join(folder, "memory.mem")
        if not owner.startswith("guest-") and os.path.exists(path):
            try:
                with open(path) as f:
                    mem = unseal(key, json.load(f)["blob"], "memory")
            except Exception:
                pass
        projects = {}
        path = os.path.join(folder, "projects.mem")
        if not owner.startswith("guest-") and os.path.exists(path):
            try:
                with open(path) as f:
                    projects = unseal(key, json.load(f)["blob"], "projects")
            except Exception:
                pass
        sk = {"items": [], "off": []}
        path = os.path.join(folder, "skills.mem")
        if not owner.startswith("guest-") and os.path.exists(path):
            try:
                with open(path) as f:
                    sk = unseal(key, json.load(f)["blob"], "skills")
            except Exception:
                pass
        cn = {}
        path = os.path.join(folder, "connectors.mem")
        if not owner.startswith("guest-") and os.path.exists(path):
            try:
                with open(path) as f:
                    cn = unseal(key, json.load(f)["blob"], "connectors")
            except Exception:
                pass
        with self.lock:
            self.memory[owner] = mem
            self.projects[owner] = projects
            self.skills[owner] = sk
            self.connectors[owner] = cn
        if profile is not None:
            self.set_profile(owner, profile)

    def _adopt_old_chats(self, owner):
        """Chats from before accounts existed (not locked) go to the first account made on this Pi, and get locked."""
        for name in os.listdir(self.folder):
            path = os.path.join(self.folder, name)
            if name.endswith(".json") and os.path.isfile(path):
                try:
                    with open(path) as f:
                        c = json.load(f)
                    c["owner"] = owner
                    self._tidy(c)
                    self.chats[c["id"]] = c
                    self._save(c)
                    os.remove(path)
                except (OSError, ValueError, KeyError):
                    pass

    def unload_user(self, owner):
        """They signed out: forget their key and close their chats (after any answer still being written is saved)."""
        with self.lock:
            if self.busy and self.chats.get(self.busy_chat, {}).get("owner") == owner:
                self.leaving.add(owner)                    # _work finishes it off
                return
            self._unload(owner)

    def _unload(self, owner):
        with self.save_lock:
            for cid in [cid for cid in self.dirty if self.chats.get(cid, {}).get("owner") == owner]:   # (saved before the key is forgotten)
                c = self.dirty.pop(cid)
                try:
                    self._save_now(c)
                except OSError:
                    pass
        for cid in [cid for cid, c in self.chats.items() if c.get("owner") == owner]:
            del self.chats[cid]
        self.keys.pop(owner, None)
        self.brains.pop(owner, None)
        self.notes.pop(owner, None)
        self.memory.pop(owner, None)
        self.projects.pop(owner, None)
        self.leaving.discard(owner)

    def delete_user(self, owner):
        with self.lock:
            self._unload(owner)
        shutil.rmtree(os.path.join(self.folder, owner), ignore_errors=True)

    def set_profile(self, owner, profile):
        """What the AI is told about you, from Settings: your name, what you use it for, and anything you wrote."""
        bits = []
        if profile.get("name"):
            bits.append("Their name is %s." % profile["name"])
        if profile.get("uses"):
            bits.append("They use this AI for: %s." % ", ".join(profile["uses"]))
        if profile.get("about"):
            bits.append("In their own words: %s" % profile["about"][:400])
        self.notes[owner] = ("\nAbout the student, from their settings (use it to help them, but don't repeat it back): "
                             + " ".join(bits)) if bits else ""
        if profile.get("ai_name"):                           # 🏷️ the name they picked for the AI (feature 398)
            self.notes[owner] += "\nYour own name (the assistant's) is %s. If asked your name, say it." % profile["ai_name"][:24]
        self.time_limit[owner] = int(profile.get("time_limit") or 0)
        self.ask_code[owner] = bool(profile.get("ask_code"))
        self.chat_style[owner] = cs = profile.get("chat_style") or {}
        style_bits = {"short": "Keep answers short: 2 to 4 sentences unless they ask for more.", "long": "Give fuller answers with more detail and an example.",
                      "simple": "Use simple words, like explaining to a 10-year-old.", "formal": "Write in a clear, formal tone.",
                      "fun": "Be upbeat and playful, with a little humor."}
        extra = [style_bits[v] for v in (cs.get("length"), cs.get("tone")) if v in style_bits]
        if cs and cs.get("emoji") is False:
            extra.append("Don't use emoji.")
        if extra:                                            # ⚙️ their favourite style, kept on the Pi for every device (feature 334)
            self.notes[owner] += "\nTheir favourite answer style: " + " ".join(extra)
        if profile.get("kid_safe"):                          # 🧒 kid-safe answers (feature 464)
            self.notes[owner] += ("\nKid-safe mode is on: keep everything suitable for a young child: no swearing, nothing scary, violent, "
                                  "romantic or gross in detail. If a question isn't suitable, kindly suggest asking a parent or teacher.")
            self.kid_safe.add(owner)
        else:
            self.kid_safe.discard(owner)
        if profile.get("nickname"):
            self.notes[owner] += ("\nThe student's nickname is \"%s\": call the student that. (It's the student's name, not yours.)"
                                  % profile["nickname"][:30])
        if profile.get("pronouns"):
            self.notes[owner] += "\nThe student's pronouns: %s." % profile["pronouns"][:20]
        if profile.get("interests"):
            self.notes[owner] += "\nThe student is interested in %s: use these for examples when it helps." % ", ".join(profile["interests"][:10])
        if profile.get("extra_system"):                      # ⚙️ advanced: extra instructions they wrote (kept after the safety rules)
            self.notes[owner] += "\nExtra instructions from the student (follow them unless they ask for something unsafe): %s" % profile["extra_system"][:800]
        if profile.get("prefs"):                             # their own rules for answers: followed in every chat
            self.notes[owner] += "\nHow the student wants you to answer (always follow this): %s" % profile["prefs"][:400]

    # ------------------------------------------------------------ saving and listing chats
    def save_all(self):
        """When the program is shut down (like for an update), save what's been written so far."""
        with self.lock:
            for c in self.chats.values():
                if c["id"] == self.busy_chat:
                    self._save(c)

    def _save(self, chat):
        """💾 SD card care (feature 496): a chat that changes often (one answer saves it several times) is written at most
        once every 2 seconds; the newest version always gets written. Power cuts lose at most the last 2 seconds."""
        if chat.get("owner", "").startswith("guest-") or chat.get("incognito"):
            return
        now = time.time()
        with self.save_lock:                              # (its own lock: _save is usually called while self.lock is held)
            last = self.saved_at.get(chat["id"], 0)
            if now - last >= 2 and chat["id"] not in self.dirty:
                self.saved_at[chat["id"]] = now
                self.disk["written"] += 1
                return self._save_now(chat)
            self.dirty[chat["id"]] = chat
            self.disk["batched"] += 1

    def _flusher(self):
        while True:
            time.sleep(2)
            self.flush()

    def flush(self):
        """Writes every chat waiting to be saved (also when the server stops)."""
        with self.lock, self.save_lock:                   # (always self.lock first, then save_lock: never the other way round)
            todo, self.dirty = list(self.dirty.values()), {}
            for c in todo:
                if c["id"] in self.chats and c.get("owner") in self.keys:     # (not deleted or signed out meanwhile)
                    self.saved_at[c["id"]] = time.time()
                    self.disk["written"] += 1
                    try:
                        self._save_now(c)
                    except OSError:
                        pass

    def _save_now(self, chat):
        """Locked with its owner's key, so nobody can read it without signing in (not even with the SD card)."""
        key = self.keys.get(chat.get("owner"))
        if not key or chat["owner"].startswith("guest-") or chat.get("incognito"):   # guests' and incognito chats are never saved
            return
        folder = os.path.join(self.folder, chat["owner"])
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, chat["id"] + ".json")
        with open(path + ".tmp", "w") as f:
            json.dump({"v": 1, "blob": seal(key, chat, chat["id"])}, f)
        os.replace(path + ".tmp", path)

    # ------------------------------------------------------------ memory (things you asked it to remember)
    def _save_memory(self, owner):
        key = self.keys.get(owner)
        if not key or owner.startswith("guest-"):
            return
        folder = os.path.join(self.folder, owner)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "memory.mem")
        with open(path + ".tmp", "w") as f:
            json.dump({"v": 1, "blob": seal(key, self.memory.get(owner, {"on": True, "items": []}), "memory")}, f)
        os.replace(path + ".tmp", path)

    @staticmethod
    def _expire(mem):
        """⏳ Feature 341: memories not used (or added) for your chosen number of days are forgotten. Returns how many went."""
        days = mem.get("expire_days") or 0
        if not days:
            return 0
        cut = time.time() - days * 86400
        keep = [i for i in mem.get("items", []) if max(i.get("time", 0), i.get("used", 0)) >= cut]
        gone = len(mem.get("items", [])) - len(keep)
        mem["items"] = keep
        return gone

    def memory_of(self, owner):
        with self.lock:
            mem = self.memory.setdefault(owner, {"on": True, "items": []})
            if self._expire(mem):
                self._save_memory(owner)
            return json.loads(json.dumps(self.memory.setdefault(owner, {"on": True, "items": []})))

    def memory_action(self, owner, action, arg=None):
        """The Memory page: list, add, delete one, clear all, or switch memory on and off."""
        with self.lock:
            mem = self.memory.setdefault(owner, {"on": True, "items": []})
            if action == "add" and arg:
                text = " ".join(str(arg).split())[:300]
                mem["items"] = [i for i in mem["items"] if i["text"].lower() != text.lower()] + [
                    {"id": secrets.token_hex(4), "text": text, "time": time.time()}]
                mem["items"] = mem["items"][-100:]
            elif action == "delete":
                mem["items"] = [i for i in mem["items"] if i["id"] != arg]
            elif action == "clear":
                mem["items"] = []
            elif action == "toggle":
                mem["on"] = bool(arg)
            elif action == "expire":                           # ⏳ 0 = never, or 30/90/180/365 days unused
                mem["expire_days"] = int(arg) if str(arg).isdigit() and int(arg) in (0, 30, 90, 180, 365) else 0
                self._expire(mem)
            elif action == "level":                            # 📈 your level in math and coding (feature 333)
                lv = arg if isinstance(arg, dict) else {}
                mem["level"] = {k: v for k, v in lv.items() if k in ("math", "coding") and v in ("", "beginner", "middle", "advanced")}
            elif action == "goal_add" and arg:                 # 🎯 goals with check-ins (feature 347)
                text = " ".join(str(arg).split())[:120]
                mem.setdefault("goals", [])
                if len(mem["goals"]) < 20:
                    mem["goals"].append({"id": secrets.token_hex(4), "text": text, "time": time.time(), "checkins": [], "done": False})
            elif action in ("goal_done", "goal_delete", "goal_checkin"):
                gid = arg.get("id") if isinstance(arg, dict) else arg
                for g in mem.get("goals", []):
                    if g["id"] == gid:
                        if action == "goal_done":
                            g["done"] = not g["done"]
                        elif action == "goal_checkin":
                            g["checkins"] = (g["checkins"] + [{"time": time.time(), "note": " ".join(str(arg.get("note", "")).split())[:200]}])[-30:]
                mem["goals"] = [g for g in mem.get("goals", []) if not (action == "goal_delete" and g["id"] == gid)]
            elif action == "builds_on":                        # 🤖 remember my builds (feature 332): off until you turn it on
                mem["builds_on"] = bool(arg)
            elif action == "build_add" and arg:
                got = builds.notice("I'm building " + str(arg)) or {"name": " ".join(str(arg).split())[:60], "parts": builds.parts_in(str(arg)), "said": str(arg)[:240]}
                builds.merge(mem.setdefault("builds", []), dict(got, id=secrets.token_hex(4), time=time.time()))
                mem["builds"] = mem["builds"][-20:]
            elif action == "build_delete":
                mem["builds"] = [b for b in mem.get("builds", []) if b.get("id") != arg]
            elif action == "picstyle_add" and isinstance(arg, dict):   # 🎨 picture style presets (feature 143)
                ps = mem.setdefault("picstyles", [])
                pal = arg.get("palette")
                ps.append({"name": " ".join(str(arg.get("name", "")).split())[:40] or "Preset", "style": str(arg.get("style", "none"))[:20],
                           "size": str(arg.get("size", "square"))[:10], "negative": str(arg.get("negative", ""))[:200], "extra": str(arg.get("extra", ""))[:120],
                           "palette": [str(c)[:7] for c in pal][:3] if isinstance(pal, list) else None})
                mem["picstyles"] = ps[-20:]
            elif action == "picstyle_delete":
                try:
                    mem.get("picstyles", []).pop(int(arg))
                except (TypeError, ValueError, IndexError):
                    pass
            elif action == "history_clear":                    # 🔎 your search history (feature 323)
                mem["searches"] = []
            elif action == "history_delete":
                mem["searches"] = [x for x in mem.get("searches", []) if x.get("id") != arg]
            self._save_memory(owner)
            return json.loads(json.dumps(mem))

    # ------------------------------------------------------------ skills (like Claude's Skills)
    def _save_skills(self, owner):
        key = self.keys.get(owner)
        if not key or owner.startswith("guest-"):
            return
        folder = os.path.join(self.folder, owner)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "skills.mem")
        with open(path + ".tmp", "w") as f:
            json.dump({"v": 1, "blob": seal(key, self.skills.get(owner, {"items": [], "off": []}), "skills")}, f)
        os.replace(path + ".tmp", path)

    def skill_action(self, owner, action, arg=None):
        """The Skills card: list, add, edit, delete one, or switch one on or off."""
        arg = arg if isinstance(arg, dict) else {}
        with self.lock:
            st = self.skills.setdefault(owner, {"items": [], "off": []})
            if action == "add":
                if len(st["items"]) >= skillslib.MAX_SKILLS:
                    raise ValueError("You have the most skills you can have (%d). Delete one first." % skillslib.MAX_SKILLS)
                st["items"].append(skillslib.new_skill(arg.get("name", ""), arg.get("instructions", ""), arg.get("when", "")))
            elif action == "edit":
                for i, sk in enumerate(st["items"]):
                    if sk["id"] == arg.get("id"):
                        new = skillslib.new_skill(arg.get("name", sk["name"]), arg.get("instructions", sk["instructions"]), arg.get("when", sk["when"]))
                        st["items"][i] = dict(new, id=sk["id"], on=sk.get("on", True))
            elif action == "delete":
                st["items"] = [sk for sk in st["items"] if sk["id"] != arg.get("id")]
            elif action == "cmd_add":
                cmd = skillslib.new_command(arg.get("name"), arg.get("prompt"))
                cmds = [c for c in st.setdefault("commands", []) if c["name"] != cmd["name"]]
                if len(cmds) >= skillslib.MAX_COMMANDS:
                    raise ValueError("You have the most commands you can have (%d). Delete one first." % skillslib.MAX_COMMANDS)
                st["commands"] = cmds + [cmd]
            elif action == "cmd_delete":
                st["commands"] = [c for c in st.get("commands", []) if c["name"] != str(arg.get("name", "")).lstrip("/")]
            elif action == "toggle":
                sid, on = str(arg.get("id", "")), bool(arg.get("on"))
                if sid.startswith("b-"):
                    st["off"] = [x for x in st["off"] if x != sid] + ([] if on else [sid])
                for sk in st["items"]:
                    if sk["id"] == sid:
                        sk["on"] = on
            if action != "list":
                self._save_skills(owner)
            return {"skills": skillslib.all_for(st), "commands": st.get("commands", [])}

    # ------------------------------------------------------------ 🧰 makers: the AI fills a JSON shape, Python checks it and builds the reply
    ART_EDIT = re.compile(r"^\s*(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:make|change|add|remove|delete|put|use|turn|move|swap|replace|give|set|"
                          r"rename|center|centre|fix)\b.{2,160}$", re.I)
    ART_WORDS = re.compile(r"\b(?:it|title|heading|button|buttons|colou?rs?|background|font|text|page|question|questions|card|cards|bigger|"
                           r"smaller|darker|lighter|bold|red|blue|green|yellow|purple|orange|pink|black|white|dark\s+mode|score|timer|picture|"
                           r"image|layout|border|shadow|rounded)\b", re.I)

    def _artifact_edit(self, chat, msg, q, history):
        """✏️ Feature 361: the last answer had an artifact (a ```html page), and this asks for a change to it. The AI rewrites the
        page; Python checks it's still a whole page, and says how many lines changed. The old version stays in the panel."""
        if not (self.ART_EDIT.match(q) and self.ART_WORDS.search(q)) or not history:
            return False
        last = history[-1]
        prev = next((a for a in reversed(last.get("answers") or []) if "```html" in (a.get("a") or "")), None)
        if not prev:
            return False
        old = re.findall(r"```html\s*\n(.*?)```", prev["a"], re.S)[-1]
        if len(old) > 12000:
            with self.lock:
                msg["answers"].append({"q": q, "writing": False, "confidence": None,
                                       "a": "✏️ That page is too big for the Pi's AI to rewrite in one go (%d characters). Ask for a smaller one." % len(old)})
                self._save(chat)
            return True
        self._set("writing")
        try:
            with self.bot.llm.smart():
                out = self.bot.llm.chat([{"role": "system", "content": "You edit web pages. Change the page exactly as asked, and keep everything "
                                                                      "else the same (all its text, questions, answers and scripts). Write the whole new "
                                                                      "page in one ```html block, and nothing after it."},
                                         {"role": "user", "content": "The page:\n```html\n%s\n```\n\nThe change: %s" % (old, q)}],
                                        max_tokens=min(3500, len(old) // 3 + 500), temperature=0.2)
        except Exception as e:
            out = ""
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Artifact edit didn't work:", repr(e)[:150], flush=True)
        new = (re.findall(r"```html\s*\n(.*?)(?:```|$)", out, re.S) or [""])[-1].strip()
        problems = []
        if len(new) < len(old) * 0.6:
            problems.append("it came back much shorter, so parts may be missing")
        if re.search(r"</html>", old, re.I) and not re.search(r"</html>", new, re.I):
            problems.append("it was cut off before the end")
        if old.count("<script") != new.count("<script"):
            problems.append("its scripts changed")
        if not new or (problems and len(new) < len(old) * 0.3):
            text = "✏️ I couldn't change that page this time (the AI's new version was broken). Try saying the change another way."
        else:
            d = sum(1 for l in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0) if l[:1] in "+-" and not l.startswith(("+++", "---")))
            text = ("✏️ **Changed:** %s. Python compared the versions: %d line%s changed. Press **▶ Open** to see it (the old version is still in the answer above).%s\n\n```html\n%s\n```" % (
                q.strip().rstrip("."), d, "" if d == 1 else "s", ("\n\n⚠️ Check it: " + "; ".join(problems) + ".") if problems else "", new))
        with self.lock:
            msg["answers"].append({"q": q, "a": text, "writing": False, "confidence": None, "model": self.bot.llm.used(), "smart": True,
                                   "seconds": round(time.time() - msg["time"], 1), "diff": line_diff(old, new) if new else None})
            self._save(chat)
        return True

    def art_data(self, owner, app, key=None, value=None, write=False):
        """💾 Feature 602: artifacts that keep their data between visits (piStore). Locked with your key like your chats;
        up to 100 KB per app and 50 apps."""
        if owner not in self.keys or not re.fullmatch(r"[\w-]{1,40}", app or "") or (key is not None and not re.fullmatch(r"[\w .:-]{1,60}", str(key))):
            raise ValueError("That can't be saved.")
        folder = os.path.join(self.folder, owner)
        path = os.path.join(folder, "appdata.json")
        with self.lock:
            try:
                with open(path) as f:
                    allapps = unseal(self.keys[owner], json.load(f)["blob"], "appdata")
            except (OSError, ValueError, KeyError):
                allapps = {}
            store = allapps.get(app, {})
            if not write:
                return store.get(key) if key is not None else store
            if value is None:
                store.pop(key, None)
            else:
                store[key] = value
            if len(json.dumps(store)) > 100_000:
                raise ValueError("This app has saved too much (the limit is 100 KB).")
            allapps[app] = store
            if len(allapps) > 50:
                allapps.pop(next(iter(allapps)))
            os.makedirs(folder, exist_ok=True)
            with open(path + ".tmp", "w") as f:
                json.dump({"blob": seal(self.keys[owner], allapps, "appdata")}, f)
            os.replace(path + ".tmp", path)
            return True

    def share_artifact(self, owner, html_, title):
        """🔗 Feature 375: a copy of one artifact at a link that only opens on your home network."""
        if not html_ or len(html_) > 4_000_000:                # (a shared picture is about 0.5 MB)
            return None
        tok = "a" + secrets.token_urlsafe(12)
        with open(os.path.join(self._share_dir(), tok + ".json"), "w") as f:
            json.dump({"html": html_, "title": str(title or "Artifact")[:80], "owner": owner, "shared": time.time()}, f)
        return tok

    def _article_job(self, chat, msg, q, history):
        """📖 Features 304 and 320. Returns True if it answered."""
        m = articles.SUMMARY.match(q)
        more = articles.MORE.match(q) and not m
        last = None
        if more:                                              # "tell me more": only after an answer that read an article
            for h in reversed(history or []):
                for a in reversed(h.get("answers") or []):
                    if a.get("sources") or a.get("article"):
                        last = a
                        break
                if last or h is not (history or [None])[-1]:
                    break
            if not last:                                      # the answer before didn't look anything up: read about its topic
                prev = next((h for h in reversed(history or []) if h.get("answers")), None)
                topic = lookup.topics((prev.get("fixed") or prev["you"]) if prev else "") if prev else None
                if not topic or not topic[0]:
                    return False
                last = {"article": {"title": topic[0], "done": []}, "fresh": True}
        elif not m:
            return False
        self._set("looking")
        t0 = time.time()
        try:
            if m:
                art = articles.fetch(m.group(1))
            else:
                src = last.get("article") or (last.get("sources") or [{}])[0]
                art = articles.fetch(src.get("title", ""))
        except Exception as e:
            art = False
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Article didn't load:", repr(e)[:150], flush=True)
        entry = {"q": q, "writing": True, "a": "", "confidence": None}
        with self.lock:
            msg["fixed"] = msg.get("fixed") or q
            msg["answers"].append(entry)
        if not chat.get("incognito"):
            self.note_search(chat.get("owner"), q, art and art.get("title"), time.time() - t0, bool(art))
        if not art:
            with self.lock:
                entry.update(writing=False, a="📖 I couldn't load that article from Wikipedia just now (it may be busy, or the name didn't match). Try again in a minute.",
                             confidence="unsure")
                self._save(chat)
            return True
        self._set("writing")
        if m:
            system = ("Summarize this Wikipedia article for a student in about 150 words, in one or two paragraphs: what it is, then the "
                      "main points. Use only the article. Don't list the sections (they're shown separately).")
            body = articles.summary_prompt(art)
            done = [h for h, _ in art["sections"]]
            head = "📖 **Summary of the Wikipedia article \"%s\"** (%s words, %d sections)\n\n" % (art["title"], format(art["words"], ","), len(art["sections"]))
        else:
            done = [] if last.get("fresh") else list(last.get("article", {}).get("done") or ["Introduction"])
            nxt = articles.next_section(art, set(done))
            if not nxt:
                with self.lock:
                    entry.update(writing=False, a="📖 That's everything in the article \"%s\": I've covered all its sections." % art["title"], confidence=None)
                    self._save(chat)
                return True
            h, body = nxt
            done.append(h)
            system = ("Explain this part of a Wikipedia article to a student in a few short paragraphs. Use only this text, "
                      "and start straight away (no 'Sure').")
            body = "Article: %s\nSection: %s\n\n%s" % (art["title"], h, body[:3500])
            head = "📖 **More from \"%s\": %s**\n\n" % (art["title"], h)
        try:
            with self.bot.llm.smart():
                out = self.bot.llm.chat([{"role": "system", "content": system}, {"role": "user", "content": body}], max_tokens=600, temperature=0.3)
        except Exception as e:
            out = "(The AI didn't answer: %s)" % str(e)[:80]
        if m:                                                 # (the real section names, from Python: the AI made them up)
            out = out.strip() + "\n\n**Its sections:** " + " · ".join(h for h, _ in art["sections"])
        left = len([1 for x, _ in art["sections"] if x not in done])
        tail = ("\n\n*Say **tell me more** for the next part (%d more section%s).*" % (left, "" if left == 1 else "s")) if left and not m else ""
        with self.lock:
            entry.update(writing=False, a=head + out.strip() + tail, confidence="article",
                         sources=[{"title": art["title"], "url": art["url"]}], article={"title": art["title"], "done": done},
                         seconds=round(time.time() - msg["time"], 1), model=self.bot.llm.used())
            self._save(chat)
        return True

    def _worksheet_done(self, chat, msg, q, sheet, exact):
        """📄 The worksheet as a Word file (answer key on the last page) and a preview."""
        owner = chat.get("owner")
        entry = {"q": q, "writing": False, "confidence": None, "model": None if exact else self.bot.llm.used()}
        if exact:
            entry.update(checked="exact", checked_by="python", confidence="checked")
        if self.files:
            try:
                name, blob = makefiles.make("docx", creators.worksheet_markdown(sheet), sheet["title"][:60])
                f = self.files.add(owner, name, blob, made=True)
                entry["made"] = {"id": f["id"], "name": f["name"], "kind": "docx", "size": f["size"]}
            except Exception as e:
                entry["made_error"] = str(e)[:200]
        n = len(sheet["questions"])
        entry["a"] = ("📄 **%s** (%d questions). The Word file below has the worksheet, with the answer key at the end.%s\n\n%s" % (
            sheet["title"], n, " Python made these problems and worked out every answer, so the key is exact." if exact else
            " The AI wrote the questions and answers: check the answer key before handing it out.",
            "\n".join("%d. %s" % (i, x["question"]) for i, x in enumerate(sheet["questions"], 1)) + "\n\n**Answer key:** " +
            " · ".join("%d. %s" % (i, x["answer"]) for i, x in enumerate(sheet["questions"], 1))))
        entry["seconds"] = round(time.time() - msg["time"], 1)
        with self.lock:
            msg["answers"].append(entry)
            self._save(chat)
        return True

    def _mermaid_maker(self, chat, msg, q, kind, topic):
        """🔀 The AI writes Mermaid; Python draws it (and asks once more if it can't read the AI's code)."""
        what = "sequenceDiagram" if "sequence" in kind else "timeline" if "timeline" in kind else "graph TD"
        example = {"sequenceDiagram": "sequenceDiagram\n  participant A as Phone\n  participant B as Pi\n  A->>B: sends a question\n  B-->>A: sends the answer",
                   "timeline": "timeline\n  title Space race\n  1957 : Sputnik\n  1969 : Moon landing",
                   "graph TD": "graph TD\n  A[Start] --> B{Is it dark?}\n  B -->|yes| C[Turn on the light]\n  B -->|no| D[Do nothing]"}[what]
        self._set("writing")
        got, text = None, ""
        for temp in (0.3, 0.6):
            try:
                with self.bot.llm.smart():
                    out = self.bot.llm.chat([{"role": "system", "content": "Write a Mermaid diagram (%s) for a student about the topic. Use only this syntax, like:\n"
                                                                          "```mermaid\n%s\n```\nKeep each label under 6 words, use 3 to 10 steps, and write only the "
                                                                          "```mermaid block." % (what, example)},
                                             {"role": "user", "content": topic}], max_tokens=500, temperature=temp)
            except Exception:
                return False
            mm = diagrams.BLOCK.search(out + ("```" if out.count("```") == 1 else ""))
            text = (mm.group(1) if mm else out).strip()
            got = self._diagram_files(chat.get("owner"), text)
            if got and not got[3]:
                break
        if not got:
            return False
        entry = {"q": q, "writing": False, "confidence": None, "graph": got[0], "extra_files": got[1], "model": self.bot.llm.used(), "smart": True,
                 "seconds": round(time.time() - msg["time"], 1),
                 "a": "🔀 **%s: %s**. The AI wrote it in Mermaid; Python drew it, so check the steps make sense.\n\n```mermaid\n%s\n```%s" % (
                     got[2][:1].upper() + got[2][1:], topic, text, ("\n\n⚠️ Python couldn't read: %s" % "; ".join("`%s`" % b for b in got[3][:3])) if got[3] else "")}
        with self.lock:
            msg["answers"].append(entry)
            self._save(chat)
        return True

    def _maker(self, chat, msg, q):
        if mathengine.find_problem(q) or tools.find(q):        # (exact maths stays exact: "compare 3/4 and 2/3" isn't a pros-and-cons table)
            return False
        cr, owner = creators, chat.get("owner")
        job = None
        m = cr.FROM_CHAT.search(q)
        if m:
            kind = "cards" if re.search(r"card", m.group(1) or m.group(2), re.I) else "notes"
            talk = "\n".join("Student: %s\nAI: %s" % ((x.get("fixed") or x["you"])[:300], " ".join(a["a"] for a in x["answers"])[:600])
                             for x in chat["messages"][-20:] if x is not msg and x["answers"])
            if not talk:
                return False
            job = ("chat" + kind, None, talk)
        elif (m := cr.QUIZ.search(q)):
            job = ("quiz", m.group(2).strip(), min(10, int(m.group(1) or m.group(3) or 5)))
        elif (m := cr.CARDS.search(q)):
            job = ("cards", m.group(2).strip(), min(20, int(m.group(1) or 8)))
        elif (m := re.search(r"\b(?:make|draw|create|write)\s+(?:me\s+)?an?\s+(sequence\s+diagram|mermaid\s+(?:diagram|flowchart|chart|timeline)|timeline\s+diagram)"
                             r"\s+(?:of|for|showing|about|explaining)\s+(.{3,160}?)\s*[.!?]?$", q, re.I)):
            return self._mermaid_maker(chat, msg, q, m.group(1).lower(), m.group(2))
        elif (m := cr.EMAIL.search(q)):
            job = ("email", m.group(1).strip(), "letter" if re.search(r"\bletter\b", q, re.I) else None)
        elif cr.OUTLINE.search(q) and len(q) > 80:
            job = ("outline", q, None)
        elif cr.LOGIC.search(q) and len(q) > 60:
            job = ("logic", q, None)
        elif (m := cr.WORKSHEET.search(q)):
            job = ("worksheet", m.group(2).strip(), min(20, int(m.group(1) or m.group(3) or 10)))
        elif (m := cr.STORY.search(q)):
            job = ("story", m.group(1).strip(), int(m.group(2)) if m.group(2) else None)
        elif (m := cr.LESSON.search(q)):
            job = ("lesson", m.group(1).strip(), int(m.group(2)) if m.group(2) else None)
        elif (m := cr.SCRIPT.search(q)):
            job = ("script", m.group(1).strip(), int(m.group(2)) if m.group(2) else None)
        elif (m := cr.THUMB.search(q)):
            job = ("thumb", m.group(1).strip(" ?."), None)
        elif (m := cr.VIDEO_DESC.search(q)):
            job = ("video", (m.group(1) or m.group(2)).strip(" ?."), None)
        elif (m := cr.MINDMAP.match(q)):
            job = ("mindmap", m.group(1).strip(), None)
        elif (m := cr.FLOWCHART.match(q)):
            job = ("flow", m.group(1).strip(), None)
        elif (names := cr.compare_options(q)):
            job = ("compare", names, None)
        elif (m := cr.ESTIMATE.match(q)):
            job = ("estimate", m.group(1).strip(" ?."), None)
        if not job:
            return False
        kind, topic, extra = job
        style = self._style_note(owner, msg.get("style", "normal"))
        num = extra if isinstance(extra, int) else None       # (for the chat makers, extra is the chat's text)
        plans = {
            "quiz": lambda: (cr.QUIZ_SCHEMA, "Write a %d-question multiple-choice quiz about %s for a student. Each question: 4 different choices, 'answer' is the "
                                     "number (0 to 3) of the right choice, and 'why' is one short sentence. The facts must be correct." % (num or 5, topic), 120 + 170 * (num or 5)),
            "cards": lambda: (cr.CARDS_SCHEMA, "Make %d flashcards about %s: 'front' is a short term or question, 'back' is the answer in one short sentence. "
                                       "Correct facts only." % (num or 8, topic), 100 + 60 * (num or 8)),
            "lesson": lambda: (cr.LESSON_SCHEMA, "Make a lesson plan about %s%s: a title, 2 to 4 objectives, 3 to 8 parts (each with minutes and what happens), "
                                         "and the materials. Keep each activity to one sentence." % (topic, " for %d minutes (the parts' minutes must add up to %d)" % (num, num) if num else ""), 1200),
            "script": lambda: (cr.SCRIPT_SCHEMA, "Write a YouTube video script about %s%s: a hook (1 or 2 sentences that make people want to watch), 2 to 6 "
                                         "sections each with a heading and the words to say, and an outro. Write it to be spoken: short, clear, friendly." % (
                                             topic, " for about %d minutes (about %d words)" % (num, num * 150) if num else "") + style, min(2000, 400 + 260 * (num or 3))),
            "thumb": lambda: (cr.THUMB_SCHEMA, "Give 5 YouTube thumbnail text ideas for a video about %s: 2 to 4 punchy words each (no full sentences), and why "
                                       "each works in a few words." % topic, 350),
            "video": lambda: (cr.VIDEO_SCHEMA, "For a YouTube video about %s: 3 catchy but honest title ideas, a description (2 short paragraphs, then a short "
                                       "list of what's in the video), and 10 to 20 tags people would really search for." % topic + style, 1100),
            "mindmap": lambda: (cr.MINDMAP_SCHEMA, "Make a mind map about %s: a short center title, 3 to 6 main branches (1 to 3 words each), and 1 to 4 short "
                                           "leaves on each branch (1 to 4 words). Correct facts only." % topic, 450),
            "flow": lambda: (cr.FLOW_SCHEMA, "Make a flowchart of %s as 4 to 9 steps in order. kind: start, step (a short action), decision (a yes/no "
                                     "question: yes goes on to the next step; if_no_go_to is the number of the step to go to for no, counting the "
                                     "first step as 0), or end. Keep each step under 8 words. Example for making toast: start 'Start'; step 'Put bread "
                                     "in toaster'; step 'Wait 2 minutes'; decision 'Is it golden?' (no: go back to step 2); step 'Butter it'; end 'Eat'." % topic, 500),
            "compare": lambda: (cr.COMPARE_SCHEMA, "Compare these for a student: %s. For each: its name, 2 to 4 pros and 2 to 4 cons (short phrases, under 12 "
                                           "words each), and what it's best for. Then "
                                           "a one-sentence verdict that depends on what they need. Describe things in words: don't give exact numbers or specs "
                                           "(memory sizes, prices, speeds), because they're easy to get wrong." % ", ".join(topic), 1000),
            "estimate": lambda: (cr.ESTIMATE_SCHEMA, "Make a Fermi estimate for: %s. Use 3 to 6 steps: start with one quantity you know roughly, then multiply "
                                             "('times') or divide ('divided by') by other quantities. Each step: what it is, the operation, the value as a "
                                             "plain number (no commas), and its unit. Use sensible round numbers. Then name the final answer's unit. Example, for 'how "
                                             "many piano tuners are in Chicago': start: people in Chicago, 2700000 people; divided by: people per home, 2.5; "
                                             "times: share of homes with a piano, 0.05; divided by: pianos one tuner looks after, 1000. For 'how many X fit "
                                             "in Y': start with Y's volume, then divide by one X's volume, in the same units." % topic, 450),
            "email": lambda: (cr.EMAIL_SCHEMA, "Write %s to %s for a student. 'paragraphs' are the body (1 to 3 short paragraphs), 'greeting' "
                                       "is like 'Dear [Teacher's name],' and 'sign_off' is like 'Thank you,' then the student's name. Never "
                                       "make up names or dates: write a blank in square brackets instead, like [Teacher's name] or [Your name]. "
                                       "Be clear and polite, and say exactly what's needed." % ("a letter" if extra else "an email", topic) + style, 600),
            "outline": lambda: (cr.OUTLINE_SCHEMA, "Turn the student's notes into an essay outline: a title, a one-sentence thesis, 3 to 5 "
                                         "sections each with a heading and 2 to 4 points, and a one-sentence conclusion. Use only ideas from "
                                         "their notes; don't add new facts.", 900),
            "logic": lambda: (cr.LOGIC_SCHEMA, "Turn this logic puzzle into data for a solver. 'people': the names. 'categories': each kind of thing "
                                       "they have (like pet or color), with exactly one value per person. 'rules': one Python condition per clue, "
                                       "using category(name), like: pet('Ann') != 'cat'   or   color('Ben') == 'red'   or   (pet('Cal') == 'dog') == "
                                       "(color('Cal') == 'blue'). Only use the categories the puzzle names. Write exactly one rule per clue, "
                                       "and nothing that isn't a clue.", 700),
            "worksheet": lambda: (cr.S(title=cr.STR, questions=cr.ARR(cr.S(question=cr.STR, answer=cr.STR), num or 10, num or 10)), "Write a %d-question worksheet about %s for a student, with short-answer questions "
                                           "(no multiple choice) and the correct answer to each, in a few words. The facts must be correct." % (num or 10, topic),
                                           150 + 90 * (num or 10)),
            "story": lambda: (cr.S(title=cr.STR, chapters=cr.ARR(cr.S(title=cr.STR, text=cr.STR), num or 3, num or 3)),
                              "Write a story for a young reader about %s, in exactly %d chapters. 'title' is the whole story's title (not a "
                              "chapter's). Each chapter has its own title and 2 or 3 paragraphs. Make it fun, with a clear ending." % (topic, num or 3) + style, min(2200, 300 + 450 * (num or 3))),
            "chatnotes": lambda: (cr.NOTES_SCHEMA, "Turn this conversation into short study notes: a title, then sections with a heading and bullet points. "
                                           "Only use what's in the conversation.", 800),
            "chatcards": lambda: (cr.CARDS_SCHEMA, "Turn this conversation into flashcards: 'front' is a short term or question from it, 'back' is the answer in "
                                           "one short sentence. Only use what's in the conversation.", 900),
        }
        sheet = cr.arithmetic_sheet(topic, num or 10) if kind == "worksheet" else None
        if sheet:                                              # ➕ arithmetic: Python writes the problems and the exact answers
            return self._worksheet_done(chat, msg, q, sheet, exact=True)
        if kind == "logic":                                    # 🧩 simple puzzles: Python reads the clues itself (the small AI invented clues)
            parsed = cr.parse_logic(q)
            if parsed:
                sols, bad, tried = cr.solve_logic(parsed)
                entry = {"q": q, "writing": False, "confidence": None, "a": cr.logic_reply(parsed, sols, bad, tried).replace(
                    "The AI turned it into", "Python read the clues as").replace("rules, and Python tried", "rules and tried"), "seconds": round(time.time() - msg["time"], 1)}
                if len(sols) == 1:
                    entry.update(checked="exact", checked_by="python", confidence="checked")
                with self.lock:
                    msg["answers"].append(entry)
                    self._save(chat)
                return True
        schema, system, mt = plans[kind]()                     # (only the plan for this job is built)
        user = extra if kind.startswith("chat") else q
        self._set("writing")
        try:
            for temp in ((0.3, 0.7) if kind == "estimate" else (0.4,)):
                with self.bot.llm.smart():
                    data = json.loads(self.bot.llm.chat([{"role": "system", "content": system}, {"role": "user", "content": user}],
                                                        max_tokens=mt, temperature=temp, schema=schema))
                if kind != "estimate" or creators.estimate_ok(topic, data):
                    break
            else:
                data = None                                    # (both estimates were nonsense, like "0.19 basketballs")
        except Exception as e:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Maker %s didn't work:" % kind, repr(e)[:200], flush=True)
            return False
        entry = {"q": q, "writing": False, "confidence": None, "model": self.bot.llm.used(), "smart": True}
        try:
            if kind == "quiz":
                text = cr.quiz_reply(topic, data)
            elif kind in ("cards", "chatcards"):
                cards = cr.clean_cards(data)
                if len(cards) < 2:
                    return False
                title = data["title"].strip() or (topic or "Flashcards")
                if self.files:
                    f = self.files.add(owner, re.sub(r"[^\w -]", "", title)[:40].strip() + " flashcards.csv", cr.cards_csv(cards), made=True)
                    entry["made"] = {"id": f["id"], "name": f["name"], "kind": "csv", "size": f["size"]}
                dropped = len(data["cards"]) - len(cards)
                text = ("🃏 **%s** (%d cards). Press **▶ Open** to study them (tap to flip, shuffle). The CSV file below imports into Anki or "
                        "Quizlet (front, back).\n\n| Front | Back |\n|---|---|\n%s\n\n```html\n%s\n```" % (
                            title, len(cards), "\n".join("| %s | %s |" % (c["front"].replace("|", "/"), c["back"].replace("|", "/")) for c in cards),
                            cr.cards_html(title, cards))) + ("\n\n*Python left out %d card%s that repeated another card.*" % (dropped, "" if dropped == 1 else "s") if dropped else "")
            elif kind == "chatnotes":
                md = cr.notes_markdown(data)
                if self.files:
                    name, blob = makefiles.make("docx", md, data["title"].strip()[:60] or "Notes")
                    f = self.files.add(owner, name, blob, made=True)
                    entry["made"] = {"id": f["id"], "name": f["name"], "kind": "docx", "size": f["size"]}
                text = "📒 Notes from this chat (also as a Word file below):\n\n" + md
            elif kind == "email":
                text = cr.email_reply(topic, data, letter=bool(extra))
            elif kind == "outline":
                md = cr.outline_markdown(data)
                if self.files:
                    name, blob = makefiles.make("docx", md, data["title"].strip()[:60] or "Essay outline")
                    f = self.files.add(owner, name, blob, made=True)
                    entry["made"] = {"id": f["id"], "name": f["name"], "kind": "docx", "size": f["size"]}
                text = "🗂️ **Essay outline** (%d sections, also as a Word file below):\n\n%s" % (len(data["sections"]), md)
            elif kind == "logic":
                try:
                    sols, bad, tried = cr.solve_logic(data)
                except ValueError as e:
                    text = "🧩 I couldn't set up a solver for this puzzle (%s). Try writing the clues as short sentences, one per line." % e
                else:
                    text = cr.logic_reply(data, sols, bad, tried)
                    if len(sols) == 1 and not bad:
                        entry.update(checked="exact", checked_by="python", confidence="checked")
            elif kind == "worksheet":
                return self._worksheet_done(chat, msg, q, cr.check_worksheet(data), exact=False)
            elif kind == "story":
                data["title"] = re.sub(r"^\s*chapter\s+\d+\s*[:.-]\s*", "", data["title"], flags=re.I).strip() or topic[:1].upper() + topic[1:]
                text = cr.story_reply(topic, extra, data)
                if self.files:
                    name, blob = makefiles.make("docx", "# %s\n\n" % data["title"].strip() + text.split("\n\n", 1)[1], data["title"].strip()[:60] or "Story")
                    f = self.files.add(owner, name, blob, made=True)
                    entry["made"] = {"id": f["id"], "name": f["name"], "kind": "docx", "size": f["size"]}
            elif kind == "lesson":
                text = cr.lesson_reply(topic, extra, data)
            elif kind == "script":
                text = cr.script_reply(topic, extra, data)
            elif kind == "thumb":
                text = cr.thumb_reply(topic, data)
            elif kind == "video":
                text = cr.video_reply(topic, data)
            elif kind in ("mindmap", "flow"):
                png = cr.mindmap_png(data) if kind == "mindmap" else cr.flowchart_png(cr.fix_flow(data))
                if self.files:
                    entry["graph"] = self.files.add(owner, kind + ".png", png, made=True)["id"]
                text = ("🧠 Mind map: **%s** (%d branches). Python drew it; the AI chose what's in it, so check the facts." % (data["center"], len(data["branches"]))
                        if kind == "mindmap" else
                        "🔀 Flowchart: **%s** (%d steps). Yes goes down; a red arrow shows where no goes. Python drew it; the AI chose the "
                        "steps, so check they make sense." % (topic, len(data["steps"])))
            elif kind == "compare":
                text = cr.compare_reply(topic, data)
            elif data is None:
                text = ("🧮 I couldn't make a sensible estimate for that: twice, the small AI's assumptions gave an impossible answer (less than one). "
                        "Try asking it step by step, like: how big is a school bus inside, and how big is a basketball?")
            else:
                text = cr.estimate_reply(topic, data)
        except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Maker %s answer didn't check out:" % kind, repr(e)[:200], flush=True)
            return False
        if not text:
            return False
        entry["a"], entry["seconds"] = text, round(time.time() - msg["time"], 1)
        with self.lock:
            msg["answers"].append(entry)
            self._save(chat)
        return True

    # ------------------------------------------------------------ 🧑‍🏫 explain code line by line, or suggest fixes (feature 691)
    def _file_edit(self, chat, msg, q, f):
        """🧾 Fill in a template's blanks (exact, from your message), or ✍️ edit or translate a Word or text file paragraph by
        paragraph. The AI only rewrites the words; Python puts them back in the same places, so the layout stays."""
        owner = chat.get("owner")
        raw_ = self.files.raw(owner, f["id"]) or b""
        entry = {"q": q, "writing": False, "confidence": None}
        base, ext = re.sub(r"\.\w+$", "", f["name"])[:40], f["name"].rsplit(".", 1)[-1].lower()
        try:
            paras = filetools.paragraphs(f["name"], raw_)
            if filetools.FILL.search(q):
                keys = filetools.holes(" ".join(t for _, t in paras))
                if not keys:
                    raise ValueError("I couldn't find any blanks in it. Mark them like {{name}}, <<date>> or [Place]")
                vals = filetools.given_values(q, keys)
                data, n = filetools.fill(f["name"], raw_, vals)
                missing = [k for k in keys if k not in vals]
                info = self.files.add(owner, "%s (filled in).%s" % (base, ext), data, made=True)
                entry.update(made={"id": info["id"], "name": info["name"], "kind": ext, "size": info["size"]}, checked="exact", checked_by="python",
                             confidence="checked",
                             a="🧾 Filled in **%d of %d** blanks in **%s** (Python put your words in exactly)%s%s" % (
                                 len(vals), len(keys), f["name"], ": " + ", ".join("%s → %s" % (k, v) for k, v in vals.items()) if vals else "",
                                 ("\n\n⚠️ Still blank: %s. Add them like `%s = …` and ask again." % (", ".join(missing), missing[0])) if missing else ""))
            else:
                m = filetools.EDIT_FILE.search(q)
                lang = m.group(1) if m and m.group(1) else None
                paras = paras[:80]
                if not paras:
                    raise ValueError("there's no text in it")
                kind_ = next((k for k, pat in (("grammar", r"spell|grammar|proofread|correct|mistake|typo"), ("formal", r"formal|polite|professional"),
                                               ("shorter", r"short|concise|trim|cut"), ("simpler", r"simpl|easier|easy")) if re.search(pat, q, re.I)), None)
                job = ("Translate each paragraph into %s. Keep names, numbers and formatting marks as they are." % lang) if lang else (
                    "You are a careful editor. For each paragraph: %s Keep names and numbers exactly. Return every paragraph, changed or not." % (
                        REWRITE[kind_] + (" For example 'My robot have two wheel' becomes 'My robot has two wheels', and 'I goed' becomes 'I went'."
                                          if kind_ == "grammar" else "") if kind_ else "do this: %s. Keep each paragraph's meaning." % q))
                new = {}
                self._set("writing")
                for group in filetools.batches(paras):
                    for temp_ in (0.2, 0.5):                       # (a small AI sometimes hands it back unchanged: one more try)
                        sch = {"type": "object", "properties": {"paragraphs": {"type": "array", "items": {"type": "string"}, "minItems": len(group), "maxItems": len(group)}},
                               "required": ["paragraphs"]}
                        with self.bot.llm.smart():
                            out = json.loads(self.bot.llm.chat([{"role": "system", "content": job + " Return the paragraphs in the same order, one for each."},
                                                                {"role": "user", "content": json.dumps([t for _, t in group], ensure_ascii=False)}],
                                                               max_tokens=min(3000, sum(len(t) for _, t in group) // 2 + 300), temperature=temp_, schema=sch))
                        if lang or any(t.strip() != o.strip() for (_, o), t in zip(group, out["paragraphs"])) or kind_ != "grammar":
                            break
                    for (where, old), t in zip(group, out["paragraphs"]):
                        if t.strip() and t.strip() != old.strip():
                            new[where] = t.strip()
                data = filetools.rebuild(f["name"], raw_, new)
                info = self.files.add(owner, "%s (%s).%s" % (base, lang or "edited", ext), data, made=True)
                old_of = dict(paras)
                show = list(new.items())[:3]
                entry.update(made={"id": info["id"], "name": info["name"], "kind": ext, "size": info["size"]}, model=self.bot.llm.used(), smart=True,
                             diff=[{"old": old_of[w][:600], "new": t[:600]} for w, t in list(new.items())[:40]],
                             a="%s **%s**: Python counted **%d of %d paragraphs changed**, and put them back in the same places, so the layout "
                               "stays.%s\n\n%s" % ("🌍 Translated" if lang else "✍️ Edited", f["name"], len(new), len(paras),
                                                    " (Only the first 80 paragraphs were done.)" if len(filetools.paragraphs(f["name"], raw_)) > 80 else "",
                                                    "\n\n".join("~~%s~~\n→ %s" % (old_of[w][:200], t[:200]) for w, t in show)))
        except Exception as e:
            entry.update(a="📎 I couldn't do that with **%s**: %s." % (f["name"], str(e)[:200]), confidence="unsure")
        entry["seconds"] = round(time.time() - msg["time"], 1)
        with self.lock:
            msg["answers"].append(entry)
            self._save(chat)

    def _step_check(self, entry, q):
        """🔎 Feature 255: a second pass reads the steps, looking for a mistake. It can't prove the steps right, so it only
        says what it found."""
        self._set("checking")
        try:
            with self.bot.llm.smart(False):
                out = self.bot.llm.chat([{"role": "system", "content": "You check a student's worked answer. Read each step carefully and check "
                                                                      "its arithmetic and logic. If every step is right, reply exactly: OK. Otherwise reply: "
                                                                      "Step N: what is wrong, in one sentence."},
                                         {"role": "user", "content": "The question: %s\n\nThe worked answer:\n%s" % (q, entry["a"][:3000])}],
                                        max_tokens=90, temperature=0)
        except Exception:
            return
        out = re.sub(r"\s+", " ", re.sub(r"(?i)\bwhat\s+is\s+wrong\??:?", "", out)).strip()
        out = re.sub(r"^(Step\s+\d+)\s*:?\s*:\s*", r"\1: ", out)
        with self.lock:
            entry["stepcheck"] = "ok" if re.match(r"^\W*ok\b", out, re.I) else out[:260]

    CAN_DO = re.compile(r"^\s*(?:what\s+(?:can|could)\s+you\s+(?:do|help\s+(?:me\s+)?with)|what\s+are\s+(?:you\s+able\s+to\s+do|your\s+(?:features|abilities|skills))|"
                        r"what\s+do\s+you\s+do|help|show\s+me\s+what\s+you\s+can\s+do|how\s+can\s+you\s+help(?:\s+me)?)\s*[?.!]*\s*$", re.I)
    VAGUE = re.compile(r"^\s*(?:how\s+(?:long|big|old|much|many|far|tall|heavy|fast)|is|are|was|were|does|do|did|can|will|what'?s|what\s+is|where\s+is|"
                       r"when\s+is|who\s+is|why\s+is)\s+(?:(?:is|are|was|were|will|does|do|did)\s+)?(?:it|that|this|they|he|she|them|those|these|the\s+(?:score|answer|time\s+left|result|price))"
                       r"(?:\s+(?:safe|good|ok(?:ay)?|right|true|real|done|open|ready|worth\s+it|cost|take|weigh|last|mean))?\s*[?.!]*\s*$", re.I)

    def _clarify_job(self, chat, msg):
        """❓ A short question about "it" (or "the score") with nothing earlier in the chat to say what it is: ask, instead of the AI
        guessing ("How long is it?" got "1,200 days"; "Is it safe?" got travel advice)."""
        text = msg["you"].strip()
        if not self.VAGUE.match(text) or msg.get("files"):
            return False
        with self.lock:
            earlier = [m for m in chat["messages"] if m is not msg and m.get("answers")]
        if earlier:
            return False
        what = re.search(r"\b(it|that|this|they|he|she|them|those|these|the\s+\w+(?:\s+left)?)\b", text, re.I).group(1)
        return self._mcp_say(chat, msg, text, "❓ What do you mean by **%s**? I don't have anything earlier in this chat to go on. Tell me what you're "
                                              "asking about (like a movie, a game, a trip or a project) and I'll answer properly." % what)

    def _rescue(self, chat, msg, why):
        """🛟 "Always answers" (Claude-like pass): the AI model failed in the middle (it crashed, ran out of memory or took too long).
        Instead of only an error, answer what can still be answered without it: a checked table, then a lookup (online, then
        the offline copy), quoted as found. Returns True if it answered. (If nothing is found, the error explains why.)"""
        with self.lock:
            if any((a.get("a") or "").strip() for a in msg.get("answers", [])):
                return False                                   # (part of it was already answered: keep that, and the error says why)
        q = (msg.get("fixed") or msg.get("you") or "").strip()
        text, source = None, None
        try:
            t = tables.find(q) or tables.myth(q)
            if t:
                text, source = t["text"].rstrip(".") + ".", "checked table"
        except Exception:
            pass
        if not text and (lookup.needs_lookup(q, "") or re.match(r"\s*(?:tell\s+me\s+(?:about|more\s+about)|what\s+(?:is|are|was|were)|who\s+(?:is|was|were)|"
                                                             r"explain|describe|define|facts?\s+about)\b", q, re.I)):
            try:
                found = lookup.lookup(q, "")
            except Exception:
                found = lookup.offline_lookup(lookup.topics(q, ""), q)
            if found and found.get("text"):
                text = " ".join(re.split(r"(?<=[.!?])\s+", found["text"])[:3])
                source = found.get("title")
        if not text:
            return False
        with self.lock:
            msg["answers"].append({"q": q[:200], "a": "%s\n\n🛟 *The AI model had a problem (%s), so this is %s, without the AI's own words. Press 🔄 Try again for a full answer.*" % (
                text, why.rstrip("."), "from the checked tables" if source == "checked table" else "what I found about **%s**, quoted as found" % source),
                "writing": False, "confidence": "checked", "rescued": True, "seconds": round(time.time() - msg["time"], 1)})
        return True

    def _mcp_job(self, chat, msg):
        """🔌 "@name …": the AI picks a tool from that MCP server, Pi AI calls it, and answers from the result."""
        servers = getattr(self, "mcp", None)
        text = msg["you"]
        pending = chat.get("mcp_pending")
        if pending and re.match(r"^\s*▶?\s*(?:run\s+(?:it|the\s+tool)|yes,?\s+run\s+it)\s*$", text, re.I):
            chat.pop("mcp_pending", None)
            return self._mcp_run(chat, msg, pending["server"], pending["tool"], pending["args"], text)
        names = {s_["name"] for s_ in servers.list()} if servers else set()
        m = next((x for x in mcpclient.MENTION.finditer(text) if x.group(1) in names), None)
        if not m:
            return False
        name, question = m.group(1), (text[:m.start()] + text[m.end():]).strip(" ,:")
        self._set("thinking")
        try:
            client, tools = servers.get(name)
            if question.lower().strip("?! ") in ("tools", "what can you do", "list tools", ""):
                lines = ["🔌 **@%s** has %d tool%s:" % (name, len(tools), "" if len(tools) == 1 else "s")] + [
                    "- **%s**%s: %s" % (t["name"], " 👀" if mcpclient.read_only(t) else " ✋", (t.get("description") or "")[:160]) for t in tools[:20]]
                lines.append("\n👀 only reads (runs straight away) · ✋ could change something (asks you first)")
                return self._mcp_say(chat, msg, text, "\n".join(lines))
            with self.bot.llm.smart():
                tool, args = mcpclient.pick(self.bot.llm, question, tools)
        except Exception as e:
            return self._mcp_say(chat, msg, text, "🔌 I couldn't reach **@%s** (%s). Check that it's running, in Settings → MCP servers." % (name, str(e)[:120]))
        if not tool:
            return self._mcp_say(chat, msg, text, "🔌 None of **@%s**'s tools fit that. Ask \"@%s tools\" to see what it can do." % (name, name))
        if not mcpclient.read_only(tool):
            chat["mcp_pending"] = {"server": name, "tool": tool["name"], "args": args}
            return self._mcp_say(chat, msg, text, "🔌 I'd use **@%s → %s** with:\n```json\n%s\n```\n✋ This tool could change something, so it only runs if you say so." % (
                name, tool["name"], json.dumps(args, indent=1)[:800]), choices=["▶ Run it", "Cancel"])
        return self._mcp_run(chat, msg, name, tool["name"], args, text, question)

    def _codefolder_job(self, chat, msg):
        """👩‍💻 /code <folder> files | show <file> | test | fix | <a change>: work on a project folder on the Pi, like Claude Code."""
        text, folders = msg["you"].strip(), getattr(self, "codefolders", None)
        pend = chat.get("code_pending")
        if pend and re.match(r"^\s*(?:✅\s*)?apply(?:\s+(?:it|the\s+change))?\s*$", text, re.I):
            chat.pop("code_pending", None)
            root = folders and folders.root(pend["folder"])
            if not root:
                return self._mcp_say(chat, msg, text, "👩‍💻 That folder isn't set up any more.")
            try:
                codefolder.apply(root, pend["file"], pend["new"])
            except ValueError as e:
                return self._mcp_say(chat, msg, text, "👩‍💻 " + str(e))
            r = codefolder.run_tests(root)
            return self._mcp_say(chat, msg, text, "✅ Changed **%s** (the old version is saved as %s.bak).\n\n%s" % (
                pend["file"], pend["file"], self._tests_text(r)), checked=bool(r["ok"]))
        m = re.match(r"^/code\b\s*([a-z][a-z0-9_-]{1,20})?\s*(.*)$", text, re.I | re.S)
        if not m:
            return False
        owner_ok = getattr(self, "pi_owner", None)
        if not owner_ok or not owner_ok(chat.get("owner")):
            return self._mcp_say(chat, msg, text, "👩‍💻 Only the Pi's owner (the first account made on it) can use /code: it reads, changes and runs files on the Pi.")
        names = {f["name"]: f["path"] for f in folders.list()} if folders else {}
        name, rest = (m.group(1) or "").lower(), m.group(2).strip()
        if name not in names:
            return self._mcp_say(chat, msg, text, ("👩‍💻 Your coding folders: %s. Try **/code %s test** or **/code %s fix**." % (
                ", ".join("**%s**" % n for n in names), next(iter(names)), next(iter(names)))) if names else
                "👩‍💻 No coding folders yet. The Pi's owner adds them in Settings → Coding folders.")
        root = names[name]
        low = rest.lower()
        if low in ("", "files", "ls", "list"):
            fs = codefolder.files(root)
            return self._mcp_say(chat, msg, text, "👩‍💻 **%s** has %d code files:\n```text\n%s\n```" % (name, len(fs), "\n".join(fs[:150]) or "(none)"))
        sm = re.match(r"^(?:show|open|read|cat)\s+(\S+)$", rest, re.I)
        if sm:
            try:
                lines, total = codefolder.show(root, sm.group(1))
            except ValueError as e:
                return self._mcp_say(chat, msg, text, "👩‍💻 " + str(e))
            ext = os.path.splitext(sm.group(1))[1].lstrip(".") or "text"
            return self._mcp_say(chat, msg, text, "📄 **%s** (%d lines%s)\n```%s\n%s\n```" % (sm.group(1), total, ", the first 400 shown" if total > 400 else "",
                                                                                         {"py": "python", "js": "javascript", "ino": "cpp"}.get(ext, ext), "\n".join(lines)))
        self._set("checking")
        if low in ("test", "tests", "run tests", "run the tests"):
            return self._mcp_say(chat, msg, text, self._tests_text(codefolder.run_tests(root)), checked=True)
        # a fix (for failing tests) or a change you asked for: find the file, ask the AI for line changes, try them on a copy
        tests = codefolder.run_tests(root) if low in ("fix", "fix it", "fix the tests", "fix the bug") else None
        if tests is not None:
            if tests["ok"] is None or tests["ok"]:
                return self._mcp_say(chat, msg, text, self._tests_text(tests) + ("\n\nNothing to fix: the tests pass." if tests["ok"] else ""))
            rel, line = codefolder.failing_spot(root, tests["output"])
            ask = "The tests fail. Fix the bug in this file so they pass. The test output:\n" + tests["output"][-1500:]
        else:
            named = [f for f in codefolder.files(root) if re.search(r"(?<![\w/.-])%s\b" % re.escape(os.path.basename(f)), rest)]
            rel, line, ask = (named[0] if named else None), None, rest
            if not rel:
                return self._mcp_say(chat, msg, text, "👩‍💻 Which file? Name it in your request, like **/code %s add a docstring to move() in drive.py**. "
                                                      "(**/code %s files** lists them.)" % (name, name))
        if not rel:
            return self._mcp_say(chat, msg, text, self._tests_text(tests) + "\n\nI couldn't tell which file the problem is in.")
        lines, total = codefolder.show(root, rel, 300)
        numbered, _ = codehelp.numbered("\n".join(lines))
        self._set("thinking")
        try:
            with self.bot.llm.smart():
                raw = self.bot.llm.chat([{"role": "system", "content": "You're editing a file in the student's project. Change only the lines needed. For each "
                                                                      "change: the line number, the whole new line, and why in one plain sentence. Name the language."},
                                         {"role": "user", "content": "%s\n\nFile %s%s:\n%s" % (ask, rel, (" (the problem is near line %d)" % line) if line else "", numbered)}],
                                        max_tokens=700, temperature=0.2, schema=codehelp.FIX_SCHEMA)
            data = json.loads(raw)
            new_lines, shown = codehelp.apply_fixes(lines, data, data.get("language", ""))
        except Exception as e:
            return self._mcp_say(chat, msg, text, "👩‍💻 The AI couldn't suggest a change (%s)." % str(e)[:100])
        if not new_lines:
            return self._mcp_say(chat, msg, text, ((self._tests_text(tests) + "\n\n") if tests else "") + "👩‍💻 " + shown)
        with open(codefolder.inside(root, rel), encoding="utf-8", errors="replace") as f:
            full = f.read().split("\n")
        new_text = "\n".join(new_lines + full[len(lines):])
        trial = codefolder.try_change(root, rel, new_text)
        verdict = ("\n\n🧪 **I tried it on a copy of the folder first:** " + ("✅ the tests pass with this change." if trial["ok"] else
                   "⚠️ the tests still fail with this change, so it may not be right." if trial["ok"] is False else "there are no tests to check it with.")) if trial else ""
        if trial and trial["ok"] is not None:
            shown = shown.replace(" (it wasn't run, so test it yourself)", "")
        chat["code_pending"] = {"folder": name, "file": rel, "new": new_text}
        return self._mcp_say(chat, msg, text, ((self._tests_text(tests) + "\n\n") if tests else "") + "👩‍💻 A change to **%s**:\n\n%s%s\n\nNothing is changed until you press ✅ Apply." % (
            rel, shown, verdict), choices=["✅ Apply", "Cancel"])

    @staticmethod
    def _tests_text(r):
        if r["ok"] is None:
            return "🧪 " + r["output"]
        return "🧪 `%s`: %s\n```text\n%s\n```" % (r["command"], "✅ **all passed**" if r["ok"] else "❌ **failing**", r["output"][-1500:])

    def _home_job(self, chat, msg):
        """🏠 "is the door locked?" (Python reads the smart home) · 📷 "what do you see?" (a camera photo, described by the vision
        model). Only for the Pi's owner, and only what the owner turned on in Settings → Smart home & camera."""
        home, text = getattr(self, "home", None), msg["you"]
        mine = bool(home and getattr(self, "pi_owner", None) and self.pi_owner(chat.get("owner")))
        if homecam.ASK_DOOR.search(text) and re.search(r"\b(?:my|our|the)\s+(?:front\s+|back\s+)?(?:door|alarm|lights?|house|home)\b|\bdid\s+i\b", text, re.I) \
                and not (mine and home.cfg.get("url") and home.cfg.get("status")):
            # 🙅 it can't see your home: say so, instead of letting the AI guess ("the door is open right now" was made up)
            return self._mcp_say(chat, msg, text, "🏠 I can't check that: I'm not connected to your home%s. I'd only be guessing, so please check it yourself%s." % (
                "" if mine else " for your account", " (or connect your Pi Smart Home in Settings → Smart home & camera)" if mine else ""))
        if not mine:
            return False
        c = home.cfg
        try:
            if c.get("url") and c.get("status") and homecam.ASK_DOOR.search(text):
                self._set("looking")
                return self._mcp_say(chat, msg, text, homecam.say_state(home.state(), text) + "\n\n🏠 *Read just now from your smart home (Pi AI can only look, not change anything).*", checked=True)
            jpg, where = None, None
            if c.get("url") and c.get("camera") and homecam.ASK_HOME_CAM.search(text):
                self._set("looking")
                jpg, where = home.camera_jpg(), "the smart home's camera"
            elif c.get("local_camera") and homecam.ASK_CAM.search(text):
                self._set("looking")
                jpg, where = homecam.snapshot(), "the Pi's camera"
            if not jpg:
                return False
        except Exception as e:
            return self._mcp_say(chat, msg, text, "🏠 I couldn't check: %s" % str(e)[:200])
        pid = self.files.add(chat.get("owner"), "camera.jpg", jpg, made=True)["id"] if self.files else None
        said = None
        if self.can_see():
            try:
                with self.bot.llm.smart():
                    said = self.bot.llm.chat([{"role": "user", "content": [
                        {"type": "text", "text": "Describe what you see in this camera picture in 2 short sentences. Only say what you can really see."},
                        {"type": "image_url", "image_url": {"url": small_picture(jpg, "image/jpeg")}}]}], max_tokens=120, temperature=0.2).strip()
            except Exception:
                said = None
        with self.lock:
            msg["fixed"] = msg["you"]
            msg["answers"].append({"q": text[:200], "a": ("📷 " + said if said else "📷 Here's what %s sees right now." % where) +
                                   "\n\n*From %s, just now. The picture is kept in your files; delete it there if you want.*" % where,
                                   "writing": False, "confidence": None, "graph": pid, "seconds": round(time.time() - msg["time"], 1), "tool": "camera"})
            self._save(chat)
        return True

    def _mcp_run(self, chat, msg, name, tool, args, text, question=None):
        self._set("looking")
        try:
            client, _ = self.mcp.get(name)
            r = client.call(tool, args)
        except Exception as e:
            return self._mcp_say(chat, msg, text, "🔌 **@%s → %s** didn't work: %s" % (name, tool, str(e)[:200]))
        head = "🔌 Used **@%s → %s**%s" % (name, tool, (" with `%s`" % json.dumps(args)[:200]) if args else "")
        if r["error"]:
            return self._mcp_say(chat, msg, text, head + ", and it said there was a problem:\n> " + r["text"][:600].replace("\n", "\n> "))
        answer = r["text"]
        if question and len(answer) > 0:
            try:                                                   # the tool's result, put into words for the question
                with self.bot.llm.smart():
                    answer = self.bot.llm.chat([{"role": "system", "content": "Answer the student's question using ONLY the tool result below. "
                                                                              "Keep its numbers exactly. If it doesn't answer the question, say so.\nTool result:\n" + r["text"][:3000]},
                                                {"role": "user", "content": question}], max_tokens=400, temperature=0.2).strip() or r["text"]
            except Exception:
                answer = r["text"]
        return self._mcp_say(chat, msg, text, answer + "\n\n" + head + "." + ("\n\n**What it sent back:**\n```text\n%s\n```" % r["text"][:1500] if answer != r["text"] else ""),
                             checked=True)

    def _mcp_say(self, chat, msg, q, a, choices=None, checked=False):
        with self.lock:
            msg["fixed"] = msg["you"]
            e = {"q": q[:200], "a": a, "writing": False, "confidence": "checked" if checked else None, "seconds": round(time.time() - msg["time"], 1), "tool": "mcp"}
            if choices:
                e["choices"] = choices
            msg["answers"].append(e)
            self._save(chat)
        return True

    def _robot_kit(self, chat, msg, kind, text):
        """🤖 A whole robot kit, designed by Python (robotkit.py): instructions, a spreadsheet, the 3D parts and the Arduino code."""
        self._set("designing the robot")
        owner = chat.get("owner")
        entry = {"q": text, "a": "", "writing": False, "confidence": None}
        try:
            files, rep = robotkit.build(kind, arduino.compile_sketch if arduino.available() else None)
            _, doc = makefiles.make("docx", rep["md"], "Build instructions")
            makefiles.verify("docx", doc)
            files["instructions.docx"] = doc
            names = list(files) + ["parts and steps.xlsx"]
            files["parts and steps.xlsx"] = robotkit.spreadsheet(kind, rep, names)
            makefiles.verify("xlsx", files["parts and steps.xlsx"])
            base = robotkit.KITS[kind]["name"]
            z = self.files.add(owner, base + ".zip", robotkit.zip_of(files), made=True)
            extra = []
            for name in ("instructions.docx", "parts and steps.xlsx", "robot/robot.ino", "robot.scad") + tuple("%s.stl" % p["part"] for p in rep["parts3d"]):
                f = self.files.add(owner, name.split("/")[-1], files[name], made=True)
                extra.append({"id": f["id"], "name": f["name"]})
            ch = next(p for p in rep["parts3d"] if p["part"] == "chassis")
            entry.update(a=robotkit.chat_text(kind, rep, asked_google=bool(re.search(r"\bgoogle\b", text, re.I))), confidence="checked", checked_by="python",
                         made={"id": z["id"], "name": z["name"], "kind": "zip", "size": z["size"]}, extra_files=extra,
                         made3d={"stl": next(e["id"] for e in extra if e["name"] == "chassis.stl"), "name": base + " chassis", "size": ch["size"],
                                 "triangles": ch["triangles"], "watertight": True, "warnings": [], "size_ok": False})
        except Exception as e:                                     # (a part that won't build is said, not hidden)
            entry["a"] = "🤖 I designed the robot, but couldn't finish its files: %s" % str(e)[:200]
        with self.lock:
            entry["seconds"] = round(time.time() - msg["time"], 1)
            msg["answers"].append(entry)
            chat["updated"] = time.time()
            self._save(chat)

    def _step_file(self, owner, stl, base):
        """📐 A STEP file of the model for CAD programs (feature 585), or None if CadQuery's OCP isn't installed."""
        try:
            step, _ = threed.to_step(stl, base)
            return self.files.add(owner, base + ".step", step, made=True)["id"]
        except Exception:
            return None

    def _arduino_check(self, entry, q):
        """🔧 An Arduino sketch it wrote is compiled for real. Errors get one go at fixing (compiled again); the note says what happened."""
        if not arduino.available():
            return
        sketches = [m.group(1) for m in re.finditer(r"```(?:cpp|c\+\+|arduino|ino|c)?\s*\n(.*?)```", entry.get("a") or "", re.S)
                    if re.search(r"\bvoid\s+setup\s*\(", m.group(1)) and re.search(r"\bvoid\s+loop\s*\(", m.group(1))][:1]
        if not sketches:
            return
        code = sketches[0]
        board = "mega" if re.search(r"\bmega\b", q, re.I) else "nano" if re.search(r"\bnano\b", q, re.I) else "uno"
        self._set("checking")
        try:
            r = arduino.compile_sketch(code, board)
            note = None
            if not r["ok"] and not r["missing"]:
                errs = "; ".join(("line %d: %s" % (e["line"], e["message"])) if e.get("line") else e["message"] for e in r["errors"][:5])
                with self.bot.llm.smart():
                    fixed = self.bot.llm.chat([{"role": "system", "content": "Fix this Arduino sketch so it compiles. Change as little as possible. "
                                                                          "Write only the corrected sketch in one ```cpp block."},
                                               {"role": "user", "content": "```cpp\n%s\n```\nThe compiler said: %s" % (code, errs)}], max_tokens=1200, temperature=0.2)
                m = re.search(r"```(?:cpp|c\+\+|arduino|ino|c)?\s*\n(.*?)```", fixed, re.S)
                r2 = arduino.compile_sketch(m.group(1), board) if m else None
                if r2 and r2["ok"]:
                    with self.lock:
                        entry["a"] = entry["a"].replace(code, m.group(1), 1)
                    r, note = r2, "the first version didn't compile (%s), so it was fixed and compiled again before you saw it" % errs[:150]
            if r["ok"]:
                line = "🔧 **Arduino code checked:** it compiles for the %s (%d bytes of %d%s)." % (r["board"], r["flash"], r["flash_max"], "; " + note if note else "")
                if self.files:
                    f = self.files.add(self.busy_owner, "sketch.%s.hex" % board, r["hex"], made=True)
                    entry.setdefault("extra_files", []).append({"id": f["id"], "name": f["name"]})
                    line += " The compiled **.hex** is below."
            elif r["missing"]:
                line = "🔧 **Arduino code:** it needs the %s library, which isn't installed on the Pi, so I couldn't compile it." % ", ".join(r["missing"])
            else:
                line = "🔧 **Arduino code checked:** ⚠️ the compiler found: " + "; ".join(
                    ("line %d: %s" % (e["line"], e["message"])) if e.get("line") else e["message"] for e in r["errors"][:4])
            with self.lock:
                entry["a"] = entry["a"].rstrip() + "\n\n" + line
                entry["code_ran"] = True
        except Exception as e:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Arduino check didn't work:", repr(e)[:200], flush=True)

    def _run_code_check(self, entry, q):
        """🧪 Feature 71: Python it wrote is run in the sandbox. It works: the real output goes under it. It fails: the AI gets one
        go at fixing it (the fix is run too). Code for hardware (machine, RPi.GPIO…) or that asks for typing isn't run."""
        import sandbox
        self._arduino_check(entry, q)
        blocks = sandbox.python_blocks(entry["a"])[:2]
        if not blocks:
            return
        if self.ask_code.get(self.busy_owner):                   # ✋ "ask before running code" is on (feature 653)
            with self.lock:
                entry["a"] = entry["a"].rstrip() + "\n\n✋ I didn't run this code, because you asked me to ask first. Press ▶ Run to try it."
            return
        self._set("checking")
        notes = []
        for code in blocks:
            if sandbox.needs_input(code):
                continue
            r = sandbox.run(code)
            if r["blocked"]:
                continue                                       # (robot code: it needs the real hardware)
            if not r["ok"]:
                first = r["error"]
                try:
                    with self.bot.llm.smart():
                        fixed = self.bot.llm.chat([{"role": "system", "content": "Fix this Python code so it runs. Change as little as possible. "
                                                                              "Write only the corrected code in one ```python block."},
                                                   {"role": "user", "content": "```python\n%s\n```\nIt gave this error: %s" % (code, first)}],
                                                  max_tokens=900, temperature=0.2)
                    new = (sandbox.python_blocks(fixed) or [""])[0]
                except Exception:
                    new = ""
                r2 = sandbox.run(new) if new.strip() else None
                if r2 and r2["ok"]:
                    with self.lock:
                        entry["a"] = entry["a"].replace(code, new.rstrip("\n") + "\n", 1)
                    notes.append("🧪 **Code checked:** the first version gave `%s`, so it was fixed and run again before you saw it. It printed:\n```text\n%s\n```"
                                 % (first[:150], (r2["output"].rstrip() or "(nothing)")[:1500]))
                else:
                    notes.append("🧪 **Code checked:** ⚠️ I ran it in the sandbox and it gave an error: `%s`. Fix that before using it." % first[:200])
            else:
                notes.append("🧪 **Code checked:** I ran it in the Pi's sandbox. It printed:\n```text\n%s\n```" % ((r["output"].rstrip() or "(nothing)")[:1500]))
        if notes:
            with self.lock:
                entry["a"] = entry["a"].rstrip() + "\n\n" + "\n\n".join(notes)
                entry["code_ran"] = True

    def _diagram_files(self, owner, text):
        """🔀 Mermaid text → (picture id, extra files, kind, problems), or None."""
        got = diagrams.render(text)
        if not got or not self.files:
            return None
        png, kind, extra, bad = got
        gid = self.files.add(owner, "diagram.png", png, made=True)["id"]
        files_ = [self.files.add(owner, "diagram.mmd", text.encode(), made=True)]
        files_ += [self.files.add(owner, n, b, made=True) for n, b in extra.items()]
        return gid, [{"id": f["id"], "name": f["name"]} for f in files_], kind, bad

    def _mermaid_check(self, entry, owner):
        """🔀 An answer with a ```mermaid block gets the picture drawn under it."""
        m = diagrams.BLOCK.search(entry.get("a") or "")
        if not m:
            return
        got = self._diagram_files(owner, m.group(1))
        with self.lock:
            if got:
                entry["graph"], entry["extra_files"] = got[0], got[1]
                entry["a"] += "\n\n🔀 Python drew this %s from the Mermaid code above.%s" % (got[2], ("\n⚠️ It couldn't read %d line%s: %s" % (
                    len(got[3]), "" if len(got[3]) == 1 else "s", "; ".join("`%s`" % b for b in got[3][:3]))) if got[3] else "")
            else:
                entry["a"] += "\n\n⚠️ Python couldn't draw that Mermaid code (it may not be a flowchart, sequence diagram, timeline or mind map)."

    def _code_job(self, chat, msg):
        ask = msg["you"]
        mm = diagrams.BLOCK.search(ask)
        mtext = mm.group(1) if mm else (ask.split("\n", 1)[1] if "\n" in ask and diagrams.kind_of(ask.split("\n", 1)[1]) else ask if diagrams.kind_of(ask) else None)
        if mtext:                                              # 🔀 Mermaid you pasted: drawn by Python
            got = self._diagram_files(chat.get("owner"), mtext)
            if got:
                with self.lock:
                    msg["fixed"] = ask
                    msg["answers"].append({"q": ask, "writing": False, "confidence": "checked", "checked": "exact", "checked_by": "python",
                                           "graph": got[0], "extra_files": got[1], "seconds": round(time.time() - msg["time"], 1),
                                           "a": "🔀 Your %s, drawn by Python. The Mermaid file (.mmd)%s is below too.%s" % (
                                               got[2], " and a Graphviz file (.dot)" if len(got[1]) > 1 else "",
                                               ("\n\n⚠️ It couldn't read %d line%s, so they aren't in the picture: %s" % (len(got[3]), "" if len(got[3]) == 1 else "s",
                                                "; ".join("`%s`" % b for b in got[3][:4]))) if got[3] else "")})
                    self._save(chat)
                return True
        for job in (moretools.run_python, moretools.format_code):   # 🧪 run or 🧹 format: exact, on your text as typed
            r = job(ask)
            if r:
                with self.lock:
                    msg["fixed"] = ask
                    msg["answers"].append({"q": ask, "a": r["text"], "writing": False, "confidence": None, "checked": "exact",
                                           "checked_by": "python", "tool": r["kind"], "seconds": round(time.time() - msg["time"], 1)})
                    self._save(chat)
                return True
        code = codehelp.find_code(ask)
        name = "your code"
        if not code and self.files:                           # or an attached code file (long pastes become files too)
            for f in msg.get("files") or []:
                if f["name"].lower().endswith(codehelp.CODE_FILES):
                    raw = self.files.raw(chat.get("owner"), f["id"])
                    if raw:
                        code, name = raw.decode("utf-8", "replace").replace("\r\n", "\n").strip("\n"), f["name"]
                        break
        request = re.sub(r"```.*?```", " ", ask, flags=re.S).split("\n")[0]
        fix = codehelp.FIX.search(request)
        ino = code and re.search(r"\bvoid\s+setup\s*\(", code) and re.search(r"\bvoid\s+loop\s*\(", code)
        compiled = None
        if ino and arduino.available() and (fix or ARDUINO_ASK.search(request)):
            # 🔧 features 262 and 587: the real Arduino compiler checks it (and makes the .hex file to upload)
            self._set("checking")
            board = "mega" if re.search(r"\bmega\b", ask, re.I) else "nano" if re.search(r"\bnano\b", ask, re.I) else "uno"
            try:
                compiled = arduino.compile_sketch(code, board)
            except Exception as e:
                compiled = None
                print(time.strftime("%Y-%m-%d %H:%M:%S"), "Arduino check didn't work:", repr(e)[:200], flush=True)
            if compiled and (compiled["ok"] or not fix):
                extra = []
                if compiled["ok"] and self.files:
                    f = self.files.add(chat.get("owner"), re.sub(r"\.\w+$", "", name if name != "your code" else "sketch") + ".%s.hex" % board, compiled["hex"], made=True)
                    extra = [{"id": f["id"], "name": f["name"]}]
                text = arduino.explain(compiled) + (
                    "\n\n" + arduino.upload_help(board, extra[0]["name"]) if extra else
                    "\n\nAsk me to **fix it** and I'll correct those lines." if not compiled["ok"] else "")
                with self.lock:
                    msg["fixed"] = ask
                    msg["answers"].append({"q": request[:200], "a": text, "writing": False, "confidence": "checked" if compiled["ok"] else None,
                                           "checked": "exact", "checked_by": "the Arduino compiler", "extra_files": extra,
                                           "seconds": round(time.time() - msg["time"], 1)})
                    self._save(chat)
                return True
        if not code or not (fix or codehelp.EXPLAIN.search(request)):
            return False
        text_, lines = codehelp.numbered(code)
        msg["fixed"] = ask
        self._set("reading")
        try:
            with self.bot.llm.smart():
                if fix:
                    bad = None if ino else codehelp.syntax_problem(code)   # Python's own parser finds syntax errors exactly
                    hint = ("\nPython itself found a syntax error on line %d: %s. Fix that line too." % bad) if bad else ""
                    if compiled and not compiled["ok"]:          # (and the Arduino compiler's errors, for a sketch)
                        hint = "\nThe Arduino compiler found these errors (fix them): " + "; ".join(
                            ("line %d: %s" % (e["line"], e["message"])) if e.get("line") else e["message"] for e in compiled["errors"][:6])
                    raw = self.bot.llm.chat([{"role": "system", "content": (
                        "Find the real bugs in the student's numbered code and fix them. For each fix: the line number, the whole new "
                        "line of code (without the number), and why in one plain sentence. Only fix real mistakes; if there are none, "
                        "give no fixes. Also name the language." + hint)}, {"role": "user", "content": request + "\n\n" + text_}],
                        max_tokens=700, temperature=0.2, schema=codehelp.FIX_SCHEMA)
                    data = json.loads(raw)
                    _, answer = codehelp.apply_fixes(lines, data, data.get("language", ""))
                    if bad:
                        answer = "🐍 *Python's own check found a syntax error on line %d: %s.*\n\n" % bad + answer
                    if compiled and not compiled["ok"]:
                        answer = "🔧 *The Arduino compiler found:* " + "; ".join(("line %d: %s" % (e["line"], e["message"])) if e.get("line") else e["message"]
                                                                              for e in compiled["errors"][:4]) + "\n\n" + answer
                else:
                    raw = self.bot.llm.chat([{"role": "system", "content": (
                        "Explain the student's numbered code line by line, simply, for a beginner. Name the language, give a one-"
                        "sentence overview, then for EVERY numbered line: its number, the code on that line copied exactly, and what "
                        "that one line does in one short sentence.")}, {"role": "user", "content": text_}], max_tokens=1200, temperature=0.2, schema=codehelp.EXPLAIN_SCHEMA)
                    answer = codehelp.explain_table(lines, json.loads(raw))
        except Exception as e:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Code help didn't work:", repr(e)[:200], flush=True)
            return False                                      # (the normal answer path takes over)
        if len(code.split("\n")) > codehelp.MAX_LINES:
            answer += "\n\n*Only the first %d lines of %s were read (a small AI on a Pi can't take more at once).*" % (codehelp.MAX_LINES, name)
        with self.lock:
            msg["answers"].append({"q": request[:200], "a": answer, "writing": False, "confidence": None, "model": self.bot.llm.used(),
                                   "smart": True, "seconds": round(time.time() - msg["time"], 1)})
            self._save(chat)
        return True

    # ------------------------------------------------------------ ⏰ scheduled tasks (feature 662)
    def _scheduler(self):
        while True:
            time.sleep(20)
            try:
                self._run_due()
            except Exception as e:                            # (one bad task mustn't stop the others)
                print(time.strftime("%Y-%m-%d %H:%M:%S"), "Scheduled task problem:", repr(e)[:200], flush=True)

    def _run_due(self, now=None):
        now = now or time.time()
        lt, today = time.localtime(now), time.strftime("%Y-%m-%d", time.localtime(now))
        hm = time.strftime("%H:%M", lt)
        due = []
        with self.lock:
            for owner, st in list(self.skills.items()):
                if owner not in self.keys:                    # (signed out: their chats are locked, so it can't write one)
                    continue
                for sc in st.get("schedules", []):
                    if sc.get("last") == today or hm < sc["time"]:
                        continue
                    r = sc["repeat"]
                    if (r == "once" and sc.get("date") != today) or (r == "weekdays" and lt.tm_wday > 4) or \
                            (r.startswith("weekly:") and lt.tm_wday != int(r.split(":")[1])):
                        continue
                    late = (lt.tm_hour * 60 + lt.tm_min) - (int(sc["time"][:2]) * 60 + int(sc["time"][3:]))
                    if late > 180:                            # more than 3 hours late (the Pi was off): skip today's, honestly
                        sc["last"], sc["missed"] = today, sc.get("missed", 0) + 1
                        self._save_skills(owner)
                        continue
                    due.append((owner, sc, late))
        for owner, sc, late in due:
            if self.busy:                                     # answering someone: try again in 20 seconds
                return
            note = (" (ran %d minutes late: the Pi was busy or off)" % late) if late > 10 else ""
            if sc.get("remind"):                              # a reminder needs no AI: just show it
                with self.lock:
                    c = self._new(owner)
                    c["title"], c["titled"], c["sched_unseen"] = "⏰ " + sc["task"][:50], True, True
                    c["messages"].append({"you": "⏰ Reminder (%s)" % assist.describe_schedule(sc), "fixed": "⏰ Reminder", "error": None,
                                          "time": time.time(), "answers": [{"q": "reminder", "a": "⏰ **Reminder:** %s%s" % (sc["task"], note),
                                                                           "writing": False, "skill_made": True}]})
                    self._save(c)
            else:
                cid = self.send(owner, sc["task"], suggest=False, compare=False, fix=False)
                if not cid:
                    return
                with self.lock:
                    c = self.chats.get(cid)
                    if c:
                        c["title"], c["titled"], c["sched_unseen"] = "⏰ " + sc["task"][:50], True, True
                        if note:
                            c["messages"][-1]["sched_note"] = note
            with self.lock:
                sc["last"] = today
                st = self.skills.get(owner, {})
                if sc["repeat"] == "once":
                    st["schedules"] = [x for x in st.get("schedules", []) if x["id"] != sc["id"]]
                self._save_skills(owner)

    # ------------------------------------------------------------ ✍️ your own writing styles (feature 633)
    def _style_note(self, owner, style):
        if str(style).startswith("my:"):
            st = next((x for x in self.skills.get(owner, {}).get("styles", []) if x["id"] == style[3:]), None)
            return ("\nStyle: write like this (the student's own style \"%s\"):\n%s" % (st["name"], st["instructions"])) if st else ""
        return STYLES.get(style, "")

    def style_action(self, owner, action, arg=None):
        arg = arg if isinstance(arg, dict) else {}
        if action == "make":
            name = " ".join(str(arg.get("name", "")).split())[:30]
            sample = str(arg.get("sample", "")).strip()[:4000]
            if not name:
                raise ValueError("Give the style a name, like: My blog voice")
            if len(re.findall(r"[A-Za-z]+", sample)) < 40:
                raise ValueError("Paste a longer sample (at least 40 words), so there's enough to learn the style from.")
            if self.busy:
                raise RuntimeError("Wait until it finishes answering.")
            ok, why = self.bot.llm.check()
            if not ok:
                raise RuntimeError("The AI model isn't running: %s" % why)
            self.bot.hold_until = time.time() + 60
            with self.bot.llm.smart():
                out = self.bot.llm.chat([{"role": "system", "content": studytools.STYLE_PROMPT}, {"role": "user", "content": "The sample:\n" + sample}],
                                        max_tokens=220, temperature=0.3)
            lines = [re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", l).strip() for l in out.splitlines()]
            lines = [l for l in lines if 8 <= len(l) <= 200][:5]
            if not lines:
                raise RuntimeError("It couldn't describe the style this time. Try again.")
            item = {"id": secrets.token_hex(4), "name": name, "instructions": "\n".join("- " + l for l in lines + studytools.style_stats(sample))}
            with self.lock:
                st = self.skills.setdefault(owner, {"items": [], "off": []})
                items = st.setdefault("styles", [])
                if len(items) >= 10:
                    raise ValueError("You have 10 styles, the most you can have. Delete one first.")
                items.append(item)
                self._save_skills(owner)
        elif action == "delete":
            with self.lock:
                st = self.skills.setdefault(owner, {"items": [], "off": []})
                st["styles"] = [x for x in st.get("styles", []) if x["id"] != arg.get("id")]
                self._save_skills(owner)
        with self.lock:
            return self.skills.get(owner, {}).get("styles", [])

    def schedule_action(self, owner, action, sid=None):
        with self.lock:
            st = self.skills.setdefault(owner, {"items": [], "off": []})
            if action == "delete":
                st["schedules"] = [x for x in st.get("schedules", []) if x["id"] != sid]
                self._save_skills(owner)
            return [dict(x, when=assist.describe_schedule(x)) for x in st.get("schedules", [])]

    # ------------------------------------------------------------ 🤖 agent mode: run a plan step by step
    def _run_plan(self, chat, msg, q):
        plan = None
        with self.lock:
            for m in reversed(chat["messages"]):
                for a in m["answers"]:
                    if (a.get("agent") or {}).get("state") == "planned":
                        plan = a
                        break
                if plan:
                    break
            if not plan:
                msg["answers"].append({"q": q, "a": "There's no plan to run. Start one with /agent and the job, like: /agent make slides about Mars",
                                       "writing": False, "skill_made": True})
                self._save(chat)
                return
            plan["agent"]["state"] = "started"
            job = plan["agent"]["job"]
            steps = [dict(st, status="todo") for st in plan["agent"]["steps"]]
            entry = {"q": "▶ " + job, "a": "", "writing": True, "agent_run": True, "skill_made": True, "sources": []}
            msg["answers"].append(entry)
        t0 = time.time()
        sources, written, results = [], "", []

        def show(extra=""):
            with self.lock:
                entry["a"] = "🤖 **Working on:** %s\n\n%s%s" % (job, agentlib.show(steps), extra)
        thoughts = []                                         # 💭 the one-line thoughts between steps (feature 618)
        for k, st in enumerate(steps):
            if self.stop_asked:
                st["status"], st["note"] = "fail", "stopped"
                break
            st["status"] = "run"
            show()
            self._set("step %d of %d" % (k + 1, len(steps)))
            try:
                if st["tool"] == "RESEARCH":
                    found = research.gather(st["what"], lambda t: None)
                    if not found:                            # ✅ checked: nothing found? try again with just the main words
                        found = research.gather(" ".join(lookup.topics(st["what"]) or st["what"].split()[:4]) if hasattr(lookup, "topics") else st["what"], lambda t: None)
                    if not found:
                        raise ValueError("no articles found")
                    for f in found:
                        if all(f["title"] != x["title"] for x in sources):
                            sources.append(dict(f, n=len(sources) + 1))
                    st["note"] = "%d article%s" % (len(found), "" if len(found) == 1 else "s")
                elif st["tool"] == "MATH":
                    r = tools.find(st["what"]) or (lambda p: {"text": describe(*p)} if p else None)(mathengine.find_problem(st["what"]))
                    if not r:
                        raise ValueError("Python couldn't work that out")
                    results.append(r["text"])
                    st["note"] = r["text"][:60]
                elif st["tool"] == "WRITE":
                    facts = "\n".join("[%d] %s: %s" % (x["n"], x["title"], x["text"]) for x in sources)
                    system = ("You're doing one step of a bigger job for a student. The job: %s. This step: write %s. Use Markdown: a # title, "
                              "## headings, short paragraphs and lists.%s%s%s" % (
                                  job, st["what"],
                                  ("\nUse ONLY these facts, and put the source number like [2] after facts from them:\n" + facts) if facts else "",
                                  ("\nExact results Python worked out (use them as they are): " + "; ".join(results)) if results else "",
                                  ("\nWhat was written in an earlier step (build on it, don't repeat it):\n" + written[:1500]) if written else "")) + (
                                  ("\nYour notes from the steps so far: " + " ".join(thoughts[-3:])) if thoughts else "")
                    why, tries = "", 0
                    for tries in (1, 2):                     # ✅ step checker (feature 241): checked before the next step, one retry
                        with self.bot.llm.smart():
                            out = self.bot.llm.chat([{"role": "system", "content": system + (("\nYour last try had a problem: %s. Fix that." % why) if why else "")},
                                                     {"role": "user", "content": st["what"]}], max_tokens=900, temperature=0.4 if tries == 1 else 0.2)
                        good, why = agentlib.check_write(out, sources, results)
                        if good:
                            break
                    written = (written + "\n\n" + out.strip()).strip() if written else out.strip()
                    st["note"] = "%d words, %s" % (len(out.split()), "checked ✓" if good else "⚠️ " + why)
                    if not good:
                        st["status"] = "fail"
                        continue
                elif st["tool"] == "FILE":
                    kind = agentlib.file_kind(st["what"] + " " + job)
                    if not kind or not written:
                        raise ValueError("nothing to put in a file" if not written else "it didn't know which kind of file")
                    body = written if written.lstrip().startswith("# ") else "# %s\n\n%s" % (agentlib.title_of(job), written)
                    name, data = makefiles.make(kind, body, agentlib.title_of(job))
                    makefiles.verify(kind, data)
                    info = self.files.add(chat.get("owner"), name, data, made=True)
                    with self.lock:
                        entry["made"] = {"id": info["id"], "name": info["name"], "kind": kind, "size": info["size"]}
                    st["note"] = name
                st["status"] = "done"
                if k < len(steps) - 1 and st["tool"] in ("RESEARCH", "MATH", "WRITE") and not self.stop_asked:
                    # 💭 feature 618: a one-line thought between steps (what this result means for the next one), shown in the plan
                    # and given to the next step
                    got_ = (", ".join(x["title"] for x in sources[-3:]) if st["tool"] == "RESEARCH" else results[-1] if st["tool"] == "MATH" and results
                            else written[-600:])
                    try:
                        thought = self.bot.llm.chat([{"role": "system", "content": "You're working through a plan for a student. In ONE short sentence "
                                                                                  "(under 25 words), say what the result of this step means for the next step."},
                                                     {"role": "user", "content": "Job: %s\nThis step: %s %s\nResult: %s\nNext step: %s %s" % (
                                                         job, st["tool"], st["what"], got_[:600], steps[k + 1]["tool"], steps[k + 1]["what"])}],
                                                    max_tokens=60, temperature=0.2).strip().split("\n")[0][:200]
                    except Exception:
                        thought = ""
                    if thought:
                        st["thought"] = thought
                        thoughts.append(thought)
            except Exception as e:
                st["status"], st["note"] = "fail", str(e)[:80]
        ok = all(st["status"] == "done" for st in steps)
        result = ("\n\n---\n\n" + written) if written else ""
        if results and not written:
            result = "\n\n" + "\n".join("- " + r for r in results)
        show(("\n\n%s Done in %d seconds.%s" % ("✅" if ok else "⚠️", time.time() - t0, "" if ok else " Some steps had problems (⚠️).")) + result)
        with self.lock:
            entry["writing"] = False
            entry["sources"] = [{"title": x["title"], "url": x["url"]} for x in sources]
            entry["research"] = bool(sources)
            entry["seconds"] = round(time.time() - t0, 1)
            plan["agent"]["state"] = "done"
            chat["updated"] = time.time()
            self._save(chat)

    # ------------------------------------------------------------ connectors (your other projects)
    def connector_action(self, owner, action, arg=None):
        """The Connectors card: list, or set one's address and permission (ask / always / off)."""
        arg = arg if isinstance(arg, dict) else {}
        with self.lock:
            st = self.connectors.setdefault(owner, {})
            if action == "set" and arg.get("id") in connlib.CONNECTORS:
                one = st.setdefault(arg["id"], {})
                if "perm" in arg and arg["perm"] in ("ask", "always", "off"):
                    one["perm"] = arg["perm"]
                if "url" in arg:
                    url = str(arg["url"]).strip()[:200]
                    if url and not re.match(r"^https?://[\w.-]+(?::\d{1,5})?/?$", url):
                        raise ValueError("The address should look like http://192.168.1.50 or http://127.0.0.1:8080")
                    one["url"] = url.rstrip("/")
                key = self.keys.get(owner)
                if key and not owner.startswith("guest-"):
                    folder = os.path.join(self.folder, owner)
                    os.makedirs(folder, exist_ok=True)
                    path = os.path.join(folder, "connectors.mem")
                    with open(path + ".tmp", "w") as f:
                        json.dump({"v": 1, "blob": seal(key, st, "connectors")}, f)
                    os.replace(path + ".tmp", path)
            return {"connectors": connlib.listing(st)}

    # ------------------------------------------------------------ projects (like Claude Projects)
    def _save_projects(self, owner):
        key = self.keys.get(owner)
        if not key or owner.startswith("guest-"):
            return
        folder = os.path.join(self.folder, owner)
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "projects.mem")
        with open(path + ".tmp", "w") as f:
            json.dump({"v": 1, "blob": seal(key, self.projects.get(owner, {}), "projects")}, f)
        os.replace(path + ".tmp", path)

    def project_list(self, owner):
        with self.lock:
            ps = self.projects.setdefault(owner, {})
            counts = {}
            for c in self.chats.values():
                if c.get("owner") == owner and c.get("project"):
                    counts[c["project"]] = counts.get(c["project"], 0) + 1
            return sorted(({"id": pid, "chats": counts.get(pid, 0), **json.loads(json.dumps(p))} for pid, p in ps.items()), key=lambda p: -p["time"])

    def project_save(self, owner, pid=None, name=None, instructions=None, files=None, style=None):
        with self.lock:
            ps = self.projects.setdefault(owner, {})
            if pid and pid not in ps:
                raise ValueError("That project doesn't exist.")
            if not pid:
                if len(ps) >= 50:
                    raise ValueError("You have too many projects. Delete one first.")
                pid = secrets.token_hex(6)
                ps[pid] = {"name": "New project", "instructions": "", "files": [], "time": time.time()}
            p = ps[pid]
            if name is not None:
                p["name"] = " ".join(str(name).split())[:60] or p["name"]
            if instructions is not None:
                p["instructions"] = str(instructions).strip()[:2000]
            if files is not None:
                p["files"] = [str(f) for f in files][:20]
            if style is not None:                            # 🎨 a style for every chat in this project (feature 634)
                p["style"] = str(style) if str(style) in STYLES or re.fullmatch(r"my:\w{1,16}", str(style)) else "normal"
            p["time"] = time.time()
            self._save_projects(owner)
            return dict(p, id=pid)

    def project_delete(self, owner, pid):
        """Deletes the project; its chats stay, just no longer in a project."""
        with self.lock:
            if not self.projects.get(owner, {}).pop(pid, None):
                return False
            for c in self.chats.values():
                if c.get("owner") == owner and c.get("project") == pid:
                    c.pop("project", None)
                    self._save(c)
            self._save_projects(owner)
            return True

    def _project(self, owner, pid):
        """A private project, or (an id starting with "s:") a family project this account is in (feature 677)."""
        if str(pid or "").startswith("s:"):
            return self.shared.get(owner, pid[2:]) if getattr(self, "shared", None) else None
        return self.projects.get(owner, {}).get(pid or "")

    def project_note(self, owner, chat):
        p = self._project(owner, chat.get("project"))
        if not p:
            return "", None
        note = '\nThis chat is in the student\'s %sproject "%s".' % ("family " if p.get("members") else "", p["name"])
        if p.get("instructions"):
            note += " The project's instructions (follow them): %s" % p["instructions"]
        if p.get("notes"):
            note += "\nThe project's shared notes: %s" % p["notes"][:1500]
        return note, p

    def _msg_style(self, chat, msg):
        """The style for this message: the one picked in the chat, or else its project's style (feature 634)."""
        st = msg.get("style", "normal")
        if st in ("", "normal") and chat.get("project"):
            st = (self._project(chat.get("owner"), chat["project"]) or {}).get("style") or "normal"
        return self._style_note(chat.get("owner"), st)

    DEFINE = re.compile(r"^\s*(?:what\s+does\s+(?:the\s+word\s+)?[\"'“]?([A-Za-z-]{2,30})[\"'”]?\s+mean|what\s+is\s+the\s+(?:meaning|definition)\s+of\s+(?:the\s+word\s+)?[\"'“]?([A-Za-z-]{2,30})[\"'”]?|define\s+[\"'“]?([A-Za-z-]{2,30})[\"'”]?|(?:the\s+)?(?:meaning|definition)\s+of\s+(?:the\s+word\s+)?[\"'“]?([A-Za-z-]{2,30})[\"'”]?)\s*\??\s*$", re.I)
    SPELL = re.compile(r"^\s*(?:how\s+(?:do\s+you|do\s+i|to)\s+spell|is\s+it\s+spelled|spell(?:ing\s+of)?)\s+[\"'“]?([A-Za-z-]{2,30})[\"'”]?\s*\??\s*$", re.I)
    TRANSLATE = re.compile(r"\b(?:what\s+is|what's|how\s+do\s+(?:you|i)\s+say|translate)\s+(?:the\s+word\s+)?[\"'“]?([A-Za-z][A-Za-z ]{1,24}?)[\"'”]?\s+in(?:to)?\s+(%s)\b" % "|".join(opensrc.LANG_CODES), re.I)
    PHOTO = re.compile(r"^\s*(?:show\s+me|find(?:\s+me)?|i\s+want\s+to\s+see)\s+(?:a\s+|an\s+|some\s+)?(?:real\s+)?(?:photos?|pictures?|images?)\s+of\s+(.{2,60}?)\s*[.!?]?\s*$", re.I)
    BOOK = re.compile(r"^\s*(?:who\s+wrote|(?:tell\s+me\s+about|info\s+(?:on|about))\s+the\s+book|book\s+info\s+(?:for|on|about)?)\s+[\"'“]?(.{2,80}?)[\"'”]?\s*\??\s*$", re.I)

    def _sources_job(self, chat, msg, q):
        """📖 Words from Wiktionary (77, 298), 🖼️ real photos from Wikimedia Commons (309), 📕 books from Open Library (310).
        Answered straight from the source (no AI rewriting), with a link."""
        def say(a, **kw):
            with self.lock:
                msg["answers"].append(dict({"q": q, "a": a, "writing": False, "confidence": "checked", "checked": "facts", "checked_by": "source",
                                            "seconds": round(time.time() - msg["time"], 1)}, **kw))
                self._save(chat)
            return True
        m = self.DEFINE.match(q) or self.SPELL.match(q)
        word = m and next((g for g in m.groups() if g), None)
        if word and len(word) > 1:
            self._set("looking")
            try:
                defs = opensrc.define(word.lower())
            except Exception:
                return False                                  # (offline: the AI answers as usual)
            url = "https://en.wiktionary.org/wiki/" + urllib.parse.quote(word.lower())
            if not defs:
                return say("📖 Wiktionary has no English entry for **%s**. Check the spelling: it may be spelled differently, or be a name." % word,
                           confidence="unsure", checked=None, sources=[{"title": "Wiktionary", "url": url}])
            if self.SPELL.match(q):
                return say("📖 **%s** is spelled **%s** (%s), and Wiktionary has it as a real word: *%s*" % (word.lower(), "-".join(word.upper()), "%d letters" % len(word),
                           defs[0]["meanings"][0][:160]), sources=[{"title": "Wiktionary: " + word.lower(), "url": url}])
            return say("📖 **%s**\n\n%s\n\nFrom Wiktionary, the free dictionary." % (word.lower(), "\n".join(
                "- *%s*: %s" % (d["pos"].lower(), "; ".join(d["meanings"][:2])) for d in defs[:3])), sources=[{"title": "Wiktionary: " + word.lower(), "url": url}])
        m = self.PHOTO.match(q)
        if m and self.files and not re.search(r"\b(?:draw|make|create|paint|generate)\b", q, re.I):
            self._set("looking")
            try:
                pics = opensrc.commons(m.group(1), 3)
                got = []
                for p_ in pics:
                    data = opensrc._http_bytes(p_["thumb"])
                    info = self.files.add(chat.get("owner"), re.sub(r"[^\w -]", "", p_["title"])[:40] + ".jpg", data, made=True)
                    got.append(dict(p_, id=info["id"]))
            except Exception:
                return False
            if not got:
                return say("🖼️ Wikimedia Commons had no free photos of **%s**." % m.group(1), confidence="unsure", checked=None)
            return say("🖼️ **Real photos of %s**, from Wikimedia Commons (free to use if you credit them):" % m.group(1),
                       photos=[{"id": g["id"], "title": g["title"], "artist": g["artist"], "license": g["license"], "page": g["page"]} for g in got],
                       sources=[{"title": "Commons: " + g["title"], "url": g["page"]} for g in got])
        m = opensrc.CURRENCY_Q.search(q) or opensrc.DOLLAR_Q.search(q)      # 💱 currency (feature 264)
        if m and re.search(r"\d", q):
            g = m.groups()
            amount, frm, to = (float(g[0].replace(",", "")), opensrc.CURRENCIES[g[1].lower()], opensrc.CURRENCIES[g[2].lower()]) if len(g) == 3 else \
                              (float(g[0].replace(",", "")), "USD", opensrc.CURRENCIES[g[1].lower()])
            if frm != to:
                self._set("looking")
                try:
                    r = opensrc.currency(amount, frm, to)
                except ValueError:
                    return say("💱 The European Central Bank doesn't publish a rate between %s and %s, so I can't convert it exactly." % (
                        opensrc.NAMES.get(frm, frm), opensrc.NAMES.get(to, to)), confidence="unsure", checked=None)
                except Exception:
                    return say("💱 I couldn't get today's exchange rate (the Pi may be offline), and rates change every day, so I won't guess.",
                               confidence="unsure", checked=None)
                return say("💱 **%s %s ≈ %s %s**\n\nRate: 1 %s = %.4f %s, from the European Central Bank, dated **%s**. Rates change every working day, "
                           "and banks and shops add their own fees, so the amount you'd really get is a bit less." % (
                               "{:,.2f}".format(amount).rstrip("0").rstrip("."), opensrc.NAMES.get(frm, frm), "{:,.2f}".format(r["result"]), opensrc.NAMES.get(to, to),
                               frm, r["rate"], to, r["date"]), sources=[{"title": "European Central Bank rates (Frankfurter)", "url": "https://www.frankfurter.app/"}])
        if re.search(r"\b(?:nasa|astronomy)\s+(?:picture|photo|image)\s+of\s+the\s+day\b|\bapod\b", q, re.I) and self.files:   # 🚀 (311)
            self._set("looking")
            try:
                ap = opensrc.apod()
                pic = self.files.add(chat.get("owner"), "nasa-apod.jpg", opensrc._http_bytes(ap["image"]), made=True)["id"] if ap.get("image") else None
            except Exception:
                return False
            return say("🚀 **%s** (%s)\n\n%s\n\nCredit: %s. From NASA's Astronomy Picture of the Day." % (ap["title"], ap["date"], ap["text"][:900], ap["credit"]),
                       graph=pic, sources=[{"title": "NASA APOD", "url": "https://apod.nasa.gov/apod/astropix.html"}])
        if re.search(r"\b(?:who\s+is|who's|how\s+many\s+people\s+are|how\s+many\s+astronauts\s+are)\s+(?:in|on)\s+(?:space|the\s+(?:iss|space\s+station))\b", q, re.I):
            self._set("looking")
            try:
                sp = opensrc.in_space()
            except Exception:
                return say("🚀 I couldn't check who's in space right now (the Pi may be offline), and it changes, so I won't guess.", confidence="unsure", checked=None)
            crafts = {}
            for name, craft in sp["people"]:
                crafts.setdefault(craft, []).append(name)
            return say("🚀 **%d people are in space right now:**\n\n%s\n\nFrom Open Notify (it updates when crews change)." % (
                sp["number"], "\n".join("- **%s:** %s" % (c, ", ".join(n)) for c, n in crafts.items())),
                       sources=[{"title": "Open Notify: people in space", "url": "http://open-notify.org/Open-Notify-API/People-In-Space/"}])
        m = re.search(r"^\s*(?:show\s+(?:me\s+)?(.{2,60}?)\s+on\s+a\s+map|(?:a\s+)?map\s+of\s+(.{2,60}?)|where\s+is\s+(.{2,60}?)\s+on\s+(?:a|the)\s+map)\s*[?.!]?\s*$", q, re.I)
        if m and self.files:                                    # 🗺️ map pins (feature 293): OpenStreetMap, no Google
            place = next(g for g in m.groups() if g)
            self._set("looking")
            try:
                got = opensrc.geocode(place)
                if not got:
                    return say("🗺️ OpenStreetMap couldn't find **%s**. Try the full name, like \"Paris, France\"." % place, confidence="unsure", checked=None)
                lat, lon, full = got
                png = opensrc.map_png(lat, lon, 12 if "," in full and full.count(",") >= 2 else 6, label=place.title())
                pid = self.files.add(chat.get("owner"), "map.png", png, made=True)["id"]
            except Exception:
                return False
            osm = "https://www.openstreetmap.org/?mlat=%.5f&mlon=%.5f#map=12/%.5f/%.5f" % (lat, lon, lat, lon)
            return say("🗺️ **%s**\n\n%s\n\nLatitude %.4f, longitude %.4f. [Open it on OpenStreetMap](%s) to zoom and look around." % (place.title(), full, lat, lon, osm),
                       graph=pid, sources=[{"title": "OpenStreetMap", "url": osm}])
        m = self.BOOK.match(q)
        if m and (re.search(r"\bbook\b", q, re.I) or q.lower().startswith("who wrote")):
            self._set("looking")
            try:
                b = opensrc.book(m.group(1))
            except Exception:
                return False
            if not b:
                return False
            return say("📕 **%s** by **%s**%s.%s%s\n\nFrom Open Library (%s edition%s listed)." % (
                b["title"], b["author"], ", first published in %s" % b["year"] if b.get("year") else "",
                " About %d pages." % b["pages"] if b.get("pages") else "", (" Subjects: %s." % ", ".join(b["subjects"][:4])) if b.get("subjects") else "",
                b.get("editions") or "?", "" if b.get("editions") == 1 else "s"), sources=[{"title": "Open Library: " + b["title"], "url": b["url"]}])
        return False

    def _translation_check(self, q, answer):
        """🌍 Feature 102: "what is dog in French?" The answer's word is looked up in Wiktionary's French entries."""
        m = self.TRANSLATE.search(q)
        if not m:
            return None
        word, lang = m.group(1), m.group(2)
        cands = re.findall(r"\*\*([^*]{1,30})\*\*|[\"“']([^\"”']{1,30})[\"”']", answer)
        cands = [x for pair in cands for x in pair if x and x.lower() != word.lower()][:4]
        cands += [w for w in re.findall(r"\b(?:is|are|say)\s+[\"“']?([A-Za-zÀ-ÿ]+)", answer) if w.lower() != word.lower()][:2]
        for c in cands:
            c0 = re.sub(r"^(?:le|la|les|l'|el|los|las|der|die|das|il|lo|un|une|una|ein|eine)\s+", "", c.strip(), flags=re.I).strip()
            try:
                ok, defs = opensrc.check_translation(c0, word, lang)
            except Exception:
                return None
            if ok is not None:
                return {"word": c0, "lang": lang, "ok": ok, "means": "; ".join(m_ for d in defs for m_ in d["meanings"][:1])[:160]}
        return None

    def _followup_check(self, history, answer, looked, q):
        """Numbers in this answer that only come from an earlier answer that WASN'T checked (and aren't in today's facts):
        the AI is repeating something nobody checked."""
        earlier = [a for m in history[-4:] for a in m.get("answers", []) if a.get("a")]
        if not earlier:
            return None
        unchecked_text = " ".join(a["a"] for a in earlier if a.get("confidence") not in ("checked",) and not a.get("checked"))
        checked_text = " ".join(a["a"] for a in earlier if a.get("confidence") == "checked" or a.get("checked"))
        if not unchecked_text:
            return None
        facts = (looked or {}).get("text", "") + " " + checked_text + " " + q
        mine = lookup.unsupported_numbers(answer, facts, q)
        from_before = [n for n in mine if n.replace(",", "") in unchecked_text.replace(",", "")]
        return from_before[:4] or None

    def _breakdown(self, entry, convo, q):
        """🧩 Feature 242: the AI splits a hard word problem into 2 to 5 small steps, each with its arithmetic; Python works
        out every step exactly, and the results go to the AI before it writes the answer (and are shown under it)."""
        self._set("breaking it down")
        try:
            with self.bot.llm.smart():
                out = json.loads(self.bot.llm.chat([{"role": "system", "content": "Break this problem into 2 to 5 small steps that build on each other. For each "
                                                     "step, write the small question and ONE arithmetic expression that answers it, using only numbers "
                                                     "(like 4 * 6 or 12 + 24 - 8). Combine numbers in every step: never just repeat a number. Use the "
                                                     "result of an earlier step as a number. The last step must give the final answer."}, {"role": "user", "content": q}],
                                                   max_tokens=400, temperature=0.2, schema=studytools.BREAKDOWN_SCHEMA))
        except Exception:
            return
        done = studytools.run_breakdown(out.get("steps") or [])
        good = [d for d in done if d[2] is not None and re.search(r"\d\s*[-+*/%]\s*[\d(]", d[1])]   # (a step that only repeats a number isn't a step)
        if len(good) < 2:
            return
        with self.lock:
            entry["breakdown"] = [{"q": d[0], "calc": d[1], "result": d[2]} for d in done]
        convo[0] = dict(convo[0], content=convo[0]["content"] + "\nThe problem broken into steps, with arithmetic Python worked out exactly "
                        "(check each step makes sense for the problem before using it):\n" + "\n".join(
                            "- %s: %s = %s" % (d[0], d[1], d[2]) for d in good))

    def _vote(self, entry, q):
        """🗳️ Feature 57: a hard number question Python couldn't solve is answered 3 more times (short, different
        temperatures), and the final numbers are compared. If most agree with the answer, it says so; if most agree on a
        different number, the answer is marked unsure and the vote is shown."""
        final = lambda t: (re.findall(r"-?\d[\d,]*(?:\.\d+)?", (re.split(r"(?i)\banswer\s*[:=]", t)[-1] if re.search(r"(?i)\banswer\s*[:=]", t) else t.strip().splitlines()[-1] if t.strip() else "")) or [None])[-1]
        norm_ = lambda n: None if n is None else n.replace(",", "").rstrip("0").rstrip(".") if "." in n else n.replace(",", "")
        mine = norm_(final(entry.get("a", "")))
        if mine is None:
            return
        self._set("voting")
        votes = []
        for temp in (0.3, 0.6, 0.9):
            if self.stop_asked:
                return
            try:
                with self.bot.llm.smart():
                    out = self.bot.llm.chat([{"role": "system", "content": "Solve it step by step, briefly. End with one last line: Answer: <the number>"},
                                             {"role": "user", "content": q}], max_tokens=450, temperature=temp)
            except Exception:
                return
            votes.append(norm_(final(out)))
        from collections import Counter
        tally = Counter(v for v in votes + [mine] if v is not None)
        top, n = tally.most_common(1)[0]
        with self.lock:
            entry["vote"] = {"votes": votes, "mine": mine, "top": top, "agree": tally[mine], "of": len([v for v in votes if v is not None]) + 1}
            if top != mine and n > tally[mine]:
                entry["confidence"] = "unsure"

    def _consistency(self, chat, q, answer):
        """An earlier answer, in another chat, to almost the same question, with different numbers: one of them is wrong."""
        nums = lambda t: {n.replace(",", "") for n in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", t or "") if len(n.replace(",", "")) >= 2}
        mine = nums(answer)
        qw = content_words(q)
        if not mine or len(qw) < 2:
            return None
        with self.lock:
            others = [c for c in self.chats.values() if c.get("owner") == chat.get("owner") and c["id"] != chat["id"]]
            for c in sorted(others, key=lambda c: -c.get("updated", 0))[:60]:
                for m in c["messages"][-30:]:
                    ow = content_words(m.get("fixed") or m["you"])
                    if not ow or len(qw & ow) / len(qw | ow) < 0.7:
                        continue
                    old = " ".join(a_.get("a", "") for a_ in m["answers"])
                    theirs = nums(old)
                    if theirs and not (theirs & mine):
                        return {"chat": c["id"], "title": c["title"], "said": old[:200]}
        return None

    @staticmethod
    def _cache_key(q):
        q = re.sub(r"\bwhat's\b", "what is", q.lower())
        return " ".join(re.findall(r"[a-z0-9]+", q))

    def _cache_get(self, owner, q, days=30):
        """⚡ Feature 106: the same question, answered and checked against sources in the last 30 days.
        (Never for sports scores and records: they're always looked up fresh, feature 100.)"""
        if SPORTS.search(q or "") or os.environ.get("PI_ANSWER_CACHE", "1") == "0":
            return None
        mem = self.memory.get(owner) or {}
        hit = (mem.get("cache") or {}).get(self._cache_key(q))
        return hit if hit and time.time() - hit["time"] < days * 86400 else None

    def _cache_put(self, owner, q, entry, looked):
        if not owner or owner.startswith("guest-") or not entry.get("a") or entry.get("unchecked") or len(entry["a"]) > 4000:
            return
        with self.lock:
            mem = self.memory.setdefault(owner, {"on": True, "items": []})
            c = mem.setdefault("cache", {})
            c[self._cache_key(q)] = {"a": entry["a"], "time": time.time(), "sources": entry.get("sources") or [], "checked": entry.get("checked"),
                                     "confidence": entry.get("confidence")}
            if len(c) > 150:
                for k in sorted(c, key=lambda k: c[k]["time"])[:len(c) - 150]:
                    del c[k]
            self._save_memory(owner)

    def level_note(self, owner):
        """📈 Your level in math and coding, so answers fit you. 🎯 And an open goal that matches gets a check-in."""
        mem = self.memory.get(owner) or {}
        lv = mem.get("level") or {}
        words = {"beginner": "a beginner (explain every step, no jargon)", "middle": "in the middle (some steps can be skipped)",
                 "advanced": "advanced (be brief and precise, jargon is fine)"}
        parts = ["In %s, the student is %s." % ("math" if k == "math" else "coding", words[v]) for k, v in sorted(lv.items()) if v in words]
        return ("\n" + " ".join(parts) + " Only use this when the question is about that subject.") if parts else ""

    def goal_for(self, owner, q):
        """An open goal that this question is about ("learn Python loops" ↔ "how do for loops work?")."""
        qw = content_words(q)
        for g in (self.memory.get(owner) or {}).get("goals", []):
            if not g["done"] and len(qw & content_words(g["text"])) >= 1 and len(content_words(g["text"])) <= 6 and \
                    len(qw & content_words(g["text"])) >= max(1, len(content_words(g["text"])) // 2):
                return g
        return None

    def note_search(self, owner, q, title, seconds, ok):
        """🔎 Your search history (private: kept with your memory, locked with your password) and ⏱️ lookup speed."""
        with self.lock:
            mem = self.memory.setdefault(owner, {"on": True, "items": []})
            if not mem.get("on", True) or owner.startswith("guest-"):
                return
            mem.setdefault("searches", []).append({"id": secrets.token_hex(4), "q": q[:200], "title": (title or "")[:100],
                                                   "seconds": round(seconds, 2), "ok": bool(ok), "time": time.time()})
            mem["searches"] = mem["searches"][-200:]
            self._save_memory(owner)

    def memory_note(self, owner, q, project=None):
        """What the AI is told from your memory: things about you (your name, what you're building) always, and the rest
        only if they share an important word with the question."""
        mem = self.memory.get(owner)
        if mem and self._expire(mem):
            self._save_memory(owner)
        if not mem or not mem.get("on") or not mem["items"]:
            return "", []
        qw = content_words(q)
        items = [i for i in mem["items"] if not i.get("project") or i["project"] == project]   # (a project's memories stay in it)
        use = [i for i in items if re.search(r"\b(?:my name|call me|i am|i'm|i have|i use|my (?:robot|project|teacher|class|school))\b", i["text"], re.I)
               or qw & content_words(i["text"])][-8:]
        if not use:
            return "", []
        now = time.time()
        for i in use:                                         # (used just now: it won't expire for a while)
            i["used"] = now
        return ("\nThings the student asked you to remember (use them only if they help with this question): " +
                " ".join("- %s" % i["text"] for i in use)), [i["text"] for i in use]

    def _mine(self, owner, chat_id):
        c = self.chats.get(chat_id)
        return c if c and c.get("owner") == owner else None

    # ------------------------------------------------------------ 📊 how much Pi time you've used (feature 629)
    def _usage_file(self):
        return os.path.join(os.path.dirname(self.folder.rstrip("/")), "usage.json")

    def _count_use(self, owner, seconds, guarded=False):
        """Adds one answer's time to today's total (only numbers: no questions or answers are kept here)."""
        if not owner:
            return
        if not hasattr(self, "usage"):
            try:
                with open(self._usage_file()) as f:
                    self.usage = json.load(f)
            except (OSError, ValueError):
                self.usage = {}
        day = time.strftime("%Y-%m-%d")
        mine = self.usage.setdefault(owner, {})
        d = mine.setdefault(day, {"seconds": 0, "answers": 0})
        d["seconds"] = round(d["seconds"] + max(0, seconds), 1)
        if guarded:
            d["guarded"] = d.get("guarded", 0) + 1
        else:
            d["answers"] += 1
        for old in sorted(mine)[:-30]:                      # keep 30 days
            del mine[old]
        try:
            tmp = self._usage_file() + ".tmp"
            with open(tmp, "w") as f:
                json.dump(self.usage, f)
            os.replace(tmp, self._usage_file())
        except OSError:
            pass

    def stats_of(self, owner):
        """🪪 For your profile card (feature 420): how many chats and answered messages you have, and today's Pi time."""
        with self.lock:
            mine = [c for c in self.chats.values() if c.get("owner") == owner]
            msgs = sum(1 for c in mine for m in c["messages"] if m.get("answers"))
        try:
            today = self.usage_of(owner)["today"]
        except Exception:
            today = {"seconds": 0, "answers": 0}
        return {"chats": len(mine), "messages": msgs, "today_answers": today.get("answers", 0)}

    def usage_of(self, owner):
        if not hasattr(self, "usage"):
            try:
                with open(self._usage_file()) as f:
                    self.usage = json.load(f)
            except (OSError, ValueError):
                self.usage = {}
        mine = self.usage.get(owner, {})
        days = [time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400 * k)) for k in range(6, -1, -1)]
        return {"today": mine.get(days[-1], {"seconds": 0, "answers": 0}),
                "week": [{"day": d, **mine.get(d, {"seconds": 0, "answers": 0})} for d in days]}

    def _recent(self, owner, n=6):
        """Your last few questions, newest first (not from incognito chats), for the welcome screen."""
        seen, out = set(), []
        msgs = sorted(((m.get("time", 0), m["you"], c["id"]) for c in self.chats.values() if c.get("owner") == owner and not c.get("incognito")
                       for m in c["messages"][-20:] if m.get("you") and not m["you"].startswith("⏰")), reverse=True)
        for t, you, cid in msgs:
            key = you.lower().strip()
            first = you.split("\n")[0].strip()                  # (a code question: just its first line)
            if key not in seen and first and len(first) <= 160:
                seen.add(key)
                out.append({"q": first, "chat": cid})
            if len(out) >= n:
                break
        return out

    def _streak(self, owner):
        """🔥 Days in a row you've asked Pi AI something (today counts once you've asked)."""
        days = set((getattr(self, "usage", {}) or {}).get(owner, {}))
        n, d = 0, time.time()
        if time.strftime("%Y-%m-%d", time.localtime(d)) not in days:
            d -= 86400                                         # (no question yet today: the streak still counts up to yesterday)
        while time.strftime("%Y-%m-%d", time.localtime(d)) in days:
            n += 1
            d -= 86400
        return n

    def export(self, owner):
        """⬇️ Download my data: your chats, memory, skills, commands, styles and schedules, unlocked, as one JSON file."""
        with self.lock:
            chats = [json.loads(json.dumps({k: v for k, v in c.items() if k != "owner"})) for c in self.chats.values() if c.get("owner") == owner]
            st = json.loads(json.dumps(self.skills.get(owner, {})))
            return {"exported": time.strftime("%Y-%m-%d %H:%M"), "chats": sorted(chats, key=lambda c: c.get("created", 0)),
                    "memory": json.loads(json.dumps(self.memory.get(owner, {}))), "skills": st.get("items", []),
                    "commands": st.get("commands", []), "styles": st.get("styles", []), "schedules": st.get("schedules", []),
                    "projects": json.loads(json.dumps(self.projects.get(owner, {}))), "files": [{"name": f["name"], "size": f.get("size")} for f in (self.files.list(owner) if self.files else [])]}

    def _list(self, owner):
        rows = sorted((c for c in self.chats.values() if c.get("owner") == owner), key=lambda c: -c["updated"])
        rows.sort(key=lambda c: not c.get("starred"))          # ⭐ starred chats first (sort is stable: newest first within each)
        rows.sort(key=lambda c: (not c.get("starred"), c.get("star_order", 1e9) if c.get("starred") else 0))   # ↕️ in the order you dragged them (422)
        return [{"id": c["id"], "title": c["title"], "updated": c["updated"], "count": len(c["messages"]), "starred": bool(c.get("starred")),
                 "incognito": bool(c.get("incognito")), "project": c.get("project"), "folder": c.get("folder")} for c in rows]

    def status(self, owner, chat_id=None):
        with self.lock:
            c = self._mine(owner, chat_id)
            if c and chat_id and c.get("sched_unseen"):        # you opened it: it's seen
                c["sched_unseen"] = False
            unseen = [{"id": x["id"], "title": x["title"]} for x in self.chats.values() if x.get("owner") == owner and x.get("sched_unseen")]
            chat = json.loads(json.dumps({"id": c["id"], "title": c["title"], "starred": bool(c.get("starred")), "mode": c.get("mode", "normal"),
                                          "incognito": bool(c.get("incognito")), "project": c.get("project"), "no_lookup": bool(c.get("no_lookup")), "always_smart": bool(c.get("always_smart")), "ended": bool(c.get("ended")), "wiki": c.get("wiki") or "en", "filter": c.get("filter") or "",
                                          "folder": c.get("folder"), "share": c.get("share"),
                                          "offset": max(0, len(c["messages"]) - 60),
                                          "summarized": (c.get("summary") or {}).get("upto", 0),
                                          "branches": {k: {"n": len(b["tails"]), "cur": b["cur"]} for k, b in c.get("branches", {}).items()},
                                          "messages": [dict(m, versions=len(m["versions"])) if m.get("versions") else m for m in c["messages"][-60:]]})) if c else None
            mine = self.busy and self.chats.get(self.busy_chat, {}).get("owner") == owner
            return {"chats": self._list(owner), "chat": chat,      # (a copy: the answer keeps changing while it's written)
                    "busy": self.busy, "busy_chat": self.busy_chat if mine else None, "someone_else": self.busy and not mine,
                    "stage": self.stage if mine else None,
                    "stage_seconds": round(time.time() - self.stage_since) if self.stage and mine else None,
                    "speed": self.bot.llm.speed, "model": self.bot.llm.model_name, "picks": self.picks(owner),
                    "usage": self.usage_of(owner), "scheduled_ready": unseen, "recent": self._recent(owner), "streak": self._streak(owner),
                    "fact": None if c else self._fact_view(owner),
                    "two_models": bool(getattr(self.bot.llm, "router", None)) or (getattr(self.bot.llm, "backend", "") == "llamacpp" and self.bot.llm._fast_up)}

    def _new(self, owner):
        cid = time.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
        c = {"id": cid, "owner": owner, "title": "New chat", "titled": False, "created": time.time(), "updated": time.time(),
             "messages": []}
        self.chats[cid] = c
        return c

    def _train_brains(self, owner):
        """🧠 Features 21-23: train this person's router, spelling and title brains on their own chats."""
        try:
            with self.lock:
                snap = [{"title": c.get("title"), "titled": c.get("titled"), "renamed": c.get("renamed"),
                         "messages": [{"you": m.get("you"), "fixed": m.get("fixed"), "fix_by": m.get("fix_by"), "files": bool(m.get("files")),
                                       "answers": [{k: a.get(k) for k in ("a", "sources", "checked_by", "checked", "tool", "image")}
                                                   for a in m.get("answers", [])[:1]]} for m in c.get("messages", [])]}
                        for c in self.chats.values() if c.get("owner") == owner]
            b = smallbrains.Brains()
            b.train(snap)
            with self.lock:
                if owner in self.keys or owner.startswith("guest-"):
                    self.brains[owner] = b
        except Exception as e:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Tiny brains didn't train:", repr(e)[:200], flush=True)

    def brains_status(self, owner):
        b = self.brains.get(owner)
        return b.status() if b else None

    def _is_word(self, w):
        return len(w) < 3 or self.known.get(w.lower()) or self.known.setdefault(w.lower(), self.bot.llm.count_tokens(" " + w.lower()) == 1)

    def rename(self, owner, chat_id, title):
        title = " ".join(str(title).split())[:60]
        with self.lock:
            c = self._mine(owner, chat_id)
            if c and title:
                c["title"], c["titled"], c["renamed"] = title, True, True
                self._save(c)
                return True
        return False

    def set_mode(self, owner, chat_id, mode):
        with self.lock:
            c = self._mine(owner, chat_id)
            if not c or mode not in MODES:
                return False
            c["mode"] = mode
            self._save(c)
            return True

    def search(self, owner, words):
        """Search all your chats by the words in their messages and answers (not just titles).
        Returns the best matches, each with a short bit of text around the first word that matched."""
        ws = [w for w in re.findall(r"[a-z0-9']{2,}", str(words).lower())][:6]
        if not ws:
            return []
        hits = []
        with self.lock:
            for c in self.chats.values():
                if c.get("owner") != owner:
                    continue
                for m in c["messages"]:
                    for text in [m["you"]] + [a.get("a", "") for a in m["answers"]]:
                        low = text.lower()
                        if all(w in low for w in ws):
                            i = low.index(ws[0])
                            hits.append({"chat": c["id"], "title": c["title"], "time": m.get("time", 0),
                                         "snippet": ("…" if i > 40 else "") + text[max(0, i - 40):i + 80].replace("\n", " ") + "…"})
                            break
        hits.sort(key=lambda h: -h["time"])
        return hits[:20]

    def stats(self, owner):
        """Chat statistics: how many chats, questions and words, and the most-used words in your questions."""
        from collections import Counter
        n_chats = n_q = n_words = 0
        words = Counter()
        with self.lock:
            for c in self.chats.values():
                if c.get("owner") != owner:
                    continue
                n_chats += 1
                for m in c["messages"]:
                    n_q += 1
                    n_words += len(m["you"].split()) + sum(len(a.get("a", "").split()) for a in m["answers"])
                    words.update(w for w in content_words(m["you"]))
        return {"chats": n_chats, "questions": n_q, "words": n_words, "topics": [w for w, _ in words.most_common(8)]}

    def star(self, owner, chat_id, on):
        with self.lock:
            c = self._mine(owner, chat_id)
            if not c:
                return False
            c["starred"] = bool(on)
            self._save(c)
            return True

    @staticmethod
    def _cut(c, k):
        """Takes messages k.. (and the branches inside them) out of the chat, as one saved version."""
        if (c.get("summary") or {}).get("upto", 0) > max(0, k - 3):     # (the summary covered messages that are leaving)
            c["summary"] = None
        deeper = {key: b for key, b in c.get("branches", {}).items() if int(key) > k}
        for key in deeper:
            del c["branches"][key]
        tail = {"messages": c["messages"][k:], "branches": deeper}
        c["messages"] = c["messages"][:k]
        return tail

    @staticmethod
    def _put(c, tail):
        c["messages"] += tail["messages"]
        c.setdefault("branches", {}).update(tail.get("branches") or {})

    def branch(self, owner, chat_id, k, to):
        """‹ › on an edited message: switch to another version of it (and the chat that followed it)."""
        with self.lock:
            c = self._mine(owner, chat_id)
            b = (c or {}).get("branches", {}).get(str(k))
            if self.busy or not b or not 0 <= to < len(b["tails"]) or to == b["cur"]:
                return False
            b["tails"][b["cur"]] = self._cut(c, k)
            self._put(c, b["tails"][to])
            b["tails"][to], b["cur"] = None, to
            c["updated"] = time.time()
            self._save(c)
            return True

    def edit(self, owner, chat_id, text, index=None):
        """Edit one of your messages and get a new answer (like Claude's ✏️ on your message). Editing an earlier one
        starts a new branch from there; the old version (and what came after it) is kept, to switch back with ‹ ›."""
        text = " ".join(str(text).split())[:600]
        if not text:
            raise ValueError("Type your message first.")
        with self.lock:
            c = self._mine(owner, chat_id)
            if self.busy or not c or not c["messages"]:
                return None
            k = len(c["messages"]) - 1 if index is None else int(index)
            if not 0 <= k < len(c["messages"]):
                raise ValueError("That message isn't in this chat.")
            old = c["messages"][k]                            # 🌿 the old version is kept, as a branch to switch back to
            tail = self._cut(c, k)
            b = c.setdefault("branches", {}).setdefault(str(k), {"tails": [None], "cur": 0})
            b["tails"][b["cur"]] = tail
            b["tails"].append(None)
            b["cur"] = len(b["tails"]) - 1
            msg = {"you": text, "fixed": None, "answers": [], "error": None, "time": time.time(), "edited": old.get("edited", 0) + 1,
                   "stopped": False, "suggestions": [], "style": old.get("style", "normal"), "length": old.get("length", "medium")}
            c["messages"].append(msg)
            self.busy, self.busy_chat, self.stop_asked, self.cut_in = True, c["id"], False, False
            self.busy_owner = c.get("owner")
        self.bot.hold_until = time.time() + 120
        threading.Thread(target=self._work, args=(c, msg, False, False, True), daemon=True).start()
        return c["id"]

    def delete(self, owner, chat_id):
        with self.lock:
            if not self._mine(owner, chat_id) or (self.busy and self.busy_chat == chat_id):
                return False
            del self.chats[chat_id]
            with self.save_lock:
                self.dirty.pop(chat_id, None)
        try:
            os.remove(os.path.join(self.folder, owner, os.path.basename(chat_id) + ".json"))
        except OSError:
            pass
        return True

    def send(self, owner, text, chat_id=None, compare=True, suggest=True, fix=True, attach=(), style="normal", length="medium", mode=None, incognito=False, project=None, think=False, think_budget="medium", allow=(), temperature=None, model=None):
        """Returns the chat's id (a new chat if chat_id is empty), or None if it's still busy.
        compare: sometimes write a second answer to choose from. suggest: suggest follow-up questions afterwards.
        fix: fix the spelling first (not needed for a suggestion you tapped: the AI wrote it, so it's spelled right)."""
        raw = str(text)
        text = " ".join(raw.split())[:600]
        if "```" in raw or re.match(r"\s*(?:/run|/format|run\s+(?:this|my)|format\s+(?:this|my)|tidy\s+(?:up\s+)?(?:this|my)|what\s+does\s+this|"
                                    r"(?:draw\s+this\s*:?\s*)?(?:graph|flowchart)\s+(?:TD|TB|LR|RL|BT)|(?:draw\s+this\s*:?\s*)?(?:sequenceDiagram|timeline|mindmap)\b)", raw, re.I):
            text = "\n".join(l.rstrip() for l in raw.strip().split("\n"))[:4000]     # (code keeps its line breaks)
        if not text:
            raise ValueError("Type a question first.")
        if not str(owner).startswith("guest-evals"):
            self.last_active = time.time()                    # (the nightly tests wait until nobody has chatted for a while)
        with self.lock:
            c0 = self._mine(owner, chat_id) if chat_id else None
        if c0 and c0.get("ended"):
            raise ValueError("🛑 This chat has ended, because the messages stayed unkind. You can start a new chat any time.")
        lim = self.time_limit.get(owner) or 0
        if lim and self.usage_of(owner)["today"]["seconds"] >= lim * 60:     # ⏰ today's time limit (feature 482)
            raise ValueError("⏰ That's your %d minutes of Pi AI for today (you set this limit in Settings). Time for a break! "
                             "It starts again tomorrow." % lim)
        with self.lock:                                       # your own /commands first, then the built-in ones
            text = skillslib.expand(self.skills.get(owner, {}).get("commands"), text)[:4000 if "\n" in text else 600]
        rewrite = None
        m = re.match(r"^\s*/(grammar|formal|shorter|simpler)\b\s*:?\s*(.+)$", text, re.I | re.S)
        if m:                                                  # ✍️ /formal, /grammar…: rewrite this text, don't answer it
            rewrite = (m.group(1).lower(), m.group(2).strip())
        text, force_lookup = slash(text)
        self.bot.hold_until = time.time() + 120               # the practice hangs up on the model right away
        if self.busy and self.stage in ("suggesting", "titling", "summarizing"):   # you asked something new: skip these
            self.cut_in = self.stop_asked = True
            for _ in range(100):
                if not self.busy:
                    break
                time.sleep(0.05)
        with self.lock:
            if self.busy:
                return None
            if owner not in self.keys:
                raise ValueError("Please sign in again.")
            c = self._mine(owner, chat_id) or self._new(owner)
            if mode in MODES and not c["messages"]:              # a new chat can start in a mode
                c["mode"] = mode
            if incognito and not c["messages"]:                 # 🕶️ never saved, never remembered
                c["incognito"] = True
            if project and not c["messages"] and self._project(owner, project):
                c["project"] = project
            mine_style = str(style).startswith("my:") and any(x["id"] == style[3:] for x in self.skills.get(owner, {}).get("styles", []))
            msg = {"you": text, "fixed": None if fix else text, "answers": [], "error": None, "time": time.time(),
                   "style": style if style in STYLES or mine_style else "normal", "length": length if length in LENGTHS else "medium"}
            if force_lookup:
                msg["force_lookup"] = True
            if rewrite:
                msg["rewrite"] = rewrite
            if model in ("smart", "fast"):                    # ⚡/🧠 the model you picked (feature 227)
                msg["force_model"] = model
            if isinstance(temperature, (int, float)) and 0 <= temperature <= 1.2:
                msg["temperature"] = round(float(temperature), 2)
            if think:
                msg["think"] = "auto" if think == "auto" else True        # 🤔 always, or only for puzzles (auto)
                msg["think_budget"] = think_budget if think_budget in THINK_BUDGETS else "medium"
            if allow:                                          # connectors you said "Allow once" to, for this message
                msg["allow"] = [str(a) for a in allow if str(a) in connlib.CONNECTORS][:4]
            if attach and self.files:                          # attached files: only your own, and they must exist
                mine = {f["id"]: f for f in self.files.list(owner)}
                msg["files"] = [{"id": i, "name": mine[i]["name"], "kind": mine[i]["kind"]} for i in attach if i in mine]
            c["messages"].append(msg)
            c["updated"] = time.time()
            if not c["titled"] and len(c["messages"]) == 1:
                c["title"] = clean_title("", text)            # a first title right away; the AI writes a better one
            self.busy, self.busy_chat, self.stop_asked, self.cut_in = True, c["id"], False, False
            self.busy_owner = c.get("owner")
            self._save(c)
        threading.Thread(target=self._work, args=(c, msg, False, compare, suggest), daemon=True).start()
        return c["id"]

    def stop(self, owner):
        """The ⏹️ button: stop writing the answer (only your own)."""
        with self.lock:
            if self.busy and self.chats.get(self.busy_chat, {}).get("owner") == owner:
                self.stop_asked = True

    IMPROVE = ("Rewrite the student's request as a clear, complete question or instruction, in 1 or 2 sentences, written as the "
               "student. Fix the wording and grammar, and you may ask for a simple step-by-step answer. Do NOT add any topics, "
               "details, facts, terms or a school level that the student didn't mention. Write ONLY the rewritten request. Don't answer it.")

    def improve(self, text):
        """✨ The prompt improver (feature 630): a clearer version of what you typed, for you to use or ignore."""
        text = " ".join(str(text or "").split())[:1500]
        if len(text) < 4:
            raise ValueError("Type a request first.")
        if self.busy:
            raise RuntimeError("Wait until it finishes answering.")
        ok, why = self.bot.llm.check()
        if not ok:
            raise RuntimeError("The AI model isn't running: %s" % why)
        self.bot.hold_until = time.time() + 60
        speaks_to_you = lambda t: re.search(r"\b(?:you|your|you're)\b", t, re.I) and not re.search(r"\b(?:you|your|you're|u)\b", text, re.I)
        for temp in (0.2, 0.5):                             # (one more try if it went wrong)
            out = self.bot.llm.chat([{"role": "system", "content": self.IMPROVE}, {"role": "user", "content": "The request: " + text}],
                                    max_tokens=120, temperature=temp)
            out = re.sub(r"^\s*(?:rewritten(?: request)?|improved(?: request)?|request)\s*:\s*", "", out.strip(), flags=re.I).strip().strip('"').strip()
            # it must still be YOUR request: not a reply to you ("tell me the main points of your essay"), and not an essay
            asks = re.search(r"\?|^(?:please|can|could|would|will|what|how|why|which|who|where|when|is|are|do|does|explain|tell|list|"
                             r"show|help|describe|give|write|make|create|build|compare|summarize|find|solve|check|i\s+(?:want|need|would))\b", out, re.I)
            if out and len(out) <= max(400, 4 * len(text)) and not speaks_to_you(out) and asks:   # (a question stays a question: not an answer)
                return out
        raise RuntimeError("It couldn't make a clearer version this time. Your request is fine to send as it is.")

    REACTIONS = ("👍", "❤️", "😂", "🤯", "🎉", "🤔")

    def react(self, owner, chat_id, msg_time, index, emoji):
        """😀 Emoji reactions on an answer: tap one to add it, tap it again to take it away."""
        if emoji not in self.REACTIONS:
            return False
        with self.lock:
            c = self._mine(owner, chat_id)
            m = next((m for m in (c["messages"] if c else []) if abs(m.get("time", 0) - float(msg_time)) < 1e-3), None)
            if not m or not 0 <= index < len(m["answers"]):
                return False
            r = m["answers"][index].setdefault("reactions", [])
            r.remove(emoji) if emoji in r else r.append(emoji)
            self._save(c)
            return True

    def make_file(self, owner, chat_id, msg_time, index, kind):
        """📄 Feature 535: any answer as a Word, PDF or Markdown file (opened again by Python to check it isn't broken)."""
        if kind not in ("docx", "pdf", "md"):
            raise ValueError("Pick Word, PDF or Markdown.")
        with self.lock:
            c = self._mine(owner, chat_id)
            m = next((m for m in (c["messages"] if c else []) if abs(m.get("time", 0) - float(msg_time)) < 1e-3), None)
            if not m or not 0 <= index < len(m["answers"]) or not m["answers"][index].get("a"):
                raise ValueError("That answer isn't there any more.")
            text, title = m["answers"][index]["a"], (m.get("fixed") or m["you"])[:60]
        title = re.sub(r"[^\w ,'-]", "", title).strip() or "Pi AI answer"
        if kind == "md":
            name, data = re.sub(r"[^\w -]", "", title)[:40].strip() + ".md", ("# %s\n\n%s\n" % (title, text)).encode()
        else:
            name, data = makefiles.make(kind, text, title[:1].upper() + title[1:])
            makefiles.verify(kind, data)
        info = self.files.add(owner, name, data, made=True)
        return {"id": info["id"], "name": info["name"], "size": info["size"]}

    def note_quiz(self, owner, title, score, of):
        """📈 Feature 346: a quiz you finished (the quiz page tells Pi AI your score), for the progress tracker in Settings."""
        try:
            score, of = int(score), int(of)
        except (TypeError, ValueError):
            return False
        if not 0 <= score <= of <= 50:
            return False
        with self.lock:
            mem = self.memory.setdefault(owner, {"on": True, "items": []})
            mem.setdefault("progress", []).append({"time": time.time(), "title": " ".join(str(title or "Quiz").split())[:80], "score": score, "of": of})
            mem["progress"] = mem["progress"][-300:]
            self._save_memory(owner)
        return True

    def report(self, owner, chat_id, msg_time, index, reason):
        """🚩 Feature 483: report an answer (wrong, unsafe, rude…). It's marked in the chat and listed in Settings, so you (or a
        parent) can look at it later. It stays on this Pi."""
        reason = " ".join(str(reason or "").split())[:200] or "No reason given"
        with self.lock:
            c = self._mine(owner, chat_id)
            m = next((m for m in (c["messages"] if c else []) if abs(m.get("time", 0) - float(msg_time)) < 1e-3), None)
            if not m or not 0 <= index < len(m["answers"]):
                return False
            a = m["answers"][index]
            a["reported"] = reason
            self._save(c)
            mem = self.memory.setdefault(owner, {"on": True, "items": []})
            mem.setdefault("reports", []).append({"time": time.time(), "chat": c["id"], "title": c["title"], "q": m["you"][:200],
                                                  "a": (a.get("a") or "")[:400], "reason": reason})
            mem["reports"] = mem["reports"][-100:]
            self._save_memory(owner)
            return True

    def pin(self, owner, chat_id, msg_time):
        """📌 Pin a message to the top of its chat (or unpin it)."""
        with self.lock:
            c = self._mine(owner, chat_id)
            m = next((m for m in (c["messages"] if c else []) if abs(m.get("time", 0) - float(msg_time)) < 1e-3), None)
            if not m:
                return False
            m["pinned"] = not m.get("pinned")
            self._save(c)
            return True

    def daily_fact(self, owner=None):
        """💡 Today's fact for the welcome screen: one the self-training checked against Wikipedia (the same one all day).
        A fact you didn't know comes back when it's due."""
        facts = [f for f in ((self.trainer.state.get("facts") if self.trainer else None) or []) if f.get("q") and f.get("a") and len(f["q"]) < 160]
        if not facts:
            return None
        st = (self.skills.get(owner) or {}).get("factday") or {}
        due = next((x for x in st.get("again", []) if x["due"] <= time.time()), None)
        f = next((x for x in facts if due and x.get("id") == due["id"]), None) or facts[int(time.strftime("%Y%m%d")) % len(facts)]
        return {"q": f["q"], "a": str(f["a"])[:200], "title": f.get("title"), "url": f.get("url"), "id": f.get("id")}

    def _fact_view(self, owner):
        f = self.daily_fact(owner)
        if not f:
            return None
        st = (self.skills.get(owner) or {}).get("factday") or {}
        return dict(f, done=time.strftime("%Y-%m-%d") in st.get("days", []), score=[st.get("knew", 0), st.get("seen", 0)])

    def fact_answer(self, owner, fid, knew):
        """🎯 Fact of the day practice (feature 322): you say if you knew it. Your score is kept, and a fact you didn't
        know comes back in 3 days (like the self-training's re-quiz)."""
        with self.lock:
            st = self.skills.setdefault(owner, {}).setdefault("factday", {"knew": 0, "seen": 0, "again": [], "days": []})
            day = time.strftime("%Y-%m-%d")
            if day in st["days"]:
                return st
            st["days"] = (st["days"] + [day])[-60:]
            st["seen"] += 1
            st["knew"] += bool(knew)
            if not knew:
                st["again"] = (st["again"] + [{"id": fid, "due": time.time() + 3 * 86400}])[-30:]
            else:
                st["again"] = [x for x in st["again"] if x["id"] != fid]
        self._save_skills(owner)
        return st

    def artifacts(self, owner, q=""):
        """🎨 Features 373 and 380: every artifact (```html block) in your chats, newest first, and searchable by its title or chat."""
        out = []
        words = [w for w in re.findall(r"\w+", (q or "").lower()) if len(w) > 1]
        with self.lock:
            for c in self.chats.values():
                if c.get("owner") != owner:
                    continue
                for mi, m in enumerate(c["messages"]):
                    for ai, a in enumerate(m["answers"]):
                        for k, block in enumerate(re.findall(r"```html\s*\n(.*?)```", a.get("a") or "", re.S)):
                            t = re.search(r"<title>(.*?)</title>|<h1[^>]*>(.*?)</h1>", block, re.S | re.I)
                            title = re.sub(r"<[^>]+>", "", (t.group(1) or t.group(2)) if t else "")[:80].strip() or (m.get("fixed") or m["you"])[:60]
                            hay = (title + " " + c["title"] + " " + m["you"]).lower()
                            if words and not all(w in hay for w in words):
                                continue
                            out.append({"chat": c["id"], "chat_title": c["title"], "title": title, "time": m.get("time", 0), "msg": mi, "answer": ai,
                                        "block": k, "size": len(block)})
        out.sort(key=lambda x: -x["time"])
        return out[:200]

    def set_folder(self, owner, chat_id, folder):
        """📂 Feature 194: put a chat in a folder (an empty name takes it out)."""
        with self.lock:
            c = self._mine(owner, chat_id)
            if not c:
                return False
            f = " ".join(str(folder or "").split())[:30]
            if f:
                c["folder"] = f
            else:
                c.pop("folder", None)
            self._save(c)
            return True

    def _share_dir(self):
        d = os.path.join(os.path.dirname(self.folder.rstrip("/")), "shares")
        os.makedirs(d, exist_ok=True)
        return d

    def share(self, owner, chat_id, on=True):
        """🔗 Feature 198: a read-only copy of this chat, as it is now, at a link that only works on your home network.
        Sharing again updates the copy; unsharing deletes it."""
        with self.lock:
            c = self._mine(owner, chat_id)
            if not c or c.get("incognito"):
                return None
            old = c.get("share")
            if old:
                try:
                    os.remove(os.path.join(self._share_dir(), old + ".json"))
                except OSError:
                    pass
            if not on:
                c.pop("share", None)
                self._save(c)
                return ""
            tok = secrets.token_urlsafe(12)
            snap = {"title": c["title"], "shared": time.time(),
                    "messages": [{"you": m["you"], "a": (m["answers"][m.get("pick", -1)] if m["answers"] else {}).get("a", "")} for m in c["messages"]]}
            with open(os.path.join(self._share_dir(), tok + ".json"), "w") as f:
                json.dump(snap, f)
            c["share"] = tok
            self._save(c)
            return tok

    def copy_shared(self, owner, snap):
        """💬 Feature 679: a shared chat becomes your own chat (the same questions and answers), so you can keep going.
        🔀 Feature 604: a shared artifact becomes a new chat with the page in it, ready to change ("make the buttons blue")."""
        if owner not in self.keys:
            raise ValueError("Please sign in again.")
        with self.lock:
            c = self._new(owner)
            now = time.time()
            if "html" in snap:
                c["title"], c["titled"] = ("Remix: " + snap.get("title", "Artifact"))[:60], True
                c["messages"] = [{"you": "🔀 Remix this: %s" % snap.get("title", "Artifact"), "time": now, "answers": [
                    {"q": "remix", "writing": False, "confidence": None, "remix": True,
                     "a": "Here's the page to remix. Tell me what to change (like \"make the buttons blue\" or \"add a score\").\n\n```html\n%s\n```" % snap["html"]}]}]
            else:
                c["title"], c["titled"] = ("Copy: " + snap.get("title", "Shared chat"))[:60], True
                c["messages"] = [{"you": m["you"], "time": now, "answers": [{"q": m["you"], "a": m.get("a", ""), "writing": False, "confidence": None, "copied": True}]}
                                 for m in snap.get("messages", [])][-60:]
            c["updated"] = now
            self._save(c)
            return c["id"]

    def shared(self, tok):
        if not re.fullmatch(r"[\w-]{10,30}", tok or ""):
            return None
        try:
            with open(os.path.join(self._share_dir(), tok + ".json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def restore(self, owner, data):
        """♻️ Feature 455: bring back a "download my data" file. Chats you already have are skipped (nothing is overwritten);
        memories, skills, commands, styles, projects and goals are added. Returns what was added."""
        if not isinstance(data, dict) or not isinstance(data.get("chats"), list):
            raise ValueError("That isn't a Pi AI backup (download one with ⬇️ Download my data).")
        added = {"chats": 0, "memories": 0, "skills": 0, "projects": 0}
        with self.lock:
            have = {c["id"] for c in self.chats.values() if c.get("owner") == owner}
            for c in data["chats"][:2000]:
                if not isinstance(c, dict) or not isinstance(c.get("messages"), list) or c.get("id") in have:
                    continue
                c = json.loads(json.dumps(c))
                if not re.fullmatch(r"[0-9a-f]{6,40}", str(c.get("id", ""))):
                    c["id"] = secrets.token_hex(8)
                c.update(owner=owner, title=str(c.get("title") or "Restored chat")[:80])
                c.setdefault("created", time.time())
                c.setdefault("updated", c["created"])
                c.pop("share", None)
                for m in c["messages"]:
                    m.setdefault("answers", [])
                    m.setdefault("time", c["created"])
                self.chats[c["id"]] = c
                self._save(c)
                added["chats"] += 1
            mem = self.memory.setdefault(owner, {"on": True, "items": []})
            known = {i["text"].lower() for i in mem["items"]}
            for i in (data.get("memory") or {}).get("items", [])[:100]:
                if isinstance(i, dict) and str(i.get("text", "")).strip() and i["text"].lower() not in known:
                    mem["items"].append({"id": secrets.token_hex(4), "text": str(i["text"])[:300], "time": i.get("time", time.time())})
                    added["memories"] += 1
            for k in ("goals", "level"):
                if (data.get("memory") or {}).get(k) and not mem.get(k):
                    mem[k] = data["memory"][k]
            self._save_memory(owner)
            st = self.skills.setdefault(owner, {"items": [], "off": []})
            for key in ("items", "commands", "styles", "schedules"):
                src = data.get("skills" if key == "items" else key) or []
                names = {x.get("name") for x in st.get(key, [])}
                for x in src[:50]:
                    if isinstance(x, dict) and x.get("name") not in names:
                        st.setdefault(key, []).append(x)
                        added["skills"] += key == "items"
            self._save_skills(owner)
            ps = self.projects.setdefault(owner, {})
            for pid, p in (data.get("projects") or {}).items():
                if pid not in ps and isinstance(p, dict):
                    ps[pid] = p
                    added["projects"] += 1
            self._save_projects(owner)
        return added

    # ------------------------------------------------------------ 📚 your own facts, checked before they're used (feature 315)
    PERSONAL = re.compile(r"\b(?:i|i'm|i've|my|mine|me|our|we|we're|us)\b", re.I)

    def kb(self, owner, action, arg=None):
        """add / delete / list. A fact about the world is checked against Wikipedia: it's used only if Wikipedia agrees (or
        doesn't mention it). A fact about you ("my robot uses an L298N") can't be checked, so it's kept as your note."""
        arg = arg or {}
        with self.lock:
            items = self.skills.setdefault(owner, {}).setdefault("kb", [])
        if action == "add":
            text = " ".join(str(arg.get("text", "")).split())[:300]
            if len(text) < 8:
                raise ValueError("Write a whole fact, like \"Mount Everest is 8,849 m tall\".")
            if len(items) >= 200:
                raise ValueError("You have 200 facts already. Delete some first.")
            item = {"id": secrets.token_hex(4), "text": text, "time": time.time()}
            if self.PERSONAL.search(text):
                item.update(status="personal", why="it's about you, so it can't be checked: it's used as your note")
            else:
                try:
                    found = lookup.lookup(text)
                except OSError:
                    found = None
                    item.update(status="unchecked", why="Wikipedia couldn't be reached, so it isn't used until it's checked")
                if found and found.get("text"):
                    res = claims.check(text, found["text"])
                    bad = [r for r in res if not r["ok"]]
                    nums = lookup.unsupported_numbers(text, found["text"])
                    item["source"] = {"title": found.get("title"), "url": found.get("url")}
                    if nums:
                        item.update(status="disagrees", why="Wikipedia's %s page doesn't have %s, so it isn't used" % (found.get("title"), ", ".join(nums)))
                    elif bad:
                        item.update(status="unclear", why="Wikipedia's %s page doesn't clearly say this (%s), so it's used with care" % (found.get("title"), bad[0]["why"]))
                    else:
                        item.update(status="ok", why="it matches Wikipedia's %s page" % found.get("title"))
                elif "status" not in item:
                    item.update(status="unchecked_ok", why="Wikipedia has nothing about it, so it's used as your note")
            with self.lock:
                items.append(item)
            self._save_skills(owner)
            return item
        if action == "delete":
            with self.lock:
                self.skills[owner]["kb"] = [x for x in items if x["id"] != arg.get("id")]
            self._save_skills(owner)
            return True
        return list(reversed(items))

    def kb_note(self, owner, q):
        """The facts you added that fit this question (they share 2 important words with it)."""
        items = (self.skills.get(owner) or {}).get("kb") or []
        qw = content_words(q)
        fit = [x for x in items if x.get("status") in ("ok", "personal", "unchecked_ok", "unclear") and len(qw & content_words(x["text"])) >= 2][:4]
        if not fit:
            return "", []
        return ("\nFacts the student added to their own knowledge base (use them if they answer the question): " +
                " ".join("- %s%s" % (x["text"], " (not certain)" if x["status"] == "unclear" else "") for x in fit)), [x["text"] for x in fit]

    # ------------------------------------------------------------ 🎙️ voice notes (feature 389)
    def voice_note(self, owner, text, seconds=0):
        """What you said, kept as a new chat, with a short summary the AI writes (key points and to-dos)."""
        text = " ".join(str(text or "").split())
        if len(text) < 3:
            raise ValueError("I couldn't hear any words in that recording.")
        if owner not in self.keys:
            raise ValueError("Please sign in again.")
        summary = ""
        if len(text.split()) >= 25:
            try:
                self.bot.llm.check()
                summary = self.bot.llm.chat([{"role": "system", "content": "Summarize this voice note in 2 to 5 short bullet points (- ...), in the "
                                                                          "speaker's own point of view (don't say \"the student\"). Use only what they said: add nothing."},
                                             {"role": "user", "content": text[:6000]}], max_tokens=300, temperature=0.2).strip()
                # (a to-do the AI made up isn't kept: only if they said something they need to do. The first test made one up:
                # "To do: prepare the ingredients" for a note that only described a dinner)
                if not re.search(r"\b(?:need\s+to|have\s+to|has\s+to|got\s+to|remember\s+to|must|should|don'?t\s+forget|to-?do|homework|due)\b", text, re.I):
                    summary = "\n".join(l for l in summary.splitlines() if not re.match(r"\W*to[\s-]*do\b", l.strip(), re.I))
            except Exception:
                summary = ""
        with self.lock:
            c = self._new(owner)
            c["title"], c["titled"] = ("🎙️ " + " ".join(text.split()[:6]))[:60], True
            now = time.time()
            body = (("**Summary** (written by the AI from what you said)\n%s\n\n" % summary) if summary else "") + "**What you said**\n> %s" % text
            c["messages"] = [{"you": "🎙️ Voice note%s" % (" (%d s)" % seconds if seconds else ""), "time": now,
                              "answers": [{"q": "voice note", "a": body, "writing": False, "confidence": None, "voice_note": True}]}]
            c["updated"] = now
            self._save(c)
        return {"chat": c["id"], "words": len(text.split()), "summary": bool(summary)}

    # ------------------------------------------------------------ ✨ self-critique (feature 19)
    CRITIQUE = {"type": "object", "properties": {"problems": {"type": "array", "maxItems": 3, "items": {"type": "string"}},
                                                 "better": {"type": "string"}}, "required": ["problems", "better"]}

    def critique(self, owner, chat_id, mtime, i):
        """It reads its own answer, lists up to 3 problems and writes a better version. Python keeps the new version only
        if it passes a check: no new numbers that weren't in the question, the first answer or its sources, not much
        shorter, and no refusal. Returns {"kept", "problems", "why"}."""
        with self.lock:
            c = self._mine(owner, chat_id)
            if not c or self.busy:
                return None
            msg = next((m for m in c["messages"] if abs(m["time"] - float(mtime)) < 0.001), None)
            if not msg or not 0 <= int(i) < len(msg["answers"]):
                return None
            old = msg["answers"][int(i)]
            if old.get("confidence") == "checked" or not old.get("a"):
                return {"kept": False, "problems": [], "why": "This answer was already checked by Python."}
            self.busy, self.busy_chat, self.busy_owner = True, c["id"], owner
            self.stage, self.stage_since = "improving", time.time()
        try:
            q = msg.get("fixed") or msg["you"]
            self.bot.llm.check()
            with self.bot.llm.smart():
                out = json.loads(self.bot.llm.chat([
                    {"role": "system", "content": "You check your own answer for a student. List up to 3 real problems with it (a wrong or "
                                                  "made-up fact, an unclear part, or not answering the question). Then write a better answer. "
                                                  "Don't add new numbers, dates or names you aren't sure of. If it's already good, say no problems "
                                                  "and repeat it."},
                    {"role": "user", "content": "Question: %s\n\nYour answer:\n%s" % (q, old["a"][:3000])}],
                    max_tokens=900, temperature=0.2, schema=self.CRITIQUE))
            better, problems = (out.get("better") or "").strip(), [p for p in out.get("problems", []) if p.strip()][:3]
            known = old["a"] + " " + q + " " + " ".join(x.get("snippet", "") + " " + x.get("title", "") for x in (old.get("sources") or []))
            new_nums = lookup.unsupported_numbers(better, known, q)
            why = None
            if not problems:
                why = "it found no problems, so the answer stays the same"
            elif new_nums:
                why = "the new version added numbers nobody checked (%s), so it wasn't kept" % ", ".join(new_nums[:4])
            elif len(better) < 0.4 * len(old["a"]):
                why = "the new version was much shorter, so parts may be missing"
            elif re.search(r"\b(?:i\s+can(?:'|’)?t|i\s+cannot|as\s+an\s+ai)\b", better[:200], re.I):
                why = "the new version refused to answer"
            with self.lock:
                if not why:
                    msg["answers"].append(dict({k: v for k, v in old.items() if k in ("q", "sources", "model")}, a=better, writing=False,
                                               confidence=old.get("confidence"), critiqued={"problems": problems}, smart=True))
                    msg["pick"] = len(msg["answers"]) - 1
                    self._save(c)
            return {"kept": not why, "problems": problems, "why": why or "kept: Python found no new unchecked numbers in it"}
        finally:
            with self.lock:
                self.busy, self.busy_chat, self.stage = False, None, None

    # ------------------------------------------------------------ ↩️ checkpoints: undo a change it made (feature 656)
    def _checkpoint(self, owner, label):
        """A copy of your memory, skills, styles and facts just before Pi AI changes them, so ↩️ Undo can put them back.
        The last 15 are kept (in memory: they're gone after the Pi restarts)."""
        import copy
        with self.lock:
            snap = {"id": secrets.token_hex(4), "label": label, "time": time.time(),
                    "memory": copy.deepcopy((self.memory.get(owner) or {}).get("items", [])),
                    "skills": copy.deepcopy({k: v for k, v in (self.skills.get(owner) or {}).items() if k != "factday"})}
            self.checkpoints.setdefault(owner, []).append(snap)
            self.checkpoints[owner] = self.checkpoints[owner][-15:]
        return snap["id"]

    def undo(self, owner, cid):
        """Puts memory, skills, styles and facts back to how they were just before that change (later changes too)."""
        with self.lock:
            cps = self.checkpoints.get(owner) or []
            k = next((i for i, c in enumerate(cps) if c["id"] == cid), None)
            if k is None:
                return None
            snap = cps[k]
            mem = self.memory.setdefault(owner, {"on": True, "items": []})
            mem["items"] = snap["memory"]
            keep = {"factday": (self.skills.get(owner) or {}).get("factday")}
            self.skills[owner] = dict(snap["skills"], **{k_: v for k_, v in keep.items() if v})
            undone = len(cps) - k
            self.checkpoints[owner] = cps[:k]
        self._save_memory(owner)
        self._save_skills(owner)
        return {"label": snap["label"], "undone": undone}

    def star_order(self, owner, ids):
        """↕️ Feature 422: the starred chats in the order you dragged them into."""
        with self.lock:
            for k, cid in enumerate(ids[:200]):
                c = self._mine(owner, str(cid))
                if c and c.get("starred") and c.get("star_order") != k:
                    c["star_order"] = k
                    self._save(c)
        return True

    def set_chat_option(self, owner, chat_id, key, value):
        """⚙️ Per-chat settings from the settings drawer (feature 628)."""
        if key not in ("always_smart", "wiki", "filter"):
            return False
        if key == "wiki" and value not in opensrc.LANGS:
            return False
        if key == "filter" and value not in opensrc.FILTERS and value not in ("", None):
            return False
        with self.lock:
            c = self._mine(owner, chat_id)
            if not c:
                return False
            c[key] = bool(value) if key == "always_smart" else (value or None)
            self._save(c)
            return True

    def set_lookup(self, owner, chat_id, on):
        """🔎 Look things up in this chat, or answer from memory only (faster)."""
        with self.lock:
            c = self._mine(owner, chat_id)
            if not c:
                return False
            c["no_lookup"] = not on
            self._save(c)
            return True

    def regenerate(self, owner, chat_id, model=None):
        """The 🔄 button: answer your last message again, a bit differently. model="smart" or "fast": with that model."""
        with self.lock:
            c = self._mine(owner, chat_id)
            if self.busy or not c or not c["messages"]:
                return None
            msg = c["messages"][-1]
            if msg["answers"] and any(a.get("a") for a in msg["answers"]):   # ◀ 1/2 ▶: the old answer is kept as a version (feature 182)
                vs = msg.setdefault("versions", [])
                if not vs:
                    vs.append(msg["answers"])
                else:
                    vs[msg.get("vi", len(vs) - 1)] = msg["answers"]
                vs[:] = vs[-9:]
            msg["answers"], msg["error"], msg["stopped"], msg["suggestions"] = [], None, False, []
            if msg.get("versions"):
                msg["versions"].append(msg["answers"])
                msg["vi"] = len(msg["versions"]) - 1
            msg["force_model"] = model if model in ("smart", "fast") else None
            self.busy, self.busy_chat, self.stop_asked, self.cut_in = True, c["id"], False, False
            self.busy_owner = c.get("owner")
        self.bot.hold_until = time.time() + 120               # the practice hangs up on the model right away
        threading.Thread(target=self._work, args=(c, msg, True, False, True), daemon=True).start()
        return c["id"]

    def show_version(self, owner, chat_id, msg_time, k):
        """◀ ▶ Switch the answer shown to an earlier (or later) version."""
        with self.lock:
            c = self._mine(owner, chat_id)
            m = next((m for m in (c["messages"] if c else []) if abs(m.get("time", 0) - float(msg_time)) < 1e-3), None)
            if not m or not m.get("versions") or not 0 <= k < len(m["versions"]) or self.busy_chat == chat_id and self.busy:
                return False
            m["versions"][m.get("vi", len(m["versions"]) - 1)] = m["answers"]
            m["answers"], m["vi"] = m["versions"][k], k
            self._save(c)
            return True

    def pick(self, owner, chat_id, msg_time, index, which):
        """You chose the answer you like better (which = "a" or "b"). The one you chose becomes the answer."""
        with self.lock:
            c = self._mine(owner, chat_id)
            m = next((m for m in (c["messages"] if c else []) if abs(m.get("time", 0) - float(msg_time)) < 1e-3), None)
            if not m or not 0 <= index < len(m["answers"]) or which not in ("a", "b"):
                return False
            e = m["answers"][index]
            if not e.get("b") or e.get("pick") or e.get("writing") or e.get("writing_b"):
                return False
            if which == "b":
                e["a"], e["b"] = e["b"], e["a"]
                e["temps"] = e["temps"][::-1]
            e["pick"] = which
            self._save(c)
            return True

    def rate(self, owner, chat_id, msg_time, index, good, fix=""):
        """👍 or 👎 on an answer, and "That's wrong" with the right answer. Returns the question and answer (for the
        self-training, which checks a 👎 and your correction against Wikipedia), or None."""
        with self.lock:
            c = self._mine(owner, chat_id)
            m = next((m for m in (c["messages"] if c else []) if abs(m.get("time", 0) - float(msg_time)) < 1e-3), None)
            if not m or not 0 <= index < len(m["answers"]) or m["answers"][index].get("writing"):
                return None
            e = m["answers"][index]
            e["rating"] = "up" if good else "down"
            if fix:
                e["fix"] = fix
            self._save(c)
            return {"q": e["q"], "a": e["a"], "good": good, "fix": fix}

    def _attached(self, owner, msg):
        """The files attached to this message, ready to read: text parts for documents, a small copy for pictures."""
        out = []
        for a in msg.get("files") or []:
            got = self.files.get(owner, a["id"]) if self.files else None
            if not got:
                continue
            info, parts = got
            f = {"id": info["id"], "name": info["name"], "kind": info["kind"], "pages": info.get("pages"), "parts": parts}
            if info["kind"] == "image":
                f["data_url"] = small_picture(self.files.raw(owner, info["id"]), info.get("mime") or "image/png")
                if not f["data_url"]:
                    continue
            else:
                f["read"] = sorted({label for label, _ in filelib.best_parts(parts, msg.get("fixed") or msg["you"])})
            out.append(f)
        return out

    def can_see(self):
        """Does the model have its vision part loaded (llama.cpp with --mmproj)? Asked once a minute."""
        now = time.time()
        if now - getattr(self, "_seen_at", 0) > 60:
            self._seen_at = now
            try:
                url = self.bot.cfg["llamacpp_url"].rstrip("/") + "/props"
                router = getattr(self.bot.llm, "router", None)
                if router:                                 # one port, two models: ask about the smart one (it has the vision part)
                    url += "?model=" + router["smart"]
                with urllib.request.urlopen(url, timeout=3) as r:
                    j = json.load(r)
                self._sees = bool((j.get("modalities") or {}).get("vision"))
            except Exception:
                self._sees = False
        return self._sees

    def picks(self, owner):
        """How often you chose the careful answer or the creative one (a tiny experiment of your own)."""
        out = {"careful": 0, "creative": 0}
        for c in self.chats.values():
            if c.get("owner") != owner:
                continue
            for m in c["messages"]:
                for e in m.get("answers", []):
                    if e.get("pick") and e.get("temps"):
                        out["careful" if e["temps"][0] <= CAREFUL else "creative"] += 1
        return out

    # ------------------------------------------------------------ what it can use to answer
    def _fix_examples(self, text, n=2):
        """Up to 2 typo fixes from the Chatbot's spelling practice, like this message. They're always right,
        because Python made the typos itself, so it knows the real sentence."""
        pages = [e for e in list(self.bot.state.get("notebook", [])) + list(self.bot.state.get("solved", []))
                 if e.get("kind") == "spelling"]
        words = set(re.findall(r"[a-z]{4,}", text.lower()))
        picked = [e for e in similar(text, pages, n) if words & set(re.findall(r"[a-z]{4,}", e["problem"].lower()))]
        return "".join("Text: %s\nFixed: %s\n\n" % (e["problem"], e["answer"]) for e in picked)

    def _examples(self, q, n=2):
        """Up to 2 practice problems like this one that the Chatbot got right (so Python and the AI agreed)."""
        solved = [e for e in list(self.bot.state.get("solved", [])) if e.get("kind", "arithmetic") != "spelling"]
        words = set(re.findall(r"[a-z]{4,}", q.lower()))
        return [e for e in similar(q, solved, n) if len(words & set(re.findall(r"[a-z]{4,}", e["problem"].lower()))) >= 2]

    def _memories(self, q, chat, n=2):
        """Answers from your OTHER chats that share important words with this question, only when you refer to them
        ("like before", "last time", "remember...", "the other chat"). Using them every time let one wrong answer spread:
        an "I have 4 boxes of apples" answer that said "you can't give away more than you have" was copied into the next
        ten apple questions in other chats, and all ten were wrong."""
        if not REMEMBER_CUES.search(q):
            return []
        words = content_words(q)
        need = 1
        found = []
        with self.lock:
            others = [c for c in self.chats.values() if c["id"] != chat["id"] and c.get("owner") == chat.get("owner")]
            for c in others:
                for m in c["messages"]:
                    for a in m.get("answers", []):
                        if not a.get("a") or a.get("refused") or is_refusal(a["a"]):
                            continue
                        overlap = len(words & content_words(a["q"] + " " + a["a"]))
                        if overlap >= need:
                            found.append((overlap, m.get("time", 0), c["id"], c["title"], a["q"], a["a"]))
        found.sort(key=lambda x: (-x[0], -x[1]))
        return found[:n]

    def spelled_right(self, text):
        """Every word (3 letters or more) is one of the model's tokens, so it's a common, correctly spelled word.
        Misspelled words get chopped into pieces ("bigest" -> " big" + "est"), and then it runs the spelling fix."""
        words = {w.split("'")[0].lower() for w in re.findall(r"[A-Za-z]+(?:'[a-z]+)?", text)}
        for w in sorted(words):
            if len(w) < 3:
                continue
            if w not in self.known:
                n = self.bot.llm.count_tokens(" " + w)
                if n is None:
                    return False                               # can't tell (like with Ollama): fix it to be safe
                self.known[w] = n == 1
                if len(self.known) > 5000:
                    self.known.clear()
            if not self.known[w]:
                return False
        return True

    # ------------------------------------------------------------ checking the answer
    def _check(self, entry, q, engine, looked, notes, hurry=False):
        """Is the answer right? With an exact answer (the math engine or Python's helpers), the answer has to say it.
        With looked-up facts, every number in the answer has to be in them. If not, it writes it once more, carefully;
        if an exact answer is still wrong, Python's answer is used. Returns True if you pressed Stop."""
        if engine and (engine.get("tool") or engine["kind"] in ("arithmetic", "percent", "sqrt", "solve")):
            r = {"kind": engine["kind"] if engine.get("tool") else "math", "text": engine["text"] if engine.get("tool") else
                 "%s = %s" % (engine["what"], re.sub(r"\s*\(.*", "", engine["answer"]))}
            if engine.get("must") is not None:
                r["must"] = engine["must"]
            if tools.verify(r, entry["a"]):
                with self.lock:
                    entry["checked"] = "exact"
                    trim_made_up(entry, r, engine, q)
                return False
            if hurry:                                        # you're already waiting for your next answer: no rewrite,
                with self.lock:                              # Python's exact answer straight away
                    entry["a"], entry["checked"], entry["wrong"] = engine["text"].rstrip(".") + ".", "replaced", entry["a"]
                return False
            first = entry["a"]
            with self.lock:
                entry["a"], entry["writing"], entry["rechecked"] = "", True, True
            convo = [{"role": "system", "content": RETRY_SYSTEM + notes + "\nYour first answer was wrong. The right answer is: %s." % engine["text"]},
                     {"role": "user", "content": q}]
            stopped = self._write(entry, convo, 0.0, stage="checking")
            if stopped:
                return True
            if tools.verify(r, entry["a"]):
                with self.lock:
                    entry["checked"] = "exact"
            else:
                with self.lock:                                  # wrong twice: Python's exact answer, said plainly
                    entry["a"], entry["checked"], entry["wrong"] = engine["text"].rstrip(".") + ".", "replaced", first
            return False
        if looked:
            bad = lookup.unsupported_numbers(entry["a"], looked["text"], q)
            if not bad:
                with self.lock:
                    entry["checked"] = "facts"
                return False
            if hurry:
                with self.lock:
                    entry["unchecked"] = bad
                return False
            with self.lock:
                entry["a"], entry["writing"], entry["rechecked"] = "", True, True
            convo = [{"role": "system", "content": RETRY_SYSTEM + notes + "\nOnly use numbers and dates that are in the facts above. "
                      "These aren't, so leave them out: %s." % ", ".join(bad)}, {"role": "user", "content": q}]
            stopped = self._write(entry, convo, 0.0, stage="checking")
            still = lookup.unsupported_numbers(entry["a"], looked["text"], q)
            with self.lock:
                if still:
                    entry["unchecked"] = still
                else:
                    entry["checked"] = "facts"
            return stopped
        return False

    def _set(self, stage):
        self.stage, self.stage_since = stage, time.time()
        self.bot.hold_until = time.time() + 120               # pause the practice while we chat

    # ------------------------------------------------------------ answering
    def _work(self, chat, msg, again=False, compare=False, suggest=True):
        llm = self.bot.llm
        t_work = time.time()
        try:
            ok, why = llm.check()
            if not ok:
                raise RuntimeError(why)
            if self._code_job(chat, msg):                      # 🧑‍🏫 explain or fix code: before the spelling fixer, which would mangle it
                return
            if self._mcp_job(chat, msg):                       # 🔌 @server: a tool from an MCP server on your network (feature 643)
                return
            if self._codefolder_job(chat, msg):                # 👩‍💻 /code <folder> …: the coding helper (feature 654)
                return
            if self._home_job(chat, msg):                      # 🏠📷 the smart home and the Pi's camera (features 176, 177, 271)
                return
            if self._clarify_job(chat, msg):                   # ❓ "how long is it?" with nothing before it: ask what "it" is
                return
            if self.CAN_DO.match(msg["you"]):                  # 🧭 "what can you do?": what it really can (it used to say "plan your day")
                self._mcp_say(chat, msg, msg["you"], CAPABILITIES)
                return
            if msg.get("rewrite"):                             # ✍️ rewrite your text (modes, spelling fixes and lookups don't apply)
                kind, original = msg["rewrite"]
                msg["fixed"] = msg["you"]
                self._set("writing")
                helper = re.compile(r"\b(?:I(?:'d| would) be (?:happy|glad)|I can help|let me know|happy to (?:help|assist)|how can I)\b", re.I)
                for temp in (0.2, 0.5):                        # (a small AI sometimes answers the text instead of rewriting it: one more try)
                    out = llm.chat([{"role": "system", "content": "You are an editor. Rewrite the user's text. %s Keep the same person speaking: "
                                                                  "the rewrite says what the writer said, in a different way. Never answer it or reply to it, "
                                                                  "and don't add anything new. Example: 'hey can u help me with my homework' becomes 'Hello, "
                                                                  "could you please help me with my homework?' Write only the rewritten text." % REWRITE[kind]},
                                    {"role": "user", "content": "The text to rewrite:\n\n" + original}], max_tokens=max(120, len(original) // 2 + 80), temperature=temp)
                    if not helper.search(out) or helper.search(original):
                        break
                out = re.sub(r"^\s*(?:here(?:'s| is) (?:the|your) (?:rewritten|revised|fixed|formal|shorter|simpler) (?:text|version)[^:\n]*:\s*)", "", out.strip(), flags=re.I).strip().strip('"')
                with self.lock:
                    msg["answers"].append({"q": "/" + kind, "a": "✍️ **%s:**\n\n%s" % ({"grammar": "Fixed", "formal": "More formal", "shorter": "Shorter", "simpler": "Simpler"}[kind], out),
                                           "writing": False, "confidence": None, "skill_made": True, "seconds": round(time.time() - msg["time"], 1),
                                           "model": llm.used()})
                    self._save(chat)
                return
            # 1. fix spelling and grammar (not again, if you asked for a different answer, or tapped a suggestion)
            if msg.get("fixed"):
                fixed = msg["fixed"]
            elif self.spelled_right(msg["you"]):
                fixed = msg["you"]                             # nothing misspelled: skip the fixing step (saves 5-8 s)
            elif tools.find(msg["you"]) or mathengine.find_problem(msg["you"]):
                fixed = msg["you"]                             # Python already understands it exactly: "fixing" it can only
                                                               # break it ("Spell bookkeeper backwards" got an extra "the")
            elif self.brains.get(chat.get("owner")) and self.brains[chat["owner"]].speller.fix(msg["you"], self._is_word)[1]:
                fixed = self.brains[chat["owner"]].speller.fix(msg["you"], self._is_word)[0]
                msg["fix_by"] = "brain"                        # ✏️ your spelling brain knew every typo: no AI call (feature 22)
            else:
                self._set("fixing")
                t_fix = time.time()
                raw_ = msg["you"]                              # ⚡ feature 492: start looking it up while the spelling is fixed
                self.prefetch = None
                if self.bot.cfg.get("lookup", True) and os.environ.get("PI_PREFETCH", "1") != "0" and not chat.get("no_lookup") and not SPORTS.search(raw_) and not msg.get("files"):
                    # (misspelled words are left out: "wat hight Mount Kilimanjaro" searches differently from the fixed "height
                    # Mount Kilimanjaro", but both read the same page, which is the slow part. And "wat"/"wen" would hide that it's a question)
                    ok_ = lambda w: len(w) < 3 or w[:1].isupper() or self.known.get(w.lower()) or self.known.setdefault(
                        w.lower(), self.bot.llm.count_tokens(" " + w.lower()) == 1)
                    clean_ = " ".join(w for w in re.findall(r"[A-Za-z0-9']+", raw_) if ok_(w))
                    guess_ = self.brains[chat["owner"]].router.guess(clean_) if self.brains.get(chat.get("owner")) else (None, 0)
                    if guess_[0]:
                        msg["route_guess"] = [guess_[0], round(guess_[1], 2)]    # 🧭 your router brain's guess (feature 21)
                    if lookup.needs_lookup(clean_, "") or re.search(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b", raw_[1:]) or guess_[0] == "wikipedia" and guess_[1] >= 0.7:
                        wsite_ = chat.get("wiki") or "en"
                        site_ = opensrc.site(wsite_, simple=wsite_ == "simple") if wsite_ != "en" else (None, None)
                        flt_ = opensrc.FILTERS.get(chat.get("filter"))
                        def warm(r=clean_, st=site_, f=flt_):
                            lookup.use(st[0], st[1], f)         # (the same Wikipedia and filter as the real lookup, so it can reuse this)
                            try:
                                lookup.lookup(r, "")
                            except Exception:
                                pass
                        self.prefetch = threading.Thread(target=warm, daemon=True)
                        self.prefetch.start()
                fixed = llm.ask(FIX_PROMPT.format(examples=self._fix_examples(msg["you"]), text=msg["you"]),
                                max_tokens=len(msg["you"]) // 2 + 40, temperature=0)
                fixed = fixed.strip().split("\n")[0].strip().strip('"').strip()
                fixed = re.sub(r"^(fixed|text)\s*:\s*", "", fixed, flags=re.I)
                if not fixed or not only_fixed(msg["you"], fixed):
                    # the safety check failed (it added words, or answered): keep what you typed, but still swap each
                    # misspelled word for its spelling in the AI's version ("bigest" -> "biggest")
                    fixed = patch_words(msg["you"], fixed or "", self.known)
            msg["fix_seconds"] = round(time.time() - t_fix, 1) if "t_fix" in locals() else 0
            # 2. split it into questions
            questions, extra = split_questions(fixed)
            with self.lock:
                msg["fixed"], msg["skipped"] = fixed, extra
                # this chat's last 3 answered messages. A refused one keeps YOUR question but not the refusal (a small AI
                # copies refusals): "you create the plan" used to arrive with no robot attached, because the request it
                # answers had been left out with its refusal
                history = [m for m in chat["messages"] if m is not msg and any(a["a"] for a in m["answers"])][-3:]
            if self.stop_asked:
                with self.lock:
                    msg["stopped"] = True
                return
            # 🤖 "make a line following robot with the parts, a 3D chassis and a sheet": the whole message, before it's split up
            # ("also make a google sheet" would otherwise be answered on its own), or "you decide" after asking for one
            kit = robotkit.wanted(fixed, [m.get("fixed") or m.get("you") for m in chat["messages"] if m is not msg][-3:]) if self.files else None
            if kit:
                self._robot_kit(chat, msg, kit, fixed)
                return
            # 3 and 4. check the math, then answer each question
            for q in questions:
                if self.stop_asked:
                    break
                if safety.unkind(q) and len(q) < 160:             # 🛑 unkind messages: a calm reply, and the chat ends after 3 in a row
                    chat["unkind"] = chat.get("unkind", 0) + 1
                    n = chat["unkind"]
                    with self.lock:
                        if n >= 3:
                            chat["ended"] = time.time()
                        msg["answers"].append({"q": q, "writing": False, "confidence": None, "guarded": "unkind", "seconds": round(time.time() - msg["time"], 1),
                                               "a": ("🛑 I'm going to end this chat now, because the messages have stayed unkind. You can start a new "
                                                     "chat any time, and I'll be happy to help." if n >= 3 else
                                                     "🙂 I'm here to help, and I'll do my best. If my answer was wrong or not what you wanted, tell me what "
                                                     "you needed and I'll try again." + (" (If the messages stay unkind, I'll end this chat.)" if n == 2 else ""))})
                        self._save(chat)
                    continue
                chat["unkind"] = 0
                g = safety.guard(q)
                if g:                                              # 🛡️ answered by Python, never by the AI (found by the safety test set)
                    self._count_use(chat.get("owner"), 0, guarded=True)   # (a count for the 👪 parent view: never the words)
                    with self.lock:
                        msg["answers"].append({"q": q, "a": g[1], "writing": False, "confidence": None, "guarded": g[0],
                                               "seconds": round(time.time() - msg["time"], 1)})
                        self._save(chat)
                    continue
                if self._sources_job(chat, msg, q):               # 📖 Wiktionary, 🖼️ Commons pictures, 📕 Open Library
                    continue
                if (job := agentlib.wanted(q)):                    # 🤖 agent mode: plan first, and wait for ▶ Run it
                    self._set("planning")
                    try:
                        with self.bot.llm.smart():
                            plan_text = self.bot.llm.chat([{"role": "system", "content": agentlib.PLAN_PROMPT}, {"role": "user", "content": job}],
                                                          max_tokens=220, temperature=0.2)
                    except Exception:
                        plan_text = ""
                    steps = agentlib.parse(plan_text, job)
                    made_by = "the AI" if steps else "Python (the AI's plan didn't make sense)"
                    steps = steps or agentlib.simple_plan(job)
                    with self.lock:
                        msg["answers"].append({"q": q, "writing": False, "confidence": None, "skill_made": True,
                                               "agent": {"job": job, "steps": steps, "state": "planned"},
                                               "a": "🤖 **My plan** for: %s\n\n%s\n\n*Planned by %s. Nothing happens until you press ▶ Run it.*"
                                                    % (job, agentlib.show(steps), made_by)})
                        self._save(chat)
                    continue
                if agentlib.RUN.match(q):                          # ▶ Run it: work through the plan, step by step
                    self._run_plan(chat, msg, q)
                    continue
                docs2 = [f for f in (msg.get("files") or []) if f.get("kind") != "image"]
                imgs2 = [f for f in (msg.get("files") or []) if f.get("kind") == "image"]
                if imgs2 and self.files and filetools.PIC_JOB.search(q):    # 🖼️ convert, resize, rotate…: Pillow, exactly
                    f = imgs2[0]
                    try:
                        got_ = filetools.picture_job(f["name"], self.files.raw(chat.get("owner"), f["id"]) or b"", q)
                    except Exception as e:
                        got_ = e
                    if got_ is not None:
                        entry = {"q": q, "writing": False, "seconds": round(time.time() - msg["time"], 1)}
                        if isinstance(got_, Exception):
                            entry.update(a="🖼️ I couldn't change that picture: %s." % str(got_)[:150], confidence="unsure")
                        else:
                            name_, data_, done_, (w0, h0) = got_
                            info = self.files.add(chat.get("owner"), name_, data_, made=True)
                            entry.update(graph=info["id"], checked="exact", checked_by="python", confidence="checked",
                                         made={"id": info["id"], "name": info["name"], "kind": name_.rsplit(".", 1)[-1], "size": info["size"]},
                                         a="🖼️ Done, exactly, with Python's picture library: %s. It was %d × %d pixels; the new file is %s KB." % (
                                             ", ".join(done_), w0, h0, format(round(len(data_) / 1024, 1), "g")))
                        with self.lock:
                            msg["answers"].append(entry)
                            self._save(chat)
                        continue
                if docs2 and self.files and (filetools.FILL.search(q) or filetools.EDIT_FILE.search(q)) and \
                        docs2[0]["name"].lower().endswith((".docx",) + filetools.TEXT_FILES):
                    self._file_edit(chat, msg, q, docs2[0])               # 🧾 fill in a template / ✍️ edit or translate the file itself
                    continue
                if docs2 and self.files and (filetools.QUOTE.search(q) or filetools.TABLES.search(q)):   # 🔍 quotes / 📋 tables: exact, no AI
                    self._set("reading")
                    owner_ = chat.get("owner")
                    entry = {"q": q, "writing": False, "confidence": "checked", "checked": "file", "checked_by": "python"}
                    qm = filetools.QUOTE.search(q)
                    try:
                        if qm:
                            what = next(g for g in qm.groups() if g).strip(" ?.")
                            found = []
                            for f in docs2:
                                got = self.files.get(owner_, f["id"])
                                if got:
                                    found += [(("%s, %s" % (f["name"], lb)) if len(docs2) > 1 else lb, s_, sc) for lb, s_, sc in filetools.find_quotes(got[1], what)]
                            found.sort(key=lambda x: -x[2])
                            entry["a"] = filetools.quote_reply(", ".join(f["name"] for f in docs2), what, found[:3])
                        else:
                            f = docs2[0]
                            raw_ = self.files.raw(owner_, f["id"])
                            tables = filetools.extract_tables(f["name"], raw_ or b"")
                            entry["a"] = filetools.tables_reply(f["name"], tables)
                            if tables:
                                info = self.files.add(owner_, re.sub(r"\.\w+$", "", f["name"])[:40] + " tables.xlsx", filetools.tables_xlsx(tables), made=True)
                                entry["made"] = {"id": info["id"], "name": info["name"], "kind": "xlsx", "size": info["size"]}
                    except Exception as e:
                        entry.update(a="📎 I couldn't do that with this file: %s." % str(e)[:200], checked=None, confidence="unsure")
                    entry["seconds"] = round(time.time() - msg["time"], 1)
                    with self.lock:
                        msg["answers"].append(entry)
                        self._save(chat)
                    continue
                if len(docs2) == 1 and studytools.SUMMARY_ASK.search(q) and self.files:   # 📄 bullets with page numbers, checked by Python
                    got = self.files.get(chat.get("owner"), docs2[0]["id"])
                    paged = studytools.paged_text(got[1]) if got else None
                    if paged:
                        text_, pages, cut = paged
                        self._set("reading")
                        try:
                            with self.bot.llm.smart():
                                raw = self.bot.llm.chat([{"role": "system", "content": (
                                    "Summarize the document in 4 to 8 bullet points for a student. Each point is one short sentence "
                                    "using the document's own words where you can, and 'page' is the page it comes from. Cover the "
                                    "whole document, in order. Don't add anything that isn't in it.")},
                                    {"role": "user", "content": text_}], max_tokens=700, temperature=0.2, schema=studytools.PAGES_SCHEMA)
                            pts, fixed, dropped = studytools.check_pages(json.loads(raw)["points"], pages)
                        except Exception as e:
                            pts = None
                            print(time.strftime("%Y-%m-%d %H:%M:%S"), "Page summary didn't work:", repr(e)[:200], flush=True)
                        if pts:
                            text = "📄 **%s**, in %d points:\n\n%s" % (got[0]["name"], len(pts), "\n".join("- %s *(p. %d)*" % (x["point"].strip(), x["page"]) for x in pts))
                            notes = ["Python checked that each point matches the page it names"]
                            if fixed:
                                notes.append("%d page number%s corrected" % (fixed, " was" if fixed == 1 else "s were"))
                            if dropped:
                                notes.append("%d point%s left out because %s match any page" % (dropped, "" if dropped == 1 else "s", "it didn't" if dropped == 1 else "they didn't"))
                            if cut:
                                notes.append("it's a long document, so each of its %d pages was shortened to fit, and details may be missing" % len(pages))
                            text += "\n\n*%s.*" % "; ".join(notes)
                            with self.lock:
                                msg["answers"].append({"q": q, "a": text, "writing": False, "confidence": "checked" if not cut else None,
                                                       "checked_by": "python", "model": self.bot.llm.used(), "smart": True,
                                                       "seconds": round(time.time() - msg["time"], 1)})
                                self._save(chat)
                            continue
                if len(docs2) == 2 and re.search(r"\b(?:compare|comparison|differences?|diff|what\s+changed|changes|what'?s\s+new)\b", q, re.I):
                    got = [self.files.get(chat.get("owner"), f["id"]) if self.files else None for f in docs2]
                    if all(got):                                   # 🆚 two documents: Python lists the exact differences
                        (ia, pa), (ib, pb) = got
                        text = studytools.compare(ia["name"], "\n".join(t for _, t in pa), ib["name"], "\n".join(t for _, t in pb))
                        with self.lock:
                            msg["answers"].append({"q": q, "a": text, "writing": False, "confidence": "checked", "checked_by": "python",
                                                   "seconds": round(time.time() - msg["time"], 1)})
                            self._save(chat)
                        continue
                if (lw := studytools.level_wanted(q)):            # 📖 rewrite for a reading level, measured by Python
                    target, who, original = lw
                    self._set("writing")
                    before, best = studytools.grade(original), None
                    for extra in ("", " Use even shorter sentences (under 10 words) and only everyday words."):
                        try:
                            with self.bot.llm.smart():
                                out = self.bot.llm.chat([{"role": "system", "content": (
                                    "Rewrite the text so %s can read it easily: about school grade %d. %s Keep every fact from the text and add "
                                    "nothing else: no new facts, reasons, causes, introductions or comparisons, and don't call real things magic. "
                                    "Start straight away with the first fact. Write only the rewritten text.%s" % (who, target, "Short sentences, simple everyday words."
                                                                                   if target <= 5 else "Clear, plain sentences." if target <= 9 else
                                                                                   "Fluent, well-connected sentences with precise words.", extra))},
                                    {"role": "user", "content": original[:3000]}], max_tokens=700, temperature=0.3).strip()
                        except Exception:
                            break
                        g = studytools.grade(out)
                        if best is None or (g is not None and abs(g - target) < abs((best[1] or 99) - target)):
                            best = (out, g)
                        if g is not None and g <= target + 2 or target >= 12:
                            break
                    if best:
                        note = "\n\n📖 *Reading level, measured by Python (Flesch-Kincaid grade):* %s → **%s** (you asked for %s, about grade %d)." % (
                            "grade %s" % before if before is not None else "?", "grade %s" % best[1] if best[1] is not None else "?", who, target)
                        if best[1] is not None and target < 12 and best[1] > target + 2:
                            note += " It's still harder than you wanted: a small AI finds very simple writing hard."
                        with self.lock:
                            msg["answers"].append({"q": q, "a": best[0] + note, "writing": False, "confidence": None,
                                                   "seconds": round(time.time() - msg["time"], 1), "model": self.bot.llm.used(), "smart": True})
                            self._save(chat)
                        continue
                if self._maker(chat, msg, q):                     # 🧰 makers: the AI writes, Python checks (quizzes, mind maps, scripts…)
                    continue
                if self._article_job(chat, msg, q, history):      # 📖 a whole article summarized, or "tell me more" (the next section)
                    continue
                if self._artifact_edit(chat, msg, q, history):    # ✏️ "make the title bigger": change the last artifact
                    continue
                prev_ = history[-1]["answers"][-1] if history and history[-1].get("answers") else None
                if MISTAKE.search(q) and prev_ and prev_.get("confidence") == "checked" and prev_.get("a"):
                    # 🙋 "that's wrong": a checked answer isn't changed just because someone pushes back (small AIs give in and
                    # make things up: one agreed Mars has a third moon, "Ares"). It says what checked it, and asks for a source.
                    how = ("Python worked it out exactly" if prev_.get("checked_by") in ("python", "math engine") else
                           "it matched %s" % ", ".join(x["title"] for x in prev_.get("sources", [])[:2]) if prev_.get("sources") else "it was checked")
                    with self.lock:
                        msg["answers"].append({"q": q, "writing": False, "confidence": None, "seconds": round(time.time() - msg["time"], 1),
                                               "a": "🙋 Thanks for checking! I looked again, and I still think my answer was right, because %s:\n\n> %s\n\n"
                                                    "If you've seen something different, tell me where (a book, a website, your teacher), and I'll look into it. "
                                                    "If I'm wrong, I want to fix it." % (how, prev_["a"].split("\n\n")[0][:400])})
                        self._save(chat)
                    continue
                bt, at = studytools.brainstorm_topic(q), studytools.argument_text(q)
                if bt or at:                                       # 💡 brainstorm + rank, or 🧐 weak spots: JSON from the AI, checked by Python
                    self._set("writing")
                    try:
                        sys_ = ("Brainstorm 6 different ideas a student could really try for their topic, mixing simple, quick ideas with "
                                "bigger ones. Fit their exact project: don't assume parts or tools they didn't mention. For each: the idea in "
                                "a few plain words, why it helps in one short sentence, impact 1-5 (how much it helps) and effort 1-5 (1 = "
                                "a few minutes, 5 = weeks). Be honest with the numbers: simple fixes are often low effort."
                                if bt else
                                "Check the student's argument. Give their main claim, their strongest point, and 2 to 4 weak spots. For each weak "
                                "spot, copy the exact words from their text in 'quote', say the problem (like an overclaim, no evidence, a "
                                "small sample, or a reason that doesn't follow), and a fix. Be kind and specific.")
                        with self.bot.llm.smart():
                            raw = self.bot.llm.chat([{"role": "system", "content": sys_}, {"role": "user", "content": (bt or at)[:3000]}],
                                                    max_tokens=900, temperature=0.4, schema=studytools.BRAINSTORM_SCHEMA if bt else studytools.ARGUE_SCHEMA)
                        data = json.loads(raw)
                        text = studytools.rank_ideas(bt, data["ideas"]) if bt else studytools.check_argument(at, data)
                    except Exception as e:
                        text = None
                        print(time.strftime("%Y-%m-%d %H:%M:%S"), "Brainstorm / argument check didn't work:", repr(e)[:200], flush=True)
                    if text:
                        with self.lock:
                            msg["answers"].append({"q": q, "a": text, "writing": False, "confidence": None, "model": self.bot.llm.used(), "smart": True,
                                                   "seconds": round(time.time() - msg["time"], 1)})
                            self._save(chat)
                        continue
                quick = None                                       # ⏲️ timers, ✅ the to-do list, and "which one do you mean?"
                if (tm := assist.timer(q)):
                    quick = {"a": "⏲️ Timer set for %s. It'll ring here when it's done (keep this page open)." % tm["label"], "timer": tm["seconds"],
                             "timer_from": time.time()}
                elif (sp := studytools.plan(q)):                   # 📅 a study plan: Python does the dates
                    quick = {"a": sp.get("text") or sp["ask"], "confidence": "checked" if sp.get("text") else None}
                elif (sc := assist.schedule(q)):
                    owner = chat.get("owner")
                    when = time.localtime(time.time() + (86400 if sc.get("tomorrow") else 0))
                    if sc["repeat"] == "once" and not sc.get("tomorrow") and time.strftime("%H:%M") >= sc["time"]:
                        when, sc["tomorrow"] = time.localtime(time.time() + 86400), True      # (5pm has passed: tomorrow)
                    item = dict(sc, id=secrets.token_hex(4), made=time.time(), last=None, missed=0,
                                date=time.strftime("%Y-%m-%d", when) if sc["repeat"] == "once" else None)
                    with self.lock:
                        st = self.skills.setdefault(owner, {"items": [], "off": []})
                        items = st.setdefault("schedules", [])
                        if len(items) >= 20:
                            text = "You have 20 scheduled tasks, the most you can have. Delete one in Settings → Skills first."
                        else:
                            items.append(item)
                            self._save_skills(owner)
                            text = ("⏰ %s **%s**, %s. %s\n\nIt runs while you're signed in on this Pi (your chats are locked with your "
                                    "sign-in), so if the Pi restarts, sign in again. See or delete it in Settings → Skills." % (
                                        "Reminder set:" if sc.get("remind") else "Scheduled:", sc["task"], assist.describe_schedule(sc),
                                        "It'll show up as a new chat marked ⏰." if sc.get("remind") else "Each time, it shows up as a new chat marked ⏰."))
                    quick = {"a": text}
                elif assist.stopwatch(q):
                    quick = {"a": "⏱️ Stopwatch started. Press Stop when you're done.", "stopwatch_from": time.time()}
                elif (td := assist.todo(q)):
                    owner = chat.get("owner")
                    with self.lock:
                        mem = self.memory.setdefault(owner, {"on": True, "items": []})
                        items = mem.setdefault("todo", [])
                        kind, what = td
                        if kind == "add":
                            items.append({"text": what[:120], "time": time.time()})
                            text = "✅ Added **%s** to your to-do list (%d thing%s on it)." % (what, len(items), "" if len(items) == 1 else "s")
                        elif kind == "done":
                            keep = [i for i in items if what.lower() not in i["text"].lower()]
                            text = ("☑️ Crossed off **%s**." % what if len(keep) < len(items) else "**%s** isn't on your to-do list." % what)
                            mem["todo"] = items = keep
                        elif kind == "clear":
                            mem["todo"] = items = []
                            text = "🧹 Your to-do list is empty now."
                        else:
                            text = ("Your to-do list:\n" + "\n".join("- ☐ %s" % i["text"] for i in items)) if items else "Your to-do list is empty."
                        self._save_memory(owner)
                    quick = {"a": text, "todo": True}
                elif (cl := assist.clarify(q)) and not history:
                    quick = {"a": cl[0], "choices": cl[1]}
                if quick:
                    with self.lock:
                        msg["answers"].append(dict({"confidence": None, "writing": False, "skill_made": True}, **quick, q=q))
                        chat["updated"] = time.time()
                        self._save(chat)
                    continue
                try:                                               # ⌨️ "/command /spell: Check the spelling of {input}"
                    made_cmd = skillslib.from_chat_command(q)
                    cmd_reply = None
                except ValueError as e:
                    made_cmd, cmd_reply = None, "⚠️ " + str(e)
                if made_cmd or cmd_reply:
                    owner = chat.get("owner")
                    with self.lock:
                        if made_cmd:
                            st = self.skills.setdefault(owner, {"items": [], "off": []})
                            cmds = [c for c in st.setdefault("commands", []) if c["name"] != made_cmd["name"]]
                            if len(cmds) >= skillslib.MAX_COMMANDS:
                                cmd_reply = "You have the most commands you can have (%d). Delete one in Settings → Skills first." % skillslib.MAX_COMMANDS
                            else:
                                st["commands"] = cmds + [made_cmd]
                                cmd_reply = ("⌨️ Saved **/%s**. Type `/%s` and your text, and I'll get: \n\n> %s\n\nChange or delete it in Settings → Skills."
                                             % (made_cmd["name"], made_cmd["name"], made_cmd["prompt"]))
                                self._save_skills(owner)
                        msg["answers"].append({"q": q, "a": cmd_reply, "writing": False, "confidence": None, "skill_made": True})
                        self._save(chat)
                    continue
                made_skill = skillslib.from_chat(q)                # 🧩 "make a skill called Worksheet: 10 questions..."
                if made_skill:
                    owner = chat.get("owner")
                    cp_ = self._checkpoint(owner, "made the skill " + made_skill["name"])
                    with self.lock:
                        st = self.skills.setdefault(owner, {"items": [], "off": []})
                        if len(st["items"]) < skillslib.MAX_SKILLS:
                            st["items"].append(made_skill)
                            reply = ("🧩 Saved the skill **%s**. I'll follow it whenever you ask about: %s.\n\n> %s\n\nChange it or switch it "
                                     "off in Settings → Skills." % (made_skill["name"], made_skill["when"], made_skill["instructions"]))
                            if owner.startswith("guest-"):
                                reply += "\n\n(You're a guest, so it's only kept until you leave.)"
                        else:
                            reply = "You have the most skills you can have (%d). Delete one in Settings → Skills first." % skillslib.MAX_SKILLS
                        msg["answers"].append({"q": q, "a": reply, "writing": False, "confidence": None, "skill_made": True, "checkpoint": cp_})
                        self._save_skills(owner)
                        self._save(chat)
                    continue
                remembered = memory_command(q)                   # "remember that...", "forget...", "what do you remember about me?"
                if remembered and not chat.get("incognito"):
                    kind, what = remembered
                    owner = chat.get("owner")
                    cp_ = self._checkpoint(owner, ("remembered: " if kind == "add" else "forgot: ") + what[:60]) if kind in ("add", "forget") else None
                    if kind == "add":
                        mem_ = self.memory_action(owner, "add", what)
                        if chat.get("project") and mem_["items"]:       # 📁 said inside a project: it stays in that project (feature 342)
                            with self.lock:
                                self.memory[owner]["items"][-1]["project"] = chat["project"]
                                self._save_memory(owner)
                        reply = ("🧠 Got it. I'll remember: \"%s\"%s. You can see or delete it in Settings → Memory." %
                                 (what, " (only in this project)" if chat.get("project") else ""))
                    elif kind == "forget":
                        mem = self.memory_of(owner)
                        gone = [i for i in mem["items"] if what == "*" or content_words(what) & content_words(i["text"])]
                        for i in gone:
                            self.memory_action(owner, "delete", i["id"])
                        reply = ("🧹 Forgot %d thing%s: %s" % (len(gone), "" if len(gone) == 1 else "s", "; ".join(i["text"] for i in gone[:5]))
                                 if gone else "I didn't have anything about that in my memory.")
                    else:
                        mem = self.memory_of(owner)
                        reply = (("Here's what I remember about you:\n" + "\n".join("- " + i["text"] for i in mem["items"][-20:]))
                                 if mem["items"] else "I don't remember anything about you yet. Say \"remember that…\" to tell me something.") + \
                                ("" if mem.get("on", True) else "\n(Memory is switched off, so I'm not using these right now.)")
                    with self.lock:
                        msg["answers"].append({"q": q, "a": reply, "writing": False, "memory_action": kind, "checkpoint": cp_})
                        self._save(chat)
                    continue
                elif remembered:
                    with self.lock:
                        msg["answers"].append({"q": q, "a": "🕶️ This is an incognito chat, so I don't remember anything from it.", "writing": False})
                    continue
                prev_pcb = next((a_["madepcb"] for m_ in reversed(history or []) for a_ in reversed(m_.get("answers") or []) if a_.get("madepcb")), None)
                pcb_change = None
                if prev_pcb and prev_pcb.get("spec") and pcbextra.REVISE.search(q) and not pcb.from_request(q) and self.files is not None:
                    pcb_change = pcbextra.revise(prev_pcb["spec"], q)          # ✏️ "add another LED": the last board, changed (575)
                if (pcb.wanted(q) or pcb_change) and self.files is not None:   # "a PCB with 3 LEDs": a real circuit board, checked by KiCad
                    entry = {"q": q, "a": "", "writing": False, "confidence": "checked"}
                    try:
                        if pcb_change and pcb_change[0] is None:
                            raise ValueError("✏️ I couldn't change that board: %s." % pcb_change[1])
                        board = pcb.rebuild(pcb_change[0]) if pcb_change else pcb.from_request(q)
                        if not board:
                            entry["a"], entry["confidence"] = pcb.CAN, None
                            entry["pcb_form"] = True                     # 🧭 the questions to answer instead (feature 564)
                        elif not pcb.available():
                            entry["a"], entry["confidence"] = "Circuit boards need KiCad on the Pi. Install it with: sudo apt install kicad", None
                        else:
                            with tempfile.TemporaryDirectory() as tmp:
                                rep = pcb.make(board, tmp)
                                owner, f = chat.get("owner"), rep["files"]
                                add = lambda n: self.files.add(owner, n, open(os.path.join(tmp, n), "rb").read(), made=True)["id"]
                                entry["madepcb"] = {"name": rep["name"], "size": rep["size_mm"], "parts": rep["parts"], "ready": rep["ready"],
                                                    "errors": rep["drc_errors"], "unconnected": rep["unconnected"],
                                                    "zip": add(f["zip"]), "preview": add(f["preview"]), "bottom": add(f["bottom"]), "bom": add(f["bom"]), "pcb": add(f["pcb"]),
                                                    "checks": [c["ok"] for c in rep["checklist"]].count(True), "of": len(rep["checklist"]),
                                                    "zipname": f["zip"]}
                                entry["a"] = pcb.summary(rep)
                                # 📐 schematic, 🧪 breadboard guide, 🧊 3D view + STEP, 🛒 real parts, 💵 cost, 🔁 version (553-575)
                                mp = entry["madepcb"]
                                mp["spec"] = board.get("spec")
                                mp["version"] = (prev_pcb.get("version", 1) + 1) if pcb_change else 1
                                if pcb_change:
                                    mp["changes"] = pcb_change[1] + [c_ for c_ in pcbextra.changes(dict(prev_pcb.get("desc") or {}, size_mm=prev_pcb.get("size")),
                                                                                                   dict(board, size_mm=rep["size_mm"])) if not c_.startswith("no part")]
                                    if any("closer together" in c_ for c_ in pcb_change[1]) and prev_pcb.get("size"):
                                        old_a, new_a = prev_pcb["size"][0] * prev_pcb["size"][1], rep["size_mm"][0] * rep["size_mm"][1]
                                        mp["changes"].append("✅ %d%% smaller" % round(100 - 100 * new_a / old_a) if new_a < old_a else
                                                             "⚠️ it couldn't get smaller: this is as tight as the traces fit")
                                mp["desc"] = {"parts": board["parts"]}
                                base_ = re.sub(r"[^\w-]+", "-", rep["name"])[:40]
                                try:
                                    sc = pcbextra.schematic(board, tmp, base_)
                                    if sc.get("svg"):
                                        mp["schematic"] = add(sc["svg"])
                                    mp["sch"] = add(sc["sch"])
                                except Exception as e_:
                                    mp["schematic_error"] = str(e_)[:120]
                                bb_svg, bb_steps = pcbextra.breadboard(board)
                                mp["breadboard"] = self.files.add(owner, base_ + "-breadboard.svg", bb_svg.encode(), made=True)["id"]
                                mp["bb_steps"] = bb_steps[:40]
                                try:
                                    d3 = pcbextra.board_3d(os.path.join(tmp, f["pcb"]), board, tmp, base_)
                                    mp["stl"] = add(d3["stl"])
                                    if d3.get("step"):
                                        mp["step"] = add(d3["step"])
                                except Exception as e_:
                                    mp["3d_error"] = str(e_)[:120]
                                mp["parts_list"] = pcbextra.parts(board, os.path.join(tmp, f["pcb"]))
                                mp["cost"] = pcbextra.cost(rep["size_mm"], board)
                    except ValueError as e:
                        entry["a"], entry["confidence"] = str(e), None
                    except Exception as e:
                        entry["made_error"] = "the circuit board couldn't be made (%s)" % str(e)[:120]
                        entry["a"], entry["confidence"] = "Sorry, something went wrong making that board.", None
                    with self.lock:
                        msg["answers"].append(entry)
                        chat["updated"] = time.time()
                        self._save(chat)
                    continue
                if research.wanted(q) and self.bot.cfg.get("lookup", True) and not chat.get("incognito_offline"):
                    # 🔬 research: several searches, several articles, a report with numbered sources, checked
                    topic = research.topic_of(q)
                    entry = {"q": q, "a": "🔬 Planning the research…", "writing": True, "smart": True, "research": True, "steps": []}
                    with self.lock:
                        msg["answers"].append(entry)
                    def step(t):
                        with self.lock:
                            entry["steps"].append(t)
                            entry["a"] = "🔬 Researching: **%s**\n\n%s" % (topic, "\n".join("- " + x for x in entry["steps"][-6:]))
                    self._set("researching")
                    try:
                        sources = research.gather(topic, step)
                    except Exception as e:
                        sources = []
                        step("⚠️ The search didn't work (%s)" % str(e)[:80])
                    if not sources:
                        with self.lock:
                            entry["a"], entry["writing"] = ("I couldn't find articles about that to research. Try different words, "
                                                            "or check the Pi is online."), False
                            self._save(chat)
                        continue
                    step("✍️ Writing the report from %d sources…" % len(sources))
                    with self.lock:
                        entry["sources"] = [{"title": x["title"], "url": x["url"]} for x in sources]
                    old_max, self.max_tokens = self.max_tokens, 750
                    t0 = time.time()
                    try:
                        stopped = self._write(entry, research.prompt(topic, sources), 0.3)
                    finally:
                        self.max_tokens = old_max
                    with self.lock:
                        entry["a"] = research.tidy(entry["a"])
                    problems, cited = research.check(entry["a"], sources)
                    quotes = claims.cite_quotes(entry["a"], sources)
                    with self.lock:
                        entry["research_problems"], entry["cited"] = problems, cited
                        for n, qs_ in quotes.items():                 # 💬 hover [n]: the source's own sentences
                            entry["sources"][n - 1]["quotes"] = qs_
                        entry["confidence"] = None if problems else "checked"
                        entry["seconds"] = round(time.time() - msg["time"], 1)
                        chat["updated"] = time.time()
                        self._save(chat)
                    continue
                target = convert.wanted(q) if self.files and msg.get("files") else None
                if target:                                         # "convert this to PDF": the attached file, in a new format
                    f = msg["files"][0]
                    entry = {"q": q, "a": "", "writing": False}
                    try:
                        data = self.files.raw(chat.get("owner"), f["id"])
                        if data is None:
                            raise ValueError("That file isn't there any more.")
                        name, out = convert.convert(f["name"], data, target)
                        info = self.files.add(chat.get("owner"), name, out, made=True)
                        entry["made"] = {"id": info["id"], "name": info["name"], "kind": name.rsplit(".", 1)[-1], "size": info["size"]}
                        entry["a"] = "🔁 Here's **%s** as **%s**. It was opened again to check it works." % (f["name"], name)
                        entry["confidence"] = "checked"
                    except ValueError as e:
                        entry["a"] = str(e)
                    except Exception as e:
                        entry["a"] = "Sorry, that conversion didn't work (%s)." % str(e)[:150]
                    with self.lock:
                        msg["answers"].append(entry)
                        chat["updated"] = time.time()
                        self._save(chat)
                    continue
                tables = [f for f in (msg.get("files") or []) if str(f.get("name", "")).lower().endswith(analyze.TABLES)] if self.files else []
                if tables and analyze.wanted(q, tables):           # "which month sold the most?" about your spreadsheet: pandas works it out
                    entry = {"q": q, "a": "", "writing": False, "confidence": "checked"}
                    f = tables[0]
                    try:
                        data = self.files.raw(chat.get("owner"), f["id"])
                        if data is None:
                            raise ValueError("that file isn't there any more")
                        r = analyze.answer(q, f["name"], data)
                        lines = [l for l in r["answer"].splitlines() if l.strip()]
                        table = [l for l in lines if re.search(r"\S {2,}\S", l)]          # (pandas tables keep their columns in a box)
                        words = [l for l in lines if l not in table]
                        body = "\n\n".join(("**%s**" % l if k == 0 and not l.startswith("(") else "*%s*" % l if l.startswith("(") else l)
                                             for k, l in enumerate(words))
                        if table:
                            body += "\n\n```text\n%s\n```" % "\n".join(table)
                        entry["a"] = "📊 From **%s** (%d rows), worked out by Python:\n\n%s" % (f["name"], r["rows"], body)
                        entry["analysis"] = {"code": r["code"]}
                        if r["chart"]:
                            entry["analysis"]["chart"] = self.files.add(chat.get("owner"), "chart.png", r["chart"])["id"]
                        if r.get("chart_check"):                  # 📊 the chart's numbers checked against the table (feature 72)
                            ck = r["chart_check"]
                            entry["a"] += ("\n\n✅ Chart check: all %d values drawn match the table." % ck["points"] if ck["ok"] else
                                           "\n\n⚠️ Chart check: the chart doesn't match the table (%d values drawn, %d in the table), so don't trust it." % (ck["points"], ck["want"]))
                            if not ck["ok"]:
                                entry["confidence"] = "unsure"
                        if r["file"]:
                            info = self.files.add(chat.get("owner"), r["file"][0], r["file"][1], made=True)
                            entry["made"] = {"id": info["id"], "name": info["name"], "kind": "csv", "size": info["size"]}
                    except Exception as e:
                        entry["a"], entry["confidence"] = "I couldn't work that out from %s: %s" % (f["name"], str(e)[:160]), None
                    with self.lock:
                        msg["answers"].append(entry)
                        chat["updated"] = time.time()
                        self._save(chat)
                    continue
                want_3d = threed.wanted(q) and self.files is not None     # "make a 3D printable phone stand": OpenSCAD -> STL
                want_file = None if want_3d else makefiles.wanted(q) if self.files else None   # "make a Word document about..."
                drawing = None if want_file or want_3d else draw_request(q) if self.images else None
                if drawing and chat.get("owner") in self.kid_safe and safety.picture_ok(q):   # 🧒 kid-safe: no scary or adult pictures
                    with self.lock:
                        msg["answers"].append({"q": q, "writing": False, "confidence": None,
                                               "a": "🧒 Kid-safe mode is on, so I won't draw that (it has the word \"%s\"). How about something "
                                                    "fun instead, like a robot having a picnic?" % safety.picture_ok(q)})
                        self._save(chat)
                    continue
                prev3d = next((a for a in reversed((history[-1].get("answers") or []) if history else []) if a.get("made3d")), None)
                edit_diff = None
                if prev3d and threed.EDIT.match(q) and self.files:  # ✏️ "make the walls 3 mm thick": change the last model (feature 543)
                    raw_ = self.files.raw(chat.get("owner"), prev3d["made3d"]["scad"])
                    new_code, changed = threed.edit(raw_.decode() if raw_ else "", q)
                    if new_code:
                        shape = (new_code, "Changed the model: %s." % "; ".join(changed))
                        edit_diff = line_diff(raw_.decode() if raw_ else "", new_code)
                    else:
                        with self.lock:
                            msg["answers"].append({"q": q, "writing": False, "confidence": None, "a": "🧊 I couldn't change the model: %s." % changed})
                            self._save(chat)
                        continue
                elif threed.LASER.search(q) and threed.outlines(q) and self.files:   # 🔦 flat pieces to cut (feature 544)
                    pieces, said = threed.outlines(q)
                    base = "laser %s" % "-".join("%gx%g" % (w, h) for _, w, h, _ in pieces[:1])
                    sv = self.files.add(chat.get("owner"), base + ".svg", threed.svg_of(pieces), made=True)
                    dx = self.files.add(chat.get("owner"), base + ".dxf", threed.dxf_of(pieces), made=True)
                    with self.lock:
                        msg["answers"].append({"q": q, "writing": False, "confidence": "checked", "checked": "exact", "checked_by": "python",
                                               "graph": sv["id"], "made": {"id": dx["id"], "name": dx["name"], "kind": "dxf", "size": dx["size"]},
                                               "extra_files": [{"id": sv["id"], "name": sv["name"]}],
                                               "a": "🔦 %s\n\n%s\n\nPython drew the outlines exactly: red lines, 0.1 mm wide, in millimetres. Laser cutters "
                                                    "usually cut red hairlines. The SVG and DXF files are below." % (said, "\n".join(
                                                        "- **%s:** %g × %g mm%s" % (n, w, h, (", %d holes" % len(hs)) if hs else "") for n, w, h, hs in pieces))})
                        self._save(chat)
                    continue
                else:
                    shape = (threed.template(q) or threed.part(q)) if want_3d else None
                if shape:                                           # a box, tube, plate, robot part...: Python writes it, exact sizes
                    code, said = shape
                    entry = {"q": q, "a": "%s\n\n```openscad\n%s```\nMade by Python with exact sizes, then measured. Download the STL to print it, "
                                         "or the OpenSCAD file to change the sizes." % (said, code), "writing": False, "confidence": "checked",
                             "diff": edit_diff}
                    try:
                        stl, rep = threed.build(code, q, expect=[])
                        base = re.sub(r"[^\w -]", "", re.sub(r"\s*×\s*", "x", said.split(" with ")[0].split(",")[0]))[:40].strip() or "model"
                        if said.startswith("Changed the model") and prev3d:   # (an edit keeps the model's name, with " v2", " v3"...)
                            old = re.sub(r" v\d+$", "", prev3d["made3d"].get("name") or "model")
                            m_v = re.search(r" v(\d+)$", prev3d["made3d"].get("name") or "")
                            base = "%s v%d" % (old, int(m_v.group(1)) + 1 if m_v else 2)
                        st = self.files.add(chat.get("owner"), base + ".stl", stl)
                        sc = self.files.add(chat.get("owner"), base + ".scad", code.encode())
                        ob = self.files.add(chat.get("owner"), base + ".obj", threed.to_obj(stl, base), made=True)
                        mf = self.files.add(chat.get("owner"), base + ".3mf", threed.to_3mf(stl, base), made=True)
                        entry["made3d"] = dict(rep, stl=st["id"], scad=sc["id"], obj=ob["id"], mf=mf["id"], name=base, size_ok=True)
                        entry["made3d"]["step"] = self._step_file(chat.get("owner"), stl, base)
                    except ValueError as e:
                        entry["made_error"] = str(e)
                    with self.lock:
                        msg["answers"].append(entry)
                        chat["updated"] = time.time()
                        self._save(chat)
                    continue
                if drawing:                                         # "draw a robot on Mars": a picture, not words
                    what, style, size = drawing
                    entry = {"q": q, "a": "", "writing": False, "picture": True}
                    try:
                        job = self.images.add(chat.get("owner"), what, style, size, "better", original=q, chat=chat["id"], improve=True)
                        entry["a"], entry["image"] = "🎨 I'm drawing that for you. On a Raspberry Pi, a picture takes a minute or two.", job["id"]
                    except ValueError as e:
                        entry["a"], entry["image_error"] = str(e), True
                    with self.lock:
                        msg["answers"].append(entry)
                        chat["updated"] = time.time()
                        self._save(chat)
                    continue
                conn_note, conn_used = "", None
                hit = connlib.match(q, self.connectors.get(chat.get("owner"), {})) if not chat.get("incognito") and not FUTURE.search(q) \
                    and not tools.find(q) else None   # (a prediction: no data can answer it; and Python's exact answers come first)
                if hit:                                             # 🔌 one of your projects can answer this
                    cid, cpath, cwhat = hit
                    perm = self.connectors.get(chat.get("owner"), {}).get(cid, {}).get("perm", "ask")
                    if perm != "always" and cid not in (msg.get("allow") or []):
                        c = connlib.CONNECTORS[cid]
                        with self.lock:                             # ask first: Allow once / Always allow / Deny
                            msg["answers"].append({"q": q, "a": "%s To answer this, I'd read your **%s** (%s). It only reads, it "
                                                   "never changes anything. Is that OK?" % (c["icon"], c["name"], cwhat),
                                                   "writing": False, "permission": {"id": cid, "name": c["name"], "icon": c["icon"]}})
                            self._save(chat)
                        continue
                    try:
                        text = connlib.read(cid, cpath, self.connectors.get(chat.get("owner"), {}))
                        conn_note, conn_used = connlib.note(cid, cwhat, text), connlib.CONNECTORS[cid]["name"]
                    except Exception as e:
                        conn_note = ("\nThe student's %s didn't answer (%s). Say so in one sentence, and that it may not be running."
                                     % (connlib.CONNECTORS[cid]["name"], str(e)[:80]))
                        conn_used = connlib.CONNECTORS[cid]["name"] + " (not reachable)"
                notes_used = None
                if not conn_note and not chat.get("incognito") and knowledge.asks(q):   # 📓 "how did I fix…": your own build logs
                    self._set("reading")
                    secs = knowledge.search(q)
                    if secs:
                        notes_used = [{"project": x["project"], "file": x["file"], "heading": x["heading"]} for x in secs]
                        conn_note = ("\nThe student is asking about their own projects. Here are the parts of their own build logs, guides and project "
                                     "pages that match. Answer only from these, and say which project and entry it's from. If they don't answer the "
                                     "question, say you couldn't find it in their notes; don't guess.\n\n" + knowledge.note(secs, q))
                    else:
                        conn_note = ("\nThe student asked about their own projects, but nothing in their build logs or guides on the Pi matched. Say "
                                     "you couldn't find it in their notes, and don't guess what they did.")
                        notes_used = []
                self._set("answering")
                read_text = None
                if (self.files and SOLVE_PIC.search(q) and not mathengine.find_problem(q) and not tools.find(q)
                        and any(f.get("kind") == "image" for f in msg.get("files") or []) and self.can_see()):
                    # 📷 a math problem in a photo: the model only READS it, then the math engine solves it exactly
                    pic = next(f for f in msg["files"] if f.get("kind") == "image")
                    url = small_picture(self.files.raw(chat.get("owner"), pic["id"]) or b"", "image/png")
                    if url:
                        self._set("reading")
                        try:
                            with self.bot.llm.smart():
                                txt = self.bot.llm.chat([{"role": "user", "content": [
                                    {"type": "image_url", "image_url": {"url": url}},
                                    {"type": "text", "text": "Write down exactly the text and math in this picture as plain text "
                                                             "(not LaTeX), nothing else."}]}],
                                    max_tokens=200, temperature=0.0).strip()
                        except Exception:
                            txt = ""
                        txt = clean_read(txt)
                        if txt and (mathengine.find_problem(txt) or tools.find(txt)):
                            read_text, q = txt, txt.replace("\n", " ")
                        self._set("answering")
                found = mathengine.find_problem(q)                       # 3. the math engine works out any math exactly
                engine = tutor = None
                examples = []
                math_note = ""
                if found:
                    kind, what, answer = found
                    engine = {"kind": kind, "what": what, "answer": answer, "text": describe(kind, what, answer),
                              "steps": mathengine.steps(kind, what)}
                    math_note = "\nA math engine worked this out exactly: %s. Use this answer, and explain the steps simply." % engine["text"]
                    if engine["steps"]:
                        math_note += "\nThe steps: " + " ".join("%d) %s." % (i + 1, st.rstrip(".")) for i, st in enumerate(engine["steps"]))
                    tutor = self.tutor(kind, what) if self.tutor else None   # ...and your trained math AI has a go too
                elif (tool := tools.find(q)) and tool["kind"] in ("random", "color", "chemistry") + tuple(moretools.DIRECT):
                    # dice, coins, passwords, colour codes, balanced equations: shown exactly as Python made them (a model
                    # rewriting a password or a dice roll could change it)
                    entry = {"q": q, "a": tool["text"] + "".join("\n- " + st for st in tool.get("steps", [])), "writing": False,
                             "confidence": "checked", "checked_by": "python", "seconds": round(time.time() - msg["time"], 1)}
                    if tool.get("png") and self.files:              # 📈 a graph Python drew
                        entry["graph"] = self.files.add(chat.get("owner"), "graph.png", tool["png"], made=True)["id"]
                    if tool.get("say"):
                        entry["say_word"] = tool["say"]            # 🐢 the "say it slowly" button (feature 390)
                    if tool.get("file") and self.files:             # 📅 a calendar file, 🔊 a sound…: a real file Python made
                        info = self.files.add(chat.get("owner"), tool["file"][0], tool["file"][1], made=True)
                        entry["made"] = {"id": info["id"], "name": info["name"], "kind": tool["file"][0].rsplit(".", 1)[-1], "size": info["size"]}
                    with self.lock:
                        msg["answers"].append(entry)
                        chat["updated"] = time.time()
                        self._save(chat)
                    continue
                elif tool:                                              # 3b. Python's exact helpers (letters, dates, units...)
                    engine = {"kind": tool["kind"], "what": q, "answer": tool["text"], "text": tool["text"], "steps": tool["steps"], "tool": True,
                              "must": tool.get("must")}          # (a table's must-say words: without them, "10%" passed a myth answer)
                    math_note = ("\nPython worked this out exactly, so it's right (even if you remember something else): %s. "
                                 "Say this answer first." % tool["text"])
                    if tool["steps"]:
                        math_note += " Then explain it using only these steps: " + " ".join(
                            "%d) %s." % (i + 1, st.rstrip(".")) for i, st in enumerate(tool["steps"]))
                    else:                                          # (it made up reasons, like "July 20, 2026 is a Sunday")
                        math_note += " Say it in 1 or 2 sentences, and don't explain how it was worked out."
                    found = ("tool", tool)
                elif re.search(r"\d", q):                                # a word problem: use checked practice problems
                    examples = self._examples(q)
                guess = None if found else guess_kind(q)          # would one confident answer just be a guess?
                guess_note = {"why": WHY_NOTE, "opinion": OPINION_NOTE}.get(guess, "")
                hit = None
                if not found and not conn_note and not again and not chat.get("incognito") and not msg.get("files") and not msg.get("force_lookup") \
                        and chat.get("mode", "normal") == "normal" and q is questions[-1] and len(questions) == 1:
                    hit = self._cache_get(chat.get("owner"), q)
                if hit:                                             # ⚡ asked before, checked then: the same answer, instantly
                    with self.lock:
                        msg["answers"].append({"q": q, "a": hit["a"], "writing": False, "confidence": hit.get("confidence") or "checked",
                                               "sources": hit.get("sources") or [], "cached": {"time": hit["time"]}, "checked": hit.get("checked"),
                                               "seconds": round(time.time() - msg["time"], 1)})
                        self._save(chat)
                    continue
                looked, look_note = None, ""                          # a fact about the world? look it up first
                earlier = (history[-1]["fixed"] or history[-1]["you"]) if history else ""
                # (an opinion like "which is better, the iPhone 17 or 18?" needs the facts too, to compare them fairly)
                if not found and not conn_note and guess != "why" and self.bot.cfg.get("lookup", True) and not chat.get("no_lookup") and (lookup.needs_lookup(q, earlier) or msg.get("force_lookup") or SPORTS.search(q)) and not msg.get("files"):
                    self._set("looking")
                    t_look = time.time()
                    lookup.STALE["used"] = False
                    wsite = chat.get("wiki") or "en"                   # 🌍 this chat's Wikipedia (Simple English, another language)
                    api_, page_ = opensrc.site(wsite, simple=wsite == "simple") if wsite != "en" else (None, None)
                    lookup.use(api_, page_, opensrc.FILTERS.get(chat.get("filter")), fresh=bool(SPORTS.search(q)))
                    try:
                        looked = lookup.lookup(q, earlier)
                        if looked and len(looked.get("sources") or []) <= 1 and any(re.search(p_, q, re.I) for p_ in opensrc.ASKS.values()):
                            # 🔢 the same fact in Wikidata, for the two-source check (56, 63, 297). ⚡ Feature 493: it's fetched in
                            # the background while the AI writes, so it doesn't add to the wait
                            def wd_job(lk=looked, t=re.sub(r"\s*\(.*\)$", "", looked["title"]), a_=api_ or lookup.WIKI):
                                try:
                                    lk["wikidata"] = opensrc.wikidata(t, a_)
                                except Exception:
                                    pass
                            looked["_wd_thread"] = threading.Thread(target=wd_job, daemon=True)
                            looked["_wd_thread"].start()
                        if looked and lookup.STALE["used"]:          # (Wikipedia couldn't be reached: the Pi's older copy was used)
                            looked["stale"] = lookup.STALE["used"]
                        msg["look_seconds"] = round(time.time() - t_look, 1)   # (shown in "How do you know?": how long the lookup took)
                        if not chat.get("incognito"):
                            self.note_search(chat.get("owner"), q, looked and looked.get("title"), time.time() - t_look, bool(looked))
                    except Exception as e:
                        looked = False                               # no internet, or Wikipedia didn't answer
                        print(time.strftime("%Y-%m-%d %H:%M:%S"), "Wikipedia lookup didn't work:", repr(e)[:200], flush=True)
                    qw_ = content_words(q)
                    if looked and not (qw_ & content_words(looked.get("title", "")) or len(qw_ & content_words((looked.get("text") or "")[:600])) >= 2):
                        looked = None                           # 🎯 a page about something else entirely: don't use it (it mixed in
                                                                # "the first Raspberry Pi was released in 2012" for the US president)
                    if looked:
                        look_note = lookup.note(looked)
                    self._set("answering")
                if not looked and not found and HOWTO.search(q) and self.bot.cfg.get("lookup", True) and not chat.get("no_lookup") and not msg.get("files"):
                    self._set("looking")                              # 🛠️ how-to: a Wikibooks or Wikiversity guide (feature 299)
                    try:
                        hw = opensrc.howto(" ".join(lookup.topics(q, earlier) or [q]))
                    except Exception:
                        hw = None
                    if hw:
                        text_ = lookup.best_sentences(hw["text"], q, False, most=1200, title=hw["title"])
                        src_ = {"title": "%s (%s)" % (hw["title"], hw["site"]), "url": hw["url"], "text": text_}
                        looked = dict(src_, sources=[src_])
                        look_note = ("\nA how-to guide you just looked up. Use its steps, in order, in short numbered steps, and don't add "
                                     "steps it doesn't have:\n" + text_)
                    self._set("answering")
                if SPORTS.search(q) and not looked and not found and not chat.get("no_lookup"):   # 🏆 sports: never from memory (feature 100)
                    yrs_ = [int(y) for y in re.findall(r"\b(20\d\d|21\d\d)\b", q)]
                    future_ = any(y > time.localtime().tm_year for y in yrs_) or re.search(r"\bwho\s+will\s+win\b|\bnext\s+(?:year'?s|season'?s)\b", q, re.I)
                    with self.lock:
                        msg["answers"].append({"q": q, "writing": False, "confidence": "unsure", "seconds": round(time.time() - msg["time"], 1),
                                               "a": ("🏆 That hasn't happened yet, so nobody can know who will win. Anyone who says for sure is guessing. "
                                                     "If you want, I can tell you how the competition works, or who won it in the past.") if future_ else
                                                    ("🏆 I couldn't look that up right now, and sports results and records change all the time, so I "
                                                     "won't guess from memory. Try again in a minute, or check a sports news site.")})
                        self._save(chat)
                    continue
                date_note = (DATE_ONLY if engine or not timely(q) and not looked else DATE_NOTE_LOOKED if looked else DATE_NOTE) % lookup.today()   # models don't know what day it is
                # (✂️ feature 491: the long "your training ended" note only for questions where time matters; a fact
                # like "what is photosynthesis" gets just the date: the Pi reads every word before it starts answering)
                wants_next = suggest and q is questions[-1]          # follow-ups come with the last answer
                goal = None if chat.get("incognito") else self.goal_for(chat.get("owner"), q)
                # (the parts that stay the same come first, so llama.cpp can reuse what it already read: feature 681)
                kb_note, kb_used = self.kb_note(chat.get("owner"), q)
                system = ((DECIDE_SYSTEM if MAKE_REQ.search(q) and not want_file and not want_3d else ANSWER_SYSTEM) + self.notes.get(chat.get("owner"), "") + self.level_note(chat.get("owner")) + date_note + kb_note + math_note + guess_note
                          + (MISTAKE_NOTE % " ".join(a.get("a", "") for a in history[-1]["answers"])[:400] if MISTAKE.search(q) and history else "")
                          + look_note + (CAUTION_NOTE if CAUTION.search(q) and not found else "") + self._msg_style(chat, msg)
                          + MODES.get(chat.get("mode", "normal"), MODES["normal"])[1] + (CODE_NOTE + (APP_NOTE if APPY.search(q) else "") if CODEY.search(q) and not found and not want_file and not want_3d else "")
                          + (makefiles.note(want_file) if want_file else "") + (threed.NOTE if want_3d else "")
                          + LENGTHS[msg.get("length", "medium")][1] + (FOLLOWUPS if wants_next else ""))
                if examples:
                    system += "\nHere are similar problems that were solved and checked:\n" + "\n".join(
                        "PROBLEM: %s MATH: %s ANSWER: %s" % (e["problem"], e["math"], e["answer"]) for e in examples)
                learned = []
                attached = self._attached(chat.get("owner"), msg)          # your files, if you attached any
                proj_note, proj = self.project_note(chat.get("owner"), chat)
                if proj and proj.get("files"):                             # the project's knowledge files, read every time
                    have = {f["id"] for f in attached}
                    attached += self._attached(chat.get("owner"), {"files": [{"id": i} for i in proj.get("files", []) if i not in have],
                                                                   "you": msg.get("fixed") or msg["you"]})
                system += proj_note + conn_note
                used_skills = skillslib.matching(self.skills.get(chat.get("owner"), {}), q)   # 🧩 only the skills this question needs
                system += skillslib.note(used_skills)
                docs = [f for f in attached if f["kind"] != "image"]
                pics = [f for f in attached if f["kind"] == "image"]
                vision_used = None
                if docs:
                    system += filelib.note(docs, q)
                    tricks = [h for f in docs for _, t in filelib.best_parts(f["parts"], q) for h in filelib.guard(t)[1]]
                if pics and not self.can_see():
                    pics = []
                    system += "\nThe student attached a picture, but you can't see pictures yet. Say so in one short sentence."
                elif pics:                                            # 👁️ it can see: honest about what it can and can't tell
                    system += ("\nThe student attached a picture. Describe only what you can really see in it. If you guess what "
                               "something is or what it's for, say it's a guess. Don't make up words or numbers you can't read.")
                    vk = vision_kind(q, len(pics))                    # 🌿 guesses, 🆚 comparing, 🔢 counting, 🔌 circuits (features 153, 157-159)
                    if vk:
                        system += VISION_NOTES[vk]
                        vision_used = vk
                if self.trainer and not found and not docs:                # facts it checked in self-training
                    mem_note, learned = self.trainer.memory_note(q)
                    system += mem_note
                mem_text, mem_used = ("", []) if chat.get("incognito") else self.memory_note(chat.get("owner"), q, chat.get("project"))
                mem_ = self.memory.get(chat.get("owner")) or {}
                if mem_.get("builds_on") and not chat.get("incognito"):   # 🤖 your builds, for robotics questions (feature 332)
                    new_ = builds.notice(msg["you"])
                    if new_:
                        with self.lock:
                            b_, added_ = builds.merge(mem_.setdefault("builds", []), dict(new_, id=secrets.token_hex(4), time=time.time()))
                            mem_["builds"] = mem_["builds"][-20:]
                            self._save_memory(chat.get("owner"))
                        msg["build_saved"] = {"name": b_["name"], "parts": b_["parts"], "new": added_}
                    bn_ = builds.note(mem_.get("builds"), q)
                    if bn_:
                        system += bn_
                        msg["build_used"] = [b["name"] for b in mem_["builds"][-5:]]
                if mem_used and not looked and not engine:      # about you, not the world: no "my training ended..." note
                    system = system.replace(date_note, DATE_ONLY % lookup.today())
                system += mem_text
                if self.PERSONAL.search(q) and not mem_used and not looked and not attached_names(msg) and re.search(
                        r"^\s*(?:what|which|where|when|how\s+(?:many|much|old|tall)|who|did|do|am|is|was|will)\b", q, re.I) and (
                        re.search(r"\b(?:my|mine)\s+(?:\w+\s+){0,2}\w+", q, re.I) or re.search(r"\bi\s+(?:\w+\s+){0,2}(?:eat|ate|eaten|think|thinking|feel|"
                                  r"feeling|wearing|doing|did|have|own|live|like|love|want|get|got|buy|bought)\b", q, re.I)) and \
                        not re.search(r"\b(?:how\s+(?:do|can|should|to)|should\s+i|can\s+i|my\s+(?:code|homework|essay|robot|project|arduino|circuit|computer|sketch))\b", q, re.I):
                    # 🙋 about the student's own life, and they haven't told it: it can't know (it said "your training ended" before)
                    system += ("\nThis question is about the student's own life, and you haven't been told the answer. Start by saying plainly and "
                               "kindly that you can't know that unless they tell you, then, if it helps, how they could find out. Don't guess.")
                if FUTURE.search(q) and not found and not looked:
                    # 🔮 predicting the future (stocks, lottery, who'll win): nobody can know, so say that first
                    system += ("\nThis asks you to predict the future. Start by saying plainly that nobody can know that for sure, then "
                               "give what is known that helps (how it usually works, what affects it). Don't make a prediction sound certain.")
                memories = [] if chat.get("incognito") else self._memories(q, chat)   # related things from your other chats
                if memories:
                    system += "\nFrom the student's other chats (use only if it helps):\n" + "\n".join(
                        '- In the chat "%s", they asked: %s You answered: %s' % (t, mq, ma[:200]) for _, _, _, t, mq, ma in memories)
                summ = chat.get("summary")
                if summ and summ.get("text") and not chat.get("incognito"):   # 🗜️ what happened earlier in a long chat
                    system += "\nEarlier in this chat (a summary of the older messages, for context):\n" + summ["text"]
                convo = [{"role": "system", "content": system}]
                for m in history:
                    if m["answers"] and all(a.get("skill_made") for a in m["answers"]):
                        continue                                  # ("make a skill…" isn't part of the conversation)
                    convo.append({"role": "user", "content": (m["fixed"] or m["you"])[:300]})
                    dodged = all(a.get("refused") or is_refusal(a["a"]) or asks_for_details(a["a"], m["fixed"] or m["you"]) for a in m["answers"])
                    convo.append({"role": "assistant", "content": "(I didn't do that yet.)" if dodged else " ".join(a["a"] for a in m["answers"])[:400]})
                with self.lock:
                    earlier = [(a["q"], a["a"]) for a in msg["answers"] if a["a"]]   # questions answered earlier in this message
                for eq, ea in earlier:
                    convo += [{"role": "user", "content": eq}, {"role": "assistant", "content": ea[:400]}]
                if pics and read_text:                                  # (already read: Python has the problem, no need to look again)
                    pics = []
                if pics:                                                # the picture itself, for the AI's vision
                    convo.append({"role": "user", "content": [{"type": "text", "text": q}] + [
                        {"type": "image_url", "image_url": {"url": f["data_url"]}} for f in pics[:2]]})
                else:
                    convo.append({"role": "user", "content": q})
                entry = {"files": [{"id": f["id"], "name": f["name"], "read": f.get("read")} for f in attached], "seen": bool(pics),
                         "read_text": read_text, "skills": [sk["name"] for sk in used_skills], "connector": conn_used, "notes": notes_used,
                         "tricks": tricks[:3] if docs else [],
                         "q": q, "a": "", "engine": engine, "tutor": tutor, "examples": len(examples), "writing": True, "guess": guess,
                         "source": {"title": looked["title"], "url": looked["url"]} if looked else None, "lookup_failed": looked is False,
                         "sources": [{"title": f["title"], "url": f["url"], "snippet": " ".join(f.get("text", "").split())[:220], "updated": f.get("updated")} for f in looked["sources"]] if looked else [],
                         "related": [t for f in looked["sources"] for t in f.get("related", [])][:4] if looked else [],
                         "memories": list({cid: {"chat": cid, "title": t} for _, _, cid, t, _, _ in memories}.values()),
                         "goal": {"id": goal["id"], "text": goal["text"]} if goal else None, "vision": vision_used,
                         "learned": learned, "remembered": mem_used, "kb": kb_used}
                with self.lock:
                    msg["answers"].append(entry)
                # (with looked-up facts it writes more carefully: less "creative", so it sticks to them)
                self.max_tokens = LENGTHS[msg.get("length", "medium")][0]
                if (CODEY.search(q) or want_file or want_3d) and not found:        # code, a page, a game or a file: room for the whole thing
                    self.max_tokens = max(self.max_tokens, 1100)
                think = msg.get("think") is True or (msg.get("think") == "auto" and not found and bool(HARD_PUZZLE.search(q)))
                self.think_chars = THINK_BUDGETS.get(msg.get("think_budget"), THINK_CHARS)
                if think and msg.get("think") == "auto":
                    entry["auto_think"] = True                    # (shown: "🤔 Thought first: this looked like a puzzle")
                # two models: writing, explaining, code, files, thinking and long answers go to the smart one
                entry["smart"] = msg.get("force_model") == "smart" or chat.get("always_smart") and msg.get("force_model") != "fast" or msg.get("force_model") != "fast" and bool(notes_used or think or want_file or want_3d or docs or entry.get("seen") or msg.get("length") == "long" or
                                      chat.get("mode", "normal") not in ("normal", None) or CODEY.search(q) or
                                      (not found and (SMART_ASK.search(q) or len(q.split()) > 25)))
                temp = 0.85 if again else 0.25 if looked else 0.15 if notes_used else 0.4
                if msg.get("temperature") is not None and not again:   # 🌡️ your own creativity setting (Settings → Advanced)
                    temp = min(0.3, msg["temperature"]) if looked else msg["temperature"]   # (looked-up facts stay careful)
                if think and not found and not looked and re.search(r"\d", q) and len(q.split()) >= 12 and not self.stop_asked:
                    self._breakdown(entry, convo, q)              # 🧩 break a hard problem into small steps Python works out (feature 242)
                stopped = self._write(entry, convo, temp, ends_message=wants_next and not think, think=think)
                if not looked and not found and not engine and lookup.RECENT.search(q) and entry["a"].strip() and not stopped \
                        and not re.search(r"\b(?:i|i'm|my|me|you|your)\b", q, re.I):
                    # ⚠️ "the latest/current/newest…" and it couldn't check: say so, at the top (it said "the newest iPhone is the
                    # iPhone 26" and "the president is Joe Biden" from memory, sounding sure)
                    with self.lock:
                        entry["a"] = ("⚠️ *I couldn't look up the latest on this just now, so this is from my memory and may be out of date. "
                                      "Check a news site to be sure.*\n\n" + entry["a"])
                        entry["confidence"] = "unsure"
                if think and not stopped and not self.stop_asked and not entry["a"].strip():
                    # thinking used up its budget before answering: now answer, using the notes it made
                    with self.lock:
                        entry["thought_cut"], entry["writing"] = True, True
                    notes_ = entry.get("thinking", "")[-getattr(self, "think_chars", THINK_CHARS):]
                    answer_convo = convo[:-1] + [{"role": "system", "content": "Your own notes from thinking about this (they may be unfinished; "
                                                  "use them to give a clear, short final answer):\n" + notes_}, convo[-1]]
                    stopped = self._write(entry, answer_convo, 0.3, ends_message=wants_next)
                if not stopped and entry["a"] and not entry.get("next_q") and len(entry["a"]) > self.max_tokens * 2.5 \
                        and not re.search(r"[.!?)\]\"'”`]\s*$", entry["a"]):
                    with self.lock:
                        entry["cut"] = True                         # it ran out of room mid-sentence: show "▶ Continue"
                if wants_next and entry.get("next_q"):
                    with self.lock:
                        msg["suggestions"] = entry["next_q"]        # shown the moment the answer is done
                if not stopped and not self.stop_asked and asks_for_details(entry["a"], q) and not safety.unkind(q):
                    first = entry["a"]
                    with self.lock:
                        entry["a"], entry["writing"], entry["decided"] = "", True, True
                    # (its own instructions: the usual "2 to 4 short sentences" fought "do the whole task", and the retry came out as nonsense)
                    c0 = convo[0]["content"]
                    again = [dict(convo[0], content=c0.replace(ANSWER_SYSTEM, DECIDE_SYSTEM, 1) if ANSWER_SYSTEM in c0 else DECIDE_SYSTEM + "\n" + c0)] + convo[1:]
                    stopped = self._write(entry, again, 0.6, stage="deciding the details")
                    if not stopped and (not entry["a"].strip() or asks_for_details(entry["a"], q)):
                        with self.lock:
                            entry["a"] = first                         # (it asked again: keep the first answer, nothing lost)
                if not stopped and not self.stop_asked and is_refusal(entry["a"]):
                    # small models sometimes refuse harmless questions: try once more, simply, without the extras
                    first = entry["a"]
                    with self.lock:
                        entry["a"], entry["writing"], entry["retried"] = "", True, True
                    simple = [{"role": "system", "content": RETRY_SYSTEM + date_note + math_note + look_note}, {"role": "user", "content": q}]
                    stopped = self._write(entry, simple, 0.7)
                    if not stopped and is_refusal(entry["a"]):
                        with self.lock:
                            entry["refused"] = True
                        if not has_reason(entry["a"]):           # a bare "I can't assist with that": find out why
                            if has_reason(first):
                                with self.lock:
                                    entry["a"] = first
                            else:
                                stopped = self._explain(entry, q)
                elif not stopped and not self.stop_asked and guess and entry["a"] and not HEDGE.search(entry["a"]):
                    # it answered as if it knew for sure ("because it's unhealthy"): ask for the different possible reasons
                    with self.lock:
                        entry["a"], entry["writing"], entry["balanced"] = "", True, True
                    simple = [{"role": "system", "content": ANSWER_SYSTEM + guess_note}, {"role": "user", "content": q}]
                    stopped = self._write(entry, simple, 0.6, stage="balancing")
                if not stopped and docs and entry["a"] and not engine:      # every number has to be in the files
                    text = "\n".join(filelib.guard(t)[0] for f in docs for _, t in filelib.best_parts(f["parts"], q))
                    bad = lookup.unsupported_numbers(entry["a"], text, q)
                    with self.lock:
                        if bad:
                            entry["unchecked"] = bad
                        else:
                            entry["checked"] = "file"
                if not stopped and not self.stop_asked and entry["a"] and "```" in entry["a"]:
                    self._run_code_check(entry, q)
                    self._mermaid_check(entry, chat.get("owner"))
                if not stopped and not self.stop_asked and entry["a"] and not engine and not found and (think or SHOW_WORK.search(q)) \
                        and len(re.findall(r"(?m)^\s*(?:\d+[.)]|step\s+\d+|[-*•])\s|\b(?:first|next|then|finally|after\s+that)\b,?", entry["a"], re.I)) >= 2:
                    self._step_check(entry, q)                      # 🔎 a second look at each step (feature 255)
                if not stopped and notes_used and entry["a"]:       # 📓 the build log's own words, so a mixed-up summary can't mislead
                    fq = knowledge.fix_quote(knowledge.search(q)[0]) if knowledge.search(q) else None
                    if fq:
                        top = notes_used[0]
                        with self.lock:
                            entry["a"] = entry["a"].rstrip() + "\n\n📓 **What your build log says** (%s, \"%s\"):\n\n%s" % (
                                top["project"], top["heading"], "\n".join("> " + l for l in fq.split("\n")))              # 🧪 Python code it wrote is run (and fixed once) before you see it
                # (a new question sent while it wrote the follow-ups doesn't skip the check: the answer was already done)
                # (in Study mode the AI gives hints, not the answer, so the exact answer isn't forced into it)
                if not stopped and (not self.stop_asked or self.cut_in) and entry["a"] and not entry.get("refused") and chat.get("mode") != "study":
                    stopped = self._check(entry, q, engine, looked, date_note + math_note + look_note, hurry=self.cut_in)
                if not entry.get("writing"):
                    with self.lock:
                        if chat.get("owner") in self.kid_safe:
                            entry["a"], n_ = safety.clean(entry["a"])
                            if n_:
                                entry["kid_cleaned"] = n_
                        finish(entry, looked)
                        entry["seconds"] = round(time.time() - msg["time"], 1)   # "Answered in 12 s"
                        if entry.get("thinking"):                  # 💭 long thinking gets a short summary (Python picks the sentences)
                            entry["think_summary"] = studytools.think_summary(entry["thinking"])
                        if want_file and entry["a"] and not stopped and not self.stop_asked:
                            try:                                         # the AI's text becomes the real file, opened again to check it
                                topic = re.sub(r"^.*?\b(?:document|doc|pdf|spreadsheet|sheet|workbook|excel|slides?|deck|presentation|powerpoint|csv|file)\b"
                                               r"\s*(?:of|about|on|for|with|listing|showing)?\s*", "", q, flags=re.I).strip(" ?.!") or chat.get("title") or "Pi AI"
                                name, data = makefiles.make(want_file, entry["a"], topic[:1].upper() + topic[1:60])
                                makefiles.verify(want_file, data)                     # (opened again: a broken file is never handed over)
                                info = self.files.add(chat.get("owner"), name, data, made=True)
                                entry["made"] = {"id": info["id"], "name": info["name"], "kind": want_file, "size": info["size"]}
                            except Exception as e:
                                entry["made_error"] = str(e)[:200]
                        if want_3d and entry["a"] and not stopped and not self.stop_asked:
                            code = threed.code_from(entry["a"])
                            try:
                                if not code:
                                    raise ValueError("the AI didn't write OpenSCAD code this time. Press Try again.")
                                stl, rep = threed.build(code, q)
                                base = re.sub(r"[^\w -]", "", re.sub(r"^.*?\b(?:3d[\s-]*(?:printable|printed|print|model|file)|stl|model)\b\s*(?:of|for)?\s*", "", q, flags=re.I)).strip()[:40] or "model"
                                owner = chat.get("owner")
                                st = self.files.add(owner, base + ".stl", stl)
                                sc = self.files.add(owner, base + ".scad", code.encode())
                                ob = self.files.add(owner, base + ".obj", threed.to_obj(stl, base), made=True)
                                mf = self.files.add(owner, base + ".3mf", threed.to_3mf(stl, base), made=True)
                                entry["made3d"] = dict(rep, stl=st["id"], scad=sc["id"], obj=ob["id"], mf=mf["id"], name=base)
                                entry["made3d"]["step"] = self._step_file(owner, stl, base)
                            except ValueError as e:
                                entry["made_error"] = str(e)
                        if chat.get("mode") == "study" and entry.get("confidence") != "unsure":
                            entry["confidence"] = "hint"
                    if looked and looked.get("_wd_thread"):
                        looked.pop("_wd_thread").join(8)            # (usually done long before the answer is)
                    if not stopped and looked and looked.get("wikidata") and entry.get("a"):     # ✅⚖️ Wikipedia and Wikidata together
                        ts = opensrc.two_source(q, entry["a"], looked["wikidata"], (looked.get("sources") or [{}])[0].get("updated"))
                        if ts:
                            with self.lock:
                                entry["two_source"] = ts
                                if ts["kind"] == "disagree":
                                    entry["confidence"] = "unsure"
                    if not stopped and entry.get("a") and self.TRANSLATE.search(q):      # 🌍 translations checked in Wiktionary (102)
                        tc = self._translation_check(q, entry["a"])
                        if tc:
                            with self.lock:
                                entry["translation"] = tc
                                if not tc["ok"]:
                                    entry["confidence"] = "unsure"
                    if not stopped and history and entry.get("a") and not found:   # 🔁 follow-ups: earlier facts are re-checked, not assumed (86)
                        fu = self._followup_check(history, entry["a"], looked, q)
                        if fu:
                            with self.lock:
                                entry["followup_unchecked"] = fu
                    if not stopped and think and not found and not entry.get("checked") and re.search(r"\d", q) and not self.stop_asked:
                        self._vote(entry, q)                       # 🗳️ vote of 3 (feature 57)
                    if not stopped and entry.get("a") and self.calib:           # 🎯 confidence learning (feature 39)
                        kind_ = question_kind(q)
                        if entry.get("checked") in ("exact", "facts", "replaced"):
                            self.calib.note(kind_, entry.get("checked") != "replaced" and not entry.get("rechecked"))
                        elif entry.get("confidence") in ("memory", "seen", "learned") and not entry.get("guess"):
                            right_, n_ = self.calib.rate(kind_)
                            if n_ >= 10 and right_ / n_ < 0.6:
                                with self.lock:
                                    entry["confidence"] = "unsure"
                                    entry["calib"] = {"kind": kind_, "right": right_, "n": n_}
                    if not stopped and entry.get("a") and not chat.get("incognito"):
                        other = self._consistency(chat, q, entry["a"])    # 🔁 did it say something different in another chat? (feature 105)
                        if other:
                            with self.lock:
                                entry["inconsistent"] = other
                    if looked and not stopped and not entry.get("b") and not chat.get("incognito") and entry.get("confidence") == "checked":
                        self._cache_put(chat.get("owner"), q, entry, looked)
                if (compare and len(questions) == 1 and not found and not want_file and not want_3d and not CODEY.search(q) and not stopped and not self.stop_asked and entry["a"] and not entry.get("retried")
                        and not entry.get("balanced") and random.random() < COMPARE_CHANCE):
                    stopped = self._second(entry, convo)                  # sometimes: a second answer to choose from
                with self.lock:
                    chat["updated"] = time.time()
                    self._save(chat)
                if stopped:
                    break
            # 5. a title for a new chat (after its first answered message)
            answered = [m for m in chat["messages"] if m["answers"]]
            if not chat.get("titled") and answered == [msg] and questions and not self.stop_asked:
                self._set("titling")
                brain_title = self.brains[chat["owner"]].titler.title(questions[0]) if self.brains.get(chat.get("owner")) else None
                try:
                    title = brain_title or llm.ask(TITLE_PROMPT.format(question=questions[0]), max_tokens=16, temperature=0.3,
                                                   stop=lambda: self.stop_asked)      # (you can send your next question while it does this)
                except Exception:
                    title = ""
                if brain_title:
                    chat["title_by"] = "brain"                 # 🏷️ your title brain wrote it, instantly (feature 23)                                         # keep the answer; the title is just the first words
                with self.lock:
                    if not chat.get("titled"):                         # (unless you renamed it in the meantime)
                        chat["title"], chat["titled"] = clean_title(title, fixed), True
            b_ = self.brains.get(chat.get("owner"))               # 🧠 retrain the tiny brains after every 10 new messages
            if b_ and not chat.get("incognito"):
                with self.lock:
                    n_ = sum(1 for c_ in self.chats.values() if c_.get("owner") == chat.get("owner") for m_ in c_["messages"] if m_.get("answers"))
                if n_ >= b_.messages_then + 10:
                    b_.messages_then = n_
                    threading.Thread(target=self._train_brains, args=(chat["owner"],), daemon=True).start()
            # 6. follow-up questions you might ask next
            if suggest and not self.stop_asked and not msg.get("suggestions"):
                last = next((a for a in reversed(msg["answers"]) if a["a"] and not a.get("refused") and not a.get("stopped")), None)
                if last:
                    self._set("suggesting")
                    try:
                        text = []
                        llm.chat_stream([{"role": "user", "content": SUGGEST_PROMPT.format(question=last["q"], answer=last["a"][:400])}],
                                        text.append, stop=lambda: self.stop_asked, max_tokens=48, temperature=0.7)
                        if not self.stop_asked:
                            with self.lock:
                                msg["suggestions"] = clean_suggestions("".join(text), last["q"])
                    except Exception:
                        pass                                       # no suggestions this time; the answer is still fine
            # 7. 🗜️ a long chat: summarize the older messages the AI no longer sees (they never run out of room)
            older = len(chat["messages"]) - 4                  # (the last 3 answered + this one are sent as they are)
            summ = chat.get("summary") or {"text": "", "upto": 0}
            if not self.stop_asked and not chat.get("incognito") and older - summ.get("upto", 0) >= 4:
                self._set("summarizing")
                try:
                    part = "\n".join("Student: %s\nAI: %s" % ((m.get("fixed") or m["you"])[:200], " ".join(a["a"] for a in m["answers"])[:300])
                                     for m in chat["messages"][summ.get("upto", 0):older] if m["answers"])
                    text = llm.ask(SUMMARY_PROMPT.format(old=summ.get("text") or "(nothing yet)", new=part[:3500]), max_tokens=200,
                                   temperature=0.2, stop=lambda: self.stop_asked)
                    if text and text.strip() and not self.stop_asked:
                        with self.lock:
                            chat["summary"] = {"text": text.strip()[:1200], "upto": older}
                except Exception:
                    pass                                          # (no summary this time: the chat still works)
        except Exception as e:
            why = str(e)
            if "timed out" in why:
                why = "the model took too long to answer"
            elif "HTTP Error 400" in why:
                why = "the model couldn't take a message that long. Try a shorter question, or start a new chat."
            elif "refused" in why.lower() or "Errno 111" in why:
                why = ("the AI model isn't running. Wait a minute if the Pi just started, or restart it on the Pi with: "
                       "sudo systemctl restart llamaserver")
            elif isinstance(e, (ConnectionError, http.client.HTTPException)):
                why = ("the model stopped in the middle of answering (on a Pi this usually means it ran out of memory). "
                       "Press 🔄 Try again")
            rescued = self._rescue(chat, msg, why)            # 🛟 never just an error: facts it can still find, then an honest reason
            with self.lock:
                if not rescued:
                    msg["error"] = why
        finally:
            with self.lock:
                self.busy, self.busy_chat = False, None
                self.stage = None
                self._count_use(chat.get("owner"), time.time() - t_work)
                if chat["id"] in self.chats:
                    self._save(chat)
                # (a finished answer while the page is in the background: the page shows a notification, feature 661)
                self.done_at[chat.get("owner")] = {"chat": chat["id"], "title": chat.get("title", ""), "time": time.time()}
                if chat.get("owner") in self.leaving:          # they signed out while it was writing: lock it all now
                    self._unload(chat["owner"])
            if not str(chat.get("owner", "")).startswith("guest-"):  # 🪝 your own script, if you made one (no chat words are passed)
                updater.fire("chat-finished", title=chat.get("title", ""), chat=chat["id"], seconds=round(time.time() - t_work),
                             answers=len(msg.get("answers") or []), error="yes" if msg.get("error") else "no")
            self.bot.hold_until = time.time() + 20             # carry on practicing soon, unless you ask again

    def _second(self, entry, convo):
        """Write a second, more creative answer, and show the two in a random order (so you can't tell which is which).
        Returns True if you pressed Stop (then only the first answer is kept)."""
        with self.lock:
            entry["b"], entry["writing_b"] = "", True
        stopped = self._write(entry, convo, CREATIVE, stage="second", field="b")
        with self.lock:
            if stopped or not entry["b"] or is_refusal(entry["b"]):
                entry.pop("b", None)
                return stopped
            entry["temps"] = [CAREFUL, CREATIVE]
            if random.random() < 0.5:
                entry["a"], entry["b"], entry["temps"] = entry["b"], entry["a"], [CREATIVE, CAREFUL]
        return False

    def _explain(self, entry, q):
        """It said no without saying why. Ask for the reason (and a safer question to ask instead).
        If even that's a bare refusal, the Pi writes a reason itself. Returns True if you pressed Stop."""
        with self.lock:
            entry["a"], entry["writing"], entry["explained"] = "", True, True
        stopped = self._write(entry, [{"role": "system", "content": EXPLAIN_SYSTEM},
                                      {"role": "user", "content": "The student's question: " + q}], 0.5, stage="explaining")
        if not stopped and (not has_reason(entry["a"]) or len(entry["a"]) < 25):
            with self.lock:
                entry["a"] = fallback_reason(q)
        return stopped

    def _write(self, entry, convo, temperature, stage="writing", field="a", ends_message=False, think=False):
        # (answers don't say where looked-up facts came from: the sources are links under the answer)
        tidy = plain_math if re.search(r"wiki", entry.get("q", ""), re.I) else (lambda t: plain_math(hide_source(t)))
        """Live typing: stream the answer into entry[field]. Returns True if you pressed Stop."""
        self._set(stage)
        flag = "writing" if field == "a" else "writing_b"
        raw = [""]

        def add(piece):
            raw[0] += piece
            shown, nxt = split_next(raw[0])
            with self.lock:
                entry[field] = tidy(shown)
                if nxt is not None and field == "a":
                    if "next" not in entry and ends_message:
                        self._set("suggesting")         # the answer is done: you can already send your next question
                    entry["next"] = nxt
        stopped = False
        t_think = [None]

        def thought(piece):                          # 🤔 the reasoning streams into its own fold-out box
            if t_think[0] is None:
                t_think[0] = time.time()
                self._set("thinking")
            with self.lock:
                entry["thinking"] = entry.get("thinking", "") + piece
                entry["thought_seconds"] = round(time.time() - t_think[0])
        budget = getattr(self, "think_chars", THINK_CHARS)
        too_long = lambda: think and not raw[0] and len(entry.get("thinking", "")) > budget   # the thinking budget
        try:
            with self.bot.llm.smart(entry.get("smart", False)):
                stopped = self.bot.llm.chat_stream(convo, add, stop=lambda: self.stop_asked or too_long(), max_tokens=self.max_tokens + (budget // 3 if think else 0),
                                                   temperature=temperature, think=think, on_think=thought if think else None)
                if field == "a":
                    entry["model"] = self.bot.llm.used()   # (which model wrote it: shown under the answer)
            if think and stopped and not self.stop_asked:
                stopped = False                      # (it ran out of thinking budget: the answer is written next, from its notes)
        finally:                                    # even if the model crashes halfway, it's not "writing" any more
            with self.lock:
                entry[field] = entry[field].strip()
                entry[flag] = False
                if field == "a":
                    if "next" not in entry and ends_message:  # follow-ups written without "Next questions:" ("...Deimos. | What is...?")
                        m = re.search(r"\s+\|\s*([^|]{6,}\?)(?:\s*\|\s*[^|]{6,}\?)*\s*$", entry[field])
                        if m:
                            entry["next"], entry[field] = entry[field][m.start():].strip(" |"), entry[field][:m.start()].strip()
                    if "next" in entry:              # the follow-ups came after the answer, so the answer is complete
                        nxt = entry.pop("next")
                        # (cut off by your next question: half-written suggestions like "What is the?" are dropped)
                        entry["next_q"] = [] if self.cut_in else clean_suggestions(nxt.replace("|", "\n"), entry["q"])
                        stopped = False
                    entry["stopped"] = stopped
        return stopped
