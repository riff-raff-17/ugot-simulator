// The garage: the view's mode for choosing the robot's look (looks.js),
// with the robot alone on a turntable, turned round by dragging.
//
// It draws a scene of its own on the view's canvas, through the view's
// renderer: a second WebGL context would compile every shader again,
// which is slow on Windows (`View.showArena` says why). Its lights are
// the view's kinds, one hemisphere and one sun with shadows, so the
// robot's materials take the shader programs the view already has.

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import {
  DECALS,
  DEFAULT_LOOK,
  MAX_NAME_LENGTH,
  MAX_RACE_NUMBER,
  RIMS,
  SCHEMES,
  TOPPERS,
  cleanName,
  dressedRobot,
  loadLook,
  randomLook,
  saveLook,
  shownName,
} from './looks.js';
import { forgetLooks, keepLooks } from './look-drawing.js';
import { Robot } from './robot.js';
import { TRAILS, Trail, forgetTrailPaintings, keepTrailPaintings } from './trails.js';

// The turntable's radius and height, in cm: wider than the robot's
// outline, corner to corner.
const TURNTABLE = { radius: 24, height: 1.2 };
// The camera: where it starts, and where it looks, in cm from the
// turntable's centre on the floor, for a robot `CAMERA_FOR_HEIGHT` high;
// and how near and far it may go. For each cm a robot is taller, such as
// the Engineer with its arm up, the camera looks `CAMERA_FOR_TALLER.up`
// cm higher and stands `CAMERA_FOR_TALLER.away` cm further off, so it all
// shows.
const CAMERA_START = [42, 30, 42];
const CAMERA_LOOK = [0, 9, 0];
const CAMERA_FOR_HEIGHT = 12;
const CAMERA_FOR_TALLER = { up: 0.5, away: 1.5 };
const CAMERA_DISTANCE = { min: 22, max: 140 };
// How fast the robot turns on its own, in turns a minute:
// OrbitControls' `autoRotateSpeed`, given each frame's time.
const AUTO_TURN = 3;
// How long after the student lets go of the view, in seconds, the robot
// starts turning on its own again.
const AUTO_TURN_AFTER_S = 3;
// How fast its wheels roll on the turntable, in degrees a second.
const WHEEL_DEG_S = 60;
// Frames `_stopTrying` waits before taking a tried-on choice off, so
// crossing the gap between two tiles doesn't rebuild the kept look in
// between.
const STOP_TRYING_FRAMES = 2;

// The rolling road the robot drives on while its trails are shown, which
// carries its trail back from under it: from `front` to `back` along z,
// in cm; how wide; how fast it rolls, in cm a second, fast enough for a
// fire to show, and slow enough for it to be out by the back end; and
// the lip over that end, `depth` cm deep, longer than any mark that stays
// on the mat, so they go under it whole; and the most quads its trail
// has: over twice what any trail has on it at once, as `Trail` drops the
// oldest half, but few, as they're sent to the GPU each time a trail is
// tried on.
export const ROAD = {
  front: -18, back: 52, width: 28, speed: 22, lip: { depth: 7, height: 0.6 },
  mostQuads: 1000,
};
// Where the camera looks while the road is there, and how far off it is,
// in cm, for it all to show, for a robot `CAMERA_FOR_HEIGHT` high.
const ROAD_CAMERA = { look: [0, 5, 14], distance: 92 };

