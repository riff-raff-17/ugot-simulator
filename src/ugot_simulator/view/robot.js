// The mecanum robot in 3D, built at its measured size and in enough
// detail to be recognised (ADR-0040). Only for show: nothing the
// simulation works out depends on it. Built as the Engineer, it has an arm
// on top (ADR-0033).
//
// In the robot's own frame, as in the scene (arena.js): forward is -z,
// right is +x and up is +y, with its centre on the floor at the origin.
//
// A look (looks.js) recolours it and adds parts at the places `Robot`
// names; nothing here depends on looks.js, so the view draws this robot
// without it.

import * as THREE from 'three';

// The robot's colours, by the name its materials go by; a `Robot` made
// with `colours` uses those in place of any of these.
export const COLOURS = {
  body: 0x424550,
  dark: 0x292c34,
  panel: 0x181a21,
  roller: 0x25262b,
  accent: 0xff9c22,
  trim: 0x418cc5,
  mark: 0xe4e7eb,
};

// Sizes the `arena` event's `robot` leaves out, in cm: measured where
// docs/robot-behaviour.md › Measurements gives them, otherwise read
// off photos of the robot, or from drawings made for this project where
// a comment says so. So are the shapes and sizes below that have no name.
//
// The controller block: its lower part, between the motors, from
// `BODY_BOTTOM` above the floor, and the controller on top, whose lid
// curves up to the robot's height. The controller's corners, seen from
// above, are rounded to `radius`.
const BODY_BOTTOM = 4;
const CONTROLLER = { length: 14, width: 9.5, radius: 3.5 };
const LOWER_BODY = { length: 9, width: 6, height: 3.5 };
const MOTOR_DIAMETER = 4;
// How far each motor's centre is ahead of or behind the robot's.
const MOTOR_OFFSET = 3.45;
// The camera and the distance sensor, stacked on the front, are each
// `size` square across the front and `depth` deep, where the `robot`'s
// `camera` and `distance_sensor` say.
const FRONT_MODULE = { size: 3.4, depth: 2.4 };
// The distance sensor's beam: its colour, its line's radius and how opaque
// that is, and how opaque the wedge either side of it is.
const BEAM = { color: 0xe5484d, radius: 0.3, opacity: 0.6, wedgeOpacity: 0.22 };
// How far, in 0-255 steps of red, green and blue together, a screen's
// colour must be from the drawn screen's for the arrow to take it.
const ARROW_CONTRAST = 120;
// The light strips (docs/robot-behaviour.md › Lights), those on the front
// and back, `ends`, and those on the left and right, `sides`, under the
// ports: each one's length and height; how high its middle is; how far
// out from the robot's centre its middle is; and how far out its halo is.
// The ends' stand out past a look's decals. The sides' are inside the
// openings for the ports, their halos level with the openings' frames,
// which would hide them any further in.
const LIGHT_STRIPS = {
  ends: { length: 2.4, height: 0.3, y: 9.75, out: 7, haloOut: 7.21 },
  sides: { length: 6, height: 0.32, y: 8.5, out: 4, haloOut: 4.62 },
};
// How far each strip reaches either side of its middle, in and out; its
// colour, unlit; and lit, how wide its halo is round it, as bright as the
// strip is lit.
const LIGHT_STRIP = { halfDepth: 0.2, unlit: 0x2a2d32, glow: 1.6 };
// The halos' pictures, in pixels per cm.
const GLOW_PX_PER_CM = 24;

// The `robot`'s `model` that has an arm: `ARM_MODEL` in mecanum.py.
const ARM_MODEL = 'engineer';
// The Engineer's arm (ADR-0033), in cm, standing up as in the photos its
// parts' sizes are read off, against the wheels' measured size. Where its
// joints and its jaws are is the `robot`'s `arm`, `ArmShape` in
// simulation.py; `Robot.setArmAngles` turns its joints from there.
const ARM = {
  // The column the arm turns on, on the controller's top: its radius, the
  // height of the narrower collar at its foot, and how far the collar goes
  // down into the lid's opening, to stand on what's there.
  base: { radius: 2.2, collar: 1.3, sunk: 0.2 },
  // The bracket out of the front of the column, centred on it, to the
  // shoulder: its width along x, its height, and how far its top is
  // below the column's.
  bracket: { width: 1.4, height: 2.4, below: 0.3 },
  // The shoulder's and the elbow's servos, which turn about x: their
  // radius, the same for both.
  joint: { radius: 2.4 },
  // The shoulder's servo's length along x, on the bracket's right. Its
  // axis is level with the bracket's middle.
  shoulder: { length: 0.4 },
  // The elbow's servo's length along x, on the upper arm's left.
  elbow: { length: 3.4 },
  // The upper arm, on the shoulder's right, from the shoulder straight
  // up to the elbow: its width along x, and its depth along z between its
  // round ends, as wide as the joints.
  upperArm: { width: 2.3, depth: 4 },
  // The wrist, a block on top of the elbow's servo, centred on the
  // clamp, `above` the elbow's axis at its bottom: its width along x,
  // height, and depth along z, its corners seen from the front rounded
  // to `radius`.
  wrist: { width: 3.4, height: 6, depth: 4.4, above: 1.6, radius: 1.6 },
  // The clamp's two fingers, up from the wrist's top: how far apart they
  // are at the wrist and, closed, at their tips; how far their tips are
  // past the jaws' middles; and how far their feet go down into the wrist,
  // whose rounded top is lower there than in its middle.
  clamp: { apartBase: 2.4, apartTip: 1.65, past: 0.7, root: 0.8 },
  // Each jaw, inside a finger's tip, and wide enough to reach it.
  jaw: { width: 0.7, height: 2.2, depth: 1.3 },
  // Sides on its round parts.
  segments: 24,
};

// Rollers on each wheel, as on the robot.
const ROLLERS = 12;
// How far each wheel's outer face is set into the wheel, in cm: what
// stands on it no further out stays inside the robot's outline
// (ADR-0038).
const FACE_RECESS = 0.14;

// The cover on each side of a wheel, from a drawing of it made for this
// project: radii in mm. Its scallops, from their valleys to their tips;
// the opening in its outer plate; and on its outer face, the black
// ring's edge, the stripe's middle, and the grey ring's outer and inner
// edges.
const WHEEL_COVER = {
  valleys: 39.414, tips: 45.49, opening: 31.3,
  ring: 31.578, stripe: 29.441, grey: 27.304, centre: 18.311,
};
// The size the outer face is drawn at, but for the grey ring's inner
// edge, and the opening it covers, in shares of `WHEEL_COVER`'s.
const FACE_SCALE = 0.95;
// The print on the outer face reaches this far, in shares of its
// stripe's radius: room for the blocks that stand out from the stripe.
const PRINT_REACH = 1.05;
// The hole in each wheel's inner side, which the hub goes through: its
// radius, in cm.
const HUB_HOLE_RADIUS = 2;
// The camera's glass and lens, the same whatever the robot's colours.
const CAMERA_COLOURS = { glass: 0x303846, lens: 0x101327 };
// Sides on a flat ring or disc.
const RING_SEGMENTS = 24;

// Returns the material a part of the robot, or of a look, is made of,
// in `color`; `name` is one of `COLOURS`'.
export function partMaterial(name, color) {
  return new THREE.MeshStandardMaterial({ color, roughness: name === 'roller' ? 0.78 : 0.46 });
}

// Returns a robot's materials in `colours`, as `Robot` takes them, by
// `COLOURS`' names, and those made from them or the same on every robot.
function robotMaterials(colours) {
  const materials = Object.fromEntries(
    Object.entries({ ...COLOURS, ...colours }).map(([name, color]) => [name, partMaterial(name, color)]),
  );
  const { body, panel } = materials;
  // Made from the scheme's colours: the smoked lid from the body's, and
  // the screen from the panel's, a little lighter, so that what shows on
  // one shows on the other.
  materials.lid = new THREE.MeshStandardMaterial({
    color: body.color, roughness: 0.29, metalness: 0.18,
  });
  materials.screen = new THREE.MeshStandardMaterial({
    color: panel.color.clone().lerp(new THREE.Color(0xffffff), 0.055), roughness: 0.23,
  });
  materials.glass = new THREE.MeshStandardMaterial({
    color: CAMERA_COLOURS.glass, roughness: 0.18, metalness: 0.16,
  });
  materials.lens = new THREE.MeshStandardMaterial({
    color: CAMERA_COLOURS.lens, roughness: 0.12,
  });
  return materials;
}

// Geometries and textures more than one robot uses, which
// `Robot.dispose` leaves: kept for as long as the page is open.
const shared = new WeakSet();

// Has robots share `resource`, a geometry or a texture. Returns it.
export function share(resource) {
  shared.add(resource);
  return resource;
}

// A robot of each shape asked for, by the shape as JSON, never drawn.
const originals = new Map();

// Returns the robot of `shape` that the others of it are copies of. Its
// shapes take most of the time a robot takes to build, and the garage
// builds dozens each time a look changes.
function original(shape) {
  const key = JSON.stringify(shape);
  let robot = originals.get(key);
  if (!robot) {
    robot = Object.create(Robot.prototype);
    robot._materials = robotMaterials({});
    robot._build(shape);
    robot.object.traverse(({ isMesh, geometry, material }) => {
      if (!isMesh) return;
      share(geometry);
      if (material.map) share(material.map);
    });
    originals.set(key, robot);
  }
  return robot;
}

