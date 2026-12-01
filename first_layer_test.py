"""Generate a one-layer test job for the Toybox with full control over the order of moves.

Usage: python3 first_layer_test.py OUT.gcode [--size 80x80] [--offset XxY] [--walls 2] [--direction ccw]
           [--infill-start front-right] [--purge] [--settle] [--flow 0.82] [--travel-speed 60]

The job prints wall loops from the back right corner of the covered area, then 45 degree surface
lines that start in the chosen corner. The defaults follow what OrcaSlicer does with the profile:
walls counter-clockwise (seen from above: along the back first, then down the left side) and
surface lines from the front right, which needs one long travel from the back right. With
--direction cw --infill-start back-right the whole layer prints without any long travel.
The area is centred on the bed unless --offset gives the position of its front left corner; the
origin is the front left of the bed, so --size 70x70 --offset 10x10 sits in the back right corner.
Directions are as seen from above with the back at the top.
"""
import argparse
import math
import sys
from pathlib import Path

BED = 80
HOTEND_TEMP = 200
LAYER_Z = 0.3
LINE_WIDTH = 0.6  # first-layer line width of the profile
# Same cross-section model as OrcaSlicer: a rectangle with semicircular ends.
E_PER_MM = (LINE_WIDTH - LAYER_Z * (1 - math.pi / 4)) * LAYER_Z / (math.pi * (1.75 / 2) ** 2)
WALL_FEED, INFILL_FEED = 1800, 2700  # 30 and 45 mm/s, as in the profile's first layer
RETRACT, RETRACT_FEED, Z_HOP = 4.5, 2400, 0.4
SHORT_TRAVEL = 1.5  # travel up to this length is done without retraction and lift
CORNERS = ("front-right", "back-right", "front-left", "back-left")

HEAT = f"""\
; Toybox first layer test
M140 S0 ; no heated bed
M104 S{HOTEND_TEMP} ; start heating
G90 ; absolute XYZ
M82 ; absolute E
M107 ; part fan off
G28 ; home all axes
G1 Z5 F600 ; lift off the bed while heating
M109 S{HOTEND_TEMP} ; wait for hotend
G92 E0
"""

# The same purge sequence as the profile's start G-code; it ends at X5 Y2.
PURGE = f"""\
G1 X5 Y3 F3000 ; go to purge line start
G1 Z{LAYER_Z} F600
G1 E{RETRACT:g} F{RETRACT_FEED} ; undo the retraction the previous job ended with
G1 X75 Y3 E9.5 F900 ; purge line along the front edge
G1 X75 Y2 E9.6 F900
G1 X5 Y2 E14.5 F900 ; and back, to make up for ooze during heating
"""
PURGE_END = (5, 2)

# In prints that start right at the home corner, the first line did not line up with later ones.
SETTLE = f"""\
G1 Y{BED - 40} F{WALL_FEED} ; settle: run the Y axis forward and back once before printing
G1 Y{BED} F{WALL_FEED}
"""

PRIME_IN_PLACE = f"""\
G1 Z{LAYER_Z} F600 ; stay at the home corner (back right)
G1 E{RETRACT + 1:g} F300 ; prime in place: undo the previous job's retraction plus 1 mm
"""

END = f"""\
M107 ; part fan off
G92 E0
G1 E-{RETRACT:g} F{RETRACT_FEED} ; retract
G1 Z{LAYER_Z + 5:g} F600 ; lift clear of the part
M104 S0 ; hotend off
M84 ; release all motors
G28 X Y ; park, last command as in the stock jobs
"""


class Layer:
    """Collects absolute-E moves; `flow` scales the extruded amount."""

    def __init__(self, pos, flow, travel_feed):
        self.lines, self.e, self.pos, self.flow, self.travel_feed = [], 0.0, pos, flow, travel_feed

    def travel(self, x, y):
        """Move without printing; anything but a short hop is retracted and lifted, as OrcaSlicer does."""
        if math.dist(self.pos, (x, y)) <= SHORT_TRAVEL:
            self.lines.append(f"G1 X{x:.3f} Y{y:.3f} F{self.travel_feed}")
        else:
            self.lines += [f"G1 E{self.e - RETRACT:.5f} F{RETRACT_FEED}", f"G1 Z{LAYER_Z + Z_HOP:g} F{self.travel_feed}",
                           f"G1 X{x:.3f} Y{y:.3f} F{self.travel_feed}", f"G1 Z{LAYER_Z:g}", f"G1 E{self.e:.5f} F{RETRACT_FEED}"]
        self.pos = (x, y)

    def extrude(self, x, y, feed):
        self.e += math.dist(self.pos, (x, y)) * E_PER_MM * self.flow
        self.lines.append(f"G1 X{x:.3f} Y{y:.3f} E{self.e:.5f} F{feed}")
        self.pos = (x, y)


