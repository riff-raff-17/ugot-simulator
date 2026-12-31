"""The mecanum chassis: its size, the kinematics between its body's
velocity and its wheels' speeds, its distance sensor and camera, and
the handlers for its requests, its wheel motors', distance sensor's,
camera's, vision models' and controller's gyro and attitude included,
for the list of its devices, and for the joints, their servos and the
clamp of the Engineer's arm.

Sizes and directions are the robot's: docs/robot-behaviour.md ›
Mecanum robot.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from ugot.grpc_pb import device_pb2, model_pb2, sensor_pb2, servo_pb2

from ugot_simulator import camera, vision
from ugot_simulator.arena import Beam
from ugot_simulator.arm_contact import ArmParts, ArmSolid, Block, Range
from ugot_simulator.camera import Camera
from ugot_simulator.simulation import (
    DEG_S_PER_RPM,
    STOPPED,
    Arm,
    ArmShape,
    ArmSteering,
    DistanceSensor,
    Motion,
    Simulation,
    Wheels,
    wrap_deg,
)

if TYPE_CHECKING:
    from ugot_simulator.arena import Arena
    from ugot_simulator.audio import Warn
    from ugot_simulator.fake_robot import Handler
    from ugot_simulator.registered_faces import RegisteredFaces

# The builds on this chassis, as `getDeviceModel` names them: the
# mecanum, and the Engineer, which drives as the mecanum does (ADR-0048).
# The first is `simulation`'s default.
MODELS = ("mecanum", "engineer")
# The one of `MODELS` with an arm.
ARM_MODEL = "engineer"

# The fastest `mecanum_move_xyz` lets a program ask the robot to go, each
# way, and to turn.
FASTEST_CM_S = 80
FASTEST_TURN_DEG_S = 280

# The robot's length and width overall, without the Engineer's arm,
# which can reach past it (ADR-0048).
OUTLINE_CM = (29.0, 21.0)
HEIGHT_CM = 12.0
# The Engineer's arm: docs/robot-behaviour.md › Engineer.
# `clamp_open_cm` is the narrower of two robots', so a prop that fits
# here fits both.
ARM = ArmShape(
    column_ahead_cm=2.5,
    shoulder_ahead_cm=9.8,
    shoulder_height_cm=17.4,
    upper_arm_cm=7.1,
    forearm_cm=11.1,
    clamp_right_cm=0,
    clamp_open_cm=7.5,
    clamp_s=0.5,
)
# Its solid parts, as robot-arm.js draws them: its `LINK`, `CLAMP`, `BLOCK`,
# `FINGER` and `JAW`, and the elbow's servo's `HOUSING`. Boxes round what's
# rounded there. Without the shoulder's servo, which is over the robot's
# outline, or within 3 mm of it, however the arm is turned.
ARM_PARTS = ArmParts(
    link=Block(Range(1.2, 3.51), Range(-2.42, 9.38), Range(-2.42, 2.42)),
    clamp=(
        Block(Range(-2.48, 1.08), Range(-2.42, 2.42), Range(-2.42, 2.42)),
        Block(Range(-1.78, 1.78), Range(2.13, 7.3), Range(-1.505, 1.505)),
        Block(Range(-1.2, 1.2), Range(2.33, 4.16), Range(1.505, 2.405)),
    ),
    finger=Block(Range(0.15, 0.88), Range(0.9, 7.08), Range(-0.605, 0.605)),
    hinge_out_cm=0.37,
    hinge_behind_cm=5.81,
    jaw=Block(Range(0, 0.23), Range(-1.11, 1.11), Range(-0.605, 0.605)),
    pin_cm=0.63,
)
# How driving from the keyboard moves it: from upright, through a place to
# carry a prop, and one above what's in front, down to where the jaws
# close on a ball or cube on the floor that the robot has driven up
# against (ADR-0047).
ARM_STEERING = ArmSteering(
    path_deg=((90, 0), (45, -45), (30, -90), (-50, -20)),
    most_turn_deg=90,
)
# The fastest driving turns a joint: as fast as the robot's elbow was
# measured turning (docs/robot-behaviour.md › Servos).
FASTEST_ARM_DEG_S = 120
# How far each joint turns: the SDK's limits, in `mechanical_joint_control`.
# Whether a servo turns its joint past them isn't known, so it stops there.
_JOINT_RANGES_DEG = ((-90, 90), (-80, 110), (-90, 90))
# Where `mechanical_arms_restory` puts the arm, and how long it takes.
_RESET_DEG = Arm(0, -51, 50)
_RESET_S = 0.5
# How far behind the shoulder's axis `mechanical_move_axis` measures `r`
# from, in cm (docs/robot-behaviour.md › Positions).
_AXIS_BEHIND_SHOULDER_CM = 6.7
WHEEL_DIAMETER_CM = 8.0
WHEEL_WIDTH_CM = 3.0
# Between wheel centres: side to side, and front to back.
TRACK_CM = 18.0
WHEELBASE_CM = 21.0

# The wheel motors' IDs.
WHEEL_IDS = Wheels(lf=11, rf=61, lb=31, rb=41)
# The distance sensor, and the camera stacked above it: their faces are
# 18 cm ahead of the back of the controller block, which is 14 long and
# centred between the wheel centres (docs/robot-behaviour.md › Measurements).
# The camera's tilt: docs/robot-behaviour.md › Calibration. It faces straight
# ahead, though the robot's pictures showed it turned about 2.5° left:
# seen on one robot, that may be how its camera was mounted.
# The sensor's beam: docs/robot-behaviour.md › Distance sensor.
DISTANCE_SENSOR = DistanceSensor(
    ahead_cm=18 - 14 / 2,
    height_cm=3,
    range_cm=250,
    beam=Beam(half_deg=4, ratio=1.25, clear_half_deg=8, clear_ratio=2.5),
)
CAMERA = Camera(ahead_cm=DISTANCE_SENSOR.ahead_cm, height_cm=7.5, tilt_down_deg=2)
DISTANCE_SENSOR_ID = 21
BATTERY_ID = 71
# The devices the robot lists, in its order: each one's type, ID and
# firmware version (docs/robot-behaviour.md › Devices).
_DEVICES = (
    ("power", BATTERY_ID, "1.0.17"),
    ("motor", WHEEL_IDS.rb, "V2.1.7_S_20230529"),
    ("motor", WHEEL_IDS.lb, "V2.1.7_S_20230529"),
    ("motor", WHEEL_IDS.lf, "V2.1.7_S_20230529"),
    ("motor", WHEEL_IDS.rf, "V2.1.7_S_20230529"),
    ("Infrared", DISTANCE_SENSOR_ID, "V1.1.8"),
)
# Those `ARM_MODEL` lists besides, after them: the joints' servos and the
# clamp (docs/robot-behaviour.md › Engineer). `servo` is the SDK's
# name for the type, in `get_peripheral_devices_list`'s docstring.
_ARM_DEVICES = (
    ("servo", 51, "V2.1.9_T_20231110"),
    ("servo", 52, "V2.1.9_T_20231110"),
    ("servo", 53, "V2.1.9_T_20231110"),
    ("Clamp", 51, "V1.2.7"),
)
# The servo that turns each joint, by its ID: the joint's index in `Arm`,
# what the servo reads with the joint at 0, and which way it counts
# (docs/robot-behaviour.md › Servos).
_JOINT_SERVOS = {"51": (0, 90, -1), "52": (1, -80, -1), "53": (2, 0, 1)}

# Standard gravity, in m/s², which the controller's accelerometer reads
# flat and still (ADR-0012).
_GRAVITY_M_S2 = 9.80665
# A wheel motor's own sign: its speed, per RPM of its wheel rolling the
# robot forward, and likewise its angle.
_MOTOR_SIGNS = Wheels(lf=-1, rf=1, lb=-1, rb=1)
_WHEEL_BY_ID = {str(device_id): wheel for wheel, device_id in enumerate(WHEEL_IDS)}
# The `dev` the SDK sends for a motor, and for a servo.
MOTOR_DEV = 4
_SERVO_DEV = 3
# The SDK sends `turn_motor_angle`'s and the arm's joints' durations in
# steps of this.
_ANGLE_DURATION_STEP_S = 0.02
# The `type` the SDK sends for a joint's angle, rather than its servo's.
_JOINT_ANGLE = 1

# How far, along the ground, a wheel turning at 1 RPM rolls in a second.
_CM_S_PER_RPM = math.pi * WHEEL_DIAMETER_CM / 60
# A wheel's speed along the ground, per radian per second the chassis
# turns at: its distance from the centre along x plus along y.
_TURN_LEVER_CM = (TRACK_CM + WHEELBASE_CM) / 2

# How often a handler waiting for a move checks that the student's
# program is still connected, in seconds.
_CONNECTED_CHECK_S = 0.1

_SERVICE = "/ModelPackage.ModelServiceGrpc"
_SERVO_SERVICE = "/ServoPackage.ServoServiceGrpc"
_SENSOR_SERVICE = "/SensorPackage.SensorServiceGrpc"
_DEVICE_SERVICE = "/DevicePackage.DeviceServiceGrpc"
# The motors' and servos' requests.
_TURN_AT_PATH = f"{_SERVO_SERVICE}/setServoRotateBySpeed"
_TURN_TO_PATH = f"{_SERVO_SERVICE}/setServoRotateByAngle"
_STOP_PATH = f"{_SERVO_SERVICE}/stopServoRotate"
_ANGLE_PATH = f"{_SERVO_SERVICE}/getServoAngle"
# The arm's requests.
_JOINTS_PATH = f"{_SERVO_SERVICE}/roboticArmSetJointPosition"
_CLAMP_PATH = f"{_SERVO_SERVICE}/controlSingleClamp"
_CLAMP_STATUS_PATH = f"{_SERVO_SERVICE}/getClampStatus"
_RESET_PATH = f"{_SERVO_SERVICE}/roboticArmRestory"
_MOVE_AXIS_PATH = f"{_SERVO_SERVICE}/roboticArmMoveToTargetPostion"
_ARM_PATHS = frozenset(
    {_JOINTS_PATH, _CLAMP_PATH, _CLAMP_STATUS_PATH, _RESET_PATH, _MOVE_AXIS_PATH}
)
# What the SDK sends to open and close the clamp, and reads its status as.
_CLAMP_OPEN, _CLAMP_CLOSED = 0, 1


def simulation(
    arena: Arena,
    clock: Callable[[], float] = time.perf_counter,
    model: str = MODELS[0],
) -> Simulation:
    """Returns a simulation of the robot built on this chassis as `model`,
    one of `MODELS`, in `arena`, on `clock`, as `Simulation` takes it.
    Raises as `Simulation` does.
    """
    if model not in MODELS:
        raise ValueError(f"not a model on this chassis: {model!r}")
    return Simulation(
        arena,
        OUTLINE_CM,
        motion_from_wheels,
        clock,
        distance_sensor=DISTANCE_SENSOR,
        model=model,
        arm=ARM,
        arm_steering=ARM_STEERING,
        arm_solid=ArmSolid(ARM, ARM_PARTS),
        arm_model=ARM_MODEL,
    )


def motion(right_cm_s: float, forward_cm_s: float, left_turn_deg_s: float) -> Motion:
    """Returns the motion at a velocity, with the wheel speeds that drive
    it, in the directions docs/robot-behaviour.md › Wheels gives.
    """
    turn = math.radians(left_turn_deg_s) * _TURN_LEVER_CM
    speeds_cm_s = Wheels(
        lf=forward_cm_s + right_cm_s - turn,
        rf=forward_cm_s - right_cm_s + turn,
        lb=forward_cm_s - right_cm_s - turn,
        rb=forward_cm_s + right_cm_s + turn,
    )
    return Motion(
        right_cm_s,
        forward_cm_s,
        left_turn_deg_s,
        Wheels(*(speed / _CM_S_PER_RPM for speed in speeds_cm_s)),
    )


def motion_from_wheels(wheel_rpm: Wheels) -> Motion:
    """Returns the motion the wheels drive at `wheel_rpm`, the inverse
    of `motion`.
    """
    lf, rf, lb, rb = (rpm * _CM_S_PER_RPM for rpm in wheel_rpm)
    return Motion(
        right_cm_s=(lf - rf - lb + rb) / 4,
        forward_cm_s=(lf + rf + lb + rb) / 4,
        left_turn_deg_s=math.degrees((-lf + rf - lb + rb) / 4 / _TURN_LEVER_CM),
        wheel_rpm=wheel_rpm,
    )


def handlers(
    simulation: Simulation, pace: camera.Pace, faces: RegisteredFaces, warn: Warn
) -> dict[str, Handler]:
    """Returns the handlers for the mecanum's requests, by gRPC path, with
    its camera's and vision models' answers at `pace`, faces registered
    in `faces`, and warnings, for a request to move the robot in drive
    mode (ADR-0047) or a turn of the arm cut short (ADR-0048), by `warn`.
    Takes `simulation`'s `on_arm_stopped`. Each returns `None`
    for a request to another model, to a device `simulation` has none
    of, or to a vision model `vision` doesn't simulate.
    """
    mecanum = _Handlers(simulation, warn)
    return {
        f"{_SERVICE}/modelCommonControl": mecanum.common_control,
        f"{_SERVICE}/mecanumXYZControl": mecanum.xyz_control,
        f"{_SERVICE}/mecanumMotorControl": mecanum.motor_control,
        f"{_SERVICE}/mecanumStop": mecanum.stop,
        _TURN_AT_PATH: _first(mecanum.turn_motor_speed, mecanum.turn_servo_speed),
        _TURN_TO_PATH: _first(mecanum.turn_motor_angle, mecanum.turn_servo_angle),
        _STOP_PATH: _first(mecanum.stop_motors, mecanum.stop_servos),
        f"{_SERVO_SERVICE}/getMotionInfo": mecanum.read_motor_speed,
        _ANGLE_PATH: _first(mecanum.read_motor_angle, mecanum.read_servo_angle),
        _JOINTS_PATH: mecanum.turn_joints,
        _CLAMP_PATH: mecanum.move_clamp,
        _CLAMP_STATUS_PATH: mecanum.read_clamp,
        _RESET_PATH: mecanum.reset_arm,
        _MOVE_AXIS_PATH: mecanum.move_axis,
        f"{_SENSOR_SERVICE}/getDistanceSensorValue": mecanum.read_distance,
        f"{_SENSOR_SERVICE}/getIMUSensorValue": mecanum.read_imu,
        f"{_SENSOR_SERVICE}/getAttitudeTilt": mecanum.read_attitude,
        f"{_DEVICE_SERVICE}/getDeviceList": mecanum.list_devices,
        **camera.handlers(simulation, CAMERA, pace, faces),
        **vision.handlers(simulation, CAMERA, pace, faces),
    }


def _first(*handlers: Handler) -> Handler:
    """Returns a handler that answers with the first of `handlers` that
    answers a request, or `None` when none does.
    """

    def handle(request: Message, context) -> Message | None:
        for handler in handlers:
            response = handler(request, context)
            if response is not None:
                return response
        return None

    return handle


def needs_arm(path: str, request: Message) -> bool:
    """Returns whether `request`, sent to `path`, is to the Engineer's arm,
    which a robot built as another model hasn't got.
    """
    if path in (_TURN_AT_PATH, _TURN_TO_PATH):
        return _joints(request.servo_rotate) is not None
    if path == _STOP_PATH:
        return _joints(request.servo_list) is not None
    if path == _ANGLE_PATH:
        return _joints(request.angle_info) is not None
    return path in _ARM_PATHS


def _joints_at(r_cm: float, h_cm: float, theta_deg: float) -> Arm | None:
    """Returns the joints' angles that `mechanical_move_axis` turns the arm
    to, its elbow bent up, or `None` for a position the robot's arm stays
    still for, as it's out of its joints' reach (docs/robot-behaviour.md ›
    Positions).
    """
    upper_cm, forearm_cm = ARM.upper_arm_cm, ARM.forearm_cm
    ahead_cm = r_cm - _AXIS_BEHIND_SHOULDER_CM
    bend_cos = (ahead_cm**2 + h_cm**2 - upper_cm**2 - forearm_cm**2) / (
        2 * upper_cm * forearm_cm
    )
    if abs(bend_cos) > 1:
        return None
    elbow = math.acos(bend_cos)
    shoulder = math.atan2(h_cm, ahead_cm) - math.atan2(
        forearm_cm * math.sin(elbow), upper_cm + forearm_cm * bend_cos
    )
    arm_deg = Arm(theta_deg, math.degrees(shoulder), math.degrees(elbow))
    in_range = (
        least <= deg <= most
        for deg, (least, most) in zip(arm_deg, _JOINT_RANGES_DEG, strict=True)
    )
    return arm_deg if all(in_range) else None


def _duration_s(params: Message) -> float | None:
    """Returns how long a `modelCommonControl` move lasts, or `None` for
    one that keeps going. A move by distance or angle at speed 0 ends at
    once, as the robot's does (docs/robot-behaviour.md › Moving).
    """
    if params.time > 0:
        return params.time
    if params.mileage > 0:
        return params.mileage / params.linear_speed if params.linear_speed else 0.0
    if params.target_angle > 0:
        speed = abs(params.rotate_speed)
        return params.target_angle / speed if speed else 0.0
    return None


def _wheels(devices) -> list[int] | None:
    """Returns the index in `Wheels` of each device in `devices`, or
    `None` unless they're all wheel motors. A request that names any
    other device is left unmodelled, wheels and all.
    """
    wheels = [
        _WHEEL_BY_ID.get(device.deviceId) if device.dev == MOTOR_DEV else None
        for device in devices
    ]
    if not wheels or None in wheels:
        return None
    return wheels


def _joints(devices) -> list[int] | None:
    """Returns the index in `Arm` of the joint each of `devices` turns, or
    `None` unless they're all servos of the arm.
    """
    if not devices or any(
        device.dev != _SERVO_DEV or device.deviceId not in _JOINT_SERVOS
        for device in devices
    ):
        return None
    return [_JOINT_SERVOS[device.deviceId][0] for device in devices]


class _Handlers:
    def __init__(self, simulation: Simulation, warn: Warn) -> None:
        self._simulation = simulation
        self._warn = warn
        simulation.on_arm_stopped = self._warn_arm_stopped

    def _warn_arm_stopped(self, kind: str) -> None:
        self._warn(
            "arm stopped",
            f"The arm stopped partway, against a {kind}. Your program isn't "
            "told, and carries on. To move the arm again, clear its way first: "
            "raise it, or back the robot away.",
        )

    def _warn_in_drive_mode(self) -> None:
        """Warns that the robot won't move, in drive mode, once each time
        that's turned on.
        """
        if self._simulation.drive_mode:
            has_arm = self._simulation.model == ARM_MODEL
            robot = "the robot or its arm" if has_arm else "the robot"
            self._warn(
                f"drive mode {self._simulation.drive_mode_changes}",
                f"Your program can't move {robot} while it's driven from the "
                "keyboard. To let it, click Stop driving in the view.",
            )

    def common_control(self, request: Message, context) -> Message | None:
        if request.type != "mecanum":
            return None
        params = request.params
        direction = math.radians(params.direction)
        commanded = motion(
            params.linear_speed * math.sin(direction),
            params.linear_speed * math.cos(direction),
            params.rotate_speed,
        )
        if commanded != STOPPED:
            self._warn_in_drive_mode()
        duration_s = _duration_s(params)
        if duration_s is None:
            self._simulation.drive(commanded)
            return model_pb2.ModelCommonResponse()
        move = self._simulation.start_move(commanded, duration_s)
        # A program that has gone, such as one stopped with Ctrl+C,
        # leaves the move to the SDK's cleanup, which stops it.
        while not self._simulation.wait(move, _CONNECTED_CHECK_S):
            if not context.is_active():
                break
        return model_pb2.ModelCommonResponse()

    def xyz_control(self, request: Message, context) -> Message | None:
        if request.type != "mecanum":
            return None
        params = request.params
        commanded = motion(params.linear_x, params.linear_y, params.angle_z)
        if commanded != STOPPED:
            self._warn_in_drive_mode()
        self._simulation.drive(commanded)
        return model_pb2.ModelCommonResponse()

    def motor_control(self, request: Message, context) -> Message | None:
        if request.type != "mecanum":
            return None
        params = request.params
        # These speeds roll the robot forward when positive, as
        # `Motion.wheel_rpm`'s do; the motors' own sign differs.
        wheel_rpm = Wheels(
            params.lf_joint, params.rf_joint, params.lb_joint, params.rb_joint
        )
        if any(wheel_rpm):
            self._warn_in_drive_mode()
        self._simulation.set_wheel_speeds(wheel_rpm)
        return model_pb2.ModelCommonResponse()

    def stop(self, request: Message, context) -> Message | None:
        if request.type not in ("mecanum", "all"):
            return None
        self._simulation.stop()
        return model_pb2.ModelCommonResponse()

    # The wheel motors' requests, which say nothing about the model:
    # each returns `None` unless it names wheel motors alone, or every
    # motor (`is_all`).

    def turn_motor_speed(self, request: Message, context) -> Message | None:
        wheels = _wheels(request.servo_rotate)
        if wheels is None:
            return None
        if any(info.speed for info in request.servo_rotate):
            self._warn_in_drive_mode()
        self._simulation.turn_wheels(
            {
                wheel: info.speed * _MOTOR_SIGNS[wheel]
                for wheel, info in zip(wheels, request.servo_rotate, strict=True)
            }
        )
        return servo_pb2.ServoRotateResponse()

    def turn_motor_angle(self, request: Message, context) -> Message | None:
        wheels = _wheels(request.servo_rotate)
        if wheels is None:
            return None
        self._warn_in_drive_mode()
        by_duration: dict[int, dict[int, float]] = {}
        for wheel, info in zip(wheels, request.servo_rotate, strict=True):
            by_duration.setdefault(info.duration, {})[wheel] = (
                info.angle * _MOTOR_SIGNS[wheel]
            )
        for steps, wheel_deg in by_duration.items():
            self._simulation.turn_wheels_to(wheel_deg, steps * _ANGLE_DURATION_STEP_S)
        return servo_pb2.ServoRotateResponse()

    def stop_motors(self, request: Message, context) -> Message | None:
        # `is_all`, which the SDK also sends as a program ends, stops the
        # arm's joints too, but not its clamp (docs/robot-behaviour.md ›
        # Clamp).
        wheels = (
            range(len(WHEEL_IDS)) if request.is_all else _wheels(request.servo_list)
        )
        if wheels is None:
            return None
        if request.is_all:
            self._simulation.stop_joints()
        self._simulation.turn_wheels(dict.fromkeys(wheels, 0.0))
        return servo_pb2.ServoCommonResponse()

    def read_motor_speed(self, request: Message, context) -> Message | None:
        wheels = _wheels(request.motion_info)
        if wheels is None:
            return None
        # The speed simulated (ADR-0009).
        wheel_rpm = self._simulation.snapshot().motion.wheel_rpm
        return servo_pb2.GetMotionInfoResponse(
            motion_list=[
                servo_pb2.GetMotionInfo(
                    deviceId=info.deviceId,
                    speed=round(wheel_rpm[wheel] * _MOTOR_SIGNS[wheel]),
                )
                for wheel, info in zip(wheels, request.motion_info, strict=True)
            ]
        )

    def read_motor_angle(self, request: Message, context) -> Message | None:
        wheels = _wheels(request.angle_info)
        if wheels is None:
            return None
        wheel_deg = self._simulation.snapshot().wheel_deg
        # Reading a wheel motor's angle stops it, unless a chassis
        # command holds the wheels (docs/robot-behaviour.md › Chassis moves).
        self._simulation.turn_wheels(dict.fromkeys(wheels, 0.0))
        return servo_pb2.ServoGetAngleResponse(
            angle_list=[
                servo_pb2.ServoAngleInfo(
                    deviceId=info.deviceId,
                    angle=round(wrap_deg(wheel_deg[wheel] * _MOTOR_SIGNS[wheel])),
                )
                for wheel, info in zip(wheels, request.angle_info, strict=True)
            ]
        )

    # The arm's requests: each returns `None` unless the model is
    # `ARM_MODEL`. Those that move it are answered straight away, with it
    # still moving (docs/robot-behaviour.md › Joints and
    # docs/robot-behaviour.md › Clamp).

    def turn_joints(self, request: Message, context) -> Message | None:
        if self._simulation.model != ARM_MODEL or not request.params:
            return None
        by_duration: dict[int, dict[int, float]] = {}
        for param in request.params:
            if param.type != _JOINT_ANGLE or not 1 <= param.joint <= len(Arm._fields):
                return None
            by_duration.setdefault(param.time, {})[param.joint - 1] = param.position
        self._warn_in_drive_mode()
        for steps, joint_deg in by_duration.items():
            self._simulation.turn_joints_to(joint_deg, steps * _ANGLE_DURATION_STEP_S)
        return servo_pb2.ServoCommonResponse()

    def reset_arm(self, request: Message, context) -> Message | None:
        if self._simulation.model != ARM_MODEL:
            return None
        self._warn_in_drive_mode()
        self._simulation.turn_joints_to(dict(enumerate(_RESET_DEG)), _RESET_S)
        return servo_pb2.ServoCommonResponse()

    def move_axis(self, request: Message, context) -> Message | None:
        if self._simulation.model != ARM_MODEL:
            return None
        self._warn_in_drive_mode()
        params = request.params
        # The SDK sends `r` and `h` in millimetres.
        r_cm, h_cm = params.r / 10, params.h / 10
        arm_deg = _joints_at(r_cm, h_cm, math.degrees(params.theta))
        if arm_deg is None:
            self._warn(
                "arm out of reach",
                f"mechanical_move_axis: the arm can't reach r {r_cm:g}, h {h_cm:g}, "
                "so it stayed where it was, as the robot's does without saying "
                "so. Try a position nearer or further out.",
            )
        else:
            self._simulation.turn_joints_to(
                dict(enumerate(arm_deg)), params.time * _ANGLE_DURATION_STEP_S
            )
        return servo_pb2.ServoCommonResponse()

    # The requests to the joints' servos, which turn them as
    # docs/robot-behaviour.md › Servos says, but at exactly the speed asked
    # for (ADR-0003).

    def _servo_joints(self, devices) -> list[int] | None:
        return _joints(devices) if self._simulation.model == ARM_MODEL else None

    def turn_servo_speed(self, request: Message, context) -> Message | None:
        joints = self._servo_joints(request.servo_rotate)
        if joints is None:
            return None
        if any(info.speed for info in request.servo_rotate):
            self._warn_in_drive_mode()
        arm_deg = self._simulation.snapshot().arm_deg
        for joint, info in zip(joints, request.servo_rotate, strict=True):
            deg_s = info.speed * DEG_S_PER_RPM * _JOINT_SERVOS[info.deviceId][2]
            if deg_s == 0:
                self._simulation.stop_joints([joint])
                continue
            # To the end of its range, at that speed.
            end_deg = _JOINT_RANGES_DEG[joint][deg_s > 0]
            self._simulation.turn_joints_to(
                {joint: end_deg}, (end_deg - arm_deg[joint]) / deg_s
            )
        return servo_pb2.ServoRotateResponse()

    def turn_servo_angle(self, request: Message, context) -> Message | None:
        joints = self._servo_joints(request.servo_rotate)
        if joints is None:
            return None
        self._warn_in_drive_mode()
        for joint, info in zip(joints, request.servo_rotate, strict=True):
            _, at_zero_deg, way = _JOINT_SERVOS[info.deviceId]
            least, most = _JOINT_RANGES_DEG[joint]
            self._simulation.turn_joints_to(
                {joint: min(max((info.angle - at_zero_deg) * way, least), most)},
                info.duration * _ANGLE_DURATION_STEP_S,
            )
        return servo_pb2.ServoRotateResponse()

    def stop_servos(self, request: Message, context) -> Message | None:
        joints = self._servo_joints(request.servo_list)
        if joints is None:
            return None
        self._simulation.stop_joints(joints)
        return servo_pb2.ServoCommonResponse()

    def read_servo_angle(self, request: Message, context) -> Message | None:
        joints = self._servo_joints(request.angle_info)
        if joints is None:
            return None
        # Reading a servo's angle stops it, as a motor's.
        self._simulation.stop_joints(joints)
        arm_deg = self._simulation.snapshot().arm_deg
        angles = []
        for joint, info in zip(joints, request.angle_info, strict=True):
            _, at_zero_deg, way = _JOINT_SERVOS[info.deviceId]
            angles.append(
                servo_pb2.ServoAngleInfo(
                    deviceId=info.deviceId,
                    angle=round(at_zero_deg + way * arm_deg[joint]),
                )
            )
        return servo_pb2.ServoGetAngleResponse(angle_list=angles)

    def move_clamp(self, request: Message, context) -> Message | None:
        if self._simulation.model != ARM_MODEL:
            return None
        if request.status not in (_CLAMP_OPEN, _CLAMP_CLOSED):
            return None
        self._warn_in_drive_mode()
        self._simulation.move_clamp(close=request.status == _CLAMP_CLOSED)
        return servo_pb2.ServoCommonResponse()

    def read_clamp(self, request: Message, context) -> Message | None:
        if self._simulation.model != ARM_MODEL:
            return None
        return servo_pb2.GetClampStatusResponse(
            status=_CLAMP_CLOSED if self._simulation.clamp_closes() else _CLAMP_OPEN
        )

    def read_distance(self, request: Message, context) -> Message | None:
        distance_cm = self._simulation.snapshot().distance_cm
        if distance_cm is None:
            return None
        if request.deviceId != str(DISTANCE_SENSOR_ID):
            # The SDK reads any code but 0, for the device asked for, as
            # no reading (-1, as the robot's); which code the robot sends
            # isn't known.
            return sensor_pb2.DistanceSensorResponse(
                code=1, data=sensor_pb2.DistanceSensorInfo(deviceId=request.deviceId)
            )
        # In whole millimetres, as the robot reads (docs/robot-behaviour.md
        # › Distance sensor).
        return sensor_pb2.DistanceSensorResponse(
            data=sensor_pb2.DistanceSensorInfo(
                deviceId=request.deviceId, value=round(distance_cm * 10)
            )
        )

    # Read ideally, flat on the floor (ADR-0012). Units and signs:
    # docs/robot-behaviour.md › Gyro and attitude.

    def read_imu(self, request: Message, context) -> Message:
        snapshot = self._simulation.snapshot()
        start_deg = self._simulation.arena.start.heading_deg
        return sensor_pb2.IMUSensorResponse(
            data=sensor_pb2.IMUSensorInfo(
                # From the simulation's start (ADR-0012).
                yaw=wrap_deg(snapshot.pose.heading_deg - start_deg),
                gyro_z=math.radians(snapshot.turn_deg_s),
                accel_z=_GRAVITY_M_S2,
            )
        )

    def read_attitude(self, request: Message, context) -> Message:
        # Flat and still (ADR-0012).
        return sensor_pb2.AttitudeTiltResponse(face_up=True)

    def list_devices(self, request: Message, context) -> Message:
        # No serial numbers: a robot's are its own. The SDK reads the
        # devices under every key of `data`, and drops the keys and each
        # device's `status`, so which the robot sends isn't known.
        listed = _DEVICES
        if self._simulation.model == ARM_MODEL:
            listed += _ARM_DEVICES
        devices = [
            device_pb2.DeviceInfo(deviceId=str(device_id), type=kind, firmware=firmware)
            for kind, device_id, firmware in listed
        ]
        return device_pb2.DeviceListResponse(
            data={"devices": device_pb2.DeviceListInfo(device_list=devices)}
        )
