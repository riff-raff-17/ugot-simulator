"""The robot's camera: where it sits, the pictures it takes of the arena,
where props, tracks, tags, faces, hands, text and bodies show in them,
and the handlers for its requests.

The pictures programs get are drawn in Python, by the simulator; the
view draws its own (ADR-0022). Flat-shaded polygons, and the pictures
on cards (`card_pictures`), far ones first,
in the robot's picture size and JPEG format, through its calibration
(docs/robot-behaviour.md › Camera). The camera is ideal, as motion is
(ADR-0003): no noise, blur or lens distortion. Its answers, and vision's,
come as late as the robot's (`Pace`).
"""

from __future__ import annotations

import base64
import io
import itertools
import math
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from PIL import Image, ImageDraw
from ugot.grpc_pb import vision_pb2

from ugot_simulator import card_pictures
from ugot_simulator.arena import (
    CARD_CELLS,
    SAME_CM,
    TAG_CELLS,
    TRACK_CM,
    Arena,
    Body,
    Card,
    Face,
    Hand,
    Obstacle,
    Pose,
    Prop,
    Tag,
    Text,
)

if TYPE_CHECKING:
    from ugot_simulator.fake_robot import Handler
    from ugot_simulator.registered_faces import RegisteredFaces
    from ugot_simulator.simulation import Simulation

# The robot's picture, in pixels, and its focal length, in pixels, with
# the optical centre at the picture's centre.
WIDTH_PX = 640
HEIGHT_PX = 480
FOCAL_PX = 456

# The robot's JPEG (docs/robot-behaviour.md › Pictures), as near as
# Pillow's settings come: its quality 20 rounds the tables to the
# nearest rather than down. Copying the robot's tables instead would
# change nothing a program sees.
_JPEG_QUALITY = 20
_JPEG_SUBSAMPLING = "4:2:2"

# Pictures are drawn this many times larger, then scaled down, which
# smooths the edges Pillow leaves jagged.
_SUPERSAMPLE = 2
# How near the lens anything is drawn, in cm: polygons are cut off there.
_NEAR_CM = 1.0
# How many corners a ball's outline is drawn with, and the round of
# track where its straight pieces meet.
_BALL_CORNERS = 48
_TRACK_JOIN_CORNERS = 16

# The view's colours, so a picture looks like the view: `COLOURS` in
# view/arena.js, and the scene's background in view/view.js.
_BACKGROUND = (0xDD, 0xE3, 0xEA)
_MAT = (0xF4, 0xF1, 0xE8)
_MINOR_LINE = (0xD8, 0xD3, 0xC4)
_MAJOR_LINE = (0x9C, 0x95, 0x83)
_WALL = (0x8F, 0xA3, 0xB8)
_BOX = (0xA8, 0xA1, 0x96)
_TRACK = (0x22, 0x22, 0x22)
_CARD = (0xFA, 0xFA, 0xFA)
_TAG = (0x11, 0x11, 0x11)
# Each of `arena.PROP_COLOURS`, as `PROP_COLOURS` in view/arena.js.
_PROP = {
    "red": (0xE5, 0x39, 0x35),
    "orange": (0xFB, 0x8C, 0x00),
    "yellow": (0xFD, 0xD8, 0x35),
    "green": (0x43, 0xA0, 0x47),
    "blue": (0x1E, 0x88, 0xE5),
    "purple": (0x8E, 0x24, 0xAA),
}
# The mat's lines, as view/arena.js's `matTexture` draws them: one every
# `_LINE_STEP_CM`, every `_MAJOR_EVERY`th heavier, and their widths in cm.
_LINE_STEP_CM = 10
_MAJOR_EVERY = 5
_MINOR_LINE_CM = 0.375
_MAJOR_LINE_CM = 0.75

# The direction towards the light on the arena: from above, on the +x
# and -y side, as a unit vector; and the share of a colour lit
# whichever way a side faces.
_LIGHT = (0.3506, -0.5009, 0.7913)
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


