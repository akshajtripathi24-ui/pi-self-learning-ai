"""🧪 A small, careful Python sandbox (features 261, 187, 71).

Code runs in a separate Python process with:
- a time limit (3 seconds of CPU, 5 seconds of wall time),
- a memory limit (256 MB), no new processes, and no files bigger than 1 MB,
- an empty, throw-away folder as its working folder,
- a check of the code BEFORE it runs: only safe modules (math, random, statistics…) can be imported,
  and nothing that opens files, the network or the system (open, exec, eval, __import__, os, sys,
  subprocess, socket, dunder tricks like __class__…).

Honest note: this isn't a perfect security sandbox (that needs containers). It blocks the usual ways
out, and it's meant for short school and robotics snippets typed by the people who use this Pi.
"""
import ast
import os
import re
import resource
import subprocess
import sys
import tempfile

SAFE_MODULES = {"math", "cmath", "random", "statistics", "itertools", "functools", "collections", "fractions", "decimal",
                "string", "re", "datetime", "time", "json", "heapq", "bisect", "operator", "textwrap", "calendar", "copy",
                "dataclasses", "enum", "typing", "array", "numbers", "unicodedata"}
BAD_NAMES = {"open", "exec", "eval", "compile", "__import__", "input", "breakpoint", "globals", "locals", "vars", "getattr",
             "setattr", "delattr", "memoryview", "help", "exit", "quit"}
BAD_ATTRS = {"os", "sys", "subprocess", "builtins", "inspect", "importlib", "io", "shutil", "socket", "pathlib", "posix", "ctypes",
             "types", "gc", "codecs", "f_globals", "gi_frame", "f_back", "tb_frame", "cr_frame", "ag_frame", "f_builtins", "modules", "loader"}
TIME_CPU, TIME_WALL, MEMORY = 3, 5, 256 * 1024 * 1024
MAX_OUT = 8000


def check(code):
    """Returns None if the code looks safe to run, or a short reason it won't be run."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return "syntax error on line %s: %s" % (e.lineno, e.msg)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] not in SAFE_MODULES:
                    return "it imports `%s` (only %s can be used here)" % (a.name, ", ".join(sorted(SAFE_MODULES)[:8]) + "…")
        elif isinstance(node, ast.ImportFrom):
            if (node.module or "").split(".")[0] not in SAFE_MODULES or node.level:
                return "it imports from `%s`" % (node.module or ".")
            bad = [a.name for a in node.names if a.name.startswith("_") or a.name in BAD_ATTRS]
            if bad:
                return "it imports `%s` from `%s`" % (bad[0], node.module)
        elif isinstance(node, ast.Name) and node.id in BAD_NAMES:
            return "it uses `%s`, which isn't allowed in the sandbox" % node.id
        elif isinstance(node, ast.Attribute) and (node.attr.startswith("_") or node.attr in BAD_ATTRS):   # (random._os, calendar.sys…)
            return "it uses `.%s`, which isn't allowed in the sandbox" % node.attr
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and "__" in node.value and re.search(r"__\w+__", node.value):
            return "it has a hidden name in a string"
    return None


def _limits():
    resource.setrlimit(resource.RLIMIT_CPU, (TIME_CPU, TIME_CPU))
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY, MEMORY))
    resource.setrlimit(resource.RLIMIT_FSIZE, (1 << 20, 1 << 20))
    try:
        resource.setrlimit(resource.RLIMIT_NPROC, (0, 0))
    except (ValueError, OSError):
        pass
    os.setsid()


def run(code, stdin=""):
    """Runs the code. Returns {"ok", "output", "error", "seconds", "blocked"}."""
    import time
    why = check(code)
    if why:
        return {"ok": False, "blocked": True, "output": "", "error": "Not run: " + why + ".", "seconds": 0}
    with tempfile.TemporaryDirectory(prefix="piai-sandbox-") as d:
        t = time.time()
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-c", code], input=stdin, capture_output=True, text=True, cwd=d,
                               timeout=TIME_WALL, preexec_fn=_limits, env={"PATH": "/usr/bin:/bin", "PYTHONIOENCODING": "utf-8"})
        except subprocess.TimeoutExpired:
            return {"ok": False, "blocked": False, "output": "", "error": "Stopped: it ran longer than %d seconds (an endless loop?)." % TIME_WALL,
                    "seconds": TIME_WALL}
        secs = round(time.time() - t, 2)
    out, err = p.stdout[:MAX_OUT], p.stderr.strip()
    if p.returncode < 0 or "MemoryError" in err:
        why = "it used more than 256 MB of memory" if "MemoryError" in err else "it used more than %d seconds of the Pi's time" % TIME_CPU
        return {"ok": False, "blocked": False, "output": out, "error": "Stopped: " + why + ".", "seconds": secs}
    if p.returncode:
        last = err.splitlines()[-1] if err else "it stopped with an error"
        line = re.findall(r'File "<string>", line (\d+)', err)
        return {"ok": False, "blocked": False, "output": out, "error": last + (" (line %s)" % line[-1] if line else ""), "seconds": secs}
    return {"ok": True, "blocked": False, "output": out + ("\n…(cut)" if len(p.stdout) > MAX_OUT else ""), "error": "", "seconds": secs}


def python_blocks(text):
    """The ```python code blocks in an answer."""
    return [m.group(1) for m in re.finditer(r"```(?:python|py)\s*\n(.*?)```", text or "", re.S)]


def needs_input(code):
    return bool(re.search(r"\binput\s*\(", code))
