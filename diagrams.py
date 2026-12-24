"""🔀 Mermaid diagrams, drawn by Python (features 589, 600).

Mermaid is a simple text language for diagrams. Pi AI reads 4 kinds and draws them with matplotlib (no internet needed):
- flowcharts:  graph TD / flowchart LR, with A[box], B{question}, C((circle)), A --> B, A -->|yes| B, A -.-> B
- sequence diagrams:  sequenceDiagram, with Alice->>Bob: Hello
- timelines:  timeline, with title ... and 2020 : something happened
- mind maps:  mindmap, with indented lines
It also saves the Mermaid text (.mmd) and, for flowcharts, a Graphviz .dot file, so other programs can open them.
Anything it can't read is listed, instead of being skipped quietly.
"""
import io
import re

BLOCK = re.compile(r"```mermaid\s*\n(.*?)```", re.S | re.I)
COLORS = ["#2563eb", "#16a34a", "#d97706", "#dc2626", "#7c3aed", "#0891b2", "#db2777"]
NODE = re.compile(r"([A-Za-z_][\w-]*)\s*(\[\[.*?\]\]|\[\(.*?\)\]|\(\(.*?\)\)|\[.*?\]|\{.*?\}|\(.*?\)|>.*?\])?")
EDGE = re.compile(r"\s*(-->|---|-\.->|==>|--x|--o)\s*(?:\|([^|]*)\|\s*)?")


def kind_of(text):
    first = next((l.strip() for l in text.splitlines() if l.strip() and not l.strip().startswith("%%")), "")
    if re.match(r"(?:graph|flowchart)\b", first, re.I):
        return "flowchart"
    for k in ("sequenceDiagram", "timeline", "mindmap"):
        if first.lower().startswith(k.lower()):
            return k.lower()
    return None


def _shape(tok):
    if not tok:
        return "box", None
    for pat, sh in ((r"^\(\((.*)\)\)$", "circle"), (r"^\{(.*)\}$", "diamond"), (r"^\[\[(.*)\]\]$", "box"), (r"^\[\((.*)\)\]$", "box"),
                    (r"^\[(.*)\]$", "box"), (r"^\((.*)\)$", "round"), (r"^>(.*)\]$", "box")):
        m = re.match(pat, tok, re.S)
        if m:
            return sh, m.group(1).strip().strip('"')
    return "box", tok


def parse_flowchart(text):
    lines = [l.strip().rstrip(";") for l in text.splitlines()[1:] if l.strip() and not l.strip().startswith(("%%", "classDef", "class ", "style ", "linkStyle", "click "))]
    direction = "LR" if re.search(r"\b(?:LR|RL)\b", text.splitlines()[0]) else "TD"
    nodes, edges, bad = {}, [], []
    for line in lines:
        if line.lower() in ("end",) or line.lower().startswith("subgraph"):
            continue
        pos, prev, label = 0, None, None
        ok = True
        while pos < len(line):
            m = NODE.match(line, pos)
            if not m or m.end() == pos:
                ok = False
                break
            nid = m.group(1)
            shape, text_ = _shape(m.group(2))
            if nid not in nodes or text_:
                nodes[nid] = {"text": text_ or nodes.get(nid, {}).get("text") or nid, "shape": shape}
            if prev is not None:
                edges.append((prev, nid, label))
            pos = m.end()
            e = EDGE.match(line, pos)
            if not e:
                break
            prev, label, pos = nid, (e.group(2) or "").strip() or None, e.end()
        if not ok or pos < len(line.rstrip()):
            bad.append(line)
    return {"direction": direction, "nodes": nodes, "edges": edges, "bad": bad}


def _levels(nodes, edges):
    """Each node's row: the longest path to it from a start (cycles are broken by visiting order)."""
    order = list(nodes)
    lvl = {n: 0 for n in order}
    for _ in range(len(order)):
        changed = False
        for a, b, _ in edges:
            if order.index(b) > order.index(a) and lvl[b] < lvl[a] + 1:
                lvl[b], changed = lvl[a] + 1, True
        if not changed:
            break
    return lvl