// The parts the garage has pictures of, by a look's field, as
// index.html's `#garage-parts` tabs name them: each choice's name, what
// the part is called after it ("Hypno rims"), and which of
// `PICTURE_VIEWS` its pictures are taken from.
const PARTS = {
  scheme: {
    choices: Object.fromEntries(Object.entries(SCHEMES).map(([value, { label }]) => [value, label])),
    noun: 'colours',
    view: 'whole',
  },
  rim: { choices: RIMS, noun: 'rims', view: 'wheel' },
  decal: { choices: DECALS, noun: 'decal', view: 'block' },
  topper: { choices: TOPPERS, noun: 'topper', view: 'above' },
  trail: { choices: TRAILS, noun: 'trail', view: 'behind' },
};
// A picture's width over its height.
export const PICTURE_ASPECT = 4 / 3;
// Where pictures are taken from, for a robot of `shape`, `height` cm high,
// in cm in the robot's frame (robot.js's header), on the turntable: the
// camera's position, the point it looks at, and its vertical field of view
// in degrees. All but `above` and `behind` look from the front left;
// `whole` from further off the taller the robot, so its arm shows; `wheel`
// looks at the front left wheel's outer face, square on. `above` looks from
// the back left, where toppers show best, taking in each topper whole
// (`test_each_topper_is_whole_in_its_picture`) and letting the wheels
// run off its edges. `behind` looks at the trail on the rolling road.
export const PICTURE_VIEWS = {
  whole: (shape, height) => {
    const taller = Math.max(0, height - CAMERA_FOR_HEIGHT);
    const look = 4 + 0.45 * taller;
    const off = 1 + taller / 35;
    return [[-45 * off, look + 36 * off, -45 * off], [0, look, 0], 20];
  },
  above: () => [[-59.5, 49, 55.5], [-1, 13.2, 6.5], 17],
  block: () => [[-30, 26, -30], [0, 8, 0], 18],
  behind: () => [[-34, 46, 62], [0, 2, 15], 36],
  wheel: (shape) => {
    const centre = [-shape.track_cm / 2, shape.wheel_diameter_cm / 2, -shape.wheelbase_cm / 2];
    return [[centre[0] - 30, centre[1], centre[2]], centre, 17];
  },
};

// Behind the robot on the turntable, and darker towards the edges under
// index.html's `#garage-vignette`, rather than a gradient here, which
// would need a shader program of its own (`View.keepPrograms`).
const BACKDROP = new THREE.Color(0x7f97b2);
// Behind the robot in the pictures: light, so dark colour schemes show at
// their size.
const PICTURE_BACKGROUND = new THREE.Color(0xdde3ea);

const ids = [
  'garage', 'garage-vignette', 'garage-parts', 'garage-tiles', 'garage-trying', 'garage-custom', 'garage-body',
  'garage-accent', 'garage-number-field', 'garage-number',
  'garage-name', 'garage-name-on-robot', 'garage-random',
  'garage-reset', 'garage-done',
];

// A road rolling back under a robot of `shape` that stays where it is,
// with the robot's trail on it, as `object`.
class RollingRoad {
  // `trailName` is one of `TRAILS`. Its trail runs all along it, as it is
  // at the page's time `nowS`, for `camera`.
  constructor(shape, trailName, nowS, camera) {
    this.object = new THREE.Group();
    const add = (width, height, from, to, colour) => {
      const part = new THREE.Mesh(
        new THREE.BoxGeometry(width, height, to - from),
        new THREE.MeshLambertMaterial({ color: colour }),
      );
      part.receiveShadow = true;
      this.object.add(part);
      part.position.z = (from + to) / 2;
      return part;
    };
    // As high as the turntable's top, just above it so the two don't
    // flicker.
    add(ROAD.width, TURNTABLE.height, ROAD.front, ROAD.back, 0xf4f1e8).position.y =
      0.03 - TURNTABLE.height / 2;
    const { depth, height } = ROAD.lip;
    add(ROAD.width + 1, TURNTABLE.height + height, ROAD.back - depth, ROAD.back + 0.5, 0xb4bfca)
      .position.y = (height - TURNTABLE.height) / 2;

    this._trail = null;
    this._rolled = 0;
    this.setTrail(trailName, shape, nowS, camera);
  }

  // Draws `trailName`, one of `TRAILS`, all along the road for `shape`,
  // as it is at the page's time `nowS`, for `camera`.
  setTrail(trailName, shape, nowS, camera) {
    if (this._trail) {
      this.object.remove(this._trail.object);
      this._trail.dispose();
    }
    this._trail = new Trail(ROAD.mostQuads, trailName, shape);
    this.object.add(this._trail.object);
    // How far it has rolled, in cm.
    this._rolled = 0;
    const length = ROAD.back + shape.wheelbase_cm;
    for (let left = length; left > 0; left -= 1) this.roll(1, nowS - left / ROAD.speed, camera);
    this.roll(0, nowS, camera);
  }

  // Rolls it on by `cm`, to the page's time `nowS`.
  roll(cm, nowS, camera) {
    this._rolled += cm;
    const { object } = this._trail;
    object.position.z = this._rolled;
    this._trail.follow({ x: 0, z: -this._rolled, heading: 0 }, nowS, camera);
    this._trail.hideBeyond(ROAD.back - ROAD.lip.depth - this._rolled);
  }

  dispose() {
    this._trail.dispose();
    for (const part of this.object.children) {
      if (!part.isMesh) continue;
      part.geometry.dispose();
      part.material.dispose();
    }
  }
}

