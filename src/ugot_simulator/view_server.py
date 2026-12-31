"""The view server: serves the view's files, and streams the
simulation's state to the page as server-sent events (ADR-0026).

`ViewServer` reads the simulation, through `Simulation.snapshot` and
`Simulation.arena`, runs the blocks page's programs (ADR-0050), and
changes only the simulation's arena, when a page saves one,
or uses or deletes an arena file (ADR-0026), whether a program
starting leaves the robot where it is (`keep_position`, ADR-0021), the
robot's model (ADR-0048), the screen, when a page touches it
(`Controller.touch`, ADR-0035), and, in drive mode, how the robot moves
(ADR-0047), apart from starting it again when a page asks
(`Simulation.reset`).
Each page holds one `/state` stream, or none while it's hidden behind
others (`connectInTurn` in view.js), which sends, in this order:

- `arena`: the arena and the robot's shape, as `arena_message` returns
  them, with the arena file's JSON and name (`file`) and what the
  editor needs (`editing`); then again each time the arena changes.
- `model`: the robot's model, `{"model": "mecanum"}`, then again each
  time `ViewServer.set_model` is called with one of `mecanum.MODELS`.
- `keep-position`: whether `keep_position` is set, `{"keep": true}`,
  then again each time `ViewServer.set_keep_position` is called.
- `drive-mode`: whether `Simulation.drive_mode` is on, `{"on": true}`,
  then again each time it's turned on or off.
- `controller`: the screen and lights, as `Controller.message` gives
  them, then again when they've changed, at most once each
  `SEND_INTERVAL_S`.
- `audio`: what the robot plays, as `Audio.message` gives it, then
  again when it has changed, at most once each `SEND_INTERVAL_S`.
- `warning`: every warning `WarningLog` keeps, then each new one, with
  whether a program drew it.
- `program`, each time `WarningLog.program_started` is called: the
  page forgets the warnings it has, and those still kept follow again.
- `state`: a `Snapshot`, as `state_message` returns it, every
  `SEND_INTERVAL_S`.

A browser reconnects a stream that ends, such as when the simulator
restarts, and is sent the arena, `model`, `keep-position`,
`drive-mode`, `controller`, `audio`, the warnings and the state again.

The requests that read or change arena files, `keep_position`, the
robot's model or the screen, that drive the robot, or that start the
simulation again, are taken only from a page this server served, on this
computer (invariant: edits-from-this-computer):

- `GET /arenas`: the arena folder, the arena files in it
  (`ViewServer.arena_files`), and the one in use, `null` for the
  default arena.
- `POST /arena/check`, with an arena file's JSON: answers with its
  problems, as `ViewServer.check` finds them, and the arena as the
  `arena` event sends it, with each track's `track_ends`, or `null` for
  both when `ViewServer.check` gives no arena. Changes nothing.
- `PUT /arena`, with `{"value": JSON, "file": "...", "base": JSON,
  "name": "..."}`: `ViewServer.save`.
- `POST /arena/use`, with `{"file": "..."}`: `ViewServer.use`.
- `POST /arena/delete`, with `{"file": "..."}`: `ViewServer.delete`.
- `POST /keep-position`, with `{"keep": true}` or `false`:
  `ViewServer.set_keep_position`, answered with it.
- `POST /model`, with `{"model": "engineer"}`, one of `mecanum.MODELS`:
  `ViewServer.set_model`.
- `POST /touch-screen`, with `{}`: `Controller.touch`, answered with
  `{}`.
- `POST /drive-mode`, with `{"on": true}` or `false`:
  `Simulation.set_drive_mode`, answered with it.
- `POST /steer`, with `{"right_cm_s": 0, "forward_cm_s": 30,
  "left_turn_deg_s": 0, "arm_up_deg_s": 0, "arm_left_deg_s": 0}`: the
  first three are `Motion`'s, up to `mecanum.FASTEST_CM_S` and
  `mecanum.FASTEST_TURN_DEG_S` either way, and the others, up to
  `mecanum.FASTEST_ARM_DEG_S`, `Simulation.steer`'s, which a model
  without an arm ignores.
  `Simulation.steer`, for `STEER_HOLD_S`, answered with whether drive
  mode is on, `{"on": true}`.
- `POST /clamp`, with `{}`: `Simulation.switch_clamp`, unless the model
  has no arm, answered with whether drive mode is on, `{"on": true}`.
- `POST /start-again`, with `{}`: `Simulation.reset`, answered with
  `{}`.
- `POST /blocks/python`, with `{"script": [...], "functions": [...]}`, as
  `block_programs` has them, functions optional: answered with its
  Python, `{"python": "..."}`, or an `error` saying what's wrong with
  it. Runs nothing.
- `POST /blocks/run`, with the same: `BlockRunner.run`, answered the
  same, with status 400 for an `error`.
- `POST /blocks/stop`, with `{}`: `BlockRunner.stop`, answered with
  `{}`.
- `GET /blocks/projects`: the arena folder, and the block projects in it
  (`ViewServer.project_files`).
- `POST /blocks/open`, with `{"file": "..."}`: `ViewServer.open_project`.
- `PUT /blocks/project`, with `{"value": JSON, "file": "...", "base":
  JSON, "name": "..."}`: `ViewServer.save_project`.
- `GET /blocks/state`: a stream the blocks page holds, which counts it as
  a page for `BlockRunner.page_opened`, with a `program` event, as
  `BlockRunner.message` gives it, then again each time it changes; and a
  `values` event, `{"distance_cm": 128.7, "variables": {"laps": "2"}}`,
  with what the distance sensor reads, `null` without one, and
  `BlockRunner.values`, then again when they've changed, at most once
  each `_VALUES_INTERVAL_S`; and a `block` event, `{"id": "..."}`, with
  the block that's running, as `BlockRunner.block` gives it, each time
  it has changed.

Any page may also `GET /card-picture`, with a face card's `face`,
`emotion` and `mask`, a hand card's `hand`, a body card's `body`, or a
text card's lines, top first, each as a `text`, as `arena_json`'s URLs
have them, or a tag card's `tag_id`: its picture, as `card_pictures.png`
draws it (ADR-0032).

While the server listens at this computer's loopback alone, it refuses
every request under a name other than `localhost`
(invariant: only-addresses-at-loopback).
"""

import hashlib
import ipaddress
import json
import logging
import os
import re
import socket
import socketserver
import sys
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

