import re
import shutil
import signal
import socket
import subprocess
import sys
import urllib.request
from importlib.metadata import version
from pathlib import Path

import pytest

from ugot_simulator import __main__ as command
from ugot_simulator import fake_robot, mecanum, view_server
from ugot_simulator.arena import default_arena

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
    # The SDK's cleanup at exit adds no warnings to the program's one,
    # which is explained after it.
    [warning, explanation] = stderr.splitlines()
    assert "skipped: turn_servo_speed or" in warning
    assert explanation.startswith("INFO: Skipped calls don't stop your program")


def test_program_run_again_is_warned_again_and_the_view_starts_over():
    simulator = subprocess.Popen(
        COMMANDS[0], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    try:
        assert "The simulator is running" in simulator.stdout.readline()
        for _ in range(2):
            subprocess.run(
                [sys.executable, "-c", STUDENT_PROGRAM], capture_output=True, check=True
            )
        # What a page opening now is sent, up to its first state.
        events = []
        with urllib.request.urlopen(
            f"http://127.0.0.1:{view_server.PORT}/state", timeout=10
        ) as stream:
            for line in stream:
                if line.startswith(b"event: "):
                    events.append(line.decode().split()[1])
                    if events[-1] == "state":
                        break
    finally:
        simulator.terminate()
        _, stderr = simulator.communicate(timeout=10)

    # Each run's warning, and the explanation after it.
    assert [line.split(":")[0] for line in stderr.splitlines()] == [
        "WARNING",
        "INFO",
        "WARNING",
        "INFO",
    ]
    assert events.count("warning") == 1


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


def test_serves_the_view_at_the_address_it_prints():
    simulator = subprocess.Popen(
        COMMANDS[0], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
    )
    try:
        first_line = simulator.stdout.readline()
        assert "The simulator is running" in first_line
        # The address ends the line, for terminals that make it a link.
        [address] = re.findall(r"http://\S+$", first_line.rstrip("\n"))
        with urllib.request.urlopen(address, timeout=10) as page:
            assert "<title>UGOT Simulator</title>" in page.read().decode()
    finally:
        simulator.terminate()
        simulator.wait(timeout=10)


def test_reports_the_views_port_in_use():
    with socket.socket() as other_program:
        if sys.platform != "win32":
            # As `view_server.ViewServer` does, so a test that just
            # closed a connection on the port doesn't stop this one
            # listening on it.
            other_program.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        other_program.bind(("127.0.0.1", view_server.PORT))
        other_program.listen()
        result = subprocess.run(
            COMMANDS[0], check=False, capture_output=True, text=True, timeout=30
        )

    assert result.returncode == 1
    assert result.stderr == (
        f"Can't start the simulator: port {view_server.PORT} on 127.0.0.1 is in "
        "use or not available. Close the program using it, and try again.\n"
    )


@pytest.mark.parametrize("port", [fake_robot.PORT, view_server.PORT])
def test_reports_a_port_a_program_listens_on_at_every_address(port):
    """As `python -m http.server` listens. macOS and Windows let the
    simulator open such a port at 127.0.0.1 too.
    """
    with socket.socket() as other_program:
        if sys.platform != "win32":
            other_program.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        other_program.bind(("0.0.0.0", port))
        other_program.listen()
        result = subprocess.run(
            COMMANDS[0], check=False, capture_output=True, text=True, timeout=30
        )

    assert result.returncode == 1
    assert result.stderr.startswith(
        f"Can't start the simulator: port {port} on 127.0.0.1"
    )


@pytest.mark.parametrize("listens_on", ["127.0.0.1", "0.0.0.0"])
@pytest.mark.parametrize("host", ["127.0.0.1", "0.0.0.0"])
def test_listener_check_raises_while_a_program_listens(listens_on, host):
    """On Linux, where opening the port fails,
    `test_reports_a_port_a_program_listens_on_at_every_address` passes
    without the check.
    """
    with socket.socket() as other_program:
        other_program.bind((listens_on, 0))
        other_program.listen()
        port = other_program.getsockname()[1]
        with pytest.raises(OSError):
            command._require_no_listener(host, port)

    command._require_no_listener(host, port)


def test_listener_check_isnt_fooled_by_a_connection_to_itself(monkeypatch):
    """The system picks the check's own port from a range that holds
    `fake_robot.PORT`, and with nothing listening there, a connection
    from that port reaches itself.
    """
    connect = socket.create_connection
    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda address, timeout: connect(address, timeout, source_address=address),
    )
    command._require_no_listener("127.0.0.1", fake_robot.PORT)
    monkeypatch.undo()

    # The simulator opens the port next, which a connection closed the
    # usual way would still hold.
    server = fake_robot.serve("127.0.0.1", mecanum.simulation(default_arena()))
    server.stop(grace=None).wait()
