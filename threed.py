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
NOTE = ("\nThey want a 3D model. If they didn't give sizes, choose sensible ones yourself (don't ask). Write it as OpenSCAD code in ONE ```openscad block. Use millimeters. Put every size in a variable at "
        "the top (like width = 40;). Use only cube, cylinder, sphere, translate, rotate, scale, mirror, union, difference, intersection, "
        "hull, linear_extrude and polygon. Use $fn = 64; for round parts. Put the model on the build plate (z from 0 up). "
        "Then one short sentence saying what the sizes are.")


def wanted(text):
    return bool(ASK.search(text or ""))


def code_from(answer):
    m = re.search(r"```(?:openscad|scad)?\s*\n(.*?)```", answer or "", re.S | re.I)
    if not m:       # (the answer ran out of room before the closing ```: the code so far, if it builds, is still the model)
        m = re.search(r"```(?:openscad|scad)\s*\n(.+)$", answer or "", re.S | re.I)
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


# ---------------------------------------------------------------- 🤖 ready-made robot parts (feature 542): real sizes, Python writes the code
PART = re.compile(r"\b(servo\s+(?:mount|bracket|holder)|sg90\s+(?:mount|holder)|l[\s-]?bracket|angle\s+bracket|corner\s+bracket|wheel|gear|"
                  r"(?:ultrasonic|hc-?sr04|distance)\s+sensor\s+(?:holder|mount|bracket)|sensor\s+(?:holder|mount))\b", re.I)


