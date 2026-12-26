"""🤖 Robot build kits: "make a line following robot with instructions, the parts, a 3D chassis and a spreadsheet".

The small AI model can't design a robot (Akshaj asked for a line follower and it refused 3 times, asking him for "the specific
dimensions"). So Python designs it, with real sizes, and every piece is checked:
  - the parts list: real, common parts (Arduino Uno, L298N, TT motors, TCRT5000 or HC-SR04), quantities and rough prices;
  - the 3D files: one chassis that fits both kits, built by OpenSCAD and measured (size, closed surface, fits the print bed);
    the bought parts' sizes come from their listings (the TT motor's, measured for the LitterBot), the Uno's holes from its drawing;
  - the wiring: every wire, pin to pin, and the Arduino code uses exactly those pins;
  - the Arduino code is compiled for real (avr-gcc), when the compiler is on the Pi;
  - the instructions (Word), the spreadsheet (Excel: parts, printed parts, wiring, steps and files), and one ZIP of everything.
There's no Google Sheet: Pi AI doesn't send anything to Google. The Excel file opens in Google Sheets (File, Import).
"""
import io
import re
import zipfile

import threed

ROBOT = re.compile(r"\b(?:line[\s-]*follow(?:ing|er)?|line[\s-]*track(?:ing|er)|obstacle[\s-]*avoid(?:ing|er|ance)?|"
                   r"(?:robot|robotic)\s+car|2\s*wd\s+robot|two[\s-]wheel(?:ed)?\s+robot|wall[\s-]*avoid(?:ing|er))", re.I)
MAKE = re.compile(r"\b(?:make|build|create|design|plan|give|write|need|want|instructions?|guide|steps?|kit|parts?\s+list|components?|"
                  r"chassis|3d|stl|sheet|spreadsheet|excel|wiring|code)\b", re.I)
GO_ON = re.compile(r"\b(?:you\s+(?:decide|choose|pick|create|make|design|do)|do\s+it\s+(?:by\s+)?(?:your\s*self|yourself|for\s+me)|"
                   r"just\s+(?:do|make|build|create)\s+it|your\s+(?:choice|call)|whatever\s+you|make\s+(?:it|them)\s+up|"
                   r"create\s+the\s+plan|everything\s+else|no\s+specific|any\s+(?:size|dimensions?)|pick\s+(?:the\s+)?(?:sizes?|dimensions?|parts?))\b", re.I)


def wanted(text, earlier=()):
    """The kit asked for ("line", "obstacle"), or None. earlier: this chat's last few messages, for "you decide" follow-ups."""
    t = text or ""
    m = ROBOT.search(t)
    if m and MAKE.search(t):
        return kind_of(m.group(0))
    if GO_ON.search(t) or re.search(r"\b(?:robot|chassis|instructions|dimensions)\b", t, re.I) and len(t) < 160:
        for e in reversed(list(earlier)[-3:]):
            m = ROBOT.search(e or "")
            if m and MAKE.search(e):
                return kind_of(m.group(0)) if (GO_ON.search(t) or re.search(r"\b(?:just|yourself|you)\b", t, re.I)) else None
    return None


def kind_of(words):
    return "line" if re.search(r"line", words, re.I) else "obstacle"


