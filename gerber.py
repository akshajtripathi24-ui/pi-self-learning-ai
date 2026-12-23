"""A small Gerber and Excellon reader: draws the real factory files as pictures (features 571-572).

The production ZIP holds Gerber files (one per layer) and drill files. A PCB factory makes the board from those files and
nothing else, so drawing them (not the KiCad board) shows exactly what the factory will see.

    svg = view(gerber_folder, side="top")      # the board as it'll look: green solder mask, gold pads, white labels, holes

Handles what KiCad writes: circle, rectangle, obround and rounded-rectangle apertures, straight lines (G01), arcs
(G02/G03 with G75), flashes, and filled regions (G36/G37); and Excellon drill files (METRIC, T tools, X/Y holes).
"""
import math
import os
import re

COLORS = {"board": "#0f5a2c", "copper_masked": "#2e7d45", "pad": "#d9aa4c", "silk": "#f4f4f0", "hole": "#0b0f14", "edge": "#d8d8d8"}


def _num(s, dec):
    return int(s) / 10 ** dec


def parse(text):
    """The shapes in a Gerber file, in mm: [("line", x1, y1, x2, y2, w), ("flash", ap, x, y), ("arc", ...), ("region", pts)]."""
    dec, scale = 6, 1.0
    m = re.search(r"%FSLAX(\d)(\d)Y\d\d\*%", text)
    if m:
        dec = int(m.group(2))
    if "%MOIN*%" in text:
        scale = 25.4
    aps, shapes = {}, []
    for m in re.finditer(r"%ADD(\d+)([A-Za-z_]+),?([^*]*)\*%", text):
        vals = [float(v) * scale for v in m.group(3).split("X") if v]
        aps[int(m.group(1))] = (m.group(2), vals)
    x = y = 0.0
    ap, mode, region, pts = None, "G01", False, []
    body = re.sub(r"%[^%]*%", "", text)                  # (the settings blocks are done)
    for cmd in body.replace("\n", "").split("*"):
        cmd = cmd.strip()
        if not cmd or cmd.startswith("G04"):
            continue
        for g in re.findall(r"G0?([123]|36|37|7[45])(?!\d)", cmd[:4]):
            g = int(g)
            if g in (1, 2, 3):
                mode = "G0%d" % g
            elif g == 36:
                region, pts = True, []
            elif g == 37:
                if len(pts) > 2:
                    shapes.append(("region", pts))
                region, pts = False, []
        d = re.match(r"^(?:G\d+)?D(\d+)$", cmd)
        if d and int(d.group(1)) >= 10:
            ap = int(d.group(1))
            continue
        c = re.match(r"^(?:G0?[123])?(?:X(-?\d+))?(?:Y(-?\d+))?(?:I(-?\d+))?(?:J(-?\d+))?D0?([123])$", cmd)
        if not c:
            continue
        nx = _num(c.group(1), dec) * scale if c.group(1) is not None else x
        ny = _num(c.group(2), dec) * scale if c.group(2) is not None else y
        op = int(c.group(5))
        if op == 2:
            if region:
                if len(pts) > 2:
                    shapes.append(("region", pts))
                pts = [(nx, ny)]
        elif op == 1:
            if region:
                if not pts:
                    pts = [(x, y)]
                if mode == "G01":
                    pts.append((nx, ny))
                else:
                    i, j = (_num(c.group(k), dec) * scale if c.group(k) else 0.0 for k in (3, 4))
                    pts += _arc_points(x, y, nx, ny, x + i, y + j, mode == "G02")
            else:
                w = _width(aps.get(ap))
                if mode == "G01":
                    shapes.append(("line", x, y, nx, ny, w))
                else:
                    i, j = (_num(c.group(k), dec) * scale if c.group(k) else 0.0 for k in (3, 4))
                    shapes.append(("poly", _arc_points(x, y, nx, ny, x + i, y + j, mode == "G02"), w))
        elif op == 3 and ap in aps:
            shapes.append(("flash", aps[ap], nx, ny))
        x, y = nx, ny
    return shapes


def _width(a):
    if not a:
        return 0.1
    kind, v = a
    return v[0] if v else 0.1


def _arc_points(x1, y1, x2, y2, cx, cy, clockwise, steps=24):
    a1, a2 = math.atan2(y1 - cy, x1 - cx), math.atan2(y2 - cy, x2 - cx)
    if clockwise:
        while a2 >= a1:
            a2 -= 2 * math.pi
    else:
        while a2 <= a1:
            a2 += 2 * math.pi
    if abs(x1 - x2) < 1e-9 and abs(y1 - y2) < 1e-9:      # a full circle
        a2 = a1 + (-2 * math.pi if clockwise else 2 * math.pi)
    r = math.hypot(x1 - cx, y1 - cy)
    return [(cx + r * math.cos(a1 + (a2 - a1) * k / steps), cy + r * math.sin(a1 + (a2 - a1) * k / steps)) for k in range(1, steps + 1)]


