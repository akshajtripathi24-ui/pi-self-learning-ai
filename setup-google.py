"""Sets up Google search, so the Chat tab looks things up on Google (through Google's Gemini API) instead of Wikipedia.

    cd ~/selflearning && python3 setup-google.py

You need a free API key from Google AI Studio (aistudio.google.com, "Get API key"). Google's terms say you must be 18 or
older to use it, so ask a parent to make the key. It does a test search first, and only saves the key if that works.
Then it restarts the AI, so it's used straight away (and so the running AI can't save its old settings over it).
"""
import getpass
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import google  # noqa: E402

SETTINGS_FILE = os.path.join(HERE, "config.json")


def service_running():
    try:
        return subprocess.run(["systemctl", "is-active", "--quiet", "selflearning"]).returncode == 0
    except OSError:
        return False


def load():
    try:
        with open(SETTINGS_FILE) as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save(settings):
    running = service_running()
    if running:
        print("\nPausing the AI while the settings are saved (it may ask for your Pi password)...")
        subprocess.run(["sudo", "systemctl", "stop", "selflearning"], check=True)
    tmp = SETTINGS_FILE + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(settings, f, indent=1)
    os.chmod(tmp, 0o600)                                     # only you can read it: it holds the key
    os.replace(tmp, SETTINGS_FILE)
    if running:
        subprocess.run(["sudo", "systemctl", "start", "selflearning"], check=True)
        print("Saved, and the AI is running again.")
    else:
        print("Saved. Start the AI to use it.")


def main():
    print(__doc__.split("\n\n")[0].strip())
    print("You need a free API key from aistudio.google.com (\"Get API key\"). Google's terms say you must be 18 or older,")
    print("so ask a parent to make it. Press Ctrl + C to stop at any time.\n")
    try:
        settings = load()
    except ValueError:
        print("config.json has a mistake in it, so I didn't change it. Send a picture of it: nano config.json")
        return 1
    if len(sys.argv) > 1 and sys.argv[1] in ("off", "--off"):
        settings.pop("google_api_key", None)
        save(settings)
        print("Google search is off. The chat looks things up on Wikipedia.")
        return 0

    key = getpass.getpass("The API key (it starts with AIza, hidden as you type): ").strip()
    if not key.startswith("AIza") or len(key) < 30:
        print("  Note: Google's API keys usually start with \"AIza\" and are 39 characters. This one is %d characters,"
              " so check it if the test fails." % len(key))
    print("\nTesting it with a Google search (\"Who won the 2026 FIFA World Cup?\")...")
    try:
        found = google.search("Who won the 2026 FIFA World Cup?", dict(settings, google_api_key=key))
    except google.GoogleError as e:
        print("\nThe test search didn't work, so nothing was saved.")
        print({"key": "  Google says the key isn't right. Copy it again from aistudio.google.com (the whole key).",
               "limit": "  Google says too many searches. Wait a minute and try again, or try again tomorrow.",
               "offline": "  It couldn't reach Google. Is the Pi online?",
               "other": "  Google didn't answer properly."}[e.why])
        print("  Google said: %s" % e.detail[:300])
        return 1
    if not found:
        print("\nGoogle answered, but without a search, so nothing was saved. Try again in a minute.")
        return 1
    print("It works! Google found: %s" % found["text"][:300])
    print("From: %s" % (", ".join(s["title"] for s in found["sources"]) or "(no websites listed)"))
    settings["google_api_key"] = key
    settings.pop("search", None)
    save(settings)
    print("\nDone! The Chat tab now searches Google. Never show the key in a video or a screenshot.")
    print("To switch Google off again:  python3 setup-google.py off")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Nothing was changed.")
        sys.exit(1)