# ---------------------------------------------------------------- the parts (bought), with what each one is for
COMMON = [
    ("Arduino Uno R3 (or a compatible board) + USB cable", 1, "The brain: runs the code", 15.0, "68.6 × 53.3 mm board"),
    ("L298N dual motor driver module", 1, "Gives the motors power and direction (the Arduino can't power motors itself)", 4.0, "43 × 43 mm, holes 37 mm apart"),
    ("TT gear motor, 3–6 V, 1:48, with a 65 mm wheel", 2, "Drive wheels", 3.0, "Usually sold as a set of motors + wheels"),
    ("Steel ball, 3/4 inch (19.05 mm)", 1, "The ball caster at the back (it rolls in the printed holder)", 1.0, ""),
    ("6 × AA battery holder with an on/off switch (9 V)", 1, "Power for everything", 3.0, "About 60 × 48 mm: zip-tied under the chassis"),
    ("AA batteries", 6, "", 0.6, "Rechargeable NiMH work too"),
    ("Jumper wires (male–female and male–male)", 20, "Connections", 0.1, "A 40-pack of each is plenty"),
    ("M3 × 30 screw + nut", 4, "Hold the motors to the chassis tabs (2 per motor)", 0.1, ""),
    ("M3 × 10 screw + nut", 12, "Caster, sensor holder and boards", 0.05, ""),
    ("M3 × 10 mm spacer (standoff)", 8, "Lift the Arduino and the L298N off the chassis", 0.1, "Nylon or brass"),
    ("Zip ties (small)", 4, "Hold the battery holder under the chassis", 0.05, ""),
]
KITS = {
    "line": {
        "name": "Line-following robot",
        "what": "It follows a black line on a white floor or poster board, using 3 infrared sensors that see black and white.",
        "parts": COMMON + [
            ("TCRT5000 IR line sensor module (digital out, with a little blue trimmer)", 3, "See the black line: left, middle, right", 1.0, "One M3 mounting hole each"),
            ("Black electrical tape, 19 mm wide + white poster board", 1, "The track", 5.0, "Curves wider than 15 cm across work best"),
        ],
        "printed": [("chassis", "The chassis: deck with the motor tabs (print it upside down, flat top on the bed)"),
                    ("caster_post", "Ball caster post (print it as it comes: the wide flange on the bed)"),
                    ("caster_ring", "Ball caster ring: holds the ball in"),
                    ("sensor_bar", "Sensor holder: the 3 line sensors screw onto its slots, at the front")],
    },
    "obstacle": {
        "name": "Obstacle-avoiding robot",
        "what": "It drives around and turns away before it bumps into things, using an ultrasonic distance sensor at the front.",
        "parts": COMMON + [
            ("HC-SR04 ultrasonic distance sensor", 1, "Measures how far away things are (2 cm to 4 m)", 2.0, "45 × 20 mm, two 16 mm 'eyes'"),
        ],
        "printed": [("chassis", "The chassis: deck with the motor tabs (print it upside down, flat top on the bed)"),
                    ("caster_post", "Ball caster post (print it as it comes: the wide flange on the bed)"),
                    ("caster_ring", "Ball caster ring: holds the ball in"),
                    ("sonar_holder", "HC-SR04 holder: the sensor's two eyes push through it, at the front")],
    },
}

