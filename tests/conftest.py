"""Fixtures several test files share: a simulation with a fake robot
serving it, and the SDK connected to it; a view server serving a
simulation on a clock the test sets; the simulator's ports, held by one
test run at a time on a computer, and free again after each test that
used them.
"""

import socket
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import grpc
import pytest
from ugot import ugot

from ugot_simulator import fake_robot, mecanum, view_server
from ugot_simulator.arena import Arena
from ugot_simulator.arena_file import default_arena, default_arena_json
from ugot_simulator.registered_faces import RegisteredFaces
from ugot_simulator.simulation import Simulation

# The most `ports_free_again` waits after a test, in seconds.
PORT_WAIT_S = 5

# The file a test run holds a lock on while it uses the simulator's
# ports, shared by every checkout and worktree on this computer.
RUN_LOCK = Path(tempfile.gettempdir()) / "ugot-simulator-tests.lock"


@pytest.fixture(scope="session")
def simulator_ports(pytestconfig: pytest.Config) -> Iterator[None]:
    """Required by every test that listens on, connects to or checks the
    simulator's ports (`fake_robot.PORT`, `fake_robot.PICTURE_PORT`,
    `view_server.PORT`). Waits until no other test run on this computer
    holds `RUN_LOCK`, then holds it until this run ends: two runs using
    the ports at once would fail each other's tests. A run whose tests
    don't require it never waits. Not on Windows, which has no `fcntl`.
    """
    try:
        import fcntl
    except ImportError:
        yield
        return
    with RUN_LOCK.open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            reporter = pytestconfig.pluginmanager.get_plugin("terminalreporter")
            if reporter is not None:
                reporter.write_line(
                    "Another test run is using the simulator's ports: "
                    "waiting for it to end."
                )
            fcntl.flock(lock, fcntl.LOCK_EX)
        # Closing the file lets go of the lock.
        yield


def can_listen(port: int) -> bool:
    """Returns whether a program could listen on `port` now, at
    127.0.0.1 and at every address.
    """
    for address in ("127.0.0.1", "0.0.0.0"):
        with socket.socket() as probe:
            if sys.platform != "win32":
                # As `view_server.ViewServer.allow_reuse_address`, so
                # connections that have closed but linger don't count
                # as holding the port.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((address, port))
            except OSError:
                return False
    return True


# A simulator that has just stopped, or a process that has just exited,
# can hold its ports a moment longer, and the next test's simulator or
# socket then can't open them.
@pytest.fixture(autouse=True)
def ports_free_again(request: pytest.FixtureRequest):
    """After each test that requires `simulator_ports`, waits up to
    `PORT_WAIT_S` until the simulator's ports can be listened on again.
    A port already held before the test, as by a simulator left running,
    isn't waited for. Other tests don't look at the ports, which another
    test run may be using.
    """
    if "simulator_ports" not in request.fixturenames:
        yield
        return
    # Before looking: looking binds the ports for a moment.
    request.getfixturevalue("simulator_ports")
    ports = [
        port
        for port in (fake_robot.PORT, fake_robot.PICTURE_PORT, view_server.PORT)
        if can_listen(port)
    ]
    yield
    deadline = time.monotonic() + PORT_WAIT_S
    for port in ports:
        while not can_listen(port):
            assert time.monotonic() < deadline, f"port {port} is still held"
            time.sleep(0.02)


@pytest.fixture
def registered_faces() -> RegisteredFaces:
    """Returns the faces registered by the test's fake robots and
    picture server, none at first.
    """
    return RegisteredFaces()


@pytest.fixture
def start_simulation(simulator_ports, registered_faces):
    """Returns a function that starts a simulation in `arena`, default
    `default_arena()`, with a fake robot serving it, and returns the
    simulation. `keep_position` and `paced` are `fake_robot.serve`'s;
    unpaced by default, so tests don't wait out the robot's answer
    times. Faces are registered in `registered_faces`. Each is stopped
    after the test. With no `picture_server`, the SDK's picture uploads
    fail.
    """
    running = []

    def start(
        arena: Arena | None = None,
        keep_position: threading.Event | None = None,
        paced: bool = False,
    ) -> Simulation:
        simulation = mecanum.simulation(arena or default_arena())
        simulation.start()
        server = fake_robot.serve(
            "127.0.0.1",
            simulation,
            keep_position,
            paced=paced,
            faces=registered_faces,
        )
        running.append((server, simulation))
        return simulation

    yield start
    for server, simulation in running:
        server.stop(grace=None).wait()
        simulation.close()


# Not part of `start_simulation`: `PictureServer.close` waits for the
# server's thread (`fake_robot._CLOSE_CHECK_S`), which a test that
# uploads no pictures needn't wait for.
@pytest.fixture
def picture_server(simulator_ports, registered_faces):
    """Starts a `fake_robot.PictureServer` taking pictures into
    `registered_faces`, closed after the test.
    """
    pictures = fake_robot.PictureServer("127.0.0.1", registered_faces)
    pictures.start()
    yield
    pictures.close()


# Requires `start_simulation`, so that it stops the fake robot only
# after the SDKs' channels are closed.
@pytest.fixture
def connect_sdk(start_simulation):
    """Returns a function that returns an SDK connected to the fake
    robot, by its `initialize`, as a program starting.
    """
    connected = []

    def connect() -> ugot.UGOT:
        got = ugot.UGOT()
        connected.append(got)
        got.initialize("127.0.0.1")
        return got

    yield connect
    # The SDK's clients send cleanup requests when they're deleted, which
    # pytest does only after the fake robot has stopped, and Windows
    # takes seconds to refuse each one. Closed, their channels fail them
    # at once.
    for got in connected:
        for client in vars(got).values():
            channel = getattr(client, "_channel", None)
            if isinstance(channel, grpc.Channel):
                channel.close()


# A fake robot for each test, so no warning is held back as one an
# earlier test drew.
@pytest.fixture
def robot(start_simulation):
    start_simulation()


@pytest.fixture
def got(robot, connect_sdk):
    return connect_sdk()


class Clock:
    def __init__(self) -> None:
        self.now_s = 100.0

    def __call__(self) -> float:
        return self.now_s


@pytest.fixture
def served(tmp_path):
    """Returns a view server on a free port, the simulation it serves,
    the clock that simulation is on, which the test sets, and the
    server's `WarningLog`. The server is closed after the test. It has
    no arena file, and saves a new one in `tmp_path`.
    """
    clock = Clock()
    simulation = mecanum.simulation(default_arena(), clock)
    warning_log = view_server.WarningLog()
    server = view_server.ViewServer(
        "127.0.0.1",
        0,
        simulation,
        warning_log,
        default_arena_json(),
        None,
        tmp_path,
    )
    server.start()
    yield server, simulation, clock, warning_log
    server.close()
