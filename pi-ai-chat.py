#!/usr/bin/env python3
"""Chat with Pi AI from a terminal (feature 439).

    python3 pi-ai-chat.py                       (asks for the address and key the first time, and remembers them)
    PIAI_KEY=piai-... python3 pi-ai-chat.py

Type your question and press Enter. /new starts a new conversation, /quit leaves.
"""
import json
import os
import sys

from piai_client import PiAI, PiAIError

CONF = os.path.expanduser("~/.config/pi-ai-chat.json")


def settings():
    conf = {}
    if os.path.exists(CONF):
        with open(CONF) as f:
            conf = json.load(f)
    url = os.environ.get("PIAI_URL") or conf.get("url") or input("Pi AI address [http://127.0.0.1:8100]: ").strip() or "http://127.0.0.1:8100"
    key = os.environ.get("PIAI_KEY") or conf.get("key") or input("API key (Settings → API keys): ").strip()
    if not key.startswith("piai-"):
        sys.exit("That doesn't look like a Pi AI key (they start with piai-).")
    if not os.environ.get("PIAI_KEY") and conf.get("key") != key:
        os.makedirs(os.path.dirname(CONF), exist_ok=True)
        with open(CONF, "w") as f:
            json.dump({"url": url, "key": key}, f)
        os.chmod(CONF, 0o600)                       # (only you can read the saved key)
    return url, key


def main():
    url, key = settings()
    chat = PiAI(url, key).chat()
    print("🧠 Pi AI at %s. Type a question (/new for a new chat, /quit to leave).\n" % url)
    while True:
        try:
            q = input("you › ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            continue
        if q in ("/quit", "/exit"):
            break
        if q == "/new":
            chat = PiAI(url, key).chat()
            print("(new conversation)\n")
            continue
        try:
            print("pi ai › " + chat.say(q) + "\n")
        except PiAIError as e:
            print("⚠️ %s\n" % e)
        except OSError as e:
            print("⚠️ Couldn't reach Pi AI at %s (%s)\n" % (url, e))


if __name__ == "__main__":
    main()
