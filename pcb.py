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
import time
import zipfile

import gerber

FP = os.environ.get("KICAD_FOOTPRINTS", "/usr/share/kicad/footprints")
GRID = 0.25                    # router grid, mm
CLEAR = 0.22                   # copper gap between nets, mm (most PCB makers allow 0.13)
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
    "hole25": ("MountingHole", "MountingHole_2.7mm_M2.5", {}, "Mounting hole for an M2.5 screw (the Pi's size)"),
    # 🍓 a Raspberry Pi HAT: the 40-pin GPIO socket (physical pin numbers; the names are the Pi's BCM GPIO numbers)
    "pihat": ("Connector_PinHeader_2.54mm", "PinHeader_2x20_P2.54mm_Vertical", {'1': '3V3', '2': '5V', '3': 'GPIO2', '4': '5V_2', '5': 'GPIO3', '6': 'GND', '7': 'GPIO4', '8': 'GPIO14', '9': 'GND_2', '10': 'GPIO15', '11': 'GPIO17', '12': 'GPIO18', '13': 'GPIO27', '14': 'GND_3', '15': 'GPIO22', '16': 'GPIO23', '17': '3V3_2', '18': 'GPIO24', '19': 'GPIO10', '20': 'GND_4', '21': 'GPIO9', '22': 'GPIO25', '23': 'GPIO11', '24': 'GPIO8', '25': 'GND_5', '26': 'GPIO7', '27': 'ID_SD', '28': 'ID_SC', '29': 'GPIO5', '30': 'GND_6', '31': 'GPIO6', '32': 'GPIO12', '33': 'GPIO13', '34': 'GND_7', '35': 'GPIO19', '36': 'GPIO16', '37': 'GPIO26', '38': 'GPIO20', '39': 'GND_8', '40': 'GPIO21'},
              "2×20 FEMALE header, 2.54 mm (solder it on the bottom, so the HAT plugs onto the Pi's pins; the holes are the same as a 2×20 header's)"),
    # bigger parts (through-hole, easy to solder by hand)
    "nano": ("Module", "Arduino_Nano", {'1': 'D1', '2': 'D0', '3': 'RESET', '4': 'GND', '5': 'D2', '6': 'D3', '7': 'D4', '8': 'D5', '9': 'D6', '10': 'D7', '11': 'D8', '12': 'D9', '13': 'D10', '14': 'D11', '15': 'D12', '16': 'D13', '17': '3V3', '18': 'AREF', '19': 'A0', '20': 'A1', '21': 'A2', '22': 'A3', '23': 'A4', '24': 'A5', '25': 'A6', '26': 'A7', '27': '5V', '28': 'RESET2', '29': 'GND2', '30': 'VIN'}, "Arduino Nano (plugs into the board)"),
    "ne555": ("Package_DIP", "DIP-8_W7.62mm", {"1": "GND", "2": "TRIG", "3": "OUT", "4": "RESET", "5": "CTRL", "6": "THR", "7": "DIS", "8": "VCC"},
              "NE555 timer chip, DIP-8 (use a socket)"),
    "ams1117": ("Package_TO_SOT_SMD", "SOT-223-3_TabPin2", {"1": "GND", "2": "OUT", "3": "IN"}, "AMS1117-3.3 voltage regulator, SOT-223"),
    "l7805": ("Package_TO_SOT_THT", "TO-220-3_Vertical", {"1": "IN", "2": "GND", "3": "OUT"}, "L7805 5 V voltage regulator, TO-220"),
    "tip120": ("Package_TO_SOT_THT", "TO-220-3_Vertical", {"1": "B", "2": "C", "3": "E"}, "TIP120 Darlington transistor, TO-220 (pins B-C-E)"),
    "2n3904": ("Package_TO_SOT_THT", "TO-92_Inline_Wide", {"1": "E", "2": "B", "3": "C"}, "2N3904 NPN transistor, TO-92 (pins E-B-C)"),
    "diode": ("Diode_THT", "D_DO-41_SOD81_P10.16mm_Horizontal", {"1": "K", "2": "A"}, "1N4007 diode, DO-41 (pad 1 = cathode, the stripe)"),
    "electrolytic": ("Capacitor_THT", "CP_Radial_D5.0mm_P2.00mm", {"1": "+", "2": "-"}, "Electrolytic capacitor, 5 mm, 16 V or more (pad 1 = +)"),
    "terminal": ("TerminalBlock", "TerminalBlock_bornier-2_P5.08mm", {"1": "1", "2": "2"}, "2-way screw terminal, 5.08 mm"),
    "buzzer": ("Buzzer_Beeper", "Buzzer_12x9.5RM7.6", {"1": "+", "2": "-"}, "Active buzzer, 12 mm (pad 1 = +)"),
    # 🛡️ an Arduino Uno shield (feature 561): KiCad's own Uno R3 footprint, so every header pin and mounting hole is exactly
    # where the Uno has it. Its pads were checked against the Uno's layout: 1-8 power, 9-14 A0-A5, 15-28 D0-D13, then GND, AREF, SDA, SCL
    "uno": ("Module", "Arduino_UNO_R3_WithMountingHoles", {'1': 'NC', '2': 'IOREF', '3': 'RESET', '4': '3V3', '5': '5V', '6': 'GND', '7': 'GND2', '8': 'VIN', '9': 'A0', '10': 'A1', '11': 'A2', '12': 'A3', '13': 'A4', '14': 'A5', '15': 'D0', '16': 'D1', '17': 'D2', '18': 'D3', '19': 'D4', '20': 'D5', '21': 'D6', '22': 'D7', '23': 'D8', '24': 'D9', '25': 'D10', '26': 'D11', '27': 'D12', '28': 'D13', '29': 'GND3', '30': 'AREF', '31': 'SDA', '32': 'SCL'}, "Arduino Uno R3 shield headers (the shield plugs onto an Uno)"),
    "pot": ("Potentiometer_THT", "Potentiometer_Bourns_3386P_Vertical", {"1": "1", "2": "W", "3": "3"}, "Trimmer potentiometer, Bourns 3386P"),
}
# words people use for each part (for "describe any board")
KIND_WORDS = {"resistor": "resistor", "r": "resistor", "led": "led", "capacitor": "capacitor", "cap": "capacitor", "button": "button",
              "switch": "button", "npn": "npn", "header": "header", "jst": "jst2", "battery": "jst2", "hole": "hole", "nano": "nano",
              "arduino": "nano", "555": "ne555", "ne555": "ne555", "ams1117": "ams1117", "regulator": "ams1117", "7805": "l7805",
              "l7805": "l7805", "tip120": "tip120", "2n3904": "2n3904", "transistor": "2n3904", "diode": "diode", "1n4007": "diode",
              "electrolytic": "electrolytic", "terminal": "terminal", "buzzer": "buzzer", "pot": "pot", "potentiometer": "pot", "trimmer": "pot"}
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
BUILDERS = {}


