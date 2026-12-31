"""Block programs: the Python made from their blocks, and running it."""

import ast
import itertools
import keyword
import time

import pytest

from ugot_simulator import block_programs, block_watch
from ugot_simulator.block_programs import (
    BLOCKS,
    EXPRESSIONS,
    LONGEST_NAME,
    MOST_NESTED,
    MOST_NESTED_VALUES,
    BlockError,
    BlockRunner,
    Program,
    program_for,
    python_for,
)

ADDRESS = "127.0.0.1"

# Longer than a small program takes to start and end, in seconds.
TIMEOUT_S = 20

MORE = {"type": "compare", "fields": {"sign": "more"}, "values": {"a": 1, "b": 2}}

# What each of `BLOCKS` and `EXPRESSIONS` takes, in its fields and gaps.
PARTS = {
    "wait": {"seconds": 0.5},
    "repeat": {"times": 3},
    "forever": {},
    "count": {"name": "i", "step": 1, "first": 1, "last": 10},
    "if": {"test": MORE},
    "if_else": {"test": MORE},
    "wait_until": {"test": MORE},
    "repeat_until": {"test": MORE},
    "break_loop": {},
    "set": {"name": "x", "value": 5},
    "change": {"name": "x", "value": -1},
    "call": {"name": "dance"},
    "drive": {"direction": "backward", "speed": 40},
    "drive_for": {"direction": "forward", "speed": 40, "amount": 20, "unit": "cm"},
    "turn": {"turn": "right", "speed": 90},
    "turn_for": {"turn": "left", "speed": 90, "amount": 45, "unit": "deg"},
    "shift": {"angle": -90, "speed": 20},
    "shift_for": {"angle": 90, "speed": 20, "amount": 2, "unit": "s"},
    "stop": {},
    "exit": {},
    "sum": {"sum": "add", "a": 1, "b": 2},
    "random": {"a": 1, "b": 6},
    "compare": {"sign": "at_least", "a": 1, "b": 2},
    "both_or_either": {"which": "or", "a": MORE, "b": MORE},
    "not": {"a": MORE},
    "working": {"working": "sqrt", "a": 9},
    "most_or_least": {"which": "max", "a": 1, "b": 2},
    "variable": {"name": "x"},
    "distance": {"sensor": "21"},
    "distance_is": {"sensor": "21", "sign": "less", "cm": 8},
}

# The Python each makes, without its comment.
BLOCK_PYTHON = {
    "wait": "time.sleep(0.5)",
    "repeat": "for _ in range(3):\n    pass",
    "forever": "while True:\n    time.sleep(0.1)",
    "count": "for i in range(1, 11):\n    pass",
    "if": "if 1 > 2:\n    pass",
    "if_else": "if 1 > 2:\n    pass\nelse:\n    pass",
    "wait_until": "while not 1 > 2:\n    time.sleep(0.05)",
    "repeat_until": "while not 1 > 2:\n    time.sleep(0.1)",
    "set": "x = 5",
    "change": "x += -1",
    "call": "dance()",
    "drive": "got.mecanum_move_speed(1, 40)",
    "drive_for": "got.mecanum_move_speed_times(0, 40, 20, 1)",
    "turn": "got.mecanum_turn_speed(3, 90)",
    "turn_for": "got.mecanum_turn_speed_times(2, 90, 45, 2)",
    "shift": "got.mecanum_translate_speed(-90, 20)",
    "shift_for": "got.mecanum_translate_speed_times(90, 20, 2, 0)",
    "stop": "got.mecanum_stop()",
    "exit": "sys.exit()",
}
EXPRESSION_PYTHON = {
    "sum": "1 + 2",
    "random": "random.randint(1, 6)",
    "compare": "1 >= 2",
    "both_or_either": "1 > 2 or 1 > 2",
    "not": "not 1 > 2",
    "working": "math.sqrt(9)",
    "most_or_least": "max(1, 2)",
    "variable": "x",
    "distance": "got.read_distance_data(21)",
    "distance_is": "got.read_distance_data(21) < 8",
}

DANCE = {"name": "dance", "body": []}


