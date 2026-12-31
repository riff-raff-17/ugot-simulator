"""The view's page, opened in a browser from a view server: it connects
and draws without an error, its panel shows the simulation's state,
the robot's camera picture and the warnings, its editor changes the
arena, and its garage the robot's look, which gives way to the robot
without one when anything about it fails.

Checks the page's elements, not what's drawn, which differs from one
renderer to the next; but for where the panel's camera picture shows a
tag, black on white in any renderer. Drives Playwright itself, rather than through
pytest-playwright, whose browser fixture can't skip.

CI draws in software, several times slower than the sandbox: a test
waits for what the page shows, never for a set time.

Needs a Chromium that Playwright can start: its own, once
`uv run playwright install chromium` has downloaded it, or
`CHROMIUM_VARIABLE`'s. Where none starts the tests skip, unless
`REQUIRED_VARIABLE` is set.
"""

import io
import json
import logging
import math
import os
import random
import threading
import time
from dataclasses import replace

import pytest
from PIL import Image, ImageChops
from playwright.sync_api import Browser, Locator, Page, expect, sync_playwright
from playwright.sync_api import Error as PlaywrightError

from ugot_simulator import camera, mecanum, view_server
from ugot_simulator.arena import (
    MAX_HEIGHT_CM,
    MAX_SIDE_CM,
    POINT_DECIMALS,
    QUARTER_PIECES,
    TRACK_CM,
    Arena,
    Body,
    Face,
    Hand,
    Junction,
    Obstacle,
    Pose,
    Prop,
    Star,
    Text,
    arc_points,
)
from ugot_simulator.arena_file import (
    arena_from_json,
    default_arena,
    default_arena_json,
    load_arena,
)
from ugot_simulator.arm_contact import ArmSolid
from ugot_simulator.block_programs import BLOCKS, EXPRESSIONS, Program, program_for
from ugot_simulator.simulation import STOPPED, Arm, Motion, Simulation, Snapshot

# Drawing in software takes all the CPU there is, so beside other tests
# these would gain nothing, and would delay tests that run in real time.
pytestmark = pytest.mark.serial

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

# The size of every page a test opens, in CSS pixels: smaller than
# Playwright's own, and the size of the notebook frame in
# README.md › Quickstart, which students watch the view in. While
# anything in it changes, the view draws every animation frame, which in
# software costs time with each pixel drawn.
PAGE_SIZE = {"width": 800, "height": 500}
# `TILE_ROOM_PX` in view/editor.js.
EDITOR_ROOM_PX = 80

# Resolves once the page has had two more frames, and so shows every
# state it had received.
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

# Run in the page before its own scripts: has WebGL draw without
# antialiasing, which takes much of each frame's time in software, and
# which no test looks at.
_NO_ANTIALIASING = """(() => {
  const { getContext } = HTMLCanvasElement.prototype;
  HTMLCanvasElement.prototype.getContext = function (type, options) {
    const drawn = type.startsWith('webgl') ? { ...options, antialias: false } : options;
    return getContext.call(this, type, drawn);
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


# Keeps the name of the file of the last arena the page was sent, as
# `arenaFileSent`: `null` for the default arena; and whether it was last
# told that drive mode is on, as `driveModeSent`.
_KEEP_SENT = """(() => {
  const Source = window.EventSource;
  window.EventSource = class extends Source {
    constructor(...args) {
      super(...args);
      this.addEventListener('arena', (event) => {
        window.arenaFileSent = JSON.parse(event.data).file.name;
      });
      this.addEventListener('drive-mode', (event) => {
        window.driveModeSent = JSON.parse(event.data).on;
      });
    }
  };
})()"""


@pytest.fixture
def page(browser: Browser, served):
    """Returns the view's page, opened on `served`'s server. After the
    test, fails it if the page logged an error to the console or threw
    an exception nothing caught, up to its next two frames, or read a
    field the `arena` event hasn't (`_MISSING_FIELDS_LOGGED`).
    """
    server, *_ = served
    page = browser.new_page(viewport=PAGE_SIZE)
    page.add_init_script(_NO_ANTIALIASING)
    page.add_init_script(_MISSING_FIELDS_LOGGED)
    page.add_init_script(_KEEP_SENT)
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
    expect(page.locator("#scene canvas:not(#editor-overlay)")).to_be_visible()


def test_keep_position_box_sets_and_shows_the_simulators_setting(page: Page, served):
    server, *_ = served
    box = page.locator("#keep-position")
    expect(box).to_be_enabled()
    expect(box).not_to_be_checked()

    box.check()
    deadline = time.monotonic() + TIMEOUT_S
    while not server.keep_position.is_set():
        assert time.monotonic() < deadline, "the box's change never arrived"
        time.sleep(0.05)

    # As another page unticking it, at once.
    server.set_keep_position(False)
    expect(box).not_to_be_checked()


def test_model_list_changes_and_shows_the_simulators_model(page: Page, served):
    server, simulation, *_ = served
    models = page.locator("#robot-model")
    expect(models).to_be_enabled()
    expect(models).to_have_value("mecanum")
    # As the no-arm warning and the arm's examples call them.
    expect(models.locator("option")).to_have_text(["Mecanum", "Engineer"])

    models.select_option("engineer")
    deadline = time.monotonic() + TIMEOUT_S
    while simulation.model != "engineer":
        assert time.monotonic() < deadline, "the list's change never arrived"
        time.sleep(0.05)

    # As another page choosing the mecanum.
    server.set_model("mecanum")
    expect(models).to_have_value("mecanum")


def test_model_changed_elsewhere_leaves_what_the_student_is_choosing(
    page: Page, served, tmp_path
):
    server, *_ = served
    for name in ("chosen.json", "other.json"):
        (tmp_path / name).write_text(json.dumps(default_arena_json()), encoding="utf-8")
    choice = page.locator("#arena-file")
    choice.focus()
    expect(choice.locator("option")).to_have_count(3)
    choice.select_option("chosen.json")
    page.locator("#delete-arena").click()
    question = page.locator("#delete-arena-question")
    expect(question).to_be_visible()

    server.set_model("engineer")
    expect(page.locator("#robot-model")).to_have_value("engineer")
    page.evaluate(_TWO_FRAMES)
    expect(choice).to_have_value("chosen.json")
    expect(question).to_be_visible()


# Returns whether anything is drawn in the panel's camera picture.
_PICTURE_DRAWN = """() => {
  const picture = document.getElementById('camera-picture');
  const { data } = picture.getContext('2d')
    .getImageData(0, 0, picture.width, picture.height);
  for (let i = 3; i < data.length; i += 4) if (data[i] !== 0) return true;
  return false;
}"""

_CLEAR_PICTURE = """() => {
  const picture = document.getElementById('camera-picture');
  picture.getContext('2d').clearRect(0, 0, picture.width, picture.height);
}"""


def keep_drawing(served) -> None:
    """Has the view draw every frame, by the lights breathing, as it draws
    only what changes.
    """
    server, *_ = served
    server.controller.set_effect(0x00FF00, "breathing")


def picture_stays_blank(page: Page) -> bool:
    """Returns whether the panel's camera picture, cleared, is still blank
    once the page has drawn two more frames. Requires the view to be
    drawing meanwhile, as `keep_drawing` or the editor has it.
    """
    page.evaluate(_CLEAR_PICTURE)
    page.evaluate(_TWO_FRAMES)
    return not page.evaluate(_PICTURE_DRAWN)


def test_panel_shows_the_robots_camera_until_folded(page: Page, served):
    keep_drawing(served)
    picture = page.locator("#camera-picture")
    expect(picture).to_be_visible()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    page.locator("#camera-section summary").click()
    expect(picture).to_be_hidden()
    assert picture_stays_blank(page)


def test_camera_picture_isnt_drawn_with_the_panel_closed(page: Page, served):
    keep_drawing(served)
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    toggle = page.locator("#toggle-panel")
    toggle.click()
    expect(page.locator("#panel")).to_be_hidden()
    assert picture_stays_blank(page)
    toggle.click()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)


# Run in the page before its own scripts: counts what WebGL draws, in
# `window.draws`.
_COUNT_DRAWS = """(() => {
  window.draws = 0;
  for (const name of ['drawArrays', 'drawElements']) {
    const draw = WebGL2RenderingContext.prototype[name];
    WebGL2RenderingContext.prototype[name] = function (...args) {
      window.draws += 1;
      return draw.apply(this, args);
    };
  }
})();"""

# Resolves to whether the page goes 5 frames without WebGL drawing, within
# the time given, in ms, and sets `window.draws` to 0.
_STOPS_DRAWING = """async (timeoutMs) => {
  const deadline = performance.now() + timeoutMs;
  let still = 0;
  while (still < 5 && performance.now() < deadline) {
    window.draws = 0;
    await new Promise(requestAnimationFrame);
    await new Promise(requestAnimationFrame);
    still = window.draws === 0 ? still + 1 : 0;
  }
  return still === 5;
}"""


def open_counting_draws(page: Page) -> None:
    """Opens the page again with `window.draws`, once it has drawn the
    robot.
    """
    page.add_init_script(_COUNT_DRAWS)
    page.reload()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)


def expect_drawn(page: Page) -> None:
    """Waits until the view has drawn since `window.draws` was last 0."""
    page.wait_for_function("window.draws > 0", timeout=TIMEOUT_S * 1000)


def expect_drawing_stops(page: Page) -> None:
    assert page.evaluate(_STOPS_DRAWING, TIMEOUT_S * 1000)


@pytest.mark.ci_seconds(10)
def test_view_is_drawn_when_what_it_shows_changes_and_only_then(page: Page, served):
    server, simulation, clock, _ = served
    open_counting_draws(page)
    canvas = page.locator("#scene canvas:not(#editor-overlay)")

    def move() -> None:
        simulation.start_move(mecanum.motion(0, 10, 0), 1)
        clock.now_s += 1

    changes = {
        "the robot moves": move,
        "the beam is hidden": page.locator("#beam").uncheck,
        "the cards' labels are hidden": page.locator("#card-labels").uncheck,
        "the trail is hidden": page.locator("#trail").uncheck,
        "the trail is shown": page.locator("#trail").check,
        "the trail is cleared": page.locator("#clear-trail").click,
        "the camera's picture is folded": page.locator("#camera-section summary").click,
        "the camera's picture is unfolded": page.locator(
            "#camera-section summary"
        ).click,
        "the lights are lit": lambda: server.controller.set_lights({"front": 0x0000FF}),
        "the screen is filled": lambda: server.controller.show_background("#ff0000"),
        "the view is from above": page.locator("[data-camera=top]").click,
        "the view follows the robot": page.locator("[data-camera=follow]").click,
        "the robot moves, followed": move,
        "the robot goes back to its start": simulation.reset,
        "the arena changes": lambda: simulation.use_arena(replace(simulation.arena)),
        "the model changes": lambda: server.set_model("engineer"),
        "the window's size changes": lambda: page.set_viewport_size(
            {**PAGE_SIZE, "height": PAGE_SIZE["height"] - 20}
        ),
        "the browser gives the graphics back": lambda: canvas.evaluate(
            """async (canvas) => {
              const context = canvas.getContext('webgl2').getExtension('WEBGL_lose_context');
              const lost = new Promise((resolve) => {
                canvas.addEventListener('webglcontextlost', resolve, { once: true });
              });
              context.loseContext();
              await lost;
              // Restoring it has to wait for that event's handlers to end.
              setTimeout(() => context.restoreContext(), 0);
            }"""
        ),
    }
    for name, change in changes.items():
        assert page.evaluate(_STOPS_DRAWING, TIMEOUT_S * 1000), f"before {name}"
        change()
        try:
            expect_drawn(page)
        except PlaywrightError as error:
            raise AssertionError(f"not drawn when {name}") from error
    expect_drawing_stops(page)


def test_view_goes_on_drawing_while_lights_breathe_and_a_sound_plays(
    page: Page, served
):
    server, *_ = served
    open_counting_draws(page)
    for start, stop in (
        (
            lambda: server.controller.set_effect(0x00FF00, "breathing"),
            lambda: server.controller.set_effect(0x00FF00, "steady"),
        ),
        (lambda: server.audio.play("tone", "C5-1-4", 60), server.audio.stop),
    ):
        expect_drawing_stops(page)
        start()
        expect_drawn(page)
        for _ in range(3):
            page.evaluate("window.draws = 0")
            expect_drawn(page)
        stop()
    expect_drawing_stops(page)


def test_view_is_drawn_when_a_cards_picture_loads_late(page: Page, served):
    _, simulation, *_ = served
    held = []
    page.route("**/card-picture*", held.append)
    open_counting_draws(page)
    # Those of the default arena's cards, and this one's, which isn't
    # among them.
    simulation.use_arena(
        arena_from_json(
            {
                "width_cm": 100,
                "depth_cm": 80,
                "start": {"x_cm": 50, "y_cm": 30},
                "cards": [{"hand": "7", "x_cm": 50, "y_cm": 79.85, "facing_deg": 180}],
            }
        )
    )
    deadline = time.monotonic() + TIMEOUT_S
    while not any("hand=7" in route.request.url for route in held):
        assert time.monotonic() < deadline, "the card's picture was never asked for"
        page.evaluate(_TWO_FRAMES)
    expect_drawing_stops(page)
    for route in held:
        route.continue_()
    expect_drawn(page)


def test_camera_picture_left_showing_has_the_shadows_of_the_last_change(
    page: Page, served
):
    """The robot camera's pass draws with the shadows of the view's last
    frame, so once more after a change. The robot's own shadow shows in
    its picture, and jumps with it back to its start.
    """
    _, simulation, clock, _ = served
    open_counting_draws(page)
    simulation.start_move(mecanum.motion(0, 10, 0), 1)
    clock.now_s += 1
    expect_drawn(page)
    expect_drawing_stops(page)
    simulation.reset()
    expect_drawn(page)
    expect_drawing_stops(page)
    picture = "() => document.getElementById('camera-picture').toDataURL()"
    left = page.evaluate(picture)
    # Drawn afresh: hidden and shown again.
    page.evaluate(_CLEAR_PICTURE)
    for _ in range(2):
        page.locator("#camera-section summary").click()
        page.evaluate(_TWO_FRAMES)
    expect_drawing_stops(page)
    assert page.evaluate(picture) == left


# Run in the page before its own scripts: holds back every animation
# frame until `window.framesHeld` is set to false, as a page loading
# slowly may not draw until the arena and states have arrived.
_HOLD_FRAMES = """(() => {
  const request = window.requestAnimationFrame.bind(window);
  window.framesHeld = true;
  window.requestAnimationFrame = (callback) => request(function held(time) {
    if (window.framesHeld) request(held);
    else callback(time);
  });
})();"""


def test_first_frame_after_the_arena_and_state_draws_without_webgl_errors(
    browser: Browser, served
):
    """The page's first frame can come after the arena and the robot are
    there, as when it loads slowly: the robot camera's pass then draws
    before anything else has. The page fixture's frames always come
    first, so this test opens its own.
    """
    server, simulation, *_ = served
    page = browser.new_page(viewport=PAGE_SIZE)
    page.add_init_script(_HOLD_FRAMES)
    messages: list[str] = []
    page.on("console", lambda message: messages.append(message.text))
    page.on("pageerror", lambda error: messages.append(f"uncaught: {error.stack}"))
    page.goto(f"http://127.0.0.1:{server.port}/")
    # The panel shows states as they arrive, frames or not.
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    page.evaluate("window.framesHeld = false")
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    page.evaluate(_TWO_FRAMES)
    page.close()
    # WebGL's own messages, which some browsers log as warnings, not
    # errors, and three.js's; not others a software renderer may log.
    assert [
        message
        for message in messages
        if "GL_INVALID" in message
        or "WebGL: INVALID" in message
        or message.startswith(("THREE.", "uncaught:"))
    ] == []


# Returns the least box, `[left, top, right, bottom]` in the panel camera
# picture's pixels, that holds every pixel darker than `DARK` inside
# `area`, a box of the same form; and the picture's width.
_DARK_BOX = """([left, top, right, bottom]) => {
  const DARK = 80;
  const picture = document.getElementById('camera-picture');
  const { data } = picture.getContext('2d')
    .getImageData(0, 0, picture.width, picture.height);
  let box = null;
  for (let y = Math.max(0, top); y < Math.min(picture.height, bottom); y++) {
    for (let x = Math.max(0, left); x < Math.min(picture.width, right); x++) {
      const i = 4 * (y * picture.width + x);
      if (Math.max(data[i], data[i + 1], data[i + 2]) >= DARK) continue;
      box = box
        ? [Math.min(box[0], x), Math.min(box[1], y), Math.max(box[2], x + 1),
          Math.max(box[3], y + 1)]
        : [x, y, x + 1, y + 1];
    }
  }
  return { box, width: picture.width };
}"""


def test_camera_picture_shows_a_tag_where_the_simulators_camera_does(
    page: Page, served
):
    """The view's camera, drawn by three.js, against camera.py's, which
    draws the pictures programs get: a tag's black square falls in the
    same place in both.
    """
    _, simulation, *_ = served
    # A card on the far wall, about 40 cm ahead of the robot's camera.
    arena = arena_from_json(
        {
            "width_cm": 100,
            "depth_cm": 80,
            "start": {"x_cm": 50, "y_cm": 30},
            "cards": [{"tag_id": 0, "x_cm": 50, "y_cm": 79.85, "facing_deg": 180}],
        }
    )
    simulation.use_arena(arena)
    # The new arena's state, which the stream sends after its arena.
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    page.evaluate(_TWO_FRAMES)
    corners = [
        camera.where_shown(arena.start, mecanum.CAMERA, corner)
        for corner in camera.tag_square(arena.cards[0])
    ]
    xs, ys = zip(*corners, strict=True)
    expected = (min(xs), min(ys), max(xs), max(ys))

    width = page.evaluate(_DARK_BOX, [0, 0, 0, 0])["width"]
    scale = width / camera.WIDTH_PX
    margin_px = 10  # Around the square, where it's looked for.
    area = [
        round(expected[0] * scale) - margin_px,
        round(expected[1] * scale) - margin_px,
        round(expected[2] * scale) + margin_px,
        round(expected[3] * scale) + margin_px,
    ]
    found = page.evaluate(_DARK_BOX, area)["box"]
    assert found is not None
    # Each edge within 2 of the picture's pixels, for its edges' smoothing.
    assert found == [pytest.approx(edge * scale, abs=2) for edge in expected]


def test_camera_picture_shows_a_face_card_where_the_simulators_camera_does(
    page: Page, served
):
    """As for a tag: the dark of person B's hair, brows and eyes, from the
    picture the view server serves, falls in the same place in the
    view's camera as in camera.py's (ADR-0032).
    """
    _, simulation, *_ = served
    arena = arena_from_json(
        {
            "width_cm": 100,
            "depth_cm": 80,
            "start": {"x_cm": 50, "y_cm": 30},
            "cards": [
                {
                    "face": "B",
                    "x_cm": 50,
                    "y_cm": 79.85,
                    "facing_deg": 180,
                    "face_cm": 10,
                }
            ],
        }
    )
    simulation.use_arena(arena)
    # The new arena's state, which the stream sends after its arena.
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    page.evaluate(_TWO_FRAMES)
    picture = camera.draw(arena, arena.start, mecanum.CAMERA)
    # As `_DARK_BOX` finds it.
    dark = Image.eval(picture, lambda value: 255 if value < 80 else 0)
    red, green, blue = dark.split()
    expected = ImageChops.multiply(ImageChops.multiply(red, green), blue).getbbox()
    assert expected is not None

    width = page.evaluate(_DARK_BOX, [0, 0, 0, 0])["width"]
    scale = width / camera.WIDTH_PX
    margin_px = 10
    area = [
        round(expected[0] * scale) - margin_px,
        round(expected[1] * scale) - margin_px,
        round(expected[2] * scale) + margin_px,
        round(expected[3] * scale) + margin_px,
    ]
    # Once the arena and the picture have come.
    page.wait_for_function(f"(area) => ({_DARK_BOX})(area).box !== null", arg=area)
    page.evaluate(_TWO_FRAMES)
    found = page.evaluate(_DARK_BOX, area)["box"]
    # Each edge within 3 of the picture's pixels, for the picture's
    # filtering as well as its edges' smoothing.
    assert found == [pytest.approx(edge * scale, abs=3) for edge in expected]


def test_card_picture_that_failed_to_load_is_asked_for_again(page: Page, served):
    _, simulation, *_ = served
    asked = []

    def answer(route) -> None:
        asked.append(route.request.url)
        if len(asked) == 1:
            # No picture, as from a simulator stopped partway.
            route.fulfill(status=200, content_type="image/png", body=b"")
        else:
            route.continue_()

    page.route("**/card-picture*", answer)
    # Set on a page just opened, the route can miss a request made soon
    # after (#199).
    page.reload()
    arena = arena_from_json(
        {
            "width_cm": 100,
            "depth_cm": 80,
            "start": {"x_cm": 50, "y_cm": 30},
            "cards": [{"face": "B", "x_cm": 50, "y_cm": 79.85, "facing_deg": 180}],
        }
    )
    simulation.use_arena(arena)
    page.wait_for_function(
        "performance.getEntriesByType('resource').some((e) => e.name.includes('card-picture'))",
        timeout=TIMEOUT_S * 1000,
    )
    assert len(asked) == 1
    # The same arena again, as when it's saved.
    simulation.use_arena(replace(arena))
    page.wait_for_function(
        "performance.getEntriesByType('resource').filter((e) => e.name.includes('card-picture')).length === 2",
        timeout=TIMEOUT_S * 1000,
    )
    assert asked == [asked[0]] * 2


# Run in the page before its own scripts: adds up the bytes WebGL takes
# into its buffers, in `window.bufferBytes`.
_COUNT_BUFFER_BYTES = """(() => {
  window.bufferBytes = 0;
  const gl = WebGL2RenderingContext.prototype;
  const part = gl.bufferSubData;
  gl.bufferSubData = function (target, offset, data, from, length) {
    window.bufferBytes += length ? length * data.BYTES_PER_ELEMENT : data.byteLength;
    return part.apply(this, arguments);
  };
  const whole = gl.bufferData;
  gl.bufferData = function (target, data) {
    if (data?.byteLength) window.bufferBytes += data.byteLength;
    return whole.apply(this, arguments);
  };
})();"""


def test_trail_is_sent_to_the_graphics_card_only_as_it_grows(page: Page, served):
    _, simulation, clock, _ = served
    page.add_init_script(_COUNT_BUFFER_BYTES)
    page.reload()
    position = page.locator("#position")
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])
    page.evaluate(_TWO_FRAMES)

    # Still, at its start: nothing of the trail has changed.
    page.evaluate("window.bufferBytes = 0")
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.bufferBytes") == 0

    simulation.start_move(mecanum.motion(0, 10, 0), 5)
    clock.now_s += 2
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])
    page.evaluate(_TWO_FRAMES)
    # What it grew by, and not the whole of what it can hold.
    assert 0 < page.evaluate("window.bufferBytes") < 100_000


def scene_picture(page: Page) -> Image.Image:
    """Returns what the 3D view shows, once the page has drawn two more
    frames.
    """
    page.evaluate(_TWO_FRAMES)
    picture = page.locator("#scene canvas:not(#editor-overlay)").screenshot()
    return Image.open(io.BytesIO(picture)).convert("RGB")


def test_trail_is_cleared_when_the_simulator_restarts_whatever_its_clock_reads(
    page: Page, served
):
    """The page reconnects to a simulator started again with the same
    arena, which has run for longer than the last one had: its states'
    times never go back.
    """
    server, simulation, clock, _ = served
    position = page.locator("#position")
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])
    at_start = scene_picture(page)

    simulation.start_move(mecanum.motion(0, 10, 0), 5)
    clock.now_s += 5
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])
    page.evaluate(_TWO_FRAMES)
    server.close()
    expect(page.locator("#connection")).not_to_contain_class("connected")

    restarted = mecanum.simulation(default_arena(), clock)
    clock.now_s += 10
    again = view_server.ViewServer(
        "127.0.0.1",
        server.port,
        restarted,
        view_server.WarningLog(),
        default_arena_json(),
        None,
        server.arena_folder,
    )
    again.start()
    try:
        expect(page.locator("#time")).to_have_text(
            readings(restarted.snapshot())["#time"]
        )
        assert ImageChops.difference(at_start, scene_picture(page)).getbbox() is None
    finally:
        again.close()


# Run in the page before its own scripts: has `setHidden` hide the page
# or show it, as switching tabs does, as a headless browser shows them all.
_SET_HIDDEN = """window.setHidden = (hidden) => {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
  document.dispatchEvent(new Event('visibilitychange'));
}"""


@pytest.mark.ci_seconds(10)
def test_buttons_work_however_many_tabs_are_open(browser: Browser, served, monkeypatch):
    """Each tab opened in front of the last, after going back round those
    already open.
    """
    server, simulation, clock, _ = served
    streams: set[int] = set()
    stream = view_server._Handler._stream

    def counted(handler):
        streams.add(id(handler))
        try:
            stream(handler)
        finally:
            streams.discard(id(handler))

    monkeypatch.setattr(view_server._Handler, "_stream", counted)
    # The tabs of one browser: each `browser.new_page` is one of its own.
    context = browser.new_context(viewport=PAGE_SIZE)
    context.add_init_script(_NO_ANTIALIASING)
    context.add_init_script(_SET_HIDDEN)
    tabs: list[Page] = []
    try:
        for _ in range(8):
            for tab in tabs:
                tab.evaluate("setHidden(false)")
                tab.evaluate("setHidden(true)")
            tab = context.new_page()
            tab.goto(f"http://127.0.0.1:{server.port}/")
            expect(tab.locator("#connection")).to_contain_class("connected")
            tab.evaluate("setHidden(true)")
            tabs.append(tab)
        tab.evaluate("setHidden(false)")

        started = simulation.snapshot().start_id
        tab.locator("#start-again").click()
        deadline = time.monotonic() + TIMEOUT_S
        while simulation.snapshot().start_id == started or len(streams) > 4:
            assert time.monotonic() < deadline, f"not answered: {len(streams)} streams"
            time.sleep(0.05)

        # The first tab connects again once it's shown.
        connection = tabs[0].locator("#connection")
        expect(connection).not_to_contain_class("connected")
        tab.evaluate("setHidden(true)")
        clock.now_s += 5
        tabs[0].evaluate("setHidden(false)")
        expect(connection).to_contain_class("connected")
        expect(tabs[0].locator("#time")).to_have_text(
            readings(simulation.snapshot())["#time"]
        )
    finally:
        context.close()


def test_hidden_tab_keeps_its_trail_until_it_gives_up_its_stream(page: Page, served):
    _, simulation, clock, _ = served
    page.evaluate(_SET_HIDDEN)
    position = page.locator("#position")
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])

    def drive() -> None:
        simulation.start_move(mecanum.motion(0, 10, 0), 2)
        clock.now_s += 2

    def others_shown(count: int) -> None:
        page.evaluate(
            """(count) => {
              const tabs = new BroadcastChannel('ugot-simulator.view-shown');
              for (let i = 0; i < count; i += 1) tabs.postMessage(`tab ${i}`);
            }""",
            count,
        )

    def is_trail_shown() -> bool:
        """Clears the trail too."""
        before = scene_picture(page)
        page.locator("#clear-trail").click()
        return ImageChops.difference(before, scene_picture(page)).getbbox() is not None

    page.evaluate("setHidden(true)")
    others_shown(2)
    drive()
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])
    page.evaluate("setHidden(false)")
    assert is_trail_shown()

    page.evaluate("setHidden(true)")
    others_shown(3)
    expect(page.locator("#connection")).not_to_contain_class("connected")
    drive()
    page.evaluate("setHidden(false)")
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])
    assert not is_trail_shown()


# Keeps, in `window.trailPoses`, where the trail has been drawn to.
_LOG_TRAIL_POSES = (
    "  _moveTo(pose) {\n",
    "  _moveTo(pose) {\n    (window.trailPoses ??= []).push([pose.x, pose.z]);\n",
)


def change_trails(page: Page, old: str, new: str) -> None:
    """Has `page` load trails.js with `old`, which it has once, as `new`."""

    def changed(route):
        # With Windows' line endings, where Git checks files out with them.
        body = route.fetch().text().replace("\r\n", "\n")
        assert body.count(old) == 1
        route.fulfill(body=body.replace(old, new), content_type="text/javascript")

    page.route("**/trails.js", changed)
    page.reload()


def test_trail_never_goes_back_while_the_robot_drives_on(page: Page, served):
    """The trail is given both the states the robot reaches and where it's
    drawn between them. Given a state late, it would go back to it,
    leaving marks on the way.
    """
    _, simulation, clock, _ = served
    change_trails(page, *_LOG_TRAIL_POSES)
    position = page.locator("#position")
    simulation.start_move(mecanum.motion(0, 40, 0), 2)
    for _ in range(8):
        clock.now_s += 0.2
        expect(position).to_have_text(readings(simulation.snapshot())["#position"])
        page.evaluate(_TWO_FRAMES)
    along = [z for _, z in page.evaluate("window.trailPoses")]
    assert along[-1] < along[0]
    assert along == sorted(along, reverse=True)


# In the page: `each(measure)` returns what `measure(trail, name)` does
# for a new trail for each of `TRAILS`, by name; and `corners(trail)`, the
# corners of each mark a trail draws on the mat, each `[x, y, z]`, leaving
# out any shrunk to a point.
_TRAILS = """
  const THREE = await import('three');
  const { Trail, TRAILS } = await import('./trails.js');
  const camera = new THREE.PerspectiveCamera();
  camera.position.set(0, 80, 80);
  camera.lookAt(0, 0, 0);
  const corners = (trail) => {
    const { attributes, drawRange } = trail.object.children[0].geometry;
    const marks = [];
    for (let i = drawRange.start; i < drawRange.start + drawRange.count; i += 6) {
      const first = (i / 6) * 12;
      const mark = [0, 3, 6, 9].map((corner) => (
        [...attributes.position.array.slice(first + corner, first + corner + 3)]));
      if (new Set(mark.map(String)).size > 1) marks.push(mark);
    }
    return marks;
  };
  const each = (measure) => Object.fromEntries(Object.keys(TRAILS).map((name) => {
    const trail = new Trail();
    const measured = measure(trail, name);
    trail.dispose();
    return [name, measured];
  }));
