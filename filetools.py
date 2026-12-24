"""📎 Exact file tools (features 168, 169): no AI, so nothing is made up.

- Quote finder: "find the sentence that says when the project is due" shows the file's own sentences that match
  best, word for word, with their page.
- Table extractor: "extract the tables" pulls every table out of a PDF (or Word file) into a spreadsheet, one sheet each.
"""
import io
import re

QUOTE = re.compile(r"\b(?:find|show|give|quote)\s+(?:me\s+)?(?:the\s+)?(?:exact\s+)?(?:sentences?|quotes?|lines?|parts?|bits?|places?)\s+"
                   r"(?:in\s+(?:the|this|my)\s+(?:file|document|pdf|doc|text)\s+)?(?:that|where|which|about|saying|with)\s+(.{3,200})|"
                   r"\bwhere\s+(?:in\s+(?:the|this)\s+(?:file|document|pdf)\s+)?does\s+it\s+(?:say|talk\s+about|mention)\s+(.{3,200})|"
                   r"\bquote\s+(?:the\s+)?(?:part|bit|sentence)s?\s+(?:about|on)\s+(.{3,200})", re.I)
TABLES = re.compile(r"\b(?:extract|get|pull|take|copy)\s+(?:out\s+)?(?:all\s+)?(?:of\s+)?(?:the\s+)?tables?\b|\btables?\s+(?:as|into|to|in)\s+(?:a\s+)?"
                    r"(?:spreadsheet|excel|csv|sheet)\b", re.I)
STOP = set("a an the and or of to in on for with is are was were be it its this that what when where which who how does do did say says "
           "said about me my i you your find show give quote sentence part line file document pdf exact".split())


def _stem(w):
    for end in ("ing", "ed", "es", "s"):
        if len(w) > len(end) + 3 and w.endswith(end):
            return w[: -len(end)]
    return w


def _words(t):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", t.lower()) if w not in STOP]


def find_quotes(parts, query, n=3):
    """The file's own sentences that best match, with where they are. [(label, sentence, score)]."""
    want = set(_words(query))
    if not want:
        return []
    out = []
    for label, text in parts:
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"“(])|\n\s*\n|\n(?=\s*[-•*\d])", text):
            s = " ".join(s.split())
            if not 8 <= len(s) <= 600:
                continue
            have = _words(s)
            hits = want & set(have)
            if not hits:
                continue
            bigrams = sum(1 for a, b in zip(have, have[1:]) if a in want and b in want)
            out.append((label, s, len(hits) / len(want) + 0.15 * bigrams))
    out.sort(key=lambda x: -x[2])
    best = out[0][2] if out else 0
    return [o for o in out[:n] if o[2] >= max(0.34, best * 0.6)]


def quote_reply(name, query, found):
    if not found:
        return "🔍 I couldn't find a sentence about \"%s\" in **%s**. Try other words, or ask me to summarize it." % (query, name)
    lines = "\n\n".join("> %s\n— *%s*" % (s, label) for label, s, _ in found)
    return "🔍 **The file's own words** (from **%s**, copied exactly by Python, best match first):\n\n%s" % (name, lines)


def extract_tables(name, data):
    """[(where, rows)] for every table in a PDF or Word file."""
    low = name.lower()
    tables = []
    if low.endswith(".pdf"):
        try:
            import pdfplumber
        except ImportError:
            raise ValueError("the Pi needs the pdfplumber package to read tables in PDFs (pip install pdfplumber)")
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for i, page in enumerate(pdf.pages[:80], 1):
                for t in page.extract_tables():
                    rows = [[(c or "").replace("\n", " ").strip() for c in r] for r in t if r and any((c or "").strip() for c in r)]
                    if len(rows) >= 2 and max(len(r) for r in rows) >= 2:
                        tables.append(("page %d" % i, rows))
    elif low.endswith(".docx"):
        import docx
        for k, t in enumerate(docx.Document(io.BytesIO(data)).tables, 1):
            rows = [[c.text.strip() for c in r.cells] for r in t.rows]
            if len(rows) >= 2:
                tables.append(("table %d" % k, rows))
    else:
        raise ValueError("I can pull tables out of PDF and Word files (spreadsheets and CSVs are tables already)")
    return tables


def tables_xlsx(tables):
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for k, (where, rows) in enumerate(tables, 1):
        ws = wb.create_sheet(("Table %d (%s)" % (k, where))[:31])
        for r in rows:
            ws.append([_num(c) for c in r])
        for c in ws[1]:
            c.font = Font(bold=True)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(40, max(8, max(len(str(c.value or "")) for c in col) + 2))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _num(c):
    t = c.replace(",", "")
    try:
        return int(t) if re.fullmatch(r"-?\d+", t) else float(t) if re.fullmatch(r"-?\d+\.\d+", t) else c
    except ValueError:
        return c


def tables_reply(name, tables):
    if not tables:
        return "📋 I didn't find any tables in **%s**. (Tables that are pictures, like scans, can't be read as tables.)" % name
    first_where, rows = tables[0]
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows[:9]]
    md = "| %s |\n|%s\n%s" % (" | ".join(c.replace("|", "/") for c in rows[0]), "---|" * width,
                              "\n".join("| %s |" % " | ".join(c.replace("|", "/") for c in r) for r in rows[1:]))
    return ("📋 **%d table%s** from **%s**, copied by Python into the spreadsheet below (one sheet each): %s.\n\n**The first one** (%s):\n\n%s%s" % (
        len(tables), "" if len(tables) == 1 else "s", name, ", ".join("%d rows on %s" % (len(r), w) for w, r in tables[:8]),
        first_where, md, "\n\n*(…more rows in the spreadsheet)*" if len(tables[0][1]) > 9 else ""))
