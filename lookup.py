"""Looking things up, so the chat knows about things newer than the AI model.

An AI model only knows what was in its training text, up to a date called its "knowledge cutoff". Ask it about anything
newer and it either says it doesn't know or, worse, makes something up. So for questions about facts (people, places,
events, "the newest...", anything with a recent year), the Chat tab first looks the question up on Wikipedia, picks the
few sentences that fit the question best, and gives them to the AI to answer from. The answer shows which page it used.

Privacy: only the search words (the question without the little words) are sent to Wikipedia. Never your name, your
account, or the rest of your chat. To switch it off, add "lookup": false to config.json.
"""
import datetime
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request

WIKI = "https://en.wikipedia.org/w/api.php"
PAGE = "https://en.wikipedia.org/wiki/"
AGENT = "PiSelfLearningAI/1.0 (a student project on a Raspberry Pi)"   # Wikipedia asks programs to say who they are
MOST_CHARS = 900             # how much looked-up text the AI reads (more text = a longer wait on a Pi)

# questions about something that changes, or that happened recently
RECENT = re.compile(r"\b(?:latest|newest|current|currently|recent|recently|right now|nowadays|today|this year|this month|"
                    r"this week|this season|these days|so far|upcoming|last year|last month|last week|last season|news|"
                    r"anymore|still|yet|now|20[2-9]\d)\b", re.I)
# questions asking for a fact
FACT = re.compile(r"^\s*(?:who|what|what's|whats|when|where|which|how (?:many|much|old|tall|far|big|long|fast|high|deep)|"
                  r"is|are|was|were|did|does|do|has|have|will|(?:can you |please )?tell me (?:more )?about|name)\b", re.I)
# questions that are about you, or ask it to make or do something: looking those up wouldn't help
NOT_FACT = re.compile(r"\b(?:write|code|program|function|script|draw|make me|help me|how (?:do|can|should|would) (?:i|you|we)|"
                      r"my|me|i'm|im|i am|myself|you|your|yourself|joke|story|poem|explain how|what if)\b", re.I)
LITTLE = set("""a an the of to in on at by for from with about into over under and or but if then than so as is are was were
be been being am do does did doing has have had having will would can could should shall may might must what what's whats who
whom whose which when where why how there here this that these those it its it's they them their he him his she her we us our
tell me please name know any some many much very really just also ever even like""".split())
# things that change by the minute: Wikipedia can't help with these (the AI says it can't check live things)
LIVE = re.compile(r"\b(?:weather|forecast|raining|snowing|temperature (?:outside|today|now)|what time is it|time is it|"
                  r"stock price|share price|price of|score (?:of|in) (?:the|tonight)|traffic)\b", re.I)
PRONOUN = re.compile(r"\b(?:it|its|they|them|their|he|him|his|she|her|that|this|there)\b", re.I)
SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])")
YEAR = re.compile(r"\b(?:19|20)\d\d\b")


def today():
    """Today's date, said the way people say it ("Friday, December 18, 2026"). Models don't know what day it is."""
    d = datetime.date.today()
    return "%s, %s %d, %d" % (d.strftime("%A"), d.strftime("%B"), d.day, d.year)


def _has_name(q):
    """A name of something, like "Artemis II", "FIFA", "Raspberry Pi" or "R2-D2": a capital letter not at the start,
    letters mixed with numbers, or a year. (Plain numbers, like in "12 times 7", don't count.)"""
    words = re.findall(r"[A-Za-z0-9][\w'-]*", q)
    return any(w[0].isupper() or (re.search(r"\d", w) and re.search(r"[A-Za-z]", w)) or YEAR.fullmatch(w) for w in words[1:])


def needs_lookup(question, earlier=""):
    """Would looking it up help? Facts about the world, yes. Math, opinions, coding or questions about you, no.
    A follow-up like "When did it launch?" is looked up if the question before it was."""
    q = question.strip()
    if len(q) < 8 or LIVE.search(q) or NOT_FACT.search(re.sub(r"^\s*(?:can you |please )?tell me (?:about|more about)\b", "about", q, flags=re.I)):
        return False
    if RECENT.search(q):
        return True
    if FACT.search(q) and _has_name(q):
        return True
    return bool(earlier and FACT.search(q) and PRONOUN.search(q) and needs_lookup(earlier))


# words that are about time, not the thing itself ("the newest Raspberry Pi"): searching for them finds the wrong page
# (Wikipedia gave "Orange Pi" for "newest Raspberry Pi"), so they're left out of the search (but years stay in)
TIME_WORDS = re.compile(r"^(?:latest|newest|current|currently|recent|recently|now|nowadays|today|upcoming|still|yet|anymore|"
                        r"news|last|next|this|these|days|so|far|right)$", re.I)
# when the question uses one word, the answer often uses another ("how tall" is answered with "height" or "metres")
ALSO = {"tall": "height elevation", "high": "height elevation",
        "won": "winner winners champion champions defeated beat final title", "win": "winner winners champion champions defeated beat final title",
        "winner": "won champion champions defeated beat final", "old": "born age", "far": "distance",
        "big": "size area largest", "large": "size area largest", "long": "length",
        "newest": "latest announced released launched", "latest": "newest announced released launched",
        "current": "currently incumbent", "launch": "launched lifted", "invented": "invention inventor created",
        "made": "created built developed", "died": "death", "born": "birth"}
