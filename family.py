"""👪 Parent view (feature 481): a usage summary a parent can see, without reading any chats.

How it links (both people agree):
1. The parent presses "Make a family code" (Settings → 👪 Family). The code works for 30 minutes.
2. The child types the code into their own Settings, and chooses the name the parent will see.
3. The parent now sees, for that child: minutes of answering time and answers each day (7 days), and how many
   requests the safety guards answered (only counts, never the words). No chats, questions or answers are ever shown.
The child (or the parent) can unlink at any time. The link is stored as account numbers only (data/family.json).
"""
import json
import os
import secrets
import threading
import time


class Family:
    def __init__(self, path):
        self.path, self.lock, self.codes = path, threading.Lock(), {}
        try:
            with open(path) as f:
                self.links = json.load(f)
        except (OSError, ValueError):
            self.links = {}

    def _save(self):
        with open(self.path + ".tmp", "w") as f:
            json.dump(self.links, f)
        os.replace(self.path + ".tmp", self.path)

    def make_code(self, parent, parent_name=None):
        with self.lock:
            self.codes = {c: v for c, v in self.codes.items() if v["until"] > time.time() and v["parent"] != parent}
            code = "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))
            self.codes[code] = {"parent": parent, "until": time.time() + 1800, "parent_name": " ".join(str(parent_name or "").split())[:30]}
        return code

    def join(self, child, code, shown_name):
        code = (code or "").strip().upper().replace(" ", "")
        with self.lock:
            v = self.codes.get(code)
            if not v or v["until"] < time.time():
                raise ValueError("That family code isn't right, or it's more than 30 minutes old. Ask for a new one.")
            if v["parent"] == child:
                raise ValueError("That's your own code: the other person types it into their Settings.")
            del self.codes[code]
            self.links[child] = {"parent": v["parent"], "name": " ".join(str(shown_name or "").split())[:30] or "Child", "since": time.time(),
                                 "parent_name": v.get("parent_name") or "Parent"}
            self._save()
        return True

    def leave(self, child=None, parent=None, which=None):
        with self.lock:
            if child:
                self.links.pop(child, None)
            elif parent and which in self.links and self.links[which]["parent"] == parent:
                del self.links[which]
            self._save()

    def of(self, aid):
        """(my parent link or None, [my children's ids and names])"""
        with self.lock:
            mine = self.links.get(aid)
            kids = [{"id": k, "name": v["name"], "since": v["since"]} for k, v in self.links.items() if v["parent"] == aid]
        return mine, kids

    def group(self, aid):
        """👪 Everyone in my family except me: [{"id", "name", "who"}] (a parent sees their children; a child sees their
        parent and the parent's other children). Used to share projects (feature 677)."""
        with self.lock:
            mine = self.links.get(aid)
            parent = mine["parent"] if mine else aid
            out = []
            if mine:
                out.append({"id": parent, "name": mine.get("parent_name") or "Parent", "who": "parent"})
            out += [{"id": k, "name": v["name"], "who": "child"} for k, v in self.links.items() if v["parent"] == parent and k != aid]
        return out
