"""The mecanum chassis: its kinematics, and the robot driven through the SDK."""

import logging
import math
import threading
import time
from dataclasses import replace

import grpc
import pytest
from ugot import ugot
from ugot.grpc_pb import model_pb2, model_pb2_grpc

from ugot_simulator import fake_robot, mecanum
from ugot_simulator.arena import Arena, Obstacle, Pose, Prop
from ugot_simulator.simulation import ARM_UPRIGHT, WHEELS_STILL, Simulation, Wheels

START = Pose(200, 200, 0)
OPEN_ARENA = Arena(
    width_cm=400, depth_cm=400, wall_height_cm=15, obstacles=(), start=START
)

# Longer than any move in these tests takes, in seconds.
MOVE_TIMEOUT_S = 5


@pytest.fixture
def simulator(start_simulation, connect_sdk):
    """Returns a function that starts a simulation in an arena, default
    `OPEN_ARENA`, of a robot built as `model`, and returns it and an SDK
    connected to it.
    """

    def start(
        arena: Arena = OPEN_ARENA, model: str = mecanum.MODELS[0]
    ) -> tuple[Simulation, ugot.UGOT]:
        return start_simulation(arena, model=model), connect_sdk()

    return start


def in_thread(call) -> threading.Thread:
    thread = threading.Thread(target=call, daemon=True)
    thread.start()
    return thread


def wait_for_move(simulation: Simulation) -> None:
    """Waits until a timed, distance or angle move is in progress."""
    deadline = time.monotonic() + MOVE_TIMEOUT_S
    while simulation.snapshot().move_left_s is None:
        assert time.monotonic() < deadline, "no move started"
        time.sleep(0.005)


def assert_pose(pose: Pose, x_cm: float, y_cm: float, heading_deg: float) -> None:
    assert (pose.x_cm, pose.y_cm, pose.heading_deg) == pytest.approx(
        (x_cm, y_cm, heading_deg), abs=1e-6
    )


def signs(wheels: Wheels) -> tuple[int, ...]:
    return tuple(int(math.copysign(1, rpm)) if rpm else 0 for rpm in wheels)


# Kinematics


def test_forward_turns_every_wheel_at_the_speed_over_its_circumference():
    rpm = 10 / (math.pi * mecanum.WHEEL_DIAMETER_CM) * 60
    assert mecanum.motion(0, 10, 0).wheel_rpm == pytest.approx((rpm,) * 4)


def test_wheel_directions_match_the_robot():
    """docs/robot-behaviour.md › Wheels."""
    assert signs(mecanum.motion(10, 0, 0).wheel_rpm) == (1, -1, -1, 1)
    assert signs(mecanum.motion(0, 0, 45).wheel_rpm) == (-1, 1, -1, 1)


def test_robot_fills_its_outline():
    """29 cm long and 21 wide: docs/robot-behaviour.md › Measurements."""
    simulation = mecanum.simulation(OPEN_ARENA)

    def blocked(x_cm: float, y_cm: float) -> bool:
        return simulation.blocks_start(replace(OPEN_ARENA, start=Pose(x_cm, y_cm, 0)))

    assert not blocked(10.5, 14.5)
    assert blocked(10.4, 14.5)
    assert blocked(10.5, 14.4)


@pytest.mark.parametrize("velocity", [(10, 0, 0), (0, 10, 0), (0, 0, 45), (3, -7, 20)])
def test_motion_from_wheels_inverts_motion(velocity):
    driven = mecanum.motion_from_wheels(mecanum.motion(*velocity).wheel_rpm)
    assert (
        driven.right_cm_s,
        driven.forward_cm_s,
        driven.left_turn_deg_s,
    ) == pytest.approx(velocity)


# Through the SDK


