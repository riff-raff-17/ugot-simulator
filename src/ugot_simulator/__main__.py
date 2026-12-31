"""The `ugot-sim` command, also run as `python -m ugot_simulator`."""

import argparse
import logging
import os
import socket
import struct
import sys
import threading
from importlib.metadata import metadata, version
from pathlib import Path

# gRPC's own log, read when gRPC loads, repeats errors this command
# reports in students' terms.
os.environ.setdefault("GRPC_VERBOSITY", "NONE")

from ugot_simulator import fake_robot, mecanum, view_server
from ugot_simulator.arena_file import (
    ArenaFileError,
    default_arena,
    default_arena_json,
    load_arena,
)
from ugot_simulator.audio import Audio
from ugot_simulator.clock import time_sleep_clock
from ugot_simulator.controller import Controller
from ugot_simulator.registered_faces import RegisteredFaces

log = logging.getLogger("ugot_simulator")

# How long `_require_no_listener` waits to connect, in seconds. A
# program listening on this computer accepts at once; the limit is for
# a port with no listener, which Windows can take seconds to refuse.
_CONNECT_TIMEOUT_S = 0.25


def _require_no_listener(host: str, port: int) -> None:
    """Raises `OSError` when a program already accepts connections on
    `port` at `host`, or at 127.0.0.1 when `host` is `0.0.0.0`.

    Opening the port doesn't find every such program: macOS and Windows
    let a server at one address open a port that a program listening on
    every address holds, and connections to that address then reach the
    server alone. Connecting finds it on each platform, for a port gRPC
    opens too. Opening the port without `SO_REUSEADDR` would find it on
    macOS, but would also refuse a port whose last simulator's closed
    connections linger, which `ViewServer.allow_reuse_address` is for.

    A connection that reaches itself isn't a program accepting one. The
    system picks the connection's own port from a range that holds
    `fake_robot.PORT`; if it picks the port being connected to, and
    nothing listens there, the socket connects to itself.
    """
    address = _reached_at(host)
    try:
        connection = socket.create_connection((address, port), _CONNECT_TIMEOUT_S)
    except OSError:
        return
    with connection:
        to_itself = connection.getsockname() == connection.getpeername()
        if to_itself:
            # Closed with a reset, which frees the port at once: closed
            # the usual way, the system holds the port for a while yet,
            # and the simulator couldn't open it.
            linger = struct.pack("hh" if sys.platform == "win32" else "ii", 1, 0)
            connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
    if not to_itself:
        raise OSError(f"a program already listens on {address}:{port}")


def _reached_at(host: str) -> str:
    """Returns the address a program or browser on this computer reaches
    a server listening at `host` by: `host`, or this computer's own for
    every address, which has none to connect to.
    """
    return "127.0.0.1" if host == "0.0.0.0" else host


def _as_on_disk(path: Path) -> Path:
    """Returns `path` with its file's name as its folder lists it. On a
    file system that ignores case, as macOS's and Windows' do,
    `--arena Maze.json` opens `maze.json`, which the view lists, and
    `ViewServer` knows the file in use by that name.
    """
    try:
        for entry in path.parent.iterdir():
            if (
                entry.name != path.name
                and entry.name.casefold() == path.name.casefold()
                and entry.samefile(path)
            ):
                return entry
    except OSError:
        pass
    return path


