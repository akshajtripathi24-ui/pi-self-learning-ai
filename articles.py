"""📖 Whole Wikipedia articles (features 304, 320).

- "summarize the Wikipedia article on volcanoes": the whole article is read, and the summary lists its sections.
- "tell me more" after an answer that looked something up: it reads the NEXT section of that same article,
  instead of guessing more from memory. Each "tell me more" moves on one section.
"""
import re
import urllib.parse

import lookup

SUMMARY = re.compile(r"^\s*(?:please\s+)?(?:summari[sz]e|give\s+me\s+a\s+summary\s+of|sum\s+up)\s+(?:the\s+)?(?:wikipedia\s+)?(?:article|page)\s+"
                     r"(?:on|about|for|of)\s+(.{2,80}?)\s*[?.!]*$", re.I)
MORE = re.compile(r"^\s*(?:tell\s+me\s+more|more\s+(?:about\s+(?:that|this|it))?|go\s+on|keep\s+going|what\s+else(?:\s+is\s+there)?|"
                  r"anything\s+else\s+(?:about\s+(?:that|it))?)\s*[?.!]*\s*$", re.I)
SKIP = {"See also", "References", "Notes", "External links", "Further reading", "Bibliography", "Sources", "Citations", "Footnotes", "Gallery"}


def fetch(title, timeout=8):
    """{"title", "url", "sections": [(heading, text)], "words"} for one article, or None."""
    title = title.strip()
    q = lookup._query({"titles": title[:1].upper() + title[1:]}, timeout)
    pages = [p for p in q.get("pages", []) if not p.get("missing") and p.get("extract")]
    if not pages:
        hits = lookup._get({"action": "query", "list": "search", "srsearch": title, "srlimit": 1}, timeout).get("query", {}).get("search", [])
        if not hits:
            return None
        q = lookup._query({"titles": hits[0]["title"]}, timeout)
        pages = [p for p in q.get("pages", []) if not p.get("missing") and p.get("extract")]
        if not pages:
            return None
    p = pages[0]
    text = p["extract"]
    parts = re.split(r"\n(={2,4})\s*(.+?)\s*\1\n", "\n" + text)
    sections = [("Introduction", parts[0].strip())]
    for i in range(1, len(parts) - 2, 3):
        head, body = parts[i + 1].strip(), parts[i + 2].strip()
        if head in SKIP:
            continue
        if body:
            sections.append((head, body))
    return {"title": p["title"], "url": lookup.PAGE + urllib.parse.quote(p["title"].replace(" ", "_")),
            "sections": sections, "words": len(text.split())}


def summary_prompt(art, most=3800):
    """The article for the AI: the start of each section, as much as fits, in order."""
    per = max(250, most // max(1, len(art["sections"])))
    body = "\n\n".join("## %s\n%s" % (h, t[:per]) for h, t in art["sections"][:14])
    return body[:most]


def next_section(art, done):
    """The next section not yet read (done = headings already used)."""
    for h, t in art["sections"]:
        if h not in done and len(t) > 80:
            return h, t
    return None
