"""The `ugot-sim` command, also run as `python -m ugot_simulator`."""

import argparse
from importlib.metadata import version


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="ugot-sim",
        description="A simulated UGOT robot for programs that use the ugot SDK.",
    )
    parser.add_argument(
        "--version", action="version", version=f"%(prog)s {version('ugot-simulator')}"
    )
    parser.parse_args()
    print("Nothing to run yet: the simulator is still being built.")


if __name__ == "__main__":
    main()
