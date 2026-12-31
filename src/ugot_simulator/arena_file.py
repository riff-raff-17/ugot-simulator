"""Arena files: an arena written as JSON, which `ugot-sim --arena` reads
(ADR-0026). docs/arenas.md is the format, for students and teachers;
`load_arena` is what it's checked against.

The keys are the names `arena.py` gives the same things, which the
`arena` event sends the view, so each has one spelling everywhere.
"""

import json
import math
import os
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ugot_simulator.arena import (
    BALL_CM,
    CARD_THICKNESS_CM,
    CUBE_CM,
    DEFAULT_BODY_CM,
    DEFAULT_EMOTION,
    DEFAULT_FACE_CM,
    DEFAULT_MASK,
    DEFAULT_TAG_CM,
    DEFAULT_TEXT_CM,
    DEFAULT_WALL_HEIGHT_CM,
    STAR_CM,
    Arena,
    Body,
    Card,
    Face,
    Hand,
    Obstacle,
    Pose,
    Prop,
    Star,
    Tag,
    Text,
    Track,
    arc_points,
    numbered,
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


# Python's messages for some mistakes in JSON, in a student's terms, by
# how each starts. Python 3.13 and later name a comma after the last
# thing; earlier ones expect a name or a value after it.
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


def load_arena(path: Path) -> tuple[Arena, Any]:
    """Returns the arena the file at `path` describes, and the file's
    JSON, as `json.loads` returns it. Raises `ArenaFileError` when it
    can't be read, isn't JSON, isn't an arena as docs/arenas.md
    describes, or has any of `Arena.problems`; not when the robot's
    start isn't clear, which `Simulation` raises.
    """
    try:
        # Windows' Notepad may start a file with a byte order mark.
        text = path.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise ArenaFileError(f"can't read {path}: {error.strerror}") from None
    except UnicodeDecodeError:
        raise ArenaFileError(f"{path} isn't a text file saved as UTF-8") from None
    if not text.strip():
        raise ArenaFileError(f"{path} is empty")
    try:
        value = json.loads(
            text, parse_constant=_refuse_constant, object_pairs_hook=_object_of
        )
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
    except RecursionError:
        raise ArenaFileError(
            f"{path} has more brackets inside each other than an arena has"
        ) from None
    try:
        arena = arena_from_json(value)
    except ValueError as error:
        raise ArenaFileError(f"{path}: {error}") from None
    if problems := arena.problems():
        if len(problems) == 1:
            raise ArenaFileError(f"{path}: {problems[0].message}")
        listed = "".join(f"\n  - {problem.message}" for problem in problems)
        raise ArenaFileError(f"{path} has {len(problems)} problems:{listed}")
    return arena, value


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
            "stars": _list,
        },
    )
    return Arena(
        width_cm=fields["width_cm"],
        depth_cm=fields["depth_cm"],
        wall_height_cm=fields.get("wall_height_cm", DEFAULT_WALL_HEIGHT_CM),
        start=_start(fields["start"]),
        obstacles=_each(fields, "obstacles", "box", _obstacle),
        props=_each(fields, "props", "prop", _prop),
        tracks=_each(fields, "tracks", "track", _track),
        cards=_each(fields, "cards", "card", _card),
        stars=_each(fields, "stars", "star", _star),
    )


class _Repeating(dict):
    """An object in a file that has the name `repeated` more than once,
    which `_object` refuses.
    """

    repeated: str


def _object_of(pairs: list[tuple[str, Any]]) -> dict:
    """Returns the JSON object with `pairs`, a `_Repeating` when a name is
    in it more than once: `json.loads` would otherwise keep the last alone
    and say nothing. Refusing it here couldn't say which thing in the
    arena it is.
    """
    value = dict(pairs)
    if len(value) == len(pairs):
        return value
    names = [name for name, _ in pairs]
    repeating = _Repeating(value)
    repeating.repeated = next(name for name in names if names.count(name) > 1)
    return repeating


