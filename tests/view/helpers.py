"""Shared constants and helpers for the view's browser tests."""

import io

from PIL import Image
from playwright.sync_api import Page, expect

from ugot_simulator import mecanum, view_server
from ugot_simulator.arena_file import default_arena
from ugot_simulator.simulation import Snapshot


def robot_shape(model: str = mecanum.MODELS[0]) -> dict:
    """Returns the view's robot geometry dictionary for `model`, without
    starting a `ViewServer`.
    """
    return view_server.arena_message(mecanum.simulation(default_arena(), model=model))[
        "robot"
    ]


# The longest the page may take to show what a test expects, in seconds:
# longer than a page drawing in software on a busy machine takes.
TIMEOUT_S = 10


# The size of every page a test opens, in CSS pixels: smaller than
# Playwright's own, and the size of the notebook frame in
# README.md › Quickstart, which students watch the view in. While
# anything in it changes, the view draws every animation frame, which in
# software costs time with each pixel drawn.
PAGE_SIZE = {"width": 800, "height": 500}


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


def picture_stays_blank(page: Page) -> bool:
    """Returns whether the panel's camera picture, cleared, is still blank
    once the page has drawn two more frames. Requires the view to be
    drawing meanwhile, as `keep_drawing` or the editor has it.
    """
    page.evaluate(_CLEAR_PICTURE)
    page.evaluate(_TWO_FRAMES)
    return not page.evaluate(_PICTURE_DRAWN)


def scene_picture(page: Page) -> Image.Image:
    """Returns what the 3D view shows, once the page has drawn two more
    frames.
    """
    page.evaluate(_TWO_FRAMES)
    picture = page.locator("#scene canvas:not(#editor-overlay)").screenshot()
    return Image.open(io.BytesIO(picture)).convert("RGB")


# Run in the page before its own scripts: has `setHidden` hide the page
# or show it, as switching tabs does, as a headless browser shows them all.
_SET_HIDDEN = """window.setHidden = (hidden) => {
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden });
  document.dispatchEvent(new Event('visibilitychange'));
}"""


def start_editing(page: Page) -> None:
    page.locator("#edit-arena").click()
    expect(page.locator("#editor")).to_be_visible()
    expect(page.locator("#watching")).to_be_hidden()
    # The first check's answer.
    expect(page.locator("#editor-problems")).to_contain_text("None")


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


# looks.js's `STORAGE_KEY`: where it keeps the robot's look, in
# `localStorage`.
LOOK_KEY = "ugot-simulator.robot-look"


def warnings_logged(page: Page) -> list[str]:
    """Returns the list the page's console warnings go in, from now on."""
    warnings: list[str] = []
    page.on(
        "console",
        lambda message: message.type == "warning" and warnings.append(message.text),
    )
    return warnings
