"""🔧 Checking and compiling Arduino sketches on the Pi (features 262 and 587).

It uses the same compiler the Arduino IDE uses for AVR boards (avr-gcc) and the Arduino core from Debian's
arduino-core-avr package, so nothing has to be downloaded from Arduino's website:

    sudo apt install gcc-avr avr-libc arduino-core-avr

A sketch (.ino) is turned into C++ the way the Arduino IDE does it (add #include <Arduino.h> and declare the functions
first), compiled, linked with the Arduino core, and turned into a .hex file you can upload. Errors point at the line in
YOUR sketch, and you get how much of the board's memory it uses.
"""
import glob
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

HW = os.environ.get("ARDUINO_HW", "/usr/share/arduino/hardware/arduino/avr")
BOARDS = {   # name: (chip, clock, board define, variant folder, flash bytes for your sketch, RAM bytes)
    "uno": ("atmega328p", 16000000, "ARDUINO_AVR_UNO", "standard", 32256, 2048),
    "nano": ("atmega328p", 16000000, "ARDUINO_AVR_NANO", "eightanaloginputs", 30720, 2048),
    "mega": ("atmega2560", 16000000, "ARDUINO_AVR_MEGA2560", "mega", 253952, 8192),
}
NAMES = {"uno": "Arduino Uno", "nano": "Arduino Nano", "mega": "Arduino Mega 2560"}
# more libraries (like Servo) go where the Arduino IDE keeps them: ~/Arduino/libraries/<Name>
LIBDIRS = [d for d in os.environ.get("ARDUINO_LIBS", os.path.expanduser("~/Arduino/libraries")).split(":") if d]
CACHE = os.path.join(tempfile.gettempdir(), "piai-arduino-core")


def available():
    return bool(shutil.which("avr-gcc") and shutil.which("avr-g++") and os.path.isdir(os.path.join(HW, "cores", "arduino")))


def _flags(board):
    chip, clock, define, _, _, _ = BOARDS[board]
    return ["-mmcu=" + chip, "-DF_CPU=%dL" % clock, "-DARDUINO=10806", "-D" + define, "-DARDUINO_ARCH_AVR", "-Os", "-w",
            "-ffunction-sections", "-fdata-sections", "-flto"]


def _includes(board, libs=()):
    inc = ["-I" + os.path.join(HW, "cores", "arduino"), "-I" + os.path.join(HW, "variants", BOARDS[board][3])]
    for lib in libs:
        inc.append("-I" + lib)
    return inc


def _run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=180)
    return p.returncode, (p.stdout + p.stderr)


def _core(board):
    """The Arduino core (digitalWrite, Serial, millis...) compiled once per board and kept."""
    out = os.path.join(CACHE, board, "core.a")
    if os.path.exists(out):
        return out
    d = os.path.dirname(out)
    os.makedirs(d, exist_ok=True)
    objs = []
    src = os.path.join(HW, "cores", "arduino")
    for f in sorted(glob.glob(os.path.join(src, "*.c")) + glob.glob(os.path.join(src, "*.cpp")) + glob.glob(os.path.join(src, "*.S"))):
        o = os.path.join(d, os.path.basename(f) + ".o")
        cc = "avr-gcc" if not f.endswith(".cpp") else "avr-g++"
        extra = ["-std=gnu++11", "-fno-exceptions", "-fno-threadsafe-statics"] if f.endswith(".cpp") else ["-std=gnu11"] if f.endswith(".c") else ["-x", "assembler-with-cpp"]
        code, msg = _run([cc, "-c"] + _flags(board) + extra + _includes(board) + [f, "-o", o])
        if code:
            raise RuntimeError("the Arduino core didn't compile: " + msg[-400:])
        objs.append(o)
    code, msg = _run(["avr-gcc-ar", "rcs", out] + objs)
    if code:
        raise RuntimeError(msg[-300:])
    return out


def _libraries(sketch):
    """Built-in libraries the sketch includes (Wire, SPI, EEPROM, SoftwareSerial...), and the ones that aren't installed."""
    found, missing = [], []
    for name in re.findall(r'^\s*#\s*include\s*[<"]([\w./]+)\.h[>"]', sketch, re.M):
        base = name.split("/")[0]
        if os.path.exists(os.path.join(HW, "cores", "arduino", base + ".h")) or base in ("avr", "util", "Arduino", "stdlib", "string", "math"):
            continue
        for root in [os.path.join(HW, "libraries")] + LIBDIRS:
            d = os.path.join(root, base)
            if os.path.isdir(os.path.join(d, "src")):
                found.append(os.path.join(d, "src"))
                break
            if os.path.exists(os.path.join(d, base + ".h")):          # (older libraries keep their files at the top)
                found.append(d)
                break
        else:
            missing.append(base)
    return sorted(set(found)), sorted(set(missing))