def _refuse_constant(constant: str) -> None:
    """Refuses JSON's `NaN` and `Infinity`, which `json.loads` would
    otherwise take as numbers.
    """
    raise ValueError(f"{constant} isn't a number an arena can have")


def _number(value: Any, name: str) -> float:
    # `bool` is an `int` in Python, but `true` isn't a number in JSON.
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise _NotAsDescribed(f"{name} is {json.dumps(value)}; it must be a number")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        # A whole number too large to be a float.
        finite = False
    if not finite:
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
    if isinstance(value, _Repeating):
        raise _NotAsDescribed(
            f"{name} has {json.dumps(value.repeated)} more than once; "
            "it can have it only once"
        )
    return value


def _fields(
    value: Any,
    name: str,
    required: dict[str, Callable[[Any, str], Any]],
    optional: dict[str, Callable[[Any, str], Any]],
) -> dict[str, Any]:
    """Returns `value`'s fields, each checked by its function in
    `required` or `optional`. Raises `ValueError` when `_object` refuses
    `value`, or it lacks a field in `required`, or has one in neither.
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
    there, named as `numbered` names an item of `kind`. A `ValueError` its
    constructor raises is said to be about that item.
    """
    items = []
    for index, value in enumerate(fields.get(key, [])):
        name = numbered(kind, index)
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
    return Track(tuple(_track_points(value, name)[0]))


def track_ends(value: Any) -> list[list[int]]:
    """Returns, for each track in `value`, an arena file's JSON that
    `arena_from_json` reads, the index in its `Track.points` at which
    each of the file's points ends: a curve's last point.
    """
    return [
        _track_points(track, numbered("track", i))[1]
        for i, track in enumerate(value.get("tracks", []))
    ]


def _track_points(value: Any, name: str) -> tuple[list[tuple[float, float]], list[int]]:
    """Returns the points of the track `value` describes, its curves made
    into points, and the index among them at which each of `value`'s
    points ends.
    """
    fields = _fields(value, name, required={"points": _list}, optional={})
    points: list[tuple[float, float]] = []
    ends = []
    for number, point in enumerate(fields["points"], 1):
        point_name = f"{name}'s point {number}"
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
        ends.append(len(points) - 1)
    return points, ends


def _point(value: Any, name: str) -> tuple[float, float]:
    if not (isinstance(value, list) and len(value) == 2):
        raise _NotAsDescribed(
            f"{name} is {json.dumps(value)}; it must be [x, y], or a curve "
            'such as {"centre": [x, y], "turn_deg": 90}'
        )
    x, y = (_number(coordinate, name) for coordinate in value)
    return x, y


# What a card can have printed on it, by the name that says so in an
# arena file.
_PICTURES = ("tag_id", "face", "hand", "text", "body")


def _card(value: Any, name: str) -> Card:
    place = {"x_cm": _number, "y_cm": _number, "facing_deg": _number}
    pictures = [key for key in _PICTURES if key in _object(value, name)]
    if len(pictures) != 1:
        quoted = [json.dumps(key) for key in _PICTURES]
        named = f"{', '.join(quoted[:-1])} or {quoted[-1]}"
        raise _NotAsDescribed(
            f"{name} needs one of {named}, for what's printed on it"
            if not pictures
            else f"{name} has {' and '.join(json.dumps(key) for key in pictures)}; "
            f"it can have only one of {named}"
        )
    picture: Tag | Face | Hand | Text | Body
    if pictures == ["tag_id"]:
        fields = _fields(
            value,
            name,
            required={"tag_id": _whole_number, **place},
            optional={"tag_cm": _number},
        )
        picture = Tag(fields["tag_id"], fields.get("tag_cm", DEFAULT_TAG_CM))
    elif pictures == ["hand"]:
        fields = _fields(value, name, required={"hand": _string, **place}, optional={})
        picture = Hand(fields["hand"])
    elif pictures == ["text"]:
        fields = _fields(
            value,
            name,
            required={"text": _text_lines, **place},
            optional={"text_cm": _number},
        )
        picture = Text(fields["text"], fields.get("text_cm", DEFAULT_TEXT_CM))
    elif pictures == ["body"]:
        fields = _fields(
            value,
            name,
            required={"body": _string, **place},
            optional={"body_cm": _number},
        )
        picture = Body(fields["body"], fields.get("body_cm", DEFAULT_BODY_CM))
    else:
        fields = _fields(
            value,
            name,
            required={"face": _string, **place},
            optional={"emotion": _string, "mask": _string, "face_cm": _number},
        )
        picture = Face(
            fields["face"],
            fields.get("emotion", DEFAULT_EMOTION),
            fields.get("mask", DEFAULT_MASK),
            fields.get("face_cm", DEFAULT_FACE_CM),
        )
    return Card(fields["x_cm"], fields["y_cm"], fields["facing_deg"], picture)


