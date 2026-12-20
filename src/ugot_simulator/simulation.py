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
short the part of a step that would go into them.

What wheel commands (`turn_wheels`, `turn_wheels_to`) and `stop` do
to the wheels depends on what set them last, as on the robot
(docs/robot-behaviour.md › Chassis moves): see `_Chassis`. Wheels
turned one by one move the robot at the motion their speeds drive,
which the simulation's `Kinematics` gives.
"""

import math
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import NamedTuple

from ugot_simulator.arena import Arena, Pose

# How often the ticker brings the state up to date, in seconds.
TICK_S = 0.02

# The most a step of motion moves the robot, so it can't pass through
# a thin obstacle or turn through a corner in one step.
MAX_STEP_CM = 1.0
MAX_STEP_DEG = 2.0

_DEG_S_PER_RPM = 360 / 60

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
    and the most it reads. It reads along the line straight ahead of its
    face (docs/robot-behaviour.md › Distance sensor), and ideally (ADR-0011).
    """

    # Its face's centre: how far ahead of the robot's centre, and how
    # high above the floor.
    ahead_cm: float
    height_cm: float
    # What it reads with nothing nearer.
    range_cm: float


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
    # keeps going until another command.
    move_left_s: float | None
    # A wall, obstacle, prop or card cut short the last step of motion.
    blocked: bool
    # How far each wheel has turned over `time_s`, in degrees, positive
    # rolling the robot forward, as `Motion.wheel_rpm`.
    wheel_deg: Wheels
    # What the distance sensor reads, or `None` for a robot without one.
    distance_cm: float | None
    # How fast the robot is turning, in degrees per second, positive
    # left: `motion.left_turn_deg_s`, unless a wall, obstacle, prop or
    # card cut the turn short over the last stretch of time simulated at
    # `motion`.
    turn_deg_s: float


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
    """

    def __init__(
        self,
        arena: Arena,
        outline_cm: tuple[float, float],
        kinematics: Kinematics,
        clock: Callable[[], float] = time.perf_counter,
        distance_sensor: DistanceSensor | None = None,
        model: str = "mecanum",
    ) -> None:
        """`outline_cm` is the robot's length and width. `kinematics`
        gives the motion the wheels drive when they're turned one by one.
        `clock` returns seconds and never goes back; by default
        `time.perf_counter`, as `camera.Pace`'s, which says why.
        `distance_sensor` is the robot's, if it has one. `model` is the
        robot's build, as `getDeviceModel` names it.

        Raises `ValueError` when the arena's start overlaps a wall, an
        obstacle, or a prop's or card's footprint.
        """
        self._length_cm, self._width_cm = outline_cm
        if self.blocks_start(arena):
            raise ValueError(START_BLOCKED)
        # Read without the lock: `use_arena` replaces it whole.
        self.arena = arena
        # Read without the lock: the view server replaces it whole, and
        # the robot stays where it is (ADR-0027).
        self.model = model
        self._kinematics = kinematics
        self._clock = clock
        self._distance_sensor = distance_sensor
        self._next_move = 0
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
        stopped at the arena's start, its wheels at 0°, and
        `Snapshot.time_s` at 0. Ends the moves waiting.
        """
        with self._changed:
            self._end_moves()
            self._start_again()

    def blocks_start(self, arena: Arena) -> bool:
        """Returns whether the robot, at `arena`'s start, would overlap a
        wall, an obstacle, or a prop's or card's footprint.
        """
        return arena.blocks(arena.start, self._length_cm, self._width_cm)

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

    def drive(self, motion: Motion) -> None:
        """Keeps to `motion` until another command, as a chassis command.
        A move in progress stops moving the robot, but its request keeps
        waiting.
        """
        with self._changed:
            self._advance_to(self._clock())
            self._motion = motion
            self._timed = None
            self._chassis_takes_wheels()

    def start_move(self, motion: Motion, duration_s: float) -> int:
        """Keeps to `motion` for `duration_s`, then stops, and returns the
        move's ID for `wait`. Ends the moves waiting before it.
        """
        with self._changed:
            self._advance_to(self._clock())
            self._end_moves()
            move = self._next_move
            self._next_move += 1
            self._waiting.add(move)
            self._motion = motion
            self._timed = (move, self._time_s + max(duration_s, 0.0))
            self._chassis_takes_wheels()
            self._advance_to(self._time_s)  # Ends a move of no duration.
            return move

    def set_wheel_speeds(self, wheel_rpm: Wheels) -> None:
        """Turns the wheels at `wheel_rpm` until another command, which
        wheel commands change one by one. Ends the moves waiting.
        """
        with self._changed:
            self._advance_to(self._clock())
            self._end_moves()
            self._timed = None
            self._chassis = _Chassis.WHEEL_SPEEDS
            self._wheel_turns.clear()
            self._motion = self._kinematics(wheel_rpm)

    def turn_wheels(self, wheel_rpm: dict[int, float]) -> None:
        """A wheel command: turns each wheel in `wheel_rpm`, by its index
        in `Wheels`, at its speed until another command, 0 stopping it.
        The other wheels keep their speeds. Does nothing while a chassis
        command holds the wheels.
        """
        with self._changed:
            self._advance_to(self._clock())
            if self._chassis is _Chassis.MOVE:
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
        so 170 to -170 is nearly a whole turn; a wheel already at its
        angle doesn't turn, so 180 to 180 isn't one. The other wheels keep
        their speeds. Does nothing while a chassis command holds the
        wheels.
        """
        with self._changed:
            self._advance_to(self._clock())
            if self._chassis is _Chassis.MOVE:
                return
            duration_s = max(duration_s, 0.0)
            speeds = list(self._motion.wheel_rpm)
            for wheel, target_deg in wheel_deg.items():
                turn_deg = target_deg - wrap_deg(self._wheel_deg[wheel])
                # The robot's motors stop a little short of 180 or past it,
                # and turned again a whole turn only from past it
                # (docs/robot-behaviour.md › Motors): exactly on it, no turn.
                if turn_deg % 360 == 0:
                    turn_deg = 0.0
                if duration_s == 0:
                    self._wheel_deg[wheel] += turn_deg
                    self._wheel_turns.pop(wheel, None)
                    speeds[wheel] = 0.0
                    continue
                self._wheel_turns[wheel] = (
                    self._time_s + duration_s,
                    self._wheel_deg[wheel] + turn_deg,
                )
                speeds[wheel] = turn_deg / duration_s / _DEG_S_PER_RPM
            self._motion = self._kinematics(Wheels(*speeds))

    def stop(self) -> None:
        """Stops the chassis, and ends the moves waiting. Wheels only
        wheel commands have turned since the last stop keep turning.
        """
        with self._changed:
            self._advance_to(self._clock())
            self._end_moves()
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
                if self._timed is not None and self._timed[0] == move:
                    left_s = min(left_s, self._timed[1] - self._time_s)
                self._changed.wait(left_s)

    def snapshot(self) -> Snapshot:
        """Returns the state at the clock's time now."""
        with self._changed:
            self._advance_to(self._clock())
            return Snapshot(
                time_s=self._time_s - self._start_s,
                start_id=self._start_id,
                pose=self._pose,
                motion=self._motion,
                move_left_s=(
                    None if self._timed is None else self._timed[1] - self._time_s
                ),
                blocked=self._blocked,
                wheel_deg=Wheels(*self._wheel_deg),
                distance_cm=self._distance_cm(),
                turn_deg_s=self._turn_deg_s(),
            )

    def _tick(self) -> None:
        with self._changed:
            while not self._closed:
                self._advance_to(self._clock())
                self._changed.wait(TICK_S)

    # The methods below require the lock.

    def _end_moves(self) -> None:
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
            self._end_wheel_turns()
            if self._time_s >= now_s:
                return
            end_s = min(
                [
                    now_s,
                    *(() if self._timed is None else (self._timed[1],)),
                    *(end_s for end_s, _ in self._wheel_turns.values()),
                ]
            )
            duration_s = end_s - self._time_s
            heading_deg = self._pose.heading_deg
            self._move_for(duration_s)
            turned_deg = self._pose.heading_deg - heading_deg
            self._turned = (self._motion, turned_deg / duration_s)
            for wheel, rpm in enumerate(self._motion.wheel_rpm):
                self._wheel_deg[wheel] += rpm * _DEG_S_PER_RPM * duration_s
            self._time_s = end_s

    def _distance_cm(self) -> float | None:
        sensor = self._distance_sensor
        if sensor is None:
            return None
        forward_x, forward_y = self._pose.forward()
        face = replace(
            self._pose,
            x_cm=self._pose.x_cm + sensor.ahead_cm * forward_x,
            y_cm=self._pose.y_cm + sensor.ahead_cm * forward_y,
        )
        distance_cm = self.arena.distance_ahead_cm(face, sensor.height_cm)
        return min(distance_cm, sensor.range_cm)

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

    def _move_for(self, duration_s: float) -> None:
        motion = self._motion
        speed = math.hypot(motion.right_cm_s, motion.forward_cm_s)
        if speed == 0 and motion.left_turn_deg_s == 0:
            self._blocked = False
            return
        steps = max(
            1,
            math.ceil(speed * duration_s / MAX_STEP_CM),
            math.ceil(abs(motion.left_turn_deg_s) * duration_s / MAX_STEP_DEG),
        )
        for _ in range(steps):
            self._step(motion, duration_s / steps)

    def _step(self, motion: Motion, duration_s: float) -> None:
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
        if not self._blocks(whole):
            self._pose = whole
            self._blocked = False
            return
        # Blocked: the robot slides along what blocks it, taking as much
        # of each part of the step as fits.
        self._blocked = True
        for part in ((dx, 0.0, 0.0), (0.0, dy, 0.0), (0.0, 0.0, turn_deg)):
            self._pose = self._furthest(self._pose, part)

    def _furthest(self, pose: Pose, part: tuple[float, float, float]) -> Pose:
        def moved(fraction: float) -> Pose:
            dx, dy, turn_deg = (fraction * value for value in part)
            return Pose(pose.x_cm + dx, pose.y_cm + dy, pose.heading_deg + turn_deg)

        if not any(part):
            return pose
        if not self._blocks(moved(1.0)):
            return moved(1.0)
        fits, blocked = 0.0, 1.0
        for _ in range(_BISECTIONS):
            middle = (fits + blocked) / 2
            if self._blocks(moved(middle)):
                blocked = middle
            else:
                fits = middle
        return moved(fits)

    def _blocks(self, pose: Pose) -> bool:
        return self.arena.blocks(pose, self._length_cm, self._width_cm)