# ---------------------------------------------------------------- the 3D model (one file, every printed part)
SCAD = r"""// %(name)s: every printed part, made by Pi AI. All sizes are in millimetres.
// Robot axes: X = forward, Y = left, Z = up; the origin is the middle of the deck.
// Make one part:  openscad -D 'part="chassis"' -o chassis.stl robot.scad
part = "%(part)s";   // chassis, caster_post, caster_ring, sensor_bar, sonar_holder
$fn = 48; e = 0.01;

// ---------- bought parts (from their listings) ----------
motor_L = 70; motor_T = 18.8; motor_H = 22.5;   // TT gear motor: 70 long, 18.8 thick, 22.5 tall
shaft_from_front = 11.2;                        // its shaft centre to the gearbox's front end
wheel_d = 66;                                   // the kit wheels are 65-69 mm
ball_d = 19.05;                                 // 3/4 inch steel ball
m3 = 3.4; m3_tap = 2.6;                         // M3 screw hole, and a hole an M3 screw cuts its own thread in
uno_holes = [[14.0, 2.5], [15.3, 50.7], [66.1, 7.6], [66.1, 35.5]];   // Arduino Uno R3 (68.6 x 53.3)
drv_pitch = 37;                                 // L298N module: 43 x 43, holes 37 mm apart

// ---------- the layout ----------
deck_L = 160; deck_W = 110; deck_t = 4; deck_r = 8;
axle_z = wheel_d / 2;
under = axle_z + motor_H / 2;                   // deck underside height above the floor: 44.25
axle_x = 10;
motor_in_y = deck_W / 2 - motor_T;              // the motor's inner face (its outer face is flush with the deck side)
caster_x = -60;
uno_at = [-78, -26.65];                         // the Uno's corner: its USB and power jacks face the back
drv_at = [42.5, 0];                             // the L298N's centre
front_x = 69; front_y = 20;                     // the 2 holes for the front sensor holder (both kits)
ball_c = -(under - ball_d / 2);                 // ball centre, from the deck underside

module rbox(s, r) hull() for (x = [r, s[0] - r], y = [r, s[1] - r]) translate([x, y, 0]) cylinder(r = r, h = s[2]);
module slot(len, d, h) hull() for (x = [-len / 2, len / 2]) translate([x, 0, 0]) cylinder(d = d, h = h);

module motor_tab(side) {   // the TT motor bolts to it with 2 M3 x 30; its holes land somewhere on the long slot
  y0 = side > 0 ? motor_in_y - 4 : -motor_in_y;
  difference() {
    union() {
      translate([axle_x - 57, y0, -motor_H]) cube([42, 4, motor_H + e]);
      for (x = [axle_x - 57, axle_x - 19]) translate([x, side > 0 ? y0 - 6 : y0 + 4, -motor_H]) cube([4, 6, motor_H + e]);
    }
    translate([axle_x - 36, side > 0 ? y0 - 7 : y0 - 1, -motor_H / 2]) rotate([-90, 0, 0]) slot(32, 3.6, 12);
  }
}
module chassis() {
  difference() {
    union() {
      translate([-deck_L / 2, -deck_W / 2, 0]) rbox([deck_L, deck_W, deck_t], deck_r);
      motor_tab(1); motor_tab(-1);
    }
    for (h = uno_holes) translate([uno_at[0] + h[0], uno_at[1] + h[1], -1]) cylinder(d = m3, h = 10);
    for (x = [-1, 1], y = [-1, 1]) translate([drv_at[0] + x * drv_pitch / 2, drv_at[1] + y * drv_pitch / 2, -1]) cylinder(d = m3, h = 10);
    for (a = [90, 210, 330]) translate([caster_x + 12 * cos(a), 12 * sin(a), -1]) cylinder(d = m3, h = 10);
    for (y = [-front_y, front_y]) translate([front_x, y, -1]) cylinder(d = m3, h = 10);
    for (y = [-26, 26]) translate([-44, y, -0.5]) cylinder(d = 9, h = 10);       // motor wires come up here
    translate([6, 0, -1]) cylinder(d = 14, h = 10);                              // battery wires
    translate([60, 0, -1]) cylinder(d = 9, h = 10);                              // sensor wires
    for (x = [-34, 14], y = [-29, 29]) translate([x, y, -1]) cube([3, 5.5, 10], center = true);   // zip-tie slots for the battery holder
  }
}
module caster_post() {     // z = 0 is the deck underside, going down
  difference() {
    union() {
      translate([0, 0, -3]) cylinder(d = 36, h = 3);
      translate([0, 0, ball_c]) cylinder(d = 32, h = -ball_c - 3 + e);
    }
    for (a = [90, 210, 330]) translate([12 * cos(a), 12 * sin(a), -10]) cylinder(d = m3, h = 20);
    translate([0, 0, ball_c - 1]) cylinder(d = ball_d + 0.8, h = 1 + e);
    translate([0, 0, ball_c]) sphere(d = ball_d + 0.8);
    for (a = [30, 150, 270]) translate([12.5 * cos(a), 12.5 * sin(a), ball_c - 1]) cylinder(d = m3_tap, h = 10);
  }
}
module caster_ring() {     // screws under the post; its hole is smaller than the ball
  difference() {
    translate([0, 0, ball_c - 4.5]) cylinder(d = 32, h = 4.5);
    translate([0, 0, ball_c]) sphere(d = ball_d + 0.8);
    for (a = [30, 150, 270]) translate([12.5 * cos(a), 12.5 * sin(a), ball_c - 10]) cylinder(d = m3, h = 20);
  }
}
// sensor holder, made lying flat: x = across the robot (70 wide), y = down from the deck underside, z = front to back
bar_w = 70; bar_t = 4; flange = 18; bar_bottom = 8;   // its bottom edge is 8 mm above the floor
module sensor_bar() {
  difference() {
    union() {
      cube([bar_w, under - bar_bottom, bar_t]);       // the front plate (hangs down at the deck's front edge)
      cube([bar_w, 4, flange]);                       // the flange that screws under the deck
    }
    for (y = [-front_y, front_y]) translate([bar_w / 2 + y, -1, 80 - front_x]) rotate([-90, 0, 0]) cylinder(d = m3, h = 10);
    // 3 slots, 20 mm apart: each sensor's M3 hole slides up and down, so its eye can be set 3-8 mm above the floor
    for (s = [-20, 0, 20]) translate([bar_w / 2 + s, under - 36, -1]) hull() for (k = [0, 16]) translate([0, k, 0]) cylinder(d = m3, h = bar_t + 2);
  }
}
module sonar_holder() {    // HC-SR04: two 16 mm eyes, 26 mm apart; it stands at the deck's front edge
  difference() {
    union() {
      cube([50, 2.5, 26]);                            // the front plate
      cube([50, 80 - front_x + 7, 3]);                // the foot, on top of the deck
    }
    for (x = [-13, 13]) translate([25 + x, -1, 14]) rotate([-90, 0, 0]) cylinder(d = 16.4, h = 5);
    for (y = [-front_y, front_y]) translate([25 + y, 80 - front_x, -1]) cylinder(d = m3, h = 5);
  }
}
if (part == "chassis") translate([0, 0, deck_t]) rotate([180, 0, 0]) chassis();
if (part == "caster_post") rotate([180, 0, 0]) caster_post();
if (part == "caster_ring") translate([0, 0, -ball_c + 4.5]) caster_ring();
if (part == "sensor_bar") sensor_bar();
if (part == "sonar_holder") sonar_holder();
"""


