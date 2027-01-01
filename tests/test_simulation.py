"""The simulation on a clock the tests set, with no SDK and no waiting."""

import inspect
import math
import time
from dataclasses import replace
from itertools import pairwise

import pytest

from ugot_simulator import camera, mecanum
from ugot_simulator.arena import (
    BALL_CM,
    CUBE_CM,
    MAX_STAR_CM,
    Arena,
    Card,
    Obstacle,
    Pose,
    Prop,
    Star,
    Tag,
)
from ugot_simulator.simulation import (
    ARM_UPRIGHT,
    STOPPED,
    WHEELS_STILL,
    Simulation,
    Wheels,
)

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


@pytest.mark.parametrize("side", [1, -1])
def test_wheel_turns_back_from_180_the_way_it_came(side):
    simulation, clock = simulation_in(empty_arena())
    # The second time from a whole turn on.
    for whole_turns_deg in (0, 360):
        simulation.turn_wheels({0: side * 60})
        clock.now_s += whole_turns_deg / 360
        simulation.turn_wheels({0: 0})
        turned = []
        for target_deg in (180, 90, -180, -90):
            simulation.turn_wheels_to({0: side * target_deg}, 1)
            clock.now_s += 1
            turned.append(simulation.snapshot().wheel_deg[0])
        assert turned == pytest.approx(
            [side * (whole_turns_deg + deg) for deg in (180, 90, -180, -90)]
        )
        simulation.turn_wheels_to({0: 0}, 1)
        clock.now_s += 1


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


# The Engineer's arm.


def test_joint_turns_steadily_to_its_angle_and_stays_there():
    simulation, clock = simulation_in(empty_arena())
    assert simulation.snapshot().arm_deg == ARM_UPRIGHT
    simulation.turn_joints_to({0: -90, 1: 0}, 2)
    clock.now_s += 0.5
    assert simulation.snapshot().arm_deg == pytest.approx((-22.5, 67.5, 0))

    clock.now_s += 5
    assert simulation.snapshot().arm_deg == (-90, 0, 0)


def test_joint_turned_again_goes_on_from_where_it_is():
    simulation, clock = simulation_in(empty_arena())
    simulation.turn_joints_to({0: 80, 2: 80}, 2)
    clock.now_s += 1
    simulation.turn_joints_to({0: 0}, 1)
    clock.now_s += 0.5

    # The other joint carries on.
    assert simulation.snapshot().arm_deg == pytest.approx((20, 90, 60))


def test_arm_and_chassis_move_at_once_and_a_stop_leaves_the_arm_turning():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 10, 0))
    simulation.turn_joints_to({0: 90}, 2)
    clock.now_s += 1
    simulation.stop()
    clock.now_s += 1

    snapshot = simulation.snapshot()
    assert_pose(snapshot.pose, 100, 110, 0)
    assert snapshot.arm_deg == (90, 90, 0)


def test_stopped_joints_stay_where_they_are_as_the_rest_carries_on():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 10, 0))
    simulation.move_clamp(close=False)
    simulation.turn_joints_to({0: 80, 1: 0}, 2)
    clock.now_s += mecanum.ARM.clamp_s / 2
    simulation.stop_joints()
    clock.now_s += 5 - mecanum.ARM.clamp_s / 2

    snapshot = simulation.snapshot()
    turned = mecanum.ARM.clamp_s / 2 / 2
    assert snapshot.arm_deg == pytest.approx((80 * turned, 90 - 90 * turned, 0))
    assert_pose(snapshot.pose, 100, 150, 0)
    assert snapshot.clamp_cm == mecanum.ARM.clamp_open_cm
    # They turn again from there.
    simulation.turn_joints_to({0: 0, 1: 90}, 1)
    clock.now_s += 1
    assert simulation.snapshot().arm_deg == ARM_UPRIGHT


def test_joint_turned_over_no_time_or_less_is_there_at_once():
    simulation, _ = simulation_in(empty_arena())
    simulation.turn_joints_to({0: 30}, 0)
    simulation.turn_joints_to({2: 45}, -1)
    assert simulation.snapshot().arm_deg == (30, 90, 45)


def test_reset_stands_the_arm_up_again():
    simulation, clock = simulation_in(empty_arena())
    simulation.turn_joints_to({0: 90}, 2)
    clock.now_s += 1
    simulation.reset()
    clock.now_s += 2

    assert simulation.snapshot().arm_deg == ARM_UPRIGHT


# Its clamp (ADR-0049). `REACHING` puts the jaws straight ahead, near the
# floor and past the robot's outline.

REACHING = (0, -35, -35)
JAWS_RIGHT_CM, JAWS_AHEAD_CM, _ = mecanum.ARM.jaws_cm(REACHING)


def prop_at_jaws(shape: str = "cube", right_cm: float = 0, size_cm: float = 5) -> Prop:
    """Returns a prop where the jaws are at `REACHING`, `right_cm` to their
    right, for a robot at `CENTRE`.
    """
    return Prop(
        shape,
        "red",
        CENTRE.x_cm + JAWS_RIGHT_CM + right_cm,
        CENTRE.y_cm + JAWS_AHEAD_CM,
        size_cm,
    )


def reaching_in(arena: Arena) -> tuple[Simulation, Clock]:
    """Returns a simulation in `arena`, its arm at `REACHING` and its clamp
    open, and its clock.
    """
    simulation, clock = simulation_in(arena)
    simulation.move_clamp(close=False)
    simulation.turn_joints_to(dict(enumerate(REACHING)), 1)
    clock.now_s += 1
    return simulation, clock


