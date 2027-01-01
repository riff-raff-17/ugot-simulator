"""What the Engineer's arm touches (ADR-0048): `ArmSolid`, the arm and what
its clamp holds as a few boxes, or a ball, in 3D.

Directions are the arena's x and y and the height above the floor, in cm.
The arm's own are `_Frame`'s.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, NamedTuple

from ugot_simulator.arena import SAME_CM, Arena, Obstacle, Pose, Prop, obstacle_kind

if TYPE_CHECKING:
    from ugot_simulator.simulation import Arm, ArmShape

# How thick the arena's walls count as, outwards: more than the arm reaches
# past the robot, so it can't be beyond one.
_WALL_CM = 100.0

_Vector = tuple[float, float, float]

_UPRIGHT = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


class Range(NamedTuple):
    """From one place to another along a line, in cm."""

    start_cm: float
    end_cm: float


class Block(NamedTuple):
    """A box in the frame of the part of the arm it's on: to its right,
    along it from the joint that turns it, and up from its middle line,
    with the arm level.
    """

    right: Range
    along: Range
    up: Range


@dataclass(frozen=True)
class ArmParts:
    """The arm's solid parts past the robot's outline, as the view draws
    them in robot-arm.js, which names the same sizes.
    """

    # From the shoulder's axis.
    link: Block
    # From the elbow's axis: its servo, and the clamp's body.
    clamp: tuple[Block, ...]
    # The right finger from its hinge, closed, `right` being outwards; the
    # left mirrors it.
    finger: Block
    # The hinge: out from the clamp's middle, and behind where the jaws
    # meet.
    hinge_out_cm: float
    hinge_behind_cm: float
    # The right jaw, from its gripping face and its pin; the left mirrors
    # it.
    jaw: Block
    # The jaw's pin, back from its gripping face.
    pin_cm: float


@dataclass(frozen=True)
class Thing:
    """Something in the arena the arm can touch: a box along the walls, or
    the ball that fits in it.
    """

    # What to call it: "wall", "box", "card", "ball" or "cube".
    kind: str
    # Its middle, and half its size along each direction.
    middle: _Vector
    half: _Vector


def things_in(arena: Arena) -> tuple[Thing, ...]:
    """Returns the walls, obstacles, cards and props of `arena`."""
    width, depth, height = arena.width_cm, arena.depth_cm, arena.wall_height_cm
    out = _WALL_CM / 2
    walls = (
        Obstacle(-out, depth / 2, _WALL_CM, depth + 4 * out, height),
        Obstacle(width + out, depth / 2, _WALL_CM, depth + 4 * out, height),
        Obstacle(width / 2, -out, width + 4 * out, _WALL_CM, height),
        Obstacle(width / 2, depth + out, width + 4 * out, _WALL_CM, height),
    )
    return (
        *(_standing("wall", wall) for wall in walls),
        *(_standing(obstacle_kind(box), box) for box in arena.obstacles),
        *(_standing("card", card.footprint()) for card in arena.cards),
        *(_prop_thing(prop) for prop in arena.props),
    )


def _standing(kind: str, box: Obstacle) -> Thing:
    half = (box.width_cm / 2, box.depth_cm / 2, box.height_cm / 2)
    return Thing(kind, (box.x_cm, box.y_cm, half[2]), half)


def _prop_thing(prop: Prop) -> Thing:
    return _standing(prop.shape, prop.footprint())


class _Frame(NamedTuple):
    """Where part of the arm is, and which way it points: unit vectors to
    its right, along it, and up from it.
    """

    at: _Vector
    right: _Vector
    along: _Vector
    up: _Vector

    def point(self, right_cm: float, along_cm: float, up_cm: float = 0.0) -> _Vector:
        at, right, along, up = self
        return (
            at[0] + right_cm * right[0] + along_cm * along[0] + up_cm * up[0],
            at[1] + right_cm * right[1] + along_cm * along[1] + up_cm * up[1],
            at[2] + right_cm * right[2] + along_cm * along[2] + up_cm * up[2],
        )


class _Box(NamedTuple):
    middle: _Vector
    # Unit vectors along its sides, and half its size along each.
    axes: tuple[_Vector, _Vector, _Vector]
    half: _Vector
    # How far it reaches from its middle along each of the arena's
    # directions.
    reach: _Vector


class _Ball(NamedTuple):
    middle: _Vector
    radius_cm: float
    # As `_Box.reach`.
    reach: _Vector


@dataclass(frozen=True)
class ArmSolid:
    """The arm as solid parts. Knows nothing of the floor or the robot
    under it, which the arm passes through (ADR-0048).
    """

    shape: ArmShape
    parts: ArmParts

    def depths_cm(
        self,
        pose: Pose,
        arm_deg: Arm,
        clamp_cm: float,
        fits_cm: float,
        held: Prop | None,
        things: tuple[Thing, ...],
    ) -> dict[Thing, float]:
        """Returns how deep the arm, and the prop `held` in its clamp, are
        in each of `things` they overlap, for the robot at `pose`, the
        joints at `arm_deg` and the jaws `clamp_cm` apart. Touching one
        doesn't count, nor does the clamp around a prop it could take hold
        of: with it empty, one `_lined_up` and no wider than `fits_cm`.
        """
        near = self._near(pose, held, things)
        if not near:
            return {}
        link_frame, forearm = self._frames(pose, arm_deg)
        rest: list[_Box | _Ball] = [_block(link_frame, self.parts.link)]
        if held is not None:
            rest.append(self._held(forearm, held))
        all_solids = rest + self._gripper(forearm, clamp_cm)
        depths = {}
        for thing in near:
            between = (
                held is None
                and thing.kind in ("ball", "cube")
                and 2 * thing.half[0] <= fits_cm + SAME_CM
                and self._lined_up(forearm, thing)
            )
            solids = rest if between else all_solids
            depth_cm = 0.0
            for solid in solids:
                solid_depth_cm = _depth_cm(solid, thing)
                depth_cm = max(depth_cm, solid_depth_cm)
            if depth_cm > SAME_CM:
                depths[thing] = depth_cm
        return depths

    def closes_on(self, pose: Pose, arm_deg: Arm, clamp_cm: float, prop: Prop) -> bool:
        """Returns whether the clamp, with its jaws `clamp_cm` apart,
        overlaps `prop` with it lined up between them.
        """
        thing = _prop_thing(prop)
        if not self._near(pose, None, (thing,)):
            return False
        _, forearm = self._frames(pose, arm_deg)
        return self._lined_up(forearm, thing) and any(
            _depth_cm(solid, thing) > SAME_CM
            for solid in self._gripper(forearm, clamp_cm)
        )

    def boxes(self, pose: Pose, arm_deg: Arm, clamp_cm: float) -> list[_Box]:
        """Returns the arm's parts as `depths_cm` has them, holding nothing."""
        link, forearm = self._frames(pose, arm_deg)
        return [
            _block(link, self.parts.link),
            *self._gripper(forearm, clamp_cm),
        ]

    def _near(
        self, pose: Pose, held: Prop | None, things: tuple[Thing, ...]
    ) -> list[Thing]:
        """Returns those of `things` the arm could reach by turning."""
        shape = self.shape
        reach_cm = (
            shape.shoulder_ahead_cm
            - shape.column_ahead_cm
            + shape.upper_arm_cm
            + shape.forearm_cm
            # The width of what's at its end, and of what that holds.
            + shape.clamp_open_cm
            + (0.0 if held is None else held.size_cm)
        )
        forward_x, forward_y = pose.forward()
        x_cm = pose.x_cm + shape.column_ahead_cm * forward_x
        y_cm = pose.y_cm + shape.column_ahead_cm * forward_y
        return [
            thing
            for thing in things
            if abs(thing.middle[0] - x_cm) < thing.half[0] + reach_cm
            and abs(thing.middle[1] - y_cm) < thing.half[1] + reach_cm
        ]

    def _frames(self, pose: Pose, arm_deg: Arm) -> tuple[_Frame, _Frame]:
        """Returns the frames at the shoulder's axis and the elbow's."""
        shape = self.shape
        forward_x, forward_y = pose.forward()
        turn = math.radians(pose.heading_deg + arm_deg.joint1)
        level = (-math.sin(turn), math.cos(turn), 0.0)
        right = (math.cos(turn), math.sin(turn), 0.0)
        out_cm = shape.shoulder_ahead_cm - shape.column_ahead_cm
        shoulder = (
            pose.x_cm + shape.column_ahead_cm * forward_x + out_cm * level[0],
            pose.y_cm + shape.column_ahead_cm * forward_y + out_cm * level[1],
            shape.shoulder_height_cm,
        )
        link = _raised(shoulder, right, level, arm_deg.joint2)
        elbow = link.point(0.0, shape.upper_arm_cm)
        return link, _raised(elbow, right, level, arm_deg.joint2 + arm_deg.joint3)

    def _lined_up(self, forearm: _Frame, thing: Thing) -> bool:
        """Returns whether the plane halfway between the fingers crosses
        `thing`, a prop square to it.
        """
        jaws = forearm.point(self.shape.clamp_right_cm, self.shape.forearm_cm)
        at, right = thing.middle, forearm.right
        aside_cm = (
            (at[0] - jaws[0]) * right[0]
            + (at[1] - jaws[1]) * right[1]
            + (at[2] - jaws[2]) * right[2]
        )
        return abs(aside_cm) <= thing.half[0] + SAME_CM

    def _gripper(self, forearm: _Frame, clamp_cm: float) -> list[_Box]:
        """Returns the elbow's servo and the clamp: its body, and its
        fingers swung out on their hinges until the jaws are `clamp_cm`
        apart, which stay facing each other.
        """
        shape, parts = self.shape, self.parts
        boxes = [_block(forearm, block) for block in parts.clamp]
        pin_out_cm = parts.pin_cm - parts.hinge_out_cm
        pin_reach_cm = math.hypot(parts.hinge_behind_cm, pin_out_cm)
        closed = math.asin(pin_out_cm / pin_reach_cm)
        opened = math.asin((clamp_cm / 2 + pin_out_cm) / pin_reach_cm)
        swing = opened - closed
        cos_swing, sin_swing = math.cos(swing), math.sin(swing)
        # The jaws go back towards the clamp's body as their pins do.
        jaw_along_cm = shape.forearm_cm + pin_reach_cm * (
            math.cos(opened) - math.cos(closed)
        )
        hinge_along_cm = shape.forearm_cm - parts.hinge_behind_cm
        middle_cm = shape.clamp_right_cm
        half_clamp_cm = clamp_cm / 2
        rx, ry, rz = forearm.right
        ax, ay, az = forearm.along
        for side in (-1, 1):
            ox, oy, oz = side * rx, side * ry, side * rz
            finger_out = (
                cos_swing * ox - sin_swing * ax,
                cos_swing * oy - sin_swing * ay,
                cos_swing * oz - sin_swing * az,
            )
            finger_along = (
                sin_swing * ox + cos_swing * ax,
                sin_swing * oy + cos_swing * ay,
                sin_swing * oz + cos_swing * az,
            )
            hinge = forearm.point(middle_cm + side * parts.hinge_out_cm, hinge_along_cm)
            boxes.append(
                _block(
                    _Frame(hinge, finger_out, finger_along, forearm.up), parts.finger
                )
            )
            face = forearm.point(middle_cm + side * half_clamp_cm, jaw_along_cm)
            boxes.append(
                _block(_Frame(face, (ox, oy, oz), forearm.along, forearm.up), parts.jaw)
            )
        return boxes

    def _held(self, forearm: _Frame, held: Prop) -> _Box | _Ball:
        jaws = forearm.point(self.shape.clamp_right_cm, self.shape.forearm_cm)
        half_cm = held.size_cm / 2
        if held.shape == "ball":
            return _Ball(jaws, half_cm, (half_cm,) * 3)
        return _box(jaws, forearm[1:], (half_cm,) * 3)


