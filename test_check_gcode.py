"""Tests for check_gcode.py. Run: pytest test_check_gcode.py"""
import pytest

from check_gcode import check, main, parse_line

CLEAN = """\
; header comment
M104 S210
G90
M82
G28 ; home
G1 Z5 F600
M109 S210
G92 E0
G1 X5 Y3 F3000
G1 X65 Y3 E5 F900
G1 X80 Y80 Z90 E6
M106 S255
G28 X Y
M104 S0
M84
"""


def test_clean_file_has_no_problems():
    assert check(CLEAN) == []


def test_parse_line_ignores_comments_and_blanks():
    assert parse_line("; M205 X8") is None
    assert parse_line("   ") is None
    assert parse_line("g1 x1.5 Y-2 E.3 ; move") == ("G1", {"X": 1.5, "Y": -2.0, "E": 0.3})


@pytest.mark.parametrize("command", ["M201 X1000", "M203 X100", "M204 S500", "M205 X8",
                                     "M73 P10", "M83", "G2 X1 Y1 I1 J0", "G3 X1 Y1 I1 J0",
                                     "G29", "M900 K0.02"])
def test_forbidden_commands_are_reported(command):
    problems = check(CLEAN + command + "\n")
    assert len(problems) == 1 and command in problems[0]


def test_forbidden_command_inside_comment_is_ignored():
    assert check(CLEAN + "; M205 X8 Y8\n") == []


@pytest.mark.parametrize("line,ok", [("M140 S0", True), ("M190 S0", True),
                                     ("M140 S60", False), ("M190 S55", False)])
def test_bed_heating(line, ok):
    assert (check(CLEAN + line + "\n") == []) is ok


@pytest.mark.parametrize("line,ok", [("M104 S245", True), ("M109 S246", False)])
def test_hotend_limit(line, ok):
    assert (check(CLEAN + line + "\n") == []) is ok


@pytest.mark.parametrize("line", ["G1 X80.5 Y10", "G1 X10 Y80.2", "G1 Z90.3", "G0 X-1 Y5"])
def test_moves_outside_the_bed_are_reported(line):
    problems = check(CLEAN + line + "\n")
    assert len(problems) == 1 and "outside" in problems[0]


def test_custom_limits_allow_wider_bed():
    assert check(CLEAN + "G1 X85 Y10\n", max_x=90) == []


def test_negative_x_needs_min_x():
    assert len(check(CLEAN + "G1 X-5 Y10\n")) == 1
    assert check(CLEAN + "G1 X-5 Y10\n", min_x=-10) == []


def test_move_before_homing_is_reported_once():
    problems = check("G1 X5 Y5\nG1 X6 Y6\nG28\n")
    assert len(problems) == 1 and "before homing" in problems[0]


def test_extrusion_only_move_before_homing_is_fine():
    assert check("G1 E-2 F2400\nG28\nG1 X5\n") == []


def test_main_exit_codes(tmp_path, capsys):
    good, bad = tmp_path / "good.gcode", tmp_path / "bad.gcode"
    good.write_text(CLEAN)
    bad.write_text(CLEAN + "M205 X8\n")
    assert main([str(good)]) == 0
    assert "clean" in capsys.readouterr().out
    assert main([str(bad)]) == 1
    assert "1 problem(s)" in capsys.readouterr().out
