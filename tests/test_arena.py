"""The arena's geometry: what blocks a robot's outline, how far it is
to a wall, obstacle, prop or card straight ahead or in a sensor's beam,
where tracks meet, curves of track, and what in an arena can't be
simulated.
"""

import itertools
import math
from dataclasses import replace

import pytest

from ugot_simulator import mecanum
from ugot_simulator.arena import (
    CARD_THICKNESS_CM,
    Arena,
    Beam,
    Card,
    Junction,
    Obstacle,
    Pose,
    Prop,
    Star,
    Tag,
    Track,
    arc_points,
)
from ugot_simulator.arena_file import default_arena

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
    ("heading_deg", "expected_cm"), [(0, 220), (90, 60), (180, 80), (-90, 140)]
)
def test_distance_to_the_wall_ahead(heading_deg, expected_cm):
    pose = Pose(60, 80, heading_deg)
    rectangular = Arena(200, 300, 15, (), pose)
    assert rectangular.distance_ahead_cm(pose, HEIGHT_CM) == pytest.approx(expected_cm)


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
    # A box inside the turned robot's axis-aligned bounds, but clear of
    # its turned side.
    beside_corner = arena(Obstacle(117, 117, 10, 10, 30))
    assert not beside_corner.blocks(Pose(100, 100, 45), *mecanum.OUTLINE_CM)


@pytest.mark.parametrize("heading_deg", [0, 90, 180, 270, -90, 450])
def test_robot_touching_walls_or_a_box_isnt_blocked(heading_deg):
    # At a quarter turn, a corner worked out from the heading's sine and
    # cosine lands a rounding error past the wall it touches.
    sideways = round(heading_deg / 90) % 2 == 1
    half_x = HALF_LENGTH_CM if sideways else HALF_WIDTH_CM
    half_y = HALF_WIDTH_CM if sideways else HALF_LENGTH_CM
    for x_cm, y_cm in itertools.product((half_x, 200 - half_x), (half_y, 200 - half_y)):
        in_corner = Pose(x_cm, y_cm, heading_deg)
        assert not arena().blocks(in_corner, *mecanum.OUTLINE_CM)
    touching = arena(Obstacle(100 + half_x + 10, 100, 20, 20, 30))
    assert not touching.blocks(Pose(100, 100, heading_deg), *mecanum.OUTLINE_CM)
    assert touching.blocks(Pose(100.01, 100, heading_deg), *mecanum.OUTLINE_CM)
    assert arena().blocks(Pose(half_x - 0.01, 100, heading_deg), *mecanum.OUTLINE_CM)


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


def test_ball_behind_the_point_isnt_met():
    # On the line ahead, 40 cm back along it.
    ball = Prop("ball", "red", 100, 60, 4)
    distance = arena(props=(ball,)).distance_ahead_cm(Pose(100, 100, 0), 3)
    assert distance == pytest.approx(100)


# What `distance_in_beam`'s tests see with, other than the mecanum's.
BEAM = Beam(half_deg=5, ratio=1.25, clear_half_deg=10, clear_ratio=2)


def board(edge_deg: float, near_cm: float) -> Obstacle:
    """Returns a box in front of `Pose(100, 100, 0)`, too thin for its far
    side to matter, `near_cm` ahead and its nearest edge `edge_deg` right
    of the line, or left when negative.
    """
    edge_cm = near_cm * math.tan(math.radians(edge_deg))
    middle_cm = edge_cm + math.copysign(5, edge_deg)
    return Obstacle(100 + middle_cm, 100 + near_cm, 10, 1e-6, 5)


def read(with_things: Arena, heading_deg: float = 0) -> tuple[float, float]:
    return with_things.distance_in_beam(Pose(100, 100, heading_deg), 3, BEAM)


