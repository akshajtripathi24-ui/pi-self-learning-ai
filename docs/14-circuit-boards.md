# 🟩 Circuit boards (PCBs)

Ask for a circuit board in the chat, and Pi AI designs it with **KiCad** (the free PCB program engineers use), checks it, and gives you the files a PCB factory needs.

```
Make a PCB with 4 blue LEDs and buttons, powered by 9V
```

![A board Pi AI made: 6 red LEDs, each with its own resistor and button](images/first-pcb.jpg)

*A board it made from "pcb with 6 red leds and buttons". Red traces are on top, blue ones underneath, and the white dots are vias (small holes joining the two layers).*

## What you get
- **A picture** of the board in the chat.
- **Production ZIP:** Gerber files for both copper layers, solder mask, paste and silkscreen, the board outline, and the drill files. These are what you upload to a PCB maker.
- **Parts list (BOM)** as a spreadsheet, and a **pick-and-place** file (where each part goes, if the factory solders them for you).
- **The KiCad file** (`.kicad_pcb`), so you can open it in KiCad and change anything.

## How it designs a board, step by step
1. **The circuit, worked out by Python, not guessed by the AI.** For an LED, the resistor is (supply voltage − LED voltage) ÷ current, rounded **up** to the next standard (E12) value so the LED gets a little less current, never more. It says the sum in the answer.
2. **Real parts** from KiCad's own footprint library (0805 resistors and LEDs, 6 mm buttons, 2.54 mm pin headers, M3 mounting holes).
3. **Placement:** connectors on the left edge, each LED next to its resistor and button, mounting holes in the corners. Each part's courtyard (the space it needs around it) is kept clear.
4. **Routing:** a router written for this project (A* on a 0.25 mm grid) draws the traces on two layers, keeping at least **0.2 mm** between different connections and adding a via when it has to cross. Power traces are made wider using the **IPC-2221** formula for the current they carry. If some connection doesn't fit, it rips everything up and tries again in a different order (up to 12 times).
5. **KiCad's design rules check (DRC)** checks the finished board: gaps, widths, holes, edges, overlapping parts, and that every pin is connected. The card only says ✅ if there are **0 errors and 0 unconnected pins**.

## What it can make today
- **LED boards:** 1 to 8 LEDs (red, orange, yellow, green, blue or white), 3.3 V to 24 V, each with its own resistor, and optionally a button for each LED.
- **Breakout boards:** 2 to 10 pins, with a 100 nF capacitor across the power pins.

Anything else (a microcontroller, a motor driver, a power supply) gets an honest "not yet". It refuses boards for **mains (wall) power**, because those can cause shocks and fires.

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
- Tested on 7 boards on the test computer: all 7 passed KiCad's check with 0 errors, and each took about 1 to 8 seconds.
