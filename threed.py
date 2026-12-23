"""3D files (features 552-559): the AI writes OpenSCAD code, OpenSCAD on the Pi builds a real STL, and Python checks it.

Checks on every model:
  - Size: the model is measured. If you asked for "a 40 mm box" and it's 42 mm, it says so.
  - Printable: every edge of the surface must be shared by exactly 2 triangles (no holes), and it must fit on the print bed.
  - Safe code: OpenSCAD code can't read files on the Pi (import, include and use are refused).
"""
import os
import re
import struct
import subprocess
import tempfile

BED = (220, 220, 250)                      # a common 3D printer's bed (like an Ender 3), in mm
ASK = re.compile(r"\b(?:3d[\s-]*(?:print(?:able|ed|er)?|model|file|part|design)|stl\b|openscad|\.scad\b|3mf\b)", re.I)
NOTE = ("\nThey want a 3D model. Write it as OpenSCAD code in ONE ```openscad block. Use millimeters. Put every size in a variable at "
        "the top (like width = 40;). Use only cube, cylinder, sphere, translate, rotate, scale, mirror, union, difference, intersection, "
        "hull, linear_extrude and polygon. Use $fn = 64; for round parts. Put the model on the build plate (z from 0 up). "
        "Then one short sentence saying what the sizes are.")


def wanted(text):
    return bool(ASK.search(text or ""))


def code_from(answer):
    m = re.search(r"```(?:openscad|scad)?\s*\n(.*?)```", answer or "", re.S | re.I)
    return m.group(1).strip() if m else None


def safe(code):
    """OpenSCAD can read files (import, include, use): refused, so a model can't read anything on the Pi."""
    if re.search(r"\b(?:import|include|use|surface)\s*[<(]", code):
        raise ValueError("The model's code tried to read a file, so it wasn't built.")
    if len(code) > 20000:
        raise ValueError("The model's code is too long.")


