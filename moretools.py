"""More exact tools (features 97, 246, 248, 252, 256, 257, 282, 283, 285, 286, 289, 292).

Each helper takes a question and returns {"kind", "text", "steps"} (and for graphs "png") when it knows the exact answer,
or None. Python works these out, so they're shown exactly as they are, not rewritten by the AI.
"""
import ast
import datetime
import io
import json
import math
import os
import re
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP


# ---------------------------------------------------------------- 🔢 Sudoku (feature 246)
def _cands(g, i):
    r, c = divmod(i, 9)
    used = set(g[r * 9:r * 9 + 9]) | set(g[c::9]) | {g[(r // 3 * 3 + a) * 9 + c // 3 * 3 + b] for a in range(3) for b in range(3)}
    return [d for d in range(1, 10) if d not in used]


def _solve(g, count=[0]):
    count[0] += 1
    if count[0] > 200000:
        return False
    best, bc = None, None
    for i in range(81):
        if not g[i]:
            c = _cands(g, i)
            if not c:
                return False
            if best is None or len(c) < len(bc):
                best, bc = i, c
                if len(c) == 1:
                    break
    if best is None:
        return True
    for d in bc:
        g[best] = d
        if _solve(g, count):
            return True
    g[best] = 0
    return False


def sudoku(q):
    if not re.search(r"\bsudoku\b", q, re.I):
        return None
    digits = re.sub(r"[^0-9.]", "", re.sub(r"(?i)sudoku|solve|this|the|please", "", q.split(":", 1)[-1] if ":" in q else q)).replace(".", "0")
    if len(digits) != 81:
        return {"kind": "sudoku", "text": "To solve a Sudoku, give me all 81 squares row by row, with 0 or . for the blanks, like:\n"
                                          "solve this sudoku: 530070000 600195000 098000060 800060003 400803001 700020006 060000280 000419005 000080079",
                "steps": []}
    g = [int(d) for d in digits]
    for i in range(81):                                     # the puzzle itself must not break the rules
        if g[i]:
            d, g[i] = g[i], 0
            if d not in _cands(g, i):
                r, c = divmod(i, 9)
                return {"kind": "sudoku", "text": "That puzzle breaks the rules: there are two %ds in the same row, column or box (row %d, column %d)." % (d, r + 1, c + 1), "steps": []}
            g[i] = d
    work, steps = list(g), []
    while True:                                             # the easy deductions first, explained
        found = False
        for i in range(81):
            if not work[i]:
                c = _cands(work, i)
                if len(c) == 1:
                    work[i] = c[0]
                    found = True
                    if len(steps) < 6:
                        steps.append("Row %d, column %d must be %d: it's the only number not already in its row, column and box." % (i // 9 + 1, i % 9 + 1, c[0]))
        if not found:
            break
    easy = sum(1 for a, b in zip(g, work) if a != b)
    if 0 in work:
        if not _solve(work, [0]):
            return {"kind": "sudoku", "text": "That Sudoku has no solution (Python tried every possibility).", "steps": steps}
        steps.append("%d squares came from simple deductions like these; Python tried the rest and checked every guess." % easy)
    else:
        steps.append("All %d blank squares came from simple deductions like these." % easy)
    rows = []
    for r in range(9):
        row = " ".join("".join(str(d) for d in work[r * 9 + c * 3:r * 9 + c * 3 + 3]) for c in range(3))
        rows.append(row)
        if r in (2, 5):
            rows.append("")
    ok = all(sorted(work[r * 9:r * 9 + 9]) == list(range(1, 10)) for r in range(9))
    return {"kind": "sudoku", "text": "🔢 Solved%s:\n```\n%s\n```" % (" (checked: every row, column and box has 1 to 9)" if ok else "", "\n".join(rows)), "steps": steps}


# ---------------------------------------------------------------- 🚀 physics with units (features 248, 257)
UNITS = {  # unit -> (quantity, factor to SI)
    "kg": ("mass", 1), "g": ("mass", 0.001), "grams": ("mass", 0.001), "kilograms": ("mass", 1),
    "m/s²": ("accel", 1), "m/s^2": ("accel", 1), "m/s2": ("accel", 1),
    "m/s": ("speed", 1), "km/h": ("speed", 1 / 3.6), "kph": ("speed", 1 / 3.6), "mph": ("speed", 0.44704),
    "km": ("distance", 1000), "m": ("distance", 1), "cm": ("distance", 0.01), "meters": ("distance", 1), "metres": ("distance", 1),
    "s": ("time", 1), "seconds": ("time", 1), "sec": ("time", 1), "min": ("time", 60), "minutes": ("time", 60), "h": ("time", 3600), "hours": ("time", 3600),
    "n": ("force", 1), "newtons": ("force", 1), "j": ("energy", 1), "joules": ("energy", 1), "w": ("power", 1), "watts": ("power", 1),
    "m³": ("volume", 1), "m^3": ("volume", 1), "cm³": ("volume", 1e-6), "cm^3": ("volume", 1e-6), "l": ("volume", 0.001), "liters": ("volume", 0.001), "litres": ("volume", 0.001),
    "m²": ("area", 1), "m^2": ("area", 1), "cm²": ("area", 1e-4), "cm^2": ("area", 1e-4),
}
G = 9.81
ASK = [  # (words in the question, quantity asked)
    (r"kinetic energy", "ke"), (r"potential energy|gravitational energy", "pe"), (r"\bweight\b", "weight"), (r"\bwork\b", "work"),
    (r"\bpower\b", "power"), (r"\bdensity\b", "density"), (r"\bpressure\b", "pressure"), (r"\bforce\b|\bhow hard\b", "force"),
    (r"\bacceleration\b|\baccelerat", "accel"), (r"\bspeed\b|\bvelocity\b|\bhow fast\b", "speed"), (r"\bhow far\b|\bdistance\b", "distance"),
    (r"\bhow long\b|\bhow much time\b", "time"),
]
SI = {"ke": "J", "pe": "J", "work": "J", "weight": "N", "force": "N", "power": "W", "density": "kg/m³", "pressure": "Pa", "accel": "m/s²",
      "speed": "m/s", "distance": "m", "time": "s"}


def _fmt(x):
    if x == 0:
        return "0"
    if abs(x) >= 1e9 or abs(x) < 1e-9:
        return "%.3g" % x
    if abs(x) < 1e-3:
        return ("%.12f" % x).rstrip("0")
    return ("%.4f" % x).rstrip("0").rstrip(".") if x != int(x) else "{:,}".format(int(x))


def physics(q):
    low = q.lower().replace("per second squared", "m/s²").replace("meters per second", "m/s").replace("metres per second", "m/s")
    want = next((k for rx, k in ASK if re.search(rx, low)), None)
    if not want:
        return None
    vals = {}
    shown = {}
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(m/s²|m/s\^2|m/s2|m/s|km/h|kph|mph|kg|kilograms|grams|cm³|cm\^3|cm²|cm\^2|m³|m\^3|m²|m\^2|g|km|cm|meters|metres|m|"
                         r"seconds|sec|s|minutes|min|hours|h|newtons|n|joules|j|watts|w|liters|litres|l)(?![a-z0-9³²^])", low):
        qty, f = UNITS[m.group(2)]
        if qty not in vals:
            vals[qty] = float(m.group(1)) * f
            shown[qty] = "%s %s" % (m.group(1), m.group(2))
    if not vals:
        return None
    v, steps = vals, []
    conv = ["%s = %s %s" % (shown[k], _fmt(v[k]), {"mass": "kg", "speed": "m/s", "distance": "m", "time": "s", "accel": "m/s²", "force": "N", "energy": "J",
                                                   "power": "W", "volume": "m³", "area": "m²"}[k]) for k in v if not re.fullmatch(r"[\d.]+ (kg|m/s|m|s|m/s²|n|j|w|m³|m²)", shown[k])]
    if conv:
        steps.append("Change to standard units: " + "; ".join(conv))

    def done(formula, sub, value):
        steps.append("%s → %s = %s %s" % (formula, sub, _fmt(value), SI[want]))
        name = {"ke": "kinetic energy", "pe": "potential energy", "accel": "acceleration"}.get(want, want)
        return {"kind": "physics", "text": "The %s is %s %s" % (name, _fmt(value), SI[want]), "steps": steps + ["(using g = 9.81 m/s²)" if "9.81" in sub else ""]}
    if want == "ke" and "mass" in v and "speed" in v:
        return done("KE = ½ × m × v²", "½ × %s kg × (%s m/s)²" % (_fmt(v["mass"]), _fmt(v["speed"])), 0.5 * v["mass"] * v["speed"] ** 2)
    if want == "pe" and "mass" in v and "distance" in v:
        return done("PE = m × g × h", "%s kg × 9.81 m/s² × %s m" % (_fmt(v["mass"]), _fmt(v["distance"])), v["mass"] * G * v["distance"])
    if want == "weight" and "mass" in v:
        return done("W = m × g", "%s kg × 9.81 m/s²" % _fmt(v["mass"]), v["mass"] * G)
    if want == "force" and "mass" in v and "accel" in v:
        return done("F = m × a", "%s kg × %s m/s²" % (_fmt(v["mass"]), _fmt(v["accel"])), v["mass"] * v["accel"])
    if want == "accel" and "force" in v and "mass" in v:
        return done("a = F ÷ m", "%s N ÷ %s kg" % (_fmt(v["force"]), _fmt(v["mass"])), v["force"] / v["mass"])
    if want == "work" and "force" in v and "distance" in v:
        return done("W = F × d", "%s N × %s m" % (_fmt(v["force"]), _fmt(v["distance"])), v["force"] * v["distance"])
    if want == "power" and "energy" in v and "time" in v:
        return done("P = E ÷ t", "%s J ÷ %s s" % (_fmt(v["energy"]), _fmt(v["time"])), v["energy"] / v["time"])
    if want == "density" and "mass" in v and "volume" in v:
        return done("ρ = m ÷ V", "%s kg ÷ %s m³" % (_fmt(v["mass"]), _fmt(v["volume"])), v["mass"] / v["volume"])
    if want == "pressure" and "force" in v and "area" in v:
        return done("p = F ÷ A", "%s N ÷ %s m²" % (_fmt(v["force"]), _fmt(v["area"])), v["force"] / v["area"])
    if want == "speed" and "distance" in v and "time" in v:
        r = done("v = d ÷ t", "%s m ÷ %s s" % (_fmt(v["distance"]), _fmt(v["time"])), v["distance"] / v["time"])
        r["text"] += " (%s km/h)" % _fmt(v["distance"] / v["time"] * 3.6)
        return r
    if want == "distance" and "speed" in v and "time" in v:
        return done("d = v × t", "%s m/s × %s s" % (_fmt(v["speed"]), _fmt(v["time"])), v["speed"] * v["time"])
    if want == "time" and "distance" in v and "speed" in v:
        r = done("t = d ÷ v", "%s m ÷ %s m/s" % (_fmt(v["distance"]), _fmt(v["speed"])), v["distance"] / v["speed"])
        t = v["distance"] / v["speed"]
        if t >= 120:
            r["text"] += " (%s minutes)" % _fmt(t / 60)
        return r
    return None


# ---------------------------------------------------------------- 📈 graph a function (feature 252)
SAFE_FUNCS = {"sin": math.sin, "cos": math.cos, "tan": math.tan, "sqrt": math.sqrt, "abs": abs, "log": math.log10, "ln": math.log, "exp": math.exp}


def _expr(text):
    """y = ... as a safe Python function of x (only numbers, x, + - * / ^ and a few functions)."""
    t = text.strip().replace("^", "**").replace("×", "*").replace("−", "-").replace("÷", "/")
    t = re.sub(r"(\d)\s*([a-z(])", r"\1*\2", t)            # 2x -> 2*x, 3(x+1) -> 3*(x+1)
    t = re.sub(r"\)\s*([\w(])", r")*\1", t)
    t = t.replace("pi", str(math.pi))
    tree = ast.parse(t, mode="eval")
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id not in SAFE_FUNCS and node.id != "x":
            raise ValueError(node.id)
        if not isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant, ast.Name, ast.Load, ast.Call, ast.Add, ast.Sub, ast.Mult,
                                 ast.Div, ast.Pow, ast.USub, ast.UAdd, ast.Mod)):
            raise ValueError(type(node).__name__)
        if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id in SAFE_FUNCS):
            raise ValueError("call")
    code = compile(tree, "<graph>", "eval")
    return lambda x: eval(code, {"__builtins__": {}}, dict(SAFE_FUNCS, x=x))


def graph(q):
    m = re.search(r"\b(?:graph|plot|draw\s+the\s+graph\s+of|sketch)\s+(?:of\s+)?(?:y\s*=\s*|f\(x\)\s*=\s*)([-+*/^().\w\s²]+?)(?:\s+from\s+(-?\d+(?:\.\d+)?)\s+to\s+(-?\d+(?:\.\d+)?))?\s*[.?!]?\s*$", q, re.I)
    if not m:
        return None
    raw = m.group(1).replace("²", "^2").strip()
    try:
        f = _expr(raw.lower())
        f(1.0)
    except Exception:
        return None
    lo, hi = float(m.group(2) or -10), float(m.group(3) or 10)
    if not lo < hi or hi - lo > 1e6:
        return None
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    xs = [lo + (hi - lo) * i / 600 for i in range(601)]
    ys = []
    for x in xs:
        try:
            y = f(x)
            ys.append(y if isinstance(y, (int, float)) and math.isfinite(y) and abs(y) < 1e9 else float("nan"))
        except (ValueError, ZeroDivisionError, OverflowError):
            ys.append(float("nan"))
    fig, ax = plt.subplots(figsize=(6, 4), dpi=110)
    ax.plot(xs, ys, color="#0891b2", linewidth=2)
    ax.axhline(0, color="#64748b", linewidth=0.8)
    ax.axvline(0, color="#64748b", linewidth=0.8)
    ax.grid(True, alpha=0.3)
    ax.set_title("y = " + raw)
    ax.set_xlabel("x")
    ax.set_ylabel("y")
    buf = io.BytesIO()
    fig.tight_layout()
    fig.savefig(buf, format="png")
    plt.close(fig)
    pts = [(x, f(x)) for x in (lo, 0, hi) if lo <= x <= hi]
    sample = []
    for x, _ in pts:
        try:
            sample.append("x = %s → y = %s" % (_fmt(x), _fmt(f(x))))
        except Exception:
            pass
    return {"kind": "graph", "text": "📈 The graph of y = %s, from x = %s to %s, drawn exactly by Python" % (raw, _fmt(lo), _fmt(hi)),
            "steps": sample, "png": buf.getvalue()}


# ---------------------------------------------------------------- 🧪 counterexample finder (feature 256)
PROPS = {"prime": lambda v: v > 1 and all(v % p for p in range(2, int(math.isqrt(v)) + 1)), "even": lambda v: v % 2 == 0,
         "odd": lambda v: v % 2 == 1, "positive": lambda v: v > 0, "negative": lambda v: v < 0,
         "a perfect square": lambda v: v >= 0 and math.isqrt(v) ** 2 == v, "a square number": lambda v: v >= 0 and math.isqrt(v) ** 2 == v}


def counterexample(q):
    m = re.search(r"\bis\s+(.+?)\s+(?:always|ever\s+not|for\s+every\s+\w+)\s+(prime|even|odd|positive|negative|a perfect square|a square number|divisible by \d+)\b", q, re.I)
    if not m:
        return None
    raw = m.group(1).strip()
    var = "n" if re.search(r"(?<![a-z])n(?![a-z])", raw) else "x" if re.search(r"(?<![a-z])x(?![a-z])", raw) else None
    if not var:
        return None
    prop = m.group(2).lower()
    test = (lambda v, k=int(prop.split()[-1]): v % k == 0) if prop.startswith("divisible") else PROPS[prop]
    try:
        f = _expr(re.sub(r"(?<![a-z])%s(?![a-z])" % var, "x", raw.lower()))
    except Exception:
        return None
    start = 0
    for n in range(start, 2001):
        v = f(n)
        if not isinstance(v, (int, float)) or v != int(v):
            return None
        v = int(v)
        if not test(v):
            return {"kind": "counterexample", "text": "**No**: when %s = %d, %s = %d, which isn't %s. That one counterexample is enough to show it's not always true." % (
                var, n, raw, v, prop), "steps": ["Python tried %s = %d, %d, %d … and %s = %d was the first that fails." % (var, start, start + 1, start + 2, var, n) if n > start + 2 else
                      "Python tried %s = %d first, counting up, and %s = %d already fails." % (var, start, var, n)]}
    return {"kind": "counterexample", "text": "It holds for every %s from %d to 2,000 (Python checked each one), but that isn't a proof: a counterexample could still be bigger." % (var, start),
            "steps": []}


# ---------------------------------------------------------------- 🎯 significant figures (feature 97)
def sigfigs(q):
    low = q.lower()
    m = re.search(r"\bround\s+(-?\d*\.?\d+(?:e-?\d+)?)\s+to\s+(\d+)\s+(?:significant\s+(?:figures?|digits?)|sig\s*figs?|s\.?f\.?)", low)
    if m:
        x, n = Decimal(m.group(1)), int(m.group(2))
        if not 1 <= n <= 20 or x == 0:
            return None
        exp = x.adjusted() - n + 1
        r = x.quantize(Decimal(1).scaleb(exp), rounding=ROUND_HALF_UP)
        text = format(r, "f") if -20 < exp < 20 else str(r)
        return {"kind": "sigfigs", "text": "%s rounded to %d significant figure%s is %s" % (m.group(1), n, "" if n == 1 else "s", text),
                "steps": ["The first significant figure is the first digit that isn't 0", "Keep %d digits from there, rounding the last one (5 or more rounds up)" % n]}
    m = re.search(r"how many\s+(?:significant\s+(?:figures?|digits?)|sig\s*figs?)\s+(?:are\s+)?(?:in|does)\s+(-?\d*\.?\d+)", low)
    if m:
        s = m.group(1).lstrip("-")
        digits = s.replace(".", "").lstrip("0")
        if "." not in s:
            n = len(digits.rstrip("0")) or 1
            note = "Zeros at the end of a whole number with no decimal point aren't counted (they might just be placeholders)" if digits != digits.rstrip("0") else ""
        else:
            n = len(digits) or 1
            note = "Zeros at the start are only placeholders; zeros at the end after a decimal point do count"
        return {"kind": "sigfigs", "text": "%s has %d significant figure%s" % (m.group(1), n, "" if n == 1 else "s"), "steps": [note] if note else []}
    return None


# ---------------------------------------------------------------- 🦾 servo angles (feature 282)
def servo(q):
    low = q.lower()
    if "servo" not in low:
        return None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:°|degrees?|deg)\b", low)
    p = re.search(r"(\d{3,4})\s*(?:µs|us|microseconds?)\b", low)
    lo, hi = (500, 2500) if re.search(r"\bsg-?90|mg-?90|micro\s+servo", low) else (1000, 2000)
    kind = "SG90-style (500–2500 µs)" if lo == 500 else "standard (1000–2000 µs)"
    if m and not p:
        a = float(m.group(1))
        if not 0 <= a <= 180:
            return {"kind": "servo", "text": "Hobby servos turn from 0 to 180°, so %s° is out of range." % m.group(1), "steps": []}
        us = lo + (hi - lo) * a / 180
        return {"kind": "servo", "text": "%s° is a pulse of about %d µs on a %s servo. On an Arduino: `myServo.write(%d);`" % (m.group(1), round(us), kind, round(a)),
                "steps": ["pulse = %d + (%d − %d) × %s ÷ 180 = %d µs" % (lo, hi, lo, m.group(1), round(us)),
                          "Servos expect a pulse every 20 ms (50 Hz); real servos vary a little, so check the ends on yours"]}
    if p:
        us = int(p.group(1))
        a = (us - lo) * 180 / (hi - lo)
        if not 0 <= a <= 180:
            return {"kind": "servo", "text": "%d µs is outside a %s servo's range." % (us, kind), "steps": []}
        return {"kind": "servo", "text": "A %d µs pulse turns a %s servo to about %s°" % (us, kind, _fmt(round(a, 1))),
                "steps": ["angle = (%d − %d) ÷ (%d − %d) × 180 = %s°" % (us, lo, hi, lo, _fmt(round(a, 1)))]}
    return None


# ---------------------------------------------------------------- 📌 pin-outs (feature 283)
PINOUT = {
    "uno": ("Arduino Uno", [
        ("Digital pins", "D0–D13 (D0 = RX and D1 = TX are used by USB serial, so avoid them)"),
        ("PWM (analogWrite)", "D3, D5, D6, D9, D10, D11 (marked ~ on the board)"),
        ("Analog inputs", "A0–A5 (10-bit: 0–1023 for 0–5 V)"),
        ("I2C", "SDA = A4, SCL = A5"), ("SPI", "D10 SS, D11 MOSI, D12 MISO, D13 SCK"),
        ("Interrupts", "D2 and D3"), ("Built-in LED", "D13"), ("Logic level", "5 V, about 20 mA per pin (40 mA absolute max)")]),
    "esp32": ("ESP32 DevKit", [
        ("Safe general pins", "GPIO 4, 13, 14, 16–19, 21–23, 25–27, 32, 33"),
        ("Input only (no output, no pull-up)", "GPIO 34, 35, 36 (VP), 39 (VN)"),
        ("Don't use", "GPIO 6–11 (connected to the flash chip)"),
        ("Careful at boot (strapping)", "GPIO 0, 2, 5, 12, 15"),
        ("Analog inputs", "ADC1: GPIO 32–39 (works with Wi-Fi on). ADC2: GPIO 0, 2, 4, 12–15, 25–27 (not while Wi-Fi is on)"),
        ("I2C (default)", "SDA = GPIO 21, SCL = GPIO 22"), ("SPI (VSPI)", "MOSI 23, MISO 19, SCK 18, SS 5"),
        ("UART", "TX0 = GPIO 1, RX0 = GPIO 3 (USB serial)"), ("Logic level", "3.3 V only: 5 V on a pin can damage it")]),
    "pi": ("Raspberry Pi 40-pin header (BCM numbers)", [
        ("Power", "3.3 V: pins 1, 17 · 5 V: pins 2, 4 · Ground: pins 6, 9, 14, 20, 25, 30, 34, 39"),
        ("I2C", "SDA = GPIO 2 (pin 3), SCL = GPIO 3 (pin 5)"),
        ("SPI0", "MOSI = GPIO 10 (pin 19), MISO = GPIO 9 (pin 21), SCLK = GPIO 11 (pin 23), CE0 = GPIO 8 (pin 24), CE1 = GPIO 7 (pin 26)"),
        ("UART", "TX = GPIO 14 (pin 8), RX = GPIO 15 (pin 10)"),
        ("Hardware PWM", "GPIO 12 (pin 32), 13 (pin 33), 18 (pin 12), 19 (pin 35)"),
        ("Logic level", "3.3 V only: 5 V on a GPIO pin can damage the Pi")]),
}
PI_PINS = {2: 3, 3: 5, 4: 7, 17: 11, 27: 13, 22: 15, 10: 19, 9: 21, 11: 23, 5: 29, 6: 31, 13: 33, 19: 35, 26: 37, 14: 8, 15: 10, 18: 12, 23: 16,
           24: 18, 25: 22, 8: 24, 7: 26, 12: 32, 16: 36, 20: 38, 21: 40}


def pinout(q):
    low = q.lower()
    if not re.search(r"\bpin(?:s|out|-out)?\b|\bgpio\b", low):
        return None
    if re.search(r"\b(?:write|make|code|sketch|program|create|build)\b", low) and not re.search(r"\bpinout\b|\bwhich\s+pins?\b|\bwhat\s+pins?\b", low):
        return None                                   # ("write a sketch that blinks pin 13" wants code, not the pinout table)
    board = "esp32" if "esp32" in low else "uno" if re.search(r"\b(?:arduino|uno|nano)\b", low) else "pi" if re.search(r"\b(?:raspberry|pi\b|pi5|pi 5)", low) else None
    if not board:
        return None
    name, rows = PINOUT[board]
    m = re.search(r"\bgpio\s*(\d{1,2})\b|\bpin\s*(\d{1,2})\b", low)
    if board == "pi" and m and m.group(1):
        g = int(m.group(1))
        if g in PI_PINS:
            extra = [r for k, r in rows if re.search(r"\bGPIO %d\b" % g, r)]
            return {"kind": "pinout", "text": "GPIO %d (BCM) is physical pin %d on the Raspberry Pi header%s" % (g, PI_PINS[g], (" (" + extra[0] + ")") if extra else ""),
                    "steps": ["Pin 1 is the square pad, nearest the SD card end; odd pins are on the inside row"]}
    if board == "esp32" and m:
        g = int(m.group(1) or m.group(2))
        notes = [k for k, r in rows if re.search(r"(?:GPIO|\b)%d\b|\b%d\b" % (g, g), r) and k != "Logic level"]
        if g in (6, 7, 8, 9, 10, 11):
            notes = ["Don't use"]
        return {"kind": "pinout", "text": "ESP32 GPIO %d: %s" % (g, "; ".join(notes) if notes else "a general pin"), "steps": [dict(rows)["Logic level"]]}
    want = next((k for k, _ in rows if re.search(re.escape(k.split(" (")[0].split()[0].lower()), low)), None)
    lines = [(k, r) for k, r in rows if want is None or k == want]
    return {"kind": "pinout", "text": "📌 **%s**\n\n| | |\n|---|---|\n%s" % (name, "\n".join("| %s | %s |" % (k, r) for k, r in lines)), "steps": []}


# ---------------------------------------------------------------- 🔍 regex tester (feature 285)
def regex(q):
    m = re.search(r"\b(?:test|try|check)\s+(?:the\s+)?(?:regex|regular expression|pattern)\s+(.+?)\s+(?:on|against|with)\s+(.+)$", q, re.I | re.S)
    if not m:
        return None
    pat, text = m.group(1).strip().strip("`'\"/"), m.group(2).strip().strip("`'\"")
    if len(pat) > 200 or len(text) > 2000:
        return None
    code = ("import re,json,sys\np,t=json.loads(sys.stdin.read())\ntry:\n r=re.compile(p)\nexcept re.error as e:\n print(json.dumps({'error':str(e)}));sys.exit()\n"
            "ms=[{'match':m.group(0),'at':m.start(),'groups':list(m.groups())} for m in r.finditer(t)][:20]\n"
            "print(json.dumps({'full':bool(r.fullmatch(t)),'matches':ms}))")
    try:                                                    # (in its own process with a time limit: some patterns take forever)
        out = subprocess.run([sys.executable, "-I", "-c", code], input=json.dumps([pat, text]), capture_output=True, text=True, timeout=2)
        r = json.loads(out.stdout)
    except subprocess.TimeoutExpired:
        return {"kind": "regex", "text": "⚠️ That pattern took over 2 seconds on this text, so it was stopped. It probably has nested repeats like (a+)+.", "steps": []}
    except Exception:
        return None
    if "error" in r:
        return {"kind": "regex", "text": "⚠️ That isn't a valid pattern: %s" % r["error"], "steps": []}
    if not r["matches"]:
        return {"kind": "regex", "text": "No match: `%s` doesn't match anything in that text." % pat, "steps": []}
    lines = ["- `%s` at position %d%s" % (x["match"], x["at"], (" (groups: %s)" % ", ".join(repr(g) for g in x["groups"])) if x["groups"] else "") for x in r["matches"]]
    return {"kind": "regex", "text": "🔍 `%s` found %d match%s%s:\n%s" % (pat, len(r["matches"]), "" if len(r["matches"]) == 1 else "es",
                                                                         " (and it matches the whole text)" if r["full"] else "", "\n".join(lines)), "steps": []}


# ---------------------------------------------------------------- 🧾 JSON checker (feature 286)
def json_check(q):
    m = re.search(r"\b(?:is\s+this\s+valid\s+json|check\s+(?:this|my)\s+json|validate\s+(?:this|my)\s+json|json\s+check)\s*:?\s*(.+)$", q, re.I | re.S)
    if not m:
        return None
    raw = m.group(1).strip().strip("`")
    if raw.lower().startswith("json"):
        raw = raw[4:].strip()
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        hint = ""
        near = raw[max(0, e.pos - 1):e.pos + 1]
        if "'" in raw and '"' not in raw:
            hint = " JSON needs double quotes (\"), not single quotes."
        elif re.search(r",\s*[}\]]", raw):
            hint = " There's a comma just before a closing } or ], which JSON doesn't allow."
        elif re.search(r"[{,]\s*[A-Za-z_]\w*\s*:", raw):
            hint = " Names (keys) must be in double quotes, like {\"name\": 1}."
        return {"kind": "json", "text": "❌ Not valid JSON: %s (line %d, column %d, near `%s`).%s" % (e.msg, e.lineno, e.colno, near, hint), "steps": []}
    pretty = json.dumps(data, indent=2, ensure_ascii=False)
    return {"kind": "json", "text": "✅ Valid JSON (%s). Here it is tidied:\n```json\n%s\n```" % (type(data).__name__.replace("dict", "an object").replace("list", "a list"), pretty[:3000]),
            "steps": []}


# ---------------------------------------------------------------- 📚 citations (feature 289)
def cite(q, now=None):
    m = re.search(r"\bcit(?:e|ation)\b.*?\b(?:wikipedia\s+)?(?:article|page)?\s*(?:on|about|for)\s+(?:the\s+)?[\"“]?([^\"”]+?)[\"”]?\s+(?:in|as)\s+(mla|apa)\b", q, re.I) or \
        re.search(r"\b(mla|apa)\s+citation\s+(?:for|of)\s+(?:the\s+)?(?:wikipedia\s+)?(?:article\s+)?(?:on\s+)?[\"“]?([^\"”]+?)[\"”]?\s*[.?]?$", q, re.I)
    if not m:
        return None
    if m.group(1).lower() in ("mla", "apa"):
        style, title = m.group(1).upper(), m.group(2).strip()
    else:
        title, style = m.group(1).strip(), m.group(2).upper()
    title = title[:1].upper() + title[1:]                 # (Wikipedia titles: only the first letter is a capital)
    today = (now or datetime.datetime.now()).date()
    url = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
    if style == "MLA":
        text = "“%s.” *Wikipedia*, Wikimedia Foundation, %s. Accessed %d %s %d." % (title, url, today.day, today.strftime("%b."), today.year)
    else:
        text = "%s. (n.d.). In *Wikipedia*. Retrieved %s %d, %d, from %s" % (title, today.strftime("%B"), today.day, today.year, url)
    return {"kind": "cite", "text": "📚 %s citation:\n\n%s" % (style, text),
            "steps": ["It uses today as the date you looked at it. If your teacher wants the date the article was last edited, that's at the bottom of the Wikipedia page",
                      "Check the article title matches the page you used"]}


# ---------------------------------------------------------------- 🗓️ timeline maker (feature 292)
def timeline_from(text):
    """(year, event) pairs from text like 'Sputnik 1957, Apollo 11 1969' or sentences with years. Sorted, Python only."""
    items = []
    for part in re.split(r"[;\n]|,(?!\d{3})|\.\s", text):
        part = part.strip(" -•*")
        ym = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", part)
        if ym and len(part) > 4:
            ev = re.sub(r"\s*\(?\b%s\b\)?\s*" % ym.group(1), " ", part).strip(" :-–,.")
            ev = re.sub(r"^(?:in|on|by|during)\s+|\s+(?:in|on|by|during|at)$", "", ev, flags=re.I)
            if ev:
                items.append((int(ym.group(1)), ev[:1].upper() + ev[1:]))
    return sorted(set(items))


def timeline(q):
    m = re.search(r"\b(?:make|draw|create)\s+(?:a|me\s+a)\s+timeline\s*(?:of|for|from)?\s*:?\s*(.+)$", q, re.I | re.S)
    if not m:
        return None
    items = timeline_from(m.group(1))
    if len(items) < 2:
        return None
    lines = []
    for k, (y, ev) in enumerate(items):
        gap = (" *(+%d years)*" % (y - items[k - 1][0])) if k and y != items[k - 1][0] else ""
        lines.append("- **%d**: %s%s" % (y, ev, gap))
    return {"kind": "timeline", "text": "🗓️ Timeline (%d to %d, sorted by Python):\n%s" % (items[0][0], items[-1][0], "\n".join(lines)), "steps": []}



# ---------------------------------------------------------------- 🔳 QR codes (feature 276)
def qr(q):
    m = re.search(r"\b(?:make|create|generate|give\s+me)\s+(?:me\s+)?an?\s+qr\s*code\s+(?:for|of|to|with|that\s+(?:says|opens|goes\s+to))\s*:?\s*(.{1,800})$|"
                  r"^\s*qr\s*code\s*(?:for|of)?\s*:\s*(.{1,800})$", q.strip(), re.I | re.S)
    if not m:
        return None
    text = (m.group(1) or m.group(2)).strip().strip('"\'“”')
    if re.fullmatch(r"(?:this|it|that)", text, re.I):
        return None
    try:
        import segno
    except ImportError:
        return {"kind": "qr", "text": "🔳 I can't make QR codes yet: the Pi needs the `segno` package (`pip install segno`, or run setup-all.sh again).", "steps": []}
    code = segno.make(text, error="m", micro=False)      # (short text became a Micro QR, which crashed here, and phones can't scan those)
    buf = io.BytesIO()
    code.save(buf, kind="png", scale=8, border=3)
    what = "web address" if re.match(r"https?://|www\.", text, re.I) else "Wi-Fi login" if text.upper().startswith("WIFI:") else "text"
    return {"kind": "qr", "png": buf.getvalue(), "steps": [],
            "text": "🔳 QR code for this %s (version %d, %d×%d squares). Python made it with a QR library, so it scans exactly:\n\n`%s`" % (
                what, code.version, *code.symbol_size(border=0), text[:200] + ("…" if len(text) > 200 else ""))}


# ---------------------------------------------------------------- 🧪 run Python (features 261, 187)
def run_python(q):
    m = re.search(r"^\s*(?:/run\b|run\s+(?:this|my)\s+(?:python\s+)?code|what\s+does\s+this\s+(?:python\s+)?code\s+(?:print|output)|"
                  r"what(?:'s| is)\s+the\s+output\s+of\s+this(?:\s+python)?(?:\s+code)?)\s*:?\s*(.+)$", q, re.I | re.S)
    if not m:
        return None
    code = m.group(1).strip()
    fence = re.search(r"```(?:python|py)?\s*\n?(.*?)```", code, re.S)
    code = (fence.group(1) if fence else code).strip("\n")
    if not code.strip():
        return None
    import sandbox
    r = sandbox.run(code)
    if r["blocked"]:
        return {"kind": "runcode", "steps": [], "text": "🧪 " + r["error"] + " The sandbox only runs safe code (no files, network or system access)."}
    out = r["output"].rstrip() or "(it printed nothing)"
    text = "🧪 **I ran it** in the Pi's sandbox (%.2f s):\n```text\n%s\n```" % (r["seconds"], out)
    if not r["ok"]:
        text += "\n❌ **Error:** `%s`" % r["error"]
    return {"kind": "runcode", "text": text, "steps": []}


# ---------------------------------------------------------------- 🧹 code formatter (feature 284)
def format_code(q):
    m = re.search(r"^\s*(?:/format\b|format\s+(?:this|my)\s+(?:python\s+)?code|tidy\s+(?:up\s+)?(?:this|my)\s+(?:python\s+)?code)\s*:?\s*(.+)$", q, re.I | re.S)
    if not m:
        return None
    code = m.group(1)
    fence = re.search(r"```(?:python|py)?\s*\n?(.*?)```", code, re.S)
    code = (fence.group(1) if fence else code).strip("\n")
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return {"kind": "format", "steps": [], "text": "🧹 I can't format it: there's a syntax error on line %s (%s). Fix that first." % (e.lineno, e.msg)}
    comments = len(re.findall(r"(?m)^\s*#|\s#\s", code))
    try:
        import black
        out = black.format_str(code, mode=black.Mode(line_length=100))
        how = "with Black (the standard Python formatter)"
    except ImportError:
        if comments:
            return {"kind": "format", "steps": [], "text": "🧹 Your code has comments, and without the `black` package (`pip install black`) formatting "
                                                         "would lose them, so I left it alone. The code itself is valid Python."}
        out, how = ast.unparse(tree) + "\n", "by Python rebuilding it from its syntax tree"
    same = out.strip() == code.strip()
    return {"kind": "format", "steps": [], "text": ("🧹 It's already tidy." if same else "🧹 Formatted %s. It does exactly the same thing:" % how) +
            ("" if same else "\n```python\n%s```" % out)}


# ---------------------------------------------------------------- 📅 on this day (feature 306)
def on_this_day(q, now=None):
    m = re.search(r"\b(?:what\s+happened\s+on\s+this\s+day|on\s+this\s+day(?:\s+in\s+history)?|this\s+day\s+in\s+history|"
                  r"what\s+happened\s+(?:today|on\s+(\w+\s+\d{1,2}))\s+in\s+history)\b", q, re.I)
    if not m:
        return None
    import datetime as dt
    day = (now or dt.datetime.now())
    if m.group(1):
        for fmt in ("%B %d", "%b %d"):
            try:
                d = dt.datetime.strptime(m.group(1).title(), fmt)
                day = day.replace(month=d.month, day=d.day)
                break
            except ValueError:
                pass
    import json as _j
    import urllib.request as _u
    try:
        req = _u.Request("https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/%02d/%02d" % (day.month, day.day),
                         headers={"User-Agent": "PiSelfLearningAI/2.0 (a student's home project)"})
        with _u.urlopen(req, timeout=8) as r:
            events = _j.load(r).get("selected", [])
    except Exception:
        return {"kind": "onthisday", "steps": [], "text": "📅 I couldn't reach Wikipedia's \"on this day\" list just now. Try again in a minute."}
    events = sorted((e for e in events if e.get("year") and e.get("text")), key=lambda e: -e["year"])[:6]
    if not events:
        return None
    lines = "\n".join("- **%s:** %s" % (e["year"] if e["year"] > 0 else "%d BC" % -e["year"], e["text"].strip()) for e in events)
    return {"kind": "onthisday", "steps": [], "text": "📅 **On this day, %s %d** (from Wikipedia's \"selected anniversaries\"):\n\n%s" % (day.strftime("%B"), day.day, lines)}


# ---------------------------------------------------------------- ♟️ chess move checker (feature 245), with a real chess engine library
SAN = r"(?:O-O-O|O-O|0-0-0|0-0|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](?:=?[QRBN])?[+#]?)"
CHESS = re.compile(r"\bchess\b|\b(?:is|are)\s+(?:the\s+move\s+)?" + SAN + r"\s+(?:a\s+)?legal\b|\blegal\s+moves?\b.*\b(?:after|in)\b|\bcheck\s*mate\b|\bfen\b", re.I)


def chess_check(q):
    if not CHESS.search(q):
        return None
    try:
        import chess
    except ImportError:
        return None
    fen = re.search(r"([rnbqkpRNBQKP1-8]+(?:/[rnbqkpRNBQKP1-8]+){7})\s+([wb])(?:\s+([KQkq-]+))?(?:\s+([a-h][36]|-))?(?:\s+(\d+)\s+(\d+))?", q)
    try:
        board = chess.Board(" ".join(x for x in fen.groups() if x) if fen and fen.group(2) else chess.STARTING_FEN) if fen else chess.Board()
        if fen and len(fen.groups()) and not fen.group(3):
            board = chess.Board(fen.group(1) + " " + fen.group(2) + " - - 0 1")
    except ValueError as e:
        return {"kind": "chess", "steps": [], "text": "♟️ That position (FEN) isn't valid: %s." % e}
    text_part = q[fen.end():] if fen else q
    asked = re.search(r"\b(?:is|are)\s+(?:the\s+move\s+)?(" + SAN + r")\s+(?:a\s+)?legal", text_part)
    moves_text = re.sub(r"\b(?:is|are)\s+(?:the\s+move\s+)?" + SAN + r"\s+(?:a\s+)?legal.*$", "", text_part, flags=re.S)
    moves = [m for m in re.findall(r"(?<![\w/])" + SAN + r"(?![\w/])", re.sub(r"\d+\.(?:\.\.)?", " ", moves_text)) if not re.fullmatch(r"[a-h][1-8]", m) or True]
    moves = [m for m in moves if m.lower() not in ("a1",) or True]
    played, lines = [], []
    for i, m in enumerate(moves):
        try:
            mv = board.parse_san(m.replace("0", "O"))
        except ValueError:
            legal = sorted(board.san(x) for x in board.legal_moves)
            who = "White" if board.turn else "Black"
            return {"kind": "chess", "steps": [], "text": "♟️ **%s is not a legal move** for %s after %s. Legal moves there (%d): %s." % (
                m, who, " ".join(played) or "the start", len(legal), ", ".join(legal[:30]) + (" …" if len(legal) > 30 else ""))}
        played.append(board.san(mv))
        board.push(mv)
    if not played and not asked and not fen:
        return None
    out = []
    if played:
        out.append("✅ All %d move%s are legal: %s" % (len(played), "" if len(played) == 1 else "s", " ".join(played)))
    if asked:
        try:
            mv = board.parse_san(asked.group(1).replace("0", "O"))
            out.append("✅ **Yes, %s is legal** here." % board.san(mv))
        except ValueError:
            legal = sorted(board.san(x) for x in board.legal_moves)
            out.append("❌ **No, %s isn't legal** here. Legal moves (%d): %s." % (asked.group(1), len(legal), ", ".join(legal[:30]) + (" …" if len(legal) > 30 else "")))
    who = "White" if board.turn else "Black"
    state = ("**Checkmate!** %s wins." % ("Black" if board.turn else "White") if board.is_checkmate() else
             "**Stalemate** (a draw)." if board.is_stalemate() else
             "%s is **in check**." % who if board.is_check() else "%s to move." % who)
    out.append(state + " %d legal moves." % board.legal_moves.count() if not board.is_game_over() else state)
    pieces = {"P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔", "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚"}
    rows = []
    for r in range(7, -1, -1):
        rows.append("%d " % (r + 1) + " ".join(pieces.get(str(board.piece_at(chess.square(f, r)) or ""), "·") for f in range(8)))
    rows.append("  a b c d e f g h")
    out.append("```text\n%s\n```\nFEN: `%s`" % ("\n".join(rows), board.fen()))
    return {"kind": "chess", "steps": [], "text": "♟️ Checked by a chess rules library (python-chess), so it's exact.\n\n" + "\n\n".join(out)}


# ---------------------------------------------------------------- 📊 charts from your numbers (feature 358)
CHART = re.compile(r"^\s*(?:make|draw|create|plot|show)?\s*(?:me\s+)?(?:a\s+)?(bar|pie|line|column)\s*(?:chart|graph)\s*(?:of|for|showing|with)?\s*:?\s*(.+)$", re.I | re.S)


def chart(q):
    m = CHART.match(q)
    if not m:
        return None
    kind, body = m.group(1).lower(), m.group(2)
    title = None
    t = re.match(r"(.{3,60}?)\s*:\s*(.+)$", body, re.S)
    if t and len(re.findall(r"\d", t.group(1))) == 0:
        title, body = t.group(1).strip(), t.group(2)
    pairs = re.findall(r"([A-Za-z][\w '&/.-]{0,30}?|\d{4})\s*(?:[:=]|\bis\b|-)?\s*(-?\d[\d,]*(?:\.\d+)?)\s*(%?)(?=\s*(?:,|;|\band\b|\n|$))", body)
    data = [(lbl.strip(), float(v.replace(",", ""))) for lbl, v, _ in pairs if lbl.strip()]
    if len(data) < 2 or len(data) > 30:
        return None
    if kind == "pie" and any(v < 0 for _, v in data):
        return {"kind": "chart", "steps": [], "text": "📊 A pie chart can't have negative numbers. Try a bar chart."}
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=110)
    labels, vals = [d[0] for d in data], [d[1] for d in data]
    colors = ["#2563eb", "#16a34a", "#f59e0b", "#dc2626", "#7c3aed", "#0891b2", "#db2777", "#65a30d"]
    if kind == "pie":
        ax.pie(vals, labels=labels, autopct="%1.0f%%", colors=(colors * 4)[:len(vals)], startangle=90, wedgeprops={"edgecolor": "white"})
        ax.axis("equal")
    elif kind == "line":
        ax.plot(labels, vals, marker="o", color=colors[0], linewidth=2)
        ax.grid(alpha=.3)
    else:
        bars = ax.bar(labels, vals, color=colors[0])
        ax.bar_label(bars, labels=[("%g" % v) for v in vals], padding=2, fontsize=9)
        ax.grid(axis="y", alpha=.3)
    if kind != "pie":
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        if len(labels) > 6:
            plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    ax.set_title(title or "", fontsize=12)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    total = sum(vals)
    table = "| | Value |%s\n|---|---|%s\n" % (" Share |" if kind == "pie" else "", "---|" if kind == "pie" else "") + "\n".join(
        "| %s | %g |%s" % (l, v, " %.1f%% |" % (100 * v / total) if kind == "pie" and total else "") for l, v in data)
    return {"kind": "chart", "png": buf.getvalue(), "steps": [],
            "text": "📊 **%s chart%s** (%d numbers), drawn by Python exactly as you gave them:\n\n%s" % (kind.title(), (": " + title) if title else "", len(data), table)}