def with_props(*props: Prop) -> Arena:
    return replace(empty_arena(), props=props)


def close_clamp(simulation: Simulation, clock: Clock) -> None:
    simulation.move_clamp(close=True)
    clock.now_s += mecanum.ARM.clamp_s


@pytest.mark.parametrize(
    "arm_deg, right_cm, ahead_cm, height_cm",
    [
        # 7.3 cm of bracket, then 7.1 + 11.1 of arm, from a column 2.5 ahead.
        ((0, 90, 0), 0, 9.8, 35.6),
        ((0, 0, 0), 0, 28, 17.4),
        ((90, 0, 0), -25.5, 2.5, 17.4),
        ((-90, 0, 0), 25.5, 2.5, 17.4),
        ((0, 0, -90), 0, 16.9, 6.3),
        ((0, 0, 90), 0, 16.9, 28.5),
    ],
)
def test_jaws_are_where_the_joints_put_them(arm_deg, right_cm, ahead_cm, height_cm):
    assert mecanum.ARM.jaws_cm(arm_deg) == pytest.approx(
        (right_cm, ahead_cm, height_cm)
    )


@pytest.mark.parametrize(
    "arm_deg, past_wheels_cm, height_cm",
    [
        ((0, 90, 0), -6.5, 36),
        ((0, 0, 0), 14.5, 19),
        ((0, 45, -45), 10, 24),
        ((0, 30, -90), 7, 11.5),
        ((0, 7, 49), 8.5, 28),
        ((0, -17, 58), 10.5, 22),
        ((0, 0, -70), 6.5, 7),
        ((0, -20, -50), 6.5, 4.5),
        ((0, -35, -35), 5, 3),
        ((0, -45, -25), 4, 2),
    ],
)
def test_jaws_are_near_where_a_ruler_put_the_robots(arm_deg, past_wheels_cm, height_cm):
    """docs/robot-behaviour.md › Engineer."""
    _, ahead_cm, jaws_height_cm = mecanum.ARM.jaws_cm(arm_deg)
    assert ahead_cm - HALF_LENGTH_CM == pytest.approx(past_wheels_cm, abs=2)
    assert jaws_height_cm == pytest.approx(height_cm, abs=2)


def test_clamp_starts_closed_and_opens_and_closes_over_its_time():
    simulation, clock = simulation_in(empty_arena())
    assert simulation.clamp_closes()
    assert simulation.snapshot().clamp_cm == 0

    simulation.move_clamp(close=False)
    clock.now_s += mecanum.ARM.clamp_s / 2
    half_cm = mecanum.ARM.clamp_open_cm / 2
    assert simulation.snapshot().clamp_cm == pytest.approx(half_cm)
    clock.now_s += 5
    assert simulation.snapshot().clamp_cm == mecanum.ARM.clamp_open_cm

    simulation.move_clamp(close=True)
    clock.now_s += mecanum.ARM.clamp_s / 2
    assert simulation.snapshot().clamp_cm == pytest.approx(half_cm)
    clock.now_s += 5
    assert simulation.snapshot().clamp_cm == 0


@pytest.mark.parametrize("shape, size_cm", [("ball", 4), ("cube", 5), ("cube", 7.5)])
def test_clamp_closing_around_a_prop_holds_it_by_its_sides(shape, size_cm):
    prop = prop_at_jaws(shape, size_cm=size_cm)
    simulation, clock = reaching_in(with_props(prop))
    assert simulation.snapshot().held_prop is None
    close_clamp(simulation, clock)

    snapshot = simulation.snapshot()
    assert (snapshot.held_prop, snapshot.clamp_cm) == (0, size_cm)
    # Off the floor, where nothing sees it or is blocked by it.
    assert simulation.arena_and_pose()[0].props == ()
    assert simulation.arena.props == (prop,)


def test_clamp_closing_beside_or_above_a_prop_misses_it():
    beside, clock = reaching_in(with_props(prop_at_jaws(right_cm=3)))
    close_clamp(beside, clock)
    assert beside.snapshot().held_prop is None
    assert beside.snapshot().clamp_cm == 0

    above, clock = reaching_in(with_props(prop_at_jaws()))
    above.turn_joints_to({1: 30}, 1)
    clock.now_s += 1
    close_clamp(above, clock)
    assert above.snapshot().held_prop is None


def test_clamp_misses_a_prop_wider_than_it_is_open():
    wide, clock = reaching_in(with_props(prop_at_jaws(size_cm=8.5)))
    close_clamp(wide, clock)
    assert wide.snapshot().held_prop is None

    half_open, clock = simulation_in(with_props(prop_at_jaws(size_cm=5)))
    half_open.turn_joints_to(dict(enumerate(REACHING)), 1)
    clock.now_s += 1
    half_open.move_clamp(close=False)
    clock.now_s += mecanum.ARM.clamp_s / 2
    close_clamp(half_open, clock)
    assert half_open.snapshot().held_prop is None

    # On the Engineer too, a half-open clamp doesn't grab a wider prop
    # its fingertips close on.
    at_tips = replace(prop_at_jaws(size_cm=5), y_cm=prop_at_jaws().y_cm + 3)
    engineer, clock = engineer_in(with_props(at_tips))
    turned(engineer, clock, dict(enumerate(REACHING)))
    engineer.move_clamp(close=False)
    clock.now_s += mecanum.ARM.clamp_s / 2
    close_clamp(engineer, clock)
    assert engineer.snapshot().held_prop is None


