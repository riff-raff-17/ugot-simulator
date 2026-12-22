// Robot looks: the colours, parts, trail and name a student chooses for
// the robot in the garage (garage.js), kept in this browser alone. Only
// for show, and every part keeps to ADR-0038's rules for a look.
//
// In the robot's own frame, as robot.js's: forward is -z, right is +x
// and up is +y, in cm.

import * as THREE from 'three';
import { COLOURS, Robot, partMaterial, share } from './robot.js';
import { TRAILS } from './trails.js';

// Sides on a look's larger round parts.
const SEGMENTS = 32;

// Colour schemes, by the name a look keeps: each maps some of
// `COLOURS`' names to colours. `custom`'s come from a look's `body` and
// `accent` (`schemeColours`).
export const SCHEMES = {
  classic: { label: 'Classic', colours: {} },
  midnight: {
    label: 'Midnight',
    colours: {
      body: '#2b2f3a', dark: '#1f222b', panel: '#15171d', roller: '#22252c',
      accent: '#7b6cf6', trim: '#4fc3f7',
    },
  },
  // The top stays dark: from above, a white robot would vanish on the
  // cream mat.
  arctic: {
    label: 'Arctic',
    colours: {
      body: '#e8ecf0', dark: '#b8c2cc', panel: '#2a3440', roller: '#3a4048',
      accent: '#2f80ed', trim: '#5bc0de',
    },
  },
  lava: {
    label: 'Lava',
    colours: {
      body: '#3a3434', dark: '#2a2525', panel: '#1c1919', roller: '#2a2727',
      accent: '#e8572a', trim: '#ffb020',
    },
  },
  jungle: {
    label: 'Jungle',
    colours: {
      body: '#5b6b3c', dark: '#434f2c', panel: '#2c3320', roller: '#30352a',
      accent: '#c9b46a', trim: '#9be15d',
    },
  },
  candy: {
    label: 'Candy',
    colours: {
      body: '#f2a7c3', dark: '#c58fd6', panel: '#6b4a7a', roller: '#5b4a62',
      accent: '#8fe3cf', trim: '#fff1a8',
    },
  },
  custom: { label: 'Custom', colours: null },
};

// Each wheel's outer face; all but `classic` drawn by `RIM_BUILDERS`.
export const RIMS = {
  classic: 'Classic',
  turbine: 'Turbine',
  reactor: 'Reactor',
  hypno: 'Hypno',
  ouroboros: 'Ouroboros',
  clockwork: 'Clockwork',
};

// On the controller block, the arms and the motors' caps; all but `none`
// drawn by `DECAL_BUILDERS`.
export const DECALS = {
  none: 'None',
  stripes: 'Racing stripes',
  flash: 'Lightning',
  chequered: 'Chequered',
  hotrod: 'Hot rod flames',
  paint: 'Thrown paint',
};

// Choices a kept look may name that others have taken the place of, by
// field: each one's old name, and its new one's.
const REPLACED = { rim: { disc: 'reactor' }, decal: { number: 'stripes' } };

// On top of the robot; all but `none` drawn by `TOPPER_BUILDERS`.
export const TOPPERS = {
  none: 'None',
  spoiler: 'Spoiler',
  antenna: 'Buggy whip',
  exhausts: 'Exhausts',
  afterburner: 'Afterburner',
  wings: 'Dragon wings',
};

// The most characters a name can have.
export const MAX_NAME_LENGTH = 12;
// The largest race number, for the `stripes` decal.
export const MAX_RACE_NUMBER = 99;

// A plain `Robot`'s look, with no name.
export const DEFAULT_LOOK = Object.freeze({
  scheme: 'classic',
  // `custom`'s colours, kept while another scheme is chosen.
  body: canvasColour(COLOURS.body),
  accent: canvasColour(COLOURS.accent),
  rim: 'classic',
  decal: 'none',
  // The race number, from 0 to `MAX_RACE_NUMBER`.
  number: 7,
  topper: 'none',
  // What it leaves on the mat, drawn by trails.js's `Trail`, not
  // `dressedRobot`.
  trail: 'classic',
  // Floats above the robot, the same size on screen in every view, as
  // `Robot.nameTag`.
  name: '',
  // Whether the name is also written on the robot's top.
  nameOnRobot: true,
});

// Where the look is kept, in `localStorage`.
const STORAGE_KEY = 'ugot-simulator.robot-look';

const HEX_COLOUR = /^#[0-9a-f]{6}$/i;

// The heading arrow's colours, light on a dark top and dark on a light
// one, and the share of full light, in linear terms, between them.
const LIGHT_MARK = '#e4e7eb';
const DARK_MARK = '#1f2933';
const LIGHT_LUMINANCE = 0.2;

// The floating name tag: how far above the robot's top, in cm; its
// height, as a share of the view's; and its canvas's height, in pixels.
const TAG_ABOVE_CM = 14;
const TAG_SCREEN_SHARE = 0.05;
const TAG_PX = 56;

// Pixels per cm in the canvases names and numbers are drawn on.
const TEXT_PX_PER_CM = 64;

// How far a flat part stands off the surface it's on, in cm, so the two
// don't flicker where they meet.
const STAND_OFF = 0.03;

// How far, in cm, a look's parts near the light strips on the front and
// back (`Robot`'s `places.lights`) keep from them, so they show whole.
const LIGHT_CLEARANCE = 0.2;

// Returns `value`, as read from storage or anywhere else, as a look:
// each field that isn't one a look can have is `DEFAULT_LOOK`'s.
function checkedLook(value) {
  const look = { ...DEFAULT_LOOK };
  if (!value || typeof value !== 'object') return look;
  const pick = (key, valid) => {
    const kept = value[key];
    const replaced = REPLACED[key];
    const choice = replaced && Object.hasOwn(replaced, kept) ? replaced[kept] : kept;
    if (valid(choice)) look[key] = choice;
  };
  const oneOf = (choices) => (choice) => typeof choice === 'string' && Object.hasOwn(choices, choice);
  pick('scheme', oneOf(SCHEMES));
  pick('body', (colour) => typeof colour === 'string' && HEX_COLOUR.test(colour));
  pick('accent', (colour) => typeof colour === 'string' && HEX_COLOUR.test(colour));
  pick('rim', oneOf(RIMS));
  pick('decal', oneOf(DECALS));
  pick('number', (number) => Number.isInteger(number) && number >= 0 && number <= MAX_RACE_NUMBER);
  pick('topper', oneOf(TOPPERS));
  pick('trail', oneOf(TRAILS));
  if (typeof value.name === 'string') look.name = cleanName(value.name);
  pick('nameOnRobot', (shown) => typeof shown === 'boolean');
  return look;
}

// Returns `name` without control characters, and at most
// `MAX_NAME_LENGTH` characters long.
export function cleanName(name) {
  return Array.from(name.replace(/\p{Cc}/gu, '')).slice(0, MAX_NAME_LENGTH).join('');
}

// Returns the name `look` shows, or '' for none.
export function shownName(look) {
  return look.name.trim();
}

// Returns the look kept in this browser, or `DEFAULT_LOOK` where there's
// none or it can't be read.
export function loadLook() {
  try {
    return checkedLook(JSON.parse(localStorage.getItem(STORAGE_KEY)));
  } catch {
    return { ...DEFAULT_LOOK };
  }
}

// Keeps `look` in this browser. A browser that keeps nothing, as in some
// private windows, forgets it when the page is closed.
export function saveLook(look) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(look));
  } catch {
    // Nothing to do: the look still shows until the page is closed.
  }
}

