# first_layer_test.py

Generates a one-layer G-code job for the Toybox Alpha One with full control over where the layer sits and in which order it is drawn. It was written to investigate the Y mismatch on full-depth first layers (see [INVESTIGATION.md](INVESTIGATION.md#the-y-mismatch-on-full-depth-first-layers)) and is also a quick first-layer and flow check that needs no slicer.

```
python3 first_layer_test.py OUT.gcode [options]
```

The job heats to 200 C, homes, prints wall loops around a rectangle, fills it with 45 degree surface lines, then retracts, lifts 5 mm, switches the hotend off and parks. Layer height is 0.3 mm and the line width 0.6 mm, as in the profile's first layer. Needs Python 3 and nothing else.

## Coordinates and directions

The origin is the front left corner of the 80 x 80 mm bed. The printer homes at the back right (X = 80, Y = 80). Directions and corners are named as seen from above with the back at the top.

## Options

| Option | Default | Meaning |
|---|---|---|
| `OUT.gcode` | required | Output file. Missing folders are created |
| `--size WIDTHxDEPTH` | `80x80` | Covered area in mm (X by Y) |
| `--offset XxY` | centred | Position of the area's front left corner in mm. Without it the area is centred on the bed |
| `--walls N` | `2` | Number of wall loops, drawn from the outside in |
| `--direction ccw\|cw` | `ccw` | Wall direction. Every loop starts and ends at the back right corner of the area. `ccw` runs along the back first, `cw` down the right side first |
| `--infill-start CORNER` | `front-right` | Corner the surface lines start in: `front-right`, `back-right`, `front-left` or `back-left`. They end in the opposite corner |
| `--purge` | off | Draw the profile's purge line first (X 5 to 75 at Y 2 to 3). Without it the nozzle is primed in place at the home corner (5.5 mm of filament) |
| `--settle` | off | After homing, run the Y axis 40 mm forward and back before anything is printed |
| `--flow RATIO` | `0.82` | Flow ratio; scales all extrusion |
| `--travel-speed MM_S` | `60` | Speed of travel moves in mm/s |

Size and offset together must fit the bed; otherwise the tool exits with an error and writes nothing.

The tool does not check the purge line against the area: with `--purge`, an area that reaches the front of the bed is printed over the purge line. Keep the area's front edge at Y = 5 or more, for example with `--offset`.

The defaults reproduce what OrcaSlicer does with the profile on a one-layer slab: walls counter-clockwise, then one long travel from the back right to the front right, where the surface lines start.

## Fixed values

| | |
|---|---|
| Hotend | 200 C |
| Walls | 30 mm/s |
| Surface lines | 45 mm/s |
| Travel | Longer than 1.5 mm: retract 4.5 mm at 40 mm/s and lift 0.4 mm. Shorter: straight move |
| Fan | 100% while printing |

The chosen options are written into the output as a comment line after the heating block.

## Examples

OrcaSlicer's order over the whole bed; this is the case that shows the Y mismatch:

```
python3 first_layer_test.py layer.gcode
```

The same area with no long travel at all (walls down the right side first, surface lines from the back right); this prints correctly:

```
python3 first_layer_test.py layer.gcode --direction cw --infill-start back-right
```

A 70 x 70 mm area in the back right corner, with a purge line in front of it:

```
python3 first_layer_test.py layer.gcode --size 70x70 --offset 10x10 --purge
```

The largest area that prints reliably, with three walls:

```
python3 first_layer_test.py layer.gcode --size 80x79 --walls 3
```

A flow comparison on a small patch:

```
python3 first_layer_test.py flow-080.gcode --size 30x30 --flow 0.80
python3 first_layer_test.py flow-085.gcode --size 30x30 --flow 0.85
```

## Checking and tests

Every combination of options produces a file that `check_gcode.py` reports as clean:

```
python3 check_gcode.py layer.gcode
```

The tests are in `test_first_layer_test.py` and need `pytest` only:

```
python3 -m pytest test_first_layer_test.py
```