"""


def test_trail_drawn_again_in_another_look_is_as_if_driven_in_it(page: Page, served):
    """As when the garage closes: straight on, round a bend, sideways, and
    on the spot.
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    same = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          const drive = (trail) => {{
            const pose = {{ x: 0, z: 0, heading: 0 }};
            const on = (count, ahead, right, turn) => {{
              for (let i = 0; i < count; i++) {{
                pose.heading += turn;
                pose.x += Math.cos(pose.heading) * right - Math.sin(pose.heading) * ahead;
                pose.z -= Math.sin(pose.heading) * right + Math.cos(pose.heading) * ahead;
                trail.add({{ ...pose }});
              }}
            }};
            on(20, 2, 0, 0);
            on(20, 2, 0, 0.08);
            on(20, 0, 2, 0);
            on(20, 0, 0, 0.1);
          }};
          return each((trail, name) => {{
            trail.setLook(name, shape);
            drive(trail);
            const again = new Trail();
            drive(again);
            again.setLook(name, shape);
            // Where each mark is, and which part of the picture it shows.
            const [live, redrawn] = [trail, again].map((drawn) => {{
              const {{ attributes, drawRange }} = drawn.object.children[0].geometry;
              const uvs = attributes.uv.array.slice(0, (drawRange.count / 6) * 8);
              return JSON.stringify([corners(drawn), [...uvs]]);
            }});
            again.dispose();
            return live.length > 1000 && live === redrawn;
          }});
        }}""",
        shape,
    )
    assert same and all(same.values()), same


def test_trail_keeps_up_with_the_robot_after_dropping_its_oldest_marks(
    page: Page, served
):
    """Far enough for every trail to run out of room, more than once."""
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    result = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          const length = 240_000;
          return each((trail, name) => {{
            trail.setLook(name, shape);
            for (let i = 0; i <= length; i += 20) trail.add({{ x: 0, z: -i, heading: 0 }});
            const along = corners(trail).map((mark) => mark.reduce((sum, [, , z]) => sum + z, 0) / 4);
            const behind = Math.min(...along) + length;
            const longest = Math.max(...along.slice(1).map((z, i) => Math.abs(z - along[i])));
            return {{ behind, longest, count: along.length }};
          }});
        }}""",
        shape,
    )
    for name, trail in result.items():
        assert trail["count"] > 1000, name
        # The last mark is under the robot, and none is far from the next.
        assert abs(trail["behind"]) < shape["length_cm"], name
        assert trail["longest"] < 2 * shape["length_cm"], name


def test_marks_beyond_the_garages_rolling_road_are_not_drawn(page: Page, served):
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    farthest = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          return each((trail, name) => {{
            trail.setLook(name, shape);
            for (let i = 0; i <= 200; i++) {{
              trail.add({{ x: 0, z: -i, heading: 0 }});
              trail.hideBeyond(45 - i);
            }}
            const nearest = corners(trail).map((mark) => Math.min(...mark.map(([, , z]) => z)));
            return Math.max(...nearest) + 200;
          }});
        }}""",
        shape,
    )
    # Not so near that there's none on the road.
    assert all(30 < z <= 45 for z in farthest.values()), farthest


def test_garages_rolling_road_always_has_its_trail_to_the_end(page: Page, served):
    """However long it rolls: the trail there has little room, and drops
    its oldest marks each time it's full.
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    shortest, end = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          const {{ ROAD }} = await import('./garage.js');
          const end = ROAD.back - ROAD.lip.depth;
          const shortest = Object.fromEntries(Object.keys(TRAILS).map((name) => {{
            const trail = new Trail(ROAD.mostQuads);
            trail.setLook(name, shape);
            let shortest = Infinity;
            for (let i = 0; i <= 3000; i++) {{
              trail.add({{ x: 0, z: -i, heading: 0 }});
              trail.hideBeyond(end - i);
              if (i < 100 || i % 5 !== 0) continue;
              const back = Math.max(...corners(trail).flat().map(([, , z]) => z));
              shortest = Math.min(shortest, back + i);
            }}
            trail.dispose();
            return [name, shortest];
          }}));
          return [shortest, end];
        }}""",
        shape,
    )
    # As some marks have gaps between them, or scatter.
    assert all(back > end - 2 for back in shortest.values()), (shortest, end)


def test_lively_trails_die_down_once_the_robot_stops(page: Page, served):
    """To the marks that stay, which are drawn first, with nothing left to
    draw again (ADR-0038).
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    result = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          return each((trail, name) => {{
            trail.setLook(name, shape);
            for (let i = 0; i <= 40; i++) {{
              trail.follow({{ x: 0, z: -i, heading: 0 }}, 10 + i / 40, camera);
            }}
            const lively = () => trail.object.children.slice(1)
              .map(({{ geometry }}) => geometry.drawRange.count);
            const driven = lively();
            trail.follow({{ x: 0, z: -40, heading: 0 }}, 13, camera);
            const after = lively();
            trail.changed = false;
            trail.follow({{ x: 0, z: -40, heading: 0 }}, 13.1, camera);
            return {{ driven, after, changed: trail.changed }};
          }});
        }}""",
        shape,
    )
    lively = {name for name, trail in result.items() if trail["driven"]}
    assert lively == {"paws", "equaliser", "fire", "afterimage", "hex", "coolant"}
    for name, trail in result.items():
        assert all(count > 0 for count in trail["driven"]), name
        assert not any(trail["after"]), name
        assert not trail["changed"], name


@pytest.mark.parametrize("motion", ["no-preference", "reduce"])
def test_fire_flickers_unless_less_motion_is_asked_for(page: Page, served, motion: str):
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    page.emulate_media(reduced_motion=motion)
    flickers = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          const trail = new Trail();
          trail.setLook('fire', shape);
          for (let i = 0; i <= 20; i++) {{
            trail.follow({{ x: 0, z: -i, heading: 0 }}, 10 + i / 40, camera);
          }}
          // Which of the flames in the picture each one shows.
          const shown = (nowS) => {{
            trail.follow({{ x: 0, z: -20, heading: 0 }}, nowS, camera);
            const {{ attributes, drawRange }} = trail.object.children[1].geometry;
            return String(attributes.uv.array.slice(0, (drawRange.count / 6) * 8));
          }};
          const flickers = shown(10.6) !== shown(10.9);
          trail.dispose();
          return flickers;
        }}""",
        shape,
    )
    assert flickers == (motion == "no-preference")


@pytest.mark.parametrize("motion", ["no-preference", "reduce"])
def test_other_lively_trails_are_calm_when_less_motion_is_asked_for(
    page: Page, served, motion: str
):
    """The prints don't bounce, the bars don't leap, the ghosts don't crumble,
    the tiles don't jump as they light, and the coolant doesn't fly or shrink.
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    page.emulate_media(reduced_motion=motion)
    moving = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          // Whether `attribute` of the marks that don't stay differs
          // between `ages`, in seconds since the robot stopped.
          const differs = (name, attribute, ages) => {{
            const trail = new Trail();
            trail.setLook(name, shape);
            for (let i = 0; i <= 30; i++) {{
              trail.follow({{ x: 0, z: -i, heading: 0 }}, 10 + i / 300, camera);
            }}
            const [before, after] = ages.map((ageS) => {{
              trail.follow({{ x: 0, z: -30, heading: 0 }}, 10.1 + ageS, camera);
              const {{ attributes, drawRange }} = trail.object.children[1].geometry;
              const {{ array, itemSize }} = attributes[attribute];
              return String(array.slice(0, (drawRange.count / 6) * 4 * itemSize));
            }});
            trail.dispose();
            if (!before) throw new Error(`${{name}} shows nothing`);
            return before !== after;
          }};
          return {{
            paws: differs('paws', 'position', [0.02, 0.5]),
            equaliser: differs('equaliser', 'position', [0.02, 0.5]),
            afterimage: differs('afterimage', 'uv', [0.05, 0.8]),
            hex: differs('hex', 'position', [0.02, 0.5]),
            coolant: differs('coolant', 'position', [0.02, 0.5]),
          }};
        }}""",
        shape,
    )
    assert moving == dict.fromkeys(moving, motion == "no-preference")


def test_no_trail_could_be_taken_for_a_tracks_tape(page: Page, served):
    """None has a patch near black and nearly as wide as tape, as it's
    driven or once it has died down (ADR-0038).
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    widest = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          const [side, pxPerCm] = [70, 8];
          const above = new THREE.OrthographicCamera(-side / 2, side / 2, side / 2, -side / 2, 1, 100);
          above.position.set(0, 50, 0);
          above.up.set(0, 0, -1);
          above.lookAt(0, 0, 0);
          const px = side * pxPerCm;
          const renderer = new THREE.WebGLRenderer();
          renderer.setSize(px, px, false);
          const scene = new THREE.Scene();
          scene.background = new THREE.Color('#f4f1e8');
          const canvas = document.createElement('canvas');
          canvas.width = canvas.height = px;
          const context = canvas.getContext('2d', {{ willReadFrequently: true }});
          // Returns how wide, in cm, the largest square near black is.
          const widestDark = () => {{
            renderer.render(scene, above);
            context.drawImage(renderer.domElement, 0, 0);
            const {{ data }} = context.getImageData(0, 0, px, px);
            let widest = 0;
            // For each pixel, the largest dark square that ends there.
            let last = new Array(px + 1).fill(0);
            for (let y = 0; y < px; y++) {{
              const row = [0];
              for (let x = 0; x < px; x++) {{
                const at = 4 * (y * px + x);
                const dark = Math.max(data[at], data[at + 1], data[at + 2]) < 100;
                row.push(dark ? 1 + Math.min(row[x], last[x], last[x + 1]) : 0);
                widest = Math.max(widest, row[x + 1]);
              }}
              last = row;
            }}
            return widest / pxPerCm;
          }};
          const result = each((trail, name) => {{
            trail.setLook(name, shape);
            scene.add(trail.object);
            for (let i = 0; i <= 50; i++) {{
              trail.follow({{ x: 0, z: 25 - i, heading: 0 }}, 10 + i / 40, above);
            }}
            const driven = widestDark();
            trail.follow({{ x: 0, z: -25, heading: 0 }}, 14, above);
            const after = widestDark();
            scene.remove(trail.object);
            return [driven, after];
          }});
          // What it would find, had a trail tape in it.
          const tape = new THREE.Mesh(
            new THREE.PlaneGeometry(2, 40), new THREE.MeshBasicMaterial({{ color: '#222222' }}));
          tape.rotation.x = -Math.PI / 2;
          scene.add(tape);
          result.tape = [widestDark()];
          renderer.dispose();
          return result;
        }}""",
        shape,
    )
    assert widest.pop("tape") == [pytest.approx(TRACK_CM, abs=0.3)]
    assert all(width < 1 for each in widest.values() for width in each), widest


def test_trail_that_fails_gives_way_to_the_classic_one(page: Page, served):
    _, simulation, clock, _ = served
    warnings = warnings_logged(page)
    page.add_init_script(
        f"localStorage.setItem({json.dumps(LOOK_KEY)}, "
        f"{json.dumps(json.dumps({'trail': 'paws'}))})"
    )
    start = "function flatCorners(x, z, heading, size) {\n"
    change_trails(page, start, f"{start}  throw new Error('a mark failed');\n")
    expect(page.locator("#open-garage")).to_be_visible()
    position = page.locator("#position")
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])
    page.evaluate(_TWO_FRAMES)
    simulation.start_move(mecanum.motion(0, 20, 0), 2)
    clock.now_s += 1
    expect(position).to_have_text(readings(simulation.snapshot())["#position"])
    page.evaluate(_TWO_FRAMES)
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    assert [text for text in warnings if "it is the classic one" in text]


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


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_panel_says_what_the_arm_is_against(page: Page, served):
    _, simulation, clock, _ = served
    box = Obstacle(100, 130, 30, 20, 12)
    simulation.use_arena(Arena(200, 200, 15, (box,), Pose(100, 100, 0)))
    simulation.turn_joints_to({1: -80}, 1)
    clock.now_s += 1
    blocked = page.locator("#blocked")
    expect(blocked).to_have_text("The arm is against a box")
    expect(blocked).to_be_visible()

    simulation.turn_joints_to({1: 90}, 1)
    clock.now_s += 1
    expect(blocked).to_be_hidden()
    simulation.drive(mecanum.motion(0, 50, 0))
    clock.now_s += 5
    expect(blocked).to_have_text("Pushing against a wall, a box, a ball or a cube")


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


def test_button_over_the_view_counts_the_warnings_and_shows_them(page: Page, served):
    *_, warning_log = served
    button = page.locator("#show-warnings")
    logger = logging.getLogger("test_view_page")
    logger.addHandler(warning_log)
    # Too short to show the warnings without scrolling.
    page.set_viewport_size({"width": PAGE_SIZE["width"], "height": 400})
    try:
        expect(button).to_be_hidden()
        logger.warning("one", extra={"from_program": True})
        expect(button).to_have_text("1 warning")
        logger.warning("two", extra={"from_program": True})
        expect(button).to_have_text("2 warnings")

        page.locator("#toggle-panel").click()
        expect(page.locator("#panel")).to_be_hidden()
        button.click()
        expect(page.locator("#warnings li").first).to_be_in_viewport()

        start_editing(page)
        expect(button).to_be_hidden()
        page.locator("#editor-done").click()
        expect(button).to_be_visible()

        warning_log.program_started()
        expect(button).to_be_hidden()
    finally:
        logger.removeHandler(warning_log)


def test_many_warnings_scroll_in_a_box_of_their_own(page: Page, served):
    *_, warning_log = served
    logger = logging.getLogger("test_view_page")
    logger.addHandler(warning_log)
    try:
        for number in range(40):
            logger.warning(f"warning {number}")
    finally:
        logger.removeHandler(warning_log)
    warnings = page.locator("#warnings")
    expect(warnings.locator("li")).to_have_count(40)
    panel = page.locator("#panel")
    scrolls = "(element) => element.scrollHeight > element.clientHeight"

    page.set_viewport_size({"width": PAGE_SIZE["width"], "height": 2000})
    page.evaluate(_TWO_FRAMES)
    assert warnings.evaluate(scrolls)
    assert not panel.evaluate(scrolls)

    page.set_viewport_size(PAGE_SIZE)
    page.evaluate(_TWO_FRAMES)
    assert panel.evaluate(scrolls)
    assert warnings.evaluate("(warnings) => warnings.clientHeight") >= 100


# Returns the colour, `[r, g, b]`, at the middle of the panel's screen.
_SCREEN_MIDDLE = """() => {
  const screen = document.getElementById('screen');
  const pixel = screen.getContext('2d')
    .getImageData(screen.width / 2, screen.height / 2, 1, 1).data;
  return [pixel[0], pixel[1], pixel[2]];
}"""


def test_screen_shows_what_was_under_an_emotion_once_it_ends(page: Page, served):
    server, *_ = served
    # The lights stay steady: moving ones have the screen drawn all along.
    assert server.controller.message()[1]["lights"]["effect"] == "steady"
    server.controller.show_background("#ff0000")
    red = f"({_SCREEN_MIDDLE})().join() === '255,0,0'"
    page.wait_for_function(red, timeout=TIMEOUT_S * 1000)
    server.controller.play_emotion("Blink", False)
    page.wait_for_function(f"!({red})", timeout=TIMEOUT_S * 1000)
    page.wait_for_function(red, timeout=TIMEOUT_S * 1000)


def test_clicking_the_screen_touches_it(page: Page, served):
    server, *_ = served
    server.controller.print_text("Hi", "#ffffff", False)
    screen = page.locator("#screen")
    expect(screen).to_contain_class("touchable")
    expect(screen).to_have_attribute("title", "Click to reset the screen")

    screen.click()
    deadline = time.monotonic() + TIMEOUT_S
    while not server.controller.message()[1]["screen"]["menu"]:
        assert time.monotonic() < deadline, "the touch never arrived"
        time.sleep(0.05)


def test_panel_names_what_plays_until_it_ends(page: Page, served):
    server, *_ = served
    sound = page.locator("#sound-name")
    expect(sound).to_have_text("Silent")

    server.audio.play("tone", "C5-1-4", 60)
    expect(sound).to_have_text("Tone C5, ¼ beat")
    server.audio.play("speech", "Hello there", 60, heard_after_s=60)
    expect(sound).to_have_text("Saying “Hello there”")
    expect(page.locator("#sound")).to_contain_class("quiet")

    server.audio.stop()
    expect(sound).to_have_text("Silent")


