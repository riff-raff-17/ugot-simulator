"""The fake robot through the SDK: its answers, the warnings for calls it
skips, and what a program starting does.
"""

import http.client
import json
import logging
import re
import socket
import sys
import threading
import time
from importlib.metadata import version
from pathlib import Path

import grpc
import pytest
import requests
from ugot.grpc_pb import device_pb2, device_pb2_grpc

from ugot_simulator import fake_robot
from ugot_simulator.arena_file import default_arena
from ugot_simulator.registered_faces import RegisteredFaces
from ugot_simulator.simulation import ARM_UPRIGHT, STOPPED, WHEELS_STILL


def warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_answers_model_and_language_as_the_robot(got):
    assert got.DEVICE.getDeviceModel() == "mecanum"
    language = got.DEVICE.getLanguage()
    assert (language.code, language.lang) == (0, "Global")


def test_engineer_answers_its_model_and_drives_as_the_mecanum(
    start_simulation, connect_sdk, caplog
):
    """docs/robot-behaviour.md › Devices and model."""
    simulation = start_simulation(model="engineer")
    got = connect_sdk()
    assert got.DEVICE.getDeviceModel() == "engineer"

    got.model_common_move(20, 0)
    assert simulation.snapshot().motion.forward_cm_s == 20
    assert not warnings(caplog)


def test_unmodelled_request_warns_once_naming_the_methods_that_send_it(got, caplog):
    got.turn_servo_speed(7, 30)
    got.turn_servo_speed(7, 30)

    [warning] = [w for w in warnings(caplog) if "turn_servo_speed" in w]
    assert warning.startswith(
        "Not simulated yet, so skipped: turn_servo_speed or turn_servo_speed_times ("
    )
    assert 'deviceId: "7"' in warning


def test_skipped_calls_are_explained_once_for_each_program(
    got, simulator_address, caplog
):
    caplog.set_level(logging.INFO)

    def explanations() -> int:
        return sum("Skipped calls don't stop" in r.getMessage() for r in caplog.records)

    got.turn_servo_speed(7, 30)
    got.turn_motor_speed(12, 30)
    assert explanations() == 1
    got.initialize(simulator_address)
    got.turn_servo_speed(7, 30)
    assert explanations() == 2


def test_methods_sharing_a_request_each_warn(got, caplog):
    got.turn_servo_speed(7, 30)
    got.turn_motor_speed(12, 30)

    assert any("turn_servo_speed or" in w for w in warnings(caplog))
    assert any("turn_motor_speed or" in w for w in warnings(caplog))


def test_request_no_sdk_method_sends_is_named_by_its_request(
    robot, simulator_address, caplog
):
    with grpc.insecure_channel(f"{simulator_address}:{fake_robot.PORT}") as channel:
        device = device_pb2_grpc.DeviceServiceGrpcStub(channel)
        device.getBrightness(device_pb2.GetBrightnessRequest())

    assert any(
        w.startswith("Not simulated yet, so skipped: DeviceServiceGrpc/getBrightness")
        for w in warnings(caplog)
    )


def test_stream_ends_with_no_messages(got, caplog):
    assert got.knn_train("m", ["a"]) is None
    assert any("knn_train" in w for w in warnings(caplog))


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
def test_picture_port_in_use_only_warns(simulator_address, caplog):
    # As AirPlay Receiver holds it on a Mac.
    with socket.create_server((simulator_address, fake_robot.PICTURE_PORT)):
        assert fake_robot.serve_pictures(simulator_address, RegisteredFaces()) == []
    [warning] = warnings(caplog)
    assert "face_recognition_add_name" in warning


@pytest.fixture
def serve_pictures(simulator_ports, registered_faces):
    """Returns `fake_robot.serve_pictures`, taking pictures into
    `registered_faces`, whose servers are closed after the test.
    """
    running = []

    def serve(host: str) -> None:
        running.extend(fake_robot.serve_pictures(host, registered_faces))

    yield serve
    for server in running:
        server.close()


def takes_pictures(address: str) -> bool:
    """Returns whether an upload to `address` gets a `PictureServer`'s
    answer.
    """
    # Not `requests`, which would send it through a proxy the environment
    # names.
    upload = http.client.HTTPConnection(address, fake_robot.PICTURE_PORT, timeout=5)
    try:
        upload.request("POST", "/vision/picture", b"")
        return "code" in json.loads(upload.getresponse().read())
    except (OSError, ValueError):
        return False
    finally:
        upload.close()


# As `localhost` can mean `::1` first, where AirPlay Receiver would
# answer the upload.
@pytest.mark.usefixtures("ipv6_loopback")
@pytest.mark.serial
@pytest.mark.parametrize("host", ["127.0.0.1", "0.0.0.0"])
def test_pictures_are_taken_at_both_of_localhosts_addresses(
    serve_pictures, host, caplog
):
    serve_pictures(host)
    assert takes_pictures("127.0.0.1")
    assert takes_pictures("::1")
    assert not warnings(caplog)


