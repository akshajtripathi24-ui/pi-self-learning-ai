"""Exact answers for questions a small AI often gets wrong, but Python gets right every time.

AI models read text in pieces ("tokens"), not letters, and they don't really calculate, so they're often wrong about
things like how many r's are in "strawberry", whether 9.11 is bigger than 9.9, what day of the week a date was, or how
many days are left until Christmas. Each helper here spots one kind of question and works out the answer in Python.
The AI is then told the answer and only has to explain it (like the math engine in mathengine.py).

find(question) returns {"kind", "text", "steps"} or None. "text" is the exact answer, said simply.
Nothing here runs the question as code: it's all reading the question with patterns and doing the math in Python.
"""
import calendar
import datetime
import math
import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import tables
from fractions import Fraction

NUM = r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?"          # 1,234.5 or 9.11 or -3
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
MONTHS["sept"] = 9
MONTH_RE = r"(?:%s)\.?" % "|".join(sorted(MONTHS, key=len, reverse=True))
WEEKDAYS = list(calendar.day_name)


def num(text):
    return Fraction(Decimal(text.replace(",", "")))


def show(x, places=6):
    """A number said simply: 42, 37.78, 0.000123, 1,234,567."""
    if isinstance(x, Fraction) and x.denominator == 1:
        return "{:,}".format(x.numerator)
    v = float(x)
    if v != 0 and (abs(v) >= 1e15 or abs(v) < 1e-6):
        return "%.6g" % v
    r = round(v, places)
    sign, r = ("-" if r < 0 else ""), abs(r)
    if r == int(r):
        return sign + "{:,}".format(int(r))
    whole, frac = ("%.*f" % (places, r)).rstrip("0").split(".")
    return sign + "{:,}".format(int(whole)) + "." + frac