def _spec(kind):
    """Remembers how a board was made (its kind and settings), so it can be changed by asking (feature 575)."""
    def wrap(fn):
        def inner(*a, **k):
            import inspect
            args = inspect.signature(fn).bind(*a, **k)
            args.apply_defaults()
            d = fn(*a, **k)
            d["spec"] = dict(args.arguments, kind=kind)
            return d
        BUILDERS[kind] = fn
        inner.__name__, inner.__doc__ = fn.__name__, fn.__doc__
        return inner
    return wrap


def rebuild(spec):
    """The board again, from its recipe (with any changes made to it)."""
    sp = dict(spec)
    kind = sp.pop("kind")
    gap = sp.pop("gap", None)
    d = globals()[BUILDERS[kind].__name__](**sp)
    if gap:
        d["gap"] = gap
        d["spec"]["gap"] = gap
    return d


@_spec("led")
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


@_spec("breakout")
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


def _holes():
    return [{"ref": "H%d" % i, "kind": "hole", "value": "M3"} for i in range(1, 5)]


def _led_r(volts, color, ma=10):
    vf = LED_VF.get(color, 2.0)
    r = nearest_e12_above((volts - vf) / (ma / 1000.0))
    return r, "(%g V − %g V) ÷ %d mA = %.0f Ω, rounded up to the standard value %s Ω" % (volts, vf, ma, (volts - vf) / (ma / 1000.0), ohms_text(r))


@_spec("555")
def blink555(color="red", volts=9.0):
    """An LED that blinks by itself: a 555 timer in astable mode."""
    if not 5 <= volts <= 15:
        raise ValueError("A 555 timer needs 5 to 15 V (you asked for %g V)." % volts)
    r1, r2, c = 1000, 10000, 47e-6
    f = 1.44 / ((r1 + 2 * r2) * c)
    rl, why = _led_r(volts - 1.5, color)
    parts = [{"ref": "J1", "kind": "header", "pins": 2, "value": "PWR %gV" % volts}, {"ref": "U1", "kind": "ne555", "value": "NE555"},
             {"ref": "R1", "kind": "resistor", "value": "1k"}, {"ref": "R2", "kind": "resistor", "value": "10k"},
             {"ref": "C1", "kind": "electrolytic", "value": "47uF"}, {"ref": "C2", "kind": "capacitor", "value": "10nF"},
             {"ref": "R3", "kind": "resistor", "value": ohms_text(rl)}, {"ref": "D1", "kind": "led", "value": color.title()}] + _holes()
    nets = {"VCC": [("J1", "1"), ("U1", "8"), ("U1", "4"), ("R1", "1")], "GND": [("J1", "2"), ("U1", "1"), ("C1", "2"), ("C2", "2"), ("D1", "1")],
            "DIS": [("R1", "2"), ("U1", "7"), ("R2", "1")], "THR": [("R2", "2"), ("U1", "6"), ("U1", "2"), ("C1", "1")],
            "CTRL": [("U1", "5"), ("C2", "1")], "OUT": [("U1", "3"), ("R3", "1")], "LED": [("R3", "2"), ("D1", "2")]}
    return {"name": "Blinking %s LED (555 timer)" % color, "parts": parts, "nets": nets, "currents": {"VCC": 0.05, "GND": 0.05},
            "notes": ["The 555 blinks at 1.44 ÷ ((R1 + 2 × R2) × C1) = 1.44 ÷ ((1 kΩ + 20 kΩ) × 47 µF) = %.2f times a second." % f,
                      "The LED resistor: the 555's output is about 1.5 V below the supply, so %s." % why,
                      "Use an 8-pin socket for the 555, and put C1 in the right way round (+ on the square pad)."]}


@_spec("regulator")
def regulator(out=3.3, vin=9.0):
    """A power board: a voltage regulator with its capacitors, a screw terminal in and a header out, and a power LED."""
    if out not in (3.3, 5.0):
        raise ValueError("I can make 3.3 V or 5 V power boards.")
    kind, chip, lo, hi, amps = ("ams1117", "AMS1117-3.3", 4.8, 15, 0.8) if out == 3.3 else ("l7805", "L7805", 7.0, 24, 1.0)
    if not lo <= vin <= hi:
        raise ValueError("The %s needs %g to %g V in to make %g V (you said %g V)." % (chip, lo, hi, out, vin))
    rl, why = _led_r(out, "green", 5)
    pins = {n: k for k, n in PARTS[kind][2].items()}
    parts = [{"ref": "J1", "kind": "terminal", "value": "IN %gV" % vin}, {"ref": "U1", "kind": kind, "value": chip},
             {"ref": "C1", "kind": "electrolytic", "value": "10uF"}, {"ref": "C2", "kind": "electrolytic", "value": "22uF"},
             {"ref": "J2", "kind": "header", "pins": 2, "value": "OUT %gV" % out}, {"ref": "R1", "kind": "resistor", "value": ohms_text(rl)},
             {"ref": "D1", "kind": "led", "value": "Green"}] + _holes()
    nets = {"VIN": [("J1", "1"), ("U1", pins["IN"]), ("C1", "1")], "VOUT": [("U1", pins["OUT"]), ("C2", "1"), ("J2", "1"), ("R1", "1")],
            "GND": [("J1", "2"), ("U1", pins["GND"]), ("C1", "2"), ("C2", "2"), ("J2", "2"), ("D1", "1")], "PLED": [("R1", "2"), ("D1", "2")]}
    heat = (vin - out) * amps
    return {"name": "%g V power board" % out, "parts": parts, "nets": nets, "currents": {"VIN": amps, "VOUT": amps, "GND": amps},
            "notes": ["The %s turns %g V into %g V. At its full %g A it would turn (%g − %g) × %g = %.1f W into heat%s." %
                      (chip, vin, out, amps, vin, out, amps, heat, ", so it needs a heat sink for big loads" if heat > 1 else ""),
                      "The power LED resistor: %s." % why, "Put the electrolytic capacitors in the right way round (+ on the square pad)."]}