def test_warnings_stay_listed_when_the_arena_changes(page: Page, served):
    _, simulation, _, warning_log = served
    warnings = page.locator("#warnings li:not(.none)")
    logger = logging.getLogger("test_view_page")
    logger.addHandler(warning_log)
    try:
        logger.warning("the simulator's")
        logger.warning("a program's", extra={"from_program": True})
        expect(warnings).to_have_text(["the simulator's", "a program's"])

        simulation.use_arena(
            arena_from_json(
                {"width_cm": 100, "depth_cm": 80, "start": {"x_cm": 50, "y_cm": 30}}
            )
        )
        # The new arena's state, which the stream sends after its arena.
        expect(page.locator("#position")).to_have_text(
            readings(simulation.snapshot())["#position"]
        )
        expect(warnings).to_have_text(["the simulator's", "a program's"])
        expect(page.locator("#skipped-note")).to_be_visible()
    finally:
        logger.removeHandler(warning_log)


def on_page(page: Page, arena: Arena, x_cm: float, y_cm: float) -> tuple[float, float]:
    """Returns where the arena's point (`x_cm`, `y_cm`) is on the page,
    seen by the top-down camera before it's zoomed or moved: framed as
    `View._frameTop` in view/view.js frames it while editing, the arena
    and a margin as large as fits, centred.
    """
    box = page.locator("#scene canvas:not(#editor-overlay)").bounding_box()
    width_left, depth_left = (
        1 - 2 * EDITOR_ROOM_PX / box[side] for side in ("width", "height")
    )
    half_width = max(0.55 * arena.width_cm + 2, arena.width_cm / 2 / width_left)
    half_depth = max(0.55 * arena.depth_cm + 2, arena.depth_cm / 2 / depth_left)
    half_height = max(half_depth, half_width / (box["width"] / box["height"]))
    px_per_cm = box["height"] / (2 * half_height)
    return (
        box["x"] + box["width"] / 2 + (x_cm - arena.width_cm / 2) * px_per_cm,
        box["y"] + box["height"] / 2 - (y_cm - arena.depth_cm / 2) * px_per_cm,
    )


def use_arena_file(page: Page, name: str) -> None:
    """Chooses the arena file `name` in the page's list, which uses it, and
    waits until the page has its arena.
    """
    page.locator("#arena-file").select_option(name)
    page.wait_for_function(
        "(name) => window.arenaFileSent === name", arg=name, timeout=TIMEOUT_S * 1000
    )


def start_editing(page: Page) -> None:
    page.locator("#edit-arena").click()
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#watching")).to_be_hidden()
    # The first check's answer.
    expect(page.locator("#editor-problems")).to_contain_text("None")


def test_camera_picture_isnt_drawn_while_editing(page: Page):
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    start_editing(page)
    assert picture_stays_blank(page)

    page.locator("#editor-done").click()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)


# Run in the page before its own scripts: counts the shaders WebGL
# compiles, in `window.shadersCompiled`.
_COUNT_SHADER_COMPILES = """(() => {
  window.shadersCompiled = 0;
  for (const context of [WebGLRenderingContext, WebGL2RenderingContext]) {
    const compile = context.prototype.compileShader;
    context.prototype.compileShader = function (shader) {
      window.shadersCompiled += 1;
      return compile.call(this, shader);
    };
  }
})();"""


def test_arena_redrawn_while_editing_compiles_no_shaders_again(page: Page):
    page.add_init_script(_COUNT_SHADER_COMPILES)
    page.reload()
    start_editing(page)
    page.evaluate(_TWO_FRAMES)
    compiled = page.evaluate("window.shadersCompiled")

    width = page.locator("#editor-width")
    width.fill("10")
    width.dispatch_event("change")
    expect(page.locator("#editor-problems")).not_to_contain_text("None")
    width.fill("300")
    width.dispatch_event("change")
    expect(page.locator("#editor-problems")).to_contain_text("None")
    # three.js compiles a shader when it first draws with it.
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.shadersCompiled") == compiled


# Run in the page before its own scripts: lists the width of each canvas
# WebGL takes a texture from, in `window.canvasesUploaded`.
_LIST_CANVAS_UPLOADS = """(() => {
  window.canvasesUploaded = [];
  for (const context of [WebGLRenderingContext, WebGL2RenderingContext]) {
    for (const name of ['texImage2D', 'texSubImage2D']) {
      const upload = context.prototype[name];
      context.prototype[name] = function (...args) {
        const source = args.find((arg) => arg instanceof HTMLCanvasElement);
        if (source) window.canvasesUploaded.push(source.width);
        return upload.apply(this, args);
      };
    }
  }
})();"""


def test_mat_is_drawn_again_only_when_its_size_or_tracks_change(page: Page):
    page.add_init_script(_LIST_CANVAS_UPLOADS)
    page.reload()
    start_editing(page)
    page.evaluate(_TWO_FRAMES)
    uploaded = page.evaluate("window.canvasesUploaded")
    # The mat's picture is the widest canvas, the arena's width at
    # arena.js's `MAT_PX_PER_CM`.
    mat_px = max(uploaded)
    px_per_cm = mat_px / default_arena().width_cm

    walls = page.locator("#editor-wall-height")
    walls.fill("20")
    walls.dispatch_event("change")
    width = page.locator("#editor-width")
    width.fill("310")
    width.dispatch_event("change")
    # The first change is checked at once, and drawn before the second.
    wider_px = round(310 * px_per_cm)
    page.wait_for_function(
        f"window.canvasesUploaded.includes({wider_px})", timeout=TIMEOUT_S * 1000
    )
    page.evaluate(_TWO_FRAMES)
    new = page.evaluate("window.canvasesUploaded")[len(uploaded) :]
    assert [px for px in new if px >= mat_px] == [wider_px]

    # The same size, with no tracks.
    page.locator("#editor-empty").click()
    page.wait_for_function(
        f"window.canvasesUploaded.filter((px) => px === {wider_px}).length === 2",
        timeout=TIMEOUT_S * 1000,
    )


# Run in the page before editing: keeps the arena drawn last, a group
# `buildArena` in view/arena.js returns, as `arenaGroup`, and counts them
# in `arenasDrawn`.
_KEEP_ARENA_GROUP = """async () => {
  const { Object3D } = await import('three');
  const add = Object3D.prototype.add;
  window.arenasDrawn = 0;
  Object3D.prototype.add = function (...objects) {
    for (const object of objects) {
      if (!object.userData.obstacles) continue;
      window.arenaGroup = object;
      window.arenasDrawn += 1;
    }
    return add.apply(this, objects);
  };
}"""

# Has each answer to a check wait, from now on, until the function added
# for it to `heldAnswers` is called.
_HOLD_CHECK_ANSWERS = """() => {
  const { fetch } = window;
  window.heldAnswers = [];
  window.fetch = async (url, options) => {
    const response = await fetch(url, options);
    if (url === 'arena/check') {
      await new Promise((resolve) => window.heldAnswers.push(resolve));
    }
    return response;
  };
}"""

# Resolves to where the 3D view has the left and right sides of the
# arena's first box, in cm along x from the arena's middle.
_FIRST_BOX_SIDES = """async () => {
  const { Box3 } = await import('three');
  const { min, max } = new Box3().setFromObject(window.arenaGroup.userData.obstacles[0]);
  return [min.x, max.x];
}"""


def test_dragged_box_keeps_up_with_the_draft_while_checks_are_answered_late(
    page: Page, served
):
    _, simulation, *_ = served
    arena = simulation.arena
    page.evaluate(_KEEP_ARENA_GROUP)
    start_editing(page)
    # Its right side is taken hold of only once it's chosen.
    page.mouse.click(*on_page(page, arena, 35, 210))
    page.wait_for_function("window.arenasDrawn > 0", timeout=TIMEOUT_S * 1000)
    page.evaluate(_HOLD_CHECK_ANSWERS)

    def sides() -> list[float]:
        middle = arena.width_cm / 2
        return [x + middle for x in page.evaluate(_FIRST_BOX_SIDES)]

    # From x = 50, which moves the box's middle and widens it.
    page.mouse.move(*on_page(page, arena, 50, 210))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 60, 210))
    page.wait_for_function("window.heldAnswers.length === 1", timeout=TIMEOUT_S * 1000)
    assert sides() == pytest.approx([20, 60])
    page.mouse.move(*on_page(page, arena, 70, 210))
    assert sides() == pytest.approx([20, 70])

    # The answer about the box as it was at 60.
    drawn = page.evaluate("window.arenasDrawn")
    page.evaluate("window.heldAnswers[0]()")
    page.wait_for_function(
        "(drawn) => window.arenasDrawn > drawn", arg=drawn, timeout=TIMEOUT_S * 1000
    )
    assert sides() == pytest.approx([20, 70])
    page.mouse.up()


@pytest.mark.parametrize(
    ("field", "most"),
    [
        ("#editor-width", MAX_SIDE_CM),
        ("#editor-depth", MAX_SIDE_CM),
        ("#editor-wall-height", MAX_HEIGHT_CM),
    ],
)
def test_arena_is_kept_to_the_sizes_it_can_have(page: Page, field: str, most: float):
    start_editing(page)
    size = page.locator(field)
    problems = page.locator("#editor-problems")
    size.fill("1e300")
    size.press("Enter")
    expect(size).to_have_value(f"{most:g}")
    expect(problems).to_contain_text("None: the simulator can use this arena.")
    page.evaluate(_TWO_FRAMES)

    size.fill("-5")
    size.press("Enter")
    expect(size).to_have_value("1")
    page.evaluate(_TWO_FRAMES)

    page.locator("#editor-undo").click()
    expect(size).to_have_value(f"{most:g}")
    expect(problems).to_contain_text("None: the simulator can use this arena.")


def test_editor_shows_the_simulators_problems_and_saves_only_without_them(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("#editor-name").fill("maze")
    page.locator("[data-tool=box]").click()
    # Onto the default arena's 2nd box, at (265, 30).
    page.mouse.move(*on_page(page, arena, 240, 20))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 260, 30), steps=5)
    page.mouse.up()

    problems = page.locator("#editor-problems li")
    expect(problems).to_have_text(["Box 2 overlaps Box 3"])
    expect(page.locator("#editor-save-new")).to_be_disabled()

    page.keyboard.press("Control+z")
    expect(problems).to_have_text(["None: the simulator can use this arena."])
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved to maze.json")
    saved, _ = load_arena(tmp_path / "maze.json")
    assert simulation.arena == saved
    # Saved to that file from then on: no name to give, unless saving as
    # another.
    expect(page.locator("#editor-name")).to_be_hidden()
    expect(page.locator("#editor-save")).to_have_text("Saved")

    page.locator("#editor-done").click()
    expect(page.locator("#watching")).to_be_visible()


def test_track_drawn_from_another_tracks_straight_piece_joins_it_there(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=track]").click()
    # Partway along the default arena's straight track, from (150, 20) to
    # (150, 50), then away from it.
    for point in ((150, 30), (200, 30)):
        page.mouse.click(*on_page(page, arena, *point))
    page.keyboard.press("Escape")
    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("joined")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")

    assert Junction(150, 30, 3) in simulation.arena.junctions()


def test_delete_while_drawing_a_track_takes_back_its_last_point(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=track]").click()
    for point in ((20, 80), (20, 140)):
        page.mouse.click(*on_page(page, arena, *point))
    # Takes back the track's second point, and so the track, and draws on
    # from its first.
    page.keyboard.press("Delete")
    page.mouse.click(*on_page(page, arena, 60, 80))
    page.keyboard.press("Escape")
    page.locator("#editor-name").fill("tracks")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")

    assert simulation.arena.tracks[-1].points == ((20, 80), (60, 80))
    assert len(simulation.arena.tracks) == len(default_arena().tracks) + 1


def test_things_chosen_together_move_and_delete_together(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    title = page.locator("#editor-selected-title")
    # Across the default arena's 2nd box, at (265, 30), and its 4th prop,
    # a cube at (190, 25), from empty floor.
    page.mouse.move(*on_page(page, arena, 180, 10))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 290, 50), steps=5)
    page.mouse.up()
    expect(title).to_have_text("2 things chosen")
    page.keyboard.down("Shift")
    page.mouse.click(*on_page(page, arena, 125, 203))  # The 1st prop, a ball.
    page.keyboard.up("Shift")
    expect(title).to_have_text("3 things chosen")

    # By the box, 30 cm up the arena.
    page.mouse.move(*on_page(page, arena, 265, 30))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 265, 60), steps=5)
    page.mouse.up()
    page.locator("#editor-name").fill("moved")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    moved = simulation.arena
    assert moved.obstacles[1].y_cm == 60
    assert moved.props[3].y_cm == 55
    assert moved.props[0].y_cm == 233
    assert moved.obstacles[0] == arena.obstacles[0]

    page.keyboard.press("Delete")
    expect(title).to_be_hidden()
    page.locator("#editor-save").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.obstacles == arena.obstacles[:1]
    assert simulation.arena.props == (arena.props[1], arena.props[2])


def test_box_is_pasted_beside_itself_or_at_the_pointer(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    title = page.locator("#editor-selected-title")
    page.mouse.click(*on_page(page, arena, 35, 210))  # The 1st box.
    page.keyboard.press("Control+c")
    # Each clear of the one before, as the pointer hasn't moved.
    page.keyboard.press("Control+v")
    expect(title).to_have_text("Box 3")
    page.keyboard.press("Control+v")
    expect(title).to_have_text("Box 4")
    # Undone and pasted again, it's back in the same place.
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+v")
    expect(title).to_have_text("Box 4")
    expect(page.locator("#editor-problems")).to_contain_text("None")

    # Whatever the tool, what's pasted can then be dragged.
    page.locator("[data-tool=star]").click()
    page.mouse.move(*on_page(page, arena, 46, 101))
    page.keyboard.press("Control+v")
    expect(title).to_have_text("Box 5")
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 46, 71), steps=5)
    page.mouse.up()
    page.locator("#editor-name").fill("pasted")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    box = arena.obstacles[0]
    pasted = tuple(
        replace(box, x_cm=x, y_cm=y) for x, y in ((70, 210), (105, 210), (45, 70))
    )
    assert simulation.arena.obstacles == (*arena.obstacles, *pasted)
    assert simulation.arena.stars == ()


def test_pastes_fill_the_floor_that_is_free_without_overlapping(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    # Room for a box and its gap 4 times across and 3 up, but for the
    # robot in the corner, which takes one place.
    small = {
        "width_cm": 100,
        "depth_cm": 75,
        "start": {"x_cm": 85, "y_cm": 15, "heading_deg": 0},
        "obstacles": [
            {"x_cm": 10, "y_cm": 65, "width_cm": 20, "depth_cm": 20, "height_cm": 9}
        ],
    }
    (tmp_path / "small.json").write_text(json.dumps(small), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "small.json")
    start_editing(page)
    title = page.locator("#editor-selected-title")
    problems = page.locator("#editor-problems")
    page.mouse.click(*on_page(page, simulation.arena, 10, 65))
    page.keyboard.press("Control+c")
    for number in range(2, 12):
        page.keyboard.press("Control+v")
        expect(title).to_have_text(f"Box {number}")
    expect(problems).to_contain_text("None")
    page.locator("#editor-save").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    places = [(box.x_cm, box.y_cm) for box in simulation.arena.obstacles]
    # The row it's in first, then on down.
    assert places[:4] == [(10, 65), (35, 65), (60, 65), (85, 65)]
    assert set(places) == {(x, y) for x in (10, 35, 60, 85) for y in (65, 40, 15)} - {
        (85, 15)
    }

    # With none free, it's still pasted, and is a problem.
    page.keyboard.press("Control+v")
    expect(title).to_have_text("Box 12")
    expect(problems).to_contain_text("overlaps")


def test_things_pasted_together_keep_their_places_and_get_unused_tags(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    things = {
        "width_cm": 300,
        "depth_cm": 200,
        "start": {"x_cm": 250, "y_cm": 30},
        "cards": [
            {"tag_id": 0, "x_cm": 52, "y_cm": 50, "facing_deg": 0},
            {"tag_id": 1, "x_cm": 280, "y_cm": 150, "facing_deg": 90},
        ],
        "tracks": [
            {"points": [[30, 80], [60, 80], {"centre": [60, 100], "turn_deg": 90}]}
        ],
    }
    empty = {key: things[key] for key in ("width_cm", "depth_cm", "start")}
    for name, value in (("things.json", things), ("empty.json", empty)):
        (tmp_path / name).write_text(json.dumps(value), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "things.json")
    arena = simulation.arena
    start_editing(page)
    title = page.locator("#editor-selected-title")
    page.mouse.move(*on_page(page, arena, 15, 30))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 95, 115), steps=5)
    page.mouse.up()
    expect(title).to_have_text("2 things chosen")
    page.keyboard.press("Control+c")
    page.mouse.move(*on_page(page, arena, 150, 150))
    page.keyboard.press("Control+v")
    expect(title).to_have_text("2 things chosen")
    expect(page.locator("#editor-problems")).to_contain_text("None")

    # Both go, and come back, in one step each.
    page.keyboard.press("Control+z")
    expect(page.locator("#editor-undo")).to_be_disabled()
    page.keyboard.press("Control+y")
    page.locator("#editor-save").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    first, _, card = simulation.arena.cards
    assert card.picture.tag_id == 2
    dx, dy = card.x_cm - first.x_cm, card.y_cm - first.y_cm
    # By the grid's 5 cm steps.
    assert dx > 0 and dy > 0 and dx % 5 == 0 and dy % 5 == 0
    track, pasted = simulation.arena.tracks
    assert list(pasted.points) == [
        pytest.approx((x + dx, y + dy), abs=0.011) for x, y in track.points
    ]

    # Into another arena, where the tag's ID is free.
    page.locator("#editor-done").click()
    use_arena_file(page, "empty.json")
    start_editing(page)
    page.mouse.move(*on_page(page, arena, 100, 100))
    page.keyboard.press("Control+v")
    expect(title).to_have_text("2 things chosen")
    page.locator("#editor-save").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert [card.picture.tag_id for card in simulation.arena.cards] == [2]
    assert len(simulation.arena.tracks) == 1


def test_copy_and_paste_keys_in_a_field_are_the_fields(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    page.mouse.click(*on_page(page, simulation.arena, 35, 210))  # The 1st box.
    page.keyboard.press("Control+c")
    chosen_field(page, "Height").focus()
    page.keyboard.press("Control+v")
    page.evaluate(_TWO_FRAMES)
    expect(page.locator("#editor-selected-title")).to_have_text("Box 1")
    expect(page.locator("#editor-undo")).to_be_disabled()


def test_track_chosen_with_other_things_moves_with_them_pulling_its_joins(
    page: Page, served
):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    title = page.locator("#editor-selected-title")
    # The default arena's loop, by its straight right side, from (220, 80)
    # to (220, 150), and its 3rd prop, a ball at (110, 25).
    page.mouse.click(*on_page(page, arena, 220, 115))
    expect(title).to_have_text("Track 1")
    page.keyboard.down("Shift")
    page.mouse.click(*on_page(page, arena, 110, 25))
    page.keyboard.up("Shift")
    expect(title).to_have_text("2 things chosen")

    # By the loop, 10 cm up the arena.
    page.mouse.move(*on_page(page, arena, 220, 115))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 220, 125), steps=5)
    page.mouse.up()
    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("moved")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")

    moved = simulation.arena
    # Curves and all: their points are the simulator's, from their centres.
    assert list(moved.tracks[0].points) == [
        pytest.approx((x, y + 10), abs=0.011) for x, y in arena.tracks[0].points
    ]
    assert moved.props[2].y_cm == 35
    # The tracks that join the loop, at (150, 50), (125, 180) and
    # (175, 180), still do, at their other ends where they were.
    assert moved.tracks[1].points == ((150, 20), (150, 60), (150, 140))
    assert moved.tracks[2].points == ((150, 140), (125, 190))
    assert moved.tracks[3].points == ((150, 140), (175, 190))
    junctions = moved.junctions()
    assert Junction(150, 60, 4) in junctions
    assert Junction(125, 190, 3) in junctions
    assert Junction(175, 190, 3) in junctions


def test_drag_across_the_floor_chooses_only_tracks_wholly_inside(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    # Around the default arena's two short tracks, from (150, 140) to
    # (125, 180) and (175, 180), which the loop and the track up the
    # middle, each partly inside, join there.
    page.mouse.move(*on_page(page, arena, 115, 135))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 185, 185), steps=5)
    page.mouse.up()
    expect(page.locator("#editor-selected-title")).to_have_text("2 things chosen")

    page.keyboard.press("Delete")
    page.locator("#editor-name").fill("deleted")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.tracks == arena.tracks[:2]


def test_chosen_things_fields_keep_the_focus_and_what_is_typed(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    title = page.locator("#editor-selected-title")
    fields = page.locator("#editor-selected input")
    page.mouse.click(*on_page(page, arena, 35, 210))  # The 1st box.
    expect(title).to_have_text("Box 1")

    fields.nth(0).fill("40")
    # On to y, which is still there to type into: Backspace is the
    # field's, not Delete's.
    page.keyboard.press("Tab")
    expect(fields.nth(1)).to_be_focused()
    page.keyboard.press("Backspace")
    expect(title).to_have_text("Box 1")
    fields.nth(1).fill("200")
    page.keyboard.press("Enter")
    expect(fields.nth(1)).to_be_focused()
    # Typed, then the box clicked rather than Enter pressed.
    fields.nth(4).fill("50")
    page.mouse.click(*on_page(page, arena, 40, 200))

    page.locator("#editor-name").fill("typed")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    box = simulation.arena.obstacles[0]
    assert (box.x_cm, box.y_cm, box.height_cm) == (40, 200, 50)


def chosen_field(page: Page, label: str):
    """Returns the field, of what's chosen, whose label has `label`."""
    field = page.locator("#editor-selected label.field", has_text=label)
    return field.locator("select, input, textarea")


def test_adding_goes_back_to_select_once_shift_is_not_held(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    tool = page.locator("[data-tool][aria-pressed=true]")
    title = page.locator("#editor-selected-title")
    for name, x_cm, added in (
        ("box", 40, "Box 3"),
        ("prop", 70, "Prop"),
        ("star", 100, "Star 1"),
        ("card", 130, "Card 5"),
    ):
        page.locator(f"[data-tool={name}]").click()
        page.mouse.click(*on_page(page, arena, x_cm, 120))
        expect(tool).to_have_text("Select")
        expect(title).to_contain_text(added)

    # Pressed again, the card is moved, not joined by another.
    page.mouse.move(*on_page(page, arena, 130, 120))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 130, 140), steps=5)
    page.mouse.up()
    expect(title).to_have_text("Card 5")

    page.locator("[data-tool=card]").click()
    page.keyboard.down("Shift")
    for x_cm, added in ((160, "Card 6"), (190, "Card 7")):
        page.mouse.click(*on_page(page, arena, x_cm, 120))
        expect(tool).to_have_text("Card")
        expect(title).to_have_text(added)
    page.keyboard.up("Shift")
    expect(tool).to_have_text("Select")
    expect(title).to_have_text("Card 7")

    page.locator("#editor-name").fill("added")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert len(simulation.arena.cards) == len(arena.cards) + 3
    moved = simulation.arena.cards[4]
    assert (moved.x_cm, moved.y_cm) == (130, 140)