from ugot_simulator import camera, card_pictures, mecanum
from ugot_simulator.arena import (
    BALL_CM,
    BODY_CARD_PER_BODY,
    CARD_CELLS,
    CARD_THICKNESS_CM,
    CUBE_CM,
    DEFAULT_BODY_CM,
    DEFAULT_EMOTION,
    DEFAULT_FACE_CM,
    DEFAULT_MASK,
    DEFAULT_TAG_CM,
    DEFAULT_TEXT_CM,
    DEFAULT_WALL_HEIGHT_CM,
    EMOTIONS,
    FACE_CARD_PER_FACE,
    GESTURES,
    HAND_CARD_CM,
    MASKS,
    MAX_HEIGHT_CM,
    MAX_SIDE_CM,
    MAX_STAR_CM,
    MOST_LINE_CHARACTERS,
    MOST_TEXT_LINES,
    PEOPLE,
    POINT_DECIMALS,
    POSTURES,
    PROP_COLOURS,
    PROP_SHAPES,
    QUARTER_PIECES,
    STAR_CM,
    TAG_CELLS,
    TAG_INSIDES,
    WALL_THICKNESS_CM,
    Arena,
    Body,
    Face,
    Hand,
    Problem,
    Tag,
    Text,
)
from ugot_simulator.arena_file import (
    ArenaFileError,
    arena_from_json,
    default_arena,
    default_arena_json,
    load_arena,
    save_arena,
    track_ends,
    write_file,
)
from ugot_simulator.audio import Audio
from ugot_simulator.block_programs import BlockError, BlockRunner, program_for
from ugot_simulator.controller import SIDES, Controller
from ugot_simulator.simulation import START_BLOCKED, Motion, Simulation, Snapshot

# The port the view is served on, unless the caller gives another.
PORT = 8050

# How often a page is sent the state, in seconds. The page draws the
# motion between states smoothly, so this needn't match its frame rate.
SEND_INTERVAL_S = 0.05

# How often the blocks page is sent new values, in seconds: no faster than
# a number can be read.
_VALUES_INTERVAL_S = 0.2

# How long the robot keeps to a `/steer` request, in seconds, unless
# another comes: how long it drives on after its page has gone.
STEER_HOLD_S = 0.5

# How often the blocks page's stream sends something when nothing has
# changed, in seconds: writing is how the server finds the page has gone.
_STILL_THERE_S = 1.0

# How long a page waits before reconnecting a stream that ended, in
# milliseconds.
_RETRY_MS = 1000

# How often the server's thread looks for `ViewServer.close`, which
# waits for it, in seconds.
_CLOSE_CHECK_S = 0.05

# Only these files are served, by suffix. Set here rather than from the
# `mimetypes` module, which on Windows reads them from the registry,
# where `.js` may be `text/plain`: browsers then refuse to run the
# page's modules.
_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    # Blockly's icons and pointers.
    ".svg": "image/svg+xml",
    ".cur": "image/x-icon",
}

# The largest request the view server reads, and arena file it lists,
# in bytes: many times an arena with `MAX_PROPS_OR_CARDS` props and
# cards. `Arena.problems` sets no limit on tracks or obstacles.
_MAX_REQUEST_BYTES = 2_000_000

# The most connections from other computers the view server holds open
# at once. A browser opens at most 6 to one server, and a page keeps one
# of them, its stream. Well under the 256 files a process may have open
# on macOS unless it asks for more, as the fake robot needs some too.
_MOST_FROM_OTHER_COMPUTERS = 64

# How long the view server waits for each part of a request to arrive,
# in seconds, before it closes the connection. A request sent a little
# at a time, each part within this, isn't cut off: from another
# computer, it holds one of `_MOST_FROM_OTHER_COMPUTERS` meanwhile.
_READ_TIMEOUT_S = 10

# How long the view server waits for a page to take each thing written
# to it, in seconds, before it closes the connection: a whole file, or
# one event of the stream. Ends the stream of a computer that has gone
# to sleep or off the network. Long enough for `three.core.js` over a
# slow network.
_WRITE_TIMEOUT_S = 60

# A name for a new arena file, without `.json`: letters, digits, spaces,
# - and _, neither starting nor ending with a space, which Windows
# drops.
_FILE_NAME = re.compile(r"\w([\w -]*[\w-])?")
# Names Windows keeps for devices, whatever follows them.
_WINDOWS_DEVICES = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)", re.IGNORECASE)
_LONGEST_FILE_NAME = 100

# What a block project's file name ends in.
_PROJECT_SUFFIX = ".blocks"


class WarningLog(logging.Handler):
    """Keeps the message of every warning logged, for pages that connect
    later. A warning whose record has a true `from_program`, as
    `FakeRobot` logs those a program draws, is kept until `program_started`
    (ADR-0014). Thread-safe.
    """

    def __init__(self) -> None:
        super().__init__(logging.WARNING)
        # Each message, and its record's `from_program`.
        self._messages: list[tuple[str, bool]] = []
        self._programs = 0
        self._messages_lock = threading.Lock()

    def emit(self, record: logging.LogRecord) -> None:
        message = record.getMessage()
        from_program = getattr(record, "from_program", False)
        with self._messages_lock:
            self._messages.append((message, from_program))

    def program_started(self) -> None:
        """Forgets the warnings from programs."""
        with self._messages_lock:
            self._messages = [kept for kept in self._messages if not kept[1]]
            self._programs += 1

    def read(self) -> tuple[int, list[tuple[str, bool]]]:
        """Returns how many times `program_started` has been called, and
        each message kept, oldest first, with its record's `from_program`.
        Between two reads with the same count, messages are only added.
        """
        with self._messages_lock:
            return self._programs, list(self._messages)


