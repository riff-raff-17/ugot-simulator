"""Sounds, tones and speech, as the robot plays them
(docs/robot-behaviour.md › Audio).
"""

import logging
import threading
import time

import grpc
import pytest
from ugot.grpc_pb import audio_pb2

from ugot_simulator import audio as audio_module
from ugot_simulator import fake_robot
from ugot_simulator.audio import SPEECH_LONGEST_S, Audio, speech_s
from ugot_simulator.camera import Pace

# How long `play_sound("bird")` plays, which tests wait out.
BIRD_S = audio_module.SOUND_S["bird"]
# Leeway for a request's answer, in seconds, on a slow test machine.
LEEWAY_S = 0.5


class Clock:
    def __init__(self) -> None:
        self.now_s = 100.0

    def __call__(self) -> float:
        return self.now_s


@pytest.fixture
def clock() -> Clock:
    return Clock()


def playing(audio: Audio) -> dict | None:
    return audio.message()[1]["playing"]


@pytest.fixture
def audio() -> Audio:
    return Audio()


@pytest.fixture
def got(start_simulation, connect_sdk, audio):
    start_simulation(audio=audio)
    return connect_sdk()


def in_background(call) -> tuple[threading.Thread, dict]:
    """Runs `call` in a thread, as the SDK does without `wait`; returns
    the thread and where its response will be, under `"response"`.
    """
    outcome = {}
    thread = threading.Thread(
        target=lambda: outcome.update(response=call()), daemon=True
    )
    thread.start()
    return thread, outcome


def wait_until_playing(audio: Audio) -> None:
    deadline = time.monotonic() + 2
    while not audio.is_playing():
        assert time.monotonic() < deadline, "nothing started playing"
        time.sleep(0.01)


def timed(call) -> float:
    # On the clock `camera.Pace` times by, for the reason its docstring
    # gives.
    start = time.perf_counter()
    call()
    return time.perf_counter() - start


def warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_a_sound_plays_its_length_and_then_nothing(clock):
    audio = Audio(clock)
    audio.play("sound", "dog", 1.3)
    clock.now_s += 1
    assert playing(audio) == {
        "kind": "sound",
        "name": "dog",
        "age_s": pytest.approx(1),
        "heard_after_s": 0,
        "length_s": pytest.approx(1.3),
    }

    clock.now_s += 0.3
    assert playing(audio) is None


def test_a_sound_ends_what_plays_and_a_stop_ends_it_too(clock):
    audio = Audio(clock)
    first = audio.play("sound", "flexin", 19.2)
    clock.now_s += 2
    second = audio.play("sound", "dog", 1.3)
    assert first.ended_s == clock.now_s
    assert playing(audio)["name"] == "dog"

    changes = audio.changes
    audio.stop()
    assert second.ended_s == clock.now_s
    assert playing(audio) is None
    assert audio.changes == changes + 1

    # With nothing playing, a stop changes nothing for the view.
    audio.stop()
    assert audio.changes == changes + 1


def test_speech_ended_before_it_is_heard_wasnt_heard(clock):
    audio = Audio(clock)
    early = audio.play("speech", "Hello", 2, heard_after_s=1.5)
    clock.now_s += 1
    audio.stop()
    late = audio.play("speech", "Hello", 2, heard_after_s=1.5)
    clock.now_s += 1.5
    audio.stop()

    assert (early.heard(), late.heard()) == (False, True)


# The robot's answers to speech, in seconds: audio-check-3 in
# docs/robot-behaviour.md › Audio.
@pytest.mark.parametrize(
    ("text", "robot_s"),
    [
        ("Hello", 3.88),
        ("Hello, I am a robot.", 3.73),
        ("This is a long sentence that will be stopped before it ends.", 5.63),
        (
            (
                "Hello, I am a robot. I can drive, see and talk, "
                "and this sentence is about four times as long."
            ),
            9.33,
        ),
        ("你好，我是机器人。", 4.05),
        ("我是一个机器人，我会开车，会看东西，也会说话。", 7.63),
        ("12345", 5.25),
        ("Pi is 3.14, and 7 times 8 is 56.", 6.27),
    ],
)
def test_speech_takes_about_as_long_as_the_robots(text, robot_s):
    assert speech_s(text) == pytest.approx(robot_s, abs=1.2)


