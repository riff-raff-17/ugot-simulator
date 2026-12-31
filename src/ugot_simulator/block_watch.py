"""Runs a block program, and prints which line it's at and what its
variables hold as it goes (ADR-0050): `python -m ugot_simulator.block_watch`, as `BlockRunner`
starts it, with `{"python": "...", "variables": {...}}` on its input,
each variable's name in the program by its student's name for it.

The program runs as it's shown, unchanged: a thread beside it looks at
where it is and at its variables.
"""

import json
import sys
import threading
from typing import Any

# How often the program is looked at, in seconds.
_LOOK_S = 0.05

# What a line about the program starts with, which no message the SDK
# prints does. After it comes `{"line": 7, "variables": {"laps": "2"}}`:
# the line of its Python it's at, from 1, or `null`, and its variables'
# values.
LOOK = "\x1elook "

# The program's file name, which tells its frames from the SDK's.
_FILE = "<blocks>"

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
    """Prints where the main thread is in `program`, and the values of
    `names`, by the student's names for them, in its variables, each time
    either has changed.
    """

    def __init__(self, program: dict[str, Any], names: dict[str, str]) -> None:
        self._program = program
        self._names = names
        self._printed: dict[str, Any] | None = None
        self._ended = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)
        self._thread.start()

    def end(self) -> None:
        """Prints the last values, at no line, and stops."""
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
        look = {"line": self._line(), "variables": values}
        if look != self._printed:
            self._printed = look
            # In one write, so nothing the program prints lands inside it.
            sys.stdout.write(f"{LOOK}{json.dumps(look)}\n")

    def _line(self) -> int | None:
        """Returns the line the program is at: in the function it's in,
        and while it waits for the SDK, the line that called it.
        """
        if self._ended.is_set():
            return None
        frame = sys._current_frames().get(threading.main_thread().ident)
        while frame is not None and frame.f_code.co_filename != _FILE:
            frame = frame.f_back
        return None if frame is None else frame.f_lineno


def main() -> None:
    given = json.load(sys.stdin)
    program: dict[str, Any] = {"__name__": "__main__"}
    code = compile(given["python"], _FILE, "exec")
    watcher = _Watcher(program, given["variables"])
    try:
        exec(code, program)  # noqa: S102  # `python_for`'s, from blocks alone.
    finally:
        watcher.end()


if __name__ == "__main__":
    main()
