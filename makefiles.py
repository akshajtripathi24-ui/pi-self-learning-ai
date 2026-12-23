"""Making files (features 526-535): Word, PDF, Excel, PowerPoint, CSV, Markdown and text, from what the AI writes.

The AI writes the content as simple Markdown (# title, ## headings, - lists, | tables |), and Python turns it into the
real file. Every file is opened again before you get it, to check it really works (feature 661).
"""
import csv
import os
import json
import io
import re

KINDS = {
    # (more specific names first: "LibreOffice spreadsheet" is an ODS, not an Excel file)
    "epub": ("e-book (EPUB)", r"\bepub\b|\be-?book\b"),
    "odt": ("LibreOffice document (ODT)", r"\bodt\b|\blibre\s*office\s+(?:writer|document|doc|text)\b|\bopen\s*document\s+text\b"),
    "ods": ("LibreOffice spreadsheet (ODS)", r"\bods\b|\blibre\s*office\s+(?:calc|spreadsheet|sheet)\b"),
    "odp": ("LibreOffice slide deck (ODP)", r"\bodp\b|\blibre\s*office\s+(?:impress|slides?|presentation)\b"),
    "rtf": ("rich text file (RTF)", r"\brtf\b|\brich\s+text\b"),
    "tex": ("LaTeX file", r"\blatex\b|\.tex\b|\btex\s+file\b"),
    "html": ("HTML file", r"\bhtml\s+(?:file|document)\b|\.html\b"),
    "db": ("SQLite database", r"\bsqlite\b|\bdatabase\s+file\b|\bdatabase\b|\.db\b"),
    "json": ("JSON file", r"\bjson\b"),
    "docx": ("Word document", r"\bword\s+(?:document|doc|file)\b|\bdocx\b|\bms\s+word\b"),
    "pdf": ("PDF", r"\bpdf\b"),
    "xlsx": ("Excel spreadsheet", r"\bspreadsheet\b|\bexcel\b|\bxlsx\b|\bworkbook\b"),
    "pptx": ("slide deck", r"\bslides?\b|\bslide\s*deck\b|\bpresentation\b|\bpowerpoint\b|\bpptx\b"),
    "csv": ("CSV file", r"\bcsv\b"),
    "md": ("Markdown file", r"\bmarkdown\b|\.md\b"),
    "txt": ("text file", r"\btext\s+file\b|\btxt\b"),
}
ASK = re.compile(r"\b(?:make|create|write|generate|turn|put|save|export|give\s+me|build|prepare|draft|convert)\b.{0,60}?"
                 r"(?:\b(?:a|an|the|it|this|that|them|into|as|in)\b\s+)?(?:%s)" % "|".join("(?:%s)" % rx for _, rx in KINDS.values()), re.I)
NOTES = {
    "docx": "Write the whole document: a # title first, then ## headings, short paragraphs and - lists. Use | tables | if they help.",
    "pdf": "Write the whole document: a # title first, then ## headings, short paragraphs and - lists. Use | tables | if they help.",
    "md": "Write the whole document in Markdown: a # title, ## headings, paragraphs and - lists.",
    "txt": "Write the whole text, with a title on the first line.",
    "xlsx": "Write the data as one Markdown table (| Column | Column |, then |---|---|, then one row per line). Put numbers as plain numbers, without units in the cells. Put a # title above it.",
    "csv": "Write the data as one Markdown table (| Column | Column |, then |---|---|, then one row per line). Numbers as plain numbers.",
    "epub": "Write the whole book: a # title first, then each chapter as a ## heading with a few paragraphs.",
    "odt": "Write the whole document: a # title first, then ## headings, short paragraphs and - lists. Use | tables | if they help.",
    "rtf": "Write the whole document: a # title first, then ## headings, short paragraphs and - lists.",
    "tex": "Write the whole document in Markdown: a # title, ## sections, paragraphs, - lists, and math like $x^2$. The Pi turns it into LaTeX.",
    "html": "Write the whole document: a # title first, then ## headings, short paragraphs and - lists.",
    "ods": "Write the data as one Markdown table (| Column | Column |, then |---|---|, then one row per line). Put numbers as plain numbers. Put a # title above it.",
    "odp": "Write the slides: a # title for the deck, then each slide as a ## heading followed by 3 to 5 short - bullet points. 4 to 8 slides.",
    "db": "Write the data as one Markdown table (| Column | Column |, then |---|---|, then one row per line). Numbers as plain numbers. Put a # title above it.",
    "json": "Write the data as one Markdown table (| Column | Column |, then |---|---|, then one row per line). Numbers as plain numbers. Put a # title above it.",
    "pptx": "Write the slides: a # title for the deck, then each slide as a ## heading followed by 3 to 5 short - bullet points. 4 to 8 slides.",
}


