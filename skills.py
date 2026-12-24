"""Skills, like Claude's Skills (features 646-649): saved instruction packs that load only when a question needs them.

A skill is {"id", "name", "when", "instructions", "on"}. "when" is a few words or phrases ("worksheet, quiz sheet");
when your question has one of them, the skill's instructions are added for that answer, and the answer says which
skill it used ("🧩 Used: Worksheet maker"). Skills that don't match cost nothing, so you can have many.

You can make one in Settings, or by chatting: "make a skill called Worksheet: 10 questions, easy to hard, answer key at
the end". The built-in ones can be switched off but not deleted.
"""
import re
import secrets

MAX_SKILLS = 50
MAX_USED = 2                                     # at most 2 skills in one answer (each one makes the prompt longer)

BUILT_IN = [
    {"id": "b-word", "name": "Word documents", "when": "word document, docx, report, essay file",
     "instructions": "For a document: a clear # title, a one-paragraph introduction, ## headings for each part, short paragraphs, "
                     "lists where they help, and a short conclusion. Keep the tone the reader needs (school, work or fun)."},
    {"id": "b-excel", "name": "Spreadsheets", "when": "spreadsheet, excel, xlsx, table of, budget",
     "instructions": "For a spreadsheet: one tidy table with a header row, one kind of value per column, numbers as plain numbers "
                     "(no units inside the cells; put units in the column name), and a total row where it makes sense."},
    {"id": "b-slides", "name": "Slide decks", "when": "slides, slide deck, presentation, powerpoint",
     "instructions": "For slides: a title slide, then 4 to 8 slides with a short ## heading and 3 to 5 bullets each (a few words per "
                     "bullet, not sentences), and a last slide that sums up. One idea per slide."},
    {"id": "b-pdf", "name": "PDF documents", "when": "pdf",
     "instructions": "For a PDF: write it so it reads well printed: a # title, ## headings, short paragraphs, and no links that only "
                     "work on a screen."},
    {"id": "b-worksheet", "name": "Worksheet maker", "when": "worksheet, practice sheet, practice questions, homework sheet",
     "instructions": "For a worksheet: a title, a line for the name and date, clear instructions, 8 to 12 numbered questions from "
                     "easy to hard, space hints like (show your work), and an ANSWER KEY at the very end."},
    {"id": "b-flashcards", "name": "Flashcards", "when": "flashcards, flash cards, study cards",
     "instructions": "For flashcards: a list of cards, each as **Front:** a short question or word, **Back:** a short answer. "
                     "10 to 20 cards, one fact per card, from basic to harder."},
    {"id": "b-lesson", "name": "Lesson plan", "when": "lesson plan, teach a class, lesson on",
     "instructions": "For a lesson plan: the goal (what students will be able to do), what's needed, a timed plan (warm-up, teaching, "
                     "practice, wrap-up), a quick check for understanding, and an idea for students who finish early."},
    {"id": "b-email", "name": "Emails and letters", "when": "email, letter, write to my, message to my",
     "instructions": "For an email or letter: a subject line (emails), a friendly greeting, the main point in the first sentence, "
                     "short paragraphs, a clear ask or next step, and a polite sign-off. Match how formal it should be to who it's for."},
]
CREATE = re.compile(r"^\s*(?:/skill\s+|(?:please\s+)?(?:make|create|add|save|new)\s+(?:a\s+|me\s+a\s+)?(?:new\s+)?skill\s*(?:called|named|:)?\s*)"
                    r"[\"“']?(?P<name>[^:\"”'\n]{2,40}?)[\"”']?\s*(?::|-|—|that|which|to)\s+(?P<instr>.{5,})$", re.I | re.S)


def new_skill(name, instructions, when=""):
    name = " ".join(str(name).split())[:40]
    instructions = str(instructions).strip()[:1500]
    if len(name) < 2 or len(instructions) < 5:
        raise ValueError("A skill needs a name and some instructions.")
    when = ", ".join(w.strip() for w in str(when or name).replace(";", ",").split(",") if w.strip())[:200]
    return {"id": "s-" + secrets.token_hex(4), "name": name, "when": when.lower(), "instructions": instructions, "on": True}


def from_chat(text):
    """ "make a skill called Worksheet: 10 questions..." -> a new skill, or None."""
    m = CREATE.match(text or "")
    if not m:
        return None
    instr = m.group("instr").strip()
    if not re.match(r"(?i)(?:always|when|use|write|make|give|start|end|keep|put|include|for|my|i\b)", instr):
        instr = instr[0].upper() + instr[1:]
    return new_skill(m.group("name").strip(), instr)


def all_for(store):
    """Built-in skills (with your on/off choice) plus your own."""
    off = set(store.get("off", []))
    return [dict(b, on=b["id"] not in off, builtin=True) for b in BUILT_IN] + [dict(s, builtin=False) for s in store.get("items", [])]


def matching(store, question):
    """The skills (switched on) whose "when" words are in the question: at most MAX_USED, the most specific first."""
    q = " " + re.sub(r"[^a-z0-9]+", " ", (question or "").lower()) + " "
    hits = []
    for s in all_for(store):
        if not s.get("on", True):
            continue
        for w in s["when"].split(","):
            w = re.sub(r"[^a-z0-9]+", " ", w.lower()).strip()
            if w and (" " + w + " ") in q:
                hits.append((-len(w), 0 if not s.get("builtin") else 1, s))   # (longer match first; your own before built-in)
                break
    hits.sort(key=lambda h: (h[0], h[1]))
    return [h[2] for h in hits[:MAX_USED]]


def note(used):
    if not used:
        return ""
    return "\n" + "\n".join("Skill \"%s\" (follow it for this answer): %s" % (s["name"], s["instructions"]) for s in used)
