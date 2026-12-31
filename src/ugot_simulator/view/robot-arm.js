// The Engineer's arm in 3D (ADR-0048), from its column to its clamp.
// `Robot` in robot.js stands it on the controller and turns its joints.
//
// Built in the robot's frame, robot.js's: forward is -z, right is +x and up
// is +y, in cm. Each part is built with the arm level, pointing forward,
// round the axis of the joint that moves it. Where the joints and jaws are
// is the `robot`'s `arm`, `ArmShape` in simulation.py; the parts' sizes
// (docs/robot-behaviour.md › Arm parts) fit round that.
//
// Its link is the same piece as the arms that hold the robot's wheels, so
// robot.js draws those with `buildLink`.

import * as THREE from 'three';

// The servos, alike: the radius of the narrower end, away from the face;
// and on the face, the disc's, and the inner and outer edges of its rings'.
const SERVO = { base: 1.44, face: 1.6, rings: [[1.04, 1.1], [1.17, 1.42]] };
// What a servo's face is set into, round it: its radius, that of the
// opening the face shows through, and how far in the face is.
const HOUSING = { radius: 2.42, opening: 1.6, recess: 0.22 };
// How far a face's rings are drawn off its disc, or the two would flicker.
const FACE_RINGS_OUT = 0.02;
// The bar across a face that has one: its width, and its thickness.
const BAR = { width: 0.36, thickness: 0.14 };

// The column joint 1 turns: its radius, and how far its foot is below the
// shoulder's axis, and its top above.
const COLUMN = { radius: 2.38, below: 3.6, above: 0.08 };
// The piece from the column out to the shoulder, which slopes up at
// `slopeDeg` to end in an eye round the shoulder's axis: the eye's outer
// radius, and the radius of its hole, which is a slot reaching `slot`
// back; and half the piece's width inside the column, just ahead of it and
// at the eye.
const SHOULDER = {
  slopeDeg: 18.6, radius: 1.88, hole: 1.51, slot: 3.1, halfWidths: [2.1, 2.95, 1.15],
};

// The link from the shoulder to the elbow, on the eye's right: from `left`
// to `right` along x, and to `housingRight` round the shoulder's servo.
// Half its height, a little less than the housing's radius, or the two
// would flicker; that of the slot through it, which the elbow's servo sits
// in the end of; and how far its tip is past the elbow.
const LINK = {
  left: 1.2, right: 3.51, housingRight: 4.52, halfHeight: 2.37, slotHalfHeight: 1.57, past: 2.04,
};
// The dark sleeve round the link's housing, and the stripe round that:
// their middle along x, their widths, and how far each stands out.
const SLEEVE = { x: 2.33, width: 1.42, stripe: 0.35, out: 0.03 };
// The raised socket on the link's tip, round-ended: its width and height,
// those of the opening in it, read off photos, and how far it stands out,
// which makes the link as long as it was measured.
const SOCKET = { width: 1.35, height: 2.15, opening: { width: 0.98, height: 1.76 }, out: 0.24 };

// The elbow's servo and the clamp, which turn together about the elbow.
// The servo's housing, from `housingLeft` to `housingRight` along x. The
// clamp's body, from `from` to `to` ahead of the elbow, round in front.
const CLAMP = {
  housingLeft: -2.48, housingRight: 1.08, from: 2.13, to: 7.3, width: 3.56, height: 3.01,
};
// The block on the clamp's body, `from` ahead of the elbow.
const BLOCK = { from: 2.33, length: 1.83, width: 2.4, height: 0.9 };
// Each finger, by its hinge in the clamp's body, `x` out from the middle
// and `behind` the jaws; how far from the hinge's its outer face is, how
// thick it is, how tall, and how far its tip is past the jaws.
const FINGER = {
  x: 0.37, behind: 5.81, face: 0.88, thickness: 0.29, height: 1.21, past: 1.27,
};
// Each jaw, by the pin it turns on, `pin` back from its gripping face: how
// far back it reaches past that, into its finger; how thick it is at its
// ends; its length, its height, and how deep the hollow across it is.
const JAW = { pin: 0.63, root: 0.3, thickness: 0.23, length: 2.22, height: 1.21, hollow: 0.12 };
// How far apart the jaws are drawn when closed: touching, their faces
// would flicker.
const JAWS_APART = 0.06;

// Sides on the round parts, those extruded in half circles too: with other
// corners, a band round a part would sink into it.
const SEGMENTS = 32;

