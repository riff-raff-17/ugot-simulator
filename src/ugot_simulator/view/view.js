// The view's page: connects to the view server's `/state` stream
// (view_server.py's module docstring has its events), draws the robot
// in the arena smoothly between states, and keeps the panel up to date.
// Its editing mode is editor.js's.

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { buildArena, disposeArena, sceneX, sceneZ } from './arena.js';
import { Editor } from './editor.js';
import { Robot } from './robot.js';

// How far behind the newest state the robot is drawn, in seconds. The
// robot is drawn between the two states either side of that moment, so
// this covers the time between states (`SEND_INTERVAL_S` in
// view_server.py) and a late one.
const DRAW_DELAY_S = 0.1;
// How much later, in seconds per state, the estimate of when states
// arrive may move (see `onState`).
const ARRIVAL_DRIFT_S = 0.001;
// States kept while none are drawn, as in a hidden tab.
const MAX_STATES = 400;

// The trail: its most segments, before the oldest half is dropped; the
// length of a segment, in cm; its width, in cm; and its height above
// the mat, in cm.
const TRAIL_SEGMENTS = 20000;
const TRAIL_STEP_CM = 1;
const TRAIL_WIDTH_CM = 1.2;
const TRAIL_HEIGHT_CM = 0.1;

// Where the follow camera sits, in cm from the robot, and how fast it
// catches up, per second.
const FOLLOW_BEHIND_CM = 45;
const FOLLOW_ABOVE_CM = 75;
const FOLLOW_AHEAD_CM = 20;
const FOLLOW_RATE = 4;

// How long after the robot's camera picture arrives the next is
// fetched, and after one fails, in milliseconds: about 30 a second,
// near how often the robot's camera gives a new picture
// (docs/robot-behaviour.md › Camera).
const CAMERA_REFRESH_MS = 33;
const CAMERA_RETRY_MS = 1000;

const elements = Object.fromEntries(
  ['connection', 'doing', 'move-left', 'blocked', 'time', 'position', 'heading',
    'wheels', 'distance', 'skipped-note', 'warnings', 'trail', 'clear-trail', 'beam',
    'tag-ids', 'robot-camera', 'camera-picture', 'no-webgl', 'scene', 'watching',
    'edit-arena', 'edit-arena-note', 'arena-files', 'arena-file', 'use-arena',
    'delete-arena', 'delete-arena-check', 'delete-arena-question', 'delete-arena-yes',
    'delete-arena-no', 'arena-status', 'arena-folder', 'keep-position', 'camera-lens']
    .map((id) => [id, document.getElementById(id)]),
);
const cameraButtons = document.querySelectorAll('[data-camera]');

// The arena from the last `arena` event, in arena.py's coordinates.
let arena = null;
// States received and not yet drawn past, oldest first; the first is
// the last one drawn past.
let states = [];
// The page's clock (performance.now(), in seconds) minus the
// simulation's `time_s`, when states arrive quickest.
let arrivalOffsetS = null;
// The 3D scene, or `null` in a browser without WebGL2.
let view = null;
// The last `arena` event's message.
let arenaMessage = null;
// The arena's editor, or `null` in a browser without WebGL2.
let editor = null;

// Requires `View` and `Trail` to be defined, which classes aren't
// until their declarations run.
function start() {
  if (hasWebGL2()) {
    view = new View(elements.scene);
    editor = new Editor(view, leaveEditing);
    requestAnimationFrame(frame);
  } else {
    elements['no-webgl'].hidden = false;
  }
  for (const button of cameraButtons) {
    button.disabled = !view;
    button.addEventListener('click', () => {
      for (const other of cameraButtons) {
        other.setAttribute('aria-pressed', String(other === button));
      }
      view.setCamera(button.dataset.camera);
    });
  }
  for (const id of ['trail', 'clear-trail', 'beam', 'tag-ids']) elements[id].disabled = !view;
  elements.trail.addEventListener('change', () => view.trail.setShown(elements.trail.checked));
  elements['clear-trail'].addEventListener('click', () => view.trail.clear());
  elements.beam.addEventListener('change', () => {
    view.beamShown = elements.beam.checked;
  });
  elements['tag-ids'].addEventListener('change', () => {
    view.setTagIdsShown(elements['tag-ids'].checked);
  });
  // PROTOTYPE: drawn here with WebGL2, else the simulator's.
  const usesLens = Boolean(view) && lensPicture;
  elements['camera-lens'].hidden = !usesLens;
  elements['camera-picture'].hidden = usesLens;
  elements['robot-camera'].addEventListener('change', () => {
    const shown = elements['robot-camera'].checked;
    elements['camera-lens'].hidden = !shown || !usesLens;
    elements['camera-picture'].hidden = !shown || usesLens;
  });
  elements['edit-arena'].addEventListener('click', startEditing);
  elements['keep-position'].addEventListener('change', changeKeepPosition);
  listenToArenaFiles();
  showCameraPictures();
  connect();
}

