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
// How fast the robot turns until the student drags it, in turns a
// minute: OrbitControls' `autoRotateSpeed`, given each frame's time.
const AUTO_TURN = 3;
// How fast its wheels roll on the turntable, in degrees a second.
const WHEEL_DEG_S = 60;

const ids = [
  'garage', 'garage-scheme', 'garage-custom', 'garage-body', 'garage-accent',
  'garage-rim', 'garage-decal', 'garage-number-field', 'garage-number', 'garage-topper',
  'garage-name', 'garage-name-on-robot', 'garage-random',
  'garage-reset', 'garage-done',
];

// The garage mode. `onStop` is called once it has closed, for the page
// to show the simulation again.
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
    // The robot stops turning on its own once the student turns it.
    this._controls.addEventListener('start', () => {
      this._controls.autoRotate = false;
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

  // Closes the garage. Safe to call while closed, or after a failure.
  stop() {
    if (!this.open) return;
    this.open = false;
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
    const renderer = this._view.renderer;
    renderer.shadowMap.needsUpdate = true;
    renderer.render(this._scene, this._camera);
  }

  // Builds the robot in the look, or the robot as robot.js draws it if
  // the look fails.
  _build() {
    this._dropRobot();
    try {
      this._robot = this.robotFor(this._shape);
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

  // Keeps `look`, shows it in the panel and on the turntable.
  _setLook(look) {
    this.look = look;
    saveLook(look);
    this._showLook();
    this._build();
  }

  _fillChoices() {
    const fill = (select, choices) => {
      select.replaceChildren(...Object.entries(choices).map(([value, label]) => new Option(label, value)));
    };
    fill(this._elements['garage-scheme'], Object.fromEntries(
      Object.entries(SCHEMES).map(([value, { label }]) => [value, label]),
    ));
    fill(this._elements['garage-rim'], RIMS);
    fill(this._elements['garage-decal'], DECALS);
    fill(this._elements['garage-topper'], TOPPERS);
    this._elements['garage-name'].maxLength = MAX_NAME_LENGTH;
  }

  // Shows `look` in the panel's fields.
  _showLook() {
    const { look } = this;
    const elements = this._elements;
    elements['garage-scheme'].value = look.scheme;
    elements['garage-custom'].hidden = look.scheme !== 'custom';
    elements['garage-body'].value = look.body;
    elements['garage-accent'].value = look.accent;
    elements['garage-rim'].value = look.rim;
    elements['garage-decal'].value = look.decal;
    elements['garage-number-field'].hidden = look.decal !== 'number';
    elements['garage-number'].value = String(look.number);
    elements['garage-topper'].value = look.topper;
    // Not while it's typed in, which would move the cursor.
    if (document.activeElement !== elements['garage-name']) {
      elements['garage-name'].value = look.name;
    }
    elements['garage-name-on-robot'].checked = look.nameOnRobot;
  }

  _listen() {
    const elements = this._elements;
    const onChange = (id, key, read = (element) => element.value) => {
      elements[id].addEventListener(id === 'garage-name' ? 'input' : 'change', () => {
        this._setLook({ ...this.look, [key]: read(elements[id]) });
      });
    };
    onChange('garage-scheme', 'scheme');
    onChange('garage-rim', 'rim');
    onChange('garage-decal', 'decal');
    onChange('garage-topper', 'topper');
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
      const valid = Number.isFinite(number) && number >= 0 && number <= 99;
      this._setLook({ ...this.look, number: valid ? number : this.look.number });
    });
    elements['garage-random'].addEventListener('click', () => this._setLook(randomLook(this.look)));
    elements['garage-reset'].addEventListener('click', () => {
      this._setLook({ ...DEFAULT_LOOK, name: this.look.name });
    });
    elements['garage-done'].addEventListener('click', () => this.stop());
  }
}