class Ticking:
    """A clock that moves on `STEP_S` each time it's read, so a request
    waiting for speech to end doesn't wait out its seconds.
    """

    STEP_S = 5

    def __init__(self) -> None:
        self.now_s = 100.0

    def __call__(self) -> float:
        self.now_s += self.STEP_S
        return self.now_s


class Connected:
    def is_active(self) -> bool:
        return True


@pytest.mark.parametrize(
    ("seconds", "answer", "warned"),
    [
        (SPEECH_LONGEST_S - 10, (0, "success"), False),
        (SPEECH_LONGEST_S + 10, (-1, "network timeout"), True),
    ],
)
def test_speech_past_the_robots_longest_is_cut_off_with_a_warning(
    seconds, answer, warned
):
    # "a" counts as one unit of `speech_s`'s.
    text = "a" * round(
        (seconds - audio_module._SPEECH_BASE_S) / audio_module._SPEECH_UNIT_S
    )
    assert speech_s(text) == pytest.approx(seconds, abs=0.1)
    warnings = []
    audio = Audio(Ticking())
    speak = audio.handlers(
        Pace(paced=False), lambda key, message: warnings.append(message)
    )["/AudioPackage.AudioServiceGrpc/setAudioTts"]

    response = speak(audio_pb2.AudioTtsRequest(text=text), Connected())

    assert (response.code, response.msg) == answer
    assert bool(warnings) == warned


def test_a_sounds_request_is_answered_when_it_ends(got, audio):
    seconds = timed(lambda: got.play_sound("bird", wait=True))

    assert BIRD_S <= seconds < BIRD_S + LEEWAY_S
    assert not audio.is_playing()


def test_a_tone_plays_for_its_beat(got, audio):
    # Beat 1, a quarter.
    seconds = timed(lambda: got.play_tone("C5", 1, wait=True))

    assert (
        audio_module.TONE_S["C5-1-4"]
        <= seconds
        < (audio_module.TONE_S["C5-1-4"] + LEEWAY_S)
    )
    assert not audio.is_playing()


def test_sounds_the_robot_hasnt_got_answer_at_once_with_a_warning_each(
    got, audio, caplog
):
    response = got.AUDIO.playAudioFile("yankee doodle", 2)
    got.play_sound("yankee doodle", wait=True)
    got.play_tone("C5", 3, wait=True)

    assert (response.code, response.msg) == (-1, "File is not exist!")
    assert warnings(caplog) == [
        "The robot has no sound 'yankee doodle', so play_sound plays nothing.",
        (
            "The robot has no tone 'C5-1', so play_tone plays nothing. It has "
            "the notes C5 to C6, at beat 0, 1, 2 or 4."
        ),
    ]
    assert not audio.is_playing()


def test_a_sound_ends_the_one_playing_whose_request_is_answered(got, audio):
    first, outcome = in_background(lambda: got.AUDIO.playAudioFile("flexin", 2))
    wait_until_playing(audio)

    seconds = timed(lambda: got.play_sound("bird", wait=True))
    first.join(LEEWAY_S)

    assert outcome["response"].msg == "success"
    assert seconds < BIRD_S + LEEWAY_S


def test_stop_audio_ends_what_plays(got, audio):
    first, outcome = in_background(lambda: got.AUDIO.playAudioFile("flexin", 2))
    wait_until_playing(audio)

    got.stop_audio()
    first.join(LEEWAY_S)

    assert outcome["response"].msg == "success"
    assert not audio.is_playing()


def test_a_program_starting_or_gone_leaves_a_sound_playing(got, audio, connect_sdk):
    def play():
        try:
            got.AUDIO.playAudioFile("flexin", 2)
        except grpc.RpcError:
            pass  # Its program has gone.

    request = threading.Thread(target=play, daemon=True)
    request.start()
    wait_until_playing(audio)

    connect_sdk()
    # As a program ending without the SDK's cleanup.
    got.AUDIO._channel.close()
    request.join(LEEWAY_S)

    assert not request.is_alive()
    assert audio.is_playing()