def test_closed_clamp_moved_into_a_prop_takes_no_hold():
    simulation, clock = simulation_in(with_props(prop_at_jaws()))
    simulation.turn_joints_to(dict(enumerate(REACHING)), 1)
    clock.now_s += 1
    close_clamp(simulation, clock)
    assert simulation.snapshot().held_prop is None


def test_held_prop_goes_where_the_arm_and_the_robot_go():
    simulation, clock = reaching_in(with_props(prop_at_jaws("ball", size_cm=4)))
    close_clamp(simulation, clock)
    simulation.turn_joints_to({0: 90}, 1)
    simulation.drive(mecanum.motion(0, 20, 0))
    clock.now_s += 1
    simulation.drive(mecanum.motion(0, 0, 0))
    simulation.move_clamp(close=False)

    right_cm, ahead_cm, _ = mecanum.ARM.jaws_cm((90, *REACHING[1:]))
    snapshot = simulation.snapshot()
    assert snapshot.held_prop is None
    [moved] = snapshot.moved_props
    assert moved == pytest.approx((0, 100 + right_cm, 120 + ahead_cm))
    [prop] = simulation.arena_and_pose()[0].props
    assert (prop.x_cm, prop.y_cm) == (moved.x_cm, moved.y_cm)
    # It can be picked up again.
    clock.now_s += 1
    close_clamp(simulation, clock)
    assert simulation.snapshot().held_prop == 0


def test_prop_put_down_blocks_the_robot_and_the_distance_sensor_sees_it():
    simulation, clock = reaching_in(with_props(prop_at_jaws()))
    at_prop_cm = simulation.snapshot().distance_cm
    close_clamp(simulation, clock)
    assert simulation.snapshot().distance_cm > at_prop_cm + 50

    simulation.move_clamp(close=False)
    assert simulation.snapshot().distance_cm == pytest.approx(at_prop_cm)
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 2
    assert simulation.snapshot().blocked


def test_prop_let_go_of_over_the_robot_or_a_box_lands_beside_it():
    box = Obstacle(100, 140, 60, 20, 15)
    arena = replace(with_props(prop_at_jaws()), obstacles=(box,))
    # Bent back over the robot, it lands behind; over the box, ahead.
    for move, away_cm in (
        (lambda simulation: simulation.turn_joints_to({1: 110, 2: 90}, 1), 10),
        (lambda simulation: simulation.drive(mecanum.motion(0, 12, 0)), -10),
    ):
        simulation, clock = reaching_in(arena)
        close_clamp(simulation, clock)
        move(simulation)
        clock.now_s += 1
        simulation.stop()
        simulation.move_clamp(close=False)

        assert simulation.snapshot().held_prop is None
        [prop] = simulation.arena_and_pose()[0].props
        without = replace(simulation.arena_and_pose()[0], props=())
        assert without.has_room_for(prop)
        # The robot can still drive away.
        before = simulation.snapshot().pose
        simulation.drive(mecanum.motion(0, away_cm, 0))
        clock.now_s += 1
        assert simulation.snapshot().pose.y_cm == pytest.approx(before.y_cm + away_cm)


def test_reset_puts_props_back_and_empties_the_clamp():
    prop = prop_at_jaws()
    simulation, clock = reaching_in(with_props(prop))
    close_clamp(simulation, clock)
    simulation.reset()

    snapshot = simulation.snapshot()
    assert (snapshot.held_prop, snapshot.moved_props) == (None, ())
    assert snapshot.clamp_cm == 0
    assert simulation.arena_and_pose()[0].props == (prop,)


@pytest.mark.parametrize("closed_for_s", [mecanum.ARM.clamp_s, 0.01])
def test_changing_the_model_lets_go_and_ends_the_clamps_closing(closed_for_s):
    """Holding a prop, or closing on one: the mecanum's clamp requests are
    skipped, so what it took hold of could never be let go of.
    """
    simulation, clock = reaching_in(with_props(prop_at_jaws()))
    simulation.use_model("engineer")
    simulation.move_clamp(close=False)
    clock.now_s += mecanum.ARM.clamp_s
    simulation.move_clamp(close=True)
    clock.now_s += closed_for_s
    held = 0 if closed_for_s == mecanum.ARM.clamp_s else None
    assert simulation.snapshot().held_prop == held
    simulation.use_model("mecanum")
    for _ in range(3):
        snapshot = simulation.snapshot()
        assert (snapshot.held_prop, snapshot.clamp_cm) == (None, 0)
        assert len(simulation.arena_and_pose()[0].props) == 1
        clock.now_s += mecanum.ARM.clamp_s


def test_clamp_with_nowhere_to_put_a_prop_down_stays_closed_on_it():
    # The robot, with the prop ahead of it, just fits between the walls.
    # Once it has driven up to where the prop was, no room is left.
    length_cm, width_cm = mecanum.OUTLINE_CM
    start = Pose(width_cm / 2 + 0.5, length_cm / 2 + 0.1, 0)
    prop = Prop("cube", "red", start.x_cm, start.y_cm + JAWS_AHEAD_CM, 5)
    arena = Arena(
        width_cm=width_cm + 1,
        depth_cm=prop.y_cm + prop.size_cm / 2 + 0.1,
        wall_height_cm=15,
        obstacles=(),
        start=start,
        props=(prop,),
    )
    simulation, clock = reaching_in(arena)
    close_clamp(simulation, clock)
    simulation.drive(mecanum.motion(0, 4, 0))
    clock.now_s += 1
    simulation.stop()
    simulation.move_clamp(close=False)
    assert simulation.snapshot().held_prop == 0
    assert simulation.clamp_closes()

    # With room again, it lets go.
    simulation.drive(mecanum.motion(0, -4, 0))
    clock.now_s += 1
    simulation.move_clamp(close=False)
    assert simulation.snapshot().held_prop is None
    assert not simulation.clamp_closes()


