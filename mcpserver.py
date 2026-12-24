"""Pi AI as an MCP server (feature 642), so other AI apps (Claude Desktop, Claude Code, ...) can use it as a tool.

MCP (the Model Context Protocol) is JSON-RPC 2.0. This is the "streamable HTTP" kind: the app POSTs one JSON-RPC
message to http://<pi>:8100/mcp with an API key (Settings -> API keys), and gets one JSON answer back.

Tools it offers:
    ask_pi_ai    a question for Pi AI (exact answers from Python when it can, otherwise the AI model)
    solve_math   an exact answer from Python's math engine and tools (no AI guessing), with the steps
    look_up      short summaries of Wikipedia articles about a topic, with links
"""
import json

import mathengine
import research
import tools

VERSIONS = ["2025-06-18", "2025-03-26", "2024-11-05"]        # MCP versions it speaks (newest first)
SERVER = {"name": "pi-ai", "title": "Pi Self-Learning AI", "version": "2.0"}

TOOLS = [
    {"name": "ask_pi_ai", "title": "Ask Pi AI",
     "description": "Ask the Pi Self-Learning AI a question. Math and exact facts are worked out by Python; other questions are "
                    "answered by a small AI model running on a Raspberry Pi, so it can be wrong and is slow (seconds to a minute).",
     "inputSchema": {"type": "object", "properties": {"question": {"type": "string", "description": "The question"}},
                     "required": ["question"]},
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "solve_math", "title": "Solve math exactly",
     "description": "Exact math by Python (no AI guessing): arithmetic, fractions, percentages, equations, unit conversions, "
                    "Ohm's law, chemistry balancing and more. Returns the answer and the steps, or says it can't.",
     "inputSchema": {"type": "object", "properties": {"problem": {"type": "string", "description": "Like: 15% of 240, or solve 3x + 7 = 25"}},
                     "required": ["problem"]},
     "annotations": {"readOnlyHint": True, "openWorldHint": False}},
    {"name": "look_up", "title": "Look up a topic",
     "description": "Short summaries of up to 3 Wikipedia articles about a topic, with their links.",
     "inputSchema": {"type": "object", "properties": {"topic": {"type": "string", "description": "A few words, like: honey bee"}},
                     "required": ["topic"]},
     "annotations": {"readOnlyHint": True, "openWorldHint": True}},
]


def _ok(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _err(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _text(t, error=False):
    return {"content": [{"type": "text", "text": t}], "isError": error}


def call_tool(lab, name, args):
    if not isinstance(args, dict):
        return _text("The arguments must be an object.", True)
    if name == "ask_pi_ai":
        q = str(args.get("question") or "").strip()[:4000]
        if not q:
            return _text("The question is empty.", True)
        try:
            r = lab.api_answer({"messages": [{"role": "user", "content": q}], "max_tokens": 500})
        except (RuntimeError, ValueError) as e:
            return _text(str(e), True)
        how = {"math engine": "Worked out exactly by Python's math engine.", "python": "Worked out exactly by Python."}.get(
            r["pi_ai"]["checked_by"], "Written by the AI model on the Pi (%s): it can be wrong." % r["pi_ai"]["model"])
        return _text("%s\n\n(%s)" % (r["content"][0]["text"], how))
    if name == "solve_math":
        p = str(args.get("problem") or "").strip()[:1000]
        found = mathengine.find_problem(p)
        if found:
            from chat import describe
            kind, what, answer = found
            steps = mathengine.steps(kind, what) or []
            return _text(describe(kind, what, answer) + ("\n\nSteps:\n" + "\n".join("%d. %s" % (i + 1, s) for i, s in enumerate(steps)) if steps else ""))
        tool = tools.find(p)
        if tool:
            return _text(tool["text"])
        return _text("Python couldn't find an exact math problem in that. Try ask_pi_ai instead.", True)
    if name == "look_up":
        t = str(args.get("topic") or "").strip()[:100]
        if not t:
            return _text("The topic is empty.", True)
        found = research.gather(t, lambda _: None)[:3]
        if not found:
            return _text("Nothing was found about that (or Wikipedia couldn't be reached).", True)
        return _text("\n\n".join("%s (%s)\n%s" % (f["title"], f["url"], f["text"][:700]) for f in found))
    return None


def handle(lab, msg):
    """One JSON-RPC message in, one answer out (None for a notification, which gets no answer)."""
    if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0" or not isinstance(msg.get("method"), str):
        return _err(msg.get("id") if isinstance(msg, dict) else None, -32600, "Not a JSON-RPC 2.0 request.")
    mid, method, params = msg.get("id"), msg["method"], msg.get("params") or {}
    if "id" not in msg:                                     # notifications (like notifications/initialized)
        return None
    if method == "initialize":
        want = str(params.get("protocolVersion", ""))
        return _ok(mid, {"protocolVersion": want if want in VERSIONS else VERSIONS[0], "capabilities": {"tools": {"listChanged": False}},
                         "serverInfo": SERVER,
                         "instructions": "Pi AI runs on a Raspberry Pi at home. Use solve_math for exact math, look_up for facts "
                                         "with links, and ask_pi_ai for anything else (slow, and a small model)."})
    if method == "ping":
        return _ok(mid, {})
    if method == "tools/list":
        return _ok(mid, {"tools": TOOLS})
    if method == "tools/call":
        result = call_tool(lab, params.get("name"), params.get("arguments") or {})
        if result is None:
            return _err(mid, -32602, "Unknown tool: %s" % str(params.get("name"))[:60])
        return _ok(mid, result)
    if method in ("resources/list", "prompts/list"):
        return _ok(mid, {method.split("/")[0]: []})
    return _err(mid, -32601, "Unknown method: %s" % method[:60])


def handle_body(lab, raw):
    """The whole POST body: one message or a batch. Returns (status, answer or None)."""
    try:
        msg = json.loads(raw or b"{}")
    except ValueError:
        return 400, _err(None, -32700, "That isn't valid JSON.")
    if isinstance(msg, list):
        out = [r for r in (handle(lab, m) for m in msg[:20]) if r is not None]
        return (200, out) if out else (202, None)
    r = handle(lab, msg)
    return (200, r) if r is not None else (202, None)
