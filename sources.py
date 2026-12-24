"""📚 More free, open sources besides Wikipedia (features 56, 63, 77, 102, 297-300, 308-310, 319).

- Wikidata: exact numbers and dates (height, population, birth date…) for the thing a Wikipedia page is about.
  Used for the two-source check: a number in the answer is compared with Wikidata too, and if Wikipedia and Wikidata
  disagree, the answer says both and which one was changed more recently.
- Wiktionary: meanings and spellings of words, and checking translations ("chien" is French for "dog"?).
- Wikimedia Commons: free pictures, with the photographer's name and licence.
- Wikibooks and Wikiversity: how-to guides.
- Open Library: books (author, first published, pages).
- Simple English Wikipedia and Wikipedia in other languages: picked per chat.
All of these are free, need no account or key, and get only the words being looked up (never who's asking).
"""
import json
import re
import urllib.parse
import urllib.request

UA = "PiAI/2.0 (a student's Raspberry Pi project; https://github.com/akshajtripathi24-ui/pi-self-learning-ai)"


def _http_json(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def _http_bytes(url, timeout=10, most=3_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(most)


def site(lang="en", simple=False):
    """The Wikipedia to use: English, Simple English, or another language (feature 300, 319)."""
    code = "simple" if simple else (lang if re.fullmatch(r"[a-z]{2,3}", lang or "") else "en")
    return "https://%s.wikipedia.org/w/api.php" % code, "https://%s.wikipedia.org/wiki/" % code


LANGS = {"en": "English", "simple": "Simple English", "es": "Spanish", "fr": "French", "de": "German", "hi": "Hindi", "pt": "Portuguese",
         "it": "Italian", "ja": "Japanese", "zh": "Chinese", "ar": "Arabic", "ru": "Russian", "ko": "Korean", "nl": "Dutch"}

# ---------------------------------------------------------------- 🔎 search filters (feature 308): Wikipedia's own topic tags
FILTERS = {"science": "articletopic:stem", "history": "articletopic:history-and-society", "geography": "articletopic:geographical",
           "sports": "articletopic:sports", "art": "articletopic:culture"}

# ---------------------------------------------------------------- 🔢 Wikidata (features 56, 63, 297)
PROPS = {"P2044": ("elevation", "m"), "P2048": ("height", "m"), "P1082": ("population", ""), "P2046": ("area", "km²"),
         "P569": ("born", ""), "P570": ("died", ""), "P571": ("founded or made", ""), "P577": ("published or released", ""),
         "P2067": ("mass", "kg"), "P2043": ("length", "m"), "P2049": ("width", "m"), "P1088": ("hardness", ""),
         "P36": ("capital", ""), "P38": ("currency", ""), "P1098": ("speakers", ""), "P2386": ("diameter", "m"),
         "P2583": ("distance from Earth", ""), "P2147": ("rotation period", ""), "P2146": ("orbital period", ""), "P397": ("orbits", ""),
         "P1971": ("number of children", ""), "P2047": ("duration", ""), "P1120": ("number of deaths", ""), "P1128": ("employees", ""),
         "P61": ("discovered or invented by", ""), "P575": ("discovered", ""), "P50": ("author", ""), "P170": ("made by", "")}
UNITS = {"Q11573": "m", "Q828224": "km", "Q712226": "km²", "Q11570": "kg", "Q573": "days", "Q577": "years", "Q7727": "minutes",
         "Q11574": "seconds", "Q174728": "cm", "Q3710": "ft", "Q1811": "AU", "Q531": "light-years", "Q25343": "m²"}


def wikidata(title, wiki_api="https://en.wikipedia.org/w/api.php"):
    """{"id", "facts": {label: (value, unit, year or None)}, "modified"} for the thing a Wikipedia page is about, or None."""
    r = _http_json(wiki_api + "?" + urllib.parse.urlencode({"action": "query", "prop": "pageprops", "ppprop": "wikibase_item",
                                                             "titles": title, "redirects": 1, "format": "json", "formatversion": 2}))
    pages = (r.get("query") or {}).get("pages") or []
    qid = ((pages[0].get("pageprops") or {}).get("wikibase_item")) if pages else None
    if not qid:
        return None
    e = _http_json("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({"action": "wbgetentities", "ids": qid, "props": "claims|info",
                                                                                   "format": "json"}))
    ent = (e.get("entities") or {}).get(qid) or {}
    facts, need = {}, {}
    for pid, (label, unit) in PROPS.items():
        claims = [c for c in (ent.get("claims") or {}).get(pid, []) if c.get("rank") != "deprecated"]
        if not claims:
            continue
        best = next((c for c in claims if c.get("rank") == "preferred"), None) or claims[-1]   # (the newest value, like a city's latest population)
        dv = ((best.get("mainsnak") or {}).get("datavalue") or {})
        v, kind = dv.get("value"), dv.get("type")
        year = None
        for q in ((best.get("qualifiers") or {}).get("P585") or []):                            # "point in time" (when it was counted)
            t = (((q.get("datavalue") or {}).get("value")) or {}).get("time", "")
            year = t[1:5] if t else None
        if kind == "quantity":
            amount = float(v["amount"])
            u = UNITS.get(v.get("unit", "").rsplit("/", 1)[-1], unit)
            facts[label] = (int(amount) if amount.is_integer() else amount, u, year)
        elif kind == "time":
            t = v.get("time", "")
            prec = v.get("precision", 11)
            m = re.match(r"([+-]\d+)-(\d\d)-(\d\d)", t)
            if m:
                y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
                facts[label] = ("%d" % y if prec <= 9 or not mo else "%04d-%02d" % (y, mo) if prec == 10 or not d else "%04d-%02d-%02d" % (y, mo, d), "", None)
        elif kind == "wikibase-entityid":
            need[label] = v.get("id")
        elif kind == "string":
            facts[label] = (v, "", None)
    if need:                                                 # names for linked things ("capital": Q90 → Paris)
        lab = _http_json("https://www.wikidata.org/w/api.php?" + urllib.parse.urlencode({"action": "wbgetentities", "ids": "|".join(sorted(set(need.values()))),
                                                                                         "props": "labels", "languages": "en", "format": "json"}))
        for label, q in need.items():
            name = ((((lab.get("entities") or {}).get(q) or {}).get("labels") or {}).get("en") or {}).get("value")
            if name:
                facts[label] = (name, "", None)
    return {"id": qid, "facts": facts, "modified": (ent.get("modified") or "")[:10] or None}