def wanted(text):
    """The kind of file asked for ("docx", "xlsx"...), or None."""
    if not ASK.search(text or ""):
        return None
    for k, (_, rx) in KINDS.items():
        if re.search(rx, text, re.I):
            return k
    return None


def note(kind):
    return "\nThey asked for a %s. %s Don't say you can't make files: the Pi turns your text into the file." % (KINDS[kind][0], NOTES[kind])


# ------------------------------------------------------------------ reading the AI's Markdown
def blocks(md):
    """[("h", level, text) | ("p", text) | ("li", text) | ("ol", text) | ("table", rows)]"""
    md = re.sub(r"```[a-z]*\n?|```", "", md or "")
    out, lines, i = [], md.split("\n"), 0
    while i < len(lines):
        l = lines[i].rstrip()
        if re.match(r"^\s*\|.*\|\s*$", l) and i + 1 < len(lines) and re.match(r"^\s*\|[\s:|-]+\|\s*$", lines[i + 1]):
            rows = [[c.strip() for c in l.strip().strip("|").split("|")]]
            i += 2
            while i < len(lines) and re.match(r"^\s*\|.*\|\s*$", lines[i]):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            out.append(("table", rows))
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", l)
        if m:
            out.append(("h", len(m.group(1)), m.group(2).strip()))
        elif re.match(r"^\s*[-*•]\s+", l):
            out.append(("li", re.sub(r"^\s*[-*•]\s+", "", l)))
        elif re.match(r"^\s*\d+[.)]\s+", l):
            out.append(("ol", re.sub(r"^\s*\d+[.)]\s+", "", l)))
        elif l.strip():
            if out and out[-1][0] == "p":
                out[-1] = ("p", out[-1][1] + " " + l.strip())
            else:
                out.append(("p", l.strip()))
        i += 1
    return out


def plain(t):
    return re.sub(r"\*\*(.+?)\*\*|\*(.+?)\*|`([^`]+)`", lambda m: m.group(1) or m.group(2) or m.group(3), t)


def title_of(bs, fallback):
    for b in bs:
        if b[0] == "h":
            return plain(b[2])[:80]
    return fallback[:80]


def number(cell):
    """A table cell as a number if it is one ("1,200", "$4.50", "12%"), else None."""
    c = cell.replace(",", "").replace("$", "").strip()
    pct = c.endswith("%")
    c = c.rstrip("%")
    try:
        v = float(c)
    except ValueError:
        return None
    v = v / 100 if pct else v
    return int(v) if v == int(v) and not pct else v


# ------------------------------------------------------------------ the files
def docx(bs):
    import docx as D
    from docx.shared import Pt
    d = D.Document()
    d.styles["Normal"].font.size = Pt(11)
    first = True
    for b in bs:
        if b[0] == "h":
            d.add_heading(plain(b[2]), 0 if first and b[1] == 1 else min(b[1], 3))
        elif b[0] in ("p", "li", "ol"):
            para = d.add_paragraph(style={"p": None, "li": "List Bullet", "ol": "List Number"}[b[0]])
            for part in re.split(r"(\*\*.+?\*\*)", b[1]):
                run = para.add_run(plain(part))
                run.bold = part.startswith("**")
        elif b[0] == "table":
            rows = b[1]
            t = d.add_table(rows=len(rows), cols=max(len(r) for r in rows))
            t.style = "Table Grid"
            for r, row in enumerate(rows):
                for c, cell in enumerate(row):
                    t.cell(r, c).text = plain(cell)
                    if r == 0:
                        for run in t.cell(r, c).paragraphs[0].runs:
                            run.bold = True
        first = False
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def pdf(bs, title):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape
    st = getSampleStyleSheet()
    rich = lambda t: re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(t)).replace("`", "")
    story, items, kind = [], [], None

    def flush():
        nonlocal items, kind
        if items:
            story.append(ListFlowable([ListItem(Paragraph(rich(x), st["BodyText"])) for x in items],
                                      bulletType="1" if kind == "ol" else "bullet", start="1" if kind == "ol" else None))
            items, kind = [], None
    first = True
    for b in bs:
        if b[0] in ("li", "ol"):
            if kind and kind != b[0]:
                flush()
            items.append(b[1])
            kind = b[0]
            continue
        flush()
        if b[0] == "h":
            story.append(Paragraph(rich(b[2]), st["Title" if first and b[1] == 1 else "Heading%d" % min(b[1] + (0 if first else 1), 3)]))
        elif b[0] == "p":
            story.append(Paragraph(rich(b[1]), st["BodyText"]))
        elif b[0] == "table":
            t = Table([[Paragraph(rich(c), st["BodyText"]) for c in r] for r in b[1]], repeatRows=1)
            t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0f2fe"))]))
            story.append(t)
        story.append(Spacer(1, 6))
        first = False
    flush()
    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=letter, title=title, author="Pi AI").build(story or [Paragraph("(empty)", st["BodyText"])])
    return out.getvalue()