# ---------------------------------------------------------------- 📅 calendar files (.ics) (feature 548)
ICS = re.compile(r"\b(?:make|create|give\s+me)\s+(?:me\s+)?an?\s+(?:calendar|ics|\.ics)\s*(?:file|event|invite|entry)?\s+(?:for|of)\s+(.{3,120}?)\s+on\s+(.{3,40}?)"
                 r"(?:\s+(?:at|from)\s+(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?(?:\s*(?:-|to|until)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?)?)?"
                 r"(?:\s+(?:at|in)\s+(?!\d)(.{2,60}?))?\s*[.!?]?$", re.I)


def ics_file(q, now=None):
    m = ICS.search(q.strip())
    if not m:
        return None
    import tools
    today = (now or datetime.datetime.now()).date()
    day = tools._parse_date(m.group(2), today, future=True)
    if not day:
        return None
    what = m.group(1).strip().rstrip(",")
    what = re.sub(r"^(?:my|the|our)\s+", lambda x: x.group(0), what)

    def hour(h, ap):
        h = int(h)
        ap = (ap or "").lower().replace(".", "")
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        return h
    if m.group(3):
        start = datetime.datetime.combine(day, datetime.time(hour(m.group(3), m.group(5) or m.group(8)), int(m.group(4) or 0)))
        end = (datetime.datetime.combine(day, datetime.time(hour(m.group(6), m.group(8) or m.group(5)), int(m.group(7) or 0)))
               if m.group(6) else start + datetime.timedelta(hours=1))
        if end <= start:
            end = start + datetime.timedelta(hours=1)
        when = "DTSTART:%s\r\nDTEND:%s" % (start.strftime("%Y%m%dT%H%M%S"), end.strftime("%Y%m%dT%H%M%S"))
        said = "%s, %s to %s" % (start.strftime("%A %d %B %Y"), start.strftime("%I:%M %p").lstrip("0"), end.strftime("%I:%M %p").lstrip("0"))
    else:
        when = "DTSTART;VALUE=DATE:%s\r\nDTEND;VALUE=DATE:%s" % (day.strftime("%Y%m%d"), (day + datetime.timedelta(days=1)).strftime("%Y%m%d"))
        said = "%s (all day)" % day.strftime("%A %d %B %Y")
    where = (m.group(9) or "").strip()
    esc = lambda t: t.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    import uuid
    body = ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Pi AI//EN\r\nBEGIN:VEVENT\r\nUID:%s@pi-ai\r\nDTSTAMP:%s\r\n%s\r\nSUMMARY:%s\r\n%s"
            "BEGIN:VALARM\r\nTRIGGER:-PT30M\r\nACTION:DISPLAY\r\nDESCRIPTION:%s\r\nEND:VALARM\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n" % (
                uuid.uuid4(), datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ"), when, esc(what[:1].upper() + what[1:]),
                ("LOCATION:%s\r\n" % esc(where)) if where else "", esc(what)))
    name = re.sub(r"[^\w -]", "", what)[:40].strip() or "event"
    return {"kind": "ics", "steps": [], "file": (name + ".ics", body.encode()),
            "text": "📅 A calendar file for **%s**: %s%s, with a reminder 30 minutes before. Open the file below to add it to your calendar "
                    "(Google Calendar, Apple Calendar or Outlook)." % (what, said, (" at " + where) if where else "")}


