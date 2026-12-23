// The toppers a look (looks.js) can have, on top of the robot. Only for
// show, and keeps to ADR-0038's rules for a look.
//
// In the robot's own frame, as robot.js's: forward is -z, right is +x
// and up is +y, in cm.

import * as THREE from 'three';
import {
  LIGHT_CLEARANCE,
  SEGMENTS,
  alongX,
  canvasColour,
  hexagon,
  mesh,
  paintedCanvas,
} from './look-drawing.js';

// Returns how high the controller's lid is, in cm, at the lowest of
// `points`, each `[x, z]`, so what stands on it there has no gap under
// it. Those off the lid, as over its opening, don't count. Throws if
// none is on it.
function lidHeight(robot, points) {
  const lid = robot.places.controller.lid.map((geometry) => new THREE.Mesh(geometry));
  const down = new THREE.Vector3(0, -1, 0);
  const heights = points.flatMap(([x, z]) => {
    const ray = new THREE.Raycaster(new THREE.Vector3(x, 100, z), down);
    return ray.intersectObjects(lid).slice(0, 1).map(({ point }) => point.y);
  });
  if (heights.length === 0) throw new Error('No point is on the controller\'s lid.');
  return Math.min(...heights);
}

// Returns `geometry`, an indexed one, with a back like its front, for a
// thin part seen from both sides. A material that shows both sides would
// do the same with a shader program of its own, which is slow to compile
// on Windows.
function twoSided({ index, attributes }) {
  const count = attributes.position.count;
  const geometry = new THREE.BufferGeometry();
  for (const [name, { array, itemSize }] of Object.entries(attributes)) {
    const back = name === 'normal' ? array.map((value) => -value) : array;
    geometry.setAttribute(name, new THREE.Float32BufferAttribute([...array, ...back], itemSize));
  }
  const front = Array.from(index.array);
  geometry.setIndex([...front, ...front.map((vertex) => vertex + count).reverse()]);
  return geometry;
}

