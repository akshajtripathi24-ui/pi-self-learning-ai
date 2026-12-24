"""More for circuit boards (features 553, 559, 560, 562, 566, 573, 574, 575).

- schematic():  a KiCad schematic (.kicad_sch) of the board, and a picture of it (SVG, drawn by KiCad itself).
                Each part is a box with its pins named; every pin gets a label with its connection's name, which is how
                KiCad joins pins without drawing every wire. Unused pins get a "not connected" mark.
- breadboard(): a wiring guide (SVG) for trying the circuit on a breadboard first: one breadboard column per connection.
- board_3d():   a 3D model of the finished board (STL, for the 3D viewer) and a STEP file for CAD programs.
- parts():      every part with a real manufacturer part number (only ones checked by hand: anything else says "choose one"
                with a search link), and a footprint check: the footprint's pads must match the part's pins and package.
- cost():       an estimate of what the boards and parts cost (clearly marked as an estimate).
- changes():    what changed between two versions of a board.
"""
import math
import os
import re
import struct
import subprocess
import urllib.parse
import uuid as _uuid

import pcb

G = 2.54                      # KiCad's schematic grid (0.1 inch)


def _u():
    return str(_uuid.uuid4())


def _pins_of(part):
    """[(pad number, pin name)] for a part, in pad order."""
    kind = part["kind"]
    if kind == "header":
        return [(str(i), str(i)) for i in range(1, part.get("pins", 2) + 1)]
    return sorted(pcb.PARTS[kind][2].items(), key=lambda kv: int(re.sub(r"\D", "", kv[0]) or 0))


def _q(s):
    return '"%s"' % str(s).replace("\\", "\\\\").replace('"', "'")


