"""The simulation: the robot moving in the arena, on a clock that keeps
to wall-clock time (invariant: real-time).

`Simulation` keeps the robot's state behind one lock, shared by the gRPC
handler threads that command it, its ticker thread, and readers of
`Simulation.snapshot`. The state isn't only stepped on the ticker's
tick: anything that touches it first brings it up to the clock's time,
so a command takes effect from the moment it arrives and a timed move
ends exactly at its time, however late a thread runs. The tick only
keeps the state fresh and bounds how much catching up one call does.
Stepping on the tick alone would end moves up to a tick late, with
distances that depend on thread scheduling.

Motion is ideal (ADR-0003): walls, obstacles, props and cards cut
short the part of a step that would go into them, or take the arm into
them (ADR-0048).

What wheel commands (`turn_wheels`, `turn_wheels_to`) and `stop` do
to the wheels depends on what set them last, as on the robot
(docs/robot-behaviour.md › Chassis moves): see `_Chassis`. Wheels
turned one by one move the robot at the motion their speeds drive,
which the simulation's `Kinematics` gives.

In drive mode (`Simulation.set_drive_mode`), only `Simulation.steer`
and `Simulation.switch_clamp` move the robot, its arm included, and
programs' commands leave it alone (ADR-0047).
"""

import math
import threading
import time
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from enum import Enum, auto
from itertools import pairwise
from typing import NamedTuple

from ugot_simulator.arena import (
    SAME_CM,
    Arena,
    Beam,
    DistanceReading,
    Pose,
    robot_overlaps,
)
from ugot_simulator.arm_contact import ArmSolid, Thing, things_in

# The farthest from 0 a wheel stops when turned to 180 or -180, in degrees:
# a hair short, as the robot's motors do (docs/robot-behaviour.md › Motors).
# At 180 exactly, `wrap_deg` couldn't tell which of the two it's at, so
# it would go on to its next angle the long way round.
_MOST_WHEEL_DEG = 180 - 1e-6

# How often the ticker brings the state up to date, in seconds.
TICK_S = 0.02

# The most time a step of the clamp opening or closing takes, in seconds,
# so it takes hold of what's between its jaws as they reach it, however
# the arm and the robot move meanwhile, and can't pass through a thing.
MAX_CLAMP_STEP_S = 0.02

# Where a prop let go of with no room under it lands: the nearest place
# with room, of those on circles this far apart, in cm, with this many
# places on each.
_LANDING_STEP_CM = 0.5
_LANDINGS_PER_CIRCLE = 24

# The most a step of motion moves the robot, so it can't pass through
# a thin obstacle or turn through a corner in one step.
MAX_STEP_CM = 1.0
MAX_STEP_DEG = 2.0
# The most a step moves any part of the arm, so it can't pass through a
# thing: less than a finger and a card, the thinnest, are thick together.
# And how far from what turns it, a joint or the robot, a part can be.
_MAX_ARM_STEP_CM = 0.9
_ARM_REACH_CM = 35.0

DEG_S_PER_RPM = 360 / 60

# Halvings that find how far a blocked step can go; each halves the gap
# left between the robot and what blocks it.
_BISECTIONS = 10


class Wheels(NamedTuple):
    """One value for each wheel of the mecanum chassis, in the order of
    `mecanum_motor_control`'s arguments.
    """

    lf: float
    rf: float
    lb: float
    rb: float


WHEELS_STILL = Wheels(0.0, 0.0, 0.0, 0.0)


class Arm(NamedTuple):
    """One value for each joint of the Engineer's arm, in the order of
    `mechanical_joint_control`'s arguments. Which way each turns:
    docs/robot-behaviour.md › Joints.
    """

    joint1: float
    joint2: float
    joint3: float


# The arm's angles when the simulation starts, in degrees: standing
# straight up, facing forward (ADR-0048).
ARM_UPRIGHT = Arm(0.0, 90.0, 0.0)


class _JointTurn(NamedTuple):
    """A joint turning steadily from one angle to another, in degrees,
    between two clock times. Past `end_s`, it has stayed at `to_deg`.
    """

    from_deg: float
    to_deg: float
    start_s: float
    end_s: float

    def deg_at(self, time_s: float) -> float:
        if time_s >= self.end_s:
            return self.to_deg
        fraction = (time_s - self.start_s) / (self.end_s - self.start_s)
        return self.from_deg + fraction * (self.to_deg - self.from_deg)


@dataclass(frozen=True)
class Motion:
    """A velocity in the robot's own frame, and the wheel speeds that go
    with it.
    """

    right_cm_s: float = 0.0
    forward_cm_s: float = 0.0
    left_turn_deg_s: float = 0.0
    # Turns the wheels; the velocity above moves the robot, whichever
    # gave the other (`Kinematics`). Positive rolls the robot forward, on
    # every wheel. The wheel motors' own sign isn't this on every wheel
    # (docs/robot-behaviour.md › Wheels), so whatever reports a
    # motor's speed, such as an answer to `getMotionInfo`, converts.
    wheel_rpm: Wheels = WHEELS_STILL


STOPPED = Motion()

# Returns the motion wheels turning at the given speeds drive, keeping
# those speeds as its `wheel_rpm`.
Kinematics = Callable[[Wheels], Motion]


def wrap_deg(deg: float) -> float:
    """Returns the same angle, from -180 up to 180."""
    return (deg + 180) % 360 - 180


class _Chassis(Enum):
    """What holds the wheels, which decides what wheel commands and
    `Simulation.stop` do to them.
    """

    # Nothing since the last stop: only wheel commands have turned the
    # wheels, and a stop leaves them turning.
    FREE = auto()
    # `Simulation.set_wheel_speeds`: wheel commands change the wheels one
    # by one, and a stop stops them all.
    WHEEL_SPEEDS = auto()
    # A chassis command (`Simulation.drive`, `Simulation.start_move`),
    # until a stop, even once its move has ended: wheel commands don't
    # change the wheels.
    MOVE = auto()


@dataclass(frozen=True)
class DistanceSensor:
    """Where a distance sensor sits on the robot, facing straight ahead,
    how far off the line ahead of its face it sees, and the most it reads
    (ADR-0046).
    """

    # Its face's centre: how far ahead of the robot's centre, and how
    # high above the floor.
    ahead_cm: float
    height_cm: float
    # What it reads with nothing nearer.
    range_cm: float
    beam: Beam


