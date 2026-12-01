"""Generate a one-layer G-code job that shows how far the Toybox really travels in X and Y.

Usage: python3 limit_test.py OUT.gcode [--max-x 80] [--max-y 80] [--min-x -10]

It prints rulers, each a baseline over the last 30 mm before a limit with a tick every 2 mm
(long ticks on multiples of 10). --min-x adds a ruler running down past X = 0; the printer homes at
the maximum end, so nothing but the firmware guards the minimum end. Ticks are drawn outward, so if an axis stops short the
remaining ticks pile up on the last reachable position.
"""
import argparse
import math
import sys
from pathlib import Path

HOTEND_TEMP = 200
LAYER_Z = 0.3
LINE_WIDTH = 0.5
E_PER_MM = LINE_WIDTH * LAYER_Z / (math.pi * (1.75 / 2) ** 2)
RETRACT = 4.5
PRINT_FEED, TRAVEL_FEED, RETRACT_FEED = 900, 1800, 2400  # 15 and 30 mm/s: slow enough to stall harmlessly
RULER_LENGTH, TICK_STEP = 30, 2
TICK_SHORT, TICK_LONG = 5, 10
RULER_OFFSET = 20  # distance of each baseline from the other axis' origin

START = f"""\
; Toybox travel limit test
M104 S{HOTEND_TEMP} ; start heating
G90 ; absolute XYZ
M82 ; absolute E
M107 ; part fan off
G28 ; home all axes
G1 Z5 F600 ; lift off the bed while heating
M109 S{HOTEND_TEMP} ; wait for hotend
G92 E0
G1 X5 Y3 F3000 ; go to purge line start
G1 Z{LAYER_Z} F600
G1 X65 Y3 E5 F900 ; purge line along the front edge
G92 E0
M106 S255 ; part fan on
"""

END = f"""\
M107 ; part fan off
G92 E0
G1 E-{RETRACT:g} F{RETRACT_FEED} ; retract
G1 Z{LAYER_Z + 5:g} F600 ; lift clear of the part
G28 X Y ; park, as the stock jobs do
M104 S0 ; hotend off
M84 ; motors off
"""


class Path2D:
    """Collects absolute-E moves for one layer."""

    def __init__(self):
        self.lines, self.e, self.pos = [], 0.0, None

    def travel(self, x, y):
        self.lines += [f"G1 E{self.e - RETRACT:.5f} F{RETRACT_FEED}", f"G1 X{x:g} Y{y:g} F{TRAVEL_FEED}",
                       f"G1 E{self.e:.5f} F{RETRACT_FEED}"]
        self.pos = (x, y)

    def extrude(self, x, y):
        self.e += math.dist(self.pos, (x, y)) * E_PER_MM
        self.lines.append(f"G1 X{x:g} Y{y:g} E{self.e:.5f} F{PRINT_FEED}")
        self.pos = (x, y)


def ruler(path, limit, along_x, outward=1):
    """Draw a ruler over the last RULER_LENGTH mm before `limit`, working outward (+1 up, -1 down)."""
    point = (lambda a, b: (a, b)) if along_x else (lambda a, b: (b, a))
    step = TICK_STEP if outward > 0 else -TICK_STEP
    start = limit - outward * RULER_LENGTH
    path.lines.append(f"; {'X' if along_x else 'Y'} ruler, {start:g} to {limit:g} mm")
    path.travel(*point(start, RULER_OFFSET))
    for position in range(start, limit + outward, step):
        path.extrude(*point(position, RULER_OFFSET))
        path.extrude(*point(position, RULER_OFFSET + (TICK_LONG if position % 10 == 0 else TICK_SHORT)))
        path.travel(*point(position, RULER_OFFSET))


def generate(max_x=80, max_y=80, min_x=None):
    path = Path2D()
    path.pos = (65, 3)  # end of the purge line
    # Y first: its limit is the better established one, so the X ruler starts from a known position.
    ruler(path, max_y, along_x=False)
    ruler(path, max_x, along_x=True)
    if min_x is not None:
        ruler(path, min_x, along_x=True, outward=-1)
    return START + "\n".join(path.lines) + "\n" + END


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--max-x", type=int, default=80)
    parser.add_argument("--max-y", type=int, default=80)
    parser.add_argument("--min-x", type=int, help="also draw a ruler down to this X, e.g. -10")
    args = parser.parse_args(argv)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(generate(args.max_x, args.max_y, args.min_x), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
