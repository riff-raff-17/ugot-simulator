"""The arena editor and arena file list in the view's page."""

import json
import random
import threading
import time
from dataclasses import replace

import pytest
from playwright.sync_api import Locator, Page, expect

from ugot_simulator import mecanum, view_server
from ugot_simulator.arena import (
    MAX_HEIGHT_CM,
    MAX_SIDE_CM,
    POINT_DECIMALS,
    QUARTER_PIECES,
    Arena,
    Body,
    Card,
    Face,
    Hand,
    Junction,
    Pose,
    Star,
    Tag,
    Text,
    arc_points,
)
from ugot_simulator.arena_file import (
    default_arena,
    default_arena_json,
    load_arena,
)

from .helpers import (
    _CLEAR_PICTURE,
    _COUNT_SHADER_COMPILES,
    _PICTURE_DRAWN,
    _TWO_FRAMES,
    PAGE_SIZE,
    TIMEOUT_S,
    start_editing,
)

pytestmark = pytest.mark.serial


# `TILE_ROOM_PX` in view/editor.js.
EDITOR_ROOM_PX = 80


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


def test_camera_picture_isnt_drawn_while_editing(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    start_editing(page)
    # Zoom so the editor draws 3D frames while checking the camera stays blank.
    page.evaluate(_CLEAR_PICTURE)
    page.mouse.move(*on_page(page, arena, 150, 150))
    page.mouse.wheel(0, -120)
    page.evaluate(_TWO_FRAMES)
    assert not page.evaluate(_PICTURE_DRAWN)

    page.locator("#editor-done").click()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)


# Run in the page before its own scripts: counts WebGL draws in
# `window.draws` and 2D `#editor-overlay` clears in `window.overlayDraws`.
_COUNT_EDITOR_DRAWS = """(() => {
  window.draws = 0;
  window.overlayDraws = 0;
  for (const context of [WebGLRenderingContext, WebGL2RenderingContext]) {
    for (const name of ['drawElements', 'drawArrays']) {
      const draw = context.prototype[name];
      context.prototype[name] = function (...args) {
        window.draws += 1;
        return draw.apply(this, args);
      };
    }
  }
  const clear = CanvasRenderingContext2D.prototype.clearRect;
  CanvasRenderingContext2D.prototype.clearRect = function (...args) {
    if (this.canvas?.id === 'editor-overlay') window.overlayDraws += 1;
    return clear.apply(this, args);
  };
})();"""


def test_editor_draws_on_demand_and_decouples_overlay(open_page, served):
    server, simulation, clock, _ = served
    arena = simulation.arena
    page = open_page(init_scripts=(_COUNT_EDITOR_DRAWS,))
    start_editing(page)
    page.evaluate(_KEEP_ARENA_GROUP)
    page.evaluate(_TWO_FRAMES)

    # Idle editing draws neither WebGL nor the 2D overlay, even while the
    # robot drives with breathing lights and audio in the background.
    page.evaluate("window.draws = 0; window.overlayDraws = 0")
    simulation.start_move(mecanum.motion(0, 10, 0), 1)
    server.controller.set_effect(0x00FF00, "breathing")
    server.audio.play("tone", "C5-1-4", 60)
    clock.now_s += 0.5
    time.sleep(view_server.SEND_INTERVAL_S * 1.5)
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("[window.draws, window.overlayDraws]") == [0, 0]

    # Hovering, toggling card pictures, and dragging the robot's start
    # redraw the 2D overlay without any 3D WebGL draws or arena rebuilds.
    page.mouse.move(*on_page(page, arena, 100, 100))
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.draws") == 0
    assert page.evaluate("window.overlayDraws") > 0

    page.evaluate("window.draws = 0; window.overlayDraws = 0")
    page.locator("#editor-pictures-shown").uncheck()
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.draws") == 0
    assert page.evaluate("window.overlayDraws") > 0

    page.evaluate("window.draws = 0; window.overlayDraws = 0")
    start = arena.start
    page.mouse.move(*on_page(page, arena, start.x_cm, start.y_cm))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, start.x_cm + 20, start.y_cm), steps=3)
    page.mouse.up()
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("[window.draws, window.arenasDrawn]") == [0, 0]
    assert page.evaluate("window.overlayDraws") > 0

    # Moving a box updates the 3D scene in place without rebuilding the arena.
    page.evaluate("window.draws = 0; window.overlayDraws = 0")
    page.mouse.move(*on_page(page, arena, 35, 210))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 55, 210), steps=3)
    with page.expect_response("**/arena/check"):
        page.mouse.up()
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.draws") > 0
    assert page.evaluate("window.arenasDrawn") == 0

    # Once idle again, both stop drawing.
    for _ in range(3):
        page.evaluate("window.draws = 0; window.overlayDraws = 0")
        page.evaluate(_TWO_FRAMES)
        if page.evaluate("[window.draws, window.overlayDraws]") == [0, 0]:
            break
    assert page.evaluate("[window.draws, window.overlayDraws]") == [0, 0]


# Run in the page before its own scripts: counts live WebGL textures in
# `window.textures` and texture uploads in `window.uploads`.
_COUNT_TEXTURES = """(() => {
  window.textures = 0;
  window.uploads = 0;
  for (const context of [WebGLRenderingContext, WebGL2RenderingContext]) {
    const create = context.prototype.createTexture;
    context.prototype.createTexture = function (...args) {
      window.textures += 1;
      return create.apply(this, args);
    };
    const drop = context.prototype.deleteTexture;
    context.prototype.deleteTexture = function (...args) {
      window.textures -= 1;
      return drop.apply(this, args);
    };
    for (const name of ['texImage2D', 'texSubImage2D']) {
      const upload = context.prototype[name];
      context.prototype[name] = function (...args) {
        window.uploads += 1;
        return upload.apply(this, args);
      };
    }
  }
})();"""


