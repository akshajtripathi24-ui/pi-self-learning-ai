"""Explain code line by line, and suggest fixes as a diff (feature 691).

The AI explains each numbered line as JSON; Python makes sure every line got an explanation, in order. For fixes, the AI
names the line and the new code; Python builds the diff (difflib) and, for Python code, checks the fixed version parses.
"""
import ast
import difflib
import re

EXPLAIN = re.compile(r"\b(?:explain|walk\s+me\s+through|what\s+does)\b.{0,40}\b(?:code|program|script|sketch|function|line\s+by\s+line|this)\b", re.I | re.S)
FIX = re.compile(r"\b(?:fix|debug|bugs?|what'?s\s+wrong|why\s+(?:doesn'?t|won'?t|isn'?t)|error)\b", re.I)
CODE_FILES = (".py", ".ino", ".c", ".cpp", ".h", ".js", ".ts", ".java", ".rs", ".go", ".rb", ".php", ".sh", ".html", ".css", ".txt")
MAX_LINES = 60

EXPLAIN_SCHEMA = {"type": "object", "properties": {"language": {"type": "string"}, "overview": {"type": "string"}, "lines": {"type": "array", "items": {
    "type": "object", "properties": {"line": {"type": "integer", "minimum": 1}, "code": {"type": "string"}, "explain": {"type": "string"}},
    "required": ["line", "code", "explain"]}}},
    "required": ["language", "overview", "lines"]}
FIX_SCHEMA = {"type": "object", "properties": {"language": {"type": "string"}, "fixes": {"type": "array", "maxItems": 6, "items": {
    "type": "object", "properties": {"line": {"type": "integer", "minimum": 1}, "new_code": {"type": "string"}, "why": {"type": "string"}},
    "required": ["line", "new_code", "why"]}}}, "required": ["language", "fixes"]}


def find_code(text):
    """Code from a message: a ``` block, or the lines after the request if they look like code."""
    m = re.search(r"```[\w+-]*\n?(.*?)```", text or "", re.S)
    if m and m.group(1).strip():
        return m.group(1).rstrip("\n")
    lines = (text or "").split("\n")
    body = [l for l in lines[1:] if l.strip()]
    if len(body) >= 2 and sum(bool(re.search(r"[;{}()=]|^\s*(?:def|for|if|while|return|import|#include|void|int|print)\b", l)) for l in body) >= len(body) / 2:
        return "\n".join(lines[1:]).strip("\n")
    return None


def numbered(code):
    """The code with real line numbers (blank lines left out, so the AI doesn't count them)."""
    lines = code.split("\n")[:MAX_LINES]
    return "\n".join("%d| %s" % (i + 1, l) for i, l in enumerate(lines) if l.strip()), lines


def syntax_problem(code, language=""):
    """For Python: the syntax error Python itself finds, as (line, message), or None."""
    if language and not re.search(r"python", language, re.I):
        return None
    if not language and not re.search(r"^\s*(?:def|import|print\(|for .+:|if .+:)", code, re.M):
        return None
    try:
        ast.parse(code)
    except SyntaxError as e:
        return e.lineno, e.msg
    return None


def explain_table(lines, result):
    """A table with every non-blank line and what it does. Missing explanations are marked, not invented."""
    said = {}
    norm = lambda t: re.sub(r"\s+", "", t or "")
    for x in result.get("lines", []):                     # match each explanation to its line by the CODE it quotes
        quoted = norm(x.get("code"))                       # (a small AI often miscounts line numbers)
        match = [i for i, l in enumerate(lines, 1) if quoted and norm(l) == quoted and i not in said]
        if not match and quoted:
            close = [(difflib.SequenceMatcher(a=quoted, b=norm(l)).ratio(), i) for i, l in enumerate(lines, 1) if l.strip() and i not in said]
            close = [c for c in close if c[0] >= 0.85]
            match = [max(close)[1]] if close else []
        n = min(match, key=lambda i: abs(i - x["line"])) if match else None
        if n:
            said[n] = x["explain"].strip()
    rows, missing = [], 0
    for i, l in enumerate(lines, 1):
        if not l.strip():
            continue
        e = said.get(i)
        if not e and re.fullmatch(r"\s*[}\])]+;?\s*", l):       # a closing bracket on its own: Python can say what it does
            e = "Closes the block that the matching bracket above opened."
        if not e:
            missing += 1
            e = "*(not explained)*"
        code = l.strip().replace("|", "\\|").replace("`", "'")
        rows.append("| %d | `%s` | %s |" % (i, code[:70] + ("…" if len(code) > 70 else ""), e.replace("|", "/").replace("\n", " ")))
    text = "🧑‍🏫 **%s**: %s\n\n| Line | Code | What it does |\n|---|---|---|\n%s" % (result.get("language", "Code"), result.get("overview", ""), "\n".join(rows))
    if missing:
        text += "\n\n*%d line%s the AI didn't explain %s marked, not guessed.*" % (missing, "" if missing == 1 else "s", "is" if missing == 1 else "are")
    return text


def apply_fixes(lines, result, language=""):
    """The fixed code as a diff. Only real line numbers are used; for Python, the fixed code must parse."""
    new = list(lines)
    notes, used = [], set()
    for f in result.get("fixes", []):
        n = f["line"]
        if not 1 <= n <= len(lines) or n in used or f["new_code"].strip() == lines[n - 1].strip():
            continue
        indent = re.match(r"\s*", lines[n - 1]).group(0)
        new[n - 1] = indent + f["new_code"].strip() if not f["new_code"].startswith((" ", "\t")) else f["new_code"].rstrip()
        used.add(n)
        notes.append("- **Line %d:** %s" % (n, f["why"].strip()))
    if not used:
        return None, "I didn't find anything to change in it."
    diff = "\n".join(difflib.unified_diff(lines, new, "before", "after", lineterm="", n=1))
    check = ""
    if re.search(r"python", language, re.I) or (not language and re.search(r"^\s*(?:def|import|print\()", "\n".join(lines), re.M)):
        try:
            ast.parse("\n".join(new))
            check = "\n\n✅ *Python checked: the fixed code has no syntax errors (it wasn't run, so test it yourself).*"
        except SyntaxError as e:
            check = "\n\n⚠️ *Python found a syntax error in the suggested fix (line %s), so don't use it as it is.*" % e.lineno
    return new, "🔧 **Suggested fixes:**\n%s\n\n```diff\n%s\n```%s" % ("\n".join(notes), diff, check)
