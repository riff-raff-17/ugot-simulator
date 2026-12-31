"""Runs a block program, and prints what its variables hold as it goes
(ADR-0050): `python -m ugot_simulator.block_watch`, as `BlockRunner`
starts it, with `{"python": "...", "variables": {...}}` on its input,
each variable's name in the program by its student's name for it.

The program runs as it's shown, unchanged: a thread beside it looks at
its variables.
"""

import json
import sys
import threading
from typing import Any

# How often the variables are looked at, in seconds.
_LOOK_S = 0.1

# What a line of values starts with, which no message the SDK prints does.
VALUES = "\x1evalues "

# Whole numbers from here on are shown as 1e+15 is: Python can take
# longer to write one out than to work it out.
_LARGE = 10**15


def shown(value: Any) -> str:
    """Returns a variable's value as a student reads it, without the last
    few digits, where 0.1 + 0.2 isn't quite 0.3.
    """
    try:
        if isinstance(value, int) and abs(value) < _LARGE:
            return str(value)
        return f"{value:.10g}"
    except (OverflowError, TypeError, ValueError):
        return "too large to show"


class _Watcher:
    """Prints the values of `names`, by the student's names for them, in
    `program`'s variables, each time they've changed.
    """

    def __init__(self, program: dict[str, Any], names: dict[str, str]) -> None:
        self._program = program
        self._names = names
        self._printed: dict[str, str] | None = None
        self._ended = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)
        self._thread.start()

    def end(self) -> None:
        """Prints the last values, and stops."""
        self._ended.set()
        self._thread.join()
        self._look()

    def _watch(self) -> None:
        while not self._ended.wait(_LOOK_S):
            self._look()

    def _look(self) -> None:
        values = {
            said: shown(self._program[name])
            for said, name in self._names.items()
            if name in self._program
        }
        if values and values != self._printed:
            self._printed = values
            # In one write, so nothing the program prints lands inside it.
            sys.stdout.write(f"{VALUES}{json.dumps(values)}\n")


def main() -> None:
    given = json.load(sys.stdin)
    program: dict[str, Any] = {"__name__": "__main__"}
    code = compile(given["python"], "<blocks>", "exec")
    watcher = _Watcher(program, given["variables"])
    try:
        exec(code, program)  # noqa: S102  # `python_for`'s, from blocks alone.
    finally:
        watcher.end()


if __name__ == "__main__":
    main()