def scad(kind, part="chassis"):
    return SCAD % {"name": KITS[kind]["name"], "part": part}


# ---------------------------------------------------------------- wiring and code (the code uses exactly these pins)
MOTOR_WIRES = [
    ("Battery holder +", "L298N 12V", "Red"), ("Battery holder −", "L298N GND", "Black"),
    ("L298N GND", "Arduino GND", "Black"), ("L298N 5V", "Arduino 5V", "Red"),
    ("L298N OUT1 + OUT2", "Left motor (2 wires)", "Any"), ("L298N OUT3 + OUT4", "Right motor (2 wires)", "Any"),
    ("L298N ENA", "Arduino pin 5", "Orange"), ("L298N IN1", "Arduino pin 7", "Yellow"), ("L298N IN2", "Arduino pin 8", "Green"),
    ("L298N IN3", "Arduino pin 9", "Blue"), ("L298N IN4", "Arduino pin 10", "Purple"), ("L298N ENB", "Arduino pin 6", "Grey"),
]
WIRES = {
    "line": MOTOR_WIRES + [
        ("Left sensor OUT (D0)", "Arduino pin 2", "White"), ("Middle sensor OUT (D0)", "Arduino pin 3", "White"),
        ("Right sensor OUT (D0)", "Arduino pin 4", "White"), ("All 3 sensors VCC", "Arduino 5V", "Red"), ("All 3 sensors GND", "Arduino GND", "Black"),
    ],
    "obstacle": MOTOR_WIRES + [
        ("HC-SR04 VCC", "Arduino 5V", "Red"), ("HC-SR04 GND", "Arduino GND", "Black"),
        ("HC-SR04 TRIG", "Arduino pin 12", "Yellow"), ("HC-SR04 ECHO", "Arduino pin 11", "Green"),
    ],
}
MOTOR_CODE = r"""// L298N motor driver pins (see the wiring table)
const int ENA = 5, IN1 = 7, IN2 = 8;     // left motor
const int ENB = 6, IN3 = 9, IN4 = 10;    // right motor
const int TOP = 170;   // top speed (0-255). 170 keeps the TT motors near 6 V from a 9 V battery pack.

// speed -255..255 for each side: positive = forward. If a wheel turns backwards, swap that motor's 2 wires.
void drive(int left, int right) {
  digitalWrite(IN1, left >= 0 ? HIGH : LOW);  digitalWrite(IN2, left >= 0 ? LOW : HIGH);
  digitalWrite(IN3, right >= 0 ? HIGH : LOW); digitalWrite(IN4, right >= 0 ? LOW : HIGH);
  analogWrite(ENA, constrain(abs(left), 0, 255));
  analogWrite(ENB, constrain(abs(right), 0, 255));
}

void setupMotors() {
  pinMode(ENA, OUTPUT); pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT);
  pinMode(ENB, OUTPUT); pinMode(IN3, OUTPUT); pinMode(IN4, OUTPUT);
  drive(0, 0);
}
"""
CODE = {
    "line": "// Line-following robot (made by Pi AI). Board: Arduino Uno.\n" + MOTOR_CODE + r"""
// TCRT5000 sensors (digital out). Most read HIGH over black; if yours read the other way, change LINE to LOW.
const int LEFT = 2, MIDDLE = 3, RIGHT = 4;
const int LINE = HIGH;
const int SLOW = 60;      // the inside wheel's speed in a turn
const int SEARCH = 120;   // spin speed when the line is lost
int lastSide = 0;         // -1 = the line was last seen on the left, 1 = on the right

void setup() {
  setupMotors();
  pinMode(LEFT, INPUT); pinMode(MIDDLE, INPUT); pinMode(RIGHT, INPUT);
  Serial.begin(9600);
  delay(2000);            // 2 seconds to put it on the line
}

void loop() {
  bool l = digitalRead(LEFT) == LINE;
  bool m = digitalRead(MIDDLE) == LINE;
  bool r = digitalRead(RIGHT) == LINE;
  if (l && !r) {            // the line is to the left: turn left
    drive(SLOW, TOP); lastSide = -1;
  } else if (r && !l) {     // the line is to the right: turn right
    drive(TOP, SLOW); lastSide = 1;
  } else if (m || (l && r)) {   // centred (or a crossing): straight on
    drive(TOP, TOP);
  } else if (lastSide < 0) {    // lost it: spin back towards where it was last seen
    drive(-SEARCH, SEARCH);
  } else {
    drive(SEARCH, -SEARCH);
  }
}
""",
    "obstacle": "// Obstacle-avoiding robot (made by Pi AI). Board: Arduino Uno.\n" + MOTOR_CODE + r"""
// HC-SR04 ultrasonic sensor
const int TRIG = 12, ECHO = 11;
const int NEAR_CM = 20;   // turn away when something is closer than this

long distanceCm() {
  digitalWrite(TRIG, LOW); delayMicroseconds(2);
  digitalWrite(TRIG, HIGH); delayMicroseconds(10); digitalWrite(TRIG, LOW);
  long us = pulseIn(ECHO, HIGH, 30000);   // gives up after 30 ms (about 5 m)
  return us == 0 ? 999 : us / 58;         // sound: about 58 microseconds per cm there and back
}

void setup() {
  setupMotors();
  pinMode(TRIG, OUTPUT); pinMode(ECHO, INPUT);
  Serial.begin(9600);
  randomSeed(analogRead(A0));
  delay(2000);
}

void loop() {
  long cm = distanceCm();
  Serial.println(cm);
  if (cm < NEAR_CM) {
    drive(0, 0); delay(150);
    drive(-TOP, -TOP); delay(350);                        // back up a little
    if (random(2)) drive(-TOP, TOP); else drive(TOP, -TOP);   // turn left or right
    delay(300 + random(300));
  } else {
    drive(TOP, TOP);
  }
  delay(40);
}
""",
}