// Returns a look with a random scheme, rim, decal, topper, trail and
// number, keeping `look`'s name and custom colours.
export function randomLook(look) {
  const any = (choices) => {
    const keys = Object.keys(choices);
    return keys[Math.floor(Math.random() * keys.length)];
  };
  return {
    ...look,
    scheme: any(SCHEMES),
    rim: any(RIMS),
    decal: any(DECALS),
    number: Math.floor(Math.random() * (MAX_RACE_NUMBER + 1)),
    topper: any(TOPPERS),
    trail: any(TRAILS),
  };
}

// Returns the robot of `shape`, the `arena` event's `robot`, in `look`.
// Throws if a part can't be built, having freed what it built.
export function dressedRobot(shape, look) {
  const colours = schemeColours(look);
  const robot = new Robot(shape, colours);
  try {
    const all = { ...COLOURS, ...colours };
    const materials = Object.fromEntries(
      Object.entries(all).map(([name, color]) => [name, partMaterial(name, color)]),
    );
    const parts = { robot, shape, look, colours: all, materials };
    if (look.rim !== 'classic') {
      robot.wheelFaces.forEach((face, i) => {
        face.group.visible = false;
        RIM_BUILDERS[look.rim](parts, robot.wheels[i], face);
      });
    }
    if (look.decal !== 'none') DECAL_BUILDERS[look.decal](parts);
    if (look.topper !== 'none') TOPPER_BUILDERS[look.topper](parts);
    const name = shownName(look);
    if (name && look.nameOnRobot) writeName(parts, name);
    if (name) {
      robot.nameTag = nameTag(name, shape, robot.height);
      robot.object.add(robot.nameTag);
    }
  } catch (error) {
    robot.dispose();
    throw error;
  }
  return robot;
}

// Returns the colours `look`'s scheme gives `COLOURS`' names, with the
// heading arrow's, `mark`, chosen to show on the top.
function schemeColours(look) {
  let colours = SCHEMES[look.scheme].colours;
  if (colours === null) {
    colours = {
      body: look.body,
      dark: mixed(look.body, '#000000', 0.3),
      panel: mixed(look.body, '#000000', 0.6),
      accent: look.accent,
      trim: mixed(look.accent, '#ffffff', 0.4),
    };
  }
  const panel = colours.panel ?? COLOURS.panel;
  return { ...colours, mark: contrasting(panel) };
}

// Returns the colour `share` of the way from `from` to `to`, as
// '#rrggbb'.
function mixed(from, to, share) {
  return `#${new THREE.Color(from).lerp(new THREE.Color(to), share).getHexString()}`;
}

// Returns `colour` `share` of the way to black.
function darker(colour, share) {
  return mixed(colour, '#000000', share);
}

// Returns `colour` `share` of the way to near white, as strong as it was:
// mixed with white, orange turns pink. Orange turns a little to yellow.
function lighter(colour, share) {
  const { h, s, l } = new THREE.Color(colour).getHSL({}, THREE.SRGBColorSpace);
  const orange = s > 0.2 && h > 0.02 && h < 0.15;
  const light = new THREE.Color().setHSL(
    orange ? h + (0.135 - h) * share * 0.8 : h, s, l + (0.97 - l) * share, THREE.SRGBColorSpace,
  );
  return `#${light.getHexString()}`;
}

// Returns a colour that shows on `colour`: `LIGHT_MARK` or `DARK_MARK`.
function contrasting(colour) {
  const { r, g, b } = new THREE.Color(colour);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b < LIGHT_LUMINANCE ? LIGHT_MARK : DARK_MARK;
}

function mesh(geometry, material, x = 0, y = 0, z = 0) {
  const part = new THREE.Mesh(geometry, material);
  part.position.set(x, y, z);
  part.castShadow = true;
  part.receiveShadow = true;
  return part;
}

// Returns `geometry`, drawn in x, y facing +z, as a part on a wheel's
// face, which faces out to `face.side`: its z = 0 `out` cm off the face,
// and its +z out from it.
function onFace(geometry, material, face, out) {
  const part = mesh(geometry, material, face.x + face.side * out, 0, 0);
  part.rotation.y = (face.side * Math.PI) / 2;
  part.castShadow = false;
  return part;
}

// Returns `geometry`, drawn in x, y facing +z, laid flat facing up at
// height `y`, its +y pointing forward.
function flatUp(geometry, material, x, y, z) {
  const part = mesh(geometry, material, x, y, z);
  part.rotation.x = -Math.PI / 2;
  part.castShadow = false;
  return part;
}

// Returns `shape`, drawn in z, y as x, y, as a solid `width` across x,
// centred on x = 0, its edges bevelled by `bevel`.
function alongX(shape, width, bevel) {
  const geometry = new THREE.ExtrudeGeometry(shape, {
    depth: width,
    bevelEnabled: bevel > 0,
    bevelSize: bevel,
    bevelThickness: bevel,
    bevelSegments: 1,
  });
  // Turned so the shape's x runs along z, and the extrusion along -x.
  return geometry.rotateY(-Math.PI / 2).translate(width / 2, 0, 0);
}

// Each rim adds its parts to `wheel`, the group that turns, on `face`, a
// `Robot.wheelFaces` entry; `parts` is `dressedRobot`'s.
const RIM_BUILDERS = {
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

  // A planetary gearset, as in a watch, standing out from the face in
  // layers: a sun gear in the trim, planets in the accent colour on a
  // dark carrier, and a ring gear round them in the body's colour, with
  // a clock's ticks on it, the one at twelve longer, in the trim.
  clockwork({ shape, materials }, wheel, face) {
    const radius = shape.wheel_diameter_cm / 2;
    const disc = radius * FACE_SHARE;
    const { planets } = CLOCKWORK;
    const teeth = { sun: CLOCKWORK.sunTeeth, planet: CLOCKWORK.planetTeeth };
    teeth.ring = teeth.sun + 2 * teeth.planet;
    // Each tooth's size, in cm: a gear's pitch radius is half its teeth
    // times this.
    const size = (CLOCKWORK.sunShare * radius) / (teeth.sun / 2);
    const pitch = (count) => (size * count) / 2;
    // A gear's outline: `count` teeth, their roots `inward` tooth sizes
    // in from `pitch(count)` and their tips `outward` out from it.
    // `gearOutline` says what `phase` is.
    const gear = (count, inward, outward, phase) =>
      gearOutline(count, pitch(count) - inward * size, pitch(count) + outward * size, phase);
    const solid = (outline, depth) =>
      new THREE.ExtrudeGeometry(outline, { depth, bevelEnabled: false, curveSegments: 6 });

    // Its layers, each a share of how far out from the face a part may
    // stand: the gears, the ticks and the planets' carrier on them, and
    // the hub and pins on that.
    const [ground, gears, carrier, pins] = [0.1, 0.45, 0.7, 0.95].map((share) => share * face.depth);
    wheel.add(onFace(new THREE.CircleGeometry(disc, 2 * SEGMENTS), materials.panel, face, ground));
    // The ring's teeth point in, a gap at angle 0, where the first
    // planet's tooth meets it.
    const ring = new THREE.Shape();
    ring.absarc(0, 0, disc, 0, 2 * Math.PI, false);
    ring.holes.push(new THREE.Path(gear(teeth.ring, -1.25, -1, Math.PI / teeth.ring)));
    wheel.add(onFace(solid(ring, gears - ground), materials.body, face, ground));
    const sun = new THREE.Shape(gear(teeth.sun, 1.25, 1, 0));
    wheel.add(onFace(solid(sun, gears - ground), materials.trim, face, ground));
    // The first planet on +x, a gap facing the sun's tooth at angle 0;
    // the others turned from it.
    const arm = pitch(teeth.sun) + pitch(teeth.planet);
    const planet = new THREE.Shape(gear(teeth.planet, 1.25, 1, Math.PI + Math.PI / teeth.planet));
    for (let i = 0; i < planets; i++) {
      const turn = (i / planets) * 2 * Math.PI;
      const placed = (geometry) => geometry.translate(arm, 0, 0).rotateZ(turn);
      wheel.add(onFace(placed(solid(planet, gears - ground)), materials.accent, face, ground));
      const carrierArm = new THREE.PlaneGeometry(arm, 0.45 * pitch(teeth.planet)).translate(-arm / 2, 0, 0);
      wheel.add(onFace(placed(carrierArm), materials.dark, face, carrier));
      const pin = new THREE.CircleGeometry(0.4 * pitch(teeth.planet), SEGMENTS);
      wheel.add(onFace(placed(pin), materials.trim, face, pins));
    }
    const hub = new THREE.CircleGeometry(0.55 * pitch(teeth.sun), SEGMENTS);
    wheel.add(onFace(hub, materials.body, face, pins));
    const tickFrom = pitch(teeth.ring) + 1.25 * size + 0.15;
    const tickTo = disc - 0.1;
    for (let i = 0; i < 12; i++) {
      const twelve = i === 0;
      const length = (tickTo - tickFrom) * (twelve ? 1 : 0.5);
      const tick = new THREE.PlaneGeometry(length, twelve ? 0.3 : 0.14)
        .translate(tickTo - length / 2, 0, 0)
        .rotateZ(Math.PI / 2 + (i / 12) * 2 * Math.PI);
      wheel.add(onFace(tick, twelve ? materials.trim : materials.panel, face, carrier));
    }
  },
};

