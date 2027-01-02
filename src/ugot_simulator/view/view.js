// The view's page: connects to the view server's `/state` stream
// (view_server.py's module docstring has its events), draws the robot
// in the arena smoothly between states, and keeps the panel up to date.
// Its editing mode is editor.js's, its garage garage.js's, and its
// driving from the keyboard drive.js's.

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import {
  buildArena, disposeArena, placeThings, sameArenaStructure, sceneX, sceneZ, standProp,
} from './arena.js';
import { Driving, dropMouseFocus } from './drive.js';
import { Editor } from './editor.js';
import { ARM_MODEL, Robot } from './robot.js';
import { ScreenAndLights } from './screen.js';
import { Sound, SoundMarks, soundLabel } from './sound.js';
import { Trail } from './trails.js';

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

// How far a camera moves, in cm, or turns, in radians, before the view is
// drawn again: well under a pixel. The follow camera and the orbit
// controls' damping come ever nearer to where they stop.
const CAMERA_STILL_CM = 0.001;
const CAMERA_STILL_RAD = 0.00001;

// Which way the orbit camera sees the arena from at first, from its
// middle; and the share of the 3D view the arena may take up.
const ORBIT_FROM = new THREE.Vector3(0, 0.75, 0.85).normalize();
const ORBIT_SHARE = 0.95;

// Where the follow camera sits, in cm from the robot, and how fast it
// catches up, per second.
const FOLLOW_BEHIND_CM = 45;
const FOLLOW_ABOVE_CM = 75;
const FOLLOW_AHEAD_CM = 20;
const FOLLOW_RATE = 4;

// What the Model list calls each of the `arena` event's `models`, as
// `FakeRobot._warn_once` does; any other goes by its own name.
const MODEL_NAMES = { mecanum: 'Mecanum', engineer: 'Engineer' };