def triangles(stl):
    """The triangles of an STL file (ASCII or binary), as a list of 3 (x, y, z) points."""
    if stl[:5].lower() == b"solid" and b"facet" in stl[:400]:
        pts = [tuple(map(float, m.groups())) for m in re.finditer(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", stl)]
        return [pts[i:i + 3] for i in range(0, len(pts) - 2, 3)]
    n = struct.unpack("<I", stl[80:84])[0]
    out = []
    for i in range(n):
        v = struct.unpack("<12f", stl[84 + i * 50: 84 + i * 50 + 48])
        out.append([v[3:6], v[6:9], v[9:12]])
    return out


def measure(tris):
    xs = [p[0] for t in tris for p in t]
    ys = [p[1] for t in tris for p in t]
    zs = [p[2] for t in tris for p in t]
    return (round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2), round(max(zs) - min(zs), 2)), min(zs)


def watertight(tris):
    """Every edge shared by exactly 2 triangles: a closed surface with no holes."""
    edges = {}
    key = lambda p: tuple(round(c, 4) for c in p)
    for t in tris:
        a, b, c = map(key, t)
        for e in ((a, b), (b, c), (c, a)):
            k = tuple(sorted(e))
            edges[k] = edges.get(k, 0) + 1
    bad = sum(1 for v in edges.values() if v != 2)
    return bad == 0, bad


def asked_sizes(question):
    """Sizes in the question, in mm ("40 mm", "4 cm", "2 inches")."""
    out = []
    for n, unit in re.findall(r"(\d+(?:\.\d+)?)\s*(mm|millimet(?:er|re)s?|cm|centimet(?:er|re)s?|in(?:ch(?:es)?)?\b|\")", question or "", re.I):
        v = float(n) * (10 if unit.lower().startswith("c") else 25.4 if unit.lower().startswith("in") or unit == '"' else 1)
        out.append(round(v, 2))
    return out


def build(code, question="", timeout=180, expect=None):
    """Builds the STL with OpenSCAD and checks it. Returns (stl bytes, report)."""
    safe(code)
    with tempfile.TemporaryDirectory() as d:
        scad, stl = os.path.join(d, "model.scad"), os.path.join(d, "model.stl")
        with open(scad, "w") as f:
            f.write(code)
        try:
            r = subprocess.run(["openscad", "-o", stl, scad], capture_output=True, text=True, timeout=timeout,
                               preexec_fn=lambda: os.nice(10))
        except FileNotFoundError:
            raise ValueError("OpenSCAD isn't installed on the Pi yet. Run: sudo apt install -y openscad")
        except subprocess.TimeoutExpired:
            raise ValueError("The model took too long to build (over %d seconds)." % timeout)
        if r.returncode != 0 or not os.path.exists(stl) or os.path.getsize(stl) < 100:
            err = re.sub(r"in file \S+, ", "", " ".join(l for l in r.stderr.splitlines() if "ERROR" in l))[:200]
            raise ValueError("OpenSCAD couldn't build the model%s." % (": " + err if err else " (it may be empty)"))
        with open(stl, "rb") as f:
            data = f.read()
    tris = triangles(data)
    if not tris:
        raise ValueError("The model came out empty.")
    size, bottom = measure(tris)
    closed, bad_edges = watertight(tris)
    warnings = []
    if not closed:
        warnings.append("the surface has %d open edges, so a slicer may have trouble with it" % bad_edges)
    if any(s > b for s, b in zip(sorted(size), sorted(BED))):
        warnings.append("it's bigger than a %d × %d × %d mm print bed" % BED)
    if abs(bottom) > 0.1:                        # (a ball's lowest point is a flat piece a hair above 0)
        warnings.append("it doesn't sit on the build plate (its bottom is at %.1f mm)" % bottom)
    want = expect if expect is not None else asked_sizes(question)    # (a ready-made shape knows its real outside size)
    missing = [w for w in want if not any(abs(w - s) <= 0.5 for s in size)]
    if want and missing:
        warnings.append("you asked for %s mm, but its outside size is %s mm" % (" and ".join("%g" % w for w in missing), " × ".join("%g" % s for s in size)))
    return data, {"size": size, "triangles": len(tris), "watertight": closed, "warnings": warnings,
                  "size_ok": bool(want) and not missing}


# ------------------------------------------------------------------ ready-made shapes: exact sizes, no AI guesswork
NUM = r"(\d+(?:\.\d+)?)\s*(?:mm|millimet(?:er|re)s?)?"


def _mm(text, word):
    """The size before or after a word: "40 mm wide", "width of 40 mm", "40mm diameter"."""
    m = re.search(NUM + r"\s*(?:" + word + r")", text, re.I) or re.search(r"(?:" + word + r")\s*(?:of|is|=|:)?\s*" + NUM, text, re.I)
    return float(m.group(1)) if m else None


def _cm(text):
    """The request with cm and inches turned into mm, so every number below is in mm."""
    text = re.sub(r"(\d+(?:\.\d+)?)\s*(?:cm|centimet(?:er|re)s?)\b", lambda m: "%g mm" % (float(m.group(1)) * 10), text, flags=re.I)
    return re.sub(r"(\d+(?:\.\d+)?)\s*(?:inch(?:es)?|in\b|\")", lambda m: "%g mm" % round(float(m.group(1)) * 25.4, 2), text, flags=re.I)


def template(question):
    """(OpenSCAD code, a sentence about it) for common shapes, with the sizes from the question, or None."""
    q = _cm(question or "")
    low = q.lower()
    xyz = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*[x×*]\s*(\d+(?:\.\d+)?)", q) or \
        re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*by\s*(\d+(?:\.\d+)?)\s*(?:mm)?\s*by\s*(\d+(?:\.\d+)?)", q, re.I)
    w = float(xyz.group(1)) if xyz else _mm(q, r"wide|width|long|length")
    d = float(xyz.group(2)) if xyz else _mm(q, r"deep|depth")
    h = float(xyz.group(3)) if xyz else _mm(q, r"tall|high|height|thick(?:ness)?")
    wall = _mm(q, r"walls?|wall\s+thickness") or 2
    dia = _mm(q, r"diameter|across|wide\s+circle") or ((_mm(q, r"radius") or 0) * 2) or _mm(q, r"(?:sphere|ball|tube|pipe|ring|cylinder|rod|disc|disk)") or None
    holes = re.search(r"(\d+|two|three|four|four)\s+(?:screw\s+)?holes?", low)
    nholes = {"two": 2, "three": 3, "four": 4}.get(holes.group(1), None) if holes else None
    nholes = nholes or (int(holes.group(1)) if holes and holes.group(1).isdigit() else 0)
    hm = re.search(r"(\d+(?:\.\d+)?)\s*mm\s+(?:screw\s+)?holes?|holes?\s+(?:of|that are|are)?\s*(\d+(?:\.\d+)?)\s*mm", q, re.I)
    hole = float(hm.group(1) or hm.group(2)) if hm else None
    hole = hole if hole and hole < 20 else 3.2                     # (an M3 screw hole by default)
    if re.search(r"\b(?:tube|pipe|ring|sleeve|spacer|bushing)\b", low) and dia:
        inner = _mm(q, r"inner\s+diameter|inside\s+diameter|hole") or max(1, dia - 2 * wall)
        h = h or 10
        return ("$fn = 96;\nouter_d = %g; inner_d = %g; height = %g;\ndifference() {\n  cylinder(h = height, d = outer_d);\n  translate([0, 0, -1]) cylinder(h = height + 2, d = inner_d);\n}\n" % (dia, inner, h),
                "A tube %g mm across (a %g mm hole) and %g mm tall." % (dia, inner, h))
    if re.search(r"\b(?:cylinder|rod|disc|disk|coin|puck|round\s+base)\b", low) and dia:
        h = h or 10
        return ("$fn = 96;\ndiameter = %g; height = %g;\ncylinder(h = height, d = diameter);\n" % (dia, h), "A cylinder %g mm across and %g mm tall." % (dia, h))
    if re.search(r"\b(?:sphere|ball)\b", low) and dia:
        return ("$fn = 96;\ndiameter = %g;\ntranslate([0, 0, diameter / 2]) sphere(d = diameter);\n" % dia, "A ball %g mm across." % dia)
    if re.search(r"\b(?:plate|mount(?:ing)?\s+plate|base\s*plate|panel)\b", low) and w and d:
        t = h or _mm(q, r"thick") or 3
        n = nholes or 4
        inset = max(hole * 1.5, 5)
        corners = [(inset, inset), (w - inset, inset), (w - inset, d - inset), (inset, d - inset)][:n] if n <= 4 else \
                  [(inset + i * (w - 2 * inset) / (n - 1), d / 2) for i in range(n)]
        pts = ", ".join("[%g, %g]" % c for c in corners)
        return ("$fn = 48;\nwidth = %g; depth = %g; thickness = %g; hole_d = %g;\nholes = [%s];\ndifference() {\n  cube([width, depth, thickness]);\n"
                "  for (p = holes) translate([p[0], p[1], -1]) cylinder(h = thickness + 2, d = hole_d);\n}\n" % (w, d, t, hole, pts),
                "A %g × %g mm plate, %g mm thick, with %d holes of %g mm%s." % (w, d, t, len(corners), hole, " (for M3 screws)" if not hm else ""))
    if re.search(r"\b(?:box|case|container|enclosure|tray|bin|holder)\b", low) and w and d and h:
        lid = re.search(r"\blid\b", low) and not re.search(r"\b(?:no|without)\s+(?:a\s+)?lid\b", low)
        code = ("width = %g; depth = %g; height = %g; wall = %g;\n// the box (open at the top)\ndifference() {\n  cube([width, depth, height]);\n"
                "  translate([wall, wall, wall]) cube([width - 2 * wall, depth - 2 * wall, height]);\n}\n" % (w, d, h, wall))
        if lid:
            code += ("// the lid, printed next to the box: its lip fits inside (0.3 mm gap)\ntranslate([width + 10, 0, 0]) union() {\n  cube([width, depth, wall]);\n"
                     "  translate([wall + 0.3, wall + 0.3, wall]) difference() {\n    cube([width - 2 * wall - 0.6, depth - 2 * wall - 0.6, 4]);\n"
                     "    translate([wall, wall, -1]) cube([width - 4 * wall - 0.6, depth - 4 * wall - 0.6, 6]);\n  }\n}\n")
        return code, "A box %g × %g × %g mm with %g mm walls%s." % (w, d, h, wall, ", plus a lid that fits inside it" if lid else ", open at the top")
    w = w or _mm(q, r"(?:cube|block|brick)")
    if re.search(r"\b(?:cube|block|brick|cuboid)\b", low) and w:
        d, h = d or w, h or w
        return ("width = %g; depth = %g; height = %g;\ncube([width, depth, height]);\n" % (w, d, h), "A solid block %g × %g × %g mm." % (w, d, h))
    return None