def test_rebuilds_reuse_unchanged_textures_without_leaking(open_page, served):
    _, simulation, *_ = served
    simulation.use_arena(
        Arena(
            200,
            200,
            15,
            (),
            Pose(100, 100, 0),
            cards=(
                Card(50, 150, 180, Tag(0, 10)),
                Card(150, 150, 180, Face("A", "happy", "none", 10)),
            ),
            stars=(Star(100, 50, 20),),
        )
    )
    page = open_page(init_scripts=(_COUNT_TEXTURES,))
    # Wait for the face card picture to load and upload before editing.
    page.wait_for_function(
        """() => performance.getEntriesByType('resource')
          .some((r) => r.name.includes('card-picture') && r.responseEnd > 0)""",
        timeout=TIMEOUT_S * 1000,
    )
    start_editing(page)
    page.evaluate(_TWO_FRAMES)
    textures_before = page.evaluate("window.textures")
    uploads_before = page.evaluate("window.uploads")

    # Changing wall height rebuilds the arena while reusing mat, tag,
    # picture, label and star textures.
    walls = page.locator("#editor-wall-height")
    with page.expect_response("**/arena/check"):
        walls.fill("20")
        walls.dispatch_event("change")
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.uploads") == uploads_before
    assert page.evaluate("window.textures") == textures_before

    # Emptying drops the cards' and star's textures; repeated empty/undo
    # cycles leak none, and leaving editing restores the initial count.
    with page.expect_response("**/arena/check"):
        page.locator("#editor-empty").click()
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.textures") < textures_before

    with page.expect_response("**/arena/check"):
        page.keyboard.press("Control+z")
    page.evaluate(_TWO_FRAMES)
    textures_undone = page.evaluate("window.textures")

    with page.expect_response("**/arena/check"):
        page.locator("#editor-empty").click()
    with page.expect_response("**/arena/check"):
        page.keyboard.press("Control+z")
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.textures") == textures_undone

    page.locator("#editor-done").click()
    page.locator("#editor-leave").click()
    page.evaluate(_TWO_FRAMES)
    assert page.evaluate("window.textures") == textures_before


def test_arena_redrawn_while_editing_compiles_no_shaders_again(open_page):
    page = open_page(init_scripts=(_COUNT_SHADER_COMPILES,))
    start_editing(page)
    page.evaluate(_TWO_FRAMES)
    compiled = page.evaluate("window.shadersCompiled")
    assert compiled > 0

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


def test_mat_is_drawn_again_only_when_its_size_or_tracks_change(open_page):
    page = open_page(init_scripts=(_LIST_CANVAS_UPLOADS,))
    start_editing(page)
    page.evaluate(_TWO_FRAMES)
    uploaded = page.evaluate("window.canvasesUploaded")
    # The mat's picture is the widest canvas, the arena's width at
    # arena.js's `MAT_PX_PER_CM`.
    mat_px = max(uploaded)
    px_per_cm = mat_px / default_arena().width_cm

    walls = page.locator("#editor-wall-height")
    with page.expect_response("**/arena/check"):
        walls.fill("20")
        walls.dispatch_event("change")
    page.evaluate(_TWO_FRAMES)
    after_walls = page.evaluate("window.canvasesUploaded")[len(uploaded) :]
    assert [px for px in after_walls if px >= mat_px] == []

    width = page.locator("#editor-width")
    width.fill("310")
    width.dispatch_event("change")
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
    # Re-send the arena so `_KEEP_ARENA_GROUP` captures the initial group;
    # opening the editor doesn't rebuild an unchanged arena.
    simulation.use_arena(replace(arena))
    page.wait_for_function("window.arenasDrawn > 0", timeout=TIMEOUT_S * 1000)
    start_editing(page)
    # Its right side is taken hold of only once it's chosen.
    page.mouse.click(*on_page(page, arena, 35, 210))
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


def test_arena_is_kept_to_the_sizes_it_can_have(page: Page):
    start_editing(page)
    problems = page.locator("#editor-problems")
    undo = page.locator("#editor-undo")
    for field, most in (
        ("#editor-width", MAX_SIDE_CM),
        ("#editor-depth", MAX_SIDE_CM),
        ("#editor-wall-height", MAX_HEIGHT_CM),
    ):
        size = page.locator(field)
        size.fill("1e300")
        size.press("Enter")
        expect(size).to_have_value(f"{most:g}")
        expect(problems).to_contain_text("None: the simulator can use this arena.")
        page.evaluate(_TWO_FRAMES)

        size.fill("-5")
        size.press("Enter")
        expect(size).to_have_value("1")
        page.evaluate(_TWO_FRAMES)

        undo.click()
        expect(size).to_have_value(f"{most:g}")
        expect(problems).to_contain_text("None: the simulator can use this arena.")
        # Back to the default size before the next field so the mat stays small.
        undo.click()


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
    page: Page, served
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


def test_delete_while_drawing_a_track_takes_back_its_last_point(page: Page, served):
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
    height = chosen_field(page, "Height")
    height.focus()
    page.keyboard.press("Control+c")
    height.blur()
    # Copying inside the field did not put the box on the editor's clipboard.
    page.keyboard.press("Control+v")
    page.evaluate(_TWO_FRAMES)
    expect(page.locator("#editor-selected-title")).to_have_text("Box 1")
    expect(page.locator("#editor-undo")).to_be_disabled()

    page.keyboard.press("Control+c")
    height.focus()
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

    # Escape leaves the prop tool even while focus is on its lists.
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
    expect(page.locator("button.preview")).to_have_count(0)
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
    js_page: Page,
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
    spread = js_page.evaluate(_SPREAD, [[case, _NO_BOUNDS] for case in wanted])

    assert spread[0] == [[0, 0], [48, 0], [0, 48]]
    assert spread[1] == [[91, 0], [139, 0]]
    assert spread[2] == [[0, 178], [0, 82], [0, 130]]
    for middles in spread:
        for i, (x, y) in enumerate(middles):
            for other_x, other_y in middles[:i]:
                assert max(abs(x - other_x), abs(y - other_y)) > 48 - 0.001