// How far out a rim covers a wheel's face, in shares of the wheel's radius.
const FACE_SHARE = 0.88;

// How far into the wheel from its face a rim may go, in cm: any further,
// the end of the hub (`Robot._buildHub`) would show through it.
const WELL_DEPTH = 0.74;

// The pixels across a painting of a wheel's face (`paintedFace`).
const FACE_PX = 1024;

// The rims' colours that are the same in every scheme.
const BLACK = '#0b0d13';
const STEEL = '#aab2bd';
const IVORY = '#f3ead2';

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

// The `clockwork` rim: its planets; the sun's and each planet's teeth;
// and the sun's pitch radius, in shares of the wheel's radius. For each
// planet to mesh as the first does, the sun's and the ring's teeth must
// each be a multiple of `planets`.
const CLOCKWORK = { planets: 3, sunTeeth: 12, planetTeeth: 9, sunShare: 0.225 };

// Returns a gear's outline: `count` trapezoid teeth, roots at radius
// `root` and tips at `tip`, in cm, a tooth's middle at angle `phase`. A
// `tip` inside `root` points the teeth in, as a ring gear's.
function gearOutline(count, root, tip, phase) {
  const pitch = (2 * Math.PI) / count;
  const polar = (angle, r) => new THREE.Vector2(r * Math.cos(angle), r * Math.sin(angle));
  const points = [];
  for (let i = 0; i < count; i++) {
    const middle = phase + i * pitch;
    points.push(
      polar(middle - 0.5 * pitch, root), polar(middle - 0.28 * pitch, root),
      polar(middle - 0.14 * pitch, tip), polar(middle + 0.14 * pitch, tip),
      polar(middle + 0.28 * pitch, root),
    );
  }
  return points;
}

// Returns a material showing a wheel's face as `paint(context)` paints it,
// in shares of the face's radius from its middle: x towards the robot's
// front and y up, on either side of the robot. `parts`, `dressedRobot`'s,
// keeps it, so it's painted once for the four wheels.
function paintedFace(parts, paint) {
  if (!parts.facePainting) {
    const canvas = paintedCanvas({ length: 2, height: 2 }, (context) => {
      context.translate(1, 1);
      paint(context);
    }, FACE_PX / 2);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.anisotropy = 4;
    parts.facePainting = new THREE.MeshLambertMaterial({ map: texture });
  }
  return parts.facePainting;
}

// Returns `geometry` on a wheel's face, as `onFace` does, with the part of
// `painting`, a `paintedFace`, that's straight over it.
function onPaintedFace(geometry, painting, shape, face, out) {
  const across = FACE_SHARE * shape.wheel_diameter_cm;
  const points = geometry.getAttribute('position');
  const uv = new THREE.Float32BufferAttribute(2 * points.count, 2);
  for (let i = 0; i < points.count; i++) {
    uv.setXY(i, 0.5 + (face.side * points.getX(i)) / across, 0.5 + points.getY(i) / across);
  }
  geometry.setAttribute('uv', uv);
  return onFace(geometry, painting, face, out);
}

// Returns flat facets for `onFace`, on the wheels on `side`: `quads`, each
// four corners `[x, y, out]` in cm, x towards the robot's front, y up and
// `out` from the face, counterclockwise as seen from the robot's right.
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

