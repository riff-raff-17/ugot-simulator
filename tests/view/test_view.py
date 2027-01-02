"""The view's page: connecting, drawing, camera picture, panel, screen,
sound, warnings, stars, orbit framing, and the Engineer's arm.
"""

import json
import logging
import math
import time
from dataclasses import replace

import pytest
from PIL import Image, ImageChops
from playwright.sync_api import Browser, Page, expect
from playwright.sync_api import Error as PlaywrightError

from ugot_simulator import camera, mecanum, view_server
from ugot_simulator.arena import (
    Arena,
    Obstacle,
    Pose,
    Prop,
    Star,
)
from ugot_simulator.arena_file import (
    arena_from_json,
    default_arena_json,
)
from ugot_simulator.arm_contact import ArmSolid
from ugot_simulator.simulation import Arm

from .helpers import (
    _CLEAR_PICTURE,
    _COUNT_SHADER_COMPILES,
    _NO_ANTIALIASING,
    _PICTURE_DRAWN,
    _SET_HIDDEN,
    _TWO_FRAMES,
    PAGE_SIZE,
    TIMEOUT_S,
    readings,
    robot_shape,
    scene_picture,
    start_editing,
)

# Drawing in software takes all the CPU there is, so beside other tests
# these would gain nothing, and would delay tests that run in real time.
pytestmark = pytest.mark.serial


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


def test_panel_shows_the_robots_camera_until_folded(page: Page, served):
    _, simulation, clock, _ = served
    picture = page.locator("#camera-picture")
    expect(picture).to_be_visible()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    page.locator("#camera-section summary").click()
    expect(picture).to_be_hidden()
    page.evaluate(_CLEAR_PICTURE)
    simulation.start_move(mecanum.motion(0, 10, 0), 1)
    clock.now_s += 1
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    page.evaluate(_TWO_FRAMES)
    assert not page.evaluate(_PICTURE_DRAWN)


def test_camera_picture_isnt_drawn_with_the_panel_closed(page: Page, served):
    _, simulation, clock, _ = served
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    toggle = page.locator("#toggle-panel")
    toggle.click()
    expect(page.locator("#panel")).to_be_hidden()
    page.evaluate(_CLEAR_PICTURE)
    simulation.start_move(mecanum.motion(0, 10, 0), 1)
    clock.now_s += 1
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    page.evaluate(_TWO_FRAMES)
    assert not page.evaluate(_PICTURE_DRAWN)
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


def open_counting_draws(
    open_page, *, init_scripts: tuple[str, ...] = (), routes: tuple = ()
) -> Page:
    """Opens the page with `window.draws`, once it has drawn the robot."""
    page = open_page(init_scripts=(_COUNT_DRAWS, *init_scripts), routes=routes)
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    return page


def expect_drawn(page: Page) -> None:
    """Waits until the view has drawn since `window.draws` was last 0."""
    page.wait_for_function("window.draws > 0", timeout=TIMEOUT_S * 1000)


def expect_drawing_stops(page: Page) -> None:
    assert page.evaluate(_STOPS_DRAWING, TIMEOUT_S * 1000)


@pytest.mark.ci_seconds(12)
def test_view_is_drawn_when_what_it_shows_changes_and_only_then(open_page, served):
    server, simulation, clock, _ = served
    page = open_counting_draws(open_page)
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


def test_view_goes_on_drawing_while_lights_breathe_and_a_sound_plays(open_page, served):
    server, *_ = served
    page = open_counting_draws(open_page)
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


def test_view_is_drawn_when_a_cards_picture_loads_late(open_page, served):
    _, simulation, *_ = served
    held = []
    page = open_counting_draws(open_page, routes=(("**/card-picture*", held.append),))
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
    open_page, served
):
    """The robot camera's pass draws with the shadows of the view's last
    frame, so once more after a change. The robot's own shadow shows in
    its picture, and jumps with it back to its start.
    """
    _, simulation, clock, _ = served
    page = open_counting_draws(open_page)
    expect_drawing_stops(page)
    simulation.start_move(mecanum.motion(0, 10, 0), 1)
    clock.now_s += 1
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    expect_drawn(page)
    expect_drawing_stops(page)
    simulation.reset()
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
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


