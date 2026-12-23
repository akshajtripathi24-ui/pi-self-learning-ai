"""Circuit boards (PCBs), from a description to production files (features 562-591).

    board = describe(...)  ->  make(board, folder)  ->  a .kicad_pcb, Gerbers, drill file, BOM, pick-and-place, a preview,
                                                         a check report, all in one ZIP

How it works, step by step (all on the Pi, with KiCad 7):
  1. The board description lists the parts (from a library of real KiCad footprints) and which pins connect (the nets).
  2. Python places the parts: connectors along the left edge, the rest in rows.
  3. A router written here draws the copper traces on 2 layers (top and bottom), with vias to change layer. It keeps
     a gap from every other net's copper. Power traces are made wider, worked out with the IPC-2221 formula.
  4. KiCad's own design rules check (DRC) checks the finished board: gaps, widths, holes, and that every pin is connected.
  5. kicad-cli exports the files a PCB factory needs.
Honest limits: simple low-voltage boards only (LEDs, buttons, sensors, headers). No mains voltage. Have someone who knows
electronics check a board before paying to make it.
"""
import csv
import heapq
import io
import json
import math
import os
import re
import shutil
import subprocess
import tempfile
import zipfile

import gerber

FP = os.environ.get("KICAD_FOOTPRINTS", "/usr/share/kicad/footprints")
GRID = 0.25                    # router grid, mm
CLEAR = 0.2                    # copper gap between nets, mm (most PCB makers allow 0.13)
TRACK = 0.25                   # signal trace width, mm
VIA = (0.6, 0.3)               # via size and hole, mm
EDGE = 0.6                     # keep copper this far from the board edge, mm

# ------------------------------------------------------------------ the parts library: real KiCad footprints
# kind: (library, footprint, pin names by pad number, description)
PARTS = {
    "resistor": ("Resistor_SMD", "R_0805_2012Metric", {"1": "1", "2": "2"}, "Resistor, 0805"),
    "led": ("LED_SMD", "LED_0805_2012Metric", {"1": "K", "2": "A"}, "LED, 0805 (pad 1 = cathode)"),
    "capacitor": ("Capacitor_SMD", "C_0805_2012Metric", {"1": "1", "2": "2"}, "Ceramic capacitor, 0805"),
    "button": ("Button_Switch_THT", "SW_PUSH_6mm", {"1": "1", "2": "2"}, "Push button, 6 mm, through-hole"),
    "npn": ("Package_TO_SOT_SMD", "SOT-23", {"1": "B", "2": "E", "3": "C"}, "NPN transistor, SOT-23 (like MMBT3904)"),
    "header": ("Connector_PinHeader_2.54mm", "PinHeader_1x{n:02d}_P2.54mm_Vertical", None, "Pin header, 2.54 mm"),
    "jst2": ("Connector_JST", "JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical", {"1": "1", "2": "2"}, "JST PH 2-pin connector (batteries)"),
    "hole": ("MountingHole", "MountingHole_3.2mm_M3", {}, "Mounting hole for an M3 screw"),
}
# Manufacturer rules: cautious limits that common low-cost PCB makers accept for 2-layer boards (most allow smaller).
FAB = {"track": 0.15, "gap": 0.15, "drill": 0.3, "hole_gap": 0.25, "edge": 0.5, "text": 0.8, "max_mm": 100}
BOARD_SETTINGS = [("Layers", "2"), ("Material", "FR-4"), ("Thickness", "1.6 mm"), ("Copper", "1 oz (35 µm) on both sides"),
                  ("Solder mask", "Green, both sides"), ("Silkscreen", "White, top"), ("Surface finish", "HASL, lead-free"),
                  ("Smallest trace / gap", "%.2f mm / %.2f mm" % (FAB["track"], FAB["gap"])), ("Smallest hole", "%.1f mm" % FAB["drill"])]
E12 = [10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82]
LED_VF = {"red": 2.0, "orange": 2.0, "yellow": 2.1, "green": 2.2, "blue": 3.0, "white": 3.0}


def nearest_e12_above(ohms):
    """The next standard resistor value at or above this many ohms (so the LED gets a bit less current, never more)."""
    for decade in (1, 10, 100, 1000, 10000, 100000):
        for v in E12:
            if v * decade >= ohms:
                return v * decade
    return 1000000


def ohms_text(v):
    return "%gk" % (v / 1000) if v >= 1000 else "%g" % v


def trace_width(amps, rise_c=10, copper_oz=1):
    """IPC-2221, outer layer: the trace width (mm) for this current, with a 10 °C rise. At least 0.25 mm."""
    area = (amps / (0.048 * rise_c ** 0.44)) ** (1 / 0.725)          # square mils
    width_mil = area / (1.378 * copper_oz)
    return max(TRACK, round(width_mil * 0.0254 + 0.005, 2))