def steps(kind):
    k = KITS[kind]
    s = [
        ("Print the parts", "Print %s in PLA, 0.2 mm layers, 20%% infill. The chassis is 160 × 110 mm: print it upside down (the flat top on the bed), "
                            "no supports needed." %
         ", ".join(p for p, _ in k["printed"])),
        ("Motors", "Push 2 M3 × 30 screws through each TT motor's two holes and through the long slot in the tab under the chassis, with the shaft "
                   "pointing outwards. Tighten the nuts on the inside. The motor's outer face lines up with the chassis side. Push a wheel onto each shaft."),
        ("Ball caster", "Put the steel ball into the caster post, screw the ring on under it (3 M3 × 10, they cut their own thread), then screw the post "
                        "under the back of the chassis with 3 M3 × 10 and nuts on top. The ball should spin freely."),
        ("Battery", "Zip-tie the 6 × AA holder under the chassis between the motors (the 4 slots), switch facing down where you can reach it. "
                    "Push its wires up through the big middle hole."),
        ("Boards", "Screw 4 spacers on top of the chassis at the back for the Arduino (its USB jack facing backwards) and 4 at the front for the L298N, "
                   "then screw both boards onto them. Push the motor wires up through the two holes near the motors."),
    ]
    if kind == "line":
        s.append(("Line sensors", "Screw the sensor holder under the front of the chassis (2 M3 × 10). Screw a TCRT5000 to each of its 3 slots, eye pointing down, "
                                  "and slide each one until its eye is 3–8 mm above the floor (a stack of 3 coins is about right). Wires go up through the front hole."))
    else:
        s.append(("Distance sensor", "Screw the HC-SR04 holder on top of the front of the chassis (2 M3 × 10) and push the sensor's two eyes through its holes, pins up."))
    s += [
        ("Wiring", "Connect every wire in the wiring table. Do it with the battery switch OFF. Take the jumper off the L298N's ENA and ENB pins "
                   "(the Arduino controls the speed there) but leave its 5 V jumper on: that's what powers the Arduino."),
        ("Upload the code", "Open robot.ino in the Arduino app, pick Board: Arduino Uno and the right port, and press Upload (USB only, battery OFF, wheels off the floor)."),
    ]
    if kind == "line":
        s += [("Set the sensors", "Hold the robot over white, then black tape. Turn each sensor's little blue screw until its light changes between the two. "
                                  "If it turns the wrong way at a curve, change LINE to LOW in the code."),
              ("Test it", "Make a loop of black tape on white board (curves wider than 15 cm), put the robot on it, switch on, and it starts after 2 seconds. "
                          "Too wobbly? Lower TOP. Misses curves? Lower SLOW or TOP.")]
    else:
        s += [("Test it", "Switch on, and it starts after 2 seconds. Walk your hand towards it: it should back up and turn before 20 cm. "
                          "Change NEAR_CM to make it turn earlier or later. If it backs up the wrong way, swap that motor's 2 wires.")]
    return s


