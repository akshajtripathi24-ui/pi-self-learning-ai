"""Research mode, like Claude's Research (feature 609): "research how honey bees make honey" becomes a short report
with numbered sources.

    1. Plan: several searches, one for each side of the question (what it is, how it works, history, effects, the future).
    2. Search and read: up to 6 Wikipedia articles, keeping the sentences that fit the question best.
    3. Write: the smart model writes a report with ## headings, and puts [1], [2]... after each fact, from those sources only.
    4. Check: every [number] must be a real source, and numbers in the report must be in the sources. Anything that fails
       is flagged under the report, not hidden.

Wikipedia only (the same as the rest of Pi AI). Slow on a Pi: a few minutes, so the chat shows each step as it happens.
"""
import re

import lookup

ASK = re.compile(r"^\s*(?:/research\b|(?:please\s+)?(?:do\s+(?:some\s+|a\s+)?|can\s+you\s+)?research\b|"
                 r"(?:write|make|give\s+me)\s+(?:a|an|me\s+a)\s+(?:research\s+)?report\s+(?:on|about)\b|deep\s*dive\s+(?:on|into)\b|"
                 r"investigate\b)", re.I)
ASPECTS = [("", "Overview"), ("how it works", "How it works"), ("history", "History"), ("effects impact", "Why it matters"),
           ("research future", "What's next")]
MOST_SOURCES = 6
EACH = 700                      # characters read from each source (more = a longer wait on a Pi)


def wanted(text):
    return bool(ASK.search(text or ""))


def topic_of(text):
    """ "research how honey bees make honey" -> "how honey bees make honey" """
    t = ASK.sub("", text or "", count=1).strip(" :?.!")
    t = re.sub(r"^(?:on|about|into|the\s+topic\s+of)\s+", "", t, flags=re.I)
    return t or text


def plan(topic):
    """The searches to run: the topic itself, then the topic with each aspect."""
    core = (lookup.search_words(topic) or topic)[:80]
    out, seen = [], set()
    for extra, label in ASPECTS:
        q = (core + " " + extra).strip()
        if q.lower() not in seen:
            seen.add(q.lower())
            out.append((q, label))
    return out


def gather(topic, on_step=None, timeout=8):
    """Runs the plan. Returns [{"n", "title", "url", "text"}] (numbered from 1). on_step(text) reports progress."""
    sources, seen = [], set()
    searches = plan(topic)
    for k, (q, label) in enumerate(searches, 1):
        if on_step:
            on_step("🔎 Search %d of %d: %s" % (k, len(searches), q))
        try:
            hits = lookup._get({"action": "query", "list": "search", "srsearch": q, "srlimit": 3}, timeout).get("query", {}).get("search", [])
        except OSError:
            continue
        for h in hits:
            title = h.get("title", "")
            if not title or title in seen or len(sources) >= MOST_SOURCES:
                continue
            seen.add(title)
            try:
                pages = lookup._query({"titles": title}, timeout).get("pages", [])
            except OSError:
                continue
            page = pages[0] if pages else None
            if not lookup._usable(page):
                continue
            if on_step:
                on_step("📖 Reading: %s" % title)
            text = lookup.best_sentences(page.get("extract", ""), topic + " " + q, False, most=EACH, title=title)
            if text and len(text) > 80:
                sources.append({"n": len(sources) + 1, "title": title, "url": lookup.PAGE + title.replace(" ", "_"), "text": text})
            break                                        # (one new article per search: the next search finds the next side)
        if len(sources) >= MOST_SOURCES:
            break
    return sources


SYSTEM = ("You write short research reports for a student, using ONLY the numbered sources below. Write 3 to 5 sections, "
          "each with a ## heading and 2 to 4 sentences. End EVERY sentence with the number of the source it came from in "
          "square brackets, like: Bees make honey from nectar [2]. Don't use facts that aren't in the sources, and don't make up sources. Start with a "
          "# title and one sentence that sums up the answer. End with a section called ## Summary (2 sentences long).")


def tidy(report):
    """Small fixes to what the model wrote: "## Summary of 2 sentences" (it copied the instruction) becomes "## Summary"."""
    return re.sub(r"^(#+\s*Summary)\b[^\n]*$", r"\1", report, flags=re.M | re.I)


def prompt(topic, sources):
    return [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": "Research question: %s\n\nSources:\n%s" % (
                topic, "\n\n".join("[%d] %s: %s" % (s["n"], s["title"], s["text"]) for s in sources))}]


def check(report, sources):
    """Problems in the report: citations of sources that don't exist, numbers not in any source, and no citations at all."""
    problems = []
    cited = {int(n) for n in re.findall(r"\[(\d+)\]", report)}
    fake = sorted(n for n in cited if not 1 <= n <= len(sources))
    if fake:
        problems.append("It cited source%s %s, which %s exist." % ("s" if len(fake) > 1 else "", ", ".join("[%d]" % n for n in fake),
                                                                  "don't" if len(fake) > 1 else "doesn't"))
    if not cited:
        problems.append("It didn't say which source each fact came from.")
    else:                                                # sentences with facts but no [number] (headings and the summary don't count)
        body = re.split(r"^##\s*Summary.*$", report, flags=re.M | re.I)[0]
        lines = [l for l in body.splitlines() if l.strip() and not l.lstrip().startswith("#")]
        sentences = [x for l in lines for x in re.split(r"(?<=[.!?])\s+", l) if len(x.split()) >= 5]
        bare = [x for x in sentences if not re.search(r"\[\d+\]", x)]
        if len(bare) > len(sentences) // 3:
            problems.append("%d of its %d sentences don't say which source they came from, so check those against the sources." %
                            (len(bare), len(sentences)))
    bad = lookup.unsupported_numbers(re.sub(r"\[\d+\]", "", report), " ".join(s["text"] for s in sources))
    if bad:
        problems.append("These numbers aren't in any source, so double-check them: %s." % ", ".join(sorted(set(map(str, bad)))[:6]))
    return problems, sorted(cited - set(fake))