@pytest.mark.parametrize(
    "move, x_cm, y_cm, heading_deg",
    [
        (lambda got: got.mecanum_move_speed_times(0, 80, 8, 1), 200, 208, 0),
        (lambda got: got.mecanum_move_speed_times(1, 80, 8, 1), 200, 192, 0),
        (lambda got: got.mecanum_translate_speed_times(90, 80, 8, 1), 208, 200, 0),
        (lambda got: got.mecanum_translate_speed_times(-90, 80, 8, 1), 192, 200, 0),
        (lambda got: got.mecanum_turn_speed_times(2, 280, 28, 2), 200, 200, 28),
        (lambda got: got.mecanum_turn_speed_times(3, 280, 28, 2), 200, 200, -28),
    ],
    ids=["forward", "backward", "right", "left", "turn left", "turn right"],
)
def test_distance_and_angle_moves_end_exactly(simulator, move, x_cm, y_cm, heading_deg):
    simulation, got = simulator()
    move(got)

    snapshot = simulation.snapshot()
    assert_pose(snapshot.pose, x_cm, y_cm, heading_deg)
    assert snapshot.motion.wheel_rpm == WHEELS_STILL


def test_timed_move_answers_when_done(simulator):
    """Guards invariant: moves-answer-when-done."""
    simulation, got = simulator()
    # The simulation's clock, as `Simulation` says.
    started = time.perf_counter()
    got.mecanum_move_speed_times(0, 10, 1, 0)

    assert 1 <= time.perf_counter() - started < 1 + MOVE_TIMEOUT_S
    assert_pose(simulation.snapshot().pose, 200, 210, 0)


def test_distance_move_at_speed_0_ends_at_once(simulator):
    simulation, got = simulator()
    got.mecanum_move_speed_times(0, 0, 20, 1)
    # `mecanum_turn_speed_times` clamps speed to at least 5; send 0 directly.
    got.MODEL.mecanum_move_control(rotate_speed=0, target_angle=90)
    assert_pose(simulation.snapshot().pose, 200, 200, 0)


@pytest.mark.parametrize(
    "drive, stop, wheel_signs",
    [
        (
            lambda got: got.mecanum_move_xyz(10, 0, 0),
            lambda got: got.mecanum_stop(),
            (1, -1, -1, 1),
        ),
        (
            lambda got: got.mecanum_move_speed(0, 10),
            lambda got: got.stop_chassis(),
            (1, 1, 1, 1),
        ),
        (
            lambda got: got.mecanum_turn_speed(2, 45),
            lambda got: got.mecanum_stop(),
            (-1, 1, -1, 1),
        ),
        (
            lambda got: got.mecanum_motor_control(60, 60, 60, 60),
            lambda got: got.mecanum_stop(),
            (1, 1, 1, 1),
        ),
    ],
    ids=["xyz", "move speed", "turn speed", "motor control"],
)
def test_continuous_move_keeps_going_until_stopped(simulator, drive, stop, wheel_signs):
    simulation, got = simulator()
    drive(got)
    time.sleep(0.05)
    moving = simulation.snapshot()
    stop(got)
    stopped = simulation.snapshot()
    time.sleep(0.05)

    assert moving.pose != START
    assert signs(moving.motion.wheel_rpm) == wheel_signs
    assert stopped.motion.wheel_rpm == WHEELS_STILL
    assert simulation.snapshot().pose == stopped.pose


def test_motor_control_drives_at_the_wheels_speed(simulator):
    """The robot's speed at 60 RPM and turning lever from its wheel
    spacing: docs/robot-behaviour.md › Wheels and Measurements.
    """
    simulation, got = simulator()
    got.mecanum_motor_control(60, 60, 60, 60)

    motion = simulation.snapshot().motion
    assert (motion.right_cm_s, motion.forward_cm_s, motion.left_turn_deg_s) == (
        pytest.approx((0, 25.1, 0), abs=0.05)
    )
    # Asymmetric speeds strafe right rather than turning or driving ahead.
    got.mecanum_motor_control(60, -60, -60, 60)
    motion = simulation.snapshot().motion
    assert (motion.right_cm_s, motion.forward_cm_s, motion.left_turn_deg_s) == (
        pytest.approx((25.1, 0, 0), abs=0.05)
    )
    # 8 cm wheels, centres 18 cm apart side to side and 21 front to back.
    got.mecanum_motor_control(-60, 60, -60, 60)
    motion = simulation.snapshot().motion
    assert (motion.right_cm_s, motion.forward_cm_s, motion.left_turn_deg_s) == (
        pytest.approx((0, 0, 73.85), abs=0.05)
    )
    got.mecanum_stop()