// Each decal adds its parts to the robot; `parts` is `dressedRobot`'s.
// Each paints the controller block (`paintBody`), the dark strip along
// each arm (`paintArms`) and the motors' caps (`paintCaps`).
const DECAL_BUILDERS = {
  // A stripe in the accent colour, pinstriped, along each side over the
  // ports and sweeping down the corners; one along each arm; and the
  // look's number on the caps.
  stripes({ robot, look, colours }) {
    // The trim, toned down: over the ports, a bright one would look like a
    // light strip.
    const pinstripe = mixed(colours.trim, colours.body, 0.35);
    paintBody(robot, (context, { length }) => {
      // Its corners `inset` cm further along than the stripe's own.
      const stripe = (inset, y, width, colour) => {
        const front = [[1.65 + inset, -0.2], [3.5 + inset, y]];
        const back = front.map(([s, up]) => [length - s, up]).reverse();
        strokeLine(context, [...front, ...back], width, colour);
      };
      stripe(0.1, 3, 0.62, colours.accent);
      stripe(-0.45, 3.46, 0.13, pinstripe);
    });
    paintArms(robot, (context, { length, height }) => {
      strokeLine(context, [[0, height / 2], [length, height / 2]], height - 0.24, pinstripe);
      strokeLine(context, [[0, height / 2], [length, height / 2]], height - 0.52, colours.accent);
    });
    paintCaps(robot, (context) => {
      fillCircle(context, 0, 0, 1, colours.accent);
      fillCircle(context, 0, 0, 0.88, pinstripe);
      fillCircle(context, 0, 0, 0.83, PAPER);
      paintNumber(context, String(look.number));
    });
  },

  // Forked lightning, pale-cored in the trim and edged in the accent
  // colour: across the front over its light strip, down each corner and
  // along over the ports, down each arm, and out from the middle of each
  // cap.
  flash({ robot, colours }) {
    paintBody(robot, (context, { length }) => {
      paintLightning(context, [
        ...lightning([4.6, 3.1], [11.4, 3.2], { width: 0.8, seed: 3, forks: 3, breaks: 3, sway: 0.13 }),
        ...lightning([length - 3.6, 3.3], [11, 3.1], { width: 0.7, seed: 12, forks: 3, breaks: 3, sway: 0.13 }),
        ...lightning([length - 1.9, 4.9], [length - 5.6, 0.1], { width: 0.85, seed: 23 }),
        ...lightning([length - 2.6, 3.3], [length - 2.2, 0.4], {
          width: 0.3, seed: 29, forks: 2, breaks: 3,
        }),
        // From the middle of the front, where it meets the other side's.
        ...lightning([0, 4.1], [6, 0.1], { width: 1, seed: 8, forks: 5, sway: 0.15 }),
        ...lightning([1.7, 3.3], [3, 0], { width: 0.42, seed: 17, forks: 3, breaks: 3 }),
        ...lightning([4, 3], [6.2, 4.9], { width: 0.4, seed: 31, forks: 2, breaks: 3 }),
      ], colours);
      for (const [x, y, radius] of [
        [5.6, 2.2, 0.34], [2.3, 1.6, 0.24], [8.2, 4.2, 0.26], [11.5, 4.4, 0.3],
        [14.6, 4.2, 0.24], [length - 4.7, 2.4, 0.3], [length - 2.9, 4.1, 0.22],
      ]) paintSpark(context, x, y, radius, colours);
    });
    paintArms(robot, (context, { length, height }) => {
      fillShape(context, [[0, 0], [length, 0], [length, height], [0, height]], colours.dark);
      paintLightning(context, lightning(
        [-0.1, 0.55 * height], [length, 0.45 * height], { width: 0.75, seed: 6, forks: 4, sway: 0.07 },
      ), colours);
      paintSpark(context, 0.3 * length, 0.2 * height, 0.2, colours);
      paintSpark(context, 0.7 * length, 0.82 * height, 0.18, colours);
    });
    paintCaps(robot, (context) => {
      fillCircle(context, 0, 0, 1, colours.accent);
      fillCircle(context, 0, 0, 0.93, INK);
      const bolts = Array.from({ length: 6 }, (_, i) => {
        const angle = ((i + 0.3 * scatter(i, 4)) / 6) * 2 * Math.PI;
        const thick = i % 2 === 0;
        return lightning(polar(0.08, angle), polar(0.9, angle + 0.35), {
          width: thick ? 0.26 : 0.17, seed: 40 + i, forks: thick ? 3 : 2, breaks: 3,
        });
      }).flat();
      context.save();
      context.beginPath();
      context.arc(0, 0, 0.93, 0, 2 * Math.PI);
      context.clip();
      paintLightning(context, bolts, colours);
      context.restore();
      paintSpark(context, 0, 0, 0.36, colours);
    });
  },

  // A chequered flag wrapped round the block: two rows over the ports, the
  // front and the back, and the corners filled down to the bottom; on
  // each arm's front end; and pulled down a whirlpool on each cap.
  chequered({ robot, colours }) {
    paintBody(robot, (context, { length }, side) => {
      const columns = 40;
      const square = length / columns;
      const topEdge = 3.6;
      for (let column = 0; column < columns; column++) {
        const fromEnd = Math.min(column, columns - 1 - column);
        const rows = fromEnd >= 5 && fromEnd < 13 ? Math.ceil(topEdge / square) : 2;
        for (let row = 0; row < rows; row++) {
          // The two sides' squares meet in turn at the front and back.
          context.fillStyle = (column + row + (side > 0 ? 1 : 0)) % 2 ? INK : PAPER;
          // A hair wider, so no gap shows between two.
          context.fillRect(column * square, topEdge - (row + 1) * square, square + 0.01, square + 0.01);
        }
      }
    });
    paintArms(robot, (context, { height }) => {
      const square = height / 3;
      for (let column = 0; column < 4; column++) {
        for (let row = 0; row < 3; row++) {
          context.fillStyle = (column + row) % 2 ? INK : PAPER;
          context.fillRect(column * square, row * square, square, square);
        }
      }
    });
    paintCaps(robot, (context) => {
      const rings = [1, 0.8, 0.62, 0.46, 0.32, 0.2, 0.1];
      const count = 14;
      // Turned further the nearer the middle.
      const at = (turn, r) => polar(r, turn * 2 * Math.PI + 1.5 * (1 - r) ** 1.3);
      const steps = Array.from({ length: 6 }, (_, i) => i / 5);
      for (let ring = 0; ring < rings.length - 1; ring++) {
        const [outer, inner] = [rings[ring], rings[ring + 1]];
        for (let i = 0; i < count; i++) {
          const [from, to] = [i / count, (i + 1) / count + 0.002];
          fillShape(context, [
            ...steps.map((t) => at(from, outer + (inner - outer) * t)),
            ...steps.map((t) => at(to, inner + (outer - inner) * t)),
            ...steps.map((t) => at(to + (from - to) * t, outer)),
          ], (i + ring) % 2 ? INK : PAPER);
        }
      }
      fillCircle(context, 0, 0, 0.12, colours.accent);
    });
  },

  // Fire, from a deep edge to a pale heart, in shades of the accent colour:
  // solid at the nose, curling up the front corners, streaming back over
  // the ports and leaping over the lid, with embers flying off behind;
  // down each arm; and whirling on each cap.
  hotrod({ robot, colours }) {
    const layers = fireLayers(colours.accent);
    paintBody(robot, (context) => {
      paintFire(context, BODY_FLAMES, layers, NOSE_FIRE);
      for (const [x, y, radius] of EMBERS) paintEmber(context, x, y, radius, layers);
    });
    paintArms(robot, (context, { length, height }) => {
      fillShape(context, [[0, 0], [length, 0], [length, height], [0, height]], colours.dark);
      paintFire(context, [
        flame([0.1, 0.5 * height], [0.98 * length, 0.55 * height], 0.95 * height, 0.35, -0.35),
        flame([0.2, 0.75 * height], [0.62 * length, 0.9 * height], 0.5 * height, 0, 0.3),
        flame([0.2, 0.25 * height], [0.72 * length, 0.12 * height], 0.5 * height, 0.1, -0.35),
      ], layers);
    });
    paintCaps(robot, (context) => {
      fillCircle(context, 0, 0, 1, colours.panel);
      const count = 6;
      paintFire(context, Array.from({ length: count }, (_, i) => {
        const angle = (i / count) * 2 * Math.PI;
        return {
          path: [
            polar(0.3, angle), polar(0.62, angle + 0.5),
            polar(0.62, angle + 0.9), polar(0.97, angle + 1.35),
          ],
          width: 0.48,
        };
      }), layers);
      fillCircle(context, 0, 0, 0.26, colours.panel);
    });
  },

  // Blots of paint in the accent colour, the trim and white, thrown at the
  // block, dripping down its corners, and at each arm; and spin art on
  // each cap.
  paint({ robot, colours }) {
    const { accent, trim } = colours;
    paintBody(robot, (context, { length }) => {
      for (const [x, y, radius, colour, seed, drips] of [
        [3.9, 2.3, 1.9, accent, 3, 5], [5.6, 3.5, 0.95, trim, 11, 2], [2.5, 4, 0.7, PAPER, 14, 0],
        [9, 3.7, 0.8, accent, 41, 0], [11.8, 3.4, 0.62, PAPER, 44, 1], [13.6, 4.1, 0.7, trim, 47, 0],
        [length - 4.1, 2.3, 1.8, trim, 21, 5], [length - 5.8, 3.4, 0.8, accent, 31, 2],
        [length - 2.4, 3.9, 0.75, accent, 34, 0], [length - 3.4, 3.3, 0.5, PAPER, 37, 0],
      ]) paintBlot(context, x, y, radius, colour, seed, drips);
    });
    paintArms(robot, (context, { length, height }) => {
      paintBlot(context, 0.72 * length, 0.5 * height, 0.68, trim, 5);
      paintBlot(context, 0.34 * length, 0.45 * height, 0.55, accent, 8);
      paintBlot(context, 0.52 * length, 0.7 * height, 0.32, PAPER, 9);
    });
    paintCaps(robot, (context) => {
      fillCircle(context, 0, 0, 1, PAPER);
      const paints = [accent, trim, colours.panel, lighter(accent, 0.5)];
      for (let i = 0; i < 74; i++) {
        const colour = paints[Math.floor(paints.length * scatter(i, 3))];
        const from = 0.05 + 0.5 * scatter(i, 8);
        const to = Math.min(0.94, from + 0.25 + 0.5 * scatter(i, 20));
        const width = 0.036 + 0.1 * scatter(i, 30) ** 2;
        const streak = Array.from({ length: 12 }, (_, k) => {
          const r = from + ((to - from) * k) / 11;
          // Each by the golden angle from the last, so they spread evenly.
          return polar(r, 2.4 * i + 0.5 * r ** 1.4);
        });
        fillShape(context, ribbon(streak, (t) => width * (0.15 + t)), colour);
        fillCircle(context, ...streak.at(-1), 0.68 * width, colour);
      }
      paintBlot(context, 0, 0, 0.36, accent, 4);
      paintBlot(context, 0.05, 0.03, 0.2, trim, 9);
    });
  },
};

