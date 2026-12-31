"""Block programs: made into Python, and run (ADR-0050).

A script, as the blocks page sends it, is a list of blocks, in the order
they run, each `{"type": "drive_for", "fields": {...}, "values": {...}}`.
`fields` are chosen in the block itself, and `values` go in its gaps:
each is a number, or a block of `EXPRESSIONS`, in the same form. The
blocks inside it are scripts too, as `"body"`, and as `"else"` for
`if_else`. A function is `{"name": "dance", "body": [...]}`. `python_for`
makes the Python, from values it has checked alone, so nothing a page
sends is run as code. A block in a script can have an `"id"`, the page's
own, to be told by when it's running.
"""

import builtins
import json
import keyword
import re
import subprocess
import sys
import threading
import unicodedata
from collections import deque
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import Any, NamedTuple

from ugot_simulator import block_watch, mecanum

# How many blocks may be inside each other. Python refuses more than 20
# loops.
MOST_NESTED = 10

# How many sums and comparisons may be inside each other.
MOST_NESTED_VALUES = 20

# The longest name a variable or function can have, in characters.
LONGEST_NAME = 40

# How long a program runs on once the last page showing it has gone, in
# seconds: long enough to reload the page.
PAGE_GONE_S = 3.0

# How long an empty `forever` or `repeat until` sleeps each time round,
# and `wait until` between checks, in seconds, rather than keeping a
# processor busy.
_IDLE_S = 0.1
_CHECK_S = 0.05

# How long to wait for a killed program to end, in seconds.
_END_TIMEOUT_S = 5.0

# How many lines of a program's output are kept, to say what went wrong.
_LINES_KEPT = 50


class BlockError(ValueError):
    """A script `python_for` refuses. Its message is in a student's terms."""


class _Number(NamedTuple):
    least: float
    most: float
    # Whether it must be a whole number, as the SDK's calls take.
    whole: bool = True

    def read(self, value: Any) -> int | float:
        # `bool` is an `int`. NaN, which `json.loads` takes, fails the range.
        if isinstance(value, bool) or not isinstance(value, int | float):
            raise BlockError("A block needs a number.")
        if not self.least <= value <= self.most:
            raise BlockError(
                f"A block has {value:g}, but takes {self.least:g} to {self.most:g}."
            )
        if value == int(value):
            return int(value)
        if self.whole:
            raise BlockError(f"A block has {value:g}, but takes whole numbers.")
        return value


class _Choice(NamedTuple):
    # What the page sends for each choice, with what it is in Python: for
    # the SDK's calls, their number and the words for the comment.
    choices: dict[str, Any]

    def read(self, value: Any) -> Any:
        if not isinstance(value, str) or value not in self.choices:
            raise BlockError("A block has a choice the simulator doesn't know.")
        return self.choices[value]


class _Name(NamedTuple):
    """The name of a variable, or of a function."""

    kind: str


class _Code(NamedTuple):
    """Python for a value, and how tightly it binds: one of the numbers
    below, which are in Python's order.
    """

    text: str
    binds: int

    def __str__(self) -> str:
        return self.text

    def inside(self, binds: int) -> str:
        """Returns it for beside something that binds as `binds`, in
        brackets if it needs them.
        """
        return self.text if self.binds >= binds else f"({self.text})"


_OR, _AND, _NOT, _COMPARE, _ADD, _MULTIPLY, _MINUS, _POWER, _WHOLE = range(9)

# What goes in a gap that takes a comparison, not a number.
_TRUTH = "truth"


_NONE: Mapping[str, Any] = MappingProxyType({})


class _Block(NamedTuple):
    # Returns its Python, or for a block with others inside it the line
    # before them, from what each of `fields` and `values` read.
    python: Callable[[dict[str, Any]], str]
    fields: Mapping[str, _Number | _Choice | _Name] = _NONE
    values: Mapping[str, _Number | str] = _NONE
    # The parts with blocks inside them.
    bodies: tuple[str, ...] = ()
    # Whether it goes round, so `break_loop` can be inside it.
    loops: bool = False
    # What fills an empty part.
    empty: str = "pass"
    # Whether it gives its variable a value.
    assigns: bool = False