def test_move_whose_program_has_gone_lets_its_worker_go(
    start_simulation, simulator_address, monkeypatch
):
    # One worker, which a handler still waiting for the move would keep
    # from the next request.
    monkeypatch.setattr(fake_robot, "MAX_WORKERS", 1)
    simulation = start_simulation(OPEN_ARENA)
    with grpc.insecure_channel(f"{simulator_address}:{fake_robot.PORT}") as channel:
        robot = model_pb2_grpc.ModelServiceGrpcStub(channel)
        move = model_pb2.ModelControlRequest(type="mecanum")
        move.params.linear_speed = 5
        move.params.time = 60
        waiting = robot.modelCommonControl.future(move)
        wait_for_move(simulation)
        # As Ctrl+C stops a program mid-move.
        waiting.cancel()
        robot.mecanumStop(
            model_pb2.MecanumStopRequest(type="all"), timeout=MOVE_TIMEOUT_S
        )


@pytest.mark.parametrize(
    "command",
    [
        lambda got: got.mecanum_stop(),
        lambda got: got.mecanum_move_speed_times(0, 80, 8, 1),
        lambda got: got.mecanum_motor_control(-20, -20, -20, -20),
    ],
    ids=["stop", "distance move", "motor control"],
)
def test_command_ends_a_timed_move_in_progress(simulator, command):
    """These answer the move's request at once: docs/robot-behaviour.md › Moving."""
    simulation, got = simulator()
    timed = in_thread(lambda: got.mecanum_move_speed_times(0, 10, 10, 0))
    wait_for_move(simulation)
    command(got)

    timed.join(MOVE_TIMEOUT_S)
    assert not timed.is_alive()
    got.mecanum_stop()


def test_continuous_move_keeps_a_timed_move_waiting(simulator):
    """The move's request waits past its time: docs/robot-behaviour.md › Moving."""
    simulation, got = simulator()
    timed = in_thread(lambda: got.mecanum_move_speed_times(0, 10, 1, 0))
    wait_for_move(simulation)
    got.mecanum_move_xyz(0, -10, 0)
    time.sleep(1.2)

    assert timed.is_alive()
    assert signs(simulation.snapshot().motion.wheel_rpm) == (-1, -1, -1, -1)
    got.mecanum_stop()
    timed.join(MOVE_TIMEOUT_S)
    assert not timed.is_alive()


def test_obstacle_stops_a_distance_move(simulator):
    obstacle = Obstacle(200, 200 + mecanum.OUTLINE_CM[0] / 2 + 5 + 10, 60, 20, 30)
    simulation, got = simulator(
        Arena(
            width_cm=400,
            depth_cm=400,
            wall_height_cm=15,
            obstacles=(obstacle,),
            start=START,
        )
    )
    got.mecanum_move_speed_times(0, 80, 20, 1)

    assert simulation.snapshot().pose.y_cm == pytest.approx(205, abs=0.01)


def test_another_models_request_is_skipped_with_a_warning(simulator, caplog):
    simulation, got = simulator()
    got.balance_move_speed(0, 10)
    time.sleep(0.1)

    assert simulation.snapshot().pose == START
    assert any(
        "skipped: balance_move_speed," in r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING
    )


# Wheel motors through the SDK: docs/robot-behaviour.md › Mecanum robot.