PROTO = re.compile(r"^[ \t]*((?:unsigned\s+|signed\s+|static\s+|const\s+|inline\s+)*[A-Za-z_][\w:<>]*[\s*&]+[A-Za-z_]\w*\s*\([^;{}()]*\))\s*\{", re.M)


def to_cpp(sketch):
    """What the Arduino IDE does before compiling: add #include <Arduino.h> and declare every function at the top, so you can
    call a function written further down. "#line" keeps error messages pointing at the line in YOUR sketch."""
    protos = []
    for m in PROTO.finditer(sketch):
        sig = " ".join(m.group(1).split())
        if re.match(r"(?:if|for|while|switch|else|return)\b", sig) or sig.split("(")[0].split()[-1] in ("setup", "loop"):
            continue
        protos.append(sig + ";")
    first = re.search(r"^(?![ \t]*(?:#|//|/\*|\*|$)).", sketch, re.M)       # put declarations after the #includes
    cut = sketch[:first.start()].count("\n") if first else 0
    lines = sketch.split("\n")
    head = "\n".join(lines[:cut])
    return '#include <Arduino.h>\n#line 1 "sketch.ino"\n%s\n%s\n#line %d "sketch.ino"\n%s\n' % (head, "\n".join(protos), cut + 1, "\n".join(lines[cut:]))


KNOWN = ["pinMode", "digitalWrite", "digitalRead", "analogRead", "analogWrite", "delay", "delayMicroseconds", "millis", "micros", "tone", "noTone",
         "pulseIn", "map", "constrain", "random", "randomSeed", "attachInterrupt", "Serial", "HIGH", "LOW", "INPUT", "OUTPUT", "INPUT_PULLUP",
         "LED_BUILTIN", "shiftOut", "abs", "min", "max", "setup", "loop", "String", "boolean", "byte"]
ERR = re.compile(r"sketch\.ino:(\d+):(?:(\d+):)?\s*(error|warning|note):\s*(.+)")


