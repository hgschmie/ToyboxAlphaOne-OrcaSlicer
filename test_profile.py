"""Checks for the generated Toybox presets.

Run: ORCA_SRC=<OrcaSlicer checkout> PROFILE_DIR=<output dir> pytest test_profile.py
"""
import json
import os
import re
import zipfile
from pathlib import Path

import pytest

ORCA_SRC = Path(os.environ["ORCA_SRC"])
PROFILE_DIR = Path(os.environ["PROFILE_DIR"])
PRINT_CONFIG = (ORCA_SRC / "src/libslic3r/PrintConfig.cpp").read_text(encoding="utf-8")

PRINTER = "Toybox 0.4 nozzle"
FILAMENT = "Toybox PLA"
PROCESS = "0.30mm Stock @Toybox"

# Keys Orca reads from the JSON envelope rather than from PrintConfig.
ENVELOPE_KEYS = {"type", "name", "from", "inherits", "version", "is_custom_defined",
                 "description"}
# Commands the Toybox firmware list documents as supported.
# M140 is only ever sent as "M140 S0".
FIRMWARE_COMMANDS = {"G0", "G1", "G28", "G90", "G92", "M82", "M84", "M104", "M107", "M109", "M140"}
# Placeholders Orca defines at export time in addition to config keys.
RUNTIME_PLACEHOLDERS = {"max_layer_z"}


def known_keys():
    keys = set(re.findall(r'(?:this->add|add_nullable)\(\s*"([A-Za-z0-9_]+)"', PRINT_CONFIG))
    # Per-axis limits and per-filament retraction overrides are added in loops.
    keys |= {f"machine_max_{kind}_{axis}"
             for kind in ("speed", "acceleration", "jerk") for axis in "xyze"}
    keys |= set(re.findall(r'"(filament_[a-z_]+)"', PRINT_CONFIG))
    return keys


def enum_values(key):
    # The bottom pattern reuses the top pattern's value list.
    key = {"bottom_surface_pattern": "top_surface_pattern"}.get(key, key)
    block = PRINT_CONFIG.split(f'this->add("{key}", coEnum', 1)[1].split("this->add(", 1)[0]
    return set(re.findall(r'enum_values\.(?:push_back|emplace_back)\("([^"]+)"\)', block))