def _nums(t):
    out = []
    for x in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", t or ""):
        try:
            out.append(float(x.replace(",", "")))
        except ValueError:
            pass
    return out


ASKS = {"elevation": r"\b(?:tall|high|height|elevation|above sea)\b", "height": r"\b(?:tall|high|height)\b", "population": r"\b(?:population|people live|how many people|inhabitants)\b",
        "area": r"\b(?:area|how big|square)\b", "born": r"\b(?:born|birth)\b", "died": r"\b(?:died|death|die)\b", "founded or made": r"\b(?:founded|built|made|created|started|established)\b",
        "published or released": r"\b(?:released|published|came out|launched)\b", "mass": r"\b(?:weigh|mass|heavy)\b", "length": r"\b(?:long|length)\b",
        "diameter": r"\b(?:diameter|wide|across)\b", "capital": r"\bcapital\b", "currency": r"\b(?:currency|money)\b", "speakers": r"\bspeak",
        "orbital period": r"\b(?:orbit|year)\b", "rotation period": r"\b(?:rotat|day)\b", "author": r"\b(?:wrote|author)\b", "discovered or invented by": r"\b(?:discovered|invented)\b"}


def two_source(question, answer, wd, wiki_updated=None):
    """✅ Feature 56 and ⚖️ 63: the fact the question asks about, checked in Wikidata too. Returns a note dict or None:
    {"kind": "agree" | "disagree" | "info", "label", "value", "said", "newer"}."""
    if not wd or not wd.get("facts"):
        return None
    for label, pat in ASKS.items():
        if label not in wd["facts"] or not re.search(pat, question, re.I):
            continue
        value, unit, year = wd["facts"][label]
        shown = ("{:,}".format(value) if isinstance(value, int) else str(value)) + ((" " + unit) if unit else "") + ((" (counted in %s)" % year) if year else "")
        if isinstance(value, (int, float)):
            said = _nums(answer)
            if not said:
                return {"kind": "info", "label": label, "value": shown}
            def same(n):                                      # exact (to 0.01%), or a rounded number ("about 8,800") within 1%
                if abs(n - value) <= max(abs(value) * 0.0001, 0.5):
                    return True
                return n == int(n) and int(n) % 100 == 0 and abs(n - value) <= abs(value) * 0.01
            if any(same(n) for n in said):
                return {"kind": "agree", "label": label, "value": shown}
            close = min(said, key=lambda n: abs(n - value))
            newer = None
            if wiki_updated and wd.get("modified"):
                newer = "Wikidata" if wd["modified"] > wiki_updated else "Wikipedia" if wiki_updated > wd["modified"] else None
            return {"kind": "disagree", "label": label, "value": shown, "said": "{:,}".format(int(close)) if close.is_integer() else str(close),
                    "newer": newer, "wd_date": wd.get("modified"), "wiki_date": wiki_updated}
        v = str(value)
        if re.match(r"^\d{4}", v):                                # a date: compare the year
            y = v[:4].lstrip("0")
            return {"kind": "agree" if y in answer else "disagree", "label": label, "value": v, "said": (re.findall(r"\b\d{3,4}\b", answer) or ["?"])[0]}
        return {"kind": "agree" if v.lower() in answer.lower() else "disagree", "label": label, "value": v, "said": None}
    return None