def _ordinal(n):
    return "%d%s" % (n, "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def _date_text(d):
    return "%s, %s %d, %d" % (WEEKDAYS[d.weekday()], calendar.month_name[d.month], d.day, d.year)


# ------------------------------------------------------------------ 1-3. letters and words
def letters(q):
    s = q.strip()
    # "How many r's are in strawberry?", "How many times does the letter e appear in excellence?"
    m = re.search(r"how many\s+(?:times\s+(?:does|do|is)\s+(?:the\s+)?(?:letter\s+)?|(?:of\s+)?(?:the\s+)?(?:letter\s+)?)"
                  r"['\"“]?([a-z])['\"”]?(?:'s|s)?\b(?!['\w])", s, re.I)
    w = re.search(r"\b(?:in|does)\s+(?:the\s+(?:word|name)\s+)?['\"“]?([A-Za-z][A-Za-z'-]{1,40})['\"”]?", s[m.end():], re.I) if m else None
    if m and w and w.group(1).lower() not in ("the", "a", "an", "it", "this", "that"):
        ch, word = m.group(1).lower(), w.group(1).strip("'")
        where = [i + 1 for i, c in enumerate(word.lower()) if c == ch]
        n = len(where)
        spelled = "-".join(c.upper() if c.lower() == ch else c for c in word)
        return {"kind": "letters", "text": 'The word "%s" has %d %s%s (%s)' % (word, n, ch, "" if n == 1 else "'s", spelled),
                "steps": ["Spell it out: %s" % " ".join(word.upper())] + (["The %s is letter number %s" % (ch, ", ".join(map(str, where)))] if where else [])}
    # "How many letters are in the word encyclopedia?" (and vowels, consonants)
    m = re.search(r"how many\s+(letters|characters|vowels|consonants)\s*(?:\([^)]{0,40}\)\s*)?(?:are\s+)?(?:there\s+)?in\s+(?:the\s+(?:word|name)\s+)?"
                  r"['\"“]?([A-Za-z][A-Za-z'-]{0,40})['\"”]?", s, re.I)
    if m and m.group(2).lower() not in ("the", "a", "an", "this", "that", "it", "my", "your", "our", "alphabet"):
        what, word = m.group(1).lower(), m.group(2).strip("'")
        letters_only = [c for c in word if c.isalpha()]
        pick = {"letters": letters_only, "characters": list(word), "vowels": [c for c in letters_only if c.lower() in "aeiou"],
                "consonants": [c for c in letters_only if c.lower() not in "aeiou"]}[what]
        return {"kind": "letters", "text": 'The word "%s" has %d %s' % (word, len(pick), what if len(pick) != 1 else what[:-1]),
                "steps": ["Spell it out: %s" % " ".join(word.upper())] + (["The %s: %s" % (what, " ".join(c.upper() for c in pick))] if what != "letters" else [])}
    # "Is the word encyclopedia 13 letters long?"
    m = re.search(r"\bis\s+(?:the\s+word\s+)?['\"“]?([A-Za-z][A-Za-z'-]{0,40})['\"”]?\s+(\d+)\s+letters?\s+long\b", s, re.I)
    if m:
        word, n = m.group(1).strip("'"), int(m.group(2))
        real = sum(c.isalpha() for c in word)
        return {"kind": "letters", "text": "%s, \"%s\" has %d letters" % ("Yes" if real == n else "No", word, real),
                "steps": ["Spell it out: %s" % " ".join(word.upper())]}
    # "How many words are in "the quick brown fox"?"
    m = re.search(r"how many words\s+(?:are\s+)?(?:there\s+)?in\s+(?:the\s+sentence\s+)?['\"“](.{1,400}?)['\"”]", s, re.I)
    if m:
        words = re.findall(r"[\w'-]+", m.group(1))
        return {"kind": "letters", "text": "That has %d word%s" % (len(words), "" if len(words) == 1 else "s"), "steps": [" | ".join(words)]}
    # "Spell strawberry backwards", "What is lemon backwards?", "reverse the word stressed"
    m = re.search(r"(?:spell|write|say|what(?:'s| is))\s+(?:the\s+word\s+)?['\"“]?([A-Za-z][A-Za-z'-]{1,40})['\"”]?\s+backwards?", s, re.I) or \
        re.search(r"reverse\s+(?:the\s+word\s+)?['\"“]?([A-Za-z][A-Za-z'-]{1,40})['\"”]?", s, re.I)
    if m:
        word = m.group(1)
        return {"kind": "letters", "text": '"%s" backwards is "%s"' % (word, word[::-1].lower()), "steps": []}
    return None


def counting(q):
    """'How many eggs are in 10 dozen?' (the AI said 1,200), a gross, a score, pairs."""
    m = re.search(r"how\s+many\s+[a-z ]{1,20}?\s+(?:are\s+)?in\s+(%s|a|an|one|half\s+a)\s+(baker'?s\s+dozen|dozens?|gross|scores?|pairs?)\b" % NUM, q, re.I)
    if not m:
        return None
    n = {"a": Fraction(1), "an": Fraction(1), "one": Fraction(1), "half a": Fraction(1, 2)}.get(m.group(1).lower()) or num(m.group(1))
    unit = m.group(2).lower()
    each = 13 if unit.startswith("baker") else 12 if unit.startswith("dozen") else 144 if unit == "gross" else 20 if unit.startswith("score") else 2
    return {"kind": "math", "text": "%s %s = %s" % (show(n), unit, show(n * each)), "steps": ["1 %s = %d" % (unit.rstrip("s"), each), "%s × %d = %s" % (show(n), each, show(n * each))]}


def money(q):
    """Making change: "Something costs $1.08 and I pay with a $20 bill. How much change do I get?" (the 2B said $19.92)."""
    low = q.lower()
    if "change" not in low:
        return None
    m = re.search(r"cost(?:s|ing)?\s+\$\s?(\d[\d,]*(?:\.\d{1,2})?)", low) or re.search(r"\$\s?(\d[\d,]*(?:\.\d{1,2})?)\s+(?:item|thing|toy|snack|book)", low)
    p = re.search(r"(?:pay|paid|give|gave|hand|use|used)\s+(?:with\s+|over\s+)?(?:a|an|one)?\s*\$\s?(\d[\d,]*(?:\.\d{1,2})?)", low)
    if not m or not p:
        return None
    cost, paid = Decimal(m.group(1).replace(",", "")), Decimal(p.group(1).replace(",", ""))
    if paid < cost:
        return {"kind": "math", "text": "$%s isn't enough: you need $%s more" % (format(paid, ",.2f"), format(cost - paid, ",.2f")), "steps": []}
    ch = paid - cost
    return {"kind": "math", "text": "The change is $%s" % format(ch, ",.2f"),
            "steps": ["Change = money paid − cost", "$%s − $%s = $%s" % (format(paid, ",.2f"), format(cost, ",.2f"), format(ch, ",.2f"))]}


CITY_ZONES = {"tokyo": "Asia/Tokyo", "japan": "Asia/Tokyo", "london": "Europe/London", "england": "Europe/London", "uk": "Europe/London",
              "paris": "Europe/Paris", "france": "Europe/Paris", "berlin": "Europe/Berlin", "germany": "Europe/Berlin", "madrid": "Europe/Madrid",
              "spain": "Europe/Madrid", "rome": "Europe/Rome", "italy": "Europe/Rome", "moscow": "Europe/Moscow", "dubai": "Asia/Dubai",
              "india": "Asia/Kolkata", "delhi": "Asia/Kolkata", "new delhi": "Asia/Kolkata", "mumbai": "Asia/Kolkata", "bangalore": "Asia/Kolkata",
              "beijing": "Asia/Shanghai", "shanghai": "Asia/Shanghai", "china": "Asia/Shanghai", "hong kong": "Asia/Hong_Kong",
              "singapore": "Asia/Singapore", "seoul": "Asia/Seoul", "south korea": "Asia/Seoul", "sydney": "Australia/Sydney",
              "melbourne": "Australia/Melbourne", "perth": "Australia/Perth", "auckland": "Pacific/Auckland", "new zealand": "Pacific/Auckland",
              "new york": "America/New_York", "washington": "America/New_York", "boston": "America/New_York", "miami": "America/New_York",
              "atlanta": "America/New_York", "raleigh": "America/New_York", "chicago": "America/Chicago", "dallas": "America/Chicago",
              "houston": "America/Chicago", "denver": "America/Denver", "phoenix": "America/Phoenix", "los angeles": "America/Los_Angeles",
              "san francisco": "America/Los_Angeles", "seattle": "America/Los_Angeles", "california": "America/Los_Angeles",
              "anchorage": "America/Anchorage", "alaska": "America/Anchorage", "honolulu": "Pacific/Honolulu", "hawaii": "Pacific/Honolulu",
              "toronto": "America/Toronto", "vancouver": "America/Vancouver", "mexico city": "America/Mexico_City",
              "sao paulo": "America/Sao_Paulo", "são paulo": "America/Sao_Paulo", "buenos aires": "America/Argentina/Buenos_Aires",
              "cairo": "Africa/Cairo", "egypt": "Africa/Cairo", "lagos": "Africa/Lagos", "nairobi": "Africa/Nairobi",
              "johannesburg": "Africa/Johannesburg", "istanbul": "Europe/Istanbul", "bangkok": "Asia/Bangkok", "jakarta": "Asia/Jakarta",
              "manila": "Asia/Manila", "karachi": "Asia/Karachi", "tehran": "Asia/Tehran", "reykjavik": "Atlantic/Reykjavik", "utc": "UTC", "gmt": "UTC"}


def leap(q):
    """"Is 2044 a leap year?" A year is a leap year if it divides by 4, except century years, which must divide by 400."""
    m = re.search(r"\bis\s+(?:the\s+year\s+)?(\d{1,5})\s+a\s+leap\s+year\b|\bwas\s+(\d{1,5})\s+a\s+leap\s+year\b|\bwill\s+(\d{1,5})\s+be\s+a\s+leap\s+year\b", q, re.I)
    if not m:
        return None
    y = int(next(g for g in m.groups() if g))
    yes = calendar.isleap(y)
    if y % 400 == 0:
        why = "%d divides by 400, so even though it's a century year, it is a leap year" % y
    elif y % 100 == 0:
        why = "%d is a century year that doesn't divide by 400, so it's not a leap year" % y
    elif y % 4 == 0:
        why = "%d divides by 4 (and isn't a century year)" % y
    else:
        why = "%d doesn't divide by 4" % y
    return {"kind": "dates", "text": "%s, %d %s a leap year" % ("Yes" if yes else "No", y, "is" if yes else "is not"),
            "steps": ["A year is a leap year if it divides by 4, but century years (like 1900) must also divide by 400", why]}


def zones(q, now=None):
    """"What time is it in Tokyo?" from the Pi's clock and the time zone rules (daylight saving included)."""
    m = re.search(r"\bwhat\s+time\s+is\s+it\s+(?:right\s+now\s+|now\s+)?in\s+([a-zà-ÿ .]{2,30}?)\s*(?:right now|now)?\s*\??$", q.strip().lower()) or \
        re.search(r"\b(?:current\s+)?time\s+in\s+([a-zà-ÿ .]{2,30}?)\s*(?:right now|now)?\s*\??$", q.strip().lower())
    if not m or m.group(1).strip() not in CITY_ZONES:
        return None
    from zoneinfo import ZoneInfo
    place = m.group(1).strip()
    t = (now or datetime.datetime.now(datetime.timezone.utc)).astimezone(ZoneInfo(CITY_ZONES[place]))
    name = place.upper() if place in ("utc", "gmt", "uk") else place.title()
    return {"kind": "dates", "text": "In %s it's %s on %s (from the Pi's clock and the time zone rules)" % (
        name, t.strftime("%I:%M %p").lstrip("0"), t.strftime("%A, %B %d").replace(" 0", " ")), "steps": [],
            "must": [t.strftime("%I:%M").lstrip("0")]}


# ------------------------------------------------------------------ 4. which number is bigger
def compare(q):
    if re.search(r"\d\s*[-+*/^×÷]\s*\d", q):                      # "is 2+2 bigger than 3?" is math, not a comparison
        return None
    m = re.search(r"(?:is|which is)\s+(?:(?:bigger|larger|greater|smaller|less|more|higher|lower)\s*[,:]?\s*)?(%s)\s*"
                  r"(?:(bigger|larger|greater|smaller|less|more|higher|lower)\s+than|or|>|<|=)\s*(%s)\b" % (NUM, NUM), q, re.I)
    if not m:
        return None
    a, b = num(m.group(1)), num(m.group(3))
    sa, sb = m.group(1).replace(",", ""), m.group(3).replace(",", "")
    places = max(len(x.split(".")[1]) if "." in x else 0 for x in (sa, sb))
    pad = lambda s, x: format(Decimal(str(float(x))).quantize(Decimal(1).scaleb(-places)), "f") if places else s
    if a == b:
        text = "%s and %s are equal" % (sa, sb)
    else:
        big, small = (sa, sb) if a > b else (sb, sa)
        word = (m.group(2) or "").lower()
        asks_bigger = word in ("bigger", "larger", "greater", "more", "higher")
        asks_smaller = word in ("smaller", "less", "lower")
        yes = (asks_bigger and a > b) or (asks_smaller and a < b)
        text = ("%s. " % ("Yes" if yes else "No") if (asks_bigger or asks_smaller) else "") + "%s is bigger than %s" % (big, small)
    steps = ["Give them the same number of decimal places: %s and %s" % (pad(sa, a), pad(sb, b))] if places else []
    return {"kind": "compare", "text": text, "steps": steps}


# ------------------------------------------------------------------ 5-7. primes, factors, divisibility, GCF and LCM
def _factor(n):
    out, d = [], 2
    while d * d <= n:
        while n % d == 0:
            out.append(d)
            n //= d
        d += 1 if d == 2 else 2
    if n > 1:
        out.append(n)
    return out


SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def _powers(fs):
    return " × ".join("%d%s" % (p, str(fs.count(p)).translate(SUP) if fs.count(p) > 1 else "") for p in sorted(set(fs)))


def numbers(q):
    m = re.search(r"\bis\s+(\d{1,13})\s+(?:a\s+)?prime\b", q, re.I)
    if m:
        n = int(m.group(1))
        if n < 2:
            return {"kind": "primes", "text": "No, %d is not a prime number (prime numbers start at 2)" % n, "steps": []}
        if n > 10 ** 12:
            return None
        fs = _factor(n)
        if len(fs) == 1:
            return {"kind": "primes", "text": "Yes, %s is a prime number: it can only be divided evenly by 1 and itself" % show(Fraction(n)), "steps": []}
        return {"kind": "primes", "text": "No, %s is not a prime number: %s = %s" % (show(Fraction(n)), show(Fraction(n)), " × ".join(map(str, fs))),
                "steps": ["%s ÷ %d = %s" % (show(Fraction(n)), fs[0], show(Fraction(n // fs[0])))]}
    m = re.search(r"prime factori[sz]ation of\s+(\d{1,13})|prime factors of\s+(\d{1,13})", q, re.I)
    if m:
        n = int(m.group(1) or m.group(2))
        if 2 <= n <= 10 ** 12:
            fs = _factor(n)
            return {"kind": "primes", "text": "%s = %s" % (show(Fraction(n)), " × ".join(map(str, fs)) + ("  (%s)" % _powers(fs) if len(set(fs)) < len(fs) else "")),
                    "steps": []}
    m = re.search(r"(?:what are\s+)?(?:all\s+)?(?:the\s+)?factors of\s+(\d{1,9})\b", q, re.I)
    if m and "prime" not in q.lower():
        n = int(m.group(1))
        if 1 <= n <= 10 ** 9:
            small = [d for d in range(1, int(math.isqrt(n)) + 1) if n % d == 0]
            allf = sorted(set(small + [n // d for d in small]))
            return {"kind": "primes", "text": "The factors of %s are %s (%d factors)" % (show(Fraction(n)), ", ".join(map(str, allf)), len(allf)), "steps": []}
    m = re.search(r"\bis\s+(-?\d{1,30})\s+(?:an?\s+)?(even|odd)\b", q, re.I)
    if m:
        n, asked = int(m.group(1)), m.group(2).lower()
        really = "even" if n % 2 == 0 else "odd"
        return {"kind": "primes", "text": "%s, %d is %s" % ("Yes" if really == asked else "No", n, really), "steps": []}
    m = re.search(r"\bis\s+(-?\d{1,30})\s+divisible\s+by\s+(-?\d{1,15})\b", q, re.I)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        if b == 0:
            return {"kind": "primes", "text": "Nothing is divisible by 0", "steps": []}
        if a % b == 0:
            return {"kind": "primes", "text": "Yes, %d ÷ %d = %d exactly" % (a, b, a // b), "steps": []}
        return {"kind": "primes", "text": "No, %d ÷ %d = %d remainder %d" % (a, b, a // b, a % b), "steps": []}
    m = re.search(r"(greatest common (?:factor|divisor)|highest common factor|\bgcf\b|\bgcd\b|\bhcf\b|least common multiple|lowest common multiple|\blcm\b)"
                  r"\s*(?:of|for)?\s*((?:\d{1,12}\s*(?:,|and|&)?\s*){2,8})", q, re.I)
    if m:
        ns = [int(x) for x in re.findall(r"\d+", m.group(2))]
        if len(ns) >= 2 and all(ns):
            if re.search(r"multiple|lcm", m.group(1), re.I):
                v = ns[0]
                for x in ns[1:]:
                    v = v * x // math.gcd(v, x)
                return {"kind": "primes", "text": "The least common multiple of %s is %d" % (_and(ns), v), "steps": []}
            v = 0
            for x in ns:
                v = math.gcd(v, x)
            return {"kind": "primes", "text": "The greatest common factor of %s is %d" % (_and(ns), v),
                    "steps": ["%d = %s" % (x, " × ".join(map(str, _factor(x))) or "1") for x in ns]}
    return None


def _and(xs):
    xs = [str(x) for x in xs]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


# ------------------------------------------------------------------ 8. unit conversions
UNITS = {}                                 # name -> (kind, how many base units)
def _u(kind, factor, *names):
    for n in names:
        UNITS[n] = (kind, Fraction(factor))
_u("length", "0.001", "mm", "millimeter", "millimeters", "millimetre", "millimetres")
_u("length", "0.01", "cm", "centimeter", "centimeters", "centimetre", "centimetres")
_u("length", 1, "m", "meter", "meters", "metre", "metres")
_u("length", 1000, "km", "kilometer", "kilometers", "kilometre", "kilometres", "kms")
_u("length", "0.0254", "inch", "inches")
_u("length", "0.3048", "ft", "foot", "feet")
_u("length", "0.9144", "yd", "yard", "yards")
_u("length", "1609.344", "mi", "mile", "miles")
_u("mass", "0.001", "mg", "milligram", "milligrams")
_u("mass", 1, "g", "gram", "grams")
_u("mass", 1000, "kg", "kilogram", "kilograms", "kilo", "kilos")
_u("mass", "453.59237", "lb", "lbs", "pound", "pounds")
_u("mass", "28.349523125", "oz", "ounce", "ounces")
_u("mass", "6350.29318", "stone", "stones")
_u("mass", 1000000, "tonne", "tonnes", "metric ton", "metric tons")
_u("volume", "0.001", "ml", "milliliter", "milliliters", "millilitre", "millilitres")
_u("volume", 1, "l", "liter", "liters", "litre", "litres")
_u("volume", "3.785411784", "gallon", "gallons", "gal")
_u("volume", "0.946352946", "quart", "quarts")
_u("volume", "0.473176473", "pint", "pints")
_u("volume", "0.2365882365", "cup", "cups")
_u("volume", "0.0295735295625", "fl oz", "fluid ounce", "fluid ounces")
_u("volume", "0.01478676478125", "tbsp", "tablespoon", "tablespoons")
_u("volume", "0.00492892159375", "tsp", "teaspoon", "teaspoons")
_u("speed", 1, "m/s", "meters per second", "metres per second")
_u("speed", Fraction(1000, 3600), "km/h", "kph", "kmh", "kilometers per hour", "kilometres per hour")
_u("speed", Fraction(1609344, 3600000), "mph", "miles per hour")
_u("speed", Fraction(1852, 3600), "knot", "knots")
_u("time", 1, "second", "seconds", "sec", "secs")
_u("time", 60, "minute", "minutes", "min", "mins")
_u("time", 3600, "hour", "hours", "hr", "hrs")
_u("time", 86400, "day", "days")
_u("time", 604800, "week", "weeks")
_u("time", 31536000, "year", "years")                  # (365 days)
_u("data", 1, "byte", "bytes")
_u("data", 1000, "kb", "kilobyte", "kilobytes")
_u("data", 1000 ** 2, "mb", "megabyte", "megabytes")
_u("data", 1000 ** 3, "gb", "gigabyte", "gigabytes")
_u("data", 1000 ** 4, "tb", "terabyte", "terabytes")
_u("area", 1, "square meter", "square meters", "square metre", "square metres", "sq m", "m2", "m²")
_u("area", "0.09290304", "square foot", "square feet", "sq ft", "ft2", "ft²")
_u("area", "4046.8564224", "acre", "acres")
_u("area", 10000, "hectare", "hectares")
TEMPS = {"c": "C", "celsius": "C", "centigrade": "C", "°c": "C", "f": "F", "fahrenheit": "F", "°f": "F", "k": "K", "kelvin": "K", "kelvins": "K"}
UNIT_RE = "|".join(re.escape(u) for u in sorted(list(UNITS) + list(TEMPS) + ["degrees celsius", "degrees fahrenheit", "degrees c", "degrees f"],
                                              key=len, reverse=True))


def _temp(name):
    n = name.lower().replace("degrees ", "").strip()
    return TEMPS.get(n)


def _to_c(v, t):
    return v if t == "C" else (v - 32) * Fraction(5, 9) if t == "F" else v - Fraction(27315, 100)


def _from_c(v, t):
    return v if t == "C" else v * Fraction(9, 5) + 32 if t == "F" else v + Fraction(27315, 100)


def units(q):
    low = q.lower().replace("°", " °").replace("  ", " ")
    pats = [r"(?:convert\s+)?(%s)\s*(?:degrees\s+)?(%s)\s+(?:to|in|into|=|equals?)\s+(?:degrees\s+)?(%s)\b" % (NUM, UNIT_RE, UNIT_RE),
            r"how many\s+(%s)\s+(?:are\s+|is\s+)?(?:there\s+)?in\s+(%s|an?|one)\s*(?:degrees\s+)?(%s)\b" % (UNIT_RE, NUM, UNIT_RE),
            r"(%s)\s*(?:degrees\s+)?(%s)\s+is\s+how many\s+(%s)\b" % (NUM, UNIT_RE, UNIT_RE),
            r"how many\s+(%s)\s+(?:is|are|equals?|make)\s+(%s)\s*(?:degrees\s+)?(%s)\b" % (UNIT_RE, NUM, UNIT_RE)]
    for k, p in enumerate(pats):
        m = re.search(p, low)
        if not m:
            continue
        if k in (1, 3):
            to, amount, frm = m.group(1), m.group(2), m.group(3)
        else:
            amount, frm, to = m.group(1), m.group(2), m.group(3)
        v = Fraction(1) if amount in ("a", "an", "one") else num(amount)
        tf, tt = _temp(frm), _temp(to)
        if tf or tt:
            if not (tf and tt) or tf == tt:
                return None
            r = _from_c(_to_c(v, tf), tt)
            sym = {"C": "°C", "F": "°F", "K": " K"}
            return {"kind": "units", "text": "%s%s = %s%s" % (show(v), sym[tf], show(r, 2), sym[tt]),
                    "steps": ["°C = (°F − 32) × 5/9" if tf == "F" and tt == "C" else "°F = °C × 9/5 + 32" if tf == "C" and tt == "F" else "K = °C + 273.15"]}
        a, b = UNITS.get(frm.strip()), UNITS.get(to.strip())
        if not a or not b or a[0] != b[0]:
            return None
        r = v * a[1] / b[1]
        note = " (computers sometimes use 1,024 instead of 1,000)" if a[0] == "data" else " (a year counted as 365 days)" if "year" in (frm + to) else ""
        return {"kind": "units", "text": "%s %s = %s %s%s" % (show(v), frm, show(r, 4), to, note), "steps": []}
    return None


# ------------------------------------------------------------------ 9-11. dates, today, ages
HOLIDAYS = {"christmas": (12, 25), "christmas day": (12, 25), "christmas eve": (12, 24), "new year": (1, 1), "new years": (1, 1),
            "new year's": (1, 1), "new year's day": (1, 1), "new years day": (1, 1), "halloween": (10, 31), "valentine's day": (2, 14),
            "valentines day": (2, 14), "valentine's": (2, 14), "the fourth of july": (7, 4), "fourth of july": (7, 4),
            "independence day": (7, 4), "new year's eve": (12, 31), "new years eve": (12, 31), "st. patrick's day": (3, 17),
            "st patrick's day": (3, 17)}
HOLI_RE = "|".join(re.escape(h) for h in sorted(HOLIDAYS, key=len, reverse=True))
DATE_RE = r"(?:%s)\s+\d{1,2}(?:st|nd|rd|th)?(?:,?\s+\d{4})?|\d{1,2}(?:st|nd|rd|th)?\s+(?:of\s+)?(?:%s)(?:,?\s+\d{4})?|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}" % (MONTH_RE, MONTH_RE)


def _parse_date(text, today, future=False):
    """"March 1, 2026", "1st of March", "2026-03-01", "3/1/2026" (month first), or a holiday. No year: this year, or
    (if future) the next time it comes round."""
    t = text.lower().strip().rstrip("?.!")
    y = None
    wd = re.fullmatch(r"(?:(?:this|next|on)\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)|today|tomorrow", t)
    if wd:                                                   # "Friday", "next Tuesday", "tomorrow": the next one coming
        if t == "today":
            return today
        if t == "tomorrow":
            return today + datetime.timedelta(days=1)
        ahead = (list(calendar.day_name).index(wd.group(1).title()) - today.weekday()) % 7 or 7
        return today + datetime.timedelta(days=ahead)
    if t in HOLIDAYS or t.replace("the ", "", 1) in HOLIDAYS:
        mo, d = HOLIDAYS.get(t) or HOLIDAYS[t.replace("the ", "", 1)]
    elif t == "thanksgiving":
        y0 = today.year
        def tg(y):
            first = datetime.date(y, 11, 1)
            return first + datetime.timedelta(days=(3 - first.weekday()) % 7 + 21)
        d = tg(y0)
        return d if d >= today or not future else tg(y0 + 1)
    else:
        m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", t)
        if m:
            return datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", t)
        if m:
            return datetime.date(int(m.group(3)), int(m.group(1)), int(m.group(2)))
        m = re.fullmatch(r"(%s)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s+(\d{4}))?" % MONTH_RE, t) or \
            re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?(%s)(?:,?\s+(\d{4}))?" % MONTH_RE, t)
        if not m:
            return None
        a, b, y = m.group(1), m.group(2), m.group(3)
        if a[0].isdigit():
            a, b = b, a
        mo, d = MONTHS[a.rstrip(".")], int(b)
    year = int(y) if y else today.year
    date = datetime.date(year, mo, d)
    if future and not y and date < today:
        date = datetime.date(year + 1, mo, d)
    return date


def dates(q, now=None):
    now = now or datetime.datetime.now()
    today = now.date()
    low = q.lower().replace("’", "'")
    # today, the time, the year
    if re.search(r"\bwhat(?:'s| is)\s+(?:today's date|the date(?: today)?|today)\b|\bwhat day is (?:it|today)\b|\bwhat is the date\b", low):
        return {"kind": "dates", "text": "Today is %s (from the Pi's clock)" % _date_text(today), "steps": []}
    if re.search(r"\bwhat (?:year|month) is it\b", low):
        return {"kind": "dates", "text": "It's %s %d (from the Pi's clock)" % (calendar.month_name[today.month], today.year), "steps": []}
    if re.search(r"\bwhat time is it\b|\bwhat(?:'s| is) the time\b", low) and \
            not re.search(r"\d\s*(?:hours?|hrs?|minutes?|mins?)\b.*\b(?:after|before|from)\b|\b(?:after|before|from)\s+\d", low):
        return {"kind": "dates", "text": "It's %s on the Pi's clock" % now.strftime("%-I:%M %p"), "steps": []}
    when = r"(%s|%s|thanksgiving)" % (DATE_RE, HOLI_RE)
    # how many days between two dates
    m = re.search(r"how many (days|weeks)\s+(?:are\s+(?:there\s+)?)?(?:between|from)\s+%s\s+(?:and|to|until|till)\s+%s" % (when, when), low)
    if m:
        a, b = _parse_date(m.group(2), today), _parse_date(m.group(3), today)
        if a and b:
            n = abs((b - a).days)
            text = "There are %d days between %s and %s" % (n, _date_text(a), _date_text(b))
            if m.group(1) == "weeks":
                text += " (%d weeks and %d days)" % (n // 7, n % 7)
            return {"kind": "dates", "text": text, "steps": ["Not counting the first day, counting the last one"]}
    # how many days until a date or a holiday
    m = re.search(r"how (?:many|much)\s+(days|weeks|time)\s+(?:is\s+(?:it\s+|there\s+|left\s+)?|are\s+(?:there\s+)?(?:left\s+)?|left\s+)?"
                  r"(?:until|till|til|before|to)\s+%s" % when, low)
    if m:
        target = _parse_date(m.group(2), today, future=True)
        if target:
            n = (target - today).days
            if n == 0:
                return {"kind": "dates", "text": "That's today, %s!" % _date_text(today), "steps": []}
            text = "%d day%s until %s (today is %s)" % (abs(n), "" if abs(n) == 1 else "s", _date_text(target), _date_text(today)) if n > 0 else \
                   "%s was %d days ago" % (_date_text(target), -n)
            if m.group(1) == "weeks" and n > 0:
                text += ": %d weeks and %d days" % (n // 7, n % 7)
            return {"kind": "dates", "text": text, "steps": []}
    # what day of the week a date is or was
    m = re.search(r"what day(?: of the week)?\s+(?:is|was|will|did|does)\s+(?:it be\s+|be\s+)?(?:on\s+)?%s" % when, low) or \
        re.search(r"what day of the week\s+(?:is|was|will be|falls on)?\s*%s" % when, low) or \
        re.search(r"%s\s+(?:is|was|will be|falls on)\s+(?:a|on a|on what|what)\s+day" % when, low)
    if m:
        d = _parse_date(m.group(1), today, future=True)
        if d:
            verb = "is" if d == today else "was" if d < today else "will be"
            return {"kind": "dates", "text": "%s %s a %s" % ("%s %d, %d" % (calendar.month_name[d.month], d.day, d.year), verb, WEEKDAYS[d.weekday()]), "steps": []}
    # what date is N days from today / after a date
    m = re.search(r"(?:what|which)\s+(?:date|day)\s+(?:is|was|will it be)\s+(\d{1,5})\s+(days?|weeks?)\s+(from|after|before)\s+(today|now|%s)" % (DATE_RE,), low) or \
        re.search(r"(?:what|which)\s+(?:date|day)\s+will it be in\s+(\d{1,5})\s+(days?|weeks?)()()", low)
    if m:
        n = int(m.group(1)) * (7 if m.group(2).startswith("week") else 1)
        start = today if m.group(4) in ("today", "now", "", None) else _parse_date(m.group(4), today)
        if start:
            d = start + datetime.timedelta(days=-n if m.group(3) == "before" else n)
            return {"kind": "dates", "text": "%s %s %s %s is %s" % (m.group(1), m.group(2), "before" if m.group(3) == "before" else "after",
                                                                   ("today (%s)" % _date_text(start)) if start == today else _date_text(start), _date_text(d)), "steps": []}
    # how old is someone born in 2011 / on a date
    m = re.search(r"how old (?:is|would|will|was)\s+(?:someone|somebody|a person|a kid|a child|he|she|they|you|i|my \w+)?\s*(?:be\s+)?(?:if\s+(?:they were|he was|she was|i was|you were)\s+)?born\s+(?:in|on)\s+(%s|\d{4})" % DATE_RE, low)
    if m:
        w = m.group(1)
        if re.fullmatch(r"\d{4}", w):
            y = int(w)
            if y > today.year:
                return None
            n = today.year - y
            return {"kind": "dates", "text": "Someone born in %d is %d years old if they've had their birthday this year, or %d if not (it's %s now)"
                    % (y, n, n - 1, calendar.month_name[today.month] + " %d" % today.year), "steps": ["%d − %d = %d" % (today.year, y, n)]}
        b = _parse_date(w, today)
        if b and b <= today:
            n = today.year - b.year - ((today.month, today.day) < (b.month, b.day))
            return {"kind": "dates", "text": "Someone born on %s is %d years old today (%s)" % (_date_text(b), n, _date_text(today)), "steps": []}
    m = re.search(r"how (?:many|long)\s+(?:years\s+)?(?:ago\s+)?(?:was|is|has it been since|since)\s+(\d{4})\b", low) or \
        re.search(r"how many years (?:ago )?(?:was|since)\s+(\d{4})\b", low)
    if m and int(m.group(1)) <= today.year:
        n = today.year - int(m.group(1))
        return {"kind": "dates", "text": "%s was %d years ago (it's %d now)" % (m.group(1), n, today.year), "steps": ["%d − %s = %d" % (today.year, m.group(1), n)]}
    m = re.search(r"how many years (?:until|till|is it until|to|before)\s+(\d{4})\b", low)
    if m and int(m.group(1)) > today.year:
        n = int(m.group(1)) - today.year
        return {"kind": "dates", "text": "%s is %d year%s from now (it's %d now)" % (m.group(1), n, "" if n == 1 else "s", today.year), "steps": []}
    return None


# ------------------------------------------------------------------ 12-13. Roman numerals, binary and hex
ROMAN = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]


def to_roman(n):
    out = ""
    for v, s in ROMAN:
        while n >= v:
            out += s
            n -= v
    return out


def from_roman(s):
    s = s.upper()
    vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = sum(-vals[a] if vals[a] < vals[b] else vals[a] for a, b in zip(s, s[1:] + "I"))
    return total if to_roman(total) == s else None             # (only proper Roman numerals)


def numerals(q):
    low = q.lower()
    m = re.search(r"(\d{1,4})\s+(?:in|into|to|as)\s+roman(?: numerals?)?", low) or re.search(r"roman numerals? (?:for|of)\s+(\d{1,4})\b", low)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 3999:
            return {"kind": "numerals", "text": "%d in Roman numerals is %s" % (n, to_roman(n)), "steps": []}
    m = re.search(r"\b([MDCLXVI]{2,15})\b\s*(?:in|as|to)?\s*(?:a\s+)?(?:normal |regular |arabic )?(?:numbers?|numerals?|digits?)?", q) if re.search(
        r"roman|what (?:number )?(?:is|does)\s+[MDCLXVI]{2,15}\b", q, re.I) else None
    if m:
        v = from_roman(m.group(1))
        if v:
            return {"kind": "numerals", "text": "%s in Roman numerals is %d" % (m.group(1).upper(), v), "steps": []}
    m = re.search(r"(\d{1,18})\s+(?:in|into|to|as)\s+(binary|hex|hexadecimal|octal)\b", low) or re.search(r"(binary|hex|hexadecimal|octal)\s+(?:for|of)\s+(\d{1,18})\b", low)
    if m:
        n, base = (int(m.group(1)), m.group(2)) if m.group(1).isdigit() else (int(m.group(2)), m.group(1))
        out = {"binary": bin(n)[2:], "hex": hex(n)[2:].upper(), "hexadecimal": hex(n)[2:].upper(), "octal": oct(n)[2:]}[base]
        steps = []
        if base == "binary" and n < 2 ** 16:
            steps = ["%s = %s" % (" + ".join(str(2 ** i) for i in range(n.bit_length() - 1, -1, -1) if n >> i & 1), n)]
        return {"kind": "numerals", "text": "%d in %s is %s" % (n, "hexadecimal" if base.startswith("hex") else base, out), "steps": steps}
    m = re.search(r"(?:binary|base 2)\s+([01]{1,64})\b|\b([01]{2,64})\s+(?:in|from|to)\s+(?:binary|base 2)\b(?:\s+(?:to|in|into) (?:decimal|normal|a number))?", low)
    if m and re.search(r"decimal|normal|number|what (?:is|does)|convert", low):
        b = m.group(1) or m.group(2)
        return {"kind": "numerals", "text": "%s in binary is %d" % (b, int(b, 2)), "steps": []}
    m = re.search(r"\b0x([0-9a-f]{1,16})\b", low)
    if m:
        return {"kind": "numerals", "text": "0x%s (hexadecimal) is %d" % (m.group(1).upper(), int(m.group(1), 16)), "steps": []}
    return None


# ------------------------------------------------------------------ 14. rounding
PLACES = {"ten": -1, "tens": -1, "hundred": -2, "hundreds": -2, "thousand": -3, "thousands": -3, "million": -6, "whole number": 0,
          "integer": 0, "one": 0, "ones": 0, "tenth": 1, "tenths": 1, "hundredth": 2, "hundredths": 2, "thousandth": 3, "thousandths": 3}


def rounding(q):
    m = re.search(r"round\s+(%s)\s+to\s+(?:the\s+nearest\s+)?(\d{1,2})\s+(?:decimal places?|decimals?|dp)\b" % NUM, q, re.I)
    if m:
        places = int(m.group(2))
    else:
        m = re.search(r"round\s+(%s)\s+to\s+the\s+nearest\s+(%s)\b" % (NUM, "|".join(sorted(PLACES, key=len, reverse=True))), q, re.I)
        if not m:
            return None
        places = PLACES[m.group(2).lower()]
    try:
        d = Decimal(m.group(1).replace(",", ""))
    except InvalidOperation:
        return None
    r = d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP) if places >= 0 else \
        (d.scaleb(places).quantize(Decimal(1), rounding=ROUND_HALF_UP).scaleb(-places))
    out = format(r, "f") if places >= 0 else "{:,}".format(int(r))
    return {"kind": "rounding", "text": "%s rounded to %s is %s" % (m.group(1), (m.group(2) + " decimal place" + ("" if places == 1 else "s"))
                                                                    if places > 0 and m.group(2).isdigit() else "the nearest " + m.group(2).lower(), out),
            "steps": ["Look at the next digit: 5 or more rounds up, 4 or less rounds down"]}


# ------------------------------------------------------------------ 15. clock times
CLOCK = r"(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)?"


def clock(q):
    """Clock sums: "leaves at 9:40 and takes 2 hours 35 minutes, is it there before noon?", "3 hours after 10:30 am"."""
    low = q.lower()
    m = re.search(r"\b(?:at|from|starts?|leaves?|left|begins?|began|after|before)\s+%s\b" % CLOCK, low) or re.search(r"\b(\d{1,2}):(\d{2})\s*(a\.?m\.?|p\.?m\.?)?", low)
    if not m or (m.group(2) is None and not m.group(3)):
        return None
    h, mi, ap = int(m.group(1)), int(m.group(2) or 0), (m.group(3) or "").replace(".", "")
    if h > 23 or mi > 59 or (ap and not 1 <= h <= 12):
        return None
    other = low[:m.start()] + " " + low[m.end():]            # (the duration can come before or after the time)
    hrs_min = None
    for dm in re.finditer(r"(\d{1,3})\s*(?:hours?|hrs?)\b(?:\s*(?:and\s*)?(\d{1,4})\s*(?:minutes?|mins?)\b)?|(\d{1,4})\s*(?:minutes?|mins?)\b", other):
        hrs_min = (int(dm.group(1) or 0), int(dm.group(2) or dm.group(3) or 0))
        break
    lead = m.group(0).split()[0]                            # ("3 hours after 10:30": "after" belongs to the time)
    later = re.search(r"\b(?:takes?|lasts?|later|after|for|long|drive|flight|trip|journey|ride|add|plus|in)\b", other) or lead == "after"
    earlier = (re.search(r"\b(?:before|earlier|ago|minus|subtract)\b", other) and not re.search(r"\bbefore\s+(?:noon|midday|midnight)\b", other)) or lead == "before"
    deadline = re.search(r"\b(before|by|after)\s+(noon|midday|midnight)\b", low)
    if not (hrs_min and (later or earlier) and (deadline or re.search(r"\b(?:when|what time|arrive|end|finish|get there|be done|over|time is)\b", low))):
        return None
    morning_guess = not ap and h < 12 and bool(deadline)   # "9:40 … before noon?" means 9:40 in the morning
    h24 = (h % 12 + (12 if ap == "pm" else 0)) if ap else h
    start = datetime.datetime(2000, 1, 1, h24, mi)
    delta = datetime.timedelta(hours=hrs_min[0], minutes=hrs_min[1])
    back = bool(earlier and not later)
    end = start - delta if back else start + delta
    ampm = bool(ap) or morning_guess
    fmt = (lambda t: t.strftime("%-I:%M %p").lower()) if ampm else (lambda t: t.strftime("%H:%M"))
    day = "" if end.date() == start.date() else " the next day" if end > start else " the day before"
    dur = " and ".join(x for x in ("%d hour%s" % (hrs_min[0], "" if hrs_min[0] == 1 else "s") if hrs_min[0] else "",
                                   "%d minute%s" % (hrs_min[1], "" if hrs_min[1] == 1 else "s") if hrs_min[1] else "") if x) or "0 minutes"
    text = "%s %s %s is %s%s" % (fmt(start), "minus" if back else "plus", dur, fmt(end), day)
    steps = [] if back else ["%s + %d hour%s = %s" % (fmt(start), hrs_min[0], "" if hrs_min[0] == 1 else "s", fmt(start + datetime.timedelta(hours=hrs_min[0]))),
                             "then + %d minutes = %s" % (hrs_min[1], fmt(start + delta))] if hrs_min[0] and hrs_min[1] else []
    if deadline:                                            # 🕛 "is it there before noon?" gets a yes or no
        target = datetime.datetime(2000, 1, 1, 12, 0) if deadline.group(2) in ("noon", "midday") else datetime.datetime(2000, 1, 2, 0, 0)
        diff = int((end - target).total_seconds() // 60)
        word = {"noon": "noon", "midday": "noon", "midnight": "midnight"}[deadline.group(2)]
        if deadline.group(1) in ("before", "by"):
            ok = diff < 0 if deadline.group(1) == "before" else diff <= 0
        else:
            ok = diff > 0
        gap = abs(diff)
        gap_text = "%s%d minute%s" % ("%d hour%s " % (gap // 60, "" if gap // 60 == 1 else "s") if gap >= 60 else "", gap % 60, "" if gap % 60 == 1 else "s")
        text += ", so **%s**: that's %s %s %s" % ("yes" if ok else "no", gap_text if gap else "exactly", "" if not gap else ("before" if diff < 0 else "after"), word)
        if morning_guess:
            text += " (taking %s as the morning)" % fmt(start)
    return {"kind": "clock", "text": text, "steps": steps}


# ------------------------------------------------------------------ 16. averages, sums, biggest and smallest
def lists(q):
    m = re.search(r"\b(average|mean|median|mode|sum|total|biggest|largest|highest|smallest|lowest|range)\s+(?:of|for)\s+(?:the\s+numbers\s+)?"
                  r"((?:%s)(?:\s*(?:,|and|&)\s*(?:%s)){1,30})" % (r"-?\d+(?:\.\d+)?", r"-?\d+(?:\.\d+)?"), q, re.I)
    if not m:
        return None
    xs = [num(x) for x in re.findall(r"-?\d+(?:\.\d+)?", m.group(2))]
    what = m.group(1).lower()
    listed = _and([show(x) for x in xs])
    if what in ("average", "mean"):
        v = sum(xs) / len(xs)
        return {"kind": "lists", "text": "The average of %s is %s" % (listed, show(v, 4)), "steps": ["%s = %s" % (" + ".join(show(x) for x in xs), show(sum(xs))),
                                                                                                      "%s ÷ %d = %s" % (show(sum(xs)), len(xs), show(v, 4))]}
    if what == "median":
        s = sorted(xs)
        v = s[len(s) // 2] if len(s) % 2 else (s[len(s) // 2 - 1] + s[len(s) // 2]) / 2
        return {"kind": "lists", "text": "The median of %s is %s" % (listed, show(v, 4)), "steps": ["In order: " + ", ".join(show(x) for x in s)]}
    if what == "mode":
        best = max(xs.count(x) for x in xs)
        modes = sorted({x for x in xs if xs.count(x) == best})
        if best == 1:
            return {"kind": "lists", "text": "%s has no mode: every number appears once" % listed, "steps": []}
        return {"kind": "lists", "text": "The mode of %s is %s (it appears %d times)" % (listed, _and([show(x) for x in modes]), best), "steps": []}
    if what in ("sum", "total"):
        return {"kind": "lists", "text": "The sum of %s is %s" % (listed, show(sum(xs))), "steps": []}
    if what == "range":
        return {"kind": "lists", "text": "The range of %s is %s (%s − %s)" % (listed, show(max(xs) - min(xs)), show(max(xs)), show(min(xs))), "steps": []}
    v = max(xs) if what in ("biggest", "largest", "highest") else min(xs)
    return {"kind": "lists", "text": "The %s of %s is %s" % (what, listed, show(v)), "steps": []}


HELPERS = [leap, zones, dates, clock, letters, money, counting, tables.find, tables.myth, units, numerals, rounding, lists, numbers, compare]
import maketools                                             # (dice, colours, resistors, Ohm's law, geometry, probability, chemistry...)
HELPERS += maketools.HELPERS
import moretools                                             # (Sudoku, physics, graphs, pins, regex, JSON, citations, timelines...)
HELPERS += moretools.HELPERS


def find(question, now=None):
    """The exact answer to this question, if one of the helpers knows how: {"kind", "text", "steps"}, or None."""
    q = (question or "").strip()
    if not q or len(q) > 400:
        return None
    for h in HELPERS:
        try:
            r = h(q, now) if h in (dates, zones) else h(q)
        except (ValueError, ArithmeticError, OverflowError, KeyError, IndexError, InvalidOperation):
            r = None                                         # (an impossible date like February 30, or a huge number)
        if r:
            r["steps"] = [s for s in r.get("steps", []) if s]
            return r
    return None


# ------------------------------------------------------------------ checking the AI's answer against the exact one
WORD_NUMS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
                                         "fifteen sixteen seventeen eighteen nineteen twenty".split())}
WORD_NUMS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100})
NUMBER_RE = r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?"
NEGATIVE = re.compile(r"\b(?:no|not|isn't|aren't|doesn't|don't|cannot|can't|never)\b", re.I)


def _numbers(text):
    text = re.sub(r"\b(%s)\b" % "|".join(WORD_NUMS), lambda m: str(WORD_NUMS[m.group(1).lower()]), text, flags=re.I)
    out = []
    for x in re.findall(NUMBER_RE, text):
        try:
            out.append(Decimal(x.replace(",", "").rstrip(".")))
        except InvalidOperation:
            pass
    return out


def key(r):
    """What the AI's answer must say: {"yes": True/False/None, "numbers": [...], "words": [...], "not": [...]}."""
    t = re.sub(r"\s*\([^)]*\)", "", r["text"])                # (the part in brackets is extra explanation)
    yn = re.match(r"\s*(yes|no)\b", t, re.I)
    k = {"yes": None if not yn else yn.group(1).lower() == "yes", "numbers": [], "words": [], "not": []}
    if r.get("must") is not None:                            # a table answer says exactly what must be in the answer
        k["words"] = [w for w in r["must"] if w.lower() not in ("yes", "no")]   # (yes or no is checked by k["yes"] above)
        return k
    if r["kind"] == "compare":
        m = re.search(r"(%s) is bigger than (%s)" % (NUM, NUM), t)
        if m:
            k["numbers"] = [Decimal(m.group(1).replace(",", ""))]
            k["not"] = [r"%s\s+is\s+(?:bigger|larger|greater|more|higher)" % re.escape(m.group(2))]
        return k
    if yn and "=" not in t:
        return k                                             # "Yes, 97 is a prime number": the yes or no is the answer
    parts = re.split(r"\s(?:is|are|has|was|will be|=)\s", t)
    part = parts[-1] if len(parts) > 1 else t
    quoted = re.findall(r"\"([^\"]+)\"", part)
    if quoted:
        k["words"].append(quoted[-1])
    k["words"] += [w for w in WEEKDAYS if re.match(r"\s*(?:a\s+|on\s+a\s+)?%s\b" % w, part)][:1]   # (only when the day IS the answer)
    k["words"] += re.findall(r"\b\d{1,2}:\d{2}\b", part)[:1]
    k["words"] += [w for w in re.findall(r"\b[A-Z]{2,}\b", part) if w not in ("AM", "PM", "MB", "GB", "KB", "TB")][:1]
    nums = _numbers(part) if not k["words"] or not re.search(r"\d{1,2}:\d{2}", part) else []
    if nums and not (k["words"] and r["kind"] == "numerals"):
        k["numbers"].append(nums[0])
    return k


def verify(r, answer):
    """Does the AI's answer say the exact answer? (Wording doesn't matter: "three r's" counts as 3, and 37.8 counts
    as 37.78 for units and averages.)"""
    k = key(r)
    a = answer or ""
    first = re.split(r"(?<=[.!?])\s", a.strip(), maxsplit=1)[0]
    if k["yes"] is not None:
        said = re.match(r"\s*(yes|no)\b", a, re.I)
        if said and (said.group(1).lower() == "yes") != k["yes"]:
            return False
        if not said and bool(NEGATIVE.search(first)) == k["yes"]:
            return False
    for pat in k["not"]:
        if re.search(pat, a, re.I) and not re.search(pat.replace(r"\s+is\s+", r"\s+is\s+not\s+"), a, re.I):
            return False
    for w in k["words"]:
        if w.lower() not in a.lower():
            return False
    have = _numbers(a)
    loose = r["kind"] in ("units", "lists", "math")
    for n in k["numbers"]:
        if not any(x == n or (loose and close(x, n)) for x in have):
            return False
    return True


def close(x, n):
    """Is x a fair rounding of the exact answer n? Whole numbers must match exactly (734 is never "about" 738: the old
    0.6% leeway let a wrong 738 pass for 640 + 94). An answer that doesn't end can be rounded: 37.777... as 37.78 or 37.8,
    or 10/3 as 3.33. x has to keep at least 1 decimal place, and be n rounded to that many places."""
    if n == n.to_integral_value():
        return False
    places = max(0, -x.as_tuple().exponent)
    return places >= 1 and abs(x - n) <= Decimal(5) * Decimal(10) ** -(places + 1) + Decimal("1e-12")