// Returns the point `r` out from the middle at `angle`, as `[x, y]`.
function polar(r, angle) {
  return [r * Math.cos(angle), r * Math.sin(angle)];
}

// Fills the shape through `points`, each `[x, y]`.
function fillShape(context, points, colour) {
  context.fillStyle = canvasColour(colour);
  context.beginPath();
  for (const [x, y] of points) context.lineTo(x, y);
  context.fill();
}

// Returns a hexagon's corners, each `[x, y]`, `radius` out from the
// middle, the first at angle `turn`.
function hexagon(radius, turn = 0) {
  return Array.from({ length: 6 }, (_, i) => polar(radius, turn + (i / 6) * 2 * Math.PI));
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

function fillCircle(context, x, y, radius, colour) {
  context.fillStyle = canvasColour(colour);
  context.beginPath();
  context.arc(x, y, radius, 0, 2 * Math.PI);
  context.fill();
}

// Strokes a line, sharp at its corners, through `points`, each `[x, y]`.
function strokeLine(context, points, width, colour) {
  context.strokeStyle = canvasColour(colour);
  context.lineWidth = width;
  context.lineJoin = 'miter';
  context.miterLimit = 10;
  context.beginPath();
  for (const [x, y] of points) context.lineTo(x, y);
  context.stroke();
}

// Returns the outline of a ribbon along `points`, each `[x, y]`:
// `width(t)` wide, `t` from 0 at its first point to 1 at its last.
function ribbon(points, width) {
  const [left, right] = [[], []];
  points.forEach(([x, y], i) => {
    const [fromX, fromY] = points[Math.max(i - 1, 0)];
    const [toX, toY] = points[Math.min(i + 1, points.length - 1)];
    const long = Math.hypot(toX - fromX, toY - fromY) || 1;
    const half = width(i / (points.length - 1)) / 2;
    const [acrossX, acrossY] = [(-(toY - fromY) / long) * half, ((toX - fromX) / long) * half];
    left.push([x + acrossX, y + acrossY]);
    right.push([x - acrossX, y - acrossY]);
  });
  return [...left, ...right.reverse()];
}

// Writes `text`, a race number, slanted, in the middle of a cap
// (`paintCaps`).
function paintNumber(context, text) {
  const { a, d, e, f } = context.getTransform();
  context.save();
  // In pixels, the right way up, for the font's sake.
  context.setTransform(1, 0, -0.16, 1, e, f);
  const size = -d * (text.length > 1 ? 0.84 : 1.18);
  context.font = `900 italic ${Math.round(size)}px system-ui, sans-serif`;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillStyle = INK;
  context.fillText(text, 0, 0.05 * size, 1.5 * a);
  context.restore();
}

// Returns a jagged line from `from` to `to`, each `[x, y]`: broken in the
// middle of each stretch, `breaks` times over, each break about
// `sway` of the stretch's length aside. `seed` chooses which way.
function jagged(from, to, seed, breaks, sway) {
  let points = [from, to];
  for (let round = 0; round < breaks; round++) {
    points = points.flatMap(([x, y], i) => {
      if (i === points.length - 1) return [[x, y]];
      const [nextX, nextY] = points[i + 1];
      const way = scatter(i + 7 * round, seed) > 0.5 ? 1 : -1;
      const aside = way * sway * (0.6 + 0.8 * scatter(i, seed + round + 50));
      return [[x, y], [
        (x + nextX) / 2 - (nextY - y) * aside, (y + nextY) / 2 + (nextX - x) * aside,
      ]];
    });
  }
  return points;
}

// Returns a bolt of lightning from `from` to `to`, each `[x, y]`, and the
// `forks` it throws off, each forking again: for `paintLightning`, each
// `{ points, width }`, its width at its start. `seed`, `breaks` and
// `sway` are `jagged`'s.
function lightning(from, to, { width, seed, forks = 4, breaks = 4, sway = 0.2 }) {
  const trunk = jagged(from, to, seed, breaks, sway);
  const bolts = [{ points: trunk, width }];
  const heading = Math.atan2(to[1] - from[1], to[0] - from[0]);
  const long = Math.hypot(to[0] - from[0], to[1] - from[1]);
  const reaching = ([x, y], length, angle) => [x + length * Math.cos(angle), y + length * Math.sin(angle)];
  for (let i = 0; i < forks; i++) {
    const along = 0.12 + (0.72 * (i + 0.5 * scatter(i, seed + 1))) / forks;
    const start = trunk[Math.round(trunk.length * along)];
    const turn = i % 2 ? 1 : -1;
    const angle = heading + turn * (0.45 + 0.5 * scatter(i, seed + 2));
    const length = long * (0.2 + 0.22 * scatter(i, seed + 3));
    const fork = jagged(
      start, reaching(start, length, angle), seed + 11 * (i + 1), Math.max(2, breaks - 1), 0.2,
    );
    const middle = fork[Math.floor(fork.length / 2)];
    const twigTip = reaching(middle, 0.5 * length, angle - turn * 0.8);
    const twig = jagged(middle, twigTip, seed + 13 * (i + 1), 2, 0.2);
    bolts.push({ points: fork, width: 0.5 * width }, { points: twig, width: 0.28 * width });
  }
  return bolts;
}

// Paints `bolts`, as `lightning` returns them, each narrowing to its tip:
// on a dark edge, the accent colour, the trim, and a pale core.
function paintLightning(context, bolts, colours) {
  // Each layer's colour, its share of a bolt's width, and its width more.
  const layers = [
    [colours.panel, 1, 0.16], [colours.accent, 1, 0],
    [colours.trim, 0.52, 0], [lighter(colours.trim, 0.8), 0.22, 0],
  ];
  // The edge in proportion on a cap, where bolts are in shares of it.
  const thickest = Math.max(...bolts.map(({ width }) => width));
  for (const [colour, share, more] of layers) {
    for (const { points, width } of bolts) {
      const half = (t) => (width * share * (1 - 0.92 * t) + Math.min(more, 0.3 * thickest)) / 2;
      const last = points.length - 1;
      // Each stretch on its own, past its ends enough to fill the corners.
      for (let i = 0; i < last; i++) {
        const [[x, y], [nextX, nextY]] = [points[i], points[i + 1]];
        const long = Math.hypot(nextX - x, nextY - y);
        const [alongX, alongY] = [(nextX - x) / long, (nextY - y) / long];
        const [from, to] = [half(i / last), half((i + 1) / last)];
        const past = 0.6 * to;
        fillShape(context, [
          [x - alongY * from - alongX * past, y + alongX * from - alongY * past],
          [nextX - alongY * to + alongX * past, nextY + alongX * to + alongY * past],
          [nextX + alongY * to + alongX * past, nextY - alongX * to + alongY * past],
          [x + alongY * from - alongX * past, y - alongX * from - alongY * past],
        ], colour);
      }
    }
  }
}

// Paints a four-pointed spark at `x`, `y`, reaching `radius`.
function paintSpark(context, x, y, radius, colours) {
  const star = (size) => Array.from({ length: 8 }, (_, i) => {
    const reach = i % 2 ? 0.28 : i % 4 ? 0.65 : 1;
    const [dx, dy] = polar(size * reach, (i / 8) * 2 * Math.PI + x);
    return [x + dx, y + dy];
  });
  fillShape(context, star(radius), colours.accent);
  fillShape(context, star(0.6 * radius), lighter(colours.trim, 0.8));
}

// Returns a flame for `paintFire`, from `from` to its tip at `to`, each
// `[x, y]`, and `width` at its root: `path`, a curve's four points. `bow`
// bends its start down, and `hook` its tip up.
function flame(from, to, width, bow, hook) {
  const [[x, y], [tipX, tipY]] = [from, to];
  return {
    path: [
      from, [x + 0.4 * (tipX - x), y - bow], [x + 0.62 * (tipX - x), tipY + 0.2 * bow - hook], to,
    ],
    width,
  };
}

// The `hotrod` decal's flames on the block, in `paintBody`'s space: those
// streaming back over the ports, those over the lid, and those on the
// front corner, ending ahead of the ports.
const BODY_FLAMES = [
  flame([2.4, 2.9], [10.4, 3.2], 1.5, 0.35, -0.5), flame([7.4, 3], [14.6, 3], 1.1, -0.25, 0.7),
  flame([11.6, 3.05], [19.2, 3.2], 0.9, 0.25, -0.35),

  flame([0.2, 3.5], [2.7, 5], 1, 0.1, 0.5), flame([1.7, 3.4], [5, 5.25], 1.35, 0.25, 0.9),
  flame([3.9, 3.3], [7.4, 5.2], 1.4, 0.2, 1), flame([6.3, 3.2], [9.7, 5], 1.2, 0.2, 1),
  flame([8.9, 3.15], [12.2, 4.95], 1, 0.15, 1), flame([11.4, 3.1], [14.6, 4.7], 0.8, 0.15, 0.9),
  flame([14.2, 3.1], [17, 4.4], 0.6, 0.1, 0.8),

  flame([2.5, 2.1], [6.3, 3], 1.15, 0.7, 0.9), flame([2.5, 1.25], [6.35, 2.05], 1.25, 0.75, 0.85),
  flame([2.4, 0.4], [6.3, 1.05], 1.2, 0.55, 0.75), flame([3.4, 0], [5.7, 0.35], 0.7, 0.2, 0.3),
];

// The solid fire at the nose they come from, over the front light strip
// and down beside the window under it: an outline for each of
// `fireLayers`' first three.
const NOSE_FIRE = [
  noseFire(3.1), noseFire(2.8),
  [
    [1.55, 0], [2.3, 0.1], [2.5, 0.7], [2.15, 1.2], [2.6, 1.7], [2.2, 2.3], [2.7, 2.9],
    [1.9, 3.3], [0.8, 3.25], [0.7, 2.95], [1.7, 2.8],
  ],
];

// Returns one of `NOSE_FIRE`'s outlines, its ragged back edge `back` cm
// back from the front.
function noseFire(back) {
  const ragged = [[0, -0.2], [0.25, 0.6], [-0.25, 1.05], [0.25, 1.6], [-0.25, 2], [0.25, 2.6], [0, 3.3]];
  return [
    [-0.2, 2.75], [1.45, 2.65], [1.55, -0.2], ...ragged.map(([s, y]) => [back + s, y]),
    [0.6 * back, 3.75], [-0.2, 3.6],
  ];
}

// The `hotrod` decal's embers, each `[x, y, radius]`, in `paintBody`'s
// space.
const EMBERS = [
  [15.4, 3.9, 0.2], [18.6, 3.3, 0.24], [17.4, 2.5, 0.2], [15.2, 2.2, 0.16],
  [19.6, 3.6, 0.15], [11.2, 4.85, 0.13], [18.6, 4.2, 0.13], [16.3, 1.5, 0.13],
];

// Returns a fire's four colours, from its deep edge to its pale heart, in
// shades of `accent`: through red and yellow for one near them.
function fireLayers(accent) {
  const { h } = new THREE.Color(accent).getHSL({});
  if (h < 0.17 || h > 0.92) {
    return [mixed(accent, '#c41200', 0.72), accent, mixed(accent, '#ffe03a', 0.75), '#fff6c2'];
  }
  return [darker(accent, 0.45), accent, lighter(accent, 0.3), lighter(accent, 0.6)];
}

// Paints `flames`, each `{ path, width }` (`flame`), in `layers`
// (`fireLayers`), each thinner and shorter than the last, and under each
// the outline in `solid` for it, if any.
function paintFire(context, flames, layers, solid = []) {
  const shares = [[1, 1], [0.72, 0.84], [0.44, 0.66], [0.2, 0.46]];
  layers.forEach((colour, layer) => {
    const [wide, long] = shares[layer];
    if (solid[layer]) fillShape(context, solid[layer], colour);
    for (const { path, width } of flames) {
      const curve = new THREE.CubicBezierCurve(...path.map(([x, y]) => new THREE.Vector2(x, y)));
      const steps = 40;
      const spine = Array.from({ length: steps + 1 }, (_, i) => curve.getPoint((long * i) / steps).toArray());
      const root = width * wide;
      // Widest a little way up, then narrowing unevenly to its tip.
      fillShape(context, ribbon(spine, (t) => (
        root * Math.min(1, 0.55 + 3 * t) * (1 - t) ** 0.8 * (1 + 0.18 * Math.sin(7 * t + path[0][0]))
      )), colour);
      fillCircle(context, ...path[0], 0.31 * root, colour);
    }
  });
}

// Paints an ember flying back and up from `x`, `y`, about `radius` thick.
function paintEmber(context, x, y, radius, layers) {
  [1, 0.68, 0.36].forEach((share, layer) => {
    const trail = Array.from({ length: 8 }, (_, i) => {
      const t = (share * i) / 7;
      return [x + 3.2 * radius * t, y + radius * Math.sin(1.4 * t)];
    });
    fillShape(context, ribbon(trail, (t) => 2 * radius * share * (0.5 + 1.5 * t) * (1 - t)), layers[layer]);
  });
}

// Paints a blot of paint at `x`, `y`, about `radius` across its middle,
// with arms and drops thrown out from it, and `drips` runs down from it.
// `seed` chooses its shape.
function paintBlot(context, x, y, radius, colour, seed, drips = 0) {
  const body = 0.66 * radius;
  const arms = Array.from({ length: 15 }, (_, i) => {
    const far = scatter(i, seed + 40);
    return {
      angle: ((i + 0.5 * scatter(i, seed)) / 15) * 2 * Math.PI,
      reach: radius * (scatter(i, seed + 70) < 0.4 ? 0.7 : 0.85 + 0.7 * far * far),
      spread: 0.07 + 0.12 * scatter(i, seed + 90),
      drop: i % 2 === 0 && far > 0.35 ? radius * (0.05 + 0.1 * scatter(i, seed + 9)) : 0,
    };
  });
  const steps = 180;
  fillShape(context, Array.from({ length: steps }, (_, i) => {
    const angle = (i / steps) * 2 * Math.PI;
    const reach = Math.max(...arms.map((arm) => {
      const off = Math.atan2(Math.sin(angle - arm.angle), Math.cos(angle - arm.angle));
      return body + Math.max(0, arm.reach - body) * Math.exp(-((off / arm.spread) ** 2));
    }));
    const [dx, dy] = polar(reach, angle);
    return [x + dx, y + dy];
  }), colour);
  for (const { angle, reach, drop } of arms) {
    if (drop === 0) continue;
    const [dx, dy] = polar(1.28 * reach, angle);
    fillCircle(context, x + dx, y + dy, drop, colour);
  }
  for (let i = 0; i < drips; i++) {
    const at = x + ((i + 0.7 * scatter(i, seed + 6)) / drips - 0.5) * 1.2 * radius;
    const half = radius * (0.035 + 0.075 * scatter(i, seed + 3));
    const long = radius * (0.7 + 1.1 * scatter(i, seed + 5));
    context.fillStyle = canvasColour(colour);
    context.fillRect(at - half, y - long, 2 * half, long);
    fillCircle(context, at, y - long, 1.25 * half, colour);
  }
}

// Returns `{ length, at, inset, outward }` for painting round
// `controller`'s side `side` (-1 left, 1 right): from the middle of its
// front, round its rounded corner, back along its flat and round its
// back corner to the middle of its back, `length` cm at its widest.
// `at(point)` is how far along a point of the block is, before 0 or past
// `length` for one on the other side; `inset(point)` how far in, level
// with the floor, from where the block is widest; and `outward(point)`
// the way out there, level with the floor.
function controllerSide(controller, side) {
  const { radius } = controller;
  const front = controller.width / 2 - radius;
  const corner = (Math.PI / 2) * radius;
  const flat = controller.length / 2 - radius;
  const length = 2 * (front + corner + flat);
  // How far round the nearer corner `point` is, in radians from facing
  // straight ahead or back.
  const turn = ({ x, z }) => {
    if (side * x <= front) return 0;
    if (Math.abs(z) <= flat) return Math.PI / 2;
    return Math.atan2(side * x - front, Math.abs(z) - flat);
  };
  const at = (point) => {
    const angle = turn(point);
    if (Math.abs(point.z) <= flat && side * point.x > front) return length / 2 + point.z;
    const t = angle === 0 ? side * point.x : front + radius * angle;
    return point.z < 0 ? t : length - t;
  };
  const inset = ({ x, z }) => {
    const [dx, dz] = [Math.abs(x) - front, Math.abs(z) - flat];
    return radius - (dx > 0 && dz > 0 ? Math.hypot(dx, dz) : Math.max(dx, dz));
  };
  const outward = (point) => {
    const angle = turn(point);
    return new THREE.Vector3(side * Math.sin(angle), 0, Math.sign(point.z) * Math.cos(angle));
  };
  return { length, at, inset, outward };
}

// Returns `colour`, any colour three.js reads, as '#rrggbb', for a
// canvas.
function canvasColour(colour) {
  return `#${new THREE.Color(colour).getHexString()}`;
}

// Near black and near white, for painted squares and numbers.
const INK = '#1f2933';
const PAPER = '#f5f7fa';

// Returns a canvas `size.length` by `size.height` cm, or any other unit
// `pxPerUnit` is for, painted by `paint(context)` in it: x from its left,
// y up from its bottom.
function paintedCanvas(size, paint, pxPerUnit = TEXT_PX_PER_CM) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.ceil(size.length * pxPerUnit);
  canvas.height = Math.ceil(size.height * pxPerUnit);
  const context = canvas.getContext('2d');
  context.setTransform(
    canvas.width / size.length, 0, 0, -canvas.height / size.height, 0, canvas.height,
  );
  paint(context);
  return canvas;
}