// The garage mode. Calls `onStop` once it has closed.
export class Garage {
  constructor(view, onStop) {
    this._view = view;
    this._onStop = onStop;
    this._elements = Object.fromEntries(ids.map((id) => [id, document.getElementById(id)]));
    this.open = false;
    this.look = loadLook();
    this._shape = null;
    this._robot = null;
    // What `_build` last built for the robot and the road, as JSON.
    this._builtRobot = null;
    this._builtRoad = null;
    // Whether `_build` is waiting for the next `render` (set by pointer
    // events so same-frame leave + enter build once).
    this._robotDirty = false;
    // A deferred `_stopTrying`, as `{ part, value, frames }`, or `null`.
    this._pendingStop = null;
    // The rolling road under it, or `null` while its trails aren't shown.
    this._road = null;
    this._lastFrameS = null;
    this._wheelDeg = 0;
    // The `setTimeout` that starts the robot turning again, or `null`.
    this._autoTurnTimer = null;
    // The part whose pictures are shown: one of `PARTS`.
    this._part = 'scheme';
    // The part whose tab is pointed at or has the focus, so may be shown
    // next, or `null`.
    this._nextPart = null;
    // The pictures, by part, each as `_fillChoices` makes it.
    this._tiles = {};
    // The custom colours' swatches, on their picture: body, then accent.
    this._swatches = [];
    // What the robot is trying on, as `{ part, value }`, while its picture
    // is pointed at or has the focus; or `null`.
    this._tryingOn = null;
    this._pictureCamera = new THREE.PerspectiveCamera(20, PICTURE_ASPECT, 1, 500);

    this._scene = new THREE.Scene();
    this._scene.add(new THREE.HemisphereLight(0xffffff, 0xb4bcc6, 1.8));
    const sun = new THREE.DirectionalLight(0xffffff, 2.2);
    sun.position.set(-30, 80, 45);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    sun.shadow.normalBias = 0.3;
    const reach = TURNTABLE.radius + 6;
    Object.assign(sun.shadow.camera, { left: -reach, right: reach, top: reach, bottom: -reach, far: 200 });
    this._scene.add(sun, sun.target);
    const turntable = new THREE.Mesh(
      new THREE.CylinderGeometry(TURNTABLE.radius, TURNTABLE.radius, TURNTABLE.height, 48),
      new THREE.MeshLambertMaterial({ color: 0xc9d1da }),
    );
    turntable.position.y = -TURNTABLE.height / 2;
    turntable.receiveShadow = true;
    this._scene.add(turntable);

    this._camera = new THREE.PerspectiveCamera(40, 1, 1, 1000);
    this._controls = new OrbitControls(this._camera, view.canvas);
    this._controls.enableDamping = true;
    this._controls.enabled = false;
    this._controls.minDistance = CAMERA_DISTANCE.min;
    this._controls.maxDistance = CAMERA_DISTANCE.max;
    // Never below the turntable.
    this._controls.maxPolarAngle = 0.48 * Math.PI;
    // The robot stops turning on its own when the student presses,
    // touches or scrolls the view, and turns again `AUTO_TURN_AFTER_S`
    // after they let go: OrbitControls' `start` and `end`.
    this._controls.addEventListener('start', () => {
      clearTimeout(this._autoTurnTimer);
      this._controls.autoRotate = false;
    });
    this._controls.addEventListener('end', () => {
      clearTimeout(this._autoTurnTimer);
      this._autoTurnTimer = setTimeout(() => {
        this._autoTurnTimer = null;
        this._controls.autoRotate = true;
      }, AUTO_TURN_AFTER_S * 1000);
    });

    this._fillChoices();
    this._listen();
  }

  // Returns the robot of `shape`, the `arena` event's `robot`, in this
  // garage's look. Throws as `dressedRobot` does.
  robotFor(shape) {
    return dressedRobot(shape, this.look);
  }

  // Returns whether the look has a name, which `robotFor`'s robot shows
  // in its `nameTag`.
  hasName() {
    return shownName(this.look) !== '';
  }

