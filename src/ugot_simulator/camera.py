"""The robot's camera: where it sits, the pictures it takes of the arena,
and the handlers for its requests.

Pictures are drawn in Python, by the simulator, rather than by the
view (ADR-0015): flat-shaded polygons, far ones first, in the robot's
picture size and JPEG format, through its calibration
(docs/robot-behaviour.md › Camera). The camera is ideal, as motion is
(ADR-0003): no noise, blur or lens distortion.
"""

from __future__ import annotations

import base64
import io
import itertools
import math
import threading
from dataclasses import dataclass
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from PIL import Image, ImageDraw
from ugot.grpc_pb import vision_pb2

from ugot_simulator.arena import Arena, Obstacle, Pose

if TYPE_CHECKING:
    from ugot_simulator.fake_robot import Handler
    from ugot_simulator.simulation import Simulation

# The robot's picture, in pixels, and its focal length, in pixels, with
# the optical centre at the picture's centre.
WIDTH_PX = 640
HEIGHT_PX = 480
FOCAL_PX = 456

# The robot's JPEG (docs/robot-behaviour.md › Camera), as near as
# Pillow's settings come: 4:2:2 chroma subsampling is Pillow's 1, and
# Pillow's quality 20 rounds the tables to the nearest rather than
# down. Copying the robot's tables instead would change nothing a
# program sees.
_JPEG_QUALITY = 20
_JPEG_SUBSAMPLING = 1

# Pictures are drawn this many times larger, then scaled down, which
# smooths the edges Pillow leaves jagged.
_SUPERSAMPLE = 2
# How near the lens anything is drawn, in cm: polygons are cut off there.
_NEAR_CM = 1.0

# The view's colours, so a picture looks like the view: `COLOURS` in
# view/arena.js, and the scene's background in view/view.js.
_BACKGROUND = (0xDD, 0xE3, 0xEA)
_MAT = (0xF4, 0xF1, 0xE8)
_MINOR_LINE = (0xD8, 0xD3, 0xC4)
_MAJOR_LINE = (0x9C, 0x95, 0x83)
_WALL = (0x8F, 0xA3, 0xB8)
_BOX = (0xF2, 0x99, 0x4A)
# The mat's lines, as view/arena.js's `matTexture` draws them: one every
# `_LINE_STEP_CM`, every `_MAJOR_EVERY`th heavier, and their widths in cm.
_LINE_STEP_CM = 10
_MAJOR_EVERY = 5
_MINOR_LINE_CM = 0.375
_MAJOR_LINE_CM = 0.75

# Light falling on the arena, from above, towards +x and -y, as a unit
# vector; and the share of a colour lit whichever way a side faces.
_LIGHT = (0.35, -0.5, 0.79)
_AMBIENT = 0.7

_SERVICE = "/AIVisionPackage.AIVisionServiceGrpc"


@dataclass(frozen=True)
class Camera:
    """Where a camera sits on the robot, facing straight ahead."""

    # The centre of its lens: how far ahead of the robot's centre, and
    # how high above the floor.
    ahead_cm: float
    height_cm: float
    # How far below level it points, in degrees.
    tilt_down_deg: float


def picture(arena: Arena, pose: Pose, camera: Camera) -> bytes:
    """Returns the picture `camera` takes on a robot at `pose` in `arena`,
    as the robot's JPEG.
    """
    output = io.BytesIO()
    draw(arena, pose, camera).save(
        output, "JPEG", quality=_JPEG_QUALITY, subsampling=_JPEG_SUBSAMPLING
    )
    return output.getvalue()


def draw(arena: Arena, pose: Pose, camera: Camera) -> Image.Image:
    """Returns what `camera` sees on a robot at `pose` in `arena`, as an
    RGB image `WIDTH_PX` by `HEIGHT_PX`. Requires the lens to be inside
    the arena, and in no obstacle.
    """
    view = _View(pose, camera, _SUPERSAMPLE)
    image = Image.new(
        "RGB", (WIDTH_PX * _SUPERSAMPLE, HEIGHT_PX * _SUPERSAMPLE), _BACKGROUND
    )
    canvas = ImageDraw.Draw(image)

    def fill(corners: list[tuple[float, float, float]], colour) -> None:
        points = view.polygon(corners)
        if len(points) >= 3:
            canvas.polygon(points, fill=colour)

    # Nothing on the mat hides a wall from a lens inside the arena, and
    # the walls' inner sides don't hide each other, so the mat, its
    # lines and the walls can be drawn first, in any order.
    width, depth = arena.width_cm, arena.depth_cm
    fill(_rectangle_on_floor(0, 0, width, depth), _MAT)
    for corners, colour in _mat_lines(arena):
        fill(corners, colour)
    height = arena.wall_height_cm
    for corners, normal in (
        (_side(0, 0, width, 0, height), (0, 1, 0)),
        (_side(width, depth, 0, depth, height), (0, -1, 0)),
        (_side(0, depth, 0, 0, height), (1, 0, 0)),
        (_side(width, 0, width, depth, height), (-1, 0, 0)),
    ):
        fill(corners, _lit(_WALL, normal))

    eye_x, eye_y, eye_z = view.eye
    for box in _far_to_near(arena.obstacles, eye_x, eye_y):
        x0, x1, y0, y1 = _bounds(box)
        h = box.height_cm
        # The sides facing the lens; a box's sides don't hide each other.
        if eye_x < x0:
            fill(_side(x0, y1, x0, y0, h), _lit(_BOX, (-1, 0, 0)))
        if eye_x > x1:
            fill(_side(x1, y0, x1, y1, h), _lit(_BOX, (1, 0, 0)))
        if eye_y < y0:
            fill(_side(x0, y0, x1, y0, h), _lit(_BOX, (0, -1, 0)))
        if eye_y > y1:
            fill(_side(x1, y1, x0, y1, h), _lit(_BOX, (0, 1, 0)))
        if eye_z > h:
            fill([(x0, y0, h), (x1, y0, h), (x1, y1, h), (x0, y1, h)], _BOX)

    return image.reduce(_SUPERSAMPLE)