def test_arena_and_pose_are_as_they_are_at_the_clocks_time():
    """With no ticker running: what's read is brought up to date first."""
    simulation, clock = reaching_in(with_props(prop_at_jaws()))
    simulation.move_clamp(close=True)
    simulation.drive(mecanum.motion(0, -10, 0))
    clock.now_s += 1
    arena, pose = simulation.arena_and_pose()
    assert arena.props == ()
    assert_pose(pose, 100, 90, 0)


@pytest.mark.parametrize("takes_a_clock", [Simulation, mecanum.simulation, camera.Pace])
def test_clock_is_precise_on_every_system(takes_a_clock):
    # Not `time.monotonic`, as `camera.Pace` says: other tests catch that
    # on one system alone.
    clock = inspect.signature(takes_a_clock).parameters["clock"]
    assert clock.default is time.perf_counter


# Drive mode (ADR-0047).


def test_steering_keeps_going_while_renewed_then_stops():
    simulation, clock = simulation_in(empty_arena())
    simulation.set_drive_mode(True)
    for _ in range(4):
        assert simulation.steer(mecanum.motion(0, 10, 0), 0.5)
        clock.now_s += 0.25
    # Never renewed again, as when the page has closed.
    clock.now_s += 5

    snapshot = simulation.snapshot()
    assert_pose(snapshot.pose, 100, 112.5, 0)
    assert snapshot.motion.wheel_rpm == WHEELS_STILL
    assert snapshot.move_left_s is None


def test_steering_does_nothing_out_of_drive_mode():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 10, 0))
    assert not simulation.steer(mecanum.motion(0, -10, 0), 0.5)
    clock.now_s += 1

    assert_pose(simulation.snapshot().pose, 100, 110, 0)


def test_only_steering_moves_the_chassis_in_drive_mode():
    simulation, clock = simulation_in(empty_arena())
    simulation.set_drive_mode(True)
    steered = mecanum.motion(0, 10, 0)
    simulation.steer(steered, 60)
    for command in (
        lambda: simulation.drive(mecanum.motion(0, 0, 90)),
        lambda: simulation.start_move(mecanum.motion(0, 0, 90), 1),
        lambda: simulation.set_wheel_speeds(Wheels(9, 9, 9, 9)),
        lambda: simulation.turn_wheels({0: 9}),
        lambda: simulation.turn_wheels_to({0: 90}, 1),
        # As the SDK's cleanup sends when a program ends.
        simulation.stop,
    ):
        command()
        assert simulation.snapshot().motion == steered
        clock.now_s += 1

    assert_pose(simulation.snapshot().pose, 100, 160, 0)


# invariant: moves-answer-when-done
def test_move_in_drive_mode_waits_out_its_time_without_moving():
    simulation, clock = simulation_in(empty_arena())
    simulation.set_drive_mode(True)
    move = simulation.start_move(mecanum.motion(0, 10, 0), 2)
    clock.now_s += 1.9
    assert not simulation.wait(move, 0)

    # Still so once drive mode is off: it was skipped whole.
    simulation.set_drive_mode(False)
    assert not simulation.wait(move, 0)
    clock.now_s += 0.1
    assert simulation.wait(move, 0)
    assert_pose(simulation.snapshot().pose, 100, 100, 0)


def test_turning_drive_mode_on_ends_the_move_in_progress():
    simulation, clock = simulation_in(empty_arena())
    move = simulation.start_move(mecanum.motion(0, 10, 0), 5)
    clock.now_s += 1
    simulation.set_drive_mode(True)
    assert simulation.wait(move, 0)
    clock.now_s += 1

    assert_pose(simulation.snapshot().pose, 100, 110, 0)


def test_turning_drive_mode_off_stops_the_robot_and_lets_commands_move_it():
    simulation, clock = simulation_in(empty_arena())
    simulation.set_drive_mode(True)
    simulation.steer(mecanum.motion(0, 10, 0), 60)
    clock.now_s += 1
    simulation.set_drive_mode(False)
    clock.now_s += 1
    assert_pose(simulation.snapshot().pose, 100, 110, 0)

    # A wheel command too, which a chassis command would hold off.
    simulation.turn_wheels({0: 20})
    assert simulation.snapshot().motion.wheel_rpm == Wheels(20, 0, 0, 0)


PATH_DEG = mecanum.ARM_STEERING.path_deg


def driven_in(arena: Arena) -> tuple[Simulation, Clock]:
    simulation, clock = simulation_in(arena)
    simulation.set_drive_mode(True)
    return simulation, clock


# How fast the tests steer the arm.
ARM_DEG_S = 60


def steer_arm(simulation: Simulation, up: float = 0, left: float = 0) -> None:
    """Steers the arm alone, until steered again, at up to `ARM_DEG_S`
    each way, for `up` and `left` from -1 to 1.
    """
    simulation.steer(STOPPED, 60, up * ARM_DEG_S, left * ARM_DEG_S)


