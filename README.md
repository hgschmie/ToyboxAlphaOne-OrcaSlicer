# Toybox Alpha One profile for OrcaSlicer

Presets for a Toybox Alpha One on **stock firmware**, with G-code sent through the Toybox site (Creator Space > Import).

## Status

- The presets are checked against OrcaSlicer's source (key names, enum values, import rules); all tests pass against a 2.6.0-dev checkout.
- OrcaSlicer 2.5.2 loads them from the command line and slices `test-cube-20mm.stl` without warnings; `check_gcode.py` reports the result (`sliced/test-cube-20mm.gcode`, 67 layers, 17m 30s, 4.5 g) as clean.
- `sliced/limit-test-80x80.gcode` was imported through the Toybox site and printed on 2026-11-26: both rulers came out complete with even tick spacing, so the printer reaches X = 80 and Y = 80.
- `sliced/test-cube-20mm.gcode` was printed on 2026-11-26 and measures 19.9 x 19.9 x 19.93 mm (nominal 20 x 20 x 20.1), so no scaling or flow correction is needed.
- The zip imports through the GUI (File > Import > Import Configs) without problems.
- `sliced/limit-test-86x100.gcode` was printed on 2026-11-26: both rulers stop at 80 mm and the ticks beyond pile up there, so X and Y end at 80. The printer homes and parks at the back right (X max, Y max), so 80 is the endstop end of both axes and cannot be exceeded.
- X = 0 sits about 11 mm inside the left edge of the mat. Negative X or Y is not worth probing: the mechanics do not let the head travel further left or back, so 80 x 80 is the final bed size.
- `test-first-layer-80x80.stl` (sliced in the GUI, skirt off) was printed on 2026-11-27: the single layer is uniform across the whole bed and adheres well, so the bed is flat enough over the full 80 x 80 mm.
- Stringing on `test-towers.stl`: heavy in two GUI slices (2 mm and 4.5 mm retraction), which were most likely made with the filament preset "Generic PLA @System" (220 C) instead of "Toybox PLA". The CLI-sliced temperature tower (`sliced/test-towers-temp.gcode`, 4.5 mm, 210 / 200 / 190 / 180 C in 5 mm bands) printed almost clean, best at 200 and 190 C, so the profile now uses 200 C. **When slicing in the GUI, select "Toybox PLA" as the filament.**
- A Benchy sliced in the GUI with the current presets ("Toybox PLA", 200 C, 4.5 mm retraction, dummy 1 C bed, `M140 S0` in the start G-code) was printed on 2026-11-27: no plate error in the GUI, no stringing, solid layers. The firmware accepts `M140 S0` without trouble.

## Files

| File | What it is |
|---|---|
| `profile/Toybox 0.4 nozzle.json` | Printer preset |
| `profile/Toybox PLA.json` | Filament preset |
| `profile/0.30mm Stock @Toybox.json` | Process preset |
| `profile/Toybox-OrcaSlicer-profile.zip` | The three presets in one file for File > Import > Import Configs |
| `build.py` | Generates the presets from OrcaSlicer's own templates |
| `test_profile.py` | Checks the presets against OrcaSlicer's source |
| `check_gcode.py` | Checks a sliced `.gcode` file for commands and moves the stock firmware can't take |
| `test_check_gcode.py` | Tests for `check_gcode.py` |
| `limit_test.py` | Generates the X/Y travel limit test job |
| `test_limit_test.py` | Tests for `limit_test.py` |
| `first_layer_test.py` | Generates a one-layer test job with a chosen size, position (`--offset`), wall count and direction, surface start corner, optional purge line and optional settling move. `--direction cw --infill-start back-right` prints without any long travel |
| `test_first_layer_test.py` | Tests for `first_layer_test.py` |
| `test-cube-20mm.stl` | 20 mm cube for the first slice and print |
| `test-towers.stl` | Two 8 x 8 x 20 mm towers 30 mm apart, for checking retraction and stringing |
| `test-first-layer-80x80.stl` | 80 x 80 x 0.3 mm slab covering the whole bed, for checking the first layer. Slice with skirt loops set to 0: the skirt would land outside the bed |

## Slicing and checking

1. Slice from the command line (verified with OrcaSlicer 2.5.2; the output is `sliced/plate_1.gcode`):

   ```
   /Applications/OrcaSlicer.app/Contents/MacOS/OrcaSlicer \
     --load-settings "profile/Toybox 0.4 nozzle.json;profile/0.30mm Stock @Toybox.json" \
     --load-filaments "profile/Toybox PLA.json" --arrange 1 --slice 0 --outputdir sliced test-cube-20mm.stl
   ```

   Alternatively import the zip in the GUI (File > Import > Import Configs) and export G-code from there.
2. Check the output: `python3 check_gcode.py sliced/<file>.gcode`. It must report `clean`.
3. Read the first 60 lines of the G-code by eye: one `G28`, `M109 S200`, the purge line, no `M190`.
4. Run all tests. They need `pytest` and an OrcaSlicer source checkout (the installed app does not carry `PrintConfig.cpp` or readable vendor profiles):

   ```
   ORCA_SRC=<checkout> PROFILE_DIR=profile uv run --no-project --with pytest python -m pytest
   ```

5. Regenerate the presets and the zip after changing `build.py`: `python3 build.py <checkout>/resources profile`