def test_escape_ends_walls_then_goes_back_to_select(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    tool = page.locator("[data-tool][aria-pressed=true]")
    page.locator("[data-tool=wall]").click()
    for point in ((20, 100), (70, 100)):
        page.mouse.click(*on_page(page, arena, *point))
    page.keyboard.press("Escape")
    expect(tool).to_have_text("Wall")
    page.keyboard.press("Escape")
    expect(tool).to_have_text("Select")
    expect(page.locator("#editor-selected-title")).to_have_text("Wall 3")


def test_escape_leaves_the_prop_tool_from_its_lists(page: Page, served):
    start_editing(page)
    tool = page.locator("[data-tool][aria-pressed=true]")
    for prop_list in ("#editor-prop-shape", "#editor-prop-colour"):
        page.locator("[data-tool=prop]").click()
        page.locator(prop_list).focus()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Escape")
        expect(tool).to_have_text("Select")


def test_card_is_placed_and_what_it_shows_set_in_its_fields(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, simulation.arena, 60, 120))
    expect(page.locator("#editor-selected-title")).to_have_text("Card 5")
    expect(chosen_field(page, "Tag ID")).to_have_value("4")

    chosen_field(page, "Shows").select_option("face")
    chosen_field(page, "Person").select_option("B")
    chosen_field(page, "Emotion").select_option("happy")
    chosen_field(page, "Mask").select_option("worn")
    chosen_field(page, "Facing").select_option("90")
    face_width = chosen_field(page, "Face width")
    face_width.fill("8")
    face_width.dispatch_event("change")

    page.locator("#editor-name").fill("faces")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    card = simulation.arena.cards[4]
    assert (card.x_cm, card.y_cm, card.facing_deg) == (60, 120, 90)
    assert card.picture == Face("B", "happy", "worn", 8)


def test_chosen_cards_picture_follows_its_fields_and_undo(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, simulation.arena, 60, 120))
    preview = page.locator("#editor-selected .preview")
    picture = preview.locator("img")

    def expect_picture(query: str) -> None:
        expect(picture).to_have_attribute("src", f"card-picture?{query}")
        page.wait_for_function(
            "() => document.querySelector('#editor-selected .preview img').naturalWidth",
            timeout=TIMEOUT_S * 1000,
        )

    expect_picture("tag_id=4")
    # A tag's and text's have no others to choose from by picture.
    expect(page.locator("button.preview")).to_have_count(0)
    chosen_field(page, "Tag ID").select_option("7")
    expect_picture("tag_id=7")
    chosen_field(page, "Shows").select_option("text")
    lines = chosen_field(page, "Lines")
    lines.fill("Turn left\nat 3")
    lines.dispatch_event("change")
    expect_picture("text=Turn+left&text=at+3")
    chosen_field(page, "Shows").select_option("face")
    expect_picture("face=A&emotion=calm&mask=none")
    chosen_field(page, "Mask").select_option("under the nose")
    expect_picture("face=A&emotion=calm&mask=under+the+nose")
    page.locator("#editor-undo").click()
    expect_picture("face=A&emotion=calm&mask=none")


def open_chooser(page: Page, arena: Arena, shows: str) -> Locator:
    """Adds a card at (60, 120) showing `shows`, and returns the chooser,
    opened for it.
    """
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, arena, 60, 120))
    chosen_field(page, "Shows").select_option(shows)
    page.locator("button.preview").click()
    chooser = page.locator("#card-chooser")
    expect(chooser).to_be_visible()
    return chooser


def test_card_shows_what_is_chosen_by_picture(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    chooser = open_chooser(page, simulation.arena, "face")
    pressed = chooser.locator("[aria-pressed=true]")
    # What the new card leaves out is pressed as its default.
    expect(pressed).to_have_text(["A", "calm", "none"])
    chooser.get_by_role("button", name="surprised").click()
    chooser.get_by_role("button", name="C", exact=True).click()
    expect(pressed).to_have_text(["C", "surprised", "none"])
    expect(chosen_field(page, "Emotion")).to_have_value("surprised")
    # Each picture is the card as it is now, but for its own choice.
    expect(chooser.get_by_role("button", name="worn").locator("img")).to_have_attribute(
        "src", "card-picture?face=C&emotion=surprised&mask=worn"
    )
    page.locator("#editor-undo").click()
    expect(pressed).to_have_text(["A", "surprised", "none"])

    page.locator("#editor-name").fill("chosen")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.cards[4].picture == Face("A", "surprised", "none", 5)


def test_leaving_the_chooser_keeps_the_card_chosen_and_adds_nothing(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    # Held, so that the Card tool stays on.
    page.keyboard.down("Shift")
    chooser = open_chooser(page, arena, "hand")
    page.keyboard.press("Escape")
    expect(chooser).to_be_hidden()
    expect(page.locator("#editor-selected-title")).to_have_text("Card 5")

    # A press beside it, with the Card tool, which would add a card.
    page.locator("button.preview").click()
    beside = (4, PAGE_SIZE["height"] - 4)
    page.mouse.click(*beside)
    expect(chooser).to_be_hidden()
    expect(page.locator("#editor-selected-title")).to_have_text("Card 5")
    # The next does.
    page.mouse.click(*beside)
    expect(page.locator("#editor-selected-title")).to_have_text("Card 6")
    page.keyboard.up("Shift")

    # Its card no longer chosen: a tool that adds things leaves none.
    chosen_field(page, "Shows").select_option("body")
    page.locator("button.preview").click()
    page.locator("[data-tool=select]").click()
    expect(chooser).to_be_visible()
    page.locator("[data-tool=box]").click()
    expect(chooser).to_be_hidden()


def test_clicking_a_cards_picture_on_the_floor_plan_chooses_it(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    title = page.locator("#editor-selected-title")
    # Behind the card on the right wall, outside the arena.
    [index] = [i for i, card in enumerate(arena.cards) if card.facing_deg == 90]
    card = arena.cards[index]
    x, y = on_page(page, arena, card.x_cm, card.y_cm)
    page.mouse.click(x + 25, y)
    expect(title).to_have_text(f"Card {index + 1}")

    page.mouse.click(*on_page(page, arena, 20, 20))
    expect(title).to_be_hidden()
    page.locator("#editor-pictures-shown").uncheck()
    page.mouse.click(x + 25, y)
    expect(title).to_be_hidden()


# Resolves to `spreadTiles`' answer for each of `cases`, as
# `[wanted, bounds]`, with each of `wanted` as `[x, y, across, width, height]`.
_SPREAD = """async (cases) => {
  const { spreadTiles } = await import('./editor.js');
  return cases.map(([wanted, bounds]) => spreadTiles(
    wanted.map(([x, y, across, ...size]) => ({ x, y, across, size })), bounds));
}"""
# Bounds, of x and of y, that keep nothing in.
_NO_BOUNDS = [[-1e6, 1e6]] * 2


def test_card_pictures_never_cover_each_other_and_move_no_more_than_they_must(
    page: Page,
):
    rng = random.Random(16)
    crowds = [
        [
            [rng.uniform(0, 400), rng.uniform(0, 300), rng.random() < 0.5]
            for _ in range(count)
        ]
        for count in (2, 5, 20, 60)
        for _ in range(10)
    ]
    # Clear of each other; a pair on a wall across; three on a wall down,
    # listed out of order; and all at one place.
    apart = [[0, 0, True], [48, 0, True], [0, 48, False]]
    pair = [[100, 0, True], [130, 0, True]]
    three = [[0, 160, False], [0, 100, False], [0, 130, False]]
    heap = [[50, 50, i % 2 == 0] for i in range(30)]
    wanted = [
        [[*tile, 48, 48] for tile in case]
        for case in (apart, pair, three, heap, *crowds)
    ]
    spread = page.evaluate(_SPREAD, [[case, _NO_BOUNDS] for case in wanted])

    assert spread[0] == [[0, 0], [48, 0], [0, 48]]
    assert spread[1] == [[91, 0], [139, 0]]
    assert spread[2] == [[0, 178], [0, 82], [0, 130]]
    for middles in spread:
        for i, (x, y) in enumerate(middles):
            for other_x, other_y in middles[:i]:
                assert max(abs(x - other_x), abs(y - other_y)) > 48 - 0.001


def test_cards_tiles_of_different_sizes_never_cover_each_other(page: Page):
    rng = random.Random(16)
    crowds = [
        [
            [
                rng.uniform(0, 400),
                rng.uniform(0, 300),
                rng.random() < 0.5,
                rng.uniform(30, 70),
                rng.choice([18, 62]),
            ]
            for _ in range(count)
        ]
        for count in (5, 20, 60)
        for _ in range(10)
    ]
    # 5 apart; they touch at 50, half of 40 and of 60.
    pair = [[100, 0, True, 40, 62], [105, 0, True, 60, 62]]
    wanted = [pair, *crowds]
    spread = page.evaluate(_SPREAD, [[case, _NO_BOUNDS] for case in wanted])

    assert spread[0] == [[77.5, 0], [127.5, 0]]
    for case, middles in zip(wanted, spread, strict=True):
        for i, (x, y) in enumerate(middles):
            for j, (other_x, other_y) in enumerate(middles[:i]):
                width, height = ((case[i][k] + case[j][k]) / 2 for k in (3, 4))
                assert (
                    abs(x - other_x) > width - 0.001
                    or abs(y - other_y) > height - 0.001
                )


def test_a_row_of_cards_tiles_stays_in_bounds_where_it_fits(page: Page):
    row = [[10 + 5 * i, 0, True, 50, 62] for i in range(4)]
    down = [[0, 290 + i, False, 50, 62] for i in range(3)]
    bounds = [[-20, 300], [-20, 300]]
    # 200 wide, in 100: too long to keep in, so spread about its middle.
    narrow = [[-20, 80], [-20, 300]]
    spread = page.evaluate(_SPREAD, [[row, bounds], [down, bounds], [row, narrow]])

    assert spread[0] == [[5, 0], [55, 0], [105, 0], [155, 0]]
    assert spread[1] == [[0, 145], [0, 207], [0, 269]]
    assert spread[2] == [[-57.5, 0], [-7.5, 0], [42.5, 0], [92.5, 0]]


def test_hand_card_shows_a_gesture_chosen_by_its_students_name(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, simulation.arena, 60, 120))
    chosen_field(page, "Shows").select_option("hand")
    # A heart, as gesture recognition names it: "heart_two".
    chosen_field(page, "Gesture").select_option(label="heart")
    chosen_field(page, "Facing").select_option("90")
    expect(chosen_field(page, "size")).to_have_count(0)
    expect(chosen_field(page, "width")).to_have_count(0)

    page.locator("#editor-name").fill("hands")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.cards[4].picture == Hand("heart_two")


def test_body_card_shows_a_pose_chosen_and_its_height(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, simulation.arena, 60, 120))
    chosen_field(page, "Shows").select_option("body")
    chosen_field(page, "Pose").select_option("left arm up")
    chosen_field(page, "Facing").select_option("90")
    height = chosen_field(page, "Height")
    expect(height).to_have_attribute("placeholder", "30")
    height.fill("24")
    height.dispatch_event("change")

    page.locator("#editor-name").fill("bodies")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.cards[4].picture == Body("left arm up", 24)


def test_text_card_keeps_the_lines_a_text_card_can_have(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, simulation.arena, 60, 120))
    chosen_field(page, "Shows").select_option("text")
    lines = chosen_field(page, "Lines")
    expect(lines).to_have_value("Start")
    # Letters with accents and marks dropped, spaces at either end and
    # empty lines too.
    lines.fill(" Turn left! \n\nat Café 3\nfourth\nfifth")
    lines.dispatch_event("change")
    expect(lines).to_have_value("Turn left\nat Caf 3\nfourth")
    capitals = chosen_field(page, "Capitals")
    capitals.fill("2")
    capitals.dispatch_event("change")

    page.locator("#editor-name").fill("signs")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.cards[4].picture == Text(
        ("Turn left", "at Caf 3", "fourth"), 2
    )


def test_undo_and_redo_of_what_a_card_shows_bring_its_own_fields(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    # The 1st card, against the far wall.
    page.mouse.click(*on_page(page, simulation.arena, 150, 238))
    expect(page.locator("#editor-selected-title")).to_have_text("Card 1")
    chosen_field(page, "Shows").select_option("face")
    expect(chosen_field(page, "Person")).to_have_value("A")

    page.locator("#editor-undo").click()
    expect(chosen_field(page, "Shows")).to_have_value("tag")
    expect(chosen_field(page, "Tag ID")).to_have_value("0")
    expect(chosen_field(page, "Person")).to_have_count(0)

    page.locator("#editor-redo").click()
    expect(chosen_field(page, "Shows")).to_have_value("face")
    expect(chosen_field(page, "Person")).to_have_value("A")
    expect(chosen_field(page, "Tag ID")).to_have_count(0)
    expect(page.locator("#editor-problems")).to_contain_text("None")


def test_card_facing_a_whole_turn_from_the_menus_is_shown_in_it(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    value = default_arena_json()
    # The 4th card, against the left wall: -90 for the menu's 270.
    value["cards"][3]["facing_deg"] = -90
    (tmp_path / "turned.json").write_text(json.dumps(value), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "turned.json")

    start_editing(page)
    page.mouse.click(*on_page(page, simulation.arena, 2, 120))
    expect(page.locator("#editor-selected-title")).to_have_text("Card 4")
    expect(chosen_field(page, "Facing")).to_have_value("270")


def test_chosen_wall_moves_when_dragged(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=wall]").click()
    page.mouse.move(*on_page(page, arena, 100, 60))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 200, 60), steps=5)
    page.mouse.up()
    # Still chosen: dragged by its middle, it moves rather than sizing.
    page.locator("[data-tool=select]").click()
    page.mouse.move(*on_page(page, arena, 150, 60))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 150, 80), steps=5)
    page.mouse.up()

    page.locator("#editor-name").fill("wall")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    wall = simulation.arena.obstacles[-1]
    assert (wall.width_cm, wall.depth_cm) == (100, 2)
    assert 79 <= wall.y_cm <= 81


def drawn_walls(page: Page, simulation) -> list[tuple[float, float, float, float]]:
    """Saves the arena being edited, as walls.json, and returns the floor
    each wall added to the default arena fills: its least and greatest x,
    then y.
    """
    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("walls")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    added = simulation.arena.obstacles[len(default_arena().obstacles) :]
    return [
        (
            wall.x_cm - wall.width_cm / 2,
            wall.x_cm + wall.width_cm / 2,
            wall.y_cm - wall.depth_cm / 2,
            wall.y_cm + wall.depth_cm / 2,
        )
        for wall in added
    ]


def test_walls_clicked_round_a_loop_fill_its_corners_without_overlapping(
    page: Page, served
):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=wall]").click()
    for point in ((20, 80), (60, 80), (60, 120), (20, 120)):
        page.mouse.click(*on_page(page, arena, *point))
    # Takes back the last wall, and draws on from the corner before it.
    page.keyboard.press("Delete")
    for point in ((20, 120), (20, 80)):
        page.mouse.click(*on_page(page, arena, *point))

    assert drawn_walls(page, simulation) == [
        (19, 61, 79, 81),
        (59, 61, 81, 121),
        (19, 59, 119, 121),
        (19, 21, 81, 119),
    ]


def test_walls_that_meet_or_cross_partway_touch_without_overlapping(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=wall]").click()
    for start, end in (
        ((20, 100), (70, 100)),
        ((40, 80), (40, 120)),  # Across the 1st.
        ((20, 80), (70, 80)),  # Past the end of the 2nd.
        ((70, 90), (40, 90)),  # Up to the 2nd's side.
    ):
        page.mouse.move(*on_page(page, arena, *start))
        page.mouse.down()
        page.mouse.move(*on_page(page, arena, *end), steps=5)
        page.mouse.up()

    assert drawn_walls(page, simulation) == [
        (20, 70, 99, 101),
        (39, 41, 81, 99),
        (39, 41, 101, 120),
        (20, 70, 79, 81),
        (41, 70, 89, 91),
    ]


def test_walls_end_dragged_onto_another_wall_stops_at_its_side(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    def drag(start: tuple[float, float], end: tuple[float, float]) -> None:
        page.mouse.move(*on_page(page, arena, *start))
        page.mouse.down()
        page.mouse.move(*on_page(page, arena, *end), steps=5)
        page.mouse.up()

    page.locator("[data-tool=wall]").click()
    drag((30, 80), (30, 120))
    drag((45, 100), (70, 100))
    # Still chosen: its left end, dragged to the other wall's middle.
    page.locator("[data-tool=select]").click()
    # After the default arena's 2 boxes.
    expect(page.locator("#editor-selected-title")).to_have_text("Wall 4")
    drag((45, 100), (30, 100))

    assert drawn_walls(page, simulation) == [(29, 31, 80, 120), (31, 70, 99, 101)]


def test_arena_file_that_leaves_out_its_lists_is_edited(page: Page, served, tmp_path):
    _, simulation, *_ = served
    least = {"width_cm": 200, "depth_cm": 150, "start": {"x_cm": 30, "y_cm": 25}}
    (tmp_path / "least.json").write_text(json.dumps(least), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "least.json")
    least_arena = simulation.arena

    start_editing(page)
    expect(page.locator("#editor-save")).to_have_text("Saved")
    page.locator("[data-tool=prop]").click()
    page.mouse.click(*on_page(page, least_arena, 150, 100))
    page.locator("#editor-save").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved to least.json")
    assert len(simulation.arena.props) == 1


def test_track_left_starting_with_a_curve_is_still_drawn_and_chosen(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=track]").click()
    for point in ((20, 80), (20, 120)):
        page.mouse.click(*on_page(page, arena, *point))
    page.keyboard.press("c")
    page.mouse.click(*on_page(page, arena, 50, 140))
    page.keyboard.press("c")
    page.mouse.click(*on_page(page, arena, 70, 140))
    expect(page.locator("#editor-selected")).to_contain_text("4 points")
    page.keyboard.press("Escape")
    page.locator("[data-tool=select]").click()
    # The 2nd point, then the 1st: the curve is left first.
    for point in ((20, 120), (20, 80)):
        page.mouse.click(*on_page(page, arena, *point))
        page.keyboard.press("Delete")
    expect(page.locator("#editor-problems")).to_contain_text("is a curve")
    # Pointed at and clicked, as the page fixture checks, without throwing.
    page.mouse.click(*on_page(page, arena, 35, 210))
    expect(page.locator("#editor-selected-title")).to_have_text("Box 1")


def test_track_end_dragged_onto_another_tracks_straight_piece_joins_it(
    page: Page, served
):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=track]").click()
    for point in ((260, 100), (240, 100)):
        page.mouse.click(*on_page(page, arena, *point))
    page.keyboard.press("Escape")
    page.locator("[data-tool=select]").click()
    # Onto the default arena's loop, partway up its straight right side,
    # from (220, 80) to (220, 150).
    page.mouse.move(*on_page(page, arena, 240, 100))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 220, 110), steps=5)
    page.mouse.up()

    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("joined")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert Junction(220, 110, 3) in simulation.arena.junctions()


def test_typed_point_moves_the_tracks_that_join_there(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    # The end of the default arena's track from (150, 140), where it
    # joins the loop at (175, 180).
    page.mouse.click(*on_page(page, arena, 175, 180))
    expect(page.locator("#editor-selected-title")).to_have_text("Track 4")
    x = chosen_field(page, "Point 2 x")
    x.fill("180")
    x.dispatch_event("change")

    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("typed")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert Junction(180, 180, 3) in simulation.arena.junctions()


def test_curve_end_dragged_moves_the_tracks_that_join_there(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=track]").click()
    for point in ((40, 80), (40, 120)):
        page.mouse.click(*on_page(page, arena, *point))
    page.keyboard.press("Escape")
    # Up from (60, 40), then a quarter turn left round (40, 60), ending
    # at the first track's first point.
    for point in ((60, 40), (60, 60)):
        page.mouse.click(*on_page(page, arena, *point))
    page.keyboard.press("c")
    page.mouse.click(*on_page(page, arena, 40, 80))
    page.keyboard.press("Escape")
    expect(page.locator("#editor-problems")).to_contain_text("None")

    # To an eighth of a turn.
    page.locator("[data-tool=select]").click()
    page.mouse.move(*on_page(page, arena, 40, 80))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 54.14, 74.14), steps=5)
    page.mouse.up()

    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("curve")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    straight, curved = simulation.arena.tracks[-2:]
    assert straight.points[0] == curved.points[-1] == (54.14, 74.14)


# Resolves to `curveEnd`'s answer for each of `curves`, as
# `[start, centre, turn_deg]`, with `rules`.
_CURVE_ENDS = """async ([curves, rules]) => {
  const { curveEnd } = await import('./editor.js');
  return curves.map(([start, centre, turn]) => curveEnd(start, centre, turn, rules));
}"""


def test_editor_works_out_a_curves_end_as_the_simulator_does(page: Page):
    rng = random.Random(75)
    curves = [
        [
            [round(rng.uniform(0, 300), 2), round(rng.uniform(0, 300), 2)],
            [round(rng.uniform(0, 300), 1), round(rng.uniform(0, 300), 1)],
            rng.choice([round(rng.uniform(-360, 360), 1), rng.randrange(-360, 361, 5)]),
        ]
        for _ in range(2000)
    ]
    # Ends exactly halfway between two hundredths, which round to even.
    curves += [
        [[70.125, 50.375], [70.125, 80.375], 90],
        [[70.375, 50.125], [70.375, 80.125], 90],
    ]
    # Curves the simulator refuses.
    curves += [
        [[10, 10], [10, 10], 90],
        [[10, 10], [20, 10], 0],
        [[10, 10], [20, 10], 400],
    ]

    ends = page.evaluate(
        _CURVE_ENDS,
        [
            curves,
            {"curve_quarter_pieces": QUARTER_PIECES, "point_decimals": POINT_DECIMALS},
        ],
    )

    for (start, centre, turn), end in zip(curves, ends, strict=True):
        try:
            expected = list(arc_points(tuple(start), tuple(centre), turn)[-1])
        except ValueError:
            expected = None
        assert end == expected, (start, centre, turn)