@dataclass(frozen=True)
class ArmShape:
    """The size of an arm with a clamp at its end, in cm, and how fast the
    clamp moves. The joints turn as docs/robot-behaviour.md › Engineer
    says.
    """

    # The axis joint 1 turns about, ahead of the robot's centre.
    column_ahead_cm: float
    # The axis joint 2 turns about, with joint 1 at 0: ahead of the
    # robot's centre, and above the floor.
    shoulder_ahead_cm: float
    shoulder_height_cm: float
    # From joint 2's axis to joint 3's.
    upper_arm_cm: float
    # From joint 3's axis to where the clamp's jaws meet.
    forearm_cm: float
    # Where the jaws meet, to the right of the robot's middle.
    clamp_right_cm: float
    # How far apart the jaws are, fully open.
    clamp_open_cm: float
    # How long the clamp takes from fully open to closed.
    clamp_s: float

    def jaws_cm(self, arm_deg: Arm) -> tuple[float, float, float]:
        """Returns where the jaws meet with the joints at `arm_deg`: to the
        right of the robot's centre, ahead of it, and above the floor.
        """
        turn, shoulder, elbow = map(math.radians, arm_deg)
        reach = (
            self.shoulder_ahead_cm
            - self.column_ahead_cm
            + self.upper_arm_cm * math.cos(shoulder)
            + self.forearm_cm * math.cos(shoulder + elbow)
        )
        return (
            self.clamp_right_cm * math.cos(turn) - reach * math.sin(turn),
            self.column_ahead_cm
            + self.clamp_right_cm * math.sin(turn)
            + reach * math.cos(turn),
            self.shoulder_height_cm
            + self.upper_arm_cm * math.sin(shoulder)
            + self.forearm_cm * math.sin(shoulder + elbow),
        )


# How near its path an arm counts as on it, in degrees, and how near one
# of the path's pairs as at it, as a share of the way between two: more
# than rounding puts it out.
_ON_PATH_DEG = 1e-3
_AT_PAIR = 1e-4


@dataclass(frozen=True)
class ArmSteering:
    """How `Simulation.steer` moves an arm (ADR-0047)."""

    # Joint 2's and 3's angles along the path the arm is raised and
    # lowered on, in degrees, from its top to its bottom. Both turn
    # steadily from each pair to the next.
    path_deg: tuple[tuple[float, float], ...]
    # How far joint 1 turns either way from facing forward.
    most_turn_deg: float

    def next_deg(
        self, joints_deg: tuple[float, float], up: bool
    ) -> tuple[float, float]:
        """Returns the angles joints 2 and 3 turn to next, from
        `joints_deg`, to raise the arm, or lower it: the path's next pair,
        or the nearest point on the path when they're off it. At the
        path's end, returns that end.
        """
        nearest_deg, place = min(
            (
                _nearest_between(joints_deg, start, end, index)
                for index, (start, end) in enumerate(pairwise(self.path_deg))
            ),
            key=lambda found: math.dist(joints_deg, found[0]),
        )
        if math.dist(joints_deg, nearest_deg) > _ON_PATH_DEG:
            return nearest_deg
        if up:
            return self.path_deg[max(math.ceil(place - _AT_PAIR) - 1, 0)]
        last = len(self.path_deg) - 1
        return self.path_deg[min(math.floor(place + _AT_PAIR) + 1, last)]


def _nearest_between(
    joints_deg: tuple[float, float],
    start: tuple[float, float],
    end: tuple[float, float],
    index: int,
) -> tuple[tuple[float, float], float]:
    """Returns the point nearest `joints_deg` on the straight line from
    `start` to `end`, a path's pairs `index` and the next, and its place on
    the path: `index` at `start`, and 1 more at `end`.
    """
    way1, way2 = end[0] - start[0], end[1] - start[1]
    along = (joints_deg[0] - start[0]) * way1 + (joints_deg[1] - start[1]) * way2
    share = min(max(along / (way1**2 + way2**2), 0.0), 1.0)
    nearest = (start[0] + share * way1, start[1] + share * way2)
    return nearest, index + share


class MovedProp(NamedTuple):
    """A prop the robot has put down: its index in `Arena.props`, and where
    its centre is now.
    """

    index: int
    x_cm: float
    y_cm: float


@dataclass(frozen=True)
class Snapshot:
    """The simulation's state at one moment."""

    # Since the simulation was made, or last started again by
    # `Simulation.reset` or `Simulation.use_arena`.
    time_s: float
    # Which start `time_s` counts from: new and random at each, so it
    # differs from every other start's, a restarted simulator's too.
    start_id: str
    pose: Pose
    # What the robot is commanded to do, which it keeps doing while
    # `blocked`.
    motion: Motion
    # Seconds until the move in progress ends, or `None` when the motion
    # keeps going until another command, or is `Simulation.steer`'s.
    move_left_s: float | None
    # A wall, obstacle, prop or card cut short the last step of motion,
    # by meeting the robot or its arm.
    blocked: bool
    # What cut short the arm's last turn, or the robot's motion by meeting
    # its arm, as `Thing.kind`, or `None`: until either next moves freely.
    arm_against: str | None
    # How far each wheel has turned over `time_s`, in degrees, positive
    # rolling the robot forward, as `Motion.wheel_rpm`.
    wheel_deg: Wheels
    # What the distance sensor reads, or `None` for a robot without one.
    distance_cm: float | None
    # How far to either side it saw that, as `DistanceReading.half_deg`,
    # or `None` for a robot without one.
    beam_half_deg: float | None
    # How fast the robot is turning, in degrees per second, positive
    # left: `motion.left_turn_deg_s`, unless a wall, obstacle, prop or
    # card cut the turn short over the last stretch of time simulated at
    # `motion`.
    turn_deg_s: float
    # Where the arm's joints are, in degrees. A model without an arm
    # keeps them all the same.
    arm_deg: Arm
    # How far apart the clamp's jaws are, in cm.
    clamp_cm: float
    # The prop in the clamp, by its index in `Arena.props`, or `None`.
    held_prop: int | None
    # The props that aren't in the clamp, nor where the arena has them.
    moved_props: tuple[MovedProp, ...]
    # The stars the robot has collected, by their index in `Arena.stars`,
    # in the order it did.
    collected_stars: tuple[int, ...]
    # The `time_s` at which it collected the last of the arena's stars, or
    # `None` while there's one left, or for an arena without any.
    stars_done_s: float | None


# What `Simulation` says of an arena when `Simulation.blocks_start`.
START_BLOCKED = "the robot's start overlaps a wall or something in the arena"


