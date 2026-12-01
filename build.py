"""Build OrcaSlicer presets for a stock-firmware Toybox.

Bases are OrcaSlicer's own generic templates (the ones its "Create Printer"
dialog uses), flattened and overridden with values from the Toybox stock
slicer log and firmware EEPROM dump.
"""
import json
import sys
import zipfile
from pathlib import Path

ORCA_VERSION = "2.5.2.0"
PRINTER = "Toybox 0.4 nozzle"
FILAMENT = "Toybox PLA"
PROCESS = "0.30mm Stock @Toybox"

BED_X, BED_Y, BED_Z = 80, 80, 90

START_GCODE = "\n".join([
    "; Toybox stock firmware start",
    "M140 S0 ; no heated bed; this line also stops Orca from adding its own M190",
    "M104 S[nozzle_temperature_initial_layer] ; start heating",
    "G90 ; absolute XYZ",
    "M82 ; absolute E",
    "M107 ; part fan off",
    "G28 ; home all axes",
    "G1 Z5 F600 ; lift off the bed while heating",
    "M109 S[nozzle_temperature_initial_layer] ; wait for hotend",
    "G92 E0",
    "G1 X5 Y3 F3000 ; go to purge line start",
    "G1 Z0.3 F600",
    "G1 E4.5 F2400 ; undo the retraction the previous job ended with",
    "G1 X75 Y3 E9.5 F900 ; purge line along the front edge",
    "G1 X75 Y2 E9.6 F900",
    "G1 X5 Y2 E14.5 F900 ; and back, to make up for ooze during heating",
    "G92 E0",
])

END_GCODE = "\n".join([
    "; Toybox stock firmware end",
    "M107 ; part fan off",
    "G92 E0",
    "G1 E-4.5 F2400 ; retract",
    "G1 Z{min(max_layer_z + 5, printable_height)} F600 ; lift clear of the part",
    "M104 S0 ; hotend off",
    # M84 frees the bed (Z motor) at once. It must come before the park move: as the last
    # command it made the next job stall at "heating". The park re-energises X and Y only.
    "M84 ; release all motors",
    "G28 X Y ; park, last command as in the stock jobs",
])

# Keys that only mean something in Orca's bundled presets.
SYSTEM_ONLY_KEYS = {"setting_id", "instantiation", "filament_id"}
# Keys the templates still carry that current Orca treats as legacy.
LEGACY_KEYS = {"chamber_temperatures", "wall_infill_order", "internal_bridge_support_thickness"}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def per_extruder(value, like):
    """Repeat a scalar to match the list length Orca's template uses."""
    return [str(value)] * len(like) if isinstance(like, list) else str(value)


def apply(base, overrides):
    out = {k: v for k, v in base.items() if k not in SYSTEM_ONLY_KEYS | LEGACY_KEYS}
    for key, value in overrides.items():
        if isinstance(value, (list, dict)):
            out[key] = value
        elif isinstance(out.get(key), list):
            out[key] = per_extruder(value, out[key])
        else:
            out[key] = str(value)
    return out