@_spec("nano")
def nano_board(leds=2, buttons=1, color="red", buzzer=False):
    """An Arduino Nano carrier: LEDs on D2, D3..., buttons on the next pins (to GND, use INPUT_PULLUP), and a buzzer."""
    leds, buttons = max(0, min(int(leds), 6)), max(0, min(int(buttons), 4))
    rl, why = _led_r(5.0, color)
    parts = [{"ref": "A1", "kind": "nano", "value": "Arduino Nano"}]
    nets = {"GND": [("A1", "4"), ("A1", "29")]}
    pin_of = {n: k for k, n in PARTS["nano"][2].items()}
    d, code_setup, code_loop = 2, [], []
    for i in range(1, leds + 1):
        parts += [{"ref": "R%d" % i, "kind": "resistor", "value": ohms_text(rl)}, {"ref": "D%d" % i, "kind": "led", "value": color.title()}]
        nets["D%d" % d] = [("A1", pin_of["D%d" % d]), ("R%d" % i, "1")]
        nets["LED%d" % i] = [("R%d" % i, "2"), ("D%d" % i, "2")]
        nets["GND"].append(("D%d" % i, "1"))
        code_setup.append("  pinMode(%d, OUTPUT);   // LED %d" % (d, i))
        code_loop.append("  digitalWrite(%d, HIGH); delay(300); digitalWrite(%d, LOW);" % (d, d))
        d += 1
    for i in range(1, buttons + 1):
        parts.append({"ref": "SW%d" % i, "kind": "button", "value": "Button"})
        nets["D%d" % d] = [("A1", pin_of["D%d" % d]), ("SW%d" % i, "1")]
        nets["GND"].append(("SW%d" % i, "2"))
        code_setup.append("  pinMode(%d, INPUT_PULLUP);   // button %d (reads LOW when pressed)" % (d, i))
        code_loop.append("  if (digitalRead(%d) == LOW) { /* button %d pressed */ }" % (d, i))
        d += 1
    if buzzer:
        parts.append({"ref": "BZ1", "kind": "buzzer", "value": "Buzzer"})
        nets["D%d" % d] = [("A1", pin_of["D%d" % d]), ("BZ1", "1")]
        nets["GND"].append(("BZ1", "2"))
        code_setup.append("  pinMode(%d, OUTPUT);   // buzzer" % d)
    parts += _holes()
    return {"name": "Arduino Nano board" + (" with %d LED%s" % (leds, "s" if leds != 1 else "") if leds else "") +
                    (" and %d button%s" % (buttons, "s" if buttons != 1 else "") if buttons else ""),
            "parts": parts, "nets": nets, "currents": {"GND": 0.2},
            "notes": ["The Nano plugs in on two 15-pin sockets and is powered by its USB port.",
                      "Each LED resistor: %s (the Nano's pins give 5 V)." % why if leds else "Buttons connect a pin to GND, so no resistors are needed (INPUT_PULLUP)."],
            "code": "void setup() {\n%s\n}\n\nvoid loop() {\n%s\n}\n" % ("\n".join(code_setup), "\n".join(code_loop))}


# 🍓 the Raspberry Pi HAT: 65 × 56.5 mm, M2.5 holes 3.5 mm in from the edges (58 × 49 mm apart, like every Pi since the B+), and
# the 40-pin header centred between the top holes, pin 1 on the inner row at the left (checked against an open-source KiCad HAT template)
HAT_W, HAT_H = 65.0, 56.5
HAT_HOLES = [(3.5, 3.5), (61.5, 3.5), (3.5, 52.5), (61.5, 52.5)]
HAT_PIN1 = (32.5 - 9.5 * 2.54, 3.5 + 1.27)            # odd pins: inner row; even pins: the edge row, 2.54 mm closer to the edge


@_spec("pihat")
def pi_hat(leds=2, buttons=1, color="red", buzzer=False):
    """A Raspberry Pi HAT: LEDs on GPIO 17, 27, 22, 5, 6…, buttons on GPIO 23, 24, 25… (to GND, with the Pi's pull-ups), a buzzer on GPIO 18."""
    leds, buttons = max(0, min(int(leds), 6)), max(0, min(int(buttons), 4))
    rl, why = _led_r(3.3, color, ma=4)
    pin_of = {n: k for k, n in PARTS["pihat"][2].items()}
    parts = [{"ref": "J1", "kind": "pihat", "value": "Raspberry Pi GPIO"}]
    nets = {"GND": [("J1", pin_of["GND"]), ("J1", pin_of["GND_3"])]}
    led_gpio, btn_gpio = [17, 27, 22, 5, 6, 13], [23, 24, 25, 16]
    code = ["from gpiozero import LED, Button, Buzzer", "from signal import pause", ""]
    for i in range(1, leds + 1):
        g = led_gpio[i - 1]
        parts += [{"ref": "R%d" % i, "kind": "resistor", "value": ohms_text(rl)}, {"ref": "D%d" % i, "kind": "led", "value": color.title()}]
        nets["GPIO%d" % g] = [("J1", pin_of["GPIO%d" % g]), ("R%d" % i, "1")]
        nets["LED%d" % i] = [("R%d" % i, "2"), ("D%d" % i, "2")]
        nets["GND"].append(("D%d" % i, "1"))
        code.append("led%d = LED(%d)" % (i, g))
    for i in range(1, buttons + 1):
        g = btn_gpio[i - 1]
        parts.append({"ref": "SW%d" % i, "kind": "button", "value": "Button"})
        nets["GPIO%d" % g] = [("J1", pin_of["GPIO%d" % g]), ("SW%d" % i, "1")]
        nets["GND"].append(("SW%d" % i, "2"))
        code.append("button%d = Button(%d)   # uses the Pi's own pull-up; pressed = connected to GND" % (i, g))
    if buzzer:
        parts.append({"ref": "BZ1", "kind": "buzzer", "value": "Buzzer"})
        nets["GPIO18"] = [("J1", pin_of["GPIO18"]), ("BZ1", "1")]
        nets["GND"].append(("BZ1", "2"))
        code.append("buzzer = Buzzer(18)")
    if leds and buttons:
        code.append("button1.when_pressed = led1.on\nbutton1.when_released = led1.off")
    elif leds:
        code.append("led1.blink()")
    code += ["", "pause()"]
    parts += [{"ref": "H%d" % i, "kind": "hole25", "value": "M2.5"} for i in range(1, 5)]
    return {"name": "Raspberry Pi HAT" + (" with %d LED%s" % (leds, "s" if leds != 1 else "") if leds else "") +
                    (" and %d button%s" % (buttons, "s" if buttons != 1 else "") if buttons else ""),
            "parts": parts, "nets": nets, "currents": {"GND": 0.1}, "shield": "pihat",
            "notes": ["A HAT: it sits on top of a Raspberry Pi (65 × 56.5 mm, with the Pi's 4 mounting holes and 40-pin header in the official HAT "
                      "positions). Solder the 2×20 female header on the BOTTOM so it plugs onto the Pi's pins. Check pin 1 against your Pi before ordering.",
                      ("Each LED resistor: %s. The Pi's pins are 3.3 V and should give only a few mA each." % why) if leds else
                      "Buttons connect a pin to GND, using the Pi's own pull-up resistors, so no resistors are needed.",
                      "It has no ID EEPROM, so the Pi won't detect it automatically (that's fine for LEDs and buttons)."],
            "code": "\n".join(code) + "\n", "code_lang": "python"}


