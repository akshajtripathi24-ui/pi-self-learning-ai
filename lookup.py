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
MOST_TOPICS = 3              # "the iPhone 17 and 18" is 2 things to look up; at most 3 (each gets 650 characters)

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


def _named(w, first=False):
    """Is this word part of a name? A capital letter (not just the question's first letter), a capital inside the word
    ("iPhone", "eBay", "macOS": these start with a small letter, so they used to be missed), letters mixed with numbers,
    or a year."""
    return bool((not first and w[0].isupper()) or any(c.isupper() for c in w[1:])
                or (re.search(r"\d", w) and re.search(r"[A-Za-z]", w)) or YEAR.fullmatch(w))


def _has_name(q):
    """A name of something, like "Artemis II", "FIFA", "Raspberry Pi", "R2-D2" or "iPhone 17". (Plain numbers, like in
    "12 times 7", don't count.)"""
    words = re.findall(r"[A-Za-z0-9][\w'-]*", q)
    return any(_named(w, i == 0) for i, w in enumerate(words))


# asking what it knows about something is a fact question, not a question about the AI ("you")
ABOUT = re.compile(r"^\s*(?:can you |could you |please )?(?:tell me (?:more )?about|what (?:do|can) you (?:know|tell me) about|"
                   r"do you know (?:anything |much )?about|have you heard (?:of|about))\b", re.I)


def needs_lookup(question, earlier=""):
    """Would looking it up help? Facts about the world, yes. Math, opinions, coding or questions about you, no.
    A follow-up like "When did it launch?" is looked up if the question before it was."""
    q = question.strip()
    if len(q) < 8 or LIVE.search(q) or NOT_FACT.search(ABOUT.sub("about", q)):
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
        "made": "created built developed", "died": "death", "born": "birth",
        "out": "released release launched announced available", "come": "release released launch announced",
        "release": "released launched announced", "specs": "display chip camera battery storage processor screen",
        "features": "display chip camera battery feature", "price": "priced cost costs", "cost": "price priced costs",
        "better": "improved upgraded faster larger brighter", "difference": "unlike compared improved upgraded"}
