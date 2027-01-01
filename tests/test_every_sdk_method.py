"""Calls every public method of the installed SDK against the fake robot."""

import inspect
import logging
import re
import threading

import pytest
from ugot import ugot

from ugot_simulator.audio import Audio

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
    "duration": 20,
    "duration_ms": 20,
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

# A skipped request's warning, whether nothing simulates it or the
# simulated robot has no arm, as far as the `UGOT` methods it names.
SKIPPED = re.compile(
    r"(?:Not simulated yet|The simulated robot has no arm), so skipped: "
    r"(?P<methods>[\w, ]+)"
)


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
        found["methods"].rstrip()
        for r in caplog.records
        if r.levelno == logging.WARNING and (found := SKIPPED.match(r.getMessage()))
    ]


def names(warned: str, name: str) -> bool:
    return re.search(rf"(^|, | or ){name}(,|$| or )", warned) is not None


# Shorter moves than `SDK_ARGUMENTS`'s 1-second `unit=0` default.
METHOD_ARGUMENTS = {
    "mecanum_move_speed_times": {"speed": 80, "unit": 1},
    "mecanum_translate_speed_times": {"speed": 80, "unit": 1},
    "mecanum_turn_speed_times": {"speed": 280, "unit": 2},
}


class FastClock:
    """Advances on each read so audio playback answers without sleeping."""

    def __init__(self) -> None:
        self.now_s = 100.0

    def __call__(self) -> float:
        self.now_s += 5.0
        return self.now_s


@pytest.fixture
def got(start_simulation, connect_sdk):
    start_simulation(audio=Audio(FastClock()))
    return connect_sdk()


@pytest.mark.parametrize("name", SDK_METHODS)
def test_every_sdk_method_completes(got, caplog, name, request):
    """Guards invariant: every-request-answered for the installed SDK,
    and that each warning for a skipped request names the method that
    sent it.
    """
    # It uploads a photo to `fake_robot.PICTURE_PORT`.
    if name == "face_recognition_add_name":
        request.getfixturevalue("picture_server")
    call(got, name, **METHOD_ARGUMENTS.get(name, {}))

    for warned in skipped(caplog):
        assert names(warned, name), f"{name}'s warning names {warned}"


# The arm's methods, on the mecanum, which has none.
@pytest.mark.parametrize("name", [n for n in SDK_METHODS if "mechanical_" in n])
def test_skipped_arm_method_is_named(got, caplog, name):
    call(got, name)

    [warned] = skipped(caplog)
    assert names(warned, name), f"{name}'s warning names {warned}"


# Wheel motor methods, which `SDK_ARGUMENTS`'s `id` drives as a wheel,
# with a motor that isn't a wheel: skipped, unlike a wheel, so their
# warnings are checked too.
@pytest.mark.parametrize(
    "name",
    [
        "read_motor_angle",
        "read_motor_speed",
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
