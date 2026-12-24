"""Structured outputs and tool use for the local API (features 683 and 687), shaped like the Claude API.

Structured outputs: send "output_format": {"type": "json_schema", "schema": {...}} and the answer is JSON that matches
the schema. llama.cpp turns the schema into a grammar, so the model can only write matching JSON; Python checks it again.

Tool use: send "tools": [{"name", "description", "input_schema"}]. The model either answers, or asks for one of your
tools with an input that matches its schema. You run the tool, and send the result back as a "tool_result" block.
"""
import json
import re

MAX_TOOLS = 16


def check(value, schema, path="answer"):
    """A small JSON-schema check (type, properties, required, items, enum, const, anyOf, min/max). Returns a problem or None."""
    if not isinstance(schema, dict):
        return None
    if "anyOf" in schema:
        return None if any(check(value, s, path) is None for s in schema["anyOf"]) else "%s doesn't match any of the choices" % path
    if "const" in schema and value != schema["const"]:
        return "%s must be %r" % (path, schema["const"])
    if "enum" in schema and value not in schema["enum"]:
        return "%s must be one of %s" % (path, schema["enum"])
    t = schema.get("type")
    types = t if isinstance(t, list) else [t] if t else []
    ok = {"object": lambda v: isinstance(v, dict), "array": lambda v: isinstance(v, list), "string": lambda v: isinstance(v, str),
          "integer": lambda v: isinstance(v, int) and not isinstance(v, bool), "boolean": lambda v: isinstance(v, bool),
          "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool), "null": lambda v: v is None}
    if types and not any(ok.get(x, lambda v: True)(value) for x in types):
        return "%s should be %s" % (path, " or ".join(types))
    if isinstance(value, dict):
        for k in schema.get("required", []):
            if k not in value:
                return "%s is missing %r" % (path, k)
        for k, sub in (schema.get("properties") or {}).items():
            if k in value:
                p = check(value[k], sub, "%s.%s" % (path, k))
                if p:
                    return p
        if schema.get("additionalProperties") is False:
            extra = set(value) - set(schema.get("properties") or {})
            if extra:
                return "%s has extra keys: %s" % (path, ", ".join(sorted(extra)))
    if isinstance(value, list):
        for i, item in enumerate(value):
            p = check(item, schema.get("items"), "%s[%d]" % (path, i))
            if p:
                return p
        if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", 10 ** 9):
            return "%s has the wrong number of items" % path
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if value < schema.get("minimum", float("-inf")) or value > schema.get("maximum", float("inf")):
            return "%s is out of range" % path
    return None


def schema_of(body):
    """The JSON schema asked for, from "output_format" or "output_config": {"format": ...} (or None)."""
    f = body.get("output_format") or (body.get("output_config") or {}).get("format")
    if isinstance(f, dict) and f.get("type") == "json_schema" and isinstance(f.get("schema"), dict):
        return f["schema"]
    if f is not None:
        raise ValueError('output_format must be {"type": "json_schema", "schema": {...}}.')
    return None


def tools_of(body):
    tools = body.get("tools")
    if tools is None:
        return None
    if not isinstance(tools, list) or not tools or len(tools) > MAX_TOOLS:
        raise ValueError("tools must be a list of 1 to %d tools." % MAX_TOOLS)
    out = []
    for t in tools:
        if not isinstance(t, dict) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", str(t.get("name", ""))):
            raise ValueError("Each tool needs a name (letters, numbers, _ or -).")
        sch = t.get("input_schema") if isinstance(t.get("input_schema"), dict) else {"type": "object", "properties": {}}
        out.append({"name": t["name"], "description": str(t.get("description", ""))[:800], "input_schema": sch})
    if len({t["name"] for t in out}) != len(out):
        raise ValueError("Two tools have the same name.")
    return out


def choice_of(body, tools):
    c = body.get("tool_choice") or {"type": "auto"}
    kind = c.get("type") if isinstance(c, dict) else str(c)
    if kind == "tool" and c.get("name") not in {t["name"] for t in tools}:
        raise ValueError("tool_choice names a tool that isn't in tools.")
    if kind not in ("auto", "any", "tool", "none"):
        raise ValueError('tool_choice type must be "auto", "any", "tool" or "none".')
    return kind, (c.get("name") if kind == "tool" else None)


def tool_grammar(tools, kind, name):
    """The JSON the model must write: a tool and its input, or {"tool": "none", "answer": ...}."""
    pick = [t for t in tools if kind != "tool" or t["name"] == name]
    options = [{"type": "object", "properties": {"tool": {"const": t["name"]}, "input": t["input_schema"]}, "required": ["tool", "input"]}
               for t in pick]
    if kind == "auto":
        options.append({"type": "object", "properties": {"tool": {"const": "none"}, "answer": {"type": "string"}}, "required": ["tool", "answer"]})
    return {"anyOf": options}


def tool_prompt(tools, kind):
    lines = ["You can use these tools. A tool is run by the user's program, and its result comes back to you."]
    for t in tools:
        lines.append("- %s: %s. Input: %s" % (t["name"], t["description"] or "(no description)", json.dumps(t["input_schema"])[:600]))
    if kind == "auto":
        lines.append('Answer as JSON. If a tool is needed to answer well (like live data or an action), write {"tool": name, "input": {...}}. '
                     'If you can answer without a tool, or you already have the tool result you need, write {"tool": "none", "answer": "..."}.')
    else:
        lines.append('Answer as JSON: {"tool": name, "input": {...}}, with the tool that fits best.')
    return "\n".join(lines)


def blocks_to_text(content):
    """Message content (a string, or a list of blocks) as text the model reads, including tool calls and results."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    out = []
    for b in content:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text":
            out.append(str(b.get("text", "")))
        elif b.get("type") == "tool_use":
            out.append("[I asked to use the tool %s with %s]" % (b.get("name"), json.dumps(b.get("input", {}))[:1000]))
        elif b.get("type") == "tool_result":
            res = b.get("content")
            res = blocks_to_text(res) if isinstance(res, list) else str(res if res is not None else "")
            out.append("[Tool result%s: %s]" % (" (an error)" if b.get("is_error") else "", res[:3000]))
    return "\n".join(x for x in out if x)
