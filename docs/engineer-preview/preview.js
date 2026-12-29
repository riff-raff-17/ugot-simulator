import * as THREE from 'three';
import { makeController } from './controller.js';
import { makeArm, dims } from './universal.js';
import { makeBracket } from './bracket.js';
import { makeGripper, mm } from './gripper-model.js';
import { makeShoulder } from './joint1.js';
import { makeServo } from './servo.js';

const $ = (id) => document.getElementById(id),
  D = Math.PI / 180,
  scene = new THREE.Scene(),
  cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 2600);
const renderer = new THREE.WebGLRenderer({
  canvas: document.querySelector('canvas'),
  alpha: true,
  antialias: true,
});
const canvas = renderer.domElement,
  stage = canvas.parentNode;

scene.add(new THREE.HemisphereLight(0xf1f6ff, 0xfff2e1, 1.58));
for (const [x, y, z, p] of [
  [-3, 5, 2, 2.3],
  [3, 2, -3, 2.7],
  [3, -1, 2, 0.85],
  [-2, -4, -2, 1],
]) {
  const l = new THREE.DirectionalLight(0xffffff, p);
  l.position.set(x, y, z);
  scene.add(l);
}

function put(o, parent, x, y, z, rx = 0, ry = 0, rz = 0) {
  o.position.set(x, y, z);
  o.rotation.set(rx, ry, rz);
  parent.add(o);
  return o;
}
const part = put;
const chassis = put(new THREE.Group(), scene, 33.9, 0, 0);
const base = put(new THREE.Group(), chassis, -33.9, 0, 0);
const layout = document.getElementById('layout');
layout.value = ['fit', 'arm'].includes(location.hash.slice(1))
  ? location.hash.slice(1)
  : 'standard';
layout.onchange = () => {
  location.hash = layout.value;
};
window.addEventListener('hashchange', () => location.reload());
if (layout.value === 'arm') {
  document.querySelectorAll('.driveTitle,.driveTitle+small,#pad').forEach((o) => o.remove());
}
const controller = part(makeController(layout.value), base, 33.9, 0, 0);
const assembly = put(new THREE.Group(), base, 0, 0, 0);
function adjustHeight(value) {
  const slider = $('zOffset');
  slider.value = value;
  const mm = slider.valueAsNumber;
  assembly.position.y = mm;
  $('zValue').value = (mm > 0 ? '+' : '') + mm.toFixed(1) + ' mm';
  $('down').disabled = mm <= +slider.min;
  $('up').disabled = mm >= +slider.max;
  dirty = true;
}
$('zOffset').oninput = (e) => adjustHeight(e.target.value);
$('down').onclick = () => adjustHeight(assembly.position.y - 0.1);
$('up').onclick = () => adjustHeight(assembly.position.y + 0.1);
$('zReset').onclick = () => adjustHeight(0);
const bracket = part(makeBracket(), assembly, -22.7, 0, 0);
const yawBase = put(new THREE.Group(), assembly, 0, 0, 0);
const shoulder = part(makeShoulder(), yawBase, 0, 0, 0, 0, Math.PI);
const { U, V, theta, capSeat } = shoulder.userData.mount;
const motor1 = part(makeServo(), assembly, 0, 0, 0, 0, Math.PI / 2);
const orangeFace = motor1
  .getObjectByName('Movable top')
  .children.find((m) => m.geometry.type === 'CircleGeometry');
const socketFloor = bracket.getObjectByName('Socket floor');
socketFloor.updateWorldMatrix(true, false);
motor1.position.y = new THREE.Box3().setFromObject(socketFloor, true).max.y;
yawBase.position.y = motor1.position.y + orangeFace.position.y - capSeat;
const mount = put(new THREE.Group(), yawBase, -U, V, 0, 0, 0, -theta);
const motor2 = part(makeServo(), mount, 0, 0, 5.6, -Math.PI / 2);
const lift = put(new THREE.Group(), mount, 0, 0, 0);
const span = dims.A - dims.B / 2,
  elbowDistance = span - 20;
