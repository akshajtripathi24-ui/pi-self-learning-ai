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


# ---------------------------------------------------------------- 🖼️ picture files: convert, resize, rotate, black and white (feature 547)
PIC_JOB = re.compile(r"\b(?:convert|change|turn|save|make|resize|shrink|scale|rotate|flip|crop|compress)\b.*\b(?:png|jpe?g|webp|gif|bmp|"
                     r"pixels?|px|wide|tall|smaller|bigger|degrees?|black\s+and\s+white|gr[ae]y(?:scale)?|square|horizontal(?:ly)?|vertical(?:ly)?|mirror|"
                     r"small(?:er)?\s+file|\d+\s*%)", re.I)


def picture_job(name, data, q):
    """Does what was asked to a picture, exactly, with Pillow. Returns (new name, bytes, what was done)."""
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(data))
    im = ImageOps.exif_transpose(im)
    done = []
    w0, h0 = im.size
    m = re.search(r"(\d{2,5})\s*(?:x|×|by)\s*(\d{2,5})", q)
    if m:
        im = im.resize((int(m.group(1)), int(m.group(2))), Image.LANCZOS)
        done.append("resized to %d × %d pixels" % im.size)
    else:
        m = re.search(r"(\d{2,5})\s*(?:pixels?|px)?\s*(wide|width|tall|high|height)", q, re.I) or re.search(r"(?:width|wide)\s*(?:of|to)?\s*(\d{2,5})", q, re.I)
        pc = re.search(r"(\d{1,3})\s*%", q)
        if m:
            n = int(m.group(1))
            tall = m.lastindex and m.lastindex >= 2 and m.group(2).lower() in ("tall", "high", "height")
            size = (round(w0 * n / h0), n) if tall else (n, round(h0 * n / w0))
            im = im.resize(size, Image.LANCZOS)
            done.append("resized to %d × %d pixels (same shape)" % im.size)
        elif pc and re.search(r"\b(?:resize|shrink|scale|smaller|bigger)\b", q, re.I):
            f = int(pc.group(1)) / 100
            im = im.resize((max(1, round(w0 * f)), max(1, round(h0 * f))), Image.LANCZOS)
            done.append("scaled to %d%% (%d × %d pixels)" % (int(pc.group(1)), *im.size))
    r = re.search(r"rotate\w*\s+(?:it\s+)?(?:by\s+)?(-?\d{1,3})", q, re.I)
    if r:
        deg = int(r.group(1))
        im = im.rotate(-deg if not re.search(r"anti|counter", q, re.I) else deg, expand=True)
        done.append("rotated %d° %s" % (abs(deg), "anticlockwise" if re.search(r"anti|counter", q, re.I) else "clockwise"))
    if re.search(r"\bflip\w*\b.*\bvertical|\bupside\s+down", q, re.I):
        im = ImageOps.flip(im)
        done.append("flipped upside down")
    elif re.search(r"\b(?:flip|mirror)\w*\b", q, re.I):
        im = ImageOps.mirror(im)
        done.append("mirrored left to right")
    if re.search(r"black\s+and\s+white|gr[ae]y", q, re.I):
        im = ImageOps.grayscale(im)
        done.append("made black and white")
    if re.search(r"\bsquare\b", q, re.I) and re.search(r"\bcrop", q, re.I):
        side = min(im.size)
        im = ImageOps.fit(im, (side, side))
        done.append("cropped to a %d × %d square from the middle" % (side, side))
    fmt = re.search(r"\b(png|jpe?g|webp|gif|bmp)\b", q, re.I)
    ext = (fmt.group(1).lower().replace("jpeg", "jpg") if fmt else (name.rsplit(".", 1)[-1].lower() if "." in name else "png"))
    if ext not in ("png", "jpg", "webp", "gif", "bmp"):
        ext = "png"
    if fmt:
        done.append("saved as %s" % ext.upper())
    small = bool(re.search(r"\b(?:compress|small(?:er)?\s+file)\b", q, re.I))
    if small and ext == "png":
        ext = "jpg"
        done.append("saved as JPG to make the file smaller")
    out = io.BytesIO()
    save = im.convert("RGB") if ext in ("jpg", "bmp") and im.mode not in ("RGB", "L") else im
    kw = {"quality": 70 if small else 90, "optimize": True} if ext == "jpg" else {}
    save.save(out, {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "gif": "GIF", "bmp": "BMP"}[ext], **kw)
    if not done:
        return None
    base = re.sub(r"\.\w+$", "", name)[:40]
    return "%s-edited.%s" % (base, ext), out.getvalue(), done, (w0, h0)


