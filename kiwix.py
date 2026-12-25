"""📴 Offline Wikipedia with Kiwix (feature 301).

Kiwix makes downloadable copies of Wikipedia as single .zim files (from a few hundred MB for the "top articles, no
pictures" version to about 100 GB for everything). Put one on the Pi's SD card or an SSD, in ~/kiwix (or the folder in
KIWIX_DIR), and Pi AI can look things up with no internet: when Wikipedia can't be reached, or always, if you choose
"offline first" in Settings.

    pip install libzim          (the official Python reader for .zim files)

Downloads: https://library.kiwix.org (choose a "wikipedia_en_..." file; "nopic" or "mini" ones fit on small cards).
"""
import glob
import html
import os
import re

DIRS = [d for d in os.environ.get("KIWIX_DIR", os.path.expanduser("~/kiwix")).split(":") if d]
_open = {}


def files():
    out = []
    for d in DIRS:
        out += sorted(glob.glob(os.path.join(d, "*.zim")))
    return out


def available():
    try:
        import libzim  # noqa: F401
    except ImportError:
        return False
    return bool(files())


def _archive(path):
    from libzim.reader import Archive
    if path not in _open:
        _open[path] = Archive(path)
    return _open[path]


def info():
    """What's installed: [{"file", "title", "articles", "size_mb", "date"}]."""
    out = []
    for f in files():
        try:
            a = _archive(f)
            meta = lambda k: (a.get_metadata(k).decode("utf-8", "replace") if k in a.metadata_keys else "")
            out.append({"file": os.path.basename(f), "title": meta("Title") or os.path.basename(f), "articles": a.article_count,
                        "size_mb": round(os.path.getsize(f) / 1e6, 1), "date": meta("Date")})
        except Exception as e:
            out.append({"file": os.path.basename(f), "error": str(e)[:100]})
    return out


def text_of(raw_html):
    """An article's HTML → plain paragraphs (no tables, infobox, references or navigation)."""
    h = re.sub(r"(?is)<(script|style|table|sup|nav|figure|footer)\b.*?</\1>", " ", raw_html)
    paras = re.findall(r"(?is)<p\b[^>]*>(.*?)</p>", h) or [h]
    out = []
    for p in paras:
        t = html.unescape(re.sub(r"<[^>]+>", "", p))
        t = re.sub(r"\[\d+\]|\s+", " ", t).strip()
        if len(t) > 40:
            out.append(t)
    return "\n".join(out)


def find(words, most=3):
    """Articles matching the words: [(zim file, path, title)]. Full-text search if the .zim has an index, else titles."""
    from libzim.search import Query, Searcher
    from libzim.suggestion import SuggestionSearcher
    hits = []
    for f in files():
        a = _archive(f)
        paths = []
        try:
            if a.has_title_index:
                paths += list(SuggestionSearcher(a).suggest(words).get_results(0, most))
        except Exception:
            pass
        try:
            if a.has_fulltext_index:
                paths += list(Searcher(a).search(Query().set_query(words)).get_results(0, most))
        except Exception:
            pass
        seen = set()
        for p in paths:
            p = getattr(p, "path", p)                  # (newer libzim gives full-text results as objects with a .path)
            if p in seen:
                continue
            seen.add(p)
            try:
                e = a.get_entry_by_path(p)
                hits.append((f, p, e.title))
            except KeyError:
                pass
    return hits[:most]


def article(zim, path):
    """(title, plain text) of one article."""
    a = _archive(zim)
    e = a.get_entry_by_path(path)
    item = e.get_item()
    return e.title, text_of(bytes(item.content).decode("utf-8", "replace"))


def raw(zim_name, path):
    """An article's HTML (and its type), to show it in the browser at /api/kiwix."""
    for f in files():
        if os.path.basename(f) == zim_name:
            item = _archive(f).get_entry_by_path(path).get_item()
            return bytes(item.content), item.mimetype
    raise KeyError(path)
