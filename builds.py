"""🤖 Remembers your projects (feature 332), only if you turn it on.

When you say what you're building ("I'm building a line-following robot with an Arduino Nano, an L298N and two IR
sensors"), Pi AI saves it to My builds: a name and the parts it recognises. Later robotics questions get those builds
as context, so "why won't my motors turn?" is answered for YOUR robot. Off by default; you can see, edit and delete
every build on the Memory page.
"""
import re

PARTS = [
    (r"arduino\s+uno|\buno\b", "Arduino Uno"), (r"arduino\s+nano|\bnano\b", "Arduino Nano"), (r"arduino\s+mega|\bmega\b", "Arduino Mega"),
    (r"\besp32(?:-s3|-c3)?\b", "ESP32"), (r"\besp8266\b", "ESP8266"), (r"raspberry\s+pi\s*5|\bpi\s*5\b", "Raspberry Pi 5"),
    (r"raspberry\s+pi\s*4|\bpi\s*4\b", "Raspberry Pi 4"), (r"pi\s+zero", "Raspberry Pi Zero"), (r"\bpico\b", "Raspberry Pi Pico"),
    (r"\bl298n?\b", "L298N motor driver"), (r"\btb6612\w*", "TB6612 motor driver"), (r"\bdrv8833\b", "DRV8833 motor driver"),
    (r"\bhc-?sr04\b|ultrasonic\s+sensor", "HC-SR04 ultrasonic sensor"), (r"\bir\s+sensors?\b|infrared\s+sensors?", "IR sensors"),
    (r"line\s+sensors?|tcrt5000", "line sensors"), (r"\bsg90\b|micro\s+servos?", "SG90 micro servo"), (r"\bservos?\b", "servo"),
    (r"stepper|28byj|nema\s*17", "stepper motor"), (r"\bdc\s+motors?|gear\s*motors?|tt\s+motors?", "DC motors"),
    (r"\bmpu-?6050\b|gyro|accelerometer", "MPU6050 gyro"), (r"\boled\b|ssd1306", "OLED display"), (r"\blcd\b", "LCD display"),
    (r"\b18650\b", "18650 batteries"), (r"\blipo\b", "LiPo battery"), (r"9\s*v\s+batter", "9 V battery"), (r"\baa\s+batter", "AA batteries"),
    (r"\bcamera\b", "camera"), (r"\bpir\b|motion\s+sensor", "PIR motion sensor"), (r"\bdht(?:11|22)\b", "DHT temperature sensor"),
    (r"\bneopixel|ws2812", "NeoPixel LEDs"), (r"\bbuzzer\b", "buzzer"), (r"\brelay\b", "relay"), (r"\bbluetooth|hc-?05\b", "Bluetooth module"),
]
SAYS = re.compile(r"\b(?:i(?:'m| am)\s+(?:building|making|working\s+on|designing)|i\s+(?:built|made|am\s+trying\s+to\s+build)|my\s+(?:robot|project|build)\s+(?:is|has|uses))\s+"
                  r"(.{3,160})", re.I)
ROBOTICS = re.compile(r"\b(?:robot|motor|servo|sensor|arduino|esp32|raspberry|pi\b|wiring|circuit|battery|wheel|driver|code|sketch|build|chassis|led|my\s+(?:robot|project|build))\w*", re.I)


def parts_in(text):
    found = []
    low = text.lower()
    for pat, name in PARTS:
        if re.search(pat, low) and name not in found and not (name == "servo" and "SG90 micro servo" in found):
            found.append(name)
    return found


def notice(text):
    """{"name", "parts", "said"} if the message says what you're building, else None."""
    m = SAYS.search(text)
    if not m:
        return None
    rest = m.group(1).strip()
    own = re.match(r"my\s+(robot|project|build)\b", m.group(0), re.I)
    if own:                                             # "my robot uses a Pi 5": the build is "My robot"
        rest = "my " + own.group(1).lower()
    name = re.split(r"\s+(?:with|using|that|which|for|and\s+it|but)\b|[,.;!?]", rest, 1)[0].strip()
    name = re.sub(r"^(?:a|an|the|my)\s+", "", name, flags=re.I)[:60]
    parts = parts_in(text)
    if len(name) < 3 or (not parts and not re.search(r"robot|car|arm|drone|rover|tracker|station|alarm|machine|bot|light|sensor|game|clock", name, re.I)):
        return None
    return {"name": name[:1].upper() + name[1:], "parts": parts, "said": " ".join(text.split())[:240]}


def merge(builds, new):
    """Adds the build, or adds parts to the one with the same name."""
    for b in builds:
        if b["name"].lower() == new["name"].lower():
            b["parts"] = b["parts"] + [p for p in new["parts"] if p not in b["parts"]]
            b["said"] = new["said"]
            return b, False
    builds.append(new)
    return new, True


def note(builds, q):
    """What the AI is told, for a robotics question."""
    if not builds or not ROBOTICS.search(q):
        return ""
    return ("\nThe student's own builds (they asked you to remember these; use them if the question is about one, and name the "
            "parts they really have):\n" + "\n".join("- %s: %s" % (b["name"], ", ".join(b["parts"]) or "parts not known") for b in builds[-5:]))