# Counts shadow-map render passes (`window.shadowPasses`) and copies into
# `#camera-picture` (`window.cameraCopies`).
_COUNT_PASSES = """(() => {
  window.shadowPasses = 0;
  window.cameraCopies = 0;
  let bound = null;
  let counted = false;
  const gl = WebGL2RenderingContext.prototype;
  const bind = gl.bindFramebuffer;
  gl.bindFramebuffer = function (target, framebuffer) {
    bound = framebuffer;
    counted = false;
    return bind.call(this, target, framebuffer);
  };
  for (const name of ['drawArrays', 'drawElements']) {
    const draw = gl[name];
    gl[name] = function (...args) {
      if (bound !== null && !counted) {
        window.shadowPasses += 1;
        counted = true;
      }
      return draw.apply(this, args);
    };
  }
  const copy = CanvasRenderingContext2D.prototype.drawImage;
  CanvasRenderingContext2D.prototype.drawImage = function (...args) {
    if (this.canvas.id === 'camera-picture') window.cameraCopies += 1;
    return copy.apply(this, args);
  };
})();"""


def test_non_shadow_changes_skip_shadow_map_and_camera_picture_passes(
    open_page, served
):
    server, simulation, clock, _ = served
    page = open_counting_draws(open_page, init_scripts=(_COUNT_PASSES,))
    expect_drawing_stops(page)

    page.evaluate("window.draws = 0; window.shadowPasses = 0; window.cameraCopies = 0")
    page.locator("[data-camera=top]").click()
    page.locator("[data-camera=orbit]").click()
    page.locator("#beam").uncheck()
    page.locator("#card-labels").uncheck()
    page.locator("#trail").uncheck()
    server.controller.set_effect(0x00FF00, "breathing")
    server.audio.play("tone", "C5-1-4", 60)
    expect_drawn(page)
    page.evaluate(_TWO_FRAMES)
    server.controller.set_effect(0x00FF00, "steady")
    server.audio.stop()
    expect_drawing_stops(page)
    assert page.evaluate("[window.shadowPasses, window.cameraCopies]") == [0, 0]

    # Moving the robot updates shadows and the camera picture; a single-step
    # reset then updates shadows once (not again on the follow-up frame that
    # refreshes the camera picture with the new shadows).
    simulation.start_move(mecanum.motion(0, 10, 0), 1)
    clock.now_s += 1
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    expect_drawing_stops(page)

    page.evaluate("window.shadowPasses = 0; window.cameraCopies = 0")
    simulation.reset()
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )
    expect_drawing_stops(page)
    assert page.evaluate("[window.shadowPasses, window.cameraCopies]") == [1, 2]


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
    try:
        page.add_init_script(_NO_ANTIALIASING)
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
    finally:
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


def test_card_picture_that_failed_to_load_is_asked_for_again(open_page, served):
    _, simulation, *_ = served
    asked = []

    def answer(route) -> None:
        asked.append(route.request.url)
        if len(asked) == 1:
            # No picture, as from a simulator stopped partway.
            route.fulfill(status=200, content_type="image/png", body=b"")
        else:
            route.continue_()

    page = open_page(routes=(("**/card-picture*", answer),))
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


@pytest.mark.ci_seconds(8)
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


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_panel_says_what_the_arm_is_against(page: Page, served):
    _, simulation, clock, _ = served
    blocked = page.locator("#blocked")
    expect(page.locator("#time")).to_have_text("0.0 s")
    expect(blocked).to_be_hidden()

    box = Obstacle(100, 130, 30, 20, 12)
    simulation.use_arena(Arena(200, 200, 15, (box,), Pose(100, 100, 0)))
    simulation.turn_joints_to({1: -80}, 1)
    clock.now_s += 1
    expect(blocked).to_have_text("The arm is against a box")
    expect(blocked).to_be_visible()

    simulation.turn_joints_to({1: 90}, 1)
    clock.now_s += 1
    expect(blocked).to_be_hidden()
    simulation.drive(mecanum.motion(0, 50, 0))
    clock.now_s += 5
    expect(blocked).to_be_visible()
    expect(blocked).to_have_text("Pushing against a wall, a box, a ball or a cube")


