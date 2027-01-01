"""The arena: a walled floor with obstacles, props, tracks, cards and
stars on it.

Positions are in centimetres from the arena's bottom-left corner as seen
from above, x to the right and y up. Headings are in degrees: 0 faces
+y, and positive turns left (counter-clockwise), the same sign as the
robot's `z_speed` (docs/robot-behaviour.md › Moving).
"""

import math
import string
from dataclasses import dataclass
from itertools import combinations, pairwise
from typing import NamedTuple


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
class Beam:
    """How far off its line a distance sensor sees obstacles, props and
    cards (ADR-0046), in degrees to either side.
    """

    # For a thing when what the line meets is at least `ratio` times as
    # far away.
    half_deg: float
    ratio: float
    # The same, for `clear_ratio`.
    clear_half_deg: float
    clear_ratio: float


class DistanceReading(NamedTuple):
    distance_cm: float
    # How far to either side the `Beam` saw what was read, or its
    # `half_deg` for what the line meets.
    half_deg: float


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


# How thick a wall drawn in the view's editor is. An obstacle this thick
# along x or y is named a wall, and any other a box.
WALL_THICKNESS_CM = 2.0
# The colours colour recognition names, as the robot names them
# (docs/robot-behaviour.md › Colour recognition).
PROP_COLOURS = ("red", "orange", "yellow", "green", "blue", "purple")
PROP_SHAPES = ("ball", "cube")
# A ball's diameter and a cube's side, as the props the robot was tested
# with (docs/robot-behaviour.md › Colour recognition).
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
            raise ValueError(
                f'a prop\'s shape is {_one_of(PROP_SHAPES)}, not "{self.shape}"'
            )
        if self.colour not in PROP_COLOURS:
            raise ValueError(
                f'a prop\'s colour is {_one_of(PROP_COLOURS)}, not "{self.colour}"'
            )

    def footprint(self) -> Obstacle:
        """Returns the box it fills, or a ball fits in, its sides along
        the walls.
        """
        return Obstacle(self.x_cm, self.y_cm, self.size_cm, self.size_cm, self.size_cm)

    def distance_if_inside_cm(
        self, x_cm: float, y_cm: float, height_cm: float
    ) -> float | None:
        """Returns how far the point `height_cm` above the floor at
        (`x_cm`, `y_cm`) is from its middle, or `None` when the point is
        outside it.
        """
        reach = self.size_cm / 2
        offset = (x_cm - self.x_cm, y_cm - self.y_cm, height_cm - reach)
        distance_cm = math.hypot(*offset)
        if self.shape == "ball":
            inside = distance_cm <= reach
        else:
            inside = max(map(abs, offset)) <= reach
        return distance_cm if inside else None


# How wide a track's tape is: the robot was tested on 2 cm tape
# (docs/robot-behaviour.md › Line following).
TRACK_CM = 2.0


@dataclass(frozen=True)
class Track:
    """Black tape on the floor, `TRACK_CM` wide, along straight pieces
    from each of `points` to the next, which line following sees. Tracks
    may meet only at points they share, exactly, as `Arena.problems`
    checks; `Arena.junctions` finds them. A track whose last point is
    its first goes round a loop.
    """

    # Each point's x and y.
    points: tuple[tuple[float, float], ...]

    def __post_init__(self) -> None:
        if len(self.points) < 2:
            raise ValueError(
                f"a track has at least two points; this one has {len(self.points)}"
            )


@dataclass(frozen=True)
class Junction:
    """A point where tracks meet, and how many straight pieces of them
    leave it: 3 for a Y or a T, 4 for a crossroad, and more in an arena
    that `Arena.problems` refuses.
    """

    x_cm: float
    y_cm: float
    branches: int


@dataclass(frozen=True)
class Problem:
    """Something in an arena that the simulator can't simulate as it
    should, as `Arena.problems` finds it.
    """

    # What it is, in a student's terms.
    message: str
    # What it's about, each as the name of the `Arena` field that lists
    # it and its index there, such as `("obstacles", 0)`; `("start", 0)`
    # for the robot's start. Empty for the arena as a whole.
    things: tuple[tuple[str, int], ...] = ()
    # The point on the floor it's at, when it's at one.
    at: tuple[float, float] | None = None