const link = part(makeArm(), lift, -span, 0, -12, -Math.PI / 2);
const motor3 = part(makeServo(), lift, -elbowDistance, 0, -12 - dims.G / 2 - 5.6, Math.PI / 2);
const elbow = put(new THREE.Group(), lift, -elbowDistance, 0, 0);
const grip = part(
  makeGripper(),
  elbow,
  0,
  0,
  -12 - dims.G / 2 - 5.6 + 48.5 + 3.3 - (mm.C / 2 + mm.E),
);
function latch(id, part, open, close) {
  const button = $(id);
  let active = false;
  const set = (on) => {
    active = on;
    part.turn(+on);
    button.textContent = on ? close : open;
    dirty = true;
  };
  button.onclick = () => set(!active);
  return () => set(false);
}
const closeLatch = latch('latch', shoulder, 'Open latch', 'Close latch');
const lockSleeve = latch('sleeve', link, 'Unlock arm', 'Lock arm');
const crowns = [motor1, motor2, motor3].map((o) => o.getObjectByName('Movable top'));
let follow = true,
  yaw,
  pitch,
  zoom,
  w,
  h,
  dirty = true;
let inspecting = false;
function inspect(on) {
  inspecting = on;
  frame = null;
  zoom = 1;
  dirty = true;
  $('inspect').setAttribute('aria-pressed', on);
  $('inspect').textContent = on ? 'Full view' : 'Mount view';
}
$('inspect').onclick = () => {
  if (inspecting) {
    view('angle');
    return;
  }
  stop();
  spreadGoal = 0;
  separate(0);
  view('side');
  yaw = chassis.rotation.y;
  inspect(true);
};
function view(id) {
  inspect(false);
  [yaw, pitch] = {
    angle: [-0.62, 0.39],
    side: [0, 0],
    top: [0, Math.PI / 2],
    reverse: [Math.PI, 0.16],
  }[id];
  zoom = 1;
  for (const b of document.querySelectorAll('nav button'))
    b.setAttribute('aria-pressed', b.id === id);
  dirty = true;
}
for (const b of document.querySelectorAll('nav button')) b.onclick = () => view(b.id);
const matrix = new THREE.Matrix4();
let frame;
function projectedFrame() {
  let left = Infinity,
    right = -Infinity,
    bottom = Infinity,
    top = -Infinity;
  chassis.traverseVisible((o) => {
    if (!o.isMesh || o === shadow) return;
    const m = matrix.multiplyMatrices(cam.matrixWorldInverse, o.matrixWorld).elements;
    const a = o.geometry.attributes.position.array;
    for (let i = 0; i < a.length; i += 3) {
      const x = a[i],
        y = a[i + 1],
        z = a[i + 2];
      const u = m[0] * x + m[4] * y + m[8] * z + m[12],
        v = m[1] * x + m[5] * y + m[9] * z + m[13];
      left = Math.min(left, u);
      right = Math.max(right, u);
      bottom = Math.min(bottom, v);
      top = Math.max(top, v);
    }
  });
  const margin = Math.min(
    h * 0.32,
    stage.querySelector('nav').offsetTop + stage.querySelector('nav').offsetHeight + 10,
  );
  return {
    yaw,
    pitch,
    x: (left + right) / 2,
    y: (bottom + top) / 2,
    scale: Math.max(
      (right - left) / (0.88 * w),
      (top - bottom) / (h - 2 * margin),
      180 / w,
      170 / h,
    ),
  };
}
function render() {
  scene.updateMatrixWorld(true);
  for (const { a, b, line } of guides) {
    line.visible = amount > 0;
    if (line.visible) {
      const p = line.geometry.attributes.position;
      p.setXYZ(0, ...a.matrixWorld.elements.slice(12, 15));
      p.setXYZ(1, ...b.matrixWorld.elements.slice(12, 15));
      p.needsUpdate = true;
      line.computeLineDistances();
    }
  }
  cam.position
    .set(Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch))
    .multiplyScalar(1000);
  cam.lookAt(0, 0, 0);
  cam.updateMatrixWorld();
  if (inspecting) {
    const center = new THREE.Vector3(controller.position.x, 0, 0).applyMatrix4(
      cam.matrixWorldInverse,
    );
    frame = { yaw, pitch, x: center.x, y: center.y, scale: Math.max(162 / w, 88 / h) };
  } else if (follow || !frame || yaw !== frame.yaw || pitch !== frame.pitch)
    frame = projectedFrame();
  const { x, y } = frame,
    dx = (w * frame.scale) / (2 * zoom),
    dy = (h * frame.scale) / (2 * zoom);
  Object.assign(cam, { left: x - dx, right: x + dx, top: y + dy, bottom: y - dy });
  cam.updateProjectionMatrix();
  renderer.render(scene, cam);
  dirty = false;
}