def arena_message(simulation: Simulation) -> dict:
    """Returns the arena, as `arena_json` does, and the robot's shape, for
    the `arena` event, with its camera's picture size and focal length,
    which the view draws its picture with (ADR-0022). The shape's `model`
    is the robot's build, one of `models`, `mecanum.MODELS`, which a page
    on this computer can choose.
    """
    length_cm, width_cm = mecanum.OUTLINE_CM
    return {
        "models": list(mecanum.MODELS),
        "arena": arena_json(simulation.arena),
        "robot": {
            "model": simulation.model,
            "length_cm": length_cm,
            "width_cm": width_cm,
            "height_cm": mecanum.HEIGHT_CM,
            "wheel_diameter_cm": mecanum.WHEEL_DIAMETER_CM,
            "wheel_width_cm": mecanum.WHEEL_WIDTH_CM,
            "track_cm": mecanum.TRACK_CM,
            "wheelbase_cm": mecanum.WHEELBASE_CM,
            "distance_sensor": asdict(mecanum.DISTANCE_SENSOR),
            # Of `mecanum.ARM_MODEL`, which the others are built without.
            "arm": asdict(mecanum.ARM),
            "camera": {
                **asdict(mecanum.CAMERA),
                "width_px": camera.WIDTH_PX,
                "height_px": camera.HEIGHT_PX,
                "focal_px": camera.FOCAL_PX,
            },
        },
    }


def arena_json(arena: Arena) -> dict:
    """Returns `arena` for the view. Each card also has its `width_cm`,
    `height_cm` and `thickness_cm`; a tag card its tag's cells, as
    `Tag.cells` gives them, and another its picture's URL, from the
    page's, as `picture_url`.
    """
    sent = asdict(arena)
    for card, sent_card in zip(arena.cards, sent["cards"], strict=True):
        sent_card.update(
            width_cm=card.width_cm(),
            height_cm=card.height_cm(),
            thickness_cm=CARD_THICKNESS_CM,
        )
        printed = card.picture
        if isinstance(printed, Tag):
            sent_card["cells"] = printed.cells()
            continue
        if isinstance(printed, Text):
            query = {"text": printed.lines}
        elif isinstance(printed, Hand):
            query = {"hand": printed.gesture}
        elif isinstance(printed, Body):
            query = {"body": printed.posture}
        else:
            query = {
                "face": printed.person,
                "emotion": printed.emotion,
                "mask": printed.mask,
            }
        sent_card["picture_url"] = f"card-picture?{urlencode(query, doseq=True)}"
    return sent


# What the editor needs to know of arenas, beside what's in one: values
# a file can leave out, and the choices it has.
_EDITING = {
    "defaults": {
        "wall_height_cm": DEFAULT_WALL_HEIGHT_CM,
        "ball_cm": BALL_CM,
        "cube_cm": CUBE_CM,
        "star_cm": STAR_CM,
        "tag_cm": DEFAULT_TAG_CM,
        "face_cm": DEFAULT_FACE_CM,
        "emotion": DEFAULT_EMOTION,
        "mask": DEFAULT_MASK,
        "text_cm": DEFAULT_TEXT_CM,
        "body_cm": DEFAULT_BODY_CM,
    },
    "card_cm_per_tag_cm": CARD_CELLS / TAG_CELLS,
    "card_cm_per_face_cm": FACE_CARD_PER_FACE,
    "hand_card_cm": HAND_CARD_CM,
    "card_cm_per_body_cm": BODY_CARD_PER_BODY,
    "most_text_lines": MOST_TEXT_LINES,
    "most_line_characters": MOST_LINE_CHARACTERS,
    # What a text card's width is worked out from, in its capitals'
    # heights, as `card_pictures.text_card_capitals` works it out.
    "text_advances": card_pictures.text_advances(),
    "text_margin": card_pictures.TEXT_MARGIN,
    "card_thickness_cm": CARD_THICKNESS_CM,
    "wall_thickness_cm": WALL_THICKNESS_CM,
    "prop_shapes": PROP_SHAPES,
    "prop_colours": PROP_COLOURS,
    "tag_ids": len(TAG_INSIDES),
    "people": PEOPLE,
    "emotions": EMOTIONS,
    "masks": MASKS,
    "gestures": GESTURES,
    "postures": POSTURES,
    "max_side_cm": MAX_SIDE_CM,
    "max_height_cm": MAX_HEIGHT_CM,
    "max_star_cm": MAX_STAR_CM,
    # What a curve's end is worked out with, as `arc_points` works it out.
    "curve_quarter_pieces": QUARTER_PIECES,
    "point_decimals": POINT_DECIMALS,
}


def state_message(snapshot: Snapshot) -> dict:
    """Returns `snapshot`, for the `state` event. Its wheels are a list in
    the order of `Wheels`, and its arm's joints in the order of `Arm`; each
    prop it has moved is a list in the order of `MovedProp`.
    """
    return asdict(snapshot)