WHEEL_IDS = list(mecanum.WHEEL_IDS)


def test_motor_speeds_read_in_each_motors_own_sign(simulator):
    _, got = simulator()
    got.mecanum_motor_control(20, 20, 20, 20)
    assert got.read_motor_speed(WHEEL_IDS) == {
        "11": -20,
        "31": -20,
        "41": 20,
        "61": 20,
    }
    got.turn_motor_speed(11, 30)
    assert got.read_motor_speed(11) == {"11": 30}
    got.mecanum_stop()
    got.stop_all_servos()


def test_wheel_motors_drive_the_robot(simulator):
    simulation, got = simulator()
    got.turn_motor_speed([11, 31], -60)
    got.turn_motor_speed([41, 61], 60)

    motion = simulation.snapshot().motion
    # At 60 RPM, a wheel's circumference a second.
    forward_cm_s = math.pi * mecanum.WHEEL_DIAMETER_CM
    assert (motion.right_cm_s, motion.forward_cm_s, motion.left_turn_deg_s) == (
        pytest.approx((0, forward_cm_s, 0))
    )
    got.stop_motor(WHEEL_IDS)
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL


def test_motor_turns_to_an_angle_read_in_its_own_sign(simulator):
    simulation, got = simulator()
    got.turn_motor_angle([11, 61], 90, 100, wait=True)
    time.sleep(0.05)

    assert got.read_motor_angle(WHEEL_IDS) == {"11": 90, "31": 0, "41": 0, "61": 90}
    assert simulation.snapshot().wheel_deg == pytest.approx((-90, 90, 0, 0))


def test_motor_turned_to_180_either_way_reads_as_the_robots(simulator):
    _, got = simulator()
    for deg in (180, -180):
        got.turn_motor_angle([11, 61], deg, 100, wait=True)
        time.sleep(0.05)
        assert got.read_motor_angle([11, 61]) == {"11": deg, "61": deg}


def test_reading_a_motors_angle_stops_it(simulator):
    _, got = simulator()
    got.turn_motor_speed(WHEEL_IDS, 30)
    got.read_motor_angle(11)

    assert got.read_motor_speed(WHEEL_IDS) == {"11": 0, "31": 30, "41": 30, "61": 30}
    got.stop_all_servos()


def test_chassis_move_keeps_its_wheels_from_motor_commands(simulator):
    simulation, got = simulator()
    got.mecanum_move_speed(0, 10)
    moving = simulation.snapshot().motion
    got.turn_motor_speed(11, 40)
    got.turn_motor_angle(31, 90, 100)
    got.read_motor_angle(WHEEL_IDS)
    got.stop_all_servos()

    assert simulation.snapshot().motion == moving
    got.mecanum_stop()


def test_mecanum_stop_leaves_wheels_turned_by_turn_motor_speed(simulator):
    simulation, got = simulator()
    got.turn_motor_speed(11, 30)
    got.mecanum_stop()

    assert got.read_motor_speed(11) == {"11": 30}
    got.stop_all_servos()
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL


def test_motor_request_naming_another_device_is_skipped_with_a_warning(
    simulator, caplog
):
    simulation, got = simulator()
    got.turn_motor_speed([11, 21], 30)

    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL
    assert any(
        "skipped: turn_motor_speed or" in r.getMessage()
        for r in caplog.records
        if r.levelno == logging.WARNING
    )


# Each model's devices: docs/robot-behaviour.md › Devices and
# docs/robot-behaviour.md › Engineer.
MECANUM_DEVICES = [
    ("Infrared", "21", "V1.1.8"),
    ("motor", "11", "V2.1.7_S_20230529"),
    ("motor", "31", "V2.1.7_S_20230529"),
    ("motor", "41", "V2.1.7_S_20230529"),
    ("motor", "61", "V2.1.7_S_20230529"),
    ("power", "71", "1.0.17"),
]
ARM_DEVICES = [
    ("Clamp", "51", "V1.2.7"),
    ("servo", "51", "V2.1.9_T_20231110"),
    ("servo", "52", "V2.1.9_T_20231110"),
    ("servo", "53", "V2.1.9_T_20231110"),
]