def build_machine(profiles):
    common = load(profiles / "Custom/machine/fdm_machine_common.json")
    marlin = load(profiles / "Custom/machine/MyMarlin 0.4 nozzle.json")
    base = {**common, **marlin}
    six = lambda v: [str(v)] * 6  # Orca stores normal/silent limit pairs
    return apply(base, {
        "type": "machine",
        "name": PRINTER,
        "from": "User",
        "inherits": "",
        "version": ORCA_VERSION,
        "is_custom_defined": "0",
        "printer_settings_id": PRINTER,
        "printer_technology": "FFF",
        "printer_model": "Toybox",
        "printer_variant": "0.4",
        "default_print_profile": PROCESS,
        "default_filament_profile": [FILAMENT],
        "gcode_flavor": "marlin",
        "printable_area": ["0x0", f"{BED_X}x0", f"{BED_X}x{BED_Y}", f"0x{BED_Y}"],
        "printable_height": BED_Z,
        "bed_exclude_area": ["0x0"],
        "nozzle_diameter": ["0.4"],
        "min_layer_height": ["0.05"],  # Createbot Super Mini spec: 0.05-0.2 mm
        "max_layer_height": ["0.3"],
        "extruder_type": ["Direct Drive"],
        # Retraction: 4.5 mm at 40 mm/s as in the captured stock job (tb2.gcode), no wipe.
        # The stock slicer log's 2 mm strings badly on the tower test.
        "retraction_length": 4.5,
        "retraction_speed": 40,
        "deretraction_speed": 40,
        "retraction_minimum_travel": 2,
        "retract_when_changing_layer": 0,
        # The stock job has no lift; 0.4 mm stops the nozzle scraping printed surfaces on travel.
        # Never "Spiral Lift" or "Auto Lift": those can emit G2/G3 arcs.
        "z_hop": 0.4,
        "z_hop_types": ["Normal Lift"],
        "retract_lift_enforce": ["All Surfaces"],
        "wipe": 0,
        "use_relative_e_distances": "0",
        "use_firmware_retraction": "0",
        # Stock firmware is a Marlin/Repetier mix: M205 dumps the EEPROM and
        # M73 is not listed, so never emit limits or progress commands.
        "emit_machine_limits_to_gcode": "0",
        "disable_m73": "1",
        "thumbnails": "",
        "auxiliary_fan": "0",
        "scan_first_layer": "0",
        "single_extruder_multi_material": "0",
        # Limits from the firmware EEPROM dump; used for time estimates only.
        "machine_max_speed_x": six(100),
        "machine_max_speed_y": six(100),
        "machine_max_speed_z": six(10),
        "machine_max_speed_e": six(100),
        "machine_max_acceleration_x": six(1000),
        "machine_max_acceleration_y": six(1000),
        "machine_max_acceleration_z": six(25),
        "machine_max_acceleration_e": six(1000),
        "machine_max_acceleration_extruding": six(1000),
        "machine_max_acceleration_retracting": six(1000),
        "machine_max_acceleration_travel": six(1000),
        "machine_max_jerk_x": six(20),
        "machine_max_jerk_y": six(20),
        "machine_max_jerk_z": six(0.3),
        "machine_max_jerk_e": six(5),
        "machine_start_gcode": START_GCODE,
        "machine_end_gcode": END_GCODE,
        "before_layer_change_gcode": "",
        "layer_change_gcode": "",
        "change_filament_gcode": "",
        "machine_pause_gcode": "",
    })


def build_filament(template_dir):
    base = load(template_dir / "filament/filament_pla_template.json")
    # The Orca GUI refuses to print a filament whose bed temperature is 0, so use a dummy 1 C.
    # It never reaches the printer: the start G-code sets M140 S0 itself.
    zero_bed = {f"{plate}{suffix}": ["1"]
                for plate in ("hot_plate_temp", "cool_plate_temp", "eng_plate_temp",
                              "textured_plate_temp", "textured_cool_plate_temp",
                              "supertack_plate_temp")
                for suffix in ("", "_initial_layer")}
    return apply(base, {
        "type": "filament",
        "name": FILAMENT,
        "from": "User",
        "inherits": "",
        "version": ORCA_VERSION,
        "is_custom_defined": "0",
        "filament_settings_id": FILAMENT,
        "filament_type": "PLA",
        "filament_vendor": "Generic",
        "filament_diameter": 1.75,
        "filament_flow_ratio": 0.82,  # user's flow ratio calibration; at 1 the nozzle scraped the surface
        "filament_max_volumetric_speed": 8,
        # 200 C: cleanest band of the temperature tower (210/200/190/180); the stock slicer uses 210.
        "nozzle_temperature": 200,
        "nozzle_temperature_initial_layer": 200,
        "nozzle_temperature_range_low": 190,
        "nozzle_temperature_range_high": 230,
        **zero_bed,
        # Cooling: stock runs the fan at 100% from the first layer.
        "close_fan_the_first_x_layers": 0,
        "fan_min_speed": 100,
        "fan_max_speed": 100,
        "overhang_fan_speed": 100,
        "fan_cooling_layer_time": 60,
        "slow_down_layer_time": 8,
        "slow_down_min_speed": 30,
        "filament_start_gcode": "",
        "filament_end_gcode": "",
        "compatible_printers": [PRINTER],
    })