def block(kind: str, body: list | None = None, **parts) -> dict:
    """Returns a block as the page sends it, with `PARTS` but `parts`."""
    known = BLOCKS.get(kind) or EXPRESSIONS[kind]
    parts = {**PARTS[kind], **parts}
    made = {
        "type": kind,
        "fields": {name: parts[name] for name in parts if name not in known.values},
        "values": {name: parts[name] for name in parts if name in known.values},
    }
    return made if body is None else {**made, "body": body}


def made(value: dict) -> str:
    """Returns the Python for a block that goes in a gap."""
    if EXPRESSIONS[value["type"]].truth:
        line = python_for([block("if", test=value)], ADDRESS).splitlines()[-2]
        return line.removeprefix("if ").removesuffix(":")
    line = python_for([block("set", name="out", value=value)], ADDRESS)
    return line.splitlines()[-1].removeprefix("out = ")


def test_every_block_makes_its_python():
    assert BLOCKS.keys() == BLOCK_PYTHON.keys() | {"break_loop"}
    for kind, expected in BLOCK_PYTHON.items():
        python = python_for([block(kind)], ADDRESS, [DANCE])
        assert python.split("  #")[0].rstrip().endswith("\n\n" + expected), kind
        compile(python, "program", "exec")


def test_every_value_makes_its_python():
    assert EXPRESSIONS.keys() == EXPRESSION_PYTHON.keys()
    assert PARTS.keys() == BLOCKS.keys() | EXPRESSIONS.keys()
    for kind, expected in EXPRESSION_PYTHON.items():
        assert made(block(kind)) == expected


def test_sums_inside_sums_keep_their_order():
    signs = {
        "add": lambda a, b: a + b,
        "subtract": lambda a, b: a - b,
        "multiply": lambda a, b: a * b,
        "divide": lambda a, b: a / b,
        "remainder": lambda a, b: a % b,
        "power": lambda a, b: a**b,
    }
    for outer, inner in itertools.product(signs, repeat=2):
        within = block("sum", sum=inner, a=-3, b=2)
        value = signs[inner](-3, 2)
        left = made(block("sum", sum=outer, a=within, b=2))
        assert eval(left) == signs[outer](value, 2), left
        right = made(block("sum", sum=outer, a=5, b=within))
        assert eval(right) == signs[outer](5, value), right
    assert eval(made(block("working", working="sq", a=-3))) == 9


def test_and_or_and_not_keep_their_order():
    truths = {value: block("compare", sign="less", a=0, b=value) for value in (0, 1)}
    for a, b, c in itertools.product(truths, repeat=3):
        either = block("both_or_either", which="or", a=truths[a], b=truths[b])
        both = block("both_or_either", which="and", a=either, b=truths[c])
        assert eval(made(both)) == ((a or b) and c)
        assert eval(made(block("not", a=both))) == (not ((a or b) and c))


def test_counting_includes_its_end():
    for first, last, step, expected in (
        (1, 3, 1, [1, 2, 3]),
        (3, 1, -1, [3, 2, 1]),
        (0, 10, 5, [0, 5, 10]),
        (-1, block("sum", a=0, b=1.2), 1, [-1, 0, 1]),
    ):
        script = [block("count", first=first, last=last, step=step)]
        header = python_for(script, ADDRESS).splitlines()[-2]
        assert list(eval(header.split(" in ")[1].rstrip(":"))) == expected
    with pytest.raises(BlockError, match="step"):
        python_for([block("count", step=0)], ADDRESS)


def test_what_a_sum_comes_to_fits_the_call():
    half = block("sum", sum="divide", a=5, b=2)
    line = python_for([block("drive", speed=half)], ADDRESS).splitlines()[-1]
    assert line.startswith("got.mecanum_move_speed(1, round(5 / 2))")
    line = python_for([block("wait", seconds=half)], ADDRESS).splitlines()[-1]
    assert line == "time.sleep(max(0, 5 / 2))"
    assert made(block("random", a=6, b=-1)) == "random.randint(-1, 6)"


def test_functions_change_the_programs_variables():
    script = [block("set", name="x", value=1), block("call"), block("call")]
    dance = {"name": "dance", "body": [block("change", name="x", value=2)]}
    python = python_for(script, ADDRESS, [dance])
    names: dict = {}
    # From its variables on, without the robot.
    exec(python.split(f"got.initialize('{ADDRESS}')")[1], names)  # noqa: S102
    assert names["x"] == 5