def test_devices_are_listed_as_each_models_robot_does(start_simulation, connect_sdk):
    simulation = start_simulation(OPEN_ARENA)
    got = connect_sdk()

    def listed() -> list[tuple[str, str, str]]:
        devices = got.get_peripheral_devices_list()
        assert not any(device["serial"] for device in devices)
        return sorted((d["type"], d["deviceId"], d["firmware"]) for d in devices)

    assert listed() == MECANUM_DEVICES
    simulation.use_model("engineer")
    assert listed() == sorted(MECANUM_DEVICES + ARM_DEVICES)
    simulation.use_model("mecanum")
    assert listed() == MECANUM_DEVICES


# The distance sensor through the SDK:
# docs/robot-behaviour.md › Distance sensor.

# The robot's, written out so that the simulator's are checked against
# them: docs/robot-behaviour.md › Devices, and its range
# docs/robot-behaviour.md › Distance sensor.
SENSOR_ID = 21
SENSOR_RANGE_CM = 250
# From the robot's centre to the sensor's face.
SENSOR_AHEAD_CM = 11


@pytest.mark.parametrize(
    ("start", "expected_cm"),
    [
        (START, OPEN_ARENA.depth_cm - START.y_cm - SENSOR_AHEAD_CM),
        (Pose(100, 200, 90), 100 - SENSOR_AHEAD_CM),
        # Whole millimetres.
        (Pose(200, 200.04, 0), OPEN_ARENA.depth_cm - 200 - SENSOR_AHEAD_CM),
    ],
    ids=["ahead", "turned left", "rounded"],
)
def test_distance_sensor_reads_from_its_face_to_the_wall_ahead(
    simulator, start, expected_cm
):
    _, got = simulator(replace(OPEN_ARENA, start=start))
    assert got.read_distance_data(SENSOR_ID) == expected_cm


def test_distance_sensor_reads_an_obstacle_ahead(simulator):
    _, got = simulator(replace(OPEN_ARENA, obstacles=(Obstacle(200, 260, 20, 20, 30),)))
    assert got.read_distance_data(SENSOR_ID) == 250 - START.y_cm - SENSOR_AHEAD_CM


def test_distance_sensor_reads_its_range_with_nothing_nearer(simulator):
    _, got = simulator(replace(OPEN_ARENA, depth_cm=1000))
    assert got.read_distance_data(SENSOR_ID) == SENSOR_RANGE_CM


def test_distance_sensor_with_another_id_reads_minus_1(simulator):
    _, got = simulator()
    assert got.read_distance_data(SENSOR_ID + 1) == -1


# The gyro and attitude through the SDK:
# docs/robot-behaviour.md › Gyro and attitude.

# In `read_gyro_data`'s list.
YAW, GYRO_Z = 2, 5


def test_yaw_starts_at_0_and_follows_turns(simulator):
    # Started facing 30° left, which yaw doesn't count.
    _, got = simulator(replace(OPEN_ARENA, start=replace(START, heading_deg=30)))
    assert got.read_gyro_data()[YAW] == 0

    got.mecanum_turn_speed_times(2, 280, 90, 2)  # Left 90°.
    assert got.read_gyro_data()[YAW] == pytest.approx(90)
    got.mecanum_turn_speed_times(3, 280, 120, 2)  # Right 120°.
    assert got.read_gyro_data()[YAW] == pytest.approx(-30)


def test_yaw_wraps_past_180(simulator):
    _, got = simulator()
    got.mecanum_turn_speed_times(2, 270, 270, 2)  # Left 270°.
    assert got.read_gyro_data()[YAW] == pytest.approx(-90)


