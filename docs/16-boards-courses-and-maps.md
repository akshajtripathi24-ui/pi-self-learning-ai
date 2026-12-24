# 16. Circuit boards, new Math AI courses, maps, money and space

These features were added in build log #130.

## 🟩 Circuit boards: everything you get now
Ask for a board in one sentence ("a PCB with 3 green LEDs and buttons, powered by 5 V", "an Arduino Uno shield with 2 LEDs and a buzzer"). Besides the production ZIP (Gerbers, drill files, BOM, pick-and-place) you get:

| | What it is |
| --- | --- |
| 📐 **Schematic** | A KiCad schematic file (`.kicad_sch`) and a picture of it, drawn by KiCad. Pins with the same label are connected; unused pins have a ✕. |
| 🧪 **Breadboard guide** | Try the circuit on a breadboard first. Each column is one connection (power in red and black), and each part is a row with a dot where each leg goes. |
| 🧊 **3D view + STEP** | Turn the finished board in the browser, and a STEP file for CAD programs (like Fusion or FreeCAD) to design a case around it. |
| 🛒 **Parts to buy** | Real manufacturer part numbers, with links. Only ones checked by hand are listed; for the rest it says "choose one", with a search link. |
| ✅ **Footprint check** | Each part's footprint must have the same number of pads as the part has pins, and the same package (like 0805 or TO-220). |
| 💵 **Cost estimate** | Boards, parts and shipping for 5 boards, as a range. It's an estimate, not a quote. |

### ✏️ Change it by asking
Right after a board, say:
- "add another LED", "add 2 more LEDs" or "remove the buzzer"
- "make them blue" (the resistors are recalculated for the new colour)
- "use 9 V"
- "make it smaller" (parts closer together) or "more space" (easier to solder)

It makes **v2, v3…** and lists exactly what changed. It can't move single parts yet; it says so.

### 🧭 Not sure what to ask?
"make me a PCB" shows a few questions (what it's for, how many LEDs, colour, power, buttons). **▶ Make it** writes the full request for you.

### 🛡️ Arduino Uno shields
"an Arduino Uno shield with 3 LEDs and 2 buttons" makes a board the Uno's shape (68.6 × 53.3 mm) that plugs straight onto an Uno. The headers and mounting holes come from KiCad's own Uno R3 footprint, and the parts stay away from the Uno's USB and power sockets underneath. Raspberry Pi HATs aren't done yet.

## 🧮 Math AI courses 4, 5 and 6
| Course | Practises | Example |
| --- | --- | --- |
| 4 | Fractions, negative numbers, powers, order of operations | `1/4+2/4` → 3/4, `-3*(-4)` → 12, `2^5` → 32, `2+3*4` → 14 |
| 5 | Two equations at once, inequalities, trig of special angles | `x+y=5, x-y=1` → 3,2 · `2x+3<11` → x<4 · `sin 30` → 1/2 |
| 6 | Word problems into equations | "three times a number minus 4 is 20" → 3x−4=20 |

Like courses 1–3, each writes its own quizzes, a checker (Python) marks every answer, and it learns from the right ones. Courses 5 and 6 have a bigger brain (96 wide, 3 layers, still plain numpy). New courses start knowing nothing. Course 6 is the slowest (long word questions): expect days of practice on a Pi. Pick a course on the Math page, or leave it on Auto (the first one it hasn't mastered).

## 💱 Money, 🚀 space and 🗺️ maps
- **"convert 20 dollars to euros", "$15 to pounds", "100 yen in US dollars":** the European Central Bank's daily rate (via the free Frankfurter service), always with its date, and a reminder that banks add fees. If it can't get a rate, it says so instead of guessing.
- **"show me the NASA picture of the day":** NASA's Astronomy Picture of the Day, with its explanation and credit.
- **"who is in space right now":** everyone in space, by spacecraft.
- **"show me the Eiffel Tower on a map", "map of Tokyo":** the place is found with OpenStreetMap (no Google), and Python draws the map with a pin, the credit OpenStreetMap asks for, and a link to zoom in.

## 💭 Thinking between agent steps
In `/agent` plans, after each step it writes one short thought about what the result means for the next step. You see it in the checklist, and the next step reads it.
