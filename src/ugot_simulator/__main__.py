"""The `ugot-sim` command, also run as `python -m ugot_simulator`."""

import argparse
import logging
import os
import sys
from importlib.metadata import version

# gRPC's own log, read when gRPC loads, repeats errors this command
# reports in students' terms.
os.environ.setdefault("GRPC_VERBOSITY", "NONE")

from ugot_simulator import fake_robot, mecanum
from ugot_simulator.arena import default_arena
from ugot_simulator.simulation import Simulation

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
    args = parser.parse_args()

    logging.basicConfig(format="%(levelname)s: %(message)s", level=logging.INFO)
    if warning := fake_robot.ugot_version_warning():
        log.warning(warning)

    simulation = Simulation(default_arena(), mecanum.OUTLINE_CM)
    try:
        server = fake_robot.serve(args.host, simulation)
    except OSError:
        sys.exit(
            f"Can't start the simulator: port {fake_robot.PORT} on {args.host} "
            "is in use or not available. Is another simulator already running?"
        )
    simulation.start()
    print(
        "The simulator is running. In your program, use "
        "got.initialize('127.0.0.1'). Press Ctrl+C to stop it.",
        flush=True,
    )
    try:
        server.wait_for_termination()
    except KeyboardInterrupt:
        print("Stopping the simulator.")
    finally:
        server.stop(grace=None)
        simulation.close()


if __name__ == "__main__":
    main()
