"""Arena files: what one describes, the example arenas, and what a
student is told about a file that isn't right.
"""

import errno
import json
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

import pytest

from ugot_simulator import mecanum
from ugot_simulator.arena import (
    BALL_CM,
    CUBE_CM,
    DEFAULT_BODY_CM,
    DEFAULT_EMOTION,
    DEFAULT_FACE_CM,
    DEFAULT_MASK,
    DEFAULT_TAG_CM,
    DEFAULT_TEXT_CM,
    DEFAULT_WALL_HEIGHT_CM,
    STAR_CM,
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
    arc_points,
)
from ugot_simulator.arena_file import (
    ArenaFileError,
    arena_from_json,
    arena_text,
    default_arena_json,
    load_arena,
    save_arena,
    track_ends,
)

EXAMPLES = sorted((Path(__file__).parent.parent / "examples" / "arenas").glob("*.json"))

# The least an arena file has.
LEAST = {"width_cm": 200, "depth_cm": 150, "start": {"x_cm": 30, "y_cm": 25}}


def written(tmp_path: Path, value, name: str = "arena.json") -> Path:
    """Returns the path of a file in `tmp_path` holding `value` as JSON,
    or `value` itself when it's a string.
    """
    path = tmp_path / name
    text = value if isinstance(value, str) else json.dumps(value)
    path.write_text(text, encoding="utf-8")
    return path


def problem(tmp_path: Path, value) -> str:
    """Returns what loading `value`, as `written` writes it, says, less
    the file's path.
    """
    path = written(tmp_path, value)
    with pytest.raises(ArenaFileError) as raised:
        load_arena(path)
    message = str(raised.value)
    assert message.startswith(str(path))
    return message.removeprefix(str(path))


def test_there_are_examples():
    assert EXAMPLES


@pytest.mark.parametrize("path", EXAMPLES, ids=[path.name for path in EXAMPLES])
def test_example_loads_and_its_start_is_clear(path):
    # Raises if the start overlaps anything.
    mecanum.simulation(load_arena(path)[0])


def test_file_describes_each_kind_of_thing(tmp_path):
    arena, _ = load_arena(
        written(
            tmp_path,
            {
                "width_cm": 200,
                "depth_cm": 150,
                "wall_height_cm": 20,
                "start": {"x_cm": 30, "y_cm": 25, "heading_deg": 90},
                "obstacles": [
                    {
                        "x_cm": 100,
                        "y_cm": 120,
                        "width_cm": 30,
                        "depth_cm": 20,
                        "height_cm": 10,
                    }
                ],
                "props": [
                    {"shape": "ball", "colour": "red", "x_cm": 150, "y_cm": 40},
                    {
                        "shape": "cube",
                        "colour": "blue",
                        "x_cm": 160,
                        "y_cm": 40,
                        "size_cm": 3,
                    },
                ],
                "tracks": [
                    {
                        "points": [
                            [30, 60],
                            {"centre": [60, 60], "turn_deg": -90},
                            [100, 90],
                        ]
                    }
                ],
                "cards": [
                    {"tag_id": 3, "x_cm": 50, "y_cm": 148, "facing_deg": 180},
                    {
                        "tag_id": 4,
                        "x_cm": 198,
                        "y_cm": 50,
                        "facing_deg": 90,
                        "tag_cm": 5,
                    },
                    {"face": "B", "x_cm": 2, "y_cm": 50, "facing_deg": 270},
                    {
                        "face": "C",
                        "x_cm": 100,
                        "y_cm": 2,
                        "facing_deg": 0,
                        "emotion": "surprised",
                        "mask": "under the nose",
                        "face_cm": 10,
                    },
                ],
            },
        )
    )

    assert (arena.width_cm, arena.depth_cm, arena.wall_height_cm) == (200, 150, 20)
    assert arena.start == Pose(30, 25, 90)
    assert arena.obstacles == (Obstacle(100, 120, 30, 20, 10),)
    assert arena.props == (
        Prop("ball", "red", 150, 40, BALL_CM),
        Prop("cube", "blue", 160, 40, 3),
    )
    [track] = arena.tracks
    assert track.points == (
        (30, 60),
        *arc_points((30, 60), (60, 60), -90),
        (100, 90),
    )
    assert arena.cards == (
        Card(50, 148, 180, Tag(3, DEFAULT_TAG_CM)),
        Card(198, 50, 90, Tag(4, 5)),
        Card(2, 50, 270, Face("B", DEFAULT_EMOTION, DEFAULT_MASK, DEFAULT_FACE_CM)),
        Card(100, 2, 0, Face("C", "surprised", "under the nose", 10)),
    )


