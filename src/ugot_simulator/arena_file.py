"""Arena files: an arena written as JSON, which `ugot-sim --arena` reads
(ADR-0019). docs/arenas.md is the format, for students and teachers;
`load_arena` is what it's checked against.

The keys are the names `arena.py` gives the same things, which the
`arena` event sends the view, so each has one spelling everywhere.
"""

import json
import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ugot_simulator.arena import (
    BALL_CM,
    CUBE_CM,
    DEFAULT_TAG_CM,
    DEFAULT_WALL_HEIGHT_CM,
    Arena,
    Card,
    Obstacle,
    Pose,
    Prop,
    Track,
    arc_points,
    nth,
)


class ArenaFileError(Exception):
    """An arena file that can't be read, or describes an arena the
    simulator can't simulate. Its message names the file and says what
    to change, in a student's terms.
    """


class _NotAsDescribed(ValueError):
    """A value in an arena file that isn't what docs/arenas.md says goes
    there. Its message says what to change, in a student's terms.
    """


# Python's messages for the mistakes JSON is most often written with, in
# a student's terms, by how each starts. Python 3.13 and later name a
# comma after the last thing; earlier ones expect a name or a value
# after it.
_JSON_MISTAKES = {
    "Illegal trailing comma before end of object": "there's a comma after "
    "the last thing in { }",
    "Illegal trailing comma before end of array": "there's a comma after "
    "the last thing in [ ]",
    "Expecting ',' delimiter": "a comma is missing between two things, "
    "or a closing bracket",
    "Expecting property name enclosed in double quotes": "expected a name "
    'in double quotes, such as "x_cm"; a comma after the last thing in '
    "{ }, or single quotes, give this",
    "Expecting value": "expected a value; a comma after the last thing in "
    "[ ] gives this",
    "Expecting ':' delimiter": "a colon is missing after a name",
    "Extra data": "there's more after the arena's closing }",
    "Unterminated string": "a double quote is missing at a string's end",
}


def load_arena(path: Path) -> Arena:
    """Returns the arena the file at `path` describes. Raises
    `ArenaFileError` when it can't be read, isn't JSON, isn't an arena
    as docs/arenas.md describes, or has any of `Arena.problems`; not
    when the robot's start isn't clear, which `Simulation` raises.
    """
    try:
        # Windows' Notepad may start a file with a byte order mark.
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise ArenaFileError(f"can't read {path}: {error.strerror}") from None
    except UnicodeDecodeError:
        raise ArenaFileError(f"{path} isn't a text file saved as UTF-8") from None
    try:
        value = json.loads(text, parse_constant=_refuse_constant)
    except json.JSONDecodeError as error:
        mistake = next(
            (
                said
                for start, said in _JSON_MISTAKES.items()
                if error.msg.startswith(start)
            ),
            error.msg,
        )
        raise ArenaFileError(
            f"{path}, line {error.lineno}, column {error.colno}: {mistake}"
        ) from None
    except ValueError as error:
        raise ArenaFileError(f"{path}: {error}") from None
    try:
        arena = arena_from_json(value)
    except ValueError as error:
        raise ArenaFileError(f"{path}: {error}") from None
    if problems := arena.problems():
        if len(problems) == 1:
            raise ArenaFileError(f"{path}: {problems[0]}")
        listed = "".join(f"\n  - {problem}" for problem in problems)
        raise ArenaFileError(f"{path} has {len(problems)} problems:{listed}")
    return arena


def arena_from_json(value: Any) -> Arena:
    """Returns the arena `value`, as `json.loads` returns a file's,
    describes. Raises `ValueError`, saying what to change, when it isn't
    an arena as docs/arenas.md describes; not for `Arena.problems`.
    """
    fields = _fields(
        value,
        "the arena",
        required={"width_cm": _number, "depth_cm": _number, "start": _object},
        optional={
            "wall_height_cm": _number,
            "obstacles": _list,
            "props": _list,
            "tracks": _list,
            "cards": _list,
        },
    )
    return Arena(
        width_cm=fields["width_cm"],
        depth_cm=fields["depth_cm"],
        wall_height_cm=fields.get("wall_height_cm", DEFAULT_WALL_HEIGHT_CM),
        start=_start(fields["start"]),
        obstacles=_each(fields, "obstacles", "obstacle", _obstacle),
        props=_each(fields, "props", "prop", _prop),
        tracks=_each(fields, "tracks", "track", _track),
        cards=_each(fields, "cards", "card", _card),
    )


def _refuse_constant(constant: str) -> None:
    """Refuses JSON's `NaN` and `Infinity`, which `json.loads` would
    otherwise take as numbers.
    """
    raise ValueError(f"{constant} isn't a number an arena can have")


def _number(value: Any, name: str) -> float:
    # `bool` is an `int` in Python, but `true` isn't a number in JSON.
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _NotAsDescribed(f"{name} is {json.dumps(value)}; it must be a number")
    if not math.isfinite(value):
        raise _NotAsDescribed(f"{name} is too large a number")
    return value


