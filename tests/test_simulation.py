"""The simulation on a clock the tests set, with no SDK and no waiting."""

import inspect
import math
import time
from dataclasses import replace

import pytest

from ugot_simulator import camera, mecanum
from ugot_simulator.arena import Arena, Obstacle, Pose, Prop
from ugot_simulator.simulation import (
    ARM_UPRIGHT,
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


# The engineering vehicle's arm.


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


def test_reset_stands_the_arm_up_again():
    simulation, clock = simulation_in(empty_arena())
    simulation.turn_joints_to({0: 90}, 2)
    clock.now_s += 1
    simulation.reset()
    clock.now_s += 2

    assert simulation.snapshot().arm_deg == ARM_UPRIGHT


# Its clamp (ADR-0034). `REACHING` puts the jaws straight ahead, near the
# floor and past the robot's outline.

REACHING = (0, -10, -70)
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
        # 8 cm of bracket, then 7 + 12.15 of arm, from a column 2.5 ahead.
        ((0, 90, 0), 0, 10.5, 34.15),
        ((0, 0, 0), 0, 29.65, 15),
        ((90, 0, 0), -27.15, 2.5, 15),
        ((-90, 0, 0), 27.15, 2.5, 15),
        ((0, 0, -90), 0, 17.5, 2.85),
        ((0, 0, 90), 0, 17.5, 27.15),
    ],
)
def test_jaws_are_where_the_joints_put_them(arm_deg, right_cm, ahead_cm, height_cm):
    assert mecanum.ARM.jaws_cm(arm_deg) == pytest.approx(
        (right_cm, ahead_cm, height_cm)
    )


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


@pytest.mark.parametrize("shape, size_cm", [("ball", 4), ("cube", 5), ("cube", 8)])
def test_clamp_closing_around_a_prop_holds_it_by_its_sides(shape, size_cm):
    prop = prop_at_jaws(shape, size_cm=size_cm)
    simulation, clock = reaching_in(with_props(prop))
    assert simulation.snapshot().held_prop is None
    close_clamp(simulation, clock)

    snapshot = simulation.snapshot()
    assert (snapshot.held_prop, snapshot.clamp_cm) == (0, size_cm)
    # Off the floor, where nothing sees it or is blocked by it.
    assert simulation.arena_now.props == ()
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

    half_open, clock = reaching_in(with_props(prop_at_jaws(size_cm=5)))
    close_clamp(half_open, clock)
    half_open.reset()
    half_open.turn_joints_to(dict(enumerate(REACHING)), 1)
    clock.now_s += 1
    half_open.move_clamp(close=False)
    clock.now_s += mecanum.ARM.clamp_s / 2
    close_clamp(half_open, clock)
    assert half_open.snapshot().held_prop is None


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
    [prop] = simulation.arena_now.props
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
    for move in (
        lambda simulation: simulation.turn_joints_to({1: 110, 2: 90}, 1),
        lambda simulation: simulation.drive(mecanum.motion(0, 12, 0)),
    ):
        simulation, clock = reaching_in(arena)
        close_clamp(simulation, clock)
        move(simulation)
        clock.now_s += 1
        simulation.stop()
        simulation.move_clamp(close=False)

        assert simulation.snapshot().held_prop is None
        [prop] = simulation.arena_now.props
        without = replace(simulation.arena_now, props=())
        assert without.has_room_for(prop)
        # The robot can still drive away.
        before = simulation.snapshot().pose
        simulation.drive(mecanum.motion(0, -10, 0))
        clock.now_s += 1
        assert simulation.snapshot().pose.y_cm == pytest.approx(before.y_cm - 10)


def test_reset_puts_props_back_and_empties_the_clamp():
    prop = prop_at_jaws()
    simulation, clock = reaching_in(with_props(prop))
    close_clamp(simulation, clock)
    simulation.reset()

    snapshot = simulation.snapshot()
    assert (snapshot.held_prop, snapshot.moved_props) == (None, ())
    assert snapshot.clamp_cm == 0
    assert simulation.arena_now.props == (prop,)


def test_changing_the_model_lets_go():
    simulation, clock = reaching_in(with_props(prop_at_jaws()))
    simulation.use_model("engineer")
    close_clamp(simulation, clock)
    assert simulation.snapshot().held_prop == 0
    simulation.use_model("mecanum")
    assert simulation.snapshot().held_prop is None
    assert len(simulation.arena_now.props) == 1


@pytest.mark.parametrize("takes_a_clock", [Simulation, mecanum.simulation, camera.Pace])
def test_clock_is_precise_on_every_system(takes_a_clock):
    # Not `time.monotonic`, as `camera.Pace` says: other tests catch that
    # on one system alone.
    clock = inspect.signature(takes_a_clock).parameters["clock"]
    assert clock.default is time.perf_counter
