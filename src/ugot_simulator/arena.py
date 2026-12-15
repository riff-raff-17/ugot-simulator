"""The arena: a walled floor with obstacles and props on it.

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
        obstacle or a prop's `Prop.footprint`. Touching one doesn't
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
        obstacle or prop at least that high: `math.inf` when none is,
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
        """Returns the obstacles, and the props' footprints: every
        prop's, or only the cubes' unless `balls`.
        """
        return list(self.obstacles) + [
            prop.footprint() for prop in self.props if balls or prop.shape != "ball"
        ]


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
    """Returns the arena the simulator starts with: a track, two boxes and
    four props. The track goes round a loop, with a straight track up its
    middle that crosses it at a crossroad and splits at a Y, whose
    branches join the loop. The robot starts on the straight track,
    facing the Y; two props are in the camera's view, beyond the loop,
    and two behind the robot. Boxes and props are clear of a robot
    following any track.
    """
    return Arena(
        width_cm=300,
        depth_cm=240,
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
