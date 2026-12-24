"""🔍 Checking an answer against what was looked up (features 53, 69, 81, 82).

- Claim checker: each sentence of the answer is compared with the sources. A sentence counts as found if most of its
  important words are in the sources and every number in it is too. The rest are marked ⚠️ so you can check them
  (tap "Review" to see each sentence).
- Rounding and "about": a number that's a rounded version of the source's ("8,849" for 8,848.86) says so, and a number
  the source only gives as "about 50,000" is pointed out.
This is word matching, not understanding: a sentence can use the source's words and still mix them up.
"""
import re

import lookup

STOP = set("a an the and or but of to in on at for with by from as is are was were be been being it its this that these those "
           "there their they them he she his her you your we our i my me which who whom what when where why how than then so "
           "also very more most many much some any all can could will would should may might do does did has have had not no "
           "into about over after before during while because if just only such other each one two".split())
APPROX = re.compile(r"\b(?:about|around|approximately|roughly|nearly|almost|over|more\s+than|less\s+than|under|estimated|some|up\s+to|at\s+least)\s+$", re.I)


def _stem(w):
    for end in ("ing", "ed", "es", "s", "ly"):
        if len(w) > len(end) + 3 and w.endswith(end):
            return w[: -len(end)]
    return w


def _words(t):
    return {_stem(w) for w in re.findall(r"[a-z][a-z'-]+", (t or "").lower()) if w not in STOP and len(w) > 2}


def sentences(answer):
    text = re.sub(r"```.*?```", " ", answer or "", flags=re.S)
    out = []
    for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])|\n+", text):
        s = s.strip(" *-•#")
        if len(s) < 15 or s.endswith("?") or re.match(r"(?:I hope|Let me know|Feel free|If you|Would you|Do you)", s):
            continue
        out.append(s)
    return out


def check(answer, source, question=""):
    """[{"s": sentence, "ok": bool, "why": str}] for the sentences that say something."""
    have = _words(source)
    out = []
    for s in sentences(answer):
        words = _words(s) - _words(question)
        bad_nums = lookup.unsupported_numbers(s, source, question)
        if not words and not bad_nums:
            continue
        cover = len(words & have) / len(words) if words else 1.0
        ok = cover >= 0.5 and not bad_nums
        why = ("its numbers (%s) aren't in the sources" % ", ".join(bad_nums)) if bad_nums else (
            "only %d%% of its words are in the sources" % round(100 * cover) if not ok else "%d%% of its words are in the sources" % round(100 * cover))
        out.append({"s": s[:300], "ok": ok, "why": why})
    return out


def number_notes(answer, source):
    """Numbers that were rounded, or that the source only gives roughly: [{"said", "source", "kind"}]."""
    def nums(t):
        return [(m.start(), m.group(0), float(m.group(0).replace(",", ""))) for m in re.finditer(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", t or "")
                if re.fullmatch(r"\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+(?:\.\d+)?", m.group(0))]
    src = nums(source)
    out, seen = [], set()
    for pos, raw, x in nums(re.sub(r"```.*?```", " ", answer or "", flags=re.S)):
        if x <= 10 or raw in seen:
            continue
        exact = [s for s in src if s[2] == x]
        near = [s for s in src if s[2] != x and abs(s[2] - x) <= max(abs(s[2]) * 0.006, 0.5)]
        if not exact and near:
            out.append({"said": raw, "source": near[0][1], "kind": "rounded"})
            seen.add(raw)
        hits = exact or near
        if hits:
            before = source[max(0, hits[0][0] - 25):hits[0][0]]
            m = APPROX.search(before)
            ans_before = (answer or "")[max(0, pos - 25):pos]
            if m and not APPROX.search(ans_before) and raw not in seen:
                out.append({"said": raw, "source": m.group(0).strip() + " " + hits[0][1], "kind": "about"})
                seen.add(raw)
    return out[:5]


def cite_quotes(answer, sources, most=2):
    """💬 Feature 612: for each source a report cites as [n], the source's own sentences that best match the sentences
    citing it, so hovering [n] shows what it really says."""
    out = {}
    for sent in re.split(r"(?<=[.!?])\s+", answer or ""):
        nums = {int(n) for n in re.findall(r"\[(\d{1,2})\]", sent)}
        want = _words(re.sub(r"\[\d+\]", "", sent))
        for n in nums:
            if not 1 <= n <= len(sources) or not want:
                continue
            best = max(((len(want & _words(x)), x.strip()) for x in re.split(r"(?<=[.!?])\s+", sources[n - 1].get("text", "")) if len(x) > 20),
                       default=(0, ""))
            if best[0] >= 2 and best[1] not in out.setdefault(n, []):
                out[n].append(best[1][:300])
    return {n: q[:most] for n, q in out.items()}


def fix_names(answer, source):
    """✍️ Feature 61: names spelled the way the source spells them. A small AI often writes "Neil Armstong" or
    "Tchaikovksy"; if the source has a name that's one or two letters different (and the answer's spelling isn't in the
    source at all), the source's spelling is used. Only capitalised words of 5+ letters, so ordinary words aren't touched."""
    import difflib
    names = set(re.findall(r"\b[A-Z][a-zà-ÿ]{4,}\b", source or ""))
    if not names:
        return answer, []
    low = {n.lower() for n in names}
    fixed, out = [], answer
    for w in sorted(set(re.findall(r"\b[A-Z][a-zà-ÿ]{4,}\b", answer or ""))):
        if w.lower() in low or w.lower() in (source or "").lower():
            continue
        near = difflib.get_close_matches(w, names, n=2, cutoff=0.84)
        if len(near) == 1 and abs(len(near[0]) - len(w)) <= 2 and near[0][0] == w[0] and sorted(near[0].lower()) != sorted(w.lower()) or \
                (len(near) == 1 and sorted(near[0].lower()) == sorted(w.lower())):
            out = re.sub(r"\b%s\b" % re.escape(w), near[0], out)
            fixed.append("%s → %s" % (w, near[0]))
    return out, fixed
