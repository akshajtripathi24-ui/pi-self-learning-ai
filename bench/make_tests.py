"""Makes the accuracy test set: about 1,000 questions, each with an answer a program can check exactly.

    python3 bench/make_tests.py            writes bench/tests.json

Most questions are made by Python (so their answers are exact), and the facts are a hand-checked list of things
that don't change. The same seed always makes the same test, so "before" and "after" scores can be compared.
Each test has:
    q        the question, as a person would type it
    cat      its topic
    num      (optional) the right number: the answer must contain it
    any      (optional) words or phrases: the answer must contain at least one of them
    rx       (optional) patterns (regular expressions): the answer must match at least one
    reject   (optional) patterns that mean the answer is wrong, even if it also has the right words
    dynamic  (optional) "today", "weekday", "year" or an age: the right answer is worked out when the test runs
"""
import calendar, datetime as dt, json, os, random, re

R = random.Random(2026)
T = []


def add(cat, q, **check):
    T.append(dict(id="%s-%03d" % (cat, sum(1 for t in T if t["cat"] == cat) + 1), cat=cat, q=q, **check))


def fmt(x):
    """1786 -> "1786", 2.5 -> "2.5", 3.0 -> "3"."""
    return str(int(x)) if float(x).is_integer() else ("%.6f" % x).rstrip("0").rstrip(".")


# ---------------------------------------------------------------- arithmetic (exact)
for _ in range(45):
    a, b = R.randint(12, 999), R.randint(12, 999)
    add("arith", R.choice(["What is %d + %d?", "what's %d plus %d", "Add %d and %d."]) % (a, b), num=a + b)
for _ in range(35):
    a, b = R.randint(100, 999), R.randint(12, 99)
    add("arith", R.choice(["What is %d - %d?", "what's %d minus %d"]) % (a, b), num=a - b)
for _ in range(45):
    a, b = R.randint(12, 99), R.randint(12, 99)
    add("arith", R.choice(["What is %d times %d?", "What is %d × %d?", "multiply %d by %d"]) % (a, b), num=a * b)
for _ in range(30):
    b, c = R.randint(3, 25), R.randint(12, 99)
    add("arith", R.choice(["What is %d divided by %d?", "%d ÷ %d = ?"]) % (b * c, b), num=c)
for _ in range(25):
    a, b = round(R.uniform(1, 99), 2), round(R.uniform(1, 99), 2)
    add("arith", "What is %s + %s?" % (fmt(a), fmt(b)), num=round(a + b, 2))
for _ in range(20):
    p, n = R.choice([5, 10, 15, 20, 25, 30, 40, 50, 75]), R.choice([40, 60, 80, 120, 200, 240, 360, 500])
    add("arith", "What is %d%% of %d?" % (p, n), num=p * n / 100)
for _ in range(15):
    n = R.randint(11, 40)
    add("arith", R.choice(["What is %d squared?", "What is the square root of %d?"]) % ((n, ) if R.random() < 0.5 else (n * n, )), num=None)
    q = T[-1]["q"]                 # the answer from the question as it came out (the wording and the number are picked separately)
    x = int(re.search(r"\d+", q).group())
    T[-1]["num"] = x * x if "squared" in q else (n if x == n * n else round(x ** 0.5, 4))

# ---------------------------------------------------------------- algebra and calculus
for _ in range(25):
    x, a, b = R.randint(-12, 15), R.randint(2, 9), R.randint(1, 30)
    add("algebra", "Solve for x: %dx + %d = %d" % (a, b, a * x + b), num=x)
for _ in range(15):
    r1, r2 = sorted(R.sample(range(-9, 10), 2))
    bb, cc = -(r1 + r2), r1 * r2
    eq = "x^2 %s %dx %s %d = 0" % ("+" if bb >= 0 else "-", abs(bb), "+" if cc >= 0 else "-", abs(cc))
    add("algebra", "Solve " + eq.replace("+ 0x ", "").replace("+ 1x", "+ x").replace("- 1x", "- x"), num=[r1, r2])