# ------------------------------------------------------------------ ready-made boards (from a request, with exact values)
def led_board(n=1, color="red", volts=5.0, ma=10, buttons=0, holes=True):
    """N LEDs, each with its own resistor, powered from a 2-pin header (+ and GND); optional buttons that switch them."""
    n = max(1, min(int(n), 8))
    vf = LED_VF.get(color, 2.0)
    r = nearest_e12_above((volts - vf) / (ma / 1000.0))
    real_ma = (volts - vf) / r * 1000
    parts = [{"ref": "J1", "kind": "header", "pins": 2, "value": "PWR %gV" % volts}]
    nets = {"VCC": [("J1", "1")], "GND": [("J1", "2")]}
    for i in range(1, n + 1):
        parts += [{"ref": "R%d" % i, "kind": "resistor", "value": ohms_text(r)}, {"ref": "D%d" % i, "kind": "led", "value": color.title()}]
        if i <= buttons:
            parts.append({"ref": "SW%d" % i, "kind": "button", "value": "Button"})
            nets["VCC"].append(("SW%d" % i, "1"))
            nets["SW%d_OUT" % i] = [("SW%d" % i, "2"), ("R%d" % i, "1")]
        else:
            nets["VCC"].append(("R%d" % i, "1"))
        nets["LED%d" % i] = [("R%d" % i, "2"), ("D%d" % i, "2")]          # resistor -> LED anode (pad 2)
        nets["GND"].append(("D%d" % i, "1"))                             # LED cathode (pad 1) -> GND
    if holes:
        parts += [{"ref": "H%d" % i, "kind": "hole", "value": "M3"} for i in range(1, 5)]
    total_ma = real_ma * n
    return {"name": "%d %s LED%s%s" % (n, color, "s" if n > 1 else "", " with buttons" if buttons else ""), "parts": parts, "nets": nets,
            "currents": {"VCC": total_ma / 1000, "GND": total_ma / 1000},
            "notes": ["Each LED gets a %s Ω resistor: (%g V − %g V) ÷ %d mA = %.0f Ω, rounded up to the standard value %s Ω, so about %.1f mA flows." %
                      (ohms_text(r), volts, vf, ma, (volts - vf) / (ma / 1000.0), ohms_text(r), real_ma)]}


def breakout(pins=4, name="Sensor breakout"):
    """A header on each side, joined pin to pin, with a 100 nF decoupling capacitor between pins 1 (VCC) and 2 (GND)."""
    pins = max(2, min(int(pins), 10))
    parts = [{"ref": "J1", "kind": "header", "pins": pins, "value": "IN"}, {"ref": "J2", "kind": "header", "pins": pins, "value": "OUT"},
             {"ref": "C1", "kind": "capacitor", "value": "100nF"}] + [{"ref": "H%d" % i, "kind": "hole", "value": "M3"} for i in range(1, 5)]
    nets = {"VCC": [("J1", "1"), ("J2", "1"), ("C1", "1")], "GND": [("J1", "2"), ("J2", "2"), ("C1", "2")]}
    for p in range(3, pins + 1):
        nets["P%d" % p] = [("J1", str(p)), ("J2", str(p))]
    return {"name": name, "parts": parts, "nets": nets, "currents": {"VCC": 0.5, "GND": 0.5},
            "notes": ["Pin 1 is VCC and pin 2 is GND on both headers, with a 100 nF capacitor across them to smooth the power."]}


def from_request(text):
    """A board description from a request like "a PCB with 3 green LEDs and buttons, powered by 5 V", or None."""
    t = (text or "").lower()
    if not wanted(t):
        return None
    if re.search(r"\b(?:mains|wall\s+(?:power|socket|outlet)|120\s*v|230\s*v|240\s*v|ac\s+power|high\s+voltage)\b", t):
        raise ValueError("I only make low-voltage boards (batteries, USB, up to 24 V). Boards for wall power (mains) can cause shocks or fires.")
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "a": 1, "an": 1}
    if re.search(r"\bleds?\b", t):
        m = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|a|an)\s+(?:(?:red|green|blue|yellow|white|orange)\s+)?leds?\b", t)
        n = int(m.group(1)) if m and m.group(1).isdigit() else words.get(m.group(1), 1) if m else 1
        color = next((c for c in LED_VF if re.search(r"\b%s\b" % c, t)), "red")     # (whole words: "powered" has "red" in it)
        v = re.search(r"(\d+(?:\.\d+)?)\s*v(?:olts?)?\b", t)
        volts = float(v.group(1)) if v else (3.3 if "3.3" in t else 5.0)
        if volts > 24:
            raise ValueError("I only make low-voltage boards, up to 24 V.")
        if volts <= LED_VF.get(color, 2.0):
            raise ValueError("%g V isn't enough to light a %s LED (it needs more than %g V)." % (volts, color, LED_VF.get(color, 2.0)))
        buttons = n if re.search(r"\bbuttons?\b|\bswitch(?:es)?\b", t) else 0
        return led_board(n, color, volts, 10, buttons)
    m = re.search(r"\b(\d+)[- ]pin\b", t)
    if re.search(r"\bbreakout\b|\bsensor\b", t):
        return breakout(int(m.group(1)) if m else 4)
    return None


