"""Agent mode, like Claude working through a job by itself (features 650-652, 660).

    /agent make a study guide about volcanoes as a Word document

1. Plan: the AI breaks the job into 2 to 5 steps, each with one tool. Python checks the plan (only known tools, a
   sensible order). If the AI's plan doesn't make sense, Python makes a simple one instead.
2. Plan mode: the plan is shown with ▶ Run it, and nothing happens until you press it.
3. Run: each step runs in turn, with a live checklist (⏳ working, ✅ done, ⚠️ problem). Each step gets the results of
   the steps before it, like Claude's helpers (subagents) handing work to each other.

Tools: RESEARCH (read Wikipedia articles), WRITE (write text from what it found), MATH (an exact calculation),
FILE (make the final Word / PDF / slides / spreadsheet / e-book file).
"""
import re

import makefiles

TOOLS = {"RESEARCH": "🔎", "WRITE": "✍️", "MATH": "🧮", "FILE": "📄"}
ASK = re.compile(r"^\s*(?:/agent\b|agent\s*:)\s*(.+)$", re.I | re.S)
RUN = re.compile(r"^\s*(?:▶\s*)?run\s+(?:the|this|my)\s+plan\s*[.!]?\s*$", re.I)

PLAN_PROMPT = ("Break this job into 2 to 5 steps. Write each step on its own line, as TOOL: what to do. The only tools are:\n"
               "RESEARCH: a topic to look up (a few words)\nWRITE: what to write\nMATH: a calculation\n"
               "FILE: the kind of file to make at the end (Word, PDF, slides, spreadsheet or e-book)\n"
               "Use FILE only if the job asks for a file, and only as the last step. Nothing else, no explanations.")


def wanted(text):
    m = ASK.match(text or "")
    return m.group(1).strip() if m else None


def file_kind(text):
    k = makefiles.wanted("make " + (text or ""))
    if k in makefiles.KINDS:
        return k
    t = (text or "").lower()                 # (a plan's FILE step often just says "Word" or "slides")
    for rx, kind in ((r"\bword\b|\bdocx?\b", "docx"), (r"\bpdf\b", "pdf"), (r"\bslides?\b|powerpoint|presentation|\bpptx\b", "pptx"),
                     (r"spreadsheet|excel|\bxlsx\b", "xlsx"), (r"e-?book|\bepub\b", "epub")):
        if re.search(rx, t):
            return kind
    return None


def parse(plan_text, job):
    """[{"tool", "what"}] from the AI's plan, checked: known tools only, FILE only last, 2 to 5 steps."""
    steps = []
    for line in (plan_text or "").splitlines():
        m = re.match(r"^\s*(?:\d+[.)]\s*|[-*]\s*)?\**\s*(RESEARCH|WRITE|MATH|FILE)\s*\**\s*[:\-—]\s*(.{2,160})$", line.strip(), re.I)
        if m:
            steps.append({"tool": m.group(1).upper(), "what": m.group(2).strip(" *.")})
    steps = [st for st in steps if len(re.findall(r"[A-Za-z]", st["what"])) >= 3]   # (no empty steps like "WRITE: 0")
    for st in steps:                     # a MATH step that isn't a calculation ("3 quiz questions") is really writing
        if st["tool"] == "MATH" and not (re.search(r"\d", st["what"]) and re.search(r"[-+*/×÷^=%]|\b(?:plus|minus|times|divided|percent|of|squared|root)\b", st["what"], re.I)):
            st["tool"] = "WRITE"
    steps = [s for s in steps if s["tool"] != "FILE"] + [s for s in steps if s["tool"] == "FILE"][:1]
    if steps and steps[-1]["tool"] == "FILE" and not file_kind(steps[-1]["what"] + " " + job):
        steps = steps[:-1]
    if not 1 <= len(steps) <= 6 or not any(s["tool"] == "WRITE" for s in steps):
        return None
    return steps[:5]


def simple_plan(job):
    """Python's own plan, when the AI's doesn't make sense: research the topic, write it, and make the file if asked."""
    topic = re.sub(r"^(?:make|write|create|build|prepare|draft|give\s+me|i\s+need)\s+(?:me\s+)?(?:a|an|the|some)?\s*", "", job, flags=re.I)
    topic = re.sub(r"\s+(?:as|in|into)\s+(?:a|an)?\s*(?:word|pdf|slides?|spreadsheet|excel|powerpoint|e-?book|document|file)\b.*$", "", topic, flags=re.I)
    about = re.search(r"\b(?:about|on|of)\s+(.{3,60})$", topic, re.I)
    steps = [{"tool": "RESEARCH", "what": (about.group(1) if about else topic)[:60]},
             {"tool": "WRITE", "what": topic[:120] or job[:120]}]
    if file_kind(job):
        steps.append({"tool": "FILE", "what": makefiles.KINDS[file_kind(job)][0]})
    return steps


def title_of(job):
    """A title for the file: "make 4 slides about honey bees" -> "Honey Bees"."""
    t = re.sub(r"^(?:please\s+)?(?:make|write|create|build|prepare|draft|give\s+me|i\s+need)\s+(?:me\s+)?(?:a|an|the|some)?\s*", "", job, flags=re.I)
    t = re.sub(r"\s+(?:as|in|into)\s+(?:a|an)?\s*(?:word|pdf|slides?|spreadsheet|excel|powerpoint|e-?book|document|file)\b.*$", "", t, flags=re.I)
    about = re.search(r"\b(?:about|on|of)\s+(.{3,60})$", t, re.I)
    t = (about.group(1) if about else t).strip(" .")
    return " ".join(w if w.isupper() else w[:1].upper() + w[1:] for w in t.split())[:60] or "Pi AI"


def show(steps):
    """The plan as a checklist (Markdown)."""
    mark = {"todo": "☐", "run": "⏳", "done": "✅", "fail": "⚠️"}
    return "\n".join("%s %d. %s **%s**: %s%s%s" % (mark.get(s.get("status", "todo"), "☐"), i + 1, TOOLS[s["tool"]], s["tool"].title(), s["what"],
                                                   (" (%s)" % s["note"]) if s.get("note") else "",
                                                   ("\n   💭 *%s*" % s["thought"]) if s.get("thought") else "") for i, s in enumerate(steps))


REFUSAL = re.compile(r"\b(?:i\s+(?:can(?:'|’)?t|cannot|am\s+unable\s+to)|as\s+an\s+ai|i\s+don(?:'|’)?t\s+have\s+(?:access|the\s+newest))\b", re.I)


def check_write(out, sources, results):
    """✅ Feature 241: a WRITE step is checked by Python before the next step starts. Returns (ok, why)."""
    words = len(out.split())
    if words < 30:
        return False, "it was only %d words" % words
    if REFUSAL.search(out[:300]):
        return False, "it said it couldn't do it"
    bad = sorted({int(n) for n in re.findall(r"\[(\d{1,2})\]", out) if not 1 <= int(n) <= len(sources)})
    if bad:
        return False, "it cited source%s %s, which %s exist" % ("s" if len(bad) > 1 else "", ", ".join("[%d]" % b for b in bad), "don't" if len(bad) > 1 else "doesn't")
    for r in results:                                   # Python's exact results must be used as they are
        nums = re.findall(r"\d[\d,]*(?:\.\d+)?", r)
        if nums and not any(n in out for n in nums[-1:]):
            return False, "it didn't use Python's exact result (%s)" % nums[-1]
    return True, ""
