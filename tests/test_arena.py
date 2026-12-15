"""The arena's geometry: what blocks a robot's outline, how far it is
to a wall, obstacle, prop or card straight ahead, and where tracks meet.
"""

import itertools
import math

import pytest

from ugot_simulator import mecanum
from ugot_simulator.arena import (
    Arena,
    Card,
    Junction,
    Obstacle,
    Pose,
    Prop,
    Track,
    default_arena,
)

# Above the floor, below the walls and the boxes.
HEIGHT_CM = 7.5

# Half the mecanum's length and width.
HALF_LENGTH_CM = mecanum.OUTLINE_CM[0] / 2
HALF_WIDTH_CM = mecanum.OUTLINE_CM[1] / 2


def arena(
    *obstacles: Obstacle, wall_height_cm: float = 15, props: tuple[Prop, ...] = ()
) -> Arena:
    return Arena(
        width_cm=200,
        depth_cm=200,
        wall_height_cm=wall_height_cm,
        obstacles=obstacles,
        start=Pose(100, 100, 0),
        props=props,
    )


def box(x_cm: float, y_cm: float, height_cm: float = 30) -> Obstacle:
    return Obstacle(x_cm, y_cm, 20, 20, height_cm)


@pytest.mark.parametrize(
    ("heading_deg", "expected_cm"), [(0, 100), (90, 100), (180, 100), (-90, 100)]
)
def test_distance_to_the_wall_ahead(heading_deg, expected_cm):
    pose = Pose(100, 100, heading_deg)
    assert arena().distance_ahead_cm(pose, HEIGHT_CM) == pytest.approx(expected_cm)


def test_wall_at_an_angle_is_measured_along_the_line_ahead():
    # 50 cm from the far wall, turned 60° left of square-on.
    pose = Pose(150, 150, 60)
    distance = arena().distance_ahead_cm(pose, HEIGHT_CM)
    assert distance == pytest.approx(50 / math.cos(math.radians(60)))


def test_obstacle_ahead_is_nearer_than_the_wall():
    pose = Pose(100, 100, 0)
    assert arena(box(100, 150)).distance_ahead_cm(pose, HEIGHT_CM) == pytest.approx(40)


@pytest.mark.parametrize(
    "obstacle",
    [box(115, 150), box(100, 50), box(100, 150, height_cm=HEIGHT_CM - 1)],
    ids=["beside the line", "behind", "lower than the point"],
)
def test_obstacle_off_the_line_or_too_low_is_not_seen(obstacle):
    pose = Pose(100, 100, 0)
    assert arena(obstacle).distance_ahead_cm(pose, HEIGHT_CM) == pytest.approx(100)


def test_nothing_as_high_as_the_point_is_infinitely_far():
    pose = Pose(100, 100, 0)
    distance = arena(wall_height_cm=HEIGHT_CM - 1).distance_ahead_cm(pose, HEIGHT_CM)
    assert distance == math.inf


def test_from_inside_an_obstacle_is_0():
    pose = Pose(100, 100, 30)
    assert arena(box(100, 100)).distance_ahead_cm(pose, HEIGHT_CM) == 0


def test_turned_robot_is_blocked_by_its_corner():
    # Turned 45°, the robot's front left corner reaches past the box's
    # near side, which its front edge doesn't reach unturned.
    corner_reach_cm = (HALF_LENGTH_CM + HALF_WIDTH_CM) * math.sqrt(0.5)
    near_side_cm = 100 + (HALF_LENGTH_CM + corner_reach_cm) / 2
    with_box = arena(Obstacle(100, near_side_cm + 5, 40, 10, 30))
    assert not with_box.blocks(Pose(100, 100, 0), *mecanum.OUTLINE_CM)
    assert with_box.blocks(Pose(100, 100, 45), *mecanum.OUTLINE_CM)


