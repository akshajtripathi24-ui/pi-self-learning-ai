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
import os
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request

WIKI = "https://en.wikipedia.org/w/api.php"
PAGE = "https://en.wikipedia.org/wiki/"
import threading as _threading
SITE = _threading.local()
_inflight, _inflight_lock = {}, _threading.Lock()          # 🌍 this answer's Wikipedia (Simple English or another language), search filter, and "fresh only"


def use(api=None, page=None, filter_=None, fresh=False):
    """Set for the thread that's answering (one answer at a time): which Wikipedia, which topic filter, and whether
    saved copies may be used (sports scores and records are always fetched fresh: feature 100)."""
    SITE.api, SITE.page, SITE.filter, SITE.fresh = api, page, filter_, fresh


def _api():
    return getattr(SITE, "api", None) or WIKI


def page_url(title):
    return (getattr(SITE, "page", None) or PAGE) + urllib.parse.quote(title.replace(" ", "_"))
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


# "the largest planet", "the fastest animal", "the first person to...": a fact to look up, even with no name in it (the
# 2B answered "What is the largest planet?" from memory, and said Jupiter is "more than twice the size of Earth")
SUPERLATIVE = re.compile(r"\b(?:largest|biggest|smallest|tallest|shortest|longest|fastest|slowest|highest|lowest|deepest|oldest|"
                         r"youngest|heaviest|lightest|hottest|coldest|richest|most|least|first|last)\b", re.I)


def needs_lookup(question, earlier=""):
    """Would looking it up help? Facts about the world, yes. Math, opinions, coding or questions about you, no.
    A follow-up like "When did it launch?" is looked up if the question before it was."""
    q = question.strip()
    if len(q) < 8 or LIVE.search(q) or NOT_FACT.search(ABOUT.sub("about", q)):
        return False
    if RECENT.search(q):
        return True
    if FACT.search(q) and (_has_name(q) or SUPERLATIVE.search(q)):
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


FORMAT = re.compile(r"[,.;:?!]?\s*\b(?:(?:in|using|with|answer\s+in)\s+)?(?:one|two|three|four|five|a\s+few|a|\d+)\s+(?:short\s+)?(?:sentences?|paragraphs?|words?|lines?|"
                    r"bullet\s+points?)\b|\b(?:briefly|in\s+short|simply|in\s+simple\s+words|explain\s+like\s+i'?m\s+\d+|for\s+a\s+\d+[- ]year[- ]old)\b", re.I)


def search_words(question, earlier=""):
    """The question without its little words (or time words). A follow-up like "when did it launch?" borrows words from
    the question before."""
    keep = _keep
    question = FORMAT.sub(" ", question)                 # ("in two sentences" is how to answer, not what to look up)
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
    raw = [p for p in JOIN.split(ABOUT.sub("", FORMAT.sub(" ", question))) if p.strip()]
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


VERB = re.compile(r"\b(?:is|are|was|were|be|been|has|have|had|will|would|can|could|may|might|does|did|do|became|made|won|"
                  r"held|led|took|gave|began|came|went|said|says)\b|\w(?:ed|es)\b", re.I)


def _fragment(s):
    """A broken piece of a sentence (from a list or a table in the page), like "10-inch version release in July
    2026." or "The models in bold are devices of the latest generation:". The AI turned those into wrong facts."""
    return len(s.split()) < 5 or s.rstrip().endswith(":") or not VERB.search(s)


def best_sentences(text, question, recent, most=MOST_CHARS, title=""):
    """The sentences that fit the question best: the most question words in them (and the newest years, if the question
    is about something recent). The page's first sentence always comes first, since it says what the page is about."""
    intro_end = text.find("\n==")                  # the opening paragraphs (before the first heading) sum up the page
    intro = text[:intro_end] if intro_end > 0 else text
    paras = [p.strip() for p in text.split("\n") if p.strip() and not p.strip().startswith("==")]
    sents = [s.strip() for p in paras for s in SENTENCE.split(p) if 25 <= len(s.strip()) <= 400]
    sents = sents[:1] + [s for s in sents[1:] if not _fragment(s)]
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
    top = max([sc for sc, _, _ in scored] or [0])
    for score, _, s in sorted(scored, reverse=True):
        # (only clearly on-topic sentences: for Everest's height, "start from this coastline" scored a little, and
        # the AI then mixed it into the answer)
        if score <= 0 or score < top * 0.4 or size + len(s) > most:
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
    url = _api() + "?" + urllib.parse.urlencode(dict(params, format="json", formatversion="2", utf8="1"))
    hit = _cache.get(url)
    if hit and time.time() - hit[0] < 600 and not getattr(SITE, "fresh", False):
        return hit[1]
    with _inflight_lock:                                 # ⚡ the same page already being read (by the lookup that starts while
        ev = _inflight.get(url)                          # your spelling is fixed, feature 492): wait for it, don't read it twice
        mine = ev is None
        if mine:
            ev = _inflight[url] = _threading.Event()
    if not mine:
        ev.wait(timeout)
        hit = _cache.get(url)
        if hit:
            return hit[1]
    try:
        data = _fetch(url, timeout)                      # (only real answers get here: errors raise, so they're never kept)
    finally:
        if mine:
            with _inflight_lock:
                _inflight.pop(url, None)
    if mine:
        _cache[url] = (time.time(), data)
        ev.set()
    if len(_cache) > 50:
        _cache.clear()
    _cache[url] = (time.time(), data)
    return data