def draw_flowchart(g):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyBboxPatch, Polygon, Ellipse
    nodes, edges = g["nodes"], g["edges"]
    lvl = _levels(nodes, edges)
    rows = {}
    for n in nodes:
        rows.setdefault(lvl[n], []).append(n)
    pos = {}
    for r, ns in rows.items():
        for i, n in enumerate(ns):
            x, y = (i - (len(ns) - 1) / 2) * 3.2, -r * 1.8
            pos[n] = (x, y) if g["direction"] == "TD" else (-y * 1.8, -x / 1.6)
    xs, ys = [p[0] for p in pos.values()], [p[1] for p in pos.values()]
    back = [(a, b, l) for a, b, l in edges if g["direction"] == "TD" and pos[b][1] >= pos[a][1]]     # (loops back up: routed round the left)
    left = min(xs) - 1.9
    fig, ax = plt.subplots(figsize=(max(5, (max(xs) - min(xs)) * 0.9 + 4 + 0.5 * len(back)), max(4, (max(ys) - min(ys)) * 0.9 + 3)), dpi=110)
    for a, b, label in edges:
        (x1, y1), (x2, y2) = pos[a], pos[b]
        if (a, b, label) in back:
            k = back.index((a, b, label))
            lx = left - 0.45 * k
            if x1 <= min(px for px, py in pos.values() if abs(py - y1) < 0.01) + 0.01:   # leftmost in its row: straight out to the left
                ax.plot([x1 - 1.3, lx, lx, x2 - 1.3], [y1, y1, y2, y2], color="#64748b", lw=1.4)
            else:                                             # otherwise down, under everything, round the left, then up
                under = min(ys) - 0.75 - 0.22 * k
                ax.plot([x1, x1, lx, lx, x2 - 1.3], [y1 - 0.45, under, under, y2, y2], color="#64748b", lw=1.4)
            ax.annotate("", xy=(x2 - 1.27, y2), xytext=(x2 - 1.6, y2), arrowprops=dict(arrowstyle="-|>", color="#64748b", lw=1.4))
            if label:
                ax.text(lx - 0.1, (y1 + y2) / 2, label, fontsize=9, color="#b45309", ha="right", va="center", fontweight="bold")
            continue
        vert = g["direction"] == "TD"
        ax.annotate("", xy=(x2, y2 + (0.5 if vert else 0)), xytext=(x1, y1 - (0.5 if vert else 0)),
                    arrowprops=dict(arrowstyle="-|>", color="#334155", lw=1.6, shrinkA=2, shrinkB=2))
        if label:
            ax.text((x1 + x2) / 2 + 0.15, (y1 + y2) / 2, label, fontsize=9, color="#b45309", ha="left", va="center", fontweight="bold")
    import textwrap
    for k, (n, info) in enumerate(nodes.items()):
        x, y = pos[n]
        c = COLORS[lvl[n] % len(COLORS)]
        lines = textwrap.wrap(info["text"], 20)[:3]
        if len(textwrap.wrap(info["text"], 20)) > 3:
            lines[-1] = lines[-1][:18] + "…"
        t = "\n".join(lines)
        if info["shape"] == "diamond":
            ax.add_patch(Polygon([(x, y + 0.62), (x + 1.5, y), (x, y - 0.62), (x - 1.5, y)], closed=True, fc="#fef3c7", ec="#d97706", lw=2))
        elif info["shape"] == "circle":
            ax.add_patch(Ellipse((x, y), 2.4, 1.0, fc="#dcfce7", ec="#16a34a", lw=2))
        else:
            ax.add_patch(FancyBboxPatch((x - 1.3, y - 0.42), 2.6, 0.84, boxstyle="round,pad=0.05,rounding_size=%s" % ("0.35" if info["shape"] == "round" else "0.08"),
                                        fc="white", ec=c, lw=2))
        ax.text(x, y, t, ha="center", va="center", fontsize=8.5 if len(lines) > 2 else 9.5, linespacing=1.1)
    ax.set_xlim(left - 0.45 * len(back) - 0.6, max(xs) + 2)
    ax.set_ylim(min(ys) - 1.3 - 0.22 * len(back), max(ys) + 1.2)
    ax.axis("off")
    return _png(fig, plt)


def to_dot(g):
    q = lambda t: '"%s"' % t.replace('"', "'")
    shapes = {"diamond": "diamond", "circle": "ellipse", "round": "box", "box": "box"}
    return ("digraph G {\n  rankdir=%s;\n" % ("LR" if g["direction"] == "LR" else "TB") +
            "".join("  %s [label=%s, shape=%s];\n" % (n, q(i["text"]), shapes[i["shape"]]) for n, i in g["nodes"].items()) +
            "".join("  %s -> %s%s;\n" % (a, b, " [label=%s]" % q(l) if l else "") for a, b, l in g["edges"]) + "}\n")


def parse_sequence(text):
    people, msgs, bad = [], [], []
    for line in text.splitlines()[1:]:
        l = line.strip()
        if not l or l.startswith("%%"):
            continue
        m = re.match(r"(?:participant|actor)\s+(\w+)(?:\s+as\s+(.+))?$", l, re.I)
        if m:
            people.append((m.group(1), (m.group(2) or m.group(1)).strip()))
            continue
        m = re.match(r"([\w ]+?)\s*(-->>|->>|-->|->|-x|--x|-\))\s*([\w ]+?)\s*:\s*(.*)$", l)
        if m:
            a, arrow, b, t = m.group(1).strip(), m.group(2), m.group(3).strip(), m.group(4).strip()
            for p in (a, b):
                if p not in [x for x, _ in people]:
                    people.append((p, p))
            msgs.append((a, b, t, arrow.startswith("--")))
        elif not re.match(r"(?:note|loop|end|alt|else|opt|par|and|rect|autonumber|activate|deactivate)\b", l, re.I):
            bad.append(l)
    return {"people": people, "msgs": msgs, "bad": bad}