def xlsx(bs, title):
    """Every table becomes a sheet. Number columns get a TOTAL row with real =SUM() formulas (feature 527)."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook()
    tables = [b[1] for b in bs if b[0] == "table"]
    if not tables:
        rows = [[plain(b[2] if b[0] == "h" else b[1])] for b in bs if b[0] != "table"]
        tables = [[["Notes"]] + rows]
    for k, rows in enumerate(tables):
        ws = wb.active if k == 0 else wb.create_sheet()
        ws.title = re.sub(r"[\\/*?:\[\]]", "", (title if k == 0 else "Table %d" % (k + 1)))[:31] or "Sheet"
        width = max(len(r) for r in rows)
        for r, row in enumerate(rows, 1):
            for c, cell in enumerate(row, 1):
                v = number(cell) if r > 1 else None
                ws.cell(r, c, v if v is not None else plain(cell))
                if r == 1:
                    ws.cell(r, c).font = Font(bold=True)
                    ws.cell(r, c).fill = PatternFill("solid", fgColor="E0F2FE")
        numeric = [c for c in range(1, width + 1) if len(rows) > 2 and all(number(r[c - 1]) is not None for r in rows[1:] if len(r) >= c and r[c - 1])]
        if numeric and not re.search(r"\btotal\b", " ".join(rows[-1]), re.I):
            last = len(rows) + 1
            ws.cell(last, 1, "TOTAL").font = Font(bold=True)
            for c in numeric:
                if c == 1:
                    continue
                col = get_column_letter(c)
                ws.cell(last, c, "=SUM(%s2:%s%d)" % (col, col, len(rows))).font = Font(bold=True)
        for c in range(1, width + 1):
            ws.column_dimensions[get_column_letter(c)].width = min(45, max(10, max(len(str(r[c - 1])) if len(r) >= c else 0 for r in rows) + 2))
        ws.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def pptx(bs, title):
    from pptx import Presentation
    p = Presentation()
    s = p.slides.add_slide(p.slide_layouts[0])
    s.shapes.title.text = title
    s.placeholders[1].text = "Made with Pi AI"
    slide = None
    for b in bs:
        if b[0] == "h" and b[1] >= 2:
            slide = p.slides.add_slide(p.slide_layouts[1])
            slide.shapes.title.text = plain(b[2])
            body = slide.placeholders[1].text_frame
            body.clear()
            first = True
        elif b[0] in ("li", "ol", "p") and slide is not None:
            para = body.paragraphs[0] if first else body.add_paragraph()
            para.text = plain(b[1])
            first = False
    out = io.BytesIO()
    p.save(out)
    return out.getvalue()


def make(kind, md, fallback_title="Pi AI"):
    """(file name, bytes) for this kind of file, made from the AI's Markdown."""
    bs = blocks(md)
    title = title_of(bs, fallback_title)
    name = (re.sub(r"[^\w -]", "", title).strip() or "Pi AI file")[:60]
    if kind == "docx":
        data = docx(bs)
    elif kind == "pdf":
        data = pdf(bs, title)
    elif kind == "xlsx":
        data = xlsx(bs, title)
    elif kind == "pptx":
        data = pptx(bs, title)
    elif kind == "csv":
        table = next((b[1] for b in bs if b[0] == "table"), None) or [[plain(b[2] if b[0] == "h" else b[1])] for b in bs if b[0] != "table"]
        out = io.StringIO()
        csv.writer(out).writerows([[plain(c) for c in r] for r in table])
        data = out.getvalue().encode("utf-8")
    elif kind in ("epub", "odt", "rtf", "tex", "html"):          # pandoc turns the Markdown into the file
        data = _pandoc(md, kind, title)
    elif kind in ("ods", "odp"):                                  # made as Excel / PowerPoint, then LibreOffice converts it
        data = office_convert(xlsx(bs, title) if kind == "ods" else pptx(bs, title), "xlsx" if kind == "ods" else "pptx", kind)
    elif kind in ("db", "json"):
        table = next((b[1] for b in bs if b[0] == "table"), None)
        if not table or len(table) < 2:
            raise ValueError("the AI didn't write a table this time. Press Try again.")
        head = [re.sub(r"\W+", "_", plain(c)).strip("_") or "column%d" % i for i, c in enumerate(table[0], 1)]
        rows = [[number(plain(c)) if number(plain(c)) is not None else plain(c) for c in r] + [None] * (len(head) - len(r)) for r in table[1:]]
        if kind == "json":
            data = json.dumps([dict(zip(head, r)) for r in rows], indent=2, ensure_ascii=False).encode("utf-8")
        else:
            data = _sqlite(re.sub(r"\W+", "_", title).strip("_").lower() or "data", head, rows)
    elif kind == "md":
        data = (md or "").strip().encode("utf-8") + b"\n"
    else:
        data = plain(re.sub(r"^#+\s*", "", md or "", flags=re.M)).strip().encode("utf-8") + b"\n"
    return "%s.%s" % (name, kind), data


