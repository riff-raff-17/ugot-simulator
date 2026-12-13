"""Calls every public method of the installed SDK against the fake robot."""

import inspect
import logging
import re
import threading

import grpc
import pytest
from ugot import ugot

from ugot_simulator import fake_robot, mecanum
from ugot_simulator.arena import default_arena
from ugot_simulator.simulation import Simulation

# An argument the SDK accepts for each parameter name of `ugot.UGOT`'s
# public methods. A new SDK method with a new name fails
# `test_every_sdk_method_completes` until one is added here.
SDK_ARGUMENTS = {
    "acceleration": 1,
    "actionId": "Smile",
    "angle": 0,
    "angle1": 0,
    "angle2": 0,
    "angle3": 0,
    "baudrate": 9600,
    "beat": 1,
    "blue": 0,
    "channel": 1,
    "char": "\n",
    "color": 0,
    "data": "hi",
    "direction": 0,
    "dst_name": "b",
    "duration": 100,
    "duration_ms": 100,
    "duty_cycle": 50,
    "effect": 0,
    "frequency": 100,
    "green": 0,
    "h": 0,
    "height": 1,
    "hue_percent": 0,
    "id": 11,
    "joint": 1,
    "label_list": ["a"],
    "lb": 0,
    "level": 1,
    "lf": 0,
    "lights": [0],
    "line_type": 0,
    "message": "hi",
    "model_name": "m",
    "models": ["word"],
    "name": "smile",
    "newline": True,
    "number": 1,
    "option": 0,
    "pin": 1,
    "pose": 0,
    "position": 0,
    "r": 0,
    "rb": 0,
    "red": 0,
    "rf": 0,
    "saturation": 0,
    "speed": 10,
    "src_name": "a",
    "text": "hi",
    "theta": 0,
    "time": 100,
    "times": 1,
    "tone": "C4",
    "turn": 2,
    "turn_speed": 10,
    "unit": 0,
    "value": 0,
    "volume": 10,
    "x_speed": 0,
    "y_speed": 0,
    "z_speed": 0,
}

# `initialize` is called by the `got` fixture; `scan_device` searches
# the network rather than sending a request.
NOT_SWEPT = {"initialize", "scan_device"}

SDK_METHODS = sorted(
    name
    for name, _ in inspect.getmembers(ugot.UGOT, inspect.isfunction)
    if not name.startswith("_") and name not in NOT_SWEPT
)

# Longer than any wait the SDK makes itself in `SDK_METHODS`.
CALL_TIMEOUT_S = 15

# How a skipped request's warning begins, before the `UGOT` methods it
# names.
SKIPPED = "Not simulated yet, so skipped: "


# A fake robot for each test, so no warning is held back as one an
# earlier test drew.
@pytest.fixture
def robot():
    simulation = Simulation(
        default_arena(),
        mecanum.OUTLINE_CM,
        mecanum.motion_from_wheels,
        distance_sensor=mecanum.DISTANCE_SENSOR,
    )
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


def call(got: ugot.UGOT, name: str, **arguments) -> None:
    """Calls `got`'s method `name` with `arguments`, and an argument from
    `SDK_ARGUMENTS` for each other required parameter. A method that can
    wait waits, so the requests it sends from a thread of its own are
    sent before this returns.
    """
    method = getattr(got, name)
    parameters = inspect.signature(method).parameters
    required = [
        p.name
        for p in parameters.values()
        if p.default is inspect.Parameter.empty and p.name not in arguments
    ]
    missing = [p for p in required if p not in SDK_ARGUMENTS]
    assert not missing, f"add an argument for {missing} to SDK_ARGUMENTS"
    arguments |= {p: SDK_ARGUMENTS[p] for p in required}
    if "wait" in parameters:
        arguments["wait"] = True

    outcome = {}

    def run():
        try:
            result = method(**arguments)
            if inspect.isgenerator(result):
                list(result)
        except Exception as error:  # noqa: BLE001 (raised again below, in the test)
            outcome["error"] = error

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    thread.join(CALL_TIMEOUT_S)
    assert not thread.is_alive(), f"{name} didn't return"
    if "error" in outcome:
        raise outcome["error"]


def skipped(caplog) -> list[str]:
    """Returns the `UGOT` methods each skipped request's warning names."""
    return [
        r.getMessage().removeprefix(SKIPPED).split(" (")[0].split(". ")[0]
        for r in caplog.records
        if r.levelno == logging.WARNING and r.getMessage().startswith(SKIPPED)
    ]


def names(warned: str, name: str) -> bool:
    return re.search(rf"(^|, | or ){name}(,|$| or )", warned) is not None


@pytest.mark.parametrize("name", SDK_METHODS)
def test_every_sdk_method_completes(got, caplog, name):
    """Guards invariant: every-request-answered for the installed SDK,
    and that each warning for a skipped request names the method that
    sent it.
    """
    call(got, name)

    for warned in skipped(caplog):
        assert names(warned, name), f"{name}'s warning names {warned}"


# Wheel motor methods, which `SDK_ARGUMENTS`'s `id` drives as a wheel,
# with a motor that isn't a wheel: skipped, unlike a wheel, so their
# warnings are checked too.
@pytest.mark.parametrize(
    "name",
    [
        "read_motor_angle",
        "stop_motor",
        "turn_motor_angle",
        "turn_motor_speed",
        "turn_motor_speed_times",
    ],
)
def test_skipped_motor_method_is_named(got, caplog, name):
    call(got, name, id=12)

    warned = skipped(caplog)
    assert warned
    for warning in warned:
        assert names(warning, name), f"{name}'s warning names {warning}"
