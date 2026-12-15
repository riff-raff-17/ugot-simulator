"""The arena: a walled floor with obstacles, props, tracks and cards on
it.

Positions are in centimetres from the arena's bottom-left corner as seen
from above, x to the right and y up. Headings are in degrees: 0 faces
+y, and positive turns left (counter-clockwise), the same sign as the
robot's `z_speed` (docs/robot-behaviour.md › Requests).
"""

import math
from dataclasses import dataclass
from itertools import pairwise


@dataclass(frozen=True)
class Pose:
    """Where a robot's centre is in the arena, and which way it faces."""

    x_cm: float
    y_cm: float
    # Not wrapped to ±180: it counts whole turns too.
    heading_deg: float

    def forward(self) -> tuple[float, float]:
        """Returns the unit vector the robot faces."""
        heading = math.radians(self.heading_deg)
        return -math.sin(heading), math.cos(heading)

    def right(self) -> tuple[float, float]:
        """Returns the unit vector to the robot's right."""
        heading = math.radians(self.heading_deg)
        return math.cos(heading), math.sin(heading)


@dataclass(frozen=True)
class Obstacle:
    """A box on the floor, its sides parallel to the walls."""

    # Its centre.
    x_cm: float
    y_cm: float
    # Its size along x and along y.
    width_cm: float
    depth_cm: float
    height_cm: float


# The colours colour recognition names, as the robot names them
# (docs/robot-behaviour.md › Camera).
PROP_COLOURS = ("red", "orange", "yellow", "green", "blue", "purple")
PROP_SHAPES = ("ball", "cube")
# A ball's diameter and a cube's side, as the props the robot was tested
# with (docs/robot-behaviour.md › Camera).
BALL_CM = 4.0
CUBE_CM = 5.0


@dataclass(frozen=True)
class Prop:
    """A ball or cube on the floor, in one of `PROP_COLOURS`, which
    colour recognition sees (ADR-0016). It blocks the robot as an
    obstacle does (ADR-0003), by its `footprint`.
    """

    # One of `PROP_SHAPES`.
    shape: str
    # One of `PROP_COLOURS`.
    colour: str
    # Its centre, on the floor.
    x_cm: float
    y_cm: float
    # A ball's diameter, or a cube's side.
    size_cm: float

    def __post_init__(self) -> None:
        if self.shape not in PROP_SHAPES:
            raise ValueError(f"a prop's shape is one of {PROP_SHAPES}: {self.shape!r}")
        if self.colour not in PROP_COLOURS:
            raise ValueError(
                f"a prop's colour is one of {PROP_COLOURS}: {self.colour!r}"
            )

    def footprint(self) -> Obstacle:
        """Returns the box it fills, or a ball fits in, its sides along
        the walls.
        """
        return Obstacle(self.x_cm, self.y_cm, self.size_cm, self.size_cm, self.size_cm)


# How wide a track's tape is: the robot was tested on 2 cm tape
# (docs/robot-behaviour.md › Camera).
TRACK_CM = 2.0


@dataclass(frozen=True)
class Track:
    """Black tape on the floor, `TRACK_CM` wide, along straight pieces
    from each of `points` to the next, which line following sees. Tracks
    meet only at points they share, exactly: `Arena.junctions`. A track
    whose last point is its first goes round a loop.
    """

    # Each point's x and y.
    points: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValueError(f"a track has at least two points: {self.points!r}")


@dataclass(frozen=True)
class Junction:
    """A point where tracks meet, and how many straight pieces of them
    leave it: 3 for a Y or a T, 4 for a crossroad.
    """

    x_cm: float
    y_cm: float
    branches: int


# What a card's tag is printed in: the tag36h11 AprilTag family, which the
# robot reads (docs/robot-behaviour.md › Camera). A tag's black square is
# 8 cells across: a black border round 6 by 6 cells, and a card is the
# tag printed with a white border a cell wide, so 10 cells across.
TAG_CELLS = 8
CARD_CELLS = 10
# How thick a card is.
CARD_THICKNESS_CM = 0.3
# The side of the default arena's tags' black squares: the largest the
# robot gives a distance for (docs/robot-behaviour.md › Camera), so
# they're seen across the arena.
DEFAULT_TAG_CM = 10.0