def test_arm_is_lowered_and_raised_along_its_whole_path():
    simulation, clock = driven_in(empty_arena())
    for up, path in ((-1, PATH_DEG), (1, PATH_DEG[::-1])):
        steer_arm(simulation, up)
        for start, end in pairwise(path):
            furthest = max(abs(to - at) for at, to in zip(start, end, strict=True))
            took_s = furthest / ARM_DEG_S
            clock.now_s += took_s / 2
            halfway = [(at + to) / 2 for at, to in zip(start, end, strict=True)]
            assert simulation.snapshot().arm_deg == pytest.approx((0, *halfway))
            clock.now_s += took_s / 2
        # It stays at the path's end.
        clock.now_s += 5
        assert simulation.snapshot().arm_deg == (0, *path[-1])


def test_arm_stops_when_let_go_of_or_not_steered_again():
    simulation, clock = driven_in(empty_arena())
    simulation.steer(STOPPED, 0.5, arm_up_deg_s=-ARM_DEG_S)
    clock.now_s += 0.25
    # Steered again the same way, it carries on as it was.
    simulation.steer(STOPPED, 0.5, arm_up_deg_s=-ARM_DEG_S)
    clock.now_s += 5
    lowered = 0.75 * ARM_DEG_S
    assert simulation.snapshot().arm_deg == pytest.approx((0, 90 - lowered, -lowered))

    simulation.steer(STOPPED, 0.5, arm_up_deg_s=ARM_DEG_S)
    clock.now_s += 0.25
    simulation.steer(STOPPED, 0.5)
    clock.now_s += 5
    lowered = 0.5 * ARM_DEG_S
    assert simulation.snapshot().arm_deg == pytest.approx((0, 90 - lowered, -lowered))


@pytest.mark.parametrize("up", [1, -1])
def test_arm_off_its_path_first_goes_to_the_nearest_of_it_still_turned(up):
    simulation, clock = simulation_in(empty_arena())
    # Off the middle of the path's first part, square to it.
    simulation.turn_joints_to({0: 60, 1: 67.5 + 10, 2: -22.5 - 10}, 0)
    simulation.set_drive_mode(True)
    steer_arm(simulation, up)
    clock.now_s += 10 / ARM_DEG_S
    assert simulation.snapshot().arm_deg == pytest.approx((60, 67.5, -22.5))
    clock.now_s += 10
    end = PATH_DEG[0 if up > 0 else -1]
    assert simulation.snapshot().arm_deg == pytest.approx((60, *end))


def test_arm_turned_back_stops_facing_forward_until_let_go_of():
    simulation, clock = driven_in(empty_arena())
    most_deg = mecanum.ARM_STEERING.most_turn_deg
    steer_arm(simulation, left=1)
    clock.now_s += 1
    assert simulation.snapshot().arm_deg == pytest.approx((ARM_DEG_S, 90, 0))
    clock.now_s += 10
    assert simulation.snapshot().arm_deg == (most_deg, 90, 0)

    for _ in range(2):
        steer_arm(simulation, left=-1)
        clock.now_s += 5
        assert simulation.snapshot().arm_deg == ARM_UPRIGHT
    steer_arm(simulation)
    steer_arm(simulation, left=-1)
    clock.now_s += 5
    assert simulation.snapshot().arm_deg == (-most_deg, 90, 0)


def test_arm_steered_at_another_speed_goes_on_from_where_it_is():
    simulation, clock = driven_in(empty_arena())
    steer_arm(simulation, up=-1, left=1)
    clock.now_s += 0.5
    steer_arm(simulation, up=-0.5, left=0.5)
    clock.now_s += 0.5
    moved = 0.75 * ARM_DEG_S
    assert simulation.snapshot().arm_deg == pytest.approx((moved, 90 - moved, -moved))

    # Not on past facing forward, where a change of speed finds it.
    for share in (1, 0.5):
        steer_arm(simulation, left=-share)
        clock.now_s += 5
        assert simulation.snapshot().arm_deg.joint1 == 0


def test_only_steering_moves_the_arm_and_clamp_in_drive_mode():
    simulation, clock = driven_in(empty_arena())
    steer_arm(simulation, left=1)
    for command in (
        lambda: simulation.turn_joints_to({0: -90, 1: 0}, 0),
        lambda: simulation.move_clamp(close=False),
        # As the SDK's cleanup sends when a program ends.
        simulation.stop_joints,
    ):
        command()
    clock.now_s += 1

    snapshot = simulation.snapshot()
    assert snapshot.arm_deg == pytest.approx((ARM_DEG_S, 90, 0))
    assert snapshot.clamp_cm == 0


@pytest.mark.parametrize("on", [True, False])
def test_turning_drive_mode_on_or_off_stops_the_arm_but_not_the_clamp(on):
    simulation, clock = simulation_in(empty_arena())
    if on:
        simulation.turn_joints_to({1: 0}, 2)
        simulation.move_clamp(close=False)
    else:
        simulation.set_drive_mode(True)
        steer_arm(simulation, up=-1, left=1)
        simulation.switch_clamp()
    clock.now_s += mecanum.ARM.clamp_s / 2
    before = simulation.snapshot()
    simulation.set_drive_mode(on)
    clock.now_s += 5

    after = simulation.snapshot()
    assert before.arm_deg != ARM_UPRIGHT
    assert after.arm_deg == before.arm_deg
    assert before.clamp_cm < after.clamp_cm == mecanum.ARM.clamp_open_cm


def test_clamp_is_switched_only_in_drive_mode():
    simulation, _ = simulation_in(empty_arena())
    assert not simulation.switch_clamp()
    assert simulation.clamp_closes()

    simulation.set_drive_mode(True)
    for closes in (False, True, False):
        assert simulation.switch_clamp()
        assert simulation.clamp_closes() == closes