def test_cards_tiles_of_different_sizes_never_cover_each_other(js_page: Page):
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
    spread = js_page.evaluate(_SPREAD, [[case, _NO_BOUNDS] for case in wanted])

    assert spread[0] == [[77.5, 0], [127.5, 0]]
    for case, middles in zip(wanted, spread, strict=True):
        for i, (x, y) in enumerate(middles):
            for j, (other_x, other_y) in enumerate(middles[:i]):
                width, height = ((case[i][k] + case[j][k]) / 2 for k in (3, 4))
                assert (
                    abs(x - other_x) > width - 0.001
                    or abs(y - other_y) > height - 0.001
                )


def test_a_row_of_cards_tiles_stays_in_bounds_where_it_fits(js_page: Page):
    row = [[10 + 5 * i, 0, True, 50, 62] for i in range(4)]
    down = [[0, 290 + i, False, 50, 62] for i in range(3)]
    bounds = [[-20, 300], [-20, 300]]
    # 200 wide, in 100: too long to keep in, so spread about its middle.
    narrow = [[-20, 80], [-20, 300]]
    spread = js_page.evaluate(_SPREAD, [[row, bounds], [down, bounds], [row, narrow]])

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
    expect(page.locator("button.preview")).to_have_count(0)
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
    # Pointed at and clicked without throwing, and the broken track itself
    # can still be chosen again.
    title = page.locator("#editor-selected-title")
    page.mouse.click(*on_page(page, arena, 35, 210))
    expect(title).to_have_text("Box 1")
    page.mouse.click(*on_page(page, arena, 70, 140))
    expect(title).to_have_text("Track 5")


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


