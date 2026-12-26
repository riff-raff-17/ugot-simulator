"""The robot's sounds, tones and speech: what plays and the volume, as the
robot keeps them, and the handlers for the requests that play and stop it
(ADR-0037), and that read and set the volume.

What each request does is the robot's: docs/robot-behaviour.md › Audio.
What plays, and the volume, outlive programs and the simulation's
restarts, as the robot's do: nothing here is reset when a program starts.
"""

from __future__ import annotations

import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from ugot.grpc_pb import audio_pb2, device_pb2

if TYPE_CHECKING:
    from ugot_simulator.camera import Pace
    from ugot_simulator.fake_robot import Handler

_SERVICE = "/AudioPackage.AudioServiceGrpc"
_VOLUME_SERVICE = "/DevicePackage.DeviceServiceGrpc"

# The volume each time the simulator starts, out of 100. The robot keeps
# its volume when it's switched off; kept in a file here, one student's
# program would set it for the next to use the computer.
START_VOLUME = 100

# How long each built-in sound plays, in seconds, by the name
# `play_sound` sends: docs/robot-behaviour.md › Audio. The SDK lists
# other names, which the robot doesn't have.
SOUND_S = {
    "bear": 1.6,
    "bird": 0.8,
    "chicken": 3.1,
    "cow": 2.4,
    "dog": 1.3,
    "elephant": 2.9,
    "giraffe": 1.6,
    "horse": 1.3,
    "lion": 3.2,
    "monkey": 0.9,
    "pig": 1.1,
    "rhinoceros": 1.6,
    "sealions": 2.0,
    "tiger": 2.2,
    "walrus": 1.1,
    "complete": 3.2,
    "cover": 2.1,
    "move": 4.8,
    "received": 2.7,
    "support": 2.3,
    "transfiguration": 2.7,
    "yes": 1.8,
    "happy": 1.7,
    "yawn": 2.7,
    "snoring": 3.7,
    "surprise": 2.2,
    "angry": 3.2,
    "fail": 4.9,
    "lose": 2.1,
    "doubt": 1.7,
    "nonsense": 2.5,
    "cheerful": 2.7,
    "flexin": 19.2,
    "ambulance": 6.6,
    "doorbell": 2.7,
    "engine": 3.0,
    "laser": 2.7,
    "meebot": 1.4,
    "ringtones": 3.5,
    "robot": 3.2,
    "wave": 3.4,
}

# The robot's tones, `NOTE-BEAT` as `play_tone` names them: how long
# each plays, in seconds, by its beat, the same for every note
# (docs/robot-behaviour.md › Audio). `play_tone`'s beat 3, `1`, isn't
# among them.
_NOTES = ("C5", "D5", "E5", "F5", "G5", "A5", "B5", "C6")
_BEAT_S = {"1-8": 0.7, "1-4": 0.9, "1-2": 0.7, "2": 2.4}
TONE_S = {f"{note}-{beat}": s for note in _NOTES for beat, s in _BEAT_S.items()}

# `AudioPlayRequest.audio_type` for a built-in sound or tone. The others,
# an uploaded file and a recording, play files the simulator hasn't got.
_BUILT_IN = 2

# How long after its request speech is heard, in seconds, when paced.
SPEECH_HEARD_AFTER_S = 1.5
# Speech's request is answered `_SPEECH_BASE_S` plus `_SPEECH_UNIT_S` for
# each unit of its text after it came, and no sooner than
# `_SPEECH_LEAST_S`: fitted to English, Chinese and numbers on the robot
# (docs/robot-behaviour.md › Audio), as near as
# `test_speech_takes_about_as_long_as_the_robots` checks. A character
# counts as one unit; a digit, which is spoken as a word, as
# `_DIGIT_UNITS`; a character set wide, as Chinese is, as `_WIDE_UNITS`.
_SPEECH_BASE_S = 2.0
_SPEECH_UNIT_S = 0.07
_SPEECH_LEAST_S = 3.7
_DIGIT_UNITS = 6
_WIDE_UNITS = 3.5
# How long after its request the robot cuts speech off, mid-word, in
# seconds (docs/robot-behaviour.md › Audio).
SPEECH_LONGEST_S = 60

# How long after a request what's playing ends, when paced: after a
# sound or speech, which then plays, and after a stop. In seconds, the
# robot's medians, to the nearest 0.1 s (docs/robot-behaviour.md ›
# Audio).
CUT_S = 0.6
STOP_S = 0.9

# How often a handler waiting for what it plays to end checks that the
# student's program is still connected, in seconds.
_CONNECTED_CHECK_S = 0.1

# The most characters of speech `Audio.message` sends: more than the
# view shows.
_MOST_SPEECH_CHARACTERS = 300

# Warns, once for each program, with a key and a message, as
# `FakeRobot.warn_once` does.
Warn = Callable[[str, str], None]