const spreadParts = [
  [controller, 0, -72, 0],
  [motor1, 0, 56, 0],
  [yawBase, 0, 112, 0],
  [motor2, 95, 95, 85],
  [link, -62, 0, -62],
  [motor3, -120, 0, -138],
  [grip, -208, 0, 38],
].map(([part, x, y, z]) => ({
  part,
  home: part.position.clone(),
  offset: new THREE.Vector3(x, y, z),
}));
const guideMaterial = new THREE.LineDashedMaterial({ color: 0x72859a, dashSize: 3, gapSize: 2 });
const guides = [
  [controller, bracket],
  [bracket, motor1],
  [motor1, shoulder],
  [shoulder, motor2],
  [motor2, link],
  [link, motor3],
  [motor3, grip],
].map(([a, b]) => {
  const line = new THREE.Line(
    new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(), new THREE.Vector3()]),
    guideMaterial,
  );
  scene.add(line);
  line.frustumCulled = false;
  return { line, a, b };
});
let amount = 0,
  spreadGoal = 0;
function separate(t) {
  amount = t;
  grid.visible = shadow.visible = t === 0 && layout.value !== 'arm';
  for (const { part, home, offset } of spreadParts)
    part.position.copy(home).addScaledVector(offset, t);
  $('spread').value = Math.round(t * 100);
  $('percent').value = $('spread').value + '%';
  $('explode').textContent = spreadGoal ? 'Reassemble' : 'Explode';
  $('explode').setAttribute('aria-pressed', !!spreadGoal);
  dirty = true;
}
$('explode').onclick = () => {
  framing(true);
  spreadGoal = spreadGoal ? 0 : 1;
  separate(amount);
};
$('spread').oninput = (e) => {
  framing(true);
  spreadGoal = e.target.value / 100;
  separate(spreadGoal);
};
const initial = [0, 52, -62],
  q = initial.slice(),
  inputs = [],
  outputs = [];
let opening = 0,
  goal = 0,
  run = false,
  transition,
  last = performance.now();
function apply() {
  yawBase.rotation.y = crowns[0].rotation.y = q[0] * D;
  lift.rotation.z = -q[1] * D;
  crowns[1].rotation.y = q[1] * D;
  elbow.rotation.z = crowns[2].rotation.y = -q[2] * D;
  grip.pose(opening);
  inputs.forEach((input, i) => {
    input.value = Math.round(q[i]);
    outputs[i].textContent = input.value + '°';
  });
  $('open').setAttribute('aria-pressed', goal === 1);
  $('close').setAttribute('aria-pressed', goal === 0);
  dirty = true;
}
function framing(on) {
  inspect(false);
  follow = on;
  frame = null;
  zoom = 1;
  dirty = true;
  $('fit').setAttribute('aria-pressed', on);
  $('fixed').setAttribute('aria-pressed', !on);
}
$('fit').onclick = () => framing(true);
$('fixed').onclick = () => framing(false);
function stop() {
  run = false;
  transition = null;
  $('demo').textContent = '▶ Demo';
  $('demo').setAttribute('aria-pressed', false);
}
for (const [i, [label, min, max]] of [
  ['Turn', -90, 90],
  ['Shoulder', -80, 110],
  ['Elbow', -90, 90],
].entries()) {
  const l = document.createElement('label');
  l.innerHTML =
    '<div class=row><span>J' +
    (i + 1) +
    '</span>' +
    label +
    '<output></output></div><input type=range min="' +
    min +
    '" max="' +
    max +
    '" aria-label="' +
    label +
    '">';
  $('joints').append(l);
  const input = l.querySelector('input');
  inputs.push(input);
  outputs.push(l.querySelector('output'));
  input.oninput = () => {
    stop();
    q[i] = +input.value;
    apply();
  };
}
function move(to, duration) {
  transition = { from: q.slice(), to, duration, time: performance.now() };
}
$('zero').onclick = () => {
  stop();
  move([0, 0, 0], 460);
};
$('home').onclick = () => {
  resetDrive();
  closeLatch();
  lockSleeve();
  stop();
  adjustHeight($('zOffset').defaultValue);
  framing(true);
  spreadGoal = 0;
  separate(amount);
  goal = 0;
  move(initial, 480);
  view('angle');
};
for (const id of ['open', 'close'])
  $(id).onclick = () => {
    if (run) stop();
    goal = +(id === 'open');
    apply();
  };