def test_editor_works_out_a_curves_end_as_the_simulator_does(js_page: Page):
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

    ends = js_page.evaluate(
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


@pytest.mark.ci_seconds(4)
def test_card_of_any_width_dragged_against_a_wall_is_inside_it(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    cards = [
        {"tag_id": 0, "tag_cm": 7, "x_cm": 150, "y_cm": 80, "facing_deg": 0},
        {"body": "standing", "body_cm": 31, "x_cm": 150, "y_cm": 140, "facing_deg": 0},
        # As wide as its longest line, neither its first nor its last.
        {
            "text": ["at the", "Turn left", "3"],
            "x_cm": 150,
            "y_cm": 200,
            "facing_deg": 0,
        },
    ]
    value = {
        "width_cm": 300,
        "depth_cm": 240,
        "start": {"x_cm": 150, "y_cm": 30},
        "cards": cards,
    }
    (tmp_path / "cards.json").write_text(json.dumps(value), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "cards.json")
    start_editing(page)
    arena = simulation.arena
    xs = [150.0] * len(cards)
    for wall, side in ((300, 1), (0, -1)):
        for i, card in enumerate(cards):
            y = card["y_cm"]
            page.mouse.move(*on_page(page, arena, xs[i], y))
            page.mouse.down()
            page.mouse.move(*on_page(page, arena, wall, y), steps=5)
            page.mouse.up()
        expect(page.locator("#editor-problems")).to_contain_text("None")
        page.locator("#editor-save").click()
        expect(page.locator("#editor-save-status")).to_contain_text("Saved")
        for i, saved in enumerate(simulation.arena.cards):
            footprint = saved.footprint()
            xs[i] = footprint.x_cm
            # Nearer than the editor counts as standing against it.
            assert xs[i] + side * footprint.width_cm / 2 == pytest.approx(
                wall, abs=0.002
            )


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


@pytest.mark.ci_seconds(7)
def test_absurd_numbers_typed_are_kept_to_what_an_arena_can_have(
    page: Page, served, tmp_path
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
    undo = page.locator("#editor-undo")
    for at, kept in fields.items():
        page.mouse.click(*on_page(page, arena, *at))
        for label, (least, most) in kept.items():
            field = chosen_field(page, label)
            for typed, expected in (("1e300", most), ("-1e300", least)):
                field.fill(typed)
                field.press("Enter")
                expect(field).to_have_value(expected)
                # The page still draws; and back, so the next is where it was.
                page.evaluate(_TWO_FRAMES)
                undo.click()


def test_undo_keys_undo_a_number_kept_with_a_field_still_focused(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    save = page.locator("#editor-save-new")
    page.locator("#editor-name").fill("undone")
    page.mouse.click(*on_page(page, simulation.arena, 35, 210))  # The 1st box.
    height = chosen_field(page, "Height")
    before = height.input_value()
    # One that's kept as typed, and one that isn't, left with Enter or Tab.
    for leave in ("Enter", "Tab"):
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
    open_page, tmp_path
):
    for name, width_cm in (("good.json", 310), ("broken.json", -5)):
        (tmp_path / name).write_text(
            json.dumps(default_arena_json() | {"width_cm": width_cm}), encoding="utf-8"
        )
    # Refusing `broken.json` logs a 400 console error.
    page = open_page(ignore_console_errors=True)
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
    blocked = threading.Event()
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
                blocked.set()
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
        deadline = time.monotonic() + TIMEOUT_S
        while not held:
            assert time.monotonic() < deadline, "the arenas listing never arrived"
            page.evaluate(_TWO_FRAMES)
        arrives.set()
    else:
        assert blocked.wait(TIMEOUT_S), "the arena event was never held"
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


def test_leaving_the_editor_with_unsaved_changes_asks_first(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    width = page.locator("#editor-width")
    width.fill("250")
    width.press("Enter")
    expect(width).to_have_value("250")

    check = page.locator("#editor-leave-check")
    page.locator("#editor-done").click()
    expect(check).to_be_visible()
    expect(page.locator("#editor")).to_be_visible()

    page.locator("#editor-stay").click()
    expect(check).to_be_hidden()
    expect(width).to_have_value("250")

    page.locator("#editor-done").click()
    expect(check).to_be_visible()
    page.locator("#editor-leave").click()
    expect(page.locator("#watching")).to_be_visible()
    expect(page.locator("#editor")).to_be_hidden()
    assert simulation.arena == default_arena()

    start_editing(page)
    expect(width).to_have_value(f"{default_arena().width_cm:g}")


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


def test_box_corner_handles_resize_diagonally_and_thin_walls_keep_edge_handles(
    page: Page, served
):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    def drag(start: tuple[float, float], end: tuple[float, float]) -> None:
        page.mouse.move(*on_page(page, arena, *start))
        page.mouse.down()
        page.mouse.move(*on_page(page, arena, *end), steps=5)
        page.mouse.up()

    # Draw a 30x30 box from (30, 50) to (60, 80) and verify corner cursors.
    page.locator("[data-tool=box]").click()
    drag((30, 50), (60, 80))
    page.locator("[data-tool=select]").click()
    canvas = page.locator("#scene canvas:not(#editor-overlay)")
    for corner, expected_cursor in (
        ((30, 80), "nwse-resize"),
        ((60, 50), "nwse-resize"),
        ((60, 80), "nesw-resize"),
        ((30, 50), "nesw-resize"),
    ):
        page.mouse.move(*on_page(page, arena, *corner))
        assert canvas.evaluate("el => el.style.cursor") == expected_cursor

    # Drag top-right corner diagonally to (80, 110): bottom-left stays at (30, 50).
    drag((60, 80), (80, 110))
    expect(chosen_field(page, "Width, cm")).to_have_value("50")
    expect(chosen_field(page, "Depth, cm")).to_have_value("60")
    expect(chosen_field(page, "x, cm")).to_have_value("55")
    expect(chosen_field(page, "y, cm")).to_have_value("80")

    # Add a neighbouring box at (100..120, 100..130) and drag the top-right
    # corner onto its side: snapping stops short of overlapping it.
    page.locator("[data-tool=box]").click()
    drag((100, 100), (120, 130))
    page.locator("[data-tool=select]").click()
    page.mouse.click(*on_page(page, arena, 55, 80))
    drag((80, 110), (101, 120))
    expect(page.locator("#editor-problems")).to_contain_text("None")
    expect(chosen_field(page, "Width, cm")).to_have_value("70")
    expect(chosen_field(page, "Depth, cm")).to_have_value("70")

    # A thin wall keeps only its long-axis handles, never diagonal corners.
    page.locator("[data-tool=wall]").click()
    drag((160, 60), (220, 60))
    page.locator("[data-tool=select]").click()
    page.mouse.move(*on_page(page, arena, 220, 60))
    assert canvas.evaluate("el => el.style.cursor") == "ew-resize"
    drag((220, 60), (240, 90))
    expect(chosen_field(page, "Width, cm")).to_have_value("80")
    expect(chosen_field(page, "Depth, cm")).to_have_value("2")


def test_r_turns_a_box_and_keeps_it_against_its_wall(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    page.locator("[data-tool=box]").click()
    page.mouse.move(*on_page(page, arena, 0, 80))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 40, 100), steps=5)
    page.mouse.up()
    expect(chosen_field(page, "Width, cm")).to_have_value("40")
    expect(chosen_field(page, "Depth, cm")).to_have_value("20")
    expect(chosen_field(page, "x, cm")).to_have_value("20")

    # Pressing R swaps width and depth and keeps the left side against x = 0.
    page.keyboard.press("r")
    expect(chosen_field(page, "Width, cm")).to_have_value("20")
    expect(chosen_field(page, "Depth, cm")).to_have_value("40")
    expect(chosen_field(page, "x, cm")).to_have_value("10")
    expect(chosen_field(page, "y, cm")).to_have_value("90")
    expect(page.locator("#editor-problems")).to_contain_text("None")

    page.keyboard.press("Control+z")
    expect(chosen_field(page, "Width, cm")).to_have_value("40")
    expect(chosen_field(page, "Depth, cm")).to_have_value("20")
    expect(chosen_field(page, "x, cm")).to_have_value("20")


def test_pointer_readout_shows_live_sizes_and_stays_inside_canvas(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.evaluate(
        """() => {
          const canvas = document.getElementById('editor-overlay');
          const ctx = canvas.getContext('2d');
          const origFillText = ctx.fillText.bind(ctx);
          window.lastLabels = [];
          const origClear = ctx.clearRect.bind(ctx);
          ctx.clearRect = (...args) => {
            window.lastLabels = [];
            return origClear(...args);
          };
          ctx.fillText = (text, x, y, ...rest) => {
            window.lastLabels.push({
              text, x, y, w: ctx.measureText(text).width,
              cw: canvas.clientWidth, ch: canvas.clientHeight,
            });
            return origFillText(text, x, y, ...rest);
          };
        }"""
    )

    def readout() -> dict:
        page.evaluate(_TWO_FRAMES)
        labels = page.evaluate("window.lastLabels")
        return next(
            label for label in reversed(labels) if label["text"].startswith("x ")
        )

    # Drawing a box shows W x D cm.
    page.locator("[data-tool=box]").click()
    page.mouse.move(*on_page(page, arena, 50, 60))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 90, 85), steps=5)
    assert "40 × 25 cm" in readout()["text"]
    page.mouse.up()

    # Resizing a box corner shows live W x D cm.
    page.locator("[data-tool=select]").click()
    page.mouse.move(*on_page(page, arena, 90, 85))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 110, 100), steps=5)
    assert "60 × 40 cm" in readout()["text"]
    page.mouse.up()

    # Drawing a wall shows its length in cm.
    page.locator("[data-tool=wall]").click()
    page.mouse.move(*on_page(page, arena, 150, 60))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 210, 60), steps=5)
    assert "60 cm" in readout()["text"]
    page.mouse.up()

    # Drawing a straight track piece shows its length in cm.
    page.locator("[data-tool=track]").click()
    page.mouse.click(*on_page(page, arena, 150, 120))
    page.mouse.move(*on_page(page, arena, 150, 170), steps=3)
    assert "50 cm" in readout()["text"]
    page.keyboard.press("Escape")

    # Near the canvas's bottom-right edge, the readout stays inside it.
    box = page.locator("#editor-overlay").bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + box["width"] - 5, box["y"] + box["height"] - 5)
    label = readout()
    assert label["x"] >= 0
    assert label["x"] + label["w"] <= label["cw"]
    assert 0 <= label["y"] <= label["ch"]