const elements = Object.fromEntries(
  ['connection', 'doing', 'move-left', 'blocked', 'time', 'position', 'heading',
    'wheels', 'distance', 'skipped-note', 'warnings', 'trail', 'clear-trail', 'beam',
    'card-labels', 'camera-section', 'camera-picture', 'no-webgl', 'scene', 'watching',
    'edit-arena', 'edit-arena-note', 'arena-files', 'arena-file', 'read-arena',
    'delete-arena', 'delete-arena-check', 'delete-arena-question', 'delete-arena-yes',
    'delete-arena-no', 'arena-status', 'arena-file-buttons', 'keep-position', 'open-garage', 'toggle-panel', 'panel',
    'name-tag', 'robot-model', 'screen', 'sound', 'sound-name', 'sound-left',
    'start-again', 'star-score', 'show-warnings', 'warnings-heading']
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
// Whether the page has been without its stream since the last of
// `states`, as `disconnect` leaves it.
let missedStates = false;
// The 3D scene, or `null` in a browser without WebGL2.
let view = null;
// The last `arena` event's message, its robot's model the last `model`
// event's.
let arenaMessage = null;
// The arena's editor, or `null` in a browser without WebGL2.
let editor = null;
// The garage, or `null` until garage.js has loaded, where it fails to,
// and in a browser without WebGL2.
let garage = null;
const screenAndLights = new ScreenAndLights(elements.screen);
const sound = new Sound();
// Whether this page may touch the screen, as the `arena` event says.
let touchAllowed = false;

// The keyboard's driving, once `start` has run.
let driving = null;

// Requires `View` to be defined, which a class isn't until its
// declaration runs.
function start() {
  if (hasWebGL2()) {
    view = new View(elements.scene);
    editor = new Editor(view, leaveEditing);
    loadGarage();
  } else {
    elements['no-webgl'].hidden = false;
  }
  requestAnimationFrame(frame);
  for (const button of cameraButtons) {
    button.disabled = !view;
    button.addEventListener('click', () => {
      for (const other of cameraButtons) {
        other.setAttribute('aria-pressed', String(other === button));
      }
      view.setCamera(button.dataset.camera);
    });
  }
  for (const id of ['trail', 'clear-trail', 'beam', 'card-labels', 'name-tag']) {
    elements[id].disabled = !view;
  }
  elements.trail.addEventListener('change', () => view.trail.setShown(elements.trail.checked));
  elements['clear-trail'].addEventListener('click', () => view.trail.clear());
  elements.beam.addEventListener('change', () => {
    view.setBeamShown(elements.beam.checked);
  });
  elements['card-labels'].addEventListener('change', () => {
    view.setCardLabelsShown(elements['card-labels'].checked);
  });
  elements['name-tag'].addEventListener('change', () => {
    view.setNameTagShown(elements['name-tag'].checked);
  });
  // The 3D view draws the picture (ADR-0022), so there's none without it.
  elements['camera-section'].hidden = !view;
  elements['edit-arena'].addEventListener('click', startEditing);
  elements['open-garage'].addEventListener('click', startGarage);
  elements['start-again'].addEventListener('click', startAgain);
  dropMouseFocus(elements['start-again']);
  elements['show-warnings'].addEventListener('click', () => {
    setPanelShown(true);
    elements['warnings-heading'].scrollIntoView();
  });
  dropMouseFocus(elements['show-warnings']);
  elements['toggle-panel'].addEventListener('click', () => {
    setPanelShown(elements.panel.classList.contains('closed'));
  });
  // Without the 3D view, the panel is all the page shows.
  elements['toggle-panel'].hidden = !view;
  elements['keep-position'].addEventListener('change', changeKeepPosition);
  elements['robot-model'].addEventListener('change', changeModel);
  elements.screen.addEventListener('click', touchScreen);
  driving = new Driving(showsArena);
  listenToArenaFiles();
  connectInTurn();
}

function startEditing() {
  elements.watching.hidden = true;
  // The editor's tools are in the panel.
  setPanelShown(true);
  view.trail.setShown(false);
  driving.leave();
  editor.start(arenaMessage);
  showViewButtons();
}

// Shows the simulation again, once the editor has stopped.
function leaveEditing() {
  elements.watching.hidden = false;
  showViewButtons();
  view.trail.setShown(elements.trail.checked);
  view.setCardLabelsShown(elements['card-labels'].checked);
  view.setArena(arenaMessage);
}

// Loads the garage and robots' looks, apart from the rest of the page:
// where they fail to load, the view draws the robot without a look and
// has no garage.
async function loadGarage() {
  try {
    const { Garage } = await import('./garage.js');
    garage = new Garage(view, leaveGarage);
  } catch (error) {
    console.warn('The garage could not be loaded: the robot is drawn without a look.', error);
    return;
  }
  view.makeRobot = (shape) => garage.robotFor(shape);
  view.trailName = garage.look.trail;
  view.dressRobot();
  showLookChoices();
}

function startGarage() {
  if (!arenaMessage) return;
  elements.watching.hidden = true;
  // The garage's pictures and Done are in the panel.
  setPanelShown(true);
  driving.leave();
  garage.start(arenaMessage.robot);
  showViewButtons();
}

// Shows the simulation again, with the robot in its look, once the
// garage has closed.
function leaveGarage() {
  elements.watching.hidden = false;
  view.trailName = garage.look.trail;
  view.dressRobot();
  showLookChoices();
}

// Offers View's Name tag while the robot's look has a name, and the
// garage's button.
function showLookChoices() {
  elements['name-tag'].parentElement.hidden = !garage.hasName();
  showViewButtons();
}

// Whether the 3D view shows the arena as it is, rather than its editor
// or the garage.
function showsArena() {
  return Boolean(view) && !editor.editing && !garage?.open;
}

// Shows the buttons over the 3D view that can be used now: none while
// editing, the garage's neither while it's open nor before it has
// loaded, and those that change the simulation only over the arena, on
// a computer that may.
function showViewButtons() {
  const editing = Boolean(editor?.editing);
  // invariant: edits-from-this-computer
  elements['start-again'].hidden = !showsArena() || !arenaMessage?.editing.allowed;
  elements['open-garage'].hidden = !garage || garage.open || editing;
  showStarScore();
  showWarningCount();
  elements['toggle-panel'].hidden = !view || editing;
  driving.show();
}

// Shows how many of the arena's stars the robot has collected, and in what
// time once it has them all, as the newest state has it: not while the
// editor or the garage is in the arena's place.
function showStarScore() {
  const score = elements['star-score'];
  const state = states.at(-1);
  const count = arena?.stars.length ?? 0;
  score.hidden = count === 0 || !state || Boolean(editor?.editing) || Boolean(garage?.open);
  if (score.hidden) return;
  const doneS = state.stars_done_s;
  const text = `${state.collected_stars.length} of ${count}`
    + (doneS === null ? '' : ` in ${format(doneS)} s`);
  const shown = score.lastElementChild;
  if (shown.textContent !== text) shown.textContent = text;
  score.classList.toggle('done', doneS !== null);
}

// Shows how many warnings the panel lists, over the arena, as they can be
// out of sight there.
function showWarningCount() {
  const count = elements.warnings.querySelectorAll('li:not(.none)').length;
  const button = elements['show-warnings'];
  button.hidden = count === 0 || !showsArena();
  button.lastElementChild.textContent = count === 1 ? '1 warning' : `${count} warnings`;
}

// Slides the panel in or out; the 3D view takes its place.
function setPanelShown(shown) {
  elements.panel.classList.toggle('closed', !shown);
  const button = elements['toggle-panel'];
  const label = shown ? 'Hide the panel' : 'Show the panel';
  button.title = label;
  button.setAttribute('aria-label', label);
  button.setAttribute('aria-expanded', String(shown));
}

// The arena folder's listing, from the view server's `/arenas`, or
// `null` before it arrives or where it's refused.
let arenaFiles = null;

// What the student has chosen in the list, as its option's value, while the
// simulator is being asked to use it; otherwise `null`.
let arenaAsked = null;

// How many times `refreshArenaFiles` has asked for the listing.
let listingsAsked = 0;

function listenToArenaFiles() {
  const select = elements['arena-file'];
  // The files may have changed on disk since the list was filled.
  select.addEventListener('focus', refreshArenaFiles);
  window.addEventListener('focus', refreshArenaFiles);
  select.addEventListener('change', useArena);
  elements['read-arena'].addEventListener('click', async () => {
    await changeArenaFile('use', `Read ${select.value} again.`);
    await refreshArenaFiles();
  });
  elements['delete-arena'].addEventListener('click', () => {
    elements['delete-arena-question'].textContent =
      `Delete ${select.value} from ${arenaFiles.folder}? This can't be undone.`;
    elements['delete-arena-check'].hidden = false;
    // Below the buttons, which can be the last thing scrolled into view.
    elements['delete-arena-check'].scrollIntoView({ block: 'nearest' });
  });
  elements['delete-arena-yes'].addEventListener('click', async () => {
    await changeArenaFile('delete', `Deleted ${select.value}.`);
    await refreshArenaFiles();
  });
  elements['delete-arena-no'].addEventListener('click', () => {
    elements['delete-arena-check'].hidden = true;
  });
}

// Lists the arena files, choosing the one in use, or the one being asked
// for (`arenaAsked`); hides the list where the server refuses it, on
// another computer. A listing that comes after a later one was asked for
// is dropped, as it can name an arena no longer in use.
async function refreshArenaFiles() {
  listingsAsked += 1;
  const asked = listingsAsked;
  let listing;
  try {
    const response = await fetch('arenas');
    if (!response.ok) throw new Error(response.statusText);
    listing = await response.json();
  } catch {
    listing = null;
  }
  if (asked !== listingsAsked) return;
  arenaFiles = listing;
  elements['arena-file'].hidden = !arenaFiles;
  elements['arena-files'].hidden = !arenaFiles;
  if (!arenaFiles) return;
  const select = elements['arena-file'];
  const shown = select.value;
  select.title = `Arena files are saved in ${arenaFiles.folder}`;
  select.replaceChildren(
    new Option('Default', ''),
    ...arenaFiles.files.map((file) => new Option(file, file)),
  );
  select.value = arenaAsked ?? arenaFiles.current ?? '';
  // Its question names the file.
  if (select.value !== shown) elements['delete-arena-check'].hidden = true;
  showArenaFileButtons();
}

// Shows what can be done with the arena file chosen: nothing with the
// default arena.
function showArenaFileButtons() {
  elements['arena-file-buttons'].hidden = elements['arena-file'].value === '';
}

// Has the simulator use the arena just chosen in the list. If it can't, as
// when the file has a mistake, the list goes back to the one in use.
async function useArena() {
  const chosen = elements['arena-file'].value;
  arenaAsked = chosen;
  showArenaFileButtons();
  await changeArenaFile('use', '');
  // Unless another has been chosen since.
  if (arenaAsked === chosen) arenaAsked = null;
  await refreshArenaFiles();
}

// Has the simulator use, or delete, the chosen arena file, then says
// `done`, or why it couldn't: `action` is 'use' or 'delete'.
async function changeArenaFile(action, done) {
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
    status.textContent = response.ok ? done : answer.error;
    status.classList.toggle('failed', !response.ok);
  } catch {
    status.textContent = 'Can\'t reach the simulator. Is it running?';
    status.classList.add('failed');
  }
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

// Has the simulator build the robot as the model the Model list now
// says, where it is (ADR-0048). Every page's list follows the `model`
// event; this one's goes back if the change fails.
async function changeModel() {
  const list = elements['robot-model'];
  try {
    const response = await fetch('model', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ model: list.value }),
    });
    if (response.ok) return;
  } catch {
    // Put back below.
  }
  if (arenaMessage) list.value = arenaMessage.robot.model;
}