# ---------------------------------------------------------------- 🔊 sound files (.wav): tones and beeps (feature 549)
TONE = re.compile(r"\b(?:make|create|generate)\s+(?:me\s+)?an?\s+(?:[\d.]+\s*(?:hz|hertz)\s+)?(beep|tone|sound|note|buzz|chime|metronome)\b", re.I)
NOTES = {"C": -9, "C#": -8, "Db": -8, "D": -7, "D#": -6, "Eb": -6, "E": -5, "F": -4, "F#": -3, "Gb": -3, "G": -2, "G#": -1, "Ab": -1, "A": 0, "A#": 1, "Bb": 1, "B": 2}


def tone(q):
    m = TONE.search(q)
    if not m:
        return None
    kind = m.group(1).lower()
    fq = re.search(r"(\d+(?:\.\d+)?)\s*(?:hz|hertz)\b", q, re.I)
    sec = re.search(r"(\d+(?:\.\d+)?)\s*(?:seconds?|secs?|s)\b", q, re.I)
    bp = re.search(r"(\d+)\s*(?:bpm|beats\s+(?:a|per)\s+minute)\b", q, re.I)
    nt = re.search(r"\bnote\s+(?:of\s+)?([A-G][#b]?\d?)\b|\b(?:an?|the)\s+([A-G][#b]?\d)\s+(?:note|tone)\b", q)
    if kind in ("note", "sound") and not (fq or nt):          # ("make a note that…" means remember it)
        return None
    import struct
    secs = min(30.0, float(sec.group(1)) if sec else (10 if kind == "metronome" else 1))
    freq = float(fq.group(1)) if fq else 0
    note = (nt.group(1) or nt.group(2)) if nt else None
    if note:
        nm, octv = re.match(r"([A-G][#b]?)(\d?)", note[:1].upper() + note[1:]).groups()
        freq = 440 * 2 ** ((NOTES[nm] + 12 * ((int(octv) if octv else 4) - 4)) / 12)
    freq = freq or (1000 if kind in ("beep", "metronome") else 440)
    if not 20 <= freq <= 20000:
        return {"kind": "tone", "steps": [], "text": "🔊 People can hear about 20 Hz to 20,000 Hz, so I'll only make tones in that range."}
    bpm = int(bp.group(1)) if bp else (100 if kind == "metronome" else 0)
    if bpm and not 20 <= bpm <= 300:
        return {"kind": "tone", "steps": [], "text": "🔊 A metronome from 20 to 300 beats a minute, please."}
    rate = 22050
    n = int(rate * secs)
    samples = []
    for i in range(n):
        t = i / rate
        if bpm:
            beat = 60 / bpm
            on = (t % beat) < 0.05
            a = 0.6 if on else 0
        else:
            a = 0.5 * min(1, t / 0.01, (secs - t) / 0.01)            # (a 10 ms fade at each end, so it doesn't click)
        samples.append(int(32767 * a * math.sin(2 * math.pi * freq * t)))
    data = struct.pack("<%dh" % n, *samples)
    hdr = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, rate, rate * 2, 2, 16) + b"data" + struct.pack("<I", len(data))
    what = ("a metronome at %d beats a minute" % bpm) if bpm else "a %g Hz %s%s" % (round(freq, 2), kind, (" (the note %s)" % note) if note else "")
    name, wav = re.sub(r"[^\w]+", "-", what).strip("-")[:40], hdr + data
    fmt = (re.search(r"\b(mp3|ogg)\b", q, re.I) or [None, None])[1]
    if fmt:                                                    # 🎵 MP3 or OGG (feature 580): the WAV converted by FFmpeg
        got = to_audio(wav, fmt.lower())
        if got:
            return {"kind": "tone", "steps": [], "file": ("%s.%s" % (name, fmt.lower()), got),
                    "text": "🔊 Python made %s, %g second%s long, and FFmpeg turned it into %s. Play it below." % (what, secs, "" if secs == 1 else "s", fmt.upper())}
    return {"kind": "tone", "steps": [], "file": ("%s.wav" % name, wav),
            "text": "🔊 Python made %s, %g second%s long, as a sound file (22,050 samples a second). Play it below." % (what, secs, "" if secs == 1 else "s")}