# ------------------------------------------------------------------ building the board
def _footprint(part):
    import pcbnew as P
    lib, name, _, _ = PARTS[part["kind"]]
    if part["kind"] == "header":
        name = name.format(n=part.get("pins", 2))
    fp = P.FootprintLoad(os.path.join(FP, lib + ".pretty"), name)
    if fp is None:
        raise ValueError("The footprint %s:%s isn't in the library." % (lib, name))
    fp.SetFPID(P.LIB_ID(lib, name))                     # (where the footprint came from, like KiCad does)
    fp.SetReference(part["ref"])
    fp.SetValue(str(part.get("value", "")))
    return fp


def _box(fp):
    import pcbnew as P
    b = fp.GetBoundingBox(False, False)
    for g in fp.GraphicalItems():                        # the courtyard: the space the part needs around it
        if g.GetLayer() in (P.F_CrtYd, P.B_CrtYd):
            b.Merge(g.GetBoundingBox())
    return P.ToMM(b.GetWidth()) + 0.5, P.ToMM(b.GetHeight()) + 0.5


def _mid(fp):
    """The middle of the footprint's outline (pads and courtyard), in mm, relative to where it is now."""
    import pcbnew as P
    b = fp.GetBoundingBox(False, False)
    for g in fp.GraphicalItems():
        if g.GetLayer() in (P.F_CrtYd, P.B_CrtYd):
            b.Merge(g.GetBoundingBox())
    return P.ToMM(b.GetCenter().x), P.ToMM(b.GetCenter().y)


def place(board_desc):
    """Each part's footprint and position: connectors down the left edge, holes in the corners, the rest in rows."""
    import pcbnew as P
    fps = {p["ref"]: _footprint(p) for p in board_desc["parts"]}
    kinds = {p["ref"]: p["kind"] for p in board_desc["parts"]}
    conns = [r for r in fps if kinds[r] in ("header", "jst2")]
    others = [r for r in fps if kinds[r] not in ("header", "jst2", "hole")]
    holes = [r for r in fps if kinds[r] == "hole"]
    gap, margin = 3.0, 6.0 if holes else 3.0
    x, y = margin, margin
    col_w = 0.0
    spots = {}
    right = []
    if len(conns) == 2 and len(others) <= 3:            # a breakout: the second connector goes on the right edge
        right = [conns.pop()]
    for r in conns:                                     # connectors in a column on the left
        w, h = _box(fps[r])
        spots[r] = (x + w / 2, y + h / 2)
        y += h + gap
        col_w = max(col_w, w)
    left = x + col_w + gap * 1.5
    # the rest: each LED next to its resistor (they're listed in order), in rows of up to 4 groups
    x, y, row_h, per_row, count = left, margin, 0.0, 6, 0
    for r in others:
        w, h = _box(fps[r])
        if count and count % per_row == 0:
            x, y = left, y + row_h + gap
            row_h = 0.0
        spots[r] = (x + w / 2, y + h / 2)
        x += w + gap
        row_h = max(row_h, h)
        count += 1
    width = max([spots[r][0] + _box(fps[r])[0] / 2 for r in spots] + [20]) + margin
    for r in right:
        w, h = _box(fps[r])
        spots[r] = (width + gap + w / 2, margin + h / 2)
        width += gap + w + margin
    height = max([spots[r][1] + _box(fps[r])[1] / 2 for r in spots] + [15]) + margin
    width, height = math.ceil(width), math.ceil(height)
    for i, r in enumerate(holes[:4]):                   # holes 3.5 mm in from each corner
        spots[r] = [(3.5, 3.5), (width - 3.5, 3.5), (width - 3.5, height - 3.5), (3.5, height - 3.5)][i]
    for r, (px, py) in spots.items():
        # a footprint's position is its anchor (for a pin header, pin 1), not its middle: move it so its middle lands here
        fp = fps[r]
        fp.SetPosition(P.VECTOR2I(0, 0))
        mid = _mid(fp) if kinds[r] != "hole" else (0, 0)
        fp.SetPosition(P.VECTOR2I(P.FromMM(px - mid[0]), P.FromMM(py - mid[1])))
        if kinds[r] == "hole":
            fps[r].Reference().SetVisible(False)          # (its label would be printed over the hole)
    return fps, (width, height)