  // Opens the garage on a robot of `shape`, the `arena` event's `robot`.
  start(shape) {
    this.open = true;
    this._shape = shape;
    this._lastFrameS = null;
    this._pendingStop = null;
    this._robotDirty = false;
    this._camera.position.set(...CAMERA_START);
    this._controls.target.set(...CAMERA_LOOK);
    this._controls.autoRotate = true;
    this._controls.autoRotateSpeed = AUTO_TURN;
    this._controls.enabled = true;
    this._view.setControlsOn(false);
    this._showLook();
    this._elements.garage.hidden = false;
    this._elements['garage-vignette'].hidden = false;
    keepLooks();
    keepTrailPaintings();
    this._build();
    this._aimCamera();
  }

  // Builds the robot again as `shape`, the `arena` event's `robot`,
  // unless it's that model already, keeping the camera where the student
  // has it. Requires the garage open.
  changeShape(shape) {
    const changed = shape.model !== this._shape.model;
    this._shape = shape;
    if (changed) this._build();
  }

  // Looks at the robot, or at the rolling road too while its trails are
  // shown, from the side the student looks from. Requires the robot built.
  _aimCamera() {
    const { target } = this._controls;
    const away = this._camera.position.clone().sub(target);
    const taller = Math.max(0, this._robot.height - CAMERA_FOR_HEIGHT);
    let distance;
    if (this._part === 'trail') {
      target.set(...ROAD_CAMERA.look);
      distance = ROAD_CAMERA.distance;
    } else {
      target.set(...CAMERA_LOOK);
      distance = new THREE.Vector3(...CAMERA_START).distanceTo(target);
    }
    target.y += taller * CAMERA_FOR_TALLER.up;
    away.setLength(distance + taller * CAMERA_FOR_TALLER.away);
    this._camera.position.copy(target).add(away);
  }

  // Closes the garage. Safe to call while closed, or after a failure.
  stop() {
    if (!this.open) return;
    this.open = false;
    this._pendingStop = null;
    this._robotDirty = false;
    this._tryingOn = null;
    this._elements['garage-trying'].hidden = true;
    this._elements.garage.hidden = true;
    this._elements['garage-vignette'].hidden = true;
    this._controls.enabled = false;
    this._view.setControlsOn(true);
    this._dropRobot();
    // Those it tried on. The arena's robot, built next, paints its own.
    forgetLooks();
    forgetTrailPaintings();
    this._onStop();
  }

  // Draws a frame at the page's time `nowS`, in seconds.
  render(nowS) {
    const frameS = this._lastFrameS === null ? 0 : nowS - this._lastFrameS;
    this._lastFrameS = nowS;
    if (this._pendingStop) {
      this._pendingStop.frames -= 1;
      if (this._pendingStop.frames <= 0) this._clearPendingStop();
    }
    if (this._robotDirty) this._build();
    this._view.fit();
    const canvas = this._view.canvas;
    const aspect = canvas.clientWidth / canvas.clientHeight;
    if (aspect > 0 && aspect !== this._camera.aspect) {
      this._camera.aspect = aspect;
      this._camera.updateProjectionMatrix();
    }
    this._controls.update(frameS);
    if (this._robot) {
      const wheelRadius = this._shape.wheel_diameter_cm / 2;
      const degS = this._road ? THREE.MathUtils.radToDeg(ROAD.speed / wheelRadius) : WHEEL_DEG_S;
      this._wheelDeg += degS * frameS;
      this._robot.setWheelAngles(this._robot.wheels.map(() => this._wheelDeg));
    }
    this._road?.roll(ROAD.speed * frameS, nowS, this._camera);
    this._drawPictures(nowS);
    const renderer = this._view.renderer;
    renderer.shadowMap.needsUpdate = true;
    this._scene.background = BACKDROP;
    renderer.render(this._scene, this._camera);
    this._view.keepPrograms();
  }

  // Brings the pictures shown up to date, and those of the tab about to
  // be, so that they are by the time it opens: one a frame, as each draws
  // a robot, and many at once would hold the page up. Until its turn, a
  // picture shows what it did. The other tabs' wait: drawn after each
  // change to the colours, they'd make the robot turn in jerks.
  // Drawn here, not shipped as image files: those would need making
  // again whenever a part changes, which nothing checks, and would show
  // one scheme's colours, not the student's.
  // Each is drawn into the corner of the view's canvas and copied out,
  // before the garage is drawn over it, as `View._drawRobotCamera` draws
  // its picture (the file's header says why there's one WebGL context).
  _drawPictures(nowS) {
    const picture = this._pictureToDraw();
    if (!picture) return;
    this._drawPicture(picture, nowS);
    picture.tile.drawn = picture.key;
  }