def test_turned_card_stays_against_its_wall(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    # The 4th card, against the left wall, facing right.
    page.mouse.click(*on_page(page, simulation.arena, 2, 120))
    expect(page.locator("#editor-selected-title")).to_have_text("Card 4")
    page.keyboard.press("r")

    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("turned")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    card = simulation.arena.cards[3]
    footprint = card.footprint()
    assert (card.facing_deg, card.y_cm) == (0, 120)
    assert footprint.x_cm - footprint.width_cm / 2 == pytest.approx(0)


def test_card_dragged_past_its_wall_stays_against_it(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    # The 2nd card, against the right wall, facing left.
    card = arena.cards[1]
    page.mouse.click(*on_page(page, arena, card.x_cm, card.y_cm))
    expect(page.locator("#editor-selected-title")).to_have_text("Card 2")
    x = chosen_field(page, "x, cm")
    page.mouse.down()
    # Off the wall first, so that each check below sees it come back.
    off_wall = arena.width_cm - 20
    page.mouse.move(*on_page(page, arena, off_wall, card.y_cm), steps=5)
    expect(x).to_have_value(f"{off_wall:g}")

    # Within reach of the wall's edge, which it could meet from outside.
    page.mouse.move(*on_page(page, arena, arena.width_cm + 0.5, card.y_cm), steps=5)
    expect(x).to_have_value(str(card.x_cm))
    page.mouse.move(*on_page(page, arena, off_wall, card.y_cm), steps=5)
    expect(x).to_have_value(f"{off_wall:g}")
    # Beyond reach, by the grid past the wall.
    page.mouse.move(*on_page(page, arena, arena.width_cm + 30, card.y_cm), steps=5)
    expect(x).to_have_value(str(card.x_cm))
    page.mouse.up()
    expect(page.locator("#editor-problems")).to_contain_text("None")


def test_card_turned_while_held_is_dragged_against_a_wall_as_turned(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    # The 2nd card, against the right wall, facing left.
    card = arena.cards[1]
    page.mouse.click(*on_page(page, arena, card.x_cm, card.y_cm))
    expect(page.locator("#editor-selected-title")).to_have_text("Card 2")
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, arena.width_cm - 20, card.y_cm), steps=5)
    expect(chosen_field(page, "x, cm")).to_have_value(f"{arena.width_cm - 20:g}")
    page.keyboard.press("r")
    page.mouse.move(*on_page(page, arena, arena.width_cm + 30, card.y_cm), steps=5)
    page.mouse.up()

    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("turned")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    footprint = simulation.arena.cards[1].footprint()
    assert footprint.x_cm + footprint.width_cm / 2 == pytest.approx(
        arena.width_cm, abs=0.01
    )


@pytest.mark.parametrize(
    "card",
    [
        {"tag_id": 0, "tag_cm": 7},
        {"body": "standing", "body_cm": 31},
        # As wide as its longest line, neither its first nor its last.
        {"text": ["at the", "Turn left", "3"]},
    ],
    ids=lambda card: next(iter(card)),
)
def test_card_of_any_width_dragged_against_a_wall_is_inside_it(
    page: Page, served, tmp_path, card: dict
):
    _, simulation, *_ = served
    value = {
        "width_cm": 300,
        "depth_cm": 240,
        "start": {"x_cm": 150, "y_cm": 40},
        "cards": [{**card, "x_cm": 150, "y_cm": 120, "facing_deg": 0}],
    }
    (tmp_path / "card.json").write_text(json.dumps(value), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "card.json")
    start_editing(page)
    arena = simulation.arena
    x = 150
    for wall, side in ((300, 1), (0, -1)):
        page.mouse.move(*on_page(page, arena, x, 120))
        page.mouse.down()
        page.mouse.move(*on_page(page, arena, wall, 120), steps=5)
        page.mouse.up()
        expect(page.locator("#editor-problems")).to_contain_text("None")
        page.locator("#editor-save").click()
        expect(page.locator("#editor-save-status")).to_contain_text("Saved")
        footprint = simulation.arena.cards[0].footprint()
        x = footprint.x_cm
        # Nearer than the editor counts as standing against it.
        assert x + side * footprint.width_cm / 2 == pytest.approx(wall, abs=0.002)


def test_box_against_a_card_touches_it_sized_moved_and_pasted(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    def drag(start: tuple[float, float], end: tuple[float, float]) -> None:
        page.mouse.move(*on_page(page, arena, *start))
        page.mouse.down()
        page.mouse.move(*on_page(page, arena, *end), steps=5)
        page.mouse.up()

    # The 3rd card, against the near wall, whose left side is at 143.75.
    card = arena.cards[2]
    page.locator("[data-tool=box]").click()
    drag((110, 0), (135, 20))
    # Still chosen: its right side.
    page.locator("[data-tool=select]").click()
    drag((135, 10), (143.5, 10))
    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("touching")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    box = simulation.arena.obstacles[-1]
    assert (box.x_cm, box.width_cm) == (126.875, 33.75)

    # Together, by the box, then pasted.
    page.keyboard.down("Shift")
    # Clear of the box's side, which would be taken hold of first.
    page.mouse.click(*on_page(page, arena, card.x_cm + 5, card.y_cm))
    page.keyboard.up("Shift")
    expect(page.locator("#editor-selected-title")).to_have_text("2 things chosen")
    drag((125, 10), (125, 70))
    drag((125, 70), (100, 70))
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-save").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    boxes, cards = simulation.arena.obstacles[-2:], simulation.arena.cards
    for box, moved in ((boxes[0], cards[2]), (boxes[1], cards[-1])):
        assert box.x_cm + box.width_cm / 2 == moved.x_cm - 6.25


def test_undo_keeps_what_is_chosen_where_it_has_moved_to(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    title = page.locator("#editor-selected-title")
    page.mouse.click(*on_page(page, arena, 35, 210))  # The 1st box.
    page.keyboard.press("Delete")
    page.mouse.click(*on_page(page, arena, 265, 30))  # The 2nd, now the 1st.
    expect(title).to_have_text("Box 1")

    page.keyboard.press("Control+z")
    expect(title).to_have_text("Box 2")
    expect(chosen_field(page, "x, cm")).to_have_value("265")
    page.keyboard.press("Control+y")
    expect(title).to_have_text("Box 1")
    expect(chosen_field(page, "x, cm")).to_have_value("265")


def test_shift_drag_while_editing_leaves_the_view_where_it_is(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.keyboard.down("Shift")
    page.mouse.move(*on_page(page, arena, 60, 150))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 60, 60), steps=5)
    page.mouse.up()
    page.keyboard.up("Shift")

    page.mouse.click(*on_page(page, arena, 35, 210))
    expect(page.locator("#editor-selected-title")).to_have_text("Box 1")


def test_size_field_emptied_shows_the_size_kept(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    width = page.locator("#editor-width")
    width.fill("")
    width.press("Enter")
    expect(width).to_have_value("300")

    page.mouse.click(*on_page(page, simulation.arena, 35, 210))  # The 1st box.
    box_width = chosen_field(page, "Width")
    box_width.fill("")
    box_width.press("Enter")
    expect(box_width).to_have_value(f"{simulation.arena.obstacles[0].width_cm:g}")


@pytest.mark.parametrize("typed", ["1e300", "-1e300"])
def test_absurd_numbers_typed_are_kept_to_what_an_arena_can_have(
    page: Page, served, tmp_path, typed
):
    things = {
        "width_cm": 200,
        "depth_cm": 150,
        "start": {"x_cm": 20, "y_cm": 20},
        "obstacles": [
            {"x_cm": 100, "y_cm": 60, "width_cm": 20, "depth_cm": 20, "height_cm": 9}
        ],
        "props": [{"shape": "ball", "colour": "red", "x_cm": 60, "y_cm": 60}],
        "cards": [{"text": ["Hi"], "x_cm": 150, "y_cm": 60, "facing_deg": 0}],
        "stars": [{"x_cm": 100, "y_cm": 100}],
        "tracks": [
            {"points": [[20, 100], [40, 100], {"centre": [40, 120], "turn_deg": 90}]}
        ],
    }
    (tmp_path / "things.json").write_text(json.dumps(things), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "things.json")
    x, y = ("0", "200"), ("0", "150")
    size, turn, centre = ("1", "200"), ("-360", "360"), ("-1000", "2000")
    # By where each is on the floor, its fields and the least and most each
    # keeps. The last is the end of the curve.
    fields = {
        (20, 20): {"x, cm": x, "y, cm": y, "Heading": turn},
        (100, 60): {"x, cm": x, "y, cm": y, "Width": size, "Height": ("1", "1000")},
        (60, 60): {"x, cm": x, "y, cm": y, "Size": size},
        (150, 60): {"x, cm": x, "y, cm": y, "Capitals": ("0.5", "200")},
        (100, 100): {"x, cm": x, "y, cm": y, "Size": ("1", "20")},
        (20, 100): {"Point 1 x": x, "Point 1 y": y},
        (60, 120): {"Centre x": centre, "Centre y": centre, "Turn": turn},
    }
    start_editing(page)
    arena = Arena(200, 150, 15, (), Pose(20, 20, 0))
    for at, kept in fields.items():
        page.mouse.click(*on_page(page, arena, *at))
        for label, (least, most) in kept.items():
            field = chosen_field(page, label)
            field.fill(typed)
            field.press("Enter")
            expect(field).to_have_value(least if typed.startswith("-") else most)
            # The page still draws; and back, so the next is where it was.
            page.evaluate(_TWO_FRAMES)
            page.locator("#editor-undo").click()


@pytest.mark.parametrize("leave", ["Enter", "Tab"])
def test_undo_keys_undo_a_number_kept_with_a_field_still_focused(
    page: Page, served, leave: str
):
    _, simulation, *_ = served
    start_editing(page)
    save = page.locator("#editor-save-new")
    page.locator("#editor-name").fill("undone")
    page.mouse.click(*on_page(page, simulation.arena, 35, 210))  # The 1st box.
    height = chosen_field(page, "Height")
    before = height.input_value()
    # One that's kept as typed, and one that isn't.
    for typed, kept in (("50", "50"), ("99999", f"{MAX_HEIGHT_CM:g}")):
        height.fill(typed)
        page.keyboard.press(leave)
        expect(height).to_have_value(kept)
        page.keyboard.press("Control+z")
        expect(height).to_have_value(before)
        page.keyboard.press("Control+Shift+z")
        expect(height).to_have_value(kept)
        page.keyboard.press("Control+z")
        expect(height).to_have_value(before)
    expect(save).to_be_enabled()
    save.click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.obstacles[0].height_cm == float(before)


def test_undo_key_while_typing_undoes_only_what_is_typed(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    page.mouse.click(*on_page(page, simulation.arena, 35, 210))  # The 1st box.
    height = chosen_field(page, "Height")
    height.fill("50")
    height.press("Enter")
    height.press("Control+a")
    height.press_sequentially("7")
    page.keyboard.press("Control+z")
    # The 50 kept before is still there, not undone with it.
    expect(height).to_have_value("50")


def test_editors_tools_and_save_row_stay_put_whatever_is_chosen(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)

    def places() -> list[dict[str, float]]:
        return [
            page.locator(selector).bounding_box()
            for selector in ("[data-tool=track]", "#editor-undo", "#editor-done")
        ]

    at_first = places()
    for tool in ("box", "wall", "prop", "card", "track", "select"):
        page.locator(f"[data-tool={tool}]").click()
        assert places() == at_first, tool

    # The most fields: a face card's.
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, simulation.arena, 60, 120))
    chosen_field(page, "Shows").select_option("face")
    expect(chosen_field(page, "Mask")).to_have_count(1)
    assert places() == at_first
    expect(page.locator("#editor-done")).to_be_in_viewport(ratio=1)
    # Even in a page as short as `PAGE_SIZE`, only the middle scrolls.
    scrolls = "(element) => element.scrollHeight > element.clientHeight"
    assert page.locator("#editor-middle").evaluate(scrolls)
    assert not page.locator("#panel").evaluate(scrolls)


def test_next_prop_is_as_the_last_one_added_is_now(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=prop]").click()
    page.locator("#editor-prop-colour").select_option("blue")
    page.mouse.click(*on_page(page, arena, 60, 120))
    expect(chosen_field(page, "Colour")).to_have_value("blue")
    expect(page.locator("#editor-prop-colour")).to_be_hidden()

    chosen_field(page, "Shape").select_option("cube")
    chosen_field(page, "Colour").select_option("green")
    page.locator("[data-tool=prop]").click()
    page.mouse.click(*on_page(page, arena, 80, 120))
    expect(chosen_field(page, "Shape")).to_have_value("cube")
    expect(chosen_field(page, "Colour")).to_have_value("green")

    # Changed, then the change undone: the next is as its fields say.
    chosen_field(page, "Colour").select_option("red")
    page.locator("#editor-undo").click()
    expect(chosen_field(page, "Colour")).to_have_value("green")
    page.locator("[data-tool=prop]").click()
    page.mouse.click(*on_page(page, arena, 100, 120))
    expect(chosen_field(page, "Colour")).to_have_value("green")


def test_arena_files_are_used_saved_as_and_deleted_from_the_page(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    small = default_arena_json() | {"width_cm": 310}
    for name in ("small.json", "other.json"):
        (tmp_path / name).write_text(json.dumps(small), encoding="utf-8")
    choice = page.locator("#arena-file")
    status = page.locator("#arena-status")
    # Lists the files again, as they've changed since the page opened.
    choice.focus()
    expect(choice.locator("option")).to_have_text(
        ["Default", "other.json", "small.json"]
    )
    expect(choice).to_have_attribute("title", f"Arena files are saved in {tmp_path}")
    expect(page.locator("#delete-arena")).to_be_hidden()

    use_arena_file(page, "small.json")
    assert simulation.arena.width_cm == 310

    start_editing(page)
    page.locator("#editor-save-as").click()
    page.locator("#editor-name").fill("copy")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved to copy.json")
    assert load_arena(tmp_path / "copy.json")[1] == small
    page.locator("#editor-done").click()

    expect(choice).to_have_value("copy.json")

    use_arena_file(page, "other.json")
    page.locator("#delete-arena").click()
    expect(page.locator("#delete-arena-question")).to_contain_text("Delete other.json")
    page.locator("#delete-arena-yes").click()
    expect(status).to_have_text("Deleted other.json.")
    assert not (tmp_path / "other.json").exists()
    # Back to the default arena, which can't be deleted.
    expect(choice).to_have_value("")
    expect(page.locator("#delete-arena")).to_be_hidden()
    assert simulation.arena == default_arena()


def test_arena_file_changed_by_hand_is_read_again(page: Page, served, tmp_path):
    _, simulation, *_ = served
    file = tmp_path / "mine.json"
    file.write_text(json.dumps(default_arena_json()), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "mine.json")
    file.write_text(
        json.dumps(default_arena_json() | {"width_cm": 310}), encoding="utf-8"
    )
    page.locator("#read-arena").click()
    expect(page.locator("#arena-status")).to_have_text("Read mine.json again.")
    assert simulation.arena.width_cm == 310


def test_choosing_an_arena_file_with_a_mistake_says_so_and_goes_back(
    browser: Browser, served, tmp_path
):
    server, *_ = served
    for name, width_cm in (("good.json", 310), ("broken.json", -5)):
        (tmp_path / name).write_text(
            json.dumps(default_arena_json() | {"width_cm": width_cm}), encoding="utf-8"
        )
    # Not `page`, which fails a test whose page has a request refused.
    page = browser.new_page(viewport=PAGE_SIZE)
    page.add_init_script(_KEEP_SENT)
    page.goto(f"http://127.0.0.1:{server.port}/")
    choice = page.locator("#arena-file")
    status = page.locator("#arena-status")
    use_arena_file(page, "good.json")
    choice.select_option("broken.json")
    expect(status).to_have_class("note failed")
    expect(status).to_contain_text("width_cm")
    expect(choice).to_have_value("good.json")

    # What went wrong goes once another is used.
    choice.select_option("")
    expect(status).to_be_empty()
    expect(choice).to_have_value("")
    page.close()


@pytest.mark.parametrize("late", ["the list", "the arena"])
def test_arena_chosen_before_the_page_hears_of_the_one_saved_is_used(
    page: Page, served, tmp_path, monkeypatch, late
):
    for name in ("used.json", "other.json"):
        (tmp_path / name).write_text(json.dumps(default_arena_json()), encoding="utf-8")
    choice = page.locator("#arena-file")
    choice.focus()
    expect(choice.locator("option")).to_have_count(3)
    use_arena_file(page, "used.json")

    start_editing(page)
    page.locator("#editor-save-as").click()
    page.locator("#editor-name").fill("copy")
    arrives = threading.Event()
    held = []
    if late == "the list":

        def hold(route) -> None:
            if arrives.is_set():
                route.continue_()
            else:
                # As it is now, given to the page later.
                held.append((route, route.fetch()))

        page.route("**/arenas", hold)
    else:
        send = view_server._Handler._send

        def send_late(handler, event: str, data: dict) -> None:
            if event == "arena":
                arrives.wait(TIMEOUT_S)
            send(handler, event, data)

        monkeypatch.setattr(view_server._Handler, "_send", send_late)
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved to copy.json")
    page.locator("#editor-done").click()
    if late == "the list":
        # Asked for as the page hears of the arena.
        page.wait_for_function(
            "window.arenaFileSent === 'copy.json'", timeout=TIMEOUT_S * 1000
        )
        page.evaluate(_TWO_FRAMES)
        assert held
        arrives.set()
    choice.select_option("other.json")
    arrives.set()
    page.wait_for_function(
        "window.arenaFileSent === 'other.json'", timeout=TIMEOUT_S * 1000
    )
    expect(choice.locator("option")).to_have_text(
        ["Default", "copy.json", "other.json", "used.json"]
    )
    for route, listing in held:
        with page.expect_event("requestfinished"):
            route.fulfill(response=listing)
    page.evaluate(_TWO_FRAMES)
    expect(choice).to_have_value("other.json")


# looks.js's `STORAGE_KEY`: where it keeps the robot's look, in
# `localStorage`.
LOOK_KEY = "ugot-simulator.robot-look"

# The parts the garage has pictures of, by a look's field, as its tabs'
# `data-part` names them.
PARTS = ("scheme", "rim", "decal", "topper", "trail")

# The garage's choices, by a look's field, as `DEFAULT_LOOK` in looks.js
# has them.
CLASSIC_LOOK = {
    "scheme": "classic",
    "rim": "classic",
    "decal": "none",
    "topper": "none",
    "trail": "classic",
    "name": "",
}


def open_garage(page: Page) -> None:
    page.locator("#open-garage").click()
    expect(page.locator("#garage")).to_be_visible()
    expect(page.locator("#watching")).to_be_hidden()


def show_part(page: Page, part: str) -> None:
    """Shows the garage's pictures of `part`, one of `PARTS`."""
    page.locator(f'#garage-parts [data-part="{part}"]').click()


def tile(page: Page, part: str, value: str) -> Locator:
    """Returns the garage's picture of `value` for `part`."""
    return page.locator(f'#garage-tiles [data-part="{part}"] [data-value="{value}"]')


def choose(page: Page, part: str, value: str) -> None:
    show_part(page, part)
    tile(page, part, value).click()


# Returns, for each of the garage's pictures of `part`, whether it's
# drawn: more than one colour.
_PICTURES_DRAWN = """(part) => [...document.querySelectorAll(
  `#garage-tiles [data-part="${part}"] canvas`)].map((canvas) => {
  const { data } = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
  for (let i = 4; i < data.length; i += 4) {
    if (data[i] !== data[0] || data[i + 1] !== data[1] || data[i + 2] !== data[2]) return true;
  }
  return false;
})"""


def wait_for_pictures(page: Page, part: str) -> None:
    """Waits until each of the garage's pictures of `part` has been drawn,
    if only in an earlier look: it draws one a frame at most.
    """
    page.wait_for_function(
        f"(part) => ({_PICTURES_DRAWN})(part).every(Boolean)",
        arg=part,
        timeout=TIMEOUT_S * 1000,
    )


def expect_look_shown(page: Page, look: dict[str, str]) -> None:
    """Expects the garage's panel to show `look`, as `CLASSIC_LOOK` gives
    one: one chosen picture of each part, and the name.
    """
    for part in PARTS:
        chosen = page.locator(
            f'#garage-tiles [data-part="{part}"] [aria-pressed="true"]'
        )
        expect(chosen).to_have_attribute("data-value", look[part])
    expect(page.locator("#garage-name")).to_have_value(look["name"])


def warnings_logged(page: Page) -> list[str]:
    """Returns the list the page's console warnings go in, from now on."""
    warnings: list[str] = []
    page.on(
        "console",
        lambda message: message.type == "warning" and warnings.append(message.text),
    )
    return warnings


def test_garage_opens_on_the_robot_and_closes_back_to_the_view(page: Page):
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    open_garage(page)
    expect(page.locator("#edit-arena")).to_be_hidden()
    expect(page.locator("#open-garage")).to_be_hidden()
    page.evaluate(_CLEAR_PICTURE)
    page.locator("#garage-done").click()
    expect(page.locator("#garage")).to_be_hidden()
    expect(page.locator("#watching")).to_be_visible()
    expect(page.locator("#open-garage")).to_be_visible()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)


# Keeps the garage, once it's drawn, as `keptGarage`: not `garage`, which
# browsers give the page's element with that id, there from the start.
_KEEP_GARAGE = """async () => {
  const { Garage } = await import('./garage.js');
  const { render } = Garage.prototype;
  Garage.prototype.render = function (...args) {
    window.keptGarage = this;
    render.apply(this, args);
  };
}"""


def test_model_changed_elsewhere_keeps_the_garages_camera(page: Page, served):
    server, *_ = served
    page.evaluate(_KEEP_GARAGE)
    open_garage(page)
    page.wait_for_function("() => window.keptGarage", timeout=TIMEOUT_S * 1000)
    distance = (
        "() => keptGarage._camera.position.distanceTo(keptGarage._controls.target)"
    )
    height = "() => keptGarage._robot.height"
    short_cm = page.evaluate(height)
    start_cm = page.evaluate(distance)
    canvas = page.locator("#scene canvas:not(#editor-overlay)").bounding_box()
    page.mouse.move(canvas["x"] + canvas["width"] / 3, canvas["y"] + 200)
    page.mouse.wheel(0, -300)
    page.wait_for_function(
        f"(start) => ({distance})() < start - 1",
        arg=start_cm,
        timeout=TIMEOUT_S * 1000,
    )
    page.evaluate(_TWO_FRAMES)
    moved_cm = page.evaluate(distance)

    server.set_model("engineer")
    page.wait_for_function(
        f"(short) => ({height})() > short + 5", arg=short_cm, timeout=TIMEOUT_S * 1000
    )
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate(distance) == pytest.approx(moved_cm, abs=0.5)


# Resolves to how far from the middle of the garage's view the robot on
# its turntable reaches, or, given a robot's `shape`, the robot of that
# shape in its Colours picture: 1 at the edges, more beyond them.
_ROBOT_REACH_IN_GARAGE = """async (shape) => {
  const THREE = await import('three');
  let { _robot: robot, _camera: camera } = shape ? {} : window.keptGarage;
  if (shape) {
    const { Robot } = await import('./robot.js');
    const { PICTURE_ASPECT, PICTURE_VIEWS } = await import('./garage.js');
    robot = new Robot(shape);
    const [position, target, fov] = PICTURE_VIEWS.whole(shape, robot.height);
    camera = new THREE.PerspectiveCamera(fov, PICTURE_ASPECT, 1, 500);
    camera.position.set(...position);
    camera.lookAt(...target);
  }
  camera.updateMatrixWorld();
  robot.object.updateMatrixWorld(true);
  let reach = 0;
  const point = new THREE.Vector3();
  robot.object.traverseVisible((object) => {
    if (!object.isMesh) return;
    const corners = object.geometry.getAttribute('position');
    for (let i = 0; i < corners.count; i++) {
      point.fromBufferAttribute(corners, i).applyMatrix4(object.matrixWorld).project(camera);
      reach = Math.max(reach, Math.abs(point.x), Math.abs(point.y));
    }
  });
  if (shape) robot.dispose();
  return reach;
}"""


@pytest.mark.parametrize("served", mecanum.MODELS, indirect=True)
def test_garage_shows_the_whole_robot_on_every_tab(page: Page, served):
    """The Trail tab moves the camera, and leaving it moves it back."""
    _, simulation, *_ = served
    page.evaluate(_KEEP_GARAGE)
    open_garage(page)
    page.wait_for_function("() => window.keptGarage", timeout=TIMEOUT_S * 1000)
    distance = (
        "() => keptGarage._camera.position.distanceTo(keptGarage._controls.target)"
    )
    height = "() => keptGarage._controls.target.y"

    def aimed() -> tuple[float, float]:
        page.evaluate(_TWO_FRAMES)
        assert page.evaluate(_ROBOT_REACH_IN_GARAGE, None) < 1
        return page.evaluate(distance), page.evaluate(height)

    at_start = aimed()
    show_part(page, "trail")
    assert aimed()[0] > at_start[0] + 5
    show_part(page, "scheme")
    assert aimed() == pytest.approx(at_start, abs=0.5)
    shape = view_server.arena_message(simulation)["robot"]
    # A wheel's edge may just run off its picture.
    assert page.evaluate(_ROBOT_REACH_IN_GARAGE, shape) < 1.05
    # Drawn in the view again without errors, which `page` fails on.
    page.evaluate(_CLEAR_PICTURE)
    page.locator("#garage-done").click()
    expect(page.locator("#open-garage")).to_be_visible()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)


# Keeps the view's robot as `robot`, and, in `propsDrawn`, where each
# frame drew the arena's props. A prop is `[x, y, height, turned]`: its
# middle in the arena, in cm, and how far, in radians, it's turned from
# the clamp's jaws, or from the arena without any.
_KEEP_PROPS_DRAWN = """async ([widthCm, depthCm]) => {
  const THREE = await import('three');
  const { Robot } = await import('./robot.js');
  const { setClamp } = Robot.prototype;
  window.propsDrawn = [];
  Robot.prototype.setClamp = function (...args) {
    window.robot = this;
    setClamp.apply(this, args);
    const props = this.object.parent?.children.find((group) => group.userData.props);
    if (!props) return;
    const jaws = new THREE.Quaternion();
    this.jaws?.getWorldQuaternion(jaws);
    window.propsDrawn.push(props.userData.props.map(({ position, quaternion }) => [
      position.x + widthCm / 2, depthCm / 2 - position.z, position.y,
      quaternion.angleTo(jaws),
    ]));
  };
}"""

# Returns whether the last frame drew each prop in `places`, by its index,
# within 0.1 cm of `[x, y, height]`.
_PROPS_ARE_AT = """(places) => {
  const drawn = window.propsDrawn.at(-1);
  return drawn !== undefined && Object.entries(places).every(([index, place]) =>
    place.every((cm, i) => Math.abs(drawn[index][i] - cm) < 0.1));
}"""


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_props_are_drawn_in_the_jaws_and_where_theyre_put_down(page: Page, served):
    server, simulation, clock, _ = served
    reaching = (0, -35, -35)
    lifted = (90, 45, -45)
    _, ahead_cm, _ = mecanum.ARM.jaws_cm(reaching)
    arena = Arena(
        width_cm=200,
        depth_cm=200,
        wall_height_cm=15,
        obstacles=(),
        start=Pose(100, 100, 0),
        props=(
            Prop("cube", "blue", 100, 100 + ahead_cm, 5),
            Prop("ball", "red", 40, 40, 4),
        ),
    )
    left_alone = {1: [40, 40, 2]}

    def expect_props_at(places: dict[int, list[float]]) -> None:
        page.wait_for_function(
            _PROPS_ARE_AT, arg=places | left_alone, timeout=TIMEOUT_S * 1000
        )

    page.evaluate(_KEEP_PROPS_DRAWN, [arena.width_cm, arena.depth_cm])
    simulation.use_arena(arena)
    expect_props_at({0: [100, 100 + ahead_cm, 2.5]})

    simulation.move_clamp(close=False)
    simulation.turn_joints_to(dict(enumerate(reaching)), 1)
    clock.now_s += 1
    simulation.move_clamp(close=True)
    clock.now_s += mecanum.ARM.clamp_s
    assert simulation.snapshot().held_prop == 0
    simulation.turn_joints_to(dict(enumerate(lifted)), 1)
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 1
    simulation.stop()
    right_cm, ahead_cm, height_cm = mecanum.ARM.jaws_cm(lifted)
    in_jaws = [100 + right_cm, 110 + ahead_cm, height_cm]
    expect_props_at({0: in_jaws})
    page.evaluate(_TWO_FRAMES)
    held_turned = page.evaluate("() => propsDrawn.at(-1)[0][3]")
    assert held_turned == pytest.approx(0, abs=1e-3)

    # Its model changed, the robot has no jaws to draw it in, and lets go
    # of it: it's never drawn back where the arena has it.
    page.evaluate("() => { propsDrawn.length = 0; }")
    clock.now_s += 0.5
    server.set_model("mecanum")
    expect_props_at({0: [*in_jaws[:2], 2.5]})
    drawn = page.evaluate("() => propsDrawn.map((props) => props[0])")
    assert all(
        (x, y) == pytest.approx(tuple(in_jaws[:2]), abs=0.1) for x, y, *_ in drawn
    )


@pytest.mark.parametrize("size", [(720, 820), (800, 500), (1600, 500)])
@pytest.mark.parametrize("arena_cm", [(200, 200), (400, 100), (100, 400)])
def test_orbit_camera_sees_the_whole_arena_in_any_window(
    page: Page, served, size, arena_cm
):
    _, simulation, *_ = served
    width_cm, depth_cm = arena_cm
    simulation.use_arena(
        Arena(width_cm, depth_cm, 15, (), Pose(width_cm / 2, depth_cm / 2, 0))
    )
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    # After the arena came, as when a student makes the window narrower.
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.add_style_tag(content="#scene > :not(canvas) { visibility: hidden; }")
    page.evaluate(_TWO_FRAMES)

    picture = scene_picture(page)
    width, height = picture.size
    # All but the walls and what's in them: the ground is nearly the sky's
    # colour.
    empty = Image.new("RGB", picture.size, picture.getpixel((0, 0)))
    differs = ImageChops.difference(picture, empty).convert("L")
    left, top, right, bottom = differs.point(lambda by: 255 * (by > 30)).getbbox()
    assert left > 0 and top > 0 and right < width and bottom < height
    # As large as fits, one way or the other.
    assert right - left > 0.85 * width or bottom > 0.9 * height


def with_stars(*stars: Star) -> Arena:
    return Arena(200, 200, 15, (), Pose(100, 100, 0), stars=stars)


def test_score_counts_the_stars_collected_and_gives_the_time(page: Page, served):
    _, simulation, clock, _ = served
    score = page.locator("#star-score")
    # The default arena has none.
    expect(page.locator("#position")).not_to_be_empty()
    expect(score).to_be_hidden()

    simulation.use_arena(with_stars(Star(100, 130, 6), Star(100, 160, 6)))
    expect(score).to_have_text("0 of 2")
    simulation.drive(mecanum.motion(0, 20, 0))
    clock.now_s += 2
    simulation.stop()
    expect(score).to_have_text("1 of 2")
    simulation.drive(mecanum.motion(0, 20, 0))
    clock.now_s += 1.5
    simulation.stop()
    done_s = simulation.snapshot().stars_done_s
    expect(score).to_have_text(f"2 of 2 in {done_s:.1f} s")

    start_editing(page)
    expect(score).to_be_hidden()
    page.locator("#editor-done").click()
    expect(score).to_be_visible()
    simulation.reset()
    expect(score).to_have_text("0 of 2")


def test_view_is_drawn_while_a_collected_star_pops_up_and_then_stops(
    page: Page, served
):
    _, simulation, clock, _ = served
    simulation.use_arena(with_stars(Star(100, 130, 6)))
    open_counting_draws(page)
    expect_drawing_stops(page)
    simulation.start_move(mecanum.motion(0, 20, 0), 2)
    clock.now_s += 2
    expect_drawn(page)
    expect(page.locator("#star-score")).to_contain_text("1 of 1")
    expect_drawing_stops(page)


def test_collecting_a_star_compiles_no_shaders(page: Page, served):
    _, simulation, clock, _ = served
    simulation.use_arena(with_stars(Star(100, 130, 6), Star(100, 170, 6)))
    page.add_init_script(_COUNT_SHADER_COMPILES)
    open_counting_draws(page)
    expect_drawing_stops(page)
    compiled = page.evaluate("window.shadersCompiled")
    assert compiled > 0

    simulation.start_move(mecanum.motion(0, 20, 0), 2)
    clock.now_s += 2
    expect(page.locator("#star-score")).to_have_text("1 of 2")
    expect_drawing_stops(page)
    assert page.evaluate("window.shadersCompiled") == compiled


def test_stars_arent_in_the_robots_camera_picture(page: Page, served):
    _, simulation, *_ = served
    keep_drawing(served)
    page.locator("#beam").uncheck()

    def picture() -> str:
        page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
        page.evaluate(_TWO_FRAMES)
        return page.evaluate(
            "() => document.getElementById('camera-picture').toDataURL()"
        )

    simulation.use_arena(with_stars(Star(100, 160, 20)))
    expect(page.locator("#star-score")).to_have_text("0 of 1")
    with_star = picture()
    simulation.use_arena(with_stars())
    expect(page.locator("#star-score")).to_be_hidden()
    assert picture() == with_star


def test_stars_are_added_sized_and_saved(page: Page, served, tmp_path):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.locator("[data-tool=star]").click()
    page.mouse.click(*on_page(page, arena, 50, 120))
    expect(page.locator("#editor-selected-title")).to_have_text("Star 1")
    size = chosen_field(page, "Size, cm")
    expect(size).to_have_value("")
    size.fill("16")
    # The next is as large as the last one added is now.
    page.locator("[data-tool=star]").click()
    page.mouse.click(*on_page(page, arena, 250, 120))
    expect(page.locator("#editor-selected-title")).to_have_text("Star 2")
    expect(size).to_have_value("16")
    page.locator("#editor-name").fill("stars")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved to stars.json")
    assert simulation.arena.stars == (Star(50, 120, 16), Star(250, 120, 16))

    # With none left, the file is one that simulators from before stars
    # read.
    page.locator("[data-tool=select]").click()
    for x_cm in (50, 250):
        page.mouse.click(*on_page(page, arena, x_cm, 120))
        page.keyboard.press("Delete")
    page.locator("#editor-save").click()
    expect(page.locator("#editor-save")).to_have_text("Saved")
    assert "stars" not in load_arena(tmp_path / "stars.json")[1]


# Keeps the view's marks for what plays, once a frame has drawn them, as
# `marks`, with speech saying `text` heard.
_KEEP_SOUND_MARKS = """async (text) => {
  const { SoundMarks } = await import('./sound.js');
  const { update } = SoundMarks.prototype;
  SoundMarks.prototype.update = function () {
    window.marks = this;
    return update.call(this, { kind: 'speech', name: text, heard: true, ageS: 0 });
  };
}"""


@pytest.mark.parametrize("served", mecanum.MODELS, indirect=True)
def test_sounds_bubble_is_above_the_whole_robot(page: Page, served):
    """Above the Engineer's arm, not over it: it's in the name tag's place
    (ADR-0037).
    """
    page.evaluate(_KEEP_SOUND_MARKS, "Hello")
    page.wait_for_function(
        "() => window.marks?.object.parent?.visible", timeout=TIMEOUT_S * 1000
    )
    bubble_cm, robot_cm = page.evaluate(
        """async () => {
          const THREE = await import('three');
          const robot = marks.object.parent;
          robot.updateMatrixWorld(true);
          let top = 0;
          robot.traverse((part) => {
            if (part.isMesh) top = Math.max(top, new THREE.Box3().setFromObject(part).max.y);
          });
          return [marks._bubble.position.y, top];
        }"""
    )
    assert bubble_cm > robot_cm


# Resolves to how far up the view the next frame draws the bubble's top,
# 0 at the view's bottom and 1 at its top, and how far it's lowered from
# its place, as a share of its height. Requires `marks`, and a camera
# with perspective.
_BUBBLE_TOP = """async () => {
  const THREE = await import('three');
  const bubble = marks._bubble;
  const { onBeforeRender } = bubble;
  return new Promise((resolve) => {
    bubble.onBeforeRender = (renderer, scene, camera) => {
      onBeforeRender(renderer, scene, camera);
      bubble.onBeforeRender = onBeforeRender;
      const { y } = bubble.getWorldPosition(new THREE.Vector3()).project(camera);
      const height = bubble.scale.y / (2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)));
      resolve([(y + 1) / 2 + (1 - bubble.center.y) * height, bubble.center.y]);
    };
  });
}"""


@pytest.mark.parametrize("served", mecanum.MODELS, indirect=True)
def test_sounds_bubble_shows_whole_when_following_the_robot(page: Page, served):
    """The Engineer's stands near the view's top, where a long one would run
    off it.
    """
    page.evaluate(_KEEP_SOUND_MARKS, "I pick up balls and cubes. " * 6)
    page.locator("[data-camera=follow]").click()
    page.wait_for_function(
        "() => window.marks?.object.parent?.visible", timeout=TIMEOUT_S * 1000
    )
    page.evaluate(_TWO_FRAMES)
    top, lowered = page.evaluate(_BUBBLE_TOP)
    assert top <= 1 + 1e-6
    # No lower than that takes.
    assert lowered == 0 or top == pytest.approx(1)


# Resolves to how far the robot of `shape`, the `arena` event's `robot`,
# reaches each way with its arm's joints at `armDeg`, in cm: ahead of its
# centre, to its left and right, and above and below the floor.
_ARM_REACH = """async ([shape, armDeg]) => {
  const THREE = await import('three');
  const { Robot } = await import('./robot.js');
  const robot = new Robot(shape);
  robot.setArmAngles(armDeg);
  const { min, max } = new THREE.Box3().setFromObject(robot.object, true);
  robot.dispose();
  return { ahead: -min.z, left: -min.x, right: max.x, up: max.y, down: -min.y };
}"""


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_arm_is_drawn_with_each_joint_turned_the_robots_way(page: Page, served):
    """docs/robot-behaviour.md › Engineer."""
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]

    def reach(*arm_deg: float) -> dict[str, float]:
        return page.evaluate(_ARM_REACH, [shape, arm_deg])

    length_cm, width_cm = mecanum.OUTLINE_CM
    level, upright = reach(0, 0, 0), reach(0, 90, 0)
    # At 0, level and pointing forward; at 90, joint 2 stands it up.
    assert level["ahead"] > mecanum.ARM.jaws_cm((0, 0, 0))[1] > length_cm / 2
    assert upright["ahead"] == pytest.approx(length_cm / 2, abs=0.1)
    assert upright["up"] > level["up"] + 10
    # Joint 1 turns it left, and at negative angles right.
    assert reach(90, 0, 0)["left"] > width_cm
    assert reach(-90, 0, 0)["right"] > width_cm
    # Joints 2 and 3 raise it, and at negative angles lower it.
    assert reach(0, 45, 0)["up"] > level["up"] + 5
    assert reach(0, -80, 0)["down"] > level["down"] + 1
    raised, lowered = reach(0, 0, 90), reach(0, 0, -90)
    assert level["up"] + 5 < raised["up"] < upright["up"]
    assert lowered["up"] == pytest.approx(level["up"], abs=1)
    assert lowered["ahead"] < level["ahead"] - 5