function startEditing() {
  elements.watching.hidden = true;
  view.trail.setShown(false);
  editor.start(arenaMessage);
}

// Shows the simulation again, once the editor has stopped.
function leaveEditing() {
  elements.watching.hidden = false;
  view.trail.setShown(elements.trail.checked);
  view.setTagIdsShown(elements['tag-ids'].checked);
  view.setArena(arenaMessage);
}

// The arena folder's listing, from the view server's `/arenas`, or
// `null` before it arrives or where it's refused.
let arenaFiles = null;

function listenToArenaFiles() {
  const select = elements['arena-file'];
  // The files may have changed on disk since the list was filled.
  select.addEventListener('focus', refreshArenaFiles);
  window.addEventListener('focus', refreshArenaFiles);
  select.addEventListener('change', showArenaFileButtons);
  elements['use-arena'].addEventListener('click', () => changeArenaFile('use'));
  elements['delete-arena'].addEventListener('click', () => {
    elements['delete-arena-question'].textContent =
      `Delete ${select.value} from ${arenaFiles.folder}? This can't be undone.`;
    elements['delete-arena-check'].hidden = false;
    // Below the buttons, which can be the last thing scrolled into view.
    elements['delete-arena-check'].scrollIntoView({ block: 'nearest' });
  });
  elements['delete-arena-yes'].addEventListener('click', () => changeArenaFile('delete'));
  elements['delete-arena-no'].addEventListener('click', () => {
    elements['delete-arena-check'].hidden = true;
  });
}

// Lists the arena files, choosing the one in use; hides the list where
// the server refuses it, on another computer.
async function refreshArenaFiles() {
  try {
    const response = await fetch('arenas');
    if (!response.ok) throw new Error(response.statusText);
    arenaFiles = await response.json();
  } catch {
    arenaFiles = null;
  }
  elements['arena-files'].hidden = !arenaFiles;
  if (!arenaFiles) return;
  elements['arena-folder'].textContent = `Saved in ${arenaFiles.folder}`;
  const select = elements['arena-file'];
  const chosen = select.value;
  select.replaceChildren(
    new Option('Default', ''),
    ...arenaFiles.files.map((file) => new Option(file, file)),
  );
  // What the student is choosing stays chosen, if it's still there;
  // otherwise, the one in use.
  const choosing = document.activeElement === select
    && (chosen === '' || arenaFiles.files.includes(chosen));
  select.value = choosing ? chosen : (arenaFiles.current ?? '');
  showArenaFileButtons();
}

// For the file in use, Use reads it again, as after changing it by
// hand, and says so; for the default arena in use, it has nothing to do.
function showArenaFileButtons() {
  const chosen = elements['arena-file'].value;
  const inUse = Boolean(arenaFiles) && chosen === (arenaFiles.current ?? '');
  elements['use-arena'].textContent = inUse && chosen !== '' ? 'Read again' : 'Use';
  elements['use-arena'].disabled = inUse && chosen === '';
  elements['delete-arena'].disabled = chosen === '';
  elements['delete-arena-check'].hidden = true;
}

