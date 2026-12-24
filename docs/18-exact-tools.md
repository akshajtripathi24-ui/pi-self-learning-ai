# 🧮 Exact tools: answers Python works out

For these, Python works out the answer exactly, so it's never a guess. Most are then written up by the AI and checked against Python's answer. A few are shown exactly as Python made them, because rewording them could change them: dice, coins, random numbers, passwords, colour codes and balanced equations.

| Ask | You get |
|---|---|
| "Roll two dice", "flip a coin", "pick a number between 1 and 100" | A fair result (Python's `secrets` module) |
| "Generate a password with 20 characters" | A strong random password (with a reminder that it's saved in the chat) |
| "Convert #ff8800 to RGB", "rgb(255, 136, 0) to hex" | The colour in the other format |
| "What resistor is brown black red gold?" | 1 kΩ ±5% |
| "Colour code for a 330 ohm resistor" | Orange, orange, brown, gold |
| "What current flows through a 220 ohm resistor at 5V?" | Ohm's law: 22.73 mA |
| "What resistor do I need for a blue LED on 5V?" | The sum, rounded up to the next standard value |
| "How long will a 2000mAh battery last at 250mA?" | 8 hours, and about 6.4 hours in real life |
| "Area of a circle with radius 5 cm", "volume of a sphere with radius 3" | Areas and volumes of circles, rectangles, triangles, spheres, cubes and cylinders |
| "Probability of rolling a 7 with two dice", "exactly 3 heads in 5 flips" | An exact fraction (1/6) and the percentage |
| "Balance C3H8 + O2 -> CO2 + H2O" | C3H8 + 5O2 → 3CO2 + 4H2O, with the atoms counted on both sides |
| 'How many words are in "…"?' | The word count and the reading time |

These are on top of the older ones: math of every kind, letters and spelling, dates and days of the week, time zones, units, Roman numerals, binary and hex, rounding, lists (average, median…), money and change, and the checked fact tables (elements, capitals, planets, constants, myths).

## More exact tools (added in build log #120)
| Ask | What Python does |
|---|---|
| "solve this sudoku: 530070000 600195000 …" (81 digits, 0 or . for blanks) | Solves it, explains the first deductions, and checks every row, column and box. Spots puzzles that break the rules |
| "kinetic energy of a 2 kg ball at 3 m/s", "force to accelerate 1200 kg at 3 m/s²", "average speed for 150 km in 2 hours" | Physics formulas with the units shown at every step (KE, PE, weight, force, acceleration, work, power, density, pressure, speed, distance, time) |
| "graph y = x^2 - 4 from -5 to 5" | Draws the graph exactly (only numbers, x and a few safe functions are allowed) |
| "is n^2 + n + 41 always prime?" | Tries n = 0 to 2,000 and gives the first counterexample (n = 40), or says it held but that's not a proof |
| "round 0.004567 to 2 significant figures", "how many sig figs in 0.00450" | Exact, with the rules |
| "what pulse for 90 degrees on a servo", "SG90 servo 45 degrees" | Pulse width or angle, and the Arduino line |
| "which pins on arduino uno are pwm", "esp32 gpio 34", "raspberry pi gpio 18 pin number" | Pin-outs for the Uno, ESP32 and Pi, with warnings (3.3 V only, input-only pins, flash pins) |
| "test regex \d{3}-\d{4} on call 555-1234" | Runs it in its own process with a 2-second limit, so a runaway pattern can't freeze the Pi |
| "is this valid json: {…}" | Says exactly where it's broken and why (single quotes, trailing commas, unquoted names), or tidies it |
| "cite the Wikipedia article on honey bee in MLA" (or APA) | A citation with today's access date |
| "make a timeline: Apollo 11 1969, Sputnik 1957, …" | Sorted by year, with the gaps between |
