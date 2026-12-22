"""The pictures printed on cards other than tags, drawn once each with
Pillow: programs' pictures paste them where the card shows, and the view
gets the same image from the view server (ADR-0032). `png` draws tags
too, for the view's editor alone.

A face card shows a drawn person's head and shoulders, in flat shapes,
in units where the face is 100 wide from ear to ear and the card
`_CARD_UNITS` square.

A hand card shows a life-size right hand, palm to the camera unless its
gesture is seen from the side, or two hands making a heart, in flat
shapes, in cm. Each hand is built as the 21 key points gesture
recognition reports, in the robot's order: the wrist, then the thumb,
index, middle, ring and little finger, each from its base to its tip
(docs/robot-behaviour.md › Gestures); and drawn round them, so the key
points are where the drawing puts them.

A text card shows its lines, centred, in Pillow's own font, measured in
its capitals' heights.

A body card shows a drawn person, head to feet, in flat shapes, in units
where they're 100 tall standing. It's drawn round the 18 points pose
recognition reports, in the robot's order
(docs/robot-behaviour.md › Pose), so the points are where the drawing
puts them (ADR-0039).
"""

import io
import itertools
import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import cache
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFont

from ugot_simulator.arena import (
    BODY_CARD_PER_BODY,
    CARD_CELLS,
    DEFAULT_FACE_CM,
    DEFAULT_TAG_CM,
    FACE_CARD_PER_FACE,
    HAND_CARD_CM,
    TAG_CELLS,
    TEXT_CHARACTERS,
    Body,
    Face,
    Hand,
    Tag,
    Text,
)

# How many pixels a side of a face or hand card's picture has. A face
# card's face then has more pixels than the camera shows it with from as
# near as the robot found one (docs/robot-behaviour.md › Faces).
PICTURE_PX = 256
# How many pixels a side of a tag's cell has in its card's picture.
_TAG_PX_PER_CELL = 24
# Drawn this many times larger, then reduced, for smooth edges.
_SUPERSAMPLE = 4

_CARD_UNITS = 100 * FACE_CARD_PER_FACE
_CARD = (255, 255, 255)
_SKIN = {
    "A": (241, 199, 163),
    "B": (141, 90, 59),
    "C": (224, 172, 128),
    "D": (198, 134, 80),
}
_HAIR = {"A": (110, 70, 40), "B": (30, 25, 25), "C": (222, 184, 92), "D": (45, 30, 25)}
_SHIRT = {
    "A": (70, 130, 180),
    "B": (200, 80, 60),
    "C": (90, 160, 90),
    "D": (150, 90, 170),
}
_HAIRSTYLE = {"A": "short", "B": "short", "C": "long", "D": "bun"}
_INK = (40, 30, 30)
_MOUTH = (150, 50, 50)
_MASK = (205, 226, 242)
_MASK_LINE = (150, 180, 205)
# The head's middle and its half width and half height, in face units.
_HEAD = (80, 88, 42, 52)
# The box face recognition and face attributes report around a face, in
# cm, on a face `DEFAULT_FACE_CM` from ear to ear
# (docs/robot-behaviour.md › Faces). Where the box sat on that face
# wasn't measured: `face_box` centres it across the head, its bottom at
# the chin.
_FACE_BOX_CM = (3.8, 4.7)


def picture(printed: Face | Hand | Text | Body) -> Image.Image:
    """Returns the picture of `printed` on its card, as seen from in
    front, covering the card's face: `PICTURE_PX` square, for a body
    `BODY_PICTURE_PX`, or for text `_PX_PER_CAPITAL` pixels to its
    capitals' height.
    """
    if isinstance(printed, Body):
        return _body(printed.posture)
    if isinstance(printed, Text):
        return _text(printed.lines)
    if isinstance(printed, Hand):
        return _hand_card(printed.gesture).image
    return _face(printed.person, printed.emotion, printed.mask)


def png(printed: Tag | Face | Hand | Text | Body) -> bytes:
    """Returns the picture of `printed` as a PNG file: `picture`'s, or a
    tag card's face.
    """
    if isinstance(printed, Tag):
        return _tag_png(printed.tag_id)
    if isinstance(printed, Body):
        return _body_png(printed.posture)
    if isinstance(printed, Text):
        return _text_png(printed.lines)
    if isinstance(printed, Hand):
        return _hand_png(printed.gesture)
    return _png(printed.person, printed.emotion, printed.mask)


def face_box() -> tuple[float, float, float, float]:
    """Returns the box around the face on a face card's picture, as face
    recognition and face attributes report it seen square on: its left,
    top, right and bottom, as shares of the picture's side, from its top
    left corner.
    """
    x, y, _, half_height = _HEAD
    width, height = (cm / DEFAULT_FACE_CM * 100 for cm in _FACE_BOX_CM)
    chin = y + half_height
    return (
        (x - width / 2) / _CARD_UNITS,
        (chin - height) / _CARD_UNITS,
        (x + width / 2) / _CARD_UNITS,
        chin / _CARD_UNITS,
    )


def hand_box(gesture: str) -> tuple[float, float, float, float]:
    """Returns the box around the hands on a hand card's picture showing
    `gesture`, one of `arena.GESTURES`: round what's drawn of them, to
    the wrists, as gesture recognition's box ended at the wrist
    (docs/robot-behaviour.md › Gestures). Its left, top, right and
    bottom, as shares of the picture's side, from its top left corner.
    """
    return _hand_card(gesture).box


def hand_keypoints(gesture: str) -> list[list[tuple[float, float]]]:
    """Returns the 21 key points of each hand on a hand card's picture
    showing `gesture`, one of `arena.GESTURES`, as shares of the
    picture's side from its top left corner: one hand, or a heart's two,
    the one on the picture's right first, as the robot's `keypoints`
    mostly were (docs/robot-behaviour.md › Gestures).
    """
    return [list(hand) for hand in _hand_card(gesture).keypoints]


def body_joints(posture: str) -> list[tuple[float, float]]:
    """Returns the 18 points of the person on a body card's picture in
    `posture`, one of `arena.POSTURES`, in the robot's order, as shares
    of the picture's side from its top left corner.
    """
    return [
        ((_BODY_CARD / 2 + x) / _BODY_CARD, (_BODY_CARD - _SOLES - y) / _BODY_CARD)
        for x, y in _joints(posture)
    ]


@cache
def _tag_png(tag_id: int) -> bytes:
    # A pixel to a cell, then each cell enlarged with its edges sharp.
    image = Image.new("L", (CARD_CELLS, CARD_CELLS), 255)
    border = (CARD_CELLS - TAG_CELLS) // 2
    for y, row in enumerate(Tag(tag_id, DEFAULT_TAG_CM).cells()):
        for x, cell in enumerate(row):
            if cell == "#":
                image.putpixel((border + x, border + y), 0)
    side = CARD_CELLS * _TAG_PX_PER_CELL
    output = io.BytesIO()
    image.resize((side, side), Image.Resampling.NEAREST).save(output, "PNG")
    return output.getvalue()