def wall_loop(layer, x_low, x_high, y_low, y_high, clockwise):
    """One loop that starts and ends at the back right corner."""
    corners = [(x_low, y_high), (x_low, y_low), (x_high, y_low)]  # counter-clockwise: along the back first
    layer.travel(x_high, y_high)
    for corner in (reversed(corners) if clockwise else corners):
        layer.extrude(*corner, WALL_FEED)
    layer.extrude(x_high, y_high, WALL_FEED)


def surface(layer, x_low, x_high, y_low, y_high, start):
    """Zigzag of 45 degree lines from the `start` corner to the opposite one."""
    # Built for a start in the back right corner, then mirrored into the requested corner.
    place = lambda x, y: (x_low + x_high - x if "left" in start else x, y_low + y_high - y if "front" in start else y)
    step = LINE_WIDTH * math.sqrt(2)  # distance between lines, measured along x + y
    total, forward, first_move = x_high + y_high - step, True, True
    while total > x_low + y_low:
        ends = [(x_high, total - x_high) if total - x_high >= y_low else (total - y_low, y_low),
                (total - y_high, y_high) if total - y_high >= x_low else (x_low, total - x_low)]
        first, second = ends if forward else reversed(ends)
        if first_move:
            layer.travel(*place(*first))
        else:
            layer.extrude(*place(*first), INFILL_FEED)  # short link along the wall from the previous line
        layer.extrude(*place(*second), INFILL_FEED)
        total, forward, first_move = total - step, not forward, False


def generate(size=(80, 80), walls=2, direction="ccw", infill_start="front-right", purge=False, flow=0.82, travel_speed=60, settle=False, offset=None):
    width, depth = size
    x0, y0 = offset if offset is not None else ((BED - width) / 2, (BED - depth) / 2)
    if width <= 0 or depth <= 0 or x0 < 0 or y0 < 0 or x0 + width > BED or y0 + depth > BED:
        raise ValueError(f"size and offset must fit the {BED} x {BED} mm bed")
    if direction not in ("ccw", "cw") or infill_start not in CORNERS:
        raise ValueError("unknown direction or corner")
    layer = Layer(PURGE_END if purge else (BED, BED), flow, round(travel_speed * 60))
    layer.e = 14.5 if purge else RETRACT + 1  # E is absolute and carries on from the start block
    for index in range(walls):
        inset = LINE_WIDTH * (index + 0.5)
        layer.lines.append(f"; wall {index + 1}")
        wall_loop(layer, x0 + inset, x0 + width - inset, y0 + inset, y0 + depth - inset, direction == "cw")
    # Surface line centres stay half a line inside the innermost wall, less a 25% overlap.
    inset = LINE_WIDTH * (walls + 0.25)
    layer.lines.append(f"; surface from {infill_start}")
    surface(layer, x0 + inset, x0 + width - inset, y0 + inset, y0 + depth - inset, infill_start)
    settings = f"; size {width:g}x{depth:g} at {x0:g}x{y0:g}, walls {walls} {direction}, infill from {infill_start}, purge {'on' if purge else 'off'}, settle {'on' if settle else 'off'}, flow {flow:g}, travel {travel_speed:g} mm/s\n"
    return HEAT + settings + (SETTLE if settle else "") + (PURGE if purge else PRIME_IN_PLACE) + "M106 S255 ; part fan on\n" + "\n".join(layer.lines) + "\n" + END


def parse_pair(text):
    try:
        first, second = (float(part) for part in text.lower().split("x"))
    except ValueError:
        raise argparse.ArgumentTypeError("expected two numbers in mm joined by x, e.g. 80x80")
    return first, second


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--size", type=parse_pair, default=(80, 80), help="covered area as WIDTHxDEPTH in mm (default 80x80)")
    parser.add_argument("--offset", type=parse_pair, help="position of the area's front left corner as XxY in mm (default: centred on the bed)")
    parser.add_argument("--walls", type=int, default=2, help="number of wall loops (default 2)")
    parser.add_argument("--direction", choices=("ccw", "cw"), default="ccw", help="wall direction seen from above (default ccw, like OrcaSlicer)")
    parser.add_argument("--infill-start", choices=CORNERS, default="front-right", help="corner the surface lines start in (default front-right, like OrcaSlicer)")
    parser.add_argument("--purge", action="store_true", help="draw the profile's purge line first instead of priming in place")
    parser.add_argument("--settle", action="store_true", help="after homing, run the Y axis 40 mm forward and back before anything is printed")
    parser.add_argument("--flow", type=float, default=0.82, help="flow ratio (default 0.82)")
    parser.add_argument("--travel-speed", type=float, default=60, help="travel speed in mm/s (default 60)")
    args = parser.parse_args(argv)
    try:
        text = generate(args.size, args.walls, args.direction, args.infill_start, args.purge, args.flow, args.travel_speed, args.settle, args.offset)
    except ValueError as error:
        parser.error(str(error))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