def _raised(at: _Vector, right: _Vector, level: _Vector, up_deg: float) -> _Frame:
    """Returns the frame at `at` of what points `up_deg` up from `level`."""
    rise, run = math.sin(math.radians(up_deg)), math.cos(math.radians(up_deg))
    return _Frame(
        at,
        right,
        (run * level[0], run * level[1], rise),
        (-rise * level[0], -rise * level[1], run),
    )


def _block(frame: _Frame, block: Block) -> _Box:
    r, a, u = block
    middle = frame.point(
        (r.start_cm + r.end_cm) / 2,
        (a.start_cm + a.end_cm) / 2,
        (u.start_cm + u.end_cm) / 2,
    )
    half = (
        (r.end_cm - r.start_cm) / 2,
        (a.end_cm - a.start_cm) / 2,
        (u.end_cm - u.start_cm) / 2,
    )
    return _box(middle, (frame.right, frame.along, frame.up), half)


def _box(
    middle: _Vector, axes: tuple[_Vector, _Vector, _Vector], half: _Vector
) -> _Box:
    a, b, c = axes
    h0, h1, h2 = half
    return _Box(
        middle,
        axes,
        half,
        (
            h0 * abs(a[0]) + h1 * abs(b[0]) + h2 * abs(c[0]),
            h0 * abs(a[1]) + h1 * abs(b[1]) + h2 * abs(c[1]),
            h0 * abs(a[2]) + h1 * abs(b[2]) + h2 * abs(c[2]),
        ),
    )