def part(question):
    """(OpenSCAD code, a sentence) for robot parts, with sizes from the question where given, else common ones."""
    q = _cm(question or "")
    m = PART.search(q)
    if not m:
        return None
    k = m.group(1).lower()
    hole = _mm(q, r"(?:screw\s+)?holes?") or 3.2
    if "servo" in k or "sg90" in k:                          # an SG90 micro servo: body 22.8 × 12.6 mm, screw ears 32.3 mm apart
        t = _mm(q, r"thick(?:ness)?") or 3
        return ("$fn = 40;\n// SG90 micro servo mount: the servo drops into the slot, 2 screws through its ears\nplate_w = 44; plate_d = 20; thickness = %g;\n"
                "slot_w = 23.2; slot_d = 12.9; ear_spacing = 27.8; ear_hole = 1.8; mount_hole = %g;\n"
                "difference() {\n  cube([plate_w, plate_d, thickness]);\n  translate([(plate_w - slot_w) / 2, (plate_d - slot_d) / 2, -1]) cube([slot_w, slot_d, thickness + 2]);\n"
                "  for (x = [-ear_spacing / 2, ear_spacing / 2]) translate([plate_w / 2 + x, plate_d / 2, -1]) cylinder(h = thickness + 2, d = ear_hole);\n"
                "  for (x = [3.5, plate_w - 3.5]) for (y = [3.5, plate_d - 3.5]) translate([x, y, -1]) cylinder(h = thickness + 2, d = mount_hole);\n}\n" % (t, hole),
                "A mount for an SG90 micro servo: a 23.2 × 12.9 mm slot (0.4 mm bigger than the servo), its two ear holes 27.8 mm apart, "
                "and four %g mm holes to screw it down. Check your servo's size first: some clones differ." % hole)
    if "bracket" in k:
        w = _mm(q, r"wide|width") or 20
        leg = _mm(q, r"long|length|legs?") or 30
        t = _mm(q, r"thick(?:ness)?") or 3
        return ("$fn = 40;\nwidth = %g; leg = %g; thickness = %g; hole_d = %g;\nmodule leg_plate() difference() {\n  cube([width, leg, thickness]);\n"
                "  translate([width / 2, leg * 0.6, -1]) cylinder(h = thickness + 2, d = hole_d);\n}\nleg_plate();\n"
                "translate([0, thickness, 0]) rotate([90, 0, 0]) leg_plate();\n"
                "// a small fillet to make the corner stronger\ntranslate([0, thickness, thickness]) rotate([0, 90, 0]) linear_extrude(width) polygon([[0, 0], [-4, 0], [0, 4]]);\n" % (w, leg, t, hole),
                "An L-bracket %g mm wide with two %g mm legs, %g mm thick, a %g mm hole in each leg and a strengthening fillet." % (w, leg, t, hole))
    if "wheel" in k:
        dia = _mm(q, r"diameter|across|wide|big") or 60
        wd = _mm(q, r"thick|width|tread") or 10
        shaft = _mm(q, r"shaft|axle|bore") or (5 if re.search(r"\b(?:tt|yellow|gear)\s*motor\b", q, re.I) else 3)
        return ("$fn = 96;\ndiameter = %g; width = %g; shaft = %g; spokes = 5;\ndifference() {\n  union() {\n"
                "    difference() { cylinder(h = width, d = diameter - 2.4); translate([0, 0, -1]) cylinder(h = width + 2, d = diameter - 10); }\n"
                "    cylinder(h = width, d = shaft + 8);\n    for (i = [0 : spokes - 1]) rotate([0, 0, i * 360 / spokes]) translate([0, -2, 0]) cube([diameter / 2 - 3, 4, width]);\n"
                "    // tread ridges for grip (they reach exactly the full diameter)\n    for (i = [0 : 35]) rotate([0, 0, i * 10]) translate([diameter / 2 - 2, -0.8, 0]) cube([2, 1.6, width]);\n  }\n"
                "  translate([0, 0, -1]) cylinder(h = width + 2, d = shaft + 0.2);\n}\n" % (dia, wd, shaft),
                "A wheel %g mm across and %g mm wide, with 5 spokes, grip ridges and a %g mm hole for the shaft (0.2 mm loose)." % (dia, wd, shaft))
    if "gear" in k:
        teeth = int(re.search(r"(\d{1,3})\s*(?:teeth|tooth)", q, re.I).group(1)) if re.search(r"(\d{1,3})\s*(?:teeth|tooth)", q, re.I) else 20
        mod = _mm(q, r"module") or 1.5
        wd = _mm(q, r"thick|width") or 6
        shaft = _mm(q, r"shaft|axle|bore") or 5
        teeth = max(8, min(120, teeth))
        return ("$fn = 64;\nteeth = %d; module_size = %g; thickness = %g; shaft = %g;\npitch_d = teeth * module_size;\n"
                "difference() {\n  union() {\n    cylinder(h = thickness, d = pitch_d - 2.5 * module_size);\n"
                "    for (i = [0 : teeth - 1]) rotate([0, 0, i * 360 / teeth]) translate([pitch_d / 2 - 1.6 * module_size, 0, 0])\n"
                "      linear_extrude(thickness) polygon([[0, -0.75 * module_size], [2.6 * module_size, -0.3 * module_size], [2.6 * module_size, 0.3 * module_size], [0, 0.75 * module_size]]);\n"
                "  }\n  translate([0, 0, -1]) cylinder(h = thickness + 2, d = shaft + 0.2);\n}\n" % (teeth, mod, wd, shaft),
                "A spur gear with %d teeth, module %g (%g mm across at the pitch circle) and a %g mm shaft hole. Two gears mesh when they have "
                "the same module. The teeth are simple trapezoids, fine for slow robot gears, not a precise involute gearbox." % (teeth, mod, teeth * mod, shaft))
    # an HC-SR04 ultrasonic sensor: two 16 mm "eyes", 26 mm apart (centre to centre), on a 45 × 20 mm board
    t = _mm(q, r"thick(?:ness)?") or 2.5
    return ("$fn = 64;\n// HC-SR04 holder: the two sensor cans push through the holes\nplate_w = 50; plate_h = 26; thickness = %g; eye_d = 16.4; eye_spacing = 26; foot = 15;\n"
            "difference() {\n  cube([plate_w, thickness, plate_h]);\n  for (x = [-eye_spacing / 2, eye_spacing / 2]) translate([plate_w / 2 + x, -1, plate_h / 2]) rotate([-90, 0, 0]) cylinder(h = thickness + 2, d = eye_d);\n}\n"
            "// the foot, with 2 screw holes\ndifference() {\n  translate([0, 0, 0]) cube([plate_w, foot, thickness]);\n"
            "  for (x = [6, plate_w - 6]) translate([x, foot - 6, -1]) cylinder(h = thickness + 2, d = %g);\n}\n" % (t, hole),
            "A holder for an HC-SR04 ultrasonic sensor: two 16.4 mm holes 26 mm apart for its sensors, and a foot with two %g mm screw holes." % hole)