// How far each finger's pin is from its hinge, and the angle it's at from
// straight ahead, in radians, with the finger as it's built.
const PIN_OUT = JAW.pin - FINGER.x;
const PIN_REACH = Math.hypot(FINGER.behind, PIN_OUT);
const PIN_ANGLE = Math.asin(PIN_OUT / PIN_REACH);

// Returns the arm of `shape`, the `arena` event's `robot`, standing up:
// `column`, the group to add to the robot; `joints`, the three groups that
// turn about x or y for the joints, `column` first; `jaws` and `fingers`,
// as `Robot` keeps them; `foot`, how high the column's foot is; and
// `height`, how high the arm reaches. `mesh` makes each part, as
// `Robot._mesh` does.
export function buildArm(shape, mesh) {
  const { column_ahead_cm: columnAhead, shoulder_ahead_cm: shoulderAhead } = shape.arm;
  const { shoulder_height_cm: shoulderY, upper_arm_cm: upper, forearm_cm: forearm } = shape.arm;
  const column = new THREE.Group();
  column.position.set(0, shoulderY, -columnAhead);
  const link = new THREE.Group();
  link.position.z = columnAhead - shoulderAhead;
  link.rotation.x = Math.PI / 2;
  const end = new THREE.Group();
  end.position.z = -upper;
  column.add(link);
  link.add(end);
  buildColumn(column, shoulderAhead - columnAhead, mesh);
  buildLink(link, upper, mesh);
  buildClampBody(end, shape.arm.clamp_right_cm, mesh);

  // Its y points along the arm.
  const jaws = new THREE.Group();
  jaws.position.set(shape.arm.clamp_right_cm, 0, -forearm);
  jaws.rotation.x = -Math.PI / 2;
  end.add(jaws);
  const fingers = [-1, 1].map((side) => {
    const finger = new THREE.Group();
    finger.position.set(
      shape.arm.clamp_right_cm + side * FINGER.x, 0, FINGER.behind - forearm,
    );
    finger.add(mesh(fingerGeometry(side), 'body'));
    end.add(finger);
    const jaw = mesh(jawGeometry(side), 'accent');
    jaws.add(jaw);
    return { side, finger, jaw };
  });
  openJaws(fingers, 0);
  return {
    column, joints: [column, link, end], jaws, fingers,
    foot: shoulderY - COLUMN.below,
    height: shoulderY + upper + forearm + FINGER.past,
  };
}

// Swings `fingers`, `buildArm`'s, until their jaws are `openCm` apart. The
// jaws turn on their pins, so they stay facing each other.
export function openJaws(fingers, openCm) {
  const out = Math.max(openCm, JAWS_APART) / 2;
  const angle = Math.asin((out + PIN_OUT) / PIN_REACH);
  for (const { side, finger, jaw } of fingers) {
    finger.rotation.y = -side * (angle - PIN_ANGLE);
    jaw.position.x = side * out;
    // Back towards the clamp's body, as the pin goes.
    jaw.position.y = PIN_REACH * (Math.cos(angle) - Math.cos(PIN_ANGLE));
  }
}

// Returns `outline`, drawn as x forward and y up, as a solid from `left` to
// `right` along x, its edges cut back by `bevel`.
function acrossX(outline, left, right, bevel = 0) {
  return extruded(outline, right - left, bevel).rotateY(Math.PI / 2).translate(left, 0, 0);
}

// Returns `outline`, drawn as x right and y forward, as a solid `height`
// tall, centred on y = 0, its edges cut back by `bevel`.
function upright(outline, height, bevel = 0) {
  return extruded(outline, height, bevel).rotateX(-Math.PI / 2).translate(0, -height / 2, 0);
}

function extruded(outline, depth, bevel) {
  return new THREE.ExtrudeGeometry(outline, {
    depth: depth - 2 * bevel,
    bevelEnabled: bevel > 0,
    bevelSize: bevel,
    bevelThickness: bevel,
    bevelOffset: -bevel,
    bevelSegments: 1,
    curveSegments: SEGMENTS / 2,
  }).translate(0, 0, bevel);
}

// Returns a round part about y from `foot` up to `top`, `radius` round,
// with an opening in its top that a servo's face is set into.
function housing(radius, foot, top) {
  const bevel = 0.06;
  return new THREE.LatheGeometry([
    [HOUSING.opening, foot],
    [radius, foot],
    [radius, top - bevel],
    [radius - bevel, top],
    [HOUSING.opening, top],
    [HOUSING.opening, top - HOUSING.recess],
  ].map(([r, y]) => new THREE.Vector2(r, y)), SEGMENTS);
}