def test_functions_need_one_definition():
    with pytest.raises(BlockError, match="no “define dance”"):
        python_for([block("call")], ADDRESS)
    with pytest.raises(BlockError, match="two “define dance”"):
        python_for([], ADDRESS, [DANCE, DANCE])
    for functions in (None, {}, ["dance"], [{"name": "dance"}], [{**DANCE, "x": 1}]):
        with pytest.raises(BlockError):
            python_for([], ADDRESS, functions)


def test_break_loop_needs_a_loop():
    leave = block("break_loop")
    inside = block("repeat", [block("if", [leave])])
    compile(python_for([inside], ADDRESS), "program", "exec")
    for script, functions in (
        ([block("if", [leave])], []),
        ([block("repeat", [block("call")])], [{"name": "dance", "body": [leave]}]),
    ):
        with pytest.raises(BlockError, match="inside a loop"):
            python_for(script, ADDRESS, functions)


def test_any_name_a_student_types_is_only_a_name():
    said = [
        "my speed",
        "my-speed",
        "my_speed",
        "got",
        "time",
        "range",
        "while",
        "True",
        "None",
        "_",
        "__class__",
        "2 fast",
        "²",
        "速度",
        "ﬁ",
        "fi",
        "😀",
        "x\nimport os",
        "x = 1; import os",
        "' + chr(39) * 3 + '",
        "x" * LONGEST_NAME,
    ]
    python = python_for([block("set", name=name) for name in said], ADDRESS)
    tree = ast.parse(python)
    names = [n.targets[0].id for n in tree.body if isinstance(n, ast.Assign)][1:]
    # Each is given 0, then 5.
    assert names[: len(said)] == names[len(said) :]
    assert len(set(names)) == len(said)
    assert not {"got", "time", "range"} & set(names)
    assert not any(map(keyword.iskeyword, names))
    assert len([n for n in tree.body if isinstance(n, ast.Import)]) == 0
    for name in ("", "x" * (LONGEST_NAME + 1), None, 3, ["x"]):
        with pytest.raises(BlockError, match="name"):
            python_for([block("set", name=name)], ADDRESS)


def test_gaps_take_only_what_fits():
    with pytest.raises(BlockError, match="empty gap"):
        python_for([{"type": "if", "fields": {}, "values": {}}], ADDRESS)
    for wrong in (
        block("if", test=1),
        block("if", test=True),
        block("if", test=block("variable")),
        block("set", value=MORE),
        block("set", value="1"),
        block("set", value={"type": "exec"}),
        block("set", value=block("wait")),
        block("set", value=block("distance", sensor="22")),
    ):
        with pytest.raises(BlockError):
            python_for([wrong], ADDRESS)


def test_the_deepest_sums_are_python():
    value: dict = block("variable")
    for _ in range(MOST_NESTED_VALUES - 1):
        value = block("random", a=value, b=1)
    compile(python_for([block("set", value=value)], ADDRESS), "program", "exec")
    for _ in range(MOST_NESTED_VALUES):
        value = block("working", a=value)
    with pytest.raises(BlockError, match="Sums"):
        python_for([block("set", value=value)], ADDRESS)


def test_a_program_is_ordinary_python():
    script = [block("repeat", [block("drive_for"), block("turn_for")]), block("wait")]
    assert python_for(script, ADDRESS) == (
        "import time\n"
        "\n"
        "from ugot import ugot\n"
        "\n"
        "got = ugot.UGOT()\n"
        "got.initialize('127.0.0.1')\n"
        "\n"
        "for _ in range(3):\n"
        "    got.mecanum_move_speed_times(0, 40, 20, 1)"
        "  # Forward, 40 cm/s, for 20 cm.\n"
        "    got.mecanum_turn_speed_times(2, 90, 45, 2)  # Left, 90°/s, for 45°.\n"
        "time.sleep(0.5)\n"
    )


def test_empty_loops_and_the_deepest_are_python():
    script: list = []
    for _ in range(MOST_NESTED):
        script = [block("repeat", script)]
    for each in ([], [block("forever", [])], [block("repeat")], script):
        compile(python_for(each, ADDRESS), "program", "exec")
    with pytest.raises(BlockError, match="deep"):
        python_for([block("repeat", script)], ADDRESS)