# ---------------------------------------------------------------- ✍️ edit or translate a file, and get it back (features 532, 692)
EDIT_FILE = re.compile(r"\b(?:fix|correct|proofread|improve|rewrite|edit|polish|simplify|shorten)\b.{0,40}\b(?:this|the|my|attached)\s+"
                       r"(?:file|document|essay|doc|text|story|report|letter|paper)\b|\btranslate\s+(?:this|it|the|my)(?:\s+(?:file|document|essay|text|doc|story|letter))?\s+(?:in)?to\s+([A-Za-z]+)", re.I)
TEXT_FILES = (".txt", ".md")


def paragraphs(name, data):
    """The paragraphs to edit: [(where, text)] where "where" lets Python put the new text back in the same place."""
    if name.lower().endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(data))
        out = [(("p", i), p.text) for i, p in enumerate(d.paragraphs) if p.text.strip()]
        for ti, t in enumerate(d.tables):
            for ri, row in enumerate(t.rows):
                for ci, cell in enumerate(row.cells):
                    for pi, p in enumerate(cell.paragraphs):
                        if p.text.strip():
                            out.append((("t", ti, ri, ci, pi), p.text))
        return out
    text = data.decode("utf-8", "replace")
    return [(("x", i), p) for i, p in enumerate(re.split(r"\n\s*\n", text)) if p.strip()]


def rebuild(name, data, new):
    """The same file with the new paragraph texts put back. In Word files each paragraph keeps its style, and the text
    goes into its first run (so bold or colour on part of a paragraph becomes the whole paragraph's)."""
    if name.lower().endswith(".docx"):
        import docx
        d = docx.Document(io.BytesIO(data))
        for where, text in new.items():
            if where[0] == "p":
                p = d.paragraphs[where[1]]
            else:
                p = d.tables[where[1]].rows[where[2]].cells[where[3]].paragraphs[where[4]]
            if p.runs:
                p.runs[0].text = text
                for r in p.runs[1:]:
                    r.text = ""
            else:
                p.add_run(text)
        out = io.BytesIO()
        d.save(out)
        return out.getvalue()
    parts = re.split(r"(\n\s*\n)", data.decode("utf-8", "replace"))
    k = 0
    for i in range(0, len(parts), 2):
        if parts[i].strip():
            if ("x", k) in new:
                parts[i] = new[("x", k)]
            k += 1
    return "".join(parts).encode()


def batches(paras, most=1400):
    out, cur, n = [], [], 0
    for p in paras:
        if cur and n + len(p[1]) > most:
            out.append(cur)
            cur, n = [], 0
        cur.append(p)
        n += len(p[1])
    if cur:
        out.append(cur)
    return out


# ---------------------------------------------------------------- 🧾 fill in a template (feature 533)
FILL = re.compile(r"\bfill\s+(?:in|out)\s+(?:this|the|my)\s+(?:template|form|document|file)\b", re.I)
HOLE = re.compile(r"\{\{\s*([\w ]{1,30}?)\s*\}\}|<<\s*([\w ]{1,30}?)\s*>>|\[\s*([A-Z][\w ]{0,29}?)\s*\]")


def holes(text):
    seen = []
    for m in HOLE.finditer(text):
        k = next(g for g in m.groups() if g).strip()
        if k.lower() not in [s.lower() for s in seen]:
            seen.append(k)
    return seen


def given_values(q, keys):
    """Values written in the message: "name = Akshaj, date: March 3" (matched to the blanks, ignoring case and spaces)."""
    out = {}
    for k in keys:
        m = re.search(r"\b%s\s*(?:=|:|is)\s*([^,;\n]+)" % re.escape(k).replace("\\ ", r"[\s_]*"), q, re.I)
        if m:
            out[k] = m.group(1).strip().rstrip(".")
    return out


def fill(name, data, values):
    def sub(t):
        return HOLE.sub(lambda m: values.get(next(k for k in values if k.lower() == next(g for g in m.groups() if g).strip().lower()), m.group(0))
                        if any(k.lower() == next(g for g in m.groups() if g).strip().lower() for k in values) else m.group(0), t)
    paras = paragraphs(name, data)
    new = {w: sub(t) for w, t in paras if sub(t) != t}
    return rebuild(name, data, new), len(new)