def test_warnings_are_listed_until_a_program_starts(page: Page, served):
    _, simulation, _, warning_log = served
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

        # Changing the arena leaves warnings intact.
        simulation.use_arena(
            arena_from_json(
                {"width_cm": 100, "depth_cm": 80, "start": {"x_cm": 50, "y_cm": 30}}
            )
        )
        expect(page.locator("#position")).to_have_text(
            readings(simulation.snapshot())["#position"]
        )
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
    sound_box = page.locator("#sound")
    expect(sound).to_have_text("Silent")
    expect(sound_box).to_contain_class("silent")

    server.audio.play("tone", "C5-1-4", 60)
    expect(sound).to_have_text("Tone C5, ¼ beat")
    expect(sound_box).not_to_contain_class("silent")
    expect(sound_box).not_to_contain_class("quiet")
    server.audio.play("speech", "Hello there", 60, heard_after_s=60)
    expect(sound).to_have_text("Saying “Hello there”")
    expect(sound_box).to_contain_class("quiet")

    server.audio.stop()
    expect(sound).to_have_text("Silent")
    expect(sound_box).to_contain_class("silent")


def test_view_degrades_cleanly_without_webgl2(open_page, served):
    _, simulation, clock, _ = served
    no_webgl2 = """(() => {
      const { getContext } = HTMLCanvasElement.prototype;
      HTMLCanvasElement.prototype.getContext = function (type, options) {
        if (type === 'webgl2') return null;
        return getContext.call(this, type, options);
      };
    })();"""
    page = open_page(init_scripts=(no_webgl2,))
    expect(page.locator("#no-webgl")).to_be_visible()
    expect(page.locator("#edit-arena")).to_be_disabled()
    expect(page.locator("#toggle-panel")).to_be_hidden()
    expect(page.locator("#connection")).to_contain_class("connected")
    simulation.start_move(mecanum.motion(0, 10, 0), 2)
    clock.now_s += 2
    expect(page.locator("#position")).to_have_text(
        readings(simulation.snapshot())["#position"]
    )


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_held_prop_is_not_in_the_robots_camera_picture(open_page, served):
    """ADR-0049: a held prop is hidden from the view's camera picture too."""
    _, simulation, clock, _ = served
    reaching = (0, -35, -35)
    _, ahead_cm, _ = mecanum.ARM.jaws_cm(reaching)
    prop = Prop("cube", "blue", 100, 100 + ahead_cm, 5)
    simulation.use_arena(Arena(200, 200, 15, (), Pose(100, 100, 0), props=(prop,)))
    page = open_counting_draws(open_page)
    page.locator("#beam").uncheck()
    expect_drawing_stops(page)

    def blue_pixels() -> int:
        page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
        return page.evaluate(
            """() => {
              const canvas = document.getElementById('camera-picture');
              const { data } = canvas.getContext('2d').getImageData(
                0, 0, canvas.width, canvas.height
              );
              let blue = 0;
              for (let i = 0; i < data.length; i += 4) {
                if (data[i + 2] - Math.max(data[i], data[i + 1]) > 40) blue += 1;
              }
              return blue;
            }"""
        )

    assert blue_pixels() > 0

    simulation.move_clamp(close=False)
    simulation.turn_joints_to(dict(enumerate(reaching)), 1)
    clock.now_s += 1
    simulation.move_clamp(close=True)
    clock.now_s += mecanum.ARM.clamp_s
    assert simulation.snapshot().held_prop == 0
    expect(page.locator("#time")).to_have_text(readings(simulation.snapshot())["#time"])
    expect_drawing_stops(page)
    assert blue_pixels() == 0

    simulation.move_clamp(close=False)
    clock.now_s += mecanum.ARM.clamp_s
    assert simulation.snapshot().held_prop is None
    expect(page.locator("#time")).to_have_text(readings(simulation.snapshot())["#time"])
    expect_drawing_stops(page)
    assert blue_pixels() > 0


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


