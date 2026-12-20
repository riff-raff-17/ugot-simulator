"""The simulation on a clock the tests set, with no SDK and no waiting."""

import inspect
import math
import time

import pytest

from ugot_simulator import camera, mecanum
from ugot_simulator.arena import Arena, Obstacle, Pose
from ugot_simulator.simulation import WHEELS_STILL, Simulation, Wheels

# Half the robot's length.
HALF_LENGTH_CM = mecanum.OUTLINE_CM[0] / 2


class Clock:
    def __init__(self) -> None:
        self.now_s = 100.0

    def __call__(self) -> float:
        return self.now_s


def simulation_in(arena: Arena) -> tuple[Simulation, Clock]:
    clock = Clock()
    return mecanum.simulation(arena, clock), clock


CENTRE = Pose(100, 100, 0)


def empty_arena(start: Pose = CENTRE) -> Arena:
    return Arena(
        width_cm=200, depth_cm=200, wall_height_cm=15, obstacles=(), start=start
    )


def assert_pose(pose: Pose, x_cm: float, y_cm: float, heading_deg: float) -> None:
    assert (pose.x_cm, pose.y_cm, pose.heading_deg) == pytest.approx(
        (x_cm, y_cm, heading_deg), abs=1e-6
    )


def test_drives_forward_at_its_speed():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 2

    snapshot = simulation.snapshot()
    assert snapshot.time_s == 2
    assert_pose(snapshot.pose, 100, 120, 0)


def test_turning_left_then_forward_drives_towards_minus_x():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 0, 90))
    clock.now_s += 1
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 1

    assert_pose(simulation.snapshot().pose, 90, 100, 90)


def test_moving_while_turning_drives_an_arc():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 10, 30))
    clock.now_s += 3

    # A quarter circle, with the speed over the turn rate as its radius.
    radius_cm = 10 / math.radians(30)
    pose = simulation.snapshot().pose
    assert (pose.x_cm, pose.y_cm, pose.heading_deg) == pytest.approx(
        (100 - radius_cm, 100 + radius_cm, 90), abs=1e-3
    )


def test_heading_counts_whole_turns():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 0, -90))
    clock.now_s += 5

    assert_pose(simulation.snapshot().pose, 100, 100, -450)


def test_move_ends_exactly_at_its_time_then_stops():
    simulation, clock = simulation_in(empty_arena())
    move = simulation.start_move(mecanum.motion(0, 10, 0), 1.0)
    clock.now_s += 0.5
    assert not simulation.wait(move, 0)
    clock.now_s += 1.2

    assert simulation.wait(move, 0)
    snapshot = simulation.snapshot()
    assert_pose(snapshot.pose, 100, 110, 0)
    assert snapshot.motion.wheel_rpm == WHEELS_STILL


def test_turn_rate_follows_a_new_motion_before_time_passes():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 0, 45))
    clock.now_s += 1
    assert simulation.snapshot().turn_deg_s == pytest.approx(45)

    # No time passes between these, as on a clock that ticks coarsely.
    simulation.stop()
    assert simulation.snapshot().turn_deg_s == 0


def test_snapshot_shows_the_time_left_in_a_move_only():
    simulation, clock = simulation_in(empty_arena())
    simulation.start_move(mecanum.motion(0, 10, 0), 2)
    clock.now_s += 0.5

    snapshot = simulation.snapshot()
    assert snapshot.move_left_s == pytest.approx(1.5)
    assert snapshot.motion == mecanum.motion(0, 10, 0)
    simulation.drive(mecanum.motion(0, -10, 0))
    assert simulation.snapshot().move_left_s is None


def test_move_of_no_duration_ends_at_once():
    simulation, _ = simulation_in(empty_arena())
    move = simulation.start_move(mecanum.motion(0, 0, 0), 0)
    assert simulation.wait(move, 0)


def test_new_move_ends_the_one_waiting():
    simulation, clock = simulation_in(empty_arena())
    first = simulation.start_move(mecanum.motion(0, 10, 0), 4)
    clock.now_s += 1
    second = simulation.start_move(mecanum.motion(10, 0, 0), 1)

    assert simulation.wait(first, 0)
    assert not simulation.wait(second, 0)


