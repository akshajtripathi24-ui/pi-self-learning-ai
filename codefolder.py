"""👩‍💻 A coding helper for your project folders on the Pi (feature 654), a bit like Claude Code.

The Pi's owner adds folders (inside their home folder) in Settings. Then, in a chat:

    /code robot files          the folder's files
    /code robot show main.py   one file, with line numbers
    /code robot test           runs the tests (pytest, or `python3 -m unittest`, or `npm test`) and shows the result
    /code robot fix            runs the tests; if one fails, finds the line in your code from the error, and proposes a fix
    /code robot <a request>    proposes a change to the file it names ("/code robot add a docstring to move() in drive.py")

A proposed change is shown as a diff and is only written when you press ✅ Apply. The old file is kept as a .bak, and
the tests run again. Nothing runs or changes outside the folder, and tests stop after 60 seconds.
"""
import difflib
import json
import os
import re
import shutil
import subprocess
import threading

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "build", "dist", ".mypy_cache", ".pytest_cache"}
CODE = (".py", ".js", ".ts", ".ino", ".c", ".cpp", ".h", ".html", ".css", ".json", ".md", ".txt", ".toml", ".yaml", ".yml", ".sh")
NAME = re.compile(r"^[a-z][a-z0-9_-]{1,20}$")


class Folders:
    def __init__(self, path, home=None):
        self.path, self.lock, self.home = path, threading.Lock(), os.path.realpath(home or os.path.expanduser("~"))
        try:
            with open(path) as f:
                self.items = json.load(f)
        except (OSError, ValueError):
            self.items = {}

    def _save(self):
        with open(self.path + ".tmp", "w") as f:
            json.dump(self.items, f)
        os.replace(self.path + ".tmp", self.path)

    def add(self, name, folder):
        name = str(name).strip().lower()
        if not NAME.match(name):
            raise ValueError("A name is 2-21 small letters, numbers, - or _ (you'll type /code %s ...)." % (name or "name"))
        real = os.path.realpath(os.path.expanduser(str(folder).strip()))
        if not os.path.isdir(real):
            raise ValueError("There's no folder at %s." % folder)
        if not real.startswith(self.home + os.sep) or real == self.home:
            raise ValueError("Only folders inside your home folder (%s) can be added, not the home folder itself." % self.home)
        with self.lock:
            self.items[name] = real
            self._save()

    def remove(self, name):
        with self.lock:
            self.items.pop(name, None)
            self._save()

    def list(self):
        with self.lock:
            return [{"name": k, "path": v} for k, v in sorted(self.items.items())]

    def root(self, name):
        return self.items.get(name)


def inside(root, rel):
    """The full path of a file in the folder, or None if it would leave it (like ../../etc/passwd)."""
    p = os.path.realpath(os.path.join(root, rel))
    return p if p.startswith(root + os.sep) else None


def files(root, most=300):
    out = []
    for d, dirs, fs in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS and not x.startswith("."))
        for f in sorted(fs):
            if f.endswith(CODE) and not f.endswith(".bak"):
                out.append(os.path.relpath(os.path.join(d, f), root))
                if len(out) >= most:
                    return out
    return out


def show(root, rel, most=400):
    p = inside(root, rel)
    if not p or not os.path.isfile(p):
        raise ValueError("There's no file called %s in that folder." % rel)
    with open(p, encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    return lines[:most], len(lines)


def test_command(root):
    if os.path.exists(os.path.join(root, "package.json")):
        return ["npm", "test", "--silent"]
    has_pytest = shutil.which("pytest") or subprocess.run(["python3", "-c", "import pytest"], capture_output=True).returncode == 0
    tests = [f for f in files(root) if re.search(r"(^|/)(test_\w+|\w+_test)\.py$", f)]
    if tests and has_pytest:
        return ["python3", "-m", "pytest", "-q", "-x", "--no-header", "-p", "no:cacheprovider"]
    if tests:
        return ["python3", "-m", "unittest", "discover", "-q"]
    return None


def run_tests(root, timeout=60):
    """{"ok", "output", "command"} (ok None: no tests found)."""
    cmd = test_command(root)
    if not cmd:
        return {"ok": None, "output": "No tests found (files named test_something.py, or a package.json with a test script).", "command": None}
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout, env=env)
        out = (p.stdout + p.stderr).strip()
        return {"ok": p.returncode == 0, "output": out[-3000:], "command": " ".join(cmd)}
    except subprocess.TimeoutExpired:
        return {"ok": False, "output": "The tests took longer than %d seconds, so they were stopped." % timeout, "command": " ".join(cmd)}


def failing_spot(root, output):
    """(file, line) in YOUR code from a test failure (the last place in the folder that isn't a test file), or (None, None)."""
    spots = []
    for m in re.finditer(r'(?:File "([^"]+)", line (\d+)|^([\w./-]+\.py):(\d+):)', output, re.M):
        f, ln = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        full = os.path.realpath(os.path.join(root, f))
        if full.startswith(root + os.sep) and os.path.exists(full):
            spots.append((os.path.relpath(full, root), int(ln)))
    mine = [x for x in spots if not re.search(r"(^|/)test_|_test\.py$", x[0])]
    if mine:
        return mine[-1]
    # only the test's own line: the bug is in a function it called that gave a wrong answer ("assert add(2, 3) == 5").
    # Find where those functions are written in your code
    called = re.findall(r"\b([A-Za-z_]\w*)\s*\(", " ".join(re.findall(r"^>\s+(.*)$|^E\s+.*where .*?= (\w+\(.*)$", output, re.M) and
                                                     [a or b for a, b in re.findall(r"^>\s+(.*)$|^E\s+.*where .*?= (\w+\(.*)$", output, re.M)]))
    for name in [c for c in called if c not in ("assert", "print", "len", "str", "int", "float", "list", "dict", "set", "range")]:
        for rel in files(root):
            if rel.endswith(".py") and not re.search(r"(^|/)test_|_test\.py$", rel):
                with open(os.path.join(root, rel), encoding="utf-8", errors="replace") as f:
                    for i, line in enumerate(f, 1):
                        if re.match(r"\s*def\s+%s\s*\(" % re.escape(name), line):
                            return rel, i
    return (spots or [(None, None)])[-1]


def diff(rel, old, new):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), "a/" + rel, "b/" + rel, n=2))


def apply(root, rel, new_text):
    p = inside(root, rel)
    if not p or not os.path.isfile(p):
        raise ValueError("That file isn't in the folder any more.")
    shutil.copy2(p, p + ".bak")                          # (the old version is kept, just in case)
    with open(p, "w", encoding="utf-8") as f:
        f.write(new_text)


def try_change(root, rel, new_text, timeout=60):
    """Runs the tests on a COPY of the folder with the change made, so you know before applying it. None if it's too big."""
    import tempfile
    size = sum(os.path.getsize(os.path.join(root, f)) for f in files(root, 2000))
    if size > 30_000_000:
        return None
    with tempfile.TemporaryDirectory() as d:
        dst = os.path.join(d, "copy")
        shutil.copytree(root, dst, ignore=shutil.ignore_patterns(*SKIP_DIRS - {"node_modules"}))
        with open(os.path.join(dst, rel), "w", encoding="utf-8") as f:
            f.write(new_text)
        return run_tests(dst, timeout)
