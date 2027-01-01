"""The `ugot-sim` command, started as a student starts it: what it
prints, what it serves, how it stops, and what it says when a port it
needs is in use.
"""

import http.client
import json
import re
import shutil
import signal
import socket
import subprocess
import sys
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

import pytest

from ugot_simulator import __main__ as command
from ugot_simulator import fake_robot, mecanum, view_server
from ugot_simulator.arena_file import default_arena

# Tests marked `serial` start simulators on the simulator's ports, or
# listen on them, at 127.0.0.1 as students' programs connect to, or at
# every address, which no worker's fake robot may hold meanwhile.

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


@contextmanager
def running(command: list[str]) -> Iterator[tuple[subprocess.Popen, str]]:
    """Starts a simulator with `command`, and returns it and its first
    line of output once that says it's running. Stops it after the
    `with` block, unless the block has.
    """
    simulator = subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )
    try:
        first_line = simulator.stdout.readline()
        if "The simulator is running" not in first_line:
            simulator.terminate()
            _, stderr = simulator.communicate(timeout=10)
            pytest.fail(f"the simulator didn't start: {first_line}{stderr}")
        yield simulator, first_line
    finally:
        if simulator.poll() is None:
            simulator.terminate()
        simulator.wait(timeout=10)


def stderr_lines(stderr: str) -> list[str]:
    """Returns the lines a simulator wrote to stderr, less
    `fake_robot.ugot_version_warning`'s, so that a test of them passes
    with any `ugot`.
    """
    untested = fake_robot.ugot_version_warning()
    if untested is None:
        return stderr.splitlines()
    return [line for line in stderr.splitlines() if line != f"WARNING: {untested}"]


def first_events() -> list[tuple[str, dict]]:
    """Returns what a page opening now is sent, up to its first state:
    each event's name and data.
    """
    events = []
    with urllib.request.urlopen(
        f"http://127.0.0.1:{view_server.PORT}/state", timeout=10
    ) as stream:
        event = None
        for line in stream:
            field, _, value = line.decode().rstrip("\n").partition(": ")
            if field == "event":
                event = value
            elif field == "data":
                events.append((event, json.loads(value)))
                if event == "state":
                    return events
    raise AssertionError("the stream ended before a state")


STUDENT_PROGRAM = """
from ugot import ugot
got = ugot.UGOT()
got.initialize('127.0.0.1')
got.turn_servo_speed(1, 30)
"""


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
@pytest.mark.skipif(
    sys.platform == "win32",
    reason="Windows has no SIGINT to send; Ctrl+C there is checked by hand",
)
def test_runs_a_program_then_stops_on_ctrl_c():
    with running(COMMANDS[0]) as (simulator, _):
        subprocess.run(
            [sys.executable, "-c", STUDENT_PROGRAM], capture_output=True, check=True
        )
        simulator.send_signal(signal.SIGINT)
        stdout, stderr = simulator.communicate(timeout=10)

    assert simulator.returncode == 0
    assert "Stopping the simulator." in stdout
    # The SDK's cleanup at exit adds no warnings to the program's one,
    # which is explained after it.
    [warning, explanation] = stderr_lines(stderr)
    assert "skipped: turn_servo_speed or" in warning
    assert explanation.startswith("INFO: Skipped calls don't stop your program")


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_program_run_again_is_warned_again_and_the_view_starts_over():
    with running(COMMANDS[0]) as (simulator, _):
        for _ in range(2):
            subprocess.run(
                [sys.executable, "-c", STUDENT_PROGRAM], capture_output=True, check=True
            )
        events = first_events()
        simulator.terminate()
        _, stderr = simulator.communicate(timeout=10)

    # Each run's warning, and the explanation after it.
    assert [line.split(":")[0] for line in stderr_lines(stderr)] == [
        "WARNING",
        "INFO",
        "WARNING",
        "INFO",
    ]
    # The last run's alone.
    from_programs = [
        data for event, data in events if event == "warning" and data["from_program"]
    ]
    assert len(from_programs) == 1