def test_what_a_file_leaves_out_takes_a_default(tmp_path):
    arena, _ = load_arena(
        written(
            tmp_path,
            LEAST
            | {"props": [{"shape": "cube", "colour": "red", "x_cm": 9, "y_cm": 9}]},
        )
    )
    assert arena.wall_height_cm == DEFAULT_WALL_HEIGHT_CM
    assert arena.start.heading_deg == 0
    assert arena.props[0].size_cm == CUBE_CM
    assert arena.obstacles == arena.tracks == arena.cards == arena.stars == ()


def test_file_describes_stars(tmp_path):
    stars = [{"x_cm": 90, "y_cm": 80}, {"x_cm": 150, "y_cm": 80, "size_cm": 16}]
    arena, _ = load_arena(written(tmp_path, LEAST | {"stars": stars}))
    assert arena.stars == (Star(90, 80, STAR_CM), Star(150, 80, 16))


def test_file_saved_with_a_byte_order_mark_loads(tmp_path):
    # As Windows' Notepad may save one.
    path = tmp_path / "arena.json"
    path.write_text(json.dumps(LEAST), encoding="utf-8-sig")
    assert load_arena(path)[0].width_cm == 200


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("   \n", " is empty"),
        (
            '{"width_cm": 200 "depth_cm": 150}',
            (
                ", line 1, column 18: a comma is missing between two things, "
                "or a closing bracket"
            ),
        ),
        (
            '{"width_cm" 200}',
            ", line 1, column 13: a colon is missing after a name",
        ),
        (
            '{"width_cm": 200} }',
            ", line 1, column 19: there's more after the arena's closing }",
        ),
        (
            '{"width_cm: 200}',
            ", line 1, column 2: a double quote is missing at a string's end",
        ),
        ('{"width_cm": NaN}', ": NaN isn't a number an arena can have"),
        (
            '{"width_cm": 1e400, "depth_cm": 150, "start": {"x_cm": 30, "y_cm": 25}}',
            ": the arena's width_cm is too large a number",
        ),
        # A whole number too large to be a float.
        (
            '{"width_cm": 1' + "0" * 400 + ', "depth_cm": 150, '
            '"start": {"x_cm": 30, "y_cm": 25}}',
            ": the arena's width_cm is too large a number",
        ),
    ],
)
def test_json_mistake_is_said_in_a_students_terms(tmp_path, text, said):
    assert problem(tmp_path, text) == said


@pytest.mark.parametrize(
    ("typed", "said"),
    [
        ('"props": [], "props": []', 'the arena has "props"'),
        (
            (
                '"props": [{"shape": "ball", "colour": "red", "x_cm": 9, "y_cm": 9}, '
                '{"shape": "ball", "x_cm": 90, "colour": "red", "x_cm": 9, "y_cm": 9}]'
            ),
            'Prop 2 has "x_cm"',
        ),
        # Looked at before its fields, for which picture it has.
        (
            (
                '"cards": [{"tag_id": 1, "tag_id": 2, "x_cm": 50, "y_cm": 148, '
                '"facing_deg": 180}]'
            ),
            'Card 1 has "tag_id"',
        ),
        (
            (
                '"tracks": [{"points": [[30, 60], '
                '{"centre": [60, 60], "turn_deg": 90, "turn_deg": -90}]}]'
            ),
            'Track 1\'s point 2 has "turn_deg"',
        ),
    ],
)
def test_name_more_than_once_is_refused_where_it_is(tmp_path, typed, said):
    text = f"{json.dumps(LEAST)[:-1]}, {typed}}}"
    assert problem(tmp_path, text) == (
        f": {said} more than once; it can have it only once"
    )


def test_brackets_nested_too_deep_to_read_are_refused(tmp_path):
    # How deep that is goes by the Python and the system's stack; where
    # all of these are read, the file is refused for what it lacks.
    assert problem(tmp_path, "[" * 100_000)


# Python 3.13 and later name a comma after the last thing, where it is;
# earlier ones say what they expected after it, where that is.
NAMES_TRAILING_COMMAS = sys.version_info >= (3, 13)