# ---------------------------------------------------------------- 🗂️ more 3D formats: OBJ and 3MF (feature 538)
def _mesh(stl):
    verts, index, faces = [], {}, []
    for t in triangles(stl):
        f = []
        for p in t:
            key = tuple(round(c, 4) for c in p)
            if key not in index:
                index[key] = len(verts)
                verts.append(key)
            f.append(index[key])
        if len(set(f)) == 3:
            faces.append(f)
    return verts, faces


def to_obj(stl, name="model"):
    verts, faces = _mesh(stl)
    return ("# %s, made by Pi AI (units: mm)\no %s\n" % (name, name) + "".join("v %g %g %g\n" % v for v in verts) +
            "".join("f %d %d %d\n" % (a + 1, b + 1, c + 1) for a, b, c in faces)).encode()


def to_3mf(stl, name="model"):
    import io as _io
    import zipfile
    verts, faces = _mesh(stl)
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             '<metadata name="Title">%s</metadata><resources><object id="1" type="model"><mesh><vertices>%s</vertices><triangles>%s</triangles></mesh></object>'
             '</resources><build><item objectid="1"/></build></model>' % (
                 name, "".join('<vertex x="%g" y="%g" z="%g"/>' % v for v in verts), "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(f) for f in faces)))
    buf = _io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
        z.writestr("3D/3dmodel.model", model)
    return buf.getvalue()


# ---------------------------------------------------------------- ✏️ change a model by asking (feature 543)
EDIT = re.compile(r"^\s*(?:please\s+|can\s+you\s+)?(?:make|change|set|add|put|give\s+it|increase|decrease|double|halve)\b.{2,120}$", re.I)
WORDS = [(r"walls?|wall\s+thickness", ["wall"]), (r"thick(?:er|ness)?|thin(?:ner)?", ["thickness", "wall"]), (r"tall(?:er)?|high(?:er)?|height", ["height"]),
         (r"wide(?:r)?|width", ["width", "plate_w"]), (r"deep(?:er)?|depth", ["depth", "plate_d"]), (r"long(?:er)?|length|legs?", ["leg", "length"]),
         (r"diameter|across|big(?:ger)?|small(?:er)?", ["diameter", "outer_d"]), (r"holes?", ["hole_d", "mount_hole", "inner_d"]),
         (r"shaft|axle|bore", ["shaft"]), (r"teeth|tooth", ["teeth"])]


def edit(code, request):
    """Changes the model's size variables as asked. Returns (new code, what changed) or (None, why not)."""
    r = _cm(request)
    vars_ = dict(re.findall(r"\b([a-z_]+)\s*=\s*(-?\d+(?:\.\d+)?)\s*;", code))
    changes = []
    holes = re.search(r"\badd\s+(\d+|two|three|four)\s+(?:screw\s+)?holes?", r, re.I)
    if holes:                                             # add screw holes through the bottom, near the corners
        n = {"two": 2, "three": 3, "four": 4}.get(holes.group(1).lower()) or int(holes.group(1))
        w, d = float(vars_.get("width", vars_.get("plate_w", 0)) or 0), float(vars_.get("depth", vars_.get("plate_d", 0)) or 0)
        if not w or not d:
            return None, "I can only add holes to boxes and plates (it needs a width and a depth)"
        hm = re.search(r"(\d+(?:\.\d+)?)\s*mm\s+(?:screw\s+)?holes?", r, re.I)
        hd = float(hm.group(1)) if hm else 3.2
        pts = [(6, 6), (w - 6, d - 6), (w - 6, 6), (6, d - 6)][:min(n, 4)]
        code = "difference() {\nunion() {\n%s}\n// %d added screw holes\n%s}\n" % (code, len(pts), "".join(
            "translate([%g, %g, -1]) cylinder(h = 50, d = %g, $fn = 32);\n" % (x, y, hd) for x, y in pts))
        changes.append("added %d holes of %g mm near the corners" % (len(pts), hd))
    for clause in re.split(r"\s*(?:,|\band\b|;)\s*", r):    # ("make the walls 3 mm thick and 10 mm taller": two changes)
        pat_names = next(((pat, names) for pat, names in WORDS if re.search(r"\b(?:%s)\b" % pat, clause, re.I)), None)
        if not pat_names or re.search(r"\badd\s+\S+\s+(?:screw\s+)?holes?", clause, re.I):
            continue
        name = next((n for n in pat_names[1] if n in vars_), None)
        if not name:
            continue
        old = float(vars_[name])
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm\s+)?(?:more|bigger|taller|wider|longer|deeper|thicker|larger)", clause, re.I)
        m2 = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm\s+)?(?:less|smaller|shorter|narrower|thinner)", clause, re.I)
        m3 = re.search(r"(?:to|=|be|is)\s*(\d+(?:\.\d+)?)\s*(?:mm|teeth)?", clause, re.I) or re.search(r"(\d+(?:\.\d+)?)\s*(?:mm|teeth)\b", clause, re.I)
        if m:
            new = old + float(m.group(1))
        elif m2:
            new = old - float(m2.group(1))
        elif re.search(r"\b(?:twice|double)\b", clause, re.I):
            new = old * 2
        elif re.search(r"\bhalf|halve\b", clause, re.I):
            new = old / 2
        elif m3:
            new = float(m3.group(1))
        else:
            continue
        if new <= 0:
            return None, "that would make the %s %g mm" % (name.replace("_", " "), new)
        code = re.sub(r"\b%s\s*=\s*-?\d+(?:\.\d+)?\s*;" % name, "%s = %g;" % (name, new), code, count=1)
        changes.append("%s: %g → %g%s" % (name.replace("_", " "), old, new, "" if name == "teeth" else " mm"))
        vars_[name] = str(new)
    return (code, changes) if changes else (None, "I couldn't tell which size to change. Try \"make the walls 3 mm thick\" or \"make it 10 mm taller\"")