class _Expression(NamedTuple):
    python: Callable[[dict[str, Any]], _Code]
    fields: Mapping[str, _Number | _Choice | _Name] = _NONE
    values: Mapping[str, _Number | str] = _NONE
    # Whether it's a `_TRUTH`, rather than a number.
    truth: bool = False


# The ranges the SDK's documentation gives for its calls.
_CM_S = _Number(5, mecanum.FASTEST_CM_S)
_DEG_S = _Number(5, mecanum.FASTEST_TURN_DEG_S)
_AMOUNT = _Number(1, 360)
_ANGLE = _Number(-180, 180)
_SECONDS = _Number(0, 3600, whole=False)

# For sums, and for counting: any number a student is likely to type.
_ANY = _Number(-1e9, 1e9, whole=False)
_COUNT = _Number(-1_000_000, 1_000_000)

_DIRECTION = _Choice({"forward": (0, "Forward"), "backward": (1, "Backward")})
_TURN = _Choice({"left": (2, "Left"), "right": (3, "Right")})
_CM_UNIT = _Choice({"s": (0, " s"), "cm": (1, " cm")})
_DEG_UNIT = _Choice({"s": (0, " s"), "deg": (2, "°")})

_SENSOR = _Choice({str(mecanum.DISTANCE_SENSOR_ID): mecanum.DISTANCE_SENSOR_ID})
_VARIABLE = _Name("variable")
_FUNCTION = _Name("function")

# Each with its sign in Python, how it binds, and how what's on its left
# and right must.
_SUMS = _Choice(
    {
        "add": ("+", _ADD, _ADD, _MULTIPLY),
        "subtract": ("-", _ADD, _ADD, _MULTIPLY),
        "multiply": ("*", _MULTIPLY, _MULTIPLY, _MINUS),
        "divide": ("/", _MULTIPLY, _MULTIPLY, _MINUS),
        "remainder": ("%", _MULTIPLY, _MULTIPLY, _MINUS),
        "power": ("**", _POWER, _WHOLE, _MINUS),
    }
)
_COMPARISONS = _Choice(
    {
        "more": ">",
        "at_least": ">=",
        "less": "<",
        "at_most": "<=",
        "same": "==",
        "different": "!=",
    }
)
_BOTH_OR_EITHER = _Choice({"and": ("and", _AND), "or": ("or", _OR)})
_WORKINGS = _Choice(
    {name: name for name in ("abs", "round", "floor", "ceiling", "sq", "sqrt")}
)
_MOST_OR_LEAST = _Choice({"max": "max", "min": "min"})


def _drive(f: dict[str, Any]) -> str:
    direction, word = f["direction"]
    speed = f["speed"]
    return f"got.mecanum_move_speed({direction}, {speed})  # {word}, {speed} cm/s."


def _drive_for(f: dict[str, Any]) -> str:
    direction, word = f["direction"]
    unit, unit_word = f["unit"]
    speed, amount = f["speed"], f["amount"]
    return (
        f"got.mecanum_move_speed_times({direction}, {speed}, {amount}, {unit})"
        f"  # {word}, {speed} cm/s, for {amount}{unit_word}."
    )


def _turn(f: dict[str, Any]) -> str:
    turn, word = f["turn"]
    speed = f["speed"]
    return f"got.mecanum_turn_speed({turn}, {speed})  # {word}, {speed}°/s."


def _turn_for(f: dict[str, Any]) -> str:
    turn, word = f["turn"]
    unit, unit_word = f["unit"]
    speed, amount = f["speed"], f["amount"]
    return (
        f"got.mecanum_turn_speed_times({turn}, {speed}, {amount}, {unit})"
        f"  # {word}, {speed}°/s, for {amount}{unit_word}."
    )