def build_process(template_dir):
    base = load(template_dir / "process/process template.json")
    no_accel = {key: 0 for key in (
        "default_acceleration", "outer_wall_acceleration", "inner_wall_acceleration",
        "top_surface_acceleration", "initial_layer_acceleration", "travel_acceleration",
        "default_jerk", "outer_wall_jerk", "inner_wall_jerk", "infill_jerk",
        "top_surface_jerk", "initial_layer_jerk", "travel_jerk")}
    return apply(base, {
        "type": "process",
        "name": PROCESS,
        "from": "User",
        "inherits": "",
        "version": ORCA_VERSION,
        "is_custom_defined": "0",
        "print_settings_id": PROCESS,
        "layer_height": 0.3,
        "initial_layer_print_height": 0.3,
        "wall_loops": 3,
        "top_shell_layers": 3,
        "top_shell_thickness": 0,
        "bottom_shell_layers": 3,
        "bottom_shell_thickness": 0,
        "sparse_infill_density": "17%",
        "sparse_infill_pattern": "honeycomb",
        "top_surface_pattern": "rectilinear",
        "bottom_surface_pattern": "rectilinear",
        "infill_direction": 45,
        "wall_generator": "classic",
        "detect_thin_wall": 1,
        "seam_position": "aligned",
        "line_width": 0.45,
        "outer_wall_line_width": 0.42,
        "inner_wall_line_width": 0.45,
        "sparse_infill_line_width": 0.45,
        "internal_solid_infill_line_width": 0.45,
        "top_surface_line_width": 0.42,
        "support_line_width": 0.42,
        "initial_layer_line_width": 0.6,
        # Speeds from the stock slicer log.
        "outer_wall_speed": 24,
        "inner_wall_speed": 40,
        "small_perimeter_speed": "80%",
        "sparse_infill_speed": 60,
        "internal_solid_infill_speed": 25,
        "top_surface_speed": 40,
        "gap_infill_speed": 40,
        "bridge_speed": 40,
        "support_speed": 50,
        "support_interface_speed": 50,
        "travel_speed": 60,
        "initial_layer_travel_speed": "100%",
        "initial_layer_speed": 30,
        "initial_layer_infill_speed": 45,
        "enable_overhang_speed": 0,
        "bridge_flow": 1,
        # Never emit M204/M205: M205 dumps the EEPROM on this firmware.
        **no_accel,
        "skirt_loops": 2,
        "skirt_distance": 4,
        "skirt_height": 1,
        "brim_type": "no_brim",
        "brim_width": 0,
        "elefant_foot_compensation": 0,
        "enable_support": 0,
        "enable_prime_tower": 0,
        "enable_arc_fitting": "disabled",  # an enum since Orca 2.5; a legacy "0" still loads as disabled
        "spiral_mode": 0,
        "reduce_infill_retraction": 0,
        "gcode_comments": 0,
        "gcode_label_objects": 0,
        "compatible_printers": [PRINTER],
    })


def main(orca_resources, out_dir):
    resources = Path(orca_resources)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    presets = {
        f"{PRINTER}.json": build_machine(resources / "profiles"),
        f"{FILAMENT}.json": build_filament(resources / "profiles_template/Template"),
        f"{PROCESS}.json": build_process(resources / "profiles_template/Template"),
    }
    for name, data in presets.items():
        (out / name).write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
    with zipfile.ZipFile(out / "Toybox-OrcaSlicer-profile.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
        for name in presets:
            bundle.write(out / name, name)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
