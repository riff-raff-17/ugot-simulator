"""The garage and robot looks in the view's page."""

import json

import pytest
from PIL import ImageChops
from playwright.sync_api import Locator, Page, expect

from ugot_simulator import mecanum, view_server

from .helpers import (
    _CLEAR_PICTURE,
    _PICTURE_DRAWN,
    _TWO_FRAMES,
    LOOK_KEY,
    TIMEOUT_S,
    picture_stays_blank,
    robot_shape,
    scene_picture,
    warnings_logged,
)

_ONE_FRAME = "() => new Promise((resolve) => requestAnimationFrame(resolve))"

pytestmark = pytest.mark.serial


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


@pytest.mark.ci_seconds(5)
def test_garage_opens_on_the_robot_and_closes_back_to_the_view(page: Page):
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    vignette = page.locator("#garage-vignette")
    expect(vignette).to_be_hidden()
    open_garage(page)
    expect(vignette).to_be_visible()
    expect(page.locator("#edit-arena")).to_be_hidden()
    expect(page.locator("#open-garage")).to_be_hidden()
    assert picture_stays_blank(page)
    # Random and Reset keep the robot's name while changing or resetting parts.
    page.locator("#garage-name").fill("Scout")
    page.locator("#garage-random").click()
    expect(page.locator("#garage-name")).to_have_value("Scout")
    page.locator("#garage-reset").click()
    expect_look_shown(page, CLASSIC_LOOK | {"name": "Scout"})

    page.evaluate(_CLEAR_PICTURE)
    page.locator("#garage-done").click()
    expect(vignette).to_be_hidden()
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


@pytest.mark.ci_seconds(4)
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


def test_name_tag_box_is_offered_while_the_robot_has_a_name(page: Page):
    box = page.locator("#name-tag")
    expect(page.locator("#open-garage")).to_be_visible()
    expect(box).to_be_hidden()

    open_garage(page)
    page.locator("#garage-name").fill("Zippy")
    page.locator("#garage-done").click()
    expect(box).to_be_visible()
    expect(box).to_be_checked()
    with_tag = scene_picture(page)
    box.uncheck()
    assert ImageChops.difference(with_tag, scene_picture(page)).getbbox() is not None

    open_garage(page)
    page.locator("#garage-name").fill("")
    page.locator("#garage-done").click()
    expect(box).to_be_hidden()


@pytest.mark.ci_seconds(53)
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
            page.evaluate(_ONE_FRAME)
    choose(page, "scheme", "custom")
    page.locator("#garage-body").fill("#ffffff")
    page.locator("#garage-accent").fill("#123456")
    choose(page, "topper", "spoiler")
    page.evaluate(_TWO_FRAMES)
    page.locator("#garage-done").click()
    page.evaluate(_TWO_FRAMES)
    assert warnings == []