PRONOUNCE = re.compile(r"^\s*(?:how\s+(?:do\s+(?:you|i|we)|to|should\s+i)\s+(?:pronounce|say)|pronounce|pronunciation\s+of)\s+[\"'“]?([A-Za-zÀ-ÿ'-]{2,30})[\"'”]?\s*\??\s*$", re.I)


def syllables(word):
    """A simple, rule-based split into syllables (vowel groups, with a consonant going to the next syllable).
    English spelling has many exceptions, so it's marked as approximate."""
    w = word.lower()
    groups = []                                               # (start, end) of each vowel sound
    for m in re.finditer(r"[aeiouy]+", w):
        t, a = m.group(0), m.start()
        if t in ("ui", "io", "ia", "eo", "ua", "uo", "iu") and not (t == "ui" and a > 0 and w[a - 1] == "q"):
            groups += [(a, a + 1), (a + 1, a + 2)]            # usually two sounds: "Ar·du·i·no", "ra·di·o" (not "quiet"'s "qui")
        else:
            groups.append((a, m.end()))
    if w.endswith("e") and len(groups) > 1 and groups[-1] == (len(w) - 1, len(w)) and not re.search(r"[^aeiouy]le$", w):
        groups = groups[:-1]                                  # a silent e at the end ("make")
    if len(groups) <= 1:
        return [word]
    out, start = [], 0
    for (_, e1), (s2, _) in zip(groups, groups[1:]):
        between = s2 - e1
        cut = e1 + (between // 2 if between >= 2 else 0)
        out.append(word[start:cut])
        start = cut
    out.append(word[start:])
    out = [x for x in out if x]
    if len(out) >= 2 and re.search(r"[^aeiouy]le$", w) and len(out[-1]) == 2:   # "ta·ble", "pur·ple": the consonant goes with "le"
        out[-2], out[-1] = out[-2][:-1], out[-2][-1] + out[-1]
    return [x for x in out if x]


def pronounce(q):
    """🗣️ Feature 390: how to say a word: its syllables (approximate), its letters, and a 🔊 button that says it slowly."""
    m = PRONOUNCE.match(q)
    if not m:
        return None
    word = m.group(1)
    syl = syllables(word)
    return {"kind": "pronounce", "steps": [], "say": word,
            "text": "🗣️ **%s**\n\n- Syllables: **%s** (%d, split by Python's spelling rules, so it's approximate: English has lots of exceptions)\n"
                    "- Letters: %s\n\nPress **🐢 Say it slowly** to hear it, then 🔊 at normal speed." % (
                        word, "·".join(syl), len(syl), "-".join(word.upper()))}




def to_audio(wav, fmt):
    """WAV → MP3 or OGG with FFmpeg (installed on Raspberry Pi OS with: sudo apt install ffmpeg). None if it can't."""
    import shutil
    import subprocess
    if not shutil.which("ffmpeg") or fmt not in ("mp3", "ogg"):
        return None
    codec = ["-c:a", "libmp3lame", "-b:a", "128k", "-f", "mp3"] if fmt == "mp3" else ["-c:a", "libvorbis", "-q:a", "4", "-f", "ogg"]
    try:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "wav", "-i", "pipe:0"] + codec + ["pipe:1"],
                           input=wav, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 and len(r.stdout) > 200 else None