@pytest.mark.ci_seconds(4)
def test_orbit_camera_sees_the_whole_arena_in_any_window(page: Page, served):
    _, simulation, *_ = served
    page.add_style_tag(content="#scene > :not(canvas) { visibility: hidden; }")
    for width_cm, depth_cm in ((200, 200), (400, 100), (100, 400)):
        simulation.use_arena(
            Arena(width_cm, depth_cm, 15, (), Pose(width_cm / 2, depth_cm / 2, 0))
        )
        expect(page.locator("#position")).to_have_text(
            readings(simulation.snapshot())["#position"]
        )
        # After the arena came, as when a student makes the window narrower.
        for view_width, view_height in ((720, 820), (800, 500), (1600, 500)):
            page.set_viewport_size({"width": view_width, "height": view_height})
            page.evaluate(_TWO_FRAMES)
            picture = scene_picture(page)
            width, height = picture.size
            # All but the walls and what's in them: the ground is nearly the sky's
            # colour.
            empty = Image.new("RGB", picture.size, picture.getpixel((0, 0)))
            differs = ImageChops.difference(picture, empty).convert("L")
            left, top, right, bottom = differs.point(
                lambda by: 255 * (by > 30)
            ).getbbox()
            assert left > 0 and top > 0 and right < width and bottom < height
            # As large as fits, one way or the other.
            assert right - left > 0.85 * width or (
                top < 0.25 * height and bottom > 0.9 * height
            )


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


def test_view_is_drawn_while_a_collected_star_pops_up_and_then_stops(open_page, served):
    _, simulation, clock, _ = served
    simulation.use_arena(with_stars(Star(100, 130, 6), Star(100, 170, 6)))
    page = open_counting_draws(open_page, init_scripts=(_COUNT_SHADER_COMPILES,))
    expect_drawing_stops(page)
    compiled = page.evaluate("window.shadersCompiled")
    assert compiled > 0

    simulation.start_move(mecanum.motion(0, 20, 0), 2)
    clock.now_s += 2
    expect(page.locator("#star-score")).to_have_text("1 of 2")
    # Draws continue past the move's arrival while the collected star pops up.
    page.evaluate("window.draws = 0")
    expect_drawn(page)
    expect_drawing_stops(page)
    assert page.evaluate("window.shadersCompiled") == compiled


def test_stars_arent_in_the_robots_camera_picture(page: Page, served):
    _, simulation, *_ = served
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    page.locator("#beam").uncheck()

    def picture(arena: Arena) -> str:
        page.evaluate(_CLEAR_PICTURE)
        simulation.use_arena(arena)
        page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
        page.evaluate(_TWO_FRAMES)
        return page.evaluate(
            "() => document.getElementById('camera-picture').toDataURL()"
        )

    with_star = picture(with_stars(Star(100, 160, 20)))
    expect(page.locator("#star-score")).to_have_text("0 of 1")
    assert picture(with_stars()) == with_star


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
def test_sounds_bubble_is_above_the_robot_and_whole_when_following(page: Page, served):
    """Above the Engineer's arm (ADR-0037) and stays inside the follow
    camera's top edge even with a long message.
    """
    page.evaluate(_KEEP_SOUND_MARKS, "I pick up balls and cubes. " * 6)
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

    page.locator("[data-camera=follow]").click()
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


def test_arm_is_drawn_with_each_joint_turned_the_robots_way(js_page: Page):
    """docs/robot-behaviour.md › Engineer."""
    shape = robot_shape("engineer")

    def reach(*arm_deg: float) -> dict[str, float]:
        return js_page.evaluate(_ARM_REACH, [shape, arm_deg])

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