  // Returns the next picture whose look has changed since it was drawn, as
  // `{ part, tile, look, key, width, height }`: its part, one of `PARTS`;
  // its look, `_pictureLook`'s; that and the robot's model, as JSON; and
  // its size, in pixels. Returns `null` for none. `_part`'s come first,
  // then `_nextPart`'s.
  _pictureToDraw() {
    const source = this._view.renderer.domElement;
    // Every picture's size: a hidden one's canvas has none.
    const shownWidth = this._tiles[this._part][0].canvas.clientWidth;
    const width = Math.min(Math.round(shownWidth * window.devicePixelRatio), source.width);
    const height = Math.min(Math.round(width / PICTURE_ASPECT), source.height);
    // Hidden, with the panel: drawn once it's shown.
    if (width <= 0 || height <= 0) return null;
    for (const part of [this._part, this._nextPart]) {
      for (const tile of this._tiles[part] ?? []) {
        const look = this._pictureLook(part, tile.value);
        const key = JSON.stringify([this._shape.model, look]);
        if (tile.drawn !== key) return { part, tile, look, key, width, height };
      }
    }
    return null;
  }

  // Returns the look that the picture of `value` for `part` shows: that
  // choice, in the kept look's colours, on a robot otherwise plain. With
  // the kept look's other parts on it, changing one would mean drawing
  // every other tab's pictures again.
  _pictureLook(part, value) {
    const { scheme, body, accent, number } = this.look;
    const look = { ...DEFAULT_LOOK, scheme, [part]: value };
    // Each only where it shows, so that changing it draws no other
    // picture again.
    if (look.scheme === 'custom') Object.assign(look, { body, accent });
    if (look.decal === 'stripes') look.number = number;
    return look;
  }