# ---------------------------------------------------------------- 🎬 short videos (MP4) made with FFmpeg (feature 579)
VIDEO = re.compile(r"\b(?:make|create|render)\s+(?:me\s+)?an?\s+(?:(\d{1,2})[\s-]*seconds?\s+)?(countdown|timer|bouncing[\s-]+ball|slideshow|slide\s*show|title)\s+"
                   r"(?:video|animation|mp4|clip)\b(.*)$", re.I | re.S)


def _frames_to_mp4(frames_dir, fps, seconds_each=None, total=None):
    import shutil
    import subprocess
    if not shutil.which("ffmpeg"):
        return None
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y"]
    args += (["-framerate", "1/%g" % seconds_each] if seconds_each else ["-framerate", str(fps)]) + ["-i", os.path.join(frames_dir, "f%04d.png")]
    enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-r", "30", "-movflags", "+faststart"] + (["-t", "%g" % total] if total else [])
    out = os.path.join(frames_dir, "out.mp4")
    for codec in (enc, ["-c:v", "mpeg4", "-q:v", "4", "-pix_fmt", "yuv420p", "-r", "30"] + (["-t", "%g" % total] if total else [])):   # (some FFmpeg builds have no libx264)
        try:
            r = subprocess.run(args + codec + [out], capture_output=True, timeout=180)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if r.returncode == 0 and os.path.exists(out):
            with open(out, "rb") as f:
                return f.read()
    return None


