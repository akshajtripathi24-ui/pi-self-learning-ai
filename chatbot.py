"""Part 2: the self-quizzing chatbot.

A small, ready-made AI language model runs on the Pi (with Ollama, or with llama.cpp on 32-bit Pi OS).
Over and over, it:
  1. TEACHER: writes its own math word problem about space or robots, plus the math that solves it,
  2. CHECKER: Python works out that math, so we know the true answer (bad questions are thrown away),
  3. STUDENT: the same AI answers the problem, without seeing the math,
  4. NOTEBOOK: wrong answers go into a notebook with the correct solution. Next time, it reads a few
     similar notebook examples before answering.
To find out honestly if the notebook helps, half the questions are answered WITH the notebook and half WITHOUT.

This doesn't change the AI's brain (training a real chatbot needs far more computer power than a Pi has).
It's like a student who keeps a notebook of solved problems and reads it before a test.
"""
import ast
import collections
import json
import contextlib
import math
import operator
import os
import random
import re
import threading
import time
import urllib.request
from fractions import Fraction
from collections import deque

import mathengine

TOPICS = ["a Mars rover", "astronauts on the space station", "a rocket launch", "satellites", "the Moon", "a robot arm",
          "solar panels", "a space telescope", "a robot car", "planets", "a drone", "a moon base", "a robot factory",
          "fuel for a spacecraft", "space food", "a weather station", "an ISS pass", "a Raspberry Pi"]

TEACHER_PROMPT = """Write one short math word problem for a 12-year-old about {topic}. Use small whole numbers.
Choose the numbers so the answer is a whole number.
Then write the math that solves it, using only numbers, + - * / and parentheses. Don't write the answer.
Use exactly this format, like this example:
PROBLEM: A robot picks 4 apples every minute. How many apples does it pick in 6 minutes?
MATH: 4 * 6

Now write a new one about {topic}.
PROBLEM: <the word problem>
MATH: <the math>"""

STUDENT_PROMPT = """{examples}Solve this math word problem. Think in one or two short steps, then finish with the line
ANSWER: <just the number>

PROBLEM: {problem}"""

ALGEBRA_PROMPT = """Write one short "solve for x" word problem for a high school student about {topic}.
Use small whole numbers, and choose them so x is a whole number.
Then write the equation that solves it, using x. Don't write the answer.
Use exactly this format, like this example:
PROBLEM: A robot arm lifts the same number of boxes every minute. After 3 minutes it has lifted 5 boxes fewer than 20. How many boxes does it lift each minute?
EQUATION: 3x + 5 = 20

Now write a new one about {topic}.
PROBLEM: <the word problem>
EQUATION: <the equation>"""

CALCULUS_PROMPT = """Write one short calculus question for a high school student about {topic}.
It asks for the derivative of a polynomial in x, with whole-number coefficients and powers up to 4.
Use exactly this format, like this example:
PROBLEM: A rover's distance in meters after x seconds is 3x^2 + 2x. What is the derivative of its distance?
FUNCTION: 3x^2 + 2x

Now write a new one about {topic}.
PROBLEM: <the question>
FUNCTION: <the polynomial>"""

CALCULUS_STUDENT = """{examples}Find the derivative this question asks for. Think in one or two short steps, then finish with the line
ANSWER: <just the derivative, like 6x + 2>

PROBLEM: {problem}"""

DECIMALS_PROMPT = """Write one short math word problem for a 12-year-old about {topic} that uses decimal numbers,
like money or measurements (for example 2.5 or 0.75). Then write the math that solves it, using only numbers,
+ - * / and parentheses. Don't write the answer.
Use exactly this format, like this example:
PROBLEM: A rover drives 2.5 meters every second. How far does it drive in 4 seconds?
MATH: 2.5 * 4

Now write a new one about {topic}.
PROBLEM: <the word problem>
MATH: <the math>"""

# ---------------------------------------------------------------- spelling practice (it trains the Chat tab's spelling fixer)
SPELL_TEACHER = """Write one short question a curious student might type to a chatbot about {topic}.
Use 6 to 14 words and end it with a question mark. Reply with only the question."""

# the SAME instructions the Chat tab uses to fix your messages, so practicing this really practices that
FIX_PROMPT = """{examples}Fix the spelling and grammar mistakes in the text. Keep the same meaning and the same questions.
Don't answer the questions. Reply with only the fixed text.

Text: wat is the bigest planet in are solar sistem
Fixed: What is the biggest planet in our solar system?

Text: how do rokets get to space and how fast do they go
Fixed: How do rockets get to space, and how fast do they go?

Text: {text}
Fixed:"""

NEAR_KEYS = {}                                   # the keys next to each key, for "fat finger" typos
for _row in ("qwertyuiop", "asdfghjkl", "zxcvbnm"):
    for _i, _k in enumerate(_row):
        NEAR_KEYS[_k] = _row[max(0, _i - 1):_i] + _row[_i + 1:_i + 2]


def typo(word, r):
    """One typo, the kinds people really make: swapped letters, a missing letter, a doubled letter, or the key next door.
    The first letter stays, and so does anything after the word (like "?")."""
    m = re.match(r"([A-Za-z']+)(.*)$", word)
    letters, tail = list(m.group(1)), m.group(2)
    for _ in range(10):
        out, i = letters[:], r.randrange(1, len(letters) - 1)
        how = r.choice(("swap", "drop", "double", "near"))
        if how == "swap":
            out[i], out[i + 1] = out[i + 1], out[i]
        elif how == "drop":
            del out[i]
        elif how == "double":
            out.insert(i, out[i])
        elif out[i].lower() in NEAR_KEYS:
            out[i] = r.choice(NEAR_KEYS[out[i].lower()])
        if out != letters:
            return "".join(out) + tail
    return word