def _source() -> str:
    """Returns the address of the project's source, pyproject.toml's
    `Source`.
    """
    urls = metadata("ugot-simulator").get_all("Project-URL")
    return dict(url.split(", ", 1) for url in urls)["Source"]


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="ugot-sim",
        description="A simulated UGOT robot for programs that use the ugot SDK.",
        epilog=f"How to write an arena file: {_source()}/blob/main/docs/arenas.md",
        # Keeps the address whole, where wrapping would break it at a hyphen.
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('ugot-simulator')}"
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        metavar="ADDRESS",
        help="the address to listen on (default: %(default)s, this computer "
        "only); 0.0.0.0 lets other computers connect",
    )
    parser.add_argument(
        "--watch-from-network",
        action="store_true",
        help="let other computers watch in their browsers, without running "
        "programs or changing the arena",
    )
    parser.add_argument(
        "--arena",
        type=Path,
        metavar="FILE",
        help="an arena file to use, instead of the arena the simulator comes "
        "with (how to write one: below)",
    )
    args = parser.parse_args()

    logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.INFO)
    # Before anything logs, so the view shows every warning.
    warning_log = view_server.WarningLog()
    log.addHandler(warning_log)
    if warning := fake_robot.ugot_version_warning():
        log.warning(warning)

    try:
        arena_path = None if args.arena is None else _as_on_disk(args.arena.absolute())
        if args.arena:
            arena, arena_value = load_arena(args.arena)
        else:
            arena = default_arena()
            arena_value = default_arena_json()
        simulation = mecanum.simulation(arena, time_sleep_clock())
    except ArenaFileError as error:
        sys.exit(f"Can't start the simulator: {error}")
    except ValueError as error:
        # `Simulation` refuses an arena file whose start is blocked
        # (`START_BLOCKED`).
        sys.exit(f"Can't start the simulator: {args.arena}: {error}")
    # The view's Keep position box (ADR-0021).
    keep_position = threading.Event()
    # Shared by the fake robot and the picture port, until the simulator
    # stops (ADR-0029).
    faces = RegisteredFaces()
    # The screen and lights, which the fake robot changes and the view
    # shows (ADR-0035).
    controller = Controller()
    # What the robot plays, which the fake robot changes and the view
    # shows (ADR-0037).
    audio = Audio()
    try:
        _require_no_listener(args.host, fake_robot.PORT)
        server = fake_robot.serve(
            args.host,
            simulation,
            keep_position,
            warning_log.program_started,
            faces=faces,
            controller=controller,
            audio=audio,
        )
    except OSError:
        sys.exit(
            f"Can't start the simulator: port {fake_robot.PORT} on {args.host} "
            "is in use or not available. Is another simulator already running? "
            "If not, restart your computer and try again."
        )
    # Only the view is opened to the network: the fake robot and the
    # picture port stay at `--host`, or anyone on the network could run
    # programs. ADR-0026.
    view_host = "0.0.0.0" if args.watch_from_network else args.host
    arena_folder = Path.cwd() if arena_path is None else arena_path.parent
    try:
        _require_no_listener(view_host, view_server.PORT)
        view = view_server.ViewServer(
            view_host,
            view_server.PORT,
            simulation,
            warning_log,
            arena_value,
            arena_path,
            arena_folder,
            keep_position,
            controller,
            audio,
            _reached_at(args.host),
        )
    except OSError:
        server.stop(grace=None)
        sys.exit(
            f"Can't start the simulator: port {view_server.PORT} on {view_host} "
            "is in use or not available. Close the program using it, and try "
            "again."
        )
    # Unlike the ports above, a program that doesn't call
    # `face_recognition_add_name` runs without this one. Nor is it
    # checked with `_require_no_listener`, which would refuse it beside
    # AirPlay Receiver, where `serve_pictures` can still open it.
    picture_servers = fake_robot.serve_pictures(args.host, faces)
    simulation.start()
    view.start()
    watching = (
        "Other computers on your network can watch it at this computer's "
        f"address, port {view_server.PORT}.\n"
        if args.watch_from_network
        else ""
    )
    address = _reached_at(args.host)
    # The address ends its line, so a terminal that makes it a link
    # doesn't take in what follows.
    print(
        "The simulator is running. Watch it in your browser: "
        f"http://{address}:{view_server.PORT}\n"
        f"{watching}"
        f"In your program, use got.initialize('{address}'). "
        "Press Ctrl+C to stop it.",
        flush=True,
    )
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        print("Stopping the simulator.")
    finally:
        server.stop(grace=None)
        view.close()
        for pictures in picture_servers:
            pictures.close()
        simulation.close()


if __name__ == "__main__":
    main()