# ---------------------------------------------------------------- 📐 the schematic (feature 553)
def schematic(desc, folder, name):
    """Writes name.kicad_sch and name-schematic.svg. Returns {"sch", "svg", "labels", "unused"}."""
    root = _u()
    net_of = {(r, p): n for n, pins in desc["nets"].items() for r, p in pins}
    lib, placed, items = [], [], []
    kinds_done = {}
    x0, y0, col_w = 25.4, 25.4, 0
    x, y = x0, y0
    labels = unused = 0
    for part in [p for p in desc["parts"] if p["kind"] != "hole"]:
        pins = _pins_of(part)
        left, right = pins[:(len(pins) + 1) // 2], pins[(len(pins) + 1) // 2:]
        if part["kind"] in ("resistor", "capacitor", "led", "diode", "button", "jst2", "terminal", "buzzer", "electrolytic") and len(pins) == 2:
            left, right = pins[:1], pins[1:]
        rows = max(len(left), len(right), 1)
        h = (rows + 1) * G
        w = 5 * G if len(pins) > 4 else 4 * G
        sym = "%s_%d" % (part["kind"], len(pins))
        if sym not in kinds_done:
            kinds_done[sym] = True
            pin_s = []
            for k, (num, pname) in enumerate(left):
                pin_s.append('(pin passive line (at %g %g 0) (length %g) (name %s (effects (font (size 1.27 1.27)))) (number %s (effects (font (size 1.27 1.27)))))'
                             % (-w / 2 - G, h / 2 - G * (k + 1), G, _q(pname), _q(num)))
            for k, (num, pname) in enumerate(right):
                pin_s.append('(pin passive line (at %g %g 180) (length %g) (name %s (effects (font (size 1.27 1.27)))) (number %s (effects (font (size 1.27 1.27)))))'
                             % (w / 2 + G, h / 2 - G * (k + 1), G, _q(pname), _q(num)))
            lib.append('(symbol "piai:%s" (pin_names (offset 0.508)) (in_bom yes) (on_board yes)\n'
                       ' (property "Reference" "U" (at 0 %g 0) (effects (font (size 1.27 1.27))))\n'
                       ' (property "Value" %s (at 0 %g 0) (effects (font (size 1.27 1.27))))\n'
                       ' (property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
                       ' (property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) hide))\n'
                       ' (symbol "%s_0_1" (rectangle (start %g %g) (end %g %g) (stroke (width 0.254) (type default)) (fill (type background))))\n'
                       ' (symbol "%s_1_1" %s))' % (sym, h / 2 + 1.27, _q(pcb.PARTS[part["kind"]][3].split(",")[0]), -h / 2 - 1.27,
                                                   sym, -w / 2, h / 2, w / 2, -h / 2, sym, " ".join(pin_s)))
        if y + h > 180:                                    # (a new column when this one is full)
            x, y = x + col_w + 30 * G / 2.54, y0
            col_w = 0
        cx, cy = round((x + w / 2 + G) / G) * G, round((y + h / 2) / G) * G
        fp = "%s:%s" % (pcb.PARTS[part["kind"]][0], pcb.PARTS[part["kind"]][1].format(n=part.get("pins", 2)))
        placed.append('(symbol (lib_id "piai:%s") (at %g %g 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid %s)\n'
                      ' (property "Reference" %s (at %g %g 0) (effects (font (size 1.27 1.27))))\n'
                      ' (property "Value" %s (at %g %g 0) (effects (font (size 1.27 1.27))))\n'
                      ' (property "Footprint" %s (at %g %g 0) (effects (font (size 1.27 1.27)) hide))\n'
                      ' %s\n (instances (project %s (path "/%s" (reference %s) (unit 1)))))'
                      % (sym, cx, cy, _u(), _q(part["ref"]), cx, cy - h / 2 - 1.27, _q(part.get("value", "")), cx, cy + h / 2 + 1.27,
                         _q(fp), cx, cy, " ".join('(pin %s (uuid %s))' % (_q(n), _u()) for n, _ in pins), _q(name), root, _q(part["ref"])))
        for side, group in ((-1, left), (1, right)):       # a label (the connection's name) at the end of every pin
            for k, (num, pname) in enumerate(group):
                px, py = cx + side * (w / 2 + G), cy - (h / 2 - G * (k + 1))
                net = net_of.get((part["ref"], num))
                if net:
                    items.append('(label %s (at %g %g %d) (fields_autoplaced) (effects (font (size 1.27 1.27)) (justify %s bottom)) (uuid %s))'
                                 % (_q(net), px, py, 180 if side < 0 else 0, "right" if side < 0 else "left", _u()))
                    labels += 1
                else:
                    items.append('(no_connect (at %g %g) (uuid %s))' % (px, py, _u()))
                    unused += 1
        y += h + 4 * G
        col_w = max(col_w, w + 14 * G)
    sch = ('(kicad_sch (version 20230121) (generator pi_ai)\n (uuid %s)\n (paper "A4")\n'
           ' (title_block (title %s) (comment 1 "Made by Pi AI. Pins with the same label are connected."))\n'
           ' (lib_symbols\n%s)\n%s\n%s\n (sheet_instances (path "/" (page "1")))\n)\n'
           % (root, _q(desc["name"]), "\n".join(lib), "\n".join(placed), "\n".join(items)))
    path = os.path.join(folder, name + ".kicad_sch")
    with open(path, "w") as f:
        f.write(sch)
    svg_dir = os.path.join(folder, "sch_svg")
    os.makedirs(svg_dir, exist_ok=True)
    r = subprocess.run(["kicad-cli", "sch", "export", "svg", "--output", svg_dir, "--exclude-drawing-sheet", path],
                       capture_output=True, text=True, timeout=120)
    svgs = [f for f in os.listdir(svg_dir) if f.endswith(".svg")]
    svg_name = None
    if r.returncode == 0 and svgs:
        svg_name = name + "-schematic.svg"
        os.replace(os.path.join(svg_dir, svgs[0]), os.path.join(folder, svg_name))
    return {"sch": os.path.basename(path), "svg": svg_name, "labels": labels, "unused": unused,
            "error": None if svg_name else (r.stderr or r.stdout or "KiCad couldn't draw it")[-300:]}


# ---------------------------------------------------------------- 🧪 breadboard wiring guide (feature 560)
def breadboard(desc):
    """An SVG wiring guide: every connection is one column (like a breadboard column, or a power rail), and every part is a
    row with a dot where each of its legs goes. No crossing wires to untangle: a leg goes straight into its column."""
    POWER = ("VCC", "5V", "3V3", "VIN", "VM", "V+")
    names = list(desc["nets"])
    order = [n for n in names if n in POWER] + [n for n in names if n == "GND"] + [n for n in names if n not in POWER and n != "GND"]
    parts = [p for p in desc["parts"] if p["kind"] != "hole"]
    left, colw, top, roww = 200, 46, 110, 52
    W = max(640, left + colw * len(order) + 30)
    H = top + roww * len(parts) + 84
    cx = {n: left + colw * k + colw // 2 for k, n in enumerate(order)}
    color = lambda n: "#dc2626" if n in POWER else "#111827" if n == "GND" else ["#2563eb", "#16a34a", "#d97706", "#9333ea", "#0891b2", "#db2777", "#65a30d"][order.index(n) % 7]
    s = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" font-family="system-ui, sans-serif" font-size="12">' % (W, H, W),
         '<rect width="%d" height="%d" fill="#f8fafc"/>' % (W, H),
         '<text x="16" y="26" font-size="15" font-weight="700">🧪 Breadboard guide: %s</text>' % desc["name"][:46],
         '<text x="16" y="46" fill="#475569">Each column is one connection (power in red and black). Put each leg in its column.</text>']
    for n in order:                                          # the columns
        s.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="%s" stroke-width="%d" opacity="0.35"/>' % (cx[n], top - 10, cx[n], H - 50, color(n), 6 if n in POWER or n == "GND" else 4))
        s.append('<text x="%d" y="%d" text-anchor="start" font-weight="700" fill="%s" transform="rotate(-45 %d %d)">%s</text>' % (cx[n], top - 16, color(n), cx[n], top - 16, n[:12]))
    steps = []
    for k, p in enumerate(parts):                            # the parts: one row each
        y = top + roww * k + roww // 2
        s.append('<rect x="14" y="%d" width="%d" height="36" rx="6" fill="#e0f2fe" stroke="#0284c7"/>' % (y - 18, left - 26))
        s.append('<text x="22" y="%d" font-weight="700">%s</text><text x="22" y="%d" font-size="11" fill="#334155">%s</text>'
                 % (y - 3, p["ref"], y + 12, (lambda k, v: (k if v.lower() in k.lower() else k + " " + v))(
                     pcb.PARTS[p["kind"]][3].split(",")[0].split("(")[0].strip(), str(p.get("value", "")))[:26]))
        net_of = {pin: n for n, ps in desc["nets"].items() for r, pin in ps if r == p["ref"]}
        legs = [(num, pname, net_of[num]) for num, pname in _pins_of(p) if num in net_of]
        if legs:
            xs = [cx[n] for _, _, n in legs]
            s.append('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#64748b" stroke-width="2"/>' % (left - 12, y, max(xs), y))
        for num, pname, n in legs:
            s.append('<circle cx="%d" cy="%d" r="7" fill="%s"/><text x="%d" y="%d" text-anchor="middle" font-size="9" fill="#fff" font-weight="700">%s</text>'
                     % (cx[n], y, color(n), cx[n], y + 3, pname[:3]))
            steps.append("%s %s → %s" % (p["ref"], ("pin " + pname) if pname != num else "leg " + num, n))
    s.append('<text x="16" y="%d" fill="#475569">On a real breadboard, each column has 5 holes. If a connection needs more legs,</text>' % (H - 36))
    s.append('<text x="16" y="%d" fill="#475569">use two columns and join them with a jumper wire.</text>' % (H - 18))
    s.append("</svg>")
    return "\n".join(s), steps


# ---------------------------------------------------------------- 🧊 3D view and STEP (feature 559)
HEIGHT = {"resistor": 0.6, "led": 0.8, "capacitor": 0.9, "button": 5.0, "npn": 1.1, "header": 8.5, "jst2": 6.0, "nano": 8.0, "ne555": 4.5,
          "ams1117": 1.8, "l7805": 15.0, "tip120": 15.0, "2n3904": 5.0, "diode": 3.0, "electrolytic": 11.0, "terminal": 10.0, "buzzer": 9.5, "hole": 0}
COLOR_NOTE = "The board is 1.6 mm thick; parts are shown as blocks of their real outline and height."


def _box_tris(x0, y0, z0, x1, y1, z1):
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return [(v[a], v[b], v[c]) for a, b, c in f]


def board_3d(pcb_path, desc, folder, name):
    """An STL of the board with every part as a block (for the 3D viewer), and a STEP file made by KiCad."""
    import pcbnew as P
    board = P.LoadBoard(pcb_path)
    bb = board.GetBoardEdgesBoundingBox()
    W, H = P.ToMM(bb.GetWidth()), P.ToMM(bb.GetHeight())
    ox, oy = P.ToMM(bb.GetX()), P.ToMM(bb.GetY())
    tris = _box_tris(0, 0, 0, W, H, 1.6)
    kinds = {p["ref"]: p["kind"] for p in desc["parts"]}
    for fp in board.GetFootprints():
        k = kinds.get(fp.GetReference(), "")
        hgt = HEIGHT.get(k, 2.0)
        if hgt <= 0:
            continue
        b = fp.GetBoundingBox(False, False)
        x0, y0 = P.ToMM(b.GetX()) - ox, P.ToMM(b.GetY()) - oy
        x1, y1 = x0 + P.ToMM(b.GetWidth()), y0 + P.ToMM(b.GetHeight())
        tris += _box_tris(x0, H - y1, 1.6, x1, H - y0, 1.6 + hgt)        # (y flipped: KiCad's y goes down)
    out = bytearray(b"Pi AI board view".ljust(80, b" ")) + struct.pack("<I", len(tris))
    for t in tris:
        out += struct.pack("<3f", 0, 0, 0) + b"".join(struct.pack("<3f", *p) for p in t) + b"\0\0"
    stl = os.path.join(folder, name + "-3d.stl")
    with open(stl, "wb") as f:
        f.write(out)
    step = os.path.join(folder, name + ".step")
    r = subprocess.run(["kicad-cli", "pcb", "export", "step", "--output", step, "--subst-models", "--force", pcb_path],
                       capture_output=True, text=True, timeout=180)
    return {"stl": os.path.basename(stl), "step": os.path.basename(step) if r.returncode == 0 and os.path.exists(step) else None,
            "size": [round(W, 1), round(H, 1)], "tallest": max((HEIGHT.get(k, 0) for k in kinds.values()), default=0) + 1.6}


# ---------------------------------------------------------------- 🛒 real parts and the footprint check (features 562, 566)
# Only part numbers checked by hand. Each says what package it is, so the footprint can be checked against it.
CATALOG = {
    "resistor": {"maker": "Yageo", "mpn": None, "package": "0805", "pins": 2},           # (made from the value: RC0805FR-07 + value + L)
    "led": {"maker": "Lite-On", "mpn": {"red": "LTST-C171KRKT", "green": "LTST-C171KGKT", "yellow": "LTST-C171KSKT"}, "package": "0805", "pins": 2},
    "capacitor": {"maker": "Samsung", "mpn": {"100nF": "CL21B104KBCNNNC"}, "package": "0805", "pins": 2},
    "button": {"maker": "Omron", "mpn": "B3F-1000", "package": "6mm", "pins": 2},
    "npn": {"maker": "onsemi", "mpn": "MMBT3904", "package": "SOT-23", "pins": 3},
    "2n3904": {"maker": "onsemi", "mpn": "2N3904BU", "package": "TO-92", "pins": 3},
    "tip120": {"maker": "onsemi", "mpn": "TIP120G", "package": "TO-220", "pins": 3},
    "ne555": {"maker": "Texas Instruments", "mpn": "NE555P", "package": "DIP-8", "pins": 8},
    "ams1117": {"maker": "Advanced Monolithic Systems", "mpn": "AMS1117-3.3", "package": "SOT-223", "pins": 3},
    "l7805": {"maker": "STMicroelectronics", "mpn": "L7805CV", "package": "TO-220", "pins": 3},
    "diode": {"maker": "Diodes Incorporated", "mpn": "1N4007-T", "package": "DO-41", "pins": 2},
    "terminal": {"maker": "Phoenix Contact", "mpn": "1729128", "package": "5.08", "pins": 2},
    "jst2": {"maker": "JST", "mpn": "B2B-PH-K-S(LF)(SN)", "package": "PH", "pins": 2},
    "nano": {"maker": "Arduino", "mpn": "A000005", "package": "Arduino_Nano", "pins": 30},
    "uno": {"maker": "Arduino", "mpn": "A000066", "package": "Arduino_UNO", "pins": 32},
}


def _res_mpn(value):
    """Yageo's 0805 1% part number for a resistor value: 220 → RC0805FR-07220RL, 1k → RC0805FR-071KL, 4.7k → RC0805FR-074K7L."""
    v = str(value).replace("Ω", "").replace("ohm", "").strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kKmM]?)", v)
    if not m:
        return None
    num, mult = m.group(1), m.group(2).upper()
    if not mult:
        code = (num.replace(".", "R") if "." in num else num + "R")
    else:
        code = num.replace(".", mult) if "." in num else num + mult
    return "RC0805FR-07%sL" % code


