"""⬆️ Updating Pi AI from GitHub (feature 456), and 🪝 hooks (feature 659).

Update: only the Pi's owner (the first account made on this Pi), only from the home network.
1. "Check for updates" runs `git fetch` and lists the new commits (what changed), without changing anything.
2. "Update now" runs `git pull --ff-only` (it never overwrites changes you made yourself: if you changed a file, it stops
   and says so), then Pi AI restarts itself (systemd starts it again).

Hooks: your own scripts that run when something happens. Put an executable script in ~/.pi-ai/hooks/ named after the
event: chat-finished, file-uploaded, picture-made or training-version. It gets details as environment variables
(PI_EVENT, PI_TITLE, PI_NAME...), never your chat's words. Each hook has 20 seconds; what it prints goes to the log.
Only the Pi's owner can put files in that folder, so only scripts you trust run. Nothing runs if the folder is empty.
"""
import os
import re
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOOKS = os.path.expanduser(os.environ.get("PI_HOOKS", "~/.pi-ai/hooks"))
EVENTS = ("chat-finished", "file-uploaded", "picture-made", "training-version")


def _git(*args, timeout=60):
    try:
        r = subprocess.run(["git", "-C", HERE] + list(args), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, "", str(e)
    return r.returncode, r.stdout.rstrip(), r.stderr.strip()     # (rstrip: "git status" lines start with a space that matters)


def version():
    code, out, _ = _git("log", "-1", "--format=%h|%cs|%s")
    if code or "|" not in out:
        return None
    h, d, s = out.split("|", 2)
    return {"commit": h, "date": d, "title": s[:120]}


def check(fetch=True):
    """What an update would bring, without changing anything (fetch=False: only what's already known, no internet)."""
    if not os.path.isdir(os.path.join(HERE, ".git")):
        return {"error": "This copy of Pi AI wasn't installed with git, so it can't update itself. Reinstall it with git clone."}
    if fetch:
        code, _, err = _git("fetch", "--quiet", "origin")
        if code:
            return {"error": "Couldn't reach GitHub: %s" % (err.splitlines() or ["no internet?"])[-1][:200]}
    code, branch, _ = _git("rev-parse", "--abbrev-ref", "HEAD")
    if not branch or branch == "HEAD":                     # (trying an older version: compare with the newest on main)
        branch = "main"
    code, out, _ = _git("log", "--format=%h|%cs|%s", "HEAD..origin/%s" % branch)
    new = [dict(zip(("commit", "date", "title"), l.split("|", 2))) for l in out.splitlines() if l.count("|") >= 2][:40]
    code, changed, _ = _git("status", "--porcelain", "--untracked-files=no")
    code, b, _ = _git("rev-parse", "--abbrev-ref", "HEAD")
    return {"current": version(), "new": new, "checked": fetch, "local_changes": [l[3:] for l in changed.splitlines()][:20],
            "older": b == "HEAD"}


def update():
    """git pull --ff-only. Returns (ok, message)."""
    st = check()
    if st.get("error"):
        return False, st["error"]
    if st["local_changes"]:
        return False, "You changed %s on the Pi yourself, so it didn't update (that would overwrite your changes). Commit or undo them first." % ", ".join(st["local_changes"][:5])
    if not st["new"]:
        return False, "Already up to date."
    code, out, err = _git("pull", "--ff-only", "--quiet", timeout=180)
    if code:
        return False, "The update didn't work: %s" % (err.splitlines() or ["unknown error"])[-1][:200]
    return True, "Updated to %s (%d new change%s). Pi AI restarts in a few seconds." % (version()["commit"], len(st["new"]), "" if len(st["new"]) == 1 else "s")


# ---------------------------------------------------------------- 🕰️ trying an older version (feature 448)
def versions(n=15):
    """The newest versions on main (the version you're on is marked)."""
    code, here, _ = _git("rev-parse", "--short", "HEAD")
    code, out, _ = _git("log", "--format=%h|%cs|%s", "-n", str(n), "origin/main" if _git("rev-parse", "--verify", "-q", "origin/main")[0] == 0 else "main")
    return [dict(zip(("commit", "date", "title"), l.split("|", 2)), current=l.split("|")[0] == here) for l in out.splitlines() if l.count("|") >= 2]


def switch(commit):
    """Goes to an older version ("newest" goes back to main). Your own changes are never overwritten."""
    if not os.path.isdir(os.path.join(HERE, ".git")):
        return False, "This copy of Pi AI wasn't installed with git."
    code, changed, _ = _git("status", "--porcelain", "--untracked-files=no")
    if changed.strip():
        return False, "You changed files on the Pi yourself, so it didn't switch (that would overwrite your changes)."
    if commit == "newest":
        code, _, err = _git("checkout", "--quiet", "main")
        if code == 0:
            code, _, err = _git("pull", "--ff-only", "--quiet", timeout=180)
        return (code == 0, "Back on the newest version (%s). Pi AI restarts in a few seconds." % (version() or {}).get("commit") if code == 0 else "That didn't work: %s" % err[-200:])
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit or "") or commit not in [v["commit"] for v in versions(40)]:
        return False, "That isn't one of the recent versions."
    code, _, err = _git("checkout", "--quiet", commit)
    if code:
        return False, "That didn't work: %s" % err[-200:]
    return True, "Now trying version %s. Pi AI restarts in a few seconds. Press \"Back to the newest\" when you're done." % commit


def restart_soon(before=None):
    """Restarts this program (systemd keeps it running; if it was started by hand, it starts itself again)."""
    def go():
        time.sleep(2)
        if before:
            try:
                before()
            except Exception:
                pass
        os.execv(sys.executable, [sys.executable] + sys.argv)
    threading.Thread(target=go, daemon=True).start()


# ---------------------------------------------------------------- 🪝 hooks
def hooks():
    try:
        return sorted(f for f in os.listdir(HOOKS) if os.path.splitext(f)[0] in EVENTS and os.access(os.path.join(HOOKS, f), os.X_OK))
    except OSError:
        return []


RUNS = []


def fire(event, **info):
    """Runs the hook for this event, if there is one, in the background."""
    if event not in EVENTS:
        return
    found = [f for f in hooks() if os.path.splitext(f)[0] == event]
    if not found:
        return
    env = dict(os.environ, PI_EVENT=event, **{"PI_" + k.upper(): re.sub(r"[\x00-\x1f]", " ", str(v))[:200] for k, v in info.items()})

    def run():
        t0 = time.time()
        try:
            r = subprocess.run([os.path.join(HOOKS, found[0])], env=env, capture_output=True, text=True, timeout=20, cwd=HOOKS)
            res = {"event": event, "ok": r.returncode == 0, "out": (r.stdout + r.stderr).strip()[-300:], "code": r.returncode}
        except subprocess.TimeoutExpired:
            res = {"event": event, "ok": False, "out": "stopped after 20 seconds", "code": None}
        except OSError as e:
            res = {"event": event, "ok": False, "out": str(e)[:200], "code": None}
        res["time"], res["seconds"] = time.time(), round(time.time() - t0, 1)
        RUNS.insert(0, res)
        del RUNS[20:]
        print(time.strftime("%Y-%m-%d %H:%M:%S"), "🪝 hook %s: %s" % (event, "ok" if res["ok"] else "failed: " + res["out"][:120]), flush=True)
    threading.Thread(target=run, daemon=True).start()