// The shapes `keptShape` keeps, by place, then by key.
const keptShapes = new WeakMap();

// Returns the shape that `make()` returned the first time it was asked
// for by this `place`, one of `Robot.places`' objects that robots share,
// and `key`: a geometry, which robots then share too.
function keptShape(place, key, make) {
  if (!keptShapes.has(place)) keptShapes.set(place, new Map());
  const shapes = keptShapes.get(place);
  if (!shapes.has(key)) shapes.set(key, share(make()));
  return shapes.get(key);
}

// Returns the shape of a part showing a painting `size.length` by
// `size.height` cm on the triangles of `surfaces`, geometries,
// `STAND_OFF` off them. `at(point)` is where on the painting a point of
// the surfaces is, as `[x, y]` in cm, x from its left and y up from its
// bottom; `inside` lists what a point must be to be painted, each a
// function that's negative past its edge; and `shown(normal, point)` is
// whether a triangle facing `normal`, with its middle at `point`, is
// painted at all.
function paintingShape(surfaces, size, { at, inside, shown }) {
  // Each triangle shown, as its corners; and by where a corner is, the
  // way off the surface there: the mean of the triangles' that meet at
  // it, so no crack opens between them.
  const triangles = [];
  const ways = new Map();
  const place = (point) => point.toArray().map((cm) => cm.toFixed(3)).join();
  for (const { index, attributes } of surfaces) {
    for (let i = 0; i < index.count; i += 3) {
      const corners = [0, 1, 2].map((j) => {
        const vertex = index.getX(i + j);
        return {
          point: new THREE.Vector3().fromBufferAttribute(attributes.position, vertex),
          normal: new THREE.Vector3().fromBufferAttribute(attributes.normal, vertex),
        };
      });
      const triangle = new THREE.Triangle(...corners.map(({ point }) => point));
      const facing = triangle.getNormal(new THREE.Vector3());
      if (!shown(facing, triangle.getMidpoint(new THREE.Vector3()))) continue;
      triangles.push(corners);
      for (const { point } of corners) {
        if (!ways.has(place(point))) ways.set(place(point), new THREE.Vector3());
        ways.get(place(point)).add(facing);
      }
    }
  }
  for (const way of ways.values()) way.normalize();

  const positions = [];
  const normals = [];
  const uvs = [];
  for (const triangle of triangles) {
    const corners = triangle.map((corner) => ({ ...corner, way: ways.get(place(corner.point)) }));
    const kept = inside.reduce(clipped, corners);
    for (let j = 1; j < kept.length - 1; j++) {
      for (const { point, normal, way } of [kept[0], kept[j], kept[j + 1]]) {
        const [x, y] = at(point);
        positions.push(...point.clone().addScaledVector(way, STAND_OFF).toArray());
        normals.push(...normal.toArray());
        uvs.push(x / size.length, y / size.height);
      }
    }
  }
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geometry.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
  geometry.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  return geometry;
}

