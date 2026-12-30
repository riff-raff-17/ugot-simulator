// The rims a look (looks.js) can have, each drawn on the wheels' outer
// faces. Only for show, and keeps to ADR-0038's rules for a look.
//
// In the robot's own frame, as robot.js's: forward is -z, right is +x
// and up is +y, in cm.

import * as THREE from 'three';
import {
  BLACK,
  IVORY,
  PAPER,
  SEGMENTS,
  STEEL,
  canvasColour,
  darker,
  fillCircle,
  fillShape,
  hexagon,
  lighter,
  mesh,
  mixed,
  paintedMaterial,
  polar,
  ribbon,
  strokeLine,
} from './look-drawing.js';
import { mergeMeshes, partMaterial } from './robot.js';

// Returns `geometry`, drawn in x, y facing +z, as a part on a wheel's
// face, which faces out to `face.side`: its z = 0 `out` cm off the face,
// and its +z out from it.
function onFace(geometry, material, face, out) {
  const part = mesh(geometry, material, face.x + face.side * out, 0, 0);
  part.rotation.y = (face.side * Math.PI) / 2;
  part.castShadow = false;
  return part;
}

// Each rim adds its parts to `wheel`, the group that turns, on `face`, a
// `Robot.wheelFaces` entry; `parts` is `dressedRobot`'s.
export const RIM_BUILDERS = {
  // A jet engine sunk into the wheel: blades in the trim, swept over a ring
  // of dark vanes, and a spinner with a white swirl, in a casing with
  // hazard stripes, one patch of them in the trim. The swirl and that
  // patch show it turning.
  turbine(parts, wheel, face) {
    const { shape, colours, materials } = parts;
    const radius = shape.wheel_diameter_cm / 2;
    const { wall, spinner, fan, vanes } = TURBINE;
    const painting = paintedFace(parts, (context) => {
      paintCasing(context, colours);
      context.scale(spinner.radius / FACE_SHARE, spinner.radius / FACE_SHARE);
      paintSpinner(context, colours);
    });
    const deep = partMaterial('accent', darker(colours.accent, 0.5));

    const casing = new THREE.RingGeometry(0.99 * wall * radius, FACE_SHARE * radius, 2 * SEGMENTS);
    wheel.add(onPaintedFace(casing, painting, shape, face, 0.05));
    wheel.add(onFace(wellWall(wall * radius, 0.05), deep, face, 0));
    const floor = new THREE.CircleGeometry(wall * radius, 2 * SEGMENTS);
    wheel.add(onFace(floor, partMaterial('panel', BLACK), face, -WELL_DEPTH));
    // `blades`, from `from` to `to` across each, in shares of its width.
    const add = (blades, material, from, to, lift) => wheel.add(
      onFace(facets(bladeFacets(blades, radius, from, to, lift), face.side), material, face, 0),
    );
    add(vanes, deep, 0, 1);
    add(fan, materials.trim, 0, 0.5);
    add(fan, partMaterial('trim', darker(colours.trim, 0.4)), 0.5, 1);
    // Each blade's front edge, a hair ahead of it.
    add(fan, partMaterial('trim', lighter(colours.trim, 0.6)), 0, 0.13, 0.015);

    const dome = new THREE.RingGeometry(0, spinner.radius * radius, SEGMENTS, 8);
    const points = dome.getAttribute('position');
    for (let i = 0; i < points.count; i++) {
      const out = Math.hypot(points.getX(i), points.getY(i)) / (spinner.radius * radius);
      points.setZ(i, spinner.height * (1 - out ** 2));
    }
    dome.computeVertexNormals();
    wheel.add(onPaintedFace(dome, painting, shape, face, spinner.out));
  },

  // A power core sunk into the wheel: armour plates round a well, one of
  // them in the trim, which shows it turning; coils in the well, wound
  // with bands; and a cut core in the trim, caged in a ring.
  reactor({ shape, colours, materials }, wheel, face) {
    const radius = shape.wheel_diameter_cm / 2;
    const { wall, plates, coils, windings, cage } = REACTOR;
    const pale = partMaterial('accent', lighter(colours.accent, 0.4));
    const steel = partMaterial('accent', STEEL);
    const black = partMaterial('panel', BLACK);
    const inside = partMaterial('accent', darker(colours.accent, 0.55));
    // `outline`, `[x, y]`s in shares of the wheel's radius, `turn` turns
    // round the face, as a shape in cm.
    const turned = (outline, turn) => new THREE.Shape(outline.map(([x, y]) => (
      new THREE.Vector2(x, y).multiplyScalar(radius).rotateAround(new THREE.Vector2(), turn * 2 * Math.PI)
    )));
    // `shapes` as one part, from `from` to `to` cm out from the face.
    const add = (shapes, material, from, to) => wheel.add(onFace(
      new THREE.ExtrudeGeometry(shapes, { depth: to - from, bevelEnabled: false }), material, face, from,
    ));
    const each = (count, shapeAt) => Array.from({ length: count }, (_, i) => shapeAt(i));

    // The well: its rim, its wall, which faces in, and its floor.
    const lip = new THREE.RingGeometry(wall * radius, FACE_SHARE * radius, 2 * SEGMENTS);
    wheel.add(onFace(lip, black, face, 0.02));
    wheel.add(onFace(wellWall(wall * radius, 0.02), inside, face, 0));
    wheel.add(onFace(new THREE.CircleGeometry(wall * radius, 2 * SEGMENTS), black, face, -WELL_DEPTH));

    const arc = (r, steps = 4) => each(steps + 1, (k) => {
      const angle = (2 * k / steps - 1) * plates.half;
      return [r * Math.sin(angle), r * Math.cos(angle)];
    });
    const plate = [...arc(plates.outer), ...arc(plates.inner).reverse()];
    const plated = (chosen) => each(plates.count, (i) => i).filter(chosen)
      .map((i) => turned(plate, i / plates.count));
    add(plated((i) => i === 0), materials.trim, 0.02, plates.out);
    add(plated((i) => i > 0 && i % 3 === 0), pale, 0.02, plates.out);
    add(plated((i) => i % 3 !== 0), materials.accent, 0.02, plates.out);

    // `half` a width at `from` and `to` out from the centre.
    const wedge = (from, to, halfFrom, halfTo) => [
      [-halfFrom, from], [halfFrom, from], [halfTo, to], [-halfTo, to],
    ];
    const coil = (outline) => each(coils, (i) => turned(outline, (i + 0.5) / coils));
    add(coil(wedge(0.38, 0.7, 0.075, 0.14)), black, -0.5, -0.2);
    windings.forEach((r, i) => {
      const half = 0.004 + 0.2 * r;
      add(coil(wedge(r - 0.021, r + 0.021, half, half + 0.005)),
        i === REACTOR.steelWinding ? steel : materials.accent, -0.52, -0.12);
    });

    const ring = new THREE.TorusGeometry(cage * radius, 0.13, 10, 2 * SEGMENTS);
    wheel.add(onFace(ring, pale, face, -0.2));
    add(each(3, (i) => turned(wedge(0.1, cage, 0.05, 0.085), i / 3)), steel, -0.25, -0.09);
    const core = (top, bottom, height, sides) =>
      new THREE.CylinderGeometry(top * radius, bottom * radius, height, sides).rotateX(Math.PI / 2);
    wheel.add(onFace(core(0.19, 0.24, 0.4, 6), materials.trim, face, -0.25));
    wheel.add(onFace(core(0.09, 0.09, 0.1, 3), black, face, -0.02));
  },

  // A tunnel twisting down into the wheel: hexagonal steps, each smaller,
  // deeper and turned back from the last, their sides in the accent
  // colour and black in turn, with one in the trim, which shows it
  // turning.
  hypno(parts, wheel, face) {
    const { shape, colours } = parts;
    const radius = FACE_SHARE * (shape.wheel_diameter_cm / 2);
    const { steps, outer, shrink, turn, rim } = HYPNO;
    // Corner `i` of step `k`'s edge, `[x, y]` in shares of the face's
    // radius, `share` of the way out to it. The last step's inner edge is
    // the middle.
    const corner = (i, k, share = 1) => polar(
      k > steps ? 0 : share * outer * shrink ** k, Math.PI / 2 - (i / 6) * 2 * Math.PI + turn * k,
    );
    const sides = [colours.accent, BLACK, colours.accent, BLACK, colours.trim, BLACK];
    const painting = paintedFace(parts, (context) => {
      for (let k = 0; k < steps; k++) {
        sides.forEach((colour, i) => {
          const black = colour === BLACK;
          fillShape(context, [
            corner(i, k), corner(i + 1, k), corner(i + 1, k + 1), corner(i, k + 1),
          ], black ? colour : darker(colour, 0.055 * k));
          // Its edge, which catches the light.
          fillShape(context, [
            corner(i, k), corner(i + 1, k), corner(i + 1, k, 0.955), corner(i, k, 0.955),
          ], black ? HYPNO.blackEdge : lighter(colour, 0.55));
        });
      }
      fillShape(context, sides.map((_, i) => corner(i, steps)), colours.trim);
    });
    // How far out from the face step `k`'s edge is, in cm: the first two
    // above the wheel's cover, which is under them.
    const out = (k) => {
      if (k === 0) return rim;
      const down = Math.min(k, steps) - 1;
      const deep = (1 - 0.8 ** down) / (1 - 0.8 ** (steps - 1));
      return HYPNO.second - (HYPNO.second + WELL_DEPTH) * deep;
    };
    const at = (i, k) => {
      const [x, y] = corner(i, k);
      return [x * radius, y * radius, out(k)];
    };
    const quads = [];
    for (let k = 0; k <= steps; k++) {
      for (let i = 0; i < 6; i++) quads.push([at(i, k + 1), at(i + 1, k + 1), at(i + 1, k), at(i, k)]);
    }
    wheel.add(onPaintedFace(facets(quads, face.side), painting, shape, face, 0));

    const frame = new THREE.Shape();
    frame.absarc(0, 0, radius, 0, 2 * Math.PI);
    frame.holes.push(new THREE.Path(sides.map((_, i) => new THREE.Vector2(...at(i, 0)))));
    wheel.add(onFace(
      new THREE.ExtrudeGeometry(frame, { depth: rim - 0.03, bevelEnabled: false, curveSegments: SEGMENTS }),
      partMaterial('panel', HYPNO.frame), face, 0.02,
    ));
  },

  // A calm machine dragon with its tail in its mouth, painted round the
  // face: overlapping armour plates in the accent colour, some in the
  // trim, with short fins, round a hexagonal core. Its head leads as the
  // wheel rolls forward, on both sides, chasing its tail.
  ouroboros(parts, wheel, face) {
    const { shape, colours } = parts;
    const painting = paintedFace(parts, (context) => {
      fillCircle(context, 0, 0, 1, BLACK);
      paintHoneycomb(context, darker(colours.trim, 0.78));
      fillArc(context, 0.965, 1, 0, 1, darker(colours.accent, 0.45));
      for (let i = 0; i < 48; i++) {
        if (i % 6 === 5) continue;
        fillArc(context, 0.976, 0.992, i / 48, (i + 0.6) / 48, i % 12 < 2 ? colours.trim : colours.accent);
      }
      paintDragonBody(context, colours);
      paintDragonHead(context, colours);
      paintCore(context, colours);
    });
    const disc = new THREE.CircleGeometry(FACE_SHARE * (shape.wheel_diameter_cm / 2), 2 * SEGMENTS);
    wheel.add(onPaintedFace(disc, painting, shape, face, 0.03));
  },

  // A clockwork model of the planets, over a night sky: a sun, a jewel in a
  // star, with a gear round it, sunk into the wheel; planets that pass over
  // them, each lit from the sun's side; and an edge of teeth pointing in,
  // one of them in the trim, which shows it turning. The sun, the gear and
  // the planets each turn at a speed of their own.
  orrery(parts, wheel, face) {
    addTurningRim(parts, wheel, face, ORRERY.turns, orreryParts);
  },

  // A neural network: nodes and the links between them, in two layers sunk
  // into the wheel that turn against each other, the front one growing
  // from a node in the middle; and an edge of binary, with a block in the
  // trim, which shows it turning.
  neural(parts, wheel, face) {
    addTurningRim(parts, wheel, face, NEURAL.turns, neuralParts);
  },

  // An open hard drive: a shiny platter with data written round it, which
  // spins faster than the wheel, under an arm that stays as it is, as the
  // platter's shine does; and a case with screws, one in the trim, which
  // shows it turning.
  harddrive(parts, wheel, face) {
    addTurningRim(parts, wheel, face, HARD_DRIVE.turns, hardDriveParts);
  },
};

