"""What the arm's solid parts overlap, with no simulation."""

import math
import random
from dataclasses import replace

import pytest

from ugot_simulator import mecanum
from ugot_simulator.arena import Arena, Card, Obstacle, Pose, Prop, Tag
from ugot_simulator.arm_contact import (
    ArmSolid,
    Thing,
    _Ball,
    _box,
    _depth_cm,
    things_in,
)
from ugot_simulator.simulation import Arm

SOLID = ArmSolid(mecanum.ARM, mecanum.ARM_PARTS)
CENTRE = Pose(100, 100, 0)
ARENA = Arena(width_cm=200, depth_cm=200, wall_height_cm=15, obstacles=(), start=CENTRE)
OPEN_CM = mecanum.ARM.clamp_open_cm
LEVEL = Arm(0, 0, 0)
LOW = Arm(0, -35, -35)


def touched(
    arena: Arena,
    pose: Pose = CENTRE,
    arm_deg: Arm = LEVEL,
    clamp_cm: float = 0,
    held: Prop | None = None,
) -> set[str]:
    depths = SOLID.depths_cm(pose, arm_deg, clamp_cm, clamp_cm, held, things_in(arena))
    return {thing.kind for thing in depths}


def test_names_what_the_arm_is_in():
    # The arm, level, is 17 cm up and reaches 28 cm ahead.
    tall, thin = Obstacle(100, 130, 10, 10, 30), Obstacle(100, 125, 30, 2, 30)
    assert touched(ARENA) == set()
    assert touched(replace(ARENA, obstacles=(tall,))) == {"box"}
    assert touched(replace(ARENA, obstacles=(thin,))) == {"wall"}
    card = Card(100, 125, 180, Tag(0, 20))
    assert touched(replace(ARENA, cards=(card,))) == {"card"}
    for shape in ("ball", "cube"):
        prop = Prop(shape, "red", 100, 100 + mecanum.ARM.jaws_cm(LOW)[1], 5)
        assert touched(replace(ARENA, props=(prop,)), arm_deg=LOW) == {shape}


def test_passes_over_what_is_lower():
    near_wall = replace(CENTRE, y_cm=180)
    assert touched(ARENA, near_wall) == set()
    assert touched(replace(ARENA, wall_height_cm=20), near_wall) == {"wall"}
    # What it holds hangs lower than it.
    held = Prop("cube", "red", 0, 0, 5)
    assert touched(ARENA, near_wall, held=held) == {"wall"}


def test_open_clamp_is_clear_only_of_a_prop_lined_up_to_be_taken():
    def clamp_touches(right_cm: float, size_cm: float, clamp_cm: float) -> bool:
        ahead_cm = mecanum.ARM.jaws_cm(LOW)[1]
        prop = Prop("cube", "red", 100 + right_cm, 100 + ahead_cm, size_cm)
        return bool(
            touched(replace(ARENA, props=(prop,)), arm_deg=LOW, clamp_cm=clamp_cm)
        )

    assert not clamp_touches(0, 5, OPEN_CM)
    # As far aside as `Prop.distance_if_inside_cm` has the jaws in it.
    assert not clamp_touches(2.4, 5, OPEN_CM)
    assert clamp_touches(2.6, 5, OPEN_CM)
    assert clamp_touches(0, 5, 4)
    assert clamp_touches(0, 8, OPEN_CM)


def test_closes_on_requires_the_prop_lined_up_and_within_the_fingers():
    ahead_cm = mecanum.ARM.jaws_cm(LOW)[1]
    at_tips = Prop("cube", "red", 100, 100 + ahead_cm + 3, 5)
    assert SOLID.closes_on(CENTRE, LOW, 4, at_tips)
    # Beside the clamp, touching a finger's outside: not lined up.
    beside = Prop("cube", "red", 104, 100 + ahead_cm + 3, 5)
    assert not SOLID.closes_on(CENTRE, LOW, 4, beside)
    # Past the fingertips or under a raised arm.
    far = Prop("cube", "red", 100, 100 + ahead_cm + 10, 5)
    assert not SOLID.closes_on(CENTRE, LOW, 4, far)
    assert not SOLID.closes_on(CENTRE, LEVEL, 4, at_tips)