export class Robot {
  // `shape` is the `arena` event's `robot`; `colours` maps any of
  // `COLOURS`' names to a colour three.js reads, such as 0x62656b or
  // '#62656b'.
  constructor(shape, colours = {}) {
    this._materials = robotMaterials(colours);
    this._copy(original(shape));
  }

  // Builds the robot of `shape` from nothing, in `_materials`: what
  // `original` keeps, and every other robot is a copy of.
  _build(shape) {
    this.object = new THREE.Group();
    // Where a look's parts go, in cm in the robot's frame. `top`: the
    // controller's dark top, at height `y`, `width` across and `length`
    // long, centred at `z`. `name`: where a name on it goes, given as
    // `top` is, on a surface of `COLOURS`' colour `on`: the plain space
    // ahead of the dark top or, where an arm stands there, the dark top
    // behind the arm.
    // `controller`: the block round it. Its sides, seen from above,
    // are at their widest `width` across and `length` long, with corners
    // rounded to `radius`, at height `widest`, and slope in from there
    // down to `bottom` and up over the curved lid, whose opening for the
    // dark top is `openingWidth` across. `sides` and `lid` are the shapes
    // of their surfaces, for painting on: geometries in the robot's
    // frame, which are never drawn. The rim between them is in both.
    // `arms`: one for each motor's arm, in the order of `wheels`, each
    // `{ group, strip, backward }`. In `group`, the dark strip along the
    // arm's top, facing +y, runs along z from `strip.from` to `strip.to`,
    // `strip.width` across centred on x = 0, its corners rounded to
    // `strip.radius`, and nothing on it is higher than `strip.y`;
    // `backward`, -1 or 1, is the way along z towards the robot's back.
    // `motorCaps`: the round outer face of each motor's arm, in the order
    // of `wheels`, each `{ side, x, y, z, radius }`: `side` -1 for left
    // and 1 for right, the way it faces, and `x` just off what's on it.
    // `lights`: the light strips on the controller's front and back, from
    // height `bottom` to `top`, centred, `length` long.
    this.places = { arms: [], motorCaps: [] };
    // How high the robot reaches, in cm, its arm standing up: what a
    // look's label floats above.
    this.height = shape.height_cm;
    // The arm's joints, each a group that turns about its own origin, or
    // `null` without an arm.
    this._joints = null;
    // Where the clamp's jaws meet, an object that moves with them, its x
    // axis from one to the other, or `null` without an arm.
    this.jaws = null;
    // Its two fingers and jaws, for `setClamp`, or `null` without an arm.
    this._fingers = null;
    // The heading arrow's material, for `setScreenColour`, or `null` with
    // an arm, which stands in its place.
    this._arrow = null;
    // The light strips' materials, and their halos', by side.
    this._lights = {};
    this._halos = {};
    this._buildBody(shape);
    this._buildLights();
    this._buildFront(shape);
    if (shape.model === ARM_MODEL) this._buildArm(shape);
    // In the order of `Wheels` in simulation.py.
    const corners = [
      [-1, -1],
      [1, -1],
      [-1, 1],
      [1, 1],
    ];
    for (const [side, end] of corners) this._buildDrive(shape, side, end);
    // Each wheel's outer face: `group`, which a look may hide and draw
    // another face in place of, in the wheel's group so it turns with
    // it; `side`, -1 for left and 1 for right; `x`, where the face is in
    // the wheel's group; and `depth`, in cm, how far out from it a part
    // may stand.
    this.wheelFaces = [];
    // A look's label above the robot, or `null` for none.
    this.nameTag = null;
    // A look's parts that turn as the robot drives, each
    // `{ object, ratio, wheel }`: `setWheelAngles` turns `object` about its
    // own z axis to the angle of `wheels[wheel]`, or without `wheel` the
    // wheels' mean angle, times `ratio`.
    this.spinners = [];
    // The print on the wheels' faces, which the four share.
    this._wheelInk = this._materials.trim.clone();
    this._wheelInk.map = wheelPrintTexture();
    this._wheelInk.transparent = true;
    this._wheelInk.depthWrite = false;
    this.wheels = corners.map(([side, end]) => this._buildWheel(shape, side, end));
    this._mergeParts();
  }

  // Makes this a copy of `robot`, one `_build` built, in `_materials`:
  // with its shapes and textures, which the two share, and materials of
  // its own.
  _copy(robot) {
    const materials = new Map(
      Object.entries(robot._materials).map(([name, material]) => [material, this._materials[name]]),
    );
    const materialFor = (material) => {
      if (!materials.has(material)) materials.set(material, material.clone());
      return materials.get(material);
    };
    const copies = new Map();
    const copy = (object) => {
      const made = object.clone(false);
      if (made.isMesh) made.material = materialFor(object.material);
      copies.set(object, made);
      for (const child of object.children) made.add(copy(child));
      return made;
    };
    const copied = (object, of) => Object.fromEntries(
      Object.entries(object).map(([key, value]) => [key, of(value)]),
    );
    this.object = copy(robot.object);
    this.wheels = robot.wheels.map((wheel) => copies.get(wheel));
    this.wheelFaces = robot.wheelFaces.map((face) => ({ ...face, group: copies.get(face.group) }));
    this.places = {
      ...robot.places,
      arms: robot.places.arms.map((arm) => ({ ...arm, group: copies.get(arm.group) })),
    };
    this.nameTag = null;
    this.spinners = [];
    this.height = robot.height;
    this._joints = robot._joints?.map((joint) => copies.get(joint)) ?? null;
    this.jaws = robot.jaws && copies.get(robot.jaws);
    this._fingers = robot._fingers?.map((finger) => ({
      ...finger, finger: copies.get(finger.finger), jaw: copies.get(finger.jaw),
    })) ?? null;
    this._beam = copies.get(robot._beam);
    this._beamWedge = copies.get(robot._beamWedge);
    this._lights = copied(robot._lights, materialFor);
    this._halos = copied(robot._halos, materialFor);
    // In colours of the scheme's, but not among its materials.
    this._arrow = robot._arrow && materialFor(robot._arrow);
    this._arrow?.color.copy(this._materials.mark.color);
    this._wheelInk = materialFor(robot._wheelInk);
    this._wheelInk.color.copy(this._materials.trim.color);
  }

  // Draws the parts that share a material and never move apart as one
  // mesh, for fewer draw calls, each frame and again for its shadow. Not
  // `THREE.InstancedMesh` for the rollers, which would need shader
  // programs of its own.
  _mergeParts() {
    const shared = new Set(Object.values(this._materials));
    const faces = this.wheelFaces.map((face) => face.group);
    for (const face of faces) mergeMeshes(face, shared);
    for (const wheel of this.wheels) mergeMeshes(wheel, shared, faces);
    // Each of the arm's joints turns what's past it, and the clamp's
    // fingers and jaws move on their own.
    const clamp = this._fingers ? [this.jaws, ...this._fingers.map(({ finger }) => finger)] : [];
    const joints = this._joints ?? [];
    joints.forEach((joint, i) => mergeMeshes(joint, shared, [...joints.slice(i + 1), ...clamp]));
    mergeMeshes(this.object, shared, [...this.wheels, ...joints]);
  }

  // Places the robot's centre at scene `x`, `z`, facing `headingRad`
  // (positive turns left, as the arena's heading).
  setPose(x, z, headingRad) {
    this.object.position.set(x, 0, z);
    this.object.rotation.y = headingRad;
  }

  // Turns each wheel to `wheelDeg[i]`, in degrees from where it was
  // built, positive rolling the robot forward, as `Snapshot.wheel_deg`
  // in simulation.py, and each of `spinners` with them.
  setWheelAngles(wheelDeg) {
    wheelDeg.forEach((deg, i) => {
      // Rolling forward, towards -z, is a negative turn about x.
      this.wheels[i].rotation.x = -THREE.MathUtils.degToRad(deg);
    });
    if (this.spinners.length === 0) return;
    const meanDeg = wheelDeg.reduce((sum, deg) => sum + deg, 0) / wheelDeg.length;
    for (const { object, ratio, wheel } of this.spinners) {
      object.rotation.z = THREE.MathUtils.degToRad(wheelDeg[wheel] ?? meanDeg) * ratio;
    }
  }

  // Turns the arm's joints to `armDeg`, in degrees, as `Snapshot.arm_deg`
  // in simulation.py: joint 1 positive to the left; joint 2 from level,
  // pointing forward, and joint 3 from in line with the upper arm, both
  // positive upwards. Without an arm, does nothing.
  setArmAngles(armDeg) {
    if (!this._joints) return;
    const [turn, shoulder, elbow] = armDeg.map(THREE.MathUtils.degToRad);
    const [column, upperArm, wrist] = this._joints;
    column.rotation.y = turn;
    // Built standing up, at 90°.
    upperArm.rotation.x = shoulder - Math.PI / 2;
    wrist.rotation.x = elbow;
  }

  // Opens the clamp's jaws to `openCm` apart, as `Snapshot.clamp_cm` in
  // simulation.py. Without an arm, does nothing.
  setClamp(openCm) {
    if (!this._fingers) return;
    const { apartBase, apartTip } = ARM.clamp;
    for (const { side, finger, jaw, length } of this._fingers) {
      // How far out the finger's tip is from its foot on the wrist.
      const out = (openCm + apartTip - apartBase) / 2;
      finger.rotation.z = -side * Math.asin(out / length);
      // A little apart when closed: touching, their faces would flicker.
      jaw.position.x = side * (Math.max(openCm / 2, 0.03) + ARM.jaw.width / 2);
      // Back towards the wrist, as the tip goes.
      jaw.position.y = Math.sqrt(length ** 2 - out ** 2) - length;
    }
  }