@pytest.mark.usefixtures("ipv6_loopback")
@pytest.mark.serial
def test_picture_port_in_use_at_ipv6_loopback_warns(serve_pictures, caplog):
    with socket.create_server(("::1", fake_robot.PICTURE_PORT), family=socket.AF_INET6):
        serve_pictures("127.0.0.1")
        assert takes_pictures("127.0.0.1")
    [warning] = warnings(caplog)
    assert "localhost" in warning


@pytest.mark.serial
def test_picture_port_in_use_at_every_address_leaves_this_computers_own(
    serve_pictures, caplog
):
    """As AirPlay Receiver holds it on a Mac, under `--host 0.0.0.0`."""
    # Linux refuses 127.0.0.1 too beside a program at every address, and
    # refuses every address beside a program at any one, which macOS and
    # Windows don't.
    held = "127.0.0.2" if sys.platform == "linux" else "0.0.0.0"
    with socket.create_server((held, fake_robot.PICTURE_PORT)):
        serve_pictures("0.0.0.0")
        assert takes_pictures("127.0.0.1")
    [warning] = warnings(caplog)
    assert "got.initialize('127.0.0.1')" in warning


@pytest.mark.usefixtures("picture_server")
def test_upload_with_no_file_fails(simulator_address):
    """The SDK reads any `code` but 0 as a failed upload."""
    response = requests.post(
        f"http://{simulator_address}:{fake_robot.PICTURE_PORT}/vision/picture",
        data={"file": "not a file"},
        timeout=5,
    )
    assert response.json()["code"] != 0


@pytest.mark.usefixtures("picture_server")
@pytest.mark.parametrize("length", ["abc", "-1", str(10**12)])
def test_upload_of_no_length_it_can_read_fails_unread(simulator_address, length):
    upload = http.client.HTTPConnection(
        simulator_address, fake_robot.PICTURE_PORT, timeout=5
    )
    upload.putrequest("POST", "/vision/picture")
    upload.putheader("Content-Length", length)
    upload.endheaders()
    assert json.loads(upload.getresponse().read())["code"] != 0
    upload.close()


@pytest.mark.usefixtures("picture_server")
def test_upload_that_stops_arriving_is_closed(simulator_address, monkeypatch):
    monkeypatch.setattr(fake_robot, "_UPLOAD_TIMEOUT_S", 0.1)
    upload = socket.create_connection((simulator_address, fake_robot.PICTURE_PORT), 5)
    upload.sendall(b"POST /vision/picture HTTP/1.1\r\nContent-Length: 10\r\n\r\n")
    assert upload.recv(1) == b""
    upload.close()


# A program starting, which its `initialize` marks (ADR-0021).

START = default_arena().start
# Yaw's place in `read_gyro_data`'s list.
YAW = 2


def test_initialize_starts_the_simulation_again(
    start_simulation, connect_sdk, simulator_address
):
    """Fails too if the SDK's `initialize` stops sending `getLanguage`,
    which nothing else would show.
    """
    simulation = start_simulation()
    got = connect_sdk()
    got.mecanum_move_speed_times(0, 80, 8, 1)
    got.mecanum_turn_speed_times(2, 280, 28, 2)
    got.mecanum_move_xyz(0, 10, 0)

    got.initialize(simulator_address)
    snapshot = simulation.snapshot()
    assert snapshot.pose == START
    assert snapshot.motion.wheel_rpm == WHEELS_STILL
    assert snapshot.wheel_deg == WHEELS_STILL
    assert got.read_gyro_data()[YAW] == 0


def test_keep_position_leaves_the_robot_where_the_last_program_left_it(
    start_simulation, connect_sdk, simulator_address
):
    keep_position = threading.Event()
    simulation = start_simulation(keep_position=keep_position)
    got = connect_sdk()
    got.mecanum_move_speed_times(0, 80, 8, 1)

    # Set while the simulator runs, as the view's box is ticked.
    keep_position.set()
    got.initialize(simulator_address)
    pose = simulation.snapshot().pose
    assert (pose.x_cm, pose.y_cm, pose.heading_deg) == pytest.approx(
        (START.x_cm, START.y_cm + 8, START.heading_deg), abs=1e-6
    )

    keep_position.clear()
    got.initialize(simulator_address)
    assert simulation.snapshot().pose == START


def test_keep_position_still_gives_warnings_again(
    start_simulation, connect_sdk, simulator_address, caplog
):
    keep_position = threading.Event()
    keep_position.set()
    start_simulation(keep_position=keep_position)
    got = connect_sdk()
    got.balance_move_speed(0, 10)

    got.initialize(simulator_address)
    got.balance_move_speed(0, 10)
    skipped = [
        r for r in caplog.records if "skipped: balance_move_speed," in r.getMessage()
    ]
    assert len(skipped) == 2


