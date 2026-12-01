"""Tests for first_layer_test.py. Run: pytest test_first_layer_test.py"""
import math

import pytest

from check_gcode import check, parse_line
from first_layer_test import CORNERS, E_PER_MM, LINE_WIDTH, RETRACT, generate, main

CORNER_XY = {"front-right": (80, 0), "back-right": (80, 80), "front-left": (0, 0), "back-left": (0, 80)}
CONTINUOUS = dict(direction="cw", infill_start="back-right")


def moves(text):
    return [params for command, params in filter(None, map(parse_line, text.splitlines())) if command == "G1"]


def xy(section, extruding_only=False):
    return [(m["X"], m["Y"]) for m in moves(section) if "X" in m and ("E" in m or not extruding_only)]


def printing(text):
    return text.split("M106 S255")[1].split("M107")[0]


def section(text, name):
    return text.split(f"; {name}")[1].split("\n; ")[0].split("M107")[0]


@pytest.mark.parametrize("direction", ["ccw", "cw"])
@pytest.mark.parametrize("infill_start", CORNERS)
@pytest.mark.parametrize("purge", [False, True])
def test_every_combination_is_clean_for_the_firmware(direction, infill_start, purge):
    assert check(generate(direction=direction, infill_start=infill_start, purge=purge)) == []


def test_defaults_follow_orca():
    text = generate()
    assert text.count("; wall ") == 2 and "; surface from front-right" in text and "purge line" not in text
    # Counter-clockwise: along the back first, ending at the back right.
    assert xy(section(text, "wall 1")) == [(79.7, 79.7), (0.3, 79.7), (0.3, 0.3), (79.7, 0.3), (79.7, 79.7)]


def test_clockwise_wall_runs_down_the_right_side_first():
    assert xy(section(generate(direction="cw"), "wall 1"))[:2] == [(79.7, 79.7), (79.7, 0.3)]


@pytest.mark.parametrize("walls", [1, 2, 3])
def test_wall_count(walls):
    text = generate(walls=walls)
    assert text.count("; wall ") == walls


@pytest.mark.parametrize("infill_start", CORNERS)
def test_surface_runs_from_the_chosen_corner_to_the_opposite_one(infill_start):
    path = xy(section(generate(infill_start=infill_start), "surface"), extruding_only=True)
    start = CORNER_XY[infill_start]
    assert math.dist(path[0], start) < 5
    assert math.dist(path[-1], (80 - start[0], 80 - start[1])) < 5


def test_size_is_centred_and_covered():
    text = generate(size=(40, 20))
    points = xy(printing(text), extruding_only=True)
    assert (min(x for x, _ in points), max(x for x, _ in points)) == (20.3, 59.7)
    assert (min(y for _, y in points), max(y for _, y in points)) == (30.3, 49.7)
    assert check(text) == []


def test_offset_places_the_front_left_corner():
    text = generate(size=(70, 70), offset=(10, 10))
    points = xy(printing(text), extruding_only=True)
    assert (min(x for x, _ in points), max(x for x, _ in points)) == (10.3, 79.7)
    assert (min(y for _, y in points), max(y for _, y in points)) == (10.3, 79.7)
    assert check(text) == []


@pytest.mark.parametrize("size,offset", [((81, 80), None), ((70, 70), (11, 10)), ((70, 70), (-1, 0)), ((0, 10), None)])
def test_size_and_offset_must_fit_the_bed(size, offset):
    with pytest.raises(ValueError):
        generate(size=size, offset=offset)


def test_continuous_variant_has_no_long_travel_and_no_retraction():
    position, e = (80, 80), 0.0
    for m in moves(printing(generate(**CONTINUOUS))):
        target = (m.get("X", position[0]), m.get("Y", position[1]))
        if "E" in m:
            assert m["E"] >= e
            e = m["E"]
        else:
            assert math.dist(position, target) < 1.5
        position = target


def test_long_travel_is_retracted_lifted_and_uses_the_travel_speed():
    lines = section(generate(travel_speed=30), "surface").splitlines()[1:6]
    e_values = [parse_line(line)[1].get("E") for line in (lines[0], lines[4])]
    assert e_values[1] - e_values[0] == pytest.approx(RETRACT)
    assert lines[1] == "G1 Z0.7 F1800" and lines[2].endswith("F1800") and lines[3] == "G1 Z0.3"


def test_purge_line_matches_the_profile_and_e_carries_on():
    text = generate(purge=True)
    assert "G1 X75 Y3 E9.5 F900" in text and "G1 X5 Y2 E14.5 F900" in text and "prime in place" not in text
    e_values = [m["E"] for m in moves(printing(text)) if "E" in m]
    assert e_values[0] == pytest.approx(14.5 - RETRACT) and e_values[1] == pytest.approx(14.5)


def test_settle_moves_y_forward_and_back_before_priming():
    text = generate(settle=True)
    assert text.index("G1 Y40 F1800") < text.index("G1 Y80 F1800") < text.index("prime in place")
    assert "settle:" not in generate() and check(text) == []
    assert printing(text) == printing(generate())


def test_flow_ratio_scales_extrusion():
    def total(flow):
        text = generate(flow=flow, **CONTINUOUS)
        return max(m["E"] for m in moves(printing(text)) if "E" in m) - (RETRACT + 1)
    assert total(0.8) == pytest.approx(0.8 * total(1.0), rel=1e-4)
    # Roughly the square's area divided by the line width, in filament length.
    assert total(1.0) == pytest.approx(80 * 80 / LINE_WIDTH * E_PER_MM, rel=0.05)


def test_main_passes_the_options_through(tmp_path):
    out = tmp_path / "sub" / "layer.gcode"
    assert main([str(out), "--size", "60x40", "--offset", "5x30", "--walls", "3", "--direction", "cw", "--infill-start", "back-left", "--purge", "--flow", "0.9", "--travel-speed", "30", "--settle"]) == 0
    assert out.read_text() == generate((60, 40), 3, "cw", "back-left", True, 0.9, 30, True, (5, 30))


def test_main_rejects_an_area_outside_the_bed(tmp_path):
    with pytest.raises(SystemExit):
        main([str(tmp_path / "layer.gcode"), "--size", "70x70", "--offset", "11x10"])
    assert not (tmp_path / "layer.gcode").exists()