@pytest.mark.parametrize(
    ("off_line_cm", "expected_cm"),
    [(0, 50 - math.sqrt(3)), (1.5, 50 - math.sqrt(0.75)), (1.8, 100)],
    ids=["through its centre", "off its centre", "past it, inside its footprint"],
)
def test_ball_is_met_where_the_ray_meets_it(off_line_cm, expected_cm):
    # A 4 cm ball, 50 cm ahead, met 3 cm above the floor, where it's a
    # circle of radius √3 cm, not its 4 cm footprint.
    ball = Prop("ball", "red", 100 + off_line_cm, 150, 4)
    distance = arena(props=(ball,)).distance_ahead_cm(Pose(100, 100, 0), 3)
    assert distance == pytest.approx(expected_cm)


def test_prop_blocks_the_robot():
    in_front = 100 + HALF_LENGTH_CM + 2
    with_cube = arena(props=(Prop("cube", "blue", 100, in_front + 2.5, 5),))
    with_ball = arena(props=(Prop("ball", "red", 100, in_front + 2, 4),))
    assert not with_cube.blocks(Pose(100, 100, 0), *mecanum.OUTLINE_CM)
    assert with_cube.blocks(Pose(100, 103, 0), *mecanum.OUTLINE_CM)
    assert with_ball.blocks(Pose(100, 103, 0), *mecanum.OUTLINE_CM)


@pytest.mark.parametrize(
    ("shape", "colour"), [("ball", "pink"), ("cone", "red")], ids=["colour", "shape"]
)
def test_prop_of_a_colour_or_shape_not_recognised_is_refused(shape, colour):
    with pytest.raises(ValueError):
        Prop(shape, colour, 100, 150, 4)


@pytest.mark.parametrize(
    ("facing_deg", "tag_id"), [(45, 0), (0, 10), (0, -1)], ids=["facing", "ID", "-1"]
)
def test_card_not_along_a_wall_or_with_a_tag_not_known_is_refused(facing_deg, tag_id):
    with pytest.raises(ValueError):
        Card(100, 150, facing_deg, tag_id, 5)


@pytest.mark.parametrize("facing_deg", [0, 90, 180, 270])
def test_card_blocks_the_robot_and_the_distance_sensor_sees_it(facing_deg):
    # A 6.25 cm card, its face 50 cm ahead of a robot's centre.
    card = Card(100, 150, facing_deg, 0, 5)
    with_card = Arena(200, 200, 15, (), Pose(100, 100, 0), cards=(card,))
    half_thick = card.footprint().depth_cm / 2
    assert with_card.distance_ahead_cm(Pose(100, 100, 0), 3) == pytest.approx(
        50 - half_thick
    )
    assert not with_card.blocks(Pose(100, 100, 0), *mecanum.OUTLINE_CM)
    assert with_card.blocks(Pose(100, 150 - HALF_LENGTH_CM, 0), *mecanum.OUTLINE_CM)


def test_junctions_are_where_three_or_more_pieces_of_track_meet():
    tracks = (
        # A loop, closed at its first point, with corners, and points on
        # its bottom and top sides for the tracks below to meet it at.
        Track(((20, 20), (40, 20), (60, 20), (60, 60), (40, 60), (20, 60), (20, 20))),
        # Across the loop's bottom side, at a point both share: a crossroad.
        Track(((40, 0), (40, 20), (40, 40))),
        # Ending on the loop's top side: a T.
        Track(((40, 60), (40, 80))),
    )
    with_tracks = Arena(200, 200, 15, (), Pose(100, 100, 0), tracks=tracks)
    assert with_tracks.junctions() == [Junction(40, 20, 4), Junction(40, 60, 3)]


def test_default_arenas_boxes_props_and_cards_are_clear_of_its_tracks():
    # A robot centred on each track, facing along it, every centimetre.
    arena = default_arena()
    for track in arena.tracks:
        for (x0, y0), (x1, y1) in itertools.pairwise(track.points):
            length = math.hypot(x1 - x0, y1 - y0)
            heading = math.degrees(math.atan2(x0 - x1, y1 - y0))
            for step in range(math.ceil(length) + 1):
                f = min(step / length, 1)
                pose = Pose(x0 + f * (x1 - x0), y0 + f * (y1 - y0), heading)
                assert not arena.blocks(pose, *mecanum.OUTLINE_CM), pose