// Adds a rim whose parts turn at speeds of their own to `wheel`, on `face`,
// as `RIM_BUILDERS` takes them. `build(parts)` returns its groups, each in
// x, y facing +z from the middle of the face of a wheel on the robot's
// right: `still`, which turns with the wheel, and one for each of `turns`,
// which turns that far for each turn of the wheel, against it where
// positive: one that turns 1 stays upright.
function addTurningRim(parts, wheel, face, turns, build) {
  const { robot } = parts;
  // The four wheels share its shapes.
  parts.rimGroups ??= build(parts);
  const { still, ...turning } = parts.rimGroups;
  const rim = new THREE.Group();
  rim.position.x = face.x;
  rim.rotation.y = (face.side * Math.PI) / 2;
  // A left wheel's is a right wheel's mirrored, so its x is towards the
  // robot's front on either side.
  rim.scale.x = face.side;
  rim.add(still.clone());
  for (const [name, part] of Object.entries(turning)) {
    const object = part.clone();
    rim.add(object);
    robot.spinners.push({ object, ratio: turns[name], wheel: robot.wheels.indexOf(wheel) });
  }
  wheel.add(rim);
}

// How far out a rim covers a wheel's face, in shares of the wheel's radius.
const FACE_SHARE = 0.88;

// How far into the wheel from its face a rim may go, in cm: any further,
// the end of the hub (`Robot._buildHub`) would show through it.
const WELL_DEPTH = 0.74;

// The pixels across a painting of a wheel's face (`paintedFace`).
const FACE_PX = 1024;
// And across each of `paintPlanets`' planets.
const PLANET_PX = 256;

// The `turbine` rim, its sizes across the face in shares of the wheel's
// radius: the well's edge; its spinner, `height` cm high from `out` cm
// out from the face; and its two rings of blades, as `bladeFacets` takes
// them.
const TURBINE = {
  wall: 0.71,
  spinner: { radius: 0.27, height: 0.34, out: -0.22 },
  fan: { count: 12, inner: 0.2, outer: 0.695, width: 0.42, sweep: 0.42, front: 0.02, back: -0.42 },
  vanes: { count: 11, inner: 0.24, outer: 0.69, width: -0.34, sweep: -0.3, front: -0.72, back: -0.5 },
};

// The `reactor` rim, its sizes across the face in shares of the wheel's
// radius: the well's edge; its armour plates, how far each reaches either
// side of its middle, in radians, and how far out from the face, in cm;
// its coils, how far out each is wound with a band, and which band is
// steel; and the ring round its core.
const REACTOR = {
  wall: 0.72,
  plates: { count: 12, half: 0.225, inner: 0.75, outer: 0.87, out: 0.11 },
  coils: 9, windings: [0.43, 0.5, 0.57, 0.64], steelWinding: 2,
  cage: 0.335,
};

// The `hypno` rim: its steps; how far out the first one's corners are, in
// shares of the face's radius, and each one's size in shares of the
// last's; how far each is turned back from the last, in radians; how far
// out from the face the first two's edges are, in cm; and the colours of
// its frame and of the black sides' edges.
const HYPNO = {
  steps: 11, outer: 0.977, shrink: 0.82, turn: 0.3, rim: 0.12, second: 0.07,
  frame: '#171a23', blackEdge: '#2a2f3d',
};

