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
import { Robot } from './robot.js';

// The turntable's radius and height, in cm: wider than the robot's
// outline, corner to corner.
const TURNTABLE = { radius: 24, height: 1.2 };
// The camera: where it starts, and where it looks, in cm from the
// turntable's centre on the floor, for a robot `CAMERA_FOR_HEIGHT` high;
// and how near and far it may go. A taller robot, such as the
// engineering vehicle, is seen from further off, looking higher, so it
// all shows.
const CAMERA_START = [42, 30, 42];
const CAMERA_LOOK = [0, 9, 0];
const CAMERA_FOR_HEIGHT = 12;
const CAMERA_DISTANCE = { min: 22, max: 140 };
// How fast the robot turns on its own, in turns a minute:
// OrbitControls' `autoRotateSpeed`, given each frame's time.
const AUTO_TURN = 3;
// How long after the student lets go of the view, in seconds, the robot
// starts turning on its own again.
const AUTO_TURN_AFTER_S = 3;
// How fast its wheels roll on the turntable, in degrees a second.
const WHEEL_DEG_S = 60;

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
};
// A picture's width over its height.
export const PICTURE_ASPECT = 4 / 3;
// Where pictures are taken from, for a robot of `shape`, in cm in the
// robot's frame (robot.js's header), on the turntable: the camera's
// position, the point it looks at, and its vertical field of view in
// degrees. All look from the front left; `wheel` looks at the front
// left wheel's outer face, square on. `above` looks at the robot's top
// and back, where toppers go, taking in each topper whole
// (`test_each_topper_is_whole_in_its_picture`) and letting the wheels
// run off its edges.
export const PICTURE_VIEWS = {
  whole: () => [[-45, 40, -45], [0, 4, 0], 20],
  above: () => [[-45, 55, -40], [0, 14, 5], 17],
  block: () => [[-30, 26, -30], [0, 8, 0], 18],
  wheel: (shape) => {
    const centre = [-shape.track_cm / 2, shape.wheel_diameter_cm / 2, -shape.wheelbase_cm / 2];
    return [[centre[0] - 30, centre[1], centre[2]], centre, 17];
  },
};

