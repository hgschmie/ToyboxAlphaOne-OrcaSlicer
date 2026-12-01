"""Check a sliced G-code file against what the stock Toybox firmware can take.

Usage: python3 check_gcode.py FILE.gcode [--min-x 0] [--max-x 80] [--max-y 80] [--max-z 90]
Exits 0 when the file is clean, 1 when it finds problems.
"""
import argparse
import re
import sys
from pathlib import Path

# Commands the stock firmware misreads or does not support.
FORBIDDEN = {
    "M201": "sets acceleration limits; not safe on the stock Marlin/Repetier mix",
    "M203": "sets feedrate limits; not safe on the stock Marlin/Repetier mix",
    "M204": "acceleration command; meaning differs on this firmware",
    "M205": "dumps the EEPROM on this firmware instead of setting jerk",
    "M73": "progress command; not in the firmware's command list",
    "M83": "relative extrusion; the profile is built for absolute (M82)",
    "G2": "arc move; arc fitting should be off",
    "G3": "arc move; arc fitting should be off",
    "G29": "bed levelling; enabled in firmware but reported as not working",
    "M900": "linear advance; not in the firmware's command list",
}
BED_COMMANDS = {"M140", "M190"}
HOTEND_COMMANDS = {"M104", "M109"}
MAX_HOTEND_TEMP = 245  # firmware config maximum
TOLERANCE = 0.001


def parse_line(line):
    """Return (command, {letter: value}) for a G-code line, or None for blanks/comments."""
    code = line.split(";", 1)[0].strip()
    if not code:
        return None
    words = code.split()
    params = {}
    for word in words[1:]:
        match = re.fullmatch(r"([A-Za-z])(-?\d*\.?\d+)", word)
        if match:
            params[match.group(1).upper()] = float(match.group(2))
    return words[0].upper(), params


def check(text, max_x=80.0, max_y=80.0, max_z=90.0, min_x=0.0):
    """Return a list of problem strings; empty means the file is clean."""
    problems = []
    limits = {"X": (min_x, max_x), "Y": (0.0, max_y), "Z": (0.0, max_z)}
    homed = False
    for number, line in enumerate(text.splitlines(), start=1):
        parsed = parse_line(line)
        if parsed is None:
            continue
        command, params = parsed
        where = f"line {number}: {line.strip()}"
        if command in FORBIDDEN:
            problems.append(f"{where} -> {FORBIDDEN[command]}")
        elif command in BED_COMMANDS and params.get("S", 0) != 0:
            problems.append(f"{where} -> bed heating requested but there is no heated bed")
        elif command in HOTEND_COMMANDS and params.get("S", 0) > MAX_HOTEND_TEMP:
            problems.append(f"{where} -> hotend above {MAX_HOTEND_TEMP} C")
        elif command == "G28":
            homed = True
        elif command in ("G0", "G1"):
            if not homed and any(axis in params for axis in "XYZ"):
                problems.append(f"{where} -> move before homing (G28)")
                homed = True  # report once
            for axis, (low, high) in limits.items():
                value = params.get(axis)
                if value is not None and not low - TOLERANCE <= value <= high + TOLERANCE:
                    problems.append(f"{where} -> {axis}{value:g} outside {low:g}..{high:g}")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("gcode", type=Path)
    parser.add_argument("--min-x", type=float, default=0.0)
    parser.add_argument("--max-x", type=float, default=80.0)
    parser.add_argument("--max-y", type=float, default=80.0)
    parser.add_argument("--max-z", type=float, default=90.0)
    args = parser.parse_args(argv)
    problems = check(args.gcode.read_text(encoding="utf-8", errors="replace"),
                     args.max_x, args.max_y, args.max_z, args.min_x)
    for problem in problems:
        print(problem)
    print(f"{args.gcode.name}: {'clean' if not problems else f'{len(problems)} problem(s)'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
