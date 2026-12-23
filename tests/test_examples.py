"""The student programs in `examples/`, run against the simulator as a
student runs them: each `.py` file with Python, and the notebook's cells
one at a time in a Jupyter kernel. Each connects to the test's
`simulator_address` in place of `STUDENT_ADDRESS`, as
ARCHITECTURE.md › Design goals allows.
"""

import json
import logging
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpecManager

from ugot_simulator import mecanum
from ugot_simulator.arena_file import default_arena, load_arena
from ugot_simulator.simulation import ARM_UPRIGHT, WHEELS_STILL, Simulation

EXAMPLES = Path(__file__).parent.parent / "examples"
NOTEBOOK = EXAMPLES / "drive_in_a_notebook.ipynb"


def from_start(
    ahead_cm: float, right_cm: float, turned_deg: float
) -> tuple[float, float, float]:
    """Returns the pose `ahead_cm` ahead of the default arena's start and
    `right_cm` to its right, turned `turned_deg` left from it, as
    `FINAL_POSES` gives one.
    """
    start = default_arena().start
    forward_x, forward_y = start.forward()
    right_x, right_y = start.right()
    return (
        start.x_cm + ahead_cm * forward_x + right_cm * right_x,
        start.y_cm + ahead_cm * forward_y + right_cm * right_y,
        start.heading_deg + turned_deg,
    )


# The arena each `.py` example is started in, by its docstring, unless
# it's the default arena.
ARENAS = {
    "find_faces.py": EXAMPLES / "arenas" / "faces.json",
    "follow_arms.py": EXAMPLES / "arenas" / "arms.json",
    "follow_signs.py": EXAMPLES / "arenas" / "signs.json",
    "pick_and_place.py": EXAMPLES / "arenas" / "pick-and-place.json",
    "rock_paper_scissors.py": EXAMPLES / "arenas" / "hands.json",
}

# The model each `.py` example is for, by its docstring, unless it's the
# one the simulator starts as.
MODELS = {
    "move_arm.py": mecanum.ARM_MODEL,
    "pick_and_place.py": mecanum.ARM_MODEL,
}

# Where each `.py` example leaves the robot, started in its arena: x
# and y in centimetres, and the heading in degrees, which
# counts whole turns, as `Pose.heading_deg` does. Examples that make
# fixed moves are given `from_start`, so they hold wherever the arena
# starts the robot; those that steer by what the camera sees depend on
# the arena's layout.
FINAL_POSES = {
    "drive_square.py": from_start(0, 0, -360),
    "find_faces.py": (60, 60, 360),
    "find_colour.py": (131.6, 173.3, 12.9),
    "find_tag.py": (264.0, 116.0, -83.3),
    "follow_arms.py": (77.1, 87, 0),
    "follow_signs.py": (140, 190, 0),
    "follow_line.py": (117.5, 57.9, 249.8),
    "move_arm.py": from_start(0, 0, 0),
    "pick_and_place.py": (100, 90, 0),
    "rock_paper_scissors.py": (70, 70, 360),
    "strafe_and_arc.py": from_start(28.6, 1.4, 90),
    "wheel_motors.py": from_start(25.1, 0, 73.8),
}
# Where the `.py` examples that move the arm leave its joints, in degrees.
FINAL_ARMS = {"move_arm.py": (0, 90, -90), "pick_and_place.py": (0, 45, -45)}
# Where those that move props leave them: each one's index in the arena's
# `props`, and its x and y in centimetres.
FINAL_PROPS = {"pick_and_place.py": ((0, 85.3, 61), (1, 100, 109.5))}
# The examples time continuous moves with `time.sleep()`, so where
# they end varies with how promptly their requests arrive, most on slow
# CI runners. The tolerances leave room for that, and stay well under
# what a move in the wrong direction or a missing move ends off by.
POSITION_TOLERANCE_CM = 5
HEADING_TOLERANCE_DEG = 10

# The address the examples connect to, as students' programs do.
STUDENT_ADDRESS = "127.0.0.1"

# Longer than any example or notebook cell takes, in seconds.
TIMEOUT_S = 60

# How often `watching_for_blocks` looks, in seconds.
BLOCK_CHECK_S = 0.02