# What a card's tag is printed in: the tag36h11 AprilTag family, which the
# robot reads (docs/robot-behaviour.md › AprilTag recognition). A tag's
# black square is `TAG_CELLS` cells across, a black border a cell wide
# round its inside, and a card is the tag printed with a white border a
# cell wide.
TAG_CELLS = 8
CARD_CELLS = TAG_CELLS + 2
# How thick a card is.
CARD_THICKNESS_CM = 0.3
# The side of the default arena's tags' black squares: the largest the
# robot gives a distance for
# (docs/robot-behaviour.md › AprilTag recognition), so they're seen
# across the arena.
DEFAULT_TAG_CM = 10.0
# The longest an arena's side may be, in cm. Longer, the view's mat, a
# canvas `MAT_PX_PER_CM` times as long in view/arena.js, nears the
# largest texture some graphics cards take, and each picture
# `camera.picture` draws for a program takes longer, drawing the mat's
# lines.
MAX_SIDE_CM = 1000.0
# The highest an arena's walls or an obstacle may be, in cm. Far higher,
# the floats `camera.draw` places a point with run out of precision.
MAX_HEIGHT_CM = 1000.0
# The most props an arena may have, and the most cards: as many as
# `camera.seen_props`, `camera.seen_bodies` and `camera._seen_whole` can
# number in an 8-bit picture.
MAX_PROPS_OR_CARDS = 255
# The default arena's walls' height, and an arena file's unless it
# gives one.
DEFAULT_WALL_HEIGHT_CM = 15.0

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
class Tag:
    """An AprilTag printed on a card, which AprilTag recognition sees
    (ADR-0018). Its card is the tag and its white border, `CARD_CELLS`
    cells square.
    """

    # The tag's ID, an index into `TAG_INSIDES`, and the side of its black
    # square, `TAG_CELLS` cells.
    tag_id: int
    tag_cm: float

    def __post_init__(self) -> None:
        if not 0 <= self.tag_id < len(TAG_INSIDES):
            raise ValueError(
                f"a card's tag ID is from 0 to {len(TAG_INSIDES) - 1}: {self.tag_id!r}"
            )

    def card_cm(self) -> tuple[float, float]:
        """Returns its card's width and height."""
        side = self.tag_cm * CARD_CELLS / TAG_CELLS
        return side, side

    def cells(self) -> tuple[str, ...]:
        """Returns its `TAG_CELLS` rows of cells, black border included, as
        `TAG_INSIDES` gives the cells inside it.
        """
        border = "#" * TAG_CELLS
        return (border, *(f"#{row}#" for row in TAG_INSIDES[self.tag_id]), border)


# The people a face card can show, and their emotions and masks
# (ADR-0032).
PEOPLE = ("A", "B", "C", "D")
EMOTIONS = ("happy", "calm", "surprised", "angry")
MASKS = ("none", "worn", "under the nose")
# A face's emotion and mask unless an arena file gives them, and its
# width from ear to ear: the printed face's the robot was tried with
# (docs/robot-behaviour.md › Faces).
DEFAULT_EMOTION = "calm"
DEFAULT_MASK = "none"
DEFAULT_FACE_CM = 5.0
# A face card's side, in faces' widths: its head, hair and shoulders.
FACE_CARD_PER_FACE = 1.6


@dataclass(frozen=True)
class Face:
    """A drawn person's head and shoulders printed on a card, which face
    recognition and face attributes see (ADR-0032). `card_pictures`
    draws it.
    """

    # One of `PEOPLE`, `EMOTIONS` and `MASKS`.
    person: str
    emotion: str
    mask: str
    # Its width from ear to ear.
    face_cm: float

    def __post_init__(self) -> None:
        for name, value, allowed in (
            ("person", self.person, PEOPLE),
            ("emotion", self.emotion, EMOTIONS),
            ("mask", self.mask, MASKS),
        ):
            if value not in allowed:
                raise ValueError(
                    f'a face\'s {name} is {_one_of(allowed)}, not "{value}"'
                )

    def card_cm(self) -> tuple[float, float]:
        """Returns its card's width and height."""
        side = self.face_cm * FACE_CARD_PER_FACE
        return side, side


# The gestures a hand card can make, by the label gesture recognition
# answers for each (ADR-0032).
GESTURES = (
    "stone",
    "scissor",
    "palm",
    "ok",
    "good",
    "chaping",
    "1",
    "3",
    "4",
    "heart_two",
    "6",
    "7",
    "8",
)
# A hand card's side: room for a life-size hand, or two making a heart.
HAND_CARD_CM = 25.0


@dataclass(frozen=True)
class Hand:
    """A drawn hand making a gesture, or two making a heart, life-size,
    printed on a card, which gesture recognition sees (ADR-0032).
    `card_pictures` draws it.
    """

    # One of `GESTURES`.
    gesture: str

    def __post_init__(self) -> None:
        if self.gesture not in GESTURES:
            raise ValueError(
                f'a hand\'s gesture is {_one_of(GESTURES)}, not "{self.gesture}"'
            )

    def card_cm(self) -> tuple[float, float]:
        """Returns its card's width and height."""
        return HAND_CARD_CM, HAND_CARD_CM


# What a text card's lines can hold, and how many and how long they can
# be (ADR-0032).
TEXT_CHARACTERS = frozenset(string.ascii_letters + string.digits + " ")
MOST_TEXT_LINES = 3
MOST_LINE_CHARACTERS = 20
# A text card's capitals' height unless an arena file gives it: the
# robot's "Start" card's, which most of its readings were taken with
# (docs/robot-behaviour.md › Text recognition).
DEFAULT_TEXT_CM = 1.3


@dataclass(frozen=True)
class Text:
    """A few lines of text printed on a card, which text recognition sees
    (ADR-0032). `card_pictures` draws it, and sizes its card.
    """

    # Top line first, each made of `TEXT_CHARACTERS`, with no space at
    # either end.
    lines: tuple[str, ...]
    # Its capitals' height.
    text_cm: float

    def __post_init__(self) -> None:
        if not 1 <= len(self.lines) <= MOST_TEXT_LINES:
            raise ValueError(
                f"a card's text is 1 to {MOST_TEXT_LINES} lines, not {len(self.lines)}"
            )
        for line in self.lines:
            if not (
                set(line) <= TEXT_CHARACTERS
                and line.strip() == line != ""
                and len(line) <= MOST_LINE_CHARACTERS
            ):
                raise ValueError(
                    f"a line of a card's text is up to {MOST_LINE_CHARACTERS} "
                    "letters A to Z or a to z, digits and spaces, with no space "
                    f'at either end, not "{line}"'
                )

    def card_cm(self) -> tuple[float, float]:
        """Returns its card's width and height."""
        # Imported here: `card_pictures` imports this module.
        from ugot_simulator.card_pictures import text_card_capitals

        width, height = text_card_capitals(self.lines)
        return width * self.text_cm, height * self.text_cm