def speech_s(text: str) -> float:
    """Returns how long after its request the robot would answer
    speaking `text` in full, in seconds, when paced,
    `SPEECH_HEARD_AFTER_S` included: past `SPEECH_LONGEST_S`, it's cut
    off then.
    """
    units = 0.0
    for character in text:
        if "0" <= character <= "9":
            units += _DIGIT_UNITS
        elif unicodedata.east_asian_width(character) in ("W", "F"):
            units += _WIDE_UNITS
        else:
            units += 1
    return max(_SPEECH_LEAST_S, _SPEECH_BASE_S + _SPEECH_UNIT_S * units)


@dataclass(eq=False)
class Playing:
    """A sound, tone or speech, with clock times from `Audio`'s clock."""

    # "sound", "tone" or "speech".
    kind: str
    # A sound's or tone's name, or the text spoken.
    name: str
    start_s: float
    # When it's heard: for speech, after `SPEECH_HEARD_AFTER_S`, when
    # paced; otherwise `start_s`.
    heard_s: float
    # When it ends, unless something ends it first.
    end_s: float
    # When another sound or a stop ended it, or `None`.
    ended_s: float | None = None
    # When the next to play ends it, once one has come (`Audio.play_next`).
    cut_s: float | None = None

    def heard(self) -> bool:
        """Whether it was heard, by when it ended or ends."""
        end_s = self.end_s if self.ended_s is None else self.ended_s
        return end_s >= self.heard_s


class Audio:
    """What the robot plays, one sound, tone or speech at a time, and its
    volume. Thread-safe.

    `clock` returns seconds and never goes back; by default
    `time.perf_counter`.
    """

    def __init__(self, clock: Callable[[], float] = time.perf_counter) -> None:
        self._clock = clock
        self._changed = threading.Condition()
        # How many times what plays has been started or ended early, so
        # each page is sent the changes it hasn't seen.
        self._changes = 0
        # The last started, which may have ended.
        self._last: Playing | None = None
        # How many `play_next` calls have come, so one waiting its turn
        # knows when a newer one has.
        self._came = 0
        self._volume = START_VOLUME

    @property
    def volume(self) -> int:
        """The volume, out of 100."""
        with self._changed:
            return self._volume

    @volume.setter
    def volume(self, volume: int) -> None:
        with self._changed:
            self._volume = volume

    @property
    def changes(self) -> int:
        """How many times what plays has been started or ended early."""
        with self._changed:
            return self._changes

    def message(self) -> tuple[int, dict]:
        """Returns `changes`, and what plays, for the view's `audio`
        event: its kind, name, and how long ago it started, after its
        start it's heard and after its start it ends, in seconds; or
        `None` for nothing.
        """
        with self._changed:
            now_s = self._clock()
            playing = self._playing(now_s)
            if playing is None:
                return self._changes, {"playing": None}
            return self._changes, {
                "playing": {
                    "kind": playing.kind,
                    "name": playing.name[:_MOST_SPEECH_CHARACTERS],
                    "age_s": now_s - playing.start_s,
                    "heard_after_s": playing.heard_s - playing.start_s,
                    "length_s": playing.end_s - playing.start_s,
                }
            }

    def is_playing(self) -> bool:
        """Whether a sound, tone or speech plays now."""
        with self._changed:
            return self._playing(self._clock()) is not None

    def play(
        self, kind: str, name: str, length_s: float, heard_after_s: float = 0.0
    ) -> Playing:
        """Plays `name`, of `kind` as `Playing` has them, in place of what
        plays, which ends: heard `heard_after_s` from now, and then for
        `length_s`.
        """
        with self._changed:
            now_s = self._clock()
            self._end(now_s)
            heard_s = now_s + heard_after_s
            self._last = Playing(kind, name, now_s, heard_s, heard_s + length_s)
            self._changes += 1
            self._changed.notify_all()
            return self._last

    def play_next(
        self,
        kind: str,
        name: str,
        length_s: float,
        heard_after_s: float,
        cut_after_s: float,
    ) -> Playing | None:
        """Plays as `play` does, once what plays has gone on for
        `cut_after_s` since the first of these calls that came to end it.
        Returns `None`, playing nothing, as soon as a newer call comes
        while this one waits, so a program that speaks on every pass of a
        loop keeps one request waiting, not one for each pass: they'd take
        every worker that answers requests.
        """
        with self._changed:
            self._came += 1
            came = self._came
            self._changed.notify_all()
            now_s = self._clock()
            playing = self._playing(now_s)
            if playing is not None:
                if playing.cut_s is None:
                    playing.cut_s = now_s + cut_after_s
                while now_s < playing.cut_s:
                    self._changed.wait(playing.cut_s - now_s)
                    if self._came != came:
                        return None
                    now_s = self._clock()
            return self.play(kind, name, length_s, heard_after_s)

    def stop(self) -> None:
        """Ends what plays, if anything does."""
        with self._changed:
            if self._end(self._clock()):
                self._changes += 1
                self._changed.notify_all()

    def wait(self, playing: Playing, timeout_s: float) -> bool:
        """Waits up to `timeout_s` of the clock's seconds for `playing`
        to end; returns whether it has.
        """
        with self._changed:
            deadline_s = self._clock() + timeout_s
            while True:
                now_s = self._clock()
                if playing.ended_s is not None or now_s >= playing.end_s:
                    return True
                if now_s >= deadline_s:
                    return False
                self._changed.wait(min(deadline_s, playing.end_s) - now_s)

    def handlers(self, pace: Pace, warn: Warn) -> dict[str, Handler]:
        """Returns the handlers for the requests that play and stop
        sounds, tones and speech, and that read and set the volume, by
        gRPC path, which change this, with the robot's delays at `pace`,
        and warnings for sounds the robot hasn't got by `warn`. Each
        returns `None` for a request it doesn't simulate.
        """
        handlers = _Handlers(self, pace, warn)
        return {
            f"{_SERVICE}/playAudioFile": handlers.play_file,
            f"{_SERVICE}/setAudioTts": handlers.speak,
            f"{_SERVICE}/stopPlayAudio": handlers.stop,
            f"{_VOLUME_SERVICE}/getVolume": handlers.get_volume,
            f"{_VOLUME_SERVICE}/setVolume": handlers.set_volume,
        }

    # The methods below require the lock.

    def _playing(self, now_s: float) -> Playing | None:
        last = self._last
        if last is None or last.ended_s is not None or now_s >= last.end_s:
            return None
        return last

    def _end(self, now_s: float) -> bool:
        """Ends what plays at `now_s`; returns whether anything did."""
        playing = self._playing(now_s)
        if playing is None:
            return False
        playing.ended_s = now_s
        return True