// Returns `geometry` as a painted part. Drawn before the light strips'
// halos, see-through as it is, or it would cover one from some angles.
function painted(geometry, material) {
  const part = mesh(geometry, material);
  part.castShadow = false;
  part.renderOrder = -1;
  return part;
}

// Returns the part of a flat polygon where `within(point)` isn't
// negative, `within` being linear; `corners` are its corners in order,
// each `{ point, normal, way }`.
function clipped(corners, within) {
  const kept = [];
  corners.forEach((corner, i) => {
    const next = corners[(i + 1) % corners.length];
    const [here, there] = [within(corner.point), within(next.point)];
    if (here >= 0) kept.push(corner);
    if ((here < 0) === (there < 0)) return;
    const t = here / (here - there);
    kept.push({
      point: corner.point.clone().lerp(next.point, t),
      normal: corner.normal.clone().lerp(next.normal, t).normalize(),
      way: corner.way.clone().lerp(next.way, t),
    });
  });
  return kept;
}

// Paints the controller block's sides and its lid, each half from the
// middle of its front round to the middle of its back, by
// `paint(context, size, side)`: `paintedCanvas`'s `paint`, on a space
// `size.length` by `size.height` cm, x back from the front and y up from
// the block's bottom, then on over the lid, in towards its opening;
// `side` is -1 for left and 1 for right. Openings in the sides stay open,
// and the light strips on the front and back clear.
function paintBody(robot, paint) {
  const { controller, lights, top } = robot.places;
  const { bottom, widest } = controller;
  for (const side of [-1, 1]) {
    const { length, at, inset, outward } = controllerSide(controller, side);
    // Room to spare: past the edge, a painting's last row is drawn on.
    const height = top.y - bottom + (controller.width - controller.openingWidth) / 2 + 0.2;
    const size = { length, height };
    // The rim is in both.
    const surfaces = new Set([...controller.sides, ...controller.lid]);
    const shape = keptShape(controller, side, () => paintingShape(surfaces, size, {
      at: (point) => [at(point), point.y - bottom + (point.y > widest ? inset(point) : 0)],
      inside: [(point) => side * point.x, (point) => point.y - bottom],
      // Not the walls of openings, which face along the side or in, nor
      // what faces down.
      shown: (normal, point) => normal.dot(outward(point)) > 0.2
        || (point.y > widest && normal.y > 0.1),
    }));
    robot.object.add(painted(shape, textMaterial(paintedCanvas(size, (context) => {
      paint(context, size, side);
      const half = lights.length / 2 + LIGHT_CLEARANCE;
      const from = lights.bottom - LIGHT_CLEARANCE - bottom;
      const high = lights.top - lights.bottom + 2 * LIGHT_CLEARANCE;
      context.clearRect(0, from, half, high);
      context.clearRect(length - half, from, half, high);
    }))));
  }
}