# the Uno shield's outline (from the Uno R3 footprint's drawing, moved so the board starts at 0, 0), and the places nothing
# should go: the two notches outside the outline, and above the Uno's USB and power sockets (a part's legs would touch them)
UNO_OFFSET = (27.94, 2.54)
UNO_OUTLINE = [(0, 0), (66.04, 0), (66.04, 2.54), (68.58, 5.08), (68.58, 37.85), (66.04, 40.39), (66.04, 51.82), (64.52, 53.34), (0, 53.34)]
UNO_KEEPOUT = [(66.04, 0, 68.58, 5.08), (66.04, 37.85, 68.58, 53.34), (0, 2.6, 12.5, 12.6), (0, 31.8, 12.5, 44.3)]


@_spec("uno")
def uno_shield(leds=2, buttons=1, color="red", buzzer=False):
    """An Arduino Uno shield: LEDs on D2, D3…, buttons on the next pins (to GND, use INPUT_PULLUP), and a buzzer."""
    d = nano_board(leds, buttons, color, buzzer)
    pin_uno = {n: k for k, n in PARTS["uno"][2].items()}
    pin_nano = PARTS["nano"][2]
    parts = [{"ref": "U1", "kind": "uno", "value": "Arduino Uno"}] + [p for p in d["parts"] if p["kind"] not in ("nano", "hole")]
    nets = {}
    for name, pins in d["nets"].items():
        out = []
        for ref, pin in pins:
            if ref == "A1":
                sig = pin_nano[pin]
                sig = {"GND2": "GND"}.get(sig, sig)
                if ("U1", pin_uno[sig]) not in out:
                    out.append(("U1", pin_uno[sig]))
            else:
                out.append((ref, pin))
        nets[name] = out
    return {"name": "Arduino Uno shield" + (" with %d LED%s" % (leds, "s" if leds != 1 else "") if leds else "") +
                    (" and %d button%s" % (buttons, "s" if buttons != 1 else "") if buttons else ""),
            "parts": parts, "nets": nets, "currents": {"GND": 0.2}, "shield": "uno",
            "notes": ["A shield: it plugs straight onto an Arduino Uno (68.6 × 53.3 mm, the Uno's own header and hole positions, from KiCad's "
                      "Uno R3 footprint). Solder long-leg stacking headers into the header holes."] + d["notes"][1:],
            "code": d["code"]}


@_spec("motor")
def motor_board(volts=12.0, amps=1.0):
    """A DC motor driver: a TIP120 switched by a microcontroller pin, with a flyback diode."""
    if not 3 <= volts <= 24:
        raise ValueError("I make motor boards for 3 to 24 V.")
    amps = max(0.2, min(float(amps), 3.0))
    parts = [{"ref": "J1", "kind": "terminal", "value": "POWER %gV" % volts}, {"ref": "J2", "kind": "terminal", "value": "MOTOR"},
             {"ref": "J3", "kind": "header", "pins": 2, "value": "SIG GND"}, {"ref": "Q1", "kind": "tip120", "value": "TIP120"},
             {"ref": "R1", "kind": "resistor", "value": "1k"}, {"ref": "D1", "kind": "diode", "value": "1N4007"}] + _holes()
    nets = {"VM": [("J1", "1"), ("J2", "1"), ("D1", "1")], "MOTOR_N": [("J2", "2"), ("Q1", "2"), ("D1", "2")],
            "GND": [("J1", "2"), ("Q1", "3"), ("J3", "2")], "SIG": [("J3", "1"), ("R1", "1")], "BASE": [("R1", "2"), ("Q1", "1")]}
    return {"name": "Motor driver (%g V)" % volts, "parts": parts, "nets": nets, "currents": {"VM": amps, "MOTOR_N": amps, "GND": amps},
            "notes": ["A pin from an Arduino or Pi (SIG) turns the TIP120 on through R1 (1 kΩ), and the TIP120 switches the motor's ground side.",
                      "D1 catches the voltage spike when the motor turns off, which would otherwise damage the transistor.",
                      "Power traces are sized for %g A. The TIP120 drops about 2 V, so at %g A it makes about %.1f W of heat%s." %
                      (amps, amps, 2 * amps, ": add a heat sink" if amps > 0.7 else "")]}


def _ref_pin(ref, pin, kinds):
    """'U1', 'VCC' -> ('U1', '8'), checking that the part and pin exist."""
    if ref not in kinds:
        raise ValueError("%s isn't in the parts list." % ref)
    p = kinds[ref]
    names = PARTS[p["kind"]][2]
    if names is None:                                    # a header: pins 1..n
        if pin.isdigit() and 1 <= int(pin) <= p.get("pins", 2):
            return pin
        raise ValueError("%s has pins 1 to %d (you wrote %s)." % (ref, p.get("pins", 2), pin))
    if pin in names:
        return pin
    by_name = {v.upper(): k for k, v in names.items()}
    if pin.upper() in by_name:
        return by_name[pin.upper()]
    raise ValueError("%s (%s) has no pin called %s. Its pins are: %s." % (ref, PARTS[p["kind"]][3], pin,
                                                                       ", ".join("%s (%s)" % (k, v) if k != v else k for k, v in names.items())))


