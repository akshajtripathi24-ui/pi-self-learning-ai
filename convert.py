"""Turn a file into another format (features 590-591): "convert this to PDF", "turn this picture into a WebP".

    out = convert(name, data, target)      # -> (new name, bytes), checked by opening it again

Uses the tools on the Pi: pandoc (documents), LibreOffice (office files and PDFs), Pillow (pictures), pandas and SQLite
(data). For a format it can't make (like a Photoshop file), it says so and offers the closest one it can.
"""
import io
import json
import os
import re
import shutil
import subprocess
import tempfile

import makefiles

WORDS = {"pdf": "pdf", "word": "docx", "docx": "docx", "doc": "docx", "odt": "odt", "rtf": "rtf", "rich text": "rtf", "html": "html",
         "web page": "html", "webpage": "html", "epub": "epub", "e-book": "epub", "ebook": "epub", "markdown": "md", "md": "md",
         "text": "txt", "txt": "txt", "plain text": "txt", "latex": "tex", "tex": "tex",
         "excel": "xlsx", "xlsx": "xlsx", "ods": "ods", "csv": "csv", "spreadsheet": "xlsx", "json": "json", "database": "db",
         "sqlite": "db", "db": "db", "powerpoint": "pptx", "pptx": "pptx", "slides": "pptx", "odp": "odp",
         "png": "png", "jpg": "jpg", "jpeg": "jpg", "webp": "webp", "gif": "gif", "bmp": "bmp", "tiff": "tiff", "ico": "ico", "icon": "ico"}
CANT = {"psd": "a layered PNG", "photoshop": "a PNG", "ai": "an SVG", "illustrator": "an SVG", "indd": "a PDF", "indesign": "a PDF",
        "pages": "a Word document", "numbers": "an Excel file", "keynote": "a PowerPoint file", "dwg": "a PDF", "autocad": "a PDF",
        "heic": "a JPG", "mov": "an MP4 (not yet)", "mp4": "(videos aren't supported yet)", "mp3": "(audio isn't supported yet)"}
ASK = re.compile(r"\b(?:convert|turn|change|save|export|make|transform|give\s+me)\b.{0,40}?\b(?:into|to|as|in)\b\s+(?:an?\s+|the\s+)?\.?"
                 r"(%s)\b(?:\s+(?:file|format|document|picture|image))?" % "|".join(sorted(map(re.escape, list(WORDS) + list(CANT)), key=len, reverse=True)), re.I)

DOCS = {"docx", "odt", "rtf", "html", "htm", "epub", "md", "txt", "tex"}
SHEETS = {"xlsx", "ods", "csv", "tsv"}
DECKS = {"pptx", "odp"}
PICS = {"png", "jpg", "jpeg", "webp", "gif", "bmp", "tiff"}
PANDOC_IN = {"docx": "docx", "odt": "odt", "rtf": "rtf", "html": "html", "htm": "html", "epub": "epub", "md": "markdown",
             "txt": "markdown", "tex": "latex"}


def wanted(text):
    """The format asked for ("pdf", "png"...), "!psd" for one it can't make, or None."""
    m = ASK.search(text or "")
    if not m:
        return None
    w = m.group(1).lower()
    return WORDS.get(w) or "!" + w