# ---------------------------------------------------------------- 📖 Wiktionary (features 77, 102, 298)
def _clean(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", html or "")).strip()


def define(word, lang="en"):
    """[{"pos", "meanings": [...]}] for a word in a language, from Wiktionary, or []."""
    w = word.strip().replace(" ", "_")
    data = _http_json("https://en.wiktionary.org/api/rest_v1/page/definition/%s" % urllib.parse.quote(w))
    out = []
    for entry in data.get(lang, [])[:4]:
        ms = [_clean(d.get("definition")) for d in entry.get("definitions", [])][:4]
        ms = [m for m in ms if m]
        if ms:
            out.append({"pos": entry.get("partOfSpeech", ""), "meanings": ms})
    return out


LANG_CODES = {"french": "fr", "spanish": "es", "german": "de", "italian": "it", "portuguese": "pt", "hindi": "hi", "japanese": "ja", "chinese": "zh",
              "russian": "ru", "dutch": "nl", "arabic": "ar", "korean": "ko", "latin": "la", "greek": "el", "swedish": "sv", "polish": "pl"}


def check_translation(word, meaning, language):
    """Is `word` really `meaning` in `language`? Wiktionary's entry for the word in that language must mention it.
    (True, the definitions) / (False, the definitions) / (None, []) when Wiktionary has no entry."""
    code = LANG_CODES.get(language.lower(), language.lower())
    defs = define(word, code)
    if not defs:
        return None, []
    text = " ".join(m for d in defs for m in d["meanings"]).lower()
    want = {w for w in re.findall(r"[a-z]+", meaning.lower()) if len(w) > 2 and w not in ("the", "and")} or {meaning.lower()}
    return any(re.search(r"\b%s" % re.escape(w), text) for w in want), defs


# ---------------------------------------------------------------- 🖼️ Wikimedia Commons (feature 309)
def commons(query, n=3):
    """Free pictures: [{"title", "thumb", "page", "artist", "license"}]."""
    r = _http_json("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({
        "action": "query", "generator": "search", "gsrsearch": "filetype:bitmap " + query, "gsrnamespace": 6, "gsrlimit": n * 2,
        "prop": "imageinfo", "iiprop": "url|extmetadata", "iiurlwidth": 640, "format": "json", "formatversion": 2}))
    out = []
    for p in sorted((r.get("query") or {}).get("pages") or [], key=lambda p: p.get("index", 99)):
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        lic = _clean((meta.get("LicenseShortName") or {}).get("value"))
        if not ii.get("thumburl") or not lic:
            continue
        out.append({"title": re.sub(r"^File:|\.\w+$", "", p.get("title", "")), "thumb": ii["thumburl"], "page": ii.get("descriptionurl"),
                    "artist": _clean((meta.get("Artist") or {}).get("value"))[:80] or "unknown", "license": lic})
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------- 🛠️ Wikibooks and Wikiversity (feature 299)
def howto(query):
    """A how-to page: {"site", "title", "url", "text"} from Wikibooks (or Wikiversity), or None."""
    for host in ("en.wikibooks.org", "en.wikiversity.org"):
        r = _http_json("https://%s/w/api.php?" % host + urllib.parse.urlencode({
            "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": 1, "prop": "extracts", "explaintext": 1,
            "exchars": 1800, "format": "json", "formatversion": 2}))
        pages = (r.get("query") or {}).get("pages") or []
        if pages and len(pages[0].get("extract", "")) > 200:
            t = pages[0]["title"]
            return {"site": "Wikibooks" if "wikibooks" in host else "Wikiversity", "title": t,
                    "url": "https://%s/wiki/%s" % (host, urllib.parse.quote(t.replace(" ", "_"))), "text": pages[0]["extract"]}
    return None