@pytest.mark.parametrize(
    ("text", "said", "said_before_3_13"),
    [
        (
            '{"width_cm": 200,\n "depth_cm": 150,\n}',
            ", line 2, column 17: there's a comma after the last thing in { }",
            (
                ', line 3, column 1: expected a name in double quotes, such as "x_cm"; '
                "a comma after the last thing in { }, or single quotes, give this"
            ),
        ),
        (
            '{"obstacles": [1, 2, ]}',
            ", line 1, column 20: there's a comma after the last thing in [ ]",
            (
                ", line 1, column 22: expected a value; a comma after the last thing "
                "in [ ] gives this"
            ),
        ),
    ],
)
def test_comma_after_the_last_thing_is_said_in_a_students_terms(
    tmp_path, text, said, said_before_3_13
):
    expected = said if NAMES_TRAILING_COMMAS else said_before_3_13
    assert problem(tmp_path, text) == expected


@pytest.mark.parametrize(
    ("change", "said"),
    [
        ({"width_cm": "200"}, ': the arena\'s width_cm is "200"; it must be a number'),
        ({"width_cm": True}, ": the arena's width_cm is true; it must be a number"),
        ({"start": None}, ": the arena's start must be in { }, with names and values"),
        ({"start": {"x_cm": 30}}, ': the start needs "y_cm"'),
        (
            {"walls": 4},
            (
                ': the arena has "walls", which isn\'t a name it can have; it can have '
                "width_cm, depth_cm, start, wall_height_cm, obstacles, props, tracks, "
                "cards, stars"
            ),
        ),
        (
            {"props": [{"shape": "ball", "color": "red", "x_cm": 9, "y_cm": 9}]},
            (
                ': Prop 1 has "color", which isn\'t a name it can have; it can '
                "have shape, colour, x_cm, y_cm, size_cm"
            ),
        ),
        (
            {"props": [{"shape": "sphere", "colour": "red", "x_cm": 9, "y_cm": 9}]},
            ': Prop 1: a prop\'s shape is "ball" or "cube", not "sphere"',
        ),
        (
            {"props": [{"shape": "ball", "colour": "pink", "x_cm": 9, "y_cm": 9}]},
            (
                ': Prop 1: a prop\'s colour is "red", "orange", "yellow", '
                '"green", "blue" or "purple", not "pink"'
            ),
        ),
        (
            {"cards": [{"tag_id": 1.0, "x_cm": 50, "y_cm": 148, "facing_deg": 180}]},
            ": Card 1's tag_id is 1.0; it must be a whole number",
        ),
        (
            {"cards": [{"tag_id": 12, "x_cm": 50, "y_cm": 148, "facing_deg": 180}]},
            ": Card 1: a card's tag ID is from 0 to 9: 12",
        ),
        (
            {"cards": [{"x_cm": 50, "y_cm": 148, "facing_deg": 180}]},
            (
                ': Card 1 needs one of "tag_id", "face", "hand", "text" or "body", '
                "for what's printed on it"
            ),
        ),
        (
            {
                "cards": [
                    {"tag_id": 1, "face": "A", "x_cm": 5, "y_cm": 5, "facing_deg": 0}
                ]
            },
            (
                ': Card 1 has "tag_id" and "face"; it can have only one of '
                '"tag_id", "face", "hand", "text" or "body"'
            ),
        ),
        (
            {"cards": [{"hand": "wave", "x_cm": 5, "y_cm": 5, "facing_deg": 0}]},
            (
                ': Card 1: a hand\'s gesture is "stone", "scissor", "palm", '
                '"ok", "good", "chaping", "1", "3", "4", "heart_two", "6", "7" or '
                '"8", not "wave"'
            ),
        ),
        (
            {"cards": [{"body": "waving", "x_cm": 5, "y_cm": 5, "facing_deg": 0}]},
            (
                ': Card 1: a body\'s pose is "standing", "arms up", "arms out", '
                '"left arm up", "right arm up", "left arm out", "right arm out" or '
                '"squatting", not "waving"'
            ),
        ),
        (
            {
                "cards": [
                    {"face": "A", "mask": "on", "x_cm": 5, "y_cm": 5, "facing_deg": 0}
                ]
            },
            (
                ': Card 1: a face\'s mask is "none", "worn" or "under the nose", '
                'not "on"'
            ),
        ),
        (
            {"cards": [{"text": "Stop", "x_cm": 5, "y_cm": 5, "facing_deg": 0}]},
            ": Card 1's text must be a list, in [ ]",
        ),
        (
            {"cards": [{"text": ["Go", 1], "x_cm": 5, "y_cm": 5, "facing_deg": 0}]},
            ": Card 1's text, line 2, is 1; it must be in double quotes",
        ),
        (
            {"cards": [{"text": ["Café"], "x_cm": 5, "y_cm": 5, "facing_deg": 0}]},
            (
                ": Card 1: a line of a card's text is up to 20 letters A to Z "
                'or a to z, digits and spaces, with no space at either end, not "Café"'
            ),
        ),
        (
            {"cards": [{"text": [], "x_cm": 5, "y_cm": 5, "facing_deg": 0}]},
            ": Card 1: a card's text is 1 to 3 lines, not 0",
        ),
        (
            {"tracks": [{"points": [[10, 10], [20, 20, 30]]}]},
            (
                ": Track 1's point 2 is [20, 20, 30]; it must be [x, y], or a "
                'curve such as {"centre": [x, y], "turn_deg": 90}'
            ),
        ),
        (
            {"tracks": [{"points": [{"centre": [10, 10], "turn_deg": 90}]}]},
            (
                ": Track 1's point 1 is a curve, which must come after a "
                "point it starts from"
            ),
        ),
        (
            {"tracks": [{"points": [[10, 10], {"centre": [10, 10], "turn_deg": 90}]}]},
            ": Track 1: a curve's centre can't be the point it starts from",
        ),
    ],
)
def test_file_not_as_described_is_said_in_a_students_terms(tmp_path, change, said):
    assert problem(tmp_path, LEAST | change) == said