@cache
def _png(person: str, emotion: str, mask: str) -> bytes:
    output = io.BytesIO()
    _face(person, emotion, mask).save(output, "PNG")
    return output.getvalue()


@cache
def _face(person: str, emotion: str, mask: str) -> Image.Image:
    scale = PICTURE_PX * _SUPERSAMPLE / _CARD_UNITS
    image = Image.new("RGB", (PICTURE_PX * _SUPERSAMPLE,) * 2, _CARD)
    draw = ImageDraw.Draw(image)

    def box(x0: float, y0: float, x1: float, y1: float) -> list[float]:
        return [x0 * scale, y0 * scale, x1 * scale, y1 * scale]

    def points(*xy: tuple[float, float]) -> list[tuple[float, float]]:
        return [(x * scale, y * scale) for x, y in xy]

    def width(units: float) -> int:
        return max(1, round(units * scale))

    skin, hair = _SKIN[person], _HAIR[person]
    style = _HAIRSTYLE[person]
    brows = _darker(hair, 0.7)

    draw.ellipse(box(30, 146, 130, 210), fill=_SHIRT[person])
    if style == "long":
        draw.polygon(
            points(
                (37, 64), (32, 96), (31, 126), (34, 150), (42, 162), (54, 160),
                (62, 150), (98, 150), (106, 160), (118, 162), (126, 150),
                (129, 126), (128, 96), (123, 64),
            ),
            fill=hair,
        )  # fmt: skip
        draw.ellipse(box(34, 21, 126, 110), fill=hair)
    draw.rectangle(box(70, 128, 90, 150), fill=_darker(skin, 0.92))
    if style != "long":
        for x in (37, 123):
            draw.ellipse(box(x - 7, 79, x + 7, 101), fill=_darker(skin, 0.93))
    if style == "short":
        draw.ellipse(box(33, 18, 127, 106), fill=hair)
    elif style == "bun":
        draw.ellipse(box(66, 8, 94, 34), fill=hair)
        draw.ellipse(box(36, 30, 124, 104), fill=hair)
    x, y, half_width, half_height = _HEAD
    draw.ellipse(
        box(x - half_width, y - half_height, x + half_width, y + half_height), fill=skin
    )
    if style == "short":
        draw.chord(box(38, 26, 122, 94), 180, 360, fill=hair)
    else:
        draw.polygon(points(*_swept_fringe()), fill=hair)

    brow_y = {"happy": 72, "calm": 73, "surprised": 65, "angry": 70}[emotion]
    for side in (-1, 1):
        outer, inner = 80 + side * 25, 80 + side * 9
        if emotion == "angry":
            draw.line(
                points((outer, brow_y - 2), (inner, brow_y + 5)),
                fill=brows,
                width=width(3.5),
            )
        else:
            draw.line(
                points((outer, brow_y + 1), (inner, brow_y)), fill=brows, width=width(3)
            )
    for x in (64, 96):
        if emotion == "surprised":
            draw.ellipse(
                box(x - 7, 77, x + 7, 91), fill="white", outline=_INK, width=width(1.2)
            )
            draw.ellipse(box(x - 3.5, 80.5, x + 3.5, 87.5), fill=_INK)
        elif emotion == "happy":
            draw.arc(box(x - 6, 79, x + 6, 91), 200, 340, fill=_INK, width=width(2.8))
        else:
            draw.ellipse(box(x - 4.5, 79, x + 4.5, 89), fill=_INK)

    if mask != "worn":
        draw.arc(
            box(74, 92, 86, 104), 20, 160, fill=_darker(skin, 0.7), width=width(2.2)
        )
    if mask == "none":
        if emotion == "happy":
            # An open smile, its teeth along its top.
            draw.chord(box(64, 102, 96, 128), 0, 180, fill=_MOUTH)
            draw.chord(box(67, 108, 93, 122), 0, 180, fill="white")
            draw.chord(box(70, 118, 90, 126), 0, 180, fill=_MOUTH)
        elif emotion == "calm":
            draw.line(points((70, 117), (90, 117)), fill=_MOUTH, width=width(3))
        elif emotion == "surprised":
            draw.ellipse(box(73, 108, 87, 127), fill=_MOUTH)
        else:
            draw.arc(box(67, 114, 93, 132), 200, 340, fill=_MOUTH, width=width(3.2))
    else:
        # Over the nose, or pulled down below it.
        top = 93 if mask == "worn" else 107
        draw.rounded_rectangle(
            box(50, top, 110, 136),
            radius=9 * scale,
            fill=_MASK,
            outline=_MASK_LINE,
            width=width(1.5),
        )
        for pleat in (1, 2):
            pleat_y = top + (136 - top) * pleat / 3
            draw.line(
                points((54, pleat_y), (106, pleat_y)), fill=_MASK_LINE, width=width(1.2)
            )
        for mask_x, ear_x in ((50, 39), (110, 121)):
            draw.line(
                points((mask_x, top + 4), (ear_x, 88)),
                fill=_MASK_LINE,
                width=width(1.5),
            )
            draw.line(
                points((mask_x, 132), (ear_x, 98)), fill=_MASK_LINE, width=width(1.5)
            )

    return image.reduce(_SUPERSAMPLE)


def _swept_fringe() -> list[tuple[float, float]]:
    """Returns the outline of hair over the crown, from the left temple
    to the right, and back along a hairline parted right of the middle,
    in face units.
    """
    x, y, half_width, half_height = _HEAD
    # Just outside the head, so no skin shows round its edge.
    grow = 3
    crown = [
        (
            x + (half_width + grow) * math.cos(math.radians(angle)),
            y + (half_height + grow) * math.sin(math.radians(angle)),
        )
        for angle in range(195, 346, 6)
    ]
    hairline = [
        (119, 62),
        (110, 51),
        (98, 44),
        (86, 46),
        (72, 52),
        (58, 59),
        (47, 66),
        (41, 72),
    ]
    return crown + hairline