class Simulation:
    """The robot in the arena, moved by commands from any thread.

    A move is a motion that ends on its own after a time; its request
    waits with `wait` until the move is over (invariant:
    moves-answer-when-done). Which commands end a move is the robot's
    behaviour: docs/robot-behaviour.md › Moving.

    A move blocked by a wall, obstacle, prop or card still ends at its time,
    with its wheels turning. The robot's wheels turn against a wall
    too, but when its blocked moves end follows no rule we know
    (docs/robot-behaviour.md › Moving), so ideal motion (ADR-0003)
    keeps the time the move would take unblocked.

    A turn of the arm's joints that would take the arm, or what its clamp
    holds, into one of them ends there instead (ADR-0048). One the arm is
    already in, as a prop it has just taken hold of can be, stops only
    what would take it deeper.
    """

    def __init__(
        self,
        arena: Arena,
        outline_cm: tuple[float, float],
        kinematics: Kinematics,
        clock: Callable[[], float] = time.perf_counter,
        distance_sensor: DistanceSensor | None = None,
        model: str = "mecanum",
        arm: ArmShape | None = None,
        arm_steering: ArmSteering | None = None,
        arm_solid: ArmSolid | None = None,
        arm_model: str | None = None,
    ) -> None:
        """`outline_cm` is the robot's length and width. `kinematics`
        gives the motion the wheels drive when they're turned one by one.
        `clock` returns seconds and never goes back; by default
        `time.perf_counter`, as `camera.Pace`'s, which says why.
        `distance_sensor` is the robot's, if it has one. `model` is the
        robot's build, as `getDeviceModel` names it. `arm` is the shape of
        the arm it has as a model with one; without it, `move_clamp` and
        `switch_clamp` mustn't be called. `arm_steering` is how `steer`
        moves that arm; without it, `steer` mustn't be asked to.
        `arm_solid` is that arm as what's in the arena blocks it, while the
        robot is built as `arm_model`; as any other, nothing does.

        Raises `ValueError` when `blocks_start`.
        """
        self._length_cm, self._width_cm = outline_cm
        if self.blocks_start(arena):
            raise ValueError(START_BLOCKED)
        # Read without the lock: `use_arena` replaces it whole.
        self.arena = arena
        # Read without the lock: `use_model` replaces it whole.
        self.model = model
        self._arm = arm
        self._arm_steering = arm_steering
        self._arm_solid = arm_solid
        self._arm_model = arm_model
        # Called, unless it's `None`, when a program's turn of the arm is cut
        # short, with the `Thing.kind` of what did it. Has the lock, so it
        # mustn't call the simulation.
        self.on_arm_stopped: Callable[[str], None] | None = None
        self._kinematics = kinematics
        self._clock = clock
        self._distance_sensor = distance_sensor
        self._next_move = 0
        # Read without the lock. How many times drive mode has been turned
        # on or off, so a reader sees a change undone before it looked.
        self.drive_mode = False
        self.drive_mode_changes = 0
        # Moves whose requests haven't been answered.
        self._waiting: set[int] = set()
        self._changed = threading.Condition()
        self._closed = False
        self._ticker: threading.Thread | None = None
        self._start_again()

    def _start_again(self) -> None:
        """Sets the state `reset` returns to, as it is when the simulation
        is made. Requires the lock, once another thread can reach the
        simulation.
        """
        self._start_s = self._clock()
        self._start_id = uuid.uuid4().hex
        # The clock time the state below is at.
        self._time_s = self._start_s
        self._pose = self.arena.start
        # The motion the robot last moved at, over a stretch of time,
        # and how fast it turned then, in degrees per second.
        self._turned: tuple[Motion, float] = (STOPPED, 0.0)
        self._motion = STOPPED
        self._blocked = False
        self._chassis = _Chassis.FREE
        self._wheel_deg = [0.0] * len(WHEELS_STILL)
        # Wheels turning to an angle, by index in `Wheels`: the clock
        # time each gets there, and its `_wheel_deg` then.
        self._wheel_turns: dict[int, tuple[float, float]] = {}
        # The move the robot is making, and the clock time it ends.
        self._timed: tuple[int, float] | None = None
        # The move `start_move` was last given in drive mode, which moves
        # nothing, and the clock time its request has waited long enough.
        self._skipped_move: tuple[int, float] | None = None
        # The clock time `steer`'s motion ends, unless it's renewed, and
        # how it's moving the arm: its `arm_up_deg_s` and `arm_left_deg_s`.
        self._steered_until_s: float | None = None
        self._arm_up_deg_s = 0.0
        self._arm_left_deg_s = 0.0
        # The clock time the arm, raised or lowered by `steer`, gets to its
        # `ArmSteering.next_deg`, and goes on from there.
        self._lift_until_s: float | None = None
        # Each joint's last turn, in the order of `Arm`.
        self._joint_turns = [
            _JointTurn(deg, deg, self._start_s, self._start_s) for deg in ARM_UPRIGHT
        ]
        # Where they are at `_time_s`.
        self._arm_deg = ARM_UPRIGHT
        # As in `Snapshot`.
        self._arm_against: str | None = None
        # Whether the clamp is closed or closing, how far apart its jaws
        # are, and how far they were when it last started closing.
        self._clamp_closes = True
        self._clamp_cm = 0.0
        self._closing_from_cm = 0.0
        # Every prop, where it last stood, and the index of the one in the
        # clamp.
        self._props = list(self.arena.props)
        self._held: int | None = None
        # The arena as `arena_and_pose` returns it. Each change replaces it
        # whole.
        self._arena_now = self.arena
        self._things = things_in(self._arena_now)
        # Cached `ArmSolid.depths_cm` at the current state, keyed by its
        # inputs.
        self._arm_depths_cache: (
            tuple[tuple, tuple[Thing, ...], dict[Thing, float]] | None
        ) = None
        # Cached `_distance_reading` at the current pose and arena.
        self._distance_cache: tuple[Pose, Arena, DistanceReading] | None = None
        # As in `Snapshot`, but the second is the clock's time.
        self._collected_stars: list[int] = []
        self._stars_done_s: float | None = None

    def start(self) -> None:
        """Starts the ticker thread."""
        self._ticker = threading.Thread(
            target=self._tick, name="simulation ticker", daemon=True
        )
        self._ticker.start()

    def close(self) -> None:
        """Stops the ticker, and lets every `wait` return."""
        with self._changed:
            self._closed = True
            self._changed.notify_all()
        if self._ticker is not None:
            self._ticker.join()

    def reset(self) -> None:
        """Starts the simulation again, as it was when made: the robot
        stopped at the arena's start, its wheels at 0°, its arm at
        `ARM_UPRIGHT` with the clamp closed, the props where the arena has
        them, no star collected, and `Snapshot.time_s` at 0. Ends the moves waiting. Leaves
        `model` and `drive_mode` as they are.
        """
        with self._changed:
            self._end_moves()
            self._start_again()

    def blocks_start(self, arena: Arena) -> bool:
        """Returns whether the robot, at `arena`'s start, would overlap a
        wall, an obstacle, a prop's or card's footprint, or a star.
        """
        outline = (arena.start, self._length_cm, self._width_cm)
        return arena.blocks(*outline) or any(
            star.reached_by(*outline) for star in arena.stars
        )

    def use_arena(self, arena: Arena) -> None:
        """Starts the simulation again, as `reset` does, in `arena`.
        Raises `ValueError` when `blocks_start`, leaving it as it was.
        """
        if self.blocks_start(arena):
            raise ValueError(START_BLOCKED)
        with self._changed:
            self._end_moves()
            self.arena = arena
            self._start_again()

    def use_model(self, model: str) -> None:
        """Builds the robot as `model`, as `getDeviceModel` names it, where
        it is (ADR-0048). Lets go of a prop in the clamp, as the new model
        may have none, and leaves the clamp closed.
        """
        with self._changed:
            if model == self.model:
                return
            self._advance_to(self._clock())
            self._let_go()
            # Closed, as it starts, not still closing: a model with no arm
            # has no request to open it again.
            self._clamp_closes = True
            if self._held is None:
                self._clamp_cm = 0.0
            self._arm_against = None
            self.model = model

    def set_drive_mode(self, on: bool) -> None:
        """Turns drive mode on or off (ADR-0047), which stops the chassis
        and the arm's joints, but not a clamp opening or closing. Turning
        it on ends the moves waiting. While it's on, only `steer` and
        `switch_clamp` move the robot: programs' commands to its chassis,
        wheels, arm and clamp change nothing, and a move they start waits
        out its time. Does nothing when it already is.
        """
        with self._changed:
            if on == self.drive_mode:
                return
            self._advance_to(self._clock())
            if on:
                self._end_moves()
            self.drive_mode = on
            self.drive_mode_changes += 1
            self._timed = None
            self._steered_until_s = None
            self._chassis = _Chassis.FREE
            self._wheel_turns.clear()
            self._motion = STOPPED
            self._steer_arm(0, 0)
            self._stop_joints(range(len(Arm._fields)))

    def steer(
        self,
        motion: Motion,
        hold_s: float,
        arm_up_deg_s: float = 0.0,
        arm_left_deg_s: float = 0.0,
    ) -> bool:
        """Keeps to `motion` for `hold_s`, and moves the arm meanwhile, as
        its `ArmSteering` says, unless steered again sooner, then stops
        both. `arm_up_deg_s` is how fast to raise the arm, or below 0 to
        lower it: the speed of whichever of joints 2 and 3 has further to
        go. `arm_left_deg_s` is how fast to turn it left, or below 0
        right. Turned towards facing forward, the arm stops there until
        it's steered the other way or not at all. Returns whether drive
        mode is on; when it isn't, changes nothing.
        """
        with self._changed:
            if not self.drive_mode:
                return False
            self._advance_to(self._clock())
            self._motion = motion
            self._steered_until_s = self._time_s + hold_s
            self._steer_arm(arm_up_deg_s, arm_left_deg_s)
            return True

    def switch_clamp(self) -> bool:
        """Opens the clamp if it's closed or closing, and closes it
        otherwise, as `move_clamp` does out of drive mode. Returns whether
        drive mode is on; when it isn't, changes nothing.
        """
        with self._changed:
            if not self.drive_mode:
                return False
            self._advance_to(self._clock())
            self._set_clamp(close=not self._clamp_closes)
            return True

    def drive(self, motion: Motion) -> None:
        """Keeps to `motion` until another command, as a chassis command.
        A move in progress stops moving the robot, but its request keeps
        waiting. Does nothing in drive mode.
        """
        with self._changed:
            if self.drive_mode:
                return
            self._advance_to(self._clock())
            self._motion = motion
            self._timed = None
            self._chassis_takes_wheels()

    def start_move(self, motion: Motion, duration_s: float) -> int:
        """Keeps to `motion` for `duration_s`, then stops, and returns the
        move's ID for `wait`. Ends the moves waiting before it. In drive
        mode the robot doesn't move, and the move ends at the same time.
        """
        with self._changed:
            self._advance_to(self._clock())
            self._end_moves()
            move = self._next_move
            self._next_move += 1
            self._waiting.add(move)
            ending = (move, self._time_s + max(duration_s, 0.0))
            if self.drive_mode:
                self._skipped_move = ending
            else:
                self._motion = motion
                self._timed = ending
                self._chassis_takes_wheels()
            self._advance_to(self._time_s)  # Ends a move of no duration.
            return move

    def set_wheel_speeds(self, wheel_rpm: Wheels) -> None:
        """Turns the wheels at `wheel_rpm` until another command, which
        wheel commands change one by one. Ends the moves waiting. In drive
        mode, that's all it does.
        """
        with self._changed:
            self._advance_to(self._clock())
            self._end_moves()
            if self.drive_mode:
                return
            self._timed = None
            self._chassis = _Chassis.WHEEL_SPEEDS
            self._wheel_turns.clear()
            self._motion = self._kinematics(wheel_rpm)

    def turn_wheels(self, wheel_rpm: dict[int, float]) -> None:
        """A wheel command: turns each wheel in `wheel_rpm`, by its index
        in `Wheels`, at its speed until another command, 0 stopping it.
        The other wheels keep their speeds. Does nothing in drive mode, or
        while a chassis command holds the wheels.
        """
        with self._changed:
            self._advance_to(self._clock())
            if self.drive_mode or self._chassis is _Chassis.MOVE:
                return
            speeds = list(self._motion.wheel_rpm)
            for wheel, rpm in wheel_rpm.items():
                speeds[wheel] = rpm
                self._wheel_turns.pop(wheel, None)
            self._motion = self._kinematics(Wheels(*speeds))

    def turn_wheels_to(self, wheel_deg: dict[int, float], duration_s: float) -> None:
        """A wheel command: turns each wheel in `wheel_deg`, by its index
        in `Wheels`, to its angle from -180 to 180, at the speed that
        gets it there in `duration_s`, then stops it. Each turns by its
        angle less the `wrap_deg` of its own, as the robot's motors do,
        so 170 to -170 is nearly a whole turn. The other wheels keep
        their speeds. Does nothing in drive mode, or while a chassis
        command holds the wheels.
        """
        with self._changed:
            self._advance_to(self._clock())
            if self.drive_mode or self._chassis is _Chassis.MOVE:
                return
            duration_s = max(duration_s, 0.0)
            speeds = list(self._motion.wheel_rpm)
            for wheel, target_deg in wheel_deg.items():
                stop_deg = min(max(target_deg, -_MOST_WHEEL_DEG), _MOST_WHEEL_DEG)
                turn_deg = stop_deg - wrap_deg(self._wheel_deg[wheel])
                if duration_s == 0:
                    self._wheel_deg[wheel] += turn_deg
                    self._wheel_turns.pop(wheel, None)
                    speeds[wheel] = 0.0
                    continue
                self._wheel_turns[wheel] = (
                    self._time_s + duration_s,
                    self._wheel_deg[wheel] + turn_deg,
                )
                speeds[wheel] = turn_deg / duration_s / DEG_S_PER_RPM
            self._motion = self._kinematics(Wheels(*speeds))

    def turn_joints_to(self, joint_deg: dict[int, float], duration_s: float) -> None:
        """Turns each joint of the arm in `joint_deg`, by its index in
        `Arm`, from where it is to its angle, steadily, over
        `duration_s`, or until something is in the arm's way. The other
        joints carry on as they were, and so does the chassis. Does nothing
        in drive mode.
        """
        with self._changed:
            if self.drive_mode:
                return
            self._advance_to(self._clock())
            self._turn_joints_to(joint_deg, max(duration_s, 0.0))

    def stop_joints(self, joints: list[int] | None = None) -> None:
        """Stops the arm's `joints`, by their index in `Arm`, or all of
        them without it, where they are. The other joints, the clamp and
        the chassis carry on as they were. Does nothing in drive mode.
        """
        with self._changed:
            if self.drive_mode:
                return
            self._advance_to(self._clock())
            self._stop_joints(range(len(Arm._fields)) if joints is None else joints)

    def move_clamp(self, close: bool) -> None:
        """Closes or opens the clamp, over up to `ArmShape.clamp_s`, as the
        arm and the robot carry on. Closing, it takes hold of a prop that
        the point where its jaws meet is inside, once they reach the
        prop's sides, or that the clamp then touches; opening, it lets go at once, and the prop stands on
        the floor under it, or at the nearest place with room (ADR-0049).
        With no room anywhere, it stays closed on the prop. Does nothing in
        drive mode.
        """
        with self._changed:
            if self.drive_mode:
                return
            self._advance_to(self._clock())
            self._set_clamp(close)

    def clamp_closes(self) -> bool:
        """Returns whether the clamp is closed or closing, as it is when the
        simulation starts, rather than open or opening.
        """
        with self._changed:
            return self._clamp_closes

    def stop(self) -> None:
        """Stops the chassis, and ends the moves waiting. Wheels only
        wheel commands have turned since the last stop keep turning, and
        so do the arm's joints and its clamp. In drive mode, only ends the
        moves waiting.
        """
        with self._changed:
            self._advance_to(self._clock())
            self._end_moves()
            if self.drive_mode:
                return
            self._timed = None
            if self._chassis is not _Chassis.FREE:
                self._chassis = _Chassis.FREE
                self._wheel_turns.clear()
                self._motion = STOPPED

    def wait(self, move: int, timeout_s: float) -> bool:
        """Waits up to `timeout_s` of wall-clock time for `move` to end.
        Returns whether it has ended, or the simulation has closed.
        """
        deadline = time.monotonic() + timeout_s
        with self._changed:
            while True:
                self._advance_to(self._clock())
                if move not in self._waiting or self._closed:
                    return True
                left_s = deadline - time.monotonic()
                if left_s <= 0:
                    return False
                for ending in (self._timed, self._skipped_move):
                    if ending is not None and ending[0] == move:
                        left_s = min(left_s, ending[1] - self._time_s)
                self._changed.wait(left_s)

    def snapshot(self) -> Snapshot:
        """Returns the state at the clock's time now."""
        with self._changed:
            self._advance_to(self._clock())
            reading = self._distance_reading()
            return Snapshot(
                time_s=self._time_s - self._start_s,
                start_id=self._start_id,
                pose=self._pose,
                motion=self._motion,
                move_left_s=(
                    None if self._timed is None else self._timed[1] - self._time_s
                ),
                blocked=self._blocked,
                arm_against=self._arm_against,
                wheel_deg=Wheels(*self._wheel_deg),
                distance_cm=None if reading is None else reading.distance_cm,
                beam_half_deg=None if reading is None else reading.half_deg,
                turn_deg_s=self._turn_deg_s(),
                arm_deg=self._arm_deg,
                clamp_cm=self._clamp_cm,
                held_prop=self._held,
                moved_props=tuple(
                    MovedProp(index, prop.x_cm, prop.y_cm)
                    for index, prop in enumerate(self._props)
                    if index != self._held and prop is not self.arena.props[index]
                ),
                collected_stars=tuple(self._collected_stars),
                stars_done_s=(
                    None
                    if self._stars_done_s is None
                    else self._stars_done_s - self._start_s
                ),
            )

    def arena_and_pose(self) -> tuple[Arena, Pose]:
        """Returns the arena and the robot's pose in it at the clock's time
        now, both from the same moment: `arena` with its props where the
        robot has put them, without the one in the clamp.
        """
        with self._changed:
            self._advance_to(self._clock())
            return self._arena_now, self._pose

    def _tick(self) -> None:
        with self._changed:
            while not self._closed:
                self._advance_to(self._clock())
                self._changed.wait(TICK_S)

    # The methods below require the lock.

    def _end_moves(self) -> None:
        self._skipped_move = None
        if self._waiting:
            self._waiting.clear()
            self._changed.notify_all()

    def _chassis_takes_wheels(self) -> None:
        self._chassis = _Chassis.MOVE
        self._wheel_turns.clear()

    def _advance_to(self, now_s: float) -> None:
        while True:
            if self._timed is not None and self._timed[1] <= self._time_s:
                move, _ = self._timed
                self._timed = None
                self._motion = STOPPED
                self._blocked = False
                self._waiting.discard(move)
                self._changed.notify_all()
            if self._skipped_move is not None and (
                self._skipped_move[1] <= self._time_s
            ):
                self._waiting.discard(self._skipped_move[0])
                self._skipped_move = None
                self._changed.notify_all()
            if self._steered_until_s is not None and (
                self._steered_until_s <= self._time_s
            ):
                self._steered_until_s = None
                self._motion = STOPPED
                self._blocked = False
                self._steer_arm(0, 0)
            if self._lift_until_s is not None and self._lift_until_s <= self._time_s:
                self._lift_arm()
            self._end_wheel_turns()
            if self._time_s >= now_s:
                return
            end_s = min(
                [
                    now_s,
                    *(() if self._timed is None else (self._timed[1],)),
                    *(
                        ()
                        if self._steered_until_s is None
                        else (self._steered_until_s,)
                    ),
                    *(() if self._lift_until_s is None else (self._lift_until_s,)),
                    *(end_s for end_s, _ in self._wheel_turns.values()),
                    *(
                        turn.end_s
                        for turn in self._joint_turns
                        if turn.end_s > self._time_s
                    ),
                    *(
                        (self._time_s + MAX_CLAMP_STEP_S,)
                        if self._clamp_moving()
                        else ()
                    ),
                ]
            )
            duration_s = end_s - self._time_s
            heading_deg = self._pose.heading_deg
            self._move_until(end_s)
            turned_deg = self._pose.heading_deg - heading_deg
            self._turned = (self._motion, turned_deg / duration_s)
            for wheel, rpm in enumerate(self._motion.wheel_rpm):
                self._wheel_deg[wheel] += rpm * DEG_S_PER_RPM * duration_s
            self._time_s = end_s
            self._step_clamp(duration_s)

    def _turn_joints_to(self, joint_deg: dict[int, float], duration_s: float) -> None:
        for joint, to_deg in joint_deg.items():
            self._joint_turns[joint] = _JointTurn(
                self._arm_deg[joint],
                to_deg,
                self._time_s,
                self._time_s + duration_s,
            )
        if duration_s == 0:
            self._turn_arm_at_once()

    def _turn_arm_at_once(self) -> None:
        """Turns the arm to where `_joint_turns` have it at `_time_s`, by
        steps, so what's in its way stops it.
        """

        def left_deg() -> list[float]:
            # 0 for a joint a step has stopped.
            return [
                turn.deg_at(self._time_s) - at_deg
                for turn, at_deg in zip(self._joint_turns, self._arm_deg, strict=True)
            ]

        for left in range(self._arm_steps(sum(map(abs, left_deg()))), 0, -1):
            turns_deg = left_deg()
            if not any(turns_deg):
                return
            self._arm_against = self._turn_arm(
                Arm(
                    *(
                        at_deg + turn_deg / left
                        for at_deg, turn_deg in zip(
                            self._arm_deg, turns_deg, strict=True
                        )
                    )
                )
            )

    def _arm_steps(self, turn_deg: float, move_cm: float = 0.0) -> int:
        """Returns how many steps to take the arm through `turn_deg` in, all
        that turns it added up, with the robot moving `move_cm`.
        """
        if not self._has_solid_arm():
            return 1
        arm_cm = math.radians(turn_deg) * _ARM_REACH_CM + move_cm
        return max(1, math.ceil(arm_cm / _MAX_ARM_STEP_CM))

    def _has_solid_arm(self) -> bool:
        return self._arm_solid is not None and self.model == self._arm_model

    def _arm_meets(
        self,
        pose: Pose | None = None,
        arm_deg: Arm | None = None,
        clamp_cm: float | None = None,
    ) -> Thing | None:
        """Returns what the arm would be in at `pose`, `arm_deg` and
        `clamp_cm`, each as it is now without it, and isn't now, or not as
        deep, or `None`. The one it would be deepest in, if there are several.
        """
        if not self._has_solid_arm():
            return None

        held = None if self._held is None else self._props[self._held]
        # Opening, it's as good as open: a program needn't wait for it.
        fits_cm = (
            (self._clamp_cm if clamp_cm is None else clamp_cm)
            if self._clamp_closes
            else self._arm.clamp_open_cm
        )
        depths = self._arm_solid.depths_cm(
            self._pose if pose is None else pose,
            self._arm_deg if arm_deg is None else arm_deg,
            self._clamp_cm if clamp_cm is None else clamp_cm,
            fits_cm,
            held,
            self._things,
        )
        if not depths:
            return None
        now_key = (self._pose, self._arm_deg, self._clamp_cm, self._clamp_closes, held)
        cached = self._arm_depths_cache
        if cached is not None and cached[0] == now_key and cached[1] is self._things:
            depths_now = cached[2]
        else:
            now_fits_cm = (
                self._clamp_cm if self._clamp_closes else self._arm.clamp_open_cm
            )
            depths_now = self._arm_solid.depths_cm(
                self._pose,
                self._arm_deg,
                self._clamp_cm,
                now_fits_cm,
                held,
                self._things,
            )
            self._arm_depths_cache = (now_key, self._things, depths_now)
        deeper = [
            thing
            for thing, depth_cm in depths.items()
            if depth_cm > depths_now.get(thing, 0.0) + SAME_CM
        ]
        return max(deeper, key=depths.get, default=None)

    def _turn_arm(self, to_deg: Arm) -> str | None:
        """Turns the arm on to `to_deg`, a step from where it is, as far as
        what's in its way lets joint 1, and joints 2 and 3 together. Ends
        the turns of those it stops, and returns what stopped them, as
        `Snapshot.arm_against`.
        """
        met = self._arm_meets(arm_deg=to_deg)
        if met is None:
            self._arm_deg = to_deg
            return None
        for joints in ((0,), (1, 2)):
            from_deg = self._arm_deg

            def turned(fraction: float, joints=joints, from_deg=from_deg) -> Arm:
                return Arm(
                    *(
                        at_deg + fraction * (to_deg[joint] - at_deg)
                        if joint in joints
                        else at_deg
                        for joint, at_deg in enumerate(from_deg)
                    )
                )

            fits = _furthest_fitting(
                lambda fraction, turned=turned: self._arm_meets(
                    arm_deg=turned(fraction)
                )
            )
            self._arm_deg = turned(fits)
            if fits < 1:
                self._end_blocked_turn(joints)
        if not self.drive_mode and self.on_arm_stopped is not None:
            self.on_arm_stopped(met.kind)
        return met.kind

    def _end_blocked_turn(self, joints: tuple[int, ...]) -> None:
        for joint in joints:
            at_deg = self._arm_deg[joint]
            self._joint_turns[joint] = _JointTurn(
                at_deg, at_deg, self._time_s, self._time_s
            )
        # So the next `steer`, with its key still held, tries again.
        if joints == (0,):
            self._arm_left_deg_s = 0.0
        else:
            self._arm_up_deg_s = 0.0
            self._lift_until_s = None

    def _stop_joints(self, joints: Iterable[int]) -> None:
        self._turn_joints_to({joint: self._arm_deg[joint] for joint in joints}, 0.0)

    def _steer_arm(self, up_deg_s: float, left_deg_s: float) -> None:
        """Moves the arm as `steer`'s `arm_up_deg_s` and `arm_left_deg_s`
        say. Leaves joints already steered so to carry on.
        """
        if up_deg_s != self._arm_up_deg_s:
            self._arm_up_deg_s = up_deg_s
            self._lift_until_s = None
            self._stop_joints((1, 2))
            if up_deg_s:
                self._lift_arm()
        if left_deg_s != self._arm_left_deg_s:
            same_way = left_deg_s * self._arm_left_deg_s > 0
            self._arm_left_deg_s = left_deg_s
            from_deg = self._arm_deg.joint1
            if not left_deg_s:
                to_deg = from_deg
            elif same_way:
                # At another speed, to where it was going.
                to_deg = self._joint_turns[0].to_deg
            elif from_deg * left_deg_s < 0:
                to_deg = 0.0
            else:
                to_deg = math.copysign(self._arm_steering.most_turn_deg, left_deg_s)
            turn_s = abs(to_deg - from_deg) / abs(left_deg_s) if left_deg_s else 0.0
            self._turn_joints_to({0: to_deg}, turn_s)

    def _lift_arm(self) -> None:
        """Turns joints 2 and 3 on to the next place `_arm_up_deg_s` takes
        them. Requires it not to be 0.
        """
        _, *from_deg = self._arm_deg
        to_deg = self._arm_steering.next_deg(tuple(from_deg), up=self._arm_up_deg_s > 0)
        furthest_deg = max(
            abs(to - at) for at, to in zip(from_deg, to_deg, strict=True)
        )
        if furthest_deg == 0:
            self._lift_until_s = None
            return
        duration_s = furthest_deg / abs(self._arm_up_deg_s)
        self._turn_joints_to(dict(enumerate(to_deg, start=1)), duration_s)
        self._lift_until_s = self._time_s + duration_s

    def _set_clamp(self, close: bool) -> None:
        if not close:
            self._let_go()
        elif not self._clamp_closes:
            self._closing_from_cm = self._clamp_cm
        self._clamp_closes = close or self._held is not None

    def _clamp_closing(self) -> bool:
        return self._clamp_closes and self._held is None and self._clamp_cm > 0

    def _clamp_moving(self) -> bool:
        return self._clamp_closing() or (
            self._arm is not None
            and not self._clamp_closes
            and self._clamp_cm < self._arm.clamp_open_cm
        )

    def _step_clamp(self, duration_s: float) -> None:
        arm = self._arm
        if arm is None:
            return
        step_cm = arm.clamp_open_cm / arm.clamp_s * duration_s
        if not self._clamp_moving():
            return
        if not self._clamp_closes:
            to_cm = min(self._clamp_cm + step_cm, arm.clamp_open_cm)
        else:
            to_cm = max(self._clamp_cm - step_cm, 0.0)
            held = self._prop_reached(to_cm)
            if held is not None:
                self._held = held
                self._clamp_cm = self._props[held].size_cm
                self._props_changed()
                return
        # Waits, open as it is, for what's in its way to be gone.
        if self._arm_meets(clamp_cm=to_cm) is None:
            self._clamp_cm = to_cm

    def _jaws(self) -> tuple[float, float, float]:
        """Returns where the clamp's jaws meet: x and y in the arena, and
        the height above the floor. Requires an arm.
        """
        right_cm, ahead_cm, height_cm = self._arm.jaws_cm(self._arm_deg)
        forward_x, forward_y = self._pose.forward()
        right_x, right_y = self._pose.right()
        return (
            self._pose.x_cm + ahead_cm * forward_x + right_cm * right_x,
            self._pose.y_cm + ahead_cm * forward_y + right_cm * right_y,
            height_cm,
        )

    def _prop_reached(self, to_cm: float) -> int | None:
        """Returns the index of the prop the clamp takes hold of as its jaws
        close on to `to_cm` apart, the one whose middle is nearest if there
        are several, or `None`. One wider than they started closing from was
        never between them.
        """
        jaws = self._jaws()
        reached = []
        for index, prop in enumerate(self._props):
            inside = (
                to_cm <= prop.size_cm <= self._clamp_cm
                and prop.distance_if_inside_cm(*jaws) is not None
            )
            if inside or (
                to_cm <= prop.size_cm <= self._closing_from_cm
                and self._has_solid_arm()
                and self._arm_solid.closes_on(self._pose, self._arm_deg, to_cm, prop)
            ):
                middle = (prop.x_cm, prop.y_cm, prop.size_cm / 2)
                reached.append((math.dist(jaws, middle), index))
        return min(reached)[1] if reached else None

    def _let_go(self) -> None:
        """Stands the prop in the clamp, if there is one, on the floor under
        it, or at the nearest place with room. With none anywhere, it
        stays in the clamp.
        """
        if self._held is None:
            return
        x_cm, y_cm, _ = self._jaws()
        held = self._props[self._held]
        arena = self._arena_now
        for circle in range(
            math.ceil(math.hypot(arena.width_cm, arena.depth_cm) / _LANDING_STEP_CM)
        ):
            for place in range(_LANDINGS_PER_CIRCLE if circle else 1):
                turn = 2 * math.pi * place / _LANDINGS_PER_CIRCLE
                landed = replace(
                    held,
                    x_cm=x_cm + circle * _LANDING_STEP_CM * math.cos(turn),
                    y_cm=y_cm + circle * _LANDING_STEP_CM * math.sin(turn),
                )
                # Never in the robot's outline, which would hold it there.
                if arena.has_room_for(landed) and not robot_overlaps(
                    self._pose, self._length_cm, self._width_cm, landed.footprint()
                ):
                    self._props[self._held] = landed
                    self._held = None
                    self._arm_against = None
                    self._props_changed()
                    return

    def _props_changed(self) -> None:
        self._arena_now = replace(
            self.arena,
            props=tuple(
                prop for index, prop in enumerate(self._props) if index != self._held
            ),
        )
        self._things = things_in(self._arena_now)

    def _distance_reading(self) -> DistanceReading | None:
        sensor = self._distance_sensor
        if sensor is None:
            return None
        cached = self._distance_cache
        if (
            cached is not None
            and cached[0] == self._pose
            and cached[1] is self._arena_now
        ):
            return cached[2]
        forward_x, forward_y = self._pose.forward()
        face = replace(
            self._pose,
            x_cm=self._pose.x_cm + sensor.ahead_cm * forward_x,
            y_cm=self._pose.y_cm + sensor.ahead_cm * forward_y,
        )
        reading = self._arena_now.distance_in_beam(face, sensor.height_cm, sensor.beam)
        reading = reading._replace(
            distance_cm=min(reading.distance_cm, sensor.range_cm)
        )
        self._distance_cache = (self._pose, self._arena_now, reading)
        return reading

    def _turn_deg_s(self) -> float:
        motion, turn_deg_s = self._turned
        # A motion no time has passed at yet, as when a command and a
        # snapshot share a tick of a coarse clock, turns as commanded.
        if motion != self._motion:
            return self._motion.left_turn_deg_s
        return turn_deg_s

    def _end_wheel_turns(self) -> None:
        ended = [
            wheel
            for wheel, (end_s, _) in self._wheel_turns.items()
            if end_s <= self._time_s
        ]
        if not ended:
            return
        speeds = list(self._motion.wheel_rpm)
        for wheel in ended:
            _, self._wheel_deg[wheel] = self._wheel_turns.pop(wheel)
            speeds[wheel] = 0.0
        self._motion = self._kinematics(Wheels(*speeds))

    def _move_until(self, end_s: float) -> None:
        """Moves the robot and turns the arm from `_time_s` to `end_s`."""
        duration_s = end_s - self._time_s
        motion = self._motion
        speed = math.hypot(motion.right_cm_s, motion.forward_cm_s)
        turn_deg_s = abs(motion.left_turn_deg_s)
        moving = speed > 0 or turn_deg_s > 0
        if not moving:
            self._blocked = False
        joints_deg = sum(
            abs(turn.deg_at(end_s) - at_deg)
            for turn, at_deg in zip(self._joint_turns, self._arm_deg, strict=True)
        )
        steps = max(
            1,
            math.ceil(speed * duration_s / MAX_STEP_CM),
            math.ceil(turn_deg_s * duration_s / MAX_STEP_DEG),
            self._arm_steps(joints_deg + turn_deg_s * duration_s, speed * duration_s),
        )
        for step in range(1, steps + 1):
            now_s = end_s if step == steps else self._time_s + duration_s * step / steps
            to_deg = Arm(*(turn.deg_at(now_s) for turn in self._joint_turns))
            # Not once it's been stopped, which would forget by what.
            turning = to_deg != self._arm_deg
            if not moving and not turning:
                return
            against = self._turn_arm(to_deg) if turning else None
            if moving:
                against = self._step(motion, duration_s / steps) or against
                self._collect_stars(now_s)
            self._arm_against = against

    def _collect_stars(self, now_s: float) -> None:
        """Collects the stars the robot covers at the clock time `now_s`."""
        stars = self.arena.stars
        if len(self._collected_stars) == len(stars):
            return
        for index, star in enumerate(stars):
            if index not in self._collected_stars and star.covered_by(
                self._pose, self._length_cm, self._width_cm
            ):
                self._collected_stars.append(index)
        if len(self._collected_stars) == len(stars):
            self._stars_done_s = now_s

    def _step(self, motion: Motion, duration_s: float) -> str | None:
        """Moves the robot at `motion`, as far as what's in the way lets it,
        and returns what its arm met, as `Snapshot.arm_against`.
        """
        pose = self._pose
        turn_deg = motion.left_turn_deg_s * duration_s
        # The heading halfway through the step, which keeps a turning
        # move's arc true.
        middle = replace(pose, heading_deg=pose.heading_deg + turn_deg / 2)
        forward_x, forward_y = middle.forward()
        right_x, right_y = middle.right()
        dx = (
            motion.right_cm_s * right_x + motion.forward_cm_s * forward_x
        ) * duration_s
        dy = (
            motion.right_cm_s * right_y + motion.forward_cm_s * forward_y
        ) * duration_s

        whole = Pose(pose.x_cm + dx, pose.y_cm + dy, pose.heading_deg + turn_deg)
        outline_blocked = self._arena_now.blocks(whole, self._length_cm, self._width_cm)
        met = None if outline_blocked else self._arm_meets(pose=whole)
        if not outline_blocked and met is None:
            self._pose = whole
            self._blocked = False
            return None
        # Blocked: the robot slides along what blocks it, taking as much
        # of each part of the step as fits.
        self._blocked = True
        if outline_blocked:
            met = self._arm_meets(pose=whole)
        for part in ((dx, 0.0, 0.0), (0.0, dy, 0.0), (0.0, 0.0, turn_deg)):
            self._pose = self._furthest(self._pose, part)
        return None if met is None else met.kind

    def _furthest(self, pose: Pose, part: tuple[float, float, float]) -> Pose:
        def moved(fraction: float) -> Pose:
            dx, dy, turn_deg = (fraction * value for value in part)
            return Pose(pose.x_cm + dx, pose.y_cm + dy, pose.heading_deg + turn_deg)

        if not any(part):
            return pose
        return moved(_furthest_fitting(lambda fraction: self._blocks(moved(fraction))))

    def _blocks(self, pose: Pose) -> bool:
        return (
            self._arena_now.blocks(pose, self._length_cm, self._width_cm)
            or self._arm_meets(pose=pose) is not None
        )


def _furthest_fitting(blocked_at: Callable[[float], object]) -> float:
    """Returns how much of a step, from 0 to 1, fits before `blocked_at` a
    share of it is true, to within `_BISECTIONS`.
    """
    if not blocked_at(1.0):
        return 1.0
    fits, blocked = 0.0, 1.0
    for _ in range(_BISECTIONS):
        middle = (fits + blocked) / 2
        if blocked_at(middle):
            blocked = middle
        else:
            fits = middle
    return fits