# Resolves to where the jaws of the robot of `shape`, the `arena` event's
# `robot`, meet with its arm's joints at `armDeg`, as `ArmShape.jaws_cm`
# returns it, and how far apart they are drawn with its clamp at `openCm`.
_JAWS = """async ([shape, armDeg, openCm]) => {
  const THREE = await import('three');
  const { Robot } = await import('./robot.js');
  const robot = new Robot(shape);
  robot.setClamp(openCm);
  robot.jaws.updateMatrixWorld(true);
  const [left, right] = robot.jaws.children.map(
    (jaw) => new THREE.Box3().setFromObject(jaw));
  const apart = right.min.x - left.max.x;
  robot.setArmAngles(armDeg);
  const at = robot.jaws.getWorldPosition(new THREE.Vector3());
  robot.dispose();
  return { at: [at.x, -at.z, at.y], apart };
}"""


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
@pytest.mark.parametrize("arm_deg", [(0, 90, 0), (30, -20, -50), (-60, 45, -45)])
def test_jaws_are_drawn_where_the_simulation_has_them(page: Page, served, arm_deg):
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    jaws = page.evaluate(_JAWS, [shape, arm_deg, 5])
    assert jaws["at"] == pytest.approx(mecanum.ARM.jaws_cm(arm_deg), abs=1e-3)
    assert jaws["apart"] == pytest.approx(5, abs=1e-3)


# Resolves to the corners of what's drawn of the arm from its shoulder on, for
# the robot of `shape`, the `arena` event's `robot`, with its arm's joints
# at `armDeg` and its clamp at `openCm`: `[right, ahead, up]` of its centre.
_ARM_CORNERS = """async ([shape, armDeg, openCm]) => {
  const THREE = await import('three');
  const { Robot } = await import('./robot.js');
  const robot = new Robot(shape);
  robot.setArmAngles(armDeg);
  robot.setClamp(openCm);
  robot.object.updateMatrixWorld(true);
  const corners = [];
  const corner = new THREE.Vector3();
  // The jaws' parent turns about the elbow, and its parent the shoulder.
  robot.jaws.parent.parent.traverse((part) => {
    if (!part.isMesh) return;
    const { position } = part.geometry.attributes;
    for (let i = 0; i < position.count; i++) {
      corner.fromBufferAttribute(position, i).applyMatrix4(part.matrixWorld);
      corners.push([corner.x, -corner.z, corner.y]);
    }
  });
  robot.dispose();
  return corners;
}"""


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
@pytest.mark.parametrize("open_cm", [0, 5, mecanum.ARM.clamp_open_cm])
def test_arm_is_drawn_as_the_solid_parts_things_block(page: Page, served, open_cm):
    """`mecanum.ARM_PARTS` has robot-arm.js's sizes (ADR-0048)."""
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    arm_deg = Arm(30, -20, -30)
    corners = page.evaluate(_ARM_CORNERS, [shape, arm_deg, open_cm])
    # Before a heading of 0, right is the arena's x, and ahead its y.
    boxes = ArmSolid(mecanum.ARM, mecanum.ARM_PARTS).boxes(
        Pose(0, 0, 0), arm_deg, open_cm
    )

    def past_cm(corner: list[float], box) -> list[float]:
        """Returns how far past each pair of `box`'s sides `corner` is."""
        offset = [a - b for a, b in zip(corner, box.middle, strict=True)]
        return [
            abs(sum(a * b for a, b in zip(offset, axis, strict=True))) - half
            for axis, half in zip(box.axes, box.half, strict=True)
        ]

    half_length_cm, half_width_cm = (cm / 2 for cm in mecanum.OUTLINE_CM)
    filled = [[-math.inf] * 3 for _ in boxes]
    for corner in corners:
        pasts = [past_cm(corner, box) for box in boxes]
        inside = [i for i, past in enumerate(pasts) if max(past) < 0.15]
        over_robot = abs(corner[0]) < half_width_cm and abs(corner[1]) < half_length_cm
        assert inside or over_robot, corner
        for i in inside:
            filled[i] = [max(a, b) for a, b in zip(filled[i], pasts[i], strict=True)]
    # And no box is much bigger than what's drawn in it.
    assert all(min(sides) > -0.15 for sides in filled), filled


# Resolves to whether, with the clamp at `openCm`, each jaw of the robot of
# `shape`, the `arena` event's `robot`, reaches its finger.
_JAWS_REACH_FINGERS = """async ([shape, openCm]) => {
  const THREE = await import('three');
  const { Robot } = await import('./robot.js');
  const robot = new Robot(shape);
  robot.setClamp(openCm);
  robot.object.updateMatrixWorld(true);
  const box = (object) => new THREE.Box3().setFromObject(object, true);
  const reach = robot._fingers.map(({ finger, jaw }) => box(finger).intersectsBox(box(jaw)));
  robot.dispose();
  return reach;
}"""


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
@pytest.mark.parametrize("open_cm", [0, mecanum.ARM.clamp_open_cm])
def test_jaws_are_drawn_on_the_fingers(page: Page, served, open_cm):
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    assert page.evaluate(_JAWS_REACH_FINGERS, [shape, open_cm]) == [True, True]


def test_panel_hides_and_shows_with_the_view_taking_its_place(page: Page):
    canvas = "#scene canvas:not(#editor-overlay)"
    toggle = page.locator("#toggle-panel")
    beside_panel = page.locator(canvas).bounding_box()["width"]
    toggle.click()
    expect(page.locator("#panel")).to_be_hidden()
    expect(toggle).to_have_attribute("aria-expanded", "false")
    page.wait_for_function(
        f"document.querySelector({json.dumps(canvas)}).clientWidth > {beside_panel}",
        timeout=TIMEOUT_S * 1000,
    )

    toggle.click()
    expect(page.locator("#panel")).to_be_visible()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    # The editor's tools are in the panel, so it stays while editing.
    start_editing(page)
    expect(toggle).to_be_hidden()
    page.locator("#editor-done").click()
    expect(toggle).to_be_visible()


@pytest.mark.parametrize(
    ("button", "done"),
    [("#edit-arena", "#editor-done"), ("#open-garage", "#garage-done")],
)
def test_hidden_panel_shows_for_the_editor_and_the_garage(page: Page, button, done):
    page.locator("#toggle-panel").click()
    expect(page.locator("#panel")).to_be_hidden()
    # The editor's button is in the panel, so out of a pointer's reach.
    page.locator(button).dispatch_event("click")
    expect(page.locator(done)).to_be_visible()
    expect(page.locator("#toggle-panel")).to_have_attribute("aria-expanded", "true")


# Run in the page before its own scripts: lists, in
# `window.canvasEvents`, 'frame' as each animation frame starts, 'resize'
# when the 3D view's canvas is resized, and 'draw' when WebGL draws.
_LOG_CANVAS_EVENTS = """(() => {
  window.canvasEvents = [];
  const log = (event) => window.canvasEvents.push(event);
  const request = window.requestAnimationFrame.bind(window);
  let frameTime = null;
  window.requestAnimationFrame = (callback) => request((time) => {
    if (time !== frameTime) {
      frameTime = time;
      log('frame');
    }
    callback(time);
  });
  for (const side of ['width', 'height']) {
    const property = Object.getOwnPropertyDescriptor(HTMLCanvasElement.prototype, side);
    Object.defineProperty(HTMLCanvasElement.prototype, side, {
      ...property,
      set(value) {
        if (this.parentElement?.id === 'scene' && this.id !== 'editor-overlay') log('resize');
        property.set.call(this, value);
      },
    });
  }
  for (const name of ['drawArrays', 'drawElements']) {
    const draw = WebGL2RenderingContext.prototype[name];
    WebGL2RenderingContext.prototype[name] = function (...args) {
      log('draw');
      return draw.apply(this, args);
    };
  }
})();"""

# Run in the page: empties `window.canvasEvents`, then, from the next
# frame on, changes the panel's width on every frame, between its own and
# 100 pixels less, as the panel's slide does, but however slowly the page
# draws.
_PANEL_WIDTH_CHANGES_EACH_FRAME = """() => {
  window.canvasEvents = [];
  const panel = document.getElementById('panel');
  panel.style.transition = 'none';
  let narrower = false;
  const change = () => {
    narrower = !narrower;
    panel.style.marginRight = narrower ? '-100px' : '0px';
    requestAnimationFrame(change);
  };
  requestAnimationFrame(change);
}"""

# Returns how many times `window.canvasEvents` has the canvas resized,
# and the frames, counted from 0, that end with it resized and not drawn
# again.
_FRAMES_LEFT_BLANK = """() => {
  let frame = -1;
  let resizes = 0;
  let undrawn = false;
  const blank = [];
  for (const event of window.canvasEvents) {
    if (event === 'frame') {
      if (undrawn) blank.push(frame);
      undrawn = false;
      frame += 1;
    } else if (event === 'resize') {
      resizes += 1;
      undrawn = true;
    } else {
      undrawn = false;
    }
  }
  return { resizes, blank };
}"""


def test_view_is_drawn_after_each_resize_before_the_page_shows_it(page: Page):
    """Resizing the 3D view's canvas clears it, so a frame that resizes it
    must draw it again, or the page shows it blank: on every frame while
    the panel slides, if it's resized after drawing, as by a
    `ResizeObserver`. The test changes the panel's width itself, on every
    frame, as a slow machine can finish the slide before it's measured;
    and logs only from then, as a resize between frames, as when the
    arena arrives, is drawn by the next frame.
    """
    page.add_init_script(_LOG_CANVAS_EVENTS)
    page.reload()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    page.evaluate(_PANEL_WIDTH_CHANGES_EACH_FRAME)
    for _ in range(4):
        page.evaluate(_TWO_FRAMES)
    page.evaluate("window.canvasEvents.push('frame')")
    result = page.evaluate(_FRAMES_LEFT_BLANK)
    assert result["resizes"] >= 4
    assert result["blank"] == []