class _Handlers:
    def __init__(self, audio: Audio, pace: Pace, warn: Warn) -> None:
        self._audio = audio
        self._pace = pace
        self._warn = warn

    def play_file(self, request: Message, context) -> Message | None:
        if request.audio_type != _BUILT_IN:
            return None
        name = request.audio_file
        if name in SOUND_S:
            self._play(context, "sound", name, SOUND_S[name], 0.0)
        elif name in TONE_S:
            self._play(context, "tone", name, TONE_S[name], 0.0)
        else:
            self._warn(f"sound {name}", _missing(name))
            # The robot's answer: docs/robot-behaviour.md › Audio.
            return _answer(-1, "File is not exist!")
        return _answer(0, "success")

    def speak(self, request: Message, context) -> Message:
        # The robot's answers: docs/robot-behaviour.md › Audio.
        if not request.text:
            return _answer(-1, "parameter is error!")
        heard_after_s = SPEECH_HEARD_AFTER_S if self._pace.paced else 0.0
        whole_s = speech_s(request.text)
        cut_off = whole_s > SPEECH_LONGEST_S
        if cut_off:
            self._warn(
                "speech cut off",
                f"The robot stops speaking {SPEECH_LONGEST_S} s after "
                "play_audio_tts is sent, so your text is cut short.",
            )
        length_s = min(whole_s, SPEECH_LONGEST_S) - SPEECH_HEARD_AFTER_S
        playing = self._play(context, "speech", request.text, length_s, heard_after_s)
        if playing is None or not playing.heard():
            return _answer(-1, "Something is error")
        if cut_off and playing.ended_s is None:
            return _answer(-1, "network timeout")
        return _answer(0, "success")

    def stop(self, request: Message, context) -> Message:
        came_s = self._pace.now()
        if self._audio.is_playing():
            self._pace.answer(came_s, STOP_S)
            self._audio.stop()
        # The robot's answer: docs/robot-behaviour.md › Audio.
        return _answer(0, "success")

    # The robot's answers: docs/robot-behaviour.md › Audio.

    def get_volume(self, request: Message, context) -> Message:
        return device_pb2.VolumeResponse(msg="success", volume=self._audio.volume)

    def set_volume(self, request: Message, context) -> Message:
        self._audio.volume = request.volume
        return device_pb2.VolumeResponse(msg="success")

    def _play(
        self, context, kind: str, name: str, length_s: float, heard_after_s: float
    ) -> Playing | None:
        """Plays `name` by `Audio.play_next`, cutting what plays after
        `CUT_S`, and returns it once it has ended or its program has gone,
        or `None` if a newer one took its turn. A program gone leaves it
        playing, as on the robot.
        """
        cut_after_s = CUT_S if self._pace.paced else 0.0
        playing = self._audio.play_next(
            kind, name, length_s, heard_after_s, cut_after_s
        )
        if playing is None:
            return None
        while not self._audio.wait(playing, _CONNECTED_CHECK_S):
            if not context.is_active():
                break
        return playing


def _missing(name: str) -> str:
    """Returns the warning for `name`, a sound or tone the robot hasn't
    got.
    """
    note, _, beat = name.partition("-")
    if beat and note.upper() == note and len(note) == 2:
        return (
            f"The robot has no tone {name!r}, so play_tone plays nothing. "
            "It has the notes C5 to C6, at beat 0, 1, 2 or 4."
        )
    return f"The robot has no sound {name!r}, so play_sound plays nothing."


def _answer(code: int, msg: str) -> Message:
    return audio_pb2.AudioCommonResponse(code=code, msg=msg)