@pytest.mark.parametrize("side", [-1, 1])
@pytest.mark.parametrize(
    ("edge_deg", "near_cm", "seen_by_deg"),
    [
        (4.9, 60, 5),
        (5.1, 60, None),
        (4.9, 79, 5),
        (4.9, 81, None),
        (9.9, 40, 10),
        (10.1, 40, None),
    ],
    ids=[
        "beam",
        "past the beam",
        "far enough in front",
        "too near what's behind",
        "clear beam",
        "past the clear beam",
    ],
)
def test_box_beside_the_line_is_read_within_the_beam(
    edge_deg, near_cm, seen_by_deg, side
):
    # The far wall, 100 cm ahead, is less than twice as far as 60 cm and
    # more than twice as far as 40.
    reading = read(arena(board(side * edge_deg, near_cm)))
    if seen_by_deg is None:
        assert reading == pytest.approx((100, BEAM.half_deg))
    else:
        edge_cm = near_cm / math.cos(math.radians(edge_deg))
        assert reading == pytest.approx((edge_cm, seen_by_deg))


def test_ball_beside_the_line_is_read_to_its_nearest_part_in_the_beam():
    # Met 3 cm above the floor, a 4 cm ball is a circle of radius √3 cm.
    # Its middle is off the beam, so the beam's side meets it.
    ball = Prop("ball", "red", 106, 160, 4)
    distance, half_deg = read(arena(props=(ball,)))
    middle_cm = math.hypot(6, 60)
    off_side_cm = middle_cm * math.sin(math.atan2(6, 60) - math.radians(5))
    along_side_cm = math.sqrt(middle_cm**2 - off_side_cm**2)
    assert distance == pytest.approx(along_side_cm - math.sqrt(3 - off_side_cm**2))
    assert half_deg == BEAM.half_deg


def test_walls_and_a_box_the_line_meets_are_read_along_the_line():
    # At a grazing angle, their nearer parts in the beam are more than
    # `BEAM.ratio` times nearer than what the line meets.
    pose = Pose(150, 150, 60)
    assert arena().distance_in_beam(pose, 3, BEAM).distance_cm == pytest.approx(100)
    big = arena(Obstacle(20, 100, 40, 200, 30))
    grazing = Pose(55, 20, 15)
    assert big.distance_in_beam(grazing, 3, BEAM).distance_cm == pytest.approx(
        15 / math.sin(math.radians(15))
    )


@pytest.mark.parametrize("past_cm", [-4, -1, 0.5, 2, 4])
@pytest.mark.parametrize(
    "things",
    [
        {"obstacles": (Obstacle(60, 151, 80, 2, 30), Obstacle(140, 151, 80, 2, 30))},
        {
            "obstacles": (Obstacle(100, 151, 160, 2, 30),),
            "cards": (Card(93.75, 149.85, 180, Tag(0, 10)),),
        },
        {"obstacles": (Obstacle(60, 151, 80, 2, 30), Obstacle(101, 110, 2, 80, 30))},
    ],
    ids=["two pieces", "card on a wall", "corner"],
)
def test_wall_at_an_angle_reads_along_the_line_past_a_join_card_or_corner(
    things, past_cm
):
    # The line, at 45°, would meet the wall `past_cm` past the join, the
    # card's edge or the corner, all at (100, 150), 60 cm on.
    pose = Pose(0, 0, -45)
    x, y = pose.forward()
    pose = Pose(100 + past_cm - 60 * x, 150 - 60 * y, -45)
    with_things = replace(arena(), **things)
    assert with_things.distance_in_beam(pose, 3, BEAM) == (
        with_things.distance_ahead_cm(pose, 3),
        BEAM.half_deg,
    )


def test_gap_shows_what_is_behind_only_when_the_beam_fits_through():
    def gap(width_cm: float) -> Arena:
        return arena(
            *(
                Obstacle(100 + side * (width_cm / 2 + 10), 160, 20, 1e-6, 30)
                for side in (-1, 1)
            )
        )

    # At the boxes, 60 cm ahead, the beam is 10.5 cm wide.
    assert read(gap(11)).distance_cm == pytest.approx(100)
    assert read(gap(10)).distance_cm == pytest.approx(math.hypot(60, 5))


