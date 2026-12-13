import logging
from importlib.metadata import version

import grpc
import pytest
from ugot import ugot
from ugot.grpc_pb import device_pb2, device_pb2_grpc

from ugot_simulator import fake_robot, mecanum
from ugot_simulator.arena import default_arena
from ugot_simulator.simulation import Simulation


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


def warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_answers_model_and_language_as_the_robot(got):
    assert got.DEVICE.getDeviceModel() == "mecanum"
    language = got.DEVICE.getLanguage()
    assert (language.code, language.lang) == (0, "Global")


def test_unmodelled_request_warns_once_naming_the_methods_that_send_it(got, caplog):
    got.turn_servo_speed(7, 30)
    got.turn_servo_speed(7, 30)

    [warning] = [w for w in warnings(caplog) if "turn_servo_speed" in w]
    assert warning.startswith(
        "Not simulated yet, so skipped: turn_servo_speed or turn_servo_speed_times ("
    )
    assert 'deviceId: "7"' in warning


def test_methods_sharing_a_request_each_warn(got, caplog):
    got.turn_servo_speed(7, 30)
    got.turn_motor_speed(12, 30)

    assert any("turn_servo_speed or" in w for w in warnings(caplog))
    assert any("turn_motor_speed or" in w for w in warnings(caplog))


def test_request_no_sdk_method_sends_is_named_by_its_request(robot, caplog):
    with grpc.insecure_channel(f"127.0.0.1:{fake_robot.PORT}") as channel:
        device = device_pb2_grpc.DeviceServiceGrpcStub(channel)
        device.getBrightness(device_pb2.GetBrightnessRequest())

    assert any(
        w.startswith("Not simulated yet, so skipped: DeviceServiceGrpc/getBrightness")
        for w in warnings(caplog)
    )


def test_stream_ends_with_no_messages(got, caplog):
    assert got.knn_train("m", ["a"]) is None
    assert any("knn_train" in w for w in warnings(caplog))


def test_warns_about_an_untested_ugot(monkeypatch):
    monkeypatch.setattr(fake_robot, "TESTED_UGOT_VERSIONS", ("0.0.1",))
    assert f"ugot {version('ugot')} hasn't been tested" in (
        fake_robot.ugot_version_warning() or ""
    )


def test_tested_ugot_gets_no_warning(monkeypatch):
    monkeypatch.setattr(fake_robot, "TESTED_UGOT_VERSIONS", (version("ugot"),))
    assert fake_robot.ugot_version_warning() is None
