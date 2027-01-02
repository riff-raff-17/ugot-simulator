// Robot looks: the colours, parts, trail and name a student chooses for
// the robot in the garage (garage.js), kept in this browser alone. Only
// for show, and every part keeps to ADR-0038's rules for a look.
//
// In the robot's own frame, as robot.js's: forward is -z, right is +x
// and up is +y, in cm.

import * as THREE from 'three';
import { DECAL_BUILDERS } from './look-decals.js';
import {
  STAND_OFF,
  TEXT_PX_PER_CM,
  canvasColour,
  keepBuilt,
  keepPaintings,
  keptTexture,
  luminance,
  mesh,
  mixed,
  textMaterial,
} from './look-drawing.js';
import { RIM_BUILDERS } from './look-rims.js';
import { TOPPER_BUILDERS } from './look-toppers.js';
import { COLOURS, Robot, partMaterial } from './robot.js';
import { TRAILS } from './trails.js';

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
  periwinkle: {
    label: 'Periwinkle',
    colours: {
      body: '#7d8ff0', dark: '#5c6bc4', panel: '#272d5c', roller: '#2e3146',
      accent: '#ff8fa3', trim: '#ffe08a',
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
  orrery: 'Orrery',
  neural: 'Neural net',
  harddrive: 'Hard drive',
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
  glitch: 'Glitch',
  wave: 'Data wave',
};

// Choices a kept look may name that others have taken the place of, by
// field: each one's old name, and its new one's.
const REPLACED = {
  rim: { disc: 'reactor', clockwork: 'orrery' },
  decal: { number: 'stripes' },
  trail: { circuit: 'coolant', rainbow: 'equaliser' },
};

// On top of the robot; all but `none` drawn by `TOPPER_BUILDERS`.
export const TOPPERS = {
  none: 'None',
  spoiler: 'Spoiler',
  antenna: 'Buggy whip',
  exhausts: 'Exhausts',
  afterburner: 'Afterburner',
  wings: 'Dragon wings',
  cooler: 'Overclocked',
  scorpion: 'Scorpion',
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
    const makeMaterials = () => Object.fromEntries(
      Object.entries(all).map(([name, color]) => [name, partMaterial(name, color)]),
    );
    const parts = { robot, shape, look, colours: all, materials: null };
    const limited = look.scheme === 'custom';
    // All that a choice's paintings and built parts depend on, but for
    // the number, which `stripes` alone shows.
    const shows = JSON.stringify([shape, all]);
    if (look.rim !== 'classic') {
      const cached = keepBuilt(`rim ${look.rim}`, shows, () => {
        // Fresh per part so cached rims and toppers never share a material.
        const rimParts = { ...parts, materials: makeMaterials() };
        const before = robot.wheels.map((wheel) => wheel.children.length);
        const beforeSpinners = robot.spinners.length;
        robot.wheelFaces.forEach((face, i) => {
          face.group.visible = false;
          RIM_BUILDERS[look.rim](rimParts, robot.wheels[i], face);
        });
        return {
          groups: robot.wheels.map((wheel, i) => wheel.children.slice(before[i])),
          spinners: robot.spinners.slice(beforeSpinners),
        };
      }, { limited });
      if (cached) {
        robot.wheelFaces.forEach((face, i) => {
          face.group.visible = false;
          for (const object of cached.groups[i]) robot.wheels[i].add(object);
        });
        robot.spinners.push(...cached.spinners);
      }
    }
    if (look.decal !== 'none') {
      const number = look.decal === 'stripes' ? look.number : '';
      const decalParts = { ...parts, materials: makeMaterials() };
      keepPaintings(
        `decal ${look.decal}`,
        shows + number,
        () => DECAL_BUILDERS[look.decal](decalParts),
        { limited },
      );
    }
    if (look.topper !== 'none') {
      const cached = keepBuilt(`topper ${look.topper}`, shows, () => {
        const topperParts = { ...parts, materials: makeMaterials() };
        const before = robot.object.children.length;
        const beforeSpinners = robot.spinners.length;
        TOPPER_BUILDERS[look.topper](topperParts);
        parts.nameBoard = topperParts.nameBoard;
        return {
          groups: [robot.object.children.slice(before)],
          spinners: robot.spinners.slice(beforeSpinners),
          nameBoard: topperParts.nameBoard,
        };
      }, { limited });
      if (cached) {
        for (const object of cached.groups[0]) robot.object.add(object);
        robot.spinners.push(...cached.spinners);
        parts.nameBoard = cached.nameBoard;
      }
    }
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

// Returns a colour that shows on `colour`: `LIGHT_MARK` or `DARK_MARK`.
function contrasting(colour) {
  return luminance(colour) < LIGHT_LUMINANCE ? LIGHT_MARK : DARK_MARK;
}

// Returns `geometry`, drawn in x, y facing +z, laid flat facing up at
// height `y`, its +y pointing forward.
function flatUp(geometry, material, x, y, z) {
  const part = mesh(geometry, material, x, y, z);
  part.rotation.x = -Math.PI / 2;
  part.castShadow = false;
  return part;
}

// Writes `name` flat on the robot's top, reading from behind: on the
// topper's `nameBoard` where it has one, otherwise at `Robot`'s
// `places.name`.
function writeName(parts, name) {
  const { robot, colours } = parts;
  const { name: place } = robot.places;
  const board = parts.nameBoard ?? {
    y: place.y, z: place.z, width: place.width, depth: place.length, colour: colours[place.on],
  };
  const ink = contrasting(board.colour);
  const material = keepPaintings(
    'name',
    JSON.stringify([name, board.width, board.depth, ink]),
    () => textMaterial(() => {
      const canvas = document.createElement('canvas');
      canvas.width = Math.round(board.width * TEXT_PX_PER_CM);
      canvas.height = Math.round(board.depth * TEXT_PX_PER_CM);
      const context = canvas.getContext('2d');
      context.fillStyle = ink;
      context.textAlign = 'center';
      context.textBaseline = 'middle';
      fitText(context, name, canvas.width, canvas.height, 700);
      context.fillText(name, canvas.width / 2, canvas.height / 2);
      return canvas;
    }),
    { limited: true },
  );
  robot.object.add(flatUp(
    new THREE.PlaneGeometry(board.width, board.depth),
    material,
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

// Returns a label showing `name` above the robot of `shape`, which
// reaches `robotHeight` cm high, the same size on screen however far
// away, and never hidden, as arena.js's `buildCardLabel`'s are. Seen
// from straight above, it's drawn up the screen from the robot's centre,
// clear of the robot. A label that can't be sized hides rather than stop
// the view drawing.
function nameTag(name, shape, robotHeight) {
  const texture = keepPaintings('nameTag', name, () => keptTexture(() => {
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
    const made = new THREE.CanvasTexture(canvas);
    made.colorSpace = THREE.SRGBColorSpace;
    return made;
  }), { limited: true });
  const { width, height } = texture.image;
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