def _shift(f: dict[str, Any]) -> str:
    angle, speed = f["angle"], f["speed"]
    return (
        f"got.mecanum_translate_speed({angle}, {speed})"
        f"  # Towards {angle}°, {speed} cm/s."
    )


def _shift_for(f: dict[str, Any]) -> str:
    angle, speed, amount = f["angle"], f["speed"], f["amount"]
    unit, unit_word = f["unit"]
    return (
        f"got.mecanum_translate_speed_times({angle}, {speed}, {amount}, {unit})"
        f"  # Towards {angle}°, {speed} cm/s, for {amount}{unit_word}."
    )


def _count(f: dict[str, Any]) -> str:
    first, last, step = f["first"], f["last"], f["step"]
    if step == 0:
        raise BlockError("A counting loop's step can't be 0.")
    # `range` stops before its end, where the block includes it.
    past = 1 if step > 0 else -1
    try:
        end = str(int(last.text) + past)
    except ValueError:
        end = f"{last} {'+' if past > 0 else '-'} 1"
    by = "" if step == 1 else f", {step}"
    return f"for {f['name']} in range({first}, {end}{by}):"


def _wait(f: dict[str, Any]) -> str:
    seconds = f["seconds"]
    # A sum can come to less than 0, which `sleep` refuses.
    known = seconds.text.replace(".", "", 1).isdigit()
    return f"time.sleep({seconds if known else f'max(0, {seconds})'})"


def _not(code: _Code) -> _Code:
    return _Code(f"not {code.inside(_NOT)}", _NOT)


def _sum(f: dict[str, Any]) -> _Code:
    sign, binds, left, right = f["sum"]
    return _Code(f"{f['a'].inside(left)} {sign} {f['b'].inside(right)}", binds)


def _both_or_either(f: dict[str, Any]) -> _Code:
    word, binds = f["which"]
    return _Code(f"{f['a'].inside(binds)} {word} {f['b'].inside(binds)}", binds)


def _working(f: dict[str, Any]) -> _Code:
    a = f["a"]
    if f["working"] == "sq":
        return _Code(f"{a.inside(_WHOLE)} ** 2", _POWER)
    call = {"floor": "math.floor", "ceiling": "math.ceil", "sqrt": "math.sqrt"}
    return _Code(f"{call.get(f['working'], f['working'])}({a})", _WHOLE)


def _random(f: dict[str, Any]) -> _Code:
    a, b = f["a"].text, f["b"].text
    try:
        # `randint` refuses the larger first.
        a, b = sorted((a, b), key=int)
    except ValueError:
        pass
    return _Code(f"random.randint({a}, {b})", _WHOLE)


def _distance(f: dict[str, Any]) -> str:
    return f"got.read_distance_data({f['sensor']})"


# Every block a value can be, by the type blocks.js gives it.
EXPRESSIONS = {
    "sum": _Expression(_sum, {"sum": _SUMS}, {"a": _ANY, "b": _ANY}),
    "random": _Expression(_random, {}, {"a": _COUNT, "b": _COUNT}),
    "compare": _Expression(
        lambda f: _Code(f"{f['a']} {f['sign']} {f['b']}", _COMPARE),
        {"sign": _COMPARISONS},
        {"a": _ANY, "b": _ANY},
        truth=True,
    ),
    "both_or_either": _Expression(
        _both_or_either,
        {"which": _BOTH_OR_EITHER},
        {"a": _TRUTH, "b": _TRUTH},
        truth=True,
    ),
    "not": _Expression(lambda f: _not(f["a"]), {}, {"a": _TRUTH}, truth=True),
    "working": _Expression(_working, {"working": _WORKINGS}, {"a": _ANY}),
    "most_or_least": _Expression(
        lambda f: _Code(f"{f['which']}({f['a']}, {f['b']})", _WHOLE),
        {"which": _MOST_OR_LEAST},
        {"a": _ANY, "b": _ANY},
    ),
    "variable": _Expression(lambda f: _Code(f["name"], _WHOLE), {"name": _VARIABLE}),
    "distance": _Expression(lambda f: _Code(_distance(f), _WHOLE), {"sensor": _SENSOR}),
    "distance_is": _Expression(
        lambda f: _Code(f"{_distance(f)} {f['sign']} {f['cm']}", _COMPARE),
        {"sensor": _SENSOR, "sign": _COMPARISONS},
        {"cm": _ANY},
        truth=True,
    ),
}

