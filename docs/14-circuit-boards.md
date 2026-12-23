# 🟩 Circuit boards (PCBs)

Ask for a circuit board in the chat, and Pi AI designs it with **KiCad** (the free PCB program engineers use), checks it, and gives you the files a PCB factory needs.

```
Make a PCB with 4 blue LEDs and buttons, powered by 9V
```

![A board Pi AI made: 6 red LEDs, each with its own resistor and button](images/first-pcb.jpg)

*A board it made from "pcb with 6 red leds and buttons". Red traces are on top, blue ones underneath, and the white dots are vias (small holes joining the two layers).*

## What you get
- **The board, drawn from its factory files.** The card shows the top and the bottom (seen from underneath) drawn straight from the Gerber and drill files, so you see exactly what the factory will make: green solder mask, gold pads, white labels and the drilled holes.
- **A ready-for-production checklist.** It only says ✅ ready when every item passes:
  1. KiCad's design rules check has 0 errors
  2. every pin is connected
  3. every part is a real footprint from KiCad's library
  4. traces and gaps are at least 0.15 mm and holes at least 0.3 mm (the factory's limits)
  5. mounting holes are in place
  6. labels are readable
  7. it fits in 100 × 100 mm, the cheapest size at many PCB makers
- **Production ZIP** with everything a factory needs:

| File | What it is |
|---|---|
| `gerbers/` | Copper, solder mask, paste, silkscreen and outline for both sides (Gerber), plus drill files (Excellon). This is what you upload. |
| `README.txt` | The board settings to pick when you order: 2 layers, FR-4, 1.6 mm, 1 oz copper, green mask, white silkscreen, HASL lead-free. |
| `…-BOM.csv` | The parts list. |
| `…-pick-and-place.csv` | Where each part goes, if the factory solders them for you. |
| `…-assembly.pdf` | A drawing showing where to solder each part. |
| `…-connections.pdf` | Every connection on the board, pin by pin, to check against your circuit. |
| `…-top.svg`, `…-bottom.svg` | The factory files drawn as pictures. |
| `….kicad_pcb` | The board itself, to open and change in KiCad. |
| `drc-report.txt` | KiCad's full design rules check. |

![The same board drawn from its Gerber files: the top, and the bottom seen from underneath](images/pcb-factory-view.jpg)

## How it designs a board, step by step
1. **The circuit, worked out by Python, not guessed by the AI.** For an LED, the resistor is (supply voltage − LED voltage) ÷ current, rounded **up** to the next standard (E12) value so the LED gets a little less current, never more. It says the sum in the answer.
2. **Real parts** from KiCad's own footprint library (0805 resistors and LEDs, 6 mm buttons, 2.54 mm pin headers, M3 mounting holes).
3. **Placement:** connectors on the left edge, each LED next to its resistor and button, mounting holes in the corners. Each part's courtyard (the space it needs around it) is kept clear.
4. **Routing:** a router written for this project (A* on a 0.25 mm grid) draws the traces on two layers, keeping at least **0.2 mm** between different connections and adding a via when it has to cross. Power traces are made wider using the **IPC-2221** formula for the current they carry. If some connection doesn't fit, it rips everything up and tries again in a different order (up to 12 times).
5. **KiCad's design rules check (DRC)** checks the finished board: gaps, widths, holes, edges, overlapping parts, and that every pin is connected. The card only says ✅ if there are **0 errors and 0 unconnected pins**.

## What it can make today
| Ask for | It makes |
|---|---|
| "a PCB with 4 blue LEDs and buttons on 9V" | 1 to 8 LEDs (any colour, 3.3 to 24 V), each with its resistor and an optional button |
| "a PCB with a blinking red LED" | A 555 timer blinker, with the blink rate worked out |
| "a 3.3V regulator PCB from 9V", "5V power supply PCB from 12V" | A power board (AMS1117 or 7805), with the heat worked out |
| "an Arduino Nano PCB with 3 LEDs, 2 buttons and a buzzer" | A Nano board, plus starter Arduino code for it |
| "a motor driver PCB for a 12V motor, 2A" | A TIP120 motor switch with a flyback diode, with traces sized for the current |
| "a 6-pin breakout board" | 2 to 10 pins with a smoothing capacitor |
| A parts list and its connections (below) | **Any board** you design, from these parts: resistor, LED, capacitor, electrolytic capacitor, button, pin header, JST, screw terminal, diode, 2N3904, TIP120, NE555, AMS1117, 7805, Arduino Nano, buzzer, potentiometer |

```
PCB
Parts: J1 header 2, R1 resistor 330, D1 led red
Connect: VCC = J1.1, R1.1; LED = R1.2, D1.A; GND = D1.K, J1.2
```
Pins can be numbers (`U1.8`) or names (`U1.VCC`, `D1.K`). Every part and pin is checked before anything is built, and a mistake gets a clear message listing the part's real pins.

When a board has lots of ground connections, the bottom becomes a **ground plane**: a sheet of copper joined to every ground pin, like on real boards.

It refuses boards for **mains (wall) power**, because those can cause shocks and fires. Boards with fast signals, radio or more than 2 layers are beyond it, and it says so.

## Set it up on the Pi
KiCad is big (about 1 GB with its parts libraries):
```bash
sudo apt install -y kicad kicad-footprints
```
```bash
sudo systemctl restart selflearning
```

## Honest limits
- It checks the board's **layout** (the DRC), not whether your idea for a circuit is right. Have someone who knows electronics look at a board before you pay to have it made.
- There's no drawn schematic yet (KiCad 7 can't make one from Python). The connections PDF lists every connection instead.
- It doesn't pick exact part numbers from a shop yet, so the BOM gives the value and size (like "330 Ω, 0805"). Any part with that value and size fits.
- Tested on 13 boards on the test computer: all 13 passed every checklist item. Most take 1 to 2 seconds; a big Arduino Nano board takes about a minute (longer on a Pi).