def compile_sketch(sketch, board="uno"):
    """{"ok", "errors": [{"line", "col", "message"}], "hex": bytes or None, "flash", "flash_max", "ram", "ram_max", "board", "missing"}"""
    board = board if board in BOARDS else "uno"
    if not available():
        raise RuntimeError("the Arduino compiler isn't installed. On the Pi: sudo apt install gcc-avr avr-libc arduino-core-avr")
    libs, missing = _libraries(sketch)
    res = {"board": NAMES[board], "flash_max": BOARDS[board][4], "ram_max": BOARDS[board][5], "missing": missing, "hex": None, "errors": []}
    if missing:
        res.update(ok=False, errors=[{"line": None, "col": None, "message": "library not installed on the Pi: %s (install it with the Arduino "
                                       "library manager on a computer, or copy its folder into %s)" % (", ".join(missing), LIBDIRS[0] if LIBDIRS else "~/Arduino/libraries")}])
        return res
    core = _core(board)
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "sketch.cpp"), "w") as f:
            f.write(to_cpp(sketch))
        objs = []
        code, msg = _run(["avr-g++", "-c", "-std=gnu++11", "-fno-exceptions", "-fno-threadsafe-statics"] + _flags(board) + _includes(board, libs) +
                         ["sketch.cpp", "-o", "sketch.o"], cwd=d)
        errs = [{"line": int(m.group(1)), "col": int(m.group(2)) if m.group(2) else None, "message": m.group(4).strip()}
                for m in ERR.finditer(msg) if m.group(3) == "error"]
        for e in errs:                          # gcc notices a missing ; on the NEXT line; say where it really is
            if re.match(r"expected [‘'];[’'] before", e["message"]) and e["line"] and e["line"] > 1:
                e["message"] += " (a ; is probably missing at the end of line %d)" % (e["line"] - 1)
            m = re.match(r"[‘'](\w+)[’'] was not declared in this scope", e["message"])
            if m:
                import difflib
                near = difflib.get_close_matches(m.group(1), KNOWN, 1, 0.75)
                if near:
                    e["message"] += " (did you mean **%s**?)" % near[0]
        if code:
            res.update(ok=False, errors=errs or [{"line": None, "col": None, "message": msg.strip()[-400:]}])
            return res
        objs.append("sketch.o")
        for lib in libs:                       # the libraries' own code
            for f in glob.glob(os.path.join(lib, "**", "*.c*"), recursive=True):
                part = os.path.relpath(f, lib).split(os.sep)
                if len(part) > 1 and part[0] not in ("avr", "utility") or "examples" in part:
                    continue                    # (code for other kinds of boards, or examples)
                o = "lib_" + hashlib.md5(f.encode()).hexdigest()[:8] + ".o"
                cc = "avr-g++" if f.endswith(".cpp") else "avr-gcc"
                code, m2 = _run([cc, "-c"] + (["-std=gnu++11", "-fno-exceptions"] if f.endswith(".cpp") else []) + _flags(board) + _includes(board, libs) +
                                [f, "-o", o], cwd=d)
                if code:
                    res.update(ok=False, errors=[{"line": None, "col": None, "message": "a library didn't compile: " + m2[-300:]}])
                    return res
                objs.append(o)
        code, msg = _run(["avr-gcc", "-mmcu=" + BOARDS[board][0], "-Os", "-flto", "-fuse-linker-plugin", "-Wl,--gc-sections", "-o", "sketch.elf"] + objs +
                         [core, "-lm"], cwd=d)
        if code:
            und = re.findall(r"undefined reference to `([^']+)'", msg)
            res.update(ok=False, errors=[{"line": None, "col": None, "message": ("a function is used but never written: " + ", ".join(sorted(set(und))[:5]))
                                          if und else msg.strip()[-400:]}])
            return res
        _run(["avr-objcopy", "-O", "ihex", "-R", ".eeprom", "sketch.elf", "sketch.hex"], cwd=d)
        code, size = _run(["avr-size", "-A", "sketch.elf"], cwd=d)
        sec = {m.group(1): int(m.group(2)) for m in re.finditer(r"^\.(\w+)\s+(\d+)", size, re.M)}
        with open(os.path.join(d, "sketch.hex"), "rb") as f:
            res["hex"] = f.read()
    res.update(ok=True, flash=sec.get("text", 0) + sec.get("data", 0), ram=sec.get("data", 0) + sec.get("bss", 0))
    if res["flash"] > res["flash_max"]:
        res.update(ok=False, errors=[{"line": None, "col": None, "message": "the sketch is too big for the %s: %d of %d bytes" % (res["board"], res["flash"], res["flash_max"])}])
    return res


def explain(res):
    """A short report for the chat."""
    if res["ok"]:
        return ("✅ **It compiles for the %s.** It uses **%d bytes** of program memory (%d%% of %d) and **%d bytes** of RAM for variables (%d%% of %d)%s." % (
            res["board"], res["flash"], 100 * res["flash"] // res["flash_max"], res["flash_max"], res["ram"], 100 * res["ram"] // res["ram_max"], res["ram_max"],
            ". ⚠️ RAM is over 75%: the board may act strangely" if res["ram"] > 0.75 * res["ram_max"] else ""))
    out = ["❌ **It doesn't compile for the %s yet:**" % res["board"]]
    for e in res["errors"][:6]:
        out.append("- %s%s" % (("**line %d:** " % e["line"]) if e.get("line") else "", e["message"]))
    return "\n".join(out)


UPLOAD = {"uno": "avrdude -p atmega328p -c arduino -P /dev/ttyACM0 -b 115200 -D -U flash:w:{f}:i",
          "nano": "avrdude -p atmega328p -c arduino -P /dev/ttyUSB0 -b 57600 -D -U flash:w:{f}:i",
          "mega": "avrdude -p atmega2560 -c wiring -P /dev/ttyACM0 -b 115200 -D -U flash:w:{f}:i"}


def upload_help(board, filename):
    """How to put the .hex on the board from the Pi (avrdude comes with gcc-avr's tools: sudo apt install avrdude)."""
    return ("📦 The **.hex** file below is the compiled program. To put it on the board from the Pi, plug it in by USB and run:\n```bash\n%s\n```\n"
            "(Older Nano clones use 57600, newer ones 115200. Or just upload the sketch from the Arduino IDE.) Checked by avr-gcc, the same compiler the "
            "Arduino IDE uses." % UPLOAD.get(board, UPLOAD["uno"]).format(f=filename))