@contextmanager
def watching_for_blocks(simulation: Simulation) -> Iterator[threading.Event]:
    """Returns an event that's set once a wall, obstacle, prop or card is
    seen to block the robot while the `with` block runs. `Snapshot.blocked`
    alone says so only while the robot still moves against it.
    """
    blocked = threading.Event()
    done = threading.Event()

    def watch() -> None:
        while not done.wait(BLOCK_CHECK_S):
            if simulation.snapshot().blocked:
                blocked.set()

    watcher = threading.Thread(target=watch, daemon=True)
    watcher.start()
    try:
        yield blocked
    finally:
        done.set()
        watcher.join()


def at_address(program: str, address: str) -> str:
    """Returns `program` connecting to `address`, in place of the
    examples' `STUDENT_ADDRESS`.
    """
    connect = f'got.initialize("{STUDENT_ADDRESS}")'
    assert program.count(connect) == 1, f"the program doesn't call {connect} once"
    return program.replace(connect, f'got.initialize("{address}")')


def run_example(name: str, address: str, folder: Path) -> subprocess.CompletedProcess:
    """Runs the example `name` connecting to `address`, from a copy in
    `folder`.
    """
    program = folder / name
    program.write_text(
        at_address((EXAMPLES / name).read_text(encoding="utf-8"), address),
        encoding="utf-8",
    )
    return subprocess.run(
        [sys.executable, program],
        capture_output=True,
        text=True,
        timeout=TIMEOUT_S,
        check=False,
    )


def warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_every_example_is_tested():
    examples = {p.name for p in EXAMPLES.iterdir() if p.suffix in (".py", ".ipynb")}
    assert examples == {*FINAL_POSES, NOTEBOOK.name}


@pytest.mark.slow
@pytest.mark.parametrize("name", FINAL_POSES)
def test_example_ends_where_expected_and_stopped(
    name, start_simulation, simulator_address, tmp_path, caplog, request
):
    # `face_recognition_add_name` uploads a photo to
    # `fake_robot.PICTURE_PORT`.
    if name == "find_faces.py":
        request.getfixturevalue("picture_server")
    simulation = start_simulation(
        load_arena(ARENAS[name])[0] if name in ARENAS else None,
        model=MODELS.get(name, mecanum.MODELS[0]),
    )
    with watching_for_blocks(simulation) as blocked:
        result = run_example(name, simulator_address, tmp_path)

    assert result.returncode == 0, result.stderr
    assert not blocked.is_set()
    snapshot = simulation.snapshot()
    x_cm, y_cm, heading_deg = FINAL_POSES[name]
    assert (snapshot.pose.x_cm, snapshot.pose.y_cm) == pytest.approx(
        (x_cm, y_cm), abs=POSITION_TOLERANCE_CM
    )
    assert snapshot.pose.heading_deg == pytest.approx(
        heading_deg, abs=HEADING_TOLERANCE_DEG
    )
    assert snapshot.motion.wheel_rpm == WHEELS_STILL
    assert snapshot.arm_deg == FINAL_ARMS.get(name, ARM_UPRIGHT)
    assert snapshot.held_prop is None
    assert len(snapshot.moved_props) == len(FINAL_PROPS.get(name, ()))
    for moved, expected in zip(
        snapshot.moved_props, FINAL_PROPS.get(name, ()), strict=True
    ):
        assert moved == pytest.approx(expected, abs=1)
    assert warnings(caplog) == []


@pytest.mark.parametrize(
    "path", sorted(EXAMPLES.glob("*.ipynb")), ids=lambda path: path.name
)
def test_notebook_is_saved_without_outputs_or_local_details(path):
    """Editors save their kernel's name, the Python version and each
    cell's outputs into a notebook they run; students get it clean.
    """
    notebook = json.loads(path.read_text(encoding="utf-8"))

    assert notebook["metadata"] == {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {"name": "python"},
    }
    for cell in notebook["cells"]:
        assert cell["metadata"] == {}, cell["id"]
        if cell["cell_type"] == "code":
            assert cell["outputs"] == [], cell["id"]
            assert cell["execution_count"] is None, cell["id"]


@pytest.fixture
def kernel():
    """Starts ipykernel's own kernel, run by this Python, and returns a
    client for it. Without `kernel_dirs`, a `python3` kernel installed
    on this computer would be used instead, with another Python.
    """
    manager = KernelManager(
        kernel_name="python3", kernel_spec_manager=KernelSpecManager(kernel_dirs=[])
    )
    manager.start_kernel()
    client = manager.client()
    client.start_channels()
    try:
        client.wait_for_ready(timeout=TIMEOUT_S)
        yield client
    finally:
        client.stop_channels()
        # Killed, so the SDK's cleanup sends nothing as the test ends.
        manager.shutdown_kernel(now=True)