# ---------------------------------------------------------------- 🔦 laser-cutter and CNC outlines: SVG and DXF (feature 544)
LASER = re.compile(r"\b(?:laser[\s-]*cut(?:ter|ting)?|laser|dxf|cnc|router\s+file|cut\s+(?:it\s+)?(?:out\s+)?of\s+(?:wood|acrylic|plywood|mdf))\b", re.I)


def outlines(question):
    """Flat pieces to cut: a plate with holes, or the 5 panels of an open box. Returns (pieces, sentence) where each piece is
    (name, width, height, [(hole x, hole y, hole diameter)])."""
    q = _cm(question or "")
    xyz = re.search(r"(\d+(?:\.\d+)?)\s*(?:mm)?\s*[x×*]\s*(\d+(?:\.\d+)?)(?:\s*(?:mm)?\s*[x×*]\s*(\d+(?:\.\d+)?))?", q)
    mat = _mm(q, r"(?:material|wood|acrylic|plywood|mdf|sheet)") or 3
    if re.search(r"\b(?:box|case|enclosure)\b", q, re.I) and xyz and xyz.group(3):
        w, d, h = (float(xyz.group(i)) for i in (1, 2, 3))
        pieces = [("bottom", w, d, []), ("front", w, h - mat, []), ("back", w, h - mat, []),
                  ("left side", d - 2 * mat, h - mat, []), ("right side", d - 2 * mat, h - mat, [])]
        return pieces, ("The 5 panels of an open box %g × %g × %g mm outside, for %g mm material: the sides sit on the bottom and between "
                        "the front and back, so the outside size comes out right. Glue the edges." % (w, d, h, mat))
    if xyz:
        w, d = float(xyz.group(1)), float(xyz.group(2))
        nh = re.search(r"(\d+|two|three|four)\s+(?:screw\s+)?holes?", q, re.I)
        n = ({"two": 2, "three": 3, "four": 4}.get(nh.group(1).lower()) or int(nh.group(1))) if nh else 4
        hd = _mm(q, r"(?:screw\s+)?holes?") or 3.2
        inset = max(5, hd * 1.5)
        holes = [(inset, inset, hd), (w - inset, inset, hd), (w - inset, d - inset, hd), (inset, d - inset, hd)][:min(n, 4)]
        return [("plate", w, d, holes)], "A %g × %g mm plate with %d holes of %g mm, %g mm in from the edges." % (w, d, len(holes), hd, inset)
    return None


