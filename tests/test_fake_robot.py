import logging
from importlib.metadata import version

import grpc
from ugot.grpc_pb import device_pb2, device_pb2_grpc

from ugot_simulator import fake_robot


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


def test_warning_is_given_again_once_a_program_starts(got, caplog):
    """A program's `initialize` marks its start (ADR-0014)."""
    got.turn_servo_speed(7, 30)
    got.initialize("127.0.0.1")
    got.turn_servo_speed(7, 30)
    got.turn_servo_speed(7, 30)

    assert len([w for w in warnings(caplog) if "turn_servo_speed" in w]) == 2


def test_skipped_calls_are_explained_once_for_each_program(got, caplog):
    caplog.set_level(logging.INFO)

    def explanations() -> int:
        return sum("Skipped calls don't stop" in r.getMessage() for r in caplog.records)

    got.turn_servo_speed(7, 30)
    got.turn_motor_speed(12, 30)
    assert explanations() == 1
    got.initialize("127.0.0.1")
    got.turn_servo_speed(7, 30)
    assert explanations() == 2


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