// The `ouroboros` rim's dragon: how far out its body's middle runs, and
// its thickness at the neck, in shares of the face's radius; its length,
// in radians; and the share of its thickness it loses by the tail's tip.
const DRAGON = { middle: 0.65, thickness: 0.37, length: 0.88 * 2 * Math.PI, taper: 0.78 };

// The `orrery` rim, its sizes across the face in shares of the wheel's
// radius: the well's edge; how far each part turns, as `addTurningRim`
// takes it; the colours of its sky and of the well's wall, the same in
// every scheme; its edge's teeth; its gear; its sun, whose rays reach out
// from the jewel's `setting`, every other one `short`; the fine line round
// its sky, beyond the planets' middles; and its planets, each of radius
// `size` and `out` from the wheel's centre at angle `at`: `ringed`, whose
// rings are turned by `tilt`, and `rocky` turn together, and `moon` with
// the gear.
const ORRERY = {
  wall: 0.648,
  turns: { sun: 0.6, gear: -0.7, planets: 0.45 },
  night: '#080c17', wallColour: '#070b15',
  edge: { teeth: 24, root: 0.82, tip: 0.765 },
  gear: { teeth: 20, inner: 0.395, root: 0.45, tip: 0.53 },
  sun: { jewel: 0.15, setting: 0.195, rays: 16, reach: 0.385, short: 0.3 },
  track: 0.7,
  planets: {
    ringed: { size: 0.172, out: 0.545, at: 2.35, tilt: 0.45 },
    moon: { size: 0.105, out: 0.455, at: -2.2 },
    rocky: { size: 0.142, out: 0.575, at: -0.75 },
  },
  // The black line round the gear and each planet, which keeps them apart
  // from what they pass over.
  ink: 0.012,
};

// The `neural` rim, its sizes across the face in shares of the wheel's
// radius: the well's edge; how far each layer turns, as `addTurningRim`
// takes it; the colour behind it, the same in every scheme; half a link's
// width; the layers, each `out` cm from the face, with its nodes' radius,
// its two rings of nodes from the middle out, and the `seed` of
// `scattered` that places them; its middle: half the width of the links to
// it, its node and the ring round that; and its binary, in two rows of
// `count` digits.
const NEURAL = {
  wall: 0.65,
  turns: { back: -0.35, front: 0.6 },
  ground: '#0b0e1a',
  link: 0.0055,
  layers: {
    back: { out: -0.68, node: 0.02, rings: [{ count: 9, radius: 0.4 }, { count: 14, radius: 0.58 }], seed: 5 },
    front: { out: -0.5, node: 0.03, rings: [{ count: 7, radius: 0.37 }, { count: 11, radius: 0.59 }], seed: 90 },
  },
  middle: { link: 0.007, node: 0.052, ring: { inner: 0.08, outer: 0.098 } },
  binary: [{ count: 40, radius: 0.745, height: 0.045 }, { count: 60, radius: 0.82, height: 0.03 }],
};

// The `harddrive` rim, its sizes across the face in shares of the wheel's
// radius: the well's edge; how far each part turns, as `addTurningRim`
// takes it; its case's screws and the vents between each two; its platter;
// the tracks of data on that, how far out each is; its spindle; and its
// arm: where it turns, the angle it points at, in radians, and how far it
// reaches.
const HARD_DRIVE = {
  wall: 0.65,
  turns: { upright: 1, platter: -1.6 },
  screws: 6, vents: 5,
  platter: 0.62,
  tracks: [0.265, 0.315, 0.365, 0.415, 0.465, 0.515, 0.565], trackWidth: 0.03,
  spindle: { radius: 0.215, cap: 0.15, screws: 6 },
  arm: { x: 0.355, y: -0.37, angle: 1.78, reach: 0.68 },
};

// Returns a number from 0 up to 1, all over the place from one `i` to the
// next. Not `Math.random`, so a rim is the same each time it's built.
function scattered(i) {
  const x = Math.sin(i * 127.1 + 11.7) * 43758.5453;
  return x - Math.floor(x);
}

// Returns what a rim built in groups (`addTurningRim`) makes its parts
// with, for a wheel of `radius` cm:
// - `add(group, geometry, material)` adds `geometry` to `group`.
// - `inCm(points)` returns `points`, `[x, y]`s in shares of `radius`, in cm.
// - `circle(r, x, y, sides)` returns a circle's outline in cm, `r` its
//   radius and `x`, `y` its middle, in shares of `radius`; `sides` is even.
// - `solid(group, outer, hole, from, to, material, bevel)` adds the outline
//   `outer` less `hole`, both in cm, from `from` to `to` cm out from the
//   face, its front edge cut off by `bevel` cm.
// - `flat(group, outer, hole, out, material)` adds the front of what
//   `solid` would, alone, `out` cm out from the face: for a part too thin
//   for its sides to show.
// - `dome(group, x, y, r, from, high, material)` adds a dome `high` cm high
//   from `from` cm out, lit as a whole ball, with `x`, `y` and `r` as
//   `circle` takes them.
function groupTools(radius) {
  const add = (group, geometry, material) => {
    const part = mesh(geometry, material);
    part.castShadow = false;
    group.add(part);
  };
  const inCm = (points) => points.map(([x, y]) => new THREE.Vector2(x * radius, y * radius));
  // `getPoints` takes two steps round an arc for each it's asked for.
  const circle = (r, x = 0, y = 0, sides = 2 * SEGMENTS) =>
    new THREE.Path().absarc(x * radius, y * radius, r * radius, 0, 2 * Math.PI).getPoints(sides / 2);
  const shapeOf = (outer, hole) => {
    const outline = new THREE.Shape(outer);
    if (hole) outline.holes.push(new THREE.Path(hole));
    return outline;
  };
  const solid = (group, outer, hole, from, to, material, bevel = 0) => {
    add(group, new THREE.ExtrudeGeometry(shapeOf(outer, hole), {
      depth: to - from - bevel, bevelEnabled: bevel > 0, bevelSegments: 1,
      bevelSize: bevel, bevelOffset: -bevel, bevelThickness: bevel,
    }).translate(0, 0, from), material);
  };
  const flat = (group, outer, hole, out, material) => {
    add(group, new THREE.ShapeGeometry(shapeOf(outer, hole)).translate(0, 0, out), material);
  };
  const dome = (group, x, y, r, from, high, material) => {
    // Rounder the larger it is: a node takes few sides.
    const sides = Math.min(SEGMENTS, Math.round(6 + 80 * r));
    const ball = new THREE.SphereGeometry(
      r * radius, sides, Math.max(2, Math.round(sides / 4)), 0, 2 * Math.PI, 0, Math.PI / 2,
    ).rotateX(Math.PI / 2);
    const points = ball.getAttribute('position');
    for (let i = 0; i < points.count; i++) points.setZ(i, (points.getZ(i) * high) / (r * radius));
    add(group, ball.translate(x * radius, y * radius, from), material);
  };
  return { add, inCm, circle, solid, flat, dome };
}

// Returns a gear's outline: `count` trapezoid teeth, roots at radius
// `root` and tips at `tip`, in cm, a tooth's middle at angle 0. A
// `tip` inside `root` points the teeth in, as a ring gear's.
function gearOutline(count, root, tip) {
  const pitch = (2 * Math.PI) / count;
  const polar = (angle, r) => new THREE.Vector2(r * Math.cos(angle), r * Math.sin(angle));
  const points = [];
  for (let i = 0; i < count; i++) {
    const middle = i * pitch;
    points.push(
      polar(middle - 0.5 * pitch, root), polar(middle - 0.28 * pitch, root),
      polar(middle - 0.14 * pitch, tip), polar(middle + 0.14 * pitch, tip),
      polar(middle + 0.28 * pitch, root),
    );
  }
  return points;
}