class Pace:
    """Holds back the camera's and vision's answers so each goes out its
    time after its request came, as the robot's do, however long working
    it out took (ADR-0027), and a model just loaded until it's ready
    (ADR-0030); and audio's, by the robot's delays (ADR-0037). Unpaced,
    they go out at once, and models are ready at once.

    `clock` and `sleep` are in seconds, as `time.perf_counter` and
    `time.sleep` are. Not `time.monotonic`, which on Windows before
    Python 3.13 moves in 15.6 ms steps and would send answers up to that
    much early.
    """

    def __init__(
        self,
        paced: bool = True,
        clock: Callable[[], float] = time.perf_counter,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._paced = paced
        self._clock = clock
        self._sleep = sleep
        # Whether the next load is a program's first: the simulator's
        # first load counts as one.
        self._first_load = True
        self._lock = threading.Lock()

    @property
    def paced(self) -> bool:
        """Whether answers go out as late as the robot's."""
        return self._paced

    def now(self) -> float:
        """Returns when a request comes, for `answer` and `ready_s`."""
        return self._clock()

    def answer(self, came_s: float, answer_s: float) -> None:
        """Returns `answer_s` after `came_s`, a time from `now`, or at
        once if that's past or this is unpaced.
        """
        left_s = came_s + answer_s - self._clock()
        if self._paced and left_s > 0:
            self._sleep(left_s)

    def start_program(self) -> None:
        """Makes the next `ready_s` a program's first load's."""
        with self._lock:
            self._first_load = True

    def ready_s(self, came_s: float, first_s: float, later_s: float) -> float:
        """Returns when a model loaded by a request that came at `came_s`,
        a time from `now`, is ready: `first_s` after it for the first
        load since `start_program`, `later_s` for the others, or
        `came_s` itself if this is unpaced.
        """
        with self._lock:
            first, self._first_load = self._first_load, False
        if not self._paced:
            return came_s
        return came_s + (first_s if first else later_s)


# How long after its request the camera's picture comes, in seconds: the
# robot's median over Wi-Fi, for reads 0.05 to 1 s apart, to the nearest
# 10 ms (docs/robot-behaviour.md › Pictures).
PICTURE_S = 0.02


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
    the arena, and in no obstacle, prop or card.
    """
    view = _View(pose, camera, _SUPERSAMPLE)
    image = Image.new(
        "RGB", (WIDTH_PX * _SUPERSAMPLE, HEIGHT_PX * _SUPERSAMPLE), _BACKGROUND
    )
    canvas = ImageDraw.Draw(image)

    def fill(corners: list[tuple[float, float, float]], colour) -> None:
        if isinstance(colour, Image.Image):
            _paste(image, view, corners, colour)
            return
        points = view.polygon(corners)
        if len(points) >= 3:
            canvas.polygon(points, fill=colour)

    # Nothing on the mat hides a wall from a lens inside the arena, and
    # the walls' inner sides don't hide each other, so the mat, its
    # lines, its tracks and the walls can be drawn first, in that order.
    width, depth = arena.width_cm, arena.depth_cm
    fill(_rectangle_on_floor(0, 0, width, depth), _MAT)
    for corners, colour in _mat_lines(arena):
        fill(corners, colour)
    for corners in _track_shapes(arena):
        fill(corners, _TRACK)
    height = arena.wall_height_cm
    for corners, normal in (
        (_side(0, 0, width, 0, height), (0, 1, 0)),
        (_side(width, depth, 0, depth, height), (0, -1, 0)),
        (_side(0, depth, 0, 0, height), (1, 0, 0)),
        (_side(width, 0, width, depth, height), (-1, 0, 0)),
    ):
        fill(corners, _lit(_WALL, normal))

    def colour(thing: Obstacle | Prop | Card, normal: tuple[float, float, float]):
        if isinstance(thing, Prop):
            return _lit(_PROP[thing.colour], normal)
        return _lit(_CARD if isinstance(thing, Card) else _BOX, normal)

    def face(card: Card):
        normal = (*card.facing(), 0)
        if isinstance(card.picture, Tag):
            black = _lit(_TAG, normal)
            for corners in _tag_shapes(card):
                yield corners, black
        else:
            # Its white lit as a plain card's is.
            share = _lit(_CARD, normal)[0] / 255
            shown = card_pictures.picture(card.picture).point(
                lambda value: round(value * share)
            )
            yield picture_corners(card), shown

    _draw_things(fill, view, arena, colour, face)
    return image.reduce(_SUPERSAMPLE)


@dataclass(frozen=True)
class Seen:
    """A prop that shows in a picture, and where."""

    prop: Prop
    # The least rectangle that holds every pixel of it that shows: its
    # left and top, in pixels from the picture's top left corner, and
    # its width and height, in pixels.
    box: tuple[int, int, int, int]


def seen_props(arena: Arena, pose: Pose, camera: Camera) -> list[Seen]:
    """Returns each prop of `arena` that shows in the picture `camera`
    takes on a robot at `pose`, past the obstacles, props and cards that
    hide parts of it, in the order of `arena.props` (ADR-0016). Requires what
    `draw` requires, and at most `arena.MAX_PROPS_OR_CARDS` props.
    """
    view = _View(pose, camera, 1)
    # Each pixel is the number of the prop it shows, from 1, or 0.
    ids = Image.new("L", (WIDTH_PX, HEIGHT_PX), 0)
    canvas = ImageDraw.Draw(ids)
    numbers = {id(prop): number for number, prop in enumerate(arena.props, 1)}

    def fill(corners: list[tuple[float, float, float]], number: int) -> None:
        points = view.polygon(corners)
        if len(points) >= 3:
            canvas.polygon(points, fill=number)

    _draw_things(fill, view, arena, lambda thing, _: numbers.get(id(thing), 0))
    seen = []
    for prop in arena.props:
        number = numbers[id(prop)]
        bounds = ids.point(lambda value, n=number: 255 if value == n else 0).getbbox()
        if bounds is not None:
            left, top, right, bottom = bounds
            seen.append(Seen(prop, (left, top, right - left, bottom - top)))
    return seen


def seen_tracks(arena: Arena, pose: Pose, camera: Camera, scale: float) -> Image.Image:
    """Returns where `arena`'s tracks show, past the obstacles, props
    and cards that hide parts of them, in the picture `camera` takes on a robot at
    `pose`, `scale` times the robot's size: an image, each pixel 255
    where a track shows and 0 elsewhere. Requires what `draw` requires.
    """
    view = _View(pose, camera, scale)
    image = Image.new("L", (round(WIDTH_PX * scale), round(HEIGHT_PX * scale)), 0)
    canvas = ImageDraw.Draw(image)

    def fill(corners: list[tuple[float, float, float]], value: int) -> None:
        points = view.polygon(corners)
        if len(points) >= 3:
            canvas.polygon(points, fill=value)

    for corners in _track_shapes(arena):
        fill(corners, 255)
    _draw_things(fill, view, arena, lambda thing, normal: 0)
    return image


def seen_tags(arena: Arena, pose: Pose, camera: Camera) -> list[Card]:
    """Returns each tag card of `arena` whose tag's black square
    (`tag_square`) shows whole in the picture `camera` takes on a robot
    at `pose`, as `_seen_whole` takes it, in the order of `arena.cards`.
    Requires what `_seen_whole` requires.
    """
    return _seen_whole(arena, pose, camera, Tag, tag_square)


def seen_faces(arena: Arena, pose: Pose, camera: Camera) -> list[Card]:
    """Returns each face card of `arena` whose face's box (`face_box`)
    shows whole in the picture `camera` takes on a robot at `pose`, as
    `_seen_whole` takes it, in the order of `arena.cards`. Requires what
    `_seen_whole` requires.
    """
    return _seen_whole(arena, pose, camera, Face, face_box)


def seen_hands(arena: Arena, pose: Pose, camera: Camera) -> list[Card]:
    """Returns each hand card of `arena` whose hands' box (`hand_box`)
    shows whole in the picture `camera` takes on a robot at `pose`, as
    `_seen_whole` takes it, in the order of `arena.cards`. Requires what
    `_seen_whole` requires.
    """
    return _seen_whole(arena, pose, camera, Hand, hand_box)


def seen_texts(arena: Arena, pose: Pose, camera: Camera) -> list[Card]:
    """Returns each text card of `arena` whose text's box (`text_box`)
    shows whole in the picture `camera` takes on a robot at `pose`, as
    `_seen_whole` takes it, in the order of `arena.cards`. Requires what
    `_seen_whole` requires.
    """
    return _seen_whole(arena, pose, camera, Text, text_box)


def seen_bodies(arena: Arena, pose: Pose, camera: Camera) -> list[tuple[Card, int]]:
    """Returns each body card of `arena` whose face is towards the lens of
    `camera` on a robot at `pose`, with how many of its `body_joints`
    show: in the picture, with nothing in front. In the order of
    `arena.cards`. Requires what `_seen_whole` requires.
    """
    view = _View(pose, camera, 1)
    numbers = {
        id(card): number
        for number, card in enumerate(arena.cards, 1)
        if isinstance(card.picture, Body) and _faces(card, view.eye)
    }
    if not numbers:
        return []
    ids = Image.new("L", (WIDTH_PX, HEIGHT_PX), 0)
    canvas = ImageDraw.Draw(ids)

    def fill(corners: list[tuple[float, float, float]], number: int) -> None:
        points = view.polygon(corners)
        if len(points) >= 3:
            canvas.polygon(points, fill=number)

    def face(card: Card):
        if id(card) in numbers:
            yield picture_corners(card), numbers[id(card)]

    _draw_things(fill, view, arena, lambda thing, normal: 0, face)
    seen = []
    for card in arena.cards:
        if id(card) not in numbers:
            continue
        points = [view.point(joint) for joint in body_joints(card)]
        shown = sum(
            in_picture(point)
            and ids.getpixel((int(point[0]), int(point[1]))) == numbers[id(card)]
            for point in points
        )
        seen.append((card, shown))
    return seen


def in_picture(point: tuple[float, float] | None) -> bool:
    """Returns whether `point`, as `where_shown` gives it, is in the
    picture.
    """
    return point is not None and 0 <= point[0] < WIDTH_PX and 0 <= point[1] < HEIGHT_PX


def _seen_whole(
    arena: Arena,
    pose: Pose,
    camera: Camera,
    kind: type[Tag | Face | Hand | Text],
    box: Callable[[Card], list[tuple[float, float, float]]],
) -> list[Card]:
    """Returns each card of `arena` showing a `kind` whose `box`, a
    rectangle on its face, shows whole in the picture `camera` takes on
    a robot at `pose`: its face towards the lens, all of it in the
    picture, and nothing in front of any of it. In the order of
    `arena.cards`. Requires what `draw` requires, and at most
    `arena.MAX_PROPS_OR_CARDS` cards.
    """
    view = _View(pose, camera, 1)
    numbers = {id(card): number for number, card in enumerate(arena.cards, 1)}
    # Each card whose box is all in the picture, with how many pixels it
    # fills drawn alone.
    whole: dict[int, tuple[Card, int]] = {}
    for card in arena.cards:
        if not (isinstance(card.picture, kind) and _faces(card, view.eye)):
            continue
        points = [view.point(corner) for corner in box(card)]
        if not all(
            point is not None
            and 0 <= point[0] <= WIDTH_PX
            and 0 <= point[1] <= HEIGHT_PX
            for point in points
        ):
            continue
        alone = Image.new("1", (WIDTH_PX, HEIGHT_PX), 0)
        ImageDraw.Draw(alone).polygon(points, fill=1)
        whole[numbers[id(card)]] = (card, alone.histogram()[1])
    if not whole:
        return []
    ids = Image.new("L", (WIDTH_PX, HEIGHT_PX), 0)
    canvas = ImageDraw.Draw(ids)

    def fill(corners: list[tuple[float, float, float]], number: int) -> None:
        points = view.polygon(corners)
        if len(points) >= 3:
            canvas.polygon(points, fill=number)

    def face(card: Card):
        if isinstance(card.picture, kind):
            yield box(card), numbers[id(card)]

    _draw_things(fill, view, arena, lambda thing, normal: 0, face)
    shown = ids.histogram()
    return [card for number, (card, pixels) in whole.items() if shown[number] == pixels]


def lens(pose: Pose, camera: Camera) -> tuple[tuple[float, float, float], ...]:
    """Returns where `camera`'s lens is on a robot at `pose`, in the
    arena's x and y and the height above the floor, in cm, then the unit
    vectors its picture's right and up, and where it looks, point along.
    """
    view = _View(pose, camera, 1)
    return view.eye, view.right, view.up, view.ahead


def where_shown(
    pose: Pose, camera: Camera, point: tuple[float, float, float]
) -> tuple[float, float] | None:
    """Returns where `point`, in the arena's x and y and the height
    above the floor, in cm, falls in the picture `camera` takes on a
    robot at `pose`, in pixels from its top left corner, whether or not
    that's in the picture or hidden; `None` if it's less than
    `_NEAR_CM` ahead of the lens.
    """
    return _View(pose, camera, 1).point(point)


def _track_shapes(arena: Arena):
    """Yields the corners of each polygon on the floor that `arena`'s
    tracks are drawn with: a rectangle for each straight piece, square at
    its ends, and a round where two or more pieces meet.
    """
    half = TRACK_CM / 2
    ends: dict[tuple[float, float], int] = {}
    for track in arena.tracks:
        for (x0, y0), (x1, y1) in itertools.pairwise(track.points):
            length = math.hypot(x1 - x0, y1 - y0)
            # Half the tape's width, square to the piece.
            across_x, across_y = (y0 - y1) / length * half, (x1 - x0) / length * half
            yield [
                (x0 + across_x, y0 + across_y, 0.0),
                (x1 + across_x, y1 + across_y, 0.0),
                (x1 - across_x, y1 - across_y, 0.0),
                (x0 - across_x, y0 - across_y, 0.0),
            ]
            for point in ((x0, y0), (x1, y1)):
                ends[point] = ends.get(point, 0) + 1
    for (x, y), count in ends.items():
        if count >= 2:
            yield [
                (
                    x + half * math.cos(2 * math.pi * corner / _TRACK_JOIN_CORNERS),
                    y + half * math.sin(2 * math.pi * corner / _TRACK_JOIN_CORNERS),
                    0.0,
                )
                for corner in range(_TRACK_JOIN_CORNERS)
            ]


def tag_square(card: Card) -> list[tuple[float, float, float]]:
    """Returns the corners of `card`'s tag's black square, in the arena's
    x and y and the height above the floor, in cm: top left, top right,
    bottom right and bottom left, as seen from in front. Requires a tag
    card.
    """
    assert isinstance(card.picture, Tag)
    half = card.picture.tag_cm / 2
    middle = card.height_cm() / 2
    return [
        card.face_point(-half, middle + half),
        card.face_point(half, middle + half),
        card.face_point(half, middle - half),
        card.face_point(-half, middle - half),
    ]


def face_box(card: Card) -> list[tuple[float, float, float]]:
    """Returns the corners of the box around `card`'s face, on its face
    (`card_pictures.face_box`), ordered as `tag_square`'s. Requires a
    face card.
    """
    assert isinstance(card.picture, Face)
    left, top, right, bottom = card_pictures.face_box()
    return [
        _on_picture(card, left, top),
        _on_picture(card, right, top),
        _on_picture(card, right, bottom),
        _on_picture(card, left, bottom),
    ]


def hand_box(card: Card) -> list[tuple[float, float, float]]:
    """Returns the corners of the box around `card`'s hands, on its face
    (`card_pictures.hand_box`), ordered as `tag_square`'s. Requires a
    hand card.
    """
    assert isinstance(card.picture, Hand)
    left, top, right, bottom = card_pictures.hand_box(card.picture.gesture)
    return [
        _on_picture(card, left, top),
        _on_picture(card, right, top),
        _on_picture(card, right, bottom),
        _on_picture(card, left, bottom),
    ]


def hand_keypoints(card: Card) -> list[list[tuple[float, float, float]]]:
    """Returns where the key points of each of `card`'s hands are on its
    face, in the order `card_pictures.hand_keypoints` gives them, in the
    arena's x and y and the height above the floor, in cm. Requires a
    hand card.
    """
    assert isinstance(card.picture, Hand)
    return [
        [_on_picture(card, across, down) for across, down in hand]
        for hand in card_pictures.hand_keypoints(card.picture.gesture)
    ]


def text_box(card: Card) -> list[tuple[float, float, float]]:
    """Returns the corners of the box around `card`'s text, on its face
    (`card_pictures.text_box`), ordered as `tag_square`'s. Requires a
    text card.
    """
    assert isinstance(card.picture, Text)
    return _rectangle(card, card_pictures.text_box(card.picture.lines))


def text_capitals(card: Card) -> list[list[tuple[float, float, float]]]:
    """Returns the corners of each of `card`'s lines' capitals, from their
    tops to the baseline and from the line's first letter to its last, on
    its face (`card_pictures.text_lines`), top line first, each ordered as
    `tag_square`'s. Requires a text card.
    """
    assert isinstance(card.picture, Text)
    return [
        _rectangle(card, (line.box[0], line.capitals[0], line.box[2], line.capitals[1]))
        for line in card_pictures.text_lines(card.picture.lines)
    ]


def body_joints(card: Card) -> list[tuple[float, float, float]]:
    """Returns where the person's points (`card_pictures.body_joints`) are
    on `card`'s face, in the arena's x and y and the height above the
    floor, in cm. Requires a body card.
    """
    assert isinstance(card.picture, Body)
    return [
        _on_picture(card, across, down)
        for across, down in card_pictures.body_joints(card.picture.posture)
    ]


def _rectangle(
    card: Card, box: tuple[float, float, float, float]
) -> list[tuple[float, float, float]]:
    """Returns the corners of `box` on `card`'s face, its left, top, right
    and bottom as shares of its picture's width and height, ordered as
    `tag_square`'s.
    """
    left, top, right, bottom = box
    return [
        _on_picture(card, left, top),
        _on_picture(card, right, top),
        _on_picture(card, right, bottom),
        _on_picture(card, left, bottom),
    ]


def _on_picture(card: Card, across: float, down: float) -> tuple[float, float, float]:
    """Returns the point on `card`'s face `across` its picture's width
    from its left and `down` its height from its top, as seen from in
    front, in the arena's x and y and the height above the floor, in cm.
    """
    return card.face_point(
        (across - 0.5) * card.width_cm(), (1 - down) * card.height_cm()
    )


def _tag_shapes(card: Card):
    """Yields the corners of each rectangle `card`'s tag's black cells
    are drawn with, a run of them along a row. Requires a tag card.
    """
    tag = card.picture
    assert isinstance(tag, Tag)
    cell = tag.tag_cm / TAG_CELLS
    # The black square's left edge, from the face's middle, and its top.
    left = -tag.tag_cm / 2
    top = card.height_cm() - (CARD_CELLS - TAG_CELLS) / 2 * cell
    for row, cells in enumerate(tag.cells()):
        upper, lower = top - row * cell, top - (row + 1) * cell
        column = 0
        for colour, run in itertools.groupby(cells):
            length = len(list(run))
            if colour == "#":
                x0, x1 = left + column * cell, left + (column + length) * cell
                yield [
                    card.face_point(x0, upper),
                    card.face_point(x1, upper),
                    card.face_point(x1, lower),
                    card.face_point(x0, lower),
                ]
            column += length


def picture_corners(card: Card) -> list[tuple[float, float, float]]:
    """Returns the corners of `card`'s face, all of which its picture
    fills, in the arena's x and y and the height above the floor, in cm:
    top left, top right, bottom right and bottom left, as seen from in
    front.
    """
    half = card.width_cm() / 2
    top = card.height_cm()
    return [
        card.face_point(-half, top),
        card.face_point(half, top),
        card.face_point(half, 0),
        card.face_point(-half, 0),
    ]


def _paste(
    image: Image.Image,
    view: _View,
    corners: list[tuple[float, float, float]],
    picture: Image.Image,
) -> None:
    """Pastes `picture` into `image`, which `view` projects to, warped to
    fill the flat rectangle with `corners`, ordered as `picture_corners`
    orders them. Pastes nothing if a corner is less than `_NEAR_CM` ahead
    of the lens: what's drawn under it shows instead.
    """
    points = [view.point(corner) for corner in corners]
    if any(point is None for point in points):
        return
    xs = [x for x, _ in points]
    ys = [y for _, y in points]
    left, top = max(0, math.floor(min(xs))), max(0, math.floor(min(ys)))
    right = min(image.width, math.ceil(max(xs)))
    bottom = min(image.height, math.ceil(max(ys)))
    if right <= left or bottom <= top:
        return
    placed = [(x - left, y - top) for x, y in points]
    width, height = picture.size
    warped = picture.transform(
        (right - left, bottom - top),
        Image.Transform.PERSPECTIVE,
        _perspective(placed, [(0, 0), (width, 0), (width, height), (0, height)]),
        Image.Resampling.BILINEAR,
        # Edge pixels blend in what's past the picture's edge: its own
        # border's colour, not the default black, which would line it.
        fillcolor=picture.getpixel((0, 0)),
    )
    mask = Image.new("L", warped.size, 0)
    ImageDraw.Draw(mask).polygon(placed, fill=255)
    image.paste(warped, (left, top), mask)


def _perspective(
    to: list[tuple[float, float]], source: list[tuple[float, float]]
) -> tuple[float, ...]:
    """Returns the 8 coefficients `Image.Transform.PERSPECTIVE` takes to
    map each of the 4 points in `to` to the one in `source` at its index.
    """
    # Each pair of points gives two rows of x' (g x + h y + 1) = a x + b y
    # + c, and the same for y', solved by Gauss-Jordan elimination.
    rows = []
    for (x, y), (u, v) in zip(to, source, strict=True):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    for column in range(8):
        pivot = max(range(column, 8), key=lambda row: abs(rows[row][column]))
        rows[column], rows[pivot] = rows[pivot], rows[column]
        divisor = rows[column][column]
        rows[column] = [value / divisor for value in rows[column]]
        for row in range(8):
            if row != column:
                factor = rows[row][column]
                rows[row] = [
                    a - factor * b for a, b in zip(rows[row], rows[column], strict=True)
                ]
    return tuple(row[8] for row in rows)


def _faces(card: Card, eye: tuple[float, float, float]) -> bool:
    """Returns whether `card`'s face is towards a lens at `eye`."""
    facing_x, facing_y = card.facing()
    face_x, face_y, _ = card.face_point(0, 0)
    return (eye[0] - face_x) * facing_x + (eye[1] - face_y) * facing_y > 0


def _draw_things(fill, view: _View, arena: Arena, colour, face=None) -> None:
    """Draws those of `arena`'s obstacles, props and cards that
    `_may_show`, far ones first, with `fill(corners, value)`, which
    `_View.polygon` projects. Each side's
    value is `colour(thing, normal)`, for the thing and the unit vector
    its side faces along. When a card's face is towards the lens, `face`,
    if given, yields what's drawn over it: corners on the face and their
    value.
    """
    eye_x, eye_y, eye_z = view.eye
    things = [
        (thing, box)
        for thing, box in (
            [(box, box) for box in arena.obstacles]
            + [(prop, prop.footprint()) for prop in arena.props]
            + [(card, card.footprint()) for card in arena.cards]
        )
        if _may_show(view, box)
    ]
    for thing, box in _far_to_near(things, eye_x, eye_y):
        if isinstance(thing, Prop) and thing.shape == "ball":
            fill(_ball_outline(thing, view.eye), colour(thing, (0, 0, 1)))
            continue
        x0, x1, y0, y1 = _bounds(box)
        h = box.height_cm
        # The sides facing the lens; a box's sides don't hide each other.
        if eye_x < x0:
            fill(_side(x0, y1, x0, y0, h), colour(thing, (-1, 0, 0)))
        if eye_x > x1:
            fill(_side(x1, y0, x1, y1, h), colour(thing, (1, 0, 0)))
        if eye_y < y0:
            fill(_side(x0, y0, x1, y0, h), colour(thing, (0, -1, 0)))
        if eye_y > y1:
            fill(_side(x1, y1, x0, y1, h), colour(thing, (0, 1, 0)))
        if eye_z > h:
            fill(
                [(x0, y0, h), (x1, y0, h), (x1, y1, h), (x0, y1, h)],
                colour(thing, (0, 0, 1)),
            )
        if isinstance(thing, Card) and face is not None and _faces(thing, view.eye):
            for corners, value in face(thing):
                fill(corners, value)


def _ball_outline(
    ball: Prop, eye: tuple[float, float, float]
) -> list[tuple[float, float, float]]:
    """Returns corners around a ball's outline seen from `eye`: the
    circle where lines of sight from `eye` touch it. Requires `eye` to be
    outside it.
    """
    radius = ball.size_cm / 2
    centre = (ball.x_cm, ball.y_cm, radius)
    to_eye = [e - c for e, c in zip(eye, centre, strict=True)]
    distance = math.sqrt(sum(v * v for v in to_eye))
    axis = [v / distance for v in to_eye]
    # The circle's centre and radius.
    middle = [c + a * radius**2 / distance for c, a in zip(centre, axis, strict=True)]
    circle = radius * math.sqrt(1 - (radius / distance) ** 2)
    # Two unit vectors square to the axis and each other: one as near
    # up as the axis leaves, and one level.
    up = (0.0, 0.0, 1.0) if abs(axis[2]) < 0.9 else (1.0, 0.0, 0.0)
    along = sum(a * u for a, u in zip(axis, up, strict=True))
    upward = _unit([u - along * a for u, a in zip(up, axis, strict=True)])
    across = _cross(axis, upward)
    corners = []
    for corner in range(_BALL_CORNERS):
        angle = 2 * math.pi * corner / _BALL_CORNERS
        cos, sin = math.cos(angle) * circle, math.sin(angle) * circle
        corners.append(
            tuple(
                m + cos * a + sin * u
                for m, a, u in zip(middle, across, upward, strict=True)
            )
        )
    return corners


def _cross(a, b) -> tuple[float, float, float]:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _unit(vector) -> tuple[float, float, float]:
    length = math.sqrt(sum(c * c for c in vector))
    return tuple(c / length for c in vector)


class _View:
    """Where points in the arena fall in a picture `scale` times the
    robot's, from a camera on a robot at a pose.
    """

    def __init__(self, pose: Pose, camera: Camera, scale: float) -> None:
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
        self.ahead = (forward_x * cos, forward_y * cos, -sin)
        self.right = (right_x, right_y, 0.0)
        self.up = (forward_x * sin, forward_y * sin, cos)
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
        return [self._projected(seen) for seen in kept]

    def reaches(self, points: list[tuple[float, float]]) -> bool:
        """Returns whether the least rectangle round `points`, as
        `polygon` returns them, reaches into the picture, or to within
        a pixel of it: a polygon's edge is drawn in the pixels it
        rounds to.
        """
        if not points:
            return False
        xs, ys = zip(*points, strict=True)
        width_px, height_px = (2 * centre for centre in self._centre_px)
        return (
            max(xs) >= -1
            and min(xs) <= width_px + 1
            and max(ys) >= -1
            and min(ys) <= height_px + 1
        )

    def point(self, point: tuple[float, float, float]) -> tuple[float, float] | None:
        """Returns where `point` falls in the picture, as `polygon` does,
        or `None` if it's less than `_NEAR_CM` ahead of the lens.
        """
        seen = self._seen(point)
        return self._projected(seen) if seen[2] >= _NEAR_CM else None

    def _projected(self, seen: tuple[float, float, float]) -> tuple[float, float]:
        """Returns where a point `_seen` returned falls in the picture."""
        x, y, z = seen
        centre_x, centre_y = self._centre_px
        return centre_x + self._focal_px * x / z, centre_y - self._focal_px * y / z

    def _seen(self, point: tuple[float, float, float]) -> tuple[float, float, float]:
        """Returns `point` in the camera's frame: how far right and up of
        where it looks, and how far ahead, in cm.
        """
        offset = [p - e for p, e in zip(point, self.eye, strict=True)]
        return tuple(
            sum(o * a for o, a in zip(offset, axis, strict=True))
            for axis in (self.right, self.up, self.ahead)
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


def _may_show(view: _View, box: Obstacle) -> bool:
    """Returns whether any of `box`, or of what's inside it, may fall in
    `view`'s picture: whether its sides, as `_View.polygon` places them,
    do as `_View.reaches` says. It errs towards `True`: a box that
    doesn't show may pass.
    """
    x0, x1, y0, y1 = _bounds(box)
    h = box.height_cm
    return view.reaches(
        [
            point
            for corners in (
                _side(x0, y1, x0, y0, h),
                _side(x1, y0, x1, y1, h),
                _side(x0, y0, x1, y0, h),
                _side(x1, y1, x0, y1, h),
            )
            for point in view.polygon(corners)
        ]
    )


def _hides(a: Obstacle, b: Obstacle, eye_x: float, eye_y: float) -> bool:
    """Returns whether box `a` can hide part of box `b` from a lens at
    (`eye_x`, `eye_y`). Boxes that overlap are taken by which is nearer;
    ones that touch, within `SAME_CM`, don't overlap.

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
        if a_high <= b_low + SAME_CM:
            gap = (a_high, b_low)
            sides.add("a" if eye < gap[0] else "b" if eye > gap[1] else "neither")
        elif b_high <= a_low + SAME_CM:
            gap = (b_high, a_low)
            sides.add("b" if eye < gap[0] else "a" if eye > gap[1] else "neither")
    if not sides:
        return _distance(a, eye_x, eye_y) < _distance(b, eye_x, eye_y)
    return sides == {"a"}


def _distance(box: Obstacle, eye_x: float, eye_y: float) -> float:
    """Returns how far it is across the floor from the lens to `box`."""
    x0, x1, y0, y1 = _bounds(box)
    return math.hypot(max(x0 - eye_x, 0, eye_x - x1), max(y0 - eye_y, 0, eye_y - y1))


def _far_to_near(things: list[tuple], eye_x: float, eye_y: float) -> list[tuple]:
    """Returns `things`, each a thing and the box that holds it, in an
    order to draw them in, so none is drawn before one whose box can
    hide its box (`_hides`). What's inside a box can hide only what its
    box can, so this holds for balls in their footprints too. Requires
    `things` that `_may_show`: boxes ringed round the lens each hide the
    next, and no order suits them all.
    """
    left = sorted(things, key=lambda thing: -_distance(thing[1], eye_x, eye_y))
    ordered = []
    while left:
        # The farthest box that hides none of those left, or the
        # farthest, should each hide another.
        thing = next(
            (
                thing
                for thing in left
                if not any(
                    _hides(thing[1], other[1], eye_x, eye_y)
                    for other in left
                    if other is not thing
                )
            ),
            left[0],
        )
        left.remove(thing)
        ordered.append(thing)
    return ordered


def handlers(
    simulation: Simulation, camera: Camera, pace: Pace, faces: RegisteredFaces
) -> dict[str, Handler]:
    """Returns the handlers for the camera's requests, by gRPC path, for
    `camera` on the robot `simulation` moves, answering pictures at `pace`,
    each kept in `faces` (`RegisteredFaces.sent`).
    """
    requests = _Handlers(simulation, camera, pace, faces)
    return {
        f"{_SERVICE}/openCamera": requests.open_camera,
        f"{_SERVICE}/closeCamera": requests.close_camera,
        f"{_SERVICE}/readCameraData": requests.read_camera_data,
    }


class _Handlers:
    """The camera's requests, answered as the robot answers them
    (docs/robot-behaviour.md › Pictures). What the robot does once a
    client closes the camera isn't known: here, it can be read while
    any opening isn't closed.
    """

    def __init__(
        self,
        simulation: Simulation,
        camera: Camera,
        pace: Pace,
        faces: RegisteredFaces,
    ) -> None:
        self._simulation = simulation
        self._camera = camera
        self._pace = pace
        self._faces = faces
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
        came_s = self._pace.now()
        with self._lock:
            is_open = bool(self._open)
        if not is_open:
            return vision_pb2.ReadCameraDataResponse(code=-1, msg="failed")
        arena, pose = self._simulation.arena_and_pose()
        jpeg = picture(arena, pose, self._camera)
        self._faces.sent(jpeg, arena, pose)
        self._pace.answer(came_s, PICTURE_S)
        return vision_pb2.ReadCameraDataResponse(
            code=0,
            msg="success",
            nDataLen=len(jpeg),
            pdata=base64.b64encode(jpeg).decode("ascii"),
        )