# Every block a script can have, by the type blocks.js gives it.
BLOCKS = {
    "wait": _Block(_wait, {}, {"seconds": _SECONDS}),
    "repeat": _Block(
        lambda f: f"for _ in range({f['times']}):",
        {},
        {"times": _Number(0, 10_000)},
        bodies=("body",),
        loops=True,
    ),
    "forever": _Block(
        lambda f: "while True:",
        bodies=("body",),
        loops=True,
        empty=f"time.sleep({_IDLE_S})",
    ),
    "count": _Block(
        _count,
        {"name": _VARIABLE, "step": _COUNT},
        {"first": _COUNT, "last": _COUNT},
        bodies=("body",),
        loops=True,
        assigns=True,
    ),
    "if": _Block(lambda f: f"if {f['test']}:", {}, {"test": _TRUTH}, bodies=("body",)),
    "if_else": _Block(
        lambda f: f"if {f['test']}:", {}, {"test": _TRUTH}, bodies=("body", "else")
    ),
    "wait_until": _Block(
        lambda f: f"while {_not(f['test'])}:\n    time.sleep({_CHECK_S})",
        {},
        {"test": _TRUTH},
    ),
    "repeat_until": _Block(
        lambda f: f"while {_not(f['test'])}:",
        {},
        {"test": _TRUTH},
        bodies=("body",),
        loops=True,
        empty=f"time.sleep({_IDLE_S})",
    ),
    "break_loop": _Block(lambda f: "break"),
    "set": _Block(
        lambda f: f"{f['name']} = {f['value']}",
        {"name": _VARIABLE},
        {"value": _ANY},
        assigns=True,
    ),
    "change": _Block(
        lambda f: f"{f['name']} += {f['value']}",
        {"name": _VARIABLE},
        {"value": _ANY},
        assigns=True,
    ),
    "call": _Block(lambda f: f"{f['name']}()", {"name": _FUNCTION}),
    "drive": _Block(_drive, {"direction": _DIRECTION}, {"speed": _CM_S}),
    "drive_for": _Block(
        _drive_for,
        {"direction": _DIRECTION, "unit": _CM_UNIT},
        {"speed": _CM_S, "amount": _AMOUNT},
    ),
    "turn": _Block(_turn, {"turn": _TURN}, {"speed": _DEG_S}),
    "turn_for": _Block(
        _turn_for,
        {"turn": _TURN, "unit": _DEG_UNIT},
        {"speed": _DEG_S, "amount": _AMOUNT},
    ),
    "shift": _Block(_shift, {}, {"angle": _ANGLE, "speed": _CM_S}),
    "shift_for": _Block(
        _shift_for,
        {"unit": _CM_UNIT},
        {"angle": _ANGLE, "speed": _CM_S, "amount": _AMOUNT},
    ),
    "stop": _Block(lambda f: "got.mecanum_stop()"),
    "exit": _Block(lambda f: "sys.exit()"),
}

_MODULES = ("math", "random", "sys", "time")

# What a student's variable or function can't be called in the Python.
_TAKEN = {*keyword.kwlist, *dir(builtins), *_MODULES, "got", "ugot"}


def python_for(script: Any, address: str, functions: Any = ()) -> str:
    """Returns `program_for`'s Python."""
    return program_for(script, address, functions).python


class Program(NamedTuple):
    python: str
    # Each variable's name in the Python, by the student's name for it.
    variables: dict[str, str]
    # The `id` of the block that made each line of the Python, or `None`.
    blocks: tuple[str | None, ...] = ()