// Returns the `orrery` rim's groups, as `addTurningRim`'s `build`.
function orreryParts(parts) {
  const { shape, colours } = parts;
  const radius = shape.wheel_diameter_cm / 2;
  const { wall, edge, gear, sun, planets, ink } = ORRERY;
  const groups = Object.fromEntries(
    ['still', ...Object.keys(ORRERY.turns)].map((name) => [name, new THREE.Group()]),
  );
  const { accent, trim } = parts.materials;
  const black = partMaterial('panel', BLACK);
  const bright = partMaterial('accent', lighter(colours.accent, 0.6));
  const deep = partMaterial('accent', darker(colours.accent, 0.45));
  const wallMaterial = partMaterial('panel', ORRERY.wallColour);

  const { add, inCm, circle, solid, flat } = groupTools(radius);
  const teeth = ({ teeth: count, root, tip }, grow = 0) =>
    gearOutline(count, (root + grow) * radius, (tip + grow) * radius);
  // The planet `name`: a dome `high` cm high from `from` cm out, lit as a
  // whole ball, showing its part of `paintPlanets`.
  const names = Object.keys(planets);
  const painted = paintedMaterial(
    { length: 2 * names.length, height: 2 }, (context) => paintPlanets(context, colours), PLANET_PX / 2,
  );
  const planet = (group, name, from, high) => {
    const { size, out, at } = planets[name];
    const [x, y] = polar(out * radius, at);
    add(group, new THREE.CircleGeometry((size + ink) * radius, SEGMENTS).translate(x, y, from - 0.01), black);
    const dome = new THREE.SphereGeometry(size * radius, SEGMENTS, 8, 0, 2 * Math.PI, 0, Math.PI / 2)
      .rotateX(Math.PI / 2);
    const points = dome.getAttribute('position');
    const uv = dome.getAttribute('uv');
    for (let i = 0; i < points.count; i++) {
      // A little in from its tile's edge, so none of the next one shows.
      const [across, up] = [points.getX(i), points.getY(i)].map((cm) => 0.5 + (0.49 * cm) / (size * radius));
      uv.setXY(i, (names.indexOf(name) + across) / names.length, up);
      points.setZ(i, (points.getZ(i) * high) / (size * radius));
    }
    add(group, dome.rotateZ(at).translate(x, y, from), painted);
  };

  // The well, the sky on its floor and round it, and the edge.
  const painting = paintedFace(parts, (context) => paintSky(context, colours));
  add(groups.still, wellWall(wall * radius, 0.02), wallMaterial);
  for (const [geometry, out] of [
    [new THREE.CircleGeometry(wall * radius, 2 * SEGMENTS), -WELL_DEPTH],
    [new THREE.RingGeometry(wall * radius, FACE_SHARE * radius, 2 * SEGMENTS), 0.025],
  ]) {
    add(groups.still, overPainting(geometry, shape, 1).translate(0, 0, out), painting);
  }
  solid(groups.still, circle(FACE_SHARE), teeth(edge), 0.03, 0.12, accent, 0.03);
  solid(groups.still, inCm([
    [-0.085, 0.872], [-0.034, 0.74], [0.034, 0.74], [0.085, 0.872],
  ]), null, 0.03, 0.135, trim, 0.02);

  add(groups.still, new THREE.RingGeometry(
    (ORRERY.track - 0.004) * radius, (ORRERY.track + 0.004) * radius, 2 * SEGMENTS,
  ).translate(0, 0, 0.03), deep);

  flat(groups.gear, teeth(gear, ink), circle(gear.inner - ink, 0, 0, SEGMENTS), -0.36, black);
  solid(groups.gear, teeth(gear), circle(gear.inner + 0.02, 0, 0, SEGMENTS), -0.4, -0.27, deep, 0.03);
  // Rounder than the rest, as its corners would show close up.
  const [outside, inside] = [gear.inner + 0.045, gear.inner].map((r) => circle(r, 0, 0, 1.5 * SEGMENTS));
  solid(groups.gear, outside, inside, -0.3, -0.25, accent, 0.02);
  planet(groups.gear, 'moon', -0.22, 0.2);

  // Each ray in two halves, one lit and one not, as if it had a ridge.
  for (let i = 0; i < sun.rays; i++) {
    const long = i % 2 === 0;
    const angle = (i / sun.rays) * 2 * Math.PI;
    const root = 0.9 * sun.setting;
    const tip = polar(long ? sun.reach : sun.short, angle);
    const from = long ? -0.17 : -0.24;
    for (const [half, material] of [[1, long ? bright : accent], [-1, long ? accent : deep]]) {
      const corners = [tip, polar(root, angle + half * 0.24), polar(0.9 * root, angle)];
      solid(groups.sun, inCm(half > 0 ? corners : corners.reverse()), null, from, from + 0.05, material);
    }
  }
  const [setting, hole] = [sun.setting, sun.jewel - 0.01].map((r) => circle(r, 0, 0, SEGMENTS));
  solid(groups.sun, setting, hole, -0.14, -0.06, bright, 0.025);
  // Cut flat on top, and lit as flat facets.
  const jewel = new THREE.CylinderGeometry(0.5 * sun.jewel * radius, sun.jewel * radius, 0.16, 8)
    .rotateX(Math.PI / 2).toNonIndexed();
  jewel.computeVertexNormals();
  add(groups.sun, jewel.translate(0, 0, -0.03), trim);

  // The ringed planet's two rings, as seen from a little above them: their
  // far halves behind the planet and their near halves in front.
  const { ringed } = planets;
  const middle = polar(ringed.out, ringed.at);
  const halfRing = (from, inner, outer) => {
    const arc = (across) => Array.from({ length: SEGMENTS + 1 }, (_, i) => {
      const [x, y] = polar(across, from + (i / SEGMENTS) * Math.PI);
      return [x, 0.27 * y];
    });
    return inCm([...arc(outer), ...arc(inner).reverse()].map(([x, y]) => [
      middle[0] + x * Math.cos(ringed.tilt) - y * Math.sin(ringed.tilt),
      middle[1] + x * Math.sin(ringed.tilt) + y * Math.cos(ringed.tilt),
    ]));
  };
  for (const [from, out] of [[0, 0.03], [Math.PI, 0.118]]) {
    flat(groups.planets, halfRing(from, 0.188, 0.284), null, out + 0.004, black);
    flat(groups.planets, halfRing(from, 0.196, 0.228), null, out + 0.012, accent);
    flat(groups.planets, halfRing(from, 0.237, 0.276), null, out + 0.012, bright);
  }
  planet(groups.planets, 'ringed', 0.055, 0.06);
  planet(groups.planets, 'rocky', 0.045, 0.085);

  const materials = new Set([accent, trim, black, bright, deep, wallMaterial, painting, painted]);
  for (const group of Object.values(groups)) mergeMeshes(group, materials);
  return groups;
}