class _View:
    """Where points in the arena fall in a picture `scale` times the
    robot's, from a camera on a robot at a pose.
    """

    def __init__(self, pose: Pose, camera: Camera, scale: int) -> None:
        forward_x, forward_y = pose.forward()
        right_x, right_y = pose.right()
        tilt = math.radians(camera.tilt_down_deg)
        cos, sin = math.cos(tilt), math.sin(tilt)
        # The lens, in the arena's x and y, and height, in cm.
        self.eye = (
            pose.x_cm + camera.ahead_cm * forward_x,
            pose.y_cm + camera.ahead_cm * forward_y,
            camera.height_cm,
        )
        # Unit vectors along which the camera looks, and its picture's
        # right and up.
        self._ahead = (forward_x * cos, forward_y * cos, -sin)
        self._right = (right_x, right_y, 0.0)
        self._up = (forward_x * sin, forward_y * sin, cos)
        self._focal_px = FOCAL_PX * scale
        self._centre_px = (WIDTH_PX * scale / 2, HEIGHT_PX * scale / 2)

    def polygon(
        self, corners: list[tuple[float, float, float]]
    ) -> list[tuple[float, float]]:
        """Returns where a flat polygon with `corners`, in the arena's x
        and y and the height above the floor, in cm, falls in the
        picture, in pixels from its top left corner, cut off `_NEAR_CM`
        ahead of the lens. The pixels may be far outside the picture.
        """
        points = [self._seen(corner) for corner in corners]
        kept = []
        for start, end in zip(points, points[1:] + points[:1], strict=True):
            if start[2] >= _NEAR_CM:
                kept.append(start)
            if (start[2] >= _NEAR_CM) != (end[2] >= _NEAR_CM):
                f = (_NEAR_CM - start[2]) / (end[2] - start[2])
                kept.append(
                    tuple(a + f * (b - a) for a, b in zip(start, end, strict=True))
                )
        centre_x, centre_y = self._centre_px
        return [
            (centre_x + self._focal_px * x / z, centre_y - self._focal_px * y / z)
            for x, y, z in kept
        ]

    def _seen(self, point: tuple[float, float, float]) -> tuple[float, float, float]:
        """Returns `point` in the camera's frame: how far right and up of
        where it looks, and how far ahead, in cm.
        """
        offset = [p - e for p, e in zip(point, self.eye, strict=True)]
        return tuple(
            sum(o * a for o, a in zip(offset, axis, strict=True))
            for axis in (self._right, self._up, self._ahead)
        )


def _rectangle_on_floor(
    x0: float, y0: float, x1: float, y1: float
) -> list[tuple[float, float, float]]:
    return [(x0, y0, 0.0), (x1, y0, 0.0), (x1, y1, 0.0), (x0, y1, 0.0)]


def _side(
    x0: float, y0: float, x1: float, y1: float, height_cm: float
) -> list[tuple[float, float, float]]:
    """Returns the corners of an upright rectangle from the floor to
    `height_cm`, along the floor from (x0, y0) to (x1, y1).
    """
    return [(x0, y0, 0.0), (x1, y1, 0.0), (x1, y1, height_cm), (x0, y0, height_cm)]


def _mat_lines(arena: Arena):
    """Yields the corners and colour of each of the mat's lines."""
    width, depth = arena.width_cm, arena.depth_cm
    for across_x, size in ((True, width), (False, depth)):
        for at in range(_LINE_STEP_CM, math.ceil(size), _LINE_STEP_CM):
            major = at % (_LINE_STEP_CM * _MAJOR_EVERY) == 0
            half = (_MAJOR_LINE_CM if major else _MINOR_LINE_CM) / 2
            if across_x:
                corners = _rectangle_on_floor(at - half, 0, at + half, depth)
            else:
                corners = _rectangle_on_floor(0, at - half, width, at + half)
            yield corners, _MAJOR_LINE if major else _MINOR_LINE


