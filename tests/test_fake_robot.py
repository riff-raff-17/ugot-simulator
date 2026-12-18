"""The fake robot through the SDK: its answers, the warnings for calls it
skips, and what a program starting does.
"""

import logging
import re
import socket
import threading
from importlib.metadata import version
from pathlib import Path

import grpc
import pytest
import requests
from ugot.grpc_pb import device_pb2, device_pb2_grpc

from ugot_simulator import fake_robot
from ugot_simulator.arena_file import default_arena
from ugot_simulator.registered_faces import RegisteredFaces
from ugot_simulator.simulation import WHEELS_STILL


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


def test_untested_ugot_warning_links_to_the_bug_report_form(monkeypatch):
    monkeypatch.setattr(fake_robot, "TESTED_UGOT_VERSIONS", ("0.0.1",))
    link = re.search(
        r"/issues/new\?template=(\S+)$", fake_robot.ugot_version_warning() or ""
    )
    assert link, "the warning doesn't end with a link to a new issue"
    assert (Path(__file__).parents[1] / ".github/ISSUE_TEMPLATE" / link[1]).is_file()


def test_tested_ugot_gets_no_warning(monkeypatch):
    monkeypatch.setattr(fake_robot, "TESTED_UGOT_VERSIONS", (version("ugot"),))
    assert fake_robot.ugot_version_warning() is None


@pytest.mark.usefixtures("simulator_ports")
def test_picture_port_in_use_only_warns(caplog):
    # As AirPlay Receiver holds it on a Mac.
    with socket.create_server(("127.0.0.1", fake_robot.PICTURE_PORT)):
        assert fake_robot.serve_pictures("127.0.0.1", RegisteredFaces()) is None
    [warning] = warnings(caplog)
    assert "face_recognition_add_name" in warning


@pytest.mark.usefixtures("picture_server")
def test_upload_with_no_file_fails():
    """The SDK reads any `code` but 0 as a failed upload."""
    response = requests.post(
        f"http://127.0.0.1:{fake_robot.PICTURE_PORT}/vision/picture",
        data={"file": "not a file"},
        timeout=5,
    )
    assert response.json()["code"] != 0


# A program starting, which its `initialize` marks (ADR-0021).

START = default_arena().start
# Yaw's place in `read_gyro_data`'s list.
YAW = 2


def test_initialize_starts_the_simulation_again(start_simulation, connect_sdk):
    """Fails too if the SDK's `initialize` stops sending `getLanguage`,
    which nothing else would show.
    """
    simulation = start_simulation()
    got = connect_sdk()
    got.mecanum_move_speed_times(0, 80, 8, 1)
    got.mecanum_turn_speed_times(2, 280, 28, 2)
    got.mecanum_move_xyz(0, 10, 0)

    got.initialize("127.0.0.1")
    snapshot = simulation.snapshot()
    assert snapshot.pose == START
    assert snapshot.motion.wheel_rpm == WHEELS_STILL
    assert snapshot.wheel_deg == WHEELS_STILL
    assert got.read_gyro_data()[YAW] == 0


def test_keep_position_leaves_the_robot_where_the_last_program_left_it(
    start_simulation, connect_sdk
):
    keep_position = threading.Event()
    simulation = start_simulation(keep_position=keep_position)
    got = connect_sdk()
    got.mecanum_move_speed_times(0, 80, 8, 1)

    # Set while the simulator runs, as the view's box is ticked.
    keep_position.set()
    got.initialize("127.0.0.1")
    pose = simulation.snapshot().pose
    assert (pose.x_cm, pose.y_cm, pose.heading_deg) == pytest.approx(
        (START.x_cm, START.y_cm + 8, START.heading_deg), abs=1e-6
    )

    keep_position.clear()
    got.initialize("127.0.0.1")
    assert simulation.snapshot().pose == START


def test_keep_position_still_gives_warnings_again(
    start_simulation, connect_sdk, caplog
):
    keep_position = threading.Event()
    keep_position.set()
    start_simulation(keep_position=keep_position)
    got = connect_sdk()
    got.balance_move_speed(0, 10)

    got.initialize("127.0.0.1")
    got.balance_move_speed(0, 10)
    skipped = [
        r for r in caplog.records if "skipped: balance_move_speed," in r.getMessage()
    ]
    assert len(skipped) == 2
