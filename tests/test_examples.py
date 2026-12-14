"""The student programs in `examples/`, run against the simulator as a
student runs them: each `.py` file with Python, and the notebook's cells
one at a time in a Jupyter kernel.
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

from ugot_simulator import fake_robot, mecanum
from ugot_simulator.arena import default_arena
from ugot_simulator.simulation import WHEELS_STILL, Simulation

EXAMPLES = Path(__file__).parent.parent / "examples"
NOTEBOOK = EXAMPLES / "drive_in_a_notebook.ipynb"

# Where each `.py` example leaves the robot, started in the default
# arena: x and y in centimetres, and the heading in degrees, which
# counts whole turns, as `Pose.heading_deg` does.
FINAL_POSES = {
    "drive_square.py": (120, 90, -360),
    "strafe_and_arc.py": (121.4, 118.6, 90),
    "wheel_motors.py": (120, 115.1, 73.8),
}
# The examples time continuous moves with `time.sleep()`, so where
# they end varies with how promptly their requests arrive, most on slow
# CI runners. The tolerances leave room for that, and stay well under
# what a move in the wrong direction or a missing move ends off by.
POSITION_TOLERANCE_CM = 5
HEADING_TOLERANCE_DEG = 10

# Longer than any example or notebook cell takes, in seconds.
TIMEOUT_S = 60

# How often `watching_for_blocks` looks, in seconds.
BLOCK_CHECK_S = 0.02


@contextmanager
def serving(keep_position: bool = False) -> Iterator[Simulation]:
    """Serves a simulation in the default arena while the `with` block
    runs. `keep_position` is `fake_robot.serve`'s.
    """
    simulation = mecanum.simulation(default_arena())
    simulation.start()
    server = fake_robot.serve("127.0.0.1", simulation, keep_position)
    try:
        yield simulation
    finally:
        server.stop(grace=None).wait()
        simulation.close()


@pytest.fixture
def simulation():
    with serving() as simulation:
        yield simulation


@pytest.fixture
def simulation_keeping_position():
    with serving(keep_position=True) as simulation:
        yield simulation


@contextmanager
def watching_for_blocks(simulation: Simulation) -> Iterator[threading.Event]:
    """Returns an event that's set once a wall or obstacle is seen to
    block the robot while the `with` block runs. `Snapshot.blocked`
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


def warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_every_example_is_tested():
    examples = {p.name for p in EXAMPLES.iterdir() if p.suffix in (".py", ".ipynb")}
    assert examples == {*FINAL_POSES, NOTEBOOK.name}


@pytest.mark.parametrize("name", FINAL_POSES)
def test_example_ends_where_expected_and_stopped(name, simulation, caplog):
    with watching_for_blocks(simulation) as blocked:
        result = subprocess.run(
            [sys.executable, EXAMPLES / name],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
        )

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
    simulation_keeping_position, kernel, caplog
):
    # Keeping position, so that running the first cell again stops the
    # robot by the SDK's stop requests alone, as it does the robot.
    simulation = simulation_keeping_position
    cells = {
        cell["id"]: "".join(cell["source"])
        for cell in json.loads(NOTEBOOK.read_text(encoding="utf-8"))["cells"]
    }

    run_cell(kernel, cells["connect"])
    run_cell(kernel, cells["spin"])
    heading_deg = simulation.snapshot().pose.heading_deg
    time.sleep(0.5)
    assert simulation.snapshot().pose.heading_deg > heading_deg

    # Replacing `got` discards the old one, whose clients' `__del__`
    # send the SDK's stop requests.
    run_cell(kernel, cells["connect"])
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL

    run_cell(kernel, cells["spin"])
    run_cell(kernel, cells["stop"])
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL
    assert warnings(caplog) == []
