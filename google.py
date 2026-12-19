"""Looking things up with Google Search, so the chat can answer any question with up-to-date facts.

Google doesn't let programs read its normal search page, and its old search API (the Custom Search JSON API) is closed
to new users. So this uses Google's official way: the Gemini API with "Grounding with Google Search". Google searches
the web for the question, and its Gemini model writes the facts it found, with the websites it used. The chat's own AI
(on your Pi) then answers from those facts, and the answer shows the websites and Google's search suggestions.

It needs a free API key from Google AI Studio (see docs/07-chat.md): run  python3 setup-google.py  to add it. Without a
key, or when Google can't be used (no internet, the key stopped working, or the day's free searches are used up), the
chat looks things up on Wikipedia instead (lookup.py).

Privacy: Google gets the question (and, for a follow-up like "when did it come out?", the question before it), and
today's date. Never your name, your account or the rest of your chat. On Google's free tier, Google may use what it's
sent to improve its products, so don't put personal things in a question you want looked up. To switch Google off,
delete "google_api_key" from config.json, or set "search": "wikipedia".
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

import lookup

API = "https://generativelanguage.googleapis.com"
MODEL = "gemini-2.5-flash"     # Google's free tier includes Search grounding for the Gemini 2.5 Flash models
MOST_CHARS = 1100              # how much of Google's text the Pi's AI reads (more = a longer wait on a Pi)

PROMPT = """Today is {today}. Search Google, then write the facts someone needs to answer the question below: the newest
information, with exact names, numbers and dates. Write plain sentences (no lists, headings or markdown), at most
{chars} characters. If websites disagree, say so. If you can't find the answer, say so instead of guessing. Only answer
what the question asks.
{context}Question: {question}"""


class GoogleError(Exception):
    """Google couldn't be used. why: "key" (the key is wrong or switched off), "limit" (the day's free searches are used
    up, or too many at once), "offline" (no internet, or Google didn't answer) or "other"."""
    def __init__(self, why, detail=""):
        super().__init__("%s: %s" % (why, detail))
        self.why, self.detail = why, detail


def available(cfg):
    """Is Google set up? (A key in config.json, and "search" isn't switched to "wikipedia".)"""
    return bool(str(cfg.get("google_api_key") or "").strip()) and cfg.get("search", "google") != "wikipedia"


# Google can help with almost any question. These are the ones it can't: making something (a poem, code, a joke),
# talking to the AI itself, and the student's own chats. (Math is done by the math engine before this is asked.)
MAKE = re.compile(r"\b(?:write|rewrite|code|program|function|script|draw|poem|story|joke|essay|lyrics|riddle|"
                  r"make me|make up|come up with|pretend|role ?play|translate this|summari[sz]e this|fix my)\b", re.I)
CHAT = re.compile(r"^\s*(?:hi|hello|hey|yo|thanks|thank you|ok|okay|cool|nice|bye|good (?:morning|afternoon|evening|night))\b"
                  r"[\s!.,]*(?:there|you|again)?[\s!.,]*$|\b(?:who are you|what are you|your name|how are you|are you (?:a|an|real|alive|"
                  r"smart|ok)|do you (?:like|love|hate|feel|think)|what do you think|about yourself)\b", re.I)
OWN_CHATS = re.compile(r"\b(?:remember|what did i (?:ask|say)|i (?:asked|said|told you) (?:before|earlier)|my other chats?|"
                       r"last time)\b", re.I)
MATH_WORDS = re.compile(r"\b(?:solve|simplify|calculate|equation|how many [^?]* (?:left|in total|altogether|each)|each|divided|"
                        r"times|plus|minus|percent of|squared|cubed|square root|derivative|integral|average of|x\s*=)\b", re.I)


def should_search(question, earlier=""):
    """Would a Google search help answer this? For almost any question: yes."""
    q = question.strip()
    if len(q) < 4 or MAKE.search(q) or CHAT.search(q) or OWN_CHATS.search(q):
        return False
    if re.fullmatch(r"[\d\s+\-*/^().,=x×÷%?]+", q):                # plain math, like "12 * 7 =?"
        return False
    if re.search(r"\d", q) and MATH_WORDS.search(q):                # a math word problem: the math engine's job
        return False
    return True


def _post(url, body, key, timeout):
    req = urllib.request.Request(url, json.dumps(body).encode("utf-8"),
                                 {"Content-Type": "application/json", "x-goog-api-key": key})
    for attempt in (1, 2):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            text = e.read().decode("utf-8", "replace")[:400]
            if e.code in (400, 401, 403) and re.search(r"API.?KEY|PERMISSION|permission|key", text):
                raise GoogleError("key", text)
            if e.code == 429:
                raise GoogleError("limit", text)
            if e.code >= 500 and attempt == 1:                    # Google's side had a hiccup: try once more
                continue
            raise GoogleError("other", "HTTP %d %s" % (e.code, text))
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            if attempt == 1:
                continue
            raise GoogleError("offline", str(e)[:200])


def search(question, cfg, earlier="", timeout=25):
    """Searches Google for the question. Returns {"title", "url", "text", "sources", "provider", "search_html",
    "queries"}, or None if Google found nothing useful. Raises GoogleError if Google can't be used."""
    key = str(cfg.get("google_api_key") or "").strip()
    if not key:
        raise GoogleError("key", "no key")
    model = cfg.get("google_model") or MODEL
    context = ""
    if earlier and lookup.PRONOUN.search(question):               # "when did it come out?": say what "it" is
        context = "(This follows the earlier question: %s)\n" % earlier[:200]
    body = {"contents": [{"role": "user", "parts": [{"text": PROMPT.format(today=lookup.today(), chars=MOST_CHARS - 100,
                                                                          context=context, question=question[:400])}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {"temperature": 0.2, "maxOutputTokens": 600}}
    if "flash" in model and model.startswith("gemini-2.5"):
        body["generationConfig"]["thinkingConfig"] = {"thinkingBudget": 0}   # answer straight away (faster)
    url = (cfg.get("google_url") or API).rstrip("/") + "/v1beta/models/%s:generateContent" % urllib.parse.quote(model)
    data = _post(url, body, key, timeout)
    cands = data.get("candidates") or []
    if not cands:
        reason = (data.get("promptFeedback") or {}).get("blockReason")
        if reason:
            return None                                          # Google wouldn't search this one
        raise GoogleError("other", "no answer")
    cand = cands[0]
    text = " ".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought")).strip()
    text = re.sub(r"\*\*|__|^#+\s*|^\s*[-*]\s+", "", text, flags=re.M)        # (in case it used markdown anyway)
    text = re.sub(r"\s+", " ", text)[:MOST_CHARS]
    meta = cand.get("groundingMetadata") or {}
    sources, seen = [], set()
    for chunk in meta.get("groundingChunks", []):
        web = chunk.get("web") or {}
        title = (web.get("title") or urllib.parse.urlparse(web.get("uri", "")).netloc or "a website").strip()
        if web.get("uri") and title not in seen:
            seen.add(title)
            sources.append({"title": title, "url": web["uri"]})
    if not text or not meta:                                     # no search was done: that's not a looked-up answer
        return None
    queries = [q for q in meta.get("webSearchQueries", []) if q][:4]
    return {"title": "Google", "url": "https://www.google.com/search?q=" + urllib.parse.quote(queries[0] if queries else question),
            "text": text, "sources": sources[:5], "provider": "google", "queries": queries,
            "search_html": (meta.get("searchEntryPoint") or {}).get("renderedContent", "")}


def note(found):
    """What the chat's AI is told about what Google found. (It must stick to it: with the 2026 World Cup, the 4B added a
    "record" that wasn't in the search, and was wrong. Naming that example in this note made it say it every time, so
    the rule is kept general.)"""
    sites = ", ".join(s["title"] for s in found.get("sources", [])[:5]) or "websites"
    return ("\nYou searched Google just now (it used %s). What it found is newer than what you learned in training, so "
            "answer from it and trust it over your memory. Say it's from a Google search. Only use facts that are in it: don't "
            "add any other facts, numbers, dates or records from memory. If it doesn't answer the question, say you couldn't "
            "find it, instead of guessing:\n%s" % (sites, found["text"]))


PROBLEM = {"key": "the Google key isn't working (run setup-google.py again)",
           "limit": "today's free Google searches are used up (it starts again tomorrow)",
           "offline": "it couldn't reach Google", "other": "Google didn't answer properly"}