def _card(draw_fn, size=(1280, 720), bg="#0f172a"):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", size, bg)
    draw_fn(ImageDraw.Draw(im), im)
    return im


def _font(px):
    from PIL import ImageFont
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"):
        if os.path.exists(f):
            return ImageFont.truetype(f, px)
    return ImageFont.load_default()


def video(q):
    m = VIDEO.search(q)
    if not m:
        return None
    import tempfile
    secs, kind, rest = int(m.group(1) or 0), re.sub(r"[\s-]+", " ", m.group(2).lower()), (m.group(3) or "").strip(" :.")
    W, H = 1280, 720
    with tempfile.TemporaryDirectory() as d:
        n = 0
        def save(im):
            nonlocal n
            n += 1
            im.save(os.path.join(d, "f%04d.png" % n))
        if kind in ("countdown", "timer"):
            secs = max(3, min(secs or 10, 60))
            fps = 10
            for i in range(secs * fps, -1, -1):
                left = i / fps
                def drw(g, im, left=left):
                    t = str(int(math.ceil(left)))
                    frac = left / secs
                    g.arc([W / 2 - 230, H / 2 - 230, W / 2 + 230, H / 2 + 230], -90, -90 + 360 * frac, fill="#22d3ee", width=26)
                    f = _font(220)
                    bw = g.textlength(t, font=f)
                    g.text((W / 2 - bw / 2, H / 2 - 135), t, font=f, fill="#f8fafc")
                save(_card(drw))
            data, what = _frames_to_mp4(d, fps), "a %d-second countdown" % secs
        elif kind == "bouncing ball":
            secs = max(2, min(secs or 6, 20))
            fps = 30
            for i in range(secs * fps):
                t = i / fps
                y = H - 120 - abs(math.sin(t * math.pi * 1.2)) * 420              # (a bounce: |sin|, like a ball under gravity, roughly)
                x = 120 + (t / secs) * (W - 240)
                squash = 1 + 0.25 * max(0, 1 - abs(math.sin(t * math.pi * 1.2)) * 6)
                def drw(g, im, x=x, y=y, sq=squash):
                    g.rectangle([0, H - 60, W, H], fill="#1e293b")
                    g.ellipse([x - 60 * sq, y - 60 / sq, x + 60 * sq, y + 60 / sq], fill="#f97316")
                save(_card(drw))
            data, what = _frames_to_mp4(d, fps), "a %d-second bouncing ball animation" % secs
        else:                                                   # slideshow / title: each part between | or ; is a slide
            slides = [x.strip() for x in re.split(r"\s*[|;\n]\s*", re.sub(r"^(?:of|about|with|saying|that\s+says)\s+", "", rest, flags=re.I)) if x.strip()][:12]
            if not slides:
                return None
            each = max(2, min(secs or 3, 10)) if kind != "title" else max(2, min(secs or 4, 10))
            colors = ["#1d4ed8", "#7c3aed", "#0f766e", "#b45309", "#be123c", "#334155"]
            for k, text in enumerate(slides):
                def drw(g, im, text=text, k=k):
                    import textwrap
                    f = _font(76 if len(text) < 40 else 56)
                    lines = textwrap.wrap(text, 26 if len(text) < 40 else 34)[:5]
                    y = H / 2 - len(lines) * (f.size + 14) / 2
                    for line in lines:
                        bw = g.textlength(line, font=f)
                        g.text((W / 2 - bw / 2, y), line, font=f, fill="#ffffff")
                        y += f.size + 14
                    g.text((40, H - 60), "%d / %d" % (k + 1, len(slides)), font=_font(28), fill="#e2e8f0")
                save(_card(drw, bg=colors[k % len(colors)]))
            import shutil as _sh                                # (the last slide again, so FFmpeg shows it for its whole time)
            _sh.copy(os.path.join(d, "f%04d.png" % n), os.path.join(d, "f%04d.png" % (n + 1)))
            data, what = _frames_to_mp4(d, 1, seconds_each=each, total=each * len(slides)), "a slideshow of %d slide%s, %d seconds each" % (len(slides), "" if len(slides) == 1 else "s", each)
    if not data:
        return {"kind": "video", "steps": [], "text": "🎬 I couldn't make the video: FFmpeg isn't installed on the Pi (sudo apt install ffmpeg)."}
    return {"kind": "video", "steps": [], "file": ("%s.mp4" % re.sub(r"[^\w]+", "-", what).strip("-")[:40], data),
            "text": "🎬 Python drew %s, and FFmpeg made it into an MP4 video (1280 × 720). Play it below." % what}


HELPERS = [video, pronounce, ics_file, tone, chess_check, chart, run_python, format_code, qr, on_this_day, sudoku, servo, pinout, regex, json_check, cite, timeline, graph, counterexample, sigfigs, physics]
DIRECT = {"video", "pronounce", "ics", "tone", "chess", "chart", "runcode", "format", "qr", "onthisday", "sudoku", "pinout", "regex", "json", "cite", "timeline", "graph", "counterexample", "sigfigs", "physics", "servo"}