def test_continuous_drive_keeps_a_move_waiting_until_stopped():
    """The robot's behaviour: docs/robot-behaviour.md › Moving."""
    simulation, clock = simulation_in(empty_arena())
    move = simulation.start_move(mecanum.motion(0, 10, 0), 2)
    clock.now_s += 1
    simulation.drive(mecanum.motion(0, -10, 0))
    clock.now_s += 3

    # Past the move's 2 s, the drive still holds and the move waits.
    assert not simulation.wait(move, 0)
    assert_pose(simulation.snapshot().pose, 100, 80, 0)

    simulation.stop()
    assert simulation.wait(move, 0)
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL


def test_closing_ends_waits():
    simulation, _ = simulation_in(empty_arena())
    move = simulation.start_move(mecanum.motion(0, 10, 0), 2)
    simulation.close()
    assert simulation.wait(move, 0)


def test_reset_starts_again_at_the_arenas_start():
    simulation, clock = simulation_in(empty_arena())
    simulation.set_wheel_speeds(Wheels(20, 60, 20, 60))
    clock.now_s += 3
    move = simulation.start_move(mecanum.motion(0, 10, 0), 4)
    clock.now_s += 1

    simulation.reset()
    assert simulation.wait(move, 0)
    clock.now_s += 2
    snapshot = simulation.snapshot()
    assert snapshot.time_s == 2
    assert snapshot.pose == CENTRE
    assert snapshot.wheel_deg == WHEELS_STILL
    assert snapshot.motion.wheel_rpm == WHEELS_STILL
    assert snapshot.move_left_s is None
    # The move no longer holds the wheels.
    simulation.turn_wheels({0: 60})
    assert simulation.snapshot().motion.wheel_rpm == (60, 0, 0, 0)


def test_wall_stops_the_robot_touching_it():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 50, 0))
    clock.now_s += 4

    snapshot = simulation.snapshot()
    assert snapshot.pose.y_cm == pytest.approx(200 - HALF_LENGTH_CM, abs=0.01)
    assert snapshot.pose.y_cm <= 200 - HALF_LENGTH_CM
    assert snapshot.blocked
    # The wheels keep turning against the wall.
    assert snapshot.motion.wheel_rpm == mecanum.motion(0, 50, 0).wheel_rpm


def test_robot_slides_along_a_wall():
    simulation, clock = simulation_in(empty_arena(Pose(50, 100, 0)))
    simulation.drive(mecanum.motion(10, 10, 0))
    clock.now_s += 10

    # Stopped going up by the wall, but still going right at full speed.
    pose = simulation.snapshot().pose
    assert pose.y_cm == pytest.approx(200 - HALF_LENGTH_CM, abs=0.01)
    assert pose.x_cm == pytest.approx(150, abs=1e-6)


def test_robot_can_back_away_from_a_wall():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 50, 0))
    clock.now_s += 4
    simulation.drive(mecanum.motion(0, -10, 0))
    clock.now_s += 1

    snapshot = simulation.snapshot()
    assert snapshot.pose.y_cm == pytest.approx(190 - HALF_LENGTH_CM, abs=0.01)
    assert not snapshot.blocked


def test_obstacle_stops_the_robot_at_its_face():
    arena = Arena(
        width_cm=200,
        depth_cm=200,
        wall_height_cm=15,
        obstacles=(Obstacle(100, 150, 40, 20, 30),),
        start=Pose(100, 100, 0),
    )
    simulation, clock = simulation_in(arena)
    simulation.drive(mecanum.motion(0, 20, 0))
    clock.now_s += 5

    snapshot = simulation.snapshot()
    assert snapshot.pose.y_cm == pytest.approx(140 - HALF_LENGTH_CM, abs=0.01)
    assert snapshot.blocked


def test_robot_flat_against_a_wall_cant_turn():
    start = Pose(100, 200 - HALF_LENGTH_CM, 0)
    simulation, clock = simulation_in(empty_arena(start))
    simulation.drive(mecanum.motion(0, 0, 90))
    clock.now_s += 1

    snapshot = simulation.snapshot()
    assert snapshot.pose.heading_deg == pytest.approx(0, abs=0.01)
    assert snapshot.blocked


def test_start_overlapping_a_wall_is_refused():
    with pytest.raises(ValueError):
        simulation_in(empty_arena(Pose(5, 100, 0)))


def test_new_arena_starts_the_simulation_again_at_its_start():
    simulation, clock = simulation_in(empty_arena())
    move = simulation.start_move(mecanum.motion(0, 10, 0), 4)
    clock.now_s += 1
    other_start = Pose(50, 60, 90)

    simulation.use_arena(empty_arena(other_start))
    assert simulation.wait(move, 0)
    assert simulation.arena.start == other_start
    clock.now_s += 2
    snapshot = simulation.snapshot()
    assert snapshot.time_s == 2
    assert snapshot.pose == other_start