# The 6 by 6 cells inside each tag's black border, by ID: rows from the
# top, each from the left, as the card is seen from in front, "#" black
# and "." white. Decoded from `codedata`, `bit_x` and `bit_y` in
# tag36h11.c of AprilRobotics' AprilTag library
# (https://github.com/AprilRobotics/apriltag), whose licence asks for
# this notice:
#
# Copyright (C) 2013-2016, The Regents of The University of Michigan.
# All rights reserved.
# This software was developed in the APRIL Robotics Lab under the
# direction of Edwin Olson, ebolson@umich.edu. This software may be
# available under alternative licensing terms; contact the address above.
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
# 1. Redistributions of source code must retain the above copyright notice, this
#    list of conditions and the following disclaimer.
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
# ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
# WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR
# ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
# (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
# LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND
# ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
# (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
# SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
# The views and conclusions contained in the software and documentation are those
# of the authors and should not be interpreted as representing official policies,
# either expressed or implied, of the Regents of The University of Michigan.
TAG_INSIDES = (
    ("..#.#.", "#...#.", "#..###", ".#.###", "#.#..#", "###.##"),
    ("..#..#", "#.#...", "....##", "#..###", ".#..#.", "##.##."),
    ("..#...", "#.##.#", ".#####", "##.##.", "###.##", "##...#"),
    ("...##.", "###...", ".##...", ".#.##.", "..##.#", "#..###"),
    ("...#.#", "....##", ".#....", "##.#.#", ".#####", ".###.#"),
    ("....##", "..###.", "..#..#", ".#.#..", "##...#", ".#..##"),
    ("#####.", "#.#..#", ".#.##.", "#...#.", "####.#", "###.#."),
    ("###.##", "###..#", "#.#.##", ".#...#", "###...", "#.#.##"),
    ("##.###", ".#.#..", "###...", "#.....", "...#.#", ".#..#."),
    ("##.##.", ".##.#.", ".#.#..", "#.####", "#.###.", "..##.#"),
)


@dataclass(frozen=True)
class Card:
    """A white card standing upright on the floor, its face towards one
    of the walls, with an AprilTag printed on it, which AprilTag
    recognition sees (ADR-0018). The card is the tag and its white
    border, `CARD_CELLS` cells square, and `CARD_THICKNESS_CM` thick. It
    blocks the robot as an obstacle does, by its `footprint`.
    """

    # The middle of its footprint.
    x_cm: float
    y_cm: float
    # Which way its face looks, as `Pose.heading_deg`: 0, 90, 180 or 270.
    facing_deg: float
    # The tag's ID, an index into `TAG_INSIDES`, and the side of its black
    # square, `TAG_CELLS` cells.
    tag_id: int
    tag_cm: float

    def __post_init__(self) -> None:
        if self.facing_deg % 90 != 0:
            raise ValueError(
                f"a card faces along a wall, at a multiple of 90°: {self.facing_deg!r}"
            )
        if not 0 <= self.tag_id < len(TAG_INSIDES):
            raise ValueError(
                f"a card's tag ID is from 0 to {len(TAG_INSIDES) - 1}: {self.tag_id!r}"
            )

    def size_cm(self) -> float:
        """Returns its width, and its height."""
        return self.tag_cm * CARD_CELLS / TAG_CELLS

    def facing(self) -> tuple[float, float]:
        """Returns the unit vector its face looks along."""
        facing = math.radians(self.facing_deg)
        return -math.sin(facing), math.cos(facing)

    def footprint(self) -> Obstacle:
        """Returns the box it fills, its sides along the walls."""
        size = self.size_cm()
        along_x = round(self.facing_deg / 90) % 2 == 0
        return Obstacle(
            self.x_cm,
            self.y_cm,
            size if along_x else CARD_THICKNESS_CM,
            CARD_THICKNESS_CM if along_x else size,
            size,
        )

    def face_point(self, right_cm: float, up_cm: float) -> tuple[float, float, float]:
        """Returns the point on its face `right_cm` right of its middle, as
        seen from in front, and `up_cm` above the floor, in the arena's x
        and y and the height above the floor.
        """
        facing_x, facing_y = self.facing()
        # Right, seen from in front, is the card's own left.
        right_x, right_y = -facing_y, facing_x
        front = CARD_THICKNESS_CM / 2
        return (
            self.x_cm + front * facing_x + right_cm * right_x,
            self.y_cm + front * facing_y + right_cm * right_y,
            up_cm,
        )

    def tag_cells(self) -> tuple[str, ...]:
        """Returns its tag's `TAG_CELLS` rows of cells, black border
        included, as `TAG_INSIDES` gives the cells inside it.
        """
        border = "#" * TAG_CELLS
        return (border, *(f"#{row}#" for row in TAG_INSIDES[self.tag_id]), border)