// Returns the `neural` rim's groups, as `addTurningRim`'s `build`.
function neuralParts(parts) {
  const { shape, colours } = parts;
  const { accent, trim } = parts.materials;
  const radius = shape.wheel_diameter_cm / 2;
  const { wall, layers, middle } = NEURAL;
  const { add, inCm, circle, solid, dome } = groupTools(radius);
  const [still, back, front] = [new THREE.Group(), new THREE.Group(), new THREE.Group()];
  const ground = partMaterial('panel', NEURAL.ground);
  const wallMaterial = partMaterial('trim', darker(colours.trim, 0.6));
  const pale = partMaterial('accent', lighter(colours.accent, 0.3));
  const ivory = partMaterial('accent', IVORY);
  const looks = {
    back: {
      link: partMaterial('trim', mixed(NEURAL.ground, colours.trim, 0.4)),
      node: partMaterial('trim', mixed(NEURAL.ground, colours.trim, 0.7)),
    },
    front: { link: trim, node: partMaterial('trim', lighter(colours.trim, 0.4)) },
  };

  // The well, and round it the binary, between two thin rings.
  add(still, new THREE.CircleGeometry(wall * radius, 2 * SEGMENTS).translate(0, 0, -WELL_DEPTH), ground);
  add(still, wellWall(wall * radius, 0.03), wallMaterial);
  add(
    still,
    overPainting(new THREE.RingGeometry(wall * radius, FACE_SHARE * radius, 2 * SEGMENTS), shape, 1)
      .translate(0, 0, 0.03),
    paintedFace(parts, (context) => paintBinary(context, colours)),
  );
  for (const [inner, outer, to] of [[wall, wall + 0.025, 0.1], [FACE_SHARE - 0.015, FACE_SHARE, 0.09]]) {
    solid(still, circle(outer), circle(inner), 0.02, to, accent);
  }
  solid(still, inCm([
    polar(wall + 0.025, 1.45), polar(FACE_SHARE, 1.47), polar(FACE_SHARE, 1.67), polar(wall + 0.025, 1.69),
  ]), null, 0.03, 0.125, trim, 0.02);

  for (const [name, group] of Object.entries({ back, front })) {
    const { out, node, rings, seed } = layers[name];
    const [near, far] = rings.map(({ count, radius: r }, ring) => Array.from({ length: count }, (_, i) => polar(
      r + 0.03 * (scattered(i + seed + 20 * ring) - 0.5),
      ((i + 0.5 * ring + 0.3 * scattered(i + seed + 40)) / count) * 2 * Math.PI,
    )));
    const links = near.map((from, i) => [from, near[(i + 1) % near.length], NEURAL.link]);
    // Each of the far ring's to the three nearest it.
    for (const to of far) {
      const apart = ([x, y]) => Math.hypot(x - to[0], y - to[1]);
      const nearest = [...near].sort((a, b) => apart(a) - apart(b)).slice(0, 3);
      for (const from of nearest) links.push([from, to, NEURAL.link]);
    }
    if (group === front) for (const to of near) links.push([[0, 0], to, middle.link]);
    add(group, facets(links.map(([from, to, half]) => {
      const [x, y] = polar(half, Math.atan2(to[1] - from[1], to[0] - from[0]) + Math.PI / 2);
      return [
        [from[0] - x, from[1] - y], [to[0] - x, to[1] - y], [to[0] + x, to[1] + y], [from[0] + x, from[1] + y],
      ].map(([across, up]) => [across * radius, up * radius, out]);
    }), 1), looks[name].link);
    [...near, ...far].forEach(([x, y], i) => {
      dome(group, x, y, node, out + 0.005, 0.07, i % 4 ? looks[name].node : pale);
    });
  }

  // The middle one, in its ring.
  const { out } = layers.front;
  const { inner, outer } = middle.ring;
  solid(front, circle(outer, 0, 0, SEGMENTS), circle(inner, 0, 0, SEGMENTS), out - 0.02, out + 0.05, accent);
  add(front, new THREE.CircleGeometry(inner * radius, SEGMENTS).translate(0, 0, out + 0.01), ground);
  dome(front, 0, 0, middle.node, out + 0.02, 0.12, ivory);

  const plain = new Set([
    accent, trim, ground, wallMaterial, pale, ivory, ...Object.values(looks).flatMap(Object.values),
  ]);
  for (const group of [still, back, front]) mergeMeshes(group, plain);
  return { still, back, front };
}

// Returns the `harddrive` rim's groups, as `addTurningRim`'s `build`.
function hardDriveParts(parts) {
  const { shape, colours } = parts;
  const { accent, trim } = parts.materials;
  const radius = shape.wheel_diameter_cm / 2;
  const { wall, screws, vents, spindle, arm } = HARD_DRIVE;
  const { add, inCm, circle, solid, dome } = groupTools(radius);
  const [still, upright, platter] = [new THREE.Group(), new THREE.Group(), new THREE.Group()];
  const black = partMaterial('panel', BLACK);
  const steel = partMaterial('accent', STEEL);
  const dullSteel = partMaterial('accent', darker(STEEL, 0.25));
  const deep = partMaterial('accent', darker(colours.accent, 0.6));
  const written = partMaterial('trim', darker(colours.trim, 0.15));

  // The case: its well, then its screws and vents.
  add(still, new THREE.CircleGeometry(wall * radius, 2 * SEGMENTS).translate(0, 0, -WELL_DEPTH), black);
  add(still, wellWall(wall * radius, 0.03), deep);
  solid(still, circle(FACE_SHARE), circle(wall), 0.02, 0.09, accent, 0.03);
  for (let i = 0; i < screws; i++) {
    const turn = Math.PI / 2 + (i / screws) * 2 * Math.PI;
    const [x, y] = polar(0.795, turn);
    solid(still, circle(0.057, x, y, 12), null, 0.075, 0.086, black);
    dome(still, x, y, 0.045, 0.086, 0.03, i === 0 ? trim : steel);
    solid(still, inCm(Array.from({ length: 12 }, (_, k) => {
      const [across, up] = polar(k % 2 ? 0.014 : 0.026, turn + (k / 12) * 2 * Math.PI);
      return [x + across, y + up];
    })), null, 0.1, 0.12, black);
    for (let k = 0; k < vents; k++) {
      const at = turn + Math.PI / screws + 0.084 * (k - (vents - 1) / 2);
      solid(still, inCm([
        polar(0.745, at - 0.016), polar(0.845, at - 0.016), polar(0.845, at + 0.016), polar(0.745, at + 0.016),
      ]), null, 0.08, 0.1, deep);
    }
  }

  // The platter's shine, which stays put as a reflection does, and the data
  // on it, which turns, a hair in front.
  add(
    upright,
    overPainting(new THREE.CircleGeometry(HARD_DRIVE.platter * radius, 2 * SEGMENTS), shape, 1)
      .translate(0, 0, -0.36),
    paintedFace(parts, (context) => paintPlatter(context, colours)),
  );
  HARD_DRIVE.tracks.forEach((r, track) => {
    let at = 6 * scattered(track);
    const end = at + 2 * Math.PI * (0.45 + 0.35 * scattered(track + 5));
    while (at < end) {
      const long = 0.05 + 0.4 * scattered(13 * at + track);
      if (scattered(7 * at + track) > 0.35) {
        add(platter, new THREE.RingGeometry(
          r * radius, (r + HARD_DRIVE.trackWidth) * radius, Math.max(3, Math.round(9 * long)), 1, at, long,
        ).translate(0, 0, -0.35), scattered(3 * at + track) > 0.68 ? accent : written);
      }
      at += long + 0.05;
    }
  });
  solid(platter, circle(spindle.radius, 0, 0, SEGMENTS), null, -0.36, -0.17, steel, 0.03);
  solid(platter, circle(spindle.cap, 0, 0, SEGMENTS), null, -0.18, -0.12, accent, 0.02);
  for (let i = 0; i < spindle.screws; i++) {
    dome(platter, ...polar(0.18, (i / spindle.screws) * 2 * Math.PI), 0.018, -0.17, 0.03, black);
  }
  solid(platter, inCm(hexagon(0.06)), null, -0.13, -0.09, black);

  // The arm, each point `[along, across]` it, in shares of its reach.
  const onArm = (points) => inCm(points.map(([along, across]) => {
    const [x, y] = polar(arm.reach * along, arm.angle);
    const [dx, dy] = polar(arm.reach * across, arm.angle + Math.PI / 2);
    return [arm.x + x + dx, arm.y + y + dy];
  }));
  solid(upright, onArm([
    [-0.03, -0.225], [0.13, -0.185], [0.77, -0.04], [0.77, 0.04], [0.13, 0.185], [-0.03, 0.225],
  ]), null, -0.3, -0.25, black);
  solid(upright, onArm([
    [0, -0.19], [0.13, -0.16], [0.77, -0.027], [0.77, 0.027], [0.13, 0.16], [0, 0.19],
  ]), onArm([[0.26, -0.066], [0.26, 0.066], [0.54, 0.02], [0.54, -0.02]]), -0.25, -0.08, steel, 0.03);
  solid(upright, onArm([[0.74, -0.029], [0.96, -0.016], [0.96, 0.016], [0.74, 0.029]]), null, -0.26, -0.17, accent);
  // Its head, over the platter.
  solid(upright, onArm([[0.91, -0.045], [1, -0.045], [1, 0.045], [0.91, 0.045]]), null, -0.33, -0.2, black, 0.02);
  solid(upright, circle(0.149, arm.x, arm.y, 24), null, -0.14, -0.12, black);
  dome(upright, arm.x, arm.y, 0.135, -0.12, 0.14, dullSteel);
  solid(upright, circle(0.08, arm.x, arm.y, 24), null, -0.02, 0.05, trim, 0.02);
  solid(upright, inCm(hexagon(0.04).map(([x, y]) => [arm.x + x, arm.y + y])), null, 0.04, 0.065, black);

  const plain = new Set([accent, trim, black, steel, dullSteel, deep, written]);
  for (const group of [still, upright, platter]) mergeMeshes(group, plain);
  return { still, upright, platter };
}

