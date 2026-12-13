"""The arena: a walled floor with obstacles on it.

Positions are in centimetres from the arena's bottom-left corner as seen
from above, x to the right and y up. Headings are in degrees: 0 faces
+y, and positive turns left (counter-clockwise), the same sign as the
robot's `z_speed` (docs/robot-behaviour.md › Requests).
"""

import math
from dataclasses import dataclass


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


@dataclass(frozen=True)
class Arena:
    """A floor `width_cm` by `depth_cm`, walled on all four sides."""

    width_cm: float
    depth_cm: float
    wall_height_cm: float
    obstacles: tuple[Obstacle, ...]
    # Where the robot starts.
    start: Pose

    def blocks(self, pose: Pose, length_cm: float, width_cm: float) -> bool:
        """Returns whether a robot outlined by a `length_cm` by `width_cm`
        rectangle centred on `pose` would cross a wall or overlap an
        obstacle. Touching one doesn't count, so a robot touching a wall
        can still move away from it.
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
        for obstacle in self.obstacles:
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
        floor, straight ahead along `pose.forward()`, to the nearest wall
        or obstacle at least that high: `math.inf` when none is, and 0
        from inside an obstacle. Requires the point to be inside the
        arena.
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
        for obstacle in self.obstacles:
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
        return nearest


def default_arena() -> Arena:
    """Returns the arena the simulator starts with: two boxes, clear of
    the robot's straight paths from its start in the middle.
    """
    return Arena(
        width_cm=240,
        depth_cm=180,
        wall_height_cm=15,
        obstacles=(Obstacle(50, 140, 30, 30, 30), Obstacle(190, 40, 30, 30, 30)),
        start=Pose(120, 90, 0),
    )