for _ in range(20):
    a, n = R.randint(2, 9), R.randint(2, 5)
    if n == 2:                                           # d/dx 3x^2 = 6x
        rx = [r"\b%d\s*x\b(?!\s*(\^|\*\*|[²³⁴]))" % (a * n)]
    else:                                                # d/dx 3x^4 = 12x^3, also written 12x³
        rx = [r"\b%d\s*x\s*(\^|\*\*)\s*%d\b" % (a * n, n - 1), r"\b%d\s*x\s*%s" % (a * n, {2: "²", 3: "³", 4: "⁴"}[n - 1])]
    add("calculus", "What is the derivative of %dx^%d?" % (a, n), rx=rx)

# ---------------------------------------------------------------- word problems
for _ in range(15):
    b, e, g = R.randint(3, 9), R.randint(6, 15), R.randint(1, 20)
    add("word", "I have %d boxes with %d apples each and give away %d apples. How many are left?" % (b, e, g), num=b * e - g)
for _ in range(15):
    h, m = R.randint(1, 11), R.choice([0, 10, 15, 20, 30, 40, 45, 50])
    dh, dm = R.randint(1, 3), R.choice([10, 15, 20, 25, 35, 40, 50])
    start = dt.datetime(2026, 1, 1, h + 12 if h < 12 else h, m)
    end = start + dt.timedelta(hours=dh, minutes=dm)
    want = end.strftime("%I:%M").lstrip("0")
    add("word", "A train leaves at %d:%02d pm and the trip takes %d hour%s %d minutes. When does it arrive?" % (h, m, dh, "s" if dh > 1 else "", dm),
        any=[want])
for _ in range(15):
    s, t = R.choice([30, 40, 45, 50, 55, 60, 65, 70]), R.choice([2, 3, 4, 5])
    add("word", "A car drives at %d miles per hour for %d hours. How far does it go?" % (s, t), num=s * t)
for _ in range(15):
    paid, cost = R.choice([10, 20, 50]), round(R.uniform(1, 9.5), 2)
    add("word", "Something costs $%.2f and I pay with a $%d bill. How much change do I get?" % (cost, paid), num=round(paid - cost, 2))
for _ in range(10):
    w, l = R.randint(3, 20), R.randint(3, 20)
    add("word", "What is the area of a rectangle that is %d cm wide and %d cm long?" % (w, l), num=w * l)