def search_link(text):
    return "https://www.digikey.com/en/products/result?keywords=" + urllib.parse.quote(text)


def parts(desc, pcb_path=None):
    """[{ref, kind, value, maker, mpn, link, footprint, check}] for every part. With pcb_path, each footprint's pads are
    checked against the part: the right number of pins, and the same package."""
    pads = {}
    if pcb_path:
        import pcbnew as P
        for fp in P.LoadBoard(pcb_path).GetFootprints():
            pads[fp.GetReference()] = (len({pd.GetNumber() for pd in fp.Pads() if pd.GetNumber()}), str(fp.GetFPID().GetLibItemName()))
    out = []
    for p in desc["parts"]:
        if p["kind"] == "hole":
            continue
        c = CATALOG.get(p["kind"], {})
        mpn = c.get("mpn")
        if p["kind"] == "resistor":
            mpn = _res_mpn(p.get("value", ""))
        elif isinstance(mpn, dict):
            mpn = mpn.get(str(p.get("value", "")).lower()) or mpn.get(str(p.get("value", "")))
        want_pins = len(_pins_of(p)) if p["kind"] != "button" else 2
        check = None
        if p["ref"] in pads:
            n, fpname = pads[p["ref"]]
            norm = lambda t: re.sub(r"[-_.\s]", "", str(t)).lower()
            pkg = norm(c.get("package", ""))
            pins_ok = n == want_pins or (p["kind"] == "button" and n in (2, 4))
            pkg_ok = not pkg or pkg in norm(fpname) or p["kind"] == "header"
            check = {"ok": pins_ok and pkg_ok, "pads": n, "pins": want_pins, "footprint": fpname,
                     "why": None if pins_ok and pkg_ok else ("the footprint has %d pads but the part has %d pins" % (n, want_pins) if not pins_ok else
                                                           "the footprint (%s) isn't a %s package" % (fpname, c.get("package")))}
        desc_text = pcb.PARTS[p["kind"]][3]
        out.append({"ref": p["ref"], "kind": p["kind"], "value": p.get("value", ""), "maker": c.get("maker") if mpn else None, "mpn": mpn,
                    "link": search_link(mpn) if mpn else search_link("%s %s" % (desc_text.split(",")[0], p.get("value", ""))),
                    "choose": None if mpn else "Choose one: %s, %s" % (desc_text, p.get("value", "")), "check": check})
    return out