// Each topper adds its parts to the robot; `parts` is `dressedRobot`'s.
// Each leaves the light strips (`Robot`'s `places.lights`) in view.
// A topper with somewhere to write the name sets `parts.nameBoard` to
// `{ y, z, width, depth, colour }`: a flat top at height `y`, centred at
// `z`, of that colour.
export const TOPPER_BUILDERS = {
  // A rear wing in the accent colour on two dark posts, as wide as the
  // wheels' inner faces.
  spoiler(parts) {
    const { robot, shape, materials, colours } = parts;
    const { controller, top } = robot.places;
    const span = shape.track_cm - shape.wheel_width_cm - 1;
    const chord = 3.6;
    const thickness = 0.35;
    const z = controller.length / 2 - 0.2;
    const wingY = top.y + 3;
    const post = { x: 2.6, z: controller.length / 2 - 1, width: 0.5, depth: 0.8 };
    const postBottom = lidHeight(robot, [[post.x + post.width / 2, post.z + post.depth / 2]]);
    const postHeight = wingY - postBottom;
    for (const side of [-1, 1]) {
      robot.object.add(mesh(
        new THREE.BoxGeometry(post.width, postHeight, post.depth), materials.dark,
        side * post.x, postBottom + postHeight / 2, post.z,
      ));
      robot.object.add(mesh(
        new THREE.BoxGeometry(0.3, 1.8, chord + 0.4), materials.body,
        side * (span / 2 + 0.15), wingY + 0.3, z,
      ));
    }
    robot.object.add(mesh(new THREE.BoxGeometry(span, thickness, chord), materials.accent, 0, wingY, z));
    parts.nameBoard = {
      y: wingY + thickness / 2,
      z,
      width: span - 1,
      depth: chord - 0.6,
      colour: colours.accent,
    };
  },

  // A dune buggy's whip at the back left: a dark rod on a coiled spring
  // in the accent colour, swept back as if by the wind, with a ball on
  // top and a swallowtail pennant streaming back from it, rippling.
  antenna({ robot, shape, materials, colours }) {
    const { controller } = robot.places;
    const { coil, height, sweep } = WHIP;
    // On the lid's corner, behind the dark top.
    const x = -(controller.width / 2 - 1.45);
    const z = controller.length / 2 - 1.6;
    const mountRadius = 0.5;
    const mountBottom = lidHeight(robot, Array.from({ length: 8 }, (_, i) => {
      const angle = (i / 8) * 2 * Math.PI;
      return [x + mountRadius * Math.cos(angle), z + mountRadius * Math.sin(angle)];
    }));
    const coilBottom = lidHeight(robot, [[x, z]]) + 0.2;
    const mountHeight = coilBottom - mountBottom;
    robot.object.add(mesh(
      new THREE.CylinderGeometry(0.45, mountRadius, mountHeight, 12), materials.dark,
      x, mountBottom + mountHeight / 2, z,
    ));
    const coilTop = coilBottom + coil.height;
    const turns = [];
    const steps = coil.turns * 12;
    for (let i = 0; i <= steps; i++) {
      const angle = (i / steps) * coil.turns * 2 * Math.PI;
      turns.push(new THREE.Vector3(
        x + coil.radius * Math.cos(angle),
        coilBottom + (i / steps) * coil.height,
        z + coil.radius * Math.sin(angle),
      ));
    }
    const spring = new THREE.CatmullRomCurve3(turns);
    robot.object.add(mesh(new THREE.TubeGeometry(spring, steps * 2, coil.wire, 5), materials.accent));
    robot.object.add(mesh(
      new THREE.CylinderGeometry(0.12, 0.12, coil.height, 6), materials.dark,
      x, (coilBottom + coilTop) / 2, z,
    ));

    const whip = new THREE.QuadraticBezierCurve3(
      new THREE.Vector3(x, coilTop, z),
      new THREE.Vector3(x, coilTop + 0.7 * height, z),
      new THREE.Vector3(x, coilTop + height, z + sweep),
    );
    robot.object.add(mesh(new THREE.TubeGeometry(whip, 32, 0.1, 6), materials.dark));
    robot.object.add(mesh(
      new THREE.SphereGeometry(0.32, 12, 8), materials.accent, ...whip.getPoint(1).toArray(),
    ));

    // The pennant, along the whip's top from `WHIP.flagFrom` of the way
    // up to just under the ball, as long as the robot's outline leaves
    // it at the top.
    const flagTo = 0.97;
    const length = shape.length_cm / 2 - 0.4 - whip.getPoint(flagTo).z;
    const luff = whip.getLength() * (flagTo - WHIP.flagFrom);
    const canvas = paintedCanvas({ length, height: luff }, (context) => {
      context.fillStyle = canvasColour(colours.accent);
      context.fillRect(0, 0, length, luff);
      // Chevrons pointing back.
      context.fillStyle = canvasColour(colours.trim);
      for (const from of [0.18, 0.4]) {
        const s = from * length;
        const width = 0.45;
        const point = 0.9;
        context.beginPath();
        context.moveTo(s, 0);
        context.lineTo(s + width, 0);
        context.lineTo(s + width + point, luff / 2);
        context.lineTo(s + width, luff);
        context.lineTo(s, luff);
        context.lineTo(s + point, luff / 2);
        context.closePath();
        context.fill();
      }
      // The sleeve round the whip.
      context.fillStyle = canvasColour(colours.dark);
      context.fillRect(0, 0, 0.3, luff);
    });
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 4;
    const flag = new THREE.PlaneGeometry(1, 1, 24, 4);
    const position = flag.getAttribute('position');
    const uv = flag.getAttribute('uv');
    for (let i = 0; i < position.count; i++) {
      const v = uv.getY(i);
      // Its end notched between its tails, halfway up, on a row of points.
      const u = uv.getX(i) * (0.7 + 0.3 * Math.abs(2 * v - 1));
      uv.setX(i, u);
      const point = whip.getPoint(WHIP.flagFrom + v * (flagTo - WHIP.flagFrom));
      point.x += WHIP.ripple * u * Math.sin(2.5 * Math.PI * u);
      point.y -= 0.6 * u * u;
      point.z += u * length;
      position.setXYZ(i, point.x, point.y, point.z);
    }
    flag.computeVertexNormals();
    robot.object.add(mesh(twoSided(flag), new THREE.MeshLambertMaterial({ map: texture })));
  },

  // A supercar's rear: a tail behind the controller block in the body's
  // colour, louvred on top, with two big hexagonal exhaust tips through
  // a dark panel on its back, and a diffuser's fins under it. Nothing
  // runs across the back in the accent colour, which would look like a
  // light.
  exhausts({ robot, materials }) {
    const { controller, lights } = robot.places;
    const { width, bevel, tipRadius, tipOut } = SUPERCAR;
    // The tail's side, in z, y: from inside the controller, far enough
    // for its rounded corners to meet the tail's edges, to the tail's
    // back, flat on top, where the bevel raises it to `LIGHT_CLEARANCE`
    // under the back light strip.
    const inside = controller.length / 2 - 1.8;
    const front = controller.length / 2 - 0.5;
    const back = front + SUPERCAR.length;
    const bottom = controller.bottom + 0.1;
    const top = lights.bottom - LIGHT_CLEARANCE - bevel;
    const profile = new THREE.Shape();
    profile.moveTo(inside, bottom);
    profile.lineTo(back, bottom);
    profile.lineTo(back, top);
    profile.lineTo(inside, top);
    profile.closePath();
    robot.object.add(mesh(alongX(profile, width - 2 * bevel, bevel), materials.body));
    // The bevel stands the tail's faces `bevel` off `profile`.
    const backFace = back + bevel;

    // Louvres across the engine cover.
    const louvre = new THREE.BoxGeometry(width - 2, 0.15, 0.35);
    for (const share of [0.3, 0.5, 0.7]) {
      robot.object.add(mesh(
        louvre, materials.dark, 0, top + bevel + 0.05, front + share * (back - front),
      ));
    }

    // The dark panel on the back, and the tips through it.
    const panelHeight = top - bottom;
    robot.object.add(mesh(
      new THREE.BoxGeometry(width - 0.6, panelHeight, 0.1), materials.panel,
      0, (bottom + top) / 2, backFace + 0.05,
    ));
    const tipY = (bottom + top) / 2 + 0.1;
    const tipX = width / 2 - tipRadius - 0.45;
    // Hexagons, turned so that, laid along z, their top and bottom are
    // flat.
    const hexagon = (radius, length, open) =>
      new THREE.CylinderGeometry(radius, radius, length, 6, 1, open).rotateY(Math.PI / 6);
    const tipLength = tipOut + 0.6;
    for (const x of [-tipX, tipX]) {
      const tip = new THREE.Group();
      tip.position.set(x, tipY, backFace + tipOut - tipLength / 2);
      // Built around y, then laid along z, +y pointing back.
      tip.rotation.x = Math.PI / 2;
      tip.add(mesh(hexagon(tipRadius, tipLength, true), materials.body));
      // Its lining, turned to face in.
      const lining = hexagon(tipRadius - 0.08, tipLength, true).scale(-1, 1, 1);
      lining.computeVertexNormals();
      tip.add(mesh(lining, materials.panel));
      tip.add(mesh(hexagon(tipRadius + 0.12, 0.3, true), materials.accent, 0, tipLength / 2 - 0.15, 0));
      // The mouth, deep inside.
      tip.add(mesh(hexagon(tipRadius - 0.1, 0.05, false), materials.panel, 0, -tipLength / 2 + 0.3, 0));
      robot.object.add(tip);
      // The accent band's end, round the open mouth, its corners lined
      // up with the tip's.
      robot.object.add(mesh(
        new THREE.RingGeometry(tipRadius - 0.08, tipRadius + 0.12, 6, 1, 0), materials.accent,
        x, tipY, backFace + tipOut,
      ));
    }

    // The diffuser's fins, deepest at the back.
    const fin = new THREE.Shape();
    fin.moveTo(front + 0.5, bottom);
    fin.lineTo(back, bottom);
    fin.lineTo(back, bottom - SUPERCAR.finDepth);
    fin.closePath();
    const fins = SUPERCAR.fins;
    for (let i = 0; i < fins; i++) {
      const x = (i / (fins - 1) - 0.5) * (width - 1.4);
      robot.object.add(mesh(alongX(fin, 0.25, 0), materials.dark, x, 0, 0));
    }
  },

  // Twin jet engine pods over the back, behind the dark top, joined by a
  // wing on a swept pylon. Seen from behind, the pods sit either side of
  // the name on the top, and from above, clear of it and the arrow.
  afterburner({ robot, shape, materials }) {
    const { controller, top } = robot.places;
    const { radius, rise, ringTube } = AFTERBURNER;
    const front = top.z + top.length / 2 + ringTube + 0.2;
    const back = shape.length_cm / 2 - 0.3;
    const y = top.y + rise;
    const x = AFTERBURNER.apart / 2;
    for (const side of [-1, 1]) {
      // The fans turn opposite ways.
      const pod = jetPod(robot, materials, front, back, side);
      pod.position.set(side * x, y, 0);
      robot.object.add(pod);
    }

    const wing = { y: y - radius + 0.4, thickness: 0.3, front: front + 1.2, back: front + 3.6 };
    robot.object.add(mesh(
      new THREE.BoxGeometry(2 * x, wing.thickness, wing.back - wing.front), materials.dark,
      0, wing.y, (wing.front + wing.back) / 2,
    ));
    // The pylon, swept back from inside the lid, behind the dark top, up
    // to the wing.
    const below = wing.y - wing.thickness / 2 + 0.05;
    const pylon = new THREE.Shape();
    const foot = [top.z + top.length / 2 + 0.1, controller.length / 2 - 0.5];
    const footY = top.y - 0.5;
    pylon.moveTo(foot[0], footY);
    pylon.lineTo(foot[1], footY);
    pylon.lineTo(wing.back - 0.4, below);
    pylon.lineTo(wing.front + 0.3, below);
    pylon.closePath();
    robot.object.add(mesh(alongX(pylon, 0.6, 0), materials.dark));
  },

  // A dragon's bat wings, raised in a V from either side of the dark top
  // and swept back: skin in the accent colour, scalloped between dark
  // finger bones, with an ivory claw at each wrist: not the trim, which
  // in some schemes, at the wing's top, looks like a light. Seen from
  // behind or above, the name on the top shows between them.
  wings({ robot, shape, materials }) {
    const { controller, top } = robot.places;
    const { tilt, joints, fingers, trailing } = WINGS;
    // Each wing's plane leans `tilt` out from upright, from its root
    // beside the dark top, up to the robot's outline.
    const rootX = top.width / 2 + 0.2;
    // Inside the lid, which its root's bone stands out of.
    const rootY = top.y - 0.5;
    const span = (shape.width_cm / 2 - WINGS.margin - rootX) / Math.sin(tilt);
    const front = top.z - 1;
    const back = shape.length_cm / 2 - WINGS.margin;
    const z = (s) => front + s * (back - front);
    // In the wing's plane: `[s, h]`, as `WINGS` gives them, as cm.
    const flat = ([s, h]) => new THREE.Vector2(z(s), h * span);
    for (const side of [-1, 1]) {
      // A point of the wing's plane, in cm as `flat` gives it, in the
      // robot's frame.
      const lean = (along, up) => new THREE.Vector3(
        side * (rootX + up * Math.sin(tilt)), rootY + up * Math.cos(tilt), along,
      );
      const place = (point) => lean(...flat(point).toArray());

      const outline = new THREE.Shape();
      outline.moveTo(...flat(joints.shoulder).toArray());
      outline.lineTo(...flat(joints.wrist).toArray());
      const tips = [...fingers, trailing];
      outline.lineTo(...flat(tips[0]).toArray());
      // Each scallop sags towards the wrist.
      for (let i = 1; i < tips.length; i++) {
        const [from, to] = [flat(tips[i - 1]), flat(tips[i])];
        const sag = from.clone().add(to).multiplyScalar(0.5).lerp(flat(joints.wrist), WINGS.sag);
        outline.quadraticCurveTo(sag.x, sag.y, to.x, to.y);
      }
      outline.closePath();
      const skin = new THREE.ShapeGeometry(outline, 10);
      const position = skin.getAttribute('position');
      for (let i = 0; i < position.count; i++) {
        position.setXYZ(i, ...lean(position.getX(i), position.getY(i)).toArray());
      }
      skin.computeVertexNormals();
      robot.object.add(mesh(twoSided(skin), materials.accent));

      const bone = (points, radius) => robot.object.add(mesh(
        new THREE.TubeGeometry(new THREE.CatmullRomCurve3(points.map(place)), 16, radius, 6),
        materials.dark,
      ));
      bone([joints.shoulder, joints.elbow, joints.wrist], WINGS.armRadius);
      for (const finger of fingers) bone([joints.wrist, finger], WINGS.fingerRadius);
      robot.object.add(mesh(
        new THREE.SphereGeometry(2 * WINGS.armRadius, 10, 8), materials.dark,
        ...place(joints.shoulder).toArray(),
      ));
      const wrist = place(joints.wrist);
      const thumb = place(joints.thumb);
      const claw = mesh(
        new THREE.ConeGeometry(WINGS.armRadius, wrist.distanceTo(thumb), 8),
        new THREE.MeshLambertMaterial({ color: WINGS.claw }),
      );
      claw.position.copy(wrist).lerp(thumb, 0.5);
      claw.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), thumb.sub(wrist).normalize());
      robot.object.add(claw);
    }
  },
};