const ids = [
  'garage', 'garage-parts', 'garage-tiles', 'garage-trying', 'garage-custom', 'garage-body',
  'garage-accent', 'garage-number-field', 'garage-number',
  'garage-name', 'garage-name-on-robot', 'garage-random',
  'garage-reset', 'garage-done',
];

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
    this._lastFrameS = null;
    this._wheelDeg = 0;
    // The `setTimeout` that starts the robot turning again, or `null`.
    this._autoTurnTimer = null;
    // The part whose pictures are shown: one of `PARTS`.
    this._part = 'scheme';
    // The pictures, by part, each as `_fillChoices` makes it.
    this._tiles = {};
    // The custom colours' swatches, on their picture: body, then accent.
    this._swatches = [];
    // What the robot is trying on, as `{ part, value }`, while its picture
    // is pointed at or has the focus; or `null`.
    this._tryingOn = null;
    this._pictureCamera = new THREE.PerspectiveCamera(20, PICTURE_ASPECT, 1, 500);

    this._scene = new THREE.Scene();
    this._scene.background = new THREE.Color(0xdde3ea);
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
    this._controls.autoRotate = true;
    this._controls.autoRotateSpeed = AUTO_TURN;
    this._controls.enabled = true;
    this._view.setControlsOn(false);
    this._showLook();
    this._elements.garage.hidden = false;
    this._build();
    // For each cm the robot is taller than `CAMERA_FOR_HEIGHT`, the
    // camera looks half a cm higher and stands 1.5 cm further off.
    const taller = Math.max(0, this._robot.height - CAMERA_FOR_HEIGHT);
    const look = new THREE.Vector3(...CAMERA_LOOK);
    look.y += taller / 2;
    const away = new THREE.Vector3(...CAMERA_START).sub(new THREE.Vector3(...CAMERA_LOOK));
    away.setLength(away.length() + taller * 1.5);
    this._controls.target.copy(look);
    this._camera.position.copy(look).add(away);
    this._controls.update();
  }

  // Builds the robot again as `shape`, the `arena` event's `robot`,
  // unless it's that model already, keeping the camera where the student
  // has it. Requires the garage open.
  changeShape(shape) {
    const changed = shape.model !== this._shape.model;
    this._shape = shape;
    if (changed) this._build();
  }

  // Closes the garage. Safe to call while closed, or after a failure.
  stop() {
    if (!this.open) return;
    this.open = false;
    this._tryingOn = null;
    this._elements['garage-trying'].hidden = true;
    this._elements.garage.hidden = true;
    this._controls.enabled = false;
    this._view.setControlsOn(true);
    this._dropRobot();
    this._onStop();
  }

  // Draws a frame at the page's time `nowS`, in seconds.
  render(nowS) {
    const frameS = this._lastFrameS === null ? 0 : nowS - this._lastFrameS;
    this._lastFrameS = nowS;
    this._view.fit();
    const canvas = this._view.canvas;
    const aspect = canvas.clientWidth / canvas.clientHeight;
    if (aspect > 0 && aspect !== this._camera.aspect) {
      this._camera.aspect = aspect;
      this._camera.updateProjectionMatrix();
    }
    this._controls.update(frameS);
    if (this._robot) {
      this._wheelDeg += WHEEL_DEG_S * frameS;
      this._robot.setWheelAngles(this._robot.wheels.map(() => this._wheelDeg));
    }
    this._drawPictures();
    const renderer = this._view.renderer;
    renderer.shadowMap.needsUpdate = true;
    renderer.render(this._scene, this._camera);
  }

  // Draws each picture of `_part` whose look has changed since it was
  // drawn: the robot in the kept look with that choice, and no name.
  // Drawn here, not shipped as image files: those would need making
  // again whenever a part changes, which nothing checks, and would show
  // one look, not the student's.
  // Each is drawn into the corner of the view's canvas and copied out,
  // before the garage is drawn over it, as `View._drawRobotCamera` draws
  // its picture (the file's header says why there's one WebGL context).
  _drawPictures() {
    const renderer = this._view.renderer;
    const source = renderer.domElement;
    const shown = this._robot?.object;
    let drawing = false;
    for (const tile of this._tiles[this._part]) {
      const look = { ...this.look, [this._part]: tile.value, name: '' };
      // Only the custom scheme shows a look's own colours: left out of
      // the others, dragging a colour picker draws only its picture again.
      if (look.scheme !== 'custom') {
        Object.assign(look, { body: DEFAULT_LOOK.body, accent: DEFAULT_LOOK.accent });
      }
      const key = JSON.stringify([this._shape.model, look]);
      if (tile.drawn === key) continue;
      const width = Math.min(Math.round(tile.canvas.clientWidth * window.devicePixelRatio), source.width);
      const height = Math.min(Math.round(width / PICTURE_ASPECT), source.height);
      // Hidden, with the panel: drawn once it's shown.
      if (width <= 0 || height <= 0) continue;
      if (!drawing) {
        drawing = true;
        if (shown) shown.visible = false;
        renderer.setScissorTest(true);
      }
      this._drawPicture(look, tile.canvas, width, height);
      tile.drawn = key;
    }
    if (!drawing) return;
    renderer.setScissorTest(false);
    const size = renderer.getSize(new THREE.Vector2());
    renderer.setViewport(0, 0, size.x, size.y);
    if (shown) shown.visible = true;
  }

  // Draws the robot in `look` from `_part`'s view into `canvas`, `width`
  // by `height` pixels. Requires the scissor test on, and the robot on
  // the turntable hidden.
  _drawPicture(look, canvas, width, height) {
    let robot;
    try {
      robot = dressedRobot(this._shape, look);
    } catch (error) {
      console.warn('A picture\'s look could not be built, so it shows the robot without one.', error);
      robot = new Robot(this._shape);
    }
    const [position, target, fov] = PICTURE_VIEWS[PARTS[this._part].view](this._shape);
    const camera = this._pictureCamera;
    camera.fov = fov;
    camera.updateProjectionMatrix();
    camera.position.set(...position);
    camera.lookAt(...target);

    const renderer = this._view.renderer;
    const ratio = renderer.getPixelRatio();
    this._scene.add(robot.object);
    renderer.setViewport(0, 0, width / ratio, height / ratio);
    renderer.setScissor(0, 0, width / ratio, height / ratio);
    renderer.shadowMap.needsUpdate = true;
    renderer.render(this._scene, camera);
    this._scene.remove(robot.object);
    robot.dispose();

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

  // Builds the robot in `_shownLook`, or a plain `Robot` if that fails.
  _build() {
    this._dropRobot();
    try {
      this._robot = dressedRobot(this._shape, this._shownLook());
    } catch (error) {
      console.warn('The robot\'s look could not be built, so it is drawn without one.', error);
      this._robot = new Robot(this._shape);
    }
    this._scene.add(this._robot.object);
  }

  _dropRobot() {
    if (!this._robot) return;
    this._scene.remove(this._robot.object);
    this._robot.dispose();
    this._robot = null;
  }

  // Keeps `look`, shows it in the panel and on the turntable, which
  // stops trying anything on.
  _setLook(look) {
    this.look = look;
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
    this._build();
  }

  // Takes `value` for `part` off the robot, if it's trying it on.
  _stopTrying(part, value) {
    if (this._tryingOn?.part !== part || this._tryingOn.value !== value) return;
    this._tryingOn = null;
    this._elements['garage-trying'].hidden = true;
    this._build();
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
    elements['garage-number-field'].hidden = part !== 'decal' || this.look.decal !== 'number';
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
        this._part = tab.dataset.part;
        this._showPart();
      });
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