def _darker(colour: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    red, green, blue = (round(channel * factor) for channel in colour)
    return red, green, blue


# Hand cards. A hand's own frame is in cm: x towards its thumb, y from
# its wrist to its fingers, and z towards the camera, which only tells
# folded fingers from straight ones.
_XY = tuple[float, float]
_XYZ = tuple[float, float, float]

_HAND_SKIN = (232, 182, 145)
_HAND_LINE = (165, 110, 80)
_CREASE = (200, 145, 110)
_NAIL = (243, 206, 184)
_SLEEVE = (70, 130, 180)
_SLEEVE_LINE = (45, 90, 130)
# How wide outlines are, and creases, in cm on the card.
_OUTLINE_CM = 0.12
_CREASE_CM = 0.144
# A hand's own frame is drawn this many times larger: the open hand's
# box then is as long as the robot's for an open hand
# (docs/robot-behaviour.md › Gestures).
_HAND_SCALE = 0.94
# How far a hand's wrist is from the edge of the card its forearm runs
# off, in cm: room for the forearm's sleeve to show.
_WRIST_CM = 5.5

_FINGERS = ("index", "middle", "ring", "little")
# Each finger's knuckle (MCP) on the palm, its three bones' lengths, and
# how wide it and the thumb are.
_MCP = {
    "index": (3.3, 8.6),
    "middle": (1.05, 8.9),
    "ring": (-1.15, 8.6),
    "little": (-3.25, 7.8),
}
_BONES = {
    "index": (4.0, 2.4, 2.0),
    "middle": (4.4, 2.8, 2.1),
    "ring": (4.1, 2.6, 2.0),
    "little": (3.3, 1.9, 1.8),
}
_WIDTH = {"index": 1.8, "middle": 1.85, "ring": 1.75, "little": 1.55, "thumb": 2.15}
_THUMB_CMC = (2.5, 1.9, 0.0)
# How far each joint of a finger bends towards the camera, in degrees:
# straight, and curled into the palm.
_STRAIGHT = (0, 0, 0)
_CURLED = (80, 105, 65)
# The palm, seen from in front, from the wrist round by the little
# finger to the thumb; and its creases.
_PALM = (
    (-2.9, 0.3), (-3.6, 2.5), (-4.05, 5.0), (-4.05, 7.4), (-3.6, 8.5), (-1.2, 9.3),
    (1.05, 9.6), (3.4, 9.3), (4.2, 8.2), (4.3, 6.4), (4.0, 3.8), (3.4, 1.6), (2.9, 0.3),
)  # fmt: skip
_PALM_CREASES = (
    ((-3.9, 6.4), (-1.5, 6.9), (1.0, 7.4), (2.4, 8.0)),
    ((-3.9, 4.9), (-1.0, 5.6), (1.6, 6.2), (3.6, 6.8)),
    ((3.7, 6.6), (2.3, 5.0), (1.6, 3.0), (1.4, 1.2)),
)
# The OK sign's skin between thumb and index, below its ring: the ring's
# bottom is its edge from the fifth point on.
_OK_WEB = (
    (3.9, 9.0), (3.6, 2.2), (5.3, 4.5), (7.6, 6.9), (6.7, 7.0), (6.0, 7.2), (5.0, 7.8),
    (4.3, 8.8),
)  # fmt: skip
# A heart's hole, in cm on the card from between its hands: the left
# lobe's middle and radius, the right lobe being its mirror; and its
# point. How far each finger rises straight from its knuckle before it
# curls round the lobe.
_HEART_LOBE = (-2.0, 4.6, 2.6)
_HEART_POINT = (0.0, -3.4)
_HEART_STRAIGHT = {"index": 1.8, "middle": 2.0, "ring": 1.8, "little": 1.4}
# A curve through points is drawn through this many points between each
# two.
_CURVE_STEPS = 10


@dataclass(frozen=True)
class _Strokes:
    """A finger or thumb: round-ended strokes `width` cm wide, in a
    hand's own frame, through `points`, outlined. With `curve`, every
    point is rounded, for a curve drawn as many short strokes; otherwise
    only the ends are.
    """

    points: tuple[_XY, ...]
    width: float
    curve: bool = False


@dataclass(frozen=True)
class _Shape:
    """A polygon in a hand's own frame, filled with `fill` and outlined
    with `outline`, either `None` for none; or, with `fill` `None` and
    `line`, a line through `points` in `outline`'s colour.
    """

    points: tuple[_XY, ...]
    fill: tuple[int, int, int] | None
    outline: tuple[int, int, int] | None
    line: bool = False


@dataclass(frozen=True)
class _DrawnHand:
    """One hand on a hand card: its key points, its palm's outline (or
    its side's, seen from the side) and what's drawn of it, back to
    front, in its own frame; and how that frame is placed on the card:
    drawn `size` times larger, narrowed across its palm by `squash`,
    turned `turn_deg` anticlockwise, moved by `offset` cm and, with
    `mirror`, mirrored left to right.
    """

    keypoints: tuple[_XYZ, ...]
    palm: tuple[_XY, ...]
    shapes: tuple[_Strokes | _Shape, ...]
    turn_deg: float = 0
    size: float = _HAND_SCALE
    squash: float = 1.0
    offset: _XY = (0.0, 0.0)
    mirror: bool = False

    def place(self, x: float, y: float) -> _XY:
        """Returns where the point (`x`, `y`) of its own frame is on the
        card, in cm, y up, before the hands are centred on the card.
        """
        turn = math.radians(self.turn_deg)
        x, y = x * self.size * self.squash, y * self.size
        x, y = (
            x * math.cos(turn) - y * math.sin(turn) + self.offset[0],
            x * math.sin(turn) + y * math.cos(turn) + self.offset[1],
        )
        return (-x, y) if self.mirror else (x, y)


class _HandCard(NamedTuple):
    image: Image.Image
    box: tuple[float, float, float, float]
    keypoints: tuple[tuple[_XY, ...], ...]


@cache
def _hand_png(gesture: str) -> bytes:
    output = io.BytesIO()
    _hand_card(gesture).image.save(output, "PNG")
    return output.getvalue()


@cache
def _hand_card(gesture: str) -> _HandCard:
    """Returns the picture of a hand card showing `gesture`, with
    `hand_box` and `hand_keypoints`' answers for it.
    """
    hands = _hands(gesture)
    # The box round the hands to their wrists, in cm on the card, y up,
    # before they're centred: their palms, their wrists' key points, and
    # their fingers and thumbs as wide as they're drawn round their key
    # points.
    xs: list[float] = []
    ys: list[float] = []
    for hand in hands:
        for number, (x, y, _) in enumerate(hand.keypoints):
            if number == 0:
                half = 0.0
            else:
                name = "thumb" if number < 5 else _FINGERS[(number - 5) // 4]
                half = _WIDTH[name] / 2 * hand.size
            x, y = hand.place(x, y)
            xs += [x - half, x + half]
            ys += [y - half, y + half]
        for x, y in (hand.place(*point) for point in hand.palm):
            xs.append(x)
            ys.append(y)
    left, bottom, right, top = min(xs), min(ys), max(xs), max(ys)
    # The middle of the card: the box centred across the forearm, and the
    # wrist `_WRIST_CM` from the card's edge the forearm runs off.
    wrist_x, wrist_y = hands[0].place(0, 0)
    arm_x, arm_y = hands[0].place(0, -1)
    if abs(arm_y - wrist_y) >= abs(arm_x - wrist_x):
        middle = ((left + right) / 2, wrist_y + HAND_CARD_CM / 2 - _WRIST_CM)
    else:
        towards_arm = 1 if arm_x > wrist_x else -1
        middle = (
            wrist_x - towards_arm * (HAND_CARD_CM / 2 - _WRIST_CM),
            (bottom + top) / 2,
        )

    def share(x: float, y: float) -> _XY:
        return (
            (HAND_CARD_CM / 2 + x - middle[0]) / HAND_CARD_CM,
            (HAND_CARD_CM / 2 - y + middle[1]) / HAND_CARD_CM,
        )

    side_px = PICTURE_PX * _SUPERSAMPLE
    image = Image.new("RGB", (side_px, side_px), _CARD)
    draw = ImageDraw.Draw(image)
    for hand in hands:

        def to_px(point: _XY, hand: _DrawnHand = hand) -> _XY:
            x, y = share(*hand.place(*point))
            return x * side_px, y * side_px

        for shape in hand.shapes:
            _draw_hand_shape(draw, shape, to_px, hand.size, side_px / HAND_CARD_CM)
    box_left, box_top = share(left, top)
    box_right, box_bottom = share(right, bottom)
    return _HandCard(
        image.reduce(_SUPERSAMPLE),
        (box_left, box_top, box_right, box_bottom),
        tuple(
            tuple(share(*hand.place(x, y)) for x, y, _ in hand.keypoints)
            for hand in hands
        ),
    )


def _draw_hand_shape(
    draw: ImageDraw.ImageDraw,
    shape: _Strokes | _Shape,
    to_px: Callable[[_XY], _XY],
    size: float,
    px_per_cm: float,
) -> None:
    """Draws `shape` with `draw`, its points placed by `to_px`, for a
    hand drawn `size` times larger on a card drawn `px_per_cm` pixels to
    the cm.
    """
    outline = round(_OUTLINE_CM * px_per_cm)
    points = [to_px(point) for point in shape.points]
    if isinstance(shape, _Strokes):
        radius = shape.width / 2 * size * px_per_cm
        ends = points if shape.curve else [points[0], points[-1]]
        for colour, grow in ((_HAND_LINE, outline), (_HAND_SKIN, 0)):
            draw.line(
                points, fill=colour, width=round(2 * (radius + grow)), joint="curve"
            )
            for x, y in ends:
                r = radius + grow
                draw.ellipse([x - r, y - r, x + r, y + r], fill=colour)
    elif shape.line:
        width = round(_CREASE_CM * px_per_cm) if shape.outline == _CREASE else outline
        draw.line(points, fill=shape.outline, width=width, joint="curve")
    else:
        draw.polygon(points, fill=shape.fill, outline=shape.outline, width=outline)


def _hands(gesture: str) -> list[_DrawnHand]:
    """Returns the hands a card showing `gesture` draws, the one whose key
    points come first first.
    """
    if gesture == "heart_two":
        return _heart()
    if gesture == "7":
        return [_seven()]
    return [_front_hand(gesture)]


def _front_hand(gesture: str) -> _DrawnHand:
    """Returns a hand seen from in front, palm to the camera, making
    `gesture`: upright, or turned on its side for a thumb up, a thumb
    down or 8.
    """
    keypoints, turn_deg = _front_keypoints(gesture)
    folded = [
        name for name in _FINGERS if keypoints[_first_keypoint(name) + 1][2] > 1.0
    ]
    thumb_held_out = gesture in ("palm", "ok", "6")
    thumb_up = gesture in ("good", "chaping", "8")
    curved = gesture == "ok"

    def strokes(points: tuple[_XYZ, ...] | list[_XYZ], name: str, curve=False):
        flat = [(x, y) for x, y, _ in points]
        if curve:
            return _Strokes(tuple(_curve(flat)), _WIDTH[name], curve=True)
        return _Strokes(tuple(flat), _WIDTH[name])

    def finger(name: str) -> tuple[_XYZ, ...]:
        first = _first_keypoint(name)
        return keypoints[first : first + 4]

    shapes: list[_Strokes | _Shape] = [*_forearm(2.9)]
    if curved:
        shapes.append(_Shape(_OK_WEB, _HAND_SKIN, _HAND_LINE))
    # Straight fingers, and a thumb held out, behind the palm.
    shapes += [
        strokes(finger(name), name, curved) for name in _FINGERS if name not in folded
    ]
    if thumb_held_out:
        shapes.append(strokes(keypoints[1:5], "thumb", curved))
    if curved:
        # The index's tip over the thumb's.
        shapes.append(strokes(finger("index"), "index", curve=True))
    shapes.append(_Shape(_PALM, _HAND_SKIN, _HAND_LINE))
    if curved:
        # The web again, over the palm's edge, so they're one.
        shapes.append(_Shape(_OK_WEB, _HAND_SKIN, None))
        shapes.append(_Shape(_OK_WEB[4:], None, _HAND_LINE, line=True))
    shapes += [_Shape(crease, None, _CREASE, line=True) for crease in _PALM_CREASES]
    for name in _FINGERS:
        if name not in folded:
            shapes += _joint_creases(finger(name), _WIDTH[name])
    # Folded fingers in front of the palm, the little finger first.
    for name in reversed(folded):
        shapes.append(strokes(finger(name)[1:], name))
        shapes.append(strokes(finger(name)[:2], name))
    if thumb_up:
        shapes.append(strokes(keypoints[1:5], "thumb"))
    elif not thumb_held_out:
        # Folded across the palm: its own bone is the palm's bulge.
        shapes.append(strokes(keypoints[2:5], "thumb"))
        shapes.append(_thumbnail(keypoints[3], keypoints[4]))
    return _DrawnHand(keypoints, _PALM, tuple(shapes), turn_deg)


def _front_keypoints(gesture: str) -> tuple[tuple[_XYZ, ...], float]:
    """Returns the key points of a hand seen from in front making
    `gesture`, in its own frame, and how far it's turned anticlockwise on
    the card, in degrees.
    """
    turn_deg = 0.0
    index: list[_XYZ] | None = None
    curled = {name: (0.0, _CURLED) for name in _FINGERS}
    if gesture == "palm":
        fingers = {
            "index": (5, _STRAIGHT),
            "middle": (0, _STRAIGHT),
            "ring": (-5, _STRAIGHT),
            "little": (-11, _STRAIGHT),
        }
        thumb = [(4.9, 4.3, 0.3), (6.5, 6.2, 0.6), (7.6, 7.9, 0.8)]
    elif gesture in ("stone", "good", "chaping"):
        fingers = curled
        if gesture == "stone":
            thumb = [(3.9, 4.5, 1.4), (2.3, 5.9, 3.0), (-0.3, 6.2, 3.6)]
        else:
            thumb = [(5.0, 3.9, 1.0), (7.6, 4.3, 1.2), (9.9, 4.5, 1.2)]
            turn_deg = 90 if gesture == "good" else -90
    elif gesture == "scissor":
        fingers = {**curled, "index": (9, _STRAIGHT), "middle": (-8, _STRAIGHT)}
        thumb = [(3.7, 4.6, 1.4), (1.6, 5.8, 3.0), (-1.4, 5.9, 3.6)]
    elif gesture == "1":
        fingers = {**curled, "index": (0, _STRAIGHT), "middle": (-8, _CURLED)}
        thumb = [(3.7, 4.6, 1.4), (1.6, 5.8, 3.0), (-1.4, 5.9, 3.6)]
    elif gesture == "3":
        fingers = {
            **curled,
            "index": (8, _STRAIGHT),
            "middle": (0, _STRAIGHT),
            "ring": (-8, _STRAIGHT),
        }
        thumb = [(3.4, 4.4, 1.4), (0.6, 5.2, 3.0), (-2.6, 5.6, 3.6)]
    elif gesture == "4":
        fingers = {
            "index": (7, _STRAIGHT),
            "middle": (1, _STRAIGHT),
            "ring": (-6, _STRAIGHT),
            "little": (-14, _STRAIGHT),
        }
        thumb = [(3.4, 4.2, 0.8), (1.4, 5.4, 1.4), (-1.0, 6.0, 1.6)]
    elif gesture == "ok":
        fingers = {
            "middle": (-2, (5, 5, 0)),
            "ring": (-10, (5, 5, 0)),
            "little": (-20, (8, 5, 0)),
        }
        thumb = [(5.3, 4.5, 0.3), (7.9, 7.1, 0.6), (8.7, 10.1, 0.8)]
        # Curled round to meet the thumb's tip, in the picture's plane.
        index = [(3.3, 8.6, 0.0), (4.5, 12.0, 0.6), (6.9, 12.7, 1.0), (8.6, 11.3, 1.0)]
    elif gesture == "6":
        fingers = {**curled, "little": (-14, _STRAIGHT)}
        thumb = [(5.2, 3.6, 0.4), (7.8, 4.6, 0.6), (10.1, 5.4, 0.6)]
    elif gesture == "8":
        fingers = {**curled, "index": (0, _STRAIGHT)}
        thumb = [(5.0, 3.9, 1.0), (7.6, 4.3, 1.2), (9.9, 4.5, 1.2)]
        turn_deg = 90
    else:
        raise ValueError(f"no hand seen from in front makes {gesture!r}")
    keypoints: list[_XYZ] = [(0.0, 0.0, 0.0), _THUMB_CMC, *thumb]
    for name in _FINGERS:
        if name in fingers:
            spread_deg, bends = fingers[name]
            keypoints += _finger(name, spread_deg, bends)
        else:
            assert index is not None
            keypoints += index
    return tuple(keypoints), turn_deg


def _finger(name: str, spread_deg: float, bends_deg) -> list[_XYZ]:
    """Returns finger `name`'s key points, from its knuckle to its tip,
    spread `spread_deg` towards the thumb, each joint bent `bends_deg`
    towards the camera.
    """
    x, y = _MCP[name]
    along = (math.sin(math.radians(spread_deg)), math.cos(math.radians(spread_deg)))
    points: list[_XYZ] = [(x, y, 0.0)]
    bent = 0.0
    for bone, bend in zip(_BONES[name], bends_deg, strict=True):
        bent += math.radians(bend)
        px, py, pz = points[-1]
        points.append(
            (
                px + bone * math.cos(bent) * along[0],
                py + bone * math.cos(bent) * along[1],
                pz + bone * math.sin(bent),
            )
        )
    return points


def _first_keypoint(finger: str) -> int:
    """Returns where finger `finger`'s knuckle is in a hand's key points."""
    return 5 + 4 * _FINGERS.index(finger)


def _forearm(half_width: float) -> list[_Shape]:
    """Returns a forearm `half_width` cm either side of a hand's wrist,
    running from it far past the card's edge, in a sleeve from 3 cm
    below it.
    """
    far = -30
    return [
        _Shape(
            (
                (-half_width, 0.3),
                (half_width, 0.3),
                (half_width + 0.3, far),
                (-half_width - 0.3, far),
            ),
            _HAND_SKIN,
            _HAND_LINE,
        ),
        _Shape(
            (
                (-half_width - 0.5, -3.0),
                (half_width + 0.5, -3.0),
                (half_width + 0.7, far),
                (-half_width - 0.7, far),
            ),
            _SLEEVE,
            _SLEEVE_LINE,
        ),
    ]


def _joint_creases(finger: tuple[_XYZ, ...], width: float) -> list[_Shape]:
    """Returns the creases across a straight finger, at its middle two
    key points.
    """
    creases = []
    for (ax, ay, _), (x, y, _) in itertools.pairwise(finger[:3]):
        length = math.hypot(x - ax, y - ay)
        across_x, across_y = (y - ay) / length, (ax - x) / length
        half = width / 2 * 0.6
        creases.append(
            _Shape(
                (
                    (x - across_x * half, y - across_y * half),
                    (x + across_x * half, y + across_y * half),
                ),
                None,
                _CREASE,
                line=True,
            )
        )
    return creases


def _thumbnail(ip: _XYZ, tip: _XYZ) -> _Shape:
    """Returns the nail of a thumb folded across the palm, whose last
    bone runs from `ip` to `tip`: along it, out to the thumb's end.
    """
    (ix, iy, _), (tx, ty, _) = ip, tip
    length = math.hypot(tx - ix, ty - iy)
    ux, uy = (tx - ix) / length, (ty - iy) / length
    half = _WIDTH["thumb"] / 2 * 0.55
    start, end = length * 0.4, length + _WIDTH["thumb"] / 2 * 0.45
    corners = [
        (ix + ux * start - uy * half, iy + uy * start + ux * half),
        (ix + ux * end - uy * half, iy + uy * end + ux * half),
        (ix + ux * (end + half * 0.5), iy + uy * (end + half * 0.5)),
        (ix + ux * end + uy * half, iy + uy * end - ux * half),
        (ix + ux * start + uy * half, iy + uy * start - ux * half),
    ]
    return _Shape(tuple(_closed_curve(corners)), _NAIL, _CREASE)


def _heart() -> list[_DrawnHand]:
    """Returns the two hands of a heart, as the UGOT app's chart draws
    it: palms to the camera, each index finger curled round a lobe of
    the hole and the other fingers over it, the thumbs along the hole's
    sides to meet at its point. The right hand, on the picture's left,
    is laid out in cm round the hole (`_HEART_LOBE`, `_HEART_POINT`); the
    left is its mirror, and comes first.
    """
    lobe_x, lobe_y, lobe_r = _HEART_LOBE
    point_x, point_y = _HEART_POINT
    fingers: dict[str, list[_XY]] = {}
    paths: dict[str, list[_XY]] = {}
    radius = lobe_r + _WIDTH["index"] / 2
    for name in _FINGERS:
        if name != "index":
            inner = _FINGERS[_FINGERS.index(name) - 1]
            radius += (_WIDTH[inner] + _WIDTH[name]) / 2
        straight = _HEART_STRAIGHT[name]
        knuckle = (lobe_x - radius, lobe_y - straight)

        def along(cm: float, radius: float = radius, straight: float = straight) -> _XY:
            # Up from the knuckle, then clockwise round the lobe.
            if cm <= straight:
                return lobe_x - radius, lobe_y - straight + cm
            angle = math.pi - (cm - straight) / radius
            return lobe_x + radius * math.cos(angle), lobe_y + radius * math.sin(angle)

        lengths = [sum(_BONES[name][:bones]) for bones in range(4)]
        fingers[name] = [along(cm) for cm in lengths]
        steps = 24
        paths[name] = [knuckle] + [
            along(straight + (lengths[-1] - straight) * step / steps)
            for step in range(steps + 1)
        ]
    # The hole's side: the line from its point that touches the lobe.
    to_point = math.atan2(point_y - lobe_y, point_x - lobe_x)
    touches = to_point - math.acos(lobe_r / math.dist(_HEART_LOBE[:2], _HEART_POINT))
    touch = (lobe_x + lobe_r * math.cos(touches), lobe_y + lobe_r * math.sin(touches))
    side = math.dist(touch, _HEART_POINT)
    ux, uy = (point_x - touch[0]) / side, (point_y - touch[1]) / side
    # Square to the side, away from the hole.
    nx, ny = (uy, -ux) if uy < 0 else (-uy, ux)
    half = _WIDTH["thumb"] / 2
    tip = (point_x + nx * half - ux * 0.15, point_y + ny * half - uy * 0.15)
    ip = (tip[0] - ux * 2.6, tip[1] - uy * 2.6)
    mcp = (ip[0] - ux * 3.0, ip[1] - uy * 3.0)
    wrist = (fingers["middle"][0][0] + 0.4, lobe_y - 2.0 - 8.4)
    cmc = (wrist[0] + 2.3, wrist[1] + 1.9)
    little_x = fingers["little"][0][0] - _WIDTH["little"] / 2
    index_x = fingers["index"][0][0] + _WIDTH["index"] / 2
    palm = [
        (wrist[0] - 2.0, wrist[1] + 0.3),
        (little_x - 0.2, wrist[1] + 4.0),
        (little_x, lobe_y - 1.0),
        (little_x + 0.3, lobe_y + 0.4),
        (index_x - 0.2, lobe_y + 0.2),
        touch,
        # Along the hole's side to the thumb, under it to its far edge at
        # its IP, and back to the wrist: the thumb's bulge.
        (mcp[0] - nx * half, mcp[1] - ny * half),
        (ip[0] + nx * half * 0.9, ip[1] + ny * half * 0.9),
        (wrist[0] + 2.6, wrist[1] + 1.6),
        (wrist[0] + 2.2, wrist[1] + 0.3),
    ]

    # In the wrist's own frame, so the forearm hangs below it.
    def own(points: list[_XY]) -> tuple[_XY, ...]:
        return tuple((x - wrist[0], y - wrist[1]) for x, y in points)

    keypoints = own(
        [wrist, cmc, mcp, ip, tip, *(p for name in _FINGERS for p in fingers[name])]
    )
    shapes: list[_Strokes | _Shape] = [*_forearm(2.2)]
    shapes += [
        _Strokes(own(paths[name]), _WIDTH[name], curve=True) for name in _FINGERS
    ]
    shapes.append(_Shape(own(palm), _HAND_SKIN, _HAND_LINE))
    shapes.append(_Strokes(own([mcp, ip, tip]), _WIDTH["thumb"]))
    right = _DrawnHand(
        tuple((x, y, 0.0) for x, y in keypoints),
        own(palm),
        tuple(shapes),
        size=1.0,
        offset=wrist,
    )
    return [replace(right, mirror=True), right]


def _seven() -> _DrawnHand:
    """Returns 7 as the UGOT app's chart draws it, seen from the thumb's
    side, pointing to the picture's left: index and middle finger
    reaching forward and down, the thumb forward and up, their tips
    together and a gap between them; ring and little finger curled out
    of sight behind the hand. Its own frame is turned on its side: x
    towards the palm.
    """
    keypoints: tuple[_XYZ, ...] = (
        (0.0, 0.0, 0.0),
        (1.5, 2.2, 0.0), (3.4, 5.6, 0.0), (5.2, 8.4, 0.0), (6.2, 10.8, 0.0),
        (-0.8, 8.8, 0.0), (2.6, 10.9, 0.0), (4.6, 12.1, 0.0), (6.4, 12.6, 0.0),
        (-1.2, 9.0, 0.0), (2.2, 11.4, 0.0), (4.4, 12.8, 0.0), (6.2, 13.4, 0.0),
        (-1.3, 8.6, 0.0), (0.4, 10.0, 0.0), (1.4, 9.0, 0.0), (1.0, 8.0, 0.0),
        (-1.3, 8.0, 0.0), (0.2, 9.2, 0.0), (1.0, 8.2, 0.0), (0.6, 7.4, 0.0),
    )  # fmt: skip
    # The hand from the side, the thumb's bulge to its knuckle included.
    side = (
        (-2.0, 0.3), (-2.2, 4.0), (-2.2, 7.6), (-1.8, 9.4), (-0.6, 10.2), (0.8, 9.8),
        (2.0, 8.6), (3.2, 7.0), (3.9, 5.2), (3.2, 2.6), (2.2, 0.3),
    )  # fmt: skip
    # The skin between index and thumb, behind the gap, whose back is
    # its edge from the fourth point to the sixth.
    web = (
        (0.4, 9.2), (1.7, 9.2), (2.4, 9.6), (3.0, 10.0), (3.7, 9.6), (4.3, 8.9), (3.9, 8.4),
        (3.4, 7.0), (2.0, 7.4),
    )  # fmt: skip

    def strokes(first: int, name: str) -> _Strokes:
        points = [
            (x, y) for x, y, _ in keypoints[first : first + 4 if name != "thumb" else 5]
        ]
        return _Strokes(tuple(_curve(points)), _WIDTH[name], curve=True)

    shapes: list[_Strokes | _Shape] = [*_forearm(2.0)]
    # Every finger behind the hand, so each grows out of its knuckles.
    shapes += [strokes(_first_keypoint(name), name) for name in reversed(_FINGERS)]
    shapes.append(strokes(2, "thumb"))
    shapes.append(_Shape(side, _HAND_SKIN, _HAND_LINE))
    shapes.append(_Shape(web, _HAND_SKIN, None))
    shapes.append(_Shape(web[3:6], None, _HAND_LINE, line=True))
    return _DrawnHand(keypoints, side, tuple(shapes), turn_deg=-63, mirror=True)


def _curve(points: list[_XY]) -> list[_XY]:
    """Returns points along a smooth curve through `points`, end to end:
    a Catmull-Rom spline, `_CURVE_STEPS` points from each to the next.
    """
    padded = [points[0], *points, points[-1]]
    curve = []
    for i in range(1, len(padded) - 2):
        p0, p1, p2, p3 = padded[i - 1 : i + 3]
        for step in range(_CURVE_STEPS):
            t = step / _CURVE_STEPS
            curve.append(
                tuple(
                    0.5
                    * (
                        2 * b
                        + (c - a) * t
                        + (2 * a - 5 * b + 4 * c - d) * t * t
                        + (-a + 3 * b - 3 * c + d) * t**3
                    )
                    for a, b, c, d in zip(p0, p1, p2, p3, strict=True)
                )
            )
    curve.append(padded[-2])
    return curve


def _closed_curve(points: list[_XY]) -> list[_XY]:
    """Returns points round a smooth closed curve through `points`."""
    return _curve(points + points[:3])[_CURVE_STEPS:-_CURVE_STEPS]


_TEXT_INK = (25, 25, 25)
# How many pixels high a text card's capitals are in its picture: more
# than the camera shows them with from as near as the robot read them
# (docs/robot-behaviour.md › Text recognition).
_PX_PER_CAPITAL = 48
# The white round a card's text, in capitals' heights: a one-line card
# is then as tall, for its capitals, as the robot's cards were
# (docs/robot-behaviour.md › Text recognition).
TEXT_MARGIN = 0.75
# The font size text is measured at: large, for its pixel-rounded
# measures to be near its design's.
_MEASURE_SIZE = 1000


class _TextFont(NamedTuple):
    """The text font's measures, in capitals' heights."""

    # How far below a line's top its baseline is, and from one line's
    # top to the next's: the font's own ascent and line height.
    ascent: float
    pitch: float
    # How far each of `arena.TEXT_CHARACTERS` moves the next one on.
    advances: dict[str, float]
    # The font size that makes capitals `_PX_PER_CAPITAL` high.
    size: float


class TextLine(NamedTuple):
    """Where a line of a text card's text is on its picture, as shares
    of the picture's width across and its height down, from its top left
    corner.
    """

    # The box round the line, from its first letter to its last and from
    # the line's top to the next's, as `text_box`.
    box: tuple[float, float, float, float]
    # How far down its capitals' tops and its baseline are.
    capitals: tuple[float, float]


@cache
def _text_font() -> _TextFont:
    """Returns the measures of the font text cards are printed in:
    Pillow's own, Aileron Regular, which comes inside Pillow, rather than
    a font file in the package.
    """
    font = ImageFont.load_default(size=_MEASURE_SIZE)
    _, top, _, baseline = font.getbbox("H", anchor="ls")
    capital = baseline - top
    ascent, descent = font.getmetrics()
    return _TextFont(
        ascent / capital,
        (ascent + descent) / capital,
        {
            character: font.getlength(character) / capital
            for character in sorted(TEXT_CHARACTERS)
        },
        _MEASURE_SIZE * _PX_PER_CAPITAL / capital,
    )


def text_advances() -> dict[str, float]:
    """Returns how far each of `arena.TEXT_CHARACTERS` moves the next
    one on, in capitals' heights. A line is as long as its characters'
    advances.
    """
    return dict(_text_font().advances)


def text_card_capitals(lines: tuple[str, ...]) -> tuple[float, float]:
    """Returns the width and height of a card printed with `lines`, top
    first, in its capitals' heights: its longest line, or its lines, and
    `TEXT_MARGIN` all round.
    """
    font = _text_font()
    longest = max(sum(font.advances[c] for c in line) for line in lines)
    return longest + 2 * TEXT_MARGIN, len(lines) * font.pitch + 2 * TEXT_MARGIN


def text_lines(lines: tuple[str, ...]) -> list[TextLine]:
    """Returns where each of `lines`, top first, is on the picture of a
    card printed with them, centred across it.
    """
    font = _text_font()
    width, height = text_card_capitals(lines)
    placed = []
    for number, line in enumerate(lines):
        length = sum(font.advances[c] for c in line)
        top = TEXT_MARGIN + number * font.pitch
        baseline = top + font.ascent
        placed.append(
            TextLine(
                (
                    (width - length) / 2 / width,
                    top / height,
                    (width + length) / 2 / width,
                    (top + font.pitch) / height,
                ),
                ((baseline - 1) / height, baseline / height),
            )
        )
    return placed


def text_box(lines: tuple[str, ...]) -> tuple[float, float, float, float]:
    """Returns the box round all of `lines`' `TextLine` boxes on a text
    card's picture, as they give theirs.
    """
    boxes = [line.box for line in text_lines(lines)]
    return (
        min(box[0] for box in boxes),
        boxes[0][1],
        max(box[2] for box in boxes),
        boxes[-1][3],
    )


@cache
def _text_png(lines: tuple[str, ...]) -> bytes:
    output = io.BytesIO()
    _text(lines).save(output, "PNG")
    return output.getvalue()


@cache
def _text(lines: tuple[str, ...]) -> Image.Image:
    font = _text_font()
    width, height = text_card_capitals(lines)
    size = (round(width * _PX_PER_CAPITAL), round(height * _PX_PER_CAPITAL))
    image = Image.new("RGB", size, _CARD)
    draw = ImageDraw.Draw(image)
    drawn = ImageFont.load_default(size=font.size)
    # Letter by letter, each its own advance on from the last, so the
    # picture is the same whether or not Pillow lays text out with Raqm,
    # which would kern it.
    for line, placed in zip(lines, text_lines(lines), strict=True):
        x = placed.box[0] * image.width
        baseline = placed.capitals[1] * image.height
        for character in line:
            draw.text((x, baseline), character, fill=_TEXT_INK, font=drawn, anchor="ls")
            x += font.advances[character] * _PX_PER_CAPITAL
    return image


# Body cards, in units where the person is 100 tall standing: x to the
# picture's right from the card's middle, y up from the person's soles.
# The person faces the camera, so their own right is on the left.

# How many pixels a side of a body card's picture has: more than
# `PICTURE_PX`, as the person on it is small beside the card.
BODY_PICTURE_PX = 512
_BODY_CARD = 100 * BODY_CARD_PER_BODY
# How far the soles are above the card's bottom edge.
_SOLES = 5.0
_TROUSERS = (52, 60, 84)
_SHOES = (45, 40, 40)
# How far a squatting person's hips and all above them come down.
_SQUAT = 22.0
# From a wrist to the middle of its hand, as a share of the forearm.
_HAND_PAST_WRIST = 0.22

# The left side's joints, standing, and its elbow and wrist with the arm
# down, up and out, and squatting, its hand on its knee. The right side's
# mirror them.
_SHOULDER, _HIP, _KNEE, _ANKLE = (10.7, 79.5), (5.8, 53.1), (6.2, 28.1), (6.2, 4.5)
_ARMS = {
    "down": ((13.8, 62.1), (15.2, 47.3)),
    "up": ((13.8, 96.9), (14.3, 111.6)),
    "out": ((28.1, 80.0), (42.9, 80.5)),
}
_SQUAT_KNEE, _SQUAT_ANKLE = (12.0, 22.0), (8.0, 4.5)
_SQUAT_ARM = ((17.0, 41.0), (13.5, 27.0))
_NOSE, _NECK, _EYE, _EAR = (0.0, 90.6), (0.0, 80.8), (1.85, 92.4), (5.4, 92.0)
# The person's own right and left arm, in `_ARMS`, for each of
# `arena.POSTURES` but squatting.
_POSTURE_ARMS = {
    "standing": ("down", "down"),
    "arms up": ("up", "up"),
    "arms out": ("out", "out"),
    "left arm up": ("down", "up"),
    "right arm up": ("up", "down"),
    "left arm out": ("down", "out"),
    "right arm out": ("out", "down"),
}


def _joints(posture: str) -> list[_XY]:
    """Returns the person's 18 points in `posture`, in the robot's order:
    nose and neck; the right shoulder, elbow and wrist, then the left;
    the right hip, knee and ankle, then the left; and the right and left
    eye, then ear.
    """
    if posture == "squatting":
        down = _SQUAT
        knee, ankle = _SQUAT_KNEE, _SQUAT_ANKLE
        arms = [_SQUAT_ARM, _SQUAT_ARM]
    else:
        down = 0.0
        knee, ankle = _KNEE, _ANKLE
        arms = [_ARMS[arm] for arm in _POSTURE_ARMS[posture]]

    def lower(point: _XY) -> _XY:
        return point[0], point[1] - down

    def right(point: _XY) -> _XY:
        return -point[0], point[1]

    shoulder, hip, eye, ear = (lower(p) for p in (_SHOULDER, _HIP, _EYE, _EAR))
    right_arm, left_arm = arms
    return [
        lower(_NOSE), lower(_NECK),
        right(shoulder), right(right_arm[0]), right(right_arm[1]),
        shoulder, *left_arm,
        right(hip), right(knee), right(ankle),
        hip, knee, ankle,
        right(eye), eye, right(ear), ear,
    ]  # fmt: skip


@cache
def _body_png(posture: str) -> bytes:
    output = io.BytesIO()
    _body(posture).save(output, "PNG")
    return output.getvalue()


@cache
def _body(posture: str) -> Image.Image:
    side_px = BODY_PICTURE_PX * _SUPERSAMPLE
    scale = side_px / _BODY_CARD
    image = Image.new("RGB", (side_px, side_px), _CARD)
    draw = ImageDraw.Draw(image)

    def to_px(point: _XY) -> _XY:
        x, y = point
        return (_BODY_CARD / 2 + x) * scale, (_BODY_CARD - _SOLES - y) * scale

    def limb(
        start: _XY, end: _XY, start_width: float, end_width: float, colour
    ) -> None:
        """Draws a limb with round ends, tapering between two widths."""
        (x0, y0), (x1, y1) = to_px(start), to_px(end)
        length = math.dist((x0, y0), (x1, y1))
        across_x, across_y = (y0 - y1) / length, (x1 - x0) / length
        r0, r1 = start_width / 2 * scale, end_width / 2 * scale
        draw.polygon(
            [
                (x0 + across_x * r0, y0 + across_y * r0),
                (x1 + across_x * r1, y1 + across_y * r1),
                (x1 - across_x * r1, y1 - across_y * r1),
                (x0 - across_x * r0, y0 - across_y * r0),
            ],
            fill=colour,
        )
        for x, y, r in ((x0, y0, r0), (x1, y1, r1)):
            draw.ellipse((x - r, y - r, x + r, y + r), fill=colour)

    skin, shirt = _SKIN["A"], _SHIRT["A"]
    joints = _joints(posture)
    neck_y = joints[1][1]
    limb((0, neck_y - 2), (0, neck_y + 6), 4.8, 4.8, _darker(skin, 0.92))
    legs = [joints[8:11], joints[11:14]]
    for outwards, (hip, knee, ankle) in zip((-1, 1), legs, strict=True):
        x, _ = ankle
        limb((x, 2.0), (x + outwards * 1.6, 1.4), 3.4, 2.8, _SHOES)
        limb(knee, ankle, 6.0, 3.8, _TROUSERS)
        limb(hip, knee, 9.4, 6.2, _TROUSERS)
    hips_y = legs[0][0][1]
    draw.polygon(
        [
            to_px(point)
            for point in (
                (-11.2, neck_y - 0.4), (-3.6, neck_y + 1.4), (3.6, neck_y + 1.4),
                (11.2, neck_y - 0.4), (9.4, neck_y - 16.5), (10.2, hips_y),
                (-10.2, hips_y), (-9.4, neck_y - 16.5),
            )
        ],
        fill=shirt,
    )  # fmt: skip
    # Darker than the shirt's body, so an arm in front of it shows.
    sleeve = _darker(shirt, 0.88)
    for shoulder, elbow, wrist in (joints[2:5], joints[5:8]):
        hand = tuple(
            w + (w - e) * _HAND_PAST_WRIST for w, e in zip(wrist, elbow, strict=True)
        )
        limb(elbow, wrist, 3.8, 2.7, skin)
        limb(wrist, hand, 3.2, 3.8, skin)
        limb(shoulder, elbow, 6.0, 4.5, sleeve)

    # The head, as a face card's drawing has it, down to where its shirt
    # starts, its eyes at the person's eyes.
    face = _face("A", "calm", "none")
    per_unit = PICTURE_PX / _CARD_UNITS
    left, top, right, bottom = 28, 14, 132, 143
    head = face.crop(tuple(round(v * per_unit) for v in (left, top, right, bottom)))
    # The drawn eyes' distance from the middle of the face, and height.
    eye_across, eye_down = 16, 84
    eye_x, eye_y = joints[15]
    size = eye_x / eye_across
    x, y = to_px(((left - _HEAD[0]) * size, eye_y + (eye_down - top) * size))
    head = head.resize(
        (round((right - left) * size * scale), round((bottom - top) * size * scale)),
        Image.Resampling.LANCZOS,
    )
    image.paste(head, (round(x), round(y)))
    return image.reduce(_SUPERSAMPLE)