class Router:
    """A two-layer grid router (A*): it finds a path for each connection that keeps a gap from every other net's copper,
    using a via to switch between the top and bottom layers when it has to."""
    def __init__(self, w, h, widest=TRACK):
        self.nx, self.ny = int(w / GRID) + 1, int(h / GRID) + 1
        self.w, self.h = w, h
        self.owner = [[[None] * self.ny for _ in range(self.nx)] for _ in range(2)]   # net blocking each cell, per layer
        self.novia = set()                                # cells where a via can't go (on or next to any pad)
        e = int(math.ceil((EDGE + widest / 2) / GRID))
        for L in (0, 1):
            for i in range(self.nx):
                for j in range(self.ny):
                    if i < e or j < e or i >= self.nx - e or j >= self.ny - e:
                        self.owner[L][i][j] = "#edge"

    def cell(self, x, y):
        return int(round(x / GRID)), int(round(y / GRID))

    def block_rect(self, layers, x0, y0, x1, y1, net, grow):
        """Marks cells whose centre is within `grow` mm of the rectangle as belonging to this net."""
        for L in layers:
            for i in range(max(0, int((x0 - grow) / GRID)), min(self.nx, int((x1 + grow) / GRID) + 2)):
                for j in range(max(0, int((y0 - grow) / GRID)), min(self.ny, int((y1 + grow) / GRID) + 2)):
                    cx, cy = i * GRID, j * GRID
                    dx, dy = max(x0 - cx, 0, cx - x1), max(y0 - cy, 0, cy - y1)
                    if math.hypot(dx, dy) <= grow + 1e-9:
                        cur = self.owner[L][i][j]
                        self.owner[L][i][j] = net if cur in (None, net) else "#clash"

    def free(self, L, i, j, net):
        if not (0 <= i < self.nx and 0 <= j < self.ny):
            return False
        o = self.owner[L][i][j]
        return o is None or o == net

    def route(self, net, sources, targets):
        """A* from any source cell (layer, i, j) to any target cell. Returns the path, or None."""
        tset = set(targets)
        ti = [(t[1], t[2]) for t in targets]
        h = lambda i, j: min(abs(i - a) + abs(j - b) for a, b in ti)
        openq, best, came = [], {}, {}
        for s in sources:
            best[s] = 0
            heapq.heappush(openq, (h(s[1], s[2]), 0, s))
        while openq:
            f, g, cur = heapq.heappop(openq)
            if cur in tset:
                path = [cur]
                while cur in came:
                    cur = came[cur]
                    path.append(cur)
                return path[::-1]
            if g > best.get(cur, 1e18):
                continue
            L, i, j = cur
            steps = [((L, i + 1, j), 1), ((L, i - 1, j), 1), ((L, i, j + 1), 1), ((L, i, j - 1), 1),
                     ((L, i + 1, j + 1), 1.414), ((L, i - 1, j - 1), 1.414), ((L, i + 1, j - 1), 1.414), ((L, i - 1, j + 1), 1.414),
                     ((1 - L, i, j), 12)]                    # a via costs about 12 steps (they're fine, just not free)
            for nxt, cost in steps:
                nL, ni, nj = nxt
                if not self.free(nL, ni, nj, net):
                    continue
                if nL != L and ((ni, nj) in self.novia or not self.via_ok(ni, nj, net)):
                    continue
                ng = g + cost + (0.3 if nL == 1 else 0)      # (slightly prefer the top layer)
                if ng < best.get(nxt, 1e18):
                    best[nxt], came[nxt] = ng, cur
                    heapq.heappush(openq, (ng + h(ni, nj), ng, nxt))
        return None

    def via_ok(self, i, j, net):
        r = int(math.ceil((VIA[0] / 2 + CLEAR) / GRID))
        return all(self.free(L, a, b, net) for L in (0, 1) for a in range(i - r, i + r + 1) for b in range(j - r, j + r + 1)
                   if math.hypot(a - i, b - j) * GRID <= VIA[0] / 2 + CLEAR)


def simplify(path):
    """The path as straight pieces: grid steps in the same direction on the same layer are joined into one."""
    out, i = [], 0
    while i < len(path) - 1:
        a, b = path[i], path[i + 1]
        if a[0] != b[0]:
            out.append((a, b))
            i += 1
            continue
        d = (b[1] - a[1], b[2] - a[2])
        j = i + 1
        while j + 1 < len(path) and path[j + 1][0] == a[0] and (path[j + 1][1] - path[j][1], path[j + 1][2] - path[j][2]) == d:
            j += 1
        out.append((a, path[j]))
        i = j
    return out