def from_text(text):
    """Any board, from a parts list and its connections:
        Parts: J1 header 2, R1 resistor 330, D1 led red, U1 555
        Connect: VCC = J1.1, U1.VCC, U1.RESET; GND = J1.2, U1.GND, D1.K; ...
    Every part and pin is checked before anything is built."""
    t = text.replace("\r", "")
    m = re.search(r"parts?\s*:(.*?)(?:connect(?:ions?)?|nets?|wiring)\s*:(.*)", t, re.I | re.S)
    if not m:
        return None
    parts, kinds = [], {}
    for item in re.split(r"[,;\n]+", m.group(1)):
        g = re.match(r"\s*([A-Za-z]{1,3}\d{1,2})\s*(?:=|:|-|is)?\s*(?:an?\s+)?([A-Za-z0-9]+)\s*(.*)", item.strip())
        if not g:
            continue
        ref, word, rest = g.group(1).upper(), g.group(2).lower(), g.group(3).strip()
        kind = KIND_WORDS.get(word)
        if not kind:
            raise ValueError("I don't have a part called \"%s\" yet. Parts I can use: %s." % (word, ", ".join(sorted(set(KIND_WORDS)))))
        part = {"ref": ref, "kind": kind, "value": rest[:20] or PARTS[kind][3].split(",")[0]}
        if kind == "header":
            n = re.search(r"\d+", rest)
            part["pins"] = max(1, min(int(n.group()) if n else 2, 20))
            part["value"] = "%d-pin" % part["pins"]
        if ref in kinds:
            raise ValueError("%s is in the parts list twice." % ref)
        parts.append(part)
        kinds[ref] = part
    nets, used = {}, {}
    for item in re.split(r"[;\n]+", m.group(2)):
        g = re.match(r"\s*([A-Za-z_][\w+-]*)\s*[=:]\s*(.+)", item.strip())
        if not g:
            continue
        name = g.group(1).upper()
        pins = []
        for rp in re.findall(r"([A-Za-z]{1,3}\d{1,2})\.([A-Za-z0-9+-]+)", g.group(2)):
            ref, pin = rp[0].upper(), _ref_pin(rp[0].upper(), rp[1], kinds)
            if (ref, pin) in used and used[(ref, pin)] != name:
                raise ValueError("%s pin %s is in two connections (%s and %s)." % (ref, pin, used[(ref, pin)], name))
            used[(ref, pin)] = name
            pins.append((ref, pin))
        if len(pins) < 2:
            raise ValueError("The connection %s needs at least 2 pins." % name)
        nets[name] = nets.get(name, []) + pins
    if not parts or not nets:
        return None
    if not any(p["kind"] == "hole" for p in parts):
        parts += _holes()
    return {"name": "Custom board", "parts": parts, "nets": nets, "currents": {n: 0.3 for n in nets if n in ("VCC", "GND", "VIN", "5V", "VM")},
            "notes": ["Built from your parts list and connections: every part and pin was checked to exist first. "
                      "The circuit itself is yours, so check it's right before ordering."]}


def from_request(text):
    """A board description from a request like "a PCB with 3 green LEDs and buttons, powered by 5 V", or None."""
    t = (text or "").lower()
    if not wanted(t):
        return None
    if re.search(r"\b(?:mains|wall\s+(?:power|socket|outlet)|120\s*v|230\s*v|240\s*v|ac\s+power|high\s+voltage)\b", t):
        raise ValueError("I only make low-voltage boards (batteries, USB, up to 24 V). Boards for wall power (mains) can cause shocks or fires.")
    custom = from_text(text)
    if custom:
        return custom
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "a": 1, "an": 1}
    num = lambda w: int(w) if w.isdigit() else words.get(w, 1)
    v = re.search(r"(\d+(?:\.\d+)?)\s*v(?:olts?)?\b", t)
    color = next((c for c in LED_VF if re.search(r"\b%s\b" % c, t)), "red")
    if re.search(r"\bhat\b|\bphat\b", t) and re.search(r"\b(?:raspberry|pi)\b", t) or re.search(r"\bpi\s+hat\b", t):   # 🍓 a Raspberry Pi HAT
        nl = re.search(r"\b(\d+|one|two|three|four|five|six|a|an)\s+(?:\w+\s+)?leds?\b", t)
        nb = re.search(r"\b(\d+|one|two|three|four|a|an)\s+(?:push\s+)?buttons?\b", t)
        return pi_hat(num(nl.group(1)) if nl else (2 if re.search(r"\bleds?\b", t) else 0),
                      num(nb.group(1)) if nb else (1 if re.search(r"\bbuttons?\b", t) else 0), color, bool(re.search(r"\bbuzzer\b", t)))
    if re.search(r"\buno\b|\bshield\b", t) and not re.search(r"\bnano\b", t):   # 🛡️ an Arduino Uno shield
        nl = re.search(r"\b(\d+|one|two|three|four|five|six|a|an)\s+(?:\w+\s+)?leds?\b", t)
        nb = re.search(r"\b(\d+|one|two|three|four|a|an)\s+(?:push\s+)?buttons?\b", t)
        return uno_shield(num(nl.group(1)) if nl else (2 if re.search(r"\bleds?\b", t) else 0),
                          num(nb.group(1)) if nb else (1 if re.search(r"\bbuttons?\b", t) else 0), color, bool(re.search(r"\bbuzzer\b", t)))
    if re.search(r"\b(?:arduino|nano)\b", t):
        nl = re.search(r"\b(\d+|one|two|three|four|five|six|a|an)\s+(?:\w+\s+)?leds?\b", t)
        nb = re.search(r"\b(\d+|one|two|three|four|a|an)\s+(?:push\s+)?buttons?\b", t)
        return nano_board(num(nl.group(1)) if nl else (2 if re.search(r"\bleds?\b", t) else 0),
                          num(nb.group(1)) if nb else (1 if re.search(r"\bbuttons?\b", t) else 0), color, bool(re.search(r"\bbuzzer\b", t)))
    if re.search(r"\b(?:555|blink(?:s|ing|er)?|flash(?:es|ing|er)?)\b", t):
        return blink555(color, float(v.group(1)) if v else 9.0)
    if re.search(r"\b(?:regulator|power\s+(?:supply|board)|psu)\b", t):
        vs = [float(x) for x in re.findall(r"(\d+(?:\.\d+)?)\s*v\b", t)]
        out = 3.3 if (3.3 in vs or "3.3" in t or "3v3" in t) else 5.0
        vin = next((x for x in vs if x != out), 9.0 if out == 3.3 else 12.0)
        return regulator(out, vin)
    if re.search(r"\bmotors?\b", t):
        a = re.search(r"(\d+(?:\.\d+)?)\s*a(?:mps?)?\b", t)
        return motor_board(float(v.group(1)) if v else 12.0, float(a.group(1)) if a else 1.0)
    if re.search(r"\bleds?\b", t):
        m = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|a|an)\s+(?:(?:red|green|blue|yellow|white|orange)\s+)?leds?\b", t)
        n = int(m.group(1)) if m and m.group(1).isdigit() else words.get(m.group(1), 1) if m else 1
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
    if part["kind"] == "uno":                           # (a shield sits ON the Uno: the Uno's own courtyard covers the whole board,
        for g in fp.GraphicalItems():                   # so every part would "overlap" it. Only the header pads and holes matter.
            if g.GetLayer() in (P.F_CrtYd, P.B_CrtYd):   # Moved to a comments layer: removing them crashed KiCad's Python)
                g.SetLayer(P.Cmts_User)
        fp.Reference().SetVisible(False)               # (its "U1" label would be printed off the edge of the board)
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


