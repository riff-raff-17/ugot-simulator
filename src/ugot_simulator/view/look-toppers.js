// The toppers a look (looks.js) can have, on top of the robot. Only for
// show, and keeps to ADR-0038's rules for a look.
//
// In the robot's own frame, as robot.js's: forward is -z, right is +x
// and up is +y, in cm.

import * as THREE from 'three';
import {
  BLACK,
  IVORY,
  LIGHT_CLEARANCE,
  PAPER,
  STEEL,
  alongX,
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

// How far inside the robot's outline a topper keeps, in cm.
const MARGIN = 0.35;

// Each topper adds its parts to the robot; `parts` is `dressedRobot`'s.
// Each leaves the light strips (`Robot`'s `places.lights`) in view; the
// name in view from behind, with or without an arm
// (`test_name_on_the_robot_shows_from_behind`); and the heading arrow in
// view from the Follow camera
// (`test_no_topper_hides_the_heading_arrow_from_the_follow_camera`).
// A topper with somewhere to write the name sets `parts.nameBoard` to
// `{ y, z, width, depth, colour }`: a flat top at height `y`, centred at
// `z`, of that colour.
export const TOPPER_BUILDERS = {
  // A racing wing, bent like a gull's, on two swan necks: flat in the
  // middle, for the name, with slashes painted out to its tips, a smaller
  // blade under it, and end plates like fangs.
  spoiler(parts) {
    const { robot, materials, colours } = parts;
    const { tip, flat, rise, neck } = FANG_WING;
    const wingY = robot.places.top.y + rise;
    const { black, pale } = schemeShades(colours);
    const group = new THREE.Group();

    const painting = paintedMaterial(FANG_WING.painting, (context) => paintFangWing(context, colours), 32);
    group.add(
      mesh(wingBlade(7.4, 4.4, wingY, 0.55, 0.12), painting),
      mesh(wingBlade(9.2, 2.2, wingY - 1.5, 0.3, 0.2), materials.dark),
      mesh(wingBlade(11.3, 0.3, wingY - 1.42, 0.34, 0.2), materials.trim),
    );

    const footY = lidHeight(robot, [[neck.x, 6], [neck.x, 4.6]]) - 0.1;
    const side = new THREE.Group();
    side.add(
      mesh(alongX(fang(0, wingY), 0.3, 0), black, tip + 0.12),
      mesh(alongX(fang(0.28, wingY), 0.5, 0), materials.accent, tip + 0.12),
      mesh(alongX(fang(0.62, wingY), 0.6, 0), black, tip + 0.12),
      mesh(alongX(swanNeck(footY, wingY), neck.width, 0.06), materials.dark, neck.x),
    );
    for (let i = 0; i < 3; i++) {
      const [z, y] = [10.2 + 0.85 * i, wingY - 0.8 + 0.55 * i];
      const gill = outline([[z, y], [z + 0.4, y], [z + 1.1, y + 1.3], [z + 0.85, y + 1.3]]);
      side.add(mesh(alongX(gill, 0.7, 0), i === 1 ? materials.trim : pale, tip + 0.12));
    }
    group.add(side, mirrored(side));
    addMerged(robot, group);
    parts.nameBoard = {
      y: wingY, z: 9.55, width: 2 * flat - 0.4, depth: 2.6, colour: colours.accent,
    };
  },

  // A dune buggy's whip at the back left, on a coiled spring, flying a torn
  // black war banner, `</>` on both its sides in blades: the slash a bolt
  // of lightning.
  antenna({ robot, shape, materials, colours }) {
    const { x, z, coil, height, sweep } = WHIP;
    const steel = partMaterial('accent', STEEL);
    const group = new THREE.Group();
    const round = (top, bottom, high, material, y, sides = 6, at = [x, z]) => group.add(
      mesh(new THREE.CylinderGeometry(top, bottom, high, sides), material, at[0], y, at[1]),
    );

    // On the lid's corner, behind the dark top.
    const under = [[x - 0.6, z + 0.5], [x + 0.6, z - 0.6], [x - 0.6, z], [x, z + 0.7]];
    const foot = lidHeight(robot, under) - 0.05;
    round(0.75, 0.85, 0.7, materials.dark, foot + 0.35);
    round(0.55, 0.62, 0.35, materials.trim, foot + 0.85);
    const coilFrom = foot + 0.9;
    const steps = 11 * coil.turns;
    const spring = new THREE.CatmullRomCurve3(Array.from({ length: steps + 1 }, (_, i) => {
      const [across, along] = polar(coil.radius, (i / 11) * 2 * Math.PI);
      return point(x + across, coilFrom + (i / steps) * coil.height, z + along);
    }));
    group.add(mesh(tube(spring, () => coil.wire, 110, 5), steel));
    const base = coilFrom + coil.height + 0.1;
    round(0.14, 0.14, coil.height + 0.1, materials.dark, coilFrom + coil.height / 2);
    round(0.5, 0.35, 0.35, materials.accent, base);

    const whip = new THREE.QuadraticBezierCurve3(
      point(x, base, z), point(x, base + 6, z - 0.3), point(x, base + height, z + sweep),
    );
    group.add(mesh(tube(whip, (t) => 0.17 - 0.06 * t, 20, 6), materials.dark));
    // An aerial's discs on its tip.
    const tip = whip.getPoint(1);
    const onTip = [tip.x, tip.z];
    round(0.28, 0.28, 0.25, materials.accent, tip.y - 0.1, 6, onTip);
    round(0.07, 0.07, 1.1, steel, tip.y + 0.55, 6, onTip);
    [0.5, 0.38, 0.26].forEach((radius, i) => {
      round(radius, radius, 0.14, i === 1 ? materials.trim : steel, tip.y + 0.25 + 0.27 * i, 12, onTip);
    });

    const onBanner = bannerSurface(whip, shape.length_cm / 2 - MARGIN);
    group.add(mesh(bannerShape(onBanner), paintedMaterial(
      { length: BANNER.length, height: BANNER.painting.height },
      (context) => paintBanner(context, colours),
      32,
    )));
    // Lashed to the whip.
    for (const y of BANNER.lashings) {
      const { at } = onBanner(0, y);
      const up = onBanner(0, y + 0.1).at.sub(at).normalize();
      for (const [radius, long, material] of [[0.21, 0.46, steel], [0.27, 0.14, materials.trim]]) {
        const lashing = turnedTo(new THREE.CylinderGeometry(radius, radius, long, 6), up);
        group.add(mesh(lashing, material, ...at.toArray()));
      }
    }
    addMerged(robot, group);
  },

  // A hypercar's tail behind the controller block: three hexagonal
  // exhausts twisting inwards, between slatted vents and swept fins, over
  // a diffuser's blades, with louvres down its cover.
  exhausts({ robot, materials, colours }) {
    const { black, pale } = schemeShades(colours);
    const group = new THREE.Group();
    // Heights here are from the highest the tail may reach under the back
    // light strip; only the fins, clear of its ends, are higher.
    group.position.y = robot.places.lights.bottom - LIGHT_CLEARANCE;

    // The body, wider towards the back, and the dark panel on its back.
    const section = (width, top, bottom, z) => {
      const half = [
        [0.55 * width, top], [width, top - 0.5], [0.98 * width, top - 1.7], [0.55 * width, bottom],
      ];
      return [...half, ...half.map(([x, y]) => [-x, y]).reverse()].map(([x, y]) => point(x, y, z));
    };
    group.add(
      mesh(loft([
        section(3.6, -0.2, -3.8, 5.8), section(4.3, -0.1, -4, 9.4), section(4.7, -0.3, -4.2, 12.3),
      ]), materials.body),
      mesh(loft([section(4.55, -0.45, -4.05, 12.25), section(4.3, -0.65, -3.9, 12.6)]), black),
    );
    for (let i = 0; i < 5; i++) {
      const half = 1.9 - 0.12 * i;
      const louvre = [[0, 0], [0.55, 0.16], [0.62, 0.05], [0.1, -0.12]];
      const ends = [-half, half].map((x) => louvre.map(
        ([z, y]) => point(x, y - 0.16 - 0.02 * i, 7.75 + 0.86 * i + z),
      ));
      group.add(mesh(loft(ends), i === 2 ? materials.trim : materials.accent));
    }
    const deep = partMaterial('accent', darker(colours.accent, 0.4));
    const steps = [pale, black, materials.accent, black, deep, black, materials.trim];
    for (const { x, y, turn } of TAIL.exhausts) group.add(twistingExhaust(x, y, turn, steps, black));

    const blade = (x, material) => {
      const lift = 0.16 * x;
      return [
        mesh(alongX(outline([
          [8.5, -3.7], [12.4, -3.7], [13.9, lift - 6.1], [13.2, lift - 6.3], [11, -5.5],
        ]), 0.2, 0), materials.dark, x),
        mesh(alongX(outline([
          [13.75, lift - 6.25], [14.05, lift - 6.2], [13.1, -4.6], [12.8, -4.6],
        ]), 0.28, 0), material, x),
      ];
    };
    group.add(...blade(0, materials.trim));

    const side = new THREE.Group();
    side.add(...blade(2.7, materials.accent), ...blade(3.3, materials.accent));
    // The edge round the back, open in the middle.
    side.add(mesh(new THREE.ExtrudeGeometry(outline([
      [0.9, -0.24], [2.6, -0.24], [4.75, -0.8], [4.68, -2.1], [2.7, -4.25],
      [2.45, -4], [4.35, -2], [4.4, -1], [2.5, -0.55], [0.9, -0.55],
    ]), { depth: 0.45, bevelEnabled: false }), materials.accent, 0, 0, 12.25));
    for (let i = 0; i < 4; i++) {
      const vent = mesh(
        new THREE.BoxGeometry(1.9 - 0.32 * i, 0.16, 0.4), i === 1 ? materials.trim : pale,
        2.95 - 0.12 * i, -1.05 - 0.5 * i, 12.62,
      );
      vent.rotation.z = 0.12;
      side.add(vent);
    }
    // The fin, each layer `inset` cm inside the last.
    for (const [inset, thick, material] of [
      [0, 0.22, black], [0.22, 0.34, materials.accent], [0.62, 0.42, materials.body],
    ]) {
      side.add(mesh(alongX(outline([
        [6.4 + 2.4 * inset, 0.4 * inset - 0.6], [10.4 + 0.6 * inset, 2.1 - inset],
        [14.2 - 0.8 * inset, 2.5 - inset], [13.5 - 0.9 * inset, 1], [12.7 - 0.8 * inset, 0.4 * inset - 0.8],
      ]), thick, 0), material, TAIL.finX));
    }
    for (let i = 0; i < 3; i++) {
      const z = 9.8 + 0.95 * i;
      const slash = outline([[z, -0.05], [z + 0.42, -0.05], [z + 1.1, 1.35], [z + 0.8, 1.35]]);
      side.add(mesh(alongX(slash, 0.5, 0), i === 1 ? materials.trim : pale, TAIL.finX));
    }
    group.add(side, mirrored(side));
    addMerged(robot, group);
  },

  // Twin jet engines over the back, either side of the dark top, joined by
  // a swept wing on a pylon: armour plates open in saw teeth on the bare
  // engine, with a fan in the intake and a turbine in the nozzle, which
  // spin as the robot drives.
  afterburner({ robot, materials, colours }) {
    const { top } = robot.places;
    const { apart, rise, front } = JET;
    const group = new THREE.Group();
    const { still, ...turning } = jetEngine(materials, colours);
    for (const side of [-1, 1]) {
      const engine = new THREE.Group();
      engine.position.set((side * apart) / 2, top.y + rise, front);
      engine.scale.x = side;
      engine.add(still.clone());
      group.add(engine);
      for (const [name, part] of Object.entries(turning)) {
        const object = part.clone();
        engine.add(object);
        robot.spinners.push({ object, ratio: JET.turns[name] });
      }
    }

    // The wing, clear of the name on the dark top, seen from behind: across
    // it at `x`, from `from` to `to` along z.
    const across = (x, from, to, y, thick) => [
      [from, 0], [from + 0.5, thick], [to, 0.6 * thick], [to, 0], [from + 0.5, -thick],
    ].map(([z, up]) => point(x, top.y + y + up, z));
    const wing = (inner, outer, lift) => loft([
      across(-4, ...outer, 2.3 + lift, 0.2), across(-1, ...inner, 1.5 + lift, 0.25),
      across(1, ...inner, 1.5 + lift, 0.25), across(4, ...outer, 2.3 + lift, 0.2),
    ]);
    const foot = top.y - 0.4;
    const pylon = outline([[4.9, foot], [6.6, foot], [10, top.y + 1.4], [8, top.y + 1.4]]);
    group.add(
      mesh(wing([7.6, 10.6], [8, 11.2], 0), materials.dark),
      mesh(wing([10.3, 10.95], [10.9, 11.55], 0.05), materials.accent),
      mesh(alongX(pylon, 0.9, 0.1), materials.dark),
    );
    addMerged(robot, group, robot.spinners.map(({ object }) => object));
  },

  // A dragon's wings, raised either side of the dark top and opening out as
  // they sweep back: veined skin billowing between its finger bones, which
  // end in ivory claws, and joined to its arm, two bones in armour plates of
  // the robot's own colours, with a cap on the elbow like its motors'; and
  // fins down its spine.
  wings({ robot, shape, materials, colours }) {
    const { top } = robot.places;
    const { black } = schemeShades(colours);
    const ivory = partMaterial('trim', IVORY);
    const { joints, tips, front, tall, upperArm, forearm } = WINGS;
    const [rootX, rootY] = [top.width / 2 + 0.1, top.y - 0.5];
    const across = shape.width_cm / 2 - MARGIN - rootX;
    const back = shape.length_cm / 2 - MARGIN;
    // `[x, h, s]`, as `WINGS` gives points, on the right wing.
    const place = ([x, h, s]) => point(rootX + across * x, rootY + tall * h, front + s * (back - front));
    const wing = new THREE.Group();
    const add = (geometry, material, at = point(0, 0, 0)) => wing.add(mesh(geometry, material, ...at.toArray()));
    const [shoulder, elbow, wrist, thumb] = [
      joints.shoulder, joints.elbow, joints.wrist, joints.thumb,
    ].map(place);

    const skin = paintedMaterial(WINGS.painting, (context) => paintWing(context, colours), 256);
    const bones = tips.map((tip, i) => {
      const end = place(tip);
      // Bowed up, the top one the most.
      const middle = wrist.clone().lerp(end, 0.5).add(point(0.25, 0.75 - 0.25 * i, 0));
      return new THREE.CatmullRomCurve3([wrist, middle, end]);
    });
    // The skin's last edge is down the middle of the arm, inside it.
    const edges = [...bones, new THREE.CatmullRomCurve3([
      wrist, wrist.clone().lerp(elbow, 0.6), elbow, elbow.clone().lerp(shoulder, 0.55),
    ])];
    const inward = point(-0.8, 0.2, 0.5).normalize();
    const panels = edges.length - 1;
    for (let k = 0; k < panels; k++) {
      // From one edge to the next, `v`, and out from the wrist, `t`: shorter
      // midway between them, and sagging outwards.
      const panel = new THREE.PlaneGeometry(1, 1, 8, 8);
      bend(panel, (v, t) => [(k + v) / panels, t], (u, t) => {
        const v = u * panels - k;
        const between = Math.max(0, Math.sin(Math.PI * v));
        const reach = t * (1 - 0.28 * between ** 0.9);
        return edges[k].getPoint(reach).lerp(edges[k + 1].getPoint(reach), v)
          .addScaledVector(inward, -0.75 * between * Math.sin(0.8 * Math.PI * t));
      });
      add(twoSided(panel), skin);
    }
    bones.forEach((bone, i) => {
      const short = new THREE.CatmullRomCurve3([0, 0.3, 0.6, 0.92].map((t) => bone.getPoint(t)));
      add(tube(short, (t) => (i === 0 ? 0.34 : 0.26) - 0.15 * t, 10, 6), materials.dark);
      add(cone(bone.getPoint(0.9), bone.getPoint(1), 0.2), ivory);
    });

    // A six-sided rod along `direction`, `long` cm, its middle at `at`,
    // `from` cm in radius at its start and `to` at its end.
    const rod = (at, direction, long, from, to, material) => add(
      turnedTo(new THREE.CylinderGeometry(to, from, long, 6).rotateY(Math.PI / 6), direction), material, at,
    );
    // An arm's bone: a black core in plates, each narrowing into the wide
    // start of the next, which the accent colour edges.
    const armBone = (start, end, { plates, from, to }) => {
      const along = end.clone().sub(start);
      const long = along.length();
      const direction = along.normalize();
      const at = (t) => start.clone().lerp(end, t);
      const thick = (t) => from + (to - from) * t;
      rod(at(0.5), direction, long, 0.6 * from, 0.6 * to, black);
      for (let i = 0; i < plates; i++) {
        const [near, far] = [(i + 0.08) / plates, (i + 0.98) / plates];
        rod(
          at((near + far) / 2), direction, long * (far - near), thick(near), 0.74 * thick(far),
          i % 2 ? materials.dark : materials.body,
        );
        rod(at(near), direction, 0.16, 1.06 * thick(near), thick(near), materials.accent);
      }
      return direction;
    };
    const raised = armBone(shoulder, elbow, upperArm);
    armBone(elbow, wrist, forearm);

    // The shoulder, sunk into the lid.
    add(new THREE.CylinderGeometry(1, 1.45, 1.1, 8).scale(0.85, 1, 1.15), materials.dark, shoulder);
    rod(shoulder.clone().addScaledVector(raised, 1), raised, 0.24, 1.3, 1.12, materials.trim);
    // The elbow: a cap on each side, and a spur behind.
    add(new THREE.IcosahedronGeometry(0.92, 1), materials.dark, elbow);
    const outward = point(1, 0.15, -0.1).normalize();
    for (const side of [1, -1]) {
      for (const [size, out, material] of [[0.78, 0.72, black], [0.56, 0.78, materials.accent], [0.36, 0.82, black]]) {
        add(
          turnedTo(new THREE.CylinderGeometry(size, size, 0.3, 16), outward), material,
          elbow.clone().addScaledVector(outward, side * out),
        );
      }
    }
    add(cone(elbow.clone().add(point(0, 0, 0.4)), elbow.clone().add(point(0.1, -0.5, 2.3)), 0.42), ivory);
    const claw = new THREE.QuadraticBezierCurve3(
      wrist, wrist.clone().lerp(thumb, 0.6).add(point(0, 0.6, -0.2)), thumb,
    );
    add(tube(claw, (t) => 0.36 - 0.34 * t, 8, 6), ivory);
    add(new THREE.IcosahedronGeometry(0.56), materials.trim, wrist);

    const group = new THREE.Group();
    group.add(wing, mirrored(wing));
    const foot = top.y - 0.6;
    for (const [z, high, material] of [[5, 1.5, materials.accent], [6, 1.1, materials.trim]]) {
      const fin = outline([[z - 0.3, foot], [z + 0.6, foot], [z + 1.2, foot + high]]);
      group.add(mesh(alongX(fin, 0.4, 0), material));
    }
    addMerged(robot, group);
  },

  // A processor's cooler, far too big for it: a tower of fins behind the
  // controller block, on heat pipes out of a cold plate on the lid, with
  // coolant hoses down to the lid's sides, and a fan on its front and its
  // back, which spin as the robot drives. The name goes on top.
  cooler(parts) {
    const { robot, materials, colours } = parts;
    const { top } = robot.places;
    const { z, fins, fan, pipes } = COOLER;
    const { black } = schemeShades(colours);
    const steel = partMaterial('accent', STEEL);
    const group = new THREE.Group();
    const add = (geometry, material, x, up, along) => group.add(mesh(geometry, material, x, top.y + up, along));
    // Flat, its corners cut off, and `inset` cm smaller than the top plate.
    const plate = (inset, thick) => {
      const [x, along, cut] = [4.1 - inset, 1.7 - inset, 0.6];
      const corners = [[x, along - cut], [x - cut, along], [cut - x, along], [-x, along - cut]];
      return new THREE.ExtrudeGeometry(
        outline([...corners, ...corners.map(([a, b]) => [-a, -b])]), { depth: thick, bevelEnabled: false },
      ).rotateX(-Math.PI / 2);
    };
    for (let i = 0; i < fins.count; i++) {
      add(plate(0.2, 0.2), i % 3 === 2 ? materials.accent : steel, 0, fins.from + i * fins.apart, z);
    }
    add(plate(0, 0.3), black, 0, fins.from - 0.55, z);
    add(plate(0, 0.35), materials.accent, 0, COOLER.high - 0.35, z);

    add(new THREE.BoxGeometry(6, 0.9, 1.9), black, 0, -0.1, 5.4);
    for (const x of pipes) {
      // Up to the lowest fin, and its end out of the top plate.
      const pipe = new THREE.CatmullRomCurve3([
        point(0.8 * x, top.y - 0.2, 5), point(0.85 * x, top.y + 0.3, 7.2),
        point(x, top.y + 1.2, 9.8), point(x, top.y + fins.from, z + 0.85),
      ]);
      const material = Math.abs(x) > 2 ? materials.accent : materials.trim;
      group.add(mesh(tube(pipe, () => 0.36, 6, 5, true), material));
      add(new THREE.CylinderGeometry(0.22, 0.42, 0.4, 7), materials.trim, x, COOLER.high + 0.15, z + 0.85);
    }
    for (const side of [-1, 1]) {
      const hose = new THREE.CatmullRomCurve3([
        [3.8, 8.4, z], [6, 8.2, 10.4], [6.6, 4, 7.6], [5.3, 0.6, 4.4], [3.9, -0.4, 3.4],
      ].map(([x, up, along]) => point(side * x, top.y + up, along)));
      group.add(mesh(tube(hose, () => 0.5, 9, 6, true), side > 0 ? materials.trim : materials.accent));
      for (const t of [0.03, 0.93]) {
        const collar = turnedTo(new THREE.CylinderGeometry(0.75, 0.75, 0.6, 6), hose.getTangentAt(t));
        group.add(mesh(collar, black, ...hose.getPointAt(t).toArray()));
      }
    }

    // Each fan's frame, the ring round its hole, its screws and its hub,
    // which is round, so needn't turn.
    const circle = (radius) => Array.from({ length: fan.sides }, (_, i) => (
      polar(radius, (i / fan.sides) * 2 * Math.PI)
    ));
    const [wide, cut] = [fan.half, fan.half - 0.8];
    const frame = outline([
      [-wide, -cut], [-cut, -wide], [cut, -wide], [wide, -cut], [wide, cut], [cut, wide], [-cut, wide], [-wide, cut],
    ]);
    frame.holes.push(outline(circle(fan.radius)));
    const fans = [-1, 1].map((way) => {
      const at = z + way * fan.out;
      const facing = (geometry) => (way > 0 ? geometry : geometry.rotateY(Math.PI));
      add(
        new THREE.ExtrudeGeometry(frame, { depth: 0.9, bevelEnabled: false }).translate(0, 0, -0.45),
        black, 0, fan.up, at,
      );
      add(
        facing(new THREE.RingGeometry(fan.radius - 0.1, fan.radius + 0.24, fan.sides)),
        materials.accent, 0, fan.up, at + way * 0.48,
      );
      const corner = fan.half - 0.55;
      for (const [x, y] of [[-corner, -corner], [corner, -corner], [-corner, corner], [corner, corner]]) {
        add(facing(new THREE.CircleGeometry(0.25, 6)), materials.trim, x, fan.up + y, at + way * 0.48);
      }
      add(new THREE.CylinderGeometry(0.85, 0.85, 0.8, 10).rotateX(Math.PI / 2), black, 0, fan.up, at + way * 0.05);
      add(facing(new THREE.CircleGeometry(0.5, 3, Math.PI / 2)), materials.accent, 0, fan.up, at + way * 0.46);

      const blades = new THREE.Group();
      blades.position.set(0, top.y + fan.up, at);
      blades.add(mesh(
        fanBlades(9, 0.3, 1.32, 0.6).scale(fan.blade, fan.blade, 1.3), materials.trim,
      ));
      group.add(blades);
      robot.spinners.push({ object: blades, ratio: way * fan.turns });
      return blades;
    });
    addMerged(robot, group, fans);
    parts.nameBoard = {
      y: top.y + COOLER.high, z: z - 0.5, width: 6.2, depth: 1.9, colour: colours.accent,
    };
  },

  // A scorpion's tail from the middle of the lid's back, in armour plates
  // edged in the scheme's colours, with spines: out to the left, up, and
  // forward over the robot, clear of the name, to its sting, a USB plug.
  scorpion({ robot, materials, colours }) {
    const { top } = robot.places;
    const { path, plates, bare, thick, section } = SCORPION;
    const { black, pale } = schemeShades(colours);
    const steel = partMaterial('accent', STEEL);
    const group = new THREE.Group();
    const add = (geometry, material) => group.add(mesh(geometry, material));
    const tail = new THREE.CatmullRomCurve3(path.map(([x, up, z]) => point(x, top.y + up, z)));
    // The ways across a part pointing along `direction`: level, and out to
    // the tail's back.
    const ways = (direction) => {
      const across = point(1, 0, 0).projectOnPlane(direction).normalize();
      return [across, across.clone().cross(direction)];
    };
    add(tube(tail, (t) => 1.05 - 0.45 * t, 12, 5, true), black);
    // The ball at its root, sunk into the lid, which fills the first plate's
    // end.
    group.add(mesh(new THREE.SphereGeometry(1.2, 10, 6), black, ...tail.getPoint(0).toArray()));
    for (let i = 0; i < plates; i++) {
      const [start, end] = [tail.getPointAt(i / plates), tail.getPointAt((i + 0.86) / plates)];
      const direction = end.clone().sub(start).normalize();
      const [across, back] = ways(direction);
      const size = thick.from + ((thick.to - thick.from) * i) / (plates - 1);
      const ring = (at, share) => section.map(([x, y]) => (
        at.clone().addScaledVector(across, share * size * x).addScaledVector(back, share * size * y)
      ));
      const middle = start.clone().lerp(end, 0.55);
      add(loft([ring(start, 0.72), ring(middle, 1), ring(end, 0.93)], { open: true }), materials.body);
      const edge = [-0.12, 0.16].map((past) => end.clone().addScaledVector(direction, past));
      add(loft([ring(edge[0], 1), ring(edge[1], 0.96)]), i % 3 === 2 ? materials.trim : materials.accent);
      if (i < bare) continue;
      const root = middle.addScaledVector(back, 0.85 * size);
      add(cone(
        root, root.clone().addScaledVector(back, 0.95 * size).addScaledVector(direction, 0.9), 0.36 * size,
      ), pale);
    }

    // The plug, from the tail's end: each box from `from` to `to` cm along
    // it, `x` by `y` cm either side of its middle, and `taper` times that at
    // its end.
    const direction = point(0, -0.62, -0.78).normalize();
    const [across, back] = ways(direction);
    for (const [from, to, x, y, material, taper = 1] of [
      [-0.6, 0.5, 1.15, 0.8, black, 1.25], [0.5, 2.3, 1.5, 1.02, materials.accent, 0.92],
      [0.9, 1.9, 1.6, 0.5, black], [1.2, 1.6, 0.8, 1.12, materials.trim],
      [2.3, 4.3, 1, 0.5, steel], [4.2, 4.33, 0.86, 0.37, black], [4.2, 4.36, 0.8, 0.12, pale],
    ]) {
      add(loft([[from, 1], [to, taper]].map(([along, share]) => (
        [[-x, -y], [x, -y], [x, y], [-x, y]].map(([a, b]) => tail.getPoint(1)
          .addScaledVector(direction, along)
          .addScaledVector(across, share * a)
          .addScaledVector(back, share * b))
      ))), material);
    }
    addMerged(robot, group);
  },
};

// The `spoiler` topper: how far out its tips are, and its flat middle's
// ends; how high the wing's top is above the robot's; its swan necks'
// middles and width; all in cm; and its painting's size, in cm, which
// `paintFangWing` and `wingBlade` lay over it from above, its back edge
// at z = `back`.
const FANG_WING = {
  tip: 9.1, flat: 4.1, rise: 3.4, neck: { x: 2.75, width: 0.4 },
  painting: { length: 20, height: 8.5, back: 14.5 },
};

// The `antenna` topper, in cm: where it stands; its spring's radius,
// turns, height and wire's radius; and how far its whip's tip is above the
// spring and behind it.
const WHIP = {
  x: -3.1, z: 5.15,
  coil: { radius: 0.42, turns: 6, height: 2.1, wire: 0.12 },
  height: 9.8, sweep: 1.6,
};

// The banner it flies, in units of the banner's own: x along it from the
// whip, up to `length`, and y up it, up to `height`. `from` and `to` are how
// far up the whip that is, in shares of the whip; `lashings`, the heights
// it's tied at; `cloth`, its outline; and `ribbons`, those of what is torn
// off behind it. A blade is a line through `spine`, `widths` across at each
// of its points, with a ridge along it, and its two faces' colours are
// numbers in `paintBanner`'s row of them.
//
// Its painting has the banner's own space at the bottom, then a row for the
// ribbons, whose colours go by x alone, and one for the blades, a colour to
// each unit of x.
const BANNER = {
  length: 8, height: 7, from: 0.25, to: 0.99,
  lashings: [0.95, 6],
  cloth: [
    [0, 0.8], [1.2, 0.55], [2.1, 0.95], [3.2, 0.5], [4.4, 0.8], [5.6, 0.35], [7.3, 0], [6.3, 0.85],
    [5.7, 1.25], [6.9, 1.4], [7.9, 1.2], [7.1, 1.95], [6.3, 2.2], [7, 2.65], [7.7, 2.7], [7.98, 3.2],
    [7.2, 3.5], [6.6, 3.75], [7.2, 4.2], [7.9, 4.3], [7.1, 4.9], [6.1, 4.85], [6.7, 5.4], [7.6, 5.85],
    [7.9, 6.5], [6.4, 6.3], [5.2, 6], [4.1, 6.45], [3, 6.3], [1.9, 6.5], [0, 6.2],
  ],
  ribbons: [
    [[6, 5.9], [7.2, 6.3], [7.95, 7.1], [7.1, 6.75], [6, 6.7], [4.5, 6.1]],
    [[6.2, 4.6], [7.3, 4.75], [7.95, 5.35], [7.3, 5.2], [6.4, 5.35], [5.5, 5.1]],
    [[6.2, 1.5], [7.2, 1.75], [7.95, 2], [7.2, 2.25], [6.3, 2.35], [5.6, 1.95]],
    [[4.5, 0.3], [5.4, 0], [6.6, -0.35], [6, 0.5], [5, 0.8], [3.7, 1]],
  ],
  less: {
    spine: [[2.4, 5.8], [1.45, 4.53], [0.25, 3.45], [1.45, 2.37], [2.4, 1.1]],
    widths: [0.05, 0.75, 1.1, 0.75, 0.05], faces: [0, 1],
  },
  more: {
    spine: [[4.4, 5.8], [5.35, 4.53], [6.55, 3.45], [5.35, 2.37], [4.4, 1.1]],
    widths: [0.05, 0.75, 1.1, 0.75, 0.05], faces: [1, 0],
  },
  // Its x from the bolt's middle, before it leans (`bannerShape`).
  bolt: {
    middle: 3.5, spine: [[0.8, 5.75], [-0.62, 3.1], [0.62, 3.8], [-0.8, 1.15]],
    widths: [0.08, 0.9, 0.9, 0.08], faces: [2, 3],
  },
  painting: { height: 8.6, ribbons: 7, blades: 8 },
};

// The `exhausts` topper, in cm: its exhausts' middles, `y` as heights are
// in it, and which way each twists; how far out their corners are; and how
// far out its fins stand.
const TAIL = {
  exhausts: [{ x: 0, y: -1.52, turn: 1 }, { x: -1.12, y: -3.45, turn: 1 }, { x: 1.12, y: -3.45, turn: -1 }],
  radius: 1.08, finX: 3.9,
};

// The `afterburner` topper, in cm: how far apart its engines' axes are, how
// far above the robot's top, and where their fronts are along z; each
// engine's length, and its cowls', which `paintCowl` paints; the sides on
// its round parts, and on its cowls, an even number for their saw teeth;
// its petals in each row; and how far each part turns for each turn of the
// wheels.
const JET = {
  apart: 10.7, rise: 3.1, front: 1, length: 13.1, cowlLength: 10,
  sides: 20, cowlSides: 24, petals: 12,
  turns: { fan: 4, turbine: -3 },
};

// The `wings` topper: where it starts along z, and how tall it is, in cm;
// its points, `[x, h, s]`, in shares: `x` out from the wing's root to the
// robot's outline, `h` up from its root, and `s` from its front to the
// robot's back, its fingers' tips from the top one down; and each bone of
// its arm, how thick it is at each end, in cm, and its plates. Its painting
// is `paintWing`'s size, in units of its own.
const WINGS = {
  front: -1.2, tall: 10.6,
  joints: {
    shoulder: [0.02, 0.03, 0.2], elbow: [0.4, 0.37, 0.46],
    wrist: [0.5, 0.8, 0.06], thumb: [0.54, 0.98, -0.09],
  },
  tips: [[0.86, 1, 0.5], [1, 0.8, 0.84], [1, 0.5, 1], [0.84, 0.2, 0.96]],
  upperArm: { plates: 3, from: 1.12, to: 0.7 },
  forearm: { plates: 4, from: 0.78, to: 0.38 },
  painting: { length: 1, height: 1 },
};

// The `cooler` topper, in cm, heights above the robot's top: its tower's
// middle along z, and how high it is, far enough back and low enough for
// the Follow camera to see the heading arrow over it; its fins; its fans'
// middles, how far from the tower's, half their frames' width, their
// frames' holes and the sides on those, how many times `fanBlades`' size
// their blades are, and how far they turn for each turn of the wheels; and
// how far across each of its pipes is.
const COOLER = {
  z: 11.1, high: 10.5,
  fins: { count: 9, from: 3.1, apart: 0.78 },
  fan: { up: 6.4, out: 2, half: 3.5, radius: 3.05, sides: 20, blade: 2.17, turns: 3 },
  pipes: [-2.9, -1, 1, 2.9],
};

// The `scorpion` topper, in cm: the tail's path, `[x, up, z]`, `up` from
// the robot's top; its plates, how many of the first have no spine, as it
// would hide the back light strip, how thick the first and last are, and an
// outline across one, `[x, y]` in shares of that, y out to the tail's back.
const SCORPION = {
  path: [
    [0, -0.5, 5.9], [-2.5, 0.4, 7.3], [-5.2, 2.7, 9.8], [-6.2, 7.2, 11.2],
    [-5.6, 10.6, 9], [-5.1, 11, 5.8], [-4.9, 9.4, 3.6],
  ],
  plates: 9, bare: 2, thick: { from: 1.4, to: 1.07 },
  section: [
    [-0.5, -0.75], [-1, -0.35], [-1.05, 0.25], [-0.55, 0.85], [0, 1.08],
    [0.55, 0.85], [1.05, 0.25], [1, -0.35], [0.5, -0.75],
  ],
};

function point(x, y, z) {
  return new THREE.Vector3(x, y, z);
}

// Returns the shape through `points`, each `[x, y]`.
function outline(points) {
  return new THREE.Shape(points.map(([x, y]) => new THREE.Vector2(x, y)));
}

// Returns the materials toppers have beside the scheme's own.
function schemeShades({ accent }) {
  return {
    black: partMaterial('panel', BLACK),
    pale: partMaterial('accent', lighter(accent, 0.5)),
  };
}

// Adds `group` to `robot`, its parts that share a material drawn as one
// mesh, for fewer draw calls, but for those in `turning`.
function addMerged(robot, group, turning = []) {
  const materials = new Set();
  group.traverse(({ isMesh, material }) => {
    if (isMesh) materials.add(material);
  });
  mergeMeshes(group, materials, turning);
  robot.object.add(group);
}

// Returns a copy of `part`, which stands on the robot's right, for its
// left. The two share their shapes.
function mirrored(part) {
  const copy = part.clone();
  copy.scale.x = -1;
  return copy;
}

// Returns how high the controller's lid is, in cm, at the lowest of
// `points`, each `[x, z]`, so what stands on it there has no gap under
// it. Those off the lid, as over its opening, don't count. Throws if
// none is on it.
function lidHeight(robot, points) {
  const lid = robot.places.controller.lid.map((geometry) => new THREE.Mesh(geometry));
  const down = new THREE.Vector3(0, -1, 0);
  const heights = points.flatMap(([x, z]) => {
    const ray = new THREE.Raycaster(new THREE.Vector3(x, 100, z), down);
    return ray.intersectObjects(lid).slice(0, 1).map(({ point: hit }) => hit.y);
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

// Bends `plane`, a `THREE.PlaneGeometry`: each point's place in its
// painting is what `paintedAt(u, v)` makes of its own `u` and `v`, and it
// goes where `placeAt` puts that.
function bend(plane, paintedAt, placeAt) {
  const [position, uv] = [plane.getAttribute('position'), plane.getAttribute('uv')];
  for (let i = 0; i < position.count; i++) {
    const [u, v] = paintedAt(uv.getX(i), uv.getY(i));
    uv.setXY(i, u, v);
    position.setXYZ(i, ...placeAt(u, v).toArray());
  }
  plane.computeVertexNormals();
}

// Returns a skin through `rings`, each a closed loop of as many points,
// facing out, its faces flat unless `smooth`, and its ends closed unless
// `open`. With `paintedAt`, `paintedAt(point, corner)` is each point's
// `[u, v]`, `corner` counting round its ring to as many as it has.
function loft(rings, { smooth = false, open = false, paintedAt = null } = {}) {
  const count = rings[0].length;
  const [positions, uvs, index] = [[], [], []];
  const put = (at, corner) => {
    positions.push(at.x, at.y, at.z);
    if (paintedAt) uvs.push(...paintedAt(at, corner));
  };
  for (const ring of rings) {
    for (let j = 0; j <= count; j++) put(ring[j % count], j);
  }
  const corner = (i, j) => i * (count + 1) + j;
  for (let i = 0; i + 1 < rings.length; i++) {
    for (let j = 0; j < count; j++) {
      index.push(
        corner(i, j), corner(i + 1, j), corner(i + 1, j + 1),
        corner(i, j), corner(i + 1, j + 1), corner(i, j + 1),
      );
    }
  }
  if (!open) {
    for (const [ring, order] of [[rings[0], [0, 1]], [rings.at(-1), [1, 0]]]) {
      const start = positions.length / 3;
      ring.forEach(put);
      for (let j = 1; j + 1 < count; j++) index.push(start, start + j + order[0], start + j + order[1]);
    }
  }
  // Its volume is negative where its faces face in, as they do for rings
  // that go round the other way. It's measured from its middle, where an
  // open one's missing ends count for less than its sides.
  const middle = new THREE.Vector3();
  for (const p of rings.flat()) middle.addScaledVector(p, 1 / (rings.length * count));
  const at = (i) => new THREE.Vector3().fromArray(positions, 3 * i).sub(middle);
  let volume = 0;
  for (let i = 0; i < index.length; i += 3) {
    volume += at(index[i]).dot(at(index[i + 1]).cross(at(index[i + 2])));
  }
  if (volume < 0) index.reverse();
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  if (paintedAt) geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geometry.setIndex(index);
  const faced = smooth ? geometry : geometry.toNonIndexed();
  faced.computeVertexNormals();
  return faced;
}

// Returns a tube along `curve`, `radius(t)` thick, `t` from 0 at its start
// to 1 at its end.
function tube(curve, radius, steps, sides, open = false) {
  const { normals, binormals } = curve.computeFrenetFrames(steps, false);
  const rings = Array.from({ length: steps + 1 }, (_, i) => {
    const middle = curve.getPointAt(i / steps);
    return Array.from({ length: sides }, (__, j) => {
      const [x, y] = polar(radius(i / steps), (j / sides) * 2 * Math.PI);
      return middle.clone().addScaledVector(normals[i], x).addScaledVector(binormals[i], y);
    });
  });
  return loft(rings, { smooth: true, open });
}

// Returns `geometry`, built around y, with its +y turned to `direction`, a
// unit vector.
function turnedTo(geometry, direction) {
  return geometry.applyQuaternion(
    new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), direction),
  );
}

// Returns a cone with its base's middle at `from` and its point at `to`.
function cone(from, to, radius) {
  const away = to.clone().sub(from);
  const long = away.length();
  return turnedTo(
    new THREE.ConeGeometry(radius, long, 6).translate(0, long / 2, 0), away.normalize(),
  ).translate(from.x, from.y, from.z);
}

// Returns one of the `spoiler` topper's blades, `chord` cm from front to
// back in the middle, and less by the share `taper` at the tips; from z =
// `front`, its flat middle's top at height `y`, `thick` cm thick; swept
// back and up to its tips.
function wingBlade(front, chord, y, thick, taper) {
  const { tip, flat, painting } = FANG_WING;
  const right = [flat, 5.5, 6.9, 8, tip];
  const profile = [[0, 0.35], [0.12, 1], [0.8, 1], [1, 0.75], [1, 0.45], [0.5, -0.2], [0.12, -0.1]];
  return loft([...right.map((x) => -x).reverse(), ...right].map((x) => {
    const t = (Math.abs(x) - flat) / (tip - flat);
    const from = front + 2.7 * t ** 1.3;
    const top = y - 1.5 * Math.sin(Math.PI * Math.min(0.8 * t, 1)) + 2.2 * t ** 2.2;
    return profile.map(([along, up]) => (
      point(x, top + (up - 1) * thick, from + along * chord * (1 - taper * t))
    ));
  }), {
    paintedAt: ({ x, z }) => [x / painting.length + 0.5, (painting.back - z) / painting.height],
  });
}

// Returns the `spoiler` topper's end plate, in z, y, for a wing whose top
// is at `wingY`, each edge moved in by about `inset` cm.
function fang(inset, wingY) {
  const shape = new THREE.Shape();
  shape.moveTo(8.1 + 1.6 * inset, wingY - 1.6 + inset);
  shape.quadraticCurveTo(9.8 + inset, wingY + 1.6, 14.2 - 1.5 * inset, wingY + 4.3 - 2.2 * inset);
  shape.quadraticCurveTo(12.6 - inset, wingY + 1.6, 13.9 - 1.4 * inset, wingY - 1.2 + 0.4 * inset);
  shape.quadraticCurveTo(
    12.2 - 0.6 * inset, wingY - 2.2 + 0.3 * inset, 11.4 - 0.5 * inset, wingY - 4 + 2 * inset,
  );
  shape.quadraticCurveTo(10.4, wingY - 1.8 + inset, 8.1 + 1.6 * inset, wingY - 1.6 + inset);
  return shape;
}

// Returns one of the `spoiler` topper's necks, in z, y, with a hole through
// it, from the lid at `footY` to under a wing whose top is at `wingY`.
function swanNeck(footY, wingY) {
  const neck = new THREE.Shape();
  neck.moveTo(3.6, footY);
  neck.lineTo(6.1, footY);
  neck.quadraticCurveTo(6.6, footY + 2, 9.9, wingY - 0.35);
  neck.lineTo(7.7, wingY - 0.35);
  neck.quadraticCurveTo(4.6, footY + 2.6, 3.6, footY);
  const hole = new THREE.Path();
  hole.moveTo(5, footY + 0.6);
  hole.lineTo(5.6, footY + 0.6);
  hole.quadraticCurveTo(6.2, footY + 1.9, 7.3, wingY - 1.4);
  hole.quadraticCurveTo(5.4, footY + 2, 5, footY + 0.6);
  neck.holes.push(hole);
  return neck;
}

// Returns one of the `exhausts` topper's exhausts, its middle at `x`, `y`:
// hexagonal steps in `materials`, each smaller than the last and turned
// further, by `turn`, 1 or -1. It looks deep, but is flat, on a collar of
// `collarMaterial` that stands out of the tail.
function twistingExhaust(x, y, turn, materials, collarMaterial) {
  const exhaust = new THREE.Group();
  exhaust.position.set(x, y, 0);
  const step = (k) => hexagon(TAIL.radius * 0.83 ** k, Math.PI / 6 + 0.2 * k * turn);
  const collar = [[1.14, 12.3], [1.14, 13.15], [1, 13.3]].map(([size, z]) => (
    step(0).map(([a, b]) => point(size * a, size * b, z))
  ));
  exhaust.add(mesh(loft(collar), collarMaterial));
  materials.forEach((material, k) => {
    const shape = outline(step(k));
    shape.holes.push(outline(step(k + 1)));
    exhaust.add(mesh(new THREE.ShapeGeometry(shape), material, 0, 0, 13.32 + 0.02 * k));
  });
  return exhaust;
}

// Returns the `afterburner` topper's right engine, its front's middle at
// the origin and its back towards +z: `still`, and a group for each of
// `JET.turns`, which turns about its own z axis.
function jetEngine(materials, colours) {
  const { length, cowlLength, sides, cowlSides } = JET;
  const steel = partMaterial('accent', STEEL);
  const { black, pale } = schemeShades(colours);
  const cowl = paintedMaterial(
    { length: 2 * Math.PI, height: cowlLength }, (context) => paintCowl(context, colours), 40,
  );
  const petal = paintedMaterial(
    { length: 1, height: 1 }, (context) => paintPetal(context, colours), 96,
  );
  const still = new THREE.Group();
  const add = (geometry, material, z = 0) => still.add(mesh(geometry, material, 0, 0, z));
  // The point `r` out from the axis, `angle` round it from the top towards
  // the robot's right, and `z` back.
  const at = (r, angle, z) => point(r * Math.sin(angle), r * Math.cos(angle), z);
  const ring = (count, r, z, teeth = 0) => Array.from({ length: count }, (_, i) => (
    at(r, (i / count) * 2 * Math.PI, z + (i % 2) * teeth)
  ));
  // Round parts, built around y, laid along z, their +y pointing back.
  const pipe = (back, front, long) =>
    new THREE.CylinderGeometry(back, front, long, sides, 1, true).rotateX(Math.PI / 2);
  // One seen from inside.
  const lining = (back, front, long) => {
    const geometry = pipe(back, front, long).scale(-1, 1, 1);
    geometry.computeVertexNormals();
    return geometry;
  };
  const spike = (radius, long) => new THREE.ConeGeometry(radius, long, 10, 1, true);

  // The cowls, their saw teeth facing each other across the bare engine.
  for (const rings of [
    [[1.45, 0], [1.68, 0.4], [1.86, 1.5], [1.9, 3], [1.86, 4.3, 0.75]],
    [[1.72, 7.4, -0.75], [1.62, 8.6], [1.5, 9.7]],
  ]) {
    add(loft(rings.map((sizes) => ring(cowlSides, ...sizes)), {
      smooth: true, open: true, paintedAt: ({ z }, corner) => [corner / cowlSides, z / cowlLength],
    }), cowl);
  }
  add(new THREE.TorusGeometry(1.44, 0.2, 5, sides), materials.accent);

  // The bare engine: ribs round a dark core, and pipes along it.
  const rib = (inner, outer, z) => loft(
    [[inner, z - 0.2], [outer, z], [inner, z + 0.2]].map(([r, along]) => ring(sides, r, along)),
    { smooth: true, open: true },
  );
  add(pipe(1.3, 1.3, 4.4), black, 6);
  [4.95, 5.5, 6.05, 6.6].forEach((z, i) => {
    add(rib(1.29, 1.56, z), i === 1 ? materials.trim : materials.accent);
  });
  for (const [angle, material] of [
    [-0.8, steel], [0.5, steel], [0.85, materials.trim], [1.75, steel], [2.1, steel],
  ]) {
    const along = new THREE.CatmullRomCurve3(
      [[1.6, 4.1], [1.8, 4.9], [1.86, 5.8], [1.74, 6.7], [1.55, 7.4]].map(([r, z]) => at(r, angle, z)),
    );
    add(tube(along, () => 0.14, 4, 5, true), material);
  }

  // The intake and the nozzle, each with a dark floor; the spikes in their
  // middles are round, so they needn't turn.
  add(lining(1.2, 1.42, 1.2), materials.dark, 0.6);
  add(new THREE.CircleGeometry(1.3, 12).rotateY(Math.PI), black, 1);
  add(spike(0.45, 0.9).rotateX(-Math.PI / 2), materials.trim, 0.2);
  add(rib(1.5, 1.76, 9.35), materials.trim);
  add(lining(1.2, 1.48, 2.6), materials.dark, length - 1.65);
  add(new THREE.CircleGeometry(1.38, 12), black, length - 1.9);
  add(spike(0.42, 1.1).rotateX(Math.PI / 2), steel, length - 1.05);
  const nozzle = [
    { turn: 0, from: 9.3, to: length - 0.55, wide: 1.6, narrow: 1.42, inside: false },
    { turn: 0.5, from: 10, to: length, wide: 1.42, narrow: 1.18, inside: true },
  ];
  for (const row of nozzle) {
    for (let i = 0; i < JET.petals; i++) {
      add(nozzlePetal(row, (r, across, z) => (
        at(r, ((i + row.turn + across) / JET.petals) * 2 * Math.PI, z)
      )), petal);
    }
  }

  // A fin on top, leaning out, and one out to the side; and a scoop ahead of
  // the top one. Each is drawn in z, y, standing on the engine.
  const standing = (angle, r, x, layers) => {
    const part = new THREE.Group();
    part.position.set(r * Math.sin(angle) + x, r * Math.cos(angle), 0);
    part.rotation.z = -angle;
    for (const [points, thick, material] of layers) {
      part.add(mesh(alongX(outline(points), thick, 0), material));
    }
    still.add(part);
  };
  const lean = 0.32;
  const fin = (root, chord, tall, sweep) => {
    const layer = (inset) => [
      [root + 1.9 * inset, 0.4 * inset], [root + sweep + 0.7 * inset, tall - inset],
      [root + sweep + 0.42 * chord - 0.5 * inset, tall - inset], [root + chord - 0.7 * inset, 0.4 * inset],
    ];
    const stripe = [
      [root + 0.62 * sweep + 0.35, 0.62 * tall], [root + 0.72 * sweep + 0.35, 0.72 * tall],
      [root + 0.45 * sweep + 0.62 * chord, 0.72 * tall], [root + 0.4 * sweep + 0.66 * chord, 0.62 * tall],
    ];
    return [
      [layer(0), 0.16, black], [layer(0.16), 0.26, materials.accent], [layer(0.55), 0.34, black],
      [stripe, 0.4, materials.trim],
    ];
  };
  standing(lean, 1.45, 0, fin(6.8, 3.6, 3.5, 2.6));
  standing(1.75, 1.45, 0, fin(6.9, 3, 1.75, 1.8));
  standing(lean, 1.75, 0, [
    [[[1.6, 0], [1.4, 0.62], [2.2, 0.62], [4, 0]], 0.9, materials.accent],
    [[[1.33, 0.1], [1.22, 0.52], [1.6, 0.52], [1.6, 0.1]], 0.75, black],
  ]);

  const turning = (geometry, material, z) => {
    const part = new THREE.Group();
    part.position.z = z;
    part.add(mesh(geometry, material));
    return part;
  };
  return {
    still,
    fan: turning(fanBlades(11, 0.35, 1.32, 0.55), pale, 0.55),
    turbine: turning(fanBlades(9, 0.3, 1.05, -0.6), materials.accent, length - 1.5),
  };
}

// Returns a petal of a nozzle's row: from z = `from`, `wide` out, to `to`,
// `narrow` out, its corners where `at(r, across, z)` puts them, `across`
// from 0 at the petal's one side to 1 at its other. Only what shows: its
// outside, the edges of its tip and, with `inside`, its tip's inner face.
function nozzlePetal({ from, to, wide, narrow, inside }, at) {
  const middle = from + 0.45 * (to - from);
  const corners = [
    [wide, 0.03, from], [wide, 0.97, from], [wide, 0.95, middle],
    [narrow, 0.8, to], [narrow, 0.2, to], [wide, 0.05, middle],
  ];
  const outer = corners.map(([r, across, z]) => at(r, across, z));
  const inner = corners.map(([r, across, z]) => at(r - 0.14, across, z));
  const [positions, uvs] = [[], []];
  // A quad through `face`, each `[side, corner]`.
  const put = (face) => {
    for (const k of [0, 1, 2, 0, 2, 3]) {
      const [side, i] = face[k];
      positions.push(...side[i].toArray());
      uvs.push((corners[i][2] - from) / (to - from), corners[i][1]);
    }
  };
  const quad = (side, order) => put(order.map((i) => [side, i]));
  quad(outer, [0, 5, 2, 1]);
  quad(outer, [5, 4, 3, 2]);
  for (const [i, j] of [[2, 3], [3, 4], [4, 5]]) put([[outer, j], [inner, j], [inner, i], [outer, i]]);
  if (inside) quad(inner, [5, 2, 3, 4]);
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geometry.computeVertexNormals();
  return geometry;
}

// Returns `count` fan blades in x, y, from `inner` to `outer` cm out, each
// pitched by `twist` radians, as one part with no thickness.
function fanBlades(count, inner, outer, twist) {
  const [positions, index] = [[], []];
  for (let i = 0; i < count; i++) {
    const [cos, sin] = polar(1, (i / count) * 2 * Math.PI);
    const start = positions.length / 3;
    for (const t of [0, 0.5, 1]) {
      for (const edge of [-0.21, 0.21]) {
        const w = edge * (0.6 + 0.9 * t);
        const x = w * Math.cos(twist) + 0.35 * t * t * Math.sign(twist);
        const y = inner + t * (outer - inner);
        positions.push(x * cos - y * sin, x * sin + y * cos, w * Math.sin(twist));
      }
    }
    for (const k of [start, start + 2]) index.push(k, k + 1, k + 3, k, k + 3, k + 2);
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setIndex(index);
  geometry.computeVertexNormals();
  return twoSided(geometry);
}

// Paints the `spoiler` topper's wing, seen from above, its back edge at the
// bottom: the accent colour, with slashes swept out to its tips.
function paintFangWing(context, { accent, trim }) {
  const { length, height, back } = FANG_WING.painting;
  context.fillStyle = canvasColour(accent);
  context.fillRect(0, 0, length, height);
  for (const side of [-1, 1]) {
    // `[x, z]`s on the robot's right, on this side.
    const at = (points) => points.map(([x, z]) => [length / 2 + side * x, back - z]);
    fillShape(context, at([[4.5, 6], [5.5, 9.3], [4.9, 14.5], [10, 14.5], [10, 6]]), BLACK);
    for (let i = 0; i < 5; i++) {
      const [x, from, bent] = [5.1 + 0.93 * i, 7 + 0.3 * i, 10.6 + 0.25 * i];
      const colour = i === 1 ? trim : accent;
      const slash = at([
        [x + 0.12, from], [x + 0.66, from], [x + 1.75, bent],
        [x + 0.95, 14.4], [x + 0.5, 14.4], [x + 1, bent],
      ]);
      fillShape(context, slash, colour);
      strokeLine(context, slash.slice(1, 4), 0.13, lighter(colour, 0.6));
    }
    strokeLine(context, at([[4.25, 6], [5.2, 9.3], [4.6, 14.5]]), 0.14, trim);
  }
}

// Returns where the `antenna` topper's banner flies from `whip`, no
// further back than z = `backZ`: `(x, y, off)`, a point `x` along it and
// `y` up it (`BANNER`), `off` cm off its left side, to `{ at, out }`, that
// point and the way out from the left side there.
function bannerSurface(whip, backZ) {
  const { length, height, from, to } = BANNER;
  const long = backZ - whip.getPoint(0.7).z;
  const place = (x, y) => {
    const [u, v] = [x / length, y / height];
    const at = whip.getPoint(from + v * (to - from));
    // A blade's point reaches ahead of the whip, where it doesn't wave.
    at.x += 0.75 * Math.sqrt(Math.max(0, u)) * Math.sin(7.2 * u + 0.8 * v) + 0.5 * u;
    at.y += 0.18 * Math.sin(6 * u) - 0.8 * u * u;
    at.z += u * Math.min(long, backZ - at.z);
    return at;
  };
  return (x, y, off = 0) => {
    const at = place(x, y);
    const along = place(x + 0.1, y).sub(at);
    const out = along.cross(place(x, y + 0.1).sub(at)).normalize();
    return { at: at.addScaledVector(out, off), out };
  };
}

// Returns the banner's shape, with `paintBanner`'s painting on it: its
// cloth, its ribbons, and its blades on both sides, each side's reading the
// right way. `onBanner` is `bannerSurface`'s.
function bannerShape(onBanner) {
  const { cloth, ribbons, less, more, bolt, painting } = BANNER;
  const [positions, normals, uvs] = [[], [], []];
  // Adds a triangle seen from `side`, 1 for the left and -1 for the right:
  // `corners` are each `[x, y, off]`, `off` cm out on that side, and
  // `paintedAt(x, y)` is where on the painting one is.
  const add = (corners, side, paintedAt, flat) => {
    const placed = corners.map(([x, y, off]) => (
      { ...onBanner(x, y, side * off), uv: paintedAt(x, y) }
    ));
    const [a, b, c] = placed.map(({ at }) => at);
    const facing = b.clone().sub(a).cross(c.clone().sub(a)).normalize();
    if (side * facing.dot(placed[0].out) < 0) {
      placed.reverse();
      facing.negate();
    }
    for (const { at, out, uv: [u, v] } of placed) {
      positions.push(at.x, at.y, at.z);
      normals.push(...(flat ? facing : out.multiplyScalar(side)).toArray());
      uvs.push(u / BANNER.length, v / painting.height);
    }
  };

  const addCloth = (points, off, paintedAt) => {
    const flat = THREE.ShapeUtils.triangulateShape(points.map(([x, y]) => new THREE.Vector2(x, y)), []);
    const triangles = flat.flatMap((corners) => halved(corners.map((i) => points[i]), 1.3));
    for (const triangle of triangles) {
      for (const side of [1, -1]) add(triangle.map((at) => [...at, off]), side, paintedAt, false);
    }
  };
  addCloth(cloth, 0.04, (x, y) => [x, y]);
  // Each face behind the cloth's other one, so that none shows through it.
  for (const ribbon of ribbons) addCloth(ribbon, -0.07, (x) => [x, painting.ribbons + 0.5]);

  const addBlade = ({ spine, widths, faces }, side) => {
    const [base, ridge] = [0.17, 0.53];
    bladeEdges(spine, widths).forEach((edge, face) => {
      // Spread over its colour: all at one point, Mesa's software renderer
      // drew it speckled.
      const paintedAt = (x, y) => [
        faces[face] + 0.25 + x / 16, painting.blades + 0.2 + (0.2 * y) / BANNER.height,
      ];
      for (let i = 0; i < spine.length - 1; i++) {
        const [from, to] = [[...spine[i], ridge], [...spine[i + 1], ridge]];
        add([from, to, [...edge[i + 1], base]], side, paintedAt, true);
        add([from, [...edge[i + 1], base], [...edge[i], base]], side, paintedAt, true);
      }
    });
  };
  for (const side of [1, -1]) {
    addBlade(less, side);
    addBlade(more, side);
    // Leaning right as each side sees it, and further on the right one,
    // where the banner's droop leans it back.
    const lean = side > 0 ? 0.72 : -1.22;
    addBlade({ ...bolt, spine: bolt.spine.map(([x, y]) => [bolt.middle + lean * x, y]) }, side);
  }

  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geometry.setIndex(Array.from({ length: positions.length / 3 }, (_, i) => i));
  return geometry;
}

// Returns `triangle`, its corners `[x, y]`, in triangles with no edge
// longer than `most`, halving the longest first, so that two that share an
// edge split it alike.
function halved(triangle, most) {
  const lengths = triangle.map(([x, y], i) => {
    const [nextX, nextY] = triangle[(i + 1) % 3];
    return Math.hypot(nextX - x, nextY - y);
  });
  const longest = Math.max(...lengths);
  if (longest <= most) return [triangle];
  const i = lengths.indexOf(longest);
  const [a, b, c] = [0, 1, 2].map((k) => triangle[(i + k) % 3]);
  const middle = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
  return [...halved([a, middle, c], most), ...halved([middle, b, c], most)];
}

// Returns the two edges of a line through `points`, each `[x, y]`,
// `widths` across at each, sharp at its corners.
function bladeEdges(points, widths) {
  const heading = ([x, y], [nextX, nextY]) => new THREE.Vector2(nextX - x, nextY - y).normalize();
  const reaches = points.map((at, i) => {
    const after = heading(...(i < points.length - 1 ? [at, points[i + 1]] : [points[i - 1], at]));
    const before = i > 0 ? heading(points[i - 1], at) : after;
    const across = before.clone().add(after).normalize();
    // As a mitre, longer the sharper the corner, up to a limit.
    return [-across.y, across.x].map((n) => (n * widths[i]) / 2 / Math.max(0.3, across.dot(before)));
  });
  return [1, -1].map((way) => points.map(([x, y], i) => [
    x + way * reaches[i][0], y + way * reaches[i][1],
  ]));
}

// Paints the banner, in `BANNER`'s space and the rows above it.
function paintBanner(context, { accent, trim }) {
  const { length, height, more, painting } = BANNER;
  // A row `high` from `y` up, shaded along it through `stops`, each a share
  // of the way and the colour there.
  const shade = (y, high, stops) => {
    const gradient = context.createLinearGradient(0, 0, length, 0);
    for (const [at, colour] of stops) gradient.addColorStop(at, canvasColour(colour));
    context.fillStyle = gradient;
    context.fillRect(0, y, length, high);
  };
  shade(0, height, [
    [0, BLACK], [0.62, mixed(BLACK, accent, 0.02)], [0.78, darker(accent, 0.7)],
    [0.9, darker(accent, 0.15)], [1, lighter(accent, 0.4)],
  ]);
  // Frayed threads, each starting at a place of its own.
  for (let i = 0; i < 24; i++) {
    const [x, y] = [5 + 1.3 * ((0.618 * i) % 1), 0.15 + 0.285 * i];
    fillShape(context, [[x, y], [length, y - 0.06], [length, y + 0.06]], i % 4 === 0 ? trim : BLACK);
  }
  // Black round the `>`, or it would be lost among them.
  const [left, right] = bladeEdges(more.spine, more.widths.map((width) => width + 0.42));
  fillShape(context, [...left, ...right.reverse()], BLACK);

  shade(painting.ribbons, painting.blades - painting.ribbons, [
    [0, BLACK], [0.68, darker(trim, 0.6)], [0.92, trim], [1, lighter(trim, 0.4)],
  ]);
  [lighter(accent, 0.3), accent, PAPER, lighter(trim, 0.45)].forEach((colour, i) => {
    context.fillStyle = canvasColour(colour);
    context.fillRect(i, painting.blades, 1, painting.height - painting.blades);
  });
}

// Paints an engine's cowls, unrolled: x round it from the top outwards, in
// radians, and y from its front back, in cm. Armour plates, behind hazard
// stripes round the intake.
function paintCowl(context, { accent, trim, dark, body }) {
  const all = 2 * Math.PI;
  const [pale, deep] = [lighter(accent, 0.5), darker(accent, 0.42)];
  context.fillStyle = canvasColour(accent);
  context.fillRect(0, 0, all, 10);
  // Hazard stripes round the intake.
  context.fillStyle = BLACK;
  context.fillRect(0, 0, all, 1.05);
  for (let i = 0; i < 16; i++) {
    const x = (i / 16) * all;
    fillShape(context, [
      [x, 0.12], [x + 0.2, 0.12], [x + 0.36, 0.9], [x + 0.16, 0.9],
    ], i % 8 === 2 ? trim : accent);
  }
  // Plates: two rows round it, half a plate apart, lit along one edge.
  const row = (from, to, count, shift, chosen) => {
    const wide = all / count;
    for (let i = -1; i <= count; i++) {
      const x = (i + shift) * wide;
      const plate = (inset) => [
        [x + inset, from + inset], [x + wide - 0.16 - inset, from + inset],
        [x + wide - inset, from + 0.22 + inset],
        [x + wide - inset, to - inset], [x + 0.16 + inset, to - inset], [x + inset, to - 0.22 - inset],
      ];
      fillShape(context, plate(0), BLACK);
      const colour = chosen(i) ?? accent;
      fillShape(context, plate(0.045), colour);
      fillShape(context, [
        [x + 0.09, from + 0.09], [x + wide - 0.2, from + 0.09],
        [x + wide - 0.26, from + 0.24], [x + 0.09, from + 0.24],
      ], lighter(colour, 0.55));
      fillShape(context, [
        [x + wide - 0.2, from + 0.5], [x + wide - 0.09, from + 0.4], [x + wide - 0.09, to - 0.09],
        [x + 0.25, to - 0.09], [x + 0.36, to - 0.24], [x + wide - 0.2, to - 0.24],
      ], darker(colour, 0.42));
      for (const [a, b] of [[0.17, 0.4], [wide - 0.32, to - from - 0.42]]) {
        fillCircle(context, x + a, from + b, 0.05, BLACK);
      }
    }
  };
  row(1.15, 2.75, 7, 0, () => null);
  row(2.75, 5.2, 7, 0.5, (i) => (i === 1 || i === 4 ? darker(accent, 0.3) : null));
  // Vents in some, and a slash across the outer side.
  for (const [x, y] of [[0.95, 3.35], [3.7, 3.35], [5.4, 1.75]]) {
    for (let k = 0; k < 4; k++) {
      strokeLine(context, [
        [x + 0.04 * k, y + 0.27 * k], [x + 0.26, y + 0.13 + 0.27 * k], [x + 0.52 - 0.04 * k, y + 0.27 * k],
      ], 0.1, BLACK);
    }
  }
  const slash = [[1.12, 5.2], [1.5, 1.1], [1.95, 1.1], [1.75, 2.9], [2.05, 2.9], [1.6, 5.2]];
  strokeLine(context, [...slash, slash[0], slash[1]], 0.16, BLACK);
  fillShape(context, slash, trim);
  fillShape(context, [[1.2, 5.2], [1.56, 1.1], [1.66, 1.1], [1.34, 5.2]], lighter(trim, 0.6));

  // The back cowl: dark, with a chevron band.
  context.fillStyle = canvasColour(dark);
  context.fillRect(0, 5.9, all, 4.1);
  fillShape(context, [[0, 6.6], [all, 6.6], [all, 7.55], [0, 7.55]], BLACK);
  for (let i = 0; i < 12; i++) {
    const x = (i / 12) * all;
    const w = all / 12;
    fillShape(context, [
      [x + 0.05, 6.7], [x + w / 2, 7.1], [x + w - 0.05, 6.7],
      [x + w - 0.05, 7.05], [x + w / 2, 7.45], [x + 0.05, 7.05],
    ], i % 6 === 3 ? trim : accent);
  }
  context.fillStyle = canvasColour(body);
  context.fillRect(0, 7.7, all, 1.2);
  for (let i = 0; i < 24; i++) fillCircle(context, ((i + 0.5) / 24) * all, 8.75, 0.045, BLACK);
  for (let i = 0; i < 12; i++) {
    context.fillStyle = BLACK;
    context.fillRect(((i + 0.25) / 12) * all, 7.95, (0.5 / 12) * all, 0.5);
  }
  context.fillStyle = canvasColour(pale);
  context.fillRect(0, 7.6, all, 0.1);
  context.fillStyle = canvasColour(deep);
  context.fillRect(0, 9, all, 1);
}

// Paints a nozzle's petal, 1 by 1, x from its root to its tip.
function paintPetal(context, { accent, dark, body }) {
  context.fillStyle = canvasColour(mixed(dark, BLACK, 0.3));
  context.fillRect(0, 0, 1, 1);
  fillShape(context, [[0, 0.1], [0.42, 0.1], [0.42, 0.9], [0, 0.9]], lighter(body, 0.14));
  fillShape(context, [[0, 0.72], [0.42, 0.72], [0.42, 0.9], [0, 0.9]], lighter(body, 0.4));
  fillShape(context, [
    [0.5, 0.14], [0.66, 0.5], [0.5, 0.86], [0.66, 0.84], [0.84, 0.5], [0.66, 0.16],
  ], accent);
  fillShape(context, [
    [0.5, 0.86], [0.66, 0.84], [0.84, 0.5], [0.78, 0.5], [0.62, 0.78],
  ], lighter(accent, 0.6));
  strokeLine(context, [[0.06, 0.5], [0.36, 0.5]], 0.07, BLACK);
  context.fillStyle = canvasColour(lighter(body, 0.3));
  context.fillRect(0.92, 0, 0.08, 1);
}

// Paints a dragon's wing, `WINGS.painting`'s size: x across its panels, from
// the top one down, and y from the wrist out to its edge.
function paintWing(context, { accent, trim }) {
  const shade = context.createLinearGradient(0, 0, 0, 1);
  for (const [at, colour] of [
    [0, darker(accent, 0.8)], [0.3, darker(accent, 0.55)], [0.62, accent],
    [0.86, lighter(accent, 0.35)], [1, lighter(accent, 0.6)],
  ]) shade.addColorStop(at, canvasColour(colour));
  context.fillStyle = shade;
  context.fillRect(0, 0, 1, 1);
  const panels = 4;
  for (let k = 0; k < panels; k++) {
    const at = ([v, t]) => [(k + v) / panels, t];
    // Each panel darker by its first bone, as if folded.
    context.fillStyle = 'rgba(11,13,19,0.22)';
    context.fillRect(k / panels, 0, 0.32 / panels, 1);
    // Veins, branching towards the edge.
    const vein = (points, width, colour) => fillShape(
      context, ribbon(points.map(at), (t) => width * (1 - 0.8 * t)), colour,
    );
    for (const [points, width] of [
      [[[0.5, 0.1], [0.46, 0.4], [0.55, 0.62], [0.5, 0.9]], 0.018],
      [[[0.47, 0.4], [0.3, 0.6], [0.26, 0.82]], 0.012],
      [[[0.55, 0.6], [0.72, 0.74], [0.74, 0.9]], 0.011],
      [[[0.49, 0.28], [0.72, 0.46], [0.8, 0.62]], 0.011],
    ]) vein(points, width, darker(accent, 0.72));
    // Embers of the trim along the edge.
    for (const [v, t, size] of [[0.18, 0.93, 0.05], [0.5, 0.955, 0.04], [0.82, 0.93, 0.05]]) {
      fillShape(context, [at([v - size, t]), at([v, t - 3.4 * size]), at([v + size, t])], trim);
    }
    // Black along the bones.
    for (const v of [0, 1]) strokeLine(context, [at([v, 0]), at([v, 1])], 0.016, BLACK);
  }
  context.fillStyle = BLACK;
  context.fillRect(0, 0.965, 1, 0.035);
}