def test_name_tag_box_is_offered_while_the_robot_has_a_name(page: Page):
    box = page.locator("#name-tag")
    expect(page.locator("#open-garage")).to_be_visible()
    expect(box).to_be_hidden()

    open_garage(page)
    page.locator("#garage-name").fill("Zippy")
    page.locator("#garage-done").click()
    expect(box).to_be_visible()
    expect(box).to_be_checked()
    box.uncheck()
    page.evaluate(_TWO_FRAMES)

    open_garage(page)
    page.locator("#garage-name").fill("")
    page.locator("#garage-done").click()
    expect(box).to_be_hidden()


@pytest.mark.ci_seconds(35)
def test_every_look_is_built_without_giving_way(page: Page):
    """Every choice of each field, and a name both on the robot and above
    it, on the top and on the spoiler. A part that fails gives way to
    the robot without a look, which only a warning shows.
    """
    warnings = warnings_logged(page)
    open_garage(page)
    page.locator("#garage-name").fill("Rover 7")
    for part in PARTS:
        show_part(page, part)
        for value in page.locator(
            f'#garage-tiles [data-part="{part}"] [data-value]'
        ).evaluate_all("tiles => tiles.map((tile) => tile.dataset.value)"):
            tile(page, part, value).click()
            page.evaluate(_TWO_FRAMES)
    choose(page, "scheme", "custom")
    page.locator("#garage-body").fill("#ffffff")
    page.locator("#garage-accent").fill("#123456")
    choose(page, "topper", "spoiler")
    page.evaluate(_TWO_FRAMES)
    page.locator("#garage-done").click()
    page.evaluate(_TWO_FRAMES)
    assert warnings == []


@pytest.mark.parametrize("model", mecanum.MODELS)
def test_name_on_the_robot_shows_from_behind(page: Page, served, model: str):
    """The Engineer's arm doesn't stand on it, and no topper hides it."""
    _, simulation, *_ = served
    simulation.use_model(model)
    shape = view_server.arena_message(simulation)["robot"]
    shown = page.evaluate(
        """async (shape) => {
          const THREE = await import('three');
          const looks = await import('./looks.js');
          const shows = (topper) => {
            const robot = looks.dressedRobot(
              shape, { ...looks.DEFAULT_LOOK, topper, name: 'Zippy' },
            );
            robot.nameTag.removeFromParent();
            robot.object.updateMatrixWorld(true);
            const written = [];
            robot.object.traverse((part) => {
              const { material } = part;
              // The wheels' print is of this kind too; a topper's painting isn't.
              if (material?.isMeshStandardMaterial && material.map && material !== robot._wheelInk) {
                written.push(part);
              }
            });
            if (written.length !== 1) return `${written.length} names`;
            const box = new THREE.Box3().setFromObject(written[0]);
            // From behind, and from the Follow camera (`View._follow`).
            const eyes = [new THREE.Vector3(0, 45, 60), new THREE.Vector3(0, 75, 45)];
            const at = (from, to, share) => from + (to - from) * share;
            return eyes.flatMap((eye) => [0.1, 0.5, 0.9].flatMap((x) => [0.1, 0.5, 0.9].map((z) => {
              const point = new THREE.Vector3(
                at(box.min.x, box.max.x, x), box.max.y, at(box.min.z, box.max.z, z),
              );
              const ray = new THREE.Raycaster(eye, point.sub(eye).normalize());
              return ray.intersectObject(robot.object)[0]?.object === written[0];
            })));
          };
          return Object.fromEntries(
            Object.keys(looks.TOPPERS).map((topper) => [topper, shows(topper)]),
          );
        }""",
        shape,
    )
    assert shown == dict.fromkeys(shown, [True] * 18)


def test_no_topper_hides_the_heading_arrow_from_the_follow_camera(page: Page, served):
    """The arrow stays in view (ADR-0038). The Engineer has none."""
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    shown = page.evaluate(
        """async (shape) => {
          const THREE = await import('three');
          const looks = await import('./looks.js');
          const shows = (topper) => {
            const robot = looks.dressedRobot(shape, { ...looks.DEFAULT_LOOK, topper });
            robot.object.updateMatrixWorld(true);
            let arrow;
            robot.object.traverse((part) => {
              if (part.material === robot._arrow) arrow = part;
            });
            // Where `View._follow` puts the camera.
            const eye = new THREE.Vector3(0, 75, 45);
            const { index, attributes: { position } } = arrow.geometry;
            // The middle of each of its triangles, and a point near each corner.
            return Array.from({ length: index.count / 3 }, (_, i) => {
              const corners = [0, 1, 2].map((j) => arrow.localToWorld(
                new THREE.Vector3().fromBufferAttribute(position, index.getX(3 * i + j)),
              ));
              const middle = new THREE.Triangle(...corners).getMidpoint(new THREE.Vector3());
              return [middle, ...corners.map((corner) => corner.lerp(middle, 0.1))].map((point) => {
                const ray = new THREE.Raycaster(eye, point.sub(eye).normalize());
                return ray.intersectObject(robot.object)[0]?.object === arrow;
              });
            }).flat();
          };
          return Object.fromEntries(
            Object.keys(looks.TOPPERS).map((topper) => [topper, shows(topper)]),
          );
        }""",
        shape,
    )
    assert shown["none"]
    assert shown == dict.fromkeys(shown, [True] * len(shown["none"]))


def test_no_look_reaches_outside_the_robots_outline(page: Page, served):
    """Seen from above (ADR-0038): a part outside it would seem to go
    through walls. Measures what's drawn, with the wheels turned a few
    ways, but not the distance sensor's beam or the lights' halos.
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    reaches = page.evaluate(
        """async (shape) => {
          const THREE = await import('three');
          const looks = await import('./looks.js');
          const reach = (look) => {
            const robot = looks.dressedRobot(shape, { ...looks.DEFAULT_LOOK, ...look });
            const box = new THREE.Box3();
            for (const deg of [0, 10, 20, 45]) {
              robot.setWheelAngles([deg, deg, deg, deg]);
              robot.object.updateMatrixWorld(true);
              robot.object.traverseVisible((part) => {
                if (part.isMesh && part.material.blending === THREE.NormalBlending) {
                  box.expandByObject(part, true);
                }
              });
            }
            return [
              Math.max(-box.min.x, box.max.x), Math.max(-box.min.z, box.max.z),
            ];
          };
          const choices = {
            rim: looks.RIMS, decal: looks.DECALS, topper: looks.TOPPERS,
          };
          return Object.fromEntries(
            Object.entries(choices).flatMap(([part, values]) => Object.keys(values).map(
              (value) => [`${part} ${value}`, reach({ [part]: value })],
            )),
          );
        }""",
        shape,
    )
    assert {"rim orrery", "decal stripes", "topper wings"} <= reaches.keys()
    # Not "outside it", which a part whose place isn't a number never is.
    not_inside = {
        look: reach
        for look, reach in reaches.items()
        if not (
            reach[0] <= shape["width_cm"] / 2 and reach[1] <= shape["length_cm"] / 2
        )
    }
    assert not_inside == {}


def test_a_rims_moving_parts_turn_with_their_own_wheel(page: Page, served):
    """Not with the wheels' mean angle, as a topper's do: that stays still
    while the robot turns on the spot, its wheels turning both ways.
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    turned = page.evaluate(
        """async (shape) => {
          const looks = await import('./looks.js');
          const look = { ...looks.DEFAULT_LOOK, rim: 'orrery', topper: 'afterburner' };
          const robot = looks.dressedRobot(shape, look);
          robot.setWheelAngles([30, -30, 30, -30]);
          const under = (object, wheel) => {
            for (let at = object; at; at = at.parent) if (at === wheel) return true;
            return false;
          };
          return robot.spinners.map(({ object, ratio }) => [
            robot.wheels.findIndex((wheel) => under(object, wheel)),
            Math.round((object.rotation.z * 180) / Math.PI / ratio),
          ]);
        }""",
        shape,
    )
    # -1 for the topper's, on no wheel.
    assert {wheel for wheel, _ in turned} == {-1, 0, 1, 2, 3}
    expected = {-1: 0, 0: 30, 1: -30, 2: 30, 3: -30}
    assert all(deg == expected[wheel] for wheel, deg in turned), turned


@pytest.mark.parametrize("served", mecanum.MODELS, indirect=True)
def test_robots_share_shapes_but_no_material(page: Page, served):
    """A robot is a copy of one built before (`Robot._copy`). A material
    left shared would colour or light every robot as the last one, as the
    garage's pictures are drawn.
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    shapes, materials = page.evaluate(
        """async (shape) => {
          const { Robot } = await import('./robot.js');
          const used = (robot) => {
            const [shapes, materials] = [new Set(), new Set()];
            const add = (value) => {
              if (value?.isMaterial) materials.add(value);
            };
            robot.object.traverse(({ geometry, material }) => {
              if (geometry) shapes.add(geometry);
              add(material);
            });
            // Those kept in the robot's own fields too.
            for (const field of Object.values(robot)) {
              add(field);
              if (field?.constructor === Object) Object.values(field).forEach(add);
            }
            return [shapes, materials];
          };
          const [one, other] = [new Robot(shape), new Robot(shape)].map(used);
          return [0, 1].map((i) => [
            one[i].size, [...one[i]].filter((value) => other[i].has(value)).length,
          ]);
        }""",
        shape,
    )
    assert shapes[0] == shapes[1] > 0
    assert materials[0] > 0
    assert materials[1] == 0


def test_no_trail_needs_a_shader_program_the_robot_has_not_got(page: Page, served):
    """Compiling one stops the view for a while on Windows
    (`View.showArena`): in the garage as a trail is chosen, or in the
    arena as the robot first leaves a mark.
    """
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    robots, with_trail = page.evaluate(
        f"""async (shape) => {{
          {_TRAILS}
          const {{ Robot }} = await import('./robot.js');
          const renderer = new THREE.WebGLRenderer();
          const scene = new THREE.Scene();
          scene.add(new Robot(shape).object);
          renderer.compile(scene, camera);
          const robots = renderer.info.programs.length;
          const withTrail = each((trail, name) => {{
            trail.setLook(name, shape);
            scene.add(trail.object);
            renderer.compile(scene, camera);
            scene.remove(trail.object);
            return renderer.info.programs.length;
          }});
          renderer.dispose();
          return [robots, withTrail];
        }}""",
        shape,
    )
    assert robots > 0
    assert with_trail == dict.fromkeys(with_trail, robots)


# Run in the page before its own scripts: counts, in
# `window.programsLinked`, the shader programs WebGL links.
_COUNT_PROGRAMS = """(() => {
  window.programsLinked = 0;
  const link = WebGL2RenderingContext.prototype.linkProgram;
  WebGL2RenderingContext.prototype.linkProgram = function (...args) {
    window.programsLinked += 1;
    return link.apply(this, args);
  };
})();"""


@pytest.mark.ci_seconds(20)
def test_garage_compiles_no_shader_program(page: Page):
    """Compiling one stops the view for a while on Windows
    (`View.keepPrograms`). Opening the garage compiles none, nor does
    drawing every choice's picture, or pointing at it, nor typing a name
    or closing the garage a second time.
    """
    page.add_init_script(_COUNT_PROGRAMS)
    page.reload()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)

    def linked() -> int:
        page.evaluate(_TWO_FRAMES)
        return page.evaluate("window.programsLinked")

    def name_and_close() -> None:
        for name in ("Zip", ""):
            page.locator("#garage-name").fill(name)
            page.evaluate(_TWO_FRAMES)
        page.locator("#garage-done").click()

    before = linked()
    assert before > 0
    open_garage(page)
    for part in PARTS:
        show_part(page, part)
        wait_for_pictures(page, part)
        assert linked() == before, part
        for picture in page.locator(
            f'#garage-tiles [data-part="{part}"] [data-value]'
        ).all():
            picture.hover()
            assert linked() == before, part
    name_and_close()
    once = linked()
    open_garage(page)
    name_and_close()
    assert linked() == once


# Run in the page before its own scripts: counts, in `window.uploads`, the
# pictures sent to the graphics card, and in `window.textures`, the
# textures it has.
_COUNT_TEXTURES = """(() => {
  window.uploads = 0;
  window.textures = 0;
  const gl = WebGL2RenderingContext.prototype;
  const count = (name, add) => {
    const own = gl[name];
    gl[name] = function (...args) {
      add(args);
      return own.apply(this, args);
    };
  };
  const sent = (args) => { window.uploads += args.at(-1) instanceof HTMLCanvasElement; };
  count('texImage2D', sent);
  count('texSubImage2D', sent);
  count('createTexture', () => { window.textures += 1; });
  count('deleteTexture', () => { window.textures -= 1; });
})();"""


@pytest.mark.ci_seconds(15)
def test_trying_a_painted_choice_on_sends_no_picture_again(page: Page):
    """Sending them makes the garage stutter on Windows (`keepPaintings`).
    They're sent as the choices' pictures are drawn, and freed as the
    garage closes.
    """
    page.add_init_script(_COUNT_TEXTURES)
    page.reload()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)

    def count(name: str) -> int:
        page.evaluate(_TWO_FRAMES)
        return page.evaluate(f"window.{name}")

    # The garage keeps its shadow once it has opened.
    open_garage(page)
    page.locator("#garage-done").click()
    before = count("textures")
    open_garage(page)
    for part in ("rim", "decal", "topper"):
        show_part(page, part)
        wait_for_pictures(page, part)
        sent = count("uploads")
        assert sent > 0
        for picture in page.locator(
            f'#garage-tiles [data-part="{part}"] [data-value]'
        ).all():
            picture.hover()
            assert count("uploads") == sent, part
    # Its colours changed again and again, as while a colour is picked.
    choose(page, "decal", "flash")
    choose(page, "scheme", "custom")
    page.evaluate(_TWO_FRAMES)
    kept = count("textures")
    for blue in range(16, 26):
        page.locator("#garage-body").evaluate(
            """(field, colour) => {
              field.value = colour;
              field.dispatchEvent(new Event('input'));
            }""",
            f"#3040{blue:x}",
        )
        page.evaluate(_TWO_FRAMES)
    # Two sets of the decal's at most: three each.
    assert count("textures") <= kept + 3
    choose(page, "decal", "none")
    page.locator("#garage-done").click()
    assert count("textures") == before


@pytest.mark.ci_seconds(10)
def test_robot_look_is_kept_after_a_reload(page: Page):
    open_garage(page)
    choose(page, "scheme", "lava")
    choose(page, "trail", "paws")
    choose(page, "decal", "stripes")
    page.locator("#garage-number").fill("42")
    page.locator("#garage-number").dispatch_event("change")
    page.locator("#garage-name").fill("Zippy")
    page.locator("#garage-done").click()

    page.reload()
    open_garage(page)
    expect_look_shown(
        page,
        CLASSIC_LOOK
        | {"scheme": "lava", "decal": "stripes", "trail": "paws", "name": "Zippy"},
    )
    show_part(page, "decal")
    expect(page.locator("#garage-number")).to_have_value("42")


@pytest.mark.parametrize(
    "kept, shown",
    [
        ("{not JSON", CLASSIC_LOOK),
        (
            json.dumps(
                {"scheme": "lava", "rim": "square", "topper": 3, "name": "Z" * 20}
            ),
            CLASSIC_LOOK | {"scheme": "lava", "name": "Z" * 12},
        ),
        (
            json.dumps({"rim": "disc", "decal": "number"}),
            CLASSIC_LOOK | {"rim": "reactor", "decal": "stripes"},
        ),
        (json.dumps({"rim": "clockwork"}), CLASSIC_LOOK | {"rim": "orrery"}),
        (json.dumps({"trail": "circuit"}), CLASSIC_LOOK | {"trail": "coolant"}),
        (json.dumps({"trail": "rainbow"}), CLASSIC_LOOK | {"trail": "equaliser"}),
    ],
    ids=[
        "unreadable",
        "some-fields-wrong",
        "choices-since-replaced",
        "rim-since-replaced",
        "circuit-since-replaced",
        "rainbow-since-replaced",
    ],
)
def test_kept_look_is_shown_as_near_as_it_can_be(
    page: Page, kept: str, shown: dict[str, str]
):
    page.add_init_script(
        f"localStorage.setItem({json.dumps(LOOK_KEY)}, {json.dumps(kept)})"
    )
    page.reload()
    open_garage(page)
    expect_look_shown(page, shown)


# Run in the page before its own scripts: lists, in
# `window.picturesDrawn`, each of the garage's pictures as it's drawn, as
# the animation frame, counted from the page's first, and its part.
_LOG_PICTURES = """(() => {
  window.picturesDrawn = [];
  let frame = 0;
  const request = window.requestAnimationFrame.bind(window);
  window.requestAnimationFrame = (callback) => request((time) => {
    frame += 1;
    callback(time);
  });
  const draw = CanvasRenderingContext2D.prototype.drawImage;
  CanvasRenderingContext2D.prototype.drawImage = function (...args) {
    const set = this.canvas.closest('#garage-tiles .tiles');
    if (set) window.picturesDrawn.push([frame, set.dataset.part]);
    return draw.apply(this, args);
  };
})();"""


@pytest.mark.ci_seconds(10)
def test_a_tabs_pictures_change_with_the_look_as_it_is_pointed_at(page: Page):
    """A tab then shows the change from the start, rather than picture by
    picture. Each picture draws a robot: two in a frame would hold the
    page up, and those of tabs not pointed at, drawn after each change,
    would make the robot turn in jerks.
    """
    page.add_init_script(_LOG_PICTURES)
    page.reload()
    open_garage(page)
    for part in PARTS:
        show_part(page, part)
        wait_for_pictures(page, part)
    show_part(page, "scheme")
    page.evaluate(_TWO_FRAMES)
    page.evaluate("window.picturesDrawn = []")
    # Which changes no picture of a scheme.
    tile(page, "scheme", "lava").click()
    for _ in range(3):
        page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.picturesDrawn") == []

    count = page.locator('#garage-tiles [data-part="rim"] canvas').count()
    page.locator('#garage-parts [data-part="rim"]').hover()
    page.wait_for_function(
        f"window.picturesDrawn.length >= {count}", timeout=TIMEOUT_S * 1000
    )
    show_part(page, "rim")
    page.evaluate(_TWO_FRAMES)
    drawn = page.evaluate("window.picturesDrawn")
    # Each once, none of them as the tab opened, and no two in one frame.
    assert [part for _, part in drawn] == ["rim"] * count
    assert len({frame for frame, _ in drawn}) == count


@pytest.mark.ci_seconds(25)
def test_a_part_changed_leaves_the_other_tabs_pictures_as_they_are(page: Page):
    """A picture shows its own choice on a robot otherwise plain
    (`Garage._pictureLook`): with the look's other parts on it, changing
    one would draw every other tab's pictures again as they open.
    """
    page.add_init_script(_LOG_PICTURES)
    page.reload()
    open_garage(page)

    def show_every_part() -> None:
        for part in PARTS:
            show_part(page, part)
            wait_for_pictures(page, part)
            # One picture a frame, were any to be drawn again.
            for _ in range(5):
                page.evaluate(_TWO_FRAMES)

    show_every_part()
    page.evaluate("window.picturesDrawn = []")
    choose(page, "rim", "hypno")
    choose(page, "topper", "wings")
    choose(page, "trail", "paws")
    choose(page, "decal", "stripes")
    show_every_part()
    assert page.evaluate("window.picturesDrawn") == []

    show_part(page, "decal")
    page.locator("#garage-number").fill("42")
    page.locator("#garage-number").dispatch_event("change")
    show_every_part()
    # Racing stripes', which shows the number.
    drawn = page.evaluate("window.picturesDrawn")
    assert [part for _, part in drawn] == ["decal"]


def test_custom_picture_follows_a_colour_as_it_is_dragged(page: Page):
    """Dragging a colour picker can change the look on every frame, before
    a picture begun in the last one is drawn.
    """
    page.add_init_script(_LOG_PICTURES)
    page.reload()
    open_garage(page)
    choose(page, "scheme", "custom")
    wait_for_pictures(page, "scheme")
    page.evaluate(
        """() => {
          window.picturesDrawn = [];
          const body = document.getElementById('garage-body');
          let shade = 0;
          const drag = () => {
            shade = (shade + 1) % 256;
            body.value = `#0000${shade.toString(16).padStart(2, '0')}`;
            body.dispatchEvent(new Event('input'));
            requestAnimationFrame(drag);
          };
          requestAnimationFrame(drag);
        }"""
    )
    page.wait_for_function(
        "window.picturesDrawn.length >= 3",
        timeout=TIMEOUT_S * 1000,
    )


# The farthest any point of a topper may reach from the middle of its
# picture, in shares of the picture's half width or half height: short
# of its edge.
TOPPER_REACH_LIMIT = 0.97

# Resolves to the farthest each topper's points reach from the middle of
# the topper picture, in shares of its half width or half height, for a
# robot of `shape`, the `arena` event's `robot`. A topper's parts are
# those `dressedRobot` adds to a robot without a look, as it adds them
# last when the look has no name.
_TOPPER_REACH = """async (shape) => {
  const THREE = await import('three');
  const { dressedRobot, DEFAULT_LOOK, TOPPERS } = await import('./looks.js');
  const { PICTURE_ASPECT, PICTURE_VIEWS } = await import('./garage.js');
  const [position, target, fov] = PICTURE_VIEWS.above(shape);
  const camera = new THREE.PerspectiveCamera(fov, PICTURE_ASPECT, 1, 500);
  camera.position.set(...position);
  camera.lookAt(...target);
  camera.updateMatrixWorld();
  const plain = dressedRobot(shape, DEFAULT_LOOK);
  const plainParts = plain.object.children.length;
  plain.dispose();
  const reach = {};
  const point = new THREE.Vector3();
  for (const topper of Object.keys(TOPPERS)) {
    const robot = dressedRobot(shape, { ...DEFAULT_LOOK, topper });
    robot.object.updateMatrixWorld(true);
    reach[topper] = 0;
    for (const part of robot.object.children.slice(plainParts)) {
      part.traverse((object) => {
        if (!object.isMesh) return;
        const corners = object.geometry.getAttribute('position');
        for (let i = 0; i < corners.count; i++) {
          point.fromBufferAttribute(corners, i).applyMatrix4(object.matrixWorld).project(camera);
          reach[topper] = Math.max(reach[topper], Math.abs(point.x), Math.abs(point.y));
        }
      });
    }
    robot.dispose();
  }
  return reach;
}"""


def test_each_topper_is_whole_in_its_picture(page: Page, served):
    _, simulation, *_ = served
    shape = view_server.arena_message(simulation)["robot"]
    reach = page.evaluate(_TOPPER_REACH, shape)
    assert all(reach[topper] > 0 for topper in reach if topper != "none"), reach
    too_far = {
        topper: round(share, 2)
        for topper, share in reach.items()
        if share > TOPPER_REACH_LIMIT
    }
    assert not too_far


def test_pointing_at_a_picture_tries_it_on_and_only_a_click_keeps_it(page: Page):
    open_garage(page)
    show_part(page, "rim")
    note = page.locator("#garage-trying")
    tile(page, "rim", "hypno").hover()
    expect(note).to_have_text("Trying on Hypno rims · click to keep it")
    page.locator("#garage-name").hover()
    expect(note).to_be_hidden()
    assert page.evaluate(f"localStorage.getItem({json.dumps(LOOK_KEY)})") is None

    tile(page, "rim", "hypno").click()
    expect(note).to_be_hidden()
    expect_look_shown(page, CLASSIC_LOOK | {"rim": "hypno"})
    kept = page.evaluate(f"localStorage.getItem({json.dumps(LOOK_KEY)})")
    assert json.loads(kept)["rim"] == "hypno"


def test_garage_buttons_stay_in_view_while_the_panel_scrolls(page: Page):
    open_garage(page)
    panel = page.locator("#panel")
    assert panel.evaluate("(panel) => panel.scrollHeight > panel.clientHeight")
    for end in ("0", "panel.scrollHeight"):
        panel.evaluate(f"(panel) => panel.scrollTo(0, {end})")
        for button in ("#garage-random", "#garage-reset", "#garage-done"):
            expect(page.locator(button)).to_be_in_viewport(ratio=1)


def test_look_that_fails_to_build_gives_way_to_the_robot_without_one(page: Page):
    warnings = warnings_logged(page)

    def failing(route):
        body = route.fetch().text()
        start = "export function dressedRobot(shape, look) {"
        assert start in body
        route.fulfill(
            body=body.replace(start, f"{start} throw new Error('a part failed');"),
            content_type="text/javascript",
        )

    page.route("**/looks.js", failing)
    page.reload()
    expect(page.locator("#open-garage")).to_be_visible()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    open_garage(page)
    page.evaluate(_TWO_FRAMES)
    page.locator("#garage-done").click()
    page.evaluate(_TWO_FRAMES)
    assert any("could not be built" in warning for warning in warnings)


def test_view_works_without_the_garage_when_it_fails_to_load(page: Page):
    warnings = warnings_logged(page)
    page.route(
        "**/garage.js",
        lambda route: route.fulfill(
            body="this isn't JavaScript(", content_type="text/javascript"
        ),
    )
    page.reload()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    expect(page.locator("#open-garage")).to_be_hidden()
    assert any("garage could not be loaded" in warning for warning in warnings)


# Driving from the keyboard (ADR-0047). The simulation's clock stands
# still, so a motion steered once is kept until another.


def wait_for_motion(simulation: Simulation, expected: Motion) -> None:
    deadline = time.monotonic() + TIMEOUT_S
    while (motion := simulation.snapshot().motion) != expected:
        assert time.monotonic() < deadline, f"still {motion}, not {expected}"
        time.sleep(0.02)


def steering_sent(page: Page) -> list[str]:
    """Returns the list the page's requests to steer go in, from now on."""
    sent: list[str] = []
    page.on(
        "request",
        lambda request: request.url.endswith("/steer") and sent.append(request.url),
    )
    return sent


