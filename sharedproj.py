"""👪 Projects shared with your family (features 677 and 678).

A shared project has a name, instructions, an answer style and shared notes. Everyone in it can start chats in it, and
those chats use its instructions and notes, but each person's chats stay their own (and stay encrypted).
Roles:
  👑 owner:  changes everything, picks who's in it and their role, deletes it
  ✏️ member: changes the instructions, style and notes
  👀 viewer: can only use it (chats in it), not change it

Your own projects are encrypted with your personal key, which other accounts don't have, so a shared project is kept in
one file on the Pi (data/shared_projects.json) that the Pi AI program can read for everyone in it. Only its name,
instructions and notes are in it: never anyone's chats.
"""
import json
import os
import secrets
import threading
import time

ROLES = ("owner", "member", "viewer")


class Shared:
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        try:
            with open(path) as f:
                self.items = json.load(f)
        except (OSError, ValueError):
            self.items = {}

    def _save(self):
        with open(self.path + ".tmp", "w") as f:
            json.dump(self.items, f)
        os.replace(self.path + ".tmp", self.path)

    def role(self, aid, pid):
        p = self.items.get(pid)
        return p["members"].get(aid) if p else None

    def get(self, aid, pid):
        """The project, if this account is in it."""
        with self.lock:
            p = self.items.get(pid)
            if not p or aid not in p["members"]:
                return None
            return dict(json.loads(json.dumps(p)), id=pid, role=p["members"][aid])

    def list_for(self, aid):
        with self.lock:
            return sorted((dict(json.loads(json.dumps(p)), id=pid, role=p["members"][aid]) for pid, p in self.items.items() if aid in p["members"]),
                          key=lambda p: -p["time"])

    def create(self, owner, name="Family project", instructions="", style="normal"):
        with self.lock:
            if sum(1 for p in self.items.values() if p["owner"] == owner) >= 20:
                raise ValueError("You already own 20 shared projects. Delete one first.")
            pid = secrets.token_hex(6)
            self.items[pid] = {"name": " ".join(str(name).split())[:60] or "Family project", "instructions": str(instructions)[:2000], "notes": "",
                               "style": style or "normal", "owner": owner, "members": {owner: "owner"}, "time": time.time(), "updated_by": owner}
            self._save()
            return pid

    def update(self, aid, pid, name=None, instructions=None, notes=None, style=None):
        with self.lock:
            p = self.items.get(pid)
            r = p and p["members"].get(aid)
            if r not in ("owner", "member"):
                raise ValueError("Only the owner and members can change this project. Viewers can use it in their chats.")
            if name is not None:
                p["name"] = " ".join(str(name).split())[:60] or p["name"]
            if instructions is not None:
                p["instructions"] = str(instructions).strip()[:2000]
            if notes is not None:
                p["notes"] = str(notes).strip()[:4000]
            if style is not None:
                p["style"] = str(style)[:24]
            p["time"], p["updated_by"] = time.time(), aid
            self._save()

    def set_member(self, owner, pid, aid, role, family_ids):
        """The owner adds someone from their family, changes their role, or (role None) takes them out."""
        with self.lock:
            p = self.items.get(pid)
            if not p or p["owner"] != owner:
                raise ValueError("Only the project's owner can choose who's in it.")
            if aid == owner:
                raise ValueError("You're the owner.")
            if role is None:
                p["members"].pop(aid, None)
            else:
                if role not in ("member", "viewer"):
                    raise ValueError("A role is member or viewer.")
                if aid not in family_ids and aid not in p["members"]:
                    raise ValueError("You can only share with accounts in your family (Settings → Family).")
                p["members"][aid] = role
            p["time"] = time.time()
            self._save()

    def leave(self, aid, pid):
        with self.lock:
            p = self.items.get(pid)
            if p and p["owner"] != aid:
                p["members"].pop(aid, None)
                self._save()

    def delete(self, owner, pid):
        with self.lock:
            p = self.items.get(pid)
            if not p or p["owner"] != owner:
                raise ValueError("Only the owner can delete a shared project.")
            del self.items[pid]
            self._save()