def test_nearer_thing_beside_the_line_hides_the_one_the_line_meets():
    ahead = Obstacle(100, 180, 20, 20, 30)
    reading = read(arena(ahead, board(4, 50)))
    assert reading.distance_cm == pytest.approx(50 / math.cos(math.radians(4)))
    # Farther than what the line meets, it isn't seen.
    assert read(arena(ahead, board(4, 95))).distance_cm == pytest.approx(70)


def test_things_lower_than_the_sensor_arent_in_its_beam():
    low = Obstacle(106, 150, 6, 6, 2.9)
    assert read(arena(low)).distance_cm == pytest.approx(100)


def test_box_beside_the_line_is_read_with_walls_lower_than_the_sensor():
    # With walls lower than the sensor, nothing meets the line ahead, so
    # the clear beam reaches all the way out.
    assert read(arena(board(4.9, 60), wall_height_cm=2)) == pytest.approx(
        (60 / math.cos(math.radians(4.9)), BEAM.half_deg)
    )
    assert read(arena(board(9.9, 60), wall_height_cm=2)) == pytest.approx(
        (60 / math.cos(math.radians(9.9)), BEAM.clear_half_deg)
    )
    assert read(arena(board(10.1, 60), wall_height_cm=2)) == (math.inf, BEAM.half_deg)


def test_prop_blocks_the_robot():
    in_front = 100 + HALF_LENGTH_CM + 2
    with_cube = arena(props=(Prop("cube", "blue", 100, in_front + 2.5, 5),))
    with_ball = arena(props=(Prop("ball", "red", 100, in_front + 2, 4),))
    assert not with_cube.blocks(Pose(100, 100, 0), *mecanum.OUTLINE_CM)
    assert with_cube.blocks(Pose(100, 103, 0), *mecanum.OUTLINE_CM)
    assert with_ball.blocks(Pose(100, 103, 0), *mecanum.OUTLINE_CM)


@pytest.mark.parametrize(
    ("facing_deg", "tag_id"), [(45, 0), (0, 10), (0, -1)], ids=["facing", "ID", "-1"]
)
def test_card_not_along_a_wall_or_with_a_tag_not_known_is_refused(facing_deg, tag_id):
    with pytest.raises(ValueError):
        Card(100, 150, facing_deg, Tag(tag_id, 5))


@pytest.mark.parametrize("facing_deg", [0, 90, 180, 270])
def test_card_blocks_the_robot_and_the_distance_sensor_sees_it(facing_deg):
    # A card for a 5 cm tag, its middle 50 cm ahead of a robot's centre.
    card = Card(100, 150, facing_deg, Tag(0, 5))
    with_card = Arena(200, 200, 15, (), Pose(100, 100, 0), cards=(card,))
    half_thick = CARD_THICKNESS_CM / 2 if facing_deg in (0, 180) else 6.25 / 2
    assert with_card.distance_ahead_cm(Pose(100, 100, 0), 3) == pytest.approx(
        50 - half_thick
    )
    touch_y = 150 - half_thick - HALF_LENGTH_CM
    assert not with_card.blocks(Pose(100, touch_y - 0.1, 0), *mecanum.OUTLINE_CM)
    assert with_card.blocks(Pose(100, touch_y + 0.1, 0), *mecanum.OUTLINE_CM)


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


def test_default_arena_has_no_problems():
    assert default_arena().problems() == []


# What `Arena.problems` says after where tracks meet partway: one track
# and another, or a track and itself.
MEET_PARTWAY = (
    "partway along a straight piece; tracks meet only at a point both list, "
    "where line following sees a junction"
)
MEET_ITSELF_PARTWAY = (
    "partway along a straight piece; a track meets itself only at a point it "
    "lists twice, where line following sees a junction"
)