def test_placement_previews_draw_for_box_prop_star_and_card(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)
    page.evaluate(
        """() => {
          const ctx = document.getElementById('editor-overlay').getContext('2d');
          window.previewDraws = [];
          const origClear = ctx.clearRect.bind(ctx);
          ctx.clearRect = (...args) => {
            window.previewDraws = [];
            return origClear(...args);
          };
          const origStrokeRect = ctx.strokeRect.bind(ctx);
          ctx.strokeRect = (x, y, w, h) => {
            if (ctx.strokeStyle.includes('31, 111, 214')) {
              window.previewDraws.push({ kind: 'rect', x, y, w, h });
            }
            return origStrokeRect(x, y, w, h);
          };
          const origArc = ctx.arc.bind(ctx);
          ctx.arc = (x, y, r, ...rest) => {
            if (ctx.strokeStyle.includes('31, 111, 214')) {
              window.previewDraws.push({ kind: 'arc', x, y, r });
            }
            return origArc(x, y, r, ...rest);
          };
        }"""
    )

    def previews() -> list[dict]:
        page.evaluate(_TWO_FRAMES)
        return page.evaluate("window.previewDraws")

    # Box tool shows the click-size preview before any drag.
    page.locator("[data-tool=box]").click()
    page.mouse.move(*on_page(page, arena, 100, 100))
    rects = [d for d in previews() if d["kind"] == "rect"]
    assert len(rects) == 1 and rects[0]["w"] > 5 and rects[0]["h"] > 5

    # Prop tool previews a circle for a ball and a rectangle for a cube.
    page.locator("[data-tool=prop]").click()
    page.locator("#editor-prop-shape").select_option("ball")
    page.mouse.move(*on_page(page, arena, 100, 100))
    assert any(d["kind"] == "arc" for d in previews())
    page.locator("#editor-prop-shape").select_option("cube")
    page.mouse.move(*on_page(page, arena, 110, 100))
    assert any(d["kind"] == "rect" for d in previews())

    # Star tool previews a circle.
    page.locator("[data-tool=star]").click()
    page.mouse.move(*on_page(page, arena, 100, 100))
    assert any(d["kind"] == "arc" for d in previews())

    # Card tool snaps its preview to a nearby wall unless Alt is held.
    page.locator("[data-tool=card]").click()
    page.mouse.move(*on_page(page, arena, 10, 100))
    snapped = next(d for d in previews() if d["kind"] == "rect")
    wall_x, _ = on_page(page, arena, 0, 100)
    overlay_x = page.locator("#editor-overlay").bounding_box()["x"]
    assert abs((snapped["x"] + snapped["w"] / 2) - (wall_x - overlay_x)) < 3

    page.keyboard.down("Alt")
    page.mouse.move(*on_page(page, arena, 10, 100))
    free = next(d for d in previews() if d["kind"] == "rect")
    page.keyboard.up("Alt")
    assert (free["x"] + free["w"] / 2) > (snapped["x"] + snapped["w"] / 2) + 5


def test_default_arena_close_and_save_shortcuts(page: Page, served):
    _, simulation, *_ = served
    start_editing(page)
    expect(page.locator("#editor-done")).to_have_text("Close")
    expect(page.locator("#editor-done")).not_to_have_class("danger")
    expect(page.locator("#editor-leave")).to_have_text("Leave without saving")
    expect(page.locator("#editor-default-note")).to_be_visible()

    width = page.locator("#editor-width")
    width.fill("320")
    width.press("Enter")
    expect(width).to_have_value("320")
    expect(page.locator("#editor-done")).to_have_class("danger")

    # Closing the default arena explains why it isn't saved, and Keep
    # editing focuses the new-file name box.
    page.locator("#editor-done").click()
    expect(page.locator("#editor-leave-message")).to_contain_text(
        "default arena can't be changed"
    )
    page.locator("#editor-stay").click()
    expect(page.locator("#editor-name")).to_be_focused()

    # Ctrl+S with no name focuses the name box; Enter in the name box saves.
    page.locator("#editor-undo").focus()
    page.keyboard.press("Control+s")
    expect(page.locator("#editor-name")).to_be_focused()
    page.locator("#editor-name").fill("saved-by-enter")
    expect(page.locator("#editor-save-new")).to_be_enabled()
    page.locator("#editor-name").press("Enter")
    expect(page.locator("#editor-save-status")).to_contain_text(
        "Saved to saved-by-enter.json"
    )
    expect(page.locator("#editor-default-note")).to_be_hidden()
    expect(page.locator("#editor-done")).not_to_have_class("danger")
    assert simulation.arena.width_cm == 320

    # On a named file, Close turns red when unsaved, shows the named-file
    # message, and Ctrl+S saves.
    width.fill("340")
    width.press("Enter")
    expect(width).to_have_value("340")
    expect(page.locator("#editor-done")).to_have_class("danger")
    page.locator("#editor-done").click()
    expect(page.locator("#editor-leave-message")).not_to_contain_text("default arena")
    page.locator("#editor-stay").click()
    expect(page.locator("#editor-save")).to_be_enabled()
    page.keyboard.press("Control+s")
    expect(page.locator("#editor-save")).to_have_text("Saved")
    expect(page.locator("#editor-done")).not_to_have_class("danger")
    assert simulation.arena.width_cm == 340


