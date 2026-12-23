# 🔁 Every file type: making files and converting them

## Making files
Ask for a file in plain words, like "make an e-book about volcanoes" or "make a SQLite database of my classes". The AI writes the content, and the Pi turns it into the real file. Every file is **opened again to check it works** before you get it.

| Ask for | You get | Made with |
|---|---|---|
| a Word document | `.docx` | python-docx |
| a PDF | `.pdf` | ReportLab |
| an Excel spreadsheet | `.xlsx`, with working total formulas | openpyxl |
| a PowerPoint / slides | `.pptx` | python-pptx |
| an e-book / EPUB | `.epub`, one chapter per heading | pandoc |
| a LibreOffice document / spreadsheet / slides | `.odt` / `.ods` / `.odp` | pandoc and LibreOffice |
| a rich text file | `.rtf` | pandoc |
| a LaTeX document | `.tex`, with math | pandoc |
| an HTML file | `.html` | pandoc |
| a database | `.db` (SQLite), with number columns stored as numbers | Python's sqlite3 |
| a JSON / CSV / Markdown / text file | `.json` / `.csv` / `.md` / `.txt` | Python |
| a 3D model | `.stl` and `.scad` | OpenSCAD ([guide](12-images-and-files.md)) |
| a circuit board | the full factory ZIP | KiCad ([guide](14-circuit-boards.md)) |
| a picture | `.png` | SD-Turbo ([guide](12-images-and-files.md)) |

## Converting a file you attach
Attach a file (📎) and say what to turn it into:
```
Convert this to PDF
Turn this into a Word document
Save this spreadsheet as a database
Make this picture an icon
```

| From | To |
|---|---|
| Word, ODT, RTF, HTML, EPUB, Markdown, text, LaTeX | any of those, or PDF |
| Excel, ODS, CSV | each other, PDF, JSON or a SQLite database |
| PowerPoint, ODP | each other, or PDF |
| PNG, JPG, WebP, GIF, BMP, TIFF | each other, an icon (ICO) or PDF |
| JSON | CSV or Excel |
| PDF | text |

**Honest about what it can't do:**
- PDF to Word doesn't come out well, because a PDF only stores where letters go on the page. It offers the text instead.
- For formats it can't make, like a Photoshop file, it says so and suggests the closest one (a PNG).
- Videos and audio aren't supported yet.

## Set it up on the Pi
`bash setup-all.sh` installs pandoc and LibreOffice (about 400 MB).