@dataclass(frozen=True)
class Arena:
    """A floor `width_cm` by `depth_cm`, walled on all four sides."""

    width_cm: float
    depth_cm: float
    wall_height_cm: float
    obstacles: tuple[Obstacle, ...]
    # Where the robot starts.
    start: Pose
    props: tuple[Prop, ...] = ()
    tracks: tuple[Track, ...] = ()
    cards: tuple[Card, ...] = ()

    def junctions(self) -> list[Junction]:
        """Returns each point of `tracks` that 3 or more of their straight
        pieces leave, in the order of the tracks' points.
        """
        ends: dict[tuple[float, float], int] = {}
        for track in self.tracks:
            for start, end in pairwise(track.points):
                for point in (start, end):
                    ends[point] = ends.get(point, 0) + 1
        return [
            Junction(x, y, branches)
            for (x, y), branches in ends.items()
            if branches >= 3
        ]

    def blocks(self, pose: Pose, length_cm: float, width_cm: float) -> bool:
        """Returns whether a robot outlined by a `length_cm` by `width_cm`
        rectangle centred on `pose` would cross a wall, or overlap an
        obstacle, or a prop's or card's footprint. Touching one doesn't
        count, so a robot touching a wall can still move away from it.
        """
        forward_x, forward_y = pose.forward()
        right_x, right_y = pose.right()
        half_length = length_cm / 2
        half_width = width_cm / 2
        for along in (-half_length, half_length):
            for across in (-half_width, half_width):
                x = pose.x_cm + along * forward_x + across * right_x
                y = pose.y_cm + along * forward_y + across * right_y
                if not (0 <= x <= self.width_cm and 0 <= y <= self.depth_cm):
                    return True

        # Separating axis test: the robot and a box overlap unless their
        # projections onto one of the four axes along their sides don't.
        axes = ((1.0, 0.0), (0.0, 1.0), (forward_x, forward_y), (right_x, right_y))
        for obstacle in self._boxes(balls=True):
            for axis_x, axis_y in axes:
                robot_reach = half_length * abs(
                    forward_x * axis_x + forward_y * axis_y
                ) + half_width * abs(right_x * axis_x + right_y * axis_y)
                obstacle_reach = (
                    obstacle.width_cm * abs(axis_x) + obstacle.depth_cm * abs(axis_y)
                ) / 2
                gap = abs(
                    (pose.x_cm - obstacle.x_cm) * axis_x
                    + (pose.y_cm - obstacle.y_cm) * axis_y
                )
                if gap >= robot_reach + obstacle_reach:
                    break
            else:
                return True
        return False

    def distance_ahead_cm(self, pose: Pose, height_cm: float) -> float:
        """Returns how far it is from `pose`'s point, `height_cm` above the
        floor, straight ahead along `pose.forward()`, to the nearest wall,
        obstacle, prop or card at least that high: `math.inf` when none is,
        and 0 from inside one. A ball is met where the ray meets the
        sphere, not its `Prop.footprint`. Requires the point to be
        inside the arena.
        """
        dx, dy = pose.forward()
        nearest = math.inf
        if self.wall_height_cm >= height_cm:
            for position, direction, size in (
                (pose.x_cm, dx, self.width_cm),
                (pose.y_cm, dy, self.depth_cm),
            ):
                if direction > 0:
                    nearest = min(nearest, (size - position) / direction)
                elif direction < 0:
                    nearest = min(nearest, -position / direction)
        for obstacle in self._boxes(balls=False):
            if obstacle.height_cm < height_cm:
                continue
            # Slab test: the ray is inside the box between the latest of
            # its entries into the box's two slabs and the earliest exit.
            enter, leave = 0.0, math.inf
            for position, direction, centre, size in (
                (pose.x_cm, dx, obstacle.x_cm, obstacle.width_cm),
                (pose.y_cm, dy, obstacle.y_cm, obstacle.depth_cm),
            ):
                low, high = centre - size / 2, centre + size / 2
                if direction == 0:
                    if not low <= position <= high:
                        enter, leave = math.inf, 0.0
                    continue
                near, far = sorted(
                    ((low - position) / direction, (high - position) / direction)
                )
                enter, leave = max(enter, near), min(leave, far)
            if enter <= leave:
                nearest = min(nearest, enter)
        for ball in self.props:
            if ball.shape == "ball":
                nearest = min(nearest, _to_ball_cm(pose, dx, dy, height_cm, ball))
        return nearest

    def _boxes(self, balls: bool) -> list[Obstacle]:
        """Returns the obstacles, and the props' and cards' footprints:
        every prop's, or only the cubes' unless `balls`.
        """
        return (
            list(self.obstacles)
            + [prop.footprint() for prop in self.props if balls or prop.shape != "ball"]
            + [card.footprint() for card in self.cards]
        )