def route_all(W, H, pads, widths, order):
    """Routes every net in this order. Returns ([(net, path)], [nets that didn't fit])."""
    R = Router(W, H, max(widths.values()))
    pad_cells = {}
    for net, layers, (x0, y0, x1, y1), (cx, cy), hole in pads:
        if hole:                                         # a mounting hole: keep all copper well away
            R.block_rect((0, 1), x0, y0, x1, y1, "#hole", CLEAR + 0.6)
            continue
        R.block_rect(layers, x0, y0, x1, y1, net, CLEAR + max(widths.values()) / 2)
        g = VIA[0] / 2 + CLEAR
        for a in range(int((x0 - g) / GRID), int((x1 + g) / GRID) + 2):
            for b in range(int((y0 - g) / GRID), int((y1 + g) / GRID) + 2):
                R.novia.add((a, b))
        i, j = R.cell(cx, cy)
        pad_cells.setdefault(net, []).append([(L, i, j) for L in layers])
    out, failed = [], []
    for net in order:
        groups = pad_cells.get(net, [])
        if len(groups) < 2:
            continue
        tree, rest, tw = set(groups[0]), groups[1:], widths[net]
        while rest:                                      # join the nearest unconnected pad to what's already connected
            rest.sort(key=lambda g: min(abs(g[0][1] - t[1]) + abs(g[0][2] - t[2]) for t in tree))
            g = rest.pop(0)
            path = R.route(net, list(tree), g)
            if not path:
                failed.append(net)
                continue
            for a, b in simplify(path):                  # this net's new copper blocks other nets
                R.block_rect((a[0],), min(a[1], b[1]) * GRID, min(a[2], b[2]) * GRID, max(a[1], b[1]) * GRID, max(a[2], b[2]) * GRID,
                             net, CLEAR + tw / 2 + max(widths.values()) / 2)
                if a[0] != b[0]:
                    R.block_rect((0, 1), a[1] * GRID, a[2] * GRID, a[1] * GRID, a[2] * GRID, net, CLEAR + VIA[0] / 2 + max(widths.values()) / 2)
            out.append((net, path))
            tree |= set(path)
    return out, failed


