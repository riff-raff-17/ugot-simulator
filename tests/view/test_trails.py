"""Trails in the view's page and `trails.js`."""

import json

import pytest
from PIL import ImageChops
from playwright.sync_api import Page, expect

from ugot_simulator import mecanum, view_server
from ugot_simulator.arena import (
    TRACK_CM,
)
from ugot_simulator.arena_file import (
    default_arena,
    default_arena_json,
)

from .helpers import (
    _PICTURE_DRAWN,
    _SET_HIDDEN,
    _TWO_FRAMES,
    LOOK_KEY,
    TIMEOUT_S,
    readings,
    scene_picture,
    warnings_logged,
)

pytestmark = pytest.mark.serial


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