@pytest.mark.parametrize(("shape", "size_cm"), [("ball", BALL_CM), ("cube", CUBE_CM)])
def test_lowered_arm_picks_up_a_prop_the_robot_has_driven_up_against(shape, size_cm):
    prop = Prop(shape, "red", CENTRE.x_cm, CENTRE.y_cm + 40, size_cm)
    simulation, clock = engineer_in(with_props(prop))
    simulation.set_drive_mode(True)
    simulation.switch_clamp()
    simulation.steer(mecanum.motion(0, 20, 0), 5, arm_up_deg_s=-ARM_DEG_S)
    clock.now_s += 5
    assert simulation.snapshot().pose.y_cm < prop.y_cm - HALF_LENGTH_CM
    simulation.switch_clamp()
    clock.now_s += mecanum.ARM.clamp_s
    assert simulation.snapshot().held_prop == 0

    # Carried, with the arm stopped partway, then put down.
    simulation.steer(mecanum.motion(0, -20, 0), 1, arm_up_deg_s=ARM_DEG_S)
    clock.now_s += 5
    assert simulation.snapshot().held_prop == 0
    simulation.switch_clamp()
    snapshot = simulation.snapshot()
    assert snapshot.held_prop is None
    assert snapshot.moved_props[0].y_cm < prop.y_cm


def test_a_wait_for_a_move_in_drive_mode_returns_on_a_real_clock():
    simulation = mecanum.simulation(empty_arena())
    simulation.set_drive_mode(True)
    started_s = time.monotonic()
    move = simulation.start_move(mecanum.motion(0, 10, 0), 0.2)
    assert simulation.wait(move, 5)
    assert 0.15 < time.monotonic() - started_s < 4


# What's in the arm's way (ADR-0048), which only the Engineer has.

LOW_BOX = Obstacle(100, 130, 30, 20, 12)
TALL_BOX = replace(LOW_BOX, height_cm=30)
# Its whole path's bottom, in drive mode.
LOWERED = mecanum.ARM_STEERING.path_deg[-1]


def engineer_in(arena: Arena) -> tuple[Simulation, Clock]:
    clock = Clock()
    return mecanum.simulation(arena, clock, mecanum.ARM_MODEL), clock


def turned(simulation: Simulation, clock: Clock, joint_deg, over_s: float = 1):
    """Returns the state once the joints have had time to turn."""
    simulation.turn_joints_to(joint_deg, over_s)
    clock.now_s += over_s
    return simulation.snapshot()


@pytest.mark.parametrize("over_s", [1, 0])
def test_arm_lowered_onto_a_box_stops_on_it_until_turned_again(over_s):
    simulation, clock = engineer_in(replace(empty_arena(), obstacles=(LOW_BOX,)))
    assert turned(simulation, clock, {1: 0}).arm_against is None
    stopped = turned(simulation, clock, {1: -80}, over_s)
    assert stopped.arm_against == "box"
    assert -80 < stopped.arm_deg.joint2 < -5

    # With its way clear, it stays, as a program that isn't told expects.
    simulation.drive(mecanum.motion(0, -20, 0))
    clock.now_s += 2
    simulation.stop()
    away = simulation.snapshot()
    assert (away.arm_deg, away.arm_against) == (stopped.arm_deg, None)
    assert turned(simulation, clock, {1: -80}).arm_deg.joint2 == -80


def test_joint_1_turns_on_when_joints_2_and_3_are_stopped():
    simulation, clock = engineer_in(replace(empty_arena(), obstacles=(LOW_BOX,)))
    turned(simulation, clock, {1: 0})
    arm_deg = turned(simulation, clock, {0: 10, 1: -80}).arm_deg
    assert arm_deg.joint1 == 10
    assert arm_deg.joint2 > -80


def test_fast_arm_doesnt_pass_through_a_card():
    card = Card(125, 105, 90, Tag(0, 30))
    simulation, clock = engineer_in(replace(empty_arena(), cards=(card,)))
    turned(simulation, clock, {0: 80, 1: 0})
    # In one go, as when the ticker is held up.
    stopped = turned(simulation, clock, {0: -90}, 0.05)
    assert stopped.arm_against == "card"
    assert -90 < stopped.arm_deg.joint1 < 0


def test_fast_arm_doesnt_pass_through_a_card_when_stepped_past_its_end():
    card = Card(100, 140, 90, Tag(0, 20))
    simulation, clock = engineer_in(replace(empty_arena(), cards=(card,)))
    simulation.move_clamp(close=False)
    turned(simulation, clock, {0: -45, 1: 0})
    simulation.turn_joints_to({0: 45}, 0.02)
    clock.now_s += 0.2
    stopped = simulation.snapshot()
    assert stopped.arm_against == "card"
    assert -45 < stopped.arm_deg.joint1 < 0


def test_robot_stops_where_its_arm_meets_a_box_but_goes_on_under_a_raised_one():
    for box, arm_deg, against in (
        (TALL_BOX, {1: 0}, "box"),
        (LOW_BOX, {1: 0}, None),
        (TALL_BOX, {}, None),
    ):
        simulation, clock = engineer_in(replace(empty_arena(), obstacles=(box,)))
        turned(simulation, clock, {1: 90} | arm_deg, 0.01)
        simulation.drive(mecanum.motion(0, -20, 0))
        clock.now_s += 1.5
        turned(simulation, clock, {1: 90} | arm_deg)
        simulation.drive(mecanum.motion(0, 20, 0))
        clock.now_s += 5
        snapshot = simulation.snapshot()
        assert snapshot.blocked
        assert snapshot.arm_against == against
        front_cm = snapshot.pose.y_cm + HALF_LENGTH_CM
        box_cm = box.y_cm - box.depth_cm / 2
        assert (front_cm < box_cm - 10) == (against is not None)


