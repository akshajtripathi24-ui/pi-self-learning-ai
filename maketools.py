"""More exact tools (features 247-250, 274-281, 288): Python works these out, so the answers are exact.

Dice, coins and random numbers (fair: the secrets module), passwords, colour codes, resistor colour bands, Ohm's law,
LED resistors, battery life, areas and volumes, probability, balancing chemical equations, and word counts.
Each returns {"kind", "text", "steps"} like the helpers in tools.py, or None if the question isn't one of these.
"""
import math
import re
import secrets
import string
from fractions import Fraction

NUM = r"(\d+(?:\.\d+)?)"


def _n(x):
    return Fraction(x)


def _show(x, places=2):
    x = float(x)
    if abs(x - round(x)) < 1e-9:
        return "{:,}".format(int(round(x)))
    return ("{:,.%df}" % places).format(x).rstrip("0").rstrip(".")


# ------------------------------------------------------------------ dice, coins, random numbers (fair)
WORDNUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def random_tool(q):
    low = q.lower()
    m = re.search(r"\broll\s+(a|an|one|two|three|four|five|six|\d)\s+(?:(\d+)[- ]sided\s+)?(?:dice|die|d(\d+))\b", low)
    if m:
        n = WORDNUM.get(m.group(1)) or int(m.group(1))
        sides = int(m.group(2) or m.group(3) or 6)
        if not (1 <= n <= 20 and 2 <= sides <= 1000):
            return None
        rolls = [secrets.randbelow(sides) + 1 for _ in range(n)]
        return {"kind": "random", "text": "🎲 %s%s" % (", ".join(map(str, rolls)), " (total %d)" % sum(rolls) if n > 1 else ""),
                "steps": ["Rolled %d fair %d-sided %s on the Pi" % (n, sides, "dice" if n > 1 else "die")]}
    if re.search(r"\b(?:flip|toss)\s+(?:a\s+)?coin\b", low):
        return {"kind": "random", "text": "🪙 %s" % secrets.choice(["Heads", "Tails"]), "steps": ["A fair coin flip on the Pi"]}
    m = re.search(r"\b(?:random|pick\s+a)\s+(?:whole\s+)?number\s+(?:between|from)\s+(-?\d+)\s+(?:and|to)\s+(-?\d+)\b", low)
    if m:
        a, b = sorted((int(m.group(1)), int(m.group(2))))
        if b - a > 10 ** 12:
            return None
        return {"kind": "random", "text": "🎯 %d" % (a + secrets.randbelow(b - a + 1)), "steps": ["A fair random whole number from %d to %d" % (a, b)]}
    return None


def password(q):
    low = q.lower()
    if not re.search(r"\b(?:make|generate|create|give\s+me|suggest)\b.{0,20}\b(?:strong\s+|random\s+|secure\s+)?password\b", low):
        return None
    m = re.search(r"\b(\d{1,2})\s*(?:characters?|chars?|letters?)\b", low)
    n = max(8, min(int(m.group(1)) if m else 16, 64))
    pool = string.ascii_letters + string.digits + "!@#$%^&*-_=+"
    while True:
        pw = "".join(secrets.choice(pool) for _ in range(n))
        if any(c.islower() for c in pw) and any(c.isupper() for c in pw) and any(c.isdigit() for c in pw):
            break
    bits = n * math.log2(len(pool))
    return {"kind": "random", "text": "🔐 `%s` (%d characters)" % (pw, n),
            "steps": ["Made on the Pi with Python's secrets module (meant for passwords)",
                      "About %d bits of randomness: far too many to guess" % bits,
                      "It's saved in this chat like any message, so copy it somewhere safe and delete the chat (or use an incognito chat)"]}