// Paints the motors' caps, all four alike, by `paint(context)`, in shares
// of a cap's radius from its middle: x to the right and y up.
function paintCaps(robot, paint) {
  const { motorCaps } = robot.places;
  const { radius } = motorCaps[0];
  const material = textMaterial(paintedCanvas({ length: 2 * radius, height: 2 * radius }, (context) => {
    context.translate(radius, radius);
    context.scale(radius, radius);
    paint(context);
  }));
  const geometry = new THREE.CircleGeometry(radius, SEGMENTS);
  for (const { side, x, y, z } of motorCaps) {
    const cap = painted(geometry, material);
    cap.position.set(x + side * STAND_OFF, y, z);
    cap.rotation.y = (side * Math.PI) / 2;
    robot.object.add(cap);
  }
}

// Paints the dark strip along each arm's top by `paint(context, size)`:
// `paintedCanvas`'s `paint`, on a space `size.length` by `size.height`
// cm, x back from the strip's front end and y across it.
function paintArms(robot, paint) {
  for (const { group, strip, backward } of robot.places.arms) {
    const size = { length: strip.to - strip.from, height: strip.width };
    const middle = (strip.from + strip.to) / 2;
    const shape = keptShape(strip, 'strip', () => {
      const surface = new THREE.PlaneGeometry(size.height, size.length)
        .rotateX(-Math.PI / 2)
        .translate(0, strip.y, middle);
      return paintingShape([surface], size, {
        at: ({ x, z }) => [size.length / 2 + backward * (z - middle), x + size.height / 2],
        inside: [],
        shown: () => true,
      });
    });
    group.add(painted(shape, textMaterial(paintedCanvas(size, (context) => {
      context.beginPath();
      context.roundRect(0, 0, size.length, size.height, strip.radius);
      context.clip();
      paint(context, size);
    }))));
  }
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
    return ray.intersectObjects(lid).slice(0, 1).map(({ point }) => point.y);
  });
  if (heights.length === 0) throw new Error('No point is on the controller\'s lid.');
  return Math.min(...heights);
}

// Returns a number from 0 to 1 that looks random, the same for the same
// `a` and `b`.
function scatter(a, b) {
  let hash = Math.imul(a, 374761393) + Math.imul(b, 668265263);
  hash = Math.imul(hash ^ (hash >>> 13), 1274126177);
  return ((hash ^ (hash >>> 16)) >>> 0) / 2 ** 32;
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
const TOPPER_BUILDERS = {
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

// Writes `name` flat on the robot's top, reading from behind: on the
// topper's `nameBoard` where it has one, otherwise at `Robot`'s
// `places.name`.
function writeName(parts, name) {
  const { robot, colours } = parts;
  const { name: place } = robot.places;
  const board = parts.nameBoard ?? {
    y: place.y, z: place.z, width: place.width, depth: place.length, colour: colours[place.on],
  };
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(board.width * TEXT_PX_PER_CM);
  canvas.height = Math.round(board.depth * TEXT_PX_PER_CM);
  const context = canvas.getContext('2d');
  context.fillStyle = contrasting(board.colour);
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  fitText(context, name, canvas.width, canvas.height, 700);
  context.fillText(name, canvas.width / 2, canvas.height / 2);
  robot.object.add(flatUp(
    new THREE.PlaneGeometry(board.width, board.depth),
    textMaterial(canvas),
    0, board.y + STAND_OFF, board.z,
  ));
}

// Sets `context`'s font, of `weight`, to the largest size at which
// `text` fits in `width` by `height` pixels, with a margin.
function fitText(context, text, width, height, weight) {
  let size = Math.round(height * 0.8);
  context.font = `${weight} ${size}px system-ui, sans-serif`;
  const textWidth = context.measureText(text).width;
  if (textWidth > width * 0.94) {
    size = Math.max(1, Math.floor((size * width * 0.94) / textWidth));
    context.font = `${weight} ${size}px system-ui, sans-serif`;
  }
}

// A see-through material showing `canvas`. It writes no depth, so that
// where two paintings meet on one surface they don't flicker. Of the kind
// `Robot._wheelInk` is, which every robot has, so that a look compiles no
// shader program for it.
function textMaterial(canvas) {
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return new THREE.MeshStandardMaterial({
    map: texture, roughness: 1, transparent: true, depthWrite: false,
  });
}

// Returns a label showing `name` above the robot of `shape`, which
// reaches `robotHeight` cm high, the same size on screen however far
// away, and never hidden, as arena.js's `buildCardLabel`'s are. Seen
// from straight above, it's drawn up the screen from the robot's centre,
// clear of the robot. A label that can't be sized hides rather than stop
// the view drawing.
function nameTag(name, shape, robotHeight) {
  const height = TAG_PX;
  const measure = document.createElement('canvas').getContext('2d');
  const font = `600 ${Math.round(height * 0.6)}px system-ui, sans-serif`;
  measure.font = font;
  const width = Math.ceil(measure.measureText(name).width + height * 0.8);
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  context.fillStyle = 'rgba(255, 255, 255, 0.9)';
  context.strokeStyle = '#1f2933';
  context.lineWidth = 3;
  context.beginPath();
  context.roundRect(2, 2, width - 4, height - 4, 12);
  context.fill();
  context.stroke();
  context.fillStyle = '#1f2933';
  context.font = font;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillText(name, width / 2, height / 2);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  const tag = new THREE.Sprite(
    new THREE.SpriteMaterial({ map: texture, sizeAttenuation: false, depthTest: false }),
  );
  // With `sizeAttenuation` off, a sprite's scale is a share of the view
  // through a perspective camera, from its field of view, and in
  // centimetres through an orthographic one.
  // How far the robot reaches from its centre, in cm, turned any way.
  const reach = Math.hypot(shape.length_cm, shape.width_cm) / 2;
  tag.onBeforeRender = (renderer, scene, camera) => {
    try {
      const scale = camera.isOrthographicCamera
        ? (TAG_SCREEN_SHARE * (camera.top - camera.bottom)) / camera.zoom
        : 2 * TAG_SCREEN_SHARE * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
      tag.scale.set((scale * width) / height, scale, 1);
      // `center` is the point of the label at its position, in shares of
      // its size: through an orthographic camera, whose `scale` is in
      // cm, the label's bottom edge is `reach` up the screen.
      tag.center.set(0.5, camera.isOrthographicCamera ? -reach / scale : 0.5);
      tag.updateMatrixWorld();
    } catch (error) {
      tag.visible = false;
      console.warn('The name tag could not be drawn, so it is hidden.', error);
    }
  };
  tag.position.y = robotHeight + TAG_ABOVE_CM;
  // Drawn after the scene, so nothing drawn later covers it.
  tag.renderOrder = 1;
  return tag;
}