def place(board_desc, gap=3.0):
    """Each part's footprint and position: connectors down the left edge, holes in the corners, the rest in rows."""
    import pcbnew as P
    fps = {p["ref"]: _footprint(p) for p in board_desc["parts"]}
    kinds = {p["ref"]: p["kind"] for p in board_desc["parts"]}
    if board_desc.get("shield") == "uno":                # 🛡️ a fixed board: the Uno's outline and headers, the parts in between
        W, H = UNO_OUTLINE[4][0], UNO_OUTLINE[-1][1]
        for r, k in kinds.items():
            if k == "uno":
                fps[r].SetPosition(P.VECTOR2I(P.FromMM(UNO_OFFSET[0]), P.FromMM(UNO_OFFSET[1])))
        x, y, row_h = 14.0, 8.0, 0.0
        for r in [r for r in fps if kinds[r] != "uno"]:
            w, h = _box(fps[r])
            if x + w > 63:
                x, y, row_h = 14.0, y + row_h + gap, 0.0
            if y + h > 46:
                raise ValueError("Those parts don't all fit on an Uno shield. Try fewer LEDs or buttons.")
            fps[r].SetPosition(P.VECTOR2I(0, 0))
            mid = _mid(fps[r])
            fps[r].SetPosition(P.VECTOR2I(P.FromMM(x + w / 2 - mid[0]), P.FromMM(y + h / 2 - mid[1])))
            x += w + gap
            row_h = max(row_h, h)
        return fps, (W, H)
    if board_desc.get("shield") == "pihat":              # 🍓 a fixed board too: the HAT size, holes and header
        for r, k in kinds.items():
            if k == "pihat":
                fp = fps[r]
                for rot in (0, 90, 180, 270):            # turn the socket until pin 1 → pin 3 runs along the edge and pin 2 is nearer the edge
                    fp.SetOrientationDegrees(rot)
                    fp.SetPosition(P.VECTOR2I(0, 0))
                    pd = {p.GetNumber(): (P.ToMM(p.GetPosition().x), P.ToMM(p.GetPosition().y)) for p in fp.Pads()}
                    if abs(pd["3"][0] - pd["1"][0] - 2.54) < 0.01 and abs(pd["2"][1] - pd["1"][1] + 2.54) < 0.01:
                        break
                else:
                    raise ValueError("couldn't line up the Pi header")
                fp.SetPosition(P.VECTOR2I(P.FromMM(HAT_PIN1[0] - pd["1"][0]), P.FromMM(HAT_PIN1[1] - pd["1"][1])))
        hole_refs = [r for r in fps if kinds[r] == "hole25"]
        for r, (hx, hy) in zip(hole_refs, HAT_HOLES):
            fps[r].SetPosition(P.VECTOR2I(P.FromMM(hx), P.FromMM(hy)))
            fps[r].Reference().SetVisible(False)
        x0, x, y, row_h = 9.0, 9.0, 10.0, 0.0
        for r in [r for r in fps if kinds[r] not in ("pihat", "hole25")]:
            w, h = _box(fps[r])
            if x + w > 56:
                x, y, row_h = x0, y + row_h + gap, 0.0
            if y + h > 48:
                raise ValueError("Those parts don't all fit on a Pi HAT. Try fewer LEDs or buttons.")
            fps[r].SetPosition(P.VECTOR2I(0, 0))
            mid = _mid(fps[r])
            fps[r].SetPosition(P.VECTOR2I(P.FromMM(x + w / 2 - mid[0]), P.FromMM(y + h / 2 - mid[1])))
            x += w + gap
            row_h = max(row_h, h)
        return fps, (HAT_W, HAT_H)
    conns = [r for r in fps if kinds[r] in ("header", "jst2")]
    others = [r for r in fps if kinds[r] not in ("header", "jst2", "hole")]
    holes = [r for r in fps if kinds[r] == "hole"]
    margin = 6.0 if holes else 3.0
    # a big chip (like an Arduino Nano) with pins on both sides: turn it so the side with the used pins faces the other parts
    used = {(r, n) for pins in board_desc["nets"].values() for r, n in pins}
    for r in others:
        fp = fps[r]
        xs = [P.ToMM(pd.GetPosition().x) for pd in fp.Pads()]
        if len(xs) >= 8 and max(xs) - min(xs) > 5:
            mid = (max(xs) + min(xs)) / 2
            lft = sum(1 for pd in fp.Pads() if (r, pd.GetNumber()) in used and P.ToMM(pd.GetPosition().x) < mid)
            rgt = sum(1 for pd in fp.Pads() if (r, pd.GetNumber()) in used and P.ToMM(pd.GetPosition().x) > mid)
            if lft > rgt:
                fp.SetOrientationDegrees(180)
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
    hubs = [r for r in others if len(list(fps[r].Pads())) >= 8]
    if hubs and len(others) > 1:
        # a big chip (an Arduino Nano, a 555): the chip on the left, then each group of parts that work together (like an LED
        # and its resistor) in a row level with the chip pin it connects to, so the traces run straight across
        hub = hubs[0]
        w, h = _box(fps[hub])
        fps[hub].SetPosition(P.VECTOR2I(0, 0))
        mx, my = _mid(fps[hub])
        spots[hub] = (left + w / 2, margin + h / 2)
        pin_y = {pd.GetNumber(): margin + h / 2 + P.ToMM(pd.GetPosition().y) - my for pd in fps[hub].Pads()}
        rest = [r for r in others if r != hub]
        parent = {r: r for r in rest}
        def find(r):
            while parent[r] != r:
                r = parent[r]
            return r
        hub_net_y = {}
        for name, pins in board_desc["nets"].items():
            refs = [r for r, _ in pins if r in parent]
            if len(pins) <= 3 and len(refs) >= 2:        # a small net joins its parts into one group (not GND or VCC)
                for r in refs[1:]:
                    parent[find(r)] = find(refs[0])
            for r, n in pins:
                if r == hub and len(pins) <= 3:
                    for r2, _ in pins:
                        if r2 in parent:
                            hub_net_y[r2] = min(hub_net_y.get(r2, 1e9), pin_y.get(n, 1e9))
        groups = {}
        for r in rest:
            groups.setdefault(find(r), []).append(r)
        order = sorted(groups.values(), key=lambda g: (min(hub_net_y.get(r, 1e9) for r in g), rest.index(g[0])))
        gx, y = left + w + gap * 2, margin
        for g in order:
            g = sorted(g, key=lambda r: 0 if r in hub_net_y else 1)       # the part wired to the chip goes nearest it
            gh = max(_box(fps[r])[1] for r in g)
            target = min((hub_net_y.get(r, 1e9) for r in g), default=1e9)
            if target < 1e9:
                y = max(y, target - gh / 2)
            x = gx
            for r in g:
                bw, bh = _box(fps[r])
                spots[r] = (x + bw / 2, y + gh / 2)
                x += bw + gap
            y += gh + gap
        others = []
    # the rest: each LED next to its resistor (they're listed in order), in rows of up to 4 groups
    x, y, row_h, count = left, margin, 0.0, 0
    row_w = max(60.0, max([_box(fps[r])[0] for r in others] + [0]) + 10)
    for r in others:
        w, h = _box(fps[r])
        if count and (x - left + w > row_w or (len(others) <= 24 and count % 6 == 0 and w < 12)):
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
        self.bottom_cost = 0.3                            # (higher when the bottom is a ground plane, to keep it whole)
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
                ng = g + cost + (self.bottom_cost if nL == 1 else 0)      # (prefer the top layer)
                if ng < best.get(nxt, 1e18):
                    best[nxt], came[nxt] = ng, cur
                    heapq.heappush(openq, (ng + h(ni, nj), ng, nxt))
        return None

    def to_via(self, net, sources, reach=5.0):
        """A short top-layer trace from a pad to the nearest spot where a via fits (to reach the ground plane underneath)."""
        openq, best, came = [], {}, {}
        for s0 in sources:
            best[s0] = 0
            heapq.heappush(openq, (0, s0))
        while openq:
            g, cur = heapq.heappop(openq)
            if g > reach / GRID:
                return None
            L, i, j = cur
            if (i, j) not in self.novia and self.via_ok(i, j, net) and self.free(1, i, j, net):
                path = [cur]
                while cur in came:
                    cur = came[cur]
                    path.append(cur)
                return path[::-1] + [(1, i, j)]
            for (ni, nj), c in (((i + 1, j), 1), ((i - 1, j), 1), ((i, j + 1), 1), ((i, j - 1), 1), ((i + 1, j + 1), 1.414),
                                ((i - 1, j - 1), 1.414), ((i + 1, j - 1), 1.414), ((i - 1, j + 1), 1.414)):
                if self.free(0, ni, nj, net) and g + c < best.get((0, ni, nj), 1e18):
                    best[(0, ni, nj)], came[(0, ni, nj)] = g + c, cur
                    heapq.heappush(openq, (g + c, (0, ni, nj)))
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