def test_speech_stopped_before_it_is_heard_answers_as_the_robot(
    start_simulation, connect_sdk, audio
):
    start_simulation(paced=True, audio=audio)
    got = connect_sdk()
    speech, outcome = in_background(lambda: got.AUDIO.setAudioTts("Hello", 0))
    wait_until_playing(audio)

    seconds = timed(got.stop_audio)
    speech.join(LEEWAY_S)

    assert audio_module.STOP_S <= seconds < audio_module.STOP_S + LEEWAY_S
    assert (outcome["response"].code, outcome["response"].msg) == (
        -1,
        "Something is error",
    )
    # With nothing playing, stopping answers at once without waiting `STOP_S`.
    assert timed(got.stop_audio) < audio_module.STOP_S / 2


def test_long_speech_stopped_after_being_heard_answers_success():
    text = "a" * round(
        (SPEECH_LONGEST_S + 10 - audio_module._SPEECH_BASE_S)
        / audio_module._SPEECH_UNIT_S
    )
    audio = Audio()
    handlers = audio.handlers(Pace(paced=False), lambda key, message: None)
    speak = handlers["/AudioPackage.AudioServiceGrpc/setAudioTts"]
    speech, outcome = in_background(
        lambda: speak(audio_pb2.AudioTtsRequest(text=text), Connected())
    )
    wait_until_playing(audio)
    audio.stop()
    speech.join(LEEWAY_S)
    assert (outcome["response"].code, outcome["response"].msg) == (0, "success")


def test_speech_sent_over_and_over_doesnt_hold_up_other_requests(
    start_simulation, connect_sdk, audio
):
    """As the robot's (docs/robot-behaviour.md › Audio): a loop that
    speaks on every pass reads its sensors on time, and still ends what
    played before it.
    """
    start_simulation(paced=True, audio=audio)
    got = connect_sdk()
    sound, _ = in_background(lambda: got.AUDIO.playAudioFile("flexin", 2))
    wait_until_playing(audio)

    speeches = []
    slowest_s = 0.0
    start = time.perf_counter()
    still_playing = False
    while time.perf_counter() - start < audio_module.CUT_S + LEEWAY_S:
        speeches.append(in_background(lambda: got.AUDIO.setAudioTts("Hello", 0)))
        slowest_s = max(slowest_s, timed(lambda: got.read_distance_data(21)))
        if len(speeches) >= 2 and time.perf_counter() - start < audio_module.CUT_S / 2:
            assert sound.is_alive()
            still_playing = True
        time.sleep(0.01)

    # More than the requests the fake robot answers at once, and what played
    # before wasn't cut until `CUT_S` had passed.
    assert still_playing
    assert len(speeches) > fake_robot.MAX_WORKERS
    assert slowest_s < audio_module.CUT_S / 2
    assert not sound.is_alive()
    got.stop_audio()
    for speech, outcome in speeches:
        speech.join(LEEWAY_S)
        assert outcome["response"].msg == "Something is error"


def test_empty_speech_answers_at_once_as_the_robot(got, audio):
    response = got.AUDIO.setAudioTts("", 0)

    assert (response.code, response.msg) == (-1, "parameter is error!")
    assert not audio.is_playing()


# Set and read on the robot: docs/robot-behaviour.md › Audio.
@pytest.mark.parametrize("volume", [75, 33, 1, 0])
def test_volume_set_is_read_back_and_never_muted(got, caplog, volume):
    assert got.get_volume() == [100, False]
    got.set_volume(volume)
    assert got.get_volume() == [volume, False]
    assert warnings(caplog) == []


def test_setting_the_volume_answers_as_the_robot(got):
    response = got.DEVICE.setVolume(50)
    assert (response.code, response.msg, response.volume) == (0, "success", 0)


def test_a_program_starting_leaves_the_volume(got, connect_sdk):
    got.set_volume(40)
    assert connect_sdk().get_volume() == [40, False]