def _dot(a: _Vector, b: _Vector) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _depth_cm(solid: _Box | _Ball, thing: Thing) -> float:
    """Returns how far `solid` would have to move to be clear of `thing`,
    0 or less when it is.
    """
    at, middle, reach, size = solid.middle, thing.middle, solid.reach, thing.half
    # How far their extents overlap along the arena's directions: for most
    # pairs, one doesn't.
    dx = reach[0] + size[0] - abs(at[0] - middle[0])
    if dx <= 0:
        return dx
    dy = reach[1] + size[1] - abs(at[1] - middle[1])
    if dy <= 0:
        return dy
    dz = reach[2] + size[2] - abs(at[2] - middle[2])
    if dz <= 0:
        return dz
    least_cm = min(dx, dy, dz)
    if isinstance(solid, _Ball):
        if thing.kind == "ball":
            apart_cm = math.dist(solid.middle, thing.middle)
            return solid.radius_cm + thing.half[0] - apart_cm
        return _ball_in_box_cm(at, solid.radius_cm, middle, _UPRIGHT, size)
    if thing.kind == "ball":
        return _ball_in_box_cm(middle, size[0], at, solid.axes, solid.half)
    return min(least_cm, _box_in_box_cm(solid, thing))


def _ball_in_box_cm(
    ball: _Vector,
    radius_cm: float,
    box: _Vector,
    axes: tuple[_Vector, _Vector, _Vector],
    half: _Vector,
) -> float:
    offset = (ball[0] - box[0], ball[1] - box[1], ball[2] - box[2])
    p0 = abs(_dot(offset, axes[0])) - half[0]
    p1 = abs(_dot(offset, axes[1])) - half[1]
    p2 = abs(_dot(offset, axes[2])) - half[2]
    outside_cm = math.hypot(
        max(0.0, p0),
        max(0.0, p1),
        max(0.0, p2),
    )
    # With its middle inside the box, out by the nearest side.
    return radius_cm - (outside_cm if outside_cm > 0 else max(p0, p1, p2))