def _lit(colour: tuple[int, int, int], normal: tuple[float, float, float]):
    """Returns `colour` as a side facing along `normal` shows it, where a
    side facing up shows it unchanged.
    """

    def light(facing: tuple[float, float, float]) -> float:
        return _AMBIENT + (1 - _AMBIENT) * max(
            0.0, sum(n * l for n, l in zip(facing, _LIGHT, strict=True))
        )

    share = min(1.0, light(normal) / light((0, 0, 1)))
    return tuple(round(c * share) for c in colour)


def _bounds(box: Obstacle) -> tuple[float, float, float, float]:
    """Returns a box's least and greatest x, then least and greatest y."""
    return (
        box.x_cm - box.width_cm / 2,
        box.x_cm + box.width_cm / 2,
        box.y_cm - box.depth_cm / 2,
        box.y_cm + box.depth_cm / 2,
    )


def _hides(a: Obstacle, b: Obstacle, eye_x: float, eye_y: float) -> bool:
    """Returns whether box `a` can hide part of box `b` from a lens at
    (`eye_x`, `eye_y`). Boxes that overlap are taken by which is nearer.

    Boxes on the floor with sides along the walls that don't overlap
    are apart along x or y. When the lens is on `a`'s side of that gap,
    a line of sight to `a` never crosses it, so `b` can't hide `a`;
    when the lens is in the gap, or the boxes are apart both ways with
    the lens on different sides, no line of sight meets both.
    """
    a_bounds, b_bounds = _bounds(a), _bounds(b)
    sides = set()
    for axis, eye in ((0, eye_x), (2, eye_y)):
        a_low, a_high = a_bounds[axis], a_bounds[axis + 1]
        b_low, b_high = b_bounds[axis], b_bounds[axis + 1]
        if a_high <= b_low:
            gap = (a_high, b_low)
            sides.add("a" if eye < gap[0] else "b" if eye > gap[1] else "neither")
        elif b_high <= a_low:
            gap = (b_high, a_low)
            sides.add("b" if eye < gap[0] else "a" if eye > gap[1] else "neither")
    if not sides:
        return _distance(a, eye_x, eye_y) < _distance(b, eye_x, eye_y)
    return sides == {"a"}


def _distance(box: Obstacle, eye_x: float, eye_y: float) -> float:
    """Returns how far it is across the floor from the lens to `box`."""
    x0, x1, y0, y1 = _bounds(box)
    return math.hypot(max(x0 - eye_x, 0, eye_x - x1), max(y0 - eye_y, 0, eye_y - y1))


def _far_to_near(
    boxes: tuple[Obstacle, ...], eye_x: float, eye_y: float
) -> list[Obstacle]:
    """Returns `boxes` in an order to draw them in, so none is drawn
    before a box it can hide (`_hides`).
    """
    left = sorted(boxes, key=lambda box: -_distance(box, eye_x, eye_y))
    ordered = []
    while left:
        # The farthest box that hides none of those left; boxes that
        # overlap could leave none, and then the farthest goes first.
        box = next(
            (
                box
                for box in left
                if not any(
                    _hides(box, other, eye_x, eye_y)
                    for other in left
                    if other is not box
                )
            ),
            left[0],
        )
        left.remove(box)
        ordered.append(box)
    return ordered


def handlers(simulation: Simulation, camera: Camera) -> dict[str, Handler]:
    """Returns the handlers for the camera's requests, by gRPC path, for
    `camera` on the robot `simulation` moves.
    """
    requests = _Handlers(simulation, camera)
    return {
        f"{_SERVICE}/openCamera": requests.open_camera,
        f"{_SERVICE}/closeCamera": requests.close_camera,
        f"{_SERVICE}/readCameraData": requests.read_camera_data,
    }


class _Handlers:
    """The camera's requests, answered as the robot answers them
    (docs/robot-behaviour.md › Camera). What the robot does once a
    client closes the camera isn't known: here, it can be read while
    any opening isn't closed.
    """

    def __init__(self, simulation: Simulation, camera: Camera) -> None:
        self._simulation = simulation
        self._camera = camera
        # The robot numbers each opening, from 1.
        self._client_ids = itertools.count(1)
        # The openings not yet closed.
        self._open: set[int] = set()
        self._lock = threading.Lock()

    def open_camera(self, request: Message, context) -> Message:
        with self._lock:
            client_id = next(self._client_ids)
            self._open.add(client_id)
        return vision_pb2.OpenCameraResponse(clientId=client_id)

    def close_camera(self, request: Message, context) -> Message:
        with self._lock:
            self._open.discard(request.clientId)
        return vision_pb2.CommonResponse()

    def read_camera_data(self, request: Message, context) -> Message:
        with self._lock:
            is_open = bool(self._open)
        if not is_open:
            return vision_pb2.ReadCameraDataResponse(code=-1, msg="failed")
        jpeg = picture(
            self._simulation.arena, self._simulation.snapshot().pose, self._camera
        )
        return vision_pb2.ReadCameraDataResponse(
            code=0,
            msg="success",
            nDataLen=len(jpeg),
            pdata=base64.b64encode(jpeg).decode("ascii"),
        )