@pytest.mark.parametrize(
    "script",
    [
        None,
        {},
        ["wait"],
        [{"type": "exec"}],
        [{"type": ["wait"]}],
        [{"type": "wait"}],
        [{"type": "wait", "values": {"seconds": 1, "code": "x"}}],
        [{"type": "stop", "fields": {"code": "x"}}],
        [block("wait", seconds="__import__('os')")],
        [block("wait", seconds=True)],
        [block("wait", seconds=float("nan"))],
        [block("wait", seconds=float("inf"))],
        [block("wait", seconds=-1)],
        [block("drive", speed=40.5)],
        [block("drive", speed=81)],
        [block("drive", direction="0)\nimport os")],
        [block("drive", direction=["forward"])],
        [block("repeat", {"type": "wait"})],
    ],
)
def test_anything_but_known_blocks_is_refused(script):
    with pytest.raises(BlockError):
        python_for(script, ADDRESS)


def test_whole_numbers_sent_as_fractions_are_whole():
    assert "range(2)" in python_for([block("repeat", times=2.0)], ADDRESS)


def test_the_address_is_only_ever_text():
    python = python_for([], "'); import os #")
    calls = [n for n in ast.walk(ast.parse(python)) if isinstance(n, ast.Import)]
    assert not calls


@pytest.fixture
def runner():
    """Returns a runner, and the list it adds to as it stops the robot."""
    stops: list[None] = []
    runner = BlockRunner(lambda: stops.append(None))
    yield runner, stops
    runner.close()


def wait_for(runner: BlockRunner, state: str) -> dict:
    """Waits until the program's state is `state`, and returns its message."""
    deadline = time.monotonic() + TIMEOUT_S
    while (message := runner.message()[1])["state"] != state:
        assert time.monotonic() < deadline, f"still {message}"
        time.sleep(0.02)
    return message


def test_a_program_that_ends_leaves_the_robot_to_its_sdk(runner):
    runner, stops = runner
    assert runner.message() == (0, {"state": "idle", "error": None})
    runner.run(Program("print('°')", {}))
    assert wait_for(runner, "finished")["error"] is None
    runner.stop()
    assert not stops


def test_a_program_that_fails_says_why(runner):
    runner, _ = runner
    runner.run(Program("raise ValueError('no robot')", {}))
    assert "ValueError: no robot" in wait_for(runner, "failed")["error"]


def test_stopping_ends_the_process_then_stops_the_robot(runner, tmp_path):
    runner, stops = runner
    beat = tmp_path / "beat"
    python = (
        "import time\n"
        "while True:\n"
        f"    open({str(beat)!r}, 'a').write('.')\n"
        "    time.sleep(0.01)\n"
    )
    runner.run(Program(python, {}))
    deadline = time.monotonic() + TIMEOUT_S
    while not beat.exists():
        assert time.monotonic() < deadline
        time.sleep(0.02)
    runner.stop()
    beats = beat.stat().st_size
    assert runner.message()[1]["state"] == "stopped"
    assert len(stops) == 1
    time.sleep(0.2)
    assert beat.stat().st_size == beats


def test_a_programs_variables_are_seen_as_it_runs(runner):
    runner, _ = runner
    python = (
        "import time\nlaps = 0\nwhile laps < 3:\n"
        "    time.sleep(0.4)\n    laps += 1\nprint('laps')\n"
    )
    runner.run(Program(python, {"my laps": "laps", "never": "never"}))
    seen = []
    while runner.message()[1]["state"] == "running":
        if (values := runner.values()) and values not in seen:
            seen.append(values)
        time.sleep(0.01)
    # The last as it ended, however soon after it changed.
    assert runner.message()[1] == {"state": "finished", "error": None}
    assert runner.values() == {"my laps": "3"}
    assert [each["my laps"] for each in seen][:3] == ["0", "1", "2"]
    runner.run(Program("pass", {}))
    wait_for(runner, "finished")
    assert runner.values() == {}