def test_star_may_lie_on_a_track_and_touch_a_wall_a_box_and_a_star():
    # The third is off the box's corner, by less than half its size along x
    # and along y, but it's round.
    stars = (Star(63, 50, 6), Star(69, 50, 6), Star(62.5, 62.5, 6), Star(3, 50, 6))
    arena = with_things(
        obstacles=(box(50, 50),), stars=stars, tracks=(Track(((63, 20), (63, 90))),)
    )
    assert arena.problems() == []


def with_things(**things) -> Arena:
    """Returns a 200 by 200 cm arena with `things`, as `Arena` takes
    them by name.
    """
    return Arena(200, 200, 15, things.pop("obstacles", ()), Pose(100, 100, 0), **things)


@pytest.mark.parametrize(
    ("arena", "problem"),
    [
        (
            Arena(0, 200, 15, (), Pose(100, 100, 0)),
            "the arena's width_cm is 0; it must be above 0",
        ),
        (
            Arena(1001, 200, 15, (), Pose(100, 100, 0)),
            "the arena's width_cm is 1001; it can be at most 1000",
        ),
        # Higher than `camera.draw` can place a point: the walls, and a box.
        (
            Arena(200, 200, 1e300, (), Pose(100, 100, 0)),
            "the arena's wall_height_cm is 1e+300; it can be at most 1000",
        ),
        (
            with_things(obstacles=(box(50, 50, height_cm=1000.5),)),
            "Box 1's height_cm is 1000.5; it can be at most 1000",
        ),
        (
            with_things(props=(Prop("ball", "red", 50, 50, 4),) * 256),
            "the arena has 256 props; it can have at most 255",
        ),
        (
            with_things(obstacles=(Obstacle(50, 50, 20, 0, 10),)),
            "Box 1's sizes must be above 0",
        ),
        # Reaching 1 cm past the right wall.
        (
            with_things(obstacles=(box(191, 50),)),
            "Box 1 isn't inside the walls",
        ),
        # As thick along y as the editor draws a wall.
        (
            with_things(obstacles=(box(50, 50), Obstacle(50, 199.5, 60, 2, 15))),
            "Wall 2 isn't inside the walls",
        ),
        (
            with_things(props=(Prop("ball", "red", 50, 199, 4),)),
            "Prop 1 isn't inside the walls",
        ),
        (
            with_things(obstacles=(box(50, 50),), cards=(Card(55, 55, 0, Tag(0, 5)),)),
            "Box 1 overlaps Card 1",
        ),
        (
            with_things(stars=(Star(50, 50, 6),) * 256),
            "the arena has 256 stars; it can have at most 255",
        ),
        (
            with_things(stars=(Star(50, 50, 0),)),
            "Star 1's size_cm must be above 0",
        ),
        (
            with_things(stars=(Star(50, 50, 20.5),)),
            (
                "Star 1's size_cm is 20.5; it can be at most 20, as the robot has "
                "to cover it"
            ),
        ),
        (
            with_things(stars=(Star(50, 198, 6),)),
            "Star 1 isn't inside the walls",
        ),
        (
            with_things(obstacles=(box(50, 50),), stars=(Star(62, 50, 6),)),
            "Star 1 overlaps Box 1",
        ),
        (
            with_things(stars=(Star(50, 50, 6), Star(54, 54, 6))),
            "Star 1 overlaps Star 2",
        ),
        (
            with_things(tracks=(Track(((10, 10), (10, 10), (20, 10))),)),
            "Track 1 has the point (10, 10) twice in a row",
        ),
        (
            with_things(tracks=(Track(((10, 10), (10, 201))),)),
            "Track 1's point (10, 201) isn't inside the walls",
        ),
        # A point listed again, as where a loop closes, gives one problem.
        (
            with_things(tracks=(Track(((210, 50), (150, 50), (150, 90), (210, 50))),)),
            "Track 1's point (210, 50) isn't inside the walls",
        ),
        (
            with_things(
                tracks=(Track(((10, 50), (90, 50))), Track(((50, 10), (50, 90))))
            ),
            f"Track 1 meets Track 2 at (50, 50), {MEET_PARTWAY}",
        ),
        # Ending partway along the other, as a T without a shared point.
        (
            with_things(
                tracks=(Track(((10, 50), (90, 50))), Track(((50, 50), (50, 90))))
            ),
            f"Track 1 meets Track 2 at (50, 50), {MEET_PARTWAY}",
        ),
        # The same on a slanted piece, at a point that floats put a
        # rounding error off its line.
        (
            with_things(
                tracks=(
                    Track(((10.1, 10.3), (40.7, 71.5))),
                    Track(((20.3, 30.7), (90, 30.7))),
                )
            ),
            f"Track 1 meets Track 2 at (20.3, 30.7), {MEET_PARTWAY}",
        ),
        # Running along the other from a point both list, likewise.
        (
            with_things(
                tracks=(
                    Track(((10.1, 10.3), (40.7, 71.5))),
                    Track(((10.1, 10.3), (20.3, 30.7))),
                )
            ),
            f"Track 1 meets Track 2 at (20.3, 30.7), {MEET_PARTWAY}",
        ),
        # Doubling back along itself.
        (
            with_things(tracks=(Track(((10, 50), (90, 50), (60, 50))),)),
            f"Track 1 meets itself at (60, 50), {MEET_ITSELF_PARTWAY}",
        ),
        (
            with_things(
                tracks=(Track(((10, 50), (90, 50))), Track(((10, 50), (90, 50))))
            ),
            f"Track 1 meets Track 2 at (50, 50), {MEET_PARTWAY}",
        ),
        (
            with_things(
                tracks=tuple(
                    Track(((50, 50), end))
                    for end in ((90, 50), (50, 90), (10, 50), (50, 10), (90, 90))
                )
            ),
            "5 pieces of track meet at (50, 50); a junction has 3 or 4",
        ),
    ],
)
def test_problem_is_found(arena, problem):
    assert [found.message for found in arena.problems()] == [problem]