def program_for(script: Any, address: str, functions: Any = ()) -> Program:
    """Returns the program for `script`, with the `functions` it calls,
    which connects to the robot at `address`. Raises `BlockError` for
    anything but `BLOCKS` and `EXPRESSIONS`, each with its parts and no
    others.
    """
    return _Writer().program(script, address, functions)


class _Line(str):
    """A line of Python, with the `id` of the block that made it."""

    block: str | None = None

    @classmethod
    def by(cls, block: str | None, text: str) -> "_Line":
        line = cls(text)
        line.block = block
        return line


class _Writer:
    """Makes the Python for one program."""

    def __init__(self) -> None:
        # The names in the Python, by kind and the student's name.
        self._names: dict[tuple[str, str], str] = {}
        # The variables given a value in what's being written, in order.
        self._assigned: dict[str, None] = {}

    def program(self, script: Any, address: str, functions: Any) -> Program:
        if not isinstance(functions, list | tuple):
            raise BlockError("The simulator can't read these blocks.")
        defined: dict[str, list[str]] = {}
        for function in functions:
            if not isinstance(function, dict) or function.keys() != {"name", "body"}:
                raise BlockError("The simulator can't read these blocks.")
            name = self._name(_FUNCTION.kind, function["name"])
            if name in defined:
                raise BlockError(f"There are two “define {function['name']}” blocks.")
            self._assigned = {}
            body = self._script(function["body"], 1, False) or ["    pass"]
            if self._assigned:
                body.insert(0, f"    global {', '.join(self._assigned)}")
            defined[name] = ["", "", f"def {name}():", *body]
        main = self._script(script, 0, False)

        for (kind, said), name in self._names.items():
            if kind == _FUNCTION.kind and name not in defined:
                raise BlockError(f"There's no “define {said}” block.")
        variables = {
            said: name
            for (kind, said), name in self._names.items()
            if kind == _VARIABLE.kind
        }
        start = [
            "got = ugot.UGOT()",
            f"got.initialize({address!r})",
            *(f"{name} = 0" for name in variables.values()),
        ]
        inside = [line for lines in defined.values() for line in lines]
        if main:
            main = ["", "", *main] if defined else ["", *main]
        used = "\n".join([*inside, *main])
        modules = [
            f"import {module}"
            for module in _MODULES
            if re.search(rf"\b{module}\.", used)
        ]
        if modules:
            modules.append("")
        lines = [*modules, "from ugot import ugot", "", *start, *inside, *main]
        blocks = tuple(getattr(line, "block", None) for line in lines)
        return Program("\n".join(lines) + "\n", variables, blocks)

    def _script(self, script: Any, nested: int, in_loop: bool) -> list[str]:
        """Returns the lines for `script`, indented `nested` times."""
        if not isinstance(script, list):
            raise BlockError("The simulator can't read these blocks.")
        if nested > MOST_NESTED:
            raise BlockError(
                f"Blocks can be at most {MOST_NESTED} deep inside each other."
            )
        indent = "    " * nested
        lines = []
        for block in script:
            kind = block.get("type") if isinstance(block, dict) else None
            if not isinstance(kind, str) or kind not in BLOCKS:
                raise BlockError("There's a block the simulator doesn't know.")
            if kind == "break_loop" and not in_loop:
                raise BlockError("“break loop” only works inside a loop.")
            known = BLOCKS[kind]
            read = self._parts(block, known, 0)
            if known.assigns:
                self._assigned[read["name"]] = None
            by = block.get("id")
            if not (by is None or isinstance(by, str)):
                raise BlockError("The simulator can't read these blocks.")
            lines += [
                _Line.by(by, indent + line) for line in known.python(read).split("\n")
            ]
            for part in known.bodies:
                if part == "else":
                    lines.append(_Line.by(by, f"{indent}else:"))
                inside = self._script(
                    block.get(part, []), nested + 1, in_loop or known.loops
                )
                lines += inside or [_Line.by(by, f"{indent}    {known.empty}")]
        return lines

    def _parts(
        self, block: dict, known: _Block | _Expression, nested: int
    ) -> dict[str, Any]:
        """Returns what each of the block's fields and values read."""
        fields, values = block.get("fields", {}), block.get("values", {})
        if (
            not isinstance(fields, dict)
            or not isinstance(values, dict)
            or fields.keys() != known.fields.keys()
            or not values.keys() <= known.values.keys()
        ):
            raise BlockError("The simulator can't read these blocks.")
        read = {}
        for name, field in known.fields.items():
            if isinstance(field, _Name):
                read[name] = self._name(field.kind, fields[name])
            else:
                read[name] = field.read(fields[name])
        for name, takes in known.values.items():
            if name not in values:
                raise BlockError("A block has an empty gap. Put a block in it.")
            read[name] = self._value(values[name], takes, nested + 1)
        return read

    def _value(self, value: Any, takes: _Number | str, nested: int) -> _Code:
        if nested > MOST_NESTED_VALUES:
            raise BlockError(
                f"Sums can be at most {MOST_NESTED_VALUES} deep inside each other."
            )
        if not isinstance(value, dict):
            if not isinstance(takes, _Number):
                raise BlockError("The simulator can't read these blocks.")
            number = takes.read(value)
            return _Code(repr(number), _MINUS if number < 0 else _WHOLE)
        kind = value.get("type")
        if not isinstance(kind, str) or kind not in EXPRESSIONS:
            raise BlockError("There's a block the simulator doesn't know.")
        known = EXPRESSIONS[kind]
        if known.truth != (takes == _TRUTH):
            raise BlockError("The simulator can't read these blocks.")
        code = known.python(self._parts(value, known, nested))
        if isinstance(takes, _Number) and takes.whole:
            return _Code(f"round({code})", _WHOLE)
        return code

    def _name(self, kind: str, said: Any) -> str:
        """Returns the Python name for the variable or function a student
        called `said`: always a name, whatever they typed, and never one
        the program uses for something else.
        """
        if not isinstance(said, str) or not 0 < len(said) <= LONGEST_NAME:
            raise BlockError(
                f"A {kind}'s name must have 1 to {LONGEST_NAME} characters."
            )
        if (kind, said) in self._names:
            return self._names[kind, said]
        # As Python reads names, so two that it takes as one get numbers.
        name = re.sub(r"\W+", "_", unicodedata.normalize("NFKC", said)).strip("_")
        if name[:1].isdigit():
            name = f"{kind}_{name}"
        if not name.isidentifier():
            name = kind
        name = unicodedata.normalize("NFKC", name)
        taken = _TAKEN | set(self._names.values())
        free, number = name, 2
        while free in taken:
            free, number = f"{name}_{number}", number + 1
        self._names[kind, said] = free
        return free