## Settings and where they come from

| Setting | Value | Source |
|---|---|---|
| Build volume | 80 x 80 x 90 mm | Firmware config and Createbot Super Mini spec; X and Y travel to 80 mm confirmed by printing `sliced/limit-test-80x80.gcode`. Toybox community profiles use 70 in X, and the Creator Space preview draws a bed about 75 mm wide |
| Nozzle / filament | 0.4 mm / 1.75 mm PLA | Stock slicer log, Createbot spec |
| Heated bed | None, no auto-levelling | Firmware config, Createbot spec |
| Hotend | 200 C | Temperature tower; the stock slicer log uses 210 C (firmware maximum 245 C) |
| Flow ratio | 0.82 | Calibrated on full-bed first layers: 0.8 was slightly under-extruded, 1.0 made the nozzle scrape the surface |
| Layer height | 0.3 mm; printer range 0.05-0.3 mm | Stock slicer log; Createbot spec for the minimum |
| Walls / top / bottom | 3 / 3 / 3 | Stock slicer log |
| Infill | 17% honeycomb | Stock slicer log |
| Speeds | 60 infill, 40 inner wall, 24 outer wall, 25 solid infill, 60 travel (mm/s) | Stock slicer log |
| First layer travel | 100% (60 mm/s) | Same as the other layers. 50% was tried while chasing the Y mismatch on full-depth first layers (see "Known limit") and was never shown to help |
| Retraction | 4.5 mm at 40 mm/s | Captured stock job (`tb2.gcode`). The stock slicer log says 2 mm, which strung heavily on `test-towers.stl` |
| Z-hop | 0.4 mm, normal lift, on every retracted travel | Added because the nozzle scraped printed surfaces on travel; the stock job has none. Not yet printed. Spiral and auto lift are off limits: they can emit `G2`/`G3` |
| Cooling | Fan 100% from the first layer | Stock slicer log |
| G-code flavour | Marlin (legacy), absolute E | A Cura Marlin-flavour job is known to run on the stock firmware |

## Firmware rules the profile follows

The stock firmware is a Marlin/Repetier mix, so the profile never emits:

- `M201`, `M203`, `M204`, `M205` (`M205` dumps the EEPROM instead of setting jerk)
- `M73` progress commands
- `G2`/`G3` arcs
- `G29` (enabled in firmware but reported as not working)
- Bed heating commands, other than a single `M140 S0` at the start. The Orca GUI rejects a filament whose bed temperature is 0 ("cannot be printed directly on the surface of this plate"), so the filament preset carries a dummy 1 C and the start G-code sets `M140 S0` itself, which stops Orca from adding `M190 S1`

`check_gcode.py` enforces the same list.

## Start and end G-code notes

- Purge: the end G-code leaves the filament retracted by 4.5 mm and the nozzle oozes while heating, so the start G-code first feeds 4.5 mm, then draws a purge line out along Y = 3 and back along Y = 2 (10 mm of filament). The earlier single line with 5 mm barely primed and left skirts half empty.
- End: `M104 S0`, `M84`, then `G28 X Y` as the last command, as in the captured stock job. `M84` as the last command made the next presliced job stall at "heating" (it had to be sent twice). Placed before the park it releases the Z motor, so the bed can be moved right after a job, and jobs run back to back (confirmed on 2026-11-29 with `sliced/test-m84-before-park.gcode`, printed twice in a row).

## Open questions

- The Toybox site's file-size limit. One reviewer had an import rejected as too large. The site accepted the hand-written limit test, previewed it as written and did not object to X = 80, which is outside the bed it draws.
- Whether the printer homes on its own before a job. The start G-code homes with `G28` regardless.

## Known limit: full-depth prints

Investigated on 2026-11-29 and closed without a root cause. On first layers that use the full 80 mm in Y, the first line drawn right after homing (the back wall, 0.3 mm from the home position) does not line up with lines drawn later: the back border ends up 1 to 2 mm inside the surface lines and the depth measures about 79 mm against exactly 80 mm in X.

- The order of moves matters: `first_layer_test.py --direction cw --infill-start back-right` (no long travel) printed a perfect 80 x 80 mm layer twice, while OrcaSlicer's order (back wall first, then a long travel to the front right) came out one line short at the back.
- Holding the braided cable loom out of the way made the front border and the surface lines line up in one test, so the loom loading the Y axis is a candidate, not a confirmed cause.
- 80 x 79 mm is the largest area that prints reliably, and anything smaller than 80 x 80 mm comes out fine. The presets keep the 80 x 80 mm bed, since parts that need the last millimetre in Y are rare; keep such a part to 79 mm in Y.
- `first_layer_test.py` has `--offset` to place a smaller area anywhere on the bed and `--settle` (run Y 40 mm forward and back after homing) for anyone who picks this up again; the settle variant was never printed.

## Sources

- https://github.com/tuorum/Toybox-3D-Printer-Info (stock slicer log, firmware config, EEPROM dump, captured job)
- https://github.com/ProtoModder/Project-I.M.P (Klipper/OctoPrint mods; its Orca G-code is not for stock firmware)
- https://the3dprinterstore.com/products/createbot-supermini-3d-printer (base machine spec)
- https://maketoys.zendesk.com/hc/en-us/articles/360035016312-What-file-formats-can-I-import-in-the-Creator-Space
