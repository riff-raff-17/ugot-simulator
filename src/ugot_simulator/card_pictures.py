"""The pictures printed on cards other than tags, drawn once each with
Pillow: programs' pictures paste them where the card shows, and the view
gets the same image from the view server (ADR-0028).

A face card shows a drawn person's head and shoulders, in flat shapes,
in units where the face is 100 wide from ear to ear and the card
`_CARD_UNITS` square.
"""

import io
import math
from functools import cache

from PIL import Image, ImageDraw

from ugot_simulator.arena import DEFAULT_FACE_CM, FACE_CARD_PER_FACE, Face

# How many pixels a side of a card's picture has. A face card's face then
# has more pixels than the camera shows it with from as near as the robot
# found one (docs/robot-behaviour.md › Camera).
PICTURE_PX = 256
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
# (docs/robot-behaviour.md › Camera). Where the box sat on that face
# wasn't measured: `face_box` centres it across the head, its bottom at
# the chin.
_FACE_BOX_CM = (3.8, 4.7)


def picture(face: Face) -> Image.Image:
    """Returns `face`'s card's picture, `PICTURE_PX` square, as seen from
    in front. Its size on the card is `face`'s to scale.
    """
    return _face(face.person, face.emotion, face.mask)


def png(face: Face) -> bytes:
    """Returns `picture` of `face` as a PNG file."""
    return _png(face.person, face.emotion, face.mask)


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