def add_typos(question, r):
    """Python messes up a correct question on purpose, so it knows exactly what the fixed version should be.
    Names (words with a capital letter in the middle of the sentence) are left alone, like in the Chat tab."""
    words = question.split(" ")
    can = [i for i, w in enumerate(words) if len(re.sub(r"[^A-Za-z]", "", w)) >= 4 and re.match(r"[A-Za-z']+\W*$", w)
           and (i == 0 or not w[0].isupper())]
    if not can:
        raise ValueError("no words long enough to add typos to")
    r.shuffle(can)
    for i in can[:max(2, len(can) // 3)]:
        words[i] = typo(words[i], r)
    out = " ".join(words)
    if r.random() < 0.7:
        out = out[0].lower() + out[1:]                # people often skip the capital letter...
    if r.random() < 0.6:
        out = out.rstrip("?")                         # ...and the question mark
    return out


def fixed_text(reply):
    """The fix the AI wrote: its first line, without "Fixed:" or quotes (the same cleanup the Chat tab does)."""
    line = (reply or "").strip().split("\n")[0].strip().strip('"').strip()
    return re.sub(r"^(fixed|text)\s*:\s*", "", line, flags=re.I)


def same_words(a, b):
    """Right if it has the same words in the same order (capitals and punctuation don't count)."""
    return re.findall(r"[a-z0-9']+", a.lower()) == re.findall(r"[a-z0-9']+", b.lower())


KINDS = ("arithmetic", "decimals", "algebra", "calculus", "spelling", "reasoning")    # the kinds of question it practices

# 🧠 reasoning practice (feature 258): word problems with several steps. Python writes them itself (so it always knows the
# right answer and the worked steps), the AI solves them step by step, and the ones it gets right are kept as worked
# examples that the Chat tab shows the AI for similar questions.
NAMES = ["Ana", "Leo", "Maya", "Sam", "Priya", "Omar", "Zoe", "Ken", "Lena", "Jai"]


def reasoning_problem(rng):
    """(problem, the worked steps, the answer)."""
    n, k = rng.choice(NAMES), rng.randrange(7)
    if k == 0:
        boxes, per, gave, packs, pack = rng.randint(2, 6), rng.choice([6, 8, 10, 12]), rng.randint(2, 9), rng.randint(2, 4), rng.choice([3, 5, 10])
        ans = boxes * per - gave + packs * pack
        return ("%s has %d boxes of %d pencils. %s gives away %d pencils, then buys %d packs of %d. How many pencils does %s have now?" % (n, boxes, per, n, gave, packs, pack, n),
                "%d × %d = %d; %d − %d = %d; %d × %d = %d; %d + %d = %d" % (boxes, per, boxes * per, boxes * per, gave, boxes * per - gave, packs, pack, packs * pack, boxes * per - gave, packs * pack, ans), ans)
    if k == 1:
        v1, t1, v2, t2 = rng.choice([20, 25, 30, 40]), rng.randint(5, 20), rng.choice([10, 15, 35]), rng.randint(4, 12)
        ans = v1 * t1 + v2 * t2
        return ("A robot drives at %d cm per second for %d seconds, then at %d cm per second for %d seconds. How far does it go in total, in cm?" % (v1, t1, v2, t2),
                "%d × %d = %d; %d × %d = %d; %d + %d = %d" % (v1, t1, v1 * t1, v2, t2, v2 * t2, v1 * t1, v2 * t2, ans), ans)
    if k == 2:
        m, gap, yrs = rng.randint(6, 14), rng.randint(2, 6), rng.randint(2, 5)
        total = 2 * m + gap + 2 * yrs
        return ("%s is %d years older than Mia. In %d years, their ages will add up to %d. How old is Mia now?" % (n, gap, yrs, total),
                "now the ages add up to %d − 2 × %d = %d; Mia + (Mia + %d) = %d, so 2 × Mia = %d, Mia = %d" % (total, yrs, total - 2 * yrs, gap, total - 2 * yrs, 2 * m, m), m)
    if k == 3:
        price, qty, bill = rng.choice([125, 150, 175, 225, 240]), rng.randint(2, 6), rng.choice([1000, 2000])
        while price * qty > bill:
            qty -= 1
        ans = (bill - price * qty) / 100
        return ("Pens cost $%.2f each. %s buys %d pens and pays with a $%d bill. How much change, in dollars, does %s get?" % (price / 100, n, qty, bill // 100, n),
                "%d × $%.2f = $%.2f; $%d − $%.2f = $%.2f" % (qty, price / 100, price * qty / 100, bill // 100, price * qty / 100, ans), ans)
    if k == 4:
        a, pages, mins, b, mins2 = rng.randint(2, 4), rng.choice([60, 90, 120]), rng.choice([3, 5, 6]), rng.randint(5, 8), rng.choice([2, 4, 10])
        per = pages / a / mins
        ans = per * b * mins2
        if ans != int(ans):
            return reasoning_problem(rng)
        return ("%d printers print %d pages in %d minutes. How many pages do %d printers print in %d minutes, at the same speed?" % (a, pages, mins, b, mins2),
                "one printer prints %d ÷ %d ÷ %d = %g pages a minute; %g × %d × %d = %d" % (pages, a, mins, per, per, b, mins2, ans), int(ans))
    if k == 5:
        scores = [rng.randint(60, 95) for _ in range(3)]
        want = rng.randint(75, 90)
        need = want * 4 - sum(scores)
        if not 0 <= need <= 100:
            return reasoning_problem(rng)
        return ("%s's first three test scores are %d, %d and %d. What score does %s need on the fourth test to have an average of %d?" % (n, *scores, n, want),
                "total needed = %d × 4 = %d; so far %d; %d − %d = %d" % (want, want * 4, sum(scores), want * 4, sum(scores), need), need)
    full, pct, off = rng.choice([40, 60, 80, 120]), rng.choice([10, 20, 25, 50]), rng.choice([5, 10])
    ans = full * (100 - pct) / 100 - off
    return ("A game costs $%d. It's on sale for %d%% off, and %s also has a $%d coupon used after the sale. How many dollars does %s pay?" % (full, pct, n, off, n),
            "%d%% of $%d = $%g; $%d − $%g = $%g; $%g − $%d = $%g" % (pct, full, full * pct / 100, full, full * pct / 100, full * (100 - pct) / 100, full * (100 - pct) / 100, off, ans),
            int(ans) if ans == int(ans) else ans)


REASON_STUDENT = """{examples}Solve this word problem. Work it out step by step, one short line per step, then finish with the line
ANSWER: <just the number>

PROBLEM: {problem}"""


OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def clean_math(expr):
    """Small models often write more than the math: the answer ("12 * 5 = 60"), units ("30 liters * 8"),
    or formatting ("**MATH:** `4 * 6`"). Keep just the math part."""
    expr = expr.split("=")[0]                                   # "12 * 5 = 60" -> "12 * 5"
    expr = expr.replace("×", "*").replace("÷", "/").replace("`", " ").replace(",", "")
    expr = re.sub(r"(?<=[\d)\s])[xX](?=[\s\d(])", "*", expr)    # "120 x 4" -> "120 * 4"
    expr = re.sub(r"[A-Za-z$€£:]+", " ", expr)                  # units and words: "30 liters" -> "30"
    expr = " ".join(expr.split()).strip(" *").rstrip(".").strip(" *")    # leftover "**" or a final period
    return re.sub(r"(?<![\d.])\.(?=\d)", "0.", expr)                       # ".5" -> "0.5"


def safe_math(expr, whole=True):
    """The checker: works out simple math like (3 + 4) * 12 safely. Anything else is refused.
    whole=True also refuses answers that aren't whole numbers (the practice problems need whole numbers)."""
    expr = clean_math(expr)
    if not expr or len(expr) > 80 or not re.fullmatch(r"[\d\s+\-*/().]+", expr):
        raise ValueError("not simple math")
    if not re.search(r"\d\s*[-+*/]\s*[\d(]", expr):           # "5 squared" would become just "5": refuse it
        raise ValueError("no + - * / in the math")
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        raise ValueError("the math has a mistake in it")

    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub):
            return -ev(n.operand)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if hasattr(ast, "Num") and isinstance(n, getattr(ast, "Num")):         # older Python
            return n.n
        raise ValueError("not simple math")
    try:
        value = ev(tree)
    except ZeroDivisionError:
        raise ValueError("it divides by zero")
    if abs(value) > 1e12 or (whole and (abs(value) > 1e7 or abs(value - round(value)) > 1e-9)):
        raise ValueError("the answer isn't a whole number")
    return int(round(value)) if abs(value - round(value)) < 1e-9 else round(value, 6)


def parse_teacher(text):
    text = text.replace("**", "").replace("__", "")              # drop bold formatting like **PROBLEM:**
    p = re.search(r"PROBLEM:\s*(.+?)\s*(?:\n|MATH:)", text, re.S | re.I)
    m = re.search(r"MATH:\s*([^\n]+)", text, re.I)
    if not p or not m:
        raise ValueError("didn't follow the format")
    problem = " ".join(p.group(1).split())
    if len(problem) < 20:
        raise ValueError("the problem is too short")
    return problem, clean_math(m.group(1)), safe_math(m.group(1))


NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
                "hundred": 100, "thousand": 1000, "twice": 2, "double": 2, "half": 2, "triple": 3, "dozen": 12, "pair": 2}
CONVERSIONS = {2, 7, 12, 24, 60, 100, 365, 1000, 3600}      # days in a week, minutes in an hour, cm in a meter...


def makes_sense(problem, math_text, kind="arithmetic"):
    """The strict checker (an experiment setting). The normal checker only checks that the math works out.
    This one also throws away questions that don't make sense, so they never get into the notebook."""
    if "?" not in problem:
        raise ValueError("there's no question in it")
    low = problem.lower().replace(",", "")
    have = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", low)}
    have |= {float(v) for w, v in NUMBER_WORDS.items() if re.search(r"\b%ss?\b" % w, low)}
    numbers = clean_math(math_text) if kind == "arithmetic" else re.sub(r"\^\d+", "", math_text)   # (powers don't count)
    for x in re.findall(r"\d+(?:\.\d+)?", numbers):
        if float(x) not in have and float(x) not in CONVERSIONS:
            raise ValueError("the math uses %s, which isn't in the question" % x)


def compare(with_, without):
    """Is the difference between with and without the notebook real, or could it be luck? This works out the
    exact chance of a gap at least this big if the notebook made no difference at all ("Fisher's exact test")."""
    (a, n1), (b, n2) = with_, without
    if min(n1, n2) < 30:
        return {"verdict": "needs more rounds", "luck": None}
    right, total = a + b, n1 + n2
    chance = lambda k: math.comb(n1, k) * math.comb(n2, right - k) / math.comb(total, right)
    this = chance(a)
    luck = sum(chance(k) for k in range(max(0, right - n2), min(n1, right) + 1) if chance(k) <= this * (1 + 1e-9))
    luck = round(min(luck, 1) * 100, 1)                              # % chance of a gap this big by luck alone
    if luck >= 5:
        return {"verdict": "no clear difference", "luck": luck}
    return {"verdict": "the notebook helped" if a / n1 > b / n2 else "the notebook made it worse", "luck": luck}


def parse_kind(text, kind, r=None):
    """The checker, for every kind of question. Returns (problem, math, true answer, what the checker worked out)."""
    if kind == "spelling":
        q = re.sub(r"^\s*(question|q)\s*:\s*", "", (text or "").strip().split("\n")[0], flags=re.I).strip().strip('"*').strip()
        if not q.endswith("?") or not 5 <= len(q.split()) <= 20:
            raise ValueError("it isn't one short question")
        if not re.fullmatch(r"[A-Za-z0-9 ,'?-]+", q):
            raise ValueError("it has symbols in it, so the typos wouldn't be fair")
        messy = add_typos(q, r or random.Random())
        return messy, q, q, "Python added typos to: %s" % q
    if kind == "arithmetic":
        problem, math_text, truth = parse_teacher(text)
        return problem, math_text, truth, "%s = %s" % (math_text, truth)
    if kind == "decimals":
        text = text.replace("**", "").replace("__", "")
        p = re.search(r"PROBLEM:\s*(.+?)\s*(?:\n|MATH:)", text, re.S | re.I)
        m = re.search(r"MATH:\s*([^\n]+)", text, re.I)
        if not p or not m:
            raise ValueError("didn't follow the format")
        problem, math_text = " ".join(p.group(1).split()), clean_math(m.group(1))
        if len(problem) < 20:
            raise ValueError("the problem is too short")
        if not re.search(r"\d\s*[-+*/]\s*[\d(]", math_text):
            raise ValueError("no + - * / in the math")
        try:
            value = mathengine.parse(math_text).value()           # exact, so 0.1 + 0.2 is exactly 0.3
        except mathengine.MathError as e:
            raise ValueError("the math can't be worked out (%s)" % e)
        shown = mathengine.fmt_number(value)
        if "/" in shown or ("." in shown and len(shown.split(".")[1]) > 3) or abs(value) > 10 ** 7:
            raise ValueError("the answer needs more than 3 decimal places")
        return problem, math_text, shown, "%s = %s" % (math_text, shown)
    text = text.replace("**", "").replace("__", "")
    label = "EQUATION" if kind == "algebra" else "FUNCTION"
    p = re.search(r"PROBLEM:\s*(.+?)\s*(?:\n|%s:)" % label, text, re.S | re.I)
    m = re.search(r"%s:\s*([^\n]+)" % label, text, re.I)
    if not p or not m:
        raise ValueError("didn't follow the format")
    problem = " ".join(p.group(1).split())
    if len(problem) < 20:
        raise ValueError("the problem is too short")
    expr = m.group(1).strip().strip("`$ .").replace("×", "*")
    if kind == "algebra":
        if "x" not in expr or expr.count("=") != 1:
            raise ValueError("the equation needs an x and one =")
        try:
            xs = mathengine.solve(expr)
        except mathengine.MathError as e:
            raise ValueError("the equation can't be solved (%s)" % e)
        if len(xs) != 1 or not isinstance(xs[0], Fraction) or xs[0].denominator != 1 or abs(xs[0]) > 10 ** 6:
            raise ValueError("x isn't one whole number")
        return problem, expr, int(xs[0]), "%s, so x = %d" % (expr, xs[0])
    expr = re.sub(r"^[a-z]\s*\(\s*x\s*\)\s*=", "", expr).strip()          # "f(x) = 3x^2" -> "3x^2"
    try:
        poly = mathengine.parse(expr)
    except mathengine.MathError as e:
        raise ValueError("the function can't be read (%s)" % e)
    if not 1 <= poly.degree() <= 5 or any(c.denominator != 1 for c in poly.t.values()):
        raise ValueError("it isn't a simple polynomial")
    return problem, str(poly), str(poly.derivative()), "d/dx (%s) = %s" % (poly, poly.derivative())


def check_answer(kind, reply, truth):
    """Mark the student's answer. Derivatives are compared as math, so 2x + 6x^2 counts the same as 6x^2 + 2x."""
    if kind == "spelling":
        fixed = fixed_text(reply)
        return fixed[:160] or None, bool(fixed) and same_words(fixed, truth)
    if kind in ("decimals", "reasoning"):
        answer = parse_answer(reply)
        return answer, answer is not None and abs(answer - float(truth)) < 1e-6
    if kind != "calculus":
        answer = parse_answer(reply)
        return answer, answer is not None and abs(answer - truth) < 1e-9
    m = re.search(r"ANSWER:\s*([^\n]+)", reply, re.I)
    text = (m.group(1) if m else reply.strip().split("\n")[-1]).strip().strip("`$ .")
    text = re.sub(r"^.*=", "", text).strip()                                 # "f'(x) = 6x + 2" -> "6x + 2"
    try:
        got = mathengine.parse(text)
    except mathengine.MathError:
        return text[:40] or None, False
    return str(got), got == mathengine.parse(truth)


def parse_answer(text):
    m = re.search(r"ANSWER:\s*\$?(-?[\d,]*\.?\d+)", text, re.I)
    nums = [m.group(1)] if m else re.findall(r"-?\d[\d,]*\.?\d*", text)
    if not nums:
        return None
    try:
        v = float(nums[-1].replace(",", ""))
        return int(v) if v == int(v) else v
    except ValueError:
        return None


def similar(problem, notebook, n=3):
    """The notebook pages most like this problem (the most words in common)."""
    words = set(re.findall(r"[a-z]+", problem.lower())) - {"the", "a", "an", "of", "and", "to", "in", "is", "each", "how", "many", "has"}
    scored = sorted(notebook, key=lambda e: -len(words & set(re.findall(r"[a-z]+", e["problem"].lower()))))
    return scored[:n]


# Qwen3.5 can "think out loud" before answering. That takes minutes on a Pi, so it's off unless you switch 🤔 Think on.
def tidy_roles(messages):
    """One system message, at the start: every instruction is merged into it. With --jinja (thinking mode), Qwen3.5's
    chat template refuses a system message anywhere else ("System message must be at the beginning"), so an answer that
    added notes half-way through came back empty."""
    sys_parts = [m["content"] for m in messages if m.get("role") == "system" and isinstance(m.get("content"), str)]
    rest = [m for m in messages if m.get("role") != "system"]
    return ([{"role": "system", "content": "\n\n".join(sys_parts)}] if sys_parts else []) + rest


NO_THINK = {"chat_template_kwargs": {"enable_thinking": False},
            "cache_prompt": True}    # ⚡ prompt caching (feature 681): llama.cpp reuses the part of the prompt it already read (the long system prompt)


class LLM:
    """Talks to the language model. Ollama (port 11434) or a llama.cpp server (port 8099).

    Two models (optional): the smart one on port 8099 (like the 4B) and a fast one on port 8098 (the 2B, set up with
    setup-two-models.sh). Background jobs and quick questions use the fast one; the chat picks the smart one for
    writing, explaining, code and files with `with llm.smart():`. Without a fast model, everything uses port 8099."""
    def __init__(self, cfg):
        self.cfg = cfg
        self.speed = None          # how fast it writes, in tokens per second (a token is a piece of a word)
        self.cache = None          # ⚡ the last request: prompt tokens reused from the cache, and read fresh
        self.speeds = collections.deque(maxlen=60)   # ⏱️ the last answers' speeds, for the speed chart
        self.model_name = None
        self.fast_name = None      # the fast model, if there's one on port 8098
        self.local = threading.local()
        self._fast_checked, self._fast_up = 0.0, False
        self.router = None

    def _try(self, url, body):
        try:
            self._post(url, body, timeout=300)
        except Exception:
            pass

    @staticmethod
    def _file_of(m):
        """A model's file name, like "qwen3.5-4b-q4_0" (in router mode the id is "smart", so the file comes from its settings)."""
        args = (m.get("status") or {}).get("args") or []
        path = args[args.index("--model") + 1] if "--model" in args else m["id"]
        path = os.path.realpath(path) if os.path.islink(path) else path
        return os.path.basename(path).replace(".gguf", "").replace("-instruct", "").replace("-q4_k_m", "")

    @staticmethod
    def _size_of(name):
        m = re.search(r"(\d+(?:\.\d+)?)b\b", name.lower())
        return float(m.group(1)) if m else 0.0

    def pick(self):
        """In router mode: the model to name in this request ("smart" or "fast"), and remember which answered."""
        r = getattr(self, "router", None)
        if not r:
            return {}
        key = r["smart"] if getattr(self.local, "smart", False) else r["fast"]
        self.local.used = r["names"][key]
        return {"model": key}

    def fast_ready(self):
        """Is the fast model (port 8098) running? Checked at most every 30 seconds."""
        if getattr(self, "backend", "ollama") != "llamacpp":
            return False
        if getattr(self, "router", None):
            return True
        if time.time() - self._fast_checked > 30:
            self._fast_checked = time.time()
            base = self.cfg.get("llamacpp_fast_url", "http://localhost:8098").rstrip("/")
            try:
                with urllib.request.urlopen(base + "/health", timeout=2) as r:
                    r.read()
                with urllib.request.urlopen(base + "/v1/models", timeout=2) as r:
                    mid = json.loads(r.read().decode())["data"][0]["id"]
                self.fast_name = os.path.basename(mid).replace(".gguf", "").replace("-instruct", "")
                self._fast_up = self.fast_name != self.model_name      # (the same model twice isn't a fast one)
            except Exception:
                self._fast_up = False
        return self._fast_up

    def _note_speed(self):
        if self.speed:
            self.speeds.append({"time": time.time(), "speed": self.speed, "model": self.used() if hasattr(self, "used") else None})

    @contextlib.contextmanager
    def smart(self, on=True):
        """Inside this, requests go to the smart model (port 8099). Outside, to the fast one if there is one."""
        old = getattr(self.local, "smart", False)
        self.local.smart = bool(on)
        try:
            yield
        finally:
            self.local.smart = old

    def url(self):
        if getattr(self, "router", None):                   # one port: the model is named in the request instead
            return self.cfg["llamacpp_url"].rstrip("/")
        if not getattr(self.local, "smart", False) and self.fast_ready():
            self.local.used = self.fast_name
            return self.cfg.get("llamacpp_fast_url", "http://localhost:8098").rstrip("/")
        self.local.used = self.model_name
        return self.cfg["llamacpp_url"].rstrip("/")

    def used(self):
        """The model that answered the last request on this thread."""
        return getattr(self.local, "used", None) or self.model_name

    def _post(self, url, body, timeout=300):
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())

    def check(self):
        """Is a model running? Returns (ok, message)."""
        try:
            with urllib.request.urlopen(self.cfg["ollama_url"].rstrip("/") + "/api/tags", timeout=3) as r:
                names = [m["name"] for m in json.loads(r.read().decode()).get("models", [])]
            if not any(n.split(":")[0] == self.cfg["model"].split(":")[0] and (":" not in self.cfg["model"] or n == self.cfg["model"]) for n in names):
                return False, "Ollama is running, but the model %s isn't downloaded. Run: ollama pull %s" % (self.cfg["model"], self.cfg["model"])
            self.backend = "ollama"
            self.model_name = self.cfg["model"]
            return True, "Ollama with %s" % self.cfg["model"]
        except Exception:
            pass
        try:
            with urllib.request.urlopen(self.cfg["llamacpp_url"].rstrip("/") + "/health", timeout=3) as r:
                r.read()
            self.backend = "llamacpp"
            try:                                     # which model file(s) the llama.cpp server is running
                with urllib.request.urlopen(self.cfg["llamacpp_url"].rstrip("/") + "/v1/models", timeout=3) as r:
                    data = json.loads(r.read().decode())["data"]
                self.router = None
                if len(data) >= 2 and all("status" in m for m in data):
                    # router mode: one port, several models, picked by name in each request (setup-two-models.sh)
                    named = {m["id"]: self._file_of(m) for m in data}
                    by_size = sorted(named, key=lambda k: self._size_of(named[k]))
                    smart = "smart" if "smart" in named else by_size[-1]
                    fast = "fast" if "fast" in named else by_size[0]
                    first = not getattr(self, "_warmed", False)
                    self.router = {"smart": smart, "fast": fast, "names": named}
                    self.model_name, self.fast_name = named[smart], named[fast]
                    if first:                            # load both now, so the first question doesn't wait for a model to load
                        self._warmed = True
                        url = self.cfg["llamacpp_url"].rstrip("/") + "/v1/chat/completions"
                        threading.Thread(target=lambda: [self._try(url, {"model": k, "messages": [{"role": "user", "content": "Hi"}],
                                                                         "max_tokens": 1, **NO_THINK}) for k in (fast, smart)],
                                         daemon=True).start()
                else:
                    self.model_name = self._file_of(data[0])
            except Exception:
                self.model_name = "llama.cpp model"
            return True, "llama.cpp server (%s)" % self.model_name
        except Exception:
            return False, "No language model found. Start Ollama or the llama.cpp server (see docs/03-chatbot.md)."

    def chat(self, messages, max_tokens=200, temperature=0.4, schema=None):
        """A whole conversation: [{"role": "system" / "user" / "assistant", "content": ...}, ...].
        schema: a JSON schema the answer must match (the model can only write matching JSON)."""
        if getattr(self, "backend", "ollama") == "ollama":
            r = self._post(self.cfg["ollama_url"].rstrip("/") + "/api/chat",
                           {"model": self.cfg["model"], "messages": messages, "stream": False,
                            "options": {"temperature": temperature, "num_predict": max_tokens}, **({"format": schema} if schema else {})})
            return r.get("message", {}).get("content", "")
        r = self._post(self.url() + "/v1/chat/completions",
                       {"messages": tidy_roles(messages), "max_tokens": max_tokens, "temperature": temperature, **NO_THINK, **self.pick(),
                        **({"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}} if schema else {})})
        if r.get("timings", {}).get("predicted_per_second"):
            self.speed = round(r["timings"]["predicted_per_second"], 1)
        tm = r.get("timings") or {}
        if tm.get("prompt_n") is not None:                    # ⚡ how much of the prompt came from the cache (shown on the About page)
            self.cache = {"reused": tm.get("cache_n", 0), "read": tm.get("prompt_n", 0), "ms": round(tm.get("prompt_ms", 0))}
            self._note_speed()
        return r["choices"][0]["message"]["content"]

    def chat_stream(self, messages, on_text, stop=None, max_tokens=220, temperature=0.4, think=False, on_think=None):
        """Like chat(), but hands over each piece of the answer as soon as the model writes it (for "live typing").
        If stop() becomes true, it hangs up, and the model stops writing. Returns True if it was stopped."""
        if getattr(self, "backend", "ollama") == "ollama":
            url = self.cfg["ollama_url"].rstrip("/") + "/api/chat"
            body = {"model": self.cfg["model"], "messages": messages, "stream": True,
                    "options": {"temperature": temperature, "num_predict": max_tokens}}
        else:
            url = self.url() + "/v1/chat/completions"
            body = {"messages": tidy_roles(messages), "max_tokens": max_tokens, "temperature": temperature, "stream": True,
                    "chat_template_kwargs": {"enable_thinking": bool(think)}, **self.pick()}
        req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        first, pieces = None, 0
        with urllib.request.urlopen(req, timeout=300) as r:
            for raw in r:                                       # one line at a time, as they arrive
                if stop and stop():
                    return True                                 # leaving here hangs up on the model
                line = raw.decode("utf-8", "ignore").strip()
                if line.startswith("data:"):
                    line = line[5:].strip()
                if not line or line == "[DONE]":
                    continue
                try:
                    j = json.loads(line)
                except ValueError:
                    continue
                if "choices" in j:                              # llama.cpp
                    delta = j["choices"][0].get("delta") or {}
                    piece = delta.get("content") or ""
                    if delta.get("reasoning_content") and on_think:   # 🤔 thinking mode: its reasoning, shown separately
                        on_think(delta["reasoning_content"])
                else:                                           # Ollama
                    piece = (j.get("message") or {}).get("content") or ""
                if piece:
                    pieces += 1
                    first = first or time.time()                # (time it from the first piece, after it read the prompt)
                    on_text(piece)
        if pieces > 3:
            self.speed = round((pieces - 1) / max(0.1, time.time() - first), 1)
            self._note_speed()
        return False

    def count_tokens(self, text):
        """How many tokens (pieces) the model splits this text into, or None if it can't tell (only llama.cpp can).
        Common words are 1 token (" planet"), but misspelled ones get chopped up (" big" + "est")."""
        if getattr(self, "backend", "ollama") != "llamacpp":
            return None
        try:
            return len(self._post(self.url() + "/tokenize", {"content": text, **self.pick()}, timeout=5)["tokens"])
        except Exception:
            return None

    def ask(self, prompt, max_tokens=160, temperature=0.7, stop=None):
        """One question, one answer. With stop (llama.cpp only), it streams the answer, so it can hang up as soon as
        stop() is true (then it raises Interrupted): that lets the Chat tab cut in line."""
        if stop and getattr(self, "backend", "ollama") == "llamacpp":
            if stop():
                raise Interrupted()
            pieces = []
            if self.chat_stream([{"role": "user", "content": prompt}], pieces.append, stop=stop,
                                max_tokens=max_tokens, temperature=temperature):
                raise Interrupted()
            return "".join(pieces)
        if getattr(self, "backend", "ollama") == "ollama":
            r = self._post(self.cfg["ollama_url"].rstrip("/") + "/api/generate",
                           {"model": self.cfg["model"], "prompt": prompt, "stream": False,
                            "options": {"temperature": temperature, "num_predict": max_tokens}})
            if r.get("eval_count") and r.get("eval_duration"):
                self.speed = round(r["eval_count"] / (r["eval_duration"] / 1e9), 1)
                self._note_speed()
            return r.get("response", "")
        r = self._post(self.url() + "/v1/chat/completions",       # (uses the model's chat format)
                       {"messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens, "temperature": temperature, **NO_THINK, **self.pick()})
        if r.get("timings", {}).get("predicted_per_second"):
            self.speed = round(r["timings"]["predicted_per_second"], 1)
        tm = r.get("timings") or {}
        if tm.get("prompt_n") is not None:                    # ⚡ how much of the prompt came from the cache (shown on the About page)
            self.cache = {"reused": tm.get("cache_n", 0), "read": tm.get("prompt_n", 0), "ms": round(tm.get("prompt_ms", 0))}
            self._note_speed()
        return r["choices"][0]["message"]["content"]


class Interrupted(Exception):
    """The Chat tab needed the model, so this practice question was dropped (it isn't counted anywhere)."""


DEFAULT_SETTINGS = {"pages": 3, "strict": False, "model": None, "topics": ["arithmetic"]}   # what each experiment changes


def pi_temperature():
    """The Pi's processor temperature in °C (None on a computer that doesn't say)."""
    try:
        with open("/sys/class/thermal/thermal_zone0/temp") as f:
            return round(int(f.read().strip()) / 1000, 1)
    except (OSError, ValueError):
        return None


class Chatbot:
    def __init__(self, data_dir, cfg):
        self.file = os.path.join(data_dir, "chatbot.json")
        self.cfg = cfg
        self.llm = LLM(cfg)
        self.lock = threading.Lock()
        self.running = False
        self.connection = (False, "Not checked yet")
        self.feed = deque(maxlen=30)
        self.stage, self.stage_since = None, 0      # what it's doing right now, for the web page
        self.hold_until = 0                         # the Chat tab pauses practice until this time
        self.hot = False                            # resting because the Pi is too hot (like the math AI)
        self.other = None                           # the self-training: they take turns with the model
        self.rng = random.Random()
        try:
            with open(self.file) as f:
                self.state = json.load(f)
            self.state.setdefault("settings", dict(DEFAULT_SETTINGS))
            self.state.setdefault("runs", [])
            self.state.setdefault("solved", [])
            self.state["settings"].setdefault("topics", ["arithmetic"])
        except (OSError, ValueError):
            self.state = {}
            self.reset()

    def _fresh(self, settings, runs, solved=None):
        return {"rounds": 0, "bad_questions": 0, "with": [0, 0], "without": [0, 0], "notebook": [], "history": [],
                "settings": settings, "runs": runs, "started": time.time(), "solved": solved or []}

    def _archive(self):
        """Save the experiment that's finishing into the list of past experiments."""
        st = self.state
        if st.get("rounds"):
            st["runs"].append({"settings": dict(st["settings"]), "rounds": st["rounds"], "bad_questions": st["bad_questions"],
                               "with": st["with"][:], "without": st["without"][:], "started": st.get("started"),
                               "ended": time.time()})

    def reset(self):
        """Clear the notebook and scores, but keep the settings and the past experiments."""
        with self.lock:
            self.state = self._fresh(self.state.get("settings", dict(DEFAULT_SETTINGS)), self.state.get("runs", []),
                                     self.state.get("solved", []))
            self.feed.clear()
            self._save()

    def new_experiment(self, pages, strict, model=None, topics=None):
        """Save the current experiment, then start a new one with an empty notebook and these settings."""
        with self.lock:
            self._archive()
            settings = dict(self.state["settings"], pages=pages, strict=strict)
            if model:
                settings["model"] = model
            if topics:
                settings["topics"] = topics
            self.state = self._fresh(settings, self.state["runs"], self.state.get("solved", []))
            self.feed.clear()
            self._save()

    def _save(self):
        tmp = self.file + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.state, f)
        os.replace(tmp, self.file)

    def practice_round(self):
        st = self.state
        topic = self.rng.choice(TOPICS)
        kind = self.rng.choice([k for k in st["settings"].get("topics", ["arithmetic"]) if k in KINDS] or ["arithmetic"])
        t0 = time.time()
        if kind == "reasoning":                     # 🧠 (Python writes these itself: no teacher needed)
            problem, math_text, truth = reasoning_problem(self.rng)
            worked = math_text
            return self._student_round(st, topic, kind, problem, math_text, truth, worked, t0)
        self.stage, self.stage_since = "teacher", time.time()
        prompt = {"arithmetic": TEACHER_PROMPT, "decimals": DECIMALS_PROMPT, "algebra": ALGEBRA_PROMPT, "calculus": CALCULUS_PROMPT,
                  "spelling": SPELL_TEACHER}[kind]
        chat_waiting = lambda: time.time() < self.hold_until             # the Chat tab needs the model: hang up
        teacher = self.llm.ask(prompt.format(topic=topic), max_tokens=170, temperature=0.9, stop=chat_waiting)   # 1. teacher
        try:
            problem, math_text, truth, worked = parse_kind(teacher, kind, self.rng)                         # 2. checker
            if st["settings"].get("strict") and kind != "spelling":
                makes_sense(problem, math_text, kind)
        except ValueError as e:
            with self.lock:
                st["bad_questions"] += 1
                self.feed.appendleft({"kind": "bad", "topic": topic, "type": kind, "why": str(e), "text": teacher.strip()[:300]})
            return
        return self._student_round(st, topic, kind, problem, math_text, truth, worked, t0)

    def _student_round(self, st, topic, kind, problem, math_text, truth, worked, t0):
        chat_waiting = lambda: time.time() < self.hold_until
        use_notebook = st["rounds"] % 2 == 0 and len(st["notebook"]) >= 3                                 # half with, half without
        examples = ""
        if use_notebook:
            pages = [e for e in st["notebook"] if e.get("kind", "arithmetic") == kind] or st["notebook"]
            picked = similar(problem, pages, st["settings"].get("pages", 3))
            if kind == "spelling":
                examples = "".join("Text: %s\nFixed: %s\n\n" % (e["problem"], e["answer"]) for e in picked)
            else:
                examples = "Here are some solved examples from your notebook:\n\n" + "\n\n".join(
                    "PROBLEM: %s\nMATH: %s\nANSWER: %s" % (e["problem"], e["math"], e["answer"]) for e in picked) + "\n\n"
        self.stage, self.stage_since = "student", time.time()
        if kind == "spelling":
            student = FIX_PROMPT.format(examples=examples, text=problem)
        elif kind == "reasoning":
            student = REASON_STUDENT.format(examples=examples, problem=problem)
        else:
            student = (CALCULUS_STUDENT if kind == "calculus" else STUDENT_PROMPT).format(examples=examples, problem=problem)
        reply = self.llm.ask(student, max_tokens=(320 if kind == "reasoning" else 200) if kind != "spelling" else len(problem) // 2 + 40, temperature=0.2,
                             stop=chat_waiting)                                                            # 3. student
        answer, ok = check_answer(kind, reply, truth)
        with self.lock:
            key = "with" if use_notebook else "without"
            if len(st["notebook"]) >= 3:            # (only count fair comparisons, once the notebook has pages)
                st[key][0] += ok
                st[key][1] += 1
            page = {"problem": problem, "math": math_text, "answer": truth, "kind": kind}
            if not ok:                                                                                     # 4. notebook
                st["notebook"].append(page)
                st["notebook"] = st["notebook"][-200:]
            else:                                   # checked twice (Python and the student agree): good for the Chat tab
                st["solved"] = (st.get("solved", []) + [page])[-300:]
            st["rounds"] += 1
            if st["rounds"] % 5 == 0:
                st["history"].append([st["rounds"], st["with"][:], st["without"][:]])
            self.feed.appendleft({"kind": "quiz", "topic": topic, "type": kind, "problem": problem, "math": math_text,
                                  "truth": truth, "check": worked, "answer": answer, "ok": ok, "notebook": use_notebook,
                                  "reply": reply.strip()[-400:], "seconds": round(time.time() - t0)})
            self._save()

    def run(self):
        while True:
            if not self.running or time.time() < self.hold_until or (self.other and self.other.stage):   # stopped, paused while you chat, or it's the self-training's turn
                time.sleep(1)
                continue
            temp = pi_temperature()
            if temp is not None:                    # rest if the Pi gets hot, until it's 8 °C cooler (like the math AI).
                self.hot = temp >= 78 or (self.hot and temp > 70)     # The Chat tab still answers you meanwhile.
            if self.hot:
                time.sleep(5)
                continue
            self.connection = self.llm.check()
            if not self.connection[0]:
                time.sleep(10)
                continue
            model = self.llm.model_name
            if model and self.state["settings"].get("model") != model:
                if self.state["settings"].get("model") is None:          # first time: just note which model this is
                    with self.lock:
                        self.state["settings"]["model"] = model
                        self._save()
                else:                                                    # you switched models: that's a new experiment
                    s = self.state["settings"]
                    self.new_experiment(s.get("pages", 3), s.get("strict", False), model, s.get("topics"))
            try:
                self.practice_round()
            except Interrupted:
                pass                                # you asked something in the Chat tab: this question is just dropped
            except Exception as e:
                self.stage = None
                why = "the model took more than 5 minutes to answer. Is the Pi busy with something else, like the Docking AI?" \
                    if "timed out" in str(e) else str(e)
                with self.lock:                     # (it goes in the feed, so it stays on the page)
                    self.feed.appendleft({"kind": "error", "why": why})
                self.connection = (False, "Error talking to the model: %s" % why)
                time.sleep(10)
            finally:
                self.stage = None