MONTH = re.compile(r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\b")


def _keep(text):
    return [w for w in re.findall(r"[\w'-]+", text) if w.lower().strip("'") not in LITTLE and not TIME_WORDS.match(w)]


def search_words(question, earlier=""):
    """The question without its little words (or time words). A follow-up like "when did it launch?" borrows words from
    the question before."""
    keep = _keep
    question = ABOUT.sub("", question)                   # ("do you know anything about X": search for X, not "you anything")
    words = keep(question)
    if earlier and (PRONOUN.search(question) or len(words) < 2):
        words = keep(earlier)[:5] + words
    return " ".join(words[:10])


def _name_run(words, starts_question=False):
    """The longest run of name words (or numbers next to them): "specs iPhone 17" -> "iPhone 17". (The question's first
    word has a capital only because it starts the sentence: "Compare the iPhone 17" isn't about "Compare".)"""
    best, run = [], []
    for i, w in enumerate(words):
        if _named(w, starts_question and i == 0) or (run and w.isdigit()):
            run.append(w)
        else:
            run = []
        if len(run) > len(best):
            best = list(run)
    return best


JOIN = re.compile(r"\s*(?:,|\band\b|\bor\b|\bvs\.?|\bversus\b|\bcompared (?:to|with)\b|&)\s*", re.I)


def topics(question, earlier=""):
    """What to look up: usually one thing, but "the iPhone 17 and 18" or "iPhone 17 vs Pixel 10" is two (one page each).
    Only split when it's things with model numbers or versions: "France and England" stays one search, because the
    question is about both together."""
    whole = search_words(question, earlier)
    raw = [p for p in JOIN.split(ABOUT.sub("", question)) if p.strip()]
    parts = [(_keep(p), i == 0 and _keep(p)[:1] == re.findall(r"[\w'-]+", p)[:1]) for i, p in enumerate(raw)]
    parts = [(p, first) for p, first in parts if p]
    if len(parts) < 2:
        return [whole]
    found, head = [], None
    for p, first in parts:
        if p[0].isdigit() and head:                       # "... and 18": the 18 belongs to the name before ("iPhone")
            name = head + p
        else:
            name = _name_run(p, first)
            if head and len(name) == 1 and not re.search(r"\d", name[0]):
                name = head + name                        # "the iPhone 17 and Air": the Air is an iPhone too
        if not name:
            if not found:                                 # "Which is better, the iPhone 17 or 18?": skip "Which is better"
                continue
            return [whole]
        if head is None or not p[0].isdigit():
            head = [w for w in name if not w.isdigit()] or head
        found.append(" ".join(name))
    if len(found) < 2 or not any(re.search(r"\d", t) for t in found) or any(t.isdigit() for t in found):
        return [whole]
    return list(dict.fromkeys(found))[:MOST_TOPICS]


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
    # "What is the iPhone 17?" has no words but the page's name, so nothing scored, and the AI got one sentence
    # ("a smartphone made by Apple") and said it didn't have the details. Fill up with the opening summary, in order.
    for s in [s for s in sents if s in intro]:
        if size >= most * 0.6:
            break
        if s not in picked and size + len(s) <= most:
            picked.append(s)
            size += len(s)
    order = {s: i for i, s in enumerate(sents)}
    return " ".join(sorted(picked, key=lambda s: order[s]))


_cache = {}                  # the same request in the last 10 minutes (a follow-up question): no need to ask Wikipedia again


def _get(params, timeout):
    url = WIKI + "?" + urllib.parse.urlencode(dict(params, format="json", formatversion="2", utf8="1"))
    hit = _cache.get(url)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    data = _fetch(url, timeout)
    if len(_cache) > 50:
        _cache.clear()
    _cache[url] = (time.time(), data)
    return data


def _fetch(url, timeout):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for attempt in (1, 2, 3, 4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 4:      # 429 = "too many requests": wait a little and try again (3 times:
                raise                              # 1.5, 3 and 6 seconds)
            time.sleep(1.5 * 2 ** (attempt - 1))


def _query(params, timeout):
    return _get(dict(params, action="query", prop="extracts|pageprops", explaintext="1", exsectionformat="wiki",
                     redirects="1"), timeout).get("query", {})


def _usable(page):
    return page and not page.get("missing") and "disambiguation" not in page.get("pageprops", {})


def _title_name(words):
    """A name with a number or a capital inside it ("iPhone 17", "Artemis II", "2026 World Cup"), tried as a page title
    first: searching for "iPhone 17 18" found the general "iPhone" page, but the page called "iPhone 17" is exactly right."""
    name = _name_run(words.split())
    if name and any(re.search(r"\d", w) or any(c.isupper() for c in w[1:]) for w in name):
        return " ".join(name)
    return None


def find_pages(asked, timeout=6):
    """A Wikipedia page for each thing asked about (None where nothing fits): the page with that name if there is one,
    otherwise Wikipedia's search. One request per page (Wikipedia only sends one whole page's text per request), and
    pages from the last 10 minutes aren't asked for again."""
    pages = {}
    for words in asked:
        name, page = _title_name(words), None
        if name:
            found = _query({"titles": name}, timeout).get("pages", [])
            page = found[0] if found and _usable(found[0]) else None
        if page is None:
            found = _query({"generator": "search", "gsrsearch": words, "gsrlimit": "1", "gsrwhat": "text"}, timeout).get("pages", [])
            page = found[0] if found and _usable(found[0]) else None
        pages[words] = page
    return pages


def _as_asked(title, question):
    """The page's name, spelled the way the question spells it: Wikipedia always starts with a capital ("IPhone 17"),
    but the question says "iPhone"."""
    first = title.split(" ")[0]
    m = re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(first), question, re.I)
    if m and m.group(0) != first and any(c.isupper() for c in m.group(0)):   # ("mount everest" stays "Mount Everest")
        return m.group(0) + title[len(first):]
    return title


def lookup(question, earlier="", timeout=6):
    """Looks it up on Wikipedia. Returns {"title", "url", "text", "sources"}, or None if nothing fitted. Raises OSError if
    offline. A question about 2 or 3 things ("the iPhone 17 and 18") gets a page for each."""
    asked = topics(question, earlier)
    if not asked or not asked[0]:
        return None
    each = MOST_CHARS if len(asked) == 1 else 650
    found = []
    pages = find_pages(asked, timeout)
    for words in asked:
        page = pages.get(words)
        if not page or any(f["title"] == page.get("title") for f in found):
            continue
        title = page.get("title", "")
        # each page is searched only with its own name: on the iPhone 17 page, the "18" of "iPhone 17 and 18"
        # matched "an 18 MP camera"
        others = {w.lower() for t in asked if t != words for w in t.split()} - {w.lower() for w in words.split()}
        own = " ".join(w for w in re.findall(r"[\w'-]+", question) if w.lower() not in others)
        text = best_sentences(page.get("extract", ""), own + " " + words, bool(RECENT.search(question)), most=each, title=title)
        if text:
            found.append({"title": _as_asked(title, question), "url": PAGE + urllib.parse.quote(title.replace(" ", "_")), "text": text})
    if not found:
        return None
    if len(found) == 1:
        return dict(found[0], sources=found)
    return {"title": " + ".join(f["title"] for f in found), "url": found[0]["url"], "sources": found,
            "text": "\n".join('About %s: %s' % (f["title"], f["text"]) for f in found)}


def note(found):
    """What the AI is told about what was looked up."""
    # (it doesn't say where the facts are from: the answer just answers, and the page shows the sources as links)
    return ("\nYou just looked this up, so here are facts that are newer than what you learned in training. If they "
            "answer the question, answer from them and trust them over your memory. Only use facts that are in them: "
            "don't add other facts, numbers or dates from memory. Don't say where the facts came from: never mention "
            "Wikipedia, a page, an article or a search, just answer. If they don't answer the question, say you don't "
            "know, instead of guessing. If they're about something with a slightly different name than what was asked "
            "(like the iPhone 18 Pro for \"iPhone 18\"), say so.\n%s" % found["text"])