def make(board_desc, folder):
    """Builds the board and its production files in `folder`. Returns a report (dict)."""
    import pcbnew as P
    os.makedirs(folder, exist_ok=True)
    fps, (W, H) = place(board_desc)
    board = P.BOARD()
    ds = board.GetDesignSettings()
    ds.m_TrackMinWidth = P.FromMM(FAB["track"])         # the factory's limits, so KiCad's check tests against them
    ds.m_MinClearance = P.FromMM(FAB["gap"])
    ds.m_MinThroughDrill = P.FromMM(FAB["drill"])
    ds.m_HoleClearance = P.FromMM(FAB["hole_gap"])
    ds.m_CopperEdgeClearance = P.FromMM(FAB["edge"])
    ds.m_MinSilkTextHeight = P.FromMM(FAB["text"])
    ds.SetCopperLayerCount(2)
    for rule in ("DRCE_LIB_FOOTPRINT_ISSUES", "DRCE_LIB_FOOTPRINT_MISMATCH"):     # (checks the library setup on this computer, not the board)
        if hasattr(P, rule):
            ds.m_DRCSeverities[getattr(P, rule)] = P.RPT_SEVERITY_IGNORE
    for x0, y0, x1, y1 in ((0, 0, W, 0), (W, 0, W, H), (W, H, 0, H), (0, H, 0, 0)):       # the board outline
        s = P.PCB_SHAPE(board)
        s.SetShape(P.SHAPE_T_SEGMENT)
        s.SetStart(P.VECTOR2I(P.FromMM(x0), P.FromMM(y0)))
        s.SetEnd(P.VECTOR2I(P.FromMM(x1), P.FromMM(y1)))
        s.SetLayer(P.Edge_Cuts)
        s.SetWidth(P.FromMM(0.1))
        board.Add(s)
    for fp in fps.values():
        board.Add(fp)
    netinfo = {}
    for name in board_desc["nets"]:
        ni = P.NETINFO_ITEM(board, name)
        board.Add(ni)
        netinfo[name] = ni
    pin_net = {}
    for name, pins in board_desc["nets"].items():
        for ref, num in pins:
            pin_net[(ref, str(num))] = name
    for ref, fp in fps.items():
        for pad in fp.Pads():
            n = pin_net.get((ref, pad.GetNumber()))
            if n:
                pad.SetNet(netinfo[n])
    widths = {n: trace_width(board_desc.get("currents", {}).get(n, 0.1)) for n in board_desc["nets"]}
    pads = []                                            # (net, layers, box, centre, is_hole) for every pad
    for ref, fp in fps.items():
        for pad in fp.Pads():
            bb = pad.GetBoundingBox()
            pads.append((pad.GetNetname() or "#pad:%s.%s" % (ref, pad.GetNumber()),
                         [L for L, lay in ((0, P.F_Cu), (1, P.B_Cu)) if pad.IsOnLayer(lay)],
                         (P.ToMM(bb.GetLeft()), P.ToMM(bb.GetTop()), P.ToMM(bb.GetRight()), P.ToMM(bb.GetBottom())),
                         (P.ToMM(pad.GetPosition().x), P.ToMM(pad.GetPosition().y)), pad.GetAttribute() == P.PAD_ATTRIB_NPTH))
    nets = list(board_desc["nets"])
    orders = [sorted(nets, key=lambda n: (len(board_desc["nets"][n]), n)), sorted(nets, key=lambda n: (-len(board_desc["nets"][n]), n))]
    rnd = __import__("random").Random(7)
    for _ in range(10):
        o = nets[:]
        rnd.shuffle(o)
        orders.append(o)
    best = None
    for k, order in enumerate(orders):                   # (rip up and try again in another order, up to 12 times)
        paths, failed = route_all(W, H, pads, widths, order)
        if best is None or len(failed) < len(best[1]):
            best = (paths, failed, k + 1)
        if not failed:
            break
    paths, failed, tries = best
    tracks = 0
    for net, path in paths:
        for a, b in simplify(path):
            if a[0] != b[0]:                             # a layer change: a via
                v = P.PCB_VIA(board)
                v.SetPosition(P.VECTOR2I(P.FromMM(a[1] * GRID), P.FromMM(a[2] * GRID)))
                v.SetWidth(P.FromMM(VIA[0]))
                v.SetDrill(P.FromMM(VIA[1]))
                v.SetNet(netinfo[net])
                board.Add(v)
            else:
                t = P.PCB_TRACK(board)
                t.SetStart(P.VECTOR2I(P.FromMM(a[1] * GRID), P.FromMM(a[2] * GRID)))
                t.SetEnd(P.VECTOR2I(P.FromMM(b[1] * GRID), P.FromMM(b[2] * GRID)))
                t.SetWidth(P.FromMM(widths[net]))
                t.SetLayer(P.F_Cu if a[0] == 0 else P.B_Cu)
                t.SetNet(netinfo[net])
                board.Add(t)
                tracks += 1
    name = re.sub(r"[^\w-]+", "-", board_desc["name"]).strip("-")[:40] or "board"
    pcb_path = os.path.join(folder, name + ".kicad_pcb")
    P.SaveBoard(pcb_path, board)
    report = {"name": board_desc["name"], "size_mm": [W, H], "parts": len(fps), "nets": len(board_desc["nets"]), "tracks": tracks,
              "widths": widths, "unrouted": sorted(set(failed)), "routing_tries": tries, "notes": board_desc.get("notes", [])}
    report.update(check(pcb_path, folder))
    report["files"] = export(pcb_path, board_desc, folder, name)
    report["footprints_ok"] = len(fps) == len(board_desc["parts"])      # (a footprint missing from the library stops it earlier)
    report["checklist"] = checklist(report, board_desc)
    report["ready"] = all(c["ok"] for c in report["checklist"])
    return report


def check(pcb_path, folder):
    """KiCad's design rules check: gaps, track widths, holes, and pins that aren't connected."""
    import pcbnew as P
    board = P.LoadBoard(pcb_path)
    rpt = os.path.join(folder, "drc-report.txt")
    P.WriteDRCReport(board, rpt, P.EDA_UNITS_MILLIMETRES, True)
    text = open(rpt).read()
    # every problem in the report has its type in brackets, like "[clearance]", and a severity (error or warning).
    # "lib_footprint_issues" only says the footprint library isn't set up on this computer (it's about the computer,
    # not the board), so it isn't counted.
    skip = ("lib_footprint_issues", "lib_footprint_mismatch")
    drc_part = text.split("unconnected pads")[0]
    errors, warnings = [], []
    for block in re.split(r"\n(?=\[)", drc_part):
        if not block.startswith("[") or block.startswith(tuple("[%s]" % k for k in skip)):
            continue
        (warnings if "Severity: warning" in block else errors).append(block.splitlines()[0].strip())
    unc = re.search(r"\*\* Found (\d+) unconnected pads \*\*", text)
    return {"drc_errors": len(errors), "drc_warnings": len(warnings), "unconnected": int(unc.group(1)) if unc else -1,
            "drc_lines": errors[:8], "warning_lines": sorted(set(warnings))[:5]}