def draw_sequence(s):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ids = [p for p, _ in s["people"]]
    n, m = len(ids), len(s["msgs"])
    fig, ax = plt.subplots(figsize=(max(5, n * 2.4), max(3, m * 0.7 + 2)), dpi=110)
    xs = {p: i * 3 for i, p in enumerate(ids)}
    top, bottom = 0, -(m + 1)
    for (p, name), c in zip(s["people"], COLORS * 4):
        x = xs[p]
        ax.plot([x, x], [top - 0.4, bottom], color="#94a3b8", lw=1.2, ls="--")
        for y in (top, bottom - 0.4):
            ax.text(x, y, name, ha="center", va="center", fontsize=10, fontweight="bold", color="white",
                    bbox=dict(boxstyle="round,pad=0.4", fc=c, ec=c))
    for k, (a, b, t, dashed) in enumerate(s["msgs"], 1):
        y = -k
        if a == b:
            ax.annotate("", xy=(xs[a] + 0.1, y - 0.25), xytext=(xs[a] + 0.1, y + 0.1),
                        arrowprops=dict(arrowstyle="-|>", color="#334155", connectionstyle="arc3,rad=-1.2", ls="--" if dashed else "-"))
            ax.text(xs[a] + 0.6, y, t, fontsize=9, va="center")
            continue
        ax.annotate("", xy=(xs[b], y), xytext=(xs[a], y), arrowprops=dict(arrowstyle="-|>", color="#334155", lw=1.4, ls="--" if dashed else "-"))
        ax.text((xs[a] + xs[b]) / 2, y + 0.18, "%d. %s" % (k, t), ha="center", fontsize=9)
    ax.set_xlim(-1.8, (n - 1) * 3 + 1.8)
    ax.set_ylim(bottom - 1, top + 0.8)
    ax.axis("off")
    return _png(fig, plt)


def parse_timeline(text):
    title, events, bad = None, [], []
    for line in text.splitlines()[1:]:
        l = line.strip()
        if not l or l.startswith("%%"):
            continue
        if l.lower().startswith("title"):
            title = l[5:].strip()
        elif ":" in l:
            when, what = l.split(":", 1)
            events.append((when.strip(), [w.strip() for w in what.split(":") if w.strip()]))
        elif l.lower().startswith("section"):
            continue
        else:
            bad.append(l)
    return {"title": title, "events": events, "bad": bad}


def draw_timeline(t):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    n = len(t["events"])
    fig, ax = plt.subplots(figsize=(max(6, n * 2.2), 3.6), dpi=110)
    ax.plot([0, n - 1], [0, 0], color="#334155", lw=3)
    for i, ((when, whats), c) in enumerate(zip(t["events"], COLORS * 10)):
        ax.plot(i, 0, "o", ms=13, color=c)
        ax.text(i, 0.35, when, ha="center", fontsize=11, fontweight="bold", color=c)
        ax.text(i, -0.35, "\n".join(w if len(w) <= 22 else w[:20] + "…" for w in whats[:3]), ha="center", va="top", fontsize=9)
    if t["title"]:
        ax.set_title(t["title"], fontsize=13, fontweight="bold")
    ax.set_xlim(-0.8, n - 0.2)
    ax.set_ylim(-1.6, 1)
    ax.axis("off")
    return _png(fig, plt)


def parse_mindmap(text):
    rows = []
    for line in text.splitlines()[1:]:
        if not line.strip() or line.strip().startswith("%%"):
            continue
        depth = len(line) - len(line.lstrip())
        rows.append((depth, re.sub(r"^\w*(?:\(\((.*)\)\)|\[(.*)\]|\((.*)\))$", lambda m: next(g for g in m.groups() if g), line.strip())))
    if not rows:
        return None
    base = rows[0][0]
    center, branches, cur = rows[0][1], [], None
    levels = sorted({d for d, _ in rows[1:]})
    for d, t in rows[1:]:
        if levels and d == levels[0]:
            cur = {"name": t, "children": []}
            branches.append(cur)
        elif cur:
            cur["children"].append(t)
    return {"center": center, "branches": branches, "bad": []}


def render(text):
    """(png, kind, extra files {name: bytes}, problems) or None if it isn't Mermaid Python can draw."""
    k = kind_of(text)
    if k == "flowchart":
        g = parse_flowchart(text)
        if len(g["nodes"]) < 2:
            return None
        return draw_flowchart(g), "flowchart", {"diagram.dot": to_dot(g).encode()}, g["bad"]
    if k == "sequencediagram":
        s = parse_sequence(text)
        if not s["msgs"]:
            return None
        return draw_sequence(s), "sequence diagram", {}, s["bad"]
    if k == "timeline":
        t = parse_timeline(text)
        if len(t["events"]) < 2:
            return None
        return draw_timeline(t), "timeline", {}, t["bad"]
    if k == "mindmap":
        mm = parse_mindmap(text)
        if not mm or not mm["branches"]:
            return None
        import creators
        return creators.mindmap_png({"center": mm["center"], "branches": [{"name": b["name"], "leaves": (b["children"] or [b["name"]])[:4]} for b in mm["branches"]][:6]}), "mind map", {}, []
    return None


def _png(fig, plt):
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    return buf.getvalue()