# ------------------------------------------------------------------ colours
def color(q):
    low = q.lower()
    m = re.search(r"#?\b([0-9a-f]{6}|[0-9a-f]{3})\b\s*(?:to|in|as|into)\s+rgb\b|\brgb\b\s*(?:of|for)\s+#?([0-9a-f]{6}|[0-9a-f]{3})\b", low)
    if m:
        h = m.group(1) or m.group(2)
        if len(h) == 3:
            h = "".join(c * 2 for c in h)
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        return {"kind": "color", "text": "#%s = rgb(%d, %d, %d)" % (h.upper(), r, g, b), "steps": ["%s → %d, %s → %d, %s → %d (base 16)" % (h[:2], r, h[2:4], g, h[4:], b)]}
    m = re.search(r"\brgb\s*\(?\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)?\s*(?:to|in|as|into)\s+hex\b", low)
    if m:
        v = [int(x) for x in m.groups()]
        if any(x > 255 for x in v):
            return {"kind": "color", "text": "Each RGB value has to be from 0 to 255", "steps": []}
        return {"kind": "color", "text": "rgb(%d, %d, %d) = #%02X%02X%02X" % (*v, *v), "steps": ["Each number written in base 16"]}
    return None


# ------------------------------------------------------------------ electronics
BANDS = ["black", "brown", "red", "orange", "yellow", "green", "blue", "violet", "grey", "white"]
MULT = dict(zip(BANDS, range(10)), gold=-1, silver=-2)
TOL = {"brown": "±1%", "red": "±2%", "gold": "±5%", "silver": "±10%"}


def _ohms(v):
    for unit, k in (("MΩ", 1e6), ("kΩ", 1e3)):
        if v >= k:
            return _show(v / k, 2) + " " + unit
    return _show(v, 2) + " Ω"


def _value(s, unit):
    """'4.7k' 'k' -> 4700."""
    m = re.match(r"(\d+(?:\.\d+)?)\s*([kKmM]?)", s)
    v = float(m.group(1)) * {"k": 1e3, "K": 1e3, "M": 1e6, "m": 1e-3}.get(m.group(2), 1)
    return v