def test_each_line_knows_the_block_that_made_it():
    script = [
        {**block("repeat", [{**block("stop"), "id": "stop"}]), "id": "repeat"},
        {**block("if_else"), "id": "if"},
        {**block("wait_until"), "id": "until"},
        {**block("call"), "id": "call"},
    ]
    dance = {"name": "dance", "body": [{**block("change"), "id": "change"}]}
    program = program_for(script, ADDRESS, [dance])
    lines = program.python.splitlines()
    assert len(lines) == len(program.blocks)
    made = [
        (line.strip(), by) for line, by in zip(lines, program.blocks, strict=True) if by
    ]
    assert made == [
        ("x += -1", "change"),
        ("for _ in range(3):", "repeat"),
        ("got.mecanum_stop()", "stop"),
        ("if 1 > 2:", "if"),
        ("pass", "if"),
        ("else:", "if"),
        ("pass", "if"),
        ("while not 1 > 2:", "until"),
        ("time.sleep(0.05)", "until"),
        ("dance()", "call"),
    ]
    with pytest.raises(BlockError):
        python_for([{**block("stop"), "id": 3}], ADDRESS)


def test_the_block_thats_running_is_known(runner):
    runner, _ = runner
    pause = {**block("wait", seconds=0.4), "id": "in dance"}
    dance = {"name": "dance", "body": [pause]}
    first = {**block("wait", seconds=0.4), "id": "first"}
    script = [first, {**block("call"), "id": "call"}, {**first, "id": "last"}]
    program = program_for(script, ADDRESS, [dance])
    # Without the robot, on lines of the same numbers.
    python = program.python.replace("from ugot import ugot", "")
    python = python.replace("got = ugot.UGOT()", "").replace(
        f"got.initialize('{ADDRESS}')", ""
    )
    runner.run(program._replace(python=python))
    seen: list[str | None] = []
    while runner.message()[1]["state"] == "running":
        if (at := runner.block()) not in seen[-1:]:
            seen.append(at)
        time.sleep(0.01)
    assert [each for each in seen if each] == ["first", "in dance", "last"]
    assert runner.message()[1]["state"] == "finished"
    assert runner.block() is None

    runner.run(program._replace(python=python))
    deadline = time.monotonic() + TIMEOUT_S
    while runner.block() is None:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    runner.stop()
    assert runner.block() is None


def test_a_program_that_fails_still_shows_its_variables(runner):
    runner, _ = runner
    runner.run(Program("x = 5\nx / 0", {"x": "x"}))
    assert "ZeroDivisionError" in wait_for(runner, "failed")["error"]
    assert runner.values() == {"x": "5"}


def test_a_program_that_exits_has_finished(runner):
    runner, _ = runner
    runner.run(Program("import sys\nx = 1\nsys.exit()", {"x": "x"}))
    assert wait_for(runner, "finished")["error"] is None
    assert runner.values() == {"x": "1"}


def test_values_are_shown_as_a_student_reads_them():
    for value, expected in (
        (3, "3"),
        (-2.5, "-2.5"),
        (0.1 + 0.2, "0.3"),
        (6 / 2, "3"),
        (10**20, "1e+20"),
        (float("inf"), "inf"),
        (10**5000, "too large to show"),
        ((-8) ** 0.5, None),
    ):
        text = block_watch.shown(value)
        assert expected is None or text == expected
        assert text


def test_a_program_knows_its_variables_by_the_students_names():
    script = [block("set", name="time"), block("set", name="my speed")]
    program = program_for(script, ADDRESS, [DANCE])
    assert program.variables == {"time": "time_2", "my speed": "my_speed"}
    assert program.python == python_for(script, ADDRESS, [DANCE])


def test_running_again_stops_the_last_program(runner):
    runner, stops = runner
    runner.run(Program("import time; time.sleep(60)", {}))
    runner.run(Program("pass", {}))
    wait_for(runner, "finished")
    assert len(stops) == 1


def test_a_program_stops_once_its_last_page_has_gone(runner, monkeypatch):
    monkeypatch.setattr(block_programs, "PAGE_GONE_S", 0.3)
    runner, stops = runner
    runner.page_opened()
    runner.run(Program("import time; time.sleep(60)", {}))
    # As a page reloading.
    runner.page_closed()
    runner.page_opened()
    time.sleep(0.6)
    assert runner.message()[1]["state"] == "running"
    runner.page_closed()
    wait_for(runner, "stopped")
    assert len(stops) == 1


def test_a_closed_runner_runs_nothing(runner):
    runner, _ = runner
    runner.close()
    runner.run(Program("pass", {}))
    assert runner.message()[1]["state"] == "idle"