def test_every_problem_in_the_arena_is_listed(tmp_path):
    box = {"x_cm": 100, "y_cm": 100, "width_cm": 30, "depth_cm": 30, "height_cm": 10}
    single = problem(
        tmp_path,
        LEAST | {"cards": [{"tag_id": 3, "x_cm": 300, "y_cm": 10, "facing_deg": 0}]},
    )
    assert single == ": Card 1 isn't inside the walls"
    said = problem(
        tmp_path,
        LEAST
        | {
            "obstacles": [box, box | {"x_cm": 110}],
            "cards": [{"tag_id": 3, "x_cm": 300, "y_cm": 10, "facing_deg": 0}],
        },
    )
    assert said == (
        " has 2 problems:\n  - Card 1 isn't inside the walls\n  - Box 1 overlaps Box 2"
    )


def test_file_not_in_utf8_is_refused(tmp_path):
    path = tmp_path / "arena.json"
    path.write_bytes(b"\xff\xfe")
    with pytest.raises(ArenaFileError) as error:
        load_arena(path)
    assert str(error.value) == f"{path} isn't a text file saved as UTF-8"


def test_file_that_cant_be_read_is_named(tmp_path):
    path = tmp_path / "missing.json"
    # Escaped, as a Windows path's backslashes would start escapes.
    with pytest.raises(ArenaFileError, match=f"^can't read {re.escape(str(path))}: "):
        load_arena(path)


@pytest.mark.parametrize("path", EXAMPLES, ids=[path.name for path in EXAMPLES])
def test_file_is_written_as_the_examples_are_laid_out(path):
    text = path.read_text(encoding="utf-8")
    assert arena_text(json.loads(text)) == text


def test_hand_card_is_read_with_its_gesture():
    value = LEAST | {
        "cards": [{"hand": "heart_two", "x_cm": 50, "y_cm": 2, "facing_deg": 0}]
    }
    assert arena_from_json(value).cards == (Card(50, 2, 0, Hand("heart_two")),)


def test_body_card_is_read_with_its_pose_and_its_size_if_given():
    value = LEAST | {
        "cards": [
            {"body": "arms up", "x_cm": 50, "y_cm": 2, "facing_deg": 0},
            {
                "body": "squatting",
                "body_cm": 15,
                "x_cm": 2,
                "y_cm": 50,
                "facing_deg": 270,
            },
        ]
    }
    assert arena_from_json(value).cards == (
        Card(50, 2, 0, Body("arms up", DEFAULT_BODY_CM)),
        Card(2, 50, 270, Body("squatting", 15)),
    )


def test_text_card_is_read_with_its_lines_and_its_size_if_given():
    value = LEAST | {
        "cards": [
            {"text": ["Turn left", "at 3"], "x_cm": 50, "y_cm": 2, "facing_deg": 0},
            {
                "text": ["Stop"],
                "text_cm": 2.3,
                "x_cm": 2,
                "y_cm": 50,
                "facing_deg": 270,
            },
        ]
    }
    assert arena_from_json(value).cards == (
        Card(50, 2, 0, Text(("Turn left", "at 3"), DEFAULT_TEXT_CM)),
        Card(2, 50, 270, Text(("Stop",), 2.3)),
    )