// Lists the `arena` event's `models` in the Model list, choosing the
// robot's.
function showModels(message) {
  const list = elements['robot-model'];
  const listed = [...list.options].map((option) => option.value);
  if (listed.join() !== message.models.join()) {
    list.replaceChildren(...message.models.map((model) => new Option(MODEL_NAMES[model] ?? model, model)));
  }
  list.value = message.robot.model;
  // invariant: edits-from-this-computer
  list.disabled = !message.editing.allowed;
}

// Has the simulator touch the screen, as a finger on the robot's does:
// its menu comes back. Every page sees it in the `controller` event.
function touchScreen() {
  if (!touchAllowed) return;
  fetch('touch-screen', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: '{}',
  }).catch(() => {});
}

// Has the simulator start the simulation again. Every page sees it in
// the `state` event's `start_id`.
function startAgain() {
  fetch('start-again', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: '{}',
  }).catch(() => {
    // The panel says when the simulator can't be reached.
  });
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

// Whether the page was opened at this computer's loopback address. The
// simulator can turn another computer's connections away
// (`ViewServer.verify_request`), and the page can't tell when it has.
const atLoopback = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);

// How many of this browser's tabs of the view keep their streams: the
// last ones shown, besides any in front. A browser opens at most 6
// connections to one server, for all its tabs together, and a request
// waiting for one says nothing. So this leaves some for the buttons, and
// for a tab being opened.
const STREAMS_KEPT = 3;

// The page's stream, or `null` while it has none.
let source = null;

// Connects, and from then on disconnects while the page is hidden and
// `STREAMS_KEPT` other tabs have been shown since it was: what a
// student leaves open by following the terminal's link each time the
// simulator starts. A page disconnected whenever it's hidden would lose
// the trail of a program run from a notebook in another tab.
function connectInTurn() {
  let tabs;
  try {
    tabs = new BroadcastChannel('ugot-simulator.view-shown');
  } catch {
    // The browser keeps its tabs apart, as some do with cookies off.
    connect();
    return;
  }
  const id = Math.random();
  // The tabs shown since this one last was, by their `id`s. Tabs shown,
  // rather than opened: going round old tabs keeps none of them connected
  // past the limit.
  const shownSince = new Set();
  const onShown = () => {
    shownSince.clear();
    tabs.postMessage(id);
    if (!source) connect();
  };
  const giveWay = () => {
    if (source && document.hidden && shownSince.size >= STREAMS_KEPT) disconnect();
  };
  tabs.addEventListener('message', (event) => {
    shownSince.add(event.data);
    giveWay();
  });
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) giveWay();
    else onShown();
  });
  // Also when it's opened hidden, to be shown later.
  onShown();
}

function disconnect() {
  source.close();
  source = null;
  missedStates = true;
  elements.connection.textContent = 'Connecting to the simulator…';
  elements.connection.classList.remove('connected');
}

function connect() {
  source = new EventSource('state');
  source.addEventListener('open', () => {
    elements.connection.textContent = 'Connected to the simulator.';
    elements.connection.classList.add('connected');
    // Each stream starts with every warning kept (view_server.py's
    // `_stream`).
    clearWarnings();
  });
  source.addEventListener('error', () => {
    elements.connection.textContent = atLoopback
      ? 'Not connected. Is the simulator running? Trying again…'
      : 'Not connected. Is the simulator running, or are many computers ' +
        'watching it? Trying again…';
    elements.connection.classList.remove('connected');
  });
  source.addEventListener('arena', (event) => onArena(JSON.parse(event.data)));
  source.addEventListener('model', (event) => onModel(JSON.parse(event.data)));
  source.addEventListener('keep-position', (event) => {
    elements['keep-position'].checked = JSON.parse(event.data).keep;
  });
  source.addEventListener('drive-mode', (event) => driving.set(JSON.parse(event.data).on));
  source.addEventListener('controller', (event) => {
    screenAndLights.set(JSON.parse(event.data), performance.now() / 1000);
  });
  source.addEventListener('audio', (event) => {
    sound.set(JSON.parse(event.data), performance.now() / 1000);
  });
  source.addEventListener('warning', (event) => onWarning(JSON.parse(event.data)));
  source.addEventListener('program', onProgram);
  source.addEventListener('state', (event) => onState(JSON.parse(event.data)));
}

function onArena(message) {
  arena = message.arena;
  arenaMessage = message;
  showEditable(message);
  showModels(message);
  // invariant: edits-from-this-computer
  elements['keep-position'].disabled = !message.editing.allowed;
  touchAllowed = message.editing.allowed;
  driving.setAllowed(message.editing.allowed);
  driving.setArm(message.robot.model === ARM_MODEL);
  showViewButtons();
  elements.screen.classList.toggle('touchable', touchAllowed);
  elements.screen.title = touchAllowed ? 'Click to reset the screen' : '';
  // While editing, drawn when the editor stops.
  if (!editor?.editing) view?.setArena(message);
  // The stream sends one each time it connects, as when the simulator
  // is back.
  editor?.checkAgainIfFailed();
  refreshArenaFiles();
}

// The stream sends an `arena` event before any `model` event.
function onModel({ model }) {
  // Also after a change undone before the stream sent it, which leaves
  // this page's list on the model it chose.
  elements['robot-model'].value = model;
  const robot = { ...arenaMessage.robot, model };
  arenaMessage = { ...arenaMessage, robot };
  driving.setArm(model === ARM_MODEL);
  // Another page may change the model while this one's garage is open.
  if (garage?.open) garage.changeShape(robot);
  // While editing, drawn when the editor stops.
  if (!editor?.editing) view?.setRobot(robot);
}

function onProgram() {
  // The server sends every warning it still keeps again after this.
  clearWarnings();
}

function clearWarnings() {
  elements.warnings.replaceChildren(noneYet());
  elements['skipped-note'].hidden = true;
  showWarningCount();
}