def test_gyro_reads_the_turn_rate_in_radians_per_second(simulator):
    _, got = simulator()
    got.mecanum_turn_speed(2, 45)
    time.sleep(0.1)
    assert got.read_gyro_data()[GYRO_Z] == pytest.approx(math.radians(45), abs=0.01)

    got.mecanum_stop()
    assert got.read_gyro_data()[GYRO_Z] == 0


def test_gyro_reads_no_turn_when_a_wall_stops_it(simulator):
    # Square against the far wall, which a turn would push a corner into.
    against = replace(START, y_cm=OPEN_ARENA.depth_cm - mecanum.OUTLINE_CM[0] / 2)
    _, got = simulator(replace(OPEN_ARENA, start=against))
    got.mecanum_turn_speed(2, 45)
    time.sleep(0.1)

    gyro = got.read_gyro_data()
    assert (gyro[YAW], gyro[GYRO_Z]) == (0, 0)
    got.mecanum_stop()


def test_flat_and_still_it_reads_gravity_and_screen_up(simulator):
    _, got = simulator()
    assert got.read_gyro_data() == [0, 0, 0, 0, 0, 0, 0, 0, 9.81]
    assert got.get_attitude() == [False, False, False, False, True, False, False]


# The Engineer's arm: docs/robot-behaviour.md › Engineer.


def wait_for_arm(simulation: Simulation, arm_deg: tuple[float, ...]) -> None:
    """Waits until the arm's joints are at `arm_deg`."""
    deadline = time.monotonic() + MOVE_TIMEOUT_S
    while simulation.snapshot().arm_deg != arm_deg:
        assert time.monotonic() < deadline, simulation.snapshot().arm_deg
        time.sleep(0.005)


def test_joints_turn_over_their_time_while_the_program_goes_on(simulator):
    simulation, got = simulator(model="engineer")
    # The simulation's clock, as `Simulation` says.
    started = time.perf_counter()
    got.mechanical_joint_control(-90, 0, 45, 300)
    turning = simulation.snapshot().arm_deg
    assert time.perf_counter() - started < 0.3
    assert turning.joint1 > -90

    wait_for_arm(simulation, (-90, 0, 45))
    assert time.perf_counter() - started >= 0.3


def test_single_joint_turns_alone_within_its_range(simulator, caplog):
    simulation, got = simulator(model="engineer")
    got.mechanical_single_joint_control(2, 200, 20)
    wait_for_arm(simulation, (0, 110, 0))
    got.mechanical_single_joint_control(2, -200, 20)
    wait_for_arm(simulation, (0, -80, 0))

    assert not [r for r in caplog.records if r.levelno == logging.WARNING]


def test_a_program_ending_stops_the_arm_where_it_is(simulator):
    """Its cleanup sends what `stop_all_servos` does. The clamp carries on."""
    simulation, got = simulator(model="engineer")
    # The longest the SDK sends, so it's still turning when it's stopped.
    got.mechanical_joint_control(90, 0, 0, 5000)
    got.mechanical_clamp_release()
    got.stop_all_servos()
    stopped = simulation.snapshot().arm_deg
    assert 0 < stopped.joint1 < 90
    time.sleep(mecanum.ARM.clamp_s)
    snapshot = simulation.snapshot()
    assert snapshot.arm_deg == stopped
    assert snapshot.clamp_cm == mecanum.ARM.clamp_open_cm


def test_stopping_one_motor_leaves_the_arm_turning(simulator):
    simulation, got = simulator(model="engineer")
    got.mechanical_joint_control(30, 0, 0, 200)
    got.stop_motor(11)
    wait_for_arm(simulation, (30, 0, 0))