// The `antenna` topper, in cm: its spring's radius, turns, height and
// wire's radius; how far its whip's tip is above the spring and behind
// it; how far up the whip, as a share of its length, the pennant
// starts; and how far its tail ripples either side.
const WHIP = {
  coil: { radius: 0.34, turns: 7, height: 2.2, wire: 0.1 },
  height: 10, sweep: 3.2, flagFrom: 0.45, ripple: 0.5,
};

// The `exhausts` topper, in cm: the tail's width across, its length
// back from inside the controller, and the bevel on its edges; each
// tip's radius, corner to corner, and how far it stands out of the
// tail; and the diffuser's fins, and how far below the tail they reach
// at the back.
const SUPERCAR = {
  width: 7.2, length: 4.3, bevel: 0.15,
  tipRadius: 1.1, tipOut: 0.8,
  fins: 5, finDepth: 2.8,
};

// The `afterburner` topper: each pod's radius, how far its axis is above
// the robot's top, and how far apart the two axes are, in cm; its intake
// ring's thickness, in cm; its fan's blades, an odd number so it never
// looks the same a half turn on; its nozzle's length, in cm; and the
// fan's turns for each of the wheels'.
const AFTERBURNER = {
  radius: 1.4, rise: 2.8, apart: 8.46, ringTube: 0.3, blades: 7, nozzleLength: 1.8, fanRatio: 4,
};