@pytest.mark.parametrize(
    ("tracks", "expected"),
    [
        # Crossing at the point where two pieces of the other end.
        (
            (((20, 50), (50, 50), (80, 50)), ((50, 20), (50, 80))),
            [("Track 2", (50, 50))],
        ),
        # The same where working the point out from each of the two gives
        # points a rounding error apart, with either track first.
        (
            (
                ((7.07, 163.9), (12.57, 146.9)),
                ((152.5, 109.13), (8.17, 160.5), (52.66, 23)),
            ),
            [("Track 2", (8.17, 160.5))],
        ),
        (
            (
                ((152.5, 109.13), (8.17, 160.5), (52.66, 23)),
                ((7.07, 163.9), (12.57, 146.9)),
            ),
            [("Track 2", (8.17, 160.5))],
        ),
        # Crossing two pieces of the other that lie along each other,
        # likewise a rounding error apart.
        (
            (
                ((22.57, 24), (133.18, 99.89), (22.57, 24)),
                ((171.53, 15.61), (27.11, 112.18)),
            ),
            [("itself", (77.875, 61.945)), ("Track 2", (89.8989, 70.1947))],
        ),
        # A track that crosses itself at a point it lists once.
        (
            (((10, 50), (90, 50), (90, 90), (60, 90), (60, 50), (60, 10)),),
            [("itself", (60, 50))],
        ),
        # Two tracks that meet at two points, one of them where two
        # pieces end.
        (
            (
                ((20, 50), (50, 50), (80, 50), (80, 90), (20, 90)),
                ((50, 20), (50, 110)),
            ),
            [("Track 2", (50, 50)), ("Track 2", (50, 90))],
        ),
    ],
)
def test_each_meeting_of_tracks_is_listed_once(tracks, expected):
    problems = with_things(tracks=tuple(map(Track, tracks))).problems()
    assert len(problems) == len(expected)
    for problem, (other, at) in zip(problems, expected, strict=True):
        assert problem.message.startswith(f"Track 1 meets {other} at ")
        assert problem.at == pytest.approx(at, abs=1e-4)


