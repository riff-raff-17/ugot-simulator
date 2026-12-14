"""Fixtures several test files share: a fake robot in the default arena,
and the SDK connected to it; and for every test, the simulator's ports
free again before the next.
"""

import socket
import sys
import time

import grpc
import pytest
from ugot import ugot

from ugot_simulator import fake_robot, mecanum, view_server
from ugot_simulator.arena import default_arena

# The most `ports_free_again` waits after a test, in seconds.
PORT_WAIT_S = 5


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
def ports_free_again():
    """After each test, waits up to `PORT_WAIT_S` until the simulator's
    ports can be listened on again. A port already held before the test,
    as by a simulator left running, isn't waited for.
    """
    ports = [port for port in (fake_robot.PORT, view_server.PORT) if can_listen(port)]
    yield
    deadline = time.monotonic() + PORT_WAIT_S
    for port in ports:
        while not can_listen(port):
            assert time.monotonic() < deadline, f"port {port} is still held"
            time.sleep(0.02)


# A fake robot for each test, so no warning is held back as one an
# earlier test drew.
@pytest.fixture
def robot():
    simulation = mecanum.simulation(default_arena())
    simulation.start()
    server = fake_robot.serve("127.0.0.1", simulation)
    yield server
    server.stop(grace=None).wait()
    simulation.close()


@pytest.fixture
def got(robot):
    got = ugot.UGOT()
    got.initialize("127.0.0.1")
    yield got
    # The SDK's clients send cleanup requests when they're deleted, which
    # pytest does only after `robot` has stopped, and Windows takes
    # seconds to refuse each one. Closed, their channels fail them at
    # once.
    for client in vars(got).values():
        channel = getattr(client, "_channel", None)
        if isinstance(channel, grpc.Channel):
            channel.close()