def test_name_on_the_robot_shows_from_behind(js_page: Page):
    """The Engineer's arm doesn't stand on it, and no topper hides it."""
    for model in mecanum.MODELS:
        shape = robot_shape(model)
        shown = js_page.evaluate(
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
        assert shown == dict.fromkeys(shown, [True] * 18), model


def test_no_topper_hides_the_heading_arrow_from_the_follow_camera(js_page: Page):
    """The arrow stays in view (ADR-0038). The Engineer has none."""
    shape = robot_shape()
    shown = js_page.evaluate(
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


def test_no_look_reaches_outside_the_robots_outline(js_page: Page):
    """Seen from above (ADR-0038): a part outside it would seem to go
    through walls. Measures what's drawn, with the wheels turned a few
    ways, but not the distance sensor's beam or the lights' halos.
    """
    for model in mecanum.MODELS:
        shape = robot_shape(model)
        reaches = js_page.evaluate(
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
        assert not_inside == {}, model


def test_a_rims_moving_parts_turn_with_their_own_wheel(js_page: Page):
    """Not with the wheels' mean angle, as a topper's do: that stays still
    while the robot turns on the spot, its wheels turning both ways.
    """
    shape = robot_shape()
    turned = js_page.evaluate(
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


def test_robots_share_shapes_but_no_material(js_page: Page):
    """A robot is a copy of one built before (`Robot._copy`). A material
    left shared would colour or light every robot as the last one, as the
    garage's pictures are drawn.
    """
    for model in mecanum.MODELS:
        shape = robot_shape(model)
        shapes, materials = js_page.evaluate(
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
        assert shapes[0] == shapes[1] > 0, model
        assert materials[0] > 0, model
        assert materials[1] == 0, model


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


# Run in the page before its own scripts: counts, in `window.uploads`, the
# pictures sent to the graphics card, in `window.textures`, the textures
# it has, and in `window.bufferCreates` / `window.buffers`, geometry
# buffers created and live.
_COUNT_TEXTURES = """(() => {
  window.uploads = 0;
  window.textures = 0;
  window.bufferCreates = 0;
  window.buffers = 0;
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
  count('createBuffer', () => { window.bufferCreates += 1; window.buffers += 1; });
  count('deleteBuffer', () => { window.buffers -= 1; });
})();"""


@pytest.mark.ci_seconds(61)
def test_garage_compiles_no_shaders_and_reuses_painted_pictures(open_page):
    """Compiling shaders (`View.keepPrograms`), re-uploading painted
    pictures (`keepPaintings`, `keepTrailPaintings`) or rebuilding part
    geometries (`keepBuilt`) makes the garage stutter on Windows: none
    happens when hovering choices or revisiting preset colours, and all
    cached resources are freed on close.
    """
    page = open_page(init_scripts=(_COUNT_PROGRAMS, _COUNT_TEXTURES))
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)

    def count(name: str, frames: str = _TWO_FRAMES) -> int:
        page.evaluate(frames)
        return page.evaluate(f"window.{name}")

    def name_and_close() -> None:
        for name in ("Zip", ""):
            page.locator("#garage-name").fill(name)
            page.evaluate(_TWO_FRAMES)
        page.locator("#garage-done").click()

    programs_before = count("programsLinked")
    assert programs_before > 0
    # The garage keeps its shadow and turntable once it has opened.
    open_garage(page)
    page.locator("#garage-done").click()
    textures_before = count("textures")

    open_garage(page)
    for part in PARTS:
        show_part(page, part)
        wait_for_pictures(page, part)
        assert count("programsLinked") == programs_before, part
        sent = count("uploads") if part in ("rim", "decal", "topper", "trail") else None
        built = count("bufferCreates") if part in ("decal", "topper") else None
        if sent is not None:
            assert sent > 0
        for picture in page.locator(
            f'#garage-tiles [data-part="{part}"] [data-value]'
        ).all():
            picture.hover()
            assert count("programsLinked", _ONE_FRAME) == programs_before, part
            if sent is not None:
                assert page.evaluate("window.uploads") == sent, part
            if built is not None:
                assert page.evaluate("window.bufferCreates") == built, part
        # Rim thumbnails only see one wheel, so the other side's buffers
        # upload on the first hover; hovering again creates none.
        if part == "rim":
            built = count("bufferCreates")
            for picture in page.locator(
                '#garage-tiles [data-part="rim"] [data-value]'
            ).all():
                picture.hover()
                assert count("bufferCreates", _ONE_FRAME) == built

    # Revisiting preset colours with parts and a name on sends no pictures.
    choose(page, "rim", "reactor")
    choose(page, "decal", "flash")
    choose(page, "topper", "wings")
    page.locator("#garage-name").fill("Zip")
    show_part(page, "scheme")
    for scheme in ("midnight", "lava"):
        tile(page, "scheme", scheme).hover()
        page.evaluate(_ONE_FRAME)
    warmed = count("uploads")
    for scheme in ("midnight", "lava"):
        tile(page, "scheme", scheme).hover()
        assert count("uploads", _ONE_FRAME) == warmed, scheme
    choose(page, "rim", "classic")
    choose(page, "topper", "none")

    # Its colours changed again and again, as while a colour is picked.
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
        page.evaluate(_ONE_FRAME)
    # Two sets of the decal's at most: three each.
    assert count("textures") <= kept + 3
    choose(page, "decal", "none")
    choose(page, "scheme", "classic")

    name_and_close()
    assert count("textures") == textures_before
    # Decal surfaces (`keptShape`) stay for the page; cached rim and topper
    # buffers are freed on close, so opening, caching them, and closing again
    # leaves the count unchanged.
    buffers_after = count("buffers")
    once = count("programsLinked")
    open_garage(page)
    show_part(page, "rim")
    wait_for_pictures(page, "rim")
    show_part(page, "topper")
    wait_for_pictures(page, "topper")
    name_and_close()
    assert count("programsLinked") == once
    assert count("textures") == textures_before
    assert count("buffers") == buffers_after


@pytest.mark.ci_seconds(11)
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


def test_kept_look_is_shown_as_near_as_it_can_be(js_page: Page, open_page):
    cases = [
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
    ]
    loaded = js_page.evaluate(
        """async ([key, rawCases]) => {
          const { loadLook } = await import('./looks.js');
          return rawCases.map((raw) => {
            localStorage.setItem(key, raw);
            return loadLook();
          });
        }""",
        [LOOK_KEY, [kept for kept, _ in cases]],
    )
    for actual, (_, expected) in zip(loaded, cases, strict=True):
        assert {k: actual[k] for k in expected} == expected

    # And one end-to-end check that the garage panel shows a migrated look.
    kept, shown = cases[1]
    page = open_page(
        init_scripts=(
            f"localStorage.setItem({json.dumps(LOOK_KEY)}, {json.dumps(kept)})",
        )
    )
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


@pytest.mark.ci_seconds(13)
def test_a_tabs_pictures_change_with_the_look_as_it_is_pointed_at(open_page):
    """A tab then shows the change from the start, rather than picture by
    picture. Each picture draws a robot: two in a frame would hold the
    page up, and those of tabs not pointed at, drawn after each change,
    would make the robot turn in jerks.
    """
    page = open_page(init_scripts=(_LOG_PICTURES,))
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


@pytest.mark.ci_seconds(24)
def test_a_part_changed_leaves_the_other_tabs_pictures_as_they_are(open_page):
    """A picture shows its own choice on a robot otherwise plain
    (`Garage._pictureLook`): with the look's other parts on it, changing
    one would draw every other tab's pictures again as they open.
    """
    page = open_page(init_scripts=(_LOG_PICTURES,))
    open_garage(page)

    def show_every_part(extra_frames: int = 2) -> None:
        for part in PARTS:
            show_part(page, part)
            wait_for_pictures(page, part)
            # One picture a frame, were any to be drawn again.
            for _ in range(extra_frames):
                page.evaluate(_TWO_FRAMES)

    show_every_part(extra_frames=0)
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


def test_custom_picture_follows_a_colour_as_it_is_dragged(open_page):
    """Dragging a colour picker can change the look on every frame, before
    a picture begun in the last one is drawn.
    """
    page = open_page(init_scripts=(_LOG_PICTURES,))
    open_garage(page)
    choose(page, "scheme", "custom")
    wait_for_pictures(page, "scheme")
    page.evaluate(
        """() => {
          window.picturesDrawn = [];
          window.stopDrag = false;
          const body = document.getElementById('garage-body');
          let shade = 0;
          const drag = () => {
            if (window.stopDrag) return;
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
    page.evaluate("window.stopDrag = true")
    drawn = page.evaluate("window.picturesDrawn")
    assert [part for _, part in drawn] == ["scheme"] * len(drawn)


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


def test_each_topper_is_whole_in_its_picture(js_page: Page):
    shape = robot_shape()
    reach = js_page.evaluate(_TOPPER_REACH, shape)
    assert all(reach[topper] > 0 for topper in reach if topper != "none"), reach
    too_far = {
        topper: round(share, 2)
        for topper, share in reach.items()
        if share > TOPPER_REACH_LIMIT
    }
    assert not too_far


@pytest.mark.ci_seconds(5)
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


def test_look_that_fails_to_build_gives_way_to_the_robot_without_one(open_page):
    warnings: list[str] = []

    def failing(route):
        body = route.fetch().text()
        start = "export function dressedRobot(shape, look) {"
        assert start in body
        route.fulfill(
            body=body.replace(start, f"{start} throw new Error('a part failed');"),
            content_type="text/javascript",
        )

    page = open_page(
        routes=(("**/looks.js", failing),),
        before_goto=lambda p: p.on(
            "console",
            lambda message: message.type == "warning" and warnings.append(message.text),
        ),
    )
    expect(page.locator("#open-garage")).to_be_visible()
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    open_garage(page)
    page.evaluate(_TWO_FRAMES)
    page.locator("#garage-done").click()
    page.evaluate(_TWO_FRAMES)
    assert any("could not be built" in warning for warning in warnings)


def test_view_works_without_the_garage_when_it_fails_to_load(open_page):
    warnings: list[str] = []
    page = open_page(
        routes=(
            (
                "**/garage.js",
                lambda route: route.fulfill(
                    body="this isn't JavaScript(", content_type="text/javascript"
                ),
            ),
        ),
        before_goto=lambda p: p.on(
            "console",
            lambda message: message.type == "warning" and warnings.append(message.text),
        ),
    )
    page.wait_for_function(_PICTURE_DRAWN, timeout=TIMEOUT_S * 1000)
    expect(page.locator("#open-garage")).to_be_hidden()
    assert any("garage could not be loaded" in warning for warning in warnings)