# ---------------------------------------------------------------- 📕 Open Library (feature 310)
def book(query):
    """{"title", "author", "year", "pages", "subjects", "url"} for the best-matching book, or None."""
    r = _http_json("https://openlibrary.org/search.json?" + urllib.parse.urlencode({"q": query, "limit": 3,
                                                                                    "fields": "title,author_name,first_publish_year,number_of_pages_median,subject,key,edition_count"}))
    docs = [d for d in r.get("docs", []) if d.get("title")]
    if not docs:
        return None
    d = max(docs[:3], key=lambda x: x.get("edition_count", 0))   # (the most-printed one: usually the famous book, not a study guide)
    return {"title": d["title"], "author": ", ".join(d.get("author_name", [])[:3]) or "unknown", "year": d.get("first_publish_year"),
            "pages": d.get("number_of_pages_median"), "subjects": d.get("subject", [])[:5], "editions": d.get("edition_count"),
            "url": "https://openlibrary.org" + d.get("key", "")}


# ---------------------------------------------------------------- 💱 currency (feature 264): the European Central Bank's rates, via Frankfurter
CURRENCIES = {"usd": "USD", "dollar": "USD", "dollars": "USD", "us dollars": "USD", "eur": "EUR", "euro": "EUR", "euros": "EUR", "gbp": "GBP",
              "pound": "GBP", "pounds": "GBP", "jpy": "JPY", "yen": "JPY", "inr": "INR", "rupee": "INR", "rupees": "INR", "cad": "CAD",
              "canadian dollars": "CAD", "aud": "AUD", "australian dollars": "AUD", "cny": "CNY", "yuan": "CNY", "chf": "CHF", "swiss francs": "CHF",
              "mxn": "MXN", "pesos": "MXN", "mexican pesos": "MXN", "krw": "KRW", "won": "KRW", "brl": "BRL", "reais": "BRL", "sek": "SEK", "nzd": "NZD",
              "sgd": "SGD", "hkd": "HKD", "zar": "ZAR", "rand": "ZAR", "try": "TRY", "lira": "TRY", "pln": "PLN", "zloty": "PLN"}
NAMES = {"USD": "US dollars", "EUR": "euros", "GBP": "British pounds", "JPY": "Japanese yen", "INR": "Indian rupees", "CAD": "Canadian dollars",
         "AUD": "Australian dollars", "CNY": "Chinese yuan", "CHF": "Swiss francs", "MXN": "Mexican pesos", "KRW": "South Korean won",
         "BRL": "Brazilian reais", "SEK": "Swedish kronor", "NZD": "New Zealand dollars", "SGD": "Singapore dollars", "HKD": "Hong Kong dollars",
         "ZAR": "South African rand", "TRY": "Turkish lira", "PLN": "Polish złoty"}
_CUR = "|".join(sorted((re.escape(k) for k in CURRENCIES), key=len, reverse=True))
DOLLAR_Q = re.compile(r"\$(\d[\d,]*(?:\.\d+)?)\s+(?:to|in|into)\s+(%s)\b" % _CUR, re.I)      # "$15 to pounds"
CURRENCY_Q = re.compile(r"\b(?:convert|change|exchange|how\s+much\s+is|what\s+is|what's)?\s*\$?(\d[\d,]*(?:\.\d+)?)\s*(%s)\s+(?:to|in|into)\s+(%s)\b" % (_CUR, _CUR), re.I)