// Returns a material showing a wheel's face as `paint(context)` paints it,
// in shares of the face's radius from its middle: x towards the robot's
// front and y up, on either side of the robot. `parts`, `dressedRobot`'s,
// keeps it, so it's painted once for the four wheels.
function paintedFace(parts, paint) {
  if (!parts.facePainting) {
    parts.facePainting = paintedMaterial({ length: 2, height: 2 }, (context) => {
      context.translate(1, 1);
      paint(context);
    }, FACE_PX / 2);
  }
  return parts.facePainting;
}

// Returns `geometry` on a wheel's face, as `onFace` does, with the part of
// `painting`, a `paintedFace`, that's straight over it.
function onPaintedFace(geometry, painting, shape, face, out) {
  return onFace(overPainting(geometry, shape, face.side), painting, face, out);
}

// Returns `geometry`, drawn as for `onFace` on a wheel on `side`, set to
// show the part of a `paintedFace` that's straight over it.
function overPainting(geometry, shape, side) {
  const across = FACE_SHARE * shape.wheel_diameter_cm;
  const points = geometry.getAttribute('position');
  const uv = new THREE.Float32BufferAttribute(2 * points.count, 2);
  for (let i = 0; i < points.count; i++) {
    uv.setXY(i, 0.5 + (side * points.getX(i)) / across, 0.5 + points.getY(i) / across);
  }
  return geometry.setAttribute('uv', uv);
}

// Returns flat facets for `onFace`, on the wheels on `side`, or for
// `addTurningRim`'s groups where `side` is 1: `quads`, each four corners
// `[x, y, out]` in cm, x towards the robot's front, y up and `out` from
// the face, counterclockwise as seen from the robot's right.
function facets(quads, side) {
  const positions = quads.flatMap((quad) => {
    const [a, b, c, d] = (side > 0 ? quad : [...quad].reverse())
      .map(([x, y, out]) => [side * x, y, out]);
    return [a, b, c, a, c, d].flat();
  });
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  // No two share a corner, so each is lit as flat.
  geometry.computeVertexNormals();
  return geometry;
}

// Returns the wall of a round well in a wheel's face, for `onFace`: facing
// in, from `top` cm out from the face, `radius` cm out from its middle
// there, down to `WELL_DEPTH`, narrowing a little.
function wellWall(radius, top) {
  const depth = top + WELL_DEPTH;
  const wall = new THREE.CylinderGeometry(radius, 0.94 * radius, depth, 2 * SEGMENTS, 1, true)
    .scale(-1, 1, 1)
    .rotateX(Math.PI / 2)
    .translate(0, 0, top - depth / 2);
  wall.computeVertexNormals();
  return wall;
}

// Returns `quads` for `facets`: a ring of `count` curved blades on a wheel
// of `radius` cm, from `inner` to `outer` out from its centre, in shares
// of its radius. Each is about `width` radians wide, back from its front
// edge as the wheel rolls forward, or ahead of it where `width` is
// negative, and swept back by `sweep` by its tip; its front edge is
// `front` cm out from the face and its back edge `back`. Only the strip
// from `from` to `to` across each, in shares of its width, `lift` cm
// further out.
function bladeFacets({ count, inner, outer, width, sweep, front, back }, radius, from, to, lift = 0) {
  const steps = 7;
  const point = (blade, t, across) => {
    const wide = width * (0.75 + 0.45 * Math.sin(0.9 * Math.PI * t));
    const turn = (blade / count) * 2 * Math.PI - sweep * Math.sin(2.2 * t) - wide * across;
    const [x, y] = polar((inner + (outer - inner) * t) * radius, Math.PI / 2 - turn);
    return [x, y, front + (back - front) * across + lift];
  };
  const quads = [];
  for (let blade = 0; blade < count; blade++) {
    for (let i = 0; i < steps; i++) {
      const [near, far] = [i / steps, (i + 1) / steps];
      const quad = [
        point(blade, near, from), point(blade, far, from), point(blade, far, to), point(blade, near, to),
      ];
      quads.push(width > 0 ? quad : quad.reverse());
    }
  }
  return quads;
}

// Paints the `turbine` rim's casing, in `paintedFace`'s space.
function paintCasing(context, colours) {
  const { accent, trim } = colours;
  fillCircle(context, 0, 0, 1, accent);
  fillArc(context, 0.955, 1, 0, 1, darker(accent, 0.45));
  fillArc(context, 0.8, 0.835, 0, 1, BLACK);
  // Four patches of stripes, and between them a slot between two bolts.
  for (let i = 0; i < 4; i++) {
    const patch = (i / 4) * 2 * Math.PI + 0.5;
    const turns = (angle) => angle / (2 * Math.PI);
    fillArc(context, 0.845, 0.945, turns(patch - 0.36), turns(patch + 0.36), BLACK);
    for (let k = -3; k <= 3; k++) {
      const at = patch + 0.1 * k;
      fillShape(context, [
        polar(0.852, at - 0.045), polar(0.938, at + 0.01), polar(0.938, at + 0.06), polar(0.852, at + 0.005),
      ], i === 0 ? trim : lighter(accent, 0.45));
    }
    const slot = patch + Math.PI / 4;
    fillArc(context, 0.885, 0.905, turns(slot - 0.16), turns(slot + 0.16), BLACK);
    for (const side of [-0.27, 0.27]) {
      fillCircle(context, ...polar(0.895, slot + side), 0.024, BLACK);
      fillCircle(context, ...polar(0.895, slot + side), 0.012, STEEL);
    }
  }
}

// Paints the `turbine` rim's spinner, 1 out from the middle.
function paintSpinner(context, colours) {
  fillCircle(context, 0, 0, 1, colours.accent);
  fillCircle(context, 0, 0, 0.86, BLACK);
  const swirl = Array.from({ length: 40 }, (_, i) => polar((0.78 * i) / 39, (-5.2 * i) / 39));
  // Widening from the middle, then closing off in a round end.
  fillShape(context, ribbon(swirl, (t) => 0.06 + 0.34 * t * Math.min(1, (1 - t) / 0.07)), '#ffffff');
}

// Paints a honeycomb of `colour` lines over a wheel's face, in
// `paintedFace`'s space.
function paintHoneycomb(context, colour) {
  const cell = hexagon(0.078, Math.PI / 6);
  for (let row = -8; row <= 8; row++) {
    for (let column = -11; column <= 11; column++) {
      // Every other row half a cell along.
      const [x, y] = [0.15 * (column + (row % 2) / 2), 0.13 * row];
      if (Math.hypot(x, y) > 1.05) continue;
      strokeLoop(context, cell.map(([dx, dy]) => [x + dx, y + dy]), 0.009, colour);
    }
  }
}

// Returns the point on the `ouroboros` rim's dragon `angle` radians back
// along it from its neck, and `n` out from its middle, in shares of its
// thickness there, in `paintedFace`'s space.
function onDragon(angle, n) {
  return polar(DRAGON.middle + n * DRAGON.thickness, Math.PI / 2 + angle);
}