def _pandoc(md, kind, title):
    import shutil
    import subprocess
    import tempfile
    if not shutil.which("pandoc"):
        raise ValueError("making %s files needs pandoc on the Pi (sudo apt install pandoc)" % kind.upper())
    to = {"tex": "latex"}.get(kind, kind)
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "out." + kind)
        r = subprocess.run(["pandoc", "-f", "markdown", "-t", to, "-s", "--metadata", "title=" + title, "-o", out],
                           input=(md or "").encode("utf-8"), capture_output=True, timeout=120)
        if r.returncode != 0 or not os.path.exists(out):
            raise ValueError("pandoc couldn't make it: " + r.stderr.decode("utf-8", "ignore")[-200:])
        return open(out, "rb").read()


def office_convert(data, src, dst):
    """LibreOffice (headless) turns one office file into another: docx -> pdf, xlsx -> ods, pptx -> odp, odt -> docx..."""
    import shutil
    import subprocess
    import tempfile
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        raise ValueError("this needs LibreOffice on the Pi (bash setup-all.sh installs it)")
    with tempfile.TemporaryDirectory() as d:
        src_path = os.path.join(d, "in." + src)
        open(src_path, "wb").write(data)
        r = subprocess.run([exe, "--headless", "-env:UserInstallation=file://" + os.path.join(d, "profile"), "--convert-to", dst,
                            "--outdir", d, src_path], capture_output=True, timeout=180)
        out = os.path.join(d, "in." + dst.split(":")[0])
        if not os.path.exists(out):
            raise ValueError("LibreOffice couldn't convert it: " + (r.stderr or r.stdout).decode("utf-8", "ignore")[-200:])
        return open(out, "rb").read()


def _sqlite(table, head, rows):
    import sqlite3
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "data.db")
        con = sqlite3.connect(path)
        vals = lambda i: [r[i] for r in rows if r[i] is not None]
        typ = lambda i: ("INTEGER" if all(isinstance(v, int) for v in vals(i)) else "REAL" if all(isinstance(v, (int, float)) for v in vals(i))
                         else "TEXT")
        con.execute('CREATE TABLE "%s" (%s)' % (table, ", ".join('"%s" %s' % (h, typ(i)) for i, h in enumerate(head))))
        con.executemany('INSERT INTO "%s" VALUES (%s)' % (table, ",".join("?" * len(head))), rows)
        con.commit()
        con.close()
        return open(path, "rb").read()


def verify(kind, data):
    """Opens a made file again to check it really works. Raises ValueError if it doesn't."""
    import zipfile
    if kind in ("epub", "odt", "ods", "odp", "docx", "xlsx", "pptx"):
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            bad = z.testzip()
        except zipfile.BadZipFile:
            raise ValueError("the %s file didn't open (it isn't a valid file)" % kind.upper())
        if bad:
            raise ValueError("part of the %s file is damaged" % kind.upper())
        if kind in ("epub", "odt", "ods", "odp") and "mimetype" not in z.namelist():
            raise ValueError("the %s file is missing its type" % kind.upper())
    elif kind == "rtf" and not data.startswith(b"{\\rtf"):
        raise ValueError("the RTF file doesn't start like one")
    elif kind == "tex" and b"\\begin{document}" not in data:
        raise ValueError("the LaTeX file has no document in it")
    elif kind == "html" and b"<html" not in data[:2000].lower():
        raise ValueError("the HTML file has no page in it")
    elif kind == "json":
        json.loads(data.decode("utf-8"))
    elif kind == "db":
        import sqlite3
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".db") as f:
            f.write(data)
            f.flush()
            con = sqlite3.connect(f.name)
            n = con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            con.close()
            if not n:
                raise ValueError("the database has no table in it")
    return True
