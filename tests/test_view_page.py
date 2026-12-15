"""The view's page, opened in a browser from a view server: it connects
and draws without an error, and its panel shows the simulation's state,
the robot's camera picture and the warnings.

Checks the page's elements, not what's drawn, which differs from one
renderer to the next. Drives Playwright itself, rather than through
pytest-playwright, whose browser fixture can't skip.

Needs a Chromium that Playwright can start: its own, once
`uv run playwright install chromium` has downloaded it, or
`CHROMIUM_VARIABLE`'s. Where none starts the tests skip, unless
`REQUIRED_VARIABLE` is set.
"""

import logging
import os

import pytest
from playwright.sync_api import Browser, Page, expect, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from ugot_simulator import mecanum
from ugot_simulator.simulation import Snapshot

# Environment variables. Set to anything, a browser that can't start
# fails the tests rather than skipping them, as in CI, where a skip
# would pass unseen.
REQUIRED_VARIABLE = "VIEW_TEST_REQUIRED"
# A Chromium's executable, to start instead of Playwright's own.
CHROMIUM_VARIABLE = "VIEW_TEST_CHROMIUM"
# More arguments for the browser, separated by spaces.
CHROMIUM_ARGS_VARIABLE = "VIEW_TEST_CHROMIUM_ARGS"

# The longest the page may take to show what a test expects, in seconds:
# longer than a page drawing in software on a busy machine takes.
TIMEOUT_S = 10

# Resolves once the page has drawn two more frames, so with every state
# it had received.
_TWO_FRAMES = """() => new Promise((resolve) => {
  requestAnimationFrame(() => requestAnimationFrame(resolve));
})"""

# Run in the page before its own scripts: has `JSON.parse` give the
# `arena` event's message, an object with `arena` and `robot`, wrapped so
# that reading a field it doesn't have logs an error, which fails the
# test. Catches a field renamed in `view_server.arena_message`, or in
# `arena.py`, but not in the view, which would otherwise draw something
# wrong without an error. Symbols, and the `toJSON` that
# `JSON.stringify` looks for, are let through.
_MISSING_FIELDS_LOGGED = """(() => {
  const parse = JSON.parse;
  const checked = (value, path) => {
    if (value === null || typeof value !== 'object') return value;
    return new Proxy(value, {
      get(target, key, receiver) {
        if (typeof key === 'string' && key !== 'toJSON' && !Reflect.has(target, key)) {
          console.error(`the view read ${path}.${key}, which the arena event hasn't`);
        }
        return checked(Reflect.get(target, key, receiver), `${path}.${String(key)}`);
      },
    });
  };
  JSON.parse = (...args) => {
    const value = parse(...args);
    const isArena = value && typeof value === 'object' && 'arena' in value && 'robot' in value;
    return isArena ? checked(value, 'message') : value;
  };
})();"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get(CHROMIUM_VARIABLE) or None,
                args=os.environ.get(CHROMIUM_ARGS_VARIABLE, "").split(),
            )
        except PlaywrightError as error:
            if os.environ.get(REQUIRED_VARIABLE):
                raise
            # The rest of the message is a box around how to install,
            # which this says first, in one line.
            pytest.skip(
                "no browser (for Playwright's own: "
                "uv run playwright install chromium): "
                f"{error.message.splitlines()[0]}"
            )
        expect.set_options(timeout=TIMEOUT_S * 1000)
        yield browser
        browser.close()


@pytest.fixture
def page(browser: Browser, served):
    """Returns the view's page, opened on `served`'s server. After the
    test, fails it if the page logged an error to the console or threw
    an exception nothing caught, up to its next two frames, or read a
    field the `arena` event hasn't (`_MISSING_FIELDS_LOGGED`).
    """
    server, *_ = served
    page = browser.new_page()
    page.add_init_script(_MISSING_FIELDS_LOGGED)
    errors: list[str] = []
    page.on(
        "console",
        lambda message: message.type == "error" and errors.append(message.text),
    )
    page.on("pageerror", lambda error: errors.append(f"uncaught: {error.stack}"))
    page.goto(f"http://127.0.0.1:{server.port}/")
    yield page
    page.evaluate(_TWO_FRAMES)
    page.close()
    assert not errors, "\n".join(errors)


def readings(snapshot: Snapshot) -> dict[str, str]:
    """Returns the text the panel shows for `snapshot`, by its element's
    selector. Requires a heading from -180° to 180°, as the panel shows
    it, and a robot with a distance sensor.
    """
    pose = snapshot.pose
    return {
        "#time": f"{snapshot.time_s:.1f} s",
        "#position": f"x {pose.x_cm:.1f} cm, y {pose.y_cm:.1f} cm",
        "#heading": f"{pose.heading_deg:.1f}°",
        "#distance": f"{snapshot.distance_cm:.1f} cm",
    }


def test_page_connects_and_draws_in_3d(page: Page):
    expect(page.locator("#connection")).to_contain_class("connected")
    expect(page.locator("#no-webgl")).to_be_hidden()
    expect(page.locator("#scene canvas")).to_be_visible()


def test_panel_shows_the_robots_camera_until_unticked(page: Page):
    picture = page.locator("#camera-picture")
    expect(picture).to_be_visible()
    page.wait_for_function(
        "document.getElementById('camera-picture').naturalWidth > 0",
        timeout=TIMEOUT_S * 1000,
    )
    page.locator("#robot-camera").uncheck()
    expect(picture).to_be_hidden()


def test_panel_shows_the_state_as_the_robot_moves(page: Page, served):
    _, simulation, clock, _ = served
    at_start = readings(simulation.snapshot())
    for selector, text in at_start.items():
        expect(page.locator(selector)).to_have_text(text)

    # Every way at once, so that each reading changes.
    simulation.start_move(mecanum.motion(5, 10, 30), 5)
    clock.now_s += 2
    moving = readings(simulation.snapshot())
    for selector, text in moving.items():
        assert text != at_start[selector]
        expect(page.locator(selector)).to_have_text(text)
    for speed in ("5.0 cm/s", "10.0 cm/s", "30.0°/s"):
        expect(page.locator("#doing")).to_contain_text(speed)
    expect(page.locator("#move-left")).to_contain_text("3.0 s")


def test_panel_says_when_the_robot_is_blocked(page: Page, served):
    _, simulation, clock, _ = served
    # Shows the first state has arrived, so `#blocked` is as it says.
    expect(page.locator("#time")).to_have_text("0.0 s")
    expect(page.locator("#blocked")).to_be_hidden()

    simulation.drive(mecanum.motion(0, 50, 0))
    clock.now_s += 5
    assert simulation.snapshot().blocked
    expect(page.locator("#blocked")).to_be_visible()


def test_warnings_are_listed_until_a_program_starts(page: Page, served):
    *_, warning_log = served
    warnings = page.locator("#warnings li:not(.none)")
    skipped_note = page.locator("#skipped-note")
    logger = logging.getLogger("test_view_page")
    logger.addHandler(warning_log)
    try:
        logger.warning("the simulator's")
        expect(warnings).to_have_text(["the simulator's"])
        expect(skipped_note).to_be_hidden()

        logger.warning("a program's", extra={"from_program": True})
        expect(warnings).to_have_text(["the simulator's", "a program's"])
        expect(skipped_note).to_be_visible()

        warning_log.program_started()
        expect(warnings).to_have_text(["the simulator's"])
        expect(skipped_note).to_be_hidden()
    finally:
        logger.removeHandler(warning_log)