def route_all(W, H, pads, widths, order, plane=None):
    """Routes every net in this order. Returns ([(net, path)], [nets that didn't fit]).
    plane: a net (GND) that's a copper sheet on the bottom: its pads join the sheet instead of being wired together."""
    R = Router(W, H, max(widths.values()))
    if plane:
        R.bottom_cost = 3.0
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
        if net == plane:
            continue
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
    for g in (pad_cells.get(plane, []) if plane else []):   # ground pads only on the top: a short trace and a via down to the sheet
        if any(c[0] == 1 for c in g):
            continue                                     # (a through-hole pad already reaches the bottom)
        path = R.to_via(plane, g)
        if not path:
            failed.append(plane)
            continue
        for a, b in simplify(path):
            R.block_rect((a[0],), min(a[1], b[1]) * GRID, min(a[2], b[2]) * GRID, max(a[1], b[1]) * GRID, max(a[2], b[2]) * GRID,
                         plane, CLEAR + widths[plane] / 2 + max(widths.values()) / 2)
            if a[0] != b[0]:
                R.block_rect((0, 1), a[1] * GRID, a[2] * GRID, a[1] * GRID, a[2] * GRID, plane, CLEAR + VIA[0] / 2 + max(widths.values()) / 2)
        out.append((plane, path))
    return out, failed