# ---------------------------------------------------------------- making the files
def build(kind, compile_sketch=None):
    """Everything for this kit: {"files": {name: bytes}, "report": {...}, "md": the instructions}. Raises ValueError if a part won't build."""
    k = KITS[kind]
    files, rep = {}, {"kind": kind, "name": k["name"], "parts3d": []}
    for p, about in k["printed"]:
        stl, r = threed.build(scad(kind, p), expect=[])
        if not r["watertight"] or r["warnings"]:
            raise ValueError("the %s didn't pass its checks: %s" % (p, "; ".join(r["warnings"]) or "open edges"))
        files["%s.stl" % p] = stl
        rep["parts3d"].append({"part": p, "about": about, "size": [round(x, 1) for x in r["size"]], "triangles": r["triangles"]})
    files["robot.scad"] = scad(kind, "chassis").encode()
    code = CODE[kind]
    files["robot/robot.ino"] = code.encode()
    rep["compiled"] = None
    if compile_sketch:
        try:
            c = compile_sketch(code, "uno")
            rep["compiled"] = {"ok": c.get("ok"), "flash": c.get("flash"), "flash_max": c.get("flash_max"),
                               "errors": [e.get("message") for e in c.get("errors") or []][:3]}
        except Exception as e:                                  # (no compiler on this Pi: the kit still works, it just says so)
            rep["compiled"] = {"ok": None, "why": str(e)[:160]}
    rep["price"] = round(sum(q * p for _, q, _, p, _ in k["parts"]), 2)
    md = instructions_md(kind, rep)
    rep["md"] = md
    return files, rep


