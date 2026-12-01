# Toybox Alpha One profile for OrcaSlicer

OrcaSlicer presets for a Toybox Alpha One 3D printer on **stock firmware**. The printer stays unmodified: G-code is sliced in OrcaSlicer and sent through the Toybox site (Creator Space > Import).

The presets were built from the published Toybox firmware data and then corrected print by print. How each value was arrived at is in [INVESTIGATION.md](INVESTIGATION.md).

## What we found out about the printer

- **Build volume: 80 x 80 x 90 mm.** The origin is at the front left. The printer homes and parks at the back right, which is X = 80, Y = 80; the firmware clamps anything beyond that. The mechanics do not allow travel past the origin either, so 80 x 80 mm is final.
- **Full-depth prints are the one weak spot.** Parts smaller than 80 x 80 mm print fine. A first layer that uses the full 80 mm in Y tends to come out with the back wall 1 to 2 mm out of line; 80 x 79 mm is the largest area that prints reliably. See [Known limit](#known-limit-full-depth-prints).
- **No heated bed, no bed levelling, no pressure advance.** The bed is flat enough: a single layer over the whole bed came out uniform.
- **The firmware is a Repetier/Marlin mix** and misreads several common commands (list below). `M205` dumps the EEPROM instead of setting jerk.
- **PLA prints best at 200 C** with 4.5 mm retraction at 40 mm/s. The 2 mm retraction from the published stock settings strings heavily.
- **Flow ratio 0.82.** At 1.0 the nozzle ploughs through the surface it just printed.
- **Maximum volumetric flow is about 10 mm^3/s**; the filament preset caps it at 8.
- **Dimensions are accurate without scaling**: a 20 mm cube measured 19.9 x 19.9 x 19.93 mm.
- **The end of a job matters for the next one.** `M84` as the last command makes the next imported job hang at "heating". `M84` directly before the final `G28 X Y` is fine and frees the bed at once; without it the Z motor holds the bed for another 60 seconds.

## Using the profile

1. In OrcaSlicer: File > Import > Import Configs, and pick `profile/Toybox-OrcaSlicer-profile.zip`. This adds three presets:
   - printer "Toybox 0.4 nozzle"
   - filament "Toybox PLA"
   - process "0.30mm Stock @Toybox"
2. Select all three. **The filament must be "Toybox PLA"**: OrcaSlicer's "Generic PLA" runs at 220 C and strings badly.
3. Slice, export the G-code and import it on the Toybox site under Creator Space > Import.

Importing the zip again overwrites changes made to these three presets in the GUI.

Things to know when slicing:

- A skirt is on by default (2 loops, 4 mm away). For a part that fills the bed, set skirt loops to 0 or the skirt lands outside the bed.
- Keep parts to 79 mm in Y where possible.
- Do not switch z-hop to "Spiral Lift" or "Auto Lift", and leave arc fitting off: both emit `G2`/`G3` arcs.
- Do not set accelerations or jerk in the process preset: they emit `M204`/`M205`.
- OrcaSlicer calibrations: temperature, max flowrate, flow ratio and retraction are safe to run. Pressure advance does nothing on this firmware. Do not run Cornering (uses `M205`) or Input Shaping (uses `M593`).

The presets were made for OrcaSlicer 2.5.2.

## Settings

| Setting | Value |
|---|---|
| Build volume | 80 x 80 x 90 mm, origin front left |
| Nozzle / filament | 0.4 mm / 1.75 mm PLA |
| Hotend | 200 C |
| Bed | not heated; the filament preset carries a dummy 1 C (see below) |
| Flow ratio | 0.82 |
| Max volumetric speed | 8 mm^3/s |
| Layer height | 0.3 mm (printer range 0.05 to 0.3 mm) |
| Line width | 0.45 mm, outer wall 0.42 mm, first layer 0.6 mm |
| Walls / top / bottom layers | 3 / 3 / 3 |
| Infill | 17% honeycomb |
| Speeds | 60 infill, 40 inner wall, 24 outer wall, 25 solid infill, 60 travel (mm/s) |
| First layer | 30 mm/s, infill 45 mm/s |
| Retraction | 4.5 mm at 40 mm/s, no wipe |
| Z-hop | 0.4 mm, normal lift, on every retracted travel |
| Cooling | fan 100% from the first layer |
| G-code flavour | Marlin (legacy), absolute E |

## Firmware rules

The profile never emits the following, and `check_gcode.py` rejects files that contain them:

- `M201`, `M203`, `M204`, `M205` (limits, acceleration, jerk)
- `M73` (progress)
- `M83` (relative extrusion)
- `G2`, `G3` (arcs)
- `G29` (bed levelling; present in the firmware but reported as not working)
- `M900` (linear advance)
- Bed heating, other than a single `M140 S0` at the start

About the `M140 S0`: the OrcaSlicer GUI refuses a filament whose bed temperature is 0, so the filament preset says 1 C. The start G-code sets `M140 S0` itself, which stops OrcaSlicer from adding its own `M190 S1`. The firmware accepts `M140 S0` without trouble.

## Start and end G-code

Start:

```
M140 S0
M104 S[nozzle_temperature_initial_layer]
G90
M82
M107
G28
G1 Z5 F600
M109 S[nozzle_temperature_initial_layer]
G92 E0
G1 X5 Y3 F3000
G1 Z0.3 F600
G1 E4.5 F2400
G1 X75 Y3 E9.5 F900
G1 X75 Y2 E9.6 F900
G1 X5 Y2 E14.5 F900
G92 E0
```

The previous job ends with the filament retracted by 4.5 mm and the nozzle oozes while heating. The start therefore feeds 4.5 mm first and then draws a purge line along the front edge and back (10 mm of filament). A shorter purge left the first skirt loop half empty.

End:

```
M107
G92 E0
G1 E-4.5 F2400
G1 Z{min(max_layer_z + 5, printable_height)} F600
M104 S0
M84
G28 X Y
```

`G28 X Y` is the last command, as in jobs sliced by the Toybox site. `M84` must stay directly before it.

## Known limit: full-depth prints

On first layers that use the full 80 mm in Y, the first line drawn right after homing (the back wall, 0.3 mm from the home position) does not line up with the lines drawn later. The back wall ends up 1 to 2 mm inside the surface lines, and the printed depth measures about 79 mm against exactly 80 mm in X.

The cause was not found. The order of moves matters: a layer printed without any long travel came out perfect at 80 x 80 mm, while OrcaSlicer's order (back wall first, then a long travel to the front right) did not. The presets keep the 80 x 80 mm bed because parts that need the last millimetre are rare. Details are in [INVESTIGATION.md](INVESTIGATION.md#the-y-mismatch-on-full-depth-first-layers).

## Files

| File | What it is |
|---|---|
| `profile/Toybox-OrcaSlicer-profile.zip` | The three presets in one file, for File > Import > Import Configs |
| `profile/*.json` | The same three presets as single files |
| `build.py` | Generates the presets and the zip from OrcaSlicer's own templates |
| `test_profile.py` | Checks the presets against OrcaSlicer's source (key names, enum values, import rules) |
| `check_gcode.py` | Checks a `.gcode` file for commands and moves the stock firmware cannot take |
| `limit_test.py` | Generates a one-layer job with rulers that show how far X and Y really travel |
| `first_layer_test.py` | Generates a one-layer job with a chosen size, position, wall count, wall direction and surface start corner |
| `test_*.py` | Tests for the scripts above |
| `test-cube-20mm.stl` | 20 mm cube for a first print |
| `test-towers.stl` | Two 8 x 8 x 20 mm towers 30 mm apart, for retraction and stringing |
| `test-first-layer-80x80.stl` | 80 x 80 x 0.3 mm slab for checking the first layer; slice with skirt loops 0 |

The scripts need Python 3 and nothing else.

## Tools

Check any sliced file before sending it; the result must be `clean`:

```
python3 check_gcode.py FILE.gcode
```

Slice from the command line (macOS path shown; the output is `sliced/plate_1.gcode`):

```
/Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer \
  --load-settings "profile/Toybox 0.4 nozzle.json;profile/0.30mm Stock @Toybox.json" \
  --load-filaments "profile/Toybox PLA.json" --arrange 1 --slice 0 --outputdir sliced test-cube-20mm.stl
```

Generate the travel limit test and the first-layer test:

```
python3 limit_test.py limit.gcode --max-x 80 --max-y 80
python3 first_layer_test.py layer.gcode --size 70x70 --offset 10x10
```

`first_layer_test.py --help` lists the options. `--offset` is the position of the area's front left corner; without it the area is centred.

## Changing the profile

Edit `build.py`, then regenerate the presets and run the tests. Both need an OrcaSlicer source checkout, because the installed app does not carry `PrintConfig.cpp` or readable templates.

```
python3 build.py <checkout>/resources profile
ORCA_SRC=<checkout> PROFILE_DIR=profile python3 -m pytest
```

The tests need `pytest`; with `uv` it can be used without installing it: `uv run --no-project --with pytest python -m pytest`.
