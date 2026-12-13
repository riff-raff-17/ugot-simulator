"""The `ugot-sim` command, also run as `python -m ugot_simulator`."""

import argparse
import logging
import os
import sys
from importlib.metadata import version

# gRPC's own log, read when gRPC loads, repeats errors this command
# reports in students' terms.
os.environ.setdefault("GRPC_VERBOSITY", "NONE")

from ugot_simulator import fake_robot, mecanum, view_server
from ugot_simulator.arena import default_arena

log = logging.getLogger("ugot_simulator")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="ugot-sim",
        description="A simulated UGOT robot for programs that use the ugot SDK.",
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
        "--keep-position",
        action="store_true",
        help="leave the robot where it is when a program starts, rather than "
        "putting it back at the start",
    )
    args = parser.parse_args()

    logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.INFO)
    # Before anything logs, so the view shows every warning.
    warning_log = view_server.WarningLog()
    log.addHandler(warning_log)
    if warning := fake_robot.ugot_version_warning():
        log.warning(warning)

    simulation = mecanum.simulation(default_arena())
    try:
        server = fake_robot.serve(args.host, simulation, args.keep_position)
    except OSError:
        sys.exit(
            f"Can't start the simulator: port {fake_robot.PORT} on {args.host} "
            "is in use or not available. Is another simulator already running?"
        )
    try:
        view = view_server.ViewServer(
            args.host, view_server.PORT, simulation, warning_log
        )
    except OSError:
        server.stop(grace=None)
        sys.exit(
            f"Can't start the simulator: port {view_server.PORT} on {args.host}, "
            "for its view, is in use or not available. Close the program "
            "using it, and try again."
        )
    simulation.start()
    view.start()
    # The address ends its line, so a terminal that makes it a link
    # doesn't take in what follows.
    print(
        "The simulator is running. Watch it in your browser: "
        f"http://127.0.0.1:{view_server.PORT}\n"
        "In your program, use got.initialize('127.0.0.1'). "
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
        simulation.close()


if __name__ == "__main__":
    main()