def test_arrow_keys_nudge_selection_and_ctrl_a_selects_all(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    # Nudge the first box (at 35, 210) by a grid step and by 1 cm with Alt.
    first = arena.obstacles[0]
    page.mouse.click(*on_page(page, arena, first.x_cm, first.y_cm))
    expect(page.locator("#editor-selected-title")).to_have_text("Box 1")
    page.keyboard.press("ArrowRight")
    expect(chosen_field(page, "x, cm")).to_have_value(f"{first.x_cm + 5:g}")
    page.keyboard.press("Alt+ArrowUp")
    expect(chosen_field(page, "y, cm")).to_have_value(f"{first.y_cm + 1:g}")
    page.keyboard.press("Control+z")
    expect(chosen_field(page, "y, cm")).to_have_value(f"{first.y_cm:g}")

    # Nudge the robot's start.
    start = arena.start
    page.mouse.click(*on_page(page, arena, start.x_cm, start.y_cm))
    expect(page.locator("#editor-selected-title")).to_have_text("The robot's start")
    page.keyboard.press("ArrowLeft")
    expect(chosen_field(page, "x, cm")).to_have_value(f"{start.x_cm - 5:g}")

    # Nudge a joined track point: both tracks sharing (150, 50) move together.
    page.mouse.click(*on_page(page, arena, 150, 50))
    page.keyboard.press("ArrowDown")
    expect(page.locator("#editor-problems")).to_contain_text("None")

    # Ctrl+A chooses everything (even from another tool) and Delete leaves
    # only the robot's start.
    page.locator("[data-tool=box]").click()
    page.keyboard.press("Control+a")
    total = (
        len(arena.obstacles)
        + len(arena.props)
        + len(arena.cards)
        + len(arena.stars)
        + len(arena.tracks)
        + 1
    )
    expect(page.locator("#editor-selected-title")).to_have_text(
        f"{total} things chosen"
    )
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Delete")
    page.locator("#editor-name").fill("nudged-and-cleared")
    expect(page.locator("#editor-save-new")).to_be_enabled()
    page.locator("#editor-name").press("Enter")
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.obstacles == ()
    assert simulation.arena.props == ()
    assert simulation.arena.cards == ()
    assert simulation.arena.tracks == ()
    assert simulation.arena.start.x_cm == start.x_cm


def test_fit_view_button_and_zero_key_reset_zoom_and_pan(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    def readout_at(x: float, y: float) -> str:
        page.mouse.move(x, y)
        page.evaluate(_TWO_FRAMES)
        return page.evaluate(
            """() => {
              const labels = window.lastLabels || [];
              return labels.at(-1) || '';
            }"""
        )

    page.evaluate(
        """() => {
          const ctx = document.getElementById('editor-overlay').getContext('2d');
          const origFillText = ctx.fillText.bind(ctx);
          window.lastLabels = [];
          ctx.fillText = (text, ...rest) => {
            if (text.startsWith('x ')) window.lastLabels.push(text);
            return origFillText(text, ...rest);
          };
        }"""
    )

    sx, sy = on_page(page, arena, 50, 50)
    at_start = readout_at(sx, sy)

    # Zoom in and right-drag pan so the same screen point maps elsewhere.
    page.mouse.move(sx, sy)
    page.mouse.wheel(0, -400)
    page.mouse.down(button="right")
    page.mouse.move(sx + 80, sy + 60, steps=5)
    page.mouse.up(button="right")
    assert readout_at(sx, sy) != at_start

    # Fit view button resets zoom and pan.
    page.locator("#editor-fit").click()
    assert readout_at(sx, sy) == at_start

    # Zoom again and press 0 to reset.
    page.mouse.move(sx, sy)
    page.mouse.wheel(0, -400)
    assert readout_at(sx, sy) != at_start
    page.keyboard.press("0")
    assert readout_at(sx, sy) == at_start


def test_curve_centre_is_draggable_and_joined_tracks_follow(
    page: Page, served, tmp_path
):
    _, simulation, *_ = served
    # Track 1 joins the curve's end; Track 2 (drawn last, so picked first
    # at the join) goes straight to (80, 100) then curves 90° left round
    # (80, 130) to (110, 130).
    value = {
        "width_cm": 300,
        "depth_cm": 240,
        "start": {"x_cm": 250, "y_cm": 40},
        "tracks": [
            {"points": [[110, 130], [160, 130]]},
            {"points": [[40, 100], [80, 100], {"centre": [80, 130], "turn_deg": 90}]},
        ],
    }
    (tmp_path / "curve.json").write_text(json.dumps(value), encoding="utf-8")
    page.locator("#arena-file").focus()
    use_arena_file(page, "curve.json")
    start_editing(page)
    arena = simulation.arena

    # Select the curve's diamond end at (110, 130).
    page.mouse.click(*on_page(page, arena, 110, 130))
    expect(chosen_field(page, "Centre x")).to_have_value("80")
    expect(chosen_field(page, "Centre y")).to_have_value("130")

    # Drag its centre handle from (80, 130) to (80, 140): radius grows by
    # 10 cm, so the curve now ends at (120, 140) and Track 1 follows.
    canvas = page.locator("#scene canvas:not(#editor-overlay)")
    page.mouse.move(*on_page(page, arena, 80, 130))
    assert canvas.evaluate("el => el.style.cursor") == "move"
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 80, 140), steps=5)
    page.mouse.up()

    expect(chosen_field(page, "Centre x")).to_have_value("80")
    expect(chosen_field(page, "Centre y")).to_have_value("140")
    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-save").click()
    expect(page.locator("#editor-save")).to_have_text("Saved")
    assert simulation.arena.tracks[0].points[0] == (120.0, 140.0)