def drills(text):
    """Holes in an Excellon drill file: [(x, y, diameter)] in mm."""
    tools, out, tool = {}, [], None
    inch = "INCH" in text.split("%")[0]
    for line in text.splitlines():
        line = line.strip()
        m = re.match(r"^T(\d+)C([\d.]+)", line)
        if m:
            tools[int(m.group(1))] = float(m.group(2)) * (25.4 if inch else 1)
            continue
        m = re.match(r"^T(\d+)$", line)
        if m:
            tool = int(m.group(1))
            continue
        m = re.match(r"^X(-?[\d.]+)Y(-?[\d.]+)", line)
        if m and tool in tools:
            k = 25.4 if inch else 1
            out.append((float(m.group(1)) * k, float(m.group(2)) * k, tools[tool]))
    return out


def _svg_shapes(shapes, color):
    out = []
    for s in shapes:
        if s[0] == "line":
            _, x1, y1, x2, y2, w = s
            out.append('<line x1="%.3f" y1="%.3f" x2="%.3f" y2="%.3f" stroke-width="%.3f"/>' % (x1, -y1, x2, -y2, w))
        elif s[0] == "poly":
            pts, w = s[1], s[2]
            out.append('<polyline fill="none" stroke-width="%.3f" points="%s"/>' % (w, " ".join("%.3f,%.3f" % (a, -b) for a, b in pts)))
        elif s[0] == "region":
            out.append('<polygon stroke="none" fill="%s" points="%s"/>' % (color, " ".join("%.3f,%.3f" % (a, -b) for a, b in s[1])))
        elif s[0] == "flash":
            (kind, v), x, y = s[1], s[2], s[3]
            if kind == "C":
                out.append('<circle stroke="none" fill="%s" cx="%.3f" cy="%.3f" r="%.3f"/>' % (color, x, -y, v[0] / 2))
            elif kind in ("R", "O") and len(v) >= 2:
                rx = min(v) / 2 if kind == "O" else 0
                out.append('<rect stroke="none" fill="%s" x="%.3f" y="%.3f" width="%.3f" height="%.3f" rx="%.3f"/>' %
                           (color, x - v[0] / 2, -y - v[1] / 2, v[0], v[1], rx))
            elif kind == "RoundRect" and len(v) >= 9:      # radius, then the 4 corners of the inner rectangle
                r, xs, ys = v[0], v[1:9:2], v[2:9:2]
                x0, x1, y0, y1 = min(xs) - r, max(xs) + r, min(ys) - r, max(ys) + r
                out.append('<rect stroke="none" fill="%s" x="%.3f" y="%.3f" width="%.3f" height="%.3f" rx="%.3f"/>' %
                           (color, x + x0, -(y + y1), x1 - x0, y1 - y0, r))
    return '<g stroke="%s" fill="none" stroke-linecap="round" stroke-linejoin="round">%s</g>' % (color, "".join(out))


def layers(folder):
    """{"F_Cu": shapes, ..., "drills": holes} from a folder of KiCad Gerber and drill files."""
    out = {"drills": []}
    for n in os.listdir(folder):
        p = os.path.join(folder, n)
        m = re.search(r"-(F_Cu|B_Cu|F_Mask|B_Mask|F_Silkscreen|B_Silkscreen|Edge_Cuts)\.g\w+$", n)
        if m:
            out[m.group(1)] = parse(open(p, encoding="utf-8", errors="ignore").read())
        elif n.endswith(".drl"):
            out["drills"] += drills(open(p, encoding="utf-8", errors="ignore").read())
    return out


def view(folder, side="top", px=900):
    """The board as the factory will make it, seen from the top or the bottom, as an SVG."""
    L = layers(folder)
    edge = [p for s in L.get("Edge_Cuts", []) if s[0] == "line" for p in ((s[1], s[2]), (s[3], s[4]))]
    if not edge:
        raise ValueError("The board outline (Edge.Cuts) is missing from the Gerbers.")
    x0, x1 = min(p[0] for p in edge), max(p[0] for p in edge)
    y0, y1 = min(p[1] for p in edge), max(p[1] for p in edge)
    f = "F" if side == "top" else "B"
    pad = 1.0
    w, h = x1 - x0 + 2 * pad, y1 - y0 + 2 * pad
    flip = ' transform="translate(%.3f 0) scale(-1 1)"' % (2 * x0 + (x1 - x0)) if side == "bottom" else ""   # seen from below: mirrored
    body = ['<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" rx="0.6" fill="%s"/>' % (x0, -y1, x1 - x0, y1 - y0, COLORS["board"]),
            _svg_shapes(L.get(f + "_Cu", []), COLORS["copper_masked"]),
            _svg_shapes([s for s in L.get(f + "_Mask", [])], COLORS["pad"]),        # mask openings: bare copper, gold
            _svg_shapes(L.get(f + "_Silkscreen", []), COLORS["silk"]),
            "".join('<circle cx="%.3f" cy="%.3f" r="%.3f" fill="%s"/>' % (x, -y, d / 2, COLORS["hole"]) for x, y, d in L["drills"]),
            _svg_shapes(L.get("Edge_Cuts", []), COLORS["edge"])]
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="%.3f %.3f %.3f %.3f">'
            '<rect x="%.3f" y="%.3f" width="%.3f" height="%.3f" fill="#14202b"/><g%s>%s</g></svg>' %
            (px, round(px * h / w), x0 - pad, -y1 - pad, w, h, x0 - pad, -y1 - pad, w, h, flip, "".join(body)))