@pytest.mark.parametrize(
    "method, arguments",
    [
        ("mechanical_joint_control", (0, 0, 0, 20)),
        ("mechanical_arms_restory", ()),
        ("mechanical_move_axis", (0, 0, 0, 20)),
        ("mechanical_clamp_release", ()),
        ("mechanical_get_clamp_status", ()),
        ("turn_servo_angle", (51, 0, 20)),
        ("turn_servo_speed", (52, 5)),
        ("read_servo_angle", (53,)),
        ("stop_servo", ([51, 52, 53],)),
    ],
)
def test_arm_of_a_robot_with_none_says_how_to_give_it_one(
    simulator, caplog, method, arguments
):
    simulation, got = simulator()
    getattr(got, method)(*arguments)

    [warning] = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert method in warning.getMessage()
    assert "choose Engineer in the Model list" in warning.getMessage()
    assert warning.from_program
    assert simulation.snapshot().arm_deg == ARM_UPRIGHT
    assert simulation.clamp_closes()


def test_reset_folds_the_arm_and_leaves_the_clamp_open(simulator, caplog):
    simulation, got = simulator(model="engineer")
    got.mechanical_clamp_release()
    got.mechanical_arms_restory()
    assert simulation.snapshot().arm_deg != (0, -51, 50)
    wait_for_arm(simulation, (0, -51, 50))
    assert not simulation.clamp_closes()
    assert not [r for r in caplog.records if r.levelno == logging.WARNING]


@pytest.mark.parametrize(
    "r_cm, h_cm, joint2, joint3",
    [
        (20, 10, 7, 49),
        (20, 7, -17, 71),
        (20, 5, -30, 80),
        (18, 7, -25, 89),
        (18, 10, -3, 70),
        (16, 12, 9, 69),
        (14, 14, 24, 61),
        (10, 17, 56, 37),
        (22, 5, -18, 58),
        (22, 7, -5, 46),
        (21, 10, 13, 34),
    ],
)
def test_move_axis_turns_the_joints_as_the_robot_read_them(r_cm, h_cm, joint2, joint3):
    """The readings `docs/robot-behaviour.md › Positions` rests on, whose
    servos read to a degree.
    """
    assert mecanum._joints_at(r_cm, h_cm, math.degrees(0.5)) == pytest.approx(
        (math.degrees(0.5), joint2, joint3), abs=2
    )


@pytest.mark.parametrize("r_cm, h_cm", [(22, 10), (24.9, 18.2), (15, 10), (7, 0)])
def test_move_axis_out_of_reach_returns_none(r_cm, h_cm):
    assert mecanum._joints_at(r_cm, h_cm, 0) is None


def test_move_axis_through_the_sdk_moves_in_reach_and_warns_out_of_reach(
    simulator, caplog
):
    simulation, got = simulator(model="engineer")
    got.mechanical_move_axis(22, 10, 0, 20)
    assert simulation.snapshot().arm_deg == ARM_UPRIGHT
    [warning] = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert "can't reach r 22, h 10" in warning.getMessage()

    got.mechanical_move_axis(20, 10, 0.5, 20)
    time.sleep(0.05)
    assert simulation.snapshot().arm_deg == pytest.approx(
        (math.degrees(0.5), 7, 49), abs=2
    )


def test_arm_stopped_by_something_says_so_once_and_reads_where_it_is(simulator, caplog):
    box = Obstacle(START.x_cm, START.y_cm + 30, 30, 20, 12)
    simulation, got = simulator(replace(OPEN_ARENA, obstacles=(box,)), model="engineer")
    for _ in range(2):
        got.mechanical_joint_control(0, -80, 0, 20)
        time.sleep(0.1)
    stopped_deg = simulation.snapshot().arm_deg.joint2
    assert -80 < stopped_deg < 0
    assert got.read_servo_angle(52) == {"52": round(-80 - stopped_deg)}
    [warning] = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert "stopped partway, against a box" in warning.getMessage()


