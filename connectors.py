"""Connectors, like Claude's connectors (features 641, 644, 645): Pi AI can read your other projects on the Pi or your
home network, with your permission.

    ISS tracker (port 8080), stock tracker (8000), docking AI (8090) and the ESP32 weather station (its own address).

A connector answers only questions with its words in them ("when does the space station fly over?"). It reads the
project's own API (read-only: it never changes anything), turns times into readable dates, and the AI answers from that.
Each connector has a permission: "ask" (the first time in a chat: Allow once / Always allow / Deny), "always" or "off",
and an address you can change in Settings. The smart home isn't a connector yet: it needs its own login.
"""
import datetime
import json
import re
import urllib.parse
import urllib.request

CONNECTORS = {
    "iss": {"name": "ISS tracker", "icon": "🛰️", "url": "http://127.0.0.1:8080",
            "words": r"\b(?:iss|space\s+station|fly\s*over|flyover|astronauts?\s+(?:on|in|aboard)\s+(?:the\s+)?(?:iss|space\s+station|space\s+(?:right\s+)?now)|"
                     r"crew\s+(?:on|of|in)\s+(?:the\s+)?(?:iss|space))\b",   # (not just "astronaut": "spell astronaut backwards" asked for the ISS tracker)
            "reads": [(r"\b(?:crew|astronauts?|who(?:'s| is)\s+(?:on|in|aboard))\b", "/api/crew", "who's on board"),
                      (r"\b(?:where\s+is|right\s+now|location|position)\b", "/api/now", "where it is now"),
                      (r"", "/api/passes", "the next passes over you")]},
    "stocks": {"name": "Stock tracker", "icon": "📈", "url": "http://127.0.0.1:8000",
               "words": r"\b(?:stocks?|shares?|ticker|stock\s+market|market\s+today|share\s+price|nasdaq|s&p)\b",
               "reads": [(r"\b[A-Z]{1,5}\b", "/api/quote?symbol={ticker}", "the price"),
                         (r"", "/api/market", "the market")]},
    "docking": {"name": "Docking AI", "icon": "🚀", "url": "http://127.0.0.1:8090",
                "words": r"\b(?:docking\s+ai|docking|dock(?:ed)?\s+(?:the\s+)?(?:capsule|spacecraft))\b",
                "reads": [(r"", "/api/status", "its training status")]},
    "weather": {"name": "Weather station", "icon": "🌦️", "url": "",
                "words": r"\b(?:weather\s+station|my\s+weather|temperature\s+(?:in|at|outside)\s+(?:my|the)\s+(?:room|house|home|yard|garden)|"
                         r"how\s+(?:hot|cold|humid)\s+is\s+it\s+(?:in\s+)?(?:my|the)\s+(?:room|house|home))\b",
                "reads": [(r"", "/data", "its latest readings")]},
}
TICKER_SKIP = {"I", "A", "AI", "OK", "ISS", "US", "USA", "THE", "AND", "PI", "S", "P"}


def match(question, settings):
    """The connector this question needs (switched on and with an address), or None: (id, path, what)."""
    for cid, c in CONNECTORS.items():
        st = settings.get(cid, {})
        if st.get("perm", "ask") == "off" or not (st.get("url") or c["url"]):
            continue
        if not re.search(c["words"], question or "", re.I):
            continue
        for pattern, path, what in c["reads"]:
            if cid == "stocks" and "{ticker}" in path:
                tickers = [t for t in re.findall(r"\b[A-Z]{1,5}\b", question or "") if t not in TICKER_SKIP]
                if not tickers:
                    continue
                return cid, path.format(ticker=urllib.parse.quote(tickers[0])), what
            if not pattern or re.search(pattern, question or "", re.I):
                return cid, path, what
    return None


def _readable(x, key=""):
    """Unix times (in keys like start, end, time) become readable dates; long lists are cut to 6 items."""
    if isinstance(x, dict):
        return {k: _readable(v, k) for k, v in list(x.items())[:30]}
    if isinstance(x, list):
        return [_readable(v, key) for v in x[:6]]
    if isinstance(x, (int, float)) and 1.5e9 < x < 2.5e9 and re.search(r"time|start|end|rise|set|when|at$|^t$|now|date", key, re.I):
        return datetime.datetime.fromtimestamp(x).strftime("%a %d %b %Y, %H:%M")
    if isinstance(x, float):
        return round(x, 2)
    return x


def read(cid, path, settings, timeout=4):
    """Reads one connector (read-only GET). Returns the facts as text, or raises OSError if the project isn't running."""
    c = CONNECTORS[cid]
    base = (settings.get(cid, {}).get("url") or c["url"]).rstrip("/")
    if not re.match(r"^https?://", base):
        raise OSError("No address set for the %s (Settings → Connectors)." % c["name"])
    with urllib.request.urlopen(urllib.request.Request(base + path, headers={"Accept": "application/json"}), timeout=timeout) as r:
        raw = r.read(200000)
    try:
        data = _readable(json.loads(raw.decode("utf-8", "replace")))
        text = json.dumps(data, ensure_ascii=False)
    except ValueError:
        text = raw.decode("utf-8", "replace")
    return text[:1800]


def note(cid, what, text):
    c = CONNECTORS[cid]
    now = datetime.datetime.now().strftime("%a %d %b %Y, %H:%M")
    return ("\nThe student's own %s (a project of theirs running at home) gave this, %s, just now:\n%s\nIt's now %s, so times "
            "after that are still to come (say \"will\"), and times before it have passed. Answer from it in plain words, with the times "
            "as they're written there. Say it came from their %s. Don't make up anything that isn't in it."
            % (c["name"], what, text, now, c["name"]))


def listing(settings):
    """For the Settings card: every connector with its address and permission."""
    return [{"id": cid, "name": c["name"], "icon": c["icon"], "url": settings.get(cid, {}).get("url") or c["url"],
             "perm": settings.get(cid, {}).get("perm", "ask")} for cid, c in CONNECTORS.items()]