def test_jaws_are_drawn_where_the_simulation_has_them(js_page: Page):
    shape = robot_shape("engineer")
    for arm_deg in ((0, 90, 0), (30, -20, -50), (-60, 45, -45)):
        jaws = js_page.evaluate(_JAWS, [shape, arm_deg, 5])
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


def test_arm_is_drawn_as_the_solid_parts_things_block(js_page: Page):
    """`mecanum.ARM_PARTS` has robot-arm.js's sizes (ADR-0048)."""
    shape = robot_shape("engineer")
    arm_deg = Arm(30, -20, -30)
    half_length_cm, half_width_cm = (cm / 2 for cm in mecanum.OUTLINE_CM)

    def past_cm(corner: list[float], box) -> list[float]:
        """Returns how far past each pair of `box`'s sides `corner` is."""
        offset = [a - b for a, b in zip(corner, box.middle, strict=True)]
        return [
            abs(sum(a * b for a, b in zip(offset, axis, strict=True))) - half
            for axis, half in zip(box.axes, box.half, strict=True)
        ]

    for open_cm in (0, 5, mecanum.ARM.clamp_open_cm):
        corners = js_page.evaluate(_ARM_CORNERS, [shape, arm_deg, open_cm])
        # Before a heading of 0, right is the arena's x, and ahead its y.
        boxes = ArmSolid(mecanum.ARM, mecanum.ARM_PARTS).boxes(
            Pose(0, 0, 0), arm_deg, open_cm
        )
        filled = [[-math.inf] * 3 for _ in boxes]
        for corner in corners:
            pasts = [past_cm(corner, box) for box in boxes]
            inside = [i for i, past in enumerate(pasts) if max(past) < 0.15]
            over_robot = (
                abs(corner[0]) < half_width_cm and abs(corner[1]) < half_length_cm
            )
            assert inside or over_robot, corner
            for i in inside:
                filled[i] = [
                    max(a, b) for a, b in zip(filled[i], pasts[i], strict=True)
                ]
        # And no box is much bigger than what's drawn in it.
        assert all(min(sides) > -0.15 for sides in filled), (open_cm, filled)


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


def test_jaws_are_drawn_on_the_fingers(js_page: Page):
    shape = robot_shape("engineer")
    for open_cm in (0, mecanum.ARM.clamp_open_cm):
        assert js_page.evaluate(_JAWS_REACH_FINGERS, [shape, open_cm]) == [True, True]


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


def test_hidden_panel_shows_for_the_editor_and_the_garage(page: Page):
    for button, done in (
        ("#edit-arena", "#editor-done"),
        ("#open-garage", "#garage-done"),
    ):
        page.locator("#toggle-panel").click()
        expect(page.locator("#panel")).to_be_hidden()
        # The editor's button is in the panel, so out of a pointer's reach.
        page.locator(button).dispatch_event("click")
        expect(page.locator(done)).to_be_visible()
        expect(page.locator("#toggle-panel")).to_have_attribute("aria-expanded", "true")
        page.locator(done).click()
        expect(page.locator("#watching")).to_be_visible()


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


def test_view_is_drawn_after_each_resize_before_the_page_shows_it(open_page):
    """Resizing the 3D view's canvas clears it, so a frame that resizes it
    must draw it again, or the page shows it blank: on every frame while
    the panel slides, if it's resized after drawing, as by a
    `ResizeObserver`. The test changes the panel's width itself, on every
    frame, as a slow machine can finish the slide before it's measured;
    and logs only from then, as a resize between frames, as when the
    arena arrives, is drawn by the next frame.
    """
    page = open_page(init_scripts=(_LOG_CANVAS_EVENTS,))
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    page.evaluate(_PANEL_WIDTH_CHANGES_EACH_FRAME)
    for _ in range(4):
        page.evaluate(_TWO_FRAMES)
    page.evaluate("window.canvasEvents.push('frame')")
    result = page.evaluate(_FRAMES_LEFT_BLANK)
    assert result["resizes"] >= 4
    assert result["blank"] == []
