"""📓 Your own projects as a knowledge source (features 312, 313).

It reads the Markdown, HTML, text, subtitle (.srt) and Word files in your project folders on the Pi: their READMEs, guides and build logs, and project
pages. "How did I fix the servo stutter?" then finds the build-log entry and answers from it, saying which file it's from.

Which folders: KNOWLEDGE_DIRS in the environment (folders separated by ":"), or by default this app's own folder and
every project folder next to it (like ~/selflearning, ~/iss-tracker…), plus ~/my-projects if it's there.
Only .md, .html, .txt, .srt and .docx files (like Robotics Decoded scripts), up to 300 files and 2 MB each, and it never leaves those folders. Nothing is sent anywhere.
"""
import html
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ASKS = re.compile(r"\b(?:how\s+did\s+I|when\s+did\s+I|did\s+I\s+(?:ever\s+)?(?:fix|have|build|make|solve)|what\s+(?:problems?|bugs?)\s+did\s+I|"
                  r"what\s+did\s+I\s+(?:do|change|use|learn|build|make)|(?:in|from)\s+my\s+(?:build\s*logs?|projects?|project\s+pages?|guides?|readmes?|notes)|"
                  r"my\s+build\s*logs?|why\s+did\s+I\s+(?:change|use|switch|pick|choose))\b", re.I)
STOP = set("a an the and or of to in on for with my i did do does how what when why was were is are it its this that from at by "
           "about into me we you your be been have has had can could would should which who whom there their they them so as "
           "if then than but not no yes up out get got make made fix fixed build built use used".split())
_index = {"at": 0, "sections": [], "dirs": ()}


def folders():
    env = os.environ.get("KNOWLEDGE_DIRS")
    if env:
        return [d for d in env.split(":") if os.path.isdir(d)]
    out = [HERE]
    parent = os.path.dirname(HERE)
    try:
        for name in sorted(os.listdir(parent)):
            p = os.path.join(parent, name)
            if p != HERE and os.path.isdir(p) and not name.startswith(".") and (
                    os.path.isdir(os.path.join(p, ".git")) or os.path.isdir(os.path.join(p, "docs"))):
                out.append(p)
    except OSError:
        pass
    mine = os.path.expanduser("~/my-projects")
    if os.path.isdir(mine) and mine not in out:
        out.append(mine)
    return out


def _files(root):
    n = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("node_modules", "__pycache__", "venv", ".venv", "data", "bench")]
        if dirpath.count(os.sep) - root.count(os.sep) > 3:
            dirnames[:] = []
        for f in sorted(filenames):
            if f.lower().endswith((".md", ".html", ".txt", ".srt", ".docx")):
                p = os.path.join(dirpath, f)
                try:
                    if os.path.getsize(p) <= 2_000_000:
                        yield p
                        n += 1
                except OSError:
                    pass
            if n >= 300:
                return


def _sections(path, root):
    try:
        raw = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return []
    project = os.path.basename(root)
    rel = os.path.relpath(path, root)
    if path.lower().endswith(".docx"):                     # 🎬 your video scripts and Word notes (feature 314)
        try:
            import docx
            d = docx.Document(path)
            raw = "\n".join(("## " if p.style.name.lower().startswith("heading") else "") + p.text for p in d.paragraphs)
        except Exception:
            return []
    elif path.lower().endswith(".srt"):                    # subtitles: the words only, in paragraphs of about 8 lines
        lines = [l.strip() for l in raw.splitlines() if l.strip() and not re.match(r"^\d+$|^\d\d:\d\d:\d\d", l.strip())]
        raw = "\n\n".join(" ".join(lines[i:i + 8]) for i in range(0, len(lines), 8))
    if path.lower().endswith(".html"):
        raw = re.sub(r"(?is)<(script|style|nav|footer)\b.*?</\1>", " ", raw)
        raw = re.sub(r"(?i)<h([1-4])[^>]*>", lambda m: "\n" + "#" * int(m.group(1)) + " ", raw)
        raw = re.sub(r"(?i)<(?:br|/p|/li|/div|/tr)\s*/?>", "\n", raw)
        raw = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    out, head, buf = [], rel, []
    for line in raw.split("\n"):
        m = re.match(r"^\s*(#{1,4})\s+(.+)$", line)
        if m:
            if " ".join(buf).strip():
                out.append({"project": project, "file": rel, "heading": head, "text": re.sub(r"[ \t]+", " ", "\n".join(buf)).strip()})
            head, buf = m.group(2).strip()[:120], []
        else:
            buf.append(line)
    if " ".join(buf).strip():
        out.append({"project": project, "file": rel, "heading": head, "text": re.sub(r"[ \t]+", " ", "\n".join(buf)).strip()})
    for s in out:
        s["log"] = bool(re.search(r"build[-_ ]?log", rel, re.I))
        s["words"] = _words(s["heading"] + " " + s["text"])
        s["wordset"] = set(s["words"])
    return out