  // Draws the distance sensor's beam `distanceCm` long and `halfDeg`
  // wide to either side, or none for a `distanceCm` of `null`.
  setDistance(distanceCm, halfDeg) {
    this._beam.visible = distanceCm !== null;
    if (distanceCm === null) return;
    const length = Math.max(distanceCm, 0.01);
    this._beam.scale.z = length;
    this._beamWedge.scale.x = length * Math.tan(THREE.MathUtils.degToRad(halfDeg));
  }

  // Lights each strip in `colours`, by side ('front', 'back', 'left' or
  // 'right'), as a colour three.js reads, such as '#62656b'; `null`
  // leaves them unlit.
  setLights(colours) {
    const unlit = new THREE.Color(LIGHT_STRIP.unlit);
    for (const [side, material] of Object.entries(this._lights)) {
      material.color.set(colours ? colours[side] : LIGHT_STRIP.unlit);
      // Added to what's behind it: the light alone, black when unlit.
      this._halos[side].color.copy(material.color).sub(unlit);
    }
  }

  // Draws the heading arrow in `colour`, the screen's background as a
  // colour three.js reads, such as '#0000ff'; or, for `null` or a colour
  // too near the drawn screen's to show on it, in its own. Without an
  // arrow, does nothing.
  setScreenColour(colour) {
    if (!this._arrow) return;
    const own = this._materials.mark.color;
    if (colour === null) {
      this._arrow.color.copy(own);
      return;
    }
    const wanted = new THREE.Color(colour);
    const [hex, topHex] = [wanted, this._materials.screen.color]
      .map((c) => c.getHex(THREE.SRGBColorSpace));
    const apart = Math.hypot(
      ...[16, 8, 0].map((shift) => ((hex >> shift) & 255) - ((topHex >> shift) & 255)),
    );
    this._arrow.color.copy(apart < ARROW_CONTRAST ? own : wanted);
  }

  // Frees the GPU memory of everything in `object`, a look's parts
  // included, but for what robots share (`share`).
  dispose() {
    const owned = new Set();
    this.object.traverse((object) => {
      // Sprites share one geometry, which stays.
      if (object.isMesh) owned.add(object.geometry);
      if (!object.isMesh && !object.isSprite) return;
      for (const material of [object.material].flat()) {
        owned.add(material);
        if (material.map) owned.add(material.map);
      }
    });
    for (const material of Object.values(this._materials)) owned.add(material);
    for (const resource of owned) if (!shared.has(resource)) resource.dispose();
  }

  _mesh(geometry, material, x, y, z) {
    const mesh = new THREE.Mesh(geometry, this._materials[material]);
    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return mesh;
  }

  // A flat ring of radii `inner` to `outer` at `x`, or a disc where
  // `inner` is 0, facing out to `side` (-1 for left, 1 for right).
  _ring(inner, outer, material, side, x, segments = RING_SEGMENTS) {
    const geometry = inner === 0
      ? new THREE.CircleGeometry(outer, segments)
      : new THREE.RingGeometry(inner, outer, segments);
    const ring = this._mesh(geometry, material, x, 0, 0);
    // The ring faces +z; turned to face out.
    ring.rotation.y = (side * Math.PI) / 2;
    ring.castShadow = false;
    return ring;
  }

  // A block `width` across and `length` long, from height `bottom` to
  // `top`, its upright edges rounded to `radius`, centred on x = 0 and
  // `z`. Returns its mesh.
  _layer(width, length, radius, bottom, top, material, z = 0) {
    const layer = this._mesh(
      roundedBlock(width, top - bottom, length, radius), material, 0, (bottom + top) / 2, z,
    );
    this.object.add(layer);
    return layer;
  }

  _buildBody(shape) {
    const lowerTop = BODY_BOTTOM + LOWER_BODY.height;
    this.object.add(this._mesh(
      roundedBlock(LOWER_BODY.width, LOWER_BODY.height, LOWER_BODY.length, 1.5, { bevel: 0.42 }),
      'body', 0, (BODY_BOTTOM + lowerTop) / 2, 0,
    ));
    // Inside the shell, seen through its openings, but for `band`, which
    // is over the ports.
    this._layer(6.24, 10.8, 2, lowerTop, 10.52, 'panel');
    this._layer(8.7, 11.42, 2.1, 7.32, 7.87, 'dark');
    this._layer(8.34, 11.22, 1.58, 5.46, 7.62, 'dark');
    const band = this._layer(9.3, 13.72, 3.36, 9.97, 10.64, 'body');

    const { width, length, radius } = CONTROLLER;
    const top = shape.height_cm;
    // Where the shell's openings end and its rim starts, and where it's
    // widest.
    const rimBottom = 10.05;
    const widest = 10.52;
    const shell = this._mesh(shellGeometry([
      [7.9, 13.06, 2.85, lowerTop],
      [8.55, 13.2, 3.05, 7.95],
      [9.44, 13.9, 3.45, rimBottom],
      [width, length, radius, widest],
      [9.44, 13.94, 3.45, 10.88],
      [8.98, 13.72, 3.44, 11.05],
      [8.62, 13.46, 3.45, 11.12],
    ], rimBottom), 'body', 0, 0, 0);
    this.object.add(shell);
    const openingWidth = 7.19;
    const lid = this._mesh(lidGeometry([
      [8.69, 13.46, 3.52, 11.03],
      [8.76, 13.5, 3.58, 11.39],
      [8.63, 13.28, 3.41, 11.57],
      [8.35, 12.96, 3.16, 11.76],
      [8.02, 12.46, 2.97, 11.91],
      [7.56, 11.92, 2.54, top],
      [openingWidth, 11.58, 2.12, top - 0.02],
      [6.98, 11.4, 1.78, top - 0.14],
      [6.97, 11.38, 1.78, top - 0.35],
    ]), 'lid', 0, 0, 0);
    this.object.add(lid);
    // The floor of the lid's opening, just under the opening's lower
    // edge: any higher, its corners would show through the lid.
    this._layer(7.57, 11.93, 2.6, 11.1, top - 0.36, 'panel');
    this._buildTop(shape);

    const sides = [band, ...this._buildPorts(7.7)];
    for (const end of [-1, 1]) {
      sides.push(this._buildEndFace(end));
      for (const side of [-1, 1]) {
        this.object.add(this._mesh(
          roundedBlock(2.62, 1.05, 1.92, 0.68), 'body', side * 3.61, 5.56, end * 4.82,
        ));
      }
    }
    // The tab on the back.
    this.object.add(this._mesh(
      roundedBlock(2.37, 0.27, 0.59, 0.18).rotateX(Math.PI / 2), 'body', 0, 11.19, 6.98,
    ));

    const baked = (mesh) => bakedGeometry(mesh, this.object);
    const rim = baked(shell);
    this.places.controller = {
      bottom: lowerTop,
      widest,
      width,
      length,
      radius,
      openingWidth,
      sides: [rim, ...sides.map(baked)],
      lid: [rim, baked(lid)],
    };
  }

  // What's in the lid's opening, up to the robot's height: the dark panel
  // with the screen in it, in a frame with a tab in front, and, without
  // an arm, the arrow.
  _buildTop(shape) {
    const top = shape.height_cm;
    const panelZ = 0.88;
    const panel = { width: 6.46, length: 7.42 };
    const bezel = new THREE.Shape();
    bezel.moveTo(-1.57, 5.25);
    bezel.lineTo(1.57, 5.25);
    bezel.quadraticCurveTo(2.47, 5.25, 2.47, 4.24);
    bezel.bezierCurveTo(2.47, 2.42, 3.32, 3.1, 3.32, 1.58);
    bezel.lineTo(3.32, -3.42);
    bezel.quadraticCurveTo(3.32, -4.72, 1.96, -4.72);
    bezel.lineTo(-1.96, -4.72);
    bezel.quadraticCurveTo(-3.32, -4.72, -3.32, -3.42);
    bezel.lineTo(-3.32, 1.58);
    bezel.bezierCurveTo(-3.32, 3.1, -2.47, 2.42, -2.47, 4.24);
    bezel.quadraticCurveTo(-2.47, 5.25, -1.57, 5.25);
    this.object.add(this._mesh(new THREE.ExtrudeGeometry(bezel, {
      depth: 0.2, bevelSize: 0.09, bevelThickness: 0.08, bevelSegments: 1, curveSegments: 2,
    }).rotateX(-Math.PI / 2), 'body', 0, top - 0.405, 0));
    this._layer(panel.width, panel.length, 1.12, top - 0.22, top - 0.09, 'panel', panelZ);
    // As measured (docs/robot-behaviour.md › Screen).
    const screen = { width: 4, length: 5 };
    this._layer(screen.width, screen.length, 0.1, top - 0.12, top - 0.067, 'screen', panelZ);
    // Dots on the panel, either side of the screen and behind it.
    for (const [x, z] of [[-2.85, 0], [2.85, 0], [0, 4.1]]) {
      this.object.add(this._mesh(
        new THREE.CylinderGeometry(0.065, 0.065, 0.04, 12), 'lens', x, top - 0.092, z,
      ));
    }

    // An arrow on the top, pointing forward, to show the heading from
    // above. The robot has none. The Engineer's arm stands where its
    // point would be, and shows the heading itself.
    if (shape.model !== ARM_MODEL) {
      const arrow = new THREE.Shape();
      arrow.moveTo(0, 2.4);
      arrow.lineTo(1.85, -0.8);
      arrow.lineTo(0, 0);
      arrow.lineTo(-1.85, -0.8);
      arrow.closePath();
      const arrowMesh = this._mesh(new THREE.ShapeGeometry(arrow), 'mark', 0, top - 0.04, panelZ);
      // Its own, for `setScreenColour`.
      arrowMesh.material = this._materials.mark.clone();
      this._arrow = arrowMesh.material;
      // The shape is drawn in x, y, facing +z; laid flat facing up, its +y
      // points forward.
      arrowMesh.rotation.x = -Math.PI / 2;
      arrowMesh.castShadow = false;
      this.object.add(arrowMesh);
    }

    this.places.top = {
      y: top,
      z: panelZ,
      width: panel.width,
      length: panel.length,
    };
    this.places.name = shape.model === ARM_MODEL
      ? { y: top - 0.06, z: 2.6, width: 4.9, length: 1.9, on: 'panel' }
      : { y: top - 0.1, z: -4, width: 4.9, length: 1.9, on: 'body' };
  }

