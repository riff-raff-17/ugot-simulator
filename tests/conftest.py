"""Fixtures several test files share: a simulation with a fake robot
serving it, and the SDK connected to it; a view server serving a
simulation on a clock the test sets; the simulator's ports, held by one
test run at a time on a computer, and free again after each test that
used them.

Under pytest-xdist (`-n`), each worker's fake robots and picture servers
listen on a loopback address of its own (`simulator_address`), so
workers' tests share no ports. Tests marked `serial` are left out of
such a run, for a second run without `-n`.
"""

import argparse
import os
import re
import socket
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import grpc
import pytest
from ugot import ugot

from ugot_simulator import fake_robot, mecanum, view_server
from ugot_simulator.arena import Arena
from ugot_simulator.arena_file import default_arena, default_arena_json
from ugot_simulator.audio import Audio
from ugot_simulator.controller import Controller
from ugot_simulator.registered_faces import RegisteredFaces
from ugot_simulator.simulation import Simulation

# The most `ports_free_again` waits after a test, in seconds.
PORT_WAIT_S = 5

# What `dealt_out` takes a test without a `ci_seconds` mark to take.
UNMARKED_S = 2

# The file a test run holds a lock on while it uses the simulator's
# ports, shared by every checkout and worktree on this computer.
RUN_LOCK = Path(tempfile.gettempdir()) / "ugot-simulator-tests.lock"

# The address of a run without `-n`, as students' programs connect to.
SERIAL_ADDRESS = "127.0.0.1"

# The pytest-xdist worker this process is, as `gw0`, or `None` in a run
# without `-n`, or in the main process of one with it.
WORKER = os.environ.get("PYTEST_XDIST_WORKER")


def distributes(config: pytest.Config) -> bool:
    """Returns whether this is the main process of a run that hands its
    tests to pytest-xdist's workers.
    """
    return WORKER is None and getattr(config.option, "dist", "no") != "no"