DRIVING_PROGRAM = """
from ugot import ugot
got = ugot.UGOT()
got.initialize('127.0.0.1')
got.mecanum_move_speed_times(0, 80, 8, 1)  # Forward 8 cm.
"""


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_keep_position_box_leaves_the_robot_where_a_program_left_it():
    with running(COMMANDS[0]):
        # As the view's box sends it, ticked.
        view = f"127.0.0.1:{view_server.PORT}"
        connection = http.client.HTTPConnection(view, timeout=10)
        connection.request(
            "POST",
            "/keep-position",
            json.dumps({"keep": True}),
            {"Content-Type": "application/json", "Origin": f"http://{view}"},
        )
        assert connection.getresponse().status == 200
        for _ in range(2):
            subprocess.run(
                [sys.executable, "-c", DRIVING_PROGRAM], capture_output=True, check=True
            )
        [state] = [data for event, data in first_events() if event == "state"]

    # Both programs' 8 cm, where the second would have started again.
    assert state["pose"]["y_cm"] == pytest.approx(default_arena().start.y_cm + 16)


EXAMPLE_ARENA = Path(__file__).parent.parent / "examples/arenas/obstacle-course.json"


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_arena_option_starts_the_simulation_in_the_files_arena():
    with running([*COMMANDS[0], "--arena", str(EXAMPLE_ARENA)]):
        events = dict(first_events())
        with urllib.request.urlopen(
            f"http://127.0.0.1:{view_server.PORT}/arenas", timeout=10
        ) as answer:
            arenas = json.loads(answer.read())

    assert events["arena"]["arena"]["width_cm"] == 200
    assert events["arena"]["file"]["name"] == EXAMPLE_ARENA.name
    assert arenas["folder"] == str(EXAMPLE_ARENA.parent)
    assert arenas["current"] == EXAMPLE_ARENA.name
    start = events["arena"]["arena"]["start"]
    assert events["state"]["pose"] == start


VIEW_WIRING_PROGRAM = """
import requests
from ugot import ugot
got = ugot.UGOT()
got.initialize('127.0.0.1')
got.screen_print_text('Wired', 1)
got.play_sound('flexin', wait=False)
assert got.load_models(['face_recognition'])
upload = requests.post(
    'http://127.0.0.1:7000/vision/picture',
    files={'file': ('Ada.jpg', b'not-the-camera')},
    timeout=5,
)
assert upload.status_code == 200
# Shared `faces` knows the upload exists (`Can not find face`, not `Pic file is not exist`).
answer = got.VISION.face_recognition_insert_data('Ada.jpg', 'Ada')
assert (answer.code, answer.msg) == (1, 'Can not find face'), answer
"""


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_simulator_connects_screen_audio_and_picture_port_to_the_view():
    with running(COMMANDS[0]):
        subprocess.run(
            [sys.executable, "-c", VIEW_WIRING_PROGRAM],
            capture_output=True,
            check=True,
        )
        events = dict(first_events())

    assert events["controller"]["screen"]["lines"] == [
        [{"text": "Wired", "colour": "#ffffff"}]
    ]
    assert events["audio"]["playing"]["name"] == "flexin"


def test_as_on_disk_returns_the_name_on_disk(tmp_path):
    actual = tmp_path / "MyArena.json"
    actual.write_text("{}", encoding="utf-8")
    assert command._as_on_disk(actual) == actual
    missing = tmp_path / "missing.json"
    assert command._as_on_disk(missing) == missing