// Has the simulator use, or delete, the chosen arena file: `action` is
// 'use' or 'delete'.
async function changeArenaFile(action) {
  const file = elements['arena-file'].value || null;
  const status = elements['arena-status'];
  elements['delete-arena-check'].hidden = true;
  try {
    const response = await fetch(`arena/${action}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ file }),
    });
    const answer = await response.json();
    status.textContent = !response.ok ? answer.error
      : action === 'use' ? `Using ${file ?? 'the default arena'}.`
        : `Deleted ${file}.`;
    status.classList.toggle('failed', !response.ok);
  } catch {
    status.textContent = 'Can\'t reach the simulator. Is it running?';
    status.classList.add('failed');
  }
  await refreshArenaFiles();
}

// Has the simulator leave the robot where it is when a program starts,
// or not, as the Keep position box now says. Every page's box follows
// the `keep-position` event; this one's goes back if the change fails.
async function changeKeepPosition() {
  const box = elements['keep-position'];
  const keep = box.checked;
  try {
    const response = await fetch('keep-position', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ keep }),
    });
    if (!response.ok) box.checked = !keep;
  } catch {
    box.checked = !keep;
  }
}

// Allows editing, or says why it can't be, by the `arena` event's
// `message`.
function showEditable(message) {
  const note = elements['edit-arena-note'];
  if (!view) {
    note.textContent = 'Editing the arena needs a browser that draws in 3D.';
  } else if (!message.editing.allowed) {
    note.textContent = 'Only the computer the simulator runs on can edit the arena.';
  }
  const editable = Boolean(view) && message.editing.allowed;
  elements['edit-arena'].disabled = !editable;
  note.hidden = editable;
}

// Fetches the robot's camera picture, again and again while it's shown,
// the page is visible and the arena isn't being edited, each once the
// last has arrived or failed. While editing, the panel hides it, and
// the simulator drawing it would hold up its answers to the editor's
// checks.
function showCameraPictures() {
  const picture = elements['camera-picture'];
  const fetchAfter = (delayMs) => setTimeout(() => {
    if (picture.hidden || document.hidden || editor?.editing) {
      fetchAfter(CAMERA_REFRESH_MS);
    } else {
      // A new address each time, so the browser fetches it again.
      picture.src = `camera.jpg?${Date.now()}`;
    }
  }, delayMs);
  picture.addEventListener('load', () => fetchAfter(CAMERA_REFRESH_MS));
  picture.addEventListener('error', () => fetchAfter(CAMERA_RETRY_MS));
  fetchAfter(0);
}

function connect() {
  const source = new EventSource('state');
  source.addEventListener('open', () => {
    elements.connection.textContent = 'Connected to the simulator.';
    elements.connection.classList.add('connected');
  });
  source.addEventListener('error', () => {
    elements.connection.textContent =
      'Not connected. Is the simulator running? Trying again…';
    elements.connection.classList.remove('connected');
  });
  source.addEventListener('arena', (event) => onArena(JSON.parse(event.data)));
  source.addEventListener('keep-position', (event) => {
    elements['keep-position'].checked = JSON.parse(event.data).keep;
  });
  source.addEventListener('warning', (event) => onWarning(JSON.parse(event.data)));
  source.addEventListener('program', onProgram);
  source.addEventListener('state', (event) => onState(JSON.parse(event.data)));
}

function onArena(message) {
  arena = message.arena;
  arenaMessage = message;
  showEditable(message);
  // invariant: edits-from-this-computer
  elements['keep-position'].disabled = !message.editing.allowed;
  // While editing, drawn when the editor stops.
  if (!editor?.editing) view?.setArena(message);
  // The stream sends one each time it connects, as when the simulator
  // is back.
  editor?.checkAgainIfFailed();
  refreshArenaFiles();
  // The server sends every warning again after this.
  clearWarnings();
}

function onProgram() {
  // The server sends every warning it still keeps again after this.
  clearWarnings();
}

function clearWarnings() {
  elements.warnings.replaceChildren(noneYet());
  elements['skipped-note'].hidden = true;
}

function onWarning({ message, from_program: fromProgram }) {
  elements.warnings.querySelector('.none')?.remove();
  const item = document.createElement('li');
  item.textContent = message;
  elements.warnings.append(item);
  // The note explains skipped calls, which are the warnings programs draw.
  if (fromProgram) elements['skipped-note'].hidden = false;
}

function onState(state) {
  const last = states[states.length - 1];
  if (last && state.time_s < last.time_s) {
    // The simulator restarted, or a program started (`Simulation.reset`).
    states = [];
    arrivalOffsetS = null;
    view?.trail.clear();
  }
  // A state that arrives late would make the robot jump, so the robot
  // is drawn by when states arrive quickest; a slow drift later lets
  // that follow a page that has become slower to receive them.
  const offsetS = performance.now() / 1000 - state.time_s;
  if (arrivalOffsetS === null || offsetS < arrivalOffsetS || offsetS - arrivalOffsetS > 1) {
    arrivalOffsetS = offsetS;
  } else {
    arrivalOffsetS += Math.min(ARRIVAL_DRIFT_S, offsetS - arrivalOffsetS);
  }
  states.push(state);
  while (states.length > MAX_STATES) passed(states.shift());
  showInPanel(state);
}

// PROTOTYPE: the panel's picture drawn by three.js, unless the page's
// address has `?picture=python`; `?camera-stats` shows its cost.
const params = new URLSearchParams(location.search);
const lensPicture = params.get('picture') !== 'python';
const lensStats = params.has('camera-stats') ? { lastMs: null, frames: [], lens: [], main: [] } : null;

function frame(nowMs) {
  requestAnimationFrame(frame);
  const lens = elements['camera-lens'];
  const context = lensPicture && !lens.hidden ? lens.getContext('2d') : null;
  view.render(drawnAt(nowMs / 1000), nowMs / 1000, context, lensStats);
  if (lensStats) showLensStats(nowMs);
}

// PROTOTYPE: shows the median and 90th percentile of the last 120
// frames' interval, and of the time the lens pass and the main pass
// took, each waited out on the GPU.
function showLensStats(nowMs) {
  const s = lensStats;
  if (s.lastMs !== null) s.frames.push(nowMs - s.lastMs);
  s.lastMs = nowMs;
  for (const list of [s.frames, s.lens, s.main]) while (list.length > 120) list.shift();
  const summary = (list) => {
    if (!list.length) return '-';
    const sorted = [...list].sort((a, b) => a - b);
    const at = (q) => sorted[Math.min(sorted.length - 1, Math.floor(q * sorted.length))];
    return `${at(0.5).toFixed(2)} / ${at(0.9).toFixed(2)} ms`;
  };
  const stats = document.getElementById('camera-stats');
  stats.hidden = false;
  stats.textContent = `median / 90%\nframe ${summary(s.frames)}\nlens  ${summary(s.lens)}\n`
    + `main  ${summary(s.main)}`;
}

// Returns the robot `DRAW_DELAY_S` behind the simulation's time at
// `nowS`, as `arrivalOffsetS` estimates it, between the two states
// either side; or `null` before the first state.
function drawnAt(nowS) {
  if (arrivalOffsetS === null || states.length === 0) return null;
  const timeS = nowS - arrivalOffsetS - DRAW_DELAY_S;
  while (states.length > 1 && states[1].time_s <= timeS) passed(states.shift());
  const [before, after] = states;
  if (!after || timeS <= before.time_s) {
    return {
      time_s: before.time_s,
      ...before.pose,
      wheel_deg: before.wheel_deg,
      distance_cm: before.distance_cm,
    };
  }
  const f = (timeS - before.time_s) / (after.time_s - before.time_s);
  const between = (from, to) => from + f * (to - from);
  return {
    time_s: timeS,
    x_cm: between(before.pose.x_cm, after.pose.x_cm),
    y_cm: between(before.pose.y_cm, after.pose.y_cm),
    // Headings and wheel angles aren't wrapped (arena.py's `Pose`,
    // simulation.py's `Snapshot`), so neither turns the long way round.
    heading_deg: between(before.pose.heading_deg, after.pose.heading_deg),
    wheel_deg: before.wheel_deg.map((deg, i) => between(deg, after.wheel_deg[i])),
    distance_cm: before.distance_cm === null || after.distance_cm === null
      ? before.distance_cm
      : between(before.distance_cm, after.distance_cm),
  };
}

// Records a state the drawn robot has moved past.
function passed(state) {
  if (view && arena) {
    view.trail.add(sceneX(arena, state.pose.x_cm), sceneZ(arena, state.pose.y_cm));
  }
}

function showInPanel(state) {
  const { motion, pose } = state;
  elements.doing.textContent = describe(motion);
  const moving = elements.doing.textContent !== 'Stopped';
  if (state.move_left_s !== null) {
    elements['move-left'].textContent =
      `This move ends in ${format(Math.max(state.move_left_s, 0))} s.`;
  } else {
    elements['move-left'].textContent = moving ? 'Keeps going until the next command.' : '';
  }
  elements.blocked.hidden = !state.blocked;
  elements.time.textContent = `${format(state.time_s)} s`;
  elements.position.textContent = `x ${format(pose.x_cm)} cm, y ${format(pose.y_cm)} cm`;
  // Shown from -180° to 180°, positive turned left.
  const heading = ((((pose.heading_deg + 180) % 360) + 360) % 360) - 180;
  elements.heading.textContent = `${format(heading)}°`;
  const [lf, rf, lb, rb] = motion.wheel_rpm.map((rpm) => format(rpm, 0).padStart(4));
  elements.wheels.textContent = `LF ${lf}   RF ${rf}\nLB ${lb}   RB ${rb}  RPM`;
  elements.distance.textContent =
    state.distance_cm === null ? 'No sensor' : `${format(state.distance_cm)} cm`;
}

function describe(motion) {
  const parts = [];
  if (motion.forward_cm_s !== 0) {
    const way = motion.forward_cm_s > 0 ? 'forward' : 'backward';
    parts.push(`${way} at ${format(Math.abs(motion.forward_cm_s))} cm/s`);
  }
  if (motion.right_cm_s !== 0) {
    const way = motion.right_cm_s > 0 ? 'right' : 'left';
    parts.push(`${way} at ${format(Math.abs(motion.right_cm_s))} cm/s`);
  }
  let text = parts.length ? `Moving ${parts.join(' and ')}` : '';
  if (motion.left_turn_deg_s !== 0) {
    const way = motion.left_turn_deg_s > 0 ? 'left' : 'right';
    const turning = `turning ${way} at ${format(Math.abs(motion.left_turn_deg_s))}°/s`;
    text = text ? `${text}, ${turning}` : `T${turning.slice(1)}`;
  }
  return text || 'Stopped';
}

// Returns `value` to `digits` decimal places, without a "-0".
function format(value, digits = 1) {
  const text = value.toFixed(digits);
  return Number(text) === 0 ? (0).toFixed(digits) : text;
}

function noneYet() {
  const item = document.createElement('li');
  item.className = 'none';
  item.textContent = 'None so far.';
  return item;
}

function hasWebGL2() {
  try {
    return Boolean(document.createElement('canvas').getContext('webgl2'));
  } catch {
    return false;
  }
}

// PROTOTYPE: returns once the GPU has drawn what it was given, by
// reading a pixel back, for `?camera-stats`.
const gpuPixel = new Uint8Array(4);
function waitForGpu(renderer) {
  const gl = renderer.getContext();
  gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, gpuPixel);
}

// The 3D scene: the arena, the robot, its trail, and the cameras.
class View {
  constructor(container) {
    this._container = container;
    // Whether the distance sensor's beam is drawn.
    this.beamShown = true;
    // Whether the cards' ID labels are drawn.
    this._tagIdsShown = true;
    this._renderer = new THREE.WebGLRenderer({ antialias: true });
    this._renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this._renderer.shadowMap.enabled = true;
    // Not `PCFSoftShadowMap`, which this three.js no longer draws: it
    // swaps it for this when it first draws a shadow, and doesn't
    // rebuild materials drawn before then, whose shaders then read the
    // shadow wrongly and draw nothing.
    this._renderer.shadowMap.type = THREE.PCFShadowMap;
    container.append(this._renderer.domElement);

    this._scene = new THREE.Scene();
    this._scene.background = new THREE.Color(0xdde3ea);
    this._scene.add(new THREE.HemisphereLight(0xffffff, 0xb4bcc6, 1.8));
    this._sun = new THREE.DirectionalLight(0xffffff, 2.2);
    this._sun.castShadow = true;
    this._sun.shadow.mapSize.set(2048, 2048);
    this._sun.shadow.normalBias = 0.3;
    this._scene.add(this._sun, this._sun.target);

    const canvas = this._renderer.domElement;
    this._orbitCamera = new THREE.PerspectiveCamera(45, 1, 1, 5000);
    this._orbitControls = new OrbitControls(this._orbitCamera, canvas);
    this._orbitControls.enableDamping = true;
    // Never below the mat.
    this._orbitControls.maxPolarAngle = 0.48 * Math.PI;

    // Looks straight down, with the arena's +y up the screen.
    this._topCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 5000);
    this._topCamera.up.set(0, 0, -1);
    this._topControls = new OrbitControls(this._topCamera, canvas);
    this._topControls.enableRotate = false;
    this._topControls.screenSpacePanning = true;
    this._topControls.enabled = false;

    this._followCamera = new THREE.PerspectiveCamera(50, 1, 1, 5000);
    this._followLook = new THREE.Vector3();

    // PROTOTYPE: the robot's camera, as camera.py's `_View` places it;
    // its field of view is set from the `arena` event's camera. Near as
    // camera.py's `_NEAR_CM`.
    this._lensCamera = new THREE.PerspectiveCamera(50, 4 / 3, 1, 5000);
    this._lensCamera.rotation.order = 'YXZ';
    this._lensShape = null;
    // The shadow map is drawn once a frame, for the main view, and the
    // lens pass uses the last one.
    this._renderer.shadowMap.autoUpdate = false;
    // Whether the follow camera jumps to the robot, rather than
    // catching up.
    this._followJumps = true;

    this._mode = 'orbit';
    // The camera's mode before `setEditing`, while editing.
    this._modeBeforeEditing = null;
    // Called after each frame is drawn, while editing.
    this.onFrame = null;
    this.trail = new Trail(this._scene);
    this._arenaGroup = null;
    this._arenaJson = null;
    this._robot = null;
    this._lastFrameS = null;

    new ResizeObserver(() => this._resize()).observe(container);
  }

  // Builds the arena and the robot from an `arena` event's message.
  setArena(message) {
    if (this._robot) {
      this._scene.remove(this._robot.object);
      this._robot.dispose();
    }
    const arena = message.arena;
    this.showArena(arena);
    this._robot = new Robot(message.robot);
    this._robot.object.visible = false;
    this._scene.add(this._robot.object);
    const lens = message.robot.camera;
    this._lensShape = lens;
    this._lensCamera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(lens.height_px / 2 / lens.focal_px));
    this._lensCamera.aspect = lens.width_px / lens.height_px;
    this._lensCamera.updateProjectionMatrix();

    // A reconnection to the same arena keeps the cameras and the trail.
    const arenaJson = JSON.stringify(arena);
    if (arenaJson === this._arenaJson) return;
    this._arenaJson = arenaJson;
    this.trail.clear();

    const size = Math.max(arena.width_cm, arena.depth_cm);
    this._orbitCamera.position.set(0, 0.75 * size, 0.85 * size);
    this._orbitControls.target.set(0, 0, 0);
    this._orbitControls.maxDistance = 4 * size;
    this._orbitControls.update();
    this._topCamera.position.set(0, 2 * size, 0);
    this._topCamera.zoom = 1;
    this._topControls.target.set(0, 0, 0);
    this._topControls.update();

    this._resize();
  }

  // Draws `arena`, as the `arena` event's message has it, in place of
  // the one drawn, keeping the cameras where they are.
  showArena(arena) {
    const shown = this._arenaGroup;
    const resized = arena.width_cm !== this._arena?.width_cm
      || arena.depth_cm !== this._arena?.depth_cm;
    this._arena = arena;
    this._arenaGroup = buildArena(
      arena,
      this._renderer.capabilities.getMaxAnisotropy(),
      shown,
    );
    this._arenaGroup.userData.tagLabels.visible = this._tagIdsShown;
    // Before the shown arena's materials are disposed, so the new ones
    // take their shader programs: three.js deletes a program once no
    // material uses it, and compiling it again is slow on Windows, where
    // the browser translates it for Direct3D. Any camera serves; it's
    // used only to gather the lights.
    this._renderer.compile(this._arenaGroup, this._orbitCamera, this._scene);
    this._scene.add(this._arenaGroup);
    if (shown) {
      this._scene.remove(shown);
      disposeArena(shown, this._arenaGroup);
    }
    if (!resized) return;
    const size = Math.max(arena.width_cm, arena.depth_cm);
    this._sun.position.set(-0.4 * size, 1.2 * size, 0.6 * size);
    const shadow = this._sun.shadow.camera;
    shadow.left = shadow.bottom = -0.75 * size;
    shadow.right = shadow.top = 0.75 * size;
    shadow.far = 3 * size;
    shadow.updateProjectionMatrix();
    this._resize();
  }

  // Shows the arena from above, without the robot or shadows, while
  // `editing`; otherwise as before. Shadows from above lie beside each
  // box, as grey as its top, and blur thin walls into them.
  setEditing(editing) {
    if (editing) {
      this._modeBeforeEditing = this._mode;
      this.setCamera('top');
    } else {
      this.setCamera(this._modeBeforeEditing);
      this.onFrame = null;
    }
    this._editing = editing;
    this._sun.castShadow = !editing;
    if (this._robot) this._robot.object.visible = false;
  }

  get canvas() {
    return this._renderer.domElement;
  }

  // Returns the arena's x and y, in cm, at the page's point (`clientX`,
  // `clientY`), seen from above. Requires `setEditing(true)`.
  arenaPoint(clientX, clientY) {
    const rect = this.canvas.getBoundingClientRect();
    const point = new THREE.Vector3(
      ((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1,
      0,
    ).unproject(this._topCamera);
    return [point.x + this._arena.width_cm / 2, this._arena.depth_cm / 2 - point.z];
  }

  // Returns where the arena's point (`xCm`, `yCm`) is seen from above, in
  // CSS pixels from the canvas's top left. Requires `setEditing(true)`.
  screenPoint(xCm, yCm) {
    const rect = this.canvas.getBoundingClientRect();
    const point = new THREE.Vector3(sceneX(this._arena, xCm), 0, sceneZ(this._arena, yCm))
      .project(this._topCamera);
    return [((point.x + 1) / 2) * rect.width, ((1 - point.y) / 2) * rect.height];
  }

  // Returns how many CSS pixels a centimetre is seen from above.
  pxPerCm() {
    const camera = this._topCamera;
    return this.canvas.clientHeight / ((camera.top - camera.bottom) / camera.zoom);
  }

  // Draws the cards' ID labels or hides them, in this arena and the next.
  setTagIdsShown(shown) {
    this._tagIdsShown = shown;
    if (this._arenaGroup) this._arenaGroup.userData.tagLabels.visible = shown;
  }

  // `mode` is 'orbit', 'top' or 'follow'.
  setCamera(mode) {
    this._mode = mode;
    this._orbitControls.enabled = mode === 'orbit';
    this._topControls.enabled = mode === 'top';
    this._followJumps = true;
  }

  // Draws a frame at the page's time `nowS`, in seconds, with the robot
  // at `drawn` (from `drawnAt`, or `null` for no robot yet).
  render(drawn, nowS, lensContext = null, stats = null) {
    const frameS = this._lastFrameS === null ? 0 : nowS - this._lastFrameS;
    this._lastFrameS = nowS;
    if (this._robot && drawn && !this._editing) {
      const x = sceneX(this._arena, drawn.x_cm);
      const z = sceneZ(this._arena, drawn.y_cm);
      this._robot.object.visible = true;
      this._robot.setPose(x, z, THREE.MathUtils.degToRad(drawn.heading_deg));
      this._robot.setWheelAngles(drawn.wheel_deg);
      this._robot.setDistance(this.beamShown ? drawn.distance_cm : null);
      this.trail.setTip(x, z);
      if (lensContext) this._drawLens(lensContext, stats);
    }
    this._renderer.shadowMap.needsUpdate = true;

    let camera = this._orbitCamera;
    if (this._mode === 'orbit') {
      this._orbitControls.update();
    } else if (this._mode === 'top') {
      this._topControls.update();
      camera = this._topCamera;
    } else {
      this._follow(frameS);
      camera = this._followCamera;
    }
    const mainStart = stats ? performance.now() : 0;
    this._renderer.render(this._scene, camera);
    if (stats) {
      waitForGpu(this._renderer);
      stats.main.push(performance.now() - mainStart);
    }
    this.onFrame?.();
  }

  // PROTOTYPE: draws what the robot's camera sees into `context`, a 2D
  // canvas's, at its size: renders it into the corner of the view's
  // canvas, copies it out, and leaves the main pass to draw over it.
  // The robot, its trail and the cards' labels aren't in the picture.
  _drawLens(context, stats) {
    const start = stats ? performance.now() : 0;
    const renderer = this._renderer;
    const target = context.canvas;
    const ratio = renderer.getPixelRatio();
    const source = renderer.domElement;
    // As large as the panel shows it, but no larger than the robot's.
    const shownWidth = Math.round(target.clientWidth * window.devicePixelRatio);
    const width = Math.min(this._lensShape.width_px, shownWidth, source.width);
    const height = Math.min(
      Math.round((width * this._lensShape.height_px) / this._lensShape.width_px),
      source.height,
    );
    if (width <= 0 || height <= 0) return;
    if (target.width !== width || target.height !== height) {
      target.width = width;
      target.height = height;
    }

    const robot = this._robot.object;
    const heading = robot.rotation.y;
    const ahead = this._lensShape.ahead_cm;
    const lens = this._lensCamera;
    lens.position.set(
      robot.position.x - Math.sin(heading) * ahead,
      this._lensShape.height_cm,
      robot.position.z - Math.cos(heading) * ahead,
    );
    lens.rotation.set(-THREE.MathUtils.degToRad(this._lensShape.tilt_down_deg), heading, 0);

    const labels = this._arenaGroup.userData.tagLabels;
    const hidden = [robot, this.trail.mesh, labels].map((object) => [object, object.visible]);
    for (const [object] of hidden) object.visible = false;
    renderer.setViewport(0, 0, width / ratio, height / ratio);
    renderer.setScissor(0, 0, width / ratio, height / ratio);
    renderer.setScissorTest(true);
    renderer.render(this._scene, lens);
    renderer.setScissorTest(false);
    const size = renderer.getSize(new THREE.Vector2());
    renderer.setViewport(0, 0, size.x, size.y);
    for (const [object, visible] of hidden) object.visible = visible;
    // The viewport's origin is the canvas's bottom left.
    context.drawImage(source, 0, source.height - height, width, height, 0, 0, width, height);
    if (stats) {
      waitForGpu(renderer);
      stats.lens.push(performance.now() - start);
    }
  }

  _follow(frameS) {
    if (!this._robot) return;
    const robot = this._robot.object;
    const heading = robot.rotation.y;
    const forwardX = -Math.sin(heading);
    const forwardZ = -Math.cos(heading);
    const position = robot.position;
    const eye = new THREE.Vector3(
      position.x - forwardX * FOLLOW_BEHIND_CM,
      FOLLOW_ABOVE_CM,
      position.z - forwardZ * FOLLOW_BEHIND_CM,
    );
    const look = new THREE.Vector3(
      position.x + forwardX * FOLLOW_AHEAD_CM,
      0,
      position.z + forwardZ * FOLLOW_AHEAD_CM,
    );
    const catchUp = this._followJumps ? 1 : 1 - Math.exp(-FOLLOW_RATE * frameS);
    this._followJumps = false;
    this._followCamera.position.lerp(eye, catchUp);
    this._followLook.lerp(look, catchUp);
    this._followCamera.lookAt(this._followLook);
  }

  _resize() {
    const width = this._container.clientWidth;
    const height = this._container.clientHeight;
    if (width === 0 || height === 0) return;
    this._renderer.setSize(width, height);
    const aspect = width / height;
    for (const camera of [this._orbitCamera, this._followCamera]) {
      camera.aspect = aspect;
      camera.updateProjectionMatrix();
    }
    if (this._arena) {
      // The arena and its walls, with a margin, as large as fits.
      const halfWidth = 0.55 * this._arena.width_cm + 2;
      const halfDepth = 0.55 * this._arena.depth_cm + 2;
      const halfHeight = Math.max(halfDepth, halfWidth / aspect);
      this._topCamera.left = -halfHeight * aspect;
      this._topCamera.right = halfHeight * aspect;
      this._topCamera.top = halfHeight;
      this._topCamera.bottom = -halfHeight;
      this._topCamera.updateProjectionMatrix();
    }
  }
}

// The path the robot has driven: a flat ribbon on the mat, a segment
// for each `TRAIL_STEP_CM` driven, then one on to the robot.
class Trail {
  constructor(scene) {
    // Two triangles, of three points of x, y, z, per segment.
    this._floats = 18;
    this._positions = new Float32Array(TRAIL_SEGMENTS * this._floats);
    this._attribute = new THREE.BufferAttribute(this._positions, 3);
    this._attribute.setUsage(THREE.DynamicDrawUsage);
    this._geometry = new THREE.BufferGeometry();
    this._geometry.setAttribute('position', this._attribute);
    const mesh = new THREE.Mesh(
      this._geometry,
      new THREE.MeshBasicMaterial({
        color: 0x14b8a6,
        side: THREE.DoubleSide,
        polygonOffset: true,
        polygonOffsetFactor: -1,
        polygonOffsetUnits: -1,
      }),
    );
    // Its bounds change every frame.
    mesh.frustumCulled = false;
    scene.add(mesh);
    this._mesh = mesh;
    this.mesh = mesh;
    this.clear();
  }

  // Draws the trail or hides it; hidden, it still grows.
  setShown(shown) {
    this._mesh.visible = shown;
  }

  clear() {
    this._segments = 0;
    this._last = null;
    this._geometry.setDrawRange(0, 0);
  }

  // Adds a point the robot has passed, in scene coordinates.
  add(x, z) {
    if (this._last === null) {
      this._last = [x, z];
      return;
    }
    if (Math.hypot(x - this._last[0], z - this._last[1]) < TRAIL_STEP_CM) return;
    // Keeps a segment free for the one on to the robot.
    if (this._segments === TRAIL_SEGMENTS - 1) {
      const dropped = Math.floor(this._segments / 2);
      this._positions.copyWithin(0, dropped * this._floats, this._segments * this._floats);
      this._segments -= dropped;
      this._attribute.addUpdateRange(0, this._segments * this._floats);
    }
    this._write(this._segments, this._last, [x, z]);
    this._segments += 1;
    this._last = [x, z];
  }

  // Draws the trail on to the robot at `x`, `z`.
  setTip(x, z) {
    let segments = this._segments;
    if (this._last !== null && (x !== this._last[0] || z !== this._last[1])) {
      this._write(segments, this._last, [x, z]);
      segments += 1;
    }
    this._geometry.setDrawRange(0, segments * 6);
    this._attribute.needsUpdate = true;
  }

  _write(segment, [x0, z0], [x1, z1]) {
    const length = Math.hypot(x1 - x0, z1 - z0);
    // Half the width, across the segment.
    const acrossX = (-(z1 - z0) / length) * (TRAIL_WIDTH_CM / 2);
    const acrossZ = ((x1 - x0) / length) * (TRAIL_WIDTH_CM / 2);
    const y = TRAIL_HEIGHT_CM;
    const start = segment * this._floats;
    this._positions.set([
      x0 + acrossX, y, z0 + acrossZ,
      x0 - acrossX, y, z0 - acrossZ,
      x1 + acrossX, y, z1 + acrossZ,
      x1 + acrossX, y, z1 + acrossZ,
      x0 - acrossX, y, z0 - acrossZ,
      x1 - acrossX, y, z1 - acrossZ,
    ], start);
    this._attribute.addUpdateRange(start, this._floats);
  }
}

start();