# ---------------------------------------------------------------- 💵 cost estimate (feature 573)
PART_PRICE = {"resistor": 0.05, "led": 0.15, "capacitor": 0.05, "button": 0.25, "npn": 0.10, "header": 0.40, "jst2": 0.30, "nano": 24.0,
              "uno": 27.0, "ne555": 0.50, "ams1117": 0.30, "l7805": 0.60, "tip120": 0.70, "2n3904": 0.10, "diode": 0.10, "electrolytic": 0.20,
              "terminal": 0.60, "buzzer": 1.20}


def cost(size_mm, desc, boards=5):
    """A rough estimate in US dollars (prices change: it says so). Small 2-layer boards from online PCB makers are
    usually a few dollars for 5 when they fit in 100 × 100 mm; bigger boards cost more by area."""
    w, h = size_mm
    area = w * h / 100.0                                     # cm²
    small = w <= 100 and h <= 100
    board_low, board_high = (2.0, 8.0) if small else (2.0 + 0.04 * area, 8.0 + 0.08 * area)
    each = sum(PART_PRICE.get(p["kind"], 0.5) for p in desc["parts"] if p["kind"] != "hole")
    return {"boards": boards, "board_cost": [round(board_low, 2), round(board_high, 2)], "shipping": [5, 25],
            "parts_each": round(each, 2), "parts_total": round(each * boards, 2),
            "total": [round(board_low + 5 + each * boards, 2), round(board_high + 25 + each * boards, 2)],
            "note": "An estimate from typical prices, not a quote: check the PCB maker's own price calculator. Bigger, thicker or coloured boards, "
                    "assembly and fast shipping cost more."}