// Returns one of the `afterburner` topper's pods, in a group whose
// origin is on its axis, which runs along z from `front` to `back`: an
// intake ring in the accent colour, a fan inside that spins as the
// robot drives, `spin` (-1 or 1) choosing which way, and a nozzle of
// petals, dark inside. Registers the fan in `robot.spinners`.
function jetPod(robot, materials, front, back, spin) {
  const { radius, ringTube, blades, nozzleLength } = AFTERBURNER;
  const pod = new THREE.Group();
  // Round parts here are built around y, then laid along z, their +y
  // pointing back.
  const alongZ = (geometry, z) => geometry.rotateX(Math.PI / 2).translate(0, 0, z);

  pod.add(mesh(new THREE.TorusGeometry(radius, ringTube, 8, SEGMENTS), materials.accent, 0, 0, front));
  const bodyFront = front + ringTube / 2;
  const bodyBack = back - nozzleLength;
  pod.add(mesh(alongZ(
    new THREE.CylinderGeometry(radius - 0.18, radius - 0.04, bodyBack - bodyFront, 12),
    (bodyFront + bodyBack) / 2,
  ), materials.body));
  // The intake's dark back, facing forward.
  const hole = radius - ringTube;
  const intake = mesh(new THREE.CircleGeometry(hole, SEGMENTS), materials.panel, 0, 0, bodyFront - 0.02);
  intake.rotation.y = Math.PI;
  pod.add(intake);

  // The fan: blades in the mark's colour, which shows on the panel's,
  // round a spinner in the accent colour.
  const fan = new THREE.Group();
  fan.position.z = front - 0.08;
  const spinner = 0.3 * hole;
  const bladeFrom = 0.8 * spinner;
  const bladeTo = hole - 0.1;
  const blade = new THREE.BoxGeometry(0.3, bladeTo - bladeFrom, 0.08);
  for (let i = 0; i < blades; i++) {
    const pivot = new THREE.Group();
    pivot.rotation.z = (i / blades) * 2 * Math.PI;
    const part = mesh(blade, materials.mark, 0, (bladeFrom + bladeTo) / 2, 0);
    // Pitched, as a fan's blades are.
    part.rotation.y = spin * 0.6;
    pivot.add(part);
    fan.add(pivot);
  }
  fan.add(mesh(
    alongZ(new THREE.ConeGeometry(spinner, 2 * spinner, 8), 0).rotateX(Math.PI),
    materials.accent, 0, 0, 0,
  ));
  pod.add(fan);
  robot.spinners.push({ object: fan, ratio: spin * AFTERBURNER.fanRatio });

  // The nozzle: petals narrowing to the back, dark and the body's
  // colour in turn, round a dark throat. Not the trim's, which in some
  // schemes looks like fire or a glow.
  const petals = 8;
  for (let i = 0; i < petals; i++) {
    const petal = new THREE.CylinderGeometry(
      radius - 0.5, radius - 0.18, nozzleLength, 1, 1, true,
      (i / petals) * 2 * Math.PI, (2 * Math.PI) / petals,
    );
    const material = i % 2 ? materials.body : materials.dark;
    pod.add(mesh(alongZ(petal, bodyBack + nozzleLength / 2), material));
  }
  const throat = new THREE.CircleGeometry(radius - 0.22, SEGMENTS);
  pod.add(mesh(throat, materials.panel, 0, 0, bodyBack + 0.05));
  return pod;
}

// The `wings` topper: how far each wing's plane leans out from upright,
// in radians; how far inside the robot's outline it keeps, in cm; and
// its points, `[s, h]`: `s` from the wing's front, beside the dark top,
// to its back, at the robot's outline, and `h` from its root to its
// tip, in shares. The skin runs from the shoulder to the wrist, out to
// the fingers' tips and down to `trailing`, each scallop between them
// sagging `sag` of the way to the wrist. Its arm's and fingers' radii,
// in cm, and its claws' colour.
const WINGS = {
  tilt: 0.7, margin: 0.3, sag: 0.3,
  joints: { shoulder: [0.25, 0], elbow: [0.5, 0.42], wrist: [0.15, 0.88], thumb: [0.04, 0.98] },
  fingers: [[0.8, 1], [0.98, 0.6], [0.88, 0.22]],
  trailing: [0.47, 0],
  armRadius: 0.22, fingerRadius: 0.1, claw: '#e6dcc3',
};