// Paints the `ouroboros` rim's dragon, but for its head: armour plates
// with fins, over a cable.
function paintDragonBody(context, { accent, trim }) {
  const { length, taper } = DRAGON;
  // Half its thickness `angle` back, as `onDragon`'s `n`.
  const half = (angle) => 0.5 * (1 - taper * (angle / length) ** 1.3);
  const lengthwise = (share) => Array.from({ length: 90 }, (_, i) => {
    const angle = (i / 89) * length;
    return onDragon(angle, share * half(angle));
  });
  strokeLine(context, lengthwise(0), 0.075, darker(accent, 0.72));
  for (const share of [-0.35, 0.35]) strokeLine(context, lengthwise(share), 0.014, trim);

  // Each plate's front and back, shorter towards the tail.
  const plates = [];
  for (let from = 0.1; from < length - 0.1;) {
    const long = 0.29 * (1 - (0.62 * from) / length);
    plates.push([from, Math.min(from + long, length - 0.02)]);
    from += long;
  }
  // From the tail, each over the one behind it.
  for (const [i, [front, end]] of [...plates.entries()].reverse()) {
    const long = end - front;
    const back = end - 0.12 * long;
    const [thick, thin] = [half(front), half(back)];
    const colour = i % 5 === 4 ? trim : accent;
    const along = (share) => front + share * long;
    // A strip along the plate, between two shares of its half thickness.
    const strip = (outer, inner) => {
      const edge = (share) => Array.from({ length: 5 }, (_, k) => {
        const t = k / 4;
        return onDragon(front + (back - front) * t, share * (thick + (thin - thick) * t));
      });
      return [...edge(outer), ...edge(inner).reverse()];
    };

    // The fin on its back, in two facets.
    const rise = thick + 0.06 + 0.34 * thick;
    const finTop = [onDragon(along(0.64), rise), onDragon(along(1), rise - 0.03)];
    fillEdged(context, [
      onDragon(along(0.05), 0.8 * thick), ...finTop, onDragon(along(0.87), 0.8 * thin),
    ], trim, 0.014);
    fillShape(context, [
      onDragon(along(0.15), 0.98 * thick), ...finTop, onDragon(along(0.62), thick + 0.45 * (rise - thick)),
    ], lighter(trim, 0.5));

    // The plate, pointed at the back, lit along its top and dark under.
    const plate = strip(1, -1);
    plate.splice(5, 0, onDragon(along(1.06), 0.1 * thin));
    fillEdged(context, plate, colour, 0.016);
    fillShape(context, strip(0.94, 0.6), lighter(colour, 0.5));
    fillShape(context, strip(-0.42, -0.94), darker(colour, 0.45));
    for (const share of [0.26, 0.53]) {
      const rib = half(along(share));
      strokeLine(context, [
        onDragon(along(share), -0.44 * rib), onDragon(along(share) + 0.01, -0.92 * rib),
      ], 0.012, BLACK);
    }
    // A bolt or a seam, in turn.
    const middle = half(along(0.44));
    if (i % 2) {
      fillCircle(context, ...onDragon(along(0.44), 0.08 * middle), 0.045 * middle + 0.004, BLACK);
    } else {
      strokeLine(context, [
        onDragon(along(0.22), 0.2 * middle), onDragon(along(0.56), 0.2 * middle),
        onDragon(along(0.68), -0.12 * middle),
      ], 0.013, BLACK);
    }
  }
}

// Paints the `ouroboros` rim's dragon's head, its mouth closed on the
// tail's tip. Its outlines are `[f, n]`: `f` forward of the neck, in the
// dragon's thicknesses, and `n` as `onDragon`'s.
function paintDragonHead(context, { accent, trim }) {
  const at = ([f, n]) => onDragon((-f * DRAGON.thickness) / DRAGON.middle, n);
  const part = (outline, colour, edge) => fillEdged(context, outline.map(at), colour, edge);
  // A horn laid back, with a band round it.
  part([
    [0.36, 0.52], [0.5, 0.66], [0.12, 0.82], [-0.42, 0.88], [-0.48, 0.8], [-0.02, 0.7], [0.08, 0.5],
  ], IVORY, 0.013);
  part([[0.02, 0.63], [0.2, 0.785], [0.03, 0.835], [-0.14, 0.72]], trim, 0.01);
  // The skull, then the jaw, the brow, the snout and the cheek over it.
  part([
    [-0.2, 0.5], [0.3, 0.62], [0.8, 0.57], [1.12, 0.4], [1.4, 0.3], [1.68, 0.3], [1.86, 0.15],
    [1.88, -0.1], [1.74, -0.32], [1.25, -0.48], [0.5, -0.58], [-0.2, -0.5],
  ], accent, 0.016);
  part([
    [1.84, -0.14], [1.5, -0.22], [1.1, -0.26], [0.82, -0.2], [0.66, -0.06], [0.52, -0.24],
    [0.36, -0.54], [0.5, -0.58], [1.25, -0.48], [1.74, -0.32],
  ], lighter(accent, 0.6), 0.014);
  part([
    [0.3, 0.62], [0.8, 0.57], [1.1, 0.41], [0.82, 0.44], [0.4, 0.46], [-0.12, 0.38], [-0.2, 0.5],
  ], lighter(accent, 0.45), 0.01);
  part([[1.4, 0.3], [1.68, 0.3], [1.85, 0.15], [1.6, 0.17], [1.36, 0.22]], lighter(accent, 0.4), 0.01);
  part([[-0.16, 0.16], [0.2, 0.2], [0.36, 0], [0.22, -0.3], [-0.16, -0.34]], lighter(accent, 0.2), 0.01);
  for (const n of [0.02, -0.16]) fillCircle(context, ...at([0.06, n]), 0.016, BLACK);
  // A nostril.
  strokeLine(context, [at([1.68, 0.12]), at([1.76, 0.05])], 0.016, BLACK);

  // The eye, in a dark socket.
  const socket = [
    [0.54, 0.16], [0.64, 0.33], [0.9, 0.36], [1.13, 0.27], [1.18, 0.12], [1.02, 0], [0.72, 0],
  ];
  part(socket, BLACK, 0.012);
  context.save();
  context.beginPath();
  for (const [f, n] of socket) context.lineTo(...at([0.12 + 0.86 * f, 0.027 + 0.84 * n]));
  context.clip();
  const [x, y] = at([0.9, 0.16]);
  fillCircle(context, x, y, 0.2, PAPER);
  fillCircle(context, x, y, 0.072, trim);
  fillCircle(context, x, y, 0.045, BLACK);
  fillCircle(context, x - 0.022, y + 0.026, 0.019, '#ffffff');
  fillCircle(context, x + 0.022, y - 0.02, 0.009, '#ffffff');
  context.restore();

  // The collar behind it.
  part([[-0.34, 0.6], [-0.16, 0.62], [-0.16, -0.6], [-0.34, -0.58]], trim, 0.014);
  part([[-0.31, 0.53], [-0.19, 0.55], [-0.19, 0.2], [-0.31, 0.2]], lighter(trim, 0.5), 0.004);
}

// Paints the `ouroboros` rim's core, a bolted hexagon round a dial, in
// `paintedFace`'s space.
function paintCore(context, { accent, trim }) {
  fillEdged(context, hexagon(0.345), darker(accent, 0.55), 0.02);
  fillEdged(context, hexagon(0.325), accent, 0.014);
  const [outer, inner] = [hexagon(0.315), hexagon(0.25)];
  // Its upper sides, which catch the light.
  for (const i of [1, 2]) {
    fillShape(context, [outer[i], outer[i + 1], inner[i + 1], inner[i]], lighter(accent, 0.45));
  }
  for (const [x, y] of hexagon(0.285)) fillCircle(context, x, y, 0.017, BLACK);
  fillEdged(context, hexagon(0.235), BLACK, 0.01);
  for (let i = 0; i < 9; i++) {
    fillArc(context, 0.13, 0.19, (i + 0.12) / 9, (i + 0.82) / 9, i % 3 ? accent : trim);
  }
  fillEdged(context, hexagon(0.1, Math.PI / 6), trim, 0.01);
  fillShape(context, [-0.25, 1 / 12, 5 / 12].map((turns) => polar(0.05, turns * 2 * Math.PI)), BLACK);
}