def _whole_number(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise _NotAsDescribed(
            f"{name} is {json.dumps(value)}; it must be a whole number"
        )
    return value


def _string(value: Any, name: str) -> str:
    if not isinstance(value, str):
        raise _NotAsDescribed(
            f"{name} is {json.dumps(value)}; it must be in double quotes"
        )
    return value


def _list(value: Any, name: str) -> list:
    if not isinstance(value, list):
        raise _NotAsDescribed(f"{name} must be a list, in [ ]")
    return value


def _object(value: Any, name: str) -> dict:
    if not isinstance(value, dict):
        raise _NotAsDescribed(f"{name} must be in {{ }}, with names and values")
    return value


def _fields(
    value: Any,
    name: str,
    required: dict[str, Callable[[Any, str], Any]],
    optional: dict[str, Callable[[Any, str], Any]],
) -> dict[str, Any]:
    """Returns `value`'s fields, each checked by its function in
    `required` or `optional`. Raises `ValueError` when `value` isn't an
    object, lacks a field in `required`, or has one in neither.
    """
    _object(value, name)
    known = required | optional
    for key in value:
        if key not in known:
            raise _NotAsDescribed(
                f"{name} has {json.dumps(key)}, which isn't a name it can have; "
                f"it can have {', '.join(known)}"
            )
    for key in required:
        if key not in value:
            raise _NotAsDescribed(f"{name} needs {json.dumps(key)}")
    return {key: known[key](field, f"{name}'s {key}") for key, field in value.items()}


def _each(
    fields: dict[str, Any], key: str, kind: str, read: Callable[[Any, str], Any]
) -> tuple:
    """Returns what `read` makes of each item in `fields[key]`, if it's
    there, named as `nth` names an item of `kind`. A `ValueError` its
    constructor raises is said to be about that item.
    """
    items = []
    for index, value in enumerate(fields.get(key, [])):
        name = nth(kind, index)
        try:
            items.append(read(value, name))
        except ValueError as error:
            message = str(error)
            raise _NotAsDescribed(
                message if message.startswith(name) else f"{name}: {message}"
            ) from None
    return tuple(items)


def _start(value: Any) -> Pose:
    fields = _fields(
        value,
        "the start",
        required={"x_cm": _number, "y_cm": _number},
        optional={"heading_deg": _number},
    )
    return Pose(fields["x_cm"], fields["y_cm"], fields.get("heading_deg", 0))


def _obstacle(value: Any, name: str) -> Obstacle:
    fields = _fields(
        value,
        name,
        required={
            key: _number
            for key in ("x_cm", "y_cm", "width_cm", "depth_cm", "height_cm")
        },
        optional={},
    )
    return Obstacle(**fields)


def _prop(value: Any, name: str) -> Prop:
    fields = _fields(
        value,
        name,
        required={
            "shape": _string,
            "colour": _string,
            "x_cm": _number,
            "y_cm": _number,
        },
        optional={"size_cm": _number},
    )
    size = fields.get("size_cm", CUBE_CM if fields["shape"] == "cube" else BALL_CM)
    return Prop(fields["shape"], fields["colour"], fields["x_cm"], fields["y_cm"], size)


def _track(value: Any, name: str) -> Track:
    fields = _fields(value, name, required={"points": _list}, optional={})
    points: list[tuple[float, float]] = []
    for index, point in enumerate(fields["points"]):
        point_name = f"{name}'s {nth('point', index).removeprefix('the ')}"
        if isinstance(point, dict):
            curve = _fields(
                point,
                point_name,
                required={"centre": _point, "turn_deg": _number},
                optional={},
            )
            if not points:
                raise _NotAsDescribed(
                    f"{point_name} is a curve, which must come after a point it starts from"
                )
            points.extend(arc_points(points[-1], curve["centre"], curve["turn_deg"]))
        else:
            points.append(_point(point, point_name))
    return Track(tuple(points))


def _point(value: Any, name: str) -> tuple[float, float]:
    if not (isinstance(value, list) and len(value) == 2):
        raise _NotAsDescribed(
            f"{name} is {json.dumps(value)}; it must be [x, y], or a curve "
            'such as {"centre": [x, y], "turn_deg": 90}'
        )
    x, y = (_number(coordinate, name) for coordinate in value)
    return x, y


def _card(value: Any, name: str) -> Card:
    fields = _fields(
        value,
        name,
        required={
            "tag_id": _whole_number,
            "x_cm": _number,
            "y_cm": _number,
            "facing_deg": _number,
        },
        optional={"tag_cm": _number},
    )
    return Card(
        fields["x_cm"],
        fields["y_cm"],
        fields["facing_deg"],
        fields["tag_id"],
        fields.get("tag_cm", DEFAULT_TAG_CM),
    )