  // The ports on the left and right, each side's behind an opening
  // `length` long in a frame. Returns the frames' meshes.
  _buildPorts(length) {
    // Rounded at the edges seen from the side.
    const block = (long, height, depth, radius, options) =>
      roundedBlock(long, depth, height, radius, options)
        .rotateX(Math.PI / 2).rotateY(Math.PI / 2);
    return [-1, 1].map((side) => {
      // 9 cm long at most: the ends of a longer one would stand out of
      // the shell's rounded corners.
      const opening = roundedOutline(length, 2.32, 0.72);
      const frame = this._mesh(
        block(9, 3.32, 1.02, 1.05, { opening }), 'body', side * 4.06, 8.92, 0,
      );
      this.object.add(frame);
      this.object.add(this._mesh(block(6.84, 1.19, 0.45, 0.4), 'dark', side * 3.23, 9.42, 0));
      for (const z of [-2.25, -0.75, 0.75, 2.25]) {
        this.object.add(this._mesh(block(1.14, 0.6, 0.12, 0.25), 'panel', side * 3.46, 9.38, z));
      }
      return frame;
    });
  }

  // A strip on each side of the controller block, glowing in its own
  // colour whatever the lighting.
  _buildLights() {
    const { halfDepth, glow } = LIGHT_STRIP;
    const { ends } = LIGHT_STRIPS;
    this.places.lights = {
      bottom: ends.y - ends.height / 2,
      top: ends.y + ends.height / 2,
      length: ends.length,
    };
    // Each side's strip, and the turn about y from facing the back to
    // facing out.
    const strips = {
      front: [ends, Math.PI],
      back: [ends, 0],
      left: [LIGHT_STRIPS.sides, -Math.PI / 2],
      right: [LIGHT_STRIPS.sides, Math.PI / 2],
    };
    for (const [side, [{ length, height, y, out, haloOut }, turn]] of Object.entries(strips)) {
      const place = (part, distance) => {
        part.rotation.y = turn;
        part.position.set(Math.sin(turn) * distance, y, Math.cos(turn) * distance);
        this.object.add(part);
      };
      const material = new THREE.MeshBasicMaterial({ color: LIGHT_STRIP.unlit });
      place(new THREE.Mesh(new THREE.BoxGeometry(length, height, 2 * halfDepth), material), out);
      this._lights[side] = material;

      // The halo, flat, facing out.
      const halo = new THREE.MeshBasicMaterial({
        map: glowTexture(length, height, glow),
        color: 0x000000,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      place(new THREE.Mesh(
        new THREE.PlaneGeometry(length + 2 * glow, height + 2 * glow),
        halo,
      ), haloOut);
      this._halos[side] = halo;
    }
  }

  // The dark face on the controller block's front (`end` -1) or back
  // (1), with a window in it and a round hole, over a bumper. Returns
  // the mesh of the face alone.
  _buildEndFace(end) {
    const group = new THREE.Group();
    group.rotateY(end < 0 ? Math.PI : 0);
    this.object.add(group);
    // From `top` the face slopes in by `recess` down to `seam`, where the
    // bumper starts, which flares out again.
    const top = 10.13;
    const seam = 5.69;
    const recess = 1;
    const slope = recess / (top - seam);
    const inset = (y) => (top - y) * slope;
    // Cut away round the hole, which the seam runs across.
    const bumper = new THREE.Shape();
    bumper.moveTo(-2.65, 0);
    bumper.lineTo(-1.56, 0);
    bumper.absarc(0, 0, 1.56, Math.PI, 2 * Math.PI);
    bumper.lineTo(2.65, 0);
    bumper.quadraticCurveTo(2.65, -1.77, 1.36, -1.77);
    bumper.lineTo(-1.36, -1.77);
    bumper.quadraticCurveTo(-2.65, -1.77, -2.65, 0);
    const bumperGeometry = new THREE.ExtrudeGeometry(bumper, {
      depth: 1.36, bevelSize: 0.1, bevelThickness: 0.1, bevelSegments: 1, curveSegments: 3,
    });
    // Sheared, not turned, so its top edge stays on the seam.
    bumperGeometry.applyMatrix4(new THREE.Matrix4().makeShear(0, 0, 0, -0.28, 0, 0));
    group.add(this._mesh(bumperGeometry, 'body', 0, seam, 5.49 - recess));
    const outline = roundedOutline(5.66, 6.06, 1.32);
    outline.holes.push(roundedOutline(3.97, 1.53, 0.52, 1.06));
    const hole = new THREE.Path();
    hole.absarc(0, -1.31, 1.38, 0, Math.PI * 2);
    // As points: `curveSegments` below is too few for a whole circle.
    outline.holes.push(new THREE.Path(hole.getPoints(10)));
    // Sheared, not turned, so its openings still go straight back, to the
    // upright parts behind them.
    const faceGeometry = new THREE.ExtrudeGeometry(outline, {
      depth: 1.08, bevelSize: 0.1, bevelThickness: 0.1, bevelSegments: 1, curveSegments: 2,
    });
    faceGeometry.applyMatrix4(new THREE.Matrix4().makeShear(0, 0, 0, slope, 0, 0));
    const face = this._mesh(faceGeometry, 'dark', 0, 7.1, 5.77 - inset(7.1));
    group.add(face);
    group.add(this._mesh(
      roundedBlock(5.04, 1.44, 5.42, 1.28).rotateX(Math.PI / 2),
      'panel', 0, 7.1, 5 - inset(7.1),
    ));
    group.add(this._mesh(
      new THREE.CylinderGeometry(1.36, 1.36, 1.07, 16).rotateX(Math.PI / 2),
      'panel', 0, 5.79, 6.14 - recess,
    ));
    group.add(this._mesh(
      roundedBlock(4.2, 0.24, 1.72, 0.51).rotateX(Math.PI / 2),
      'panel', 0, 8.16, 6.49 - inset(8.16),
    ));
    return face;
  }

  // The camera and the distance sensor on the front, and the sensor's
  // beam.
  _buildFront(shape) {
    const { size, depth } = FRONT_MODULE;
    const front = shape.distance_sensor.ahead_cm;
    const z = -front + depth / 2;
    // Rounded at the edges seen from the front.
    const block = (width, height, length, radius) =>
      roundedBlock(width, length, height, radius).rotateX(Math.PI / 2);
    const cameraY = shape.camera.height_cm;
    const sensorY = shape.distance_sensor.height_cm;
    // Faces here at the same depth would flicker, the GPU unable to tell
    // which is nearer: from the back, each module's body, the camera's
    // plate, then its rings, each a little ahead of the last.
    const setBack = 0.2;
    for (const y of [cameraY, sensorY]) {
      this.object.add(this._mesh(
        block(size - 0.04, size - 0.04, depth - setBack, 0.7), 'body', 0, y, z + setBack / 2,
      ));
    }
    const opening = roundedOutline(2.79, 2.79, 0.48);
    const frame = roundedBlock(size, 0.39, size, 0.72, { opening }).rotateX(Math.PI / 2);
    this.object.add(this._mesh(frame, 'accent', 0, cameraY, -front + 0.13));
    this.object.add(this._mesh(block(size, size, 0.38, 0.7), 'accent', 0, sensorY, -front + 0.17));
    this.object.add(this._mesh(block(3.08, 3.08, 0.15, 0.57), 'accent', 0, sensorY, -front + 0.01));
    const bridgeY = (cameraY + sensorY) / 2;
    // The modules' mount: a hinge across the controller block's front, and
    // a fork from it to between them.
    const pivotZ = -7.12;
    const pin = (radius, length) =>
      new THREE.CylinderGeometry(radius, radius, length, 12).rotateZ(Math.PI / 2);
    this.object.add(this._mesh(block(1.32, 1.24, 1.52, 0.32), 'dark', 0, bridgeY, pivotZ + 0.72));
    this.object.add(this._mesh(pin(0.72, 1.54), 'body', 0, bridgeY, pivotZ));
    for (const side of [-1, 1]) {
      const x = side * 0.89;
      const tip = z - 0.76;
      this.object.add(this._mesh(
        block(0.24, 1.34, pivotZ - tip, 0.1), 'dark', x, bridgeY, (pivotZ + tip) / 2,
      ));
      this.object.add(this._mesh(pin(0.74, 0.25), 'dark', x, bridgeY, pivotZ));
      this.object.add(this._mesh(pin(0.43, 0.04), 'panel', side * 1.02, bridgeY, pivotZ));
    }
    this.object.add(this._mesh(block(1.85, 1.6, 1.2, 0.2), 'panel', 0, bridgeY, z));
    for (const dy of [-0.33, 0, 0.33]) {
      this.object.add(this._mesh(block(1.8, 0.12, 0.24, 0.05), 'body', 0, bridgeY + dy, z - 0.65));
    }
    this.object.add(this._mesh(block(2.85, 2.85, 0.12, 0.48), 'panel', 0, cameraY, -front + 0.2));
    for (const [radius, offset, material] of [
      [1.02, 0.23, 'dark'], [0.91, 0.2, 'panel'], [0.79, 0.17, 'dark'],
      [0.68, 0.14, 'panel'], [0.48, 0.11, 'glass'], [0.24, 0.08, 'lens'],
    ]) {
      const ring = new THREE.CylinderGeometry(radius, radius, 0.26, 16).rotateX(Math.PI / 2);
      this.object.add(this._mesh(ring, material, 0, cameraY, -front + offset));
    }
    this.object.add(this._mesh(
      new THREE.SphereGeometry(0.045, 8, 4), 'mark', 0.09, cameraY + 0.11, -front - 0.055,
    ));
    this.object.add(this._mesh(block(1.17, 0.7, 0.08, 0.12), 'panel', 0, sensorY, -front - 0.06));

    // The beam: 1 cm long, ahead of the sensor's face, its line and,
    // level with it, a wedge 1 cm wide to either side at its end, until
    // `setDistance` stretches them.
    const beamGeometry = new THREE.CylinderGeometry(BEAM.radius, BEAM.radius, 1, 8)
      .rotateX(Math.PI / 2)
      .translate(0, 0, -0.5);
    const wedgeGeometry = new THREE.BufferGeometry().setAttribute(
      'position', new THREE.Float32BufferAttribute([0, 0, 0, 1, 0, -1, -1, 0, -1], 3),
    );
    this._beamWedge = new THREE.Mesh(wedgeGeometry, new THREE.MeshBasicMaterial({
      color: BEAM.color, transparent: true, opacity: BEAM.wedgeOpacity,
      side: THREE.DoubleSide, depthWrite: false,
    }));
    this._beam = new THREE.Group();
    this._beam.add(new THREE.Mesh(beamGeometry, new THREE.MeshBasicMaterial({
      color: BEAM.color, transparent: true, opacity: BEAM.opacity,
    })), this._beamWedge);
    this._beam.position.set(0, sensorY, -front - 0.1);
    this._beam.visible = false;
    this.object.add(this._beam);
  }

  // The Engineer's arm, as `ARM` gives it: a column on the controller's
  // top, a bracket out to the shoulder, the upper arm up to the elbow,
  // the wrist, and the clamp's fingers at the top. Each part is in the
  // group of the last joint that moves it.
  _buildArm(shape) {
    const { base, bracket, joint, shoulder, elbow, upperArm, wrist, clamp, jaw } = ARM;
    const baseZ = -shape.arm.column_ahead_cm;
    const shoulderZ = -shape.arm.shoulder_ahead_cm;
    // Adds to `parent` a joint turning about the point `x`, `y`, `z`.
    // Returns the group that turns, and the group in it for its parts,
    // which are placed in the robot's frame, with the arm standing up.
    const jointAt = (parent, x, y, z) => {
      const turning = new THREE.Group();
      turning.position.set(x, y, z);
      const parts = new THREE.Group();
      parts.position.set(-x, -y, -z);
      turning.add(parts);
      parent.add(turning);
      return { turning, parts };
    };
    // Round parts turning about x, built around y, then turned.
    const across = (radius, length, material, x, y, z) => {
      const mesh = this._mesh(
        new THREE.CylinderGeometry(radius, radius, length, ARM.segments), material, x, y, z,
      );
      mesh.rotation.z = Math.PI / 2;
      return mesh;
    };
    // An accent-coloured ring of `radius` on a face at `x`, facing out to
    // `side`.
    const ring = (radius, side, x, y) => {
      const mesh = this._ring(radius * 0.45, radius * 0.7, 'accent', side, 0);
      mesh.position.set(x + side * 0.02, y, shoulderZ);
      return mesh;
    };

    // The column: a dark collar at its foot, under the body.
    const foot = shape.height_cm;
    const shoulderY = shape.arm.shoulder_height_cm;
    const columnTop = shoulderY + bracket.height / 2 + bracket.below;
    const elbowY = shoulderY + shape.arm.upper_arm_cm;
    const { turning: column, parts: onColumn } = jointAt(this.object, 0, foot, baseZ);
    const { turning: upper, parts: onUpper } = jointAt(onColumn, 0, shoulderY, shoulderZ);
    const { turning: end, parts: onEnd } = jointAt(onUpper, 0, elbowY, shoulderZ);
    this._joints = [column, upper, end];
    const collarRadius = base.radius - 0.3;
    this.object.add(this._mesh(
      new THREE.CylinderGeometry(
        collarRadius, collarRadius, base.collar + base.sunk, ARM.segments,
      ),
      'dark', 0, foot + (base.collar - base.sunk) / 2, baseZ,
    ));
    onColumn.add(this._mesh(
      new THREE.CylinderGeometry(
        base.radius, base.radius, columnTop - foot - base.collar, ARM.segments,
      ),
      'body', 0, (foot + base.collar + columnTop) / 2, baseZ,
    ));

    // The bracket, from inside the column, centred on it, out of its
    // front to a round end on the shoulder's axis, as big as the joint.
    // Its top is set below the column's: level, the two would flicker,
    // the GPU unable to tell which is nearer.
    onColumn.add(this._mesh(
      new THREE.BoxGeometry(bracket.width, bracket.height, baseZ - shoulderZ),
      'body', 0, shoulderY, (baseZ + shoulderZ) / 2,
    ));
    onColumn.add(across(joint.radius, bracket.width, 'body', 0, shoulderY, shoulderZ));

    // Along x, from the bracket: the shoulder's servo, then the upper
    // arm, its round ends on the shoulder's and elbow's axes, and the
    // elbow's servo on its left, under the wrist. The shoulder's accent
    // ring is on the upper arm's outer face, the elbow's on its servo's
    // left face.
    const linkLeft = bracket.width / 2 + shoulder.length;
    const linkX = linkLeft + upperArm.width / 2;
    const elbowX = linkLeft - elbow.length / 2;
    const clampX = shape.arm.clamp_right_cm;
    const midY = (shoulderY + elbowY) / 2;
    onColumn.add(across(
      joint.radius, shoulder.length, 'body', linkLeft - shoulder.length / 2, shoulderY, shoulderZ,
    ));
    onEnd.add(across(joint.radius, elbow.length, 'body', elbowX, elbowY, shoulderZ));
    for (const y of [shoulderY, elbowY]) {
      onUpper.add(across(joint.radius, upperArm.width, 'body', linkX, y, shoulderZ));
    }
    onUpper.add(ring(joint.radius, 1, linkX + upperArm.width / 2, shoulderY));
    onEnd.add(ring(joint.radius, -1, linkLeft - elbow.length, elbowY));
    onUpper.add(this._mesh(
      new THREE.BoxGeometry(upperArm.width, elbowY - shoulderY, upperArm.depth),
      'body', linkX, midY, shoulderZ,
    ));
    // The opening through the upper arm, between its round ends, drawn
    // as a dark slot on its outer face; and an accent-coloured line down
    // its front.
    const between = elbowY - shoulderY - 2 * joint.radius;
    onUpper.add(this._mesh(
      new THREE.BoxGeometry(0.1, between + 0.6, upperArm.depth * 0.4),
      'panel', linkX + upperArm.width / 2 + 0.05, midY, shoulderZ,
    ));
    onUpper.add(this._mesh(
      new THREE.BoxGeometry(0.4, between + 1.6, 0.1),
      'accent', linkX, midY, shoulderZ - upperArm.depth / 2 - 0.05,
    ));

    // The wrist, its corners seen from the front rounded, with a dark
    // panel on its front.
    const wristBottom = elbowY + wrist.above;
    const wristTop = wristBottom + wrist.height;
    onEnd.add(this._mesh(
      roundedBlock(wrist.width, wrist.depth, wrist.height, wrist.radius).rotateX(Math.PI / 2),
      'body', clampX, (wristBottom + wristTop) / 2, shoulderZ,
    ));
    onEnd.add(this._mesh(
      roundedBlock(wrist.width - 1.6, 0.2, wrist.height * 0.4, 0.5).rotateX(Math.PI / 2),
      'panel', clampX, wristBottom + wrist.height * 0.4, shoulderZ - wrist.depth / 2 - 0.1,
    ));

    // The clamp, centred on the wrist: two dark fingers, each turning
    // about its foot on the wrist, and the accent-coloured jaws at their
    // tips, which `setClamp` moves.
    this.jaws = new THREE.Group();
    this.jaws.position.set(clampX, elbowY + shape.arm.forearm_cm, shoulderZ);
    onEnd.add(this.jaws);
    const length = this.jaws.position.y + clamp.past - wristTop;
    this._fingers = [-1, 1].map((side) => {
      const finger = new THREE.Group();
      finger.position.set(clampX + (side * clamp.apartBase) / 2, wristTop, shoulderZ);
      finger.add(this._mesh(
        new THREE.BoxGeometry(0.35, length + clamp.root, 1.1),
        'dark', 0, (length - clamp.root) / 2, 0,
      ));
      onEnd.add(finger);
      const jawMesh = this._mesh(
        new THREE.BoxGeometry(jaw.width, jaw.height, jaw.depth), 'accent', 0, 0, 0,
      );
      this.jaws.add(jawMesh);
      return { side, finger, jaw: jawMesh, length };
    });
    this.setClamp(0);
    this.height = wristTop + length;
  }

  // The motor beside the body that drives a wheel, the arm from it down
  // to the wheel, and the hub the wheel turns on; `side` and `end` as
  // `_buildWheel`'s.
  _buildDrive(shape, side, end) {
    const radius = MOTOR_DIAMETER / 2;
    const motorY = BODY_BOTTOM + radius + 0.5;
    const motorZ = end * MOTOR_OFFSET;
    // The arm runs just inside the wheel.
    const armWidth = 2.25;
    const armOuter = (shape.track_cm - shape.wheel_width_cm) / 2 - 0.3;
    const armX = side * (armOuter - armWidth / 2);
    // How much further out than the rest of the arm its end over the
    // motor is.
    const overhang = 1.22;
    this._buildMotor(side, motorY, motorZ, {
      inner: armOuter - armWidth, outer: armOuter + overhang,
    });

    // The arm, from the motor's centre down to the wheel's axle and a
    // little past it. `toward` turns the arm's +z towards the robot's
    // end, keeping its +y up; `slope` tilts it down to the axle.
    const axleY = shape.wheel_diameter_cm / 2;
    const axleZ = (end * shape.wheelbase_cm) / 2;
    const run = Math.abs(axleZ - motorZ);
    const drop = motorY - axleY;
    const span = Math.hypot(run, drop);
    const length = span + 1.65;
    this._buildHub(shape, side, armOuter, axleY, axleZ);
    const toward = new THREE.Group();
    toward.position.set(armX, motorY, motorZ);
    toward.rotation.y = end < 0 ? Math.PI : 0;
    const slope = new THREE.Group();
    slope.rotation.x = Math.atan2(drop, run);
    toward.add(slope);
    // Two rails, one over the other, with a gap between them.
    const thickness = 3.55;
    const rail = 0.59;
    const railShape = armRail(armWidth, rail, span, overhang);
    for (const sign of [-1, 1]) {
      const beam = this._mesh(railShape, 'body', 0, sign * (thickness - rail) / 2, span / 2);
      // Mirrored where need be, for its overhang to be on the outside.
      beam.scale.x = side * end;
      slope.add(beam);
    }
    const axleEnd = this._mesh(roundEnd(thickness / 2, armWidth, 0.2), 'body', 0, 0, span);
    axleEnd.rotation.z = Math.PI / 2;
    slope.add(axleEnd);
    // The slot in the arm's tip.
    for (const [width, height, offset, material] of [
      [1.28, 2.05, 0, 'dark'], [1, 1.78, 0.04, 'panel'], [0.24, 0.95, 0.06, 'body'],
    ]) {
      const slot = roundedBlock(width, 0.36, height, width / 2 - 0.01);
      slope.add(this._mesh(
        slot.rotateX(Math.PI / 2), material, 0, 0, span + thickness / 2 - 0.08 + offset,
      ));
    }
    // A dark strip along its top, with an accent-coloured line down the
    // middle.
    const stripFrom = 0.08;
    const stripLength = length * 0.62;
    const stripWidth = armWidth - 0.88;
    const stripRadius = 0.5;
    slope.add(this._mesh(
      roundedBlock(stripWidth, 0.48, stripLength, stripRadius),
      'dark', 0, thickness / 2, stripFrom + stripLength / 2,
    ));
    const lineHeight = 0.09;
    slope.add(this._mesh(
      roundedBlock(0.32, lineHeight, stripLength * 0.88, 0.15),
      'accent', 0, thickness / 2 + 0.18 + lineHeight / 2, stripFrom + stripLength / 2,
    ));
    this.object.add(toward);
    this.places.arms.push({
      group: slope,
      strip: {
        from: stripFrom,
        to: stripFrom + stripLength,
        width: stripWidth,
        radius: stripRadius,
        y: thickness / 2 + 0.18 + lineHeight,
      },
      backward: end,
    });
  }

  // The motor on `side`, its axis at height `y` and `z`: its shaft from
  // the body, and the arm's round end over it, from `reach.inner` to
  // `reach.outer` cm out from the robot's middle, with rings on its outer
  // face.
  _buildMotor(side, y, z, reach) {
    const radius = MOTOR_DIAMETER / 2;
    // Round parts are built around y, then turned to the motor's axis, x.
    const axial = (geometry, material, x) => {
      const mesh = this._mesh(geometry, material, x, y, z);
      mesh.rotation.z = Math.PI / 2;
      this.object.add(mesh);
    };
    const shaftInner = LOWER_BODY.width / 2 - 0.65;
    axial(
      new THREE.CylinderGeometry(0.61, 0.61, reach.inner - shaftInner + 0.12, 16, 1, true),
      'body', (side * (shaftInner + reach.inner)) / 2,
    );
    const bevel = 0.22;
    axial(
      roundEnd(radius, reach.outer - reach.inner, bevel),
      'body', (side * (reach.inner + reach.outer)) / 2,
    );
    for (const [inner, outer, offset, material] of [
      [0, 1.74, 0.02, 'panel'], [1.47, 1.55, 0.04, 'body'],
      [1.08, 1.23, 0.04, 'accent'], [0.44, 0.55, 0.04, 'accent'],
    ]) {
      const ring = this._ring(inner, outer, material, side, 0);
      ring.position.set(side * (reach.outer + offset), y, z);
      this.object.add(ring);
    }
    this.places.motorCaps.push({
      side, x: side * (reach.outer + 0.04), y, z, radius: radius - bevel,
    });
    // The accent-coloured band round it.
    axial(
      new THREE.CylinderGeometry(radius + 0.015, radius + 0.015, 0.24, 16),
      'accent', side * (reach.inner + 1.125),
    );
  }

  // The hub a wheel on `side` turns on, its axle at height `y` and `z`: in
  // steps from the arm, whose outer side is `armOuter` cm out from the
  // robot's middle, to short of the wheel's outer face.
  _buildHub(shape, side, armOuter, y, z) {
    const seat = (shape.track_cm + shape.wheel_width_cm) / 2 - 0.5;
    const shoulder = armOuter + (seat - armOuter) * 0.45;
    for (const [inner, outer, r, material] of [
      [armOuter - 0.1, armOuter + 0.33, 1.72, 'dark'],
      [armOuter + 0.33, shoulder, 1.75, 'body'],
      [shoulder, seat - 0.6, 1.71, 'dark'],
      [seat - 0.6, seat - 0.4, 1.56, 'panel'],
    ]) {
      const step = this._mesh(
        new THREE.CylinderGeometry(r, r, outer - inner, 12),
        material, side * (inner + outer) / 2, y, z,
      );
      step.rotation.z = Math.PI / 2;
      this.object.add(step);
    }
  }

  // `side` is -1 for left and 1 for right; `end` is -1 for front and 1
  // for back. Returns the group that turns as the wheel rolls.
  _buildWheel(shape, side, end) {
    const radius = shape.wheel_diameter_cm / 2;
    const width = shape.wheel_width_cm;
    const wheel = new THREE.Group();
    wheel.position.set(
      (side * shape.track_cm) / 2,
      radius,
      (end * shape.wheelbase_cm) / 2,
    );
    // Round parts here are built around y, then turned to the axle, x.
    const axial = (mesh) => {
      mesh.rotation.z = Math.PI / 2;
      wheel.add(mesh);
    };

    // The covers' scallops line up across the wheel, but turned by one, a
    // `pitch`, as far as a roller's axle gets round it at its tilt: each
    // roller ends in a scallop on both sides.
    const pitch = 2 * Math.PI / ROLLERS;
    const tilt = -side * end * Math.PI / 4;
    const rollerAxis = radius - 0.65;
    const edge = width / 2 - FACE_RECESS;
    const seatX = rollerAxis * Math.tan(pitch / 2) / Math.abs(Math.tan(tilt));
    const plateWidth = edge - seatX;
    const offset = side * Math.sign(tilt) * pitch / 2;
    const faceX = side * edge;
    axial(this._mesh(
      new THREE.CylinderGeometry(radius * 0.6, radius * 0.6, 2 * seatX + plateWidth, 16, 1, true),
      'dark', 0, 0, 0,
    ));
    for (const plateSide of [-1, 1]) {
      wheel.add(this._mesh(
        wheelPlate(radius, edge, seatX, plateSide, offset, side), 'body', 0, 0, 0,
      ));
    }
    // The wall of the hole for the hub, turned to face in.
    const hole = new THREE.CylinderGeometry(
      HUB_HOLE_RADIUS, HUB_HOLE_RADIUS, plateWidth, 16, 1, true,
    );
    hole.scale(-1, 1, 1);
    hole.computeVertexNormals();
    axial(this._mesh(hole, 'body', -side * (edge - plateWidth / 2), 0, 0));
    const faceGroup = new THREE.Group();
    const coverCm = coverScale(radius);
    const faceCm = coverCm * FACE_SCALE;
    const { ring, grey, centre } = WHEEL_COVER;
    faceGroup.add(this._ring(0, faceCm * ring, 'panel', side, faceX + side * 0.01, 72));
    faceGroup.add(this._ring(
      coverCm * centre, faceCm * grey, 'dark', side, faceX + side * 0.03, 72,
    ));
    const size = faceCm * WHEEL_COVER.stripe * 2 * PRINT_REACH;
    const stripe = new THREE.Mesh(new THREE.PlaneGeometry(size, size), this._wheelInk);
    stripe.rotation.y = side * Math.PI / 2;
    stripe.position.x = faceX + side * 0.04;
    stripe.receiveShadow = true;
    faceGroup.add(stripe);
    // The bar across the face, and a dot in its middle.
    faceGroup.add(this._mesh(
      roundedBlock(0.46, 0.12, radius * 1.21 * FACE_SCALE, 0.16)
        .rotateX(Math.PI / 2).rotateY(Math.PI / 2),
      'body', faceX + side * 0.07, 0, 0,
    ));
    faceGroup.add(this._mesh(
      new THREE.CircleGeometry(0.065, 8).rotateY(side * Math.PI / 2),
      'mark', faceX + side * 0.135, 0, 0,
    ));
    wheel.add(faceGroup);
    this.wheelFaces.push({ group: faceGroup, side, x: faceX, depth: FACE_RECESS });

    // Rollers at 45°, the wheels on one diagonal mirroring the other's,
    // as mecanum wheels are. Seen from above, the top rollers of the
    // front left and back right wheels run from front left to back
    // right, as on the robot, and as `mecanum.motion`'s wheel speeds
    // need.
    //
    // `profile` is a roller's outline, from a model of one made for this
    // project: how far along it from its middle, and its radius there, in
    // mm. It's drawn as long as fits between the sockets, at the same
    // radius. A light rod through it shows at each end as a collar.
    const half = (seatX - 0.13) / Math.cos(tilt);
    // The same on all three parts, so their edges meet.
    const segments = 10;
    const profile = [[-13, 3.5], [-10, 5.1], [-5, 6], [5, 6], [10, 5.1], [13, 3.5]];
    const rollerGeometry = new THREE.LatheGeometry(
      profile.map(([along, r]) => new THREE.Vector2(r / 10, along * half / 13)), segments,
    ).rotateZ(Math.PI / 2);
    const collar = 0.065;
    const depth = 0.36;
    const rod = new THREE.CylinderGeometry(0.35, 0.35, 2 * (half + collar), segments, 1, true)
      .rotateZ(Math.PI / 2);
    const socketGeometry = new THREE.CylinderGeometry(0.18, 0.35, depth, segments, 1, true)
      .rotateZ(Math.PI / 2);
    for (let i = 0; i < ROLLERS; i++) {
      const pivot = new THREE.Group();
      pivot.rotation.x = i * pitch;
      const roller = this._mesh(rollerGeometry, 'roller', 0, rollerAxis, 0);
      roller.rotation.y = tilt;
      roller.add(this._mesh(rod, 'mark', 0, 0, 0));
      for (const sign of [-1, 1]) {
        const socket = this._mesh(
          socketGeometry, 'body', sign * (half + collar + depth / 2), 0, 0,
        );
        // Mirrored at one end, so both narrow outwards.
        socket.scale.x = -sign;
        roller.add(socket);
      }
      pivot.add(roller);
      wheel.add(pivot);
    }
    this.object.add(wheel);
    return wheel;
  }
}

// Returns `mesh`'s geometry in `root`'s frame, `root` being above it:
// positions and normals, and where its points are in its material's texture
// if it has one, each triangle facing out as `mesh` draws it. `mesh` keeps
// its own.
function bakedGeometry(mesh, root) {
  mesh.updateWorldMatrix(true, false);
  const matrix = root.matrixWorld.clone().invert().multiply(mesh.matrixWorld);
  const { index, attributes } = mesh.geometry;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', attributes.position.clone());
  geometry.setAttribute('normal', attributes.normal.clone());
  if (mesh.material.map) geometry.setAttribute('uv', attributes.uv.clone());
  const order = index ? Array.from(index.array)
    : Array.from({ length: attributes.position.count }, (_, i) => i);
  // A mirrored part's triangles, turned back to face out.
  if (matrix.determinant() < 0) order.reverse();
  geometry.setIndex(order);
  return geometry.applyMatrix4(matrix);
}

// Replaces the meshes under `root` whose material is one of `materials`
// with one mesh for each pair of material and `castShadow`; those under
// any of `except` stay.
export function mergeMeshes(root, materials, except = []) {
  const batches = new Map();
  const visit = (object) => {
    for (const child of object.children) {
      if (except.includes(child)) continue;
      visit(child);
      if (!child.isMesh || !materials.has(child.material)) continue;
      const key = `${child.material.uuid} ${child.castShadow}`;
      if (!batches.has(key)) batches.set(key, { meshes: [], parts: [] });
      const batch = batches.get(key);
      batch.meshes.push(child);
      batch.parts.push(bakedGeometry(child, root));
    }
  };
  visit(root);
  for (const { meshes, parts } of batches.values()) {
    const count = (of) => parts.reduce((sum, part) => sum + of(part), 0);
    const vertices = count((part) => part.attributes.position.count);
    const geometry = new THREE.BufferGeometry();
    for (const [name, { itemSize }] of Object.entries(parts[0].attributes)) {
      const values = new Float32Array(itemSize * vertices);
      let from = 0;
      for (const { attributes } of parts) {
        values.set(attributes[name].array, from);
        from += attributes[name].array.length;
      }
      geometry.setAttribute(name, new THREE.BufferAttribute(values, itemSize));
    }
    const order = new Uint32Array(count((part) => part.index.count));
    let vertex = 0;
    let corner = 0;
    for (const { index, attributes } of parts) {
      for (const i of index.array) order[corner++] = vertex + i;
      vertex += attributes.position.count;
    }
    geometry.setIndex(new THREE.BufferAttribute(order, 1));
    const merged = new THREE.Mesh(geometry, meshes[0].material);
    merged.castShadow = meshes[0].castShadow;
    merged.receiveShadow = true;
    for (const mesh of meshes) mesh.removeFromParent();
    root.add(merged);
  }
  const emptied = root.children.filter((child) => child.isGroup && child.children.length === 0);
  if (emptied.length > 0) root.remove(...emptied);
}

// Returns the surface through `sections` in order, starting from its
// outside at the bottom, each `[width, length, radius, y]` in cm: a
// rounded rectangle centred on x = z = 0 at height `y`, with `steps`
// steps round each corner. Step `i` of `corner`, both counted from +x
// towards +z, is drawn at `moved(point, section, corner, i)`, `point`
// being `{ x, y, z }`; and between it, the next step and the section
// before, the surface is left open where `open(section, corner, i)`.
function surfaceThrough(sections, steps, moved, open) {
  const positions = [];
  const triangles = [];
  const count = 4 * (steps + 1);
  for (const section of sections) {
    const [width, length, radius, y] = section;
    for (let corner = 0; corner < 4; corner++) {
      const sx = corner === 0 || corner === 3 ? 1 : -1;
      const sz = corner < 2 ? 1 : -1;
      for (let i = 0; i <= steps; i++) {
        const angle = (corner + i / steps) * Math.PI / 2;
        const x = sx * (width / 2 - radius) + radius * Math.cos(angle);
        const z = sz * (length / 2 - radius) + radius * Math.sin(angle);
        const k = positions.length / 3;
        positions.push(...moved({ x, y, z }, section, corner, i));
        if (k < count || open(section, corner, i)) continue;
        const next = (k + 1) % count === 0 ? k + 1 - count : k + 1;
        triangles.push(k - count, k, next, k - count, next, next - count);
      }
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(triangles);
  geometry.computeVertexNormals();
  return geometry;
}

// Returns the controller's shell through `sections`, as
// `surfaceThrough`'s: a rim from height `rimBottom` up, and under it the
// four corners alone, open between them on every side.
function shellGeometry(sections, rimBottom) {
  const steps = 5;
  // How many steps from the block's side, rather than its front or back.
  const fromSide = (corner, i) => (corner % 2 === 0 ? i : steps - i);
  // The corners' edges at the sides, tucked in behind the ports' frames.
  const moved = ({ x, y, z }, section, corner, i) => {
    const tuck = y > rimBottom ? 0 : 0.66 * Math.max(0, 1 - fromSide(corner, i) / 2);
    return [x - Math.sign(x) * tuck, y, z];
  };
  const open = ([, , , y], corner, i) => {
    const nearEnd = corner % 2 === 0 ? i === steps - 1 : i === 0;
    return y <= rimBottom && (nearEnd || i === steps);
  };
  return surfaceThrough(sections, steps, moved, open);
}

// Returns the controller's lid through `sections`, as `surfaceThrough`'s.
// Towards its opening, its front half narrows round the tab in front of
// the screen; and towards its outside, it falls away from the middle to
// the sides.
function lidGeometry(sections) {
  const { smoothstep } = THREE.MathUtils;
  const moved = ({ x, y, z }, [width]) => {
    const neck = 0.56 * smoothstep(-z, 2.2, 4.3) * (1 - smoothstep(width, 7, 8.6));
    const fall = 0.32 * (x / 4.4) ** 2 * smoothstep(width, 7.12, 8.64);
    return [x - Math.sign(x) * neck, y - fall, z];
  };
  return surfaceThrough(sections, 6, moved, () => false);
}

// Returns one of an arm's two rails, `width` across x, `height` tall and
// `span` long along z, centred on the origin but for its -z end, over
// the motor, which reaches `overhang` cm further towards +x. It's
// narrower in the middle than at its ends.
function armRail(width, height, span, overhang) {
  const bevel = 0.14;
  const outer = width / 2 - bevel;
  const neck = outer - 0.23;
  const outline = new THREE.Shape();
  outline.moveTo(-outer, 0);
  outline.lineTo(outer + overhang, 0);
  outline.lineTo(outer + overhang, 0.94);
  outline.bezierCurveTo(outer + overhang, 2.32, neck, 1.46, neck, 2.94);
  outline.quadraticCurveTo(neck, span - 1, outer, span);
  outline.lineTo(-outer, span);
  outline.quadraticCurveTo(-neck, span - 1, -neck, span * 0.58);
  outline.bezierCurveTo(-neck, 2, -outer, 2.2, -outer, 0);
  return new THREE.ExtrudeGeometry(outline, {
    depth: height - 2 * bevel, bevelSize: bevel, bevelThickness: bevel,
    bevelSegments: 1, curveSegments: 2,
  }).rotateX(Math.PI / 2).translate(0, height / 2, -span / 2);
}

// Returns a cylinder around y, `width` cm along it and of `radius`, its
// ends' edges cut back by `bevel`.
function roundEnd(radius, width, bevel) {
  const half = width / 2;
  return closedLathe([
    new THREE.Vector2(0, -half),
    new THREE.Vector2(radius - bevel, -half),
    new THREE.Vector2(radius, -half + bevel),
    new THREE.Vector2(radius, half - bevel),
    new THREE.Vector2(radius - bevel, half),
    new THREE.Vector2(0, half),
  ], 16);
}

// Returns `profile` turned round y, as `THREE.LatheGeometry`, but without
// the triangles at its ends that have no area. Requires a profile that
// starts and ends on the axis.
function closedLathe(profile, segments) {
  const geometry = new THREE.LatheGeometry(profile, segments);
  const stride = profile.length;
  const indices = [];
  for (let i = 0; i < segments; i++) {
    for (let j = 0; j < stride - 1; j++) {
      const a = i * stride + j;
      const b = a + stride;
      if (j > 0) indices.push(a, b, a + 1);
      if (j < stride - 2) indices.push(b + 1, a + 1, b);
    }
  }
  geometry.setIndex(indices);
  return geometry;
}

// Returns the print on a wheel's outer face, in white on nothing: the
// stripe near its edge, and three linked tracks round its middle.
// `PRINT_REACH` is how much of it the texture takes in; its sizes here
// are in shares of the stripe's radius, and its angles in radians.
function wheelPrintTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 512;
  const context = canvas.getContext('2d');
  const scale = canvas.width / (2 * PRINT_REACH);
  context.translate(canvas.width / 2, canvas.height / 2);
  context.scale(scale, -scale);
  context.strokeStyle = '#fff';
  const band = (inner, outer, start, stop) => {
    context.beginPath();
    context.lineWidth = outer - inner;
    context.arc(0, 0, (inner + outer) / 2, start, stop);
    context.stroke();
  };
  for (const offset of [0, Math.PI]) {
    for (const [start, stop, width] of [[0, 0.69, 0.008], [0.84, 1.4, 0.016],
      [1.45, 1.52, 0.039], [1.57, 3.04, 0.016]]) {
      band(1 - width, 1 + width, offset + start + 0.88, offset + stop + 0.88);
    }
  }
  for (let i = 0; i < 3; i++) {
    const start = (i + 0.5) * 2 * Math.PI / 3;
    const end = start + 2 * Math.PI / 3;
    band(0.374, 0.402, start, end);
    band(0.423, 0.449, start, end);
    band(0.476, 0.507, start, end);
    band(0.400, 0.425, start - 0.10, start + 0.32);
    band(0.447, 0.478, start - 0.31, start + 0.11);
  }
  return new THREE.CanvasTexture(canvas);
}

// Returns how many cm of a wheel of `radius` cm a mm of `WHEEL_COVER`
// is: its tips stay just inside the rollers, which touch the floor.
function coverScale(radius) {
  return radius * 0.991 / WHEEL_COVER.tips;
}

// Returns the cover on a wheel's side `side` (-1 left, 1 right), in the
// wheel's frame, for a wheel of `radius` cm whose outer side is
// `outside`: from its face, `edge` cm out from the wheel's middle, folded
// over its scalloped edge and in to `seatX`. The tips of the scallops
// bend in between the rollers' ends. The first is at `offset` radians
// round the axle, whose sign is the way the scallops lean.
function wheelPlate(radius, edge, seatX, side, offset, outside) {
  const { valleys, tips, opening } = WHEEL_COVER;
  const scale = coverScale(radius);
  const vertices = [];
  const indices = [];
  // One scallop of `WHEEL_COVER`'s drawing, with more points where its edge
  // turns back: each how far round it, in shares of a scallop, and its
  // radius there, in mm.
  const profile = [
    [-0.47798, 41.364], [-0.34255, 42.770], [-0.20163, 44.329], [-0.10274, 45.159],
    [0, 45.490], [0.08053, 45.318], [0.11352, 45.029], [0.14199, 44.558],
    [0.17291, 43.420], [0.21466, 40.009], [0.23131, 39.641], [0.26678, 39.414],
    [0.34420, 39.702],
  ];
  for (let i = 0; i < ROLLERS; i++) {
    for (const [phase, reach] of profile) {
      const angle = offset + Math.sign(offset) * 2 * Math.PI * (i + phase) / ROLLERS;
      const r = scale * reach;
      const curl = (reach - valleys) / (tips - valleys);
      // Slanted across the scallop, as the roller's end in it is.
      const slant = side * outside * Math.sin(phase * 2 * Math.PI) * curl / (2 * Math.PI);
      const lip = seatX + 0.02 + slant;
      // From the face over the edge to the inside: how far out each point
      // is from the wheel's middle, and from its axle.
      const rows = [
        [edge, side === outside ? scale * FACE_SCALE * opening : HUB_HOLE_RADIUS],
        [edge - 0.055 * curl - 0.015, r - 0.19],
        [edge - 0.20 * curl - 0.105, r],
        [Math.min(lip, edge - 0.27 * curl - 0.20), r - 0.14],
        [seatX, HUB_HOLE_RADIUS],
      ];
      const start = vertices.length / 3;
      const next = (start + rows.length) % (ROLLERS * profile.length * rows.length);
      for (const [x, radial] of rows) {
        vertices.push(side * x, radial * Math.cos(angle), radial * Math.sin(angle));
      }
      for (let j = 0; j < rows.length - 1; j++) {
        const k = j + 1;
        indices.push(start + j, start + k, next + j, start + k, next + k, next + j);
      }
    }
  }
  if (side * offset < 0) indices.reverse();
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(vertices, 3));
  geometry.setIndex(indices);
  geometry.computeVertexNormals();
  return geometry;
}

// Returns a halo's picture for a strip `length` by `height` cm: white,
// strongest over the strip and fading out to `glow` cm round it, on
// black, which adds nothing.
function glowTexture(length, height, glow) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.round((length + 2 * glow) * GLOW_PX_PER_CM);
  canvas.height = Math.round((height + 2 * glow) * GLOW_PX_PER_CM);
  const context = canvas.getContext('2d');
  context.fillStyle = '#000';
  context.fillRect(0, 0, canvas.width, canvas.height);
  const inset = glow * GLOW_PX_PER_CM;
  context.fillStyle = '#fff';
  context.shadowColor = '#fff';
  context.shadowBlur = inset * 0.8;
  // Each fill adds to the glow near the strip.
  for (let i = 0; i < 4; i++) {
    context.beginPath();
    context.roundRect(
      inset, inset, canvas.width - 2 * inset, canvas.height - 2 * inset,
      (height * GLOW_PX_PER_CM) / 2,
    );
    context.fill();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

// Returns a rectangle's outline, `width` by `depth`, centred on x = 0
// and `y`, with its corners rounded to `radius`.
function roundedOutline(width, depth, radius, y = 0) {
  const w = width / 2 - radius;
  const d = depth / 2 - radius;
  const outline = new THREE.Shape();
  outline.moveTo(-w, y - depth / 2);
  outline.lineTo(w, y - depth / 2);
  outline.absarc(w, y - d, radius, -Math.PI / 2, 0);
  outline.lineTo(width / 2, y + d);
  outline.absarc(w, y + d, radius, 0, Math.PI / 2);
  outline.lineTo(-w, y + depth / 2);
  outline.absarc(-w, y + d, radius, Math.PI / 2, Math.PI);
  outline.lineTo(-width / 2, y - d);
  outline.absarc(-w, y - d, radius, Math.PI, 1.5 * Math.PI);
  return outline;
}

// A box `width` by `height` by `depth` (along x, y and z), centred on
// the origin, with its upright edges rounded to `radius` and its others
// cut back by `bevel`; `opening`, a path in x, z, goes through it from
// top to bottom.
function roundedBlock(width, height, depth, radius, { bevel = 0, opening = null } = {}) {
  const outline = roundedOutline(width - 2 * bevel, depth - 2 * bevel, radius - bevel);
  if (opening) outline.holes.push(opening);
  const geometry = new THREE.ExtrudeGeometry(outline, {
    depth: height - 2 * bevel,
    bevelEnabled: bevel > 0,
    bevelSize: bevel,
    bevelThickness: bevel,
    bevelSegments: 1,
    // Large corners would show their sides sooner.
    curveSegments: radius >= 0.7 ? 2 : 1,
  });
  // Extruded from the outline in x, y along +z: stood up and centred.
  geometry.rotateX(-Math.PI / 2);
  geometry.translate(0, bevel - height / 2, 0);
  return geometry;
}