def start_driving(page: Page) -> None:
    page.locator("#drive").click()
    expect(page.locator("#drive-bar")).to_be_visible()


def test_keys_drive_the_robot_only_in_drive_mode(page: Page, served):
    _, simulation, *_ = served
    expect(page.locator("#drive")).to_be_visible()
    expect(page.locator("#drive-bar")).to_be_hidden()
    # The simulator would ignore it.
    steered = steering_sent(page)
    page.keyboard.press("w")
    start_driving(page)
    assert steered == []

    page.keyboard.down("w")
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))
    expect(page.locator('[data-key="KeyW"]')).to_contain_class("held")
    expect(page.locator("#move-left")).to_have_text("Driven from the keyboard.")
    # No faster on a diagonal, and turning as it goes.
    page.keyboard.down("d")
    page.keyboard.down("q")
    diagonal = 30 / math.hypot(1, 1)
    wait_for_motion(simulation, mecanum.motion(diagonal, diagonal, 90))
    for key in "dqw":
        page.keyboard.up(key)
    wait_for_motion(simulation, STOPPED)

    page.locator("#drive-stop").click()
    expect(page.locator("#drive-bar")).to_be_hidden()
    assert not simulation.drive_mode


def test_held_keys_steer_again_while_held(page: Page, served):
    _, simulation, clock, _ = served
    start_driving(page)
    page.keyboard.down("w")
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))
    # Past what one request keeps the robot going for.
    clock.now_s += view_server.STEER_HOLD_S * 2
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))
    page.keyboard.up("w")
    wait_for_motion(simulation, STOPPED)


def test_fastest_speed_is_one_the_simulator_takes(page: Page, served):
    _, simulation, *_ = served
    start_driving(page)
    speed = page.locator("#drive-speed")
    expect(speed).to_have_attribute("max", str(mecanum.FASTEST_CM_S))
    # Keeps the focus, which the keys drive past.
    speed.press("End")
    page.keyboard.down("s")
    page.keyboard.down("e")
    wait_for_motion(simulation, mecanum.motion(0, -mecanum.FASTEST_CM_S, -240))


def test_controls_used_with_the_mouse_arent_outlined_while_driving(page: Page, served):
    _, simulation, *_ = served
    start_driving(page)
    speed = page.locator("#drive-speed")
    box = speed.bounding_box()
    middle_y = box["y"] + box["height"] / 2
    page.mouse.move(box["x"] + box["width"] / 3, middle_y)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] + 5, middle_y, steps=3)
    page.mouse.up()
    page.keyboard.down("w")
    wait_for_motion(simulation, mecanum.motion(0, mecanum.FASTEST_CM_S, 0))
    expect(page.locator(":focus-visible")).to_have_count(0)

    # From the keyboard, its outline says where the focus is.
    speed.press("ArrowLeft")
    expect(page.locator("#drive-speed:focus-visible")).to_have_count(1)


def test_losing_the_focus_or_a_shortcut_lets_go_of_the_keys(page: Page, served):
    _, simulation, *_ = served
    start_driving(page)
    for let_go in (
        lambda: page.evaluate("window.dispatchEvent(new Event('blur'))"),
        lambda: page.keyboard.press("Control"),
    ):
        page.keyboard.down("w")
        wait_for_motion(simulation, mecanum.motion(0, 30, 0))
        let_go()
        wait_for_motion(simulation, STOPPED)
        page.keyboard.up("w")


def test_drive_keys_dont_choose_from_a_list_with_the_focus(page: Page, served):
    _, simulation, *_ = served
    start_driving(page)
    models = page.locator("#robot-model")
    models.focus()
    # The first letter of Engineer.
    page.keyboard.down("e")
    wait_for_motion(simulation, mecanum.motion(0, 0, -90))
    expect(models).to_have_value("mecanum")


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_keys_move_the_engineers_arm(page: Page, served):
    _, simulation, clock, _ = served
    start_driving(page)
    steps = {
        "k": lambda now, was: now.joint2 < was.joint2,
        "i": lambda now, was: now.joint2 > was.joint2,
        "j": lambda now, was: now.joint1 > was.joint1,
        "l": lambda now, was: now.joint1 < was.joint1,
    }
    for key, moved in steps.items():
        was = simulation.snapshot().arm_deg
        with page.expect_response("**/steer"):
            page.keyboard.down(key)
        expect(page.locator(f'[data-key="Key{key.upper()}"]')).to_contain_class("held")
        clock.now_s += view_server.STEER_HOLD_S / 2
        now = simulation.snapshot().arm_deg
        assert moved(now, was), f"{key}: from {was} to {now}"
        with page.expect_response("**/steer"):
            page.keyboard.up(key)
        expect(page.locator(".held")).to_have_count(0)


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_arm_moves_at_its_own_sliders_speed(page: Page, served):
    _, simulation, clock, _ = served
    start_driving(page)
    speed = page.locator("#arm-speed")
    expect(speed).to_have_attribute("max", str(mecanum.FASTEST_ARM_DEG_S))
    # The simulator takes its fastest, and its slowest.
    for end in ("max", "min"):
        speed.press("End" if end == "max" else "Home")
        deg_s = int(speed.get_attribute(end))
        expect(page.locator("#arm-speed-shown")).to_have_text(f"{deg_s}°/s")
        before = simulation.snapshot().arm_deg.joint2
        with page.expect_response("**/steer") as answer:
            page.keyboard.down("k")
        assert answer.value.ok
        clock.now_s += 0.1
        lowered = before - simulation.snapshot().arm_deg.joint2
        assert lowered == pytest.approx(deg_s * 0.1)
        with page.expect_response("**/steer"):
            page.keyboard.up("k")
        expect(page.locator(".held")).to_have_count(0)


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_space_switches_the_clamp_once_a_press_and_presses_no_button(
    page: Page, served
):
    _, simulation, *_ = served
    start_driving(page)
    page.locator("#drive-stop").focus()
    for closes in (False, True):
        with page.expect_response("**/clamp"):
            page.keyboard.down(" ")
        # Held, a key is pressed again and again.
        page.keyboard.down(" ")
        page.keyboard.up(" ")
        page.evaluate(_TWO_FRAMES)
        assert simulation.clamp_closes() == closes
    assert simulation.drive_mode
    expect(page.locator("#drive-bar")).to_be_visible()


def test_arm_keys_come_and_go_with_the_engineer(page: Page, served):
    server, simulation, *_ = served
    start_driving(page)
    arm_controls = page.locator("#arm-controls")
    expect(arm_controls).to_be_hidden()
    steered = steering_sent(page)
    page.keyboard.press("k")
    page.keyboard.press(" ")
    page.evaluate(_TWO_FRAMES)
    assert steered == []

    server.set_model("engineer")
    expect(arm_controls).to_be_visible()
    page.keyboard.down("w")
    page.keyboard.down("k")
    expect(page.locator(".held")).to_have_count(2)
    # Let go of the arm's key alone.
    server.set_model("mecanum")
    expect(page.locator(".held")).to_have_count(1)
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))


@pytest.mark.parametrize("button", ["#edit-arena", "#open-garage"])
def test_leaving_the_arena_turns_drive_mode_off_and_hides_its_buttons(
    page: Page, served, button
):
    _, simulation, *_ = served
    start_driving(page)
    page.locator(button).click()
    expect(page.locator("#drive-bar")).to_be_hidden()
    expect(page.locator("#drive")).to_be_hidden()
    expect(page.locator("#start-again")).to_be_hidden()
    deadline = time.monotonic() + TIMEOUT_S
    while simulation.drive_mode:
        assert time.monotonic() < deadline, "drive mode is still on"
        time.sleep(0.02)

    # As another page driving: this one's keys are its editor's or garage's.
    steered = steering_sent(page)
    simulation.set_drive_mode(True)
    page.wait_for_function("window.driveModeSent", timeout=TIMEOUT_S * 1000)
    page.keyboard.press("w")
    page.evaluate(_TWO_FRAMES)
    assert steered == []


def test_start_again_puts_the_robot_back_and_leaves_drive_mode_on(page: Page, served):
    _, simulation, clock, _ = served
    start = simulation.snapshot()
    simulation.start_move(mecanum.motion(0, 10, 0), 5)
    clock.now_s += 5
    start_driving(page)
    # The default arena's too, which has no file to read again.
    page.locator("#start-again").click()
    deadline = time.monotonic() + TIMEOUT_S
    while (again := simulation.snapshot()).start_id == start.start_id:
        assert time.monotonic() < deadline, "the simulation hasn't started again"
        time.sleep(0.02)
    assert again.pose == start.pose
    expect(page.locator("#position")).to_have_text(readings(start)["#position"])

    page.keyboard.down("w")
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))
    expect(page.locator(":focus-visible")).to_have_count(0)


def test_page_on_another_computer_only_says_the_robot_is_driven(
    page: Page, served, monkeypatch
):
    _, simulation, *_ = served
    # Refused the arena files, which the browser logs as an error: so the
    # page as it first loaded gets them, and nothing asks for them after.
    expect(page.locator("#arena-file")).to_be_visible()
    listing = {"folder": "", "files": [], "current": None}
    page.route("**/arenas", lambda route: route.fulfill(json=listing))
    monkeypatch.setattr(view_server._Handler, "_from_this_computer", lambda _: False)
    page.reload()
    expect(page.locator("#connection")).to_contain_class("connected")
    simulation.set_drive_mode(True)
    expect(page.locator("#drive-watching")).to_be_visible()
    expect(page.locator("#drive-controls")).to_be_hidden()
    expect(page.locator("#drive")).to_be_hidden()
    expect(page.locator("#start-again")).to_be_hidden()

    page.keyboard.press("w")
    page.evaluate(_TWO_FRAMES)
    assert simulation.snapshot().motion == STOPPED


@pytest.fixture
def blocks_page(page: Page):
    """Returns the blocks page, opened from the view's button. After the
    test, fails it if the page logged an error or threw one.
    """
    with page.expect_popup() as opened:
        page.locator("#open-blocks").click()
    blocks = opened.value
    errors: list[str] = []
    blocks.on("console", lambda m: m.type == "error" and errors.append(m.text))
    blocks.on("pageerror", lambda error: errors.append(f"uncaught: {error.stack}"))
    expect(blocks.locator("#status")).to_have_text("Ready.")
    yield blocks
    blocks.close()
    assert not errors, "\n".join(errors)


# The blocks the page's lists offer, as Blockly saves blocks.
_OFFERED = """() => {
  const workspace = Blockly.getMainWorkspace();
  const lists = workspace.options.languageTree.contents.flatMap((list) => (
    list.custom ? workspace.getToolboxCategoryCallback(list.custom)(workspace)
      : list.contents));
  return lists.filter(({ kind }) => kind === 'block' || kind === 'BLOCK')
    .map(({ type, fields, inputs }) => ({ type, fields, inputs }));
}"""

# Puts the block it's given, as Blockly saves it, after the last under the
# start block.
_ADD_BLOCK = """(saved) => {
  const workspace = Blockly.getMainWorkspace();
  const block = Blockly.serialization.blocks.append(saved, workspace);
  let last = workspace.getBlocksByType('start')[0];
  while (last.getNextBlock()) last = last.getNextBlock();
  last.nextConnection.connect(block.previousConnection);
}"""

_STOP = {"type": "stop"}


def _name_new(blocks: Page, category: str, button: str, name: str) -> None:
    """Makes a variable or function, as a student does."""
    blocks.get_by_role("treeitem", name=category).click()
    blocks.locator(".blocklyFlyoutButton", has_text=button).click()
    blocks.locator("#name").fill(name)
    blocks.locator("#ok").click()
    blocks.wait_for_function(
        """(name) => Blockly.getMainWorkspace().getVariableMap().getAllVariables()
          .some((each) => each.getName() === name)""",
        arg=name,
    )


def test_every_block_on_the_page_has_its_python(blocks_page: Page):
    types = blocks_page.evaluate("Object.keys(Blockly.Blocks)")
    ours = {kind for kind in types if not kind.startswith("number ")}
    assert ours == {*BLOCKS, *EXPRESSIONS, "start", "define"}
    _name_new(blocks_page, "Variables", "Make a Variable", "x")
    _name_new(blocks_page, "Functions", "Create a new function", "dance")

    offered = {block["type"]: block for block in blocks_page.evaluate(_OFFERED)}
    assert offered.keys() == BLOCKS.keys() | EXPRESSIONS.keys()
    python = blocks_page.locator("#python")
    expect(python).to_contain_text("def dance():")
    without = python.text_content()

    def filled(kind: str) -> dict:
        """Returns the block, with a comparison in each gap that comes
        empty.
        """
        known = BLOCKS.get(kind) or EXPRESSIONS[kind]
        inputs = {
            name: {"block": offered["compare"]}
            for name, takes in known.values.items()
            if takes == "truth"
        }
        return {**offered[kind], "inputs": {**offered[kind]["inputs"], **inputs}}

    for kind in offered:
        block = filled(kind)
        if kind in EXPRESSIONS:
            holder, gap = (
                ("if", "test") if EXPRESSIONS[kind].truth else ("set", "value")
            )
            block = {**offered[holder], "inputs": {gap: {"block": block}}}
        elif kind == "break_loop":
            around = offered["repeat"]
            inputs = {**around["inputs"], "body": {"block": block}}
            block = {**around, "inputs": inputs}
        blocks_page.evaluate(_ADD_BLOCK, block)
        expect(python).not_to_have_text(without, use_inner_text=True)
        # As it comes, it's within the simulator's limits.
        expect(python).not_to_be_empty()
        expect(blocks_page.locator("#status")).to_have_text("Ready.")
        blocks_page.evaluate(
            """() => {
              const [start] = Blockly.getMainWorkspace().getBlocksByType('start');
              start.getNextBlock().dispose();
            }"""
        )
        expect(python).to_have_text(without, use_inner_text=True)


def test_a_function_is_made_renamed_and_run(blocks_page: Page):
    _name_new(blocks_page, "Functions", "Create a new function", "my dance")
    python = blocks_page.locator("#python")
    expect(python).to_contain_text("def my_dance():")
    blocks_page.evaluate(
        """() => {
          const map = Blockly.getMainWorkspace().getVariableMap();
          map.renameVariable(map.getVariablesOfType('function')[0], 'spin');
        }"""
    )
    expect(python).to_contain_text("def spin():")


def test_whats_wrong_with_the_blocks_is_said(blocks_page: Page):
    blocks_page.evaluate(_ADD_BLOCK, {"type": "if"})
    status = blocks_page.locator("#status")
    expect(status).to_contain_text("empty gap")
    expect(blocks_page.locator("#python")).to_be_empty()


def test_the_values_are_shown_as_they_change(blocks_page: Page, served):
    server, simulation, *_ = served
    values = blocks_page.locator("#values")
    distance = f"{simulation.snapshot().distance_cm:.1f} cm"
    expect(values.locator("dt")).to_have_text(["Distance to obstacle"])
    expect(values.locator("dd")).to_have_text([distance])
    # As a student may call it.
    server.block_runner._values = {"<b>laps</b>": "1"}
    expect(values.locator("dt")).to_have_text(["Distance to obstacle", "<b>laps</b>"])
    server.block_runner._values = {"<b>laps</b>": "2"}
    expect(values.locator("dd")).to_have_text([distance, "2"])


def test_the_block_thats_running_lights_up(blocks_page: Page, served):
    server, *_ = served
    blocks_page.evaluate(_ADD_BLOCK, {"type": "repeat", "id": "around"})
    blocks_page.evaluate(_ADD_BLOCK, {"type": "stop", "id": "halt"})
    lit = blocks_page.locator(".blocklyHighlighted")
    expect(lit).to_have_count(0)
    for block in ("around", "halt"):
        server.block_runner._block = block
        expect(lit).to_have_count(1)
        expect(lit).to_have_attribute("data-id", block)
    # One that has been deleted, or is on another page.
    server.block_runner._block = "gone"
    expect(lit).to_have_count(0)
    server.block_runner._block = "halt"
    expect(lit).to_have_count(1)
    server.block_runner._block = None
    expect(lit).to_have_count(0)


def _block_count(blocks: Page) -> int:
    return blocks.evaluate("Blockly.getMainWorkspace().getAllBlocks().length")


def test_a_reload_keeps_blocks_that_arent_saved(blocks_page: Page):
    expect(blocks_page.locator("#project")).to_have_text("New project")
    _name_new(blocks_page, "Variables", "Make a Variable", "laps")
    blocks_page.evaluate(_ADD_BLOCK, _STOP)
    expect(blocks_page.locator("#project")).to_have_text("New project (not saved)")
    blocks_page.reload()
    expect(blocks_page.locator("#python")).to_contain_text("got.mecanum_stop()")
    expect(blocks_page.locator("#project")).to_have_text("New project (not saved)")
    assert _block_count(blocks_page) == 2
    variables = "Blockly.getMainWorkspace().getVariableMap().getAllVariables().length"
    assert blocks_page.evaluate(variables) == 1


def test_a_project_is_saved_and_opened_again(blocks_page: Page, served):
    server, *_ = served
    name = blocks_page.locator("#project")
    blocks_page.evaluate(_ADD_BLOCK, _STOP)
    blocks_page.locator("#save").click()
    blocks_page.locator("#name").fill("maze")
    blocks_page.locator("#ok").click()
    expect(name).to_have_text("maze.blocks")
    expect(blocks_page.locator("#save")).to_be_disabled()
    assert server.project_files() == ["maze.blocks"]

    # Saved again to the same file, after a reload.
    blocks_page.reload()
    expect(name).to_have_text("maze.blocks")
    blocks_page.evaluate(_ADD_BLOCK, _STOP)
    expect(name).to_have_text("maze.blocks (not saved)")
    blocks_page.keyboard.press("Control+s")
    expect(name).to_have_text("maze.blocks")

    blocks_page.locator("#new").click()
    expect(name).to_have_text("New project")
    assert _block_count(blocks_page) == 1
    blocks_page.locator("#open").click()
    blocks_page.get_by_role("button", name="maze.blocks").click()
    expect(name).to_have_text("maze.blocks")
    assert _block_count(blocks_page) == 3
    expect(blocks_page.locator("#python")).to_contain_text("got.mecanum_stop()")


def test_leaving_unsaved_blocks_asks_first(blocks_page: Page):
    blocks_page.evaluate(_ADD_BLOCK, _STOP)
    expect(blocks_page.locator("#project")).to_have_text("New project (not saved)")
    blocks_page.locator("#new").click()
    blocks_page.get_by_role("button", name="Stay").click()
    assert _block_count(blocks_page) == 2
    blocks_page.locator("#new").click()
    blocks_page.get_by_role("button", name="Leave").click()
    expect(blocks_page.locator("#project")).to_have_text("New project")
    assert _block_count(blocks_page) == 1


@pytest.mark.parametrize(
    "blocks", [[{"type": "unheard_of"}], [], [{"type": "start"}, {"type": "start"}]]
)
def test_a_project_the_page_cant_read_changes_nothing(
    blocks_page: Page, served, blocks
):
    server, *_ = served
    workspace = {"blocks": {"languageVersion": 0, "blocks": blocks}}
    (server.arena_folder / "odd.blocks").write_text(
        json.dumps({"version": 1, "workspace": workspace}), encoding="utf-8"
    )
    blocks_page.evaluate(_ADD_BLOCK, _STOP)
    blocks_page.locator("#open").click()
    blocks_page.get_by_role("button", name="Leave").click()
    blocks_page.get_by_role("button", name="odd.blocks").click()
    expect(blocks_page.locator("#status")).to_contain_text("odd.blocks has blocks")
    expect(blocks_page.locator("#project")).to_have_text("New project (not saved)")
    assert _block_count(blocks_page) == 2


def test_blocks_run_and_stop(blocks_page: Page, served, monkeypatch):
    server, *_ = served
    ran = []

    def run(program: Program) -> None:
        ran.append(program)
        server.block_runner._set("running")

    monkeypatch.setattr(server.block_runner, "run", run)
    monkeypatch.setattr(
        server.block_runner, "stop", lambda: server.block_runner._set("stopped")
    )
    start, stop = blocks_page.locator("#run"), blocks_page.locator("#stop")
    expect(stop).to_be_disabled()
    blocks_page.evaluate(_ADD_BLOCK, _STOP)
    start.click()
    expect(blocks_page.locator("#status")).to_have_text("Running…")
    expect(start).to_be_disabled()
    assert [program.python for program in ran] == [
        program_for([{"type": "stop"}], "127.0.0.1").python
    ]
    stop.click()
    expect(blocks_page.locator("#status")).to_have_text("Stopped.")
    expect(start).to_be_enabled()


def test_the_blocks_button_goes_back_to_the_blocks_page(page: Page, blocks_page: Page):
    blocks_page.evaluate(_ADD_BLOCK, _STOP)
    page.locator("#open-blocks").click()
    page.evaluate(_TWO_FRAMES)
    assert len(page.context.pages) == 2
    assert blocks_page.evaluate("Blockly.getMainWorkspace().getAllBlocks().length") == 2