// Adds a servo's face to `parent`, facing +y, set into a `housing` whose
// top is at `top`; `turn` turns it from +y, and is given a geometry.
function addFace(parent, top, turn, mesh) {
  const flat = (geometry, material, above) => {
    const part = mesh(
      turn(geometry.rotateX(-Math.PI / 2).translate(0, top - HOUSING.recess + above, 0)),
      material,
    );
    part.castShadow = false;
    parent.add(part);
  };
  flat(new THREE.CircleGeometry(SERVO.face, SEGMENTS), 'panel', 0);
  for (const [inner, outer] of SERVO.rings) {
    flat(new THREE.RingGeometry(inner, outer, SEGMENTS), 'accent', FACE_RINGS_OUT);
  }
}

// Returns the bar across the opening of a `housing` whose top is at `top`,
// along z.
function faceBar(top) {
  return new THREE.BoxGeometry(BAR.width, BAR.thickness, 2 * HOUSING.opening + 0.1)
    .translate(0, top - BAR.thickness / 2 - 0.02, 0);
}

// The column and the piece from it to the shoulder's axis, `reach` ahead,
// which is level with `column`'s origin.
function buildColumn(column, reach, mesh) {
  const { radius, below, above } = COLUMN;
  column.add(mesh(housing(radius, -below, above), 'body'));
  addFace(column, above, (geometry) => geometry, mesh);
  column.add(mesh(faceBar(above), 'body'));
  column.add(mesh(shoulderGeometry(reach), 'body'));
  // The narrow end of the shoulder's servo, in the eye.
  const base = new THREE.CylinderGeometry(SERVO.base, SERVO.base, 1.8, SEGMENTS)
    .rotateZ(Math.PI / 2);
  column.add(mesh(base, 'panel', 0.34, 0, -reach));
}

// Returns the piece from the column to the shoulder's axis, `reach` ahead.
function shoulderGeometry(reach) {
  const { radius, hole, slot, halfWidths } = SHOULDER;
  const { lerp, smoothstep } = THREE.MathUtils;
  const slope = THREE.MathUtils.degToRad(SHOULDER.slopeDeg);
  // The middle of the slot's round back end, ahead of the column and up.
  const slotAhead = reach - slot * Math.cos(slope);
  const slotUp = -slot * Math.sin(slope);
  // How high the edge `r` from the sloping middle line is, `ahead` of the
  // column, over the line (`side` 1) or under it (-1): straight, then round
  // the shoulder's axis.
  const edge = (ahead, r, side) => {
    const out = ahead - reach;
    if (out > -side * r * Math.sin(slope)) return side * Math.sqrt(Math.max(0, r ** 2 - out ** 2));
    return out * Math.tan(slope) + side * r / Math.cos(slope);
  };
  const slotEdge = (ahead, side) => {
    const out = ahead - slotAhead;
    if (out > -side * hole * Math.sin(slope)) return edge(ahead, hole, side);
    return slotUp + side * Math.sqrt(Math.max(0, hole ** 2 - out ** 2));
  };
  const top = (ahead) => lerp(-1.4, edge(ahead, radius, 1), smoothstep(ahead, -1, slotAhead - 0.5));
  const bottom = (ahead) => Math.max(-COLUMN.below, edge(ahead, radius, -1));
  const halfWidth = (ahead) => {
    const widened = lerp(halfWidths[0], halfWidths[1], smoothstep(ahead, -1, 1.4));
    return lerp(widened, halfWidths[2], smoothstep(ahead, 1.8, reach - 1.8));
  };

  // How far ahead the shape is worked out: closer together where it's round.
  const between = (from, to, steps) => Array.from({ length: steps + 1 }, (_, i) =>
    lerp(from, to, (1 - Math.cos((Math.PI * i) / steps)) / 2));
  const solid = between(-1, slotAhead - hole, 8);
  const slotted = between(slotAhead - hole, reach + hole, 20);
  const tip = between(reach + hole, reach + radius, 4);
  const strips = [];
  // Adds the surfaces of the part between the heights `low` and `high`,
  // given how far ahead, along `aheads`.
  const addPart = (aheads, low, high) => {
    const line = (side, height) =>
      aheads.map((ahead) => [side * halfWidth(ahead), height(ahead), -ahead]);
    strips.push(
      [line(1, low), line(1, high)], [line(-1, high), line(-1, low)],
      [line(1, high), line(-1, high)], [line(-1, low), line(1, low)],
    );
  };
  addPart(solid, bottom, top);
  addPart(slotted, bottom, (ahead) => slotEdge(ahead, -1));
  addPart(slotted, (ahead) => slotEdge(ahead, 1), top);
  addPart(tip, bottom, top);
  return stripsGeometry(strips);
}