def instructions_md(kind, rep):
    k = KITS[kind]
    out = ["# %s: build instructions" % k["name"], "", k["what"], "",
           "Designed by Pi AI with real part sizes. Every printed part was built and measured, and the code uses exactly the pins in the wiring table.", "",
           "## What you need", "", "| Part | How many | What it's for | About |", "|---|---|---|---|"]
    out += ["| %s | %d | %s | $%.2f each |" % (n, q, f or "-", p) for n, q, f, p, _ in k["parts"]]
    out += ["", "About **$%.0f** in total for the bought parts (prices change: check before you buy)." % rep["price"], "",
            "## Printed parts", "", "| File | What it is | Size (mm) |", "|---|---|---|"]
    out += ["| %s.stl | %s | %s |" % (p["part"], p["about"], " × ".join("%g" % x for x in p["size"])) for p in rep["parts3d"]]
    out += ["", "## Key sizes", "",
            "- Chassis deck: 160 × 110 mm, 4 mm thick. Its underside is 44.25 mm above the floor (half a 66 mm wheel + half a 22.5 mm motor).",
            "- Drive axle: 10 mm in front of the middle. Ball caster: 60 mm behind the middle, so the robot doesn't tip.",
            "- Arduino holes: 4 × M3 at the back. L298N holes: 4 × M3, 37 mm apart, at the front. Front holder holes: 2 × M3, 40 mm apart."]
    if kind == "line":
        out.append("- Line sensors: 20 mm apart, so a 19 mm tape is seen by the middle one, and by a side one as soon as the robot drifts.")
    out += ["", "## Wiring", "", "| From | To | Wire colour |", "|---|---|---|"]
    out += ["| %s | %s | %s |" % w for w in WIRES[kind]]
    out += ["", "## Steps", ""]
    out += ["%d. **%s.** %s" % (i, t, d) for i, (t, d) in enumerate(steps(kind), 1)]
    c = rep.get("compiled")
    out += ["", "## The code", "", "In robot/robot.ino. " + (
        "✅ It compiled for an Arduino Uno: %s of %s bytes." % ("{:,}".format(c["flash"]), "{:,}".format(c["flash_max"])) if c and c.get("ok") and c.get("flash") else
        "⚠️ It didn't compile: %s" % "; ".join(c["errors"]) if c and c.get("ok") is False else
        "It wasn't compiled on this Pi (no Arduino compiler), so check it in the Arduino app.")]
    out += ["", "## Safety", "", "- Switch the battery off before changing any wires.",
            "- The L298N's chip gets hot when the motors work hard: don't touch it while it's running."]
    return "\n".join(out)