  // Draws a picture, as `_pictureToDraw` returns it: its robot from its
  // part's view, with its trail, as it is at the page's time `nowS`, if
  // that's what the part's pictures show.
  _drawPicture({ part, tile: { canvas }, look, width, height }, nowS) {
    let robot;
    try {
      robot = dressedRobot(this._shape, look);
    } catch (error) {
      console.warn('A picture\'s look could not be built, so it shows the robot without one.', error);
      robot = new Robot(this._shape);
    }
    const [position, target, fov] = PICTURE_VIEWS[PARTS[part].view](this._shape, robot.height);
    const camera = this._pictureCamera;
    camera.fov = fov;
    camera.updateProjectionMatrix();
    camera.position.set(...position);
    camera.lookAt(...target);
    const road = part === 'trail' ? new RollingRoad(this._shape, look.trail, nowS, camera) : null;

    const shown = [this._robot, this._road].filter(Boolean).map(({ object }) => object);
    for (const object of shown) object.visible = false;
    const renderer = this._view.renderer;
    const ratio = renderer.getPixelRatio();
    renderer.setScissorTest(true);
    this._scene.add(robot.object);
    if (road) this._scene.add(road.object);
    renderer.setViewport(0, 0, width / ratio, height / ratio);
    renderer.setScissor(0, 0, width / ratio, height / ratio);
    renderer.shadowMap.needsUpdate = true;
    this._scene.background = PICTURE_BACKGROUND;
    renderer.render(this._scene, camera);
    // Before the robot is freed, so trying the picture on compiles none.
    this._view.keepPrograms();
    this._scene.remove(robot.object);
    robot.dispose();
    if (road) {
      this._scene.remove(road.object);
      road.dispose();
    }
    renderer.setScissorTest(false);
    const size = renderer.getSize(new THREE.Vector2());
    renderer.setViewport(0, 0, size.x, size.y);
    for (const object of shown) object.visible = true;

    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width;
      canvas.height = height;
    }
    const source = renderer.domElement;
    // The viewport's origin is the canvas's bottom left.
    canvas.getContext('2d')
      .drawImage(source, 0, source.height - height, width, height, 0, 0, width, height);
  }

  // Returns the look the robot on the turntable shows: the kept one,
  // with what it's trying on.
  _shownLook() {
    const trying = this._tryingOn;
    return trying ? { ...this.look, [trying.part]: trying.value } : this.look;
  }

  // Builds the robot in `_shownLook`, or a plain `Robot` if that fails,
  // and its trail on a rolling road while its trails are shown. Each is
  // rebuilt only when what it shows has changed, so hovering trails leaves
  // the robot alone and keeping what's tried on rebuilds neither.
  _build() {
    this._robotDirty = false;
    const look = this._shownLook();
    const { trail, ...robotLook } = look;
    const builtRobot = JSON.stringify([this._shape.model, robotLook]);
    if (!this._robot || this._builtRobot !== builtRobot) {
      if (this._robot) {
        this._scene.remove(this._robot.object);
        this._robot.dispose();
      }
      this._builtRobot = builtRobot;
      try {
        this._robot = dressedRobot(this._shape, look);
      } catch (error) {
        console.warn('The robot\'s look could not be built, so it is drawn without one.', error);
        this._robot = new Robot(this._shape);
      }
      this._scene.add(this._robot.object);
    }
    const builtRoad = this._part === 'trail' ? JSON.stringify([this._shape.model, trail]) : null;
    if (this._builtRoad === builtRoad) return;
    this._builtRoad = builtRoad;
    if (!builtRoad) {
      if (this._road) {
        this._scene.remove(this._road.object);
        this._road.dispose();
        this._road = null;
      }
      return;
    }
    const nowS = this._lastFrameS ?? performance.now() / 1000;
    if (this._road) {
      this._road.setTrail(trail, this._shape, nowS, this._camera);
    } else {
      this._road = new RollingRoad(this._shape, trail, nowS, this._camera);
      this._scene.add(this._road.object);
    }
  }

  _dropRobot() {
    this._builtRobot = null;
    this._builtRoad = null;
    if (this._road) {
      this._scene.remove(this._road.object);
      this._road.dispose();
      this._road = null;
    }
    if (!this._robot) return;
    this._scene.remove(this._robot.object);
    this._robot.dispose();
    this._robot = null;
  }

  // Keeps `look`, shows it in the panel and on the turntable, which
  // stops trying anything on.
  _setLook(look) {
    this.look = look;
    this._pendingStop = null;
    this._tryingOn = null;
    this._elements['garage-trying'].hidden = true;
    saveLook(look);
    this._showLook();
    this._build();
  }

  // Puts `value` on the robot for `part` until `_stopTrying`, and says so
  // over the view; or, when the look has it already, takes off whatever
  // the robot was trying on.
  _tryOn(part, value) {
    this._pendingStop = null;
    const trying = this.look[part] === value ? null : { part, value };
    if (trying?.part === this._tryingOn?.part && trying?.value === this._tryingOn?.value) return;
    this._tryingOn = trying;
    const note = this._elements['garage-trying'];
    note.hidden = !trying;
    if (trying) {
      const { choices, noun } = PARTS[part];
      const what = value === 'none' ? `no ${noun}` : `${choices[value]} ${noun}`;
      note.textContent = `Trying on ${what} · click to keep it`;
    }
    this._robotDirty = true;
  }

  // Schedules taking `value` for `part` off the robot, if it's trying it
  // on. Cancelled if `_tryOn` runs before `STOP_TRYING_FRAMES` frames pass.
  _stopTrying(part, value) {
    if (this._tryingOn?.part !== part || this._tryingOn.value !== value) return;
    this._pendingStop = { part, value, frames: STOP_TRYING_FRAMES };
  }

  _clearPendingStop() {
    const pending = this._pendingStop;
    this._pendingStop = null;
    if (!pending || this._tryingOn?.part !== pending.part || this._tryingOn.value !== pending.value) {
      return;
    }
    this._tryingOn = null;
    this._elements['garage-trying'].hidden = true;
    this._robotDirty = true;
  }

  // Makes a picture for each choice of each of `PARTS`, in
  // `#garage-tiles`, one set to each part, by its `data-part`.
  _fillChoices() {
    for (const [part, { choices }] of Object.entries(PARTS)) {
      const set = document.createElement('div');
      set.className = 'tiles';
      set.dataset.part = part;
      this._tiles[part] = Object.entries(choices).map(([value, label]) => {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'tile';
        button.dataset.value = value;
        const canvas = document.createElement('canvas');
        canvas.style.aspectRatio = String(PICTURE_ASPECT);
        const name = document.createElement('span');
        name.textContent = label;
        button.append(canvas, name);
        set.append(button);
        // `drawn`: the look its picture was last drawn in, as JSON.
        return { value, button, canvas, drawn: null };
      });
      this._elements['garage-tiles'].append(set);
    }
    const swatches = document.createElement('span');
    swatches.className = 'swatches';
    this._swatches = [document.createElement('i'), document.createElement('i')];
    swatches.append(...this._swatches);
    this._tiles.scheme.find((tile) => tile.value === 'custom').button.append(swatches);
    this._elements['garage-name'].maxLength = MAX_NAME_LENGTH;
    this._elements['garage-number'].max = MAX_RACE_NUMBER;
  }

  // Shows `look` in the panel: the chosen pictures and the fields.
  _showLook() {
    const { look } = this;
    const elements = this._elements;
    for (const [part, tiles] of Object.entries(this._tiles)) {
      for (const tile of tiles) tile.button.setAttribute('aria-pressed', String(tile.value === look[part]));
    }
    const [body, accent] = this._swatches;
    body.style.background = look.body;
    accent.style.background = look.accent;
    elements['garage-body'].value = look.body;
    elements['garage-accent'].value = look.accent;
    elements['garage-number'].value = String(look.number);
    // Not while it's typed in, which would move the cursor.
    if (document.activeElement !== elements['garage-name']) {
      elements['garage-name'].value = look.name;
    }
    elements['garage-name-on-robot'].checked = look.nameOnRobot;
    this._showPart();
  }

  // Shows `_part`'s pictures, and the fields its choice in the look has.
  _showPart() {
    const part = this._part;
    const elements = this._elements;
    for (const tab of elements['garage-parts'].querySelectorAll('[data-part]')) {
      tab.setAttribute('aria-pressed', String(tab.dataset.part === part));
    }
    for (const set of elements['garage-tiles'].children) set.hidden = set.dataset.part !== part;
    elements['garage-custom'].hidden = part !== 'scheme' || this.look.scheme !== 'custom';
    elements['garage-number-field'].hidden = part !== 'decal' || this.look.decal !== 'stripes';
  }

  _listen() {
    const elements = this._elements;
    const onChange = (id, key, read = (element) => element.value) => {
      elements[id].addEventListener(id === 'garage-name' ? 'input' : 'change', () => {
        this._setLook({ ...this.look, [key]: read(elements[id]) });
      });
    };
    onChange('garage-name', 'name', (element) => cleanName(element.value));
    onChange('garage-name-on-robot', 'nameOnRobot', (element) => element.checked);
    // A colour picker sends `input` as it's dragged, and `change` once
    // it's closed: the robot follows as it's dragged.
    for (const [id, key] of [['garage-body', 'body'], ['garage-accent', 'accent']]) {
      elements[id].addEventListener('input', () => {
        this._setLook({ ...this.look, [key]: elements[id].value });
      });
    }
    elements['garage-number'].addEventListener('change', () => {
      const number = Math.round(Number(elements['garage-number'].value));
      const valid = Number.isFinite(number) && number >= 0 && number <= MAX_RACE_NUMBER;
      this._setLook({ ...this.look, number: valid ? number : this.look.number });
    });
    elements['garage-random'].addEventListener('click', () => this._setLook(randomLook(this.look)));
    elements['garage-reset'].addEventListener('click', () => {
      this._setLook({ ...DEFAULT_LOOK, name: this.look.name });
    });
    elements['garage-done'].addEventListener('click', () => this.stop());
    for (const tab of elements['garage-parts'].querySelectorAll('[data-part]')) {
      tab.addEventListener('click', () => {
        if (this._pendingStop) this._clearPendingStop();
        const before = this._part;
        this._part = tab.dataset.part;
        this._showPart();
        if ((before === 'trail') === (this._part === 'trail')) return;
        this._aimCamera();
        this._build();
      });
      const { part } = tab.dataset;
      for (const type of ['pointerenter', 'focus']) {
        tab.addEventListener(type, () => { this._nextPart = part; });
      }
      for (const type of ['pointerleave', 'blur']) {
        tab.addEventListener(type, () => {
          if (this._nextPart === part) this._nextPart = null;
        });
      }
    }
    // Pointing at a picture, or tabbing to it, tries its choice on; a
    // click, or a tap, keeps it.
    for (const [part, tiles] of Object.entries(this._tiles)) {
      for (const { value, button } of tiles) {
        button.addEventListener('click', () => this._setLook({ ...this.look, [part]: value }));
        for (const type of ['pointerenter', 'focus']) {
          button.addEventListener(type, () => this._tryOn(part, value));
        }
        for (const type of ['pointerleave', 'blur']) {
          button.addEventListener(type, () => this._stopTrying(part, value));
        }
      }
    }
  }
}