@pytest.mark.parametrize(
    ("arena", "things", "at"),
    [
        (Arena(0, 200, 15, (), Pose(100, 100, 0)), (), None),
        (
            with_things(obstacles=(box(50, 50),), cards=(Card(55, 55, 0, Tag(0, 5)),)),
            (("obstacles", 0), ("cards", 0)),
            None,
        ),
        (
            with_things(props=(Prop("ball", "red", 50, 199, 4),)),
            (("props", 0),),
            None,
        ),
        (
            with_things(tracks=(Track(((10, 10), (10, 201))),)),
            (("tracks", 0),),
            (10, 201),
        ),
        (
            with_things(
                tracks=(
                    Track(((0, 0), (1, 1))),
                    Track(((10, 50), (90, 50))),
                    Track(((50, 10), (50, 90))),
                )
            ),
            (("tracks", 1), ("tracks", 2)),
            (50, 50),
        ),
        (
            with_things(tracks=(Track(((10, 50), (90, 50), (60, 50))),)),
            (("tracks", 0),),
            (60, 50),
        ),
        (
            with_things(
                tracks=tuple(
                    Track(((50, 50), end))
                    for end in ((90, 50), (50, 90), (10, 50), (50, 10), (90, 90))
                )
            ),
            tuple(("tracks", i) for i in range(5)),
            (50, 50),
        ),
    ],
)
def test_problem_names_what_its_about_and_where(arena, things, at):
    [problem] = arena.problems()
    assert problem.things == things
    assert problem.at == at


def test_things_touching_each_other_or_the_walls_arent_problems():
    arena = with_things(
        # Against the left wall, and each other.
        obstacles=(box(10, 50), box(30, 50)),
        # A card's footprint against the top wall, as the default arena's.
        cards=(Card(100, 200 - CARD_THICKNESS_CM / 2, 180, Tag(0, 5)),),
        # Meeting at points they share: a corner, and a crossroad.
        tracks=(
            Track(((60, 100), (100, 100), (100, 140))),
            Track(((80, 80), (100, 100), (120, 120))),
        ),
    )
    assert arena.problems() == []


@pytest.mark.parametrize("turn_deg", [90, -90, 180, 45])
def test_curve_of_track_keeps_its_radius_and_ends_where_it_turns_to(turn_deg):
    centre, start = (50, 50), (50, 20)
    points = arc_points(start, centre, turn_deg)

    for x, y in points:
        assert math.hypot(x - 50, y - 50) == pytest.approx(30, abs=0.01)
    # From straight below the centre, a turn anticlockwise goes right.
    angle = math.radians(-90 + turn_deg)
    assert points[-1] == (
        pytest.approx(50 + 30 * math.cos(angle), abs=0.005),
        pytest.approx(50 + 30 * math.sin(angle), abs=0.005),
    )
    # As fine as a quarter circle of the default arena's, or finer.
    for (x0, y0), (x1, y1) in itertools.pairwise((start, *points)):
        assert math.hypot(x1 - x0, y1 - y0) <= 30 * math.radians(90 / 8) + 0.01


def test_curves_end_is_rounded_so_another_track_can_share_it():
    # Unrounded, sines and cosines leave such ends a hair off.
    *_, end = arc_points((30, 60), (60, 60), -90)
    assert end == (60, 90)
    *_, end = arc_points((50, 20), (50, 50), 180)
    assert end == (50, 80)


def test_whole_turn_ends_where_it_started():
    start = (50.123, 20.456)
    assert arc_points(start, (50, 50), 360)[-1] == start


@pytest.mark.parametrize(
    ("start", "turn_deg"), [((50, 50), 90), ((50, 20), 0), ((50, 20), 361)]
)
def test_curve_with_no_radius_or_turn_or_more_than_a_turn_is_refused(start, turn_deg):
    with pytest.raises(ValueError):
        arc_points(start, (50, 50), turn_deg)