def svg_of(pieces, gap=5):
    x, out, H = gap, [], max(p[2] for p in pieces) + 2 * gap
    for name, w, h, holes in pieces:
        out.append('<g><title>%s</title><rect x="%g" y="%g" width="%g" height="%g" fill="none" stroke="red" stroke-width="0.1"/>' % (name, x, gap, w, h))
        out += ['<circle cx="%g" cy="%g" r="%g" fill="none" stroke="red" stroke-width="0.1"/>' % (x + hx, gap + hy, hd / 2) for hx, hy, hd in holes]
        out.append("</g>")
        x += w + gap
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%gmm" height="%gmm" viewBox="0 0 %g %g">%s</svg>' % (x, H, x, H, "".join(out))).encode()


def dxf_of(pieces, gap=5):
    ents, x = [], gap
    line = lambda a, b, c, d: "0\nLINE\n8\nCUT\n10\n%g\n20\n%g\n30\n0\n11\n%g\n21\n%g\n31\n0\n" % (a, b, c, d)
    for name, w, h, holes in pieces:
        ents += [line(x, gap, x + w, gap), line(x + w, gap, x + w, gap + h), line(x + w, gap + h, x, gap + h), line(x, gap + h, x, gap)]
        ents += ["0\nCIRCLE\n8\nCUT\n10\n%g\n20\n%g\n30\n0\n40\n%g\n" % (x + hx, gap + h - hy, hd / 2) for hx, hy, hd in holes]
        x += w + gap
    return ("0\nSECTION\n2\nHEADER\n9\n$INSUNITS\n70\n4\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n%s0\nENDSEC\n0\nEOF\n" % "".join(ents)).encode()


# ---------------------------------------------------------------- 🖨️ G-code: the STL sliced on the Pi (feature 586)
# Slic3r (sudo apt install slic3r) turns the STL into the layer-by-layer moves your printer follows. These are safe starting
# settings for common printers with a 0.4 mm nozzle and 1.75 mm filament; check them against your printer before printing.
PRINTERS = {
    "ender3": {"name": "Creality Ender 3 (220 × 220 mm)", "bed": (220, 220)},
    "prusa_mk3": {"name": "Prusa i3 MK3 (250 × 210 mm)", "bed": (250, 210)},
    "bambu_a1": {"name": "Bambu Lab A1 (256 × 256 mm)", "bed": (256, 256)},
}
MATERIALS = {"PLA": (205, 60), "PETG": (235, 75), "TPU": (225, 50)}     # nozzle °C, bed °C
GCODE_ASK = re.compile(r"\b(?:g[\s-]?code|slice(?:\s+it)?|slicing|ready\s+to\s+print|print\s+file\s+for\s+my\s+printer)\b", re.I)


def gcode_time(gcode):
    """A print-time estimate: every move's length ÷ its speed, plus a little for each layer change (Slic3r 1.3 doesn't estimate it)."""
    x = y = z = e = 0.0
    f, total, layers = 1800.0, 0.0, set()
    for line in gcode.splitlines():
        if not line.startswith(("G0", "G1")):
            continue
        parts = {p[0]: float(p[1:]) for p in line.split(";")[0].split()[1:] if p[:1] in "XYZEF" and re.fullmatch(r"-?[\d.]+", p[1:])}
        f = parts.get("F", f)
        nx, ny, nz = parts.get("X", x), parts.get("Y", y), parts.get("Z", z)
        dist = ((nx - x) ** 2 + (ny - y) ** 2 + (nz - z) ** 2) ** 0.5
        if dist == 0 and "E" in parts:
            dist = abs(parts["E"] - e)                  # (a retraction: the filament moves, not the head)
        total += dist / (f / 60.0) if f else 0
        if nz != z:
            layers.add(round(nz, 3))
        x, y, z, e = nx, ny, nz, parts.get("E", e)
    return total * 1.15 + 2 * len(layers), len(layers)    # (+15%: speeding up and slowing down at corners)