def test_depth_grows_deeper_inside_a_box_and_measures_edge_contact():
    # A thin bar whose edges meet a box edge-to-edge on a cross-product
    # axis (`a0 × z`, length √(2/3) != 1), with both side normals tilted
    # 45° from that axis so the cross-product axis is the shortest one.
    s = math.sqrt(0.5)
    a0 = (1 / math.sqrt(3), 1 / math.sqrt(3), 1 / math.sqrt(3))
    u = (s, -s, 0.0)
    v = (1 / math.sqrt(6), 1 / math.sqrt(6), -2 / math.sqrt(6))
    a1 = tuple((p + q) * s for p, q in zip(u, v, strict=True))
    a2 = tuple((-p + q) * s for p, q in zip(u, v, strict=True))
    bar = _box((1.0, -1.0, 0.0), (a0, a1, a2), (2.0, 0.2, 0.2))
    block = Thing("box", (0, 0, 0), (1, 1, 1))
    assert _depth_cm(bar, block) == pytest.approx(0.4 * s)
    # A ball's depth keeps growing as its centre moves deeper inside a box.
    outer = _Ball((0, 0, 1.2), 1.0, (1.0, 1.0, 1.0))
    inside_near = _Ball((0, 0, 0.8), 1.0, (1.0, 1.0, 1.0))
    inside_deep = _Ball((0, 0, 0.3), 1.0, (1.0, 1.0, 1.0))
    assert _depth_cm(outer, block) == pytest.approx(0.8)
    assert _depth_cm(inside_near, block) == pytest.approx(1.2)
    assert _depth_cm(inside_deep, block) == pytest.approx(1.7)


def test_depth_of_boxes_and_balls_agrees_with_the_points_inside_them():
    """By points spread over each, for boxes and balls turned every way."""
    chance = random.Random(1)
    clear = deep = 0
    for _ in range(400):
        axes = _turned_axes(chance)
        half = tuple(chance.uniform(0.3, 4) for _ in range(3))
        middle = tuple(chance.uniform(-5, 5) for _ in range(3))
        if chance.random() < 0.3:
            solid = _Ball(middle, half[0], (half[0],) * 3)
        else:
            solid = _box(middle, axes, half)
        kind = chance.choice(["box", "ball"])
        size = tuple(chance.uniform(0.3, 4) for _ in range(3))
        thing = Thing(kind, (0, 0, 0), (size[0],) * 3 if kind == "ball" else size)

        depth_cm = _depth_cm(solid, thing)
        shares = [i / 6 - 1 for i in range(13)]
        points = [
            tuple(
                at + sum(share * size * axis[i] for share, size, axis in sides)
                for i, at in enumerate(middle)
            )
            for a in shares
            for b in shares
            for c in shares
            if not isinstance(solid, _Ball) or math.hypot(a, b, c) <= 1
            for sides in [
                tuple(
                    zip(
                        (a, b, c),
                        (half[0],) * 3 if isinstance(solid, _Ball) else half,
                        axes,
                        strict=True,
                    )
                )
            ]
        ]
        inside = any(
            math.hypot(*point) < thing.half[0]
            if kind == "ball"
            else all(abs(p) < s for p, s in zip(point, thing.half, strict=True))
            for point in points
        )
        if inside:
            assert depth_cm > 0
        # The points are at most this far apart.
        elif depth_cm > 1:
            pytest.fail(f"{solid} is clear of {thing}, not {depth_cm} cm deep")
        clear += depth_cm <= 0
        deep += depth_cm > 1
    # Enough of each for the above to have said something.
    assert min(clear, deep) > 50


def _turned_axes(chance: random.Random) -> tuple:
    """Returns three unit vectors square to each other, turned at random."""
    a, b, c = (chance.uniform(0, 2 * math.pi) for _ in range(3))
    first = (math.cos(a) * math.cos(b), math.sin(a) * math.cos(b), math.sin(b))
    level = (-math.sin(a), math.cos(a), 0.0)
    up = (-math.cos(a) * math.sin(b), -math.sin(a) * math.sin(b), math.cos(b))
    second = tuple(
        math.cos(c) * p + math.sin(c) * q for p, q in zip(level, up, strict=True)
    )
    third = tuple(
        -math.sin(c) * p + math.cos(c) * q for p, q in zip(level, up, strict=True)
    )
    return first, second, third