def test_warn_once_warnings_fire_again_when_a_program_starts(
    start_simulation, connect_sdk, caplog
):
    start_simulation()
    got = connect_sdk()
    for _ in range(2):
        got.play_sound("yankee doodle", wait=True)
    assert len(warnings(caplog)) == 1

    got = connect_sdk()
    got.play_sound("yankee doodle", wait=True)
    assert len(warnings(caplog)) == 2


def test_program_in_drive_mode_runs_without_moving_the_robot(
    start_simulation, connect_sdk, caplog
):
    """ADR-0047."""
    simulation = start_simulation()
    got = connect_sdk()
    simulation.set_drive_mode(True)

    started_s = time.monotonic()
    got.mecanum_move_speed_times(0, 80, 24, 1)
    # As long as the move takes, so the program doesn't race ahead.
    assert time.monotonic() - started_s > 0.25
    got.mecanum_move_xyz(0, 10, 0)
    got.mecanum_motor_control(20, 20, 20, 20)
    got.mecanum_stop()
    assert simulation.snapshot().pose == START
    assert got.read_distance_data(21) > 0

    def drive_warnings() -> list[str]:
        return [w for w in warnings(caplog) if "driven from the keyboard" in w]

    assert len(drive_warnings()) == 1
    # Once more each time drive mode is turned on.
    simulation.set_drive_mode(False)
    simulation.set_drive_mode(True)
    got.mecanum_move_xyz(0, 10, 0)
    assert len(drive_warnings()) == 2


@pytest.mark.parametrize(
    "command",
    [
        lambda got: got.mecanum_move_speed_times(0, 80, 4, 1),
        lambda got: got.mecanum_move_xyz(0, 10, 0),
        lambda got: got.mecanum_motor_control(20, 20, 20, 20),
        lambda got: got.turn_motor_speed(11, 30),
        lambda got: got.turn_motor_angle(11, 90, 20),
    ],
    ids=[
        "move_speed_times",
        "move_xyz",
        "motor_control",
        "turn_motor_speed",
        "turn_motor_angle",
    ],
)
def test_program_in_drive_mode_warns_for_each_chassis_command(
    start_simulation, connect_sdk, caplog, command
):
    simulation = start_simulation()
    got = connect_sdk()
    simulation.set_drive_mode(True)
    command(got)
    time.sleep(0.05)
    assert simulation.snapshot().pose == START
    [warning] = warnings(caplog)
    assert "driven from the keyboard" in warning


@pytest.mark.parametrize(
    "command",
    [
        lambda got: got.mechanical_joint_control(30, 0, 0, 20),
        lambda got: got.mechanical_single_joint_control(1, 30, 20),
        lambda got: got.mechanical_arms_restory(),
        lambda got: got.mechanical_move_axis(20, 10, 0, 20),
        lambda got: got.turn_servo_angle(51, 30, 20),
        lambda got: got.turn_servo_speed(51, 20),
        lambda got: got.mechanical_clamp_release(),
    ],
)
def test_program_in_drive_mode_doesnt_move_the_arm(
    start_simulation, connect_sdk, caplog, command
):
    simulation = start_simulation(model="engineer")
    got = connect_sdk()
    simulation.set_drive_mode(True)
    command(got)
    time.sleep(0.1)
    snapshot = simulation.snapshot()
    assert (snapshot.arm_deg, snapshot.clamp_cm) == (ARM_UPRIGHT, 0)
    [warning] = warnings(caplog)
    assert "can't move the robot or its arm" in warning


def test_reading_and_stopping_the_arm_in_drive_mode_leave_it_steered(
    start_simulation, connect_sdk, caplog
):
    simulation = start_simulation(model="engineer")
    got = connect_sdk()
    simulation.set_drive_mode(True)
    simulation.steer(STOPPED, 60, arm_left_deg_s=60)
    assert got.mechanical_get_clamp_status() == 1
    got.read_servo_angle(51)
    got.stop_servo(51)
    got.stop_all_servos()
    before = simulation.snapshot().arm_deg.joint1
    time.sleep(0.1)
    assert simulation.snapshot().arm_deg.joint1 > before
    assert not warnings(caplog)


def test_stopping_in_drive_mode_draws_no_warning(start_simulation, connect_sdk, caplog):
    simulation = start_simulation()
    got = connect_sdk()
    simulation.set_drive_mode(True)
    got.mecanum_stop()
    got.mecanum_move_xyz(0, 0, 0)
    assert not warnings(caplog)


@pytest.mark.parametrize("keep", [False, True])
def test_program_starting_turns_drive_mode_off(
    start_simulation, connect_sdk, simulator_address, keep
):
    keep_position = threading.Event()
    simulation = start_simulation(keep_position=keep_position)
    got = connect_sdk()
    simulation.set_drive_mode(True)
    if keep:
        keep_position.set()

    got.initialize(simulator_address)
    assert not simulation.drive_mode
    got.mecanum_move_xyz(0, 10, 0)
    assert simulation.snapshot().motion.forward_cm_s == 10