def spreadsheet(kind, rep, file_names):
    """An Excel file with 5 tabs: Parts, Printed parts, Wiring, Steps, Files (opens in Google Sheets too)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    k = KITS[kind]
    wb = Workbook()
    head = Font(bold=True, color="FFFFFF")
    fill = PatternFill("solid", fgColor="2F5597")

    def sheet(ws, title, rows, widths):
        ws.title = title
        for r in rows:
            ws.append(list(r))
        for c in ws[1]:
            c.font, c.fill = head, fill
        for i, w in enumerate(widths):
            ws.column_dimensions["ABCDEFG"[i]].width = w
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"

    ws = wb.active
    sheet(ws, "Parts", [("Part", "How many", "What it's for", "Price each ($, about)", "Cost ($)", "Notes")] +
          [(n, q, f, p, None, note) for n, q, f, p, note in k["parts"]], [46, 10, 44, 12, 10, 34])
    for i in range(2, len(k["parts"]) + 2):
        ws["E%d" % i] = "=B%d*D%d" % (i, i)                      # (real formulas: change a price and the total follows)
    t = len(k["parts"]) + 2
    ws["D%d" % t], ws["E%d" % t] = "Total", "=SUM(E2:E%d)" % (t - 1)
    ws["D%d" % t].font = ws["E%d" % t].font = Font(bold=True)
    sheet(wb.create_sheet(), "Printed parts", [("File", "What it is", "Size (mm)", "Print settings")] +
          [("%s.stl" % p["part"], p["about"], " × ".join("%g" % x for x in p["size"]), "PLA, 0.2 mm layers, 20% infill, no supports") for p in rep["parts3d"]],
          [20, 60, 22, 40])
    sheet(wb.create_sheet(), "Wiring", [("From", "To", "Wire colour")] + WIRES[kind], [30, 30, 14])
    sheet(wb.create_sheet(), "Steps", [("Step", "What to do", "Details", "Done?")] +
          [(i, t, d, "☐") for i, (t, d) in enumerate(steps(kind), 1)], [6, 22, 90, 8])
    about = {"robot.scad": "The 3D model: every part, with every size as a number you can change (open it in OpenSCAD)",
             "robot/robot.ino": "The Arduino code (open it in the Arduino app)", "instructions.docx": "These instructions as a Word document",
             "parts and steps.xlsx": "This spreadsheet"}
    about.update({"%s.stl" % p: a for p, a in k["printed"]})
    sheet(wb.create_sheet(), "Files", [("File", "What it is")] + [(f, about.get(f, "")) for f in file_names], [26, 90])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def zip_of(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
    return buf.getvalue()


def chat_text(kind, rep, asked_google=False):
    k = KITS[kind]
    c = rep.get("compiled")
    lines = ["🤖 **%s: the whole kit, designed by Pi AI**" % k["name"], "", k["what"], "",
             "**In the ZIP:** the build instructions (Word), a spreadsheet of the parts, printed parts, wiring, steps and files, "
             "%d 3D-printable parts (STL) plus the 3D model to change (OpenSCAD), and the Arduino code." % len(rep["parts3d"]), ""]
    lines += ["**Printed parts:** " + ", ".join("%s (%s mm)" % (p["part"].replace("_", " "), " × ".join("%g" % x for x in p["size"])) for p in rep["parts3d"]) + ".", "",
              "**Key sizes:** a 160 × 110 mm deck, 44 mm off the floor, two 66 mm wheels 10 mm in front of the middle, and a ball caster 60 mm behind it.",
              "**Bought parts:** %d kinds, about $%.0f in total (Arduino Uno, L298N, 2 TT motors with wheels, %s, a 6 × AA battery holder, screws)." % (
                  len(k["parts"]), rep["price"], "3 TCRT5000 line sensors" if kind == "line" else "an HC-SR04 distance sensor"), "",
              "**Checked:** every part was built by OpenSCAD and measured (closed surface, fits a 220 mm print bed)" +
              (", and the code compiled for an Arduino Uno (%s bytes)." % "{:,}".format(c["flash"]) if c and c.get("ok") else
               ". The code wasn't compiled here, so check it in the Arduino app." if not c or c.get("ok") is None else
               ". ⚠️ The code didn't compile: %s" % "; ".join(c.get("errors") or [])), ""]
    if asked_google:
        lines += ["📊 **About the Google Sheet:** I don't send anything to Google, so I made an **Excel spreadsheet** instead. To use it in "
                  "Google Sheets: open Google Sheets, then **File → Import → Upload** and pick *parts and steps.xlsx*.", ""]
    lines.append("Want the other kind? Ask for %s." % ("an obstacle-avoiding robot" if kind == "line" else "a line-following robot"))
    return "\n".join(lines)