def make(board_desc, folder):
    """Builds the board and its production files in `folder`. Returns a report (dict)."""
    import pcbnew as P
    os.makedirs(folder, exist_ok=True)
    deadline = time.time() + 90                          # (a minute and a half at most, then the best try is used)
    attempt = None
    gnd = "GND" if len(board_desc["nets"].get("GND", [])) >= 3 else None
    g0 = float(board_desc.get("gap") or 3.0)                 # (smaller after "make it smaller", bigger after "more space")
    tries_plan = [(g0, None, 4)] + ([(g0, gnd, 6), (max(g0, 5.0), gnd, 6), (7.5, gnd, 6)] if gnd else [(max(g0, 5.0), None, 6), (7.5, None, 6)])
    for gap, plane, n_orders in tries_plan:              # if some connections don't fit: a ground plane, then more space
        fps, (W, H) = place(board_desc, gap)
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
        outline = UNO_OUTLINE if board_desc.get("shield") == "uno" else [(0, 0), (W, 0), (W, H), (0, H)]
        for (x0, y0), (x1, y1) in zip(outline, outline[1:] + outline[:1]):       # the board outline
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
        if board_desc.get("shield") == "uno":           # (no copper in the notches, or over the Uno's sockets)
            for (x0, y0, x1, y1) in UNO_KEEPOUT:
                pads.append(("#keepout", [0, 1], (x0, y0, x1, y1), ((x0 + x1) / 2, (y0 + y1) / 2), True))
        nets = list(board_desc["nets"])
        orders = [sorted(nets, key=lambda n: (len(board_desc["nets"][n]), n)), sorted(nets, key=lambda n: (-len(board_desc["nets"][n]), n))]
        rnd = __import__("random").Random(7)
        for _ in range(10):
            o = nets[:]
            rnd.shuffle(o)
            orders.append(o)
        best = None
        for k, order in enumerate(orders[:n_orders]):     # (rip up and try again in another order)
            if k and time.time() > deadline:
                break
            paths, failed = route_all(W, H, pads, widths, order, plane)
            if best is None or len(failed) < len(best[1]):
                best = (paths, failed, k + 1)
            if not failed:
                break
        paths, failed, tries = best
        if attempt is None or len(failed) < len(attempt[-1]):
            attempt = (board, fps, W, H, netinfo, widths, paths, tries, plane, failed)
        if not failed or time.time() > deadline:
            break
    board, fps, W, H, netinfo, widths, paths, tries, plane, failed = attempt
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
    if plane:                                            # the ground plane: copper over the whole bottom, joined to GND
        board = P.LoadBoard(pcb_path)                    # (KiCad's filler only works on a board loaded from a file)
        z = P.ZONE(board)
        z.SetLayer(P.B_Cu)
        z.SetNetCode(board.FindNet(plane).GetNetCode())
        e = FAB["edge"] + 0.1
        z.Outline().NewOutline()
        for px, py in ((e, e), (W - e, e), (W - e, H - e), (e, H - e)):
            z.Outline().Append(P.FromMM(px), P.FromMM(py))
        z.SetLocalClearance(P.FromMM(0.3))
        z.SetMinThickness(P.FromMM(0.25))
        z.SetPadConnection(P.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(P.FromMM(0.5))
        z.SetThermalReliefSpokeWidth(P.FromMM(0.5))
        try:
            z.SetIslandRemovalMode(P.ISLAND_REMOVAL_MODE_ALWAYS)
        except AttributeError:
            pass
        board.Add(z)
        board.BuildConnectivity()
        P.ZONE_FILLER(board).Fill(board.Zones())
        P.SaveBoard(pcb_path, board)
    report = {"name": board_desc["name"], "size_mm": [W, H], "parts": len(fps), "nets": len(board_desc["nets"]), "tracks": tracks,
              "widths": widths, "unrouted": sorted(set(failed)), "routing_tries": tries, "ground_plane": bool(plane), "code": board_desc.get("code"), "code_lang": board_desc.get("code_lang", "cpp"), "notes": board_desc.get("notes", [])}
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
    holes = sum(1 for p in desc["parts"] if p["kind"] in ("hole", "hole25")) + (4 if desc.get("shield") == "uno" else 0)   # (a shield's 4 come with the Uno footprint)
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


WANT = re.compile(r"\b(?:pcbs?|circuit\s+boards?|printed\s+circuit|breakout\s+boards?|gerbers?|(?:arduino\s+)?uno\s+shields?|arduino\s+shields?|shield\s+for\s+(?:an?\s+|my\s+)?(?:arduino|uno)|(?:raspberry\s+)?pi\s+hats?|hat\s+for\s+(?:an?\s+|my\s+|the\s+)?(?:raspberry\s+)?pi)\b", re.I)
CAN = ("I can design these boards, ready for a PCB factory:\n"
       "- **LED boards:** 1 to 8 LEDs, any colour, 3.3 to 24 V, with or without a button each (\"a PCB with 4 blue LEDs and buttons on 9 V\")\n"
       "- **A blinking LED** with a 555 timer (\"a PCB with a blinking red LED\")\n"
       "- **Power boards:** 3.3 V or 5 V from a higher voltage (\"a 3.3V regulator PCB from 9V\")\n"
       "- **Arduino Nano boards** with LEDs, buttons and a buzzer, plus the code for it (\"an Arduino Nano PCB with 3 LEDs and 2 buttons\")\n"
       "- **Motor drivers** (\"a motor driver PCB for a 12V motor\")\n"
       "- **Breakout boards** (\"a 6-pin breakout board\")\n"
       "- **Any board you describe** as a parts list and its connections, like:\n"
       "```\nPCB\nParts: J1 header 2, R1 resistor 330, D1 led red\nConnect: VCC = J1.1, R1.1; LED = R1.2, D1.A; GND = D1.K, J1.2\n```\n"
       "Parts I can use: resistor, LED, capacitor, electrolytic, button, header, JST, terminal, diode, 2N3904, TIP120, NE555, AMS1117, "
       "7805, Arduino Nano, buzzer, potentiometer. Boards with fast signals, radio or more than 2 layers are beyond me.")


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
    if rep.get("ground_plane"):
        lines.append("- The bottom is a **ground plane**: a sheet of copper joined to GND, so every ground pin connects to it (it also cuts electrical noise).")
    lines.append("- Traces are %s mm wide (worked out from the current with the IPC-2221 formula), with at least %.2f mm between different "
                 "connections." % (" / ".join(sorted({"%g" % v for v in rep["widths"].values()})), CLEAR))
    if rep.get("code"):
        py = rep.get("code_lang") == "python"
        lines += ["", "**%s code to start with:**" % ("Python (on the Pi, with gpiozero)" if py else "Arduino"), "```" + ("python" if py else "cpp"), rep["code"].rstrip(), "```"]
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