class ViewServer(ThreadingHTTPServer):
    """Serves the view, and the `/state` stream, on a thread of its own."""

    daemon_threads = True
    # How many connections can wait to be taken, which the system caps:
    # at 128 on macOS unless set higher. When more arrive at once than
    # wait, macOS resets some, this computer's among them, where Linux
    # has them try again.
    request_queue_size = 128
    # On Windows, reusing the address would let a second simulator
    # listen on the port too, rather than failing. Elsewhere it lets a
    # restarted simulator listen at once, while the last one's closed
    # connections linger.
    allow_reuse_address = sys.platform != "win32"

    def __init__(
        self,
        host: str,
        port: int,
        simulation: Simulation,
        warning_log: WarningLog,
        arena_value: Any,
        arena_path: Path | None,
        arena_folder: Path,
        keep_position: threading.Event | None = None,
        controller: Controller | None = None,
        audio: Audio | None = None,
        robot_address: str = "127.0.0.1",
    ) -> None:
        """`arena_value` is the simulation's arena as an arena file's
        JSON, and `arena_path` the file it was read from, which `save`
        writes to, or `None` for the default arena. The arena
        folder, `arena_folder`, is where arena files are listed, used,
        deleted and saved as new; both paths are absolute.
        `keep_position` is the view's Keep position box, which the
        `FakeRobot` serving `simulation` reads, and `set_keep_position`
        changes; `None`, one of its own. `controller` is the screen and
        lights that `FakeRobot` changes too, and `audio` what it plays;
        `None`, one of its own. `robot_address` is where block programs
        connect to that `FakeRobot`.

        Raises `OSError` when the port can't be opened, such as when
        another program already listens on it.
        """
        super().__init__((host, port), _Handler)
        # Whether only this computer can reach the view: then nobody
        # watching needs a name other than `localhost`, and a web page
        # that points one here is refused. ADR-0036.
        self.at_loopback_alone = ipaddress.ip_address(
            self.server_address[0]
        ).is_loopback
        self.simulation = simulation
        self.warning_log = warning_log
        # Replaced whole by `_use`, before the simulation's arena, so a
        # page that reads the new arena reads these with it.
        self.arena_value = arena_value
        self.arena_path = arena_path
        self.arena_folder = arena_folder
        self.keep_position = (
            threading.Event() if keep_position is None else keep_position
        )
        # How many times `set_keep_position` has been called, so each
        # stream sends a change undone before it looked.
        self.keep_position_changes = 0
        # How many times `set_model` has been called, for the same reason.
        self.model_changes = 0
        self._keep_position_lock = threading.Lock()
        self.controller = Controller() if controller is None else controller
        self.audio = Audio() if audio is None else audio
        self.robot_address = robot_address
        self.block_runner = BlockRunner(self._stop_robot)
        # Held while the arena, a file or the robot's model changes.
        self._changing = threading.Lock()
        # The connections from other computers open now: no more than
        # `_MOST_FROM_OTHER_COMPUTERS`.
        self._from_other_computers: set[socket.socket] = set()
        self._from_other_computers_lock = threading.Lock()
        self.files = _view_files()
        self.closed = threading.Event()
        self._thread: threading.Thread | None = None

    def server_bind(self) -> None:
        # `HTTPServer.server_bind` also looks up the host's name, which
        # takes seconds on some networks, for a name nothing here uses.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address) -> None:
        # A page that closes or reloads while it's being answered ends
        # its connection, and the read or write that meets that raises a
        # `ConnectionError`: not a fault to show in the terminal. Caught
        # here rather than around each of `_Handler`'s writes, as a
        # request can also be cut off while it's read, or while
        # `send_error` writes. Any other error is printed.
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)

    def verify_request(self, request, client_address) -> bool:
        # Refuses a connection from another computer while
        # `_MOST_FROM_OTHER_COMPUTERS` are open, so that many can't slow
        # or stop the simulator. Taking the connection only to answer
        # that would take a thread for each, so it's closed unanswered:
        # a page's stream tries again (`_RETRY_MS`). ADR-0026.
        if _is_from_here(request, client_address):
            return True
        with self._from_other_computers_lock:
            if len(self._from_other_computers) >= _MOST_FROM_OTHER_COMPUTERS:
                return False
            self._from_other_computers.add(request)
        return True

    def shutdown_request(self, request) -> None:
        # Called once for each connection taken, refused or not, as it
        # closes. Forgotten before it's closed, so a page that sees it
        # close can open another.
        with self._from_other_computers_lock:
            self._from_other_computers.discard(request)
        super().shutdown_request(request)

    @property
    def port(self) -> int:
        return self.server_address[1]

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self.serve_forever,
            args=(_CLOSE_CHECK_S,),
            name="view server",
            daemon=True,
        )
        self._thread.start()

    def _stop_robot(self) -> None:
        """Stops the robot as the SDK's cleanup does when a program ends:
        its wheels and arm, its sounds, and its lights.
        """
        self.simulation.stop()
        self.simulation.stop_joints()
        self.audio.stop()
        self.controller.set_lights(dict.fromkeys(SIDES, 0))

    def check(self, value: Any) -> tuple[Arena | None, list[Problem]]:
        """Returns the arena `value`, an arena file's JSON, describes, and
        its problems: what `arena_from_json` refuses, with no arena;
        otherwise `Arena.problems`, and, if none is about the arena as a
        whole, whether `Simulation.blocks_start`. An arena with a side
        `Arena.problems` refuses, not above 0 or longer than
        `MAX_SIDE_CM`, comes with no arena too, so the view doesn't draw
        it.
        """
        try:
            arena = arena_from_json(value)
        except ValueError as error:
            return None, [Problem(str(error))]
        problems = arena.problems()
        if not all(
            0 < side <= MAX_SIDE_CM for side in (arena.width_cm, arena.depth_cm)
        ):
            return None, problems
        if all(problem.things for problem in problems) and (
            self.simulation.blocks_start(arena)
        ):
            start = arena.start
            problems.append(
                Problem(START_BLOCKED, (("start", 0),), (start.x_cm, start.y_cm))
            )
        return arena, problems

    def set_keep_position(self, keep: bool) -> None:
        """Sets `keep_position` if `keep`, or else clears it, and tells
        every page.
        """
        with self._keep_position_lock:
            if keep:
                self.keep_position.set()
            else:
                self.keep_position.clear()
            self.keep_position_changes += 1

    def set_model(self, model: Any) -> tuple[int, dict]:
        """Builds the robot as `model`, one of `mecanum.MODELS`, where it
        is, and tells every page, with the `model` event. Returns the
        status and JSON to answer with: the model, or an error.
        """
        if not isinstance(model, str) or model not in mecanum.MODELS:
            return 400, {"error": f"There's no robot model called {model!r}."}
        with self._changing:
            self.simulation.use_model(model)
            self.model_changes += 1
        return 200, {"model": model}

    def arena_files(self) -> list[str]:
        """Returns the names of the arena files in the arena folder, in
        alphabetical order: the files that end in `.json` and
        `_looks_like_an_arena`, so nothing else there is used or deleted;
        and the one in use, whatever it's called and holds, or if it's
        gone, so that using it again says what's wrong with it.
        """
        try:
            paths = list(self.arena_folder.glob("*.json"))
        except OSError:
            paths = []
        names = {path.name for path in paths if _looks_like_an_arena(path)}
        in_use = self.arena_path
        if in_use is not None:
            names.add(in_use.name)
        return sorted(names, key=str.casefold)

    def save(
        self, value: Any, file: Any, name: Any, base: Any = None
    ) -> tuple[int, dict]:
        """Writes `value`, an arena file's JSON, if it has no problems
        (`check`), then starts the simulation again in it. With a `name`,
        writes a new file of that name and `.json` in the arena folder,
        and saves to it from then on; otherwise writes the arena file in
        use, which must be the one called `file`, and must still hold
        `base`, the JSON the page started editing from, unless it's gone:
        not changed by hand, or by another page, since. Returns the HTTP
        status and the answer: the file's `name`, or the `problems`, or
        an `error` saying what went wrong.
        """
        with self._changing:
            arena, problems = self.check(value)
            if arena is None or problems:
                return 409, {"problems": [asdict(p) for p in problems]}
            new = name is not None
            if new:
                if error := _file_name_error(name, "arena"):
                    return 400, {"error": error}
                path = self.arena_folder / f"{name}.json"
            elif self.arena_path is None or file != self.arena_path.name:
                using = (
                    "the default arena"
                    if self.arena_path is None
                    else self.arena_path.name
                )
                return 409, {
                    "error": f"The simulator now uses {using}. To keep your "
                    "changes, save them as a new file."
                }
            else:
                path = self.arena_path
                if _changed_since(path, base):
                    return 409, {
                        "error": f"{path.name} has changed since you started "
                        "editing it. To keep your changes, save them as a new "
                        "file; to see its changes, leave without saving, then "
                        "click Read again."
                    }
            try:
                save_arena(path, value, new)
            except FileExistsError:
                return 400, {
                    "error": f"There's already a file called {path.name} in "
                    f"{path.parent}. Give the arena another name."
                }
            except OSError as error:
                return 500, {"error": f"Can't save to {path}: {error.strerror}"}
            self._use(arena, value, path)
        if new:
            print(
                f"Saved the arena to {path}. To start with it next time: "
                f"ugot-sim --arena {_as_typed(path)}",
                flush=True,
            )
        else:
            print(f"Saved the arena to {path}.", flush=True)
        return 200, {"name": path.name}

    def use(self, file: Any) -> tuple[int, dict]:
        """Starts the simulation again in the arena file called `file`,
        one of `arena_files`, read again, or the default arena
        when it's `None`, unless the file can't be used. Returns the HTTP
        status and the answer: the file's `name`, or an `error` saying
        what's wrong with it, as `ugot-sim --arena` would.
        """
        with self._changing:
            if file is None:
                self._use(default_arena(), default_arena_json(), None)
                print("Using the default arena.", flush=True)
                return 200, {"name": None}
            path = self._arena_file(file)
            if path is None:
                return 404, {"error": _not_an_arena_file(file, self.arena_folder)}
            try:
                arena, value = load_arena(path)
            except ArenaFileError as error:
                return 409, {"error": str(error)}
            if self.simulation.blocks_start(arena):
                return 409, {"error": f"{path}: {START_BLOCKED}"}
            self._use(arena, value, path)
        print(f"Using the arena in {path}.", flush=True)
        return 200, {"name": path.name}

    def delete(self, file: Any) -> tuple[int, dict]:
        """Deletes the arena file called `file`, one of `arena_files`; if
        it's the one in use, starts the simulation again in the
        default arena. Returns the HTTP status and the answer:
        the `name` of the file in use, or an `error`.
        """
        with self._changing:
            path = self._arena_file(file)
            if path is None:
                return 404, {"error": _not_an_arena_file(file, self.arena_folder)}
            try:
                os.remove(path)
            except OSError as error:
                return 500, {"error": f"Can't delete {path}: {error.strerror}"}
            if path == self.arena_path:
                self._use(default_arena(), default_arena_json(), None)
            current = self.arena_path
        print(f"Deleted {path}.", flush=True)
        return 200, {"name": None if current is None else current.name}

    def project_files(self) -> list[str]:
        """Returns the names of the block projects in the arena folder,
        in alphabetical order.
        """
        try:
            paths = list(self.arena_folder.glob(f"*{_PROJECT_SUFFIX}"))
        except OSError:
            paths = []
        return sorted((path.name for path in paths), key=str.casefold)

    def open_project(self, file: Any) -> tuple[int, dict]:
        """Returns the HTTP status and the answer: the file's `name` and
        the block project it holds, as its `value`, or an `error` saying
        what went wrong. `file` must be one of `project_files`.
        """
        folder = self.arena_folder
        if not isinstance(file, str) or file not in self.project_files():
            return 404, {
                "error": f"There's no block project called {file} in {folder}."
            }
        try:
            value = _read_project(folder / file)
        except OSError as error:
            return 500, {"error": f"Can't read {folder / file}: {error.strerror}"}
        except ValueError:
            return 409, {"error": f"{file} isn't a block project, or is damaged."}
        return 200, {"name": file, "value": value}

    def save_project(
        self, value: Any, file: Any, name: Any, base: Any = None
    ) -> tuple[int, dict]:
        """Writes `value`, a block project. With a `name`, writes a new
        file of that name and `.blocks` in the arena folder; otherwise the
        one called `file`, which must still hold `base`, the project the
        page opened or last saved, unless it's gone. Returns the HTTP
        status and the answer: the file's `name`, or an `error` saying
        what went wrong.
        """
        if not _is_project(value):
            return 400, {"error": "The request has no block project."}
        new = name is not None
        if not new:
            stem = file.removesuffix(_PROJECT_SUFFIX) if isinstance(file, str) else ""
            if f"{stem}{_PROJECT_SUFFIX}" != file:
                return 400, {"error": "The request names no block project."}
            name = stem
        if error := _file_name_error(name, "project"):
            return 400, {"error": error}
        path = self.arena_folder / f"{name}{_PROJECT_SUFFIX}"
        with self._changing:
            if not new and _project_changed_since(path, base):
                return 409, {
                    "error": f"{path.name} has changed since you opened it. To "
                    "keep your blocks, click Save as."
                }
            try:
                write_file(path, json.dumps(value, indent=1) + "\n", new)
            except FileExistsError:
                return 400, {
                    "error": f"There's already a file called {path.name} in "
                    f"{path.parent}. Give the project another name."
                }
            except OSError as error:
                return 500, {"error": f"Can't save to {path}: {error.strerror}"}
        print(f"Saved the blocks to {path}.", flush=True)
        return 200, {"name": path.name}

    def _arena_file(self, file: Any) -> Path | None:
        """Returns the path of the arena file called `file`, if it's one
        of `arena_files`, or `None`.
        """
        if not isinstance(file, str) or file not in self.arena_files():
            return None
        return self.arena_folder / file

    def _use(self, arena: Arena, value: Any, path: Path | None) -> None:
        """Starts the simulation again in `arena`, read from `value`, the
        JSON of the file at `path`. Requires `_changing`, and an arena
        whose start isn't blocked.
        """
        self.arena_value = value
        self.arena_path = path
        self.simulation.use_arena(arena)

    def close(self) -> None:
        """Stops serving, and ends the streams and any block program."""
        self.closed.set()
        self.block_runner.close()
        if self._thread is not None:
            self.shutdown()
            self._thread.join()
        self.server_close()


