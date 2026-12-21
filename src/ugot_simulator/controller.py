"""The controller's screen and lights: their state, as the robot keeps
it, and the handlers for the requests that change it (ADR-0035).

What each request does is the robot's: docs/robot-behaviour.md ›
Controller. The state outlives the simulation's restarts, as the
robot's does: nothing here is reset when a program starts.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from ugot.grpc_pb import device_pb2

if TYPE_CHECKING:
    from ugot_simulator.fake_robot import Handler

_SERVICE = "/DevicePackage.DeviceServiceGrpc"

# The emotions the robot plays, as `screen_display_emotion` names them;
# `EMOTION_S` in view/screen.js has how long each lasts.
_EMOTIONS = (
    "WakeUp",
    "Smile",
    "Doubt",
    "Search",
    "Breathe",
    "Blink",
    "Resist",
    "Love",
    "Anger",
    "Proud",
    "Ticklish",
    "Weakness",
    "Sleep",
    "SleepCirculate",
    "Switch",
)

# The light strips, by the side of the controller each is on.
SIDES = ("front", "back", "left", "right")

# The strip each of `LightColorRequest`'s fields sets: the SDK's names
# don't follow the robot's sides.
_STRIP_FIELDS = {
    "top_light": "right",
    "left_light": "front",
    "right_light": "back",
    "down_light": "left",
}
# A `LightColorRequest` field that leaves its strip as it is.
_UNCHANGED = -1

# `LightEffectRequest`'s effects, by number; 1 turns the strips off.
_EFFECTS = {0: "steady", 2: "breathing", 3: "flashing"}
_OFF = 1

# The most lines kept: more than `SCREEN_LINES` in view/screen.js, as
# many as the screen shows. A line longer
# than `_MOST_LINE_CHARACTERS` keeps its end alone: more than the screen
# shows of it, however the view wraps it, though where its lines break
# may then move.
_MOST_LINES = 14
_MOST_LINE_CHARACTERS = 1000

# The colours of text, and of a background, whose colour can't be read.
_TEXT_COLOUR = "#ffffff"
_BACKGROUND_COLOUR = "#000000"
_ARGB = re.compile(r"[0-9A-Fa-f]{8}")


@dataclass(frozen=True)
class Run:
    """Text sent in one request, in a CSS colour, `#rrggbb`."""

    text: str
    colour: str


class Controller:
    """The screen's and lights' state. Thread-safe.

    `clock` returns seconds and never goes back; by default
    `time.perf_counter`.
    """

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        # How many times the state has changed, so each page is sent the
        # changes it hasn't seen.
        self._changes = 0
        # Whether the robot's own menu shows, under any emotion.
        self._menu = True
        # Each line's runs, oldest first; the last is the one text carries on.
        self._lines: list[list[Run]] = [[]]
        self._background: str | None = None
        self._background_shown = False
        # The emotion playing, or played last; whether it loops; and the
        # clock time it started.
        self._emotion: str | None = None
        self._loop = False
        self._emotion_start_s = 0.0
        # Each strip's colour, `0xRRGGBB`, by side; 0 is off.
        self._colours = dict.fromkeys(SIDES, 0)
        self._effect = "steady"
        self._effect_start_s = 0.0

    @property
    def changes(self) -> int:
        """How many times the state has changed."""
        with self._lock:
            return self._changes

    def message(self) -> tuple[int, dict]:
        """Returns `changes`, and the state, for the view's `controller`
        event, with how long ago, in seconds, the emotion and the
        lights' effect started.
        """
        with self._lock:
            now_s = self._clock()
            emotion = None
            if self._emotion is not None:
                emotion = {
                    "name": self._emotion,
                    "loop": self._loop,
                    "age_s": now_s - self._emotion_start_s,
                }
            return self._changes, {
                "screen": {
                    "menu": self._menu,
                    "lines": [
                        [{"text": run.text, "colour": run.colour} for run in line]
                        for line in self._lines
                    ],
                    "background": (
                        self._background if self._background_shown else None
                    ),
                    "emotion": emotion,
                },
                "lights": {
                    "colours": {
                        side: f"#{colour:06x}" for side, colour in self._colours.items()
                    },
                    "effect": self._effect,
                    "effect_age_s": now_s - self._effect_start_s,
                },
            }

    def clear(self) -> None:
        """Blackens the screen, keeping its background colour for the next
        text.
        """
        with self._lock:
            self._menu = False
            self._lines = [[]]
            self._background_shown = False
            self._changes += 1

    def show_background(self, colour: str) -> None:
        """Fills the screen with `colour`, a CSS colour, behind its text."""
        with self._lock:
            self._menu = False
            self._background = colour
            self._background_shown = True
            self._changes += 1

    def print_text(self, text: str, colour: str, newline: bool) -> None:
        """Carries the last line on with `text`, in `colour`, a CSS
        colour, and then starts a new line if `newline`. Ends an emotion
        played once.
        """
        with self._lock:
            self._menu = False
            if self._background is not None:
                self._background_shown = True
            if not self._loop:
                self._emotion = None
            line = self._lines[-1]
            line.append(Run(text, colour))
            _keep_end(line)
            if newline:
                self._lines.append([])
            del self._lines[:-_MOST_LINES]
            self._changes += 1

    def play_emotion(self, name: str, loop: bool) -> None:
        """Plays `name`, one of `_EMOTIONS`, over the screen, in place of
        any other; on a loop if `loop`. Any other name changes nothing.
        """
        if name not in _EMOTIONS:
            return
        with self._lock:
            self._emotion = name
            self._loop = loop
            self._emotion_start_s = self._clock()
            self._changes += 1

    def touch(self) -> None:
        """Brings the menu back, ending what programs drew, emotions and
        the background colour included.
        """
        with self._lock:
            self._menu = True
            self._lines = [[]]
            self._background = None
            self._background_shown = False
            self._emotion = None
            self._loop = False
            self._changes += 1

    def set_lights(self, colours: dict[str, int]) -> None:
        """Turns each strip `colours` names, by side, to its colour,
        `0xRRGGBB`, and ends any effect, leaving every strip steady.
        """
        with self._lock:
            self._colours.update(colours)
            self._effect = "steady"
            self._changes += 1

    def set_effect(self, colour: int, effect: str) -> None:
        """Turns every strip to `colour`, `0xRRGGBB`, with `effect`, one of
        `"steady"`, `"breathing"` or `"flashing"`.
        """
        with self._lock:
            self._colours = dict.fromkeys(SIDES, colour)
            self._effect = effect
            self._effect_start_s = self._clock()
            self._changes += 1

    def handlers(self) -> dict[str, Handler]:
        """Returns the handlers for the screen's and lights' requests, by
        gRPC path, which change this. Each returns `None` for a request
        it doesn't simulate.
        """
        return {
            f"{_SERVICE}/setDisplayUI": self._display_ui,
            f"{_SERVICE}/setDisplayEmotion": self._display_emotion,
            f"{_SERVICE}/showLightColor": self._light_color,
            f"{_SERVICE}/showLightEffect": self._light_effect,
        }

    def _display_ui(self, request: Message, context) -> Message | None:
        # The SDK sends one of these in each request: `img_name` from no
        # `UGOT` method.
        if request.img_name:
            return None
        if request.reset:
            self.clear()
        if request.background_color:
            self.show_background(
                _css_colour(request.background_color) or _BACKGROUND_COLOUR
            )
        for text in request.text_list:
            self.print_text(
                text.text, _css_colour(text.font_color) or _TEXT_COLOUR, text.newline
            )
        # The robot's answer: docs/robot-behaviour.md › Screen.
        return device_pb2.DisplayUIResponse(code=0, msg="success")

    def _display_emotion(self, request: Message, context) -> Message:
        self.play_emotion(request.name, request.loop)
        # The robot's answer, to a name it doesn't know too:
        # docs/robot-behaviour.md › Screen.
        return device_pb2.DeviceCommonResponse(code=0, msg="Ok.")

    def _light_color(self, request: Message, context) -> Message:
        self.set_lights(
            {
                side: getattr(request, field) & 0xFFFFFF
                for field, side in _STRIP_FIELDS.items()
                if getattr(request, field) != _UNCHANGED
            }
        )
        # The robot's answer: docs/robot-behaviour.md › Lights.
        return device_pb2.LightResponse(code=0, msg="success")

    def _light_effect(self, request: Message, context) -> Message | None:
        if request.effect == _OFF:
            self.set_effect(0, "steady")
        elif request.effect in _EFFECTS:
            self.set_effect(request.color & 0xFFFFFF, _EFFECTS[request.effect])
        else:
            return None  # The SDK sends no other.
        # The robot's answer: docs/robot-behaviour.md › Lights.
        return device_pb2.LightResponse(code=0, msg="success")


def _css_colour(argb: str) -> str | None:
    """Returns a colour as the SDK sends it, `AARRGGBB` in hexadecimal,
    as a CSS colour, `#rrggbb`, or `None` if it isn't one.
    """
    if _ARGB.fullmatch(argb) is None:
        return None
    return f"#{argb[2:].lower()}"


def _keep_end(line: list[Run]) -> None:
    """Drops the start of `line` past its last `_MOST_LINE_CHARACTERS`."""
    excess = sum(len(run.text) for run in line) - _MOST_LINE_CHARACTERS
    while excess > 0:
        first = line[0]
        if len(first.text) <= excess:
            del line[0]
            excess -= len(first.text)
        else:
            line[0] = Run(first.text[excess:], first.colour)
            excess = 0