CACHE_DB = os.environ.get("WIKI_CACHE", os.path.join(os.path.expanduser("~"), ".cache", "pi-ai", "wikipedia.db"))
FRESH_DAYS = 7
STALE = {"used": False}


def _disk(url, data=None):
    """🗄️ Feature 316: a local copy of every page it looked up (SQLite). Fresh copies (under 7 days) are used straight
    away, so repeat lookups are instant; an older copy is used only if Wikipedia can't be reached (and the answer says so)."""
    import sqlite3
    try:
        os.makedirs(os.path.dirname(CACHE_DB), exist_ok=True)
        with sqlite3.connect(CACHE_DB, timeout=3) as db:
            db.execute("CREATE TABLE IF NOT EXISTS pages (url TEXT PRIMARY KEY, time REAL, data TEXT)")
            if data is not None:
                db.execute("INSERT OR REPLACE INTO pages VALUES (?, ?, ?)", (url, time.time(), json.dumps(data)))
                db.execute("DELETE FROM pages WHERE time < ?", (time.time() - 90 * 86400,))
                return None
            row = db.execute("SELECT time, data FROM pages WHERE url = ?", (url,)).fetchone()
            return (row[0], json.loads(row[1])) if row else None
    except Exception:
        return None


def _fetch(url, timeout):
    hit = _disk(url)
    if hit and time.time() - hit[0] < FRESH_DAYS * 86400 and not getattr(SITE, "fresh", False):
        return hit[1]
    try:
        data = _fetch_live(url, timeout)
    except OSError:
        if hit:                                          # (offline, or Wikipedia is busy: the older copy, marked as old)
            STALE["used"] = time.strftime("%d %b %Y", time.localtime(hit[0]))
            return hit[1]
        raise
    _disk(url, data)
    return data


def _fetch_live(url, timeout):
    """Wikipedia's answer. "Too many requests" (429) and "Search is currently too busy" are retried after 1.5, 3 and
    6 seconds. If it's still busy, it raises OSError, so the chat says it couldn't look it up (instead of quietly
    answering from memory, as if Wikipedia had found nothing)."""
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    for attempt in (1, 2, 3, 4):
        busy = None
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = json.loads(r.read().decode("utf-8"))
            if "error" not in data:
                return data
            busy = "%s: %s" % (data["error"].get("code"), data["error"].get("info", ""))   # e.g. "cirrussearch-too-busy-error"
        except urllib.error.HTTPError as e:
            if e.code != 429:
                raise
            busy = "429 too many requests"
        if attempt == 4:
            raise OSError("Wikipedia didn't answer: " + busy)
        time.sleep(1.5 * 2 ** (attempt - 1))