// Returns the surfaces of `strips`, each two lines of as many points,
// `[x, y, z]`: smooth along each strip, with an edge where two meet. A
// strip faces the side its first line is on the right of its second from,
// seen along them.
function stripsGeometry(strips) {
  const positions = [];
  const triangles = [];
  for (const [right, left] of strips) {
    right.forEach((point, i) => {
      const k = positions.length / 3;
      positions.push(...point, ...left[i]);
      if (i > 0) triangles.push(k - 2, k, k - 1, k, k + 1, k - 1);
    });
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(triangles);
  geometry.computeVertexNormals();
  return geometry;
}

// The link from the shoulder, at `link`'s origin, to the elbow, `length`
// ahead, with the shoulder's servo's face on its right; or a wheel's arm,
// from its motor to its axle in the same way. `mesh` is as `buildArm`'s.
// Returns where its parts are, in `link`: `left` and `right`, its sides
// along x; `housingRight`, the right side of the housing round the servo;
// `sleeve`, the flat top of its dark sleeve, `{ x, width, ahead, y }`: from
// the servo's axis to `ahead` of it, `width` across centred on `x`, with
// nothing on it higher than `y`; and `face`, the servo's, `{ x, radius }`,
// its `x` just off what's on it.
export function buildLink(link, length, mesh) {
  const { left, right, housingRight, halfHeight, slotHalfHeight, past } = LINK;
  const { radius } = HOUSING;
  const tip = length + past;
  const outline = new THREE.Shape();
  outline.absarc(0, 0, halfHeight, Math.PI / 2, 1.5 * Math.PI);
  outline.lineTo(length - 1.65, -halfHeight);
  outline.bezierCurveTo(tip - 1.3, -halfHeight, tip, -1.8, tip, 0);
  outline.bezierCurveTo(tip, 1.8, tip - 1.3, halfHeight, length - 1.65, halfHeight);
  outline.closePath();
  // The slot, from round the housing to round the elbow's servo.
  const edge = Math.asin(slotHalfHeight / radius);
  const slot = new THREE.Path();
  slot.absarc(length, 0, slotHalfHeight, -Math.PI / 2, Math.PI / 2);
  slot.absarc(0, 0, radius, edge, -edge, true);
  slot.closePath();
  outline.holes.push(slot);
  link.add(mesh(acrossX(outline, left, right, 0.05), 'body'));

  // Turned from +y to face right.
  const facingRight = (geometry) => geometry.rotateZ(-Math.PI / 2);
  link.add(mesh(facingRight(housing(radius, left, housingRight)), 'body'));
  addFace(link, housingRight, facingRight, mesh);

  const band = (width, out, ahead, material) => {
    const from = SLEEVE.x - width / 2;
    link.add(mesh(acrossX(sleeveOutline(out, ahead), from, from + width), material));
  };
  const ahead = 4.6;
  band(SLEEVE.width, SLEEVE.out, ahead, 'dark');
  band(SLEEVE.stripe, 2 * SLEEVE.out, 3.1, 'accent');

  const middle = (left + right) / 2;
  const { opening, out } = SOCKET;
  // `sunk` into the tip, which curves away behind it.
  const raised = ({ width, height }, sunk, above, material) => {
    link.add(mesh(
      extruded(roundEnded(width, height), sunk + above, 0)
        .rotateY(Math.PI).translate(middle, 0, sunk - tip),
      material,
    ));
  };
  raised(SOCKET, 0.5, out, 'body');
  raised(opening, 0.5, out + 0.01, 'panel');

  return {
    left, right, housingRight,
    sleeve: { x: SLEEVE.x, width: SLEEVE.width, ahead, y: radius + 2 * SLEEVE.out },
    face: { x: housingRight - HOUSING.recess + FACE_RINGS_OUT, radius: HOUSING.opening },
  };
}

// Returns an upright outline `width` across and `height` tall, centred on
// the origin, its ends half circles.
function roundEnded(width, height) {
  const radius = width / 2;
  const straight = height / 2 - radius;
  const outline = new THREE.Shape();
  outline.absarc(0, straight, radius, 0, Math.PI);
  outline.absarc(0, -straight, radius, Math.PI, 2 * Math.PI);
  outline.closePath();
  return outline;
}

// Returns the outline of a band round the back of the link's housing, `out`
// from it, its ends `ahead` of the shoulder's axis on the top and bottom.
function sleeveOutline(out, ahead) {
  const outer = HOUSING.radius + out;
  const inner = HOUSING.radius - 0.1;
  const outline = new THREE.Shape();
  outline.moveTo(ahead, outer);
  outline.absarc(0, 0, outer, Math.PI / 2, 1.5 * Math.PI);
  outline.lineTo(ahead, -outer);
  outline.lineTo(ahead, -inner);
  outline.absarc(0, 0, inner, 1.5 * Math.PI, Math.PI / 2, true);
  outline.lineTo(ahead, inner);
  outline.closePath();
  return outline;
}

// The elbow's servo, at `end`'s origin, its face on the left, and the
// clamp's body ahead of it, its middle at `x`.
function buildClampBody(end, x, mesh) {
  const { housingLeft, housingRight, from, to, width, height } = CLAMP;
  // Turned from +y to face left.
  const facingLeft = (geometry) => geometry.rotateZ(Math.PI / 2);
  end.add(mesh(facingLeft(housing(HOUSING.radius, -housingRight, -housingLeft)), 'body'));
  addFace(end, -housingLeft, facingLeft, mesh);
  end.add(mesh(facingLeft(faceBar(-housingLeft)), 'body'));
  // The servo's narrow end, in the end of the link's slot.
  const base = new THREE.CylinderGeometry(
    SERVO.base, SERVO.base, LINK.right - housingRight - 0.6, SEGMENTS,
  ).rotateZ(Math.PI / 2);
  end.add(mesh(base, 'panel', (LINK.right - 0.6 + housingRight) / 2, 0, 0));

  const half = width / 2;
  const outline = new THREE.Shape();
  outline.moveTo(-half, from);
  outline.lineTo(half, from);
  outline.absarc(0, to - half, half, 0, Math.PI);
  outline.closePath();
  end.add(mesh(upright(outline, height, 0.12), 'body', x));
  end.add(mesh(
    new THREE.BoxGeometry(BLOCK.width, BLOCK.height, BLOCK.length),
    'body', x, (height + BLOCK.height) / 2, -BLOCK.from - BLOCK.length / 2,
  ));
  // The slot along its top, and the sockets in its sides.
  end.add(mesh(new THREE.BoxGeometry(0.8, 0.08, 1.8), 'panel', x, height / 2, 1 - to));
  for (const side of [-1, 1]) {
    end.add(mesh(new THREE.BoxGeometry(0.08, 0.6, 1.4), 'panel', x + side * half, 0.5, -4.8));
  }
}

// Returns the finger on `side`, -1 for left and 1 for right, about its
// hinge: straight, then bent in to its tip.
function fingerGeometry(side) {
  const { behind, face, thickness, height, past } = FINGER;
  const inner = face - thickness;
  const tip = behind + past;
  const outline = new THREE.Shape();
  outline.moveTo(side * face, 0.9);
  outline.lineTo(side * face, behind - 1.4);
  outline.bezierCurveTo(
    side * face, behind, side * (PIN_OUT + 0.54), behind + 0.6, side * (PIN_OUT + 0.12), tip,
  );
  outline.lineTo(side * (PIN_OUT - 0.11), tip - 0.15);
  outline.bezierCurveTo(
    side * (PIN_OUT + 0.25), behind + 0.5, side * inner, behind, side * inner, behind - 1.4,
  );
  outline.lineTo(side * inner, 0.9);
  outline.closePath();
  return upright(outline, height);
}

// Returns the jaw on `side`, as `fingerGeometry`'s, in the jaws' frame: its
// gripping face on x = 0, and back from there into its finger.
function jawGeometry(side) {
  const { pin, root, thickness, length, height, hollow } = JAW;
  const half = length / 2;
  const back = pin + root;
  const outline = new THREE.Shape([
    [0, -half], [0, -0.6], [hollow, -0.2], [hollow, 0.2], [0, 0.6], [0, half],
    [thickness, half], [thickness, 0.25], [back, 0.15], [back, -0.15],
    [thickness, -0.25], [thickness, -half],
  ].map(([x, y]) => new THREE.Vector2(side * x, y)));
  return extruded(outline, height, 0).translate(0, 0, -height / 2);
}