# How a body card's person can stand, by the name an arena file gives
# each. Left and right are the person's own (ADR-0039).
POSTURES = (
    "standing",
    "arms up",
    "arms out",
    "left arm up",
    "right arm up",
    "left arm out",
    "right arm out",
    "squatting",
)
# A body's height, standing, unless an arena file gives it (ADR-0039).
DEFAULT_BODY_CM = 30.0
# A body card's side, in bodies' heights: room for raised arms.
BODY_CARD_PER_BODY = 4 / 3


@dataclass(frozen=True)
class Body:
    """A drawn person, head to feet, printed on a card, which pose
    recognition sees (ADR-0039). `card_pictures` draws it.
    """

    # One of `POSTURES`.
    posture: str
    # Its height, from soles to hair, when it stands.
    body_cm: float

    def __post_init__(self) -> None:
        if self.posture not in POSTURES:
            raise ValueError(
                f'a body\'s pose is {_one_of(POSTURES)}, not "{self.posture}"'
            )

    def card_cm(self) -> tuple[float, float]:
        """Returns its card's width and height."""
        side = self.body_cm * BODY_CARD_PER_BODY
        return side, side


@dataclass(frozen=True)
class Card:
    """A white card standing upright on the floor, its face towards one
    of the walls, with `picture` printed on it, `CARD_THICKNESS_CM`
    thick. It blocks the robot as an obstacle does, by its `footprint`.
    """

    # The middle of its footprint.
    x_cm: float
    y_cm: float
    # Which way its face looks, as `Pose.heading_deg`: a multiple of 90.
    facing_deg: float
    picture: Tag | Face | Hand | Text | Body

    def __post_init__(self) -> None:
        if self.facing_deg % 90 != 0:
            raise ValueError(
                f"a card faces along a wall, at a multiple of 90°: {self.facing_deg!r}"
            )

    def width_cm(self) -> float:
        return self.picture.card_cm()[0]

    def height_cm(self) -> float:
        return self.picture.card_cm()[1]

    def facing(self) -> tuple[float, float]:
        """Returns the unit vector its face looks along."""
        facing = math.radians(self.facing_deg)
        return -math.sin(facing), math.cos(facing)

    def footprint(self) -> Obstacle:
        """Returns the box it fills, its sides along the walls."""
        width = self.width_cm()
        along_x = round(self.facing_deg / 90) % 2 == 0
        return Obstacle(
            self.x_cm,
            self.y_cm,
            width if along_x else CARD_THICKNESS_CM,
            CARD_THICKNESS_CM if along_x else width,
            self.height_cm(),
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


# A star's size unless it's given one.
STAR_CM = 6.0
# The largest a star may be: less than the robot's width
# (`mecanum.OUTLINE_CM`), as the robot collects a star by covering it.
MAX_STAR_CM = 20.0
MAX_STARS = 255


@dataclass(frozen=True)
class Star:
    """A round marker flat on the floor, which the robot collects by
    covering all of it. It blocks nothing, and programs can't sense it
    (ADR-0043).
    """

    # Its centre.
    x_cm: float
    y_cm: float
    # Its diameter.
    size_cm: float

    def covered_by(self, pose: Pose, length_cm: float, width_cm: float) -> bool:
        """Returns whether all of it is under a robot outlined as
        `Arena.blocks` takes it.
        """
        along, across = self._from(pose)
        reach = self.size_cm / 2 - SAME_CM
        return along + reach <= length_cm / 2 and across + reach <= width_cm / 2

    def reached_by(self, pose: Pose, length_cm: float, width_cm: float) -> bool:
        """Returns whether any of it is under a robot outlined as
        `Arena.blocks` takes it; touching doesn't count.
        """
        along, across = self._from(pose)
        gap = math.hypot(
            max(along - length_cm / 2, 0.0), max(across - width_cm / 2, 0.0)
        )
        return gap < self.size_cm / 2 - SAME_CM

    def _from(self, pose: Pose) -> tuple[float, float]:
        """Returns how far its centre is from `pose`'s point along the way
        that faces, and across it, neither below 0.
        """
        dx, dy = self.x_cm - pose.x_cm, self.y_cm - pose.y_cm
        forward_x, forward_y = pose.forward()
        right_x, right_y = pose.right()
        return (
            abs(dx * forward_x + dy * forward_y),
            abs(dx * right_x + dy * right_y),
        )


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
    stars: tuple[Star, ...] = ()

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
        px, py = pose.x_cm, pose.y_cm
        fx, fy = pose.forward()
        rx, ry = pose.right()
        abs_fx, abs_fy = abs(fx), abs(fy)
        abs_rx, abs_ry = abs(rx), abs(ry)
        half_length = length_cm / 2
        half_width = width_cm / 2
        reach_x = half_length * abs_fx + half_width * abs_rx
        reach_y = half_length * abs_fy + half_width * abs_ry
        if (
            px - reach_x < -SAME_CM
            or px + reach_x > self.width_cm + SAME_CM
            or py - reach_y < -SAME_CM
            or py + reach_y > self.depth_cm + SAME_CM
        ):
            return True

        # Separating axis test, matching `robot_overlaps` but hoisted across
        # the cached footprints: X and Y run before the robot's rotated axes.
        for bx, by, half_bw, half_bd in self._solid_boxes():
            dx = px - bx
            if abs(dx) >= reach_x + half_bw - SAME_CM:
                continue
            dy = py - by
            if abs(dy) >= reach_y + half_bd - SAME_CM:
                continue
            if (
                abs(dx * fx + dy * fy)
                >= half_length + half_bw * abs_fx + half_bd * abs_fy - SAME_CM
            ):
                continue
            if (
                abs(dx * rx + dy * ry)
                >= half_width + half_bw * abs_rx + half_bd * abs_ry - SAME_CM
            ):
                continue
            return True
        return False

    def has_room_for(self, prop: Prop) -> bool:
        """Returns whether `prop` could stand where it says: inside the
        walls, and overlapping no obstacle, nor another prop's or a
        card's footprint. Requires a `prop` that isn't in `props`.
        """
        size = prop.size_cm
        px, py = prop.x_cm, prop.y_cm
        if not _inside(self, px, size, py, size):
            return False
        half = size / 2
        for bx, by, half_bw, half_bd in self._solid_boxes():
            if (
                abs(px - bx) < half + half_bw - SAME_CM
                and abs(py - by) < half + half_bd - SAME_CM
            ):
                return False
        return True

    def distance_ahead_cm(self, pose: Pose, height_cm: float) -> float:
        """Returns how far it is from `pose`'s point, `height_cm` above the
        floor, straight ahead along `pose.forward()`, to the nearest wall,
        obstacle, prop or card at least that high: `math.inf` when none is,
        and 0 from inside one. A ball is met where the ray meets the
        sphere, not its `Prop.footprint`. Requires the point to be
        inside the arena.
        """
        px, py = pose.x_cm, pose.y_cm
        dx, dy = pose.forward()
        nearest = self._wall_distance_cm(px, py, dx, dy, height_cm)
        boxes, balls = self._ray_things_at(height_cm)
        for x0, x1, y0, y1 in boxes:
            nearest = min(nearest, _along_box_cm(px, py, dx, dy, x0, x1, y0, y1))
        for bx, by, r_sq, _ in balls:
            nearest = min(nearest, _along_ball_cm(px, py, dx, dy, bx, by, r_sq))
        return nearest

    def distance_in_beam(
        self, pose: Pose, height_cm: float, beam: Beam
    ) -> DistanceReading:
        """Returns what a distance sensor with `beam` reads from `pose`'s
        point, `height_cm` above the floor (ADR-0046): `distance_ahead_cm`,
        unless an obstacle, prop or card the line doesn't meet is in the
        beam, and nearer by the beam's ratio, then how far it is to its
        nearest part in the beam. Requires what `distance_ahead_cm`
        requires.
        """
        px, py = pose.x_cm, pose.y_cm
        dx, dy = pose.forward()
        boxes, balls = self._ray_things_at(height_cm)
        ahead_cm = self._wall_distance_cm(px, py, dx, dy, height_cm)
        hit_boxes: list[int] = []
        hit_balls: list[int] = []
        for i, (x0, x1, y0, y1) in enumerate(boxes):
            d = _along_box_cm(px, py, dx, dy, x0, x1, y0, y1)
            if d < ahead_cm:
                ahead_cm = d
                hit_boxes = [i]
                hit_balls = []
            elif d == ahead_cm and ahead_cm < math.inf:
                hit_boxes.append(i)
        for i, (bx, by, r_sq, _) in enumerate(balls):
            d = _along_ball_cm(px, py, dx, dy, bx, by, r_sq)
            if d < ahead_cm:
                ahead_cm = d
                hit_boxes = []
                hit_balls = [i]
            elif d == ahead_cm and ahead_cm < math.inf:
                hit_balls.append(i)

        reading_cm = ahead_cm
        reading_half_deg = beam.half_deg
        if reading_cm == 0.0:
            return DistanceReading(0.0, reading_half_deg)

        cones = []
        for half_deg, ratio in (
            (beam.half_deg, beam.ratio),
            (beam.clear_half_deg, beam.clear_ratio),
        ):
            left_rad = math.radians(pose.heading_deg - half_deg)
            right_rad = math.radians(pose.heading_deg + half_deg)
            cones.append(
                (
                    half_deg,
                    ratio,
                    math.cos(math.radians(half_deg)),
                    -math.sin(left_rad),
                    math.cos(left_rad),
                    -math.sin(right_rad),
                    math.cos(right_rad),
                )
            )
        check_behind = max(beam.half_deg, beam.clear_half_deg) < 90.0
        min_ratio = min(beam.ratio, beam.clear_ratio)

        for i, (x0, x1, y0, y1) in enumerate(boxes):
            # What the line meets is read along it alone: its nearer parts
            # to the side would read a face at an angle short.
            if i in hit_boxes:
                continue
            if check_behind:
                far_x = x1 if dx >= 0.0 else x0
                far_y = y1 if dy >= 0.0 else y0
                if (far_x - px) * dx + (far_y - py) * dy <= 0.0:
                    continue
            tx = x0 - px if px < x0 else x1 - px if px > x1 else 0.0
            ty = y0 - py if py < y0 else y1 - py if py > y1 else 0.0
            dist_sq = tx * tx + ty * ty
            if dist_sq >= reading_cm * reading_cm:
                continue
            dist_cm = math.sqrt(dist_sq)
            if min_ratio * dist_cm > ahead_cm:
                continue
            along = tx * dx + ty * dy
            for half_deg, ratio, cos_half, lx, ly, rx, ry in cones:
                if dist_cm >= reading_cm or ratio * dist_cm > ahead_cm:
                    continue
                if along >= dist_cm * cos_half:
                    near_cm = dist_cm
                else:
                    near_cm = min(
                        _along_box_cm(px, py, lx, ly, x0, x1, y0, y1),
                        _along_box_cm(px, py, rx, ry, x0, x1, y0, y1),
                    )
                if near_cm < reading_cm and ahead_cm >= ratio * near_cm:
                    reading_cm = near_cm
                    reading_half_deg = half_deg

        for i, (bx, by, r_sq, radius) in enumerate(balls):
            if i in hit_balls:
                continue
            tx, ty = bx - px, by - py
            along = tx * dx + ty * dy
            if check_behind and along + radius <= 0.0:
                continue
            dist_cm = math.hypot(tx, ty)
            min_cm = max(0.0, dist_cm - radius)
            if min_cm >= reading_cm or min_ratio * min_cm > ahead_cm:
                continue
            for half_deg, ratio, cos_half, lx, ly, rx, ry in cones:
                if min_cm >= reading_cm or ratio * min_cm > ahead_cm:
                    continue
                if along >= dist_cm * cos_half:
                    near_cm = min_cm
                else:
                    near_cm = min(
                        _along_ball_cm(px, py, lx, ly, bx, by, r_sq),
                        _along_ball_cm(px, py, rx, ry, bx, by, r_sq),
                    )
                if near_cm < reading_cm and ahead_cm >= ratio * near_cm:
                    reading_cm = near_cm
                    reading_half_deg = half_deg

        return DistanceReading(reading_cm, reading_half_deg)

    def problems(self) -> list[Problem]:
        """Returns what in it the simulator can't simulate as it should,
        each naming the things it's about as `numbered` does: an empty list
        when nothing is. A size that isn't above 0, a side longer than
        `MAX_SIDE_CM`, or walls or an obstacle higher than
        `MAX_HEIGHT_CM`; more props or cards than `MAX_PROPS_OR_CARDS`, or
        stars than `MAX_STARS`; an obstacle, or a prop's or card's
        footprint, not inside the walls or overlapping another, which the
        camera can't draw in the right order (ADR-0022); a star larger
        than `MAX_STAR_CM`, not inside the walls, or overlapping one of
        those or another star; a track's point outside the walls, or two
        points in a row the same; and tracks that meet other than at a
        point they share (`Track`), or where more pieces meet than a
        junction has (`Junction`). Not whether the robot's start is
        clear, which takes the robot's outline: `Simulation.blocks_start`.
        """
        found = []
        for name, size, most in (
            ("width_cm", self.width_cm, MAX_SIDE_CM),
            ("depth_cm", self.depth_cm, MAX_SIDE_CM),
            ("wall_height_cm", self.wall_height_cm, MAX_HEIGHT_CM),
        ):
            if not size > 0:
                found.append(
                    Problem(f"the arena's {name} is {size:g}; it must be above 0")
                )
            elif size > most:
                found.append(
                    Problem(
                        f"the arena's {name} is {_in_full(size)}; it can be at "
                        f"most {most:g}"
                    )
                )
        for kind, items, most in (
            ("props", self.props, MAX_PROPS_OR_CARDS),
            ("cards", self.cards, MAX_PROPS_OR_CARDS),
            ("stars", self.stars, MAX_STARS),
        ):
            if len(items) > most:
                found.append(
                    Problem(
                        f"the arena has {len(items)} {kind}; it can have at most {most}"
                    )
                )
        if found:
            return found

        # Each thing's name, its place in the arena's fields, and its box.
        things = (
            [
                (_obstacle_name(i, box), ("obstacles", i), box)
                for i, box in enumerate(self.obstacles)
            ]
            + [
                (numbered("prop", i), ("props", i), prop.footprint())
                for i, prop in enumerate(self.props)
            ]
            + [
                (numbered("card", i), ("cards", i), card.footprint())
                for i, card in enumerate(self.cards)
            ]
        )
        for name, thing, box in things:
            sizes = (box.width_cm, box.depth_cm, box.height_cm)
            if not all(size > 0 for size in sizes):
                found.append(Problem(f"{name}'s sizes must be above 0", (thing,)))
            elif not _inside(self, box.x_cm, box.width_cm, box.y_cm, box.depth_cm):
                found.append(Problem(f"{name} isn't inside the walls", (thing,)))
        for i, obstacle in enumerate(self.obstacles):
            if obstacle.height_cm > MAX_HEIGHT_CM:
                found.append(
                    Problem(
                        f"{_obstacle_name(i, obstacle)}'s height_cm is "
                        f"{_in_full(obstacle.height_cm)}; it can be at most "
                        f"{MAX_HEIGHT_CM:g}",
                        (("obstacles", i),),
                    )
                )
        for (name, thing, box), (other_name, other_thing, other) in combinations(
            things, 2
        ):
            if _overlap(box, other):
                found.append(
                    Problem(f"{name} overlaps {other_name}", (thing, other_thing))
                )
        found += self._star_problems(things)

        # Each straight piece's track's name and index, start and end.
        pieces = []
        for i, track in enumerate(self.tracks):
            name = numbered("track", i)
            thing = ("tracks", i)
            for x, y in track.points:
                if not _inside(self, x, 0, y, 0):
                    found.append(
                        Problem(
                            f"{name}'s point ({x:g}, {y:g}) isn't inside the walls",
                            (thing,),
                            (x, y),
                        )
                    )
            for start, end in pairwise(track.points):
                if start == end:
                    found.append(
                        Problem(
                            f"{name} has the point ({start[0]:g}, {start[1]:g}) "
                            "twice in a row",
                            (thing,),
                            start,
                        )
                    )
                else:
                    pieces.append((name, i, start, end))
        for (name, i, *piece), (other_name, other_i, *other) in combinations(pieces, 2):
            if where := _where_partway(piece, other):
                if i == other_i:
                    which, rule = (
                        "itself",
                        "a track meets itself only at a point it lists twice",
                    )
                    meeting = (("tracks", i),)
                else:
                    which, rule = other_name, "tracks meet only at a point both list"
                    meeting = (("tracks", i), ("tracks", other_i))
                found.append(
                    Problem(
                        f"{name} meets {which} at ({where[0]:g}, {where[1]:g}), "
                        f"partway along a straight piece; {rule}, where line "
                        "following sees a junction",
                        meeting,
                        where,
                    )
                )
        for junction in self.junctions():
            if junction.branches > 4:
                at = (junction.x_cm, junction.y_cm)
                found.append(
                    Problem(
                        f"{junction.branches} pieces of track meet at "
                        f"({junction.x_cm:g}, {junction.y_cm:g}); a junction has "
                        "3 or 4",
                        tuple(
                            ("tracks", i)
                            for i, track in enumerate(self.tracks)
                            if at in track.points
                        ),
                        at,
                    )
                )
        # Once each: a track can list a point again, and several of its
        # pieces can meet another at one point, worked out from each with
        # a rounding error that the message leaves out.
        once: dict[str, Problem] = {}
        for problem in found:
            once.setdefault(problem.message, problem)
        return list(once.values())

    def _star_problems(
        self, things: list[tuple[str, tuple[str, int], Obstacle]]
    ) -> list[Problem]:
        """Returns those of `problems` about a star. `things` is each
        obstacle, prop and card: its name, as `Problem.things` names it,
        and its box.
        """
        found = []
        for i, star in enumerate(self.stars):
            name, thing = numbered("star", i), ("stars", i)
            size = star.size_cm
            if not size > 0:
                found.append(Problem(f"{name}'s size_cm must be above 0", (thing,)))
                continue
            if size > MAX_STAR_CM:
                found.append(
                    Problem(
                        f"{name}'s size_cm is {_in_full(size)}; it can be at most "
                        f"{MAX_STAR_CM:g}, as the robot has to cover it",
                        (thing,),
                    )
                )
            if not _inside(self, star.x_cm, size, star.y_cm, size):
                found.append(Problem(f"{name} isn't inside the walls", (thing,)))
            for other_name, other_thing, box in things:
                # The box's outline is a robot's that faces along y.
                facing_y = Pose(box.x_cm, box.y_cm, 0)
                if star.reached_by(facing_y, box.depth_cm, box.width_cm):
                    found.append(
                        Problem(f"{name} overlaps {other_name}", (thing, other_thing))
                    )
            for j, other in enumerate(self.stars[:i]):
                apart = math.hypot(star.x_cm - other.x_cm, star.y_cm - other.y_cm)
                if apart < (size + other.size_cm) / 2 - SAME_CM:
                    found.append(
                        Problem(
                            f"{numbered('star', j)} overlaps {name}",
                            (("stars", j), thing),
                        )
                    )
        return found

    def _wall_distance_cm(
        self, px: float, py: float, dx: float, dy: float, height_cm: float
    ) -> float:
        nearest = math.inf
        if self.wall_height_cm >= height_cm:
            if dx > 0.0:
                nearest = min(nearest, (self.width_cm - px) / dx)
            elif dx < 0.0:
                nearest = min(nearest, -px / dx)
            if dy > 0.0:
                nearest = min(nearest, (self.depth_cm - py) / dy)
            elif dy < 0.0:
                nearest = min(nearest, -py / dy)
        return nearest

    def _solid_boxes(self) -> tuple[tuple[float, float, float, float], ...]:
        """Returns every obstacle, prop and card footprint as
        `(x_cm, y_cm, half_width_cm, half_depth_cm)`, cached on this
        frozen arena outside its dataclass fields so `dataclasses.asdict`
        leaves it out.
        """
        cached = self.__dict__.get("_solid_boxes_cache")
        if cached is not None:
            return cached
        boxes = tuple(
            (box.x_cm, box.y_cm, box.width_cm / 2, box.depth_cm / 2)
            for box in (
                *self.obstacles,
                *(prop.footprint() for prop in self.props),
                *(card.footprint() for card in self.cards),
            )
        )
        object.__setattr__(self, "_solid_boxes_cache", boxes)
        return boxes

    def _ray_things_at(
        self, height_cm: float
    ) -> tuple[
        tuple[tuple[float, float, float, float], ...],
        tuple[tuple[float, float, float, float], ...],
    ]:
        """Returns the boxes `(x_min, x_max, y_min, y_max)` at least
        `height_cm` high (cubes and cards included) and the balls whose
        sphere crosses `height_cm` as `(x_cm, y_cm, radius_sq, radius)`,
        caching the last `height_cm` queried on this frozen arena.
        """
        cached = self.__dict__.get("_ray_things_cache")
        if cached is not None and cached[0] == height_cm:
            return cached[1], cached[2]
        non_balls = self.__dict__.get("_non_ball_boxes_cache")
        if non_balls is None:
            non_balls = tuple(
                (
                    box.x_cm - box.width_cm / 2,
                    box.x_cm + box.width_cm / 2,
                    box.y_cm - box.depth_cm / 2,
                    box.y_cm + box.depth_cm / 2,
                    box.height_cm,
                )
                for box in (
                    *self.obstacles,
                    *(prop.footprint() for prop in self.props if prop.shape != "ball"),
                    *(card.footprint() for card in self.cards),
                )
            )
            object.__setattr__(self, "_non_ball_boxes_cache", non_balls)
        boxes = tuple(
            (x0, x1, y0, y1) for x0, x1, y0, y1, h in non_balls if h >= height_cm
        )
        balls = []
        for prop in self.props:
            if prop.shape != "ball":
                continue
            radius = prop.size_cm / 2
            radius_sq = radius * radius - (height_cm - radius) ** 2
            if radius_sq > 0.0:
                balls.append((prop.x_cm, prop.y_cm, radius_sq, math.sqrt(radius_sq)))
        balls_tuple = tuple(balls)
        object.__setattr__(self, "_ray_things_cache", (height_cm, boxes, balls_tuple))
        return boxes, balls_tuple


def robot_overlaps(
    pose: Pose, length_cm: float, width_cm: float, box: Obstacle
) -> bool:
    """Returns whether a robot outlined as `Arena.blocks` takes it overlaps
    `box`; touching doesn't count.
    """
    forward_x, forward_y = pose.forward()
    right_x, right_y = pose.right()
    # Separating axis test: the two overlap unless their projections onto
    # one of the four axes along their sides don't.
    axes = ((1.0, 0.0), (0.0, 1.0), (forward_x, forward_y), (right_x, right_y))
    for axis_x, axis_y in axes:
        robot_reach = (
            length_cm * abs(forward_x * axis_x + forward_y * axis_y)
            + width_cm * abs(right_x * axis_x + right_y * axis_y)
        ) / 2
        box_reach = (box.width_cm * abs(axis_x) + box.depth_cm * abs(axis_y)) / 2
        gap = abs((pose.x_cm - box.x_cm) * axis_x + (pose.y_cm - box.y_cm) * axis_y)
        if gap >= robot_reach + box_reach - SAME_CM:
            return False
    return True


def _one_of(values: tuple[str, ...]) -> str:
    """Returns `values` as a student reads a choice of them in an arena
    file: `"ball" or "cube"`.
    """
    quoted = [f'"{value}"' for value in values]
    return f"{', '.join(quoted[:-1])} or {quoted[-1]}"


def _in_full(number: float) -> str:
    """Returns `number` as `:g` writes it when that's the number itself,
    and otherwise with every digit, so that one just over a limit
    doesn't read as the limit.
    """
    short = f"{number:g}"
    return short if float(short) == number else repr(number)


# How far apart, in cm, two positions are still the same: more than the
# error in a point worked out with floats, as a card's against a wall or
# a turned robot's corner is, and far less than anything an arena
# measures.
SAME_CM = 1e-6


def numbered(kind: str, index: int) -> str:
    """Returns the name of the thing at `index`, from 0, in a list of
    things of `kind`, as the view's editor titles it: "Card 1" for 0. An
    obstacle's kind there is its `obstacle_kind`.
    """
    return f"{kind.capitalize()} {index + 1}"


def obstacle_kind(obstacle: Obstacle) -> str:
    """Returns "wall" or "box" (`WALL_THICKNESS_CM`)."""
    thick = WALL_THICKNESS_CM in (obstacle.width_cm, obstacle.depth_cm)
    return "wall" if thick else "box"


def _obstacle_name(index: int, obstacle: Obstacle) -> str:
    return numbered(obstacle_kind(obstacle), index)


def _inside(
    arena: Arena, x_cm: float, width_cm: float, y_cm: float, depth_cm: float
) -> bool:
    """Returns whether the box centred on (`x_cm`, `y_cm`), `width_cm` by
    `depth_cm`, is inside `arena`'s walls, touching them or not.
    """
    return (
        width_cm / 2 - SAME_CM <= x_cm <= arena.width_cm - width_cm / 2 + SAME_CM
        and depth_cm / 2 - SAME_CM <= y_cm <= arena.depth_cm - depth_cm / 2 + SAME_CM
    )


def _overlap(box: Obstacle, other: Obstacle) -> bool:
    """Returns whether two boxes on the floor overlap; touching doesn't
    count.
    """
    return (
        abs(box.x_cm - other.x_cm) < (box.width_cm + other.width_cm) / 2 - SAME_CM
        and abs(box.y_cm - other.y_cm) < (box.depth_cm + other.depth_cm) / 2 - SAME_CM
    )


def _where_partway(
    piece: list[tuple[float, float]], other: list[tuple[float, float]]
) -> tuple[float, float] | None:
    """Returns a point where two straight pieces of track, each a start
    and an end, meet other than at an end the two share: crossing, one
    ending on the other, or running along each other. `None` when they
    don't.
    """
    (ax, ay), (bx, by) = piece
    (cx, cy), (dx, dy) = other
    shared = set(piece) & set(other)

    def side(px, py, qx, qy, rx, ry) -> float:
        # Twice the signed area of p, q, r: which side of p to q r is,
        # and 0 when r is within `SAME_CM` of their line, as a point
        # typed with decimals to lie on it is.
        area = (qx - px) * (ry - py) - (qy - py) * (rx - px)
        return 0.0 if abs(area) <= SAME_CM * math.hypot(qx - px, qy - py) else area

    def on_piece(px, py, qx, qy, rx, ry) -> bool:
        # Whether r, in line with p to q, is between them.
        along = (rx - px) * (qx - px) + (ry - py) * (qy - py)
        return 0 <= along <= (qx - px) ** 2 + (qy - py) ** 2

    c_side = side(ax, ay, bx, by, cx, cy)
    d_side = side(ax, ay, bx, by, dx, dy)
    a_side = side(cx, cy, dx, dy, ax, ay)
    b_side = side(cx, cy, dx, dy, bx, by)
    if c_side == d_side == 0:
        # In line: they meet partway if they're the same piece, or one's
        # end lies on the other other than at an end they share.
        ends_on = [
            point
            for point, (p, q) in (
                ((cx, cy), ((ax, ay), (bx, by))),
                ((dx, dy), ((ax, ay), (bx, by))),
                ((ax, ay), ((cx, cy), (dx, dy))),
                ((bx, by), ((cx, cy), (dx, dy))),
            )
            if on_piece(*p, *q, *point)
        ]
        if len(shared) == 2:
            return (ax + bx) / 2, (ay + by) / 2
        return next((point for point in ends_on if point not in shared), None)
    crossing = (c_side * d_side <= 0) and (a_side * b_side <= 0)
    # Not in line, so they meet at one point at most: partway unless it's
    # an end both share.
    if not crossing or shared:
        return None
    if a_side == b_side:
        # In line after all, by rounding: a and b both on c to d's line.
        return ax, ay
    # How far along a to b they cross, from a's and b's sides of c to d.
    along = a_side / (a_side - b_side)
    return ax + along * (bx - ax), ay + along * (by - ay)


def _along_box_cm(
    px: float,
    py: float,
    dx: float,
    dy: float,
    x0: float,
    x1: float,
    y0: float,
    y1: float,
) -> float:
    """Returns how far it is from `(px, py)` along `(dx, dy)`, a unit
    vector, to the box `[x0, x1]` by `[y0, y1]`: `math.inf` if the ray
    misses it, and 0 from inside it.
    """
    # Slab test: the ray is inside the box between the latest of its
    # entries into the box's two slabs and the earliest exit.
    if dx == 0.0:
        if not x0 <= px <= x1:
            return math.inf
        enter, leave = 0.0, math.inf
    elif dx > 0.0:
        leave = (x1 - px) / dx
        if leave < 0.0:
            return math.inf
        enter = max(0.0, (x0 - px) / dx)
    else:
        leave = (x0 - px) / dx
        if leave < 0.0:
            return math.inf
        enter = max(0.0, (x1 - px) / dx)
    if dy == 0.0:
        if not y0 <= py <= y1:
            return math.inf
    elif dy > 0.0:
        far = (y1 - py) / dy
        if far < enter:
            return math.inf
        enter = max(enter, (y0 - py) / dy)
        leave = min(leave, far)
    else:
        far = (y0 - py) / dy
        if far < enter:
            return math.inf
        enter = max(enter, (y1 - py) / dy)
        leave = min(leave, far)
    return enter if enter <= leave else math.inf


def _along_ball_cm(
    px: float,
    py: float,
    dx: float,
    dy: float,
    bx: float,
    by: float,
    radius_sq: float,
) -> float:
    """Returns how far it is from `(px, py)` along `(dx, dy)`, a unit
    vector, to the circle at `(bx, by)` of squared radius `radius_sq`:
    `math.inf` if the ray misses it, and 0 from inside it.
    """
    to_x, to_y = bx - px, by - py
    along = to_x * dx + to_y * dy
    off_ray_sq = to_x * to_x + to_y * to_y - along * along
    if off_ray_sq >= radius_sq:
        return math.inf
    half_chord = math.sqrt(radius_sq - off_ray_sq)
    if along + half_chord < 0.0:
        return math.inf
    return max(0.0, along - half_chord)


# How many straight pieces a quarter circle of track is drawn with.
QUARTER_PIECES = 8
# The decimal places of a centimetre a curve's points are rounded to.
POINT_DECIMALS = 2


def arc_points(
    start: tuple[float, float], centre: tuple[float, float], turn_deg: float
) -> tuple[tuple[float, float], ...]:
    """Returns the points of a curve of track from `start`, round
    `centre`, turning `turn_deg`: anticlockwise when positive, as
    `Pose.heading_deg` turns. `start` isn't among them; the last is
    where the curve ends. They're as many as a quarter circle's
    `QUARTER_PIECES` straight pieces take, or more, rounded to
    `POINT_DECIMALS` places, so another track can share the end by
    listing it to as many. A whole turn ends at `start` exactly.

    Raises `ValueError` when `centre` is `start`, or `turn_deg` is 0 or
    more than a whole turn either way.
    """
    if centre == start:
        raise ValueError("a curve's centre can't be the point it starts from")
    if not 0 < abs(turn_deg) <= 360:
        raise ValueError(
            f"a curve turns more than 0° and at most 360° either way: {turn_deg:g}"
        )
    x, y = centre
    radius_cm = math.hypot(start[0] - x, start[1] - y)
    from_rad = math.atan2(start[1] - y, start[0] - x)
    pieces = math.ceil(abs(turn_deg) / 90 * QUARTER_PIECES)
    points = [
        (
            round(
                x
                + radius_cm * math.cos(from_rad + math.radians(turn_deg) * i / pieces),
                POINT_DECIMALS,
            ),
            round(
                y
                + radius_cm * math.sin(from_rad + math.radians(turn_deg) * i / pieces),
                POINT_DECIMALS,
            ),
        )
        for i in range(1, pieces + 1)
    ]
    if abs(turn_deg) == 360:
        points[-1] = start
    return tuple(points)