def _text_lines(value: Any, name: str) -> tuple[str, ...]:
    """Returns a text card's lines, `value`, named `name`, as a tuple."""
    return tuple(
        _string(line, f"{name}, line {number},")
        for number, line in enumerate(_list(value, name), 1)
    )


def _star(value: Any, name: str) -> Star:
    fields = _fields(
        value,
        name,
        required={"x_cm": _number, "y_cm": _number},
        optional={"size_cm": _number},
    )
    return Star(fields["x_cm"], fields["y_cm"], fields.get("size_cm", STAR_CM))


def default_arena() -> Arena:
    """Returns the arena the simulator starts with unless it's given an
    arena file, built from `default_arena_json`.
    """
    return arena_from_json(default_arena_json())


def default_arena_json() -> dict:
    """Returns the default arena as an arena file's JSON, a new copy each
    time: a track, two boxes, four props and four cards. The track goes
    round a loop, with a straight track up its middle that crosses it at
    a crossroad and splits at a Y, whose branches join the loop. The
    robot starts on the straight track, facing the Y; two props are in
    the camera's view, beyond the loop, and two behind the robot. A card
    stands against the middle of each wall, facing in, tags 0 to 3
    clockwise from the one straight ahead. Boxes, props and cards are
    clear of a robot following any track.
    """
    width, depth = 300, 240
    card_off_wall_cm = CARD_THICKNESS_CM / 2
    return {
        "width_cm": width,
        "depth_cm": depth,
        "start": {"x_cm": 150, "y_cm": 100},
        "obstacles": [
            {"x_cm": 35, "y_cm": 210, "width_cm": 30, "depth_cm": 30, "height_cm": 30},
            {"x_cm": 265, "y_cm": 30, "width_cm": 30, "depth_cm": 30, "height_cm": 30},
        ],
        "props": [
            {"shape": "ball", "colour": "red", "x_cm": 125, "y_cm": 203},
            {"shape": "cube", "colour": "blue", "x_cm": 180, "y_cm": 203},
            {"shape": "ball", "colour": "green", "x_cm": 110, "y_cm": 25},
            {"shape": "cube", "colour": "yellow", "x_cm": 190, "y_cm": 25},
        ],
        "tracks": [
            # Round from the crossroad, anticlockwise, through the points
            # the Y's branches join.
            {
                "points": [
                    [150, 50],
                    [190, 50],
                    {"centre": [190, 80], "turn_deg": 90},
                    [220, 150],
                    {"centre": [190, 150], "turn_deg": 90},
                    [175, 180],
                    [125, 180],
                    [110, 180],
                    {"centre": [110, 150], "turn_deg": 90},
                    [80, 80],
                    {"centre": [110, 80], "turn_deg": 90},
                    [150, 50],
                ]
            },
            {"points": [[150, 20], [150, 50], [150, 140]]},
            {"points": [[150, 140], [125, 180]]},
            {"points": [[150, 140], [175, 180]]},
        ],
        "cards": [
            {
                "tag_id": 0,
                "x_cm": width / 2,
                "y_cm": depth - card_off_wall_cm,
                "facing_deg": 180,
            },
            {
                "tag_id": 1,
                "x_cm": width - card_off_wall_cm,
                "y_cm": depth / 2,
                "facing_deg": 90,
            },
            {"tag_id": 2, "x_cm": width / 2, "y_cm": card_off_wall_cm, "facing_deg": 0},
            {
                "tag_id": 3,
                "x_cm": card_off_wall_cm,
                "y_cm": depth / 2,
                "facing_deg": 270,
            },
        ],
    }