def slice_stl(stl, printer="ender3", material="PLA", layer=0.2, infill=20, supports=False, timeout=300):
    """(gcode bytes, report). Raises ValueError with a plain reason if it can't."""
    import shutil
    import subprocess
    import tempfile
    exe = shutil.which("slic3r") or shutil.which("prusa-slicer")
    if not exe:
        raise ValueError("The slicer isn't installed on the Pi. Run  bash setup-all.sh  again to install it.")
    pr, (t_noz, t_bed) = PRINTERS.get(printer, PRINTERS["ender3"]), MATERIALS.get(material, MATERIALS["PLA"])
    size = list(measure(triangles(stl))[0])
    if size[0] > pr["bed"][0] - 10 or size[1] > pr["bed"][1] - 10:
        raise ValueError("At %g × %g mm it's too big for the %s's bed." % (size[0], size[1], pr["name"]))
    bx, by = pr["bed"]
    with tempfile.TemporaryDirectory() as d:
        src, out = os.path.join(d, "model.stl"), os.path.join(d, "model.gcode")
        with open(src, "wb") as fh:
            fh.write(stl)
        cmd = [exe, "--no-gui", "--output", out, "--layer-height", str(layer), "--first-layer-height", str(max(layer, 0.2)),
               "--fill-density", "%d%%" % infill, "--nozzle-diameter", "0.4", "--filament-diameter", "1.75",
               "--temperature", str(t_noz), "--first-layer-temperature", str(t_noz + 5), "--bed-temperature", str(t_bed),
               "--first-layer-bed-temperature", str(t_bed), "--bed-shape", "0x0,%dx0,%dx%d,0x%d" % (bx, bx, by, by),
               "--print-center", "%d,%d" % (bx // 2, by // 2), "--skirts", "1", "--gcode-flavor", "marlin",
               "--start-gcode", "G28 ; home\\nG1 Z5 F3000\\nG92 E0", "--end-gcode", "M104 S0\\nM140 S0\\nG28 X0\\nM84"]
        if supports:
            cmd.append("--support-material")
        cmd.append(src)
        if "prusa" in exe:
            # (PrusaSlicer: used on the newest Raspberry Pi OS, where Slic3r was removed from Debian "trixie")
            cmd = [exe, "--export-gcode", "--output", out, "--layer-height", str(layer), "--first-layer-height", str(max(layer, 0.2)),
                   "--fill-density", "%d%%" % infill, "--nozzle-diameter", "0.4", "--filament-diameter", "1.75",
                   "--temperature", str(t_noz), "--first-layer-temperature", str(t_noz + 5), "--bed-temperature", str(t_bed),
                   "--first-layer-bed-temperature", str(t_bed), "--bed-shape", "0x0,%dx0,%dx%d,0x%d" % (bx, bx, by, by),
                   "--center", "%d,%d" % (bx // 2, by // 2), "--skirts", "1", "--gcode-flavor", "marlin2",
                   "--start-gcode", "G28 ; home\nG1 Z5 F3000\nG92 E0", "--end-gcode", "M104 S0\nM140 S0\nG28 X0\nM84"
                   ] + (["--support-material"] if supports else []) + [src]
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if p.returncode or not os.path.exists(out):
            raise ValueError("The slicer couldn't slice it: " + (p.stderr or p.stdout).strip()[-200:])
        with open(out, "rb") as fh:
            gcode = fh.read()
    text = gcode.decode("utf-8", "replace")
    m = re.search(r"filament used = ([\d.]+)mm(?: \(([\d.]+)cm3\))?", text)                  # (Slic3r)
    m2 = re.search(r"filament used \[mm\] = ([\d.]+)", text)                                   # (PrusaSlicer)
    m3 = re.search(r"filament used \[cm3\] = ([\d.]+)", text)
    mm = float(m.group(1)) if m else (float(m2.group(1)) if m2 else None)
    cm3 = float(m.group(2)) if m and m.group(2) else (float(m3.group(1)) if m3 else (mm * 3.1416 * 0.875 ** 2 / 1000 if mm else None))
    seconds, n_layers = gcode_time(text)
    grams = round(cm3 * {"PLA": 1.24, "PETG": 1.27, "TPU": 1.21}.get(material, 1.24), 1) if cm3 else None
    return gcode, {"printer": pr["name"], "material": material, "nozzle": t_noz, "bed": t_bed, "layer": layer, "infill": infill, "supports": supports,
                   "layers": n_layers, "minutes": round(seconds / 60), "filament_m": round(mm / 1000, 2) if mm else None, "grams": grams,
                   "size": size}


def gcode_summary(rep):
    h, m = divmod(rep["minutes"], 60)
    return ("🖨️ **Sliced for the %s** in %s: %g mm layers, %d%% infill%s. **%d layers**, about **%s** to print, using about **%s m** of filament "
            "(**%s g**). Nozzle %d °C, bed %d °C. The time is an estimate (real printers are often 10-30%% slower). Check the settings match your "
            "printer before printing." % (rep["printer"], rep["material"], rep["layer"], rep["infill"], ", with supports" if rep["supports"] else "",
                                          rep["layers"], ("%d h %d min" % (h, m)) if h else "%d min" % m, rep["filament_m"], rep["grams"], rep["nozzle"], rep["bed"]))


# ---------------------------------------------------------------- 📐 STEP files for CAD programs (feature 585)
# STL is just triangles; CAD programs (Fusion, FreeCAD, SolidWorks, Onshape) prefer STEP. This uses OpenCascade through
# CadQuery's OCP (pip install cadquery-ocp): every triangle becomes a face, they're sewn into one closed solid, and
# flat neighbours are merged back into whole faces, so a box comes out as 6 faces, not 12 triangles.
def to_step(stl, name="model"):
    """STEP file bytes for an STL. Raises ValueError if OCP isn't installed or the shape can't be made solid."""
    try:
        from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
        from OCP.gp import gp_Pnt
        from OCP.TopoDS import TopoDS
        from OCP.TopAbs import TopAbs_SHELL, TopAbs_FACE
        from OCP.TopExp import TopExp_Explorer
        from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
        from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
        from OCP.Interface import Interface_Static
        from OCP.IFSelect import IFSelect_RetDone
    except ImportError:
        raise ValueError("Making STEP files needs CadQuery's OCP on the Pi: pip install cadquery-ocp")
    tris = triangles(stl)
    if len(tris) > 60000:
        raise ValueError("That model has too many triangles (%d) to turn into a STEP file on a Pi." % len(tris))
    sew = BRepBuilderAPI_Sewing(1e-4)
    for t in tris:
        poly = BRepBuilderAPI_MakePolygon(gp_Pnt(*t[0]), gp_Pnt(*t[1]), gp_Pnt(*t[2]), True)
        if poly.IsDone():
            f = BRepBuilderAPI_MakeFace(poly.Wire(), True)
            if f.IsDone():
                sew.Add(f.Face())
    sew.Perform()
    shape = sew.SewedShape()
    ex = TopExp_Explorer(shape, TopAbs_SHELL)
    solid = None
    if ex.More():
        ms = BRepBuilderAPI_MakeSolid(TopoDS.Shell(ex.Current()) if hasattr(TopoDS, "Shell") else TopoDS.Shell_s(ex.Current()))
        if ms.IsDone():
            solid = ms.Solid()
    result = solid if solid is not None else shape
    try:
        u = ShapeUpgrade_UnifySameDomain(result, True, True, False)
        u.Build()
        result = u.Shape()
    except Exception:
        pass
    faces = 0
    ex = TopExp_Explorer(result, TopAbs_FACE)
    while ex.More():
        faces += 1
        ex.Next()
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "model.step")
        w = STEPControl_Writer()
        Interface_Static.SetCVal_s("write.step.product.name", name[:60])
        w.Transfer(result, STEPControl_AsIs)
        if w.Write(out) != IFSelect_RetDone:
            raise ValueError("The STEP file couldn't be written.")
        with open(out, "rb") as fh:
            data = fh.read()
    return data, {"faces": faces, "solid": solid is not None, "triangles": len(tris)}