def load(name):
    return json.loads((PROFILE_DIR / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def machine():
    return load(PRINTER)


@pytest.fixture(scope="module")
def filament():
    return load(FILAMENT)


@pytest.fixture(scope="module")
def process():
    return load(PROCESS)


@pytest.mark.parametrize("name", [PRINTER, FILAMENT, PROCESS])
def test_every_key_exists_in_orca(name):
    unknown = set(load(name)) - known_keys() - ENVELOPE_KEYS
    assert not unknown, f"keys Orca would drop: {sorted(unknown)}"


@pytest.mark.parametrize("name,id_key", [(PRINTER, "printer_settings_id"),
                                         (FILAMENT, "filament_settings_id"),
                                         (PROCESS, "print_settings_id")])
def test_import_envelope(name, id_key):
    preset = load(name)
    # Orca picks the preset collection from this id key, and rejects a
    # missing version or an unresolvable "inherits".
    settings_id = preset[id_key]
    assert (settings_id[0] if isinstance(settings_id, list) else settings_id) == name
    assert preset["name"] == name
    assert re.fullmatch(r"\d+\.\d+\.\d+\.\d+", preset["version"])
    assert preset["inherits"] == ""
    assert preset["from"] == "User"


@pytest.mark.parametrize("name", [PRINTER, FILAMENT, PROCESS])
def test_values_are_strings_or_string_lists(name):
    for key, value in load(name).items():
        items = value if isinstance(value, list) else [value]
        assert all(isinstance(item, str) for item in items), key


@pytest.mark.parametrize("name,key", [
    (PRINTER, "gcode_flavor"), (PROCESS, "sparse_infill_pattern"),
    (PROCESS, "top_surface_pattern"), (PROCESS, "bottom_surface_pattern"),
    (PROCESS, "seam_position"), (PROCESS, "brim_type"), (PROCESS, "wall_generator"),
    (PROCESS, "enable_arc_fitting"),
])
def test_enum_values_are_valid(name, key):
    assert load(name)[key] in enum_values(key)


def test_build_volume(machine):
    assert machine["printable_area"] == ["0x0", "80x0", "80x80", "0x80"]
    assert machine["printable_height"] == "90"
    assert machine["nozzle_diameter"] == ["0.4"]


def test_no_commands_the_firmware_misreads(machine, process):
    assert machine["emit_machine_limits_to_gcode"] == "0"
    assert machine["disable_m73"] == "1"
    assert machine["use_relative_e_distances"] == "0"
    assert process["enable_arc_fitting"] == "disabled"
    for key, value in process.items():
        if key.endswith("_acceleration") or key.endswith("_jerk"):
            assert value == "0", f"{key} would emit M204/M205"


def test_no_heated_bed(machine, filament):
    plate_temps = {k: v for k, v in filament.items() if "plate_temp" in k}
    assert plate_temps, "expected bed temperature keys"
    # A dummy 1 C keeps the Orca GUI from rejecting the filament; all equal, so no mid-print M140.
    for key, value in plate_temps.items():
        assert value == ["1"], key
    # The start G-code must set the bed itself, or Orca prepends "M190 S1".
    assert "M140 S0" in list(gcode_commands(machine["machine_start_gcode"]))


def test_filament_matches_stock(filament):
    assert filament["nozzle_temperature"] == ["200"]
    assert filament["nozzle_temperature_initial_layer"] == ["200"]
    assert filament["filament_diameter"] == ["1.75"]
    assert filament["filament_flow_ratio"] == ["0.82"]  # from the flow ratio calibration
    assert filament["fan_min_speed"] == filament["fan_max_speed"] == ["100"]


def test_retraction_matches_captured_stock_job(machine):
    assert machine["retraction_length"][0] == "4.5"
    assert machine["retraction_speed"][0] == machine["deretraction_speed"][0] == "40"
    assert machine["use_firmware_retraction"] == "0"


def test_z_hop_is_a_plain_lift(machine):
    # Spiral and auto lifts can emit G2/G3 arcs, which the firmware does not take.
    assert machine["z_hop"][0] == "0.4"
    assert machine["z_hop_types"] == ["Normal Lift"]
    assert machine["retract_lift_enforce"] == ["All Surfaces"]


def test_presets_are_linked(machine, filament, process):
    assert machine["default_print_profile"] == process["name"]
    assert machine["default_filament_profile"] == [filament["name"]]
    assert filament["compatible_printers"] == [machine["name"]]
    assert process["compatible_printers"] == [machine["name"]]


def test_layer_height_range(machine):
    # 0.05 mm floor from the Createbot Super Mini spec; 0.3 mm is what stock Toybox jobs use.
    assert machine["min_layer_height"] == ["0.05"]
    assert machine["max_layer_height"] == ["0.3"]


def test_layer_height_within_printer_limits(machine, process):
    low, high = float(machine["min_layer_height"][0]), float(machine["max_layer_height"][0])
    assert low <= float(process["layer_height"]) <= high


def test_first_layer_travels_at_full_speed(process):
    assert process["travel_speed"] == "60" and process["initial_layer_travel_speed"] == "100%"


def test_speeds_within_firmware_limits(machine, process):
    limit = float(machine["machine_max_speed_x"][0])
    for key, value in process.items():
        if key.endswith("_speed") and not value.endswith("%"):
            assert float(value) <= limit, key


def gcode_commands(gcode):
    for line in gcode.splitlines():
        code = line.split(";", 1)[0].strip()
        if code:
            yield code


@pytest.mark.parametrize("key", ["machine_start_gcode", "machine_end_gcode"])
def test_custom_gcode_uses_supported_commands(machine, key):
    used = {code.split()[0] for code in gcode_commands(machine[key])}
    assert used <= FIRMWARE_COMMANDS, used - FIRMWARE_COMMANDS


@pytest.mark.parametrize("key", ["machine_start_gcode", "machine_end_gcode"])
def test_custom_gcode_placeholders_exist(machine, key):
    code = "\n".join(gcode_commands(machine[key]))
    names = set(re.findall(r"[a-z][a-z0-9_]{3,}", code))
    assert names, "expected at least one placeholder"
    assert names <= known_keys() | RUNTIME_PLACEHOLDERS, names


def test_start_gcode_order_and_bounds(machine):
    commands = list(gcode_commands(machine["machine_start_gcode"]))
    names = [c.split()[0] for c in commands]
    # Home before any move, and reach temperature before extruding.
    first_move = next(i for i, n in enumerate(names) if n in ("G0", "G1"))
    first_extrude = next(i for i, c in enumerate(commands) if re.search(r"\bE[1-9]", c))
    assert names.index("G28") < first_move
    assert names.index("M109") < first_extrude
    assert "M82" in names and commands[-1] == "G92 E0"
    for command in commands:
        for axis, limit in (("X", 80), ("Y", 80), ("Z", 90)):
            match = re.search(rf"\b{axis}(-?[\d.]+)", command)
            if match and not command.startswith("G28"):
                assert 0 <= float(match.group(1)) <= limit, command


def test_end_gcode_never_lifts_past_the_top(machine):
    end = machine["machine_end_gcode"]
    assert "min(max_layer_z + 5, printable_height)" in end
    names = [c.split()[0] for c in gcode_commands(end)]
    # Same order as the captured stock job: heater off, then park as the very last command.
    assert names.index("G1") < names.index("M104") < names.index("G28")
    # M84 as the last command stalls the next job; directly before the park it is fine.
    assert names[-2:] == ["M84", "G28"]


def test_purge_primes_more_than_the_end_retraction(machine):
    commands = list(gcode_commands(machine["machine_start_gcode"]))
    assert "G1 E4.5 F2400" in commands
    purged = max(float(m.group(1)) for c in commands if (m := re.search(r"\bE([\d.]+)", c)))
    assert purged >= 3 * float(machine["retraction_length"][0])


def test_bundle_holds_exactly_the_three_presets():
    with zipfile.ZipFile(PROFILE_DIR / "Toybox-OrcaSlicer-profile.zip") as bundle:
        assert sorted(bundle.namelist()) == sorted(
            f"{n}.json" for n in (PRINTER, FILAMENT, PROCESS))
        for name in bundle.namelist():
            assert json.loads(bundle.read(name)) == load(name[:-5])