# ---------------------------------------------------------------- 🔁 revisions (feature 574)
def changes(old, new):
    """What changed between two board descriptions: parts added/removed/changed, and the size."""
    out = []
    o = {p["ref"]: p for p in old.get("parts", [])}
    n = {p["ref"]: p for p in new.get("parts", [])}
    for r in sorted(set(n) - set(o)):
        out.append("added %s (%s %s)" % (r, n[r]["kind"], n[r].get("value", "")))
    for r in sorted(set(o) - set(n)):
        out.append("removed %s (%s)" % (r, o[r]["kind"]))
    for r in sorted(set(o) & set(n)):
        if (o[r]["kind"], str(o[r].get("value"))) != (n[r]["kind"], str(n[r].get("value"))):
            out.append("%s: %s → %s" % (r, o[r].get("value"), n[r].get("value")))
    if old.get("size_mm") and new.get("size_mm") and old["size_mm"] != new["size_mm"]:
        out.append("size %g × %g mm → %g × %g mm" % (*old["size_mm"], *new["size_mm"]))
    return out or ["no part changes (only the layout was redone)"]


# ---------------------------------------------------------------- ✏️ changing a board by asking (feature 575)
NUMW = {"a": 1, "an": 1, "one": 1, "another": 1, "two": 2, "three": 3, "four": 4, "five": 5}
REVISE = re.compile(r"^\s*(?:please\s+)?(?:add|remove|delete|take\s+out|drop|make|change|turn|use|run\s+it|power\s+it|switch|give\s+it|without|no\s+more|i\s+want|move|put|rotate|flip)\b", re.I)