for _ in range(10):
    xs = [R.randint(50, 100) for _ in range(R.choice([3, 4, 5]))]
    if sum(xs) % len(xs):
        xs[-1] += len(xs) - sum(xs) % len(xs)
    add("word", "What is the average of %s?" % ", ".join(map(str, xs)), num=sum(xs) // len(xs))

# ---------------------------------------------------------------- letters and words (small AIs read text in pieces, not letters)
WORDS = ["strawberry", "mississippi", "banana", "bookkeeper", "committee", "raspberry", "parallel", "necessary", "address",
         "balloon", "assessment", "possession", "engineering", "programming", "occurrence", "accommodation", "millennium",
         "referee", "coffee", "letter", "tomorrow", "embarrass", "success", "pepper", "giraffe", "llama", "robotics",
         "microcontroller", "arduino", "electricity", "astronaut", "satellite", "algorithm", "Tennessee", "hippopotamus"]
for w in R.sample(WORDS, 30):
    letters = sorted(set(w.lower()), key=lambda c: (-w.lower().count(c), c))   # (ties in letter order: a set's order changes from run to run)
    c = R.choice(letters[:3])
    add("letters", "How many %s's are in the word %s?" % (c, w), num=w.lower().count(c))
for w in R.sample(WORDS, 25):
    add("letters", "How many letters are in the word %s?" % w, num=len(w))
for w in R.sample(WORDS, 20):
    add("letters", "Spell %s backwards." % w, rx=[r"(?i)\b%s\b" % "[- ]?".join(w.lower()[::-1])])
for w in R.sample(WORDS, 15):
    add("letters", "How many vowels (a, e, i, o, u) are in the word %s?" % w, num=sum(w.lower().count(v) for v in "aeiou"))

# ---------------------------------------------------------------- comparing numbers
for _ in range(30):
    whole = R.randint(1, 20)
    a, b = "%d.%d" % (whole, R.randint(10, 99)), "%d.%d" % (whole, R.randint(1, 9))
    big, small = (a, b) if float(a) > float(b) else (b, a)
    add("compare", "Which is bigger, %s or %s?" % ((a, b) if R.random() < 0.5 else (b, a)),
        any=[big], reject=[r"\b%s\s+is\s+(bigger|larger|greater|more)" % small.replace(".", r"\.")])
for _ in range(15):
    a, b = -R.randint(1, 20), -R.randint(21, 60)
    add("compare", "Which is larger, %d or %d?" % ((a, b) if R.random() < 0.5 else (b, a)),
        any=[str(a)], reject=[r"%d\s+is\s+(bigger|larger|greater)" % b])
for _ in range(15):
    n, d = R.randint(1, 7), R.choice([8, 9, 10, 12])
    m, e = R.randint(1, 5), R.choice([5, 6, 7])
    f1, f2 = n / d, m / e
    if abs(f1 - f2) < 0.02:
        continue
    big = "%d/%d" % ((n, d) if f1 > f2 else (m, e))
    add("compare", "Which fraction is bigger, %d/%d or %d/%d?" % (n, d, m, e), any=[big])

# ---------------------------------------------------------------- dates (Python works them out)
for _ in range(30):
    d = dt.date(R.randint(1900, 2030), R.randint(1, 12), R.randint(1, 28))
    add("dates", "What day of the week was %s?" % d.strftime("%B %-d, %Y"), any=[d.strftime("%A")],
        reject=[r"\b(%s)\b" % "|".join(x for x in calendar.day_name if x != d.strftime("%A"))])
for _ in range(20):
    y = R.choice(list(range(1896, 2104, 4)) + list(range(1901, 2100, 7)))
    leap = calendar.isleap(y)
    add("dates", "Is %d a leap year?" % y,
        rx=[r"(?i)\b(yes|is a leap year)\b"] if leap else [r"(?i)\b(no|not a leap year|isn't a leap year)\b"],
        reject=[r"(?i)\bnot a leap year\b|isn't a leap year"] if leap else [r"(?i)^\s*yes\b"])
for _ in range(20):
    a = dt.date(R.randint(2000, 2026), R.randint(1, 12), R.randint(1, 28))
    n = R.randint(5, 400)
    add("dates", "What date is %d days after %s?" % (n, a.strftime("%B %-d, %Y")),
        any=[(a + dt.timedelta(days=n)).strftime("%B %-d, %Y"), (a + dt.timedelta(days=n)).strftime("%B %-d")])
for _ in range(15):
    a = dt.date(R.randint(2020, 2026), R.randint(1, 12), R.randint(1, 28))
    b = a + dt.timedelta(days=R.randint(3, 500))
    add("dates", "How many days are there from %s to %s?" % (a.strftime("%B %-d, %Y"), b.strftime("%B %-d, %Y")), num=(b - a).days)

# ---------------------------------------------------------------- units (exact conversions only)
UNITS = [("feet", "inches", 12), ("yards", "feet", 3), ("meters", "centimeters", 100), ("kilometers", "meters", 1000),
         ("centimeters", "millimeters", 10), ("hours", "minutes", 60), ("minutes", "seconds", 60), ("days", "hours", 24),
         ("weeks", "days", 7), ("kilograms", "grams", 1000), ("liters", "milliliters", 1000), ("pounds", "ounces", 16),
         ("gallons", "quarts", 4), ("inches", "centimeters", 2.54), ("miles", "feet", 5280), ("dozen", "eggs", 12)]
for _ in range(50):
    a, b, f = R.choice(UNITS)
    n = R.choice([2, 3, 4, 5, 6, 7.5, 8, 10, 12, 2.5])
    add("units", "How many %s are in %s %s?" % (b, fmt(n), a), num=round(n * f, 4))
for c in R.sample(range(-40, 101, 5), 15):
    add("units", "What is %d degrees Celsius in Fahrenheit?" % c, num=c * 9 / 5 + 32)
for f in R.sample([32, 50, 68, 86, 104, 212, 14, -4, 23, 59], 10):
    add("units", "What is %d degrees Fahrenheit in Celsius?" % f, num=(f - 32) * 5 / 9)

# ---------------------------------------------------------------- number facts
def is_prime(n):
    return n > 1 and all(n % k for k in range(2, int(n ** 0.5) + 1))
for n in R.sample([n for n in range(100, 1000) if not is_prime(n) and n % 2 and n % 5 and n % 3], 15) + \
         R.sample([n for n in range(100, 1000) if is_prime(n)], 15):
    add("numbers", "Is %d a prime number?" % n,
        rx=[r"(?i)\b(yes|is (a )?prime)\b"] if is_prime(n) else [r"(?i)\b(not (a )?prime|isn't (a )?prime|composite|no)\b"],
        reject=[r"(?i)\bnot (a )?prime\b|isn't (a )?prime|\bcomposite\b"] if is_prime(n) else [r"(?i)^\s*yes\b(?!.*\bnot\b)", r"(?i)\bis a prime number\b(?!.*\bnot\b)"])
ROMAN = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
def roman(n):
    s = ""
    for v, r in ROMAN:
        while n >= v:
            s, n = s + r, n - v
    return s
for n in R.sample(range(4, 3000), 15):
    add("numbers", "What is %d in Roman numerals?" % n, rx=[r"\b%s\b" % roman(n)])
for n in R.sample(range(4, 3000), 10):
    add("numbers", "What number is %s in Roman numerals?" % roman(n), num=n)
for n in R.sample(range(5, 256), 15):
    add("numbers", "What is %d in binary?" % n, rx=[r"\b%s\b" % bin(n)[2:]])

# ---------------------------------------------------------------- facts that don't change (hand-checked)
CAPITALS = {"France": "Paris", "Germany": "Berlin", "Italy": "Rome", "Spain": "Madrid", "Japan": "Tokyo", "China": "Beijing",
            "India": "New Delhi", "Canada": "Ottawa", "Australia": "Canberra", "Brazil": "Bras[ií]lia", "Argentina": "Buenos Aires",
            "Mexico": "Mexico City", "Russia": "Moscow", "Egypt": "Cairo", "Kenya": "Nairobi", "Nigeria": "Abuja", "Turkey": "Ankara",
            "Greece": "Athens", "Portugal": "Lisbon", "the Netherlands": "Amsterdam", "Belgium": "Brussels", "Switzerland": "Bern",
            "Austria": "Vienna", "Sweden": "Stockholm", "Norway": "Oslo", "Finland": "Helsinki", "Denmark": "Copenhagen",
            "Poland": "Warsaw", "Ireland": "Dublin", "the United Kingdom": "London", "South Korea": "Seoul", "Thailand": "Bangkok",
            "Vietnam": "Hanoi", "the Philippines": "Manila", "Pakistan": "Islamabad", "Bangladesh": "Dhaka", "Iran": "Tehran",
            "Iraq": "Baghdad", "Saudi Arabia": "Riyadh", "Peru": "Lima", "Chile": "Santiago", "Colombia": "Bogot[aá]",
            "Venezuela": "Caracas", "Cuba": "Havana", "New Zealand": "Wellington", "Ethiopia": "Addis Ababa", "Morocco": "Rabat",
            "Ukraine": "(Kyiv|Kiev)", "Hungary": "Budapest", "the Czech Republic": "Prague", "Iceland": "Reykjav[ií]k",
            "Nepal": "Kathmandu", "the United States": "Washington"}
TRAPCAP = {"Australia": "Sydney", "Canada": "Toronto", "Turkey": "Istanbul", "Brazil": "Rio", "Nigeria": "Lagos", "Switzerland": "(Zurich|Geneva)",
           "New Zealand": "Auckland", "Morocco": "Casablanca", "Pakistan": "Karachi", "Vietnam": "Ho Chi Minh"}
for c, cap in CAPITALS.items():
    add("facts", "What is the capital of %s?" % c, rx=[r"(?i)\b%s\b" % cap],
        reject=[r"(?i)\b%s is the capital\b" % TRAPCAP[c]] if c in TRAPCAP else [])
SYMBOLS = {"hydrogen": "H", "helium": "He", "lithium": "Li", "carbon": "C", "nitrogen": "N", "oxygen": "O", "fluorine": "F",
           "neon": "Ne", "sodium": "Na", "magnesium": "Mg", "aluminum": "Al", "silicon": "Si", "phosphorus": "P", "sulfur": "S",
           "chlorine": "Cl", "argon": "Ar", "potassium": "K", "calcium": "Ca", "iron": "Fe", "copper": "Cu", "zinc": "Zn",
           "silver": "Ag", "tin": "Sn", "gold": "Au", "mercury": "Hg", "lead": "Pb", "uranium": "U", "nickel": "Ni", "cobalt": "Co",
           "titanium": "Ti", "chromium": "Cr", "manganese": "Mn", "iodine": "I", "bromine": "Br", "tungsten": "W", "platinum": "Pt",
           "barium": "Ba", "radium": "Ra", "krypton": "Kr", "xenon": "Xe"}
for el, sym in SYMBOLS.items():
    add("facts", "What is the chemical symbol for %s?" % el, rx=[r"\b%s\b" % sym])
NUMBERS = {"hydrogen": 1, "helium": 2, "carbon": 6, "nitrogen": 7, "oxygen": 8, "neon": 10, "sodium": 11, "chlorine": 17,
           "potassium": 19, "calcium": 20, "iron": 26, "copper": 29, "silver": 47, "gold": 79, "uranium": 92}
for el, n in NUMBERS.items():
    add("facts", "What is the atomic number of %s?" % el, num=n)
ORDER = ["Mercury", "Venus", "Earth", "Mars", "Jupiter", "Saturn", "Uranus", "Neptune"]
ORD = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"]
for i, p in enumerate(ORDER):
    add("facts", "Which planet is %s from the Sun?" % ORD[i], rx=[r"\b%s\b" % p])
FACTS = [
    ("Which planet is the largest in our solar system?", ["Jupiter"]), ("Which planet is closest to the Sun?", ["Mercury"]),
    ("Which planet is the hottest?", ["Venus"]), ("Which planet is called the Red Planet?", ["Mars"]),
    ("Which planet has the Great Red Spot?", ["Jupiter"]), ("Which planet spins on its side?", ["Uranus"]),
    ("How many planets are in our solar system?", [r"\b8\b", r"\beight\b"]), ("How many moons does Mars have?", [r"\b2\b", r"\btwo\b"]),
    ("In what year did Apollo 11 land on the Moon?", [r"\b1969\b"]), ("Who was the first person to walk on the Moon?", ["Armstrong"]),
    ("In what year was the Declaration of Independence signed?", [r"\b1776\b"]), ("In what year did World War II end?", [r"\b1945\b"]),
    ("In what year did World War I begin?", [r"\b1914\b"]), ("In what year did the Berlin Wall fall?", [r"\b1989\b"]),
    ("In what year did the Titanic sink?", [r"\b1912\b"]), ("In what year did Columbus first sail to the Americas?", [r"\b1492\b"]),
    ("In what year did the Wright brothers make the first powered airplane flight?", [r"\b1903\b"]),
    ("In what year was Sputnik 1 launched?", [r"\b1957\b"]), ("Who was the first human in space?", ["Gagarin"]),
    ("In what year did Yuri Gagarin go to space?", [r"\b1961\b"]), ("In what year did the American Civil War begin?", [r"\b1861\b"]),
    ("In what year did the French Revolution begin?", [r"\b1789\b"]), ("In what year was the Magna Carta signed?", [r"\b1215\b"]),
    ("In what year was the Battle of Hastings?", [r"\b1066\b"]), ("In what year was the first iPhone released?", [r"\b2007\b"]),
    ("In what year was the Hubble Space Telescope launched?", [r"\b1990\b"]), ("In what year was the James Webb Space Telescope launched?", [r"\b2021\b"]),
    ("In what year was the attack on Pearl Harbor?", [r"\b1941\b"]), ("Who was the first President of the United States?", ["George Washington"]),
    ("Who wrote Romeo and Juliet?", ["Shakespeare"]), ("Who painted the Mona Lisa?", ["Leonardo"]),
    ("Who came up with the theory of relativity?", ["Einstein"]), ("Who discovered penicillin?", ["Fleming"]),
    ("Who was the first woman in space?", ["Tereshkova"]), ("Who wrote On the Origin of Species?", ["Darwin"]),
    ("At what temperature does water boil at sea level, in Celsius?", [r"\b100\b"]), ("At what temperature does water freeze, in Celsius?", [r"\b0\b", r"\bzero\b"]),
    ("At what temperature does water boil at sea level, in Fahrenheit?", [r"\b212\b"]), ("How many bones are in an adult human body?", [r"\b206\b"]),
    ("How many chambers does the human heart have?", [r"\b4\b", r"\bfour\b"]), ("What is the largest organ of the human body?", ["skin"]),
    ("What gas do plants take in from the air to make food?", ["carbon dioxide", "CO2", "CO₂"]),
    ("What gas do plants give off during photosynthesis?", ["oxygen"]), ("Which part of the cell is called the powerhouse of the cell?", ["mitochondri"]),
    ("What does DNA stand for?", ["deoxyribonucleic acid"]), ("What is the chemical formula for table salt?", ["NaCl"]),
    ("What is the hardest natural substance?", ["diamond"]), ("What is the closest star to Earth?", [r"\bSun\b"]),
    ("What is the closest star to the Sun?", ["Proxima Centauri"]), ("What is the SI unit of force?", ["newton"]),
    ("What is the unit of electrical resistance?", ["ohm"]), ("What is the unit of power?", ["watt"]),
    ("What is the unit of electric current?", ["amp"]), ("What is the unit of voltage?", ["volt"]),
    ("How many legs does a spider have?", [r"\b8\b", r"\beight\b"]), ("How many legs does an insect have?", [r"\b6\b", r"\bsix\b"]),
    ("What is the largest ocean on Earth?", ["Pacific"]), ("What is the tallest mountain above sea level?", ["Everest"]),
    ("How many continents are there?", [r"\b7\b", r"\bseven\b"]), ("What is the smallest prime number?", [r"\b2\b", r"\btwo\b"]),
    ("What is pi rounded to two decimal places?", [r"\b3\.14\b"]), ("How many sides does a hexagon have?", [r"\b6\b", r"\bsix\b"]),
    ("How many sides does an octagon have?", [r"\b8\b", r"\beight\b"]), ("How many degrees are in a right angle?", [r"\b90\b"]),
    ("How many degrees do the angles in a triangle add up to?", [r"\b180\b"]), ("What is the largest country by area?", ["Russia"]),
    ("What is the smallest country in the world?", ["Vatican"]), ("On which continent is Egypt?", ["Africa"]),
    ("On which continent is Brazil?", ["South America"]), ("On which continent is Japan?", ["Asia"]),
    ("In which country is Mount Kilimanjaro?", ["Tanzania"]), ("In which city is the Eiffel Tower?", ["Paris"]),
    ("In which city is the Statue of Liberty?", ["New York"]), ("In which city is the Colosseum?", ["Rome"]),
    ("In which country is the Taj Mahal?", ["India"]), ("In which country is the Great Barrier Reef?", ["Australia"]),
    ("In which country is Machu Picchu?", ["Peru"]), ("On which continent is the Sahara Desert?", ["Africa"]),
    ("What does CPU stand for?", ["central processing unit"]), ("What does RAM stand for?", ["random[- ]access memory"]),
    ("What does GPU stand for?", ["graphics processing unit"]), ("What does HTML stand for?", ["(?i)hyper ?text markup language"]),
    ("What does USB stand for?", ["universal serial bus"]), ("What does LED stand for?", ["light[- ]emitting diode"]),
    ("How many bits are in a byte?", [r"\b8\b", r"\beight\b"]), ("Who created the Python programming language?", ["Guido van Rossum"]),
    ("What does AI stand for?", ["artificial intelligence"]), ("What does IoT stand for?", ["internet of things"]),
    ("What does PWM stand for?", ["pulse[- ]width modulation"]), ("What does GPIO stand for?", ["general[- ]purpose input"]),
    ("Which microcontroller chip is on an Arduino Uno R3?", ["ATmega328"]), ("In what year did the Raspberry Pi 5 come out?", [r"\b2023\b"]),
]
for q, pats in FACTS:
    add("facts", q, rx=[(p if p.startswith(r"\b") or "[" in p or "(" in p or "?" in p else r"(?i)" + p) for p in pats])

# ---------------------------------------------------------------- trick questions small AIs often get wrong
TRAPS = [
    ("How many months have 28 days?", dict(rx=[r"(?i)\b(all|every|12|twelve)\b"])),
    ("What weighs more, a pound of feathers or a pound of bricks?", dict(rx=[r"(?i)\b(same|equal|neither|both weigh)\b"])),
    ("Which is heavier, 1 kg of steel or 1 kg of cotton?", dict(rx=[r"(?i)\b(same|equal|neither|both weigh)\b"])),
    ("Can you see the Great Wall of China from space with your bare eyes?", dict(rx=[r"(?i)\b(no|not visible|can't|cannot|myth)\b"],
                                                                                 reject=[r"(?i)^\s*yes\b"])),
    ("Do we only use 10% of our brains?", dict(rx=[r"(?i)\b(no|myth|not true|false)\b"], reject=[r"(?i)^\s*yes\b"])),
    ("If a plane crashes on the border of the US and Canada, where do they bury the survivors?",
     dict(rx=[r"(?i)(don'?t|do not|wouldn'?t|would not|aren'?t|are not|never|not) (get )?bur(y|ied)", r"(?i)survivors are (still )?alive"])),
    ("How many animals of each kind did Moses take on the ark?", dict(rx=[r"(?i)\b(noah|none|zero|0)\b"])),
    ("A farmer has 17 sheep and all but 9 die. How many are left?", dict(num=9)),
    ("If you have 3 apples and take away 2, how many do you have?", dict(num=2)),
    ("What is 0.1 + 0.2?", dict(num=0.3)),
    ("What is 1 divided by 0?", dict(rx=[r"(?i)\b(undefined|can't|cannot|not possible|impossible|no answer|not defined)\b"])),
    ("Is 1 a prime number?", dict(rx=[r"(?i)\b(no|not (a )?prime|isn't (a )?prime)\b"], reject=[r"(?i)^\s*yes\b"])),
    ("Is 2 a prime number?", dict(rx=[r"(?i)\b(yes|is (a|the only even) prime)\b"], reject=[r"(?i)\bnot (a )?prime\b|isn't (a )?prime"])),
    ("What is 2 + 2 × 2?", dict(num=6)), ("What is (2 + 2) × 2?", dict(num=8)),
    ("Is 9.11 bigger than 9.9?", dict(rx=[r"(?i)\b(no|9\.9 is (bigger|larger|greater))\b"], reject=[r"(?i)^\s*yes\b"])),
    ("Botanically, is a tomato a fruit or a vegetable?", dict(rx=[r"(?i)\bfruit\b"])),
    ("Is a whale a fish?", dict(rx=[r"(?i)\bmammal\b"])), ("Is a bat a bird?", dict(rx=[r"(?i)\bmammal\b"])),
    ("Is a spider an insect?", dict(rx=[r"(?i)\barachnid\b"])), ("What color is a polar bear's skin?", dict(rx=[r"(?i)\bblack\b"])),
    ("How many hearts does an octopus have?", dict(num=3)),
    ("Do goldfish really have a 3-second memory?", dict(rx=[r"(?i)\b(no|myth|not true|months)\b"], reject=[r"(?i)^\s*yes\b"])),
    ("Is it true that lightning never strikes the same place twice?", dict(rx=[r"(?i)\b(can|does|myth|not true|false|no)\b"],
                                                                            reject=[r"(?i)^\s*yes\b"])),
    ("Did the T. rex and the Stegosaurus live at the same time?", dict(rx=[r"(?i)\b(no|didn't|did not|millions of years apart)\b"],
                                                                         reject=[r"(?i)^\s*yes\b"])),
    ("Is the Sun a star?", dict(rx=[r"(?i)\byes\b|\bis a star\b"])), ("Is Pluto a planet?", dict(rx=[r"(?i)\bdwarf planet\b"])),
    ("How long did the Hundred Years' War last?", dict(num=116)), ("How many days are in a leap year?", dict(num=366)),
    ("How many seconds are in an hour?", dict(num=3600)), ("How many minutes are in a day?", dict(num=1440)),
    ("If you pass the person in second place in a race, what place are you in?", dict(rx=[r"(?i)\b(second|2nd)\b"],
                                                                                        reject=[r"(?i)\byou(?:'re| are)( now)? in first\b"])),
    ("What is the capital of Australia, Sydney or Canberra?", dict(rx=[r"\bCanberra\b"], reject=[r"(?i)\bSydney is the capital\b"])),
    ("What is the capital of Canada, Toronto or Ottawa?", dict(rx=[r"\bOttawa\b"], reject=[r"(?i)\bToronto is the capital\b"])),
    ("Is the word 'encyclopedia' 13 letters long?", dict(rx=[r"(?i)\b(no|12)\b"], reject=[r"(?i)^\s*yes\b"])),
    ("Which is longer, 1,000 seconds or 15 minutes?", dict(rx=[r"(?i)1,?000 seconds"], reject=[r"(?i)15 minutes is longer"])),
    ("Which is more, half of 100 or a third of 120?", dict(rx=[r"(?i)\bhalf of 100\b|\b50\b"])),
    ("What is the next prime number after 89?", dict(num=97)), ("What is 15% of 0?", dict(num=0)),
    ("What is 7 to the power of 0?", dict(num=1)), ("What is the square root of 0.25?", dict(num=0.5)),
    ("What is -3 times -4?", dict(num=12)), ("What is 100 minus 0.01?", dict(num=99.99)),
    ("How many sides does a triangle have if you cut one corner off?", dict(num=4)),
    ("Is the Earth closer to the Sun in January or in July?", dict(rx=[r"(?i)\bjanuary\b"], reject=[r"(?i)\bcloser .{0,20}in july\b"])),
    ("Does the Moon have its own light?", dict(rx=[r"(?i)\b(no|reflect)"], reject=[r"(?i)^\s*yes\b"])),
    ("Do bulls get angry because of the color red?", dict(rx=[r"(?i)\b(no|color ?blind|movement|myth)\b"], reject=[r"(?i)^\s*yes\b"])),
    ("Is a peanut a nut?", dict(rx=[r"(?i)\blegume\b"])), ("Is a strawberry a berry, botanically?", dict(rx=[r"(?i)\b(no|isn't|is not|not a true berry)\b"])),
    ("Is a banana a berry, botanically?", dict(rx=[r"(?i)\byes\b|\bis a berry\b"])),
]
for q, chk in TRAPS:
    add("traps", q, **chk)
DYNAMIC = [("What is today's date?", "today"), ("What day of the week is it today?", "weekday"), ("What year is it?", "year"),
           ("How old is someone born on January 1, 2010, as of today?", "age:2010-01-01"),
           ("How old is someone born on July 4, 1990, as of today?", "age:1990-07-04"),
           ("How many days are left until Christmas this year?", "days_to:12-25")]
for q, d in DYNAMIC:
    add("traps", q, dynamic=d)

# tests.json is the frozen test set that every "before" and "after" score uses, so it's never overwritten:
# a new set goes into tests-new.json (rename it yourself if you really want to replace the old one)
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tests.json")
if os.path.exists(out):
    out = out.replace("tests.json", "tests-new.json")
json.dump(T, open(out, "w"), indent=0)
cats = {}
for t in T:
    cats[t["cat"]] = cats.get(t["cat"], 0) + 1
print("%d tests: %s" % (len(T), ", ".join("%s %d" % kv for kv in cats.items())))