const cycle = [
  [0, 39, -56, 1, 850],
  [0, 8, -26, 1, 900],
  [0, 8, -26, 0, 650],
  [0, 56, -63, 0, 950],
  [52, 56, -63, 0, 1100],
  [52, 8, -26, 0, 1000],
  [52, 8, -26, 1, 660],
  [52, 48, -61, 1, 940],
  [0, 39, -56, 0, 1200],
];
let step = 0;
$('demo').onclick = () => {
  if (run) return stop();
  run = true;
  step = 0;
  transition = null;
  $('demo').textContent = '■ Stop';
  $('demo').setAttribute('aria-pressed', true);
};
const grid = new THREE.GridHelper(3200, 64, 0x92a3b8, 0x92a3b8);
grid.material.transparent = true;
grid.material.opacity = 0.27;
grid.material.depthWrite = false;
scene.add(grid);
const shadowCanvas = document.createElement('canvas');
shadowCanvas.width = shadowCanvas.height = 128;
const ctx = shadowCanvas.getContext('2d'),
  fade = ctx.createRadialGradient(64, 64, 0, 64, 64, 64);
fade.addColorStop(0, 'rgba(22,34,52,.36)');
fade.addColorStop(0.65, 'rgba(22,34,52,.20)');
fade.addColorStop(1, 'rgba(22,34,52,0)');
ctx.fillStyle = fade;
ctx.fillRect(0, 0, 128, 128);
const shadow = put(
  new THREE.Mesh(
    new THREE.PlaneGeometry(396, 302),
    new THREE.MeshBasicMaterial({
      map: new THREE.CanvasTexture(shadowCanvas),
      transparent: true,
      depthWrite: false,
    }),
  ),
  chassis,
  0,
  -116.3,
  0,
  -Math.PI / 2,
);
const travel = { x: 0, z: 0 },
  angles = [0, 0, 0, 0],
  held = new Map(),
  buttons = [...document.querySelectorAll('#pad button')];