function onWarning({ message, from_program: fromProgram }) {
  elements.warnings.querySelector('.none')?.remove();
  const item = document.createElement('li');
  item.textContent = message;
  elements.warnings.append(item);
  // The note explains the warnings programs draw.
  if (fromProgram) elements['skipped-note'].hidden = false;
  showWarningCount();
}

function onState(state) {
  const last = states[states.length - 1];
  if (last && (missedStates || state.start_id !== last.start_id)) {
    // The simulation started again, or the simulator did
    // (simulation.py's `Snapshot.start_id`), whatever its time reads; or
    // the trail would go straight to here, whatever way the robot took.
    states = [];
    arrivalOffsetS = null;
    view?.trail.clear();
  }
  missedStates = false;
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
  if (states.length === 1) reached();
  while (states.length > MAX_STATES) {
    states.shift();
    reached();
  }
  showInPanel(state);
}

// Names `playing`, as `Sound.at` returns it, in the panel, with a bar
// for the share of it left; speech not yet heard, dimmed.
function showSound(playing) {
  const name = playing ? soundLabel(playing) : 'Silent';
  if (elements['sound-name'].textContent !== name) {
    elements['sound-name'].textContent = name;
    elements['sound-name'].title = playing ? name : '';
  }
  elements.sound.classList.toggle('silent', !playing);
  elements.sound.classList.toggle('quiet', !playing?.heard);
  elements['sound-left'].style.width = `${100 * (playing?.left ?? 0)}%`;
}

function frame(nowMs) {
  requestAnimationFrame(frame);
  const nowS = nowMs / 1000;
  const playing = sound.at(nowS);
  if (!elements.panel.classList.contains('closed')) {
    screenAndLights.draw(nowS);
    showSound(playing);
  }
  if (!view) return;
  view.setLights(screenAndLights.lightColours(nowS));
  view.setScreenColour(screenAndLights.background());
  view.setSound(playing);
  if (garage?.open) {
    try {
      garage.render(nowS);
      return;
    } catch (error) {
      console.warn('The garage could not be drawn, so it has closed.', error);
      garage.stop();
    }
  }
  const picture = elements['camera-picture'];
  // Closed, the panel is out of sight with its section open.
  const seen = elements['camera-section'].open && !elements.panel.classList.contains('closed');
  view.render(drawnAt(nowS), nowS, seen ? picture : null);
  if (editor?.editing) editor.drawOverlay();
}