MONTH = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b")


def search_words(question, earlier=""):
    """The question without its little words (or time words). A follow-up like "when did it launch?" borrows words from
    the question before."""
    def keep(text):
        return [w for w in re.findall(r"[\w'-]+", text) if w.lower().strip("'") not in LITTLE and not TIME_WORDS.match(w)]
    words = keep(question)
    if earlier and (PRONOUN.search(question) or len(words) < 2):
        words = keep(earlier)[:5] + words
    return " ".join(words[:10])


def _stem(w):
    w = w.lower()
    for end in ("ing", "ed", "es", "s"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            return w[:-len(end)]
    return w


def best_sentences(text, question, recent, most=MOST_CHARS, title=""):
    """The sentences that fit the question best: the most question words in them (and the newest years, if the question
    is about something recent). The page's first sentence always comes first, since it says what the page is about."""
    intro_end = text.find("\n==")                  # the opening paragraphs (before the first heading) sum up the page
    intro = text[:intro_end] if intro_end > 0 else text
    paras = [p.strip() for p in text.split("\n") if p.strip() and not p.strip().startswith("==")]
    sents = [s.strip() for p in paras for s in SENTENCE.split(p) if 25 <= len(s.strip()) <= 400]
    if not sents:
        return ""
    asked = [w.lower() for w in re.findall(r"[\w'-]+", question) if w.lower() not in LITTLE]
    # each question word, with the words that mean the same ("tall": height, elevation), counts once. The page's own
    # name ("Everest") doesn't count: the whole page is about it, and "Its height was..." doesn't even say it
    about = {_stem(w) for w in re.findall(r"[\w'-]+", title.lower())}
    groups = [{_stem(w)} | {_stem(x) for x in ALSO.get(w, "").split()} for w in asked if _stem(w) not in about]
    want = set().union(*groups) if groups else set()
    words_in = [{_stem(w) for w in re.findall(r"[\w'-]+", s)} for s in sents]
    # a word in almost every sentence (like the page's own name) tells you little; a rare one ("won") tells you a lot
    rare = {w: math.log((len(sents) + 1) / (1 + sum(w in have for have in words_in))) for w in want}
    asks_when = re.search(r"\bwhen\b|\bwhat year\b", question, re.I)
    asks_number = re.search(r"\bhow (?:many|much|tall|far|big|long|old|high|deep|fast)\b", question, re.I)
    scored = []
    for i, s in enumerate(sents[1:], 1):
        score = sum(max([rare[w] for w in g & words_in[i]], default=0) for g in groups)
        if asks_when and (YEAR.search(s) or MONTH.search(s)):
            score += 0.5
        if asks_number and re.search(r"\d", s):
            score += 0.5
        if score > 0 and s in intro:             # the opening paragraphs have the up-to-date summary (Everest's
            score *= 1.5                         # height today, not how it was first measured in the 1850s)
        years = [int(y) for y in YEAR.findall(s)]
        if recent and years:                     # about something recent: sentences with this year or last year count more
            score += 0.5 if max(years) >= datetime.date.today().year - 1 else 0
            score += max(years) / 100000.0       # (and between two equal sentences, the newer year wins)
        scored.append((score, -i, s))
    picked, size = [sents[0]], len(sents[0])
    for score, _, s in sorted(scored, reverse=True):
        if score <= 0 or size + len(s) > most:
            continue
        picked.append(s)
        size += len(s)
    order = {s: i for i, s in enumerate(sents)}
    return " ".join(sorted(picked, key=lambda s: order[s]))


def _get(params, timeout):
    url = WIKI + "?" + urllib.parse.urlencode(dict(params, format="json", formatversion="2", utf8="1"))
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 2:      # 429 = "too many requests": wait a second and try once more
                raise
            time.sleep(1.5)


def lookup(question, earlier="", timeout=6):
    """Looks it up on Wikipedia. Returns {"title", "url", "text"}, or None if nothing fitted. Raises OSError if offline."""
    words = search_words(question, earlier)
    if not words:
        return None
    # one request: search, and get the top page's text (as plain text) in the same go
    page = _get({"action": "query", "generator": "search", "gsrsearch": words, "gsrlimit": "1", "gsrwhat": "text",
                 "prop": "extracts", "explaintext": "1", "exsectionformat": "wiki", "redirects": "1"}, timeout)
    pages = page.get("query", {}).get("pages", [])
    if not pages:
        return None
    text, title = pages[0].get("extract", ""), pages[0].get("title", "")
    text = best_sentences(text, question + " " + words, bool(RECENT.search(question)), title=title)
    if not text:
        return None
    return {"title": title, "url": PAGE + urllib.parse.quote(title.replace(" ", "_")), "text": text}


def note(found):
    """What the AI is told about what was looked up."""
    return ("\nYou looked this up on Wikipedia just now (the page \"%s\"). It is newer than what you learned in training, so "
            "if it answers the question, trust it over your memory and say it's from Wikipedia. If it doesn't answer the "
            "question, say you couldn't find it, instead of guessing:\n%s" % (found["title"], found["text"]))