def test_robot_without_an_arm_isnt_stopped_by_it():
    simulation, clock = simulation_in(replace(empty_arena(), obstacles=(TALL_BOX,)))
    snapshot = turned(simulation, clock, {1: 0})
    assert (snapshot.arm_deg.joint2, snapshot.arm_against) == (0, None)


@pytest.mark.parametrize(
    "right_cm, opened, against",
    [(0, False, "cube"), (0, True, None), (2, True, None), (4, True, "cube")],
)
def test_arm_goes_down_round_a_prop_only_open_and_lined_up(right_cm, opened, against):
    arena = with_props(prop_at_jaws(right_cm=right_cm))
    simulation, clock = engineer_in(arena)
    # Without waiting for it to have opened.
    simulation.move_clamp(close=not opened)
    snapshot = turned(simulation, clock, dict(enumerate(REACHING)), 0.2)
    assert snapshot.arm_against == against
    assert (snapshot.arm_deg == REACHING) == (against is None)


def test_robot_strafing_stops_with_a_finger_against_a_prop():
    simulation, clock = engineer_in(with_props(prop_at_jaws("ball", 10, 4)))
    simulation.move_clamp(close=False)
    turned(simulation, clock, dict(enumerate(REACHING)))
    simulation.drive(mecanum.motion(10, 0, 0))
    clock.now_s += 2
    snapshot = simulation.snapshot()
    assert snapshot.arm_against == "ball"
    # The jaw, then half the ball, short of it.
    most_cm = 110 - mecanum.ARM.clamp_open_cm / 2 - 2
    assert most_cm - 1 < snapshot.pose.x_cm < most_cm


def test_clamp_takes_hold_of_a_prop_its_fingertips_close_on():
    prop = replace(prop_at_jaws(), y_cm=prop_at_jaws().y_cm + 3)
    for start, held in ((engineer_in, 0), (simulation_in, None)):
        simulation, clock = start(with_props(prop))
        simulation.move_clamp(close=False)
        turned(simulation, clock, dict(enumerate(REACHING)))
        close_clamp(simulation, clock)
        assert simulation.snapshot().held_prop == held

    past_tips = replace(prop_at_jaws(), y_cm=prop_at_jaws().y_cm + 8)
    simulation, clock = engineer_in(with_props(past_tips))
    simulation.move_clamp(close=False)
    turned(simulation, clock, dict(enumerate(REACHING)))
    close_clamp(simulation, clock)
    assert simulation.snapshot().held_prop is None


def test_on_arm_stopped_is_not_called_in_drive_mode():
    stopped = []
    simulation, clock = engineer_in(replace(empty_arena(), obstacles=(LOW_BOX,)))
    simulation.on_arm_stopped = stopped.append
    simulation.set_drive_mode(True)
    steer_arm(simulation, up=-1)
    clock.now_s += 5
    assert simulation.snapshot().arm_against == "box"
    assert stopped == []


def test_turn_wheels_to_over_0_seconds_turns_at_once():
    simulation, _ = simulation_in(empty_arena())
    simulation.turn_wheels_to({0: 90, 2: -45}, 0)
    assert simulation.snapshot().wheel_deg == pytest.approx((90, 0, -45, 0))


def holding(prop: Prop, **things) -> tuple[Simulation, Clock]:
    """Returns the Engineer holding `prop`, picked up at `REACHING`."""
    simulation, clock = engineer_in(replace(with_props(prop), **things))
    simulation.move_clamp(close=False)
    turned(simulation, clock, dict(enumerate(REACHING)))
    close_clamp(simulation, clock)
    assert simulation.snapshot().held_prop == 0
    return simulation, clock


def test_held_prop_is_stopped_by_a_box_and_put_down_in_front_of_it():
    far = replace(TALL_BOX, y_cm=160)
    simulation, clock = holding(prop_at_jaws(), obstacles=(far,))
    turned(simulation, clock, {1: 45, 2: -45})
    simulation.drive(mecanum.motion(0, 20, 0))
    clock.now_s += 5
    snapshot = simulation.snapshot()
    assert snapshot.arm_against == "box"
    simulation.stop()
    ahead_cm = mecanum.ARM.jaws_cm(snapshot.arm_deg)[1]
    side_cm = 160 - TALL_BOX.depth_cm / 2 - 2.5
    assert snapshot.pose.y_cm + ahead_cm == pytest.approx(side_cm, abs=0.01)
    simulation.move_clamp(close=False)
    [moved] = simulation.snapshot().moved_props
    assert moved.y_cm == pytest.approx(side_cm, abs=0.01)


def test_prop_picked_up_against_a_wall_goes_no_further_in_but_comes_away():
    """Tilted as the clamp is, it's in the wall as soon as it's held."""
    ahead_cm = prop_at_jaws().y_cm - CENTRE.y_cm
    start = Pose(100, 200 - 2.5 - ahead_cm, 0)
    prop = Prop("cube", "red", 100, 197.5, 5)
    # A wall low enough for the arm to come down beside it.
    simulation, clock = holding(prop, start=start, wall_height_cm=5.1)
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 1
    snapshot = simulation.snapshot()
    assert snapshot.arm_against == "wall"
    assert snapshot.pose.y_cm == pytest.approx(start.y_cm, abs=0.01)
    simulation.drive(mecanum.motion(0, -10, 0))
    clock.now_s += 1
    assert simulation.snapshot().pose.y_cm == pytest.approx(snapshot.pose.y_cm - 10)


