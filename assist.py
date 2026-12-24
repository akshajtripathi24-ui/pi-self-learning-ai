"""Everyday helpers (features 85, 265, 267, 626): clarifying questions with buttons, timers, and a to-do list.

    clarify("What is Mercury?")          -> ("Which Mercury do you mean?", ["Mercury (the planet)", ...]) or None
    timer("set a timer for 5 minutes")   -> {"seconds": 300, "label": "5 minutes"} or None
    todo("add milk to my to-do list")    -> ("add", "milk") / ("list", None) / ("done", "milk") / ("clear", None) or None
"""
import re

# words that mean very different things; asked about with no other clue, it asks which one you mean
AMBIGUOUS = {
    "mercury": ["the planet", "the chemical element", "the Roman god"],
    "python": ["the programming language", "the snake"],
    "java": ["the programming language", "the island in Indonesia"],
    "apple": ["the company", "the fruit"],
    "amazon": ["the company", "the rainforest", "the river"],
    "jaguar": ["the animal", "the car company"],
    "bass": ["a bass (the fish)", "a bass (the musical instrument)"],
    "mouse": ["a mouse (the animal)", "a computer mouse"],
    "venus": ["the planet", "the Roman goddess"],
    "saturn": ["the planet", "the Roman god"],
    "mars": ["the planet", "the Roman god"],
    "turkey": ["the country", "the bird"],
    "pitch": ["pitch in music (how high a sound is)", "a sports pitch (a playing field)"],
    "current": ["an electric current", "an ocean current"],
    "cell": ["a living cell (in biology)", "a battery cell"],
    "ruby": ["the programming language", "the gemstone"],
}
CONTEXT = {  # words that already tell which one (no need to ask)
    "mercury": r"planet|sun|orbit|element|metal|thermometer|hg|god|roman|myth",
    "python": r"code|program|script|snake|reptile|install|pip|list|function",
    "java": r"code|program|island|indonesia|coffee",
    "apple": r"iphone|mac|company|ceo|stock|fruit|tree|eat|pie|vitamin",
    "amazon": r"prime|company|order|bezos|forest|rainforest|river|brazil",
    "jaguar": r"car|animal|cat|jungle|speed",
    "bass": r"fish|guitar|music|instrument|play",
    "mouse": r"computer|click|animal|cheese|pet",
    "venus": r"planet|sun|orbit|goddess|roman|myth",
    "saturn": r"planet|ring|orbit|god|roman|myth",
    "mars": r"planet|rover|red|orbit|nasa|god|roman|myth|bar|chocolate",
    "turkey": r"country|capital|istanbul|ankara|bird|thanksgiving|cook|eat",
    "pitch": r"music|note|sound|sing|field|football|soccer|cricket|baseball",
    "current": r"electric|amp|volt|circuit|ocean|sea|river|flow",
    "cell": r"biology|nucleus|organism|body|battery|volt|solar|phone",
    "ruby": r"code|program|rails|gem|stone|red|jewel",
}
WHAT_IS = re.compile(r"^\s*(?:what\s+is|what's|whats|tell\s+me\s+about|explain|who\s+is|define)\s+(?:a\s+|an\s+|the\s+)?([a-z]+)\s*\??\s*$", re.I)


def clarify(q):
    m = WHAT_IS.match(q or "")
    if not m:
        return None
    word = m.group(1).lower()
    if word not in AMBIGUOUS or re.search(CONTEXT[word], q, re.I):
        return None
    if word in ("current", "cell", "pitch", "mouse", "bass"):        # (ordinary words: the options say it all)
        return ("Which %s do you mean?" % word, AMBIGUOUS[word])
    name = word.title()
    return ("Which %s do you mean?" % name, ["%s (%s)" % (name, o) for o in AMBIGUOUS[word]])


NUMS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "half an": 0.5}


def timer(q):
    m = re.search(r"\b(?:set|start|make)\s+(?:a\s+|an\s+)?timer\s+(?:for\s+)?((?:\d+(?:\.\d+)?|a|an|one|two|three|four|five|ten|fifteen|twenty|thirty|half\s+an)\s*"
                  r"(?:hours?|hrs?|minutes?|mins?|seconds?|secs?)(?:\s+(?:and\s+)?\d+\s*(?:minutes?|mins?|seconds?|secs?))?)", q or "", re.I) or \
        re.search(r"\btimer\s+for\s+((?:\d+(?:\.\d+)?|a|an|one|two|three|five|ten|half\s+an)\s*(?:hours?|minutes?|mins?|seconds?|secs?))", q or "", re.I)
    if not m:
        return None
    total = 0.0
    for n, unit in re.findall(r"(\d+(?:\.\d+)?|half\s+an|an|a|one|two|three|four|five|ten|fifteen|twenty|thirty)\s*(hours?|hrs?|minutes?|mins?|seconds?|secs?)", m.group(1), re.I):
        v = float(n) if re.match(r"\d", n) else NUMS[re.sub(r"\s+", " ", n.lower())]
        total += v * (3600 if unit.lower().startswith("h") else 60 if unit.lower().startswith("m") else 1)
    if not 1 <= total <= 24 * 3600:
        return None
    return {"seconds": int(total), "label": m.group(1).strip()}