def _looks_like_an_arena(path: Path) -> bool:
    """Returns whether the file at `path` holds JSON for an object with
    an arena's `width_cm`, `depth_cm` and `start`; or, when it isn't
    JSON, whether its text names all three, as an arena file with a
    mistake typed into it does, so that using it shows the mistake.
    """
    names = ("width_cm", "depth_cm", "start")
    try:
        if not path.is_file() or path.stat().st_size > _MAX_REQUEST_BYTES:
            return False
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, ValueError):
        return False
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return all(f'"{name}"' in text for name in names)
    return isinstance(value, dict) and set(names) <= value.keys()


def _changed_since(path: Path, base: Any) -> bool:
    """Returns whether the file at `path` no longer holds the arena file
    JSON `base`: it holds other JSON, or `load_arena` refuses it. Not when
    it's gone.
    """
    try:
        return path.exists() and load_arena(path)[1] != base
    except (ArenaFileError, OSError):
        return True


def _is_project(value: Any) -> bool:
    """Returns whether `value` is a block project's JSON: `version`, 1,
    and `workspace`, as Blockly saves one. What's in that is for the page
    to check: the simulator runs none of it.
    """
    return (
        isinstance(value, dict)
        and value.get("version") == 1
        and isinstance(value.get("workspace"), dict)
    )