@contextmanager
def holding_run_lock(config: pytest.Config) -> Iterator[None]:
    """Waits until no other test run on this computer holds `RUN_LOCK`,
    then holds it until the `with` block ends. Not on Windows, which has
    no `fcntl`.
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
            reporter = config.pluginmanager.get_plugin("terminalreporter")
            if reporter is not None:
                reporter.write_line(
                    "Another test run is using the simulator's ports: "
                    "waiting for it to end."
                )
            fcntl.flock(lock, fcntl.LOCK_EX)
        # Closing the file lets go of the lock.
        yield


# The main process of a run with `-n` holds the lock for its workers,
# which would otherwise wait for each other: it doesn't know which tests
# they'll run, so it holds it throughout.
@pytest.hookimpl(wrapper=True)
def pytest_runtestloop(session: pytest.Session):
    if not distributes(session.config):
        return (yield)
    with holding_run_lock(session.config):
        return (yield)


def part_of_tests(text: str) -> tuple[int, int]:
    """Returns `--part`'s `N/COUNT` as two numbers. Raises
    `argparse.ArgumentTypeError`, which pytest reports, for a part there
    isn't: it would run no tests, or leave some out, and pass.
    """
    found = re.fullmatch(r"(\d+)/(\d+)", text)
    if found is None or not 1 <= int(found[1]) <= int(found[2]):
        raise argparse.ArgumentTypeError(f"{text!r} isn't a part, such as 1/3")
    return int(found[1]), int(found[2])


def pytest_addoption(parser: pytest.Parser):
    parser.addoption(
        "--part",
        type=part_of_tests,
        metavar="N/COUNT",
        help="run only the Nth of COUNT parts of the tests, which together "
        "are all of them, for CI to run on a machine each",
    )


def dealt_out(items: list[pytest.Item], count: int) -> list[list[pytest.Item]]:
    """Returns `items` in `count` parts that take about as long as each
    other, going by the tests' `ci_seconds` marks, each part in the order
    of `items`. The same `items` are always dealt out the same way, as
    each part is run by a process of its own.
    """

    def seconds(item: pytest.Item) -> float:
        mark = item.get_closest_marker("ci_seconds")
        return mark.args[0] if mark else UNMARKED_S

    part_of = {}
    totals = [0.0] * count
    # The longest first, each to the part with the least so far, so that
    # the short ones even the parts out.
    for item in sorted(items, key=seconds, reverse=True):
        part = totals.index(min(totals))
        part_of[item] = part
        totals[part] += seconds(item)
    return [[i for i in items if part_of[i] == part] for part in range(count)]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]):
    """Leaves out the tests that aren't in `--part`; and under a worker,
    those marked `serial`.
    """
    if part := config.getoption("--part"):
        number, count = part
        kept = dealt_out(items, count)[number - 1]
        config.hook.pytest_deselected(items=[i for i in items if i not in kept])
        items[:] = kept
    if WORKER is None:
        return
    serial = [item for item in items if item.get_closest_marker("serial")]
    if serial:
        config.hook.pytest_deselected(items=serial)
        items[:] = [item for item in items if item not in serial]


def pytest_terminal_summary(terminalreporter, config: pytest.Config):
    if distributes(config):
        terminalreporter.write_line(
            "Tests marked serial don't run with -n: run them with "
            "`uv run pytest -m serial`."
        )


@pytest.fixture(scope="session", autouse=True)
def loopback_without_proxy() -> Iterator[None]:
    """Has `no_proxy` cover every loopback address, as a worker's
    `simulator_address` is one: behind an HTTP proxy, gRPC and
    `requests` would otherwise send requests for it to the proxy.
    Programs the tests start inherit it.
    """
    with pytest.MonkeyPatch.context() as patch:
        for name in ("no_proxy", "NO_PROXY"):
            patch.setenv(
                name, ",".join(filter(None, [os.environ.get(name), "127.0.0.0/8"]))
            )
        yield


@pytest.fixture(scope="session")
def simulator_address() -> str:
    """Returns the loopback address this process's fake robots and
    picture servers listen on, and its SDKs connect to: `SERIAL_ADDRESS`,
    or under a worker one of its own, gw0's 127.0.0.2, gw1's 127.0.0.3
    and so on. Fails when this computer hasn't that address, as macOS
    has only 127.0.0.1 unless it's given others.
    """
    if WORKER is None:
        return SERIAL_ADDRESS
    address = f"127.0.0.{int(WORKER.removeprefix('gw')) + 2}"
    if not has_address(address):
        pytest.fail(
            f"This computer has no address {address} for pytest-xdist's "
            f"worker {WORKER}. On macOS, add it with "
            f"`sudo ifconfig lo0 alias {address} up`, or run without -n.",
            pytrace=False,
        )
    return address


def has_address(address: str) -> bool:
    """Returns whether this computer has `address`, to listen at."""
    try:
        probe = socket.socket(_family(address))
    except OSError:
        return False
    with probe:
        try:
            probe.bind((address, 0))
        except OSError:
            return False
    return True


@pytest.fixture
def ipv6_loopback() -> None:
    """Skips the test on a computer without `::1`."""
    if not has_address("::1"):
        pytest.skip("this computer has no IPv6 loopback")


def _family(address: str) -> socket.AddressFamily:
    return socket.AF_INET6 if ":" in address else socket.AF_INET


@pytest.fixture(scope="session")
def simulator_ports(pytestconfig: pytest.Config) -> Iterator[None]:
    """Required by every test that listens on, connects to or checks the
    simulator's ports (`fake_robot.PORT`, `fake_robot.PICTURE_PORT`,
    `view_server.PORT`). Holds the run's lock (`holding_run_lock`) from
    the first such test until this run ends: two runs using the ports at
    once would fail each other's tests. A run whose tests don't require
    it never waits. Under a worker, the main process holds it instead
    (`pytest_runtestloop`).
    """
    if WORKER is not None:
        yield
        return
    with holding_run_lock(pytestconfig):
        yield


def can_listen(address: str, port: int) -> bool:
    """Returns whether a program could listen on `port` now at
    `address`, and when that's `SERIAL_ADDRESS`, at every address and at
    `::1` too, if this computer has it. Not under a worker: other workers
    hold the port at addresses of their own.
    """
    probed = [address]
    if address == SERIAL_ADDRESS:
        probed.append("0.0.0.0")
        if has_address("::1"):
            probed.append("::1")
    for probed_address in probed:
        with socket.socket(_family(probed_address)) as probe:
            if sys.platform != "win32":
                # As `view_server.ViewServer.allow_reuse_address`, so
                # connections that have closed but linger don't count
                # as holding the port.
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((probed_address, port))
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
    address = request.getfixturevalue("simulator_address")
    ports = [
        port
        for port in (fake_robot.PORT, fake_robot.PICTURE_PORT, view_server.PORT)
        if can_listen(address, port)
    ]
    yield
    deadline = time.monotonic() + PORT_WAIT_S
    for port in ports:
        while not can_listen(address, port):
            assert time.monotonic() < deadline, f"port {port} is still held"
            time.sleep(0.02)


@pytest.fixture
def registered_faces() -> RegisteredFaces:
    """Returns the faces registered by the test's fake robots and
    picture server, none at first.
    """
    return RegisteredFaces()


@pytest.fixture
def start_simulation(simulator_ports, simulator_address, registered_faces):
    """Returns a function that starts a simulation in `arena`, default
    `default_arena()`, of the robot built as `model`, with a fake robot
    serving it on `simulator_address`, and returns the
    simulation. `keep_position`, `paced`, `controller` and `audio` are
    `fake_robot.serve`'s; unpaced by default, so tests don't wait out
    the robot's answer times. Faces are registered in `registered_faces`. Each is stopped
    after the test. With no `picture_server`, the SDK's picture uploads
    fail.
    """
    running = []

    def start(
        arena: Arena | None = None,
        keep_position: threading.Event | None = None,
        paced: bool = False,
        model: str = mecanum.MODELS[0],
        controller: Controller | None = None,
        audio: Audio | None = None,
    ) -> Simulation:
        simulation = mecanum.simulation(arena or default_arena(), model=model)
        simulation.start()
        server = fake_robot.serve(
            simulator_address,
            simulation,
            keep_position,
            paced=paced,
            faces=registered_faces,
            controller=controller,
            audio=audio,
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
def picture_server(simulator_ports, simulator_address, registered_faces):
    """Starts a `fake_robot.PictureServer` on `simulator_address`,
    taking pictures into `registered_faces`, closed after the test.
    """
    pictures = fake_robot.PictureServer(simulator_address, registered_faces)
    pictures.start()
    yield
    pictures.close()


# Requires `start_simulation`, so that it stops the fake robot only
# after the SDKs' channels are closed.
@pytest.fixture
def connect_sdk(start_simulation, simulator_address):
    """Returns a function that returns an SDK connected to the fake
    robot, by its `initialize`, as a program starting.
    """
    connected = []

    def connect() -> ugot.UGOT:
        got = ugot.UGOT()
        connected.append(got)
        got.initialize(simulator_address)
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
def served(request: pytest.FixtureRequest, tmp_path, monkeypatch):
    """Returns a view server on a free port, the simulation it serves,
    the clock that simulation is on, which the test sets, and the
    server's `WarningLog`. The server is closed after the test. It has
    no arena file, and saves a new one in `tmp_path`. The robot is a
    mecanum, or the model a test parametrizes `served` with, indirectly.
    """
    # Shorter shutdown poll so closing servers across tests doesn't idle.
    monkeypatch.setattr(view_server, "_CLOSE_CHECK_S", 0.005)
    clock = Clock()
    model = getattr(request, "param", mecanum.MODELS[0])
    simulation = mecanum.simulation(default_arena(), clock, model)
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
