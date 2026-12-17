// Robot looks: the colours, parts and name a student chooses for the
// robot in the garage (garage.js), kept in this browser alone. Only for
// show, and every part keeps to ADR-0024's rules for a look.
//
// In the robot's own frame, as robot.js's: forward is -z, right is +x
// and up is +y, in cm.

import * as THREE from 'three';
import { COLOURS, Robot, SEGMENTS } from './robot.js';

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
  spokes: 'Spokes',
  turbine: 'Turbine',
  disc: 'Disc',
};

// On the controller block; all but `none` drawn by `DECAL_BUILDERS`.
export const DECALS = {
  none: 'None',
  stripes: 'Racing stripes',
  flash: 'Side flash',
  chequered: 'Chequered',
  number: 'Race number',
};

// On top of the robot; all but `none` drawn by `TOPPER_BUILDERS`.
export const TOPPERS = {
  none: 'None',
  spoiler: 'Spoiler',
  antenna: 'Antenna',
  exhausts: 'Exhausts',
};

// The most characters a name can have.
export const MAX_NAME_LENGTH = 12;

// The robot as robot.js draws it, with no name.
export const DEFAULT_LOOK = Object.freeze({
  scheme: 'classic',
  // `custom`'s colours, kept while another scheme is chosen.
  body: '#62656b',
  accent: '#c47e5f',
  rim: 'classic',
  decal: 'none',
  // The race number, from 0 to 99, for the `number` decal.
  number: 7,
  topper: 'none',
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

// Returns `value`, as read from storage or anywhere else, as a look:
// each field that isn't one a look can have is `DEFAULT_LOOK`'s.
export function checkedLook(value) {
  const look = { ...DEFAULT_LOOK };
  if (!value || typeof value !== 'object') return look;
  const pick = (key, valid) => {
    if (valid(value[key])) look[key] = value[key];
  };
  const oneOf = (choices) => (choice) => typeof choice === 'string' && Object.hasOwn(choices, choice);
  pick('scheme', oneOf(SCHEMES));
  pick('body', (colour) => typeof colour === 'string' && HEX_COLOUR.test(colour));
  pick('accent', (colour) => typeof colour === 'string' && HEX_COLOUR.test(colour));
  pick('rim', oneOf(RIMS));
  pick('decal', oneOf(DECALS));
  pick('number', (number) => Number.isInteger(number) && number >= 0 && number <= 99);
  pick('topper', oneOf(TOPPERS));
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

// Returns a look with a random scheme, rim, decal, topper and number,
// keeping `look`'s name and custom colours.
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
    number: Math.floor(Math.random() * 100),
    topper: any(TOPPERS),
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
      Object.entries(all).map(([name, color]) => [name, new THREE.MeshLambertMaterial({ color })]),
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
      robot.nameTag = nameTag(name, shape);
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

// Returns `geometry`, drawn in x, y facing +z, as a part flat on a
// wheel's face, which faces out to `face.side`, `out` cm off it.
function onFace(geometry, material, face, out) {
  const part = mesh(geometry, material, face.x + face.side * out, 0, 0);
  part.rotation.y = (face.side * Math.PI) / 2;
  part.castShadow = false;
  return part;
}

// Returns `geometry`, drawn in x, y facing +z, as a part flat on
// `robot`'s controller block's side `side` (-1 left, 1 right), its +x
// forward, centred at height `y` and `z`.
function onSide(robot, geometry, material, side, y, z = 0) {
  const { controller } = robot.places;
  const part = mesh(geometry, material, side * (controller.width / 2 + STAND_OFF), y, z);
  part.rotation.y = (side * Math.PI) / 2;
  // Turned to face left, its +x would point back.
  if (side < 0) part.scale.x = -1;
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

// Each rim adds its parts to `wheel`, the group that turns, on `face`, a
// `Robot.wheelFaces` entry; `parts` is `dressedRobot`'s.
const RIM_BUILDERS = {
  // A dark wheel with five spokes in the accent colour: an odd number,
  // so it never looks the same a half turn on.
  spokes({ shape, materials }, wheel, face) {
    const radius = shape.wheel_diameter_cm / 2;
    wheel.add(onFace(new THREE.CircleGeometry(radius * 0.88, SEGMENTS), materials.panel, face, 0.03));
    wheel.add(onFace(
      new THREE.RingGeometry(radius * 0.76, radius * 0.88, SEGMENTS), materials.accent, face, 0.06,
    ));
    const spoke = new THREE.BoxGeometry(0.25, radius * 0.6, 0.45);
    for (let i = 0; i < 5; i++) {
      const pivot = new THREE.Group();
      pivot.position.x = face.x + face.side * 0.15;
      pivot.rotation.x = (i / 5) * 2 * Math.PI;
      pivot.add(mesh(spoke, materials.accent, 0, radius * 0.47, 0));
      wheel.add(pivot);
    }
    // Standing out as far as the face allows.
    const hub = mesh(
      new THREE.CylinderGeometry(radius * 0.2, radius * 0.2, face.depth, SEGMENTS),
      materials.body, face.x + (face.side * face.depth) / 2, 0, 0,
    );
    hub.rotation.z = Math.PI / 2;
    wheel.add(hub);
  },

  // Six swept blades in the trim colour around a dark hub.
  turbine({ shape, materials }, wheel, face) {
    const radius = shape.wheel_diameter_cm / 2;
    wheel.add(onFace(new THREE.CircleGeometry(radius * 0.88, SEGMENTS), materials.body, face, 0.03));
    const blade = new THREE.Shape();
    blade.moveTo(-0.08 * radius, 0.24 * radius);
    blade.lineTo(0.08 * radius, 0.24 * radius);
    blade.lineTo(0.42 * radius, 0.8 * radius);
    blade.lineTo(0.14 * radius, 0.84 * radius);
    blade.closePath();
    for (let i = 0; i < 6; i++) {
      const geometry = new THREE.ShapeGeometry(blade).rotateZ((i / 6) * 2 * Math.PI);
      wheel.add(onFace(geometry, materials.trim, face, 0.06));
    }
    wheel.add(onFace(new THREE.CircleGeometry(radius * 0.26, SEGMENTS), materials.panel, face, 0.06));
  },

  // A solid disc in the accent colour with one dark slot, which shows it
  // turning.
  disc({ shape, materials }, wheel, face) {
    const radius = shape.wheel_diameter_cm / 2;
    wheel.add(onFace(new THREE.CircleGeometry(radius * 0.88, SEGMENTS), materials.accent, face, 0.03));
    const slot = new THREE.PlaneGeometry(radius * 0.18, radius * 0.6).translate(0, radius * 0.5, 0);
    wheel.add(onFace(slot, materials.panel, face, 0.06));
    wheel.add(onFace(new THREE.CircleGeometry(radius * 0.22, SEGMENTS), materials.panel, face, 0.06));
  },
};

// Each decal adds its parts to the robot; `parts` is `dressedRobot`'s.
const DECAL_BUILDERS = {
  // Two stripes in the accent colour along the controller's top, either
  // side of its dark top, so neither covers the arrow or a name.
  stripes({ robot, materials }) {
    const { controller, top } = robot.places;
    const inner = top.width / 2 + 0.2;
    const outer = controller.width / 2 - 0.25;
    // As far forward and back as the controller's rounded corners leave
    // the stripe's outer edge on its top.
    const corner = controller.width / 2 - controller.radius;
    const reach = controller.length / 2 - controller.radius
      + Math.sqrt(controller.radius ** 2 - (outer - corner) ** 2);
    const geometry = new THREE.PlaneGeometry(outer - inner, 2 * reach - 0.4);
    for (const side of [-1, 1]) {
      robot.object.add(flatUp(
        geometry, materials.accent, (side * (inner + outer)) / 2, controller.top + STAND_OFF, 0,
      ));
    }
  },

  // A lightning bolt in the accent colour along each side, pointing
  // forward.
  flash({ robot, materials }) {
    const { controller } = robot.places;
    const half = controller.length / 2 - controller.radius - 0.3;
    const bolt = new THREE.Shape();
    bolt.moveTo(-half, 0.9);
    bolt.lineTo(0.4, 0.1);
    bolt.lineTo(0.2, 0.7);
    bolt.lineTo(half, -0.9);
    bolt.lineTo(-0.4, -0.1);
    bolt.lineTo(-0.2, -0.7);
    bolt.closePath();
    const geometry = new THREE.ShapeGeometry(bolt);
    const y = sideMiddle(controller);
    for (const side of [-1, 1]) robot.object.add(onSide(robot, geometry, materials.accent, side, y));
  },

  // A band of black and white squares, two rows deep, along each side.
  chequered({ robot }) {
    const { controller } = robot.places;
    const flat = controller.length / 2 - controller.radius;
    const square = 0.7;
    const columns = Math.floor((2 * flat) / square);
    const canvas = document.createElement('canvas');
    canvas.width = columns;
    canvas.height = 2;
    const context = canvas.getContext('2d');
    for (let row = 0; row < 2; row++) {
      for (let column = 0; column < columns; column++) {
        context.fillStyle = (row + column) % 2 ? '#1f2933' : '#f5f7fa';
        context.fillRect(column, row, 1, 1);
      }
    }
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    texture.magFilter = THREE.NearestFilter;
    const material = new THREE.MeshLambertMaterial({ map: texture });
    const geometry = new THREE.PlaneGeometry(columns * square, 2 * square);
    const y = controller.top - 0.25 - square;
    for (const side of [-1, 1]) robot.object.add(onSide(robot, geometry, material, side, y));
  },

  // The look's number in a light roundel on each side.
  number({ robot, look }) {
    const { controller } = robot.places;
    const sizeCm = Math.min(controller.top - sideBottom(controller) - 0.4, 3);
    const px = Math.round(sizeCm * TEXT_PX_PER_CM);
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = px;
    const context = canvas.getContext('2d');
    context.fillStyle = '#f5f7fa';
    context.beginPath();
    context.roundRect(0, 0, px, px, px * 0.22);
    context.fill();
    context.fillStyle = '#1f2933';
    context.font = `700 ${Math.round(px * 0.66)}px system-ui, sans-serif`;
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.fillText(String(look.number), px / 2, px * 0.54);
    const material = textMaterial(canvas);
    const geometry = new THREE.PlaneGeometry(sizeCm, sizeCm);
    const y = sideMiddle(controller);
    for (const side of [-1, 1]) robot.object.add(onSide(robot, geometry, material, side, y));
  },
};

// The lowest part of the controller block's sides that the motors and
// arms leave in view, in cm above the floor.
function sideBottom(controller) {
  return controller.bottom + 0.6;
}

// The middle height of the controller block's sides in view.
function sideMiddle(controller) {
  return (sideBottom(controller) + controller.top) / 2;
}

// Each topper adds its parts to the robot; `parts` is `dressedRobot`'s.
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
    const postZ = controller.length / 2 - 1;
    const postHeight = wingY - controller.top;
    for (const side of [-1, 1]) {
      robot.object.add(mesh(
        new THREE.BoxGeometry(0.5, postHeight, 0.8), materials.dark,
        side * 2.6, controller.top + postHeight / 2, postZ,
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

  // A thin mast at the back left with a flag in the trim colour, flying
  // back, and a ball on top.
  antenna({ robot, materials }) {
    const { controller } = robot.places;
    const height = 12;
    const x = -(controller.width / 2 - 0.85);
    const z = controller.length / 2 - 1.4;
    robot.object.add(mesh(
      new THREE.CylinderGeometry(0.15, 0.15, height, 8), materials.dark,
      x, controller.top + height / 2, z,
    ));
    robot.object.add(mesh(
      new THREE.SphereGeometry(0.45, 12, 8), materials.accent, x, controller.top + height, z,
    ));
    const flag = new THREE.Shape();
    flag.moveTo(0, 0);
    flag.lineTo(3.2, 0.9);
    flag.lineTo(0, 1.8);
    flag.closePath();
    const material = materials.trim.clone();
    material.side = THREE.DoubleSide;
    const flagMesh = mesh(new THREE.ShapeGeometry(flag), material, x, controller.top + height - 2.6, z);
    // Drawn in x, y; turned so its +x points back.
    flagMesh.rotation.y = -Math.PI / 2;
    robot.object.add(flagMesh);
  },

  // Two short pipes out of the back, angled up, dark with an accent rim.
  exhausts({ robot, materials }) {
    const { controller } = robot.places;
    const length = 2.6;
    const tilt = THREE.MathUtils.degToRad(70);
    for (const side of [-1, 1]) {
      const pipe = new THREE.Group();
      pipe.position.set(side * 2, sideMiddle(controller), controller.length / 2 - 0.6);
      // Its +y, along the pipe, turned up and back.
      pipe.rotation.x = tilt;
      pipe.add(mesh(
        new THREE.CylinderGeometry(0.6, 0.6, length, SEGMENTS), materials.dark, 0, length / 2, 0,
      ));
      pipe.add(mesh(
        new THREE.CylinderGeometry(0.7, 0.7, 0.4, SEGMENTS), materials.accent, 0, length, 0,
      ));
      robot.object.add(pipe);
    }
  },
};

// Writes `name` flat on the robot's top, reading from behind: on the
// topper's `nameBoard` where it has one, otherwise on the dark top
// behind the heading arrow.
function writeName(parts, name) {
  const { robot, colours } = parts;
  const { top } = robot.places;
  // The top's corners are rounded; this keeps the name off them.
  const cornerInset = 0.8;
  const board = parts.nameBoard ?? {
    y: top.y,
    z: (top.arrowBack + top.z + top.length / 2) / 2,
    width: top.width - 2 * cornerInset,
    depth: top.z + top.length / 2 - top.arrowBack - 0.5,
    colour: colours.panel,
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

// A see-through material showing `canvas`.
function textMaterial(canvas) {
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return new THREE.MeshLambertMaterial({ map: texture, transparent: true });
}

// Returns a label showing `name` above the robot of `shape`, the same
// size on screen however far away, and never hidden, as arena.js's
// `buildCardLabel`'s are. Seen from straight above, it's drawn up the screen from
// the robot's centre, clear of the robot. A label that can't be sized
// hides rather than stop the view drawing.
function nameTag(name, shape) {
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
  tag.position.y = shape.height_cm + TAG_ABOVE_CM;
  // Drawn after the scene, so nothing drawn later covers it.
  tag.renderOrder = 1;
  return tag;
}
