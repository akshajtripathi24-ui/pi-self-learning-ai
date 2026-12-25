"""🔌 Pi AI as an MCP client (feature 643): it can use tools from MCP servers on your network, like Claude does.

The Pi's owner adds a server in Settings (a name, its address, and a key if it needs one). In a chat, mention it with
@name ("@weather what's the temperature outside?"): the AI picks one of that server's tools and fills in its inputs,
then Pi AI calls it and answers from what came back. Tools that only read things run straight away; a tool that could
change something (its server doesn't mark it read-only) waits until you press ▶ Run it.

Only addresses on your own network (like 192.168.x.x, 10.x.x.x, a .local name, or this Pi) can be added.
Speaks MCP's "streamable HTTP" (JSON-RPC 2.0 over POST; answers as JSON or as a short event stream).
"""
import ipaddress
import json
import os
import re
import socket
import threading
import urllib.parse
import urllib.request

VERSION = "2025-06-18"
NAME = re.compile(r"^[a-z][a-z0-9_-]{1,20}$")


def local_only(url):
    """True if the address is on this network (private IP, this computer, or a .local name)."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    if u.hostname.endswith(".local") or u.hostname == "localhost":
        return True
    try:
        ips = {ai[4][0] for ai in socket.getaddrinfo(u.hostname, None)}
    except OSError:
        return False
    return all(ipaddress.ip_address(ip).is_private or ipaddress.ip_address(ip).is_loopback for ip in ips)


class Client:
    def __init__(self, url, key=None, timeout=30):
        self.url, self.key, self.timeout, self.session, self.n = url, key, timeout, None, 0

    def _post(self, msg):
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": VERSION}
        if self.key:
            h["Authorization"] = "Bearer " + self.key
        if self.session:
            h["Mcp-Session-Id"] = self.session
        req = urllib.request.Request(self.url, json.dumps(msg).encode(), h)
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            self.session = r.headers.get("Mcp-Session-Id") or self.session
            body = r.read(4_000_000).decode("utf-8", "replace")
            kind = r.headers.get("Content-Type", "")
        if not body.strip():
            return None
        if "text/event-stream" in kind:                     # (the answer comes as "data: {...}" lines)
            for line in body.splitlines():
                if line.startswith("data:"):
                    d = json.loads(line[5:].strip())
                    if d.get("id") == msg.get("id"):
                        return d
            return None
        return json.loads(body)

    def rpc(self, method, params=None):
        self.n += 1
        r = self._post({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}})
        if r is None:
            raise OSError("the server sent no answer")
        if "error" in r:
            raise ValueError(r["error"].get("message", "error"))
        return r.get("result", {})

    def start(self):
        info = self.rpc("initialize", {"protocolVersion": VERSION, "capabilities": {}, "clientInfo": {"name": "pi-ai", "version": "2.0"}})
        try:
            self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except Exception:
            pass
        return info

    def tools(self):
        out, cursor = [], None
        for _ in range(10):
            r = self.rpc("tools/list", {"cursor": cursor} if cursor else {})
            out += r.get("tools", [])
            cursor = r.get("nextCursor")
            if not cursor:
                break
        return out

    def call(self, name, arguments):
        r = self.rpc("tools/call", {"name": name, "arguments": arguments or {}})
        parts = []
        for c in r.get("content", []):
            if c.get("type") == "text":
                parts.append(c["text"])
            elif c.get("type") in ("image", "audio"):
                parts.append("[%s]" % c["type"])
            elif c.get("type") == "resource":
                parts.append(json.dumps(c.get("resource", {}))[:500])
        if not parts and r.get("structuredContent") is not None:
            parts.append(json.dumps(r["structuredContent"])[:3000])
        return {"text": "\n".join(parts)[:4000], "error": bool(r.get("isError"))}


class Servers:
    """The owner's list of MCP servers: data/mcp_servers.json (the keys are kept on the Pi, readable only by Pi AI)."""
    def __init__(self, path):
        self.path, self.lock, self.cache = path, threading.Lock(), {}
        try:
            with open(path) as f:
                self.items = json.load(f)
        except (OSError, ValueError):
            self.items = {}

    def _save(self):
        with open(self.path + ".tmp", "w") as f:
            json.dump(self.items, f)
        os.chmod(self.path + ".tmp", 0o600)
        os.replace(self.path + ".tmp", self.path)

    def add(self, name, url, key=None):
        name = str(name).strip().lower()
        if not NAME.match(name):
            raise ValueError("A name is 2-21 small letters, numbers, - or _, starting with a letter (you'll type @%s in chats)." % (name or "name"))
        if not local_only(url):
            raise ValueError("Only MCP servers on your own network can be added (like http://192.168.1.20:3000/mcp).")
        c = Client(url, key or None, timeout=15)
        c.start()
        tools = c.tools()                                   # (check it really works before saving it)
        with self.lock:
            self.items[name] = {"url": url, "key": key or None, "tools": len(tools)}
            self._save()
            self.cache[name] = (c, tools)
        return tools

    def remove(self, name):
        with self.lock:
            self.items.pop(name, None)
            self.cache.pop(name, None)
            self._save()

    def list(self):
        with self.lock:
            return [{"name": k, "url": v["url"], "tools": v.get("tools", 0), "has_key": bool(v.get("key"))} for k, v in self.items.items()]

    def get(self, name):
        """(client, tools) for a server, connecting the first time."""
        with self.lock:
            v = self.items.get(name)
            if not v:
                return None
            if name in self.cache:
                return self.cache[name]
        c = Client(v["url"], v.get("key"))
        c.start()
        got = (c, c.tools())
        with self.lock:
            self.cache[name] = got
        return got


MENTION = re.compile(r"(?<![\w@])@([a-z][a-z0-9_-]{1,20})\b")
PICK_SCHEMA = {"type": "object", "properties": {"tool": {"type": "string"}, "arguments_json": {"type": "string"}}, "required": ["tool", "arguments_json"]}


def pick(llm, question, tools):
    """The AI picks a tool and its inputs: (tool dict, arguments dict), or (None, None)."""
    menu = "\n".join("- %s: %s Inputs: %s" % (t["name"], (t.get("description") or "")[:200], json.dumps(t.get("inputSchema", {}).get("properties", {}))[:300])
                     for t in tools[:20])
    raw = llm.chat([{"role": "system", "content": "Pick the ONE tool that answers the student's request, and its inputs as a JSON object "
                                                  "(use the input names listed). If no tool fits, use the tool name \"none\".\nTools:\n" + menu},
                    {"role": "user", "content": question}], max_tokens=200, temperature=0, schema=PICK_SCHEMA)
    d = json.loads(raw)
    tool = next((t for t in tools if t["name"] == d.get("tool")), None)
    if not tool:
        return None, None
    try:
        args = json.loads(d.get("arguments_json") or "{}")
    except ValueError:
        args = {}
    props = tool.get("inputSchema", {}).get("properties", {})
    args = {k: v for k, v in (args if isinstance(args, dict) else {}).items() if not props or k in props}
    return tool, args


def read_only(tool):
    return bool((tool.get("annotations") or {}).get("readOnlyHint"))