def test_double_clicking_a_straight_track_inserts_a_point(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    # Draw a straight track from (40, 60) to (120, 60).
    page.locator("[data-tool=track]").click()
    page.mouse.click(*on_page(page, arena, 40, 60))
    page.mouse.click(*on_page(page, arena, 120, 60))
    page.keyboard.press("Escape")
    page.locator("[data-tool=select]").click()

    # Double-click near the middle to insert a snapped point, then drag it up.
    page.mouse.dblclick(*on_page(page, arena, 81, 60))
    expect(chosen_field(page, "Point 2 x")).to_have_value("80")
    expect(chosen_field(page, "Point 2 y")).to_have_value("60")
    page.mouse.move(*on_page(page, arena, 80, 60))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 80, 90), steps=5)
    page.mouse.up()
    expect(chosen_field(page, "Point 2 y")).to_have_value("90")

    # Double-clicking an existing vertex does not add a duplicate point.
    page.mouse.dblclick(*on_page(page, arena, 80, 90))
    expect(page.locator("#editor-selected")).to_contain_text("3 points.")

    page.locator("#editor-name").fill("inserted")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert simulation.arena.tracks[-1].points == ((40, 60), (80, 90), (120, 60))


def test_continue_track_extends_from_either_open_end(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    # Draw an open track clear of the default tracks:
    # (20, 60) -> (20, 140) -> (40, 140).
    page.locator("[data-tool=track]").click()
    for pt in ((20, 60), (20, 140), (40, 140)):
        page.mouse.click(*on_page(page, arena, *pt))
    page.keyboard.press("Escape")
    page.locator("[data-tool=select]").click()

    # Middle point has no Continue track button.
    page.mouse.click(*on_page(page, arena, 20, 140))
    expect(page.locator("#editor-continue-track")).to_have_count(0)

    # Continue from the last open end: add (60, 140).
    page.mouse.click(*on_page(page, arena, 40, 140))
    expect(page.locator("#editor-continue-track")).to_be_visible()
    page.locator("#editor-continue-track").click()
    page.mouse.click(*on_page(page, arena, 60, 140))
    page.keyboard.press("Escape")
    page.locator("[data-tool=select]").click()

    # Continue from the first open end: prepend (60, 60), then close the
    # rectangle onto (60, 140).
    page.mouse.click(*on_page(page, arena, 20, 60))
    expect(page.locator("#editor-continue-track")).to_be_visible()
    page.locator("#editor-continue-track").click()
    page.mouse.click(*on_page(page, arena, 60, 60))
    page.mouse.click(*on_page(page, arena, 60, 140))
    page.locator("[data-tool=select]").click()

    # Once closed into a loop, its endpoint no longer offers Continue track.
    page.mouse.click(*on_page(page, arena, 60, 140))
    expect(page.locator("#editor-continue-track")).to_have_count(0)

    # Also continue from a track's first point with Curve enabled.
    page.locator("[data-tool=track]").click()
    page.mouse.click(*on_page(page, arena, 240, 100))
    page.mouse.click(*on_page(page, arena, 240, 140))
    page.keyboard.press("Escape")
    page.locator("[data-tool=select]").click()
    page.mouse.click(*on_page(page, arena, 240, 100))
    page.locator("#editor-continue-track").click()
    page.locator("#editor-curve").check()
    page.mouse.click(*on_page(page, arena, 260, 80))
    page.keyboard.press("Escape")

    expect(page.locator("#editor-problems")).to_contain_text("None")
    page.locator("#editor-name").fill("continued")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    loop, curved = simulation.arena.tracks[-2], simulation.arena.tracks[-1]
    assert loop.points == (
        (60, 140),
        (60, 60),
        (20, 60),
        (20, 140),
        (40, 140),
        (60, 140),
    )
    assert curved.points[0] == (260.0, 80.0)
    assert curved.points[-1] == (240.0, 140.0)


def test_next_card_is_as_the_last_one_chosen_is_now(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    # Add a card and switch it to Face C, happy, 8 cm.
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, arena, 60, 120))
    chosen_field(page, "Shows").select_option("face")
    chosen_field(page, "Person").select_option("C")
    chosen_field(page, "Emotion").select_option("happy")
    chosen_field(page, "Face width, cm").fill("8")
    chosen_field(page, "Face width, cm").press("Enter")

    # Next card placed remembers Face C, happy, 8 cm.
    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, arena, 240, 120))
    expect(chosen_field(page, "Shows")).to_have_value("face")
    expect(chosen_field(page, "Person")).to_have_value("C")
    expect(chosen_field(page, "Emotion")).to_have_value("happy")
    expect(chosen_field(page, "Face width, cm")).to_have_value("8")

    # Switch that card back to AprilTag with tag_cm=12: the next card is
    # also a 12 cm AprilTag, with the next unused tag ID.
    chosen_field(page, "Shows").select_option("tag")
    chosen_field(page, "Tag size, cm").fill("12")
    chosen_field(page, "Tag size, cm").press("Enter")
    first_tag_id = int(chosen_field(page, "Tag ID").input_value())

    page.locator("[data-tool=card]").click()
    page.mouse.click(*on_page(page, arena, 60, 80))
    expect(chosen_field(page, "Shows")).to_have_value("tag")
    expect(chosen_field(page, "Tag size, cm")).to_have_value("12")
    expect(chosen_field(page, "Tag ID")).to_have_value(str(first_tag_id + 1))

    page.locator("#editor-name").fill("card-memory")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    face_card, tag1, tag2 = simulation.arena.cards[-3:]
    assert face_card.picture == Face("C", "happy", "none", 8)
    assert tag1.picture == Tag(first_tag_id, 12)
    assert tag2.picture == Tag(first_tag_id + 1, 12)


