"""Tests for limit_test.py. Run: pytest test_limit_test.py"""
import pytest

from check_gcode import check, parse_line
from limit_test import LAYER_Z, RETRACT, generate, main


def moves(text):
    return [params for command, params in filter(None, map(parse_line, text.splitlines())) if command == "G1"]


def test_job_is_clean_for_the_firmware():
    assert check(generate(), max_x=80, max_y=80) == []


@pytest.mark.parametrize("max_x,max_y", [(80, 80), (76, 80)])
def test_rulers_reach_exactly_the_limits(max_x, max_y):
    text = generate(max_x, max_y)
    assert max(m["X"] for m in moves(text) if "X" in m) == max_x
    assert max(m["Y"] for m in moves(text) if "Y" in m) == max_y
    assert check(text, max_x=max_x, max_y=max_y) == []


def test_single_layer_and_y_ruler_before_x_ruler():
    text = generate()
    assert text.index("; Y ruler, 50 to 80 mm") < text.index("; X ruler, 50 to 80 mm")
    printing = [m for m in moves(text.split("; Y ruler")[1]) if "Z" in m]
    assert [m["Z"] for m in printing] == [LAYER_Z + 5]  # only the final lift


def test_ticks_run_outward_every_2mm():
    x_ruler = generate().split("; X ruler, 50 to 80 mm")[1]
    ticks = [m["X"] for m in moves(x_ruler) if m.get("Y") in (25, 30) and "E" in m]
    assert ticks == list(range(50, 81, 2))


def test_extrusion_never_goes_backwards_beyond_a_retract():
    e_values = [m["E"] for m in moves(generate().split("M106")[1].split("M107")[0]) if "E" in m]
    assert all(later >= earlier - RETRACT - 0.0001 for earlier, later in zip(e_values, e_values[1:]))
    assert e_values[-1] == max(e_values)


def test_min_x_ruler_runs_down_past_zero_and_comes_last():
    text = generate(min_x=-10)
    assert text.index("; X ruler, 50 to 80 mm") < text.index("; X ruler, 20 to -10 mm")
    ticks = [m["X"] for m in moves(text.split("; X ruler, 20 to -10 mm")[1]) if m.get("Y") in (25, 30) and "E" in m]
    assert ticks == list(range(20, -11, -2))
    assert len(check(text)) > 0 and check(text, min_x=-10) == []


def test_main_writes_the_file(tmp_path):
    out = tmp_path / "sub" / "limit.gcode"
    assert main([str(out)]) == 0
    assert out.read_text() == generate()