function press(id, key) {
  if (key) held.set(id, key);
  else held.delete(id);
  for (const b of buttons) b.classList.toggle('active', [...held.values()].includes(b.dataset.key));
}
function releaseDrive() {
  held.clear();
  press(null, null);
}
for (const b of buttons) {
  b.onpointerdown = (e) => {
    b.setPointerCapture(e.pointerId);
    press(e.pointerId, b.dataset.key);
  };
  b.onpointerup = b.onpointercancel = b.onlostpointercapture = (e) => press(e.pointerId, null);
  b.oncontextmenu = (e) => e.preventDefault();
}
window.addEventListener('keydown', (e) => {
  const key = e.key.toLowerCase();
  if (e.ctrlKey || e.altKey || e.metaKey || !buttons.some((b) => b.dataset.key === key)) return;
  e.preventDefault();
  if (!e.repeat) press(key, key);
});
window.addEventListener('keyup', (e) => press(e.key.toLowerCase(), null));
window.addEventListener('blur', releaseDrive);
document.addEventListener('visibilitychange', releaseDrive);
function placeDrive() {
  controller.drive.setWheelAngles(angles);
  grid.position.set(-travel.x % 50, -116.5, -travel.z % 50);
  if ($('odometer'))
    $('odometer').textContent =
      Math.round(Math.hypot(travel.x, travel.z) / 10) +
      ' cm · ' +
      Math.round((chassis.rotation.y / D) % 360) +
      '°';
  dirty = true;
}
function resetDrive() {
  releaseDrive();
  angles.fill(0);
  chassis.rotation.y = travel.x = travel.z = 0;
  placeDrive();
}
function drive(dt) {
  if (!held.size) return;
  const keys = new Set(held.values()),
    f = keys.has('w') - keys.has('s'),
    r = keys.has('d') - keys.has('a');
  const step = (dt * 200) / Math.max(1, Math.hypot(f, r)),
    forward = f * step,
    right = r * step;
  const turn = (keys.has('q') - keys.has('e')) * dt * 60 * D,
    mid = chassis.rotation.y + turn / 2;
  travel.x -= forward * Math.cos(mid) + right * Math.sin(mid);
  travel.z += forward * Math.sin(mid) - right * Math.cos(mid);
  chassis.rotation.y += turn;
  const t = turn * 195;
  [forward + right - t, forward - right + t, forward - right - t, forward + right + t].forEach(
    (s, i) => (angles[i] += s / 40 / D),
  );
  placeDrive();
}
resetDrive();
separate(0);
function tick(now) {
  drive(Math.max(0, Math.min(0.1, (now - last) / 1000)));
  let changed = false;
  if (run && !transition) {
    const p = cycle[step++ % cycle.length];
    goal = p[3];
    move(p.slice(0, 3), p[4]);
    changed = true;
  }
  if (transition) {
    const { from, to, duration, time } = transition,
      u = Math.max(0, Math.min(1, (now - time) / duration));
    for (let i = 0; i < 3; i++) q[i] = from[i] + u * (to[i] - from[i]);
    if (u === 1) transition = null;
    changed = true;
  }
  if (opening !== goal) {
    opening +=
      Math.sign(goal - opening) * Math.min(Math.abs(goal - opening), Math.max(0, now - last) / 380);
    changed = true;
  }
  if (amount !== spreadGoal)
    separate(
      amount +
        Math.sign(spreadGoal - amount) *
          Math.min(Math.abs(spreadGoal - amount), Math.max(0, now - last) / 720),
    );
  last = now;
  if (changed) apply();
  if (dirty) render();
  requestAnimationFrame(tick);
}
const pointers = new Map(),
  dist = () => {
    const [a, b] = [...pointers.values()];
    return Math.hypot(a.x - b.x, a.y - b.y);
  };
function magnify(f) {
  zoom = Math.min(4, Math.max(0.45, zoom * f));
  dirty = true;
}
canvas.onwheel = (e) => {
  e.preventDefault();
  magnify(Math.exp(-e.deltaY * 0.001));
};
canvas.onpointerdown = (e) => {
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, e);
};
canvas.onlostpointercapture = (e) => pointers.delete(e.pointerId);
canvas.onpointermove = (e) => {
  const old = pointers.get(e.pointerId);
  if (!old) return;
  if (pointers.size === 2) {
    const d = dist();
    pointers.set(e.pointerId, e);
    if (d) magnify(dist() / d);
    return;
  }
  yaw -= (e.x - old.x) * 0.009;
  pitch = Math.max(-1.57, Math.min(1.57, pitch + (e.y - old.y) * 0.009));
  pointers.set(e.pointerId, e);
  dirty = true;
  document.querySelectorAll('nav button').forEach((b) => b.setAttribute('aria-pressed', false));
};
function resize() {
  frame = null;
  w = Math.max(1, stage.clientWidth);
  h = Math.max(1, stage.clientHeight);
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  renderer.setSize(w, h, false);
  dirty = true;
}
window.addEventListener('resize', resize);
new ResizeObserver(resize).observe(stage);
resize();
adjustHeight($('zOffset').defaultValue);
view('angle');
apply();
render();
window.ready = true;
requestAnimationFrame(tick);