@pytest.mark.parametrize(
    ("arena", "said"),
    [
        ('{"width_cm": 200 }', 'the arena needs "depth_cm"'),
        (
            '{"width_cm": 200, "depth_cm": 150, "start": {"x_cm": 5, "y_cm": 25}}',
            "the robot's start overlaps a wall or something in the arena",
        ),
    ],
)
def test_reports_an_arena_file_it_cant_use(tmp_path, arena, said):
    path = tmp_path / "arena.json"
    path.write_text(arena, encoding="utf-8")
    result = subprocess.run(
        [*COMMANDS[0], "--arena", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    [line] = stderr_lines(result.stderr)
    assert line == f"Can't start the simulator: {path}: {said}"


# Starts a simulator that has been tested with no `ugot`.
WITH_UNTESTED_UGOT = [
    sys.executable,
    "-c",
    """
from ugot_simulator import __main__, fake_robot
fake_robot.TESTED_UGOT_VERSIONS = ()
__main__.main()
""",
]


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_untested_ugot_is_warned_about_in_the_terminal_and_the_view():
    with running(WITH_UNTESTED_UGOT) as (simulator, _):
        events = first_events()
        simulator.terminate()
        _, stderr = simulator.communicate(timeout=10)

    untested = f"ugot {version('ugot')} hasn't been tested"
    [line] = stderr.splitlines()
    assert line.startswith(f"WARNING: {untested}")
    [warning] = [data for event, data in events if event == "warning"]
    assert warning["message"].startswith(untested)
    assert not warning["from_program"]


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_reports_a_port_in_use():
    # The port is held by another process, not a server in this one: on
    # macOS, gRPC in a process that forks logs to the child's stderr.
    with running(COMMANDS[0]):
        result = subprocess.run(
            COMMANDS[0], check=False, capture_output=True, text=True
        )

    assert result.returncode == 1
    [line] = stderr_lines(result.stderr)
    assert line == (
        f"Can't start the simulator: port {fake_robot.PORT} on 127.0.0.1 is in "
        "use or not available. Is another simulator already running? If not, "
        "restart your computer and try again."
    )


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_serves_the_view_at_the_address_it_prints():
    with running(COMMANDS[0]) as (_, first_line):
        # The address ends the line, for terminals that make it a link.
        [address] = re.findall(r"http://\S+$", first_line.rstrip("\n"))
        with urllib.request.urlopen(address, timeout=10) as page:
            assert "<title>UGOT Simulator</title>" in page.read().decode()


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_says_the_address_host_names_for_the_view_and_for_programs():
    address = "127.0.0.2"
    with socket.socket() as probe:
        try:
            probe.bind((address, 0))
        except OSError:
            # As macOS, unless it's given one.
            pytest.skip(f"this computer has no address {address}")
    with running([*COMMANDS[0], "--host", address]) as (simulator, first_line):
        assert first_line.rstrip("\n").endswith(f"http://{address}:{view_server.PORT}")
        assert f"got.initialize('{address}')" in simulator.stdout.readline()
        view = http.client.HTTPConnection(address, view_server.PORT, timeout=10)
        try:
            view.request("GET", "/")
            assert view.getresponse().status == 200
        finally:
            view.close()


def network_address() -> str | None:
    """Returns this computer's address on its network, or `None` when
    it has none. Connecting a UDP socket sends nothing: it only picks
    the address a packet to 192.0.2.1, a documentation address, would
    leave from.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))
        except OSError:
            return None
        address = probe.getsockname()[0]
    return None if address.startswith("127.") else address


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
def test_watch_from_network_opens_the_view_alone_to_other_computers():
    address = network_address()
    if address is None:
        pytest.skip("this computer has no network address")
    with running([*COMMANDS[0], "--watch-from-network"]):
        # Not urllib, which would send the request through a proxy the
        # environment names.
        view = http.client.HTTPConnection(address, view_server.PORT, timeout=10)
        try:
            view.request("GET", "/")
            assert view.getresponse().status == 200
            # invariant: edits-from-this-computer. The request comes from
            # the address it's sent to, so from this computer.
            view.request("GET", "/arenas")
            assert view.getresponse().status == 200
        finally:
            view.close()
        with pytest.raises(OSError):
            socket.create_connection((address, fake_robot.PORT), timeout=5).close()


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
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
    [line] = stderr_lines(result.stderr)
    assert line == (
        f"Can't start the simulator: port {view_server.PORT} on 127.0.0.1 is in "
        "use or not available. Close the program using it, and try again."
    )


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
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
    [line] = stderr_lines(result.stderr)
    assert line.startswith(f"Can't start the simulator: port {port} on 127.0.0.1")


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


@pytest.mark.usefixtures("simulator_ports")
@pytest.mark.serial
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