# The longest line `arena_text` writes a track on, before it puts each
# of the track's points on a line of its own.
_LINE_LENGTH = 80


def arena_text(value: Any) -> str:
    """Returns an arena file's JSON as a file's text, laid out as
    examples/arenas/obstacle-course.json is: each list's things on a line
    each, and a track's points too if the track won't fit on one.
    """
    lines = ["{"]
    for index, (key, field) in enumerate(value.items()):
        comma = "," if index < len(value) - 1 else ""
        if not isinstance(field, list) or not field:
            lines.append(f"  {json.dumps(key)}: {_compact(field)}{comma}")
            continue
        lines.append(f"  {json.dumps(key)}: [")
        for item_index, item in enumerate(field):
            item_comma = "," if item_index < len(field) - 1 else ""
            line = f"    {_compact(item)}{item_comma}"
            if key == "tracks" and len(line) > _LINE_LENGTH:
                points = item["points"]
                lines += ["    {", '      "points": [']
                lines += [
                    f"        {_compact(point)}{',' if i < len(points) - 1 else ''}"
                    for i, point in enumerate(points)
                ]
                lines += ["      ]", f"    }}{item_comma}"]
            else:
                lines.append(line)
        lines.append(f"  ]{comma}")
    lines.append("}")
    return "\n".join(lines) + "\n"


def _compact(value: Any) -> str:
    """Returns `value` as JSON on one line: `{ "x_cm": 30 }`, `[30, 10]`,
    each whole number without a decimal point.
    """
    if isinstance(value, dict):
        if not value:
            return "{}"
        fields = ", ".join(f"{json.dumps(k)}: {_compact(v)}" for k, v in value.items())
        return f"{{ {fields} }}"
    if isinstance(value, list):
        return f"[{', '.join(_compact(item) for item in value)}]"
    if isinstance(value, float) and value.is_integer():
        return json.dumps(int(value))
    return json.dumps(value)


def save_arena(path: Path, value: Any, new: bool) -> None:
    """Writes `value`, an arena file's JSON, to `path`, laid out by
    `arena_text`, as `write_file` does.
    """
    write_file(path, arena_text(value), new)


def write_file(path: Path, text: str, new: bool) -> None:
    """Writes `text` to `path`. A `new` file mustn't be there yet:
    `FileExistsError` if it is. Otherwise the file is replaced whole, so
    one that can't be written stays as it was. Raises `OSError` when it
    can't be written, leaving no file it made.
    """
    if new:
        file = path.open("x", encoding="utf-8", newline="\n")
        try:
            with file:
                file.write(text)
        except OSError:
            path.unlink()
            raise
        return
    # Written beside it, so the rename stays on one drive.
    saving = None
    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            newline="\n",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".saving",
            delete=False,
        ) as file:
            saving = file.name
            file.write(text)
        # As the file it replaces, rather than the temporary file's own,
        # which only its owner can read.
        try:
            os.chmod(saving, stat.S_IMODE(path.stat().st_mode))
        except FileNotFoundError:
            pass
        os.replace(saving, path)
    except OSError:
        if saving is not None:
            # Windows won't delete a read-only file, as `saving` is once
            # it has a read-only `path`'s mode.
            os.chmod(saving, stat.S_IREAD | stat.S_IWRITE)
            os.unlink(saving)
        raise