def _to_ball_cm(
    pose: Pose, dx: float, dy: float, height_cm: float, ball: Prop
) -> float:
    """Returns how far it is from `pose`'s point, `height_cm` above the
    floor, along (`dx`, `dy`), a unit vector, to `ball`: `math.inf` if
    the ray misses it, and 0 from inside it.
    """
    radius = ball.size_cm / 2
    # The ball's circle at that height.
    squared = radius**2 - (height_cm - radius) ** 2
    if squared <= 0:
        return math.inf
    to_x, to_y = ball.x_cm - pose.x_cm, ball.y_cm - pose.y_cm
    along = to_x * dx + to_y * dy
    # Squared, how far the ray passes from the circle's centre.
    off = to_x**2 + to_y**2 - along**2
    if off >= squared:
        return math.inf
    half_chord = math.sqrt(squared - off)
    if along + half_chord < 0:
        return math.inf
    return max(0.0, along - half_chord)


def default_arena() -> Arena:
    """Returns the arena the simulator starts with: a track, two boxes,
    four props and four cards. The track goes round a loop, with a
    straight track up its middle that crosses it at a crossroad and
    splits at a Y, whose branches join the loop. The robot starts on the
    straight track, facing the Y; two props are in the camera's view,
    beyond the loop, and two behind the robot. A card stands against the
    middle of each wall, facing in, tags 0 to 3 clockwise from the one
    straight ahead. Boxes, props and cards are clear of a robot following
    any track.
    """
    width, depth = 300, 240
    # How far a card's middle is from the wall it stands against.
    off_wall = CARD_THICKNESS_CM / 2
    return Arena(
        width_cm=width,
        depth_cm=depth,
        wall_height_cm=15,
        obstacles=(Obstacle(35, 210, 30, 30, 30), Obstacle(265, 30, 30, 30, 30)),
        start=Pose(150, 100, 0),
        props=(
            Prop("ball", "red", 125, 203, BALL_CM),
            Prop("cube", "blue", 180, 203, CUBE_CM),
            Prop("ball", "green", 110, 25, BALL_CM),
            Prop("cube", "yellow", 190, 25, CUBE_CM),
        ),
        tracks=(
            # Round from the crossroad, anticlockwise, through the points
            # the Y's branches join.
            Track(
                ((150, 50),)
                + _arc((190, 80), 30, -90)
                + _arc((190, 150), 30, 0)
                + ((175, 180), (125, 180))
                + _arc((110, 150), 30, 90)
                + _arc((110, 80), 30, 180)
                + ((150, 50),)
            ),
            Track(((150, 20), (150, 50), (150, 140))),
            Track(((150, 140), (125, 180))),
            Track(((150, 140), (175, 180))),
        ),
        cards=(
            Card(width / 2, depth - off_wall, 180, 0, DEFAULT_TAG_CM),
            Card(width - off_wall, depth / 2, 90, 1, DEFAULT_TAG_CM),
            Card(width / 2, off_wall, 0, 2, DEFAULT_TAG_CM),
            Card(off_wall, depth / 2, 270, 3, DEFAULT_TAG_CM),
        ),
    )


# How many straight pieces a quarter circle of track is drawn with.
_QUARTER_PIECES = 8


def _arc(
    centre: tuple[float, float], radius_cm: float, from_deg: float
) -> tuple[tuple[float, float], ...]:
    """Returns the points of a quarter circle of track round `centre`,
    anticlockwise from `from_deg`, where 0 is +x and 90 is +y.
    """
    x, y = centre
    return tuple(
        (
            x + radius_cm * math.cos(math.radians(from_deg + 90 * i / _QUARTER_PIECES)),
            y + radius_cm * math.sin(math.radians(from_deg + 90 * i / _QUARTER_PIECES)),
        )
        for i in range(_QUARTER_PIECES + 1)
    )