def test_servos_turn_and_read_their_joints_in_their_own_angles(simulator, caplog):
    simulation, got = simulator(model="engineer")
    assert got.read_servo_angle([51, 52, 53]) == {"51": 90, "52": -170, "53": 0}
    got.turn_servo_angle(51, 75, 20)
    got.turn_servo_angle(52, -135, 20)
    got.turn_servo_angle(53, -45, 20)
    wait_for_arm(simulation, (15, 55, -45))
    assert got.read_servo_angle(52) == {"52": -135}
    # Past the end of joint 1's range, it stops there.
    got.turn_servo_angle(51, -10, 20)
    wait_for_arm(simulation, (90, 55, -45))
    assert not [r for r in caplog.records if r.levelno == logging.WARNING]


def test_reading_a_servos_angle_stops_its_joint_alone(simulator):
    simulation, got = simulator(model="engineer")
    got.mechanical_joint_control(90, 0, 30, 300)
    [angle] = got.read_servo_angle(51).values()
    wait_for_arm(simulation, (simulation.snapshot().arm_deg.joint1, 0, 30))
    stopped = simulation.snapshot().arm_deg.joint1
    assert stopped < 90
    assert angle == round(90 - stopped)


def test_servo_speed_turns_its_joint_until_stopped_or_at_the_end(simulator):
    simulation, got = simulator(model="engineer")
    # The simulation's clock, as `Simulation` says.
    before = time.perf_counter()
    got.turn_servo_speed([51, 53], 20)
    started = time.perf_counter()
    time.sleep(0.2)
    stopping = time.perf_counter()
    got.stop_servo([51, 53])
    after = time.perf_counter()
    turned = simulation.snapshot().arm_deg
    # 20 RPM is 120° a second. The column's servo counts the other way.
    least = min(120 * (stopping - started), 90)
    most = 120 * (after - before)
    assert least <= turned.joint3 <= most
    assert least <= -turned.joint1 <= most
    time.sleep(0.05)
    assert simulation.snapshot().arm_deg == turned

    got.turn_servo_speed(53, 100)
    got.turn_servo_speed(53, 0)
    stopped = simulation.snapshot().arm_deg
    time.sleep(0.05)
    assert simulation.snapshot().arm_deg == stopped

    got.turn_servo_speed(53, 100)
    wait_for_arm(simulation, (turned.joint1, 90, 90))


def test_clamp_picks_a_prop_up_while_the_program_goes_on(simulator):
    right_cm, ahead_cm, _ = mecanum.ARM.jaws_cm((0, -35, -35))
    ball = Prop("ball", "red", START.x_cm + right_cm, START.y_cm + ahead_cm, 4)
    simulation, got = simulator(replace(OPEN_ARENA, props=(ball,)), model="engineer")
    assert got.mechanical_get_clamp_status() == 1
    # The simulation's clock, as `Simulation` says.
    started = time.perf_counter()
    got.mechanical_clamp_release()
    assert got.mechanical_get_clamp_status() == 0
    opening_cm = simulation.snapshot().clamp_cm
    if time.perf_counter() - started < mecanum.ARM.clamp_s:
        assert opening_cm < mecanum.ARM.clamp_open_cm

    got.mechanical_joint_control(0, -35, -35, 200)
    wait_for_arm(simulation, (0, -35, -35))
    got.load_models(["color_recognition"])
    deadline = time.monotonic() + MOVE_TIMEOUT_S
    while simulation.snapshot().clamp_cm < mecanum.ARM.clamp_open_cm:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    assert got.get_color_total_info()[0] == "Red"
    got.mechanical_clamp_close()
    deadline = time.monotonic() + MOVE_TIMEOUT_S
    while simulation.snapshot().held_prop is None:
        assert time.monotonic() < deadline
        time.sleep(0.01)
    assert simulation.snapshot().held_prop == 0
    assert got.mechanical_get_clamp_status() == 1
    # In the clamp, the camera doesn't show it.
    assert got.get_color_total_info()[0] == ""