def resistor(q):
    low = q.lower().replace("gray", "grey").replace("purple", "violet")
    found = re.findall(r"\b(%s|gold|silver)\b" % "|".join(BANDS), low)
    if len(found) >= 3 and re.search(r"\bresistor|\bbands?\b|\bcolou?r\s+code\b|\bohms?\b", low):
        digits, mult = found[:2], found[2]
        tol = found[3] if len(found) > 3 else None
        if digits[0] in ("gold", "silver") or digits[1] in ("gold", "silver"):
            return None
        v = (BANDS.index(digits[0]) * 10 + BANDS.index(digits[1])) * 10 ** MULT[mult]
        return {"kind": "electronics", "text": "%s → %s%s" % (" ".join(found[:4]), _ohms(v), " " + TOL.get(tol, "") if tol else ""),
                "steps": ["Bands 1 and 2 are digits: %d%d" % (BANDS.index(digits[0]), BANDS.index(digits[1])),
                          "Band 3 (%s) multiplies by 10^%d" % (mult, MULT[mult])] + (["Band 4 (%s) is the tolerance" % tol] if tol else [])}
    m = re.search(r"\bcolou?r\s+(?:code|bands?)\s+(?:for|of)\s+(?:an?\s+)?(\d+(?:\.\d+)?\s*[kKM]?)\s*(?:ohms?|Ω)?", q, re.I) or \
        re.search(r"\b(\d+(?:\.\d+)?\s*[kKM]?)\s*(?:ohms?|Ω)\s+(?:resistor\s+)?colou?r(?:s|\s+code|\s+bands?)\b", q, re.I)
    if m:
        v = _value(m.group(1).replace(" ", ""), "Ω")
        if v < 1 or v > 99e9:
            return None
        e = int(math.floor(math.log10(v))) - 1
        d = int(round(v / 10 ** e))
        if d >= 100:
            d, e = d // 10, e + 1
        if v != d * 10 ** e and abs(v - d * 10 ** e) / v > 1e-9:
            return {"kind": "electronics", "text": "%s needs more than 2 digits, so it's a 5-band (1%%) resistor value" % _ohms(v), "steps": []}
        mult = [k for k, x in MULT.items() if x == e]
        if not mult:
            return None
        cols = [BANDS[d // 10], BANDS[d % 10], mult[0], "gold"]
        return {"kind": "electronics", "text": "%s: %s" % (_ohms(v), ", ".join(cols)),
                "steps": ["%d%d × 10^%d = %s" % (d // 10, d % 10, e, _ohms(v)), "The 4th band (gold) means ±5%"]}
    return None


def _get(q, pattern):
    m = re.search(pattern, q, re.I)
    return _value(m.group(1), "") if m else None


def ohm(q):
    low = q.lower()
    if not re.search(r"\b(?:ohm'?s\s+law|current|voltage|resistance|how\s+many\s+(?:amps|milliamps|volts|ohms))\b", low):
        return None
    if re.search(r"\bled\b", low):
        return None
    V = _get(q, r"(\d+(?:\.\d+)?)\s*v(?:olts?)?\b")
    I = _get(q, r"(\d+(?:\.\d+)?\s*m?)\s*a(?:mps?)?\b") if re.search(r"\d\s*m?a(?:mps?)?\b", low) else None
    if I is None:
        mm = re.search(r"(\d+(?:\.\d+)?)\s*(?:milliamps?|ma)\b", low)
        I = float(mm.group(1)) / 1000 if mm else None
    R = _get(q, r"(\d+(?:\.\d+)?\s*[kKM]?)\s*(?:ohms?|Ω)")
    asks = "current" if re.search(r"\bcurrent\b|\bamps\b|\bmilliamps\b", low) and I is None else \
           "voltage" if re.search(r"\bvoltage\b|\bvolts\b", low) and V is None else \
           "resistance" if re.search(r"\bresistance\b|\bohms\b|\bresistor\b", low) and R is None else None
    if asks == "current" and V and R:
        i = V / R
        return {"kind": "electronics", "text": "I = V ÷ R = %s V ÷ %s = %s" % (_show(V), _ohms(R), ("%s mA" % _show(i * 1000, 2)) if i < 1 else "%s A" % _show(i, 3)),
                "steps": ["Ohm's law: current = voltage ÷ resistance"]}
    if asks == "voltage" and I and R:
        return {"kind": "electronics", "text": "V = I × R = %s A × %s = %s V" % (_show(I, 4), _ohms(R), _show(I * R, 3)), "steps": ["Ohm's law: voltage = current × resistance"]}
    if asks == "resistance" and V and I:
        return {"kind": "electronics", "text": "R = V ÷ I = %s V ÷ %s A = %s" % (_show(V), _show(I, 4), _ohms(V / I)), "steps": ["Ohm's law: resistance = voltage ÷ current"]}
    return None


LED_VF = {"red": 2.0, "orange": 2.0, "yellow": 2.1, "green": 2.2, "blue": 3.0, "white": 3.0}


def led(q):
    low = q.lower()
    if not (re.search(r"\bled\b", low) and re.search(r"\bresistor\b|\bresistance\b|\bohms?\b", low)):
        return None
    V = _get(q, r"(\d+(?:\.\d+)?)\s*v(?:olts?)?\b")
    if not V:
        return None
    color = next((c for c in LED_VF if re.search(r"\b%s\b" % c, low)), "red")
    vf = LED_VF[color]
    mm = re.search(r"(\d+(?:\.\d+)?)\s*(?:ma|milliamps?)\b", low)
    i = float(mm.group(1)) / 1000 if mm else 0.020
    if V <= vf:
        return {"kind": "electronics", "text": "%s V isn't enough to light a %s LED (it needs about %s V)" % (_show(V), color, _show(vf)), "steps": []}
    import pcb
    r = (V - vf) / i
    std = pcb.nearest_e12_above(r)
    return {"kind": "electronics", "text": "R = (%s V − %s V) ÷ %s mA = %s, so use %s (the next standard value up)" % (_show(V), _show(vf), _show(i * 1000), _ohms(r), _ohms(std)),
            "steps": ["A %s LED drops about %s V" % (color, _show(vf)), "Rounded up, so the LED gets a little less current, never more",
                      "That's %s mA through the LED, and the resistor uses %s mW" % (_show((V - vf) / std * 1000), _show((V - vf) ** 2 / std * 1000))]}


def battery(q):
    low = q.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*mah\b", low)
    if not (m and re.search(r"\bhow\s+long\b|\blast\b|\bbattery\s+life\b|\bhours\b", low)):
        return None
    cap = float(m.group(1))
    d = re.search(r"(\d+(?:\.\d+)?)\s*(ma|a)\b(?!h)", low)
    if not d:
        return None
    draw = float(d.group(1)) * (1 if d.group(2) == "ma" else 1000)
    if draw <= 0:
        return None
    h = cap / draw
    return {"kind": "electronics", "text": "About %s hours (%s mAh ÷ %s mA); expect about %s hours in real life" % (_show(h, 1), _show(cap), _show(draw), _show(h * 0.8, 1)),
            "steps": ["Battery life = capacity ÷ current", "Real batteries give about 80% of their rated capacity, so real life is about 80% of the sum"]}


# ------------------------------------------------------------------ geometry
def geometry(q):
    low = q.lower()
    r = None
    mr = re.search(r"\bradius\s+(?:of\s+|is\s+)?" + NUM, low)
    md = re.search(r"\bdiameter\s+(?:of\s+|is\s+)?" + NUM, low)
    if mr:
        r = float(mr.group(1))
    elif md:
        r = float(md.group(1)) / 2
    unit = (re.search(r"\d\s*(mm|cm|m|km|in|inches|ft|feet)\b", low) or [None, ""])[1] or ""
    u = {"inches": "in", "feet": "ft"}.get(unit, unit)
    sq, cu = (" " + u + "²") if u else " square units", (" " + u + "³") if u else " cubic units"
    if r is not None and re.search(r"\bcircle\b", low):
        if re.search(r"\barea\b", low):
            return {"kind": "math", "text": "Area = π × %s² = %s%s" % (_show(r), _show(math.pi * r * r, 2), sq), "steps": ["π ≈ 3.14159"]}
        if re.search(r"\bcircumference\b|\bperimeter\b", low):
            return {"kind": "math", "text": "Circumference = 2 × π × %s = %s%s" % (_show(r), _show(2 * math.pi * r, 2), " " + u if u else ""), "steps": []}
    if r is not None and re.search(r"\bsphere\b|\bball\b", low) and re.search(r"\bvolume\b", low):
        return {"kind": "math", "text": "Volume = 4/3 × π × %s³ = %s%s" % (_show(r), _show(4 / 3 * math.pi * r ** 3, 2), cu), "steps": []}
    if r is not None and re.search(r"\bcylinder\b", low) and re.search(r"\bvolume\b", low):
        h = re.search(r"\bheight\s+(?:of\s+|is\s+)?" + NUM, low) or re.search(NUM + r"\s*(?:mm|cm|m|in|ft)?\s+(?:tall|high)\b", low)
        if h:
            hv = float(h.group(1))
            return {"kind": "math", "text": "Volume = π × %s² × %s = %s%s" % (_show(r), _show(hv), _show(math.pi * r * r * hv, 2), cu), "steps": []}
    m = re.search(r"\b(?:area\s+of\s+(?:a|an|the)\s+)?(rectangle|square|triangle)\b.*?" + NUM + r"\s*(?:mm|cm|m|km|in|ft)?\s*(?:by|x|×|and|,)\s*" + NUM, low)
    if m and re.search(r"\barea\b", low):
        a, b = float(m.group(2)), float(m.group(3))
        if m.group(1) == "triangle":
            return {"kind": "math", "text": "Area = ½ × base × height = ½ × %s × %s = %s%s" % (_show(a), _show(b), _show(a * b / 2), sq), "steps": []}
        return {"kind": "math", "text": "Area = %s × %s = %s%s" % (_show(a), _show(b), _show(a * b), sq), "steps": []}
    mb = re.search(r"\btriangle\b.*\bbase\s+(?:of\s+|is\s+)?" + NUM + r".*\bheight\s+(?:of\s+|is\s+)?" + NUM, low)
    if mb and re.search(r"\barea\b", low):
        a, b = float(mb.group(1)), float(mb.group(2))
        return {"kind": "math", "text": "Area = ½ × base × height = ½ × %s × %s = %s%s" % (_show(a), _show(b), _show(a * b / 2), sq), "steps": []}
    m = re.search(r"\bvolume\b.*\bcube\b.*?" + NUM + r"|\bcube\b.*?" + NUM + r".*\bvolume\b", low)
    if m:
        s = float(m.group(1) or m.group(2))
        return {"kind": "math", "text": "Volume = %s³ = %s%s" % (_show(s), _show(s ** 3), cu), "steps": []}
    return None


# ------------------------------------------------------------------ probability (exact fractions)
def probability(q):
    low = q.lower()
    if not re.search(r"\b(?:probability|chance|odds)\b", low):
        return None
    m = re.search(r"\b(?:rolling|roll|get(?:ting)?)\s+(?:a\s+)?(?:total\s+of\s+|sum\s+of\s+)?(\d{1,2})\s+(?:with|on|using)\s+(two|2|three|3)\s+dice\b", low)
    if m:
        target, n = int(m.group(1)), {"two": 2, "three": 3}.get(m.group(2)) or int(m.group(2))
        import itertools
        ways = sum(1 for r in itertools.product(range(1, 7), repeat=n) if sum(r) == target)
        p = Fraction(ways, 6 ** n)
        return {"kind": "math", "text": "%s (about %s%%)" % (p, _show(float(p) * 100, 1)),
                "steps": ["%d of the %d equally likely rolls add up to %d" % (ways, 6 ** n, target)]}
    m = re.search(r"\b(?:exactly\s+)?(\d+)\s+(heads|tails)\s+(?:in|out\s+of|from|with)\s+(\d+)\s+(?:coin\s+)?(?:flips|tosses|throws|coins)\b", low)
    if m:
        k, n = int(m.group(1)), int(m.group(3))
        if not 0 <= k <= n <= 200:
            return None
        p = Fraction(math.comb(n, k), 2 ** n)
        return {"kind": "math", "text": "%s (about %s%%)" % (p, _show(float(p) * 100, 2)),
                "steps": ["There are C(%d, %d) = %d ways out of 2^%d = %d" % (n, k, math.comb(n, k), n, 2 ** n)]}
    m = re.search(r"\bat\s+least\s+one\s+(six|6|\d)\s+in\s+(\d+)\s+(?:rolls|throws)\b", low)
    if m:
        n = int(m.group(2))
        p = 1 - Fraction(5, 6) ** n
        return {"kind": "math", "text": "%s (about %s%%)" % (p, _show(float(p) * 100, 1)), "steps": ["1 − (5/6)^%d: one minus the chance of no six at all" % n]}
    return None


# ------------------------------------------------------------------ balancing chemical equations (exact)
def _formula(f):
    """'Ca(OH)2' -> {'Ca': 1, 'O': 2, 'H': 2}"""
    def parse(s, i=0):
        out = {}
        while i < len(s):
            if s[i] == "(":
                inner, i = parse(s, i + 1)
                m = re.match(r"\d*", s[i:])
                k = int(m.group() or 1)
                i += len(m.group())
                for e, c in inner.items():
                    out[e] = out.get(e, 0) + c * k
            elif s[i] == ")":
                return out, i + 1
            else:
                m = re.match(r"([A-Z][a-z]?)(\d*)", s[i:])
                if not m:
                    raise ValueError(f)
                out[m.group(1)] = out.get(m.group(1), 0) + int(m.group(2) or 1)
                i += len(m.group())
        return out, i
    return parse(f)[0]


def balance(q):
    m = re.search(r"\b(?i:balance)\b[^A-Z]*([A-Z][A-Za-z0-9()]*(?:\s*\+\s*[A-Z][A-Za-z0-9()]*)*)\s*(?:->|→|=|⟶)\s*([A-Z][A-Za-z0-9()]*(?:\s*\+\s*[A-Z][A-Za-z0-9()]*)*)", q)
    if not m:
        return None
    left = [x.strip() for x in m.group(1).split("+")]
    right = [x.strip() for x in m.group(2).split("+")]
    parts = [_formula(x) for x in left + right]
    elements = sorted({e for p in parts for e in p})
    rows = [[Fraction(p.get(e, 0)) * (1 if j < len(left) else -1) for j, p in enumerate(parts)] for e in elements]
    n = len(parts)
    # the null space of the element matrix (exact, with fractions), with the last coefficient set to 1
    A = [r[:] for r in rows]
    piv, r_ = [], 0
    for c in range(n):
        p = next((i for i in range(r_, len(A)) if A[i][c] != 0), None)
        if p is None:
            continue
        A[r_], A[p] = A[p], A[r_]
        A[r_] = [x / A[r_][c] for x in A[r_]]
        for i in range(len(A)):
            if i != r_ and A[i][c] != 0:
                A[i] = [a - A[i][c] * b for a, b in zip(A[i], A[r_])]
        piv.append(c)
        r_ += 1
    free = [c for c in range(n) if c not in piv]
    if len(free) != 1:
        return {"kind": "chemistry", "text": "That equation can't be balanced in just one way (check the formulas)", "steps": []}
    x = [Fraction(0)] * n
    x[free[0]] = Fraction(1)
    for i, c in enumerate(piv):
        x[c] = -A[i][free[0]]
    if any(v <= 0 for v in x):
        return {"kind": "chemistry", "text": "That equation can't be balanced (check the formulas and which side each is on)", "steps": []}
    lcm = 1
    for v in x:
        lcm = lcm * v.denominator // math.gcd(lcm, v.denominator)
    coef = [int(v * lcm) for v in x]
    g = 0
    for c in coef:
        g = math.gcd(g, c)
    coef = [c // g for c in coef]
    side = lambda names, cs: " + ".join(("%d" % c if c > 1 else "") + nm for nm, c in zip(names, cs))
    return {"kind": "chemistry", "text": "%s → %s" % (side(left, coef[:len(left)]), side(right, coef[len(left):])),
            "steps": ["Each element has the same number of atoms on both sides: " + ", ".join(
                "%s %d" % (e, sum(c * p.get(e, 0) for c, p in zip(coef[:len(left)], parts[:len(left)]))) for e in elements)]}


# ------------------------------------------------------------------ words
def words(q):
    m = re.search(r"\bhow\s+many\s+words\b.*?[\"“](.+?)[\"”]|\bword\s+count\b.*?[\"“](.+?)[\"”]|\breading\s+time\b.*?[\"“](.+?)[\"”]", q, re.S | re.I)
    if not m:
        return None
    t = next(g for g in m.groups() if g)
    n = len(re.findall(r"\b[\w'-]+\b", t))
    mins = n / 200
    return {"kind": "count", "text": "%d word%s (about %s to read)" % (n, "" if n == 1 else "s", "%s min" % _show(mins, 1) if mins >= 1 else "%d s" % max(1, round(mins * 60))),
            "steps": ["Reading time at about 200 words a minute"]}



# ---------------------------------------------------------------- 🏭 work-rate puzzles ("5 machines make 5 widgets in 5 minutes…")
TIME_UNITS = {"second": 1 / 60, "sec": 1 / 60, "minute": 1, "min": 1, "hour": 60, "hr": 60, "day": 1440, "week": 10080}
_NUM = r"(\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty|hundred)"


def _n(w):
    from fractions import Fraction
    w = w.lower()
    return Fraction({"a": 1, "an": 1, "hundred": 100, "twelve": 12, "twenty": 20}.get(w) or WORDNUM.get(w) or w)


def _unit(u):
    u = u.lower().rstrip("s")
    return next((v for k, v in TIME_UNITS.items() if u == k), None)


def work_rate(q):
    from fractions import Fraction
    low = q.lower().replace(",", "")
    m = re.search(r"\b%s\s+([a-z]+?)s?\s+(?:can\s+)?(?:make|makes|build|builds|produce|produces|paint|paints|print|prints|bake|bakes|pack|packs|fill|fills|"
                  r"assemble|assembles|dig|digs|eat|eats)\s+%s\s+([a-z]+?)s?\s+in\s+%s\s+(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b"
                  % (_NUM, _NUM, _NUM), low)
    if not m:
        return None
    A, worker, B, thing, C, cu = _n(m.group(1)), m.group(2), _n(m.group(3)), m.group(4), _n(m.group(5)), _unit(m.group(6))
    rest = low[m.end():]
    if not (A and B and C and cu):
        return None
    per = B / (A * C * cu)                                 # things per worker per minute
    fmt = lambda f: ("{:,}".format(int(f)) if f.denominator == 1 else "%s (about %s)" % (f, "{:,.2f}".format(float(f))))
    step1 = "%s %s%s make %s %s%s in %s %s, so 1 %s makes %s %s%s in %s %s." % (
        fmt(A), worker, "s" if A != 1 else "", fmt(B), thing, "s" if B != 1 else "", fmt(C), m.group(6),
        worker, fmt(B / A), thing, "s" if B / A != 1 else "", fmt(C), m.group(6))
    note = "This assumes every %s works at the same steady speed, on its own." % worker
    m2 = re.search(r"how\s+many\s+([a-z]+?)s?\s+(?:do|does|will|would|can|could)\s+%s\s+([a-z]+?)s?\s+(?:\w+\s+)?in\s+%s\s+(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b"
                   % (_NUM, _NUM), rest)
    if m2 and _unit(m2.group(5)):
        D, E, eu = _n(m2.group(2)), _n(m2.group(4)), _unit(m2.group(5))
        total = per * D * E * eu
        return {"kind": "rate", "text": "%s %s%s make %s %s%s in %s %s" % (fmt(D), worker, "s" if D != 1 else "", fmt(total), thing,
                                                                          "s" if total != 1 else "", fmt(E), m2.group(5)),
                "steps": [step1, "%s %s%s working for %s %s: %s × %s × (%s ÷ %s) = %s." % (
                    fmt(D), worker, "s" if D != 1 else "", fmt(E), m2.group(5), fmt(D), fmt(E * eu / (C * cu)) if eu != cu else fmt(E),
                    fmt(B / A), fmt(C) if eu == cu else fmt(C * cu / eu), fmt(total)), note]}
    m3 = re.search(r"how\s+long\s+(?:would|will|does|do)\s+(?:it\s+take\s+)?%s\s+([a-z]+?)s?\s+(?:take\s+)?to\s+\w+\s+%s\s+([a-z]+?)s?\b" % (_NUM, _NUM), rest)
    if m3:
        D, F = _n(m3.group(1)), _n(m3.group(3))
        minutes = F / (per * D)
        t = minutes / cu
        tu = m.group(6).rstrip("s") + ("" if t == 1 else "s")
        return {"kind": "rate", "text": "%s %s%s take %s %s to make %s %s%s" % (fmt(D), worker, "s" if D != 1 else "", fmt(t), tu,
                                                                                fmt(F), thing, "s" if F != 1 else ""),
                "steps": [step1, "Each %s makes %s %s%s per %s." % (worker, fmt(per * cu), thing, "s" if per * cu != 1 else "", m.group(6).rstrip("s")),
                          "%s %s%s make %s per %s together, so %s ÷ %s = %s %s." % (fmt(D), worker, "s" if D != 1 else "", fmt(per * cu * D),
                                                                                m.group(6).rstrip("s"), fmt(F), fmt(per * cu * D), fmt(t), tu), note]}
    return None


HELPERS = [random_tool, password, color, resistor, led, ohm, battery, geometry, probability, balance, words, work_rate]