def test_track_ends_say_where_each_of_a_files_points_ends():
    value = LEAST | {
        "width_cm": 200,
        "tracks": [
            {
                "points": [
                    [30, 10],
                    [30, 60],
                    {"centre": [60, 60], "turn_deg": -90},
                    [100, 90],
                ]
            }
        ],
    }
    [points] = [track.points for track in arena_from_json(value).tracks]
    curve = arc_points((30, 60), (60, 60), -90)
    assert track_ends(value) == [[0, 1, 1 + len(curve), 2 + len(curve)]]
    assert points[1 + len(curve)] == curve[-1]


def test_saved_file_loads_as_the_json_it_was_given(tmp_path):
    path = tmp_path / "arena.json"
    value = default_arena_json()
    save_arena(path, value, new=True)
    assert load_arena(path)[1] == value

    # Saved again, it's replaced, with nothing left beside it.
    value["start"]["x_cm"] = 140.0
    save_arena(path, value, new=False)
    assert '"x_cm": 140,' in path.read_text(encoding="utf-8")
    assert load_arena(path)[1] == value
    assert [file.name for file in tmp_path.iterdir()] == ["arena.json"]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no read permissions")
def test_saved_again_file_keeps_who_can_read_it(tmp_path):
    path = tmp_path / "arena.json"
    save_arena(path, LEAST, new=True)
    path.chmod(0o644)
    save_arena(path, LEAST, new=False)
    assert stat.S_IMODE(path.stat().st_mode) == 0o644


class FullDisk:
    """A text file whose `write` fails partway, as on a full disk; the
    rest is `file`'s own.
    """

    def __init__(self, file) -> None:
        self._file = file

    def write(self, text: str) -> None:
        self._file.write(text[:10])
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    def __enter__(self):
        return self

    def __exit__(self, *error) -> None:
        self._file.close()

    def __getattr__(self, name: str):
        return getattr(self._file, name)


@pytest.mark.parametrize("new", [True, False], ids=["new", "saved again"])
def test_save_that_cant_be_written_leaves_no_file_it_made(tmp_path, monkeypatch, new):
    path = tmp_path / "arena.json"
    if not new:
        save_arena(path, LEAST, new=True)
    path_open, temporary_file = Path.open, tempfile.NamedTemporaryFile
    with monkeypatch.context() as patched:
        patched.setattr(
            Path,
            "open",
            lambda self, *args, **kw: FullDisk(path_open(self, *args, **kw)),
        )
        patched.setattr(
            tempfile,
            "NamedTemporaryFile",
            lambda *args, **kw: FullDisk(temporary_file(*args, **kw)),
        )
        with pytest.raises(OSError):
            save_arena(path, LEAST | {"width_cm": 300}, new=new)
    assert [file.name for file in tmp_path.iterdir()] == ([] if new else ["arena.json"])
    if not new:
        assert load_arena(path)[1] == LEAST


def test_save_refused_over_a_read_only_file_leaves_no_file_it_made(
    tmp_path, monkeypatch
):
    path = tmp_path / "arena.json"
    save_arena(path, LEAST, new=True)
    path.chmod(stat.S_IREAD)
    os_replace, os_unlink = os.replace, os.unlink

    def refused(name) -> bool:
        return not os.stat(name).st_mode & stat.S_IWRITE

    # As on Windows, which neither replaces nor deletes a read-only file.
    def windows_replace(source, target) -> None:
        if refused(target):
            raise PermissionError(errno.EACCES, "Access is denied")
        os_replace(source, target)

    def windows_unlink(name) -> None:
        if refused(name):
            raise PermissionError(errno.EACCES, "Access is denied")
        os_unlink(name)

    try:
        with monkeypatch.context() as patched:
            patched.setattr(os, "replace", windows_replace)
            patched.setattr(os, "unlink", windows_unlink)
            with pytest.raises(PermissionError):
                save_arena(path, LEAST | {"width_cm": 300}, new=False)
        assert [file.name for file in tmp_path.iterdir()] == ["arena.json"]
        assert load_arena(path)[1] == LEAST
    finally:
        path.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_new_file_isnt_written_over_one_already_there(tmp_path):
    path = written(tmp_path, "not an arena")
    with pytest.raises(FileExistsError):
        save_arena(path, LEAST, new=True)
    assert path.read_text(encoding="utf-8") == "not an arena"
