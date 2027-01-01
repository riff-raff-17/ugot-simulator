"""The screen and lights through the SDK, as the robot keeps them
(docs/robot-behaviour.md › Controller).
"""

import logging

import pytest

from ugot_simulator.controller import Controller

RED, GREEN, YELLOW, BLUE = 3, 6, 5, 8


class Clock:
    def __init__(self) -> None:
        self.now_s = 100.0

    def __call__(self) -> float:
        return self.now_s


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def controller(clock) -> Controller:
    return Controller(clock)


@pytest.fixture
def got(start_simulation, connect_sdk, controller):
    start_simulation(controller=controller)
    return connect_sdk()


def screen(controller: Controller) -> dict:
    return controller.message()[1]["screen"]


def lights(controller: Controller) -> dict:
    return controller.message()[1]["lights"]


def text(controller: Controller) -> list[list[tuple[str, str]]]:
    return [
        [(run["text"], run["colour"]) for run in line]
        for line in screen(controller)["lines"]
    ]


def test_text_carries_on_its_line_and_a_newline_follows_its_text(got, controller):
    got.screen_print_text("Hello", 1)
    got.screen_print_text("World", GREEN)
    got.screen_print_text_newline("Next", RED)
    got.screen_print_text("After", YELLOW)

    assert text(controller) == [
        [("Hello", "#ffffff"), ("World", "#00ff00"), ("Next", "#ff0000")],
        [("After", "#ffff00")],
    ]


def test_the_menu_shows_until_a_program_draws(got, controller):
    assert screen(controller)["menu"]
    got.screen_clear()
    assert not screen(controller)["menu"]


def test_a_clear_hides_the_background_until_the_next_text(got, controller):
    got.screen_display_background(RED)
    got.screen_print_text("One", 1)
    got.screen_clear()
    assert screen(controller)["background"] is None
    assert text(controller) == [[]]

    got.screen_print_text("Two", 1)
    assert screen(controller)["background"] == "#ff0000"
    assert text(controller) == [[("Two", "#ffffff")]]


def test_a_background_goes_behind_the_text_already_there(got, controller):
    got.screen_print_text("Under", 1)
    got.screen_display_background(BLUE)

    assert screen(controller)["background"] == "#0000ff"
    assert text(controller) == [[("Under", "#ffffff")]]


def test_text_ends_an_emotion_played_once(got, controller):
    got.screen_display_emotion("Smile")
    assert screen(controller)["emotion"]["name"] == "Smile"

    got.screen_print_text("Hi", 1)
    assert screen(controller)["emotion"] is None


def test_a_loop_outlasts_text_backgrounds_and_clears_until_another_emotion(
    got, controller
):
    got.screen_display_emotion("Blink", True)
    got.screen_display_background(GREEN)
    got.screen_print_text("Hidden", 1)
    got.screen_clear()
    assert screen(controller)["emotion"]["name"] == "Blink"

    got.screen_display_emotion("Smile")
    assert screen(controller)["emotion"] == {
        "name": "Smile",
        "loop": False,
        "age_s": 0.0,
    }


def test_an_unknown_emotion_changes_nothing_and_answers_as_the_robot(got, controller):
    got.screen_display_emotion("Blink", True)
    changes = controller.changes

    response = got.DEVICE.display_emotion("Dance", False)

    assert (response.code, response.msg) == (0, "Ok.")
    assert controller.changes == changes
    assert screen(controller)["emotion"]["name"] == "Blink"


def test_screen_requests_are_answered_as_the_robot_does(got):
    response = got.DEVICE.print_text("Hi", "FFFFFFFF")
    assert (response.code, response.msg) == (0, "success")


def test_an_emotions_age_counts_from_when_it_started(got, controller, clock):
    got.screen_display_emotion("Love", True)
    clock.now_s += 2.5

    assert screen(controller)["emotion"]["age_s"] == 2.5


def test_a_touch_brings_the_menu_back_ending_a_loop_and_the_background(got, controller):
    got.screen_display_background(RED)
    got.screen_print_text("Gone", 1)
    got.screen_display_emotion("Blink", True)

    controller.touch()
    assert screen(controller) == {
        "menu": True,
        "lines": [[]],
        "background": None,
        "emotion": None,
    }

    got.screen_print_text("After", 1)
    assert screen(controller)["background"] is None


def test_a_program_starting_leaves_the_screen_and_lights(got, controller, connect_sdk):
    got.screen_print_text("Kept", 1)
    got.show_light_rgb([0], 255, 0, 0)
    sent = controller.message()

    # Another SDK, as another program: `got.initialize` would drop
    # `got`'s clients, whose cleanup turns the lights off.
    connect_sdk()

    assert controller.message() == sent


def test_light_ids_set_the_robots_sides_and_leave_the_others(got, controller):
    got.show_light_rgb([0], 255, 0, 0)
    got.show_light_rgb([1], 0, 255, 0)
    got.show_light_rgb([2], 0, 0, 255)
    got.show_light_rgb([3], 255, 255, 255)
    got.show_light_rgb([1], 255, 255, 0)

    assert lights(controller)["colours"] == {
        "right": "#ff0000",
        "front": "#ffff00",
        "back": "#0000ff",
        "left": "#ffffff",
    }


def test_setting_a_strip_ends_an_effect_leaving_the_others_steady(
    got, controller, clock
):
    got.show_light_rgb_effect(0, 0, 255, 2)
    clock.now_s += 1
    assert lights(controller)["effect"] == "breathing"
    assert lights(controller)["effect_age_s"] == 1

    got.show_light_rgb([0], 0, 255, 0)

    assert lights(controller)["effect"] == "steady"
    assert lights(controller)["colours"] == {
        "front": "#0000ff",
        "back": "#0000ff",
        "left": "#0000ff",
        "right": "#00ff00",
    }


def test_turning_the_lights_off_is_simulated_without_a_warning(got, controller, caplog):
    got.show_light_rgb_effect(255, 0, 0, 3)
    assert lights(controller)["effect"] == "flashing"
    got.show_light_rgb_effect(0, 255, 0, 0)
    assert lights(controller)["effect"] == "steady"
    got.show_light_rgb_effect(255, 0, 0, 3)
    got.turn_off_lights()

    assert lights(controller)["effect"] == "steady"
    assert set(lights(controller)["colours"].values()) == {"#000000"}
    assert not [r for r in caplog.records if r.levelno == logging.WARNING]


def test_only_the_last_lines_are_kept(controller):
    for line in range(100):
        controller.print_text(str(line), "#ffffff", True)

    lines = text(controller)
    assert lines[-1] == []
    assert lines[-2] == [("99", "#ffffff")]
    assert len(lines) < 20


def test_a_long_line_keeps_its_end(controller):
    for _ in range(1000):
        controller.print_text("0123456789", "#ffffff", False)
    controller.print_text("end", "#ff0000", False)

    [line] = text(controller)
    assert line[0] == ("3456789", "#ffffff")
    assert line[-1] == ("end", "#ff0000")
    assert sum(len(run) for run, _ in line) == 1000
