"""The view server: serves the view's files, and streams the
simulation's state to the page as server-sent events (ADR-0008).

`ViewServer` only reads the simulation, through `Simulation.snapshot`
and `Simulation.arena`. Each page holds one `/state` stream, which
sends, in this order:

- `arena`, once: the arena and the robot's shape, as `arena_message`
  returns them.
- `warning`: every warning `WarningLog` keeps, then each new one, with
  whether a program drew it.
- `program`, each time `WarningLog.program_started` is called: the
  page forgets the warnings it has, and those still kept follow again.
- `state`: a `Snapshot`, as `state_message` returns it, every
  `SEND_INTERVAL_S`.

A browser reconnects a stream that ends, such as when the simulator
restarts, and gets the arena, warnings and state again.

`/camera.jpg` is the picture the robot's camera takes now, as
`readCameraData` would answer with it (ADR-0015).
"""

import json
import logging
import socketserver
import sys
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from importlib.resources.abc import Traversable
from urllib.parse import urlsplit

from ugot_simulator import camera, mecanum
from ugot_simulator.arena import CARD_THICKNESS_CM
from ugot_simulator.simulation import Simulation, Snapshot

# The port the view is served on, unless the caller gives another.
PORT = 8050

# How often a page is sent the state, in seconds. The page draws the
# motion between states smoothly, so this needn't match its frame rate.
SEND_INTERVAL_S = 0.05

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
}


class WarningLog(logging.Handler):
    """Keeps the message of every warning logged, for pages that connect
    later. A warning whose record has a true `from_program`, as
    `FakeRobot` logs a skipped call's, is kept until `program_started`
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
    """Returns the arena and the robot's shape, for the `arena` event. Each
    card also has its `size_cm` and `thickness_cm`, and its tag's cells,
    as `Card.tag_cells` gives them.
    """
    length_cm, width_cm = mecanum.OUTLINE_CM
    arena = asdict(simulation.arena)
    for card, sent in zip(simulation.arena.cards, arena["cards"], strict=True):
        sent.update(
            size_cm=card.size_cm(),
            thickness_cm=CARD_THICKNESS_CM,
            cells=card.tag_cells(),
        )
    return {
        "arena": arena,
        "robot": {
            "model": "mecanum",
            "length_cm": length_cm,
            "width_cm": width_cm,
            "height_cm": mecanum.HEIGHT_CM,
            "wheel_diameter_cm": mecanum.WHEEL_DIAMETER_CM,
            "wheel_width_cm": mecanum.WHEEL_WIDTH_CM,
            "track_cm": mecanum.TRACK_CM,
            "wheelbase_cm": mecanum.WHEELBASE_CM,
            "distance_sensor": asdict(mecanum.DISTANCE_SENSOR),
            "camera": asdict(mecanum.CAMERA),
        },
    }


def state_message(snapshot: Snapshot) -> dict:
    """Returns `snapshot`, for the `state` event. Its wheels are a list in
    the order of `Wheels`.
    """
    return asdict(snapshot)


class ViewServer(ThreadingHTTPServer):
    """Serves the view, and the `/state` stream, on a thread of its own."""

    daemon_threads = True
    # On Windows, reusing the address would let a second simulator
    # listen on the port too, rather than failing. Elsewhere it lets a
    # restarted simulator listen at once, while the last one's closed
    # connections linger.
    allow_reuse_address = sys.platform != "win32"

    def __init__(
        self, host: str, port: int, simulation: Simulation, warning_log: WarningLog
    ) -> None:
        """Raises `OSError` when the port can't be opened, such as when
        another program already listens on it.
        """
        super().__init__((host, port), _Handler)
        self.simulation = simulation
        self.warning_log = warning_log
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

    def close(self) -> None:
        """Stops serving, and ends the streams."""
        self.closed.set()
        if self._thread is not None:
            self.shutdown()
            self._thread.join()
        self.server_close()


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


class _Handler(BaseHTTPRequestHandler):
    server: ViewServer

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/state":
            self._stream()
            return
        if path == "/camera.jpg":
            simulation = self.server.simulation
            self._send_body(
                camera.picture(
                    simulation.arena, simulation.snapshot().pose, mecanum.CAMERA
                ),
                "image/jpeg",
            )
            return
        file = self.server.files.get("/index.html" if path == "/" else path)
        if file is None:
            self.send_error(404)
            return
        suffix = file.name[file.name.rindex(".") :]
        self._send_body(file.read_bytes(), _CONTENT_TYPES[suffix])

    def _send_body(self, body: bytes, content_type: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        # An upgraded simulator's files replace the old ones at once, and
        # each picture is new.
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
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
        try:
            self.wfile.write(f"retry: {_RETRY_MS}\n\n".encode())
            self._send("arena", arena_message(server.simulation))
            while not server.closed.is_set():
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
            pass  # The page has closed.

    def _send(self, event: str, data: dict) -> None:
        self.wfile.write(f"event: {event}\ndata: {json.dumps(data)}\n\n".encode())