def test_multi_selection_edits_shared_fields_and_rotates_together(page: Page, served):
    _, simulation, *_ = served
    arena = simulation.arena
    start_editing(page)

    # Change Box 1's height so Box 1 (25) and Box 2 (30) differ, then
    # Shift-click both and set Height to 45 together.
    b1, b2 = arena.obstacles
    page.mouse.click(*on_page(page, arena, b1.x_cm, b1.y_cm))
    chosen_field(page, "Height, cm").fill("25")
    chosen_field(page, "Height, cm").press("Enter")
    page.keyboard.down("Shift")
    page.mouse.click(*on_page(page, arena, b2.x_cm, b2.y_cm))
    page.keyboard.up("Shift")
    expect(page.locator("#editor-selected-title")).to_have_text("2 things chosen")
    height = chosen_field(page, "Height, cm")
    expect(height).to_have_value("")
    expect(height).to_have_attribute("placeholder", "Mixed")
    height.fill("45")
    height.press("Enter")
    expect(height).to_have_value("45")
    page.keyboard.press("Control+z")
    expect(height).to_have_value("")
    expect(height).to_have_attribute("placeholder", "Mixed")
    height.fill("45")
    height.press("Enter")

    # Select two props of different shape and colour, then bulk-edit both.
    p1, p2 = arena.props[0], arena.props[1]
    page.mouse.click(*on_page(page, arena, p1.x_cm, p1.y_cm))
    page.keyboard.down("Shift")
    page.mouse.click(*on_page(page, arena, p2.x_cm, p2.y_cm))
    page.keyboard.up("Shift")
    expect(chosen_field(page, "Shape")).to_have_value("")
    expect(chosen_field(page, "Colour")).to_have_value("")
    chosen_field(page, "Colour").select_option("purple")
    chosen_field(page, "Size, cm").fill("8")
    chosen_field(page, "Size, cm").press("Enter")

    # Select two stars with different sizes, bulk-set to 12, then clear.
    page.locator("[data-tool=star]").click()
    page.mouse.click(*on_page(page, arena, 50, 120))
    chosen_field(page, "Size, cm").fill("10")
    chosen_field(page, "Size, cm").press("Enter")
    page.locator("[data-tool=star]").click()
    page.mouse.click(*on_page(page, arena, 250, 120))
    chosen_field(page, "Size, cm").fill("14")
    chosen_field(page, "Size, cm").press("Enter")
    page.keyboard.down("Shift")
    page.mouse.click(*on_page(page, arena, 50, 120))
    page.keyboard.up("Shift")
    star_size = chosen_field(page, "Size, cm")
    expect(star_size).to_have_attribute("placeholder", "Mixed")
    star_size.fill("12")
    star_size.press("Enter")
    expect(star_size).to_have_value("12")

    # Select two cards with different facings, set Facing to 0 together.
    c1, c2 = arena.cards[0], arena.cards[1]
    page.mouse.click(*on_page(page, arena, c1.x_cm, c1.y_cm))
    page.keyboard.down("Shift")
    page.mouse.click(*on_page(page, arena, c2.x_cm, c2.y_cm))
    page.keyboard.up("Shift")
    expect(chosen_field(page, "Facing")).to_have_value("")
    chosen_field(page, "Facing").select_option("0")
    expect(chosen_field(page, "Facing")).to_have_value("0")

    # Select a rectangular box and a card (mixed kinds): no shared fields,
    # and R rotates both together in one step.
    page.locator("[data-tool=box]").click()
    page.mouse.move(*on_page(page, arena, 20, 60))
    page.mouse.down()
    page.mouse.move(*on_page(page, arena, 60, 80), steps=5)
    page.mouse.up()
    page.locator("[data-tool=select]").click()
    # Select the new 40x20 box plus Card 4 (left wall, facing 270).
    c4 = arena.cards[3]
    page.keyboard.down("Shift")
    page.mouse.click(*on_page(page, arena, c4.x_cm, c4.y_cm))
    page.keyboard.up("Shift")
    expect(page.locator("#editor-selected label.field")).to_have_count(0)
    page.keyboard.press("r")

    page.locator("#editor-name").fill("group-edits")
    page.locator("#editor-save-new").click()
    expect(page.locator("#editor-save-status")).to_contain_text("Saved")
    assert [o.height_cm for o in simulation.arena.obstacles[:2]] == [45, 45]
    assert [(p.colour, p.size_cm) for p in simulation.arena.props[:2]] == [
        ("purple", 8),
        ("purple", 8),
    ]
    assert [s.size_cm for s in simulation.arena.stars] == [12, 12]
    assert [c.facing_deg for c in simulation.arena.cards[:2]] == [0, 0]
    turned_box = simulation.arena.obstacles[-1]
    assert (turned_box.width_cm, turned_box.depth_cm) == (20, 40)
    assert simulation.arena.cards[3].facing_deg == 0