// Returns the robot `DRAW_DELAY_S` behind the simulation's time at
// `nowS`, as `arrivalOffsetS` estimates it, between the two states
// either side; or `null` before the first state.
function drawnAt(nowS) {
  if (arrivalOffsetS === null || states.length === 0) return null;
  const timeS = nowS - arrivalOffsetS - DRAW_DELAY_S;
  while (states.length > 1 && states[1].time_s <= timeS) {
    states.shift();
    reached();
  }
  const [before, after] = states;
  if (!after || timeS <= before.time_s) {
    return {
      time_s: before.time_s,
      ...before.pose,
      wheel_deg: before.wheel_deg,
      arm_deg: before.arm_deg,
      clamp_cm: before.clamp_cm,
      held_prop: before.held_prop,
      moved_props: before.moved_props,
      collected_stars: before.collected_stars,
      distance_cm: before.distance_cm,
      beam_half_deg: before.beam_half_deg,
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
    arm_deg: before.arm_deg.map((deg, i) => between(deg, after.arm_deg[i])),
    clamp_cm: between(before.clamp_cm, after.clamp_cm),
    held_prop: before.held_prop,
    moved_props: before.moved_props,
    collected_stars: before.collected_stars,
    distance_cm: before.distance_cm === null || after.distance_cm === null
      ? before.distance_cm
      : between(before.distance_cm, after.distance_cm),
    beam_half_deg: before.beam_half_deg,
  };
}

// Records that the drawn robot has reached the first of `states`.
function reached() {
  if (view && arena) view.trail.add(scenePose(arena, states[0].pose));
}

// Returns `pose`, with arena.py's `Pose`'s fields, in the scene, as
// trails.js has poses.
function scenePose(shown, pose) {
  return {
    x: sceneX(shown, pose.x_cm),
    z: sceneZ(shown, pose.y_cm),
    heading: THREE.MathUtils.degToRad(pose.heading_deg),
  };
}

function showInPanel(state) {
  showStarScore();
  const { motion, pose } = state;
  elements.doing.textContent = describe(motion);
  const moving = elements.doing.textContent !== 'Stopped';
  if (driving.on) {
    elements['move-left'].textContent = 'Driven from the keyboard.';
  } else if (state.move_left_s !== null) {
    elements['move-left'].textContent =
      `This move ends in ${format(Math.max(state.move_left_s, 0))} s.`;
  } else {
    elements['move-left'].textContent = moving ? 'Keeps going until the next command.' : '';
  }
  elements.blocked.hidden = !state.blocked && state.arm_against === null;
  elements.blocked.textContent = state.arm_against === null
    ? 'Pushing against a wall, a box, a ball or a cube'
    : `The arm is against a ${state.arm_against}`;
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

function sameNumbers(a, b) {
  if (a === b) return true;
  if (!a || !b || a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return false;
  return true;
}

function sameMovedProps(a, b) {
  if (a === b) return true;
  if (!a || !b || a.length !== b.length) return false;
  for (let i = 0; i < a.length; i++) {
    if (a[i][0] !== b[i][0] || a[i][1] !== b[i][1] || a[i][2] !== b[i][2]) return false;
  }
  return true;
}

function sameLights(a, b) {
  if (a === b) return true;
  if (!a || !b) return false;
  return a.front === b.front && a.back === b.back
    && a.left === b.left && a.right === b.right;
}

function samePictureSize(a, b) {
  return a === b || (Boolean(a) && Boolean(b) && a.width === b.width && a.dpr === b.dpr);
}

// Whether `a` and `b`, as `drawnAt` returns them, place the robot's
// camera and the arena's visible props identically.
function sameCameraSubject(a, b) {
  if (a === b) return true;
  if (!a || !b) return false;
  return a.x_cm === b.x_cm
    && a.y_cm === b.y_cm
    && a.heading_deg === b.heading_deg
    && a.held_prop === b.held_prop
    && sameMovedProps(a.moved_props, b.moved_props);
}

// Whether `a` and `b`, as `drawnAt` returns them, cast identical shadows.
function sameShadowState(a, b) {
  return sameCameraSubject(a, b)
    && (!a || (
      sameNumbers(a.wheel_deg, b.wheel_deg)
      && sameNumbers(a.arm_deg, b.arm_deg)
      && a.clamp_cm === b.clamp_cm
    ));
}

// Whether `a` and `b`, as `drawnAt` returns them, show identically in
// the main view (ignoring `time_s`, which advances while still).
function sameDrawn(a, b) {
  return sameShadowState(a, b)
    && (!a || (
      a.distance_cm === b.distance_cm
      && a.beam_half_deg === b.beam_half_deg
      && sameNumbers(a.collected_stars, b.collected_stars)
    ));
}

// The 3D scene: the arena, the robot, its trail, and the cameras. It's
// drawn only when what it shows has changed, not on each of the page's
// frames, which would keep a laptop's graphics card busy with a robot
// standing still. So whatever changes it, other than through `render`'s
// arguments, a camera or `Trail.changed`, calls `markChanged`.
class View {
  constructor(container) {
    this._container = container;
    // Whether `render` has something to draw: the main view, the shadow
    // map, and the robot's camera picture are tracked separately so
    // camera-only or overlay changes skip shadow and readback passes.
    this._changed = true;
    this._shadowDirty = true;
    this._shadowVersion = 0;
    this._cameraPictureDirty = true;
    this._cameraShadowVersion = -1;
    // What `_isChanged` compares: `render`'s arguments and camera when
    // last drawn, and the canvas size `_drawRobotCamera` last drew at.
    this._drawn = null;
    this._drawnPose = false;
    this._drawnPicture = null;
    this._cameraPictureSize = null;
    this._drawnCamera = null;
    // Whether the next frame is drawn, changed or not: see `render`.
    this._drawAgain = false;
    // Whether the distance sensor's beam is drawn.
    this._beamShown = true;
    // What `setLights` and `setScreenColour` were last given, and whether
    // `setSound`'s marks were last shown.
    this._lights = null;
    this._screenColour = null;
    this._sounding = false;
    // Whether the cards' ID labels are drawn.
    this._cardLabelsShown = true;
    // Whether the robot's name tag is drawn, if its look has one.
    this._nameTagShown = true;
    // The rings and bubble, moved to each robot `dressRobot` builds.
    this._soundMarks = new SoundMarks();
    this._renderer = new THREE.WebGLRenderer({ antialias: true });
    this._renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this._renderer.shadowMap.enabled = true;
    // Not `PCFSoftShadowMap`, which this three.js doesn't draw: it
    // swaps it for this when it first draws a shadow, and doesn't
    // rebuild materials drawn before then, whose shaders then read the
    // shadow wrongly and draw nothing.
    this._renderer.shadowMap.type = THREE.PCFShadowMap;
    container.append(this._renderer.domElement);
    // The browser can take the canvas's graphics away, as when a laptop
    // sleeps, and gives them back blank.
    this._renderer.domElement.addEventListener('webglcontextrestored', () => this.markChanged());
    // Those `keepPrograms` has kept.
    this._keptPrograms = new Set();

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
    // Whether the student has moved the orbit camera since the arena
    // came, which `_frameOrbit` then leaves alone.
    this._orbitMoved = false;
    this._orbitControls.addEventListener('start', () => {
      this._orbitMoved = true;
    });

    // Looks straight down, with the arena's +y up the screen.
    this._topCamera = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 5000);
    this._topCamera.up.set(0, 0, -1);
    this._topControls = new OrbitControls(this._topCamera, canvas);
    this._topControls.enableRotate = false;
    this._topControls.screenSpacePanning = true;
    this._topControls.enabled = false;

    this._followCamera = new THREE.PerspectiveCamera(50, 1, 1, 5000);
    this._followLook = new THREE.Vector3();

    // The robot's camera, placed as camera.py's `_View` places it, from
    // the `arena` event's `robot.camera`; its near plane is camera.py's
    // `_NEAR_CM`.
    this._robotCamera = new THREE.PerspectiveCamera(50, 4 / 3, 1, 5000);
    this._robotCamera.rotation.order = 'YXZ';
    this._robotCameraShape = null;
    // Shadows are drawn only when `render` asks.
    this._renderer.shadowMap.autoUpdate = false;
    // Whether the follow camera jumps to the robot, rather than
    // catching up.
    this._followJumps = true;

    // Returns the robot for the `arena` event's `robot`. May throw: see
    // `_newRobot`.
    this.makeRobot = (shape) => new Robot(shape);
    this._robotShape = null;
    // The trail `dressRobot` gives the robot: one of trails.js's
    // `TRAILS`.
    this.trailName = 'classic';

    this._mode = 'orbit';
    // The camera's mode before `setEditing`, while editing.
    this._modeBeforeEditing = null;
    // `setEditing`'s `roomPx`.
    this._topRoomPx = 0;
    // Called after each frame is drawn, while editing.
    this.onFrame = null;
    this.trail = new Trail();
    this._scene.add(this.trail.object);
    this._arenaGroup = null;
    // The mesh of the prop in the clamp, or `null`.
    this._heldMesh = null;
    this._arenaJson = null;
    this._robot = null;
    this._lastFrameS = null;

    // The container's size, in CSS pixels, when `fit` last saw it.
    this._size = [0, 0];
  }

  // Has the next `render` draw the scene, its shadows and the robot's
  // camera picture.
  markChanged() {
    this._changed = true;
    this._shadowDirty = true;
    this._cameraPictureDirty = true;
  }

  // Has the next `render` draw the main view alone, leaving the shadow
  // map and the robot's camera picture as they are.
  _markViewChanged() {
    this._changed = true;
  }

  // Builds the arena and the robot from an `arena` event's message.
  setArena(message) {
    const arena = message.arena;
    this.showArena(arena);
    this._robotShape = message.robot;
    this.dressRobot();
    const cameraShape = message.robot.camera;
    this._robotCameraShape = cameraShape;
    this._robotCamera.fov = THREE.MathUtils.radToDeg(2 * Math.atan(cameraShape.height_px / 2 / cameraShape.focal_px));
    this._robotCamera.aspect = cameraShape.width_px / cameraShape.height_px;
    this._robotCamera.updateProjectionMatrix();

    // A reconnection to the same arena keeps the cameras and the trail.
    const arenaJson = JSON.stringify(arena);
    if (arenaJson === this._arenaJson) {
      // Framed for the editor's draft, if resized while editing.
      this._frameOrbit();
      return;
    }
    this._arenaJson = arenaJson;
    this.trail.clear();

    const size = Math.max(arena.width_cm, arena.depth_cm);
    this._orbitMoved = false;
    this._topCamera.position.set(0, 2 * size, 0);
    this._topCamera.zoom = 1;
    this._topControls.target.set(0, 0, 0);
    this._topControls.update();

    this._resize();
  }

  // Builds the robot again as `shape`, the `arena` event's `robot`,
  // unless it's that model already. Leaves the arena, the cameras and
  // the trail as they are.
  setRobot(shape) {
    const built = this._robotShape;
    this._robotShape = shape;
    if (shape.model !== built?.model) this.dressRobot();
  }

  // Draws `arena`, as the `arena` event's message has it, in place of
  // the one drawn, keeping the cameras where they are.
  showArena(arena) {
    this.markChanged();
    const shown = this._arenaGroup;
    const resized = arena.width_cm !== this._arena?.width_cm
      || arena.depth_cm !== this._arena?.depth_cm;
    this._arena = arena;
    this._arenaGroup = buildArena(
      arena,
      this._renderer.capabilities.getMaxAnisotropy(),
      shown,
      () => {
        this._changed = true;
        this._cameraPictureDirty = true;
      },
    );
    const labels = this._arenaGroup.userData.cardLabels;
    labels.visible = this._cardLabelsShown;
    // Before the shown arena's materials are disposed, so the new ones
    // take their shader programs: three.js deletes a program once no
    // material uses it, and compiling it again is slow on Windows, where
    // the browser translates it for Direct3D. Any camera serves; it's
    // used only to gather the lights. While editing, `cardLabels` stay
    // hidden and shadows are off, so compiling them would build a
    // shadowless sprite shader that isn't drawn.
    if (this._editing) this._arenaGroup.remove(labels);
    this._renderer.compile(this._arenaGroup, this._orbitCamera, this._scene);
    if (this._editing) this._arenaGroup.add(labels);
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

  // Updates the drawn arena to `arena`, rebuilding it only when its
  // structure changed (`sameArenaStructure`), then moves things to where
  // `draft` has them.
  updateArena(arena, draft = arena) {
    if (sameArenaStructure(this._arena, arena)) {
      this._arena = arena;
      this.placeThings(draft);
      return;
    }
    this.showArena(arena);
    this.placeThings(draft);
  }

  // Moves the boxes, props, cards, card labels and stars drawn to where
  // the editor's `draft` has them, by arena.js's `placeThings`, until
  // the next `showArena`.
  placeThings(draft) {
    if (placeThings(this._arenaGroup, this._arena, draft)) this.markChanged();
  }

  // Builds the robot again, by `makeRobot`, as after its look changes,
  // and draws its trail as `trailName`. Shown once `render` places it.
  dressRobot() {
    if (!this._robotShape) return;
    this.markChanged();
    if (this._robot) {
      this._scene.remove(this._robot.object);
      // Not the robot's to free.
      this._robot.object.remove(this._soundMarks.object);
      this._robot.dispose();
    }
    this._robot = this._newRobot(this._robotShape);
    this._robot.object.visible = false;
    this._lights = null;
    this._screenColour = null;
    if (this._robot.nameTag) this._robot.nameTag.visible = this._nameTagShown;
    this._soundMarks.setShape(this._robotShape, this._robot.height);
    this._robot.object.add(this._soundMarks.object);
    this._scene.add(this._robot.object);
    this.trail.setLook(this.trailName, this._robotShape);
  }

  // Returns `makeRobot`'s robot for `shape`, or, if it throws, a plain
  // `Robot`.
  _newRobot(shape) {
    try {
      return this.makeRobot(shape);
    } catch (error) {
      console.warn('The robot\'s look could not be built, so it is drawn without one.', error);
      return new Robot(shape);
    }
  }

  // Shows the arena from above, without the robot or shadows, while
  // `editing`, with `roomPx` CSS pixels free on each side of it, or as
  // many as `_frameTop` leaves; otherwise as before. Shadows from above lie
  // beside each box, as grey as its top, and blur thin walls into them.
  setEditing(editing, roomPx = 0) {
    this.markChanged();
    this._topRoomPx = roomPx;
    this._frameTop();
    if (editing) {
      this._modeBeforeEditing = this._mode;
      this.setCamera('top');
    } else {
      this.setCamera(this._modeBeforeEditing);
      this.onFrame = null;
    }
    this._editing = editing;
    if (editing) this._drawAgain = false;
    // A left drag is the editor's while editing: with Shift, Ctrl or ⌘
    // held, the controls would also move the view.
    this._topControls.mouseButtons.LEFT = editing ? null : THREE.MOUSE.ROTATE;
    this._sun.castShadow = !editing;
    if (this._robot) this._robot.object.visible = false;
  }

  // Resets the top camera's zoom and pan to frame the whole arena.
  fitTop() {
    if (!this._arena) return;
    const size = Math.max(this._arena.width_cm, this._arena.depth_cm);
    this._topCamera.position.set(0, 2 * size, 0);
    this._topCamera.zoom = 1;
    this._topControls.target.set(0, 0, 0);
    this._frameTop();
    this._topControls.update();
    this.markChanged();
  }

  get canvas() {
    return this._renderer.domElement;
  }

  // Draws on the canvas. Drawing a scene of its own there requires the
  // view's cameras' controls off meanwhile (`setControlsOn`).
  get renderer() {
    return this._renderer;
  }

  // Turns the cameras' controls off, so the canvas's pointer moves
  // nothing of the view's, or back on for the camera's mode, when
  // something else may have been drawn on the canvas.
  setControlsOn(on) {
    this.markChanged();
    if (on) {
      this.setCamera(this._mode);
    } else {
      this._drawAgain = false;
      this._orbitControls.enabled = false;
      this._topControls.enabled = false;
    }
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
  setCardLabelsShown(shown) {
    this._markViewChanged();
    this._cardLabelsShown = shown;
    if (this._arenaGroup) this._arenaGroup.userData.cardLabels.visible = shown;
  }

  // Lights the robot's strips in `colours`, by side, as
  // `ScreenAndLights.lightColours` returns them; `null` leaves them unlit.
  setLights(colours) {
    if (sameLights(colours, this._lights)) return;
    this._lights = colours;
    if (!this._editing) this._markViewChanged();
    this._robot?.setLights(colours);
  }

  // Draws the heading arrow in `colour`, as `Robot.setScreenColour` takes it.
  setScreenColour(colour) {
    if (colour === this._screenColour) return;
    this._screenColour = colour;
    if (!this._editing) this._markViewChanged();
    this._robot?.setScreenColour(colour);
  }

  // Shows `playing`, as `Sound.at` returns it, on the robot: rings and a
  // bubble while it plays, the bubble in the name tag's place.
  setSound(playing) {
    const bubbleShown = this._soundMarks.update(playing);
    // The rings spread all the while the bubble shows, and both going is
    // a change too.
    if ((bubbleShown || this._sounding) && !this._editing) this._markViewChanged();
    this._sounding = bubbleShown;
    if (this._robot?.nameTag) this._robot.nameTag.visible = this._nameTagShown && !bubbleShown;
  }

  // Draws the robot's name tag or hides it, on this robot and the next.
  setNameTagShown(shown) {
    this._markViewChanged();
    this._nameTagShown = shown;
    if (this._robot?.nameTag) this._robot.nameTag.visible = shown;
  }

  // Draws the distance sensor's beam or hides it.
  setBeamShown(shown) {
    this._markViewChanged();
    this._beamShown = shown;
  }

  // `mode` is 'orbit', 'top' or 'follow'.
  setCamera(mode) {
    this._markViewChanged();
    this._mode = mode;
    this._orbitControls.enabled = mode === 'orbit';
    this._topControls.enabled = mode === 'top';
    this._followJumps = true;
  }

  // Draws the page's frame at its time `nowS`, in seconds, if anything has
  // changed, with the robot at `drawn` (from `drawnAt`, or `null` for no
  // robot yet), and what the robot's camera sees into the canvas
  // `picture`, unless it's `null`, or there's no robot yet or the arena is
  // being edited. Calls `onFrame` after each frame drawn. Requires
  // calling on each of the page's frames, drawn or not, as the cameras
  // and the trail go by the time between them.
  render(drawn, nowS, picture = null) {
    this.fit();
    const frameS = this._lastFrameS === null ? 0 : nowS - this._lastFrameS;
    this._lastFrameS = nowS;
    const pose = this._robot && drawn && !this._editing ? scenePose(this._arena, drawn) : null;
    if (pose) {
      this._robot.object.visible = true;
      this._robot.setPose(pose.x, pose.z, pose.heading);
      this._robot.setWheelAngles(drawn.wheel_deg);
      this._robot.setArmAngles(drawn.arm_deg);
      this._robot.setClamp(drawn.clamp_cm);
      this._placeProps(drawn.held_prop, drawn.moved_props);
      const popping = this._arenaGroup.userData.stars.show(drawn.collected_stars, nowS);
      if (popping) this._markViewChanged();
      this._robot.setDistance(this._beamShown ? drawn.distance_cm : null, drawn.beam_half_deg);
    }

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
    if (pose) this.trail.follow(pose, nowS, camera);

    const hasPose = pose !== null;
    const effectiveDrawn = hasPose ? drawn : null;
    const effectivePicture = hasPose ? picture : null;
    const pictureSize = effectivePicture
      ? { width: effectivePicture.clientWidth, dpr: window.devicePixelRatio }
      : null;
    const poseChanged = hasPose !== this._drawnPose;
    const shadowInputChanged = poseChanged || !sameShadowState(effectiveDrawn, this._drawn);
    const cameraInputChanged = poseChanged || !sameCameraSubject(effectiveDrawn, this._drawn);
    const pictureChanged = !samePictureSize(pictureSize, this._drawnPicture);
    const changed = this._isChanged(
      effectiveDrawn, hasPose, pictureSize, pictureChanged, camera,
    );
    if (!changed && !this._drawAgain) return;

    if (shadowInputChanged) this._shadowDirty = true;
    if (cameraInputChanged) this._cameraPictureDirty = true;
    if (!effectivePicture) this._cameraPictureSize = null;

    if (pose && effectivePicture) {
      const needsCamera = this._cameraPictureDirty
        || this._cameraShadowVersion !== this._shadowVersion
        || !samePictureSize(pictureSize, this._cameraPictureSize);
      if (needsCamera && this._drawRobotCamera(effectivePicture)) {
        this._cameraPictureDirty = false;
        this._cameraShadowVersion = this._shadowVersion;
        this._cameraPictureSize = pictureSize;
      }
    }
    // Shadows are drawn only when a shadow caster changed; the robot
    // camera's pass above used the last frame's (`shadowMap.autoUpdate`),
    // so `_drawAgain` refreshes it on the next frame without updating
    // shadows again.
    const updateShadows = this._shadowDirty && this._sun.castShadow;
    if (updateShadows) {
      this._renderer.shadowMap.needsUpdate = true;
      this._shadowDirty = false;
      this._shadowVersion += 1;
    }
    this._renderer.render(this._scene, camera);
    this._drawAgain = updateShadows && hasPose && effectivePicture !== null;
    this.keepPrograms();
    this.onFrame?.();
  }

  // Returns whether anything `render` shows, given `drawn`, `hasPose`,
  // `pictureSize` and `camera`, has changed since this last returned true.
  _isChanged(drawn, hasPose, pictureSize, pictureChanged, camera) {
    const last = this._drawnCamera;
    const cameraMoved = last?.camera !== camera
      || last.position.distanceTo(camera.position) > CAMERA_STILL_CM
      || last.quaternion.angleTo(camera.quaternion) > CAMERA_STILL_RAD
      || !last.projection.equals(camera.projectionMatrix);
    if (!this._changed && !this.trail.changed && !pictureChanged
      && hasPose === this._drawnPose && sameDrawn(drawn, this._drawn) && !cameraMoved) {
      return false;
    }
    this._changed = false;
    this.trail.changed = false;
    this._drawn = drawn;
    this._drawnPose = hasPose;
    this._drawnPicture = pictureSize;
    this._drawnCamera = {
      camera,
      position: camera.position.clone(),
      quaternion: camera.quaternion.clone(),
      projection: camera.projectionMatrix.clone(),
    };
    return true;
  }

  // Places the arena's props as `Snapshot` in simulation.py has them:
  // the one at index `held` in the clamp, square to its jaws, unless it's
  // `null`, and each of `moved` where the robot put it down. Requires the
  // robot to be placed. For `DRAW_DELAY_S` after a model change, the
  // robot is drawn without its clamp from states that still have `held`
  // in it: it stays where it was last drawn, until they have it put down.
  _placeProps(held, moved) {
    const arena = this._arena;
    const meshes = this._arenaGroup.userData.props;
    const places = new Map(moved.map(([index, x, y]) => [index, [x, y]]));
    meshes.forEach((mesh, i) => {
      const prop = arena.props[i];
      if (i === held) {
        this._robot.jaws?.getWorldPosition(mesh.position);
        this._robot.jaws?.getWorldQuaternion(mesh.quaternion);
      } else {
        standProp(arena, prop, mesh, ...(places.get(i) ?? [prop.x_cm, prop.y_cm]));
      }
    });
    this._heldMesh = meshes[held] ?? null;
  }

  // Keeps the shader programs compiled so far for as long as the page is
  // open. three.js deletes a program once no material uses it, as when
  // the garage's robot is built again without a decal, and compiling it
  // again is slow on Windows (`showArena` says why). So the view counts
  // as one more user of each, in three.js's own count.
  keepPrograms() {
    for (const program of this._renderer.info.programs) {
      if (this._keptPrograms.has(program)) continue;
      this._keptPrograms.add(program);
      program.usedTimes += 1;
    }
  }

  // Draws what the robot's camera sees into the canvas `picture`, the
  // robot's picture's shape, as large as the panel shows it, up to the
  // robot's picture's size (ADR-0022). Requires the robot to
  // be placed for this frame, and the main view to be drawn after it:
  // the picture is drawn into the corner of the view's canvas, the one
  // WebGL context, and copied out, and the main view draws over it. A
  // second context would compile every shader again, which is slow on
  // Windows (`showArena` says why). The robot, what its clamp holds, its
  // trail, the stars and the cards' labels aren't in the picture.
  _drawRobotCamera(picture) {
    const renderer = this._renderer;
    const ratio = renderer.getPixelRatio();
    const source = renderer.domElement;
    // As large as the panel shows it, but no larger than the robot's.
    const shownWidth = Math.round(picture.clientWidth * window.devicePixelRatio);
    const cameraShape = this._robotCameraShape;
    const width = Math.min(cameraShape.width_px, shownWidth, source.width);
    const height = Math.min(
      Math.round((width * cameraShape.height_px) / cameraShape.width_px),
      source.height,
    );
    if (width <= 0 || height <= 0) return false;
    if (picture.width !== width || picture.height !== height) {
      picture.width = width;
      picture.height = height;
    }

    const robot = this._robot.object;
    const heading = robot.rotation.y;
    const lens = this._robotCamera;
    lens.position.set(
      robot.position.x - Math.sin(heading) * cameraShape.ahead_cm,
      cameraShape.height_cm,
      robot.position.z - Math.cos(heading) * cameraShape.ahead_cm,
    );
    lens.rotation.set(-THREE.MathUtils.degToRad(cameraShape.tilt_down_deg), heading, 0);

    const { cardLabels: labels, stars } = this._arenaGroup.userData;
    const hidden = [robot, this.trail.object, labels, stars.object, this._heldMesh]
      .filter((object) => object !== null)
      .map((object) => [object, object.visible]);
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
    picture.getContext('2d')
      .drawImage(source, 0, source.height - height, width, height, 0, 0, width, height);
    return true;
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

  // Fits the canvas and the cameras to the container, if its size has
  // changed. Requires a frame drawn straight after: resizing clears the
  // canvas, and the page would show it blank, as on every frame while the
  // panel slides. Not a `ResizeObserver`, whose callbacks run after the
  // frame is drawn.
  fit() {
    const size = [this._container.clientWidth, this._container.clientHeight];
    if (size[0] === this._size[0] && size[1] === this._size[1]) return;
    this._size = size;
    this._resize();
  }

  _resize() {
    // Resizing clears the canvas.
    this._markViewChanged();
    const width = this._container.clientWidth;
    const height = this._container.clientHeight;
    if (width === 0 || height === 0) return;
    this._renderer.setSize(width, height);
    const aspect = width / height;
    for (const camera of [this._orbitCamera, this._followCamera]) {
      camera.aspect = aspect;
      camera.updateProjectionMatrix();
    }
    this._frameTop();
    this._frameOrbit();
  }

  // Has the orbit camera see the whole arena and its walls, as large as
  // fits, unless the student has moved it.
  _frameOrbit() {
    if (!this._arena || this._orbitMoved) return;
    const { width_cm: widthCm, depth_cm: depthCm, wall_height_cm: wallCm } = this._arena;
    const camera = this._orbitCamera;
    camera.position.copy(ORBIT_FROM);
    camera.lookAt(0, 0, 0);
    const right = new THREE.Vector3(1, 0, 0).applyQuaternion(camera.quaternion);
    const up = new THREE.Vector3(0, 1, 0).applyQuaternion(camera.quaternion);
    // How far to a side the camera sees, for each cm ahead of it.
    const upShare = ORBIT_SHARE * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    const rightShare = upShare * camera.aspect;
    // Far enough for each corner of the walls, at the floor and the top.
    let distanceCm = 0;
    for (const x of [-widthCm / 2, widthCm / 2]) {
      for (const z of [-depthCm / 2, depthCm / 2]) {
        for (const y of [0, wallCm]) {
          const corner = new THREE.Vector3(x, y, z);
          const aside = Math.max(
            Math.abs(corner.dot(right)) / rightShare,
            Math.abs(corner.dot(up)) / upShare,
          );
          distanceCm = Math.max(distanceCm, corner.dot(ORBIT_FROM) + aside);
        }
      }
    }
    this._orbitControls.target.set(0, 0, 0);
    // The student can zoom out at least as far as this.
    this._orbitControls.maxDistance = Math.max(distanceCm, 4 * Math.max(widthCm, depthCm));
    camera.position.copy(ORBIT_FROM).multiplyScalar(distanceCm);
    this._orbitControls.update();
  }

  // Has the top camera see the arena and its walls, with a margin, as
  // large as fits.
  _frameTop() {
    const width = this._container.clientWidth;
    const height = this._container.clientHeight;
    if (width === 0 || height === 0 || !this._arena) return;
    const aspect = width / height;
    // The share of `px` pixels that `_topRoomPx` on both sides leaves: at
    // least half, in however small a window.
    const left = (px) => Math.max(0.5, 1 - (2 * this._topRoomPx) / px);
    const { width_cm: widthCm, depth_cm: depthCm } = this._arena;
    const halfWidth = Math.max(0.55 * widthCm + 2, widthCm / 2 / left(width));
    const halfDepth = Math.max(0.55 * depthCm + 2, depthCm / 2 / left(height));
    const halfHeight = Math.max(halfDepth, halfWidth / aspect);
    this._topCamera.left = -halfHeight * aspect;
    this._topCamera.right = halfHeight * aspect;
    this._topCamera.top = halfHeight;
    this._topCamera.bottom = -halfHeight;
    this._topCamera.updateProjectionMatrix();
  }
}

start();