def export(pcb_path, desc, folder, name):
    """Gerbers, drill file, pick-and-place, BOM, a picture of the board, and a ZIP of it all for a PCB maker."""
    gdir = os.path.join(folder, "gerbers")
    os.makedirs(gdir, exist_ok=True)
    run = lambda *a: subprocess.run(["kicad-cli", "pcb", "export", *a, pcb_path], capture_output=True, text=True, timeout=180)
    run("gerbers", "--output", gdir + "/", "--layers", "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts")
    run("drill", "--output", gdir + "/", "--format", "excellon", "--drill-origin", "absolute", "--excellon-separate-th")
    run("pos", "--output", os.path.join(folder, name + "-pick-and-place.csv"), "--format", "csv", "--units", "mm", "--side", "both")
    run("pdf", "--output", os.path.join(folder, name + "-assembly.pdf"), "--layers", "F.Fab,F.SilkS,Edge.Cuts", "--include-border-title")
    views = {}
    for side in ("top", "bottom"):                       # the real Gerbers drawn, the way the factory will see them
        views[side] = name + "-%s.svg" % side
        with open(os.path.join(folder, views[side]), "w") as f:
            f.write(gerber.view(gdir, side))
    connections_pdf(desc, os.path.join(folder, name + "-connections.pdf"))
    with open(os.path.join(folder, "README.txt"), "w") as f:
        f.write(readme(desc, name))
    bom = io.StringIO()
    wr = csv.writer(bom)
    wr.writerow(["Reference", "Quantity", "Value", "Footprint", "Description"])
    groups = {}
    for p in desc["parts"]:
        lib, fpn, _, d = PARTS[p["kind"]]
        key = (p.get("value", ""), "%s:%s" % (lib, fpn.format(n=p.get("pins", 2)) if p["kind"] == "header" else fpn), d)
        groups.setdefault(key, []).append(p["ref"])
    for (val, fpn, d), refs in sorted(groups.items(), key=lambda kv: kv[1][0]):
        wr.writerow([" ".join(refs), len(refs), val, fpn, d])
    with open(os.path.join(folder, name + "-BOM.csv"), "w") as f:
        f.write(bom.getvalue())
    files = sorted(os.listdir(gdir))
    zpath = os.path.join(folder, name + "-production.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for g in files:
            z.write(os.path.join(gdir, g), "gerbers/" + g)
        for extra in ("README.txt", name + "-BOM.csv", name + "-pick-and-place.csv", name + ".kicad_pcb", "drc-report.txt",
                      name + "-assembly.pdf", name + "-connections.pdf", views["top"], views["bottom"]):
            if os.path.exists(os.path.join(folder, extra)):
                z.write(os.path.join(folder, extra), extra)
    return {"gerbers": files, "zip": os.path.basename(zpath), "preview": views["top"], "bottom": views["bottom"], "bom": name + "-BOM.csv",
            "pos": name + "-pick-and-place.csv", "pcb": os.path.basename(pcb_path)}


def readme(desc, name):
    rows = "\n".join("  %-22s %s" % (k + ":", v) for k, v in BOARD_SETTINGS)
    return ("%s\n%s\n\nMade by Pi AI with KiCad.\n\nBoard settings to choose when you order:\n%s\n\nFiles:\n"
            "  gerbers/                 Copper, solder mask, paste, silkscreen and outline (Gerber), plus drill files (Excellon).\n"
            "                           Upload this folder (or the whole ZIP) to the PCB maker.\n"
            "  %s-BOM.csv            The parts list.\n  %s-pick-and-place.csv  Where each part goes (for factory assembly).\n"
            "  %s-assembly.pdf       A drawing showing where each part is soldered.\n"
            "  %s-connections.pdf    Every connection (net) on the board, pin by pin.\n"
            "  %s-top.svg / -bottom.svg   The Gerbers drawn, as the factory will see them.\n"
            "  %s.kicad_pcb          The board, to open and change in KiCad.\n  drc-report.txt           KiCad's design rules check.\n\n"
            "Notes:\n%s\n\nA small AI made this board. Have someone who knows electronics check it before you pay to make it.\n" %
            (desc["name"], "=" * len(desc["name"]), rows, name, name, name, name, name, name,
             "\n".join("  - " + n for n in desc.get("notes", [])) or "  (none)"))


def connections_pdf(desc, path):
    """A PDF listing every connection on the board (the netlist), so it can be checked against the circuit."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    st = getSampleStyleSheet()
    kinds = {p["ref"]: p for p in desc["parts"]}
    pin_name = lambda ref, num: (PARTS[kinds[ref]["kind"]][2] or {}).get(str(num), str(num)) if ref in kinds else str(num)
    rows = [["Connection", "Pins"]] + [[n, ", ".join("%s pin %s%s" % (r, num, " (%s)" % pin_name(r, num) if pin_name(r, num) != str(num) else "")
                                                     for r, num in pins)] for n, pins in desc["nets"].items()]
    parts = [["Part", "Value", "What it is"]] + [[p["ref"], str(p.get("value", "")), PARTS[p["kind"]][3]] for p in desc["parts"]]
    def table(data, widths):
        t = Table([[Paragraph(str(c), st["BodyText"]) for c in r] for r in data], colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")), ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t
    doc = SimpleDocTemplate(path, pagesize=A4, title=desc["name"] + " - connections", author="Pi AI")
    doc.build([Paragraph(desc["name"] + ": connections", st["Title"]),
               Paragraph("Every connection (net) on the board. Each row is one piece of copper joining these pins.", st["BodyText"]),
               Spacer(1, 8), table(rows, [110, 380]), Spacer(1, 14), Paragraph("Parts", st["Heading2"]), table(parts, [60, 90, 340]),
               Spacer(1, 10), Paragraph("Notes: " + " ".join(desc.get("notes", [])), st["BodyText"])])


def checklist(rep, desc):
    """The ready-for-production checklist. The board is only "ready" when every item passes."""
    w, h = rep["size_mm"]
    holes = sum(1 for p in desc["parts"] if p["kind"] == "hole")
    items = [
        ("KiCad's design rules check: 0 errors", rep["drc_errors"] == 0),
        ("Every pin is connected", rep["unconnected"] == 0 and not rep["unrouted"]),
        ("Every part is a real footprint from KiCad's library", rep.get("footprints_ok", True)),
        ("Traces and gaps at least %.2f mm, holes at least %.1f mm (the factory's limits)" % (FAB["track"], FAB["drill"]), rep["drc_errors"] == 0),
        ("Mounting holes in place (%d)" % holes, holes >= 2),
        ("Labels readable (at least %.1f mm tall, not on pads)" % FAB["text"], not any("silk" in l for l in rep.get("warning_lines", []))),
        ("Fits in %d × %d mm (the cheapest size at many PCB makers)" % (FAB["max_mm"], FAB["max_mm"]), w <= FAB["max_mm"] and h <= FAB["max_mm"]),
    ]
    return [{"item": a, "ok": bool(b)} for a, b in items]


WANT = re.compile(r"\b(?:pcbs?|circuit\s+boards?|printed\s+circuit|breakout\s+boards?|gerbers?)\b", re.I)
CAN = ("Right now I can design these boards, ready for a PCB factory: **LED boards** (1 to 8 LEDs, any colour, 3.3 to 24 V, "
       "optionally with a button for each LED) and **breakout boards** (2 to 10 pins with a smoothing capacitor). For example: "
       "\"a PCB with 4 blue LEDs and buttons, powered by 9 V\" or \"a 6-pin sensor breakout board\". Bigger circuits (microcontrollers, "
       "motor drivers, power supplies) are coming later.")


def wanted(text):
    """Does this message ask for a circuit board?"""
    return bool(WANT.search(text or "")) and not re.search(r"\b(?:what|how|why|explain)\b.*\?$", (text or "").strip().lower())


def available():
    try:
        import pcbnew  # noqa: F401
        return shutil.which("kicad-cli") is not None
    except ImportError:
        return False


def summary(rep):
    """The chat answer for a finished board."""
    w, h = rep["size_mm"]
    lines = ["🟩 **%s**: a %d × %d mm, 2-layer circuit board with %d parts." % (rep["name"][0].upper() + rep["name"][1:], w, h, rep["parts"])]
    lines += ["", *("- " + n for n in rep["notes"])]
    lines.append("- Traces are %s mm wide (worked out from the current with the IPC-2221 formula), with at least %.2f mm between different "
                 "connections." % (" / ".join(sorted({"%g" % v for v in rep["widths"].values()})), CLEAR))
    lines += ["", "**Ready-for-production checklist:**"] + ["- %s %s" % ("✅" if c["ok"] else "❌", c["item"]) for c in rep.get("checklist", [])]
    if rep["ready"]:
        lines.append("\n✅ **Every item passed, so it's ready for production.**")
    else:
        lines.append("\n⚠️ **Not ready yet:** fix the ❌ items first (open the .kicad_pcb file in KiCad).")
    lines += ["", "**To get it made:** upload the production ZIP (Gerbers + drill files) to a PCB maker's website, and pick the "
              "board settings listed in its README (2 layers, 1.6 mm, HASL lead-free). The BOM lists every part, the pick-and-place file "
              "tells a factory where each one goes if they solder them too, and the assembly drawing shows you where to solder them yourself. Have someone who knows electronics "
              "look over the board before you pay for it."]
    return "\n".join(lines)