def _ext(name):
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def convert(name, data, target):
    src = _ext(name)
    base = re.sub(r"\.[^.]+$", "", os.path.basename(name)) or "file"
    if target.startswith("!"):
        w = target[1:]
        raise ValueError("I can't make %s files. The closest I can make is %s." % (w.upper(), CANT.get(w, "a PDF")))
    if src == target or (src == "jpeg" and target == "jpg"):
        raise ValueError("That file is already a %s." % target.upper())
    out = None
    if src in PICS:
        out = _picture(data, target)
    elif src in SHEETS and target in ("json", "db"):
        out = _table(name, data, target, base)
    elif src == "json" and target in ("csv", "xlsx"):
        import pandas as pd
        df = pd.json_normalize(json.loads(data.decode("utf-8")))
        buf = io.BytesIO()
        df.to_csv(buf, index=False) if target == "csv" else df.to_excel(buf, index=False)
        out = buf.getvalue()
    elif src == "pdf" and target == "txt":
        with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
            f.write(data)
            f.flush()
            out = subprocess.run(["pdftotext", "-layout", f.name, "-"], capture_output=True, timeout=120).stdout
        if not out.strip():
            raise ValueError("That PDF has no text in it (it may be scanned pictures of pages).")
    elif src == "pdf":
        raise ValueError("Turning a PDF back into %s doesn't come out well (PDFs only store where letters go on the page). "
                         "I can give you its text instead: ask \"convert this to text\"." % target.upper())
    elif src in DOCS and target in DOCS - {"htm"}:
        out = _pandoc(data, PANDOC_IN[src], target)
    elif src in DOCS and target == "pdf":
        if src in ("docx", "odt", "rtf", "html", "htm", "txt"):
            out = makefiles.office_convert(data, src, "pdf")
        else:                                            # Markdown, LaTeX, EPUB: to Word first, then to PDF
            out = makefiles.office_convert(_pandoc(data, PANDOC_IN[src], "docx"), "docx", "pdf")
    elif src in SHEETS and target in SHEETS | {"pdf"}:
        out = makefiles.office_convert(data, src if src != "tsv" else "csv", {"csv": "csv:Text - txt - csv (StarCalc):44,34,76"}.get(target, target))
    elif src in DECKS and target in DECKS | {"pdf"}:
        out = makefiles.office_convert(data, src, target)
    if out is None:
        raise ValueError("I can't turn a %s file into %s yet." % (src.upper() or "file", target.upper()))
    new = "%s.%s" % (base, target)
    check(target, out)
    return new, out


def check(kind, data):
    """Open the new file again to make sure it works."""
    if kind == "pdf":
        if not data.startswith(b"%PDF-"):
            raise ValueError("the PDF didn't come out right")
    elif kind in PICS | {"ico"}:
        from PIL import Image
        Image.open(io.BytesIO(data)).verify()
    elif kind in ("csv", "txt", "md"):
        data.decode("utf-8")
    else:
        makefiles.verify(kind, data)


def _pandoc(data, src, target):
    if not shutil.which("pandoc"):
        raise ValueError("this needs pandoc on the Pi (bash setup-all.sh installs it)")
    to = {"tex": "latex", "md": "markdown", "txt": "plain"}.get(target, target)
    with tempfile.TemporaryDirectory() as d:
        inp, out = os.path.join(d, "in"), os.path.join(d, "out." + target)
        open(inp, "wb").write(data)
        r = subprocess.run(["pandoc", "-f", src, "-t", to, "-s", inp, "-o", out], capture_output=True, timeout=120)
        if r.returncode != 0:
            raise ValueError("pandoc couldn't convert it: " + r.stderr.decode("utf-8", "ignore")[-160:])
        return open(out, "rb").read()


def _picture(data, target):
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    buf = io.BytesIO()
    if target in ("jpg", "bmp", "pdf") and im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, "white")                 # (JPG has no see-through parts: put it on white)
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    if target == "ico":
        im.convert("RGBA").save(buf, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    elif target in ("png", "jpg", "webp", "gif", "bmp", "tiff", "pdf"):
        im.save(buf, format={"jpg": "JPEG"}.get(target, target.upper()), **({"quality": 90} if target in ("jpg", "webp") else {}))
    else:
        raise ValueError("I can't turn a picture into %s. I can make PNG, JPG, WebP, GIF, BMP, TIFF, ICO or PDF." % target.upper())
    return buf.getvalue()


def _table(name, data, target, base):
    import pandas as pd
    df = pd.read_excel(io.BytesIO(data)) if name.lower().endswith((".xlsx", ".ods")) else \
        pd.read_csv(io.StringIO(data.decode("utf-8-sig", "replace")), sep="\t" if name.lower().endswith(".tsv") else None, engine="python")
    df.columns = [re.sub(r"\W+", "_", str(c)).strip("_") or "column%d" % i for i, c in enumerate(df.columns, 1)]
    if target == "json":
        return df.to_json(orient="records", indent=2, force_ascii=False).encode("utf-8")
    import sqlite3
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "data.db")
        con = sqlite3.connect(p)
        df.to_sql(re.sub(r"\W+", "_", base).strip("_").lower() or "data", con, index=False)
        con.close()
        return open(p, "rb").read()