def _query(params, timeout):
    return _get(dict(params, action="query", prop="extracts|pageprops|info", explaintext="1", exsectionformat="wiki",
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


# (exact phrases: "single" and "series" alone matched "Series of low-cost single-board computers", the Raspberry Pi)
MEDIA = re.compile(r"\b(?:film|movie|album|song|novel|band|(?:tv|television|web|animated|anime|book|comic) series|video game|episode|"
                   r"musical|opera|poem|play by|single by|short story)\b", re.I)


ASKS = {"book": r"\b(?:wrote|write|written|writer|author|authors|book|books|read|novel|poem|poet|chapter|published)\b",
        "screen": r"\b(?:watch|watched|film|films|movie|movies|starred|starring|actor|actress|directed|director|cast|season|episode|show)\b",
        "music": r"\b(?:sing|sang|sung|singer|song|songs|album|band|music|lyrics|rapper|concert)\b",
        "game": r"\b(?:game|games|play|played|gaming|level|console)\b"}
KIND = {"novel": "book", "poem": "book", "short story": "book", "book series": "book", "comic series": "book", "play by": "book",
        "film": "screen", "movie": "screen", "tv series": "screen", "television series": "screen", "web series": "screen",
        "animated series": "screen", "anime series": "screen", "episode": "screen", "musical": "screen", "opera": "music",
        "album": "music", "song": "music", "single by": "music", "band": "music", "video game": "game"}


def _asks_for(media, question):
    """Does the question want this kind of thing? ("Who wrote Pride and Prejudice?" wants the novel.)"""
    return bool(re.search(ASKS.get(KIND.get(media.lower(), ""), r"$^"), question, re.I))


def _search(words, question, timeout):
    """Wikipedia's search, but not just its first result: the top 5 are ranked by how well their one-line description,
    title and first sentence match the question. (For "Who was the first person to walk on the Moon?", Wikipedia's
    first result was "A Walk on the Moon", a 1999 film; "Apollo 11: First crewed Moon landing" was 5th. For "What is
    the capital of Australia?", "Canberra: Capital city of Australia" was 5th.) Then that page's whole text."""
    flt = getattr(SITE, "filter", None)
    r = _get({"action": "query", "generator": "search", "gsrsearch": words + ((" " + flt) if flt else ""), "gsrlimit": "5", "gsrwhat": "text", "prop": "extracts|pageprops",
              "exintro": "1", "explaintext": "1", "exlimit": "5", "redirects": "1"}, timeout).get("query", {})
    want = {_stem(w) for w in re.findall(r"[\w'-]+", words.lower()) if w not in LITTLE}
    def score(p):
        has = lambda text: len(want & {_stem(w) for w in re.findall(r"[\w'-]+", (text or "").lower())})
        desc = (p.get("pageprops") or {}).get("wikibase-shortdesc", "")
        first = re.split(r"(?<=[.!?])\s", p.get("extract", "").strip(), maxsplit=1)[0]
        title = {_stem(w) for w in re.findall(r"[\w'-]+", re.sub(r"\(.*?\)", "", p.get("title", "")).lower()) if w not in LITTLE}
        extra = len(title - want)                            # title words you didn't ask about: "1996 Mount Everest disaster"
        new_in_desc = len((want - title) & {_stem(w) for w in re.findall(r"[\w'-]+", desc.lower())})   # (not just its title again)
        # (weights picked by trying 288 settings on 21 questions: these got every one right, and so did the settings
        # around them. A heavier description weight picked "Milwaukee Deep: Deepest part of the Atlantic Ocean" for
        # "the deepest part of the ocean", over Wikipedia's own first result, the Challenger Deep.)
        sc = new_in_desc + has(p.get("title")) + has(first) - 0.8 * (p.get("index", 1) - 1) - 0.5 * min(extra, 4)
        if title and not extra:
            sc += 2                                          # every word of its name is in the question: "Mount Everest"
        media = MEDIA.search(desc)
        if media and not MEDIA.search(question) and not _asks_for(media.group(0), question):
            sc -= 6                                          # a film or a song with the same words, when you didn't ask about one
        bracket = re.search(r"\((.*?)\)", p.get("title", ""))
        if bracket and not want & {_stem(w) for w in re.findall(r"[\w'-]+", bracket.group(1).lower())}:
            sc -= 2                                          # "Pride and Prejudice (1995 TV series)", when you didn't say TV
        if p.get("title", "").startswith("List of"):
            sc -= 3
        return sc
    ranked = sorted((p for p in r.get("pages", []) if _usable(p)), key=score, reverse=True)
    if not ranked:
        return None
    found = _query({"titles": ranked[0]["title"]}, timeout).get("pages", [])
    if found and _usable(found[0]):                           # 🔗 the other good search results: related topics (feature 321)
        found[0]["related"] = [p["title"] for p in ranked[1:4] if not p.get("title", "").startswith("List of")]
    return found[0] if found and _usable(found[0]) else None


def find_pages(asked, timeout=6, question=""):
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
            page = _search(words, question, timeout)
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
    if OFFLINE["first"]:                                 # 📴 "offline first": your downloaded copy before the internet
        got = offline_lookup(asked, question, each)
        if got:
            return got
    try:
        pages = find_pages(asked, timeout, question)
    except OSError:                                      # 📴 no internet: your downloaded Wikipedia (Kiwix), if there is one
        got = offline_lookup(asked, question, each)
        if got:
            return got
        raise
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
        desc = (page.get("pageprops") or {}).get("wikibase-shortdesc", "")
        if text and desc:                                    # Wikipedia's one-line description: "Smartphone made by Apple"
            text = "%s: %s. %s" % (_as_asked(title, question), desc.rstrip("."), text)
        if text:
            found.append({"title": _as_asked(title, question), "url": page_url(title), "text": text,
                          "updated": (page.get("touched") or "")[:10] or None,      # 📅 when the page last changed (feature 64)
                          "related": page.get("related") or []})
    if not found:
        return None
    if len(found) == 1:
        return dict(found[0], sources=found)
    return {"title": " + ".join(f["title"] for f in found), "url": found[0]["url"], "sources": found,
            "text": "\n".join('About %s: %s' % (f["title"], f["text"]) for f in found)}


OFFLINE = {"first": os.environ.get("PI_OFFLINE_FIRST") == "1"}


def offline_lookup(asked, question, each=None):
    """The same answer shape as lookup(), from a .zim file on the Pi (feature 301). None if there isn't one or nothing fits."""
    try:
        import kiwix
        if not kiwix.available():
            return None
        each = each or MOST_CHARS
        found = []
        for words in asked:
            hits = kiwix.find(words, 1)
            ws = [w for w in words.split() if len(w) > 2]
            tries = [" ".join(ws[i:i + n]) for n in (3, 2) for i in range(len(ws) - n, -1, -1)] + sorted(ws, key=len, reverse=True)
            for t in tries:                              # (a long search like "bees live honey bee colony" finds nothing in a
                if hits:                                 # small index: try shorter pieces, the end of the question first)
                    break
                hits = kiwix.find(t, 1)
            if not hits:
                continue
            zim, path, title = hits[0]
            if any(f["title"] == title for f in found):
                continue
            title, text = kiwix.article(zim, path)
            text = best_sentences(text, question + " " + words, False, most=each, title=title)
            if text:
                found.append({"title": title, "text": text, "offline": os.path.basename(zim), "related": [],
                              "url": "/api/kiwix?" + urllib.parse.urlencode({"zim": os.path.basename(zim), "path": path})})
    except Exception as e:
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "Offline Wikipedia didn't work:", repr(e)[:200], flush=True)
        return None
    if not found:
        return None
    if len(found) == 1:
        return dict(found[0], sources=found)
    return {"title": " + ".join(f["title"] for f in found), "url": found[0]["url"], "sources": found, "offline": found[0]["offline"],
            "text": "\n".join('About %s: %s' % (f["title"], f["text"]) for f in found)}


def note(found):
    """What the AI is told about what was looked up. (Short: on a Pi, it's read before the first word of the answer.
    It doesn't say where the facts are from: the answer just answers, and the page shows the sources as links.)"""
    # (1 or 2 sentences: the 2B's extra sentences were where it made things up, like Armstrong "becoming commander
    # on August 5, 1969", his birthday)
    return ("\nFacts you just looked up. Answer in 1 or 2 sentences: the answer, and at most one more fact from them. "
            "Use only their facts, numbers and dates. Don't say where they "
            "came from. If they don't answer the question, say you don't know. If they're about something with a slightly "
            "different name than asked (like the iPhone 18 Pro for \"iPhone 18\"), say so.\n%s" % found["text"])


def unsupported_numbers(answer, facts, question=""):
    """Numbers in the answer that aren't in the looked-up facts (or the question, or today's date): the AI may have
    made them up. Small numbers (0 to 10) are skipped, and a rounded number counts (8,849 for 8,848.86)."""
    def nums(t):
        out = []
        for x in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", t or ""):
            try:
                out.append(float(x.replace(",", "").rstrip(".")))
            except ValueError:
                pass
        return out
    today = datetime.date.today()
    known = nums(facts) + nums(question) + [today.year, today.day]
    bad = []
    for x in nums(answer):
        if x <= 10 or x in bad:
            continue
        if not any(abs(x - k) <= max(abs(k) * 0.006, 0.5) for k in known):
            bad.append(x)
    return [str(int(x)) if x == int(x) and 1000 <= x <= 2100 else "{:,}".format(int(x)) if x == int(x) else str(x) for x in bad]