def _box_in_box_cm(box: _Box, thing: Thing) -> float:
    """Returns `_depth_cm` for two boxes whose extents overlap along the
    arena's directions, by the rest of the separating axis test: the least
    their projections overlap, onto the directions of the box's sides and
    those square to a side of each.
    """
    ox = box.middle[0] - thing.middle[0]
    oy = box.middle[1] - thing.middle[1]
    oz = box.middle[2] - thing.middle[2]
    tx, ty, tz = thing.half
    a0, a1, a2 = box.axes
    h0, h1, h2 = box.half
    least_cm = math.inf
    for axis, half in ((a0, h0), (a1, h1), (a2, h2)):
        ax, ay, az = axis
        depth_cm = (
            half
            + tx * abs(ax)
            + ty * abs(ay)
            + tz * abs(az)
            - abs(ox * ax + oy * ay + oz * az)
        )
        if depth_cm <= 0:
            return depth_cm
        least_cm = min(least_cm, depth_cm)
    # The cross products of the arena's directions with each of `box`'s
    # sides. Since `box.axes` are orthonormal, `|a_j · (e_k × a_i)|` is
    # `|a_m[k]|`, and `a_i · (e_k × a_i)` is 0.
    for axis, other1, half1, other2, half2 in (
        (a0, a1, h1, a2, h2),
        (a1, a0, h0, a2, h2),
        (a2, a0, h0, a1, h1),
    ):
        x, y, z = axis
        # (1, 0, 0) × axis = (0, -z, y)
        length = math.hypot(z, y)
        if length >= 1e-9:
            reach_cm = (
                ty * abs(z)
                + tz * abs(y)
                + half1 * abs(other2[0])
                + half2 * abs(other1[0])
            )
            depth_cm = (reach_cm - abs(oz * y - oy * z)) / length
            if depth_cm <= 0:
                return depth_cm
            least_cm = min(least_cm, depth_cm)
        # (0, 1, 0) × axis = (z, 0, -x)
        length = math.hypot(z, x)
        if length >= 1e-9:
            reach_cm = (
                tx * abs(z)
                + tz * abs(x)
                + half1 * abs(other2[1])
                + half2 * abs(other1[1])
            )
            depth_cm = (reach_cm - abs(ox * z - oz * x)) / length
            if depth_cm <= 0:
                return depth_cm
            least_cm = min(least_cm, depth_cm)
        # (0, 0, 1) × axis = (-y, x, 0)
        length = math.hypot(y, x)
        if length >= 1e-9:
            reach_cm = (
                tx * abs(y)
                + ty * abs(x)
                + half1 * abs(other2[2])
                + half2 * abs(other1[2])
            )
            depth_cm = (reach_cm - abs(oy * x - ox * y)) / length
            if depth_cm <= 0:
                return depth_cm
            least_cm = min(least_cm, depth_cm)
    return least_cm