// Paints the `orrery` rim's night sky, in `paintedFace`'s space.
function paintSky(context, { trim }) {
  fillCircle(context, 0, 0, 1, ORRERY.night);
  const faint = mixed(ORRERY.night, trim, 0.4);
  // Not `Math.random`, so the stars are the same each time it's built.
  for (let i = 0; i < 90; i++) {
    const [x, y] = polar(0.4 + 0.48 * ((i * 0.618) % 1), i * 2.39996 + Math.sin(7 * i));
    fillCircle(context, x, y, 0.0025 + 0.004 * ((i * 0.37) % 1), i % 3 ? STEEL : faint);
  }
  const constellations = [
    [[0.3, 0.72], [0.42, 0.6], [0.6, 0.62], [0.72, 0.44]],
    [[0.76, 0.1], [0.82, -0.06], [0.72, -0.2]],
    [[-0.78, -0.1], [-0.68, -0.26], [-0.74, -0.42], [-0.56, -0.5]],
    [[-0.2, -0.76], [-0.02, -0.7], [0.1, -0.8], [0.26, -0.74]],
    [[-0.12, 0.8], [0.04, 0.7]],
  ];
  for (const stars of constellations) {
    strokeLine(context, stars, 0.005, faint);
    stars.forEach(([x, y], i) => fillCircle(context, x, y, i % 2 ? 0.008 : 0.012, PAPER));
  }
}

// Paints the `neural` rim's edge of binary, in `paintedFace`'s space.
function paintBinary(context, { accent, trim }) {
  const { ground, binary } = NEURAL;
  // In shares of the wheel's radius.
  context.scale(1 / FACE_SHARE, 1 / FACE_SHARE);
  fillCircle(context, 0, 0, 1, ground);
  for (const { count, radius, height } of binary) {
    for (let i = 0; i < count; i++) {
      const colour = i % 10 === 0 ? accent : i % 3 ? mixed(ground, trim, 0.55) : trim;
      // A block across `from` to `to` of the digit's place.
      const block = (from, to, high, filled) => fillArc(
        context, radius - high / 2, radius + high / 2, (i + from) / count, (i + to) / count, filled,
      );
      if (scattered(i + count) > 0.5) {
        block(0.35, 0.6, height, colour);
      } else {
        block(0.15, 0.8, height, colour);
        block(0.35, 0.6, 0.4 * height, ground);
      }
    }
  }
}

// Paints the `harddrive` rim's platter, in `paintedFace`'s space: grooved
// metal, tinted by the trim, with a broad shine across it and a fainter
// one.
function paintPlatter(context, { trim }) {
  context.scale(1 / FACE_SHARE, 1 / FACE_SHARE);
  const metal = mixed('#8d98a8', trim, 0.22);
  const wedges = 120;
  for (let i = 0; i < wedges; i++) {
    const angle = ((i + 0.5) / wedges) * 2 * Math.PI;
    const shine = Math.max(0, Math.cos(2 * (angle - 1))) ** 5
      + 0.55 * Math.max(0, Math.cos(3 * (angle - 2.6))) ** 9;
    // Each a little over the next, so no gap shows between them.
    fillArc(
      context, 0, 0.7, i / wedges - 0.0006, (i + 1) / wedges + 0.0006,
      mixed(darker(metal, 0.45), '#ffffff', Math.min(0.92, shine)),
    );
  }
  for (let r = 0.24; r < 0.65; r += 0.018) fillArc(context, r, r + 0.003, 0, 1, darker(metal, 0.5));
}

// Paints the `orrery` rim's planets side by side in the order of
// `ORRERY.planets`, each 1 out from its middle, lit from its left.
function paintPlanets(context, { accent, trim }) {
  // Bands across a planet, each `[y, width, colour]`, turned by `turn` and
  // bowed as if seen from a little above.
  const bands = (turn, list) => {
    context.save();
    context.rotate(turn);
    for (const [y, width, colour] of list) {
      strokeLine(context, Array.from({ length: 25 }, (_, i) => {
        const x = 1.1 * (i / 12 - 1);
        return [x, y + 0.12 * x ** 2 + 0.02 * Math.sin(9 * x + 20 * y)];
      }), width, colour);
    }
    context.restore();
  };
  const { ringed } = ORRERY.planets;
  const surfaces = {
    // Its bands lie along its rings.
    ringed() {
      fillCircle(context, 0, 0, 1, trim);
      bands(ringed.tilt - ringed.at, [
        [-0.95, 0.3, darker(trim, 0.5)], [-0.62, 0.14, lighter(trim, 0.35)],
        [-0.42, 0.2, darker(trim, 0.35)], [-0.1, 0.1, lighter(trim, 0.55)],
        [0.08, 0.16, darker(trim, 0.22)], [0.36, 0.09, lighter(trim, 0.35)],
        [0.52, 0.16, darker(trim, 0.45)], [0.85, 0.3, darker(trim, 0.6)],
      ]);
    },
    // Its craters, each lit on the lip away from the sun.
    moon() {
      fillCircle(context, 0, 0, 1, darker(STEEL, 0.25));
      for (const [x, y, size] of [
        [-0.5, 0.3, 0.24], [-0.3, -0.45, 0.3], [0.1, 0.1, 0.17],
        [-0.72, -0.2, 0.13], [0, 0.66, 0.16], [0.35, -0.3, 0.2],
      ]) {
        fillCircle(context, x + 0.035, y, size, lighter(STEEL, 0.4));
        fillCircle(context, x, y, 0.93 * size, darker(STEEL, 0.6));
        fillCircle(context, x + 0.04, y, 0.72 * size, darker(STEEL, 0.45));
      }
    },
    // Dark plains and an ice cap.
    rocky() {
      fillCircle(context, 0, 0, 1, darker(accent, 0.15));
      bands(0.6, [
        [-0.75, 0.3, darker(accent, 0.55)], [-0.3, 0.12, lighter(accent, 0.3)],
        [-0.08, 0.22, darker(accent, 0.45)], [0.3, 0.07, darker(accent, 0.55)],
        [0.62, 0.16, darker(accent, 0.4)],
      ]);
      fillCircle(context, ...polar(1.12, Math.PI / 2 + 0.6), 0.42, IVORY);
    },
  };
  Object.keys(ORRERY.planets).forEach((name, i) => {
    context.save();
    context.translate(2 * i + 1, 1);
    context.beginPath();
    context.arc(0, 0, 1, 0, 2 * Math.PI);
    context.clip();
    surfaces[name]();
    // Its night side, in two steps, each with its edge bowed away from the
    // sun by `bow`.
    for (const [bow, shade] of [[0.12, 0.4], [0.5, 0.6]]) {
      context.globalAlpha = shade;
      context.fillStyle = ORRERY.night;
      context.beginPath();
      context.arc(0, 0, 1.02, -Math.PI / 2, Math.PI / 2);
      context.ellipse(0, 0, 1.02 * bow, 1.02, 0, Math.PI / 2, -Math.PI / 2, true);
      context.fill();
    }
    context.restore();
  });
}

// Strokes the closed loop through `points`, each `[x, y]`.
function strokeLoop(context, points, width, colour) {
  context.strokeStyle = canvasColour(colour);
  context.lineWidth = width;
  context.lineJoin = 'round';
  context.beginPath();
  for (const [x, y] of points) context.lineTo(x, y);
  context.closePath();
  context.stroke();
}

// Fills the shape through `points`, each `[x, y]`, with a black line
// `edge` wide round it.
function fillEdged(context, points, colour, edge) {
  fillShape(context, points, colour);
  strokeLoop(context, points, edge, BLACK);
}

// Fills the part of a ring round the middle from `inner` to `outer` out,
// and from `from` to `to` turns round it.
function fillArc(context, inner, outer, from, to, colour) {
  const [start, end] = [from * 2 * Math.PI, to * 2 * Math.PI];
  context.fillStyle = canvasColour(colour);
  context.beginPath();
  context.arc(0, 0, outer, start, end);
  context.arc(0, 0, inner, end, start, true);
  context.fill();
}