def currency(amount, frm, to):
    """{"amount", "result", "rate", "date", "from", "to"} using the newest daily rate (Frankfurter: free, no key)."""
    r = _http_json("https://api.frankfurter.app/latest?" + urllib.parse.urlencode({"amount": amount, "from": frm, "to": to}))
    if to not in (r.get("rates") or {}):
        raise ValueError("no rate for %s → %s" % (frm, to))
    res = float(r["rates"][to])
    return {"amount": amount, "result": res, "rate": res / amount if amount else None, "date": r.get("date"), "from": frm, "to": to}


# ---------------------------------------------------------------- 🚀 space data (feature 311): NASA's picture of the day, and who is in space
def apod(key="DEMO_KEY"):
    """NASA's Astronomy Picture of the Day: {"title", "date", "text", "image", "credit", "media"}."""
    r = _http_json("https://api.nasa.gov/planetary/apod?" + urllib.parse.urlencode({"api_key": key, "thumbs": "true"}))
    return {"title": r.get("title"), "date": r.get("date"), "text": r.get("explanation", ""), "media": r.get("media_type"),
            "image": r.get("url") if r.get("media_type") == "image" else r.get("thumbnail_url"), "credit": (r.get("copyright") or "NASA").strip()}


def in_space():
    """Who's in space right now (Open Notify, the same service the Space Station Tracker uses)."""
    r = _http_json("http://api.open-notify.org/astros.json")
    people = [(p.get("name"), p.get("craft")) for p in r.get("people", [])]
    return {"number": r.get("number", len(people)), "people": people}


# ---------------------------------------------------------------- 🗺️ map pins (feature 293): OpenStreetMap, no Google
def geocode(place):
    """(lat, lon, full name) for a place, from OpenStreetMap's Nominatim (it asks for at most 1 search a second)."""
    r = _http_json("https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode({"q": place, "format": "jsonv2", "limit": 1}))
    if not r:
        return None
    return float(r[0]["lat"]), float(r[0]["lon"]), r[0].get("display_name", place)


def map_png(lat, lon, zoom=12, size=(640, 400), label=None):
    """A map picture: OpenStreetMap tiles stitched together by Python, with a pin and the credit OpenStreetMap asks for."""
    import io
    import math as m
    from PIL import Image, ImageDraw, ImageFont
    n = 2 ** zoom
    xt = (lon + 180) / 360 * n
    yt = (1 - m.log(m.tan(m.radians(lat)) + 1 / m.cos(m.radians(lat))) / m.pi) / 2 * n
    W, H = size
    left, top = xt * 256 - W / 2, yt * 256 - H / 2
    img = Image.new("RGB", (W, H), "#dfe6ee")
    for tx in range(int(left // 256), int((left + W) // 256) + 1):
        for ty in range(int(top // 256), int((top + H) // 256) + 1):
            if not 0 <= ty < n:
                continue
            try:
                tile = Image.open(io.BytesIO(_http_bytes("https://tile.openstreetmap.org/%d/%d/%d.png" % (zoom, tx % n, ty)))).convert("RGB")
            except Exception:
                continue
            img.paste(tile, (int(tx * 256 - left), int(ty * 256 - top)))
    d = ImageDraw.Draw(img)
    cx, cy = W // 2, H // 2
    d.ellipse([cx - 11, cy - 34, cx + 11, cy - 12], fill="#dc2626", outline="white", width=2)
    d.polygon([(cx - 8, cy - 18), (cx + 8, cy - 18), (cx, cy)], fill="#dc2626")
    d.ellipse([cx - 4, cy - 27, cx + 4, cy - 19], fill="white")
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    except OSError:
        font = ImageFont.load_default()
    credit = "© OpenStreetMap contributors"
    tw = d.textlength(credit, font=font)
    d.rectangle([W - tw - 10, H - 20, W, H], fill=(255, 255, 255))
    d.text((W - tw - 5, H - 17), credit, fill="#333", font=font)
    if label:
        lw = d.textlength(label[:40], font=font)
        d.rectangle([cx - lw / 2 - 6, cy + 4, cx + lw / 2 + 6, cy + 22], fill=(255, 255, 255))
        d.text((cx - lw / 2, cy + 6), label[:40], fill="#111", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()