def revise(spec, change):
    """(new spec, [what changed]) for a request like "add another LED", "make the LEDs green", "use 9 V", "remove the buzzer",
    "make it smaller". (None, why) if it isn't something this board's recipe can change."""
    t = change.lower()
    sp, did = dict(spec), []
    kind = sp["kind"]
    colors = ("red", "green", "blue", "yellow", "white", "orange")
    m = re.search(r"\b(add|remove|delete|take\s+out|drop)\s+(?:the\s+|its\s+|all\s+the\s+)?(\d+|a|an|one|two|three|four|five|another)?\s*(?:more\s+)?(?:(?:red|green|blue|yellow|white|orange)\s+)?(leds?|buttons?|buzzers?)\b", t)
    if m:
        n = int(m.group(2)) if (m.group(2) or "").isdigit() else NUMW.get(m.group(2) or "one", 1)
        what = m.group(3).rstrip("s")
        sign = 1 if m.group(1) == "add" else -1
        key = {"led": "n" if kind == "led" else "leds", "button": "buttons", "buzzer": "buzzer"}[what]
        if key not in sp:
            return None, "this %s board doesn't have %ss to change" % (kind, what)
        if key == "buzzer":
            sp[key] = sign > 0
            did.append("%s the buzzer" % ("added" if sign > 0 else "removed"))
        else:
            old = int(sp[key])
            sp[key] = max(0 if key != "n" else 1, min(8, old + sign * n))
            did.append("%ss: %d → %d" % (what.upper() if what == "led" else what, old, sp[key]))
    c = next((c for c in colors if re.search(r"\b%s\b" % c, t)), None)
    if c and "color" in sp and re.search(r"\b(?:make|change|turn|switch|use)\b", t) and sp["color"] != c:
        did.append("LED colour: %s → %s" % (sp["color"], c))
        sp["color"] = c
    v = re.search(r"(\d+(?:\.\d+)?)\s*v(?:olts?)?\b", t)
    if v:
        vk = "volts" if "volts" in sp else "vin" if "vin" in sp else None
        if not vk:
            return None, "this board's voltage is fixed"
        nv = float(v.group(1))
        if nv > 24:
            return None, "I only make low-voltage boards, up to 24 V"
        did.append("power: %g V → %g V" % (sp[vk], nv))
        sp[vk] = nv
    if re.search(r"\b(?:smaller|more\s+compact|tighter|closer\s+together)\b", t):
        sp["gap"] = 2.5                                      # (2 mm left no room for traces, and the board came out BIGGER)
        did.append("parts placed closer together")
    elif re.search(r"\b(?:bigger|more\s+space|roomier|further\s+apart|easier\s+to\s+solder)\b", t):
        sp["gap"] = 5.0
        did.append("more space between parts (easier to solder)")
    if re.search(r"\bwithout\s+(?:the\s+)?buttons?\b|\bno\s+(?:more\s+)?buttons?\b", t) and "buttons" in sp:
        did.append("buttons: %d → 0" % sp["buttons"])
        sp["buttons"] = 0
    if not did:
        return None, "I can change: the number of LEDs, buttons or the buzzer, the LED colour, the voltage, and the spacing (smaller or bigger)"
    return sp, did