def _stem(w):
    for end in ("ing", "ed", "es", "s"):
        if len(w) > len(end) + 3 and w.endswith(end):
            return w[: -len(end)]
    return w


def _words(text):
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOP and len(w) > 1]


def index(force=False):
    dirs = tuple(folders())
    if force or dirs != _index["dirs"] or time.time() - _index["at"] > 600:
        secs = []
        for root in dirs:
            for p in _files(root):
                secs += _sections(p, root)
        _index.update(at=time.time(), sections=secs, dirs=dirs)
    return _index["sections"]


def search(question, n=3):
    """The sections that best match (BM25, the usual search-engine scoring: rare words and repeated words count more)."""
    import math
    from collections import Counter
    want = set(_words(question))
    secs = index()
    if not want or not secs:
        return []
    avg = sum(len(s["words"]) for s in secs) / len(secs)
    df = {w: sum(1 for s in secs if w in s["wordset"]) for w in want}
    idf = {w: math.log(1 + (len(secs) - df[w] + 0.5) / (df[w] + 0.5)) for w in want}
    best_possible = sum(idf.values()) * 2.2
    scored = []
    for s in secs:
        if not want & s["wordset"]:
            continue
        tf = Counter(w for w in s["words"] if w in want)
        L = len(s["words"])
        score = sum(idf[w] * tf[w] * 2.2 / (tf[w] + 1.2 * (0.6 + 0.4 * L / avg)) for w in tf)
        score += 0.3 * sum(idf[w] for w in want & set(_words(s["heading"])))
        score *= 1.15 if s["log"] else 1
        score *= 0.5 if re.search(r"plan|todo|roadmap", s["file"], re.I) else 1     # (plans aren't what you did)
        scored.append((score / best_possible, s))
    scored.sort(key=lambda x: -x[0])
    return [s for score, s in scored if score >= 0.25][:n]


def note(sections, question="", most=3500):
    """The text for the AI: for long sections, only the paragraphs that match the question best (in their order)."""
    want = set(_words(question))
    parts, used = [], 0
    for s in sections:
        t = s["text"]
        room = max(500, (most - used) // max(1, len(sections) - len(parts)))
        if len(t) > room and want:
            paras = [p for p in re.split(r"\n\s*\n|\n(?=\s*(?:[-*]|\d+\.|\*\*))", t) if p.strip()]
            ranked = sorted(range(len(paras)), key=lambda i: -len(want & set(_words(paras[i]))))
            keep, n = set(), 0
            for i in ranked:
                if n + len(paras[i]) > room:
                    continue
                keep.add(i)
                n += len(paras[i])
            t = "\n".join(paras[i] for i in sorted(keep))
        t = t[:room]
        parts.append('From "%s" (%s, in the %s project):\n%s' % (s["heading"], s["file"], s["project"], t))
        used += len(t)
    return "\n\n".join(parts)


def asks(question):
    return bool(ASKS.search(question))


def fix_quote(section, most=650):
    """The build log's own words for what was done: its "Fix:" part (or "Problem"/"Why" if there's no fix), cut at a sentence."""
    t = section["text"]
    m = re.search(r"\*\*(?:Fix(?:es)?|Fixed|Solution|What I did)[^*]*:?\*\*:?\s*(.+?)(?=\n\*\*(?:Tested|Test|Result|Not tested)|\Z)", t, re.S | re.I)
    if not m:
        return None
    q = re.sub(r"\n{2,}", "\n", m.group(1).strip())
    if len(q) > most:
        cut = q[:most]
        q = cut[:max(cut.rfind(". "), cut.rfind(".\n")) + 1] or cut
        q += " …"
    return q
