"""API keys for Pi AI's own API (features 435-444): your programs can ask Pi AI questions, like they would the Claude API.

A key is shown once, when it's made. Only its SHA-256 fingerprint is saved, so even someone with the SD card can't
read the keys. Each key has a rate limit, so one program can't hog the Pi.
"""
import hashlib
import json
import os
import secrets
import threading
import time
from collections import deque

PER_MINUTE = 20                    # requests a key can make in a minute
MAX_KEYS = 10                      # per account


def fingerprint(key):
    return hashlib.sha256(key.encode()).hexdigest()


class Keys:
    def __init__(self, data_dir):
        self.file = os.path.join(data_dir, "apikeys.json")
        self.lock = threading.Lock()
        self.recent = {}               # fingerprint -> times of recent requests (for the rate limit)
        try:
            with open(self.file) as f:
                self.keys = json.load(f)
        except (OSError, ValueError):
            self.keys = {}

    def _save(self):
        tmp = self.file + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.keys, f)
        os.replace(tmp, self.file)
        try:
            os.chmod(self.file, 0o600)
        except OSError:
            pass

    def make(self, owner, name):
        with self.lock:
            if sum(1 for k in self.keys.values() if k["owner"] == owner) >= MAX_KEYS:
                raise ValueError("You have %d keys already. Delete one first." % MAX_KEYS)
            key = "piai-" + secrets.token_urlsafe(24)
            fp = fingerprint(key)
            self.keys[fp] = {"owner": owner, "name": " ".join(str(name or "My program").split())[:40] or "My program",
                             "made": time.time(), "used": None, "uses": 0, "hint": key[-4:]}
            self._save()
        return key                     # shown once; only the fingerprint is kept

    def mine(self, owner):
        with self.lock:
            return [dict(v, id=fp[:12]) for fp, v in self.keys.items() if v["owner"] == owner]

    def revoke(self, owner, short_id):
        with self.lock:
            for fp, v in list(self.keys.items()):
                if v["owner"] == owner and fp.startswith(short_id) and len(short_id) >= 8:
                    del self.keys[fp]
                    self._save()
                    return True
        return False

    def check(self, key):
        """(owner, None) for a good key, or (None, (http code, message))."""
        if not key or not key.startswith("piai-"):
            return None, (401, "A Pi AI API key is needed: send it in the x-api-key header.")
        fp = fingerprint(key)
        with self.lock:
            k = self.keys.get(fp)
            if not k:
                return None, (401, "That API key isn't valid (it may have been deleted).")
            now = time.time()
            q = self.recent.setdefault(fp, deque())
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= PER_MINUTE:
                return None, (429, "Too many requests: the limit is %d a minute per key, so other people can use the Pi too." % PER_MINUTE)
            q.append(now)
            k["used"], k["uses"] = now, k["uses"] + 1
            if k["uses"] % 10 == 1:
                self._save()
            return k["owner"], None
