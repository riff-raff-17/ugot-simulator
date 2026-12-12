import shutil
import signal
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest

from ugot_simulator import fake_robot

# Both ways a student can start the simulator.
COMMANDS = [
    [shutil.which("ugot-sim", path=Path(sys.executable).parent)],
    [sys.executable, "-m", "ugot_simulator"],
]


@pytest.mark.parametrize("command", COMMANDS, ids=["ugot-sim", "python -m"])
def test_start_command_reports_version(command):
    assert command[0] is not None, "ugot-sim isn't installed next to this Python"
    result = subprocess.run(
        [*command, "--version"], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == f"ugot-sim {version('ugot-simulator')}"


STUDENT_PROGRAM = """
from ugot import ugot
got = ugot.UGOT()
got.initialize('127.0.0.1')
got.turn_servo_speed(1, 30)
"""


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows has no SIGINT to send; Ctrl+C there is checked by hand",
)
def test_runs_a_program_then_stops_on_ctrl_c():
    simulator = subprocess.Popen(
        COMMANDS[0], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    try:
        assert "The simulator is running" in simulator.stdout.readline()
        subprocess.run(
            [sys.executable, "-c", STUDENT_PROGRAM], capture_output=True, check=True
        )
    finally:
        simulator.send_signal(signal.SIGINT)
        stdout, stderr = simulator.communicate(timeout=10)

    assert simulator.returncode == 0
    assert "Stopping the simulator." in stdout
    # The SDK's cleanup at exit adds no warnings to the program's one.
    [warning] = stderr.splitlines()
    assert "setServoRotateBySpeed" in warning


def test_reports_a_port_in_use():
    # The port is held by another process, not a server in this one: on
    # macOS, gRPC in a process that forks logs to the child's stderr.
    first = subprocess.Popen(
        COMMANDS[0], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
    )
    try:
        assert "The simulator is running" in first.stdout.readline()
        result = subprocess.run(
            COMMANDS[0], check=False, capture_output=True, text=True
        )
    finally:
        first.terminate()
        first.wait(timeout=10)

    assert result.returncode == 1
    assert result.stderr == (
        f"Can't start the simulator: port {fake_robot.PORT} on 127.0.0.1 is in "
        "use or not available. Is another simulator already running?\n"
    )