class BlockRunner:
    """Runs one block program at a time, in a process of its own.
    Thread-safe.

    `stop_robot` is called once a program that was running has been
    killed, whose SDK then sent none of the requests that stop the robot
    as it ends (docs/robot-behaviour.md › Lights).
    """

    def __init__(self, stop_robot: Callable[[], None]) -> None:
        self._stop_robot = stop_robot
        # Held while a program is started or killed, so for longer than
        # `_lock`, which guards what follows it.
        self._changing = threading.Lock()
        self._lock = threading.Lock()
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._state = "idle"
        self._error: str | None = None
        self._values: dict[str, str] = {}
        # The `id` of the block that's running.
        self._block: str | None = None
        self._pages = 0
        self._page_gone: threading.Timer | None = None
        self._closed = False
        # How many times `message` has changed.
        self.changes = 0

    def message(self) -> tuple[int, dict]:
        """Returns `changes`, and the program's state, for the `program`
        event: `idle` before the first, then `running`, and `finished`,
        `stopped` or `failed`, with an `error` in a student's terms.
        """
        with self._lock:
            return self.changes, {"state": self._state, "error": self._error}

    def values(self) -> dict[str, str]:
        """Returns what the program's variables hold, or held as it ended,
        by the student's names for them.
        """
        with self._lock:
            return self._values

    def block(self) -> str | None:
        """Returns the `id` of the block that's running, if one is."""
        with self._lock:
            return self._block

    def run(self, program: Program) -> None:
        """Runs `program`, once any already running has been stopped. Does
        nothing once closed.
        """
        with self._changing:
            self._kill()
            if self._closed:
                return
            try:
                process = subprocess.Popen(
                    # -P: without the folder the simulator was started in,
                    # where a student's file can have a module's name.
                    [
                        *(sys.executable, "-P", "-X", "utf8", "-u"),
                        *("-m", block_watch.__name__),
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    encoding="utf-8",
                    errors="replace",
                )
            except OSError as error:
                self._set("failed", f"Can't start Python: {error.strerror}")
                return
            with self._lock:
                self._process = process
                self._values = {}
                self._block = None
            self._set("running")
            self._reader = threading.Thread(
                target=self._read,
                args=(process, program.blocks),
                name="block program",
                daemon=True,
            )
            self._reader.start()
            try:
                given = {"python": program.python, "variables": program.variables}
                process.stdin.write(json.dumps(given))
                process.stdin.close()
            except OSError:
                pass  # It has already ended, as `_read` reports.

    def stop(self) -> None:
        """Ends the program, if one is running, and stops the robot."""
        with self._changing:
            self._kill()

    def page_opened(self) -> None:
        """Counts a page showing the program, until `page_closed`."""
        with self._lock:
            self._pages += 1
            if self._page_gone is not None:
                self._page_gone.cancel()
                self._page_gone = None

    def page_closed(self) -> None:
        """Counts a page gone. After the last, stops the program unless
        another opens within `PAGE_GONE_S`: nothing would show it's
        running, or stop it.
        """
        with self._lock:
            self._pages -= 1
            if self._pages or self._closed:
                return
            self._page_gone = threading.Timer(PAGE_GONE_S, self._stop_without_pages)
            self._page_gone.daemon = True
            self._page_gone.start()

    def close(self) -> None:
        """Ends the program, and runs no more."""
        with self._lock:
            self._closed = True
            if self._page_gone is not None:
                self._page_gone.cancel()
        self.stop()

    def _stop_without_pages(self) -> None:
        with self._changing:
            with self._lock:
                if self._pages:
                    return
            self._kill()

    def _set(self, state: str, error: str | None = None) -> None:
        with self._lock:
            self._state = state
            self._error = error
            self.changes += 1

    def _kill(self) -> None:
        """Requires `_changing`."""
        with self._lock:
            process, self._process = self._process, None
            self._block = None
        if process is None:
            return
        process.kill()
        # Its output ends once it has: on Windows, a virtual environment's
        # Python is a program that starts the real one.
        self._reader.join(_END_TIMEOUT_S)
        self._stop_robot()
        self._set("stopped")

    def _read(
        self, process: subprocess.Popen[str], blocks: tuple[str | None, ...]
    ) -> None:
        """Reads the output of `process`, whose lines `blocks` made, and
        from it where it is and its variables' values, until it ends,
        then says how it did, unless `_kill` ended it.
        """
        kept: deque[str] = deque(maxlen=_LINES_KEPT)
        for line in process.stdout:
            if not line.startswith(block_watch.LOOK):
                kept.append(line)
                continue
            look = json.loads(line.removeprefix(block_watch.LOOK))
            at = look["line"]
            with self._lock:
                if self._process is process:
                    self._values = look["variables"]
                    known = at is not None and at <= len(blocks)
                    self._block = blocks[at - 1] if known else None
        process.stdout.close()
        failed = process.wait() != 0
        said = [line.strip() for line in kept if line.strip()]
        with self._lock:
            # In one step, so another program can't start in between.
            if self._process is not process:
                return
            self._process = None
            self._block = None
            self._state = "failed" if failed else "finished"
            self._error = None
            if failed:
                why = f": {said[-1]}" if said else "."
                self._error = f"The program stopped with an error{why}"
            self.changes += 1