def test_new_arena_whose_start_is_blocked_is_refused_and_changes_nothing():
    arena = empty_arena()
    simulation, _ = simulation_in(arena)
    blocked = empty_arena(Pose(5, 100, 0))
    assert simulation.blocks_start(blocked)

    with pytest.raises(ValueError):
        simulation.use_arena(blocked)
    assert simulation.arena is arena


# Wheels turned one by one. The rules are the robot's:
# docs/robot-behaviour.md › Chassis moves.


def test_wheel_command_turns_its_wheel_alone_and_drives_the_robot_by_it():
    simulation, clock = simulation_in(empty_arena())
    simulation.set_wheel_speeds(Wheels(20, 20, 20, 20))
    simulation.turn_wheels({0: 60})
    clock.now_s += 1

    snapshot = simulation.snapshot()
    assert snapshot.motion == mecanum.motion_from_wheels(Wheels(60, 20, 20, 20))
    assert snapshot.wheel_deg == pytest.approx((360, 120, 120, 120))


def test_wheel_turns_to_an_angle_by_its_wrapped_angle():
    simulation, clock = simulation_in(empty_arena())
    simulation.turn_wheels({0: 60})
    clock.now_s += 1.25  # One and a quarter turns: 450°, or 90° wrapped.
    simulation.turn_wheels_to({0: 0, 1: -170}, 2)
    clock.now_s += 1

    halfway = simulation.snapshot()
    assert halfway.wheel_deg == pytest.approx((405, -85, 0, 0))
    clock.now_s += 5
    ended = simulation.snapshot()
    # Back by 90°, not by 450°.
    assert ended.wheel_deg == pytest.approx((360, -170, 0, 0))
    assert ended.motion.wheel_rpm == WHEELS_STILL


def test_wheel_turn_from_170_to_minus_170_is_nearly_a_whole_turn():
    simulation, clock = simulation_in(empty_arena())
    simulation.turn_wheels_to({0: 170}, 1)
    clock.now_s += 1
    simulation.turn_wheels_to({0: -170}, 1)
    clock.now_s += 1

    assert simulation.snapshot().wheel_deg[0] == pytest.approx(-170)


@pytest.mark.parametrize("target_deg", [180, -180])
def test_wheel_at_its_angle_doesnt_turn_again(target_deg):
    # As most of the robot's motors did (docs/robot-behaviour.md › Motors).
    simulation, clock = simulation_in(empty_arena())
    simulation.turn_wheels_to({0: target_deg, 1: -target_deg}, 1)
    clock.now_s += 1
    turned = simulation.snapshot().wheel_deg
    simulation.turn_wheels_to({0: target_deg, 1: -target_deg}, 1)
    clock.now_s += 1

    assert simulation.snapshot().wheel_deg == pytest.approx(turned)


def test_chassis_command_keeps_its_wheels_from_wheel_commands():
    simulation, clock = simulation_in(empty_arena())
    move = simulation.start_move(mecanum.motion(0, 10, 0), 2)
    simulation.turn_wheels({0: 60, 1: 0})
    simulation.turn_wheels_to({2: 90}, 1)
    clock.now_s += 1

    assert simulation.snapshot().motion == mecanum.motion(0, 10, 0)
    assert not simulation.wait(move, 0)
    clock.now_s += 1
    # The move has ended, but holds the wheels until a stop.
    simulation.turn_wheels({0: 60})
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL
    simulation.stop()
    simulation.turn_wheels({0: 60})
    assert simulation.snapshot().motion.wheel_rpm == (60, 0, 0, 0)


def test_stop_leaves_wheels_only_wheel_commands_turned():
    simulation, _ = simulation_in(empty_arena())
    simulation.turn_wheels({1: 30})
    simulation.stop()
    assert simulation.snapshot().motion.wheel_rpm == (0, 30, 0, 0)

    simulation.set_wheel_speeds(Wheels(20, 20, 20, 20))
    simulation.turn_wheels({1: 30})
    simulation.stop()
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL


@pytest.mark.parametrize("takes_a_clock", [Simulation, mecanum.simulation, camera.Pace])
def test_clock_is_precise_on_every_system(takes_a_clock):
    # Not `time.monotonic`, as `camera.Pace` says: other tests catch that
    # on one system alone.
    clock = inspect.signature(takes_a_clock).parameters["clock"]
    assert clock.default is time.perf_counter