def _read_project(path: Path) -> dict:
    """Returns the block project in the file at `path`. Raises `OSError`
    when it can't be read, and `ValueError` when it isn't one.
    """
    if path.stat().st_size > _MAX_REQUEST_BYTES:
        raise ValueError
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except RecursionError as error:
        raise ValueError from error
    if not _is_project(value):
        raise ValueError
    return value


def _project_changed_since(path: Path, base: Any) -> bool:
    """Returns whether the file at `path` no longer holds the project
    `base`. Not when it's gone.
    """
    try:
        return path.exists() and _read_project(path) != base
    except (OSError, ValueError):
        return True


def _not_an_arena_file(file: Any, folder: Path) -> str:
    return f"There's no arena file called {file} in {folder}."


def _as_typed(path: Path) -> str:
    """Returns `path` as a student types it after `ugot-sim --arena` in
    the folder they started the simulator in.
    """
    try:
        typed = str(path.relative_to(Path.cwd()))
    except ValueError:
        typed = str(path)
    return f'"{typed}"' if " " in typed else typed


def _file_name_error(name: Any, thing: str) -> str | None:
    """Returns what's wrong with `name` for a new file for `thing`, such
    as an "arena", in a student's terms: `None` when nothing is.
    """
    if not isinstance(name, str) or not name:
        return f"Give the {thing}'s file a name."
    if len(name) > _LONGEST_FILE_NAME:
        return f"A file's name can be at most {_LONGEST_FILE_NAME} letters long."
    if not _FILE_NAME.fullmatch(name):
        return (
            "A file's name can have letters, digits, spaces, - and _, and "
            "can't start with - or a space, or end with a space."
        )
    if _WINDOWS_DEVICES.fullmatch(name):
        return (
            f"Windows keeps the name {name} for itself. Give the {thing} another name."
        )
    return None


def _view_files() -> dict[str, Traversable]:
    """Returns the view's files that are served, by URL path."""
    files = {}
    folders = [("/", resources.files("ugot_simulator") / "view")]
    while folders:
        path, folder = folders.pop()
        for entry in folder.iterdir():
            if entry.is_dir():
                folders.append((f"{path}{entry.name}/", entry))
            elif any(entry.name.endswith(suffix) for suffix in _CONTENT_TYPES):
                files[path + entry.name] = entry
    return files


_ONLY_THIS_COMPUTER = "Only the computer the simulator runs on can make changes."

# What `_Handler._read_edit` returns for a request it has refused.
_REFUSED = object()


def _is_from_here(connection: socket.socket, client_address) -> bool:
    """Returns whether `connection`, from `client_address`, as
    `socket.accept` gives them, was opened on this computer: from its
    loopback, or from the very address it was opened to, as a browser
    here is at an address of this computer's on the network.

    Another computer can't open one from that address: this computer's
    replies to it go to itself. The loopback alone would leave nobody able
    to edit under `--host` with a network address, and listing every
    address this computer has would take code for each system.
    """
    if ipaddress.ip_address(client_address[0]).is_loopback:
        return True
    try:
        return connection.getsockname()[0] == client_address[0]
    except OSError:
        # Some systems don't say once the sender has ended the
        # connection. Raised from `verify_request`, it would stop the
        # server.
        return False


def _steered(request: Any) -> tuple[Motion, float, float] | None:
    """Returns what a `/steer` request's JSON asks for, as
    `Simulation.steer`'s `motion`, `arm_up_deg_s` and `arm_left_deg_s`, or
    `None` when it isn't five numbers, each no faster than its limit.
    """
    if not isinstance(request, dict):
        return None
    speeds = []
    for name, fastest in (
        ("right_cm_s", mecanum.FASTEST_CM_S),
        ("forward_cm_s", mecanum.FASTEST_CM_S),
        ("left_turn_deg_s", mecanum.FASTEST_TURN_DEG_S),
        ("arm_up_deg_s", mecanum.FASTEST_ARM_DEG_S),
        ("arm_left_deg_s", mecanum.FASTEST_ARM_DEG_S),
    ):
        speed = request.get(name)
        # `bool` is an `int`. NaN, which `json.loads` takes, fails the range.
        if isinstance(speed, bool) or not isinstance(speed, int | float):
            return None
        if not -fastest <= speed <= fastest:
            return None
        speeds.append(speed)
    *moving, arm_up, arm_left = speeds
    return mecanum.motion(*moving), arm_up, arm_left