def stopwatch(q):
    return bool(re.search(r"\b(?:start|begin|run)\s+(?:a\s+|the\s+)?stop\s?watch\b|^\s*stop\s?watch\s*[.!]?\s*$", q or "", re.I))


def todo(q):
    t = (q or "").strip()
    if re.search(r"\b(?:what(?:'s| is)\s+on|show(?:\s+me)?|read|list)\s+(?:my\s+)?(?:to-?do|todo)(?:\s+list)?\b", t, re.I):
        return "list", None
    if re.search(r"\b(?:clear|empty|delete)\s+(?:my\s+)?(?:whole\s+)?(?:to-?do|todo)(?:\s+list)?\b", t, re.I):
        return "clear", None
    m = re.match(r"^\s*(?:please\s+)?(?:add|put)\s+(.{2,120}?)\s+(?:to|on)\s+(?:my\s+)?(?:to-?do|todo)(?:\s+list)?\s*[.!]?\s*$", t, re.I)
    if m:
        return "add", m.group(1).strip(" \"'")
    m = re.match(r"^\s*(?:i'?m\s+)?(?:done\s+with|finished|i\s+finished|cross\s+off|check\s+off|remove)\s+(.{2,120}?)(?:\s+(?:from|on)\s+(?:my\s+)?(?:to-?do|todo)(?:\s+list)?)?\s*[.!]?\s*$", t, re.I)
    if m and re.search(r"to-?do|todo|done\s+with|cross\s+off|check\s+off", t, re.I):
        return "done", m.group(1).strip(" \"'")
    return None


# ---------------------------------------------------------------- ⏰ scheduled tasks and reminders (feature 662)
#   "every morning at 7, quiz me on 5 spelling words"  -> {"repeat": "daily", "time": "07:00", "task": "quiz me on 5 spelling words"}
#   "quiz me on states every weekday at 4pm"            -> {"repeat": "weekdays", ...}
#   "remind me at 5pm to do my homework"                -> {"repeat": "once", "time": "17:00", "task": "do my homework", "remind": True}
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
PART_OF_DAY = {"morning": "07:00", "afternoon": "15:00", "evening": "18:00", "night": "20:00", "day": "08:00"}
_TIME = r"(?P<time>\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)?|noon|midnight)"
_EVERY = r"(?:(?:every|each)\s+(?P<every>day|morning|afternoon|evening|night|weekday|school\s*day|week|%s)s?|(?P<daily>daily))" % "|".join(WEEKDAYS)


def _clock(t):
    t = (t or "").strip().lower().replace(".", "")
    if t == "noon":
        return "12:00"
    if t == "midnight":
        return "00:00"
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m:
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), m.group(3)
    if ap == "pm" and h < 12:
        h += 12
    if ap == "am" and h == 12:
        h = 0
    return "%02d:%02d" % (h, mi) if h < 24 and mi < 60 else None


TASK_VERB = re.compile(r"^(?:please\s+)?(?:quiz|tell|give|send|ask|teach|show|make|write|help|check|summarize|read|test|list|share|suggest|"
                       r"create|pick|explain|remind|draw|plan|practice|review)\b", re.I)


def schedule(q):
    q = (q or "").strip().rstrip(".!")
    m = re.match(r"^\s*(?:please\s+)?remind\s+me\s+(?P<day>today\s+|tomorrow\s+)?at\s+" + _TIME + r"\s+(?:to|that|about)\s+(?P<task>.{2,200})$", q, re.I)
    if m:
        t = _clock(m.group("time"))
        return t and {"repeat": "once", "time": t, "task": m.group("task").strip(), "remind": True,
                      "tomorrow": bool(m.group("day") and "tomorrow" in m.group("day").lower())}
    for rx in (r"^\s*(?:please\s+)?" + _EVERY + r"(?:\s+at\s+" + _TIME + r")?\s*,?\s+(?P<task>.{3,300})$",
               r"^\s*(?:please\s+)?at\s+" + _TIME + r"\s+" + _EVERY + r"\s*,?\s+(?P<task>.{3,300})$",
               r"^\s*(?P<task>.{3,300}?)\s*,?\s+" + _EVERY + r"(?:\s+at\s+" + _TIME + r")?$"):
        m = re.match(rx, q, re.I)
        if not m:
            continue
        every = (m.group("every") or "day").lower().replace(" ", "")
        t = _clock(m.group("time")) if m.group("time") else PART_OF_DAY.get(every, "08:00")
        if not t:
            return None
        repeat = ("weekdays" if every in ("weekday", "schoolday") else "weekly:%d" % WEEKDAYS.index(every) if every in WEEKDAYS
                  else "weekly:%d" % 0 if every == "week" else "daily")
        task = m.group("task").strip(" ,")
        if len(task) < 3 or not TASK_VERB.match(task):      # ("I go to school every day" is a fact, not a task)
            return None
        return {"repeat": repeat, "time": t, "task": task}
    return None


def describe_schedule(s):
    t = s["time"]
    h, mi = int(t[:2]), int(t[3:])
    clock = "%d:%02d %s" % (h % 12 or 12, mi, "am" if h < 12 else "pm")
    r = s["repeat"]
    when = ("every day" if r == "daily" else "every weekday" if r == "weekdays" else
            "every %s" % WEEKDAYS[int(r.split(":")[1])].title() if r.startswith("weekly") else ("tomorrow" if s.get("tomorrow") else "today"))
    return "%s at %s" % (when, clock)
