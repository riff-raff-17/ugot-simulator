"""Fixtures several test files share: a fake robot in the default arena,
and the SDK connected to it.
"""

import grpc
import pytest
from ugot import ugot

from ugot_simulator import fake_robot, mecanum
from ugot_simulator.arena import default_arena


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