class _Handler(BaseHTTPRequestHandler):
    server: ViewServer
    # Chromium ignores the `ETag` of an HTTP/1.0 answer, the standard
    # library's default, and asks for the whole file again.
    protocol_version = "HTTP/1.1"

    def setup(self) -> None:
        super().setup()
        # The limit for reading the request; `send_response` sets the one
        # for writing the answer. `handle_one_request` ends a request that
        # meets either.
        self.connection.settimeout(_READ_TIMEOUT_S)

    def send_response(self, code: int, message: str | None = None) -> None:
        self.connection.settimeout(_WRITE_TIMEOUT_S)
        super().send_response(code, message)
        # HTTP/1.1 keeps a connection open for more requests unless told
        # not to: an idle one from another computer would hold one of
        # `_MOST_FROM_OTHER_COMPUTERS`.
        self.send_header("Connection", "close")

    def do_GET(self) -> None:
        # invariant: only-addresses-at-loopback
        if self.server.at_loopback_alone and not self._at_address_or_localhost():
            port = self.server.port
            self._send_json(
                403,
                {
                    "error": f"Open the view at http://127.0.0.1:{port} "
                    f"or http://localhost:{port}."
                },
            )
            return
        path = urlsplit(self.path).path
        if path == "/state":
            self._stream()
            return
        if path == "/blocks/state":
            # invariant: edits-from-this-computer
            if not self._from_this_computer():
                self._send_json(403, {"error": _ONLY_THIS_COMPUTER})
                return
            self._stream_block_program()
            return
        if path == "/blocks/projects":
            if not self._from_this_computer():
                self._send_json(403, {"error": _ONLY_THIS_COMPUTER})
                return
            answer = {
                "folder": str(self.server.arena_folder),
                "files": self.server.project_files(),
            }
            self._send_json(200, answer)
            return
        if path == "/arenas":
            if not self._from_this_computer():
                self._send_json(403, {"error": _ONLY_THIS_COMPUTER})
                return
            server = self.server
            current = server.arena_path
            self._send_json(
                200,
                {
                    "folder": str(server.arena_folder),
                    "files": server.arena_files(),
                    "current": None if current is None else current.name,
                },
            )
            return
        if path == "/card-picture":
            self._send_card_picture()
            return
        file = self.server.files.get("/index.html" if path == "/" else path)
        if file is None:
            self.send_error(404)
            return
        suffix = file.name[file.name.rindex(".") :]
        self._send_body(file.read_bytes(), _CONTENT_TYPES[suffix])

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path not in (
            "/arena/check",
            "/arena/use",
            "/arena/delete",
            "/keep-position",
            "/model",
            "/touch-screen",
            "/drive-mode",
            "/steer",
            "/clamp",
            "/start-again",
            "/blocks/python",
            "/blocks/run",
            "/blocks/stop",
            "/blocks/open",
        ):
            self.send_error(404)
            return
        request = self._read_edit()
        if request is _REFUSED:
            return
        if path == "/keep-position":
            keep = request.get("keep") if isinstance(request, dict) else None
            if not isinstance(keep, bool):
                self._send_json(
                    400, {"error": "The request says neither true nor false."}
                )
                return
            self.server.set_keep_position(keep)
            self._send_json(200, {"keep": keep})
        elif path == "/model":
            model = request.get("model") if isinstance(request, dict) else None
            self._send_json(*self.server.set_model(model))
        elif path == "/touch-screen":
            self.server.controller.touch()
            self._send_json(200, {})
        elif path == "/drive-mode":
            on = request.get("on") if isinstance(request, dict) else None
            if not isinstance(on, bool):
                self._send_json(400, {"error": "The request says neither on nor off."})
                return
            self.server.simulation.set_drive_mode(on)
            self._send_json(200, {"on": on})
        elif path == "/steer":
            steered = _steered(request)
            if steered is None:
                self._send_json(400, {"error": "The robot can't be driven like that."})
                return
            simulation = self.server.simulation
            motion, *arm = steered
            if simulation.model != mecanum.ARM_MODEL:
                arm = []
            on = simulation.steer(motion, STEER_HOLD_S, *arm)
            self._send_json(200, {"on": on})
        elif path == "/clamp":
            simulation = self.server.simulation
            if simulation.model == mecanum.ARM_MODEL:
                simulation.switch_clamp()
            self._send_json(200, {"on": simulation.drive_mode})
        elif path == "/start-again":
            self.server.simulation.reset()
            self._send_json(200, {})
        elif path == "/blocks/stop":
            self.server.block_runner.stop()
            self._send_json(200, {})
        elif path in ("/blocks/python", "/blocks/run"):
            sent = request if isinstance(request, dict) else {}
            try:
                program = program_for(
                    sent.get("script"),
                    self.server.robot_address,
                    sent.get("functions", []),
                )
            except BlockError as error:
                # Blocks still being put together are no mistake of the
                # page's, until it asks to run them.
                status = 400 if path == "/blocks/run" else 200
                self._send_json(status, {"error": str(error)})
                return
            if path == "/blocks/run":
                self.server.block_runner.run(program)
            self._send_json(200, {"python": program.python})
        elif path == "/arena/check":
            arena, problems = self.server.check(request)
            answer = {
                "problems": [asdict(problem) for problem in problems],
                "arena": None if arena is None else arena_json(arena),
                "track_ends": None if arena is None else track_ends(request),
            }
            self._send_json(200, answer)
        elif not isinstance(request, dict) or "file" not in request:
            self._send_json(400, {"error": "The request names no file."})
        elif path == "/blocks/open":
            self._send_json(*self.server.open_project(request["file"]))
        elif path == "/arena/use":
            self._send_json(*self.server.use(request["file"]))
        else:
            self._send_json(*self.server.delete(request["file"]))

    def do_PUT(self) -> None:
        path = urlsplit(self.path).path
        if path not in ("/arena", "/blocks/project"):
            self.send_error(404)
            return
        request = self._read_edit()
        if request is _REFUSED:
            return
        if not isinstance(request, dict) or "value" not in request:
            self._send_json(400, {"error": "The request has nothing to save."})
            return
        save = self.server.save if path == "/arena" else self.server.save_project
        self._send_json(
            *save(
                request["value"],
                request.get("file"),
                request.get("name"),
                request.get("base"),
            )
        )

    def _from_this_computer(self) -> bool:
        """Returns whether the request comes from this computer, and
        `_at_address_or_localhost`.

        A forwarder on this computer (`socat`, a proxy) in front of the
        view would make every request it passes on come from this
        computer, and let every viewer edit (invariant:
        edits-from-this-computer). ADR-0026.
        """
        return (
            _is_from_here(self.connection, self.client_address)
            and self._at_address_or_localhost()
        )

    def _at_address_or_localhost(self) -> bool:
        """Returns whether the request's `Host` is `localhost` or an
        address, rather than another name, which a web page could have
        pointed here.
        """
        try:
            hostname = urlsplit(f"//{self.headers.get('Host', '')}").hostname
            if hostname != "localhost":
                ipaddress.ip_address(hostname or "")
        except ValueError:
            return False
        return True

    def _read_edit(self) -> Any:
        """Returns the JSON in the body of an editor's request, or
        `_REFUSED`, having answered it, when it's larger than
        `_MAX_REQUEST_BYTES`, isn't from a page this server served, on this
        computer, or isn't JSON.
        """
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        if not 0 <= length <= _MAX_REQUEST_BYTES:
            self._send_json(413, {"error": "That's too large to send."})
            return _REFUSED
        # Read before any refusal: a connection closed with the body
        # unread is reset, and Windows then drops the answer before the
        # sender reads it. A body over `_MAX_REQUEST_BYTES` stays
        # unread, so its answer can be lost that way.
        body = self.rfile.read(length)
        origin = f"http://{self.headers.get('Host', '')}"
        if not self._from_this_computer() or self.headers.get("Origin") != origin:
            self._send_json(403, {"error": _ONLY_THIS_COMPUTER})
            return _REFUSED
        try:
            return json.loads(body)
        except (ValueError, RecursionError):
            self._send_json(400, {"error": "The request isn't JSON."})
            return _REFUSED

    def _send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _send_card_picture(self) -> None:
        query = parse_qs(urlsplit(self.path).query)
        printed: Tag | Face | Hand | Text | Body
        try:
            if "text" in query:
                printed = Text(tuple(query["text"]), DEFAULT_TEXT_CM)
            elif "tag_id" in query:
                printed = Tag(int(query["tag_id"][0]), DEFAULT_TAG_CM)
            elif "hand" in query:
                printed = Hand(query["hand"][0])
            elif "body" in query:
                printed = Body(query["body"][0], DEFAULT_BODY_CM)
            else:
                printed = Face(
                    *(query.get(key, [""])[0] for key in ("face", "emotion", "mask")),
                    DEFAULT_FACE_CM,
                )
        except ValueError:
            self.send_error(404)
            return
        self._send_body(card_pictures.png(printed), "image/png")

    def _send_body(self, body: bytes, content_type: str) -> None:
        """Answers with `body`, or with 304 and no body when the browser
        says it has kept the same one.
        """
        # From the body, not a file's date, which an upgrade or a
        # downgrade can leave the same or make older.
        etag = f'"{hashlib.sha256(body).hexdigest()}"'
        kept = self.headers.get("If-None-Match") == etag
        self.send_response(304 if kept else 200)
        self.send_header("ETag", etag)
        # The browser keeps the body but asks each time whether it has
        # changed, so an upgraded simulator's files replace the old ones
        # at once.
        self.send_header("Cache-Control", "no-cache")
        if not kept:
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not kept:
            self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        pass  # The terminal is for what students need to see.

    def _stream(self) -> None:
        server = self.server
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        programs_seen, _ = server.warning_log.read()
        warnings_sent = 0
        editing = {"allowed": self._from_this_computer(), **_EDITING}
        arena_sent = None
        model_changes_sent = None
        keep_changes_sent = None
        drive_changes_sent = None
        controller_changes_sent = None
        audio_changes_sent = None
        try:
            self.wfile.write(f"retry: {_RETRY_MS}\n\n".encode())
            while not server.closed.is_set():
                if server.simulation.arena is not arena_sent:
                    # Read first: a newer arena than this is sent again.
                    arena_sent = server.simulation.arena
                    path = server.arena_path
                    self._send(
                        "arena",
                        {
                            **arena_message(server.simulation),
                            "file": {
                                "name": None if path is None else path.name,
                                "value": server.arena_value,
                            },
                            "editing": editing,
                        },
                    )
                if server.model_changes != model_changes_sent:
                    # Read first: a newer change than this is sent again.
                    model_changes_sent = server.model_changes
                    self._send("model", {"model": server.simulation.model})
                if server.keep_position_changes != keep_changes_sent:
                    # Read first: a newer change than this is sent again.
                    keep_changes_sent = server.keep_position_changes
                    self._send("keep-position", {"keep": server.keep_position.is_set()})
                if server.simulation.drive_mode_changes != drive_changes_sent:
                    # Read first: a newer change than this is sent again.
                    drive_changes_sent = server.simulation.drive_mode_changes
                    self._send("drive-mode", {"on": server.simulation.drive_mode})
                if server.controller.changes != controller_changes_sent:
                    controller_changes_sent, message = server.controller.message()
                    self._send("controller", message)
                if server.audio.changes != audio_changes_sent:
                    audio_changes_sent, message = server.audio.message()
                    self._send("audio", message)
                programs, messages = server.warning_log.read()
                if programs != programs_seen:
                    self._send("program", {})
                    programs_seen, warnings_sent = programs, 0
                for message, from_program in messages[warnings_sent:]:
                    self._send(
                        "warning", {"message": message, "from_program": from_program}
                    )
                warnings_sent = len(messages)
                self._send("state", state_message(server.simulation.snapshot()))
                server.closed.wait(SEND_INTERVAL_S)
        except OSError:
            pass  # The page has closed, or took nothing for `_WRITE_TIMEOUT_S`.

    def _stream_block_program(self) -> None:
        server = self.server
        runner = server.block_runner
        runner.page_opened()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(f"retry: {_RETRY_MS}\n\n".encode())
            changes_sent = None
            values_sent = None
            block_sent = None
            quiet_s = 0.0
            values_s = _VALUES_INTERVAL_S
            while not server.closed.is_set():
                values = values_sent
                if values_s >= _VALUES_INTERVAL_S:
                    distance_cm = server.simulation.snapshot().distance_cm
                    values = {
                        # In whole millimetres, as the robot reads.
                        "distance_cm": distance_cm and round(distance_cm, 1),
                        "variables": runner.values(),
                    }
                    values_s = 0.0
                if runner.changes != changes_sent:
                    changes_sent, message = runner.message()
                    self._send("program", message)
                    quiet_s = 0.0
                elif values != values_sent:
                    self._send("values", values)
                    values_sent = values
                    quiet_s = 0.0
                elif quiet_s >= _STILL_THERE_S:
                    self.wfile.write(b":\n\n")
                    quiet_s = 0.0
                if (block := runner.block()) != block_sent:
                    self._send("block", {"id": block})
                    block_sent = block
                server.closed.wait(SEND_INTERVAL_S)
                quiet_s += SEND_INTERVAL_S
                values_s += SEND_INTERVAL_S
        except OSError:
            pass  # As in `_stream`.
        finally:
            runner.page_closed()

    def _send(self, event: str, data: dict) -> None:
        self.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