def test_arm_rises_from_a_prop_just_put_down_beside_the_robot():
    """Square to the walls, not to the clamp, so the fingers are in it."""
    simulation, clock = holding(prop_at_jaws())
    turned(simulation, clock, {0: 60})
    simulation.move_clamp(close=False)
    clock.now_s += 1
    assert simulation.snapshot().held_prop is None
    assert turned(simulation, clock, {1: 45, 2: -45}).arm_deg == (60, 45, -45)


def test_clamp_opening_against_something_waits_for_room():
    ahead_cm = mecanum.ARM.jaws_cm(REACHING)[1]
    beside = Obstacle(107, 100 + ahead_cm, 10, 4, 30)
    simulation, clock = engineer_in(replace(empty_arena(), obstacles=(beside,)))
    turned(simulation, clock, dict(enumerate(REACHING)))
    simulation.move_clamp(close=False)
    clock.now_s += 1
    assert 0 < simulation.snapshot().clamp_cm < mecanum.ARM.clamp_open_cm
    simulation.drive(mecanum.motion(-10, 0, 0))
    clock.now_s += 1
    assert simulation.snapshot().clamp_cm == mecanum.ARM.clamp_open_cm


def test_steered_arm_goes_on_once_its_way_is_clear_with_the_key_still_held():
    simulation, clock = engineer_in(replace(empty_arena(), obstacles=(LOW_BOX,)))
    simulation.set_drive_mode(True)

    def steer(forward_cm_s: float, for_s: float) -> None:
        # As often as the page does.
        for _ in range(round(for_s / 0.15)):
            motion = mecanum.motion(0, forward_cm_s, 0)
            simulation.steer(motion, 0.5, arm_up_deg_s=-ARM_DEG_S)
            clock.now_s += 0.15

    steer(0, 6)
    assert simulation.snapshot().arm_against == "box"
    assert simulation.snapshot().arm_deg[1:] != LOWERED
    steer(-20, 6)
    assert simulation.snapshot().arm_deg[1:] == LOWERED


def with_stars(*stars: Star, start: Pose = CENTRE) -> Arena:
    return replace(empty_arena(start), stars=stars)


def test_star_is_collected_once_all_of_it_is_under_the_robot():
    # Its far side is 6 cm past the robot's front.
    star = Star(100, 100 + HALF_LENGTH_CM + 3, 6)
    simulation, clock = simulation_in(with_stars(star, Star(20, 20, 6)))
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 0.5
    assert simulation.snapshot().collected_stars == ()
    clock.now_s += 0.2

    snapshot = simulation.snapshot()
    assert snapshot.collected_stars == (0,)
    assert snapshot.stars_done_s is None
    # Driving off it again leaves it collected.
    clock.now_s += 5
    assert simulation.snapshot().collected_stars == (0,)


@pytest.mark.parametrize(("size_cm", "collected"), [(6, True), (16, False)])
def test_larger_star_takes_a_robot_nearer_its_middle(size_cm, collected):
    # 5 cm to the side: within half the robot's width less half of 6 cm,
    # but not of 16.
    simulation, clock = simulation_in(with_stars(Star(105, 150, size_cm)))
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 9
    assert bool(simulation.snapshot().collected_stars) == collected


@pytest.mark.parametrize("heading_deg", [0, 37])
def test_robot_can_collect_the_largest_star(heading_deg):
    start = Pose(100, 60, heading_deg)
    forward_x, forward_y = start.forward()
    star = Star(100 + 40 * forward_x, 60 + 40 * forward_y, MAX_STAR_CM)
    simulation, clock = simulation_in(with_stars(star, start=start))
    simulation.start_move(mecanum.motion(0, 20, 0), 2)
    clock.now_s += 2
    assert simulation.snapshot().collected_stars == (0,)


def test_time_the_last_star_was_collected_at_is_kept():
    # Covered 6 cm and 36 cm on.
    stars = (Star(100, 133 + HALF_LENGTH_CM, 6), Star(100, 103 + HALF_LENGTH_CM, 6))
    simulation, clock = simulation_in(with_stars(*stars))
    clock.now_s += 3
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 6

    snapshot = simulation.snapshot()
    assert snapshot.collected_stars == (1, 0)
    # Within a step of motion.
    assert snapshot.stars_done_s == pytest.approx(3 + 3.6, abs=0.1)


def test_reset_puts_the_stars_back():
    simulation, clock = simulation_in(with_stars(Star(100, 130, 6)))
    simulation.drive(mecanum.motion(0, 20, 0))
    clock.now_s += 2
    assert simulation.snapshot().stars_done_s is not None

    simulation.reset()
    snapshot = simulation.snapshot()
    assert (snapshot.collected_stars, snapshot.stars_done_s) == ((), None)


def test_arena_without_stars_is_never_done():
    simulation, clock = simulation_in(empty_arena())
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 1
    assert simulation.snapshot().stars_done_s is None


def test_start_on_a_star_is_refused():
    with pytest.raises(ValueError, match="start"):
        simulation_in(with_stars(Star(100, 100 + HALF_LENGTH_CM, 6)))