def run_cell(kernel, source: str) -> None:
    reply = kernel.execute_interactive(
        source, timeout=TIMEOUT_S, output_hook=lambda message: None
    )
    content = reply["content"]
    assert content["status"] == "ok", f"{content['ename']}: {content['evalue']}"


def test_notebook_move_outlasts_its_cell_until_got_is_replaced(
    start_simulation, simulator_address, kernel, caplog
):
    # Keeping position, so that running the first cell again stops the
    # robot by the SDK's stop requests alone, as it does the robot.
    keep_position = threading.Event()
    keep_position.set()
    simulation = start_simulation(keep_position=keep_position)
    cells = {
        cell["id"]: "".join(cell["source"])
        for cell in json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    }

    run_cell(kernel, at_address(cells["connect"], simulator_address))
    run_cell(kernel, cells["spin"])
    heading_deg = simulation.snapshot().pose.heading_deg
    time.sleep(0.5)
    assert simulation.snapshot().pose.heading_deg > heading_deg

    # Replacing `got` discards the old one, whose clients' `__del__`
    # send the SDK's stop requests.
    run_cell(kernel, at_address(cells["connect"], simulator_address))
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL

    run_cell(kernel, cells["spin"])
    run_cell(kernel, cells["stop"])
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL
    assert warnings(caplog) == []


@pytest.mark.slow
@pytest.mark.usefixtures("picture_server")
def test_find_faces_greets_the_face_it_registered(
    start_simulation, simulator_address, tmp_path, registered_faces
):
    start_simulation(load_arena(ARENAS["find_faces.py"])[0])
    result = run_example("find_faces.py", simulator_address, tmp_path)
    assert result.returncode == 0, result.stderr
    greetings = [
        line
        for line in result.stdout.splitlines()
        if line.startswith(("Hello", "  You look"))
    ]
    # Turned left from Ada: a stranger, Ada again, a stranger, and Ada,
    # each card's emotion after it (`examples/arenas/faces.json`).
    assert greetings == [
        "Hello, stranger!",
        "  You look happy.",
        "Hello, Ada!",
        "  You look surprised.",
        "Hello, stranger!",
        "  You look calm.",
        "Hello, Ada!",
        "  You look calm.",
    ]
    # It deletes the name it registered.
    assert registered_faces.names() == []


@pytest.mark.slow
def test_rock_paper_scissors_beats_each_hand(
    start_simulation, simulator_address, tmp_path
):
    start_simulation(load_arena(ARENAS["rock_paper_scissors.py"])[0])
    result = run_example("rock_paper_scissors.py", simulator_address, tmp_path)
    assert result.returncode == 0, result.stderr
    # Turned left from the fist: scissors, an open hand and a thumbs up
    # (`examples/arenas/hands.json`), after what the SDK prints.
    assert result.stdout.splitlines()[-4:] == [
        "You play rock, I play paper. I win!",
        "You play scissors, I play rock. I win!",
        "You play paper, I play scissors. I win!",
        "Likes? That's not a move.",
    ]


@pytest.mark.slow
def test_follow_signs_turns_at_each_sign_and_stops(
    start_simulation, simulator_address, tmp_path
):
    start_simulation(load_arena(ARENAS["follow_signs.py"])[0])
    result = run_example("follow_signs.py", simulator_address, tmp_path)
    assert result.returncode == 0, result.stderr
    # `examples/arenas/signs.json`'s signs, in the order it meets them,
    # after what the SDK prints.
    assert result.stdout.splitlines()[-3:] == [
        "Turning right.",
        "Turning left.",
        "Stop. Here I stay.",
    ]


@pytest.mark.slow
def test_follow_arms_obeys_each_sign_and_finishes(
    start_simulation, simulator_address, tmp_path
):
    start_simulation(load_arena(ARENAS["follow_arms.py"])[0])
    result = run_example("follow_arms.py", simulator_address, tmp_path)
    assert result.returncode == 0, result.stderr
    # `examples/arenas/arms.json`'s people, in the order it obeys them,
    # after what the SDK prints.
    assert result.stdout.splitlines()[-4:] == [
        "Sliding right.",
        "Coming to you.",
        "Sliding left.",
        "Both arms up: here I stay.",
    ]
