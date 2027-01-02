// The robot's trail: what it leaves on the mat as it drives, in the way
// its look (looks.js) chooses. Only for show, as ADR-0038 says.
//
// In the scene's coordinates (arena.js), in cm. A pose here is
// `{ x, z, heading }`: the robot's centre, and its heading in radians,
// positive turning left, not wrapped. A `way` is the heading something
// moves along, whichever way the robot faces.

import * as THREE from 'three';

// The trails, by the name a look keeps, each drawn by
// `TRAIL_BUILDERS`.
export const TRAILS = {
  classic: 'Classic',
  tyres: 'Tyre tracks',
  paws: 'Paw prints',
  equaliser: 'Equaliser',
  fire: 'Fire',
  afterimage: 'Afterimage',
  hex: 'Hex floor',
  coolant: 'Coolant leak',
};

// The most quads a trail's marks have, unless it's given another number,
// and the most poses kept for drawing them again in another way, before
// the oldest half is dropped.
const MOST_QUADS = 20000;
const MOST_POSES = 20000;
// How high flat marks lie above the mat, in cm.
const MARK_HEIGHT_CM = 0.1;
// Pixels per cm in the pictures marks are drawn with.
const MARK_PX_PER_CM = 32;
// How long each piece of a ribbon is, in cm.
const RIBBON_STEP_CM = 1;
// The angle each quad fills on the outside of a ribbon's sharp corner,
// in radians.
const CORNER_STEP = Math.PI / 8;

// Whether `buildMarks` keeps each trail's pictures (`keepTrailPaintings`),
// those kept by trail and robot shape, the set of kept textures so
// `Quads.dispose` leaves them, and the entry being built with.
let keepingPictures = false;
const keptPictures = new Map();
const sharedPictures = new Set();
let usingPictures = null;

// Keeps trail pictures made by `Trail` until `forgetTrailPaintings`, so
// trying trails on sends none to the graphics card again.
export function keepTrailPaintings() {
  keepingPictures = true;
}

// Stops keeping trail pictures and frees those kept since
// `keepTrailPaintings`.
export function forgetTrailPaintings() {
  keepingPictures = false;
  for (const texture of sharedPictures) texture.dispose();
  sharedPictures.clear();
  keptPictures.clear();
}

function shapeKeyOf(shape) {
  if (!shape) return null;
  return JSON.stringify([
    shape.track_cm, shape.wheelbase_cm, shape.wheel_width_cm, shape.wheel_diameter_cm,
  ]);
}

function buildMarks(name, shape, most) {
  if (!keepingPictures) return TRAIL_BUILDERS[name](shape, most);
  const key = `${name} ${name === 'classic' ? '' : shapeKeyOf(shape)}`;
  const existing = keptPictures.get(key);
  const textures = existing ?? [];
  usingPictures = { textures, count: 0 };
  try {
    const marks = TRAIL_BUILDERS[name](shape, most);
    if (!existing) {
      keptPictures.set(key, textures);
      for (const texture of textures) sharedPictures.add(texture);
    }
    return marks;
  } catch (error) {
    if (!existing) {
      for (const texture of textures) texture.dispose();
    }
    throw error;
  } finally {
    usingPictures = null;
  }
}

// The trail behind one robot, as `object`, for a scene. It grows by
// `add` and `follow`, and is drawn again in another way by `setLook`. A
// trail that fails gives way to the classic one, with a warning in the
// console.
export class Trail {
  // `most` is the most quads its marks have. All the room for them is
  // sent to the GPU when it's first drawn. `name`, one of `TRAILS`, and
  // `shape`, the `arena` event's `robot`, build it in that trail straight
  // away rather than starting from `classic`.
  constructor(most = MOST_QUADS, name = 'classic', shape = null) {
    this._most = most;
    this.object = new THREE.Group();
    // Whether it looks different since this was last set to false, which
    // is for whoever draws it to do.
    this.changed = true;
    // The poses `add` was given, oldest first, and the last one the marks
    // have been drawn to.
    this._poses = [];
    this._last = null;
    // The page's time at the last `follow`, in seconds.
    this._nowS = -Infinity;
    this._name = name;
    this._shapeKey = shapeKeyOf(shape);
    this._marks = null;
    this._guard(() => {
      this._marks = buildMarks(name, shape, most);
      this.object.add(...this._marks.meshes);
    });
  }

  // Draws the trail as `name`, one of `TRAILS`, for a robot of `shape`,
  // the `arena` event's `robot`: all of it, where it was another.
  setLook(name, shape) {
    const shapeKey = shapeKeyOf(shape);
    if (name === this._name && shapeKey === this._shapeKey) return;
    this._shapeKey = shapeKey;
    this._guard(() => this._use(name, buildMarks(name, shape, this._most)));
  }

  // Draws the trail or hides it; hidden, it still grows.
  setShown(shown) {
    this.object.visible = shown;
    this.changed = true;
  }

  clear() {
    this._poses = [];
    this._last = null;
    this._marks.clear();
    this.changed = true;
  }

  // Adds a pose the robot has reached, before `follow` is given any past
  // it.
  add(pose) {
    if (this._poses.length === MOST_POSES) this._poses.splice(0, MOST_POSES / 2);
    if (!samePose(pose, this._poses.at(-1))) this._poses.push(pose);
    this._guard(() => this._moveTo(pose));
  }

  // Draws the trail on to the robot at `pose`, on its way to the next
  // one `add` is given, as it is at the page's time `nowS`, in seconds,
  // for `camera`.
  follow(pose, nowS, camera) {
    this._nowS = nowS;
    this._guard(() => {
      if (!samePose(pose, this._last)) this._moveTo(pose);
      if (this.object.visible && this._marks.animate?.(nowS, camera)) this.changed = true;
    });
  }

  // Stops drawing the marks that are wholly beyond `z`, towards +z.
  hideBeyond(z) {
    this._marks.laid.hideBeyond(z);
  }

  // Frees the GPU memory it uses.
  dispose() {
    this._marks.dispose();
  }

  _moveTo(pose) {
    if (this.object.visible && !samePose(pose, this._last)) this.changed = true;
    if (this._last) this._marks.move(this._last, pose, this._nowS);
    else if (this._poses.length === 0) this._poses.push(pose);
    this._marks.reach?.(pose);
    this._last = pose;
  }

  // Draws the whole trail with `marks`, in place of those shown.
  _use(name, marks) {
    // Long past, so nothing starts burning again.
    this._poses.forEach((pose, i) => {
      if (i > 0) marks.move(this._poses[i - 1], pose, -Infinity);
    });
    if (this._last && this._poses.length > 0) marks.move(this._poses.at(-1), this._last, -Infinity);
    if (this._last) marks.reach?.(this._last);
    if (this._marks) {
      this.object.remove(...this._marks.meshes);
      this._marks.dispose();
    }
    this._name = name;
    this._marks = marks;
    this.object.add(...marks.meshes);
    this.changed = true;
  }

  // Runs `draw`; if it throws, warns and goes on with the classic trail.
  _guard(draw) {
    try {
      draw();
    } catch (error) {
      console.warn('The robot\'s trail could not be drawn, so it is the classic one.', error);
      this._use('classic', buildMarks('classic', null, this._most));
    }
  }
}

// Each returns a trail's marks, at most `most` quads, for a robot of
// `shape`, the `arena` event's `robot`, which `classic` doesn't need:
// - `meshes`: what's drawn.
// - `laid`: the `Quads` that stay on the mat.
// - `move(from, to, nowS)`: marks the robot's way from one pose to the
//   next, at the page's time `nowS`.
// - `reach(pose)`, if any: draws on to `pose`, until the next `move`.
// - `animate(nowS, camera)`, if any: draws what changes with time, and
//   returns whether anything may have since the last call.
// - `clear()` and `dispose()`.
//
// None is near black and as wide as a track's tape, which it could be
// taken for.
const TRAIL_BUILDERS = {
  classic: (shape, most) => new Ribbon({
    most,
    width: 1.2,
    repeat: 1,
    paint(context) {
      context.fillStyle = '#14b8a6';
      context.fillRect(0, 0, 1.2, 1);
    },
  }),

  // The mark of each wheel's rollers, which slant as they touch the mat:
  // the other way from a wheel's top ones (robot.js's `_buildWheel`).
  tyres(shape, most) {
    const width = shape.wheel_width_cm;
    return new Stamps({
      most,
      size: { width, length: width },
      paint(context) {
        const [inset, slant] = [0.7, 0.8 * (width / 2 - 0.7)];
        context.strokeStyle = '#7288a8';
        context.lineCap = 'round';
        context.lineWidth = 0.65;
        context.beginPath();
        context.moveTo(inset, width / 2 + slant);
        context.lineTo(width - inset, width / 2 - slant);
        context.stroke();
      },
      lay: (stamp) => [-1, 1].flatMap((end) => [-1, 1].map((side) => new Walker(
        1.9,
        (pose) => wheelPlace(shape, side, end, pose),
        ({ x, z, heading }) => stamp({ x, z, heading, mirrored: side * end < 0 }),
      ))),
    });
  },

  paws: (shape, most) => new Paws(most),

  equaliser: (shape, most) => new Equaliser(shape, most),

  fire: (shape, most) => new Fire(shape, most),

  afterimage: (shape, most) => new Afterimage(shape, most),

  hex: (shape, most) => new HexFloor(shape, most),

  coolant: (shape, most) => new Coolant(most),
};

// Quads with one picture, drawn as one mesh: `length` of them, each
// after the ones before it.
//
// Its material's settings and its geometry's attributes are the light
// strips' halos' (robot.js), so it takes the shader program the view
// already has: compiling one is slow on Windows (`View.showArena` says
// why). So it's unlit, and shows only from the side its corners go round
// anticlockwise.
class Quads {
  // `map` is the picture, which it owns; `most`, how many there's room
  // for; `flat`, whether they lie on the mat; and `order`, the mesh's
  // `renderOrder`.
  constructor({ map, most, flat = true, order }) {
    this._most = most;
    this.length = 0;
    // The first one drawn.
    this._first = 0;
    const attribute = (size) => {
      const made = new THREE.BufferAttribute(new Float32Array(most * 4 * size), size);
      made.setUsage(THREE.DynamicDrawUsage);
      return made;
    };
    this._position = attribute(3);
    this._uv = attribute(2);
    const corners = new Uint32Array(most * 6);
    for (let i = 0; i < most; i++) {
      corners.set([0, 1, 2, 0, 2, 3].map((corner) => 4 * i + corner), 6 * i);
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute('position', this._position);
    geometry.setAttribute('uv', this._uv);
    // Not read, as it's unlit, so left at 0.
    geometry.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(most * 4 * 4), 4, true));
    geometry.setIndex(new THREE.BufferAttribute(corners, 1));
    this.mesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
      map,
      transparent: true,
      depthWrite: false,
      polygonOffset: flat,
      polygonOffsetFactor: -1,
      polygonOffsetUnits: -1,
    }));
    this.mesh.renderOrder = order;
    // Its bounds change as it grows.
    this.mesh.frustumCulled = false;
    this.cut(0);
  }

  // Makes room for `count` more, dropping the oldest half if they don't
  // fit. Returns how many it dropped.
  makeRoom(count) {
    if (this.length + count <= this._most) return 0;
    const dropped = Math.floor(this.length / 2);
    for (const attribute of [this._position, this._uv]) {
      const floats = 4 * attribute.itemSize;
      attribute.array.copyWithin(0, dropped * floats, this.length * floats);
      changed(attribute, 0, (this.length - dropped) * floats);
    }
    this._first = Math.max(0, this._first - dropped);
    this.cut(this.length - dropped);
    return dropped;
  }

  // Adds one with its corners at `corners`, four of `[x, y, z]`, where
  // the picture's points `uvs`, four of `[u, v]`, are. Requires room.
  add(corners, uvs) {
    const [positionStart, uvStart] = [12 * this.length, 8 * this.length];
    corners.forEach((corner, i) => this._position.array.set(corner, positionStart + 3 * i));
    uvs.forEach((uv, i) => this._uv.array.set(uv, uvStart + 2 * i));
    changed(this._position, positionStart, 12);
    changed(this._uv, uvStart, 8);
    this.cut(this.length + 1);
  }

  // Keeps only the oldest `length`.
  cut(length) {
    this.length = length;
    this._first = Math.min(this._first, length);
    this.mesh.geometry.setDrawRange(6 * this._first, 6 * (length - this._first));
  }

  // As `Trail.hideBeyond`.
  hideBeyond(z) {
    const beyond = (quad) => [0, 1, 2, 3].every((corner) => this._position.getZ(4 * quad + corner) > z);
    while (this._first < this.length && beyond(this._first)) this._first += 1;
    // Newer ones too, as one wheel's marks are beyond before another's:
    // shrunk to a point, which isn't drawn.
    for (let quad = this._first; quad < this.length; quad++) {
      if (!beyond(quad)) continue;
      const start = 12 * quad;
      for (const corner of [1, 2, 3]) {
        this._position.array.copyWithin(start + 3 * corner, start, start + 3);
      }
      changed(this._position, start, 12);
    }
    this.cut(this.length);
  }

  dispose() {
    this.mesh.geometry.dispose();
    if (!sharedPictures.has(this.mesh.material.map)) this.mesh.material.map.dispose();
    this.mesh.material.dispose();
  }
}

// Has `attribute` send `count` floats from `start` to the GPU when it's
// next drawn, in one range with any others waiting, however long it's
// hidden.
function changed(attribute, start, count) {
  const waiting = attribute.updateRanges[0];
  const from = Math.min(start, waiting?.start ?? start);
  const to = Math.max(start + count, waiting ? waiting.start + waiting.count : 0);
  attribute.clearUpdateRanges();
  attribute.addUpdateRange(from, to - from);
  attribute.needsUpdate = true;
}

// Calls `onStep` at even steps along the way a point of the robot takes:
// `stepCm` apart, from where it starts. `place(pose)` is that point,
// `{ x, z }`. `onStep` is given `{ x, z, heading, way, count }`: the
// point, the robot's heading there, the point's way, and how many steps
// came before.
class Walker {
  constructor(stepCm, place, onStep) {
    this._stepCm = stepCm;
    this._place = place;
    this._onStep = onStep;
    this.clear();
  }

  clear() {
    this._count = 0;
    // How far it is to the next step, in cm.
    this._left = 0;
  }

  move(from, to) {
    const [a, b] = [this._place(from), this._place(to)];
    const length = Math.hypot(b.x - a.x, b.z - a.z);
    if (length === 0) return;
    const way = wayBetween(a, b);
    while (this._left <= length) {
      const share = this._left / length;
      this._onStep({
        x: a.x + share * (b.x - a.x),
        z: a.z + share * (b.z - a.z),
        heading: from.heading + share * (to.heading - from.heading),
        way,
        count: this._count,
      });
      this._count += 1;
      this._left += this._stepCm;
    }
    this._left -= length;
  }
}

// Calls `onStep(pose)` at even steps as the robot moves, turning on the
// spot too: each time it has gone `stepCm`, turned `stepRad`, or some of
// each that adds up to one step.
class Paces {
  constructor(stepCm, stepRad, onStep) {
    this._stepCm = stepCm;
    this._stepRad = stepRad;
    this._onStep = onStep;
    this.clear();
  }

  clear() {
    // How far it is to the next step, as a share of one.
    this._left = 0;
  }

  move(from, to) {
    const turn = to.heading - from.heading;
    const steps = lengthBetween(from, to) / this._stepCm + Math.abs(turn) / this._stepRad;
    if (steps === 0) return;
    while (this._left <= steps) {
      const share = this._left / steps;
      this._onStep({
        x: from.x + share * (to.x - from.x),
        z: from.z + share * (to.z - from.z),
        heading: from.heading + share * turn,
      });
      this._left += 1;
    }
    this._left -= steps;
  }
}

// Marks that run on without a break along the way of the robot's centre,
// `width` cm across, with a picture `repeat` cm long over and over.
// `paint(context)` paints it in cm: x from the left, y back from its
// front.
class Ribbon {
  constructor({ most, width, repeat, paint }) {
    this._half = width / 2;
    this._repeat = repeat;
    const map = picture(width, repeat, paint);
    map.wrapT = THREE.RepeatWrapping;
    this.laid = new Quads({ map, most, order: -3 });
    this.meshes = [this.laid.mesh];
    this._walker = new Walker(RIBBON_STEP_CM, (pose) => pose, (point) => this._extend(point));
    this.clear();
  }

  clear() {
    this.laid.cut(0);
    // How many quads are done: those after them are drawn again as it
    // grows, as a piece's end depends on where the next one goes.
    this._done = 0;
    // The last piece, `{ from, to, way, edge, along }`: from one point to
    // the next, along `way`, its start's `edge`, and how far along the
    // ribbon it starts, in cm. Without `from`, only the ribbon's start.
    this._piece = null;
    this._walker.clear();
  }

  move(from, to) {
    this._walker.move(from, to);
  }

  // Draws on to `point`, until it next grows.
  reach(point) {
    if (this._piece) this._drawTo(point);
  }

  dispose() {
    this.laid.dispose();
  }

  _extend(point) {
    if (!this._piece) {
      this._piece = { from: null, to: point, along: 0 };
      return;
    }
    const next = this._drawTo(point);
    if (!next) return;
    this._piece = next;
    // All but the piece just started.
    this._done = this.laid.length - 1;
  }

  // Draws the last piece to its end, the corner there and a new piece on
  // to `point`. Returns the new one, or `null` for one of no length.
  _drawTo(point) {
    const { from, to, way: wayIn, edge, along } = this._piece;
    this.laid.cut(this._done);
    // A piece, half a turn's corner and another piece.
    this._done -= this.laid.makeRoom(2 + Math.ceil(Math.PI / CORNER_STEP));
    if (point.x === to.x && point.z === to.z) {
      if (from) this._drawPiece(edge, this._edge(to, wayIn), along, lengthBetween(from, to));
      return null;
    }
    const way = wayBetween(to, point);
    let start = this._edge(to, way);
    let startAlong = along;
    if (from) {
      const length = lengthBetween(from, to);
      startAlong += length;
      const turn = turnBetween(wayIn, way);
      // On a sharper turn, the inner edge would double back on itself.
      const sharp = Math.abs(turn) * this._half > RIBBON_STEP_CM;
      if (!sharp) start = this._edge(to, wayIn + turn / 2, 1 / Math.cos(turn / 2));
      this._drawPiece(edge, sharp ? this._edge(to, wayIn) : start, along, length);
      if (sharp) this._drawCorner(to, wayIn, turn, startAlong);
    }
    this._drawPiece(start, this._edge(point, way), startAlong, lengthBetween(to, point));
    return { from: to, to: point, way, edge: start, along: startAlong };
  }

  // Returns the ribbon's left and right at `point`, square to `way`, each
  // `stretch` times half its width away.
  _edge(point, way, stretch = 1) {
    const [across, along] = [Math.cos(way), -Math.sin(way)].map((share) => share * this._half * stretch);
    return {
      left: [point.x - across, MARK_HEIGHT_CM, point.z - along],
      right: [point.x + across, MARK_HEIGHT_CM, point.z + along],
    };
  }

  _drawPiece(start, end, along, length) {
    const v = (along % this._repeat) / this._repeat;
    const vEnd = v + length / this._repeat;
    this.laid.add(
      [start.left, start.right, end.right, end.left],
      [[0, v], [1, v], [1, vEnd], [0, vEnd]],
    );
  }

  // Fills the outside of the corner at `point`, where the ribbon goes
  // from `way` to `way + turn`, round from one edge to the other.
  _drawCorner(point, way, turn, along) {
    const v = (along % this._repeat) / this._repeat;
    const middle = [point.x, MARK_HEIGHT_CM, point.z];
    const steps = Math.ceil(Math.abs(turn) / CORNER_STEP);
    for (let i = 0; i < steps; i++) {
      const [a, b] = [i, i + 1].map((step) => this._edge(point, way + (step / steps) * turn));
      if (turn > 0) {
        this.laid.add([middle, a.right, b.right, middle], [[0.5, v], [1, v], [1, v], [0.5, v]]);
      } else {
        this.laid.add([a.left, middle, middle, b.left], [[0, v], [0.5, v], [0.5, v], [0, v]]);
      }
    }
  }
}

// Separate marks, all with one picture, `size.width` by `size.length` cm,
// which `paint` paints as `Ribbon`'s does. `lay(stamp)` returns the
// `Walker`s that place them by calling `stamp({ x, z, heading, mirrored })`:
// a mark's middle, the heading its picture's front points to, and whether
// its left and right are swapped.
class Stamps {
  constructor({ most, size, paint, lay }) {
    this.laid = new Quads({ map: picture(size.width, size.length, paint), most, order: -3 });
    this.meshes = [this.laid.mesh];
    this._walkers = lay(({ x, z, heading, mirrored = false }) => {
      this.laid.makeRoom(1);
      this.laid.add(flatCorners(x, z, heading, size), mirrored ? MIRRORED : WHOLE);
    });
  }

  move(from, to) {
    for (const walker of this._walkers) walker.move(from, to);
  }

  clear() {
    this.laid.cut(0);
    for (const walker of this._walkers) walker.clear();
  }

  dispose() {
    this.laid.dispose();
  }
}

// How far apart prints are along the robot's way, and how far to each side
// of it, in cm; how long each is lively, in seconds; and the most that are,
// or that wait to land, at once.
const PRINT_STEP_CM = 7.6;
const PRINT_APART_CM = 4.4;
const PRINT_S = 1.5;
const MOST_PRINTS = 40;
// Half the width and length, in cm, of where none has landed yet: under the
// robot.
const PRINTS_UNDER = { across: 12, along: 10 };
// The sides of the picture of a print that stays, and of those of a lively
// one, in cm.
const PRINT_CM = 7;
const POP_CM = 7.8;
const PRINT_PX_PER_CM = 12;
// A lively print's colours as it ages, and those of the one that stays.
const POP_COLOURS = [
  { rim: '#c22d4b', fill: '#ff5d6c' },
  { rim: '#d9566c', fill: '#ff8088' },
  { rim: '#eb8f97', fill: '#fcaaa8' },
];
const PRINT_COLOURS = { rim: '#f0958a', fill: '#fbc3b8' };
// The ring round a print as it lands, then as it fades: its colour, and how
// thick it is, in cm.
const POP_RINGS = [{ colour: '#ffb224', width: 0.66 }, { colour: '#ffd37a', width: 0.35 }];
const POP_STARS = 5;
// Where the picture has the prints, the rings and a star.
const POP_PARTS = { print: 0, ring: 3, star: 5, count: 6 };
// How far through a print's time it has dropped to the mat, and its ring and
// stars have gone.
const POP_DROP = 0.09;
const POP_BURST = 0.55;

// Paw prints left and right of the robot's way, each pointing as the robot
// faces, so strafing leaves them sideways on. Once the robot is off its
// place, each lands there with a bounce, in a ring and stars, then pales to
// a print that stays.
class Paws {
  constructor(most) {
    this.laid = new Quads({
      map: picture(PRINT_CM, PRINT_CM, paintPrint, PRINT_PX_PER_CM), most, order: -3,
    });
    this._live = new Quads({
      map: picture(POP_CM * POP_PARTS.count, POP_CM, paintPops, PRINT_PX_PER_CM),
      // A ring, its stars and a print.
      most: (2 + POP_STARS) * MOST_PRINTS,
      order: -2,
    });
    this.meshes = [this.laid.mesh, this._live.mesh];
    this._still = window.matchMedia('(prefers-reduced-motion: reduce)');
    this._walker = new Walker(PRINT_STEP_CM, (pose) => pose, (step) => this._place(step));
    this.clear();
  }

  move(from, to, nowS) {
    this._nowS = nowS;
    this._walker.move(from, to);
    const waiting = this._waiting;
    this._waiting = waiting.filter((print) => isUnder(print, to, PRINTS_UNDER));
    for (const print of waiting) {
      if (!this._waiting.includes(print)) this._land(print);
    }
  }

  animate(nowS) {
    // The last one paling is a change too.
    const lively = this._prints.length > 0;
    this._prints = this._prints.filter(({ landedS }) => nowS - landedS < PRINT_S);
    this._live.cut(0);
    for (const print of this._prints) this._draw(print, (nowS - print.landedS) / PRINT_S);
    return lively;
  }

  clear() {
    this._nowS = -Infinity;
    // The prints under the robot, and the lively ones, oldest first:
    // `{ x, z, heading, seed, mirrored }`, and `landedS`, the page's time
    // each lively one landed.
    this._waiting = [];
    this._prints = [];
    for (const quads of [this.laid, this._live]) quads.cut(0);
    this._walker.clear();
  }

  dispose() {
    for (const quads of [this.laid, this._live]) quads.dispose();
  }

  _place({ x, z, heading, way, count }) {
    const side = count % 2 === 0 ? -1 : 1;
    if (this._waiting.length === MOST_PRINTS) this._land(this._waiting.shift());
    this._waiting.push({
      x: x + Math.cos(way) * side * PRINT_APART_CM,
      z: z - Math.sin(way) * side * PRINT_APART_CM,
      // Toes out.
      heading: heading - 0.12 * side,
      seed: count,
      mirrored: side > 0,
    });
  }

  // Lays the print that stays, which the lively one covers.
  _land(print) {
    const { x, z, heading, mirrored } = print;
    this.laid.makeRoom(1);
    this.laid.add(
      flatCorners(x, z, heading, { width: PRINT_CM, length: PRINT_CM }), frameUvs(0, 1, mirrored),
    );
    if (this._nowS === -Infinity) return;
    if (this._prints.length === MOST_PRINTS) this._prints.shift();
    this._prints.push({ ...print, landedS: this._nowS });
  }

  // Draws a print as it is `age` of the way through its time.
  _draw({ x, z, heading, seed, mirrored }, age) {
    const add = (part, scale, turn = 0, right = 0, back = 0) => {
      const size = { width: POP_CM * scale, length: POP_CM * scale };
      this._live.add(
        flatCorners(x + right, z + back, heading + turn, size),
        frameUvs(part, POP_PARTS.count, mirrored),
      );
    };
    const burst = age / POP_BURST;
    if (!this._still.matches && burst < 1) {
      const out = 1 - (1 - burst) ** 2;
      add(POP_PARTS.ring + Math.floor(burst * POP_RINGS.length), 0.8 + 0.86 * out);
      for (let i = 0; i < POP_STARS; i++) {
        const angle = 2 * Math.PI * (i / POP_STARS + 0.12 * scatter(seed, i)) + seed;
        const far = 2.5 + (4.6 + 2 * scatter(seed, i + 9)) * out;
        add(POP_PARTS.star, 0.52 * (1 - burst ** 2), 3 * burst, far * Math.cos(angle), far * Math.sin(angle));
      }
    }
    const pale = [0.55, 0.8].filter((from) => age >= from).length;
    add(POP_PARTS.print + pale, this._still.matches ? 1 : landingSize(age));
  }
}

// Returns how large a print is, `age` of the way through its time: it drops
// from above, then bounces.
function landingSize(age) {
  if (age < POP_DROP) return 1.75 - 0.9 * (age / POP_DROP);
  const since = age - POP_DROP;
  return 1 - 0.15 * Math.exp(-14 * since) * Math.cos(40 * since);
}

// A bar's sides, how far it is to the next along a wheel's path, and how
// high each of its levels is, in cm; how long it stands once the robot is
// off it, in seconds; and the most there are at once.
const BAR = { side: 3.8, step: 5.6, level: 2 };
const BAR_S = 1.25;
const MOST_BARS = 60;
// The levels' colours, from the foot up: a bar's front and back, its other
// two sides, and its top.
const BAR_LEVELS = [
  { face: '#12b5a4', side: '#0b8c80', top: '#5fdccd' },
  { face: '#2fc07a', side: '#1f965d', top: '#7fe3ae' },
  { face: '#8fcc33', side: '#6a9f1f', top: '#bdea73' },
  { face: '#ffcf26', side: '#d3a20c', top: '#ffe680' },
  { face: '#ff9a2b', side: '#d1720f', top: '#ffc27d' },
  { face: '#ff5a5f', side: '#cc343c', top: '#ff9a9c' },
  { face: '#f0379f', side: '#b81f77', top: '#fb86c6' },
];
// The tiles that stay, from the quietest bar's to the loudest's.
const BAR_TILES = ['#7fd0c6', '#c3d77a', '#f2cf6b', '#f29bb8'];
// The picture of a bar has its sides as tall columns side by side, then its
// tops as one more, each level a cell `BAR.side` square.
const BAR_PARTS = { face: 0, side: 1, top: 2, count: 3 };
const BAR_PX_PER_CM = 9;
const BAR_TILE_PX_PER_CM = 12;
// Half the width and length, in cm, of where no bar stands: the robot.
const BARS_UNDER = { across: 12.2, along: 16.2 };

// Blocks that leap up along the wheels' paths once the robot is off them, as
// a music display's bars do, and leave a row of tiles.
class Equaliser {
  constructor(shape, most) {
    this.laid = new Quads({
      map: picture(BAR.side * BAR_TILES.length, BAR.side, paintBarTiles, BAR_TILE_PX_PER_CM),
      most,
      order: -3,
    });
    this._live = new Quads({
      map: picture(BAR.side * BAR_PARTS.count, BAR.side * BAR_LEVELS.length, paintBars, BAR_PX_PER_CM),
      // Two sides and a top.
      most: 3 * MOST_BARS,
      flat: false,
      order: -1,
    });
    this.meshes = [this.laid.mesh, this._live.mesh];
    this._still = window.matchMedia('(prefers-reduced-motion: reduce)');
    this._walkers = [-1, 1].flatMap((end) => [-1, 1].map((side) => new Walker(
      BAR.step,
      (pose) => wheelPlace(shape, side, end, pose),
      ({ x, z, heading, way, count }) => {
        // Not where another wheel follows this one along the same path.
        const wheel = wheelPlace(shape, side, end, { x: 0, z: 0, heading });
        const ahead = -wheel.x * Math.sin(way) - wheel.z * Math.cos(way);
        if (ahead < 1) this._place(x, z, way, 2 * count + (side + 1) / 2);
      },
    )));
    this.clear();
  }

  move(from, to, nowS) {
    this._nowS = nowS;
    for (const walker of this._walkers) walker.move(from, to);
    for (const bar of this._bars) {
      if (isUnder(bar, to, BARS_UNDER)) bar.offS = null;
      else bar.offS ??= nowS;
    }
  }

  animate(nowS, camera) {
    // The last bar going is a change too; those under the robot aren't
    // drawn.
    const standing = this._bars.some(({ offS }) => offS !== null);
    this._bars = this._bars.filter(({ offS }) => offS === null || nowS - offS < BAR_S);
    this._live.cut(0);
    if (!standing) return false;
    camera.updateMatrixWorld();
    const back = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 2);
    for (const bar of farthestFirst(this._bars, back)) {
      if (bar.offS !== null) this._stand(bar, this._levelsOf(bar, nowS), camera, back);
    }
    return true;
  }

  clear() {
    this._nowS = -Infinity;
    // `{ x, z, way, seed, offS }`, oldest first: its middle, the wheel's way
    // there, and the page's time the robot went off it, or `null`.
    this._bars = [];
    for (const quads of [this.laid, this._live]) quads.cut(0);
    for (const walker of this._walkers) walker.clear();
  }

  dispose() {
    for (const quads of [this.laid, this._live]) quads.dispose();
  }

  _place(x, z, way, seed) {
    this.laid.makeRoom(1);
    this.laid.add(
      flatCorners(x, z, way, { width: BAR.side, length: BAR.side }),
      frameUvs(Math.floor(loudness(seed) * BAR_TILES.length), BAR_TILES.length),
    );
    if (this._nowS === -Infinity) return;
    if (this._bars.length === MOST_BARS) this._bars.shift();
    this._bars.push({ x, z, way, seed, offS: null });
  }

  // Returns how many levels a bar has at the page's time `nowS`.
  _levelsOf({ seed, offS }, nowS) {
    const most = BAR_LEVELS.length;
    const loud = 0.68 + 0.32 * loudness(seed);
    if (this._still.matches) return Math.ceil(loud * most);
    const age = (nowS - offS) / BAR_S;
    const beat = 0.78 + 0.22 * Math.sin(2.3 * seed + 12 * nowS);
    const height = Math.min(1, 0.3 + 7 * age) * (1 - age ** 1.8);
    return Math.min(most, Math.max(1, Math.round(1.15 * loud * beat * height * most)));
  }

  // Draws a bar `levels` high: its top, and the sides `camera`, whose way
  // back is `back`, sees.
  _stand({ x, z, way }, levels, camera, back) {
    const height = levels * BAR.level;
    const foot = flatCorners(x, z, way, { width: BAR.side, length: BAR.side });
    const raised = ([cornerX, , cornerZ]) => [cornerX, height, cornerZ];
    const uv = (part, u, level) => [(part + u) / BAR_PARTS.count, level / BAR_LEVELS.length];
    // From the bar's top towards the camera.
    const eye = camera.isOrthographicCamera
      ? back
      : new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld).sub(new THREE.Vector3(x, height, z));
    foot.forEach((a, i) => {
      const b = foot[(i + 1) % foot.length];
      // Which way this side faces, against the camera's.
      if ((b[0] - a[0]) * eye.z - (b[2] - a[2]) * eye.x <= 0) return;
      const part = i % 2 === 0 ? BAR_PARTS.face : BAR_PARTS.side;
      this._live.add(
        [a, b, raised(b), raised(a)],
        [uv(part, 0, 0), uv(part, 1, 0), uv(part, 1, levels), uv(part, 0, levels)],
      );
    });
    if (eye.y <= 0) return;
    const { top } = BAR_PARTS;
    this._live.add(
      foot.map(raised),
      [uv(top, 0, levels - 1), uv(top, 1, levels - 1), uv(top, 1, levels), uv(top, 0, levels)],
    );
  }
}

// Returns how loud the bar `seed` is, from 0 to just under 1, in waves along
// its row.
function loudness(seed) {
  const swell = 0.5 + 0.5 * Math.sin(0.34 * seed);
  return Math.min(0.999, Math.max(0, swell + 0.12 * scatter(seed, 3)));
}

// How long each flame burns, in seconds; how far apart they are placed
// along a wheel's path, in cm; and the most there are at once.
const BURN_S = 1.2;
const FLAME_STEP_CM = 3.2;
const MOST_FLAMES = 140;
// Half the width and length, in cm, of where no flame burns: the robot.
const FLAMES_UNDER = { across: 11.4, along: 12.6 };
// A flame's picture and a scorch mark's, in cm, and their pixels per cm.
const FLAME = { width: 6.8, length: 10.8 };
const SCORCH = { width: 4.4, length: 5.4 };
const SCORCH_MARKS = 3;
const FLAME_PX_PER_CM = 10;
const SCORCH_PX_PER_CM = 12;
// Each of the flames in the picture: its tongues' tips, as `[across, up]`
// from the middle of its base, and half their widths there, in cm.
const FLAME_TONGUES = [
  [[-1.6, 4.6, 1.05], [0.15, 8.6, 1.55], [1.65, 5.6, 1.0]],
  [[-1.7, 5.8, 1.05], [-0.15, 8.1, 1.5], [1.7, 4.4, 1.0]],
];
// A flame's colour layers as it cools, from its edge in, each `[scale, colour]`,
// the shares of `BURN_S` at which it moves to the next stage, and the stage
// kept for someone whose computer asks for less motion.
const FLAME_STAGES = [
  [[1, '#ff6e14'], [0.84, '#29b6f6'], [0.62, '#a8ecff'], [0.36, '#ffffff']],
  [[1, '#e52c10'], [0.78, '#ff8014'], [0.52, '#ffe44d'], [0.28, '#fffad1']],
  [[1, '#c42116'], [0.74, '#f25714'], [0.46, '#ffaa2b']],
  [[1, '#8c1b29'], [0.7, '#cf321e'], [0.42, '#ff7a29']],
];
const FLAME_STAGE_ENDS = [0.18, 0.5, 0.78];
const CALM_FLAME = 1;
// Where the flame picture has the flames, then a spark and a puff of smoke.
const FLAME_FRAMES = FLAME_STAGES.length * FLAME_TONGUES.length;
const FLAME_PARTS = { spark: FLAME_FRAMES, smoke: FLAME_FRAMES + 1, count: FLAME_FRAMES + 2 };

// Twin flaming wheel tracks, with sparks and tail smoke, that flare up once
// the robot is off them and die down to continuous scorch marks, which stay.
class Fire {
  constructor(shape, most) {
    this.laid = new Quads({
      map: picture(SCORCH.width * SCORCH_MARKS, SCORCH.length, paintScorch, SCORCH_PX_PER_CM),
      most,
      order: -3,
    });
    const flames = picture(FLAME.width * FLAME_PARTS.count, FLAME.length, paintFlames, FLAME_PX_PER_CM);
    this._lying = new Quads({ map: flames, most: MOST_FLAMES, order: -2 });
    // At most a standing flame and either a spark or smoke puff per mark.
    this._standing = new Quads({ map: flames, most: 2 * MOST_FLAMES, flat: false, order: -1 });
    this.meshes = [this.laid.mesh, this._lying.mesh, this._standing.mesh];
    this._still = window.matchMedia('(prefers-reduced-motion: reduce)');
    this._walkers = [-1, 1].flatMap((end) => [-1, 1].map((side) => new Walker(
      FLAME_STEP_CM,
      (pose) => wheelPlace(shape, side, end, pose),
      ({ x, z, heading, way, count }) => {
        // Not where another wheel follows this one along the same path.
        const wheel = wheelPlace(shape, side, end, { x: 0, z: 0, heading });
        const ahead = -wheel.x * Math.sin(way) - wheel.z * Math.cos(way);
        if (ahead < 1) this._light(x, z, way, 2 * count + (side + 1) / 2);
      },
    )));
    this.clear();
  }

  move(from, to, nowS) {
    this._nowS = nowS;
    for (const walker of this._walkers) walker.move(from, to);
    for (const flame of this._alight) {
      if (isUnder(flame, to, FLAMES_UNDER)) flame.offS = null;
      else flame.offS ??= nowS;
    }
  }

  animate(nowS, camera) {
    // The last flame going out is a change too; those under the robot aren't
    // drawn.
    const burning = this._alight.some(({ offS }) => offS !== null);
    this._alight = this._alight.filter(({ offS }) => offS === null || nowS - offS < BURN_S);
    this._lying.cut(0);
    this._standing.cut(0);
    if (!burning) return false;
    const active = this._alight.filter(({ offS }) => offS !== null);
    if (active.length === 0) return true;
    camera.updateMatrixWorld();
    const right = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 0);
    const up = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 1);
    const back = new THREE.Vector3().setFromMatrixColumn(camera.matrixWorld, 2);
    for (const flame of farthestFirst(active, back)) {
      this._drawFlame(flame, nowS, right, up);
    }
    return true;
  }

  clear() {
    this._nowS = -Infinity;
    // `{ x, z, way, seed, offS }`, oldest first: where it sits, the wheel's
    // way there, and the page's time the robot went off it, or `null`.
    this._alight = [];
    for (const quads of [this.laid, this._lying, this._standing]) quads.cut(0);
    for (const walker of this._walkers) walker.clear();
  }

  dispose() {
    for (const quads of [this.laid, this._lying, this._standing]) quads.dispose();
  }

  // Scorches the mat at `x`, `z`, and queues a flame there. `seed` makes
  // it unlike the others, the same each time it's drawn.
  _light(x, z, way, seed) {
    this.laid.makeRoom(1);
    this.laid.add(
      flatCorners(
        x + 0.25 * scatter(seed, 1), z + 0.25 * scatter(seed, 2), way + 0.14 * scatter(seed, 3), SCORCH,
      ),
      frameUvs(seed % SCORCH_MARKS, SCORCH_MARKS, seed % 4 >= 2),
    );
    if (this._nowS === -Infinity) return;
    if (this._alight.length === MOST_FLAMES) this._alight.shift();
    this._alight.push({ x, z, way, seed, offS: null });
  }

  // Draws a flame as it is at the page's time `nowS`, facing a camera whose
  // right and up are `right` and `up`.
  _drawFlame({ x, z, way, seed, offS }, nowS, right, up) {
    const still = this._still.matches;
    const age = (nowS - offS) / BURN_S;
    const flare = Math.min(1, 0.35 + age / 0.1);
    const decay = (1 - age) ** 0.72;
    const pulse = 1 + 0.16 * Math.sin(seed * 4.7 + nowS * 16);
    const size = (still ? 0.75 : flare * decay * pulse) * (0.85 + 0.3 * (scatter(seed, 4) + 0.5));
    const stage = still ? CALM_FLAME : FLAME_STAGE_ENDS.filter((end) => age >= end).length;
    const variant = still
      ? seed % FLAME_TONGUES.length
      : (seed + Math.floor(nowS * 6)) % FLAME_TONGUES.length;
    const col = stage * FLAME_TONGUES.length + variant;
    const [u, uEnd] = [col / FLAME_PARTS.count, (col + 1) / FLAME_PARTS.count];

    // Lying, its tips point back the way the robot came.
    const swayAngle = still ? 0 : 0.18 * Math.sin(seed * 3.1 + nowS * 11);
    const lyingWay = way + 0.35 * scatter(seed, 5) + swayAngle;
    const behind = 2.8 * size;
    this._lying.add(
      flatCorners(
        x + Math.sin(lyingWay) * behind,
        z + Math.cos(lyingWay) * behind,
        lyingWay,
        { width: FLAME.width * size, length: FLAME.length * size },
      ),
      [[u, 0], [uEnd, 0], [uEnd, 1], [u, 1]],
    );

    // Two flames in three stand too, leaning back.
    if (seed % 3 !== 2 && (still || age < 0.85)) {
      const [baseX, baseZ] = [x + 0.6 * scatter(seed, 6), z + 0.6 * scatter(seed, 7)];
      const lean = 3.2 * size;
      const sway = still ? 0 : 0.85 * Math.sin(seed * 2.9 + nowS * 13);
      const half = 0.48 * FLAME.width * size;
      const height = 1.05 * FLAME.length * size;
      const [tipX, tipZ] = [
        baseX + Math.sin(way) * lean + right.x * sway,
        baseZ + Math.cos(way) * lean + right.z * sway,
      ];
      this._standing.add(
        [
          [baseX - right.x * half, 0, baseZ - right.z * half],
          [baseX + right.x * half, 0, baseZ + right.z * half],
          [tipX + right.x * half, height, tipZ + right.z * half],
          [tipX - right.x * half, height, tipZ - right.z * half],
        ],
        // The picture's front is a flame's base.
        [[u, 1], [uEnd, 1], [uEnd, 0], [u, 0]],
      );
    }

    const addBillboard = (bx, by, bz, radius, part) => {
      this._standing.add(
        [
          [bx - right.x * radius - up.x * radius, by - right.y * radius - up.y * radius, bz - right.z * radius - up.z * radius],
          [bx + right.x * radius - up.x * radius, by + right.y * radius - up.y * radius, bz + right.z * radius - up.z * radius],
          [bx + right.x * radius + up.x * radius, by + right.y * radius + up.y * radius, bz + right.z * radius + up.z * radius],
          [bx - right.x * radius + up.x * radius, by - right.y * radius + up.y * radius, bz - right.z * radius + up.z * radius],
        ],
        frameUvs(part, FLAME_PARTS.count),
      );
    };

    if (seed % 2 === 0) {
      const progress = still ? 0.35 : age / 0.85;
      if (progress < 1) {
        const out = (seed % 4 === 0 ? -1 : 1) * (2.5 + 5.5 * (scatter(seed, 14) + 0.5)) * progress;
        const back = 4.5 * progress;
        const radius = 1.35 * (1 - progress ** 1.7);
        if (radius > 0.16) {
          addBillboard(
            x + Math.cos(way) * out + Math.sin(way) * back,
            1.4 + (11.5 + 4.5 * (scatter(seed, 15) + 0.5)) * progress,
            z - Math.sin(way) * out + Math.cos(way) * back,
            radius,
            FLAME_PARTS.spark,
          );
        }
      }
    } else if (!still && seed % 4 === 1 && age > 0.6) {
      const progress = (age - 0.6) / 0.4;
      const radius = 2.3 * Math.sin(Math.PI * Math.min(1, progress * 0.9 + 0.1));
      if (radius > 0.2) {
        addBillboard(
          x + Math.sin(way) * (2.5 * progress) + 1.5 * scatter(seed, 20) * progress,
          2.8 + 8.5 * progress,
          z + Math.cos(way) * (2.5 * progress) + 1.5 * scatter(seed, 21) * progress,
          radius,
          FLAME_PARTS.smoke,
        );
      }
    }
  }
}

// How long each ghost lasts, in seconds; how far the robot goes, in cm, or
// turns, in radians, from one to the next; and the most there are at once.
const GHOST_S = 1.1;
const GHOST_STEP = { cm: 9, rad: 0.5 };
const MOST_GHOSTS = 60;
// A ghost's colours as it ages.
const GHOST_COLOURS = ['#12c9e8', '#2f9bf5', '#6f6cf5', '#b352ef', '#ee4bb5', '#f58acb'];
// The one it keeps for someone whose computer asks for less motion.
const CALM_GHOST = 1;
// Pixels per cm in a ghost's picture, whose cells are 1 cm.
const GHOST_PX_PER_CM = 3;
// The pixels each wheel leaves: a mark's size, in cm, its colours, and what
// each of the marks in the picture has, as `[x, y, side, colour]`, from its
// middle.
const DUST = { width: 4, length: 6 };
const DUST_PX_PER_CM = 8;
const DUST_COLOURS = ['#a99cf0', '#74cfe4', '#ee9ccf'];
const DUST_MARKS = [
  [[-0.9, -2.2, 1.3, 0], [0.5, -0.9, 1.1, 1], [-0.4, 0.8, 1.3, 2], [1.1, 1.9, 0.8, 0]],
  [[0.6, -2.1, 1.2, 1], [-0.6, -0.5, 1.4, 0], [0.7, 0.9, 1, 2], [-1.2, 2.1, 0.7, 1]],
  [[-0.3, -1.9, 1.1, 2], [1.3, -1.2, 0.7, 0], [0.1, 0.3, 1.4, 1], [-0.7, 1.9, 1.1, 0]],
];

// Flat copies of the robot, seen from above in large pixels, that change
// colour and crumble, and pixels where each wheel went, which stay.
class Afterimage {
  constructor(shape, most) {
    const map = picture(DUST.width * DUST_MARKS.length, DUST.length, paintDust, DUST_PX_PER_CM);
    this.laid = new Quads({ map, most, order: -3 });
    const cells = ghostCells(shape);
    this._size = { width: cells[0].length, length: cells.length };
    this._live = new Quads({
      map: picture(
        this._size.width * GHOST_COLOURS.length,
        this._size.length,
        (context) => paintGhosts(context, cells),
        GHOST_PX_PER_CM,
      ),
      most: MOST_GHOSTS,
      order: -2,
    });
    this.meshes = [this.laid.mesh, this._live.mesh];
    // Those showing, oldest first: `{ x, z, heading, leftS }`, by the
    // page's time.
    this._ghosts = [];
    this._still = window.matchMedia('(prefers-reduced-motion: reduce)');
    this._nowS = -Infinity;
    this._walkers = [-1, 1].flatMap((end) => [-1, 1].map((side) => new Walker(
      DUST.length,
      (pose) => wheelPlace(shape, side, end, pose),
      ({ x, z, way, count }) => {
        // Unlike the other wheels' beside it.
        const which = (count + side + end + 2) % DUST_MARKS.length;
        this.laid.makeRoom(1);
        this.laid.add(
          flatCorners(x, z, way, DUST),
          frameUvs(which, DUST_MARKS.length, count % 2 === 0),
        );
      },
    )));
    this._paces = new Paces(GHOST_STEP.cm, GHOST_STEP.rad, (pose) => this._leave(pose));
  }

  move(from, to, nowS) {
    this._nowS = nowS;
    for (const walker of this._walkers) walker.move(from, to);
    this._paces.move(from, to);
  }

  animate(nowS) {
    // The last ghost going is a change too.
    const showing = this._ghosts.length > 0;
    this._ghosts = this._ghosts.filter(({ leftS }) => nowS - leftS < GHOST_S);
    this._live.cut(0);
    for (const { x, z, heading, leftS } of this._ghosts) {
      const age = this._still.matches
        ? CALM_GHOST
        : Math.floor(((nowS - leftS) / GHOST_S) * GHOST_COLOURS.length);
      this._live.add(flatCorners(x, z, heading, this._size), frameUvs(age, GHOST_COLOURS.length));
    }
    return showing;
  }

  clear() {
    this._ghosts = [];
    for (const quads of [this.laid, this._live]) quads.cut(0);
    for (const walker of this._walkers) walker.clear();
    this._paces.clear();
  }

  dispose() {
    for (const quads of [this.laid, this._live]) quads.dispose();
  }

  _leave({ x, z, heading }) {
    if (this._nowS === -Infinity) return;
    if (this._ghosts.length === MOST_GHOSTS) this._ghosts.shift();
    this._ghosts.push({ x, z, heading, leftS: this._nowS });
  }
}

// A tile, in cm: a hexagon with a corner at its front. They lie in rows,
// each row half a tile along from the last.
const TILE = { width: 6.6, length: 6.6 / Math.cos(Math.PI / 6) };
const TILE_ROW_CM = 0.75 * TILE.length;
const TILE_PX_PER_CM = 11;
// How long a tile burns once the robot is off it, in seconds; how long it
// starts out larger, and by how much; and the most that burn at once.
const FLARE_OUT_S = 1.5;
const FLARE_POP = { s: 0.2, share: 0.16 };
const MOST_FLARES = 160;
// Half the width and length, in cm, of what tiles' middles are under: the
// robot, and the middle of its way, where their outlines stay.
const TILES_UNDER = { across: 9.6, along: 13 };
const TILES_KEPT = { across: 4, along: 4 };
// How far the robot goes, in cm, or turns, in radians, between looks at
// which tiles it's on.
const TILE_STEP = { cm: 1.5, rad: 0.12 };
// A burning tile as it ages: its colour, its edge's, and how far out its
// hole and its inner ring are, in cm, or `null` for none.
const FLARES = [
  { colour: '#ffe14a', edge: '#fff6c2', hole: null, ring: 1.21 },
  { colour: '#ffc53a', edge: '#fff0b8', hole: 0.6, ring: 1.71 },
  { colour: '#ff8a5c', edge: '#ffd9c4', hole: 1.15, ring: 2.11 },
  { colour: '#ff4f93', edge: '#ffc9de', hole: 1.75, ring: 2.51 },
  { colour: '#b04fe8', edge: null, hole: 2.35, ring: null },
  { colour: '#7d5cf0', edge: null, hole: 2.9, ring: null },
];
const TILE_COLOURS = ['#efc352', '#ee93b8', '#ab95ec'];

// The mat as hexagon tiles, always in the same places, that burn once the
// robot is off them. The outlines of those along the middle of its way
// stay.
class HexFloor {
  constructor(shape, most) {
    const tiles = (count, paint) => picture(TILE.width * count, TILE.length, paint, TILE_PX_PER_CM);
    this.laid = new Quads({ map: tiles(TILE_COLOURS.length, paintTiles), most, order: -3 });
    // Apart from `laid`: burning again where the robot crosses its old
    // way, tiles there would have all those laid since sent to the GPU
    // again (`changed`).
    this._live = new Quads({ map: tiles(FLARES.length, paintFlares), most: MOST_FLARES, order: -2 });
    this.meshes = [this.laid.mesh, this._live.mesh];
    this._still = window.matchMedia('(prefers-reduced-motion: reduce)');
    this._paces = new Paces(TILE_STEP.cm, TILE_STEP.rad, (pose) => this._step(pose));
    this.clear();
  }

  move(from, to, nowS) {
    this._nowS = nowS;
    this._paces.move(from, to);
  }

  animate(nowS) {
    // The last one going out is a change too.
    const burning = this._flares.size > 0;
    this._live.cut(0);
    for (const [key, { x, z, offS }] of this._flares) {
      const ageS = nowS - offS;
      if (ageS >= FLARE_OUT_S) {
        this._flares.delete(key);
        continue;
      }
      const pop = this._still.matches ? 0 : FLARE_POP.share * Math.max(0, 1 - ageS / FLARE_POP.s);
      const size = { width: TILE.width * (1 + pop), length: TILE.length * (1 + pop) };
      this._live.add(
        flatCorners(x, z, 0, size),
        frameUvs(Math.floor((ageS / FLARE_OUT_S) * FLARES.length), FLARES.length),
      );
    }
    return burning;
  }

  clear() {
    this._nowS = -Infinity;
    // The keys of the tiles laid, oldest first; the tiles under the robot;
    // and those burning, `{ x, z, offS }`, with the page's time the robot
    // went off each, oldest first: all by `tilesUnder`'s keys.
    this._kept = new Set();
    this._under = new Map();
    this._flares = new Map();
    for (const quads of [this.laid, this._live]) quads.cut(0);
    this._paces.clear();
  }

  dispose() {
    for (const quads of [this.laid, this._live]) quads.dispose();
  }

  _step(pose) {
    for (const [key, tile] of tilesUnder(pose, TILES_KEPT)) this._keep(key, tile);
    if (this._nowS === -Infinity) return;
    const under = tilesUnder(pose, TILES_UNDER);
    for (const [key, { x, z }] of this._under) {
      if (under.has(key)) continue;
      if (this._flares.size === MOST_FLARES) this._flares.delete(this._flares.keys().next().value);
      this._flares.set(key, { x, z, offS: this._nowS });
    }
    for (const key of under.keys()) this._flares.delete(key);
    this._under = under;
  }

  // Lays the tile's outline, unless it's there.
  _keep(key, { x, z, seed }) {
    if (this._kept.has(key)) return;
    const dropped = this.laid.makeRoom(1);
    for (const old of [...this._kept].slice(0, dropped)) this._kept.delete(old);
    this._kept.add(key);
    const which = Math.floor((scatter(seed, 1) + 0.5) * TILE_COLOURS.length);
    this.laid.add(flatCorners(x, z, 0, TILE), frameUvs(which, TILE_COLOURS.length));
  }
}

// How far the robot goes, in cm, or turns, in radians, from one splash to
// the next, and from one stain to the next; how long a splash lasts, in
// seconds; and the most blobs there are at once, drops included.
const SPLASH_STEP = { cm: 4.4, rad: 0.6 };
const STAIN_STEP = { cm: 8, rad: 2 };
const SPLASH_S = 1.8;
const MOST_BLOBS = 120;
// The size of a blob's picture, in cm, and how far out the blob in it
// reaches.
const BLOB = { width: 8, length: 8 };
const BLOB_RADIUS = 3.3;
const BLOB_PX_PER_CM = 11;
// The coolant's colours: most of it, then the rest.
const COOLANT = [
  { rim: '#0b86ad', fill: '#22cdea', ring: '#7fc9d8', stain: '#bfe8ee77' },
  { rim: '#c4307f', fill: '#ff6fb5', ring: '#e9a4c6', stain: '#f7cfe166' },
];
// The shapes of blob and stain, by their `COOLANT` colour.
const BLOB_SHAPES = [0, 0, 1];
// Where the picture of blobs has each shape's rim, its inside, and the two
// as one, and a glint.
const BLOB_PARTS = { rim: 0, fill: 3, drop: 6, glint: 9, count: 10 };

// Liquid that splashes out under the robot, runs together, shrinks, and
// dries to ringed stains, which stay.
class Coolant {
  constructor(most) {
    const blobs = (count, paint) => picture(BLOB.width * count, BLOB.length, paint, BLOB_PX_PER_CM);
    this.laid = new Quads({ map: blobs(BLOB_SHAPES.length, paintStains), most, order: -3 });
    // A blob is at most a rim, an inside and a glint.
    this._live = new Quads({ map: blobs(BLOB_PARTS.count, paintBlobs), most: 3 * MOST_BLOBS, order: -2 });
    this.meshes = [this.laid.mesh, this._live.mesh];
    this._still = window.matchMedia('(prefers-reduced-motion: reduce)');
    this._stains = new Paces(STAIN_STEP.cm, STAIN_STEP.rad, (pose) => this._stain(pose));
    this._splashes = new Paces(SPLASH_STEP.cm, SPLASH_STEP.rad, (pose) => this._splash(pose));
    this.clear();
  }

  move(from, to, nowS) {
    this._nowS = nowS;
    this._stains.move(from, to);
    this._splashes.move(from, to);
  }

  animate(nowS) {
    // The last blob drying is a change too.
    const wet = this._blobs.length > 0;
    this._blobs = this._blobs.filter(({ splashedS, lastsS }) => nowS - splashedS < lastsS);
    this._live.cut(0);
    const shown = this._blobs.map((blob) => this._blobAt(blob, (nowS - blob.splashedS) / blob.lastsS));
    const drops = shown.filter(({ isDrop }) => isDrop);
    const pools = shown.filter(({ isDrop }) => !isDrop);
    const add = ({ x, z, turn, radius }, part) => {
      const side = (radius / BLOB_RADIUS) * BLOB.width;
      this._live.add(flatCorners(x, z, turn, { width: side, length: side }), frameUvs(part, BLOB_PARTS.count));
    };
    for (const drop of drops) add(drop, BLOB_PARTS.drop + drop.shape);
    // All the rims before the insides, so that pools that touch run
    // together, and the main colour's before the other's, which floats.
    for (const pool of pools) add({ ...pool, radius: pool.radius + 0.38 }, BLOB_PARTS.rim + pool.shape);
    for (const colour of COOLANT.keys()) {
      for (const pool of pools) {
        if (BLOB_SHAPES[pool.shape] === colour) add(pool, BLOB_PARTS.fill + pool.shape);
      }
    }
    for (const pool of pools) {
      if (pool.shape === 0 && pool.radius > 1.6) {
        add({ ...pool, turn: 0, radius: 0.9 * pool.radius }, BLOB_PARTS.glint);
      }
    }
    return wet;
  }

  clear() {
    this._nowS = -Infinity;
    // Those showing, oldest first: `{ x, z, right, back, radius, turn,
    // shape, isDrop, splashedS, lastsS }`: where it came from, how far it
    // flies from there, and the page's time it did.
    this._blobs = [];
    // How many stains and splashes there have been.
    this._stained = 0;
    this._splashed = 0;
    for (const quads of [this.laid, this._live]) quads.cut(0);
    this._stains.clear();
    this._splashes.clear();
  }

  dispose() {
    for (const quads of [this.laid, this._live]) quads.dispose();
  }

  // Returns `blob` where it is, and as large, `age` of the way through.
  _blobAt(blob, age) {
    const still = this._still.matches;
    const out = still ? 1 : 1 - (1 - Math.min(1, age / 0.22)) ** 3;
    const dried = Math.max(0, (age - 0.5) / 0.5) ** 1.8;
    const size = still ? 1 : Math.min(1, 0.25 + age / 0.14) * (1 - dried);
    return { ...blob, x: blob.x + blob.right * out, z: blob.z + blob.back * out, radius: blob.radius * size };
  }

  _stain({ x, z }) {
    const count = this._stained;
    this._stained += 1;
    const side = BLOB.width * (0.95 + 0.5 * scatter(count, 11));
    this.laid.makeRoom(1);
    this.laid.add(
      flatCorners(
        x + 2.4 * scatter(count, 12), z + 2.4 * scatter(count, 13), 2 * Math.PI * scatter(count, 14),
        { width: side, length: side },
      ),
      frameUvs(count % BLOB_SHAPES.length, BLOB_SHAPES.length),
    );
  }

  // Lets out a pool, and drops that fly off it.
  _splash({ x, z }) {
    const count = this._splashed;
    this._splashed += 1;
    if (this._nowS === -Infinity) return;
    const shape = count % BLOB_SHAPES.length;
    // `which` makes each of a splash's blobs unlike its others.
    const add = (which, isDrop, far, radius, lastsS) => {
      if (this._blobs.length === MOST_BLOBS) this._blobs.shift();
      const angle = 2 * Math.PI * scatter(count, which);
      this._blobs.push({
        x, z, right: far * Math.cos(angle), back: far * Math.sin(angle), radius, shape, isDrop,
        turn: 2 * Math.PI * scatter(count, which + 40), splashedS: this._nowS, lastsS,
      });
    };
    const large = BLOB_SHAPES[shape] === 0 ? 4.5 : 3.1;
    add(20, false, 2, large + 1.4 * scatter(count, 21), SPLASH_S);
    add(22, true, 6.8 + 4 * scatter(count, 23), 1.3 + 0.7 * scatter(count, 24), 0.8 * SPLASH_S);
    if (count % 2 === 1) {
      add(25, true, 8 + 4 * scatter(count, 26), 0.8 + 0.4 * scatter(count, 27), 0.6 * SPLASH_S);
    }
  }
}

// Returns the tiles whose middles are within `half.across` and
// `half.along` of a robot at `pose`, by a key each tile keeps:
// `{ x, z, seed }`, its middle, and a number for `scatter`.
function tilesUnder(pose, half) {
  const reach = Math.hypot(half.across, half.along);
  const tiles = new Map();
  for (let row = Math.ceil((pose.z - reach) / TILE_ROW_CM); row * TILE_ROW_CM <= pose.z + reach; row++) {
    const shift = row % 2 === 0 ? 0 : 0.5;
    const first = Math.ceil((pose.x - reach) / TILE.width - shift);
    for (let column = first; (column + shift) * TILE.width <= pose.x + reach; column++) {
      const [x, z] = [(column + shift) * TILE.width, row * TILE_ROW_CM];
      if (!isUnder({ x, z }, pose, half)) continue;
      tiles.set(`${column},${row}`, { x, z, seed: 3 * column + 7 * row });
    }
  }
  return tiles;
}

// Returns whether the point `x`, `z` is within `half.across` and
// `half.along` of a robot at `pose`.
function isUnder({ x, z }, pose, half) {
  const [sin, cos] = [Math.sin(pose.heading), Math.cos(pose.heading)];
  const [right, back] = [x - pose.x, z - pose.z];
  return Math.abs(right * cos - back * sin) <= half.across
    && Math.abs(right * sin + back * cos) <= half.along;
}

// Returns `marks`, each with its `x` and `z`, in the order to draw those
// that stand, as each is drawn over the ones before it: from the farthest
// from a camera whose way back is `back`.
function farthestFirst(marks, back) {
  const nearness = ({ x, z }) => x * back.x + z * back.z;
  return [...marks].sort((a, b) => nearness(a) - nearness(b));
}

// The picture's corners for `flatCorners`', whole and with its left and
// right swapped.
const WHOLE = [[0, 0], [1, 0], [1, 1], [0, 1]];
const MIRRORED = [[1, 0], [0, 0], [0, 1], [1, 1]];

// Returns the same for the picture's `which`th part, of `count` side by
// side, with its left and right swapped if `mirrored`.
function frameUvs(which, count, mirrored = false) {
  return (mirrored ? MIRRORED : WHOLE).map(([u, v]) => [(which + u) / count, v]);
}

// Returns the corners of a mark lying on the mat, `size.width` by
// `size.length`, its middle at `x`, `z` and its front towards `heading`:
// back left, back right, front right and front left.
function flatCorners(x, z, heading, size) {
  const [sin, cos] = [Math.sin(heading), Math.cos(heading)];
  return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([right, ahead]) => {
    const [across, along] = [(right * size.width) / 2, (ahead * size.length) / 2];
    return [x + cos * across - sin * along, MARK_HEIGHT_CM, z - sin * across - cos * along];
  });
}

// Returns where the wheel at `side` and `end`, as robot.js's
// `_buildWheel` has them, of a robot of `shape` at `pose` touches the mat.
function wheelPlace(shape, side, end, { x, z, heading }) {
  const [right, back] = [(side * shape.track_cm) / 2, (end * shape.wheelbase_cm) / 2];
  const [sin, cos] = [Math.sin(heading), Math.cos(heading)];
  return { x: x + cos * right + sin * back, z: z - sin * right + cos * back };
}

function samePose(a, b) {
  return a.x === b?.x && a.z === b.z && a.heading === b.heading;
}

function lengthBetween(from, to) {
  return Math.hypot(to.x - from.x, to.z - from.z);
}

function wayBetween(from, to) {
  return Math.atan2(from.x - to.x, from.z - to.z);
}

// Returns how far `to` is turned left from `from`, both in radians, from
// -π to π.
function turnBetween(from, to) {
  return Math.atan2(Math.sin(to - from), Math.cos(to - from));
}

// Returns a number from -0.5 to 0.5 that looks random, the same each time
// for the same `seed` and `which`.
function scatter(seed, which) {
  const value = Math.sin(seed * 127.1 + which * 311.7) * 43758.5453;
  return value - Math.floor(value) - 0.5;
}

// Returns a picture `width` by `length` cm, painted by `paint` as
// `Ribbon`'s is: inside `buildMarks` while keeping pictures, the one kept.
function picture(width, length, paint, pxPerCm = MARK_PX_PER_CM) {
  if (usingPictures) {
    const existing = usingPictures.textures[usingPictures.count];
    if (existing) {
      usingPictures.count += 1;
      return existing;
    }
  }
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(width * pxPerCm);
  canvas.height = Math.round(length * pxPerCm);
  const context = canvas.getContext('2d');
  context.scale(canvas.width / width, canvas.height / length);
  paint(context);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  // Sharp at a low angle; three.js lowers it to the most the GPU has.
  texture.anisotropy = 16;
  if (usingPictures) {
    usingPictures.textures[usingPictures.count] = texture;
    usingPictures.count += 1;
  }
  return texture;
}

// Traces a paw about the middle, its toes at the front, `grow` cm larger all
// round.
function tracePaw(context, grow = 0) {
  context.beginPath();
  for (const [x, y, across, along, turn] of [
    [-2.15, -0.6, 0.68, 0.97, -0.45],
    [-0.79, -2.04, 0.75, 1.1, -0.12],
    [0.79, -2.04, 0.75, 1.1, 0.12],
    [2.15, -0.6, 0.68, 0.97, 0.45],
  ]) {
    const reach = across + grow;
    context.moveTo(x + reach * Math.cos(turn), y + reach * Math.sin(turn));
    context.ellipse(x, y, reach, along + grow, turn, 0, 2 * Math.PI);
  }
  const g = grow;
  context.moveTo(0, -0.39 - g);
  context.bezierCurveTo(1.21 + g, -0.39 - g, 2.15 + g, 1.1, 1.93 + g, 1.93);
  context.bezierCurveTo(1.76 + g, 3.03 + g, 0.66, 2.64 + g, 0, 2.53 + g);
  context.bezierCurveTo(-0.66, 2.64 + g, -1.76 - g, 3.03 + g, -1.93 - g, 1.93);
  context.bezierCurveTo(-2.15 - g, 1.1, -1.21 - g, -0.39 - g, 0, -0.39 - g);
  context.closePath();
}

function paintPrint(context) {
  context.translate(PRINT_CM / 2, PRINT_CM / 2);
  tracePaw(context);
  context.fillStyle = PRINT_COLOURS.fill;
  context.fill();
  context.strokeStyle = PRINT_COLOURS.rim;
  context.lineWidth = 0.32;
  context.stroke();
}

// `POP_PARTS`' pictures side by side.
function paintPops(context) {
  const inPart = (which, paint) => {
    context.save();
    context.translate((which + 0.5) * POP_CM, POP_CM / 2);
    paint();
    context.restore();
  };
  POP_COLOURS.forEach(({ rim, fill }, i) => inPart(POP_PARTS.print + i, () => {
    tracePaw(context, 0.45);
    context.fillStyle = rim;
    context.fill();
    tracePaw(context);
    context.fillStyle = fill;
    context.fill();
    if (i > 0) return;
    // A glint.
    context.strokeStyle = '#ffffff';
    context.lineCap = 'round';
    context.lineWidth = 0.4;
    context.beginPath();
    context.arc(0, 1.4, 1.25, 1.12 * Math.PI, 1.45 * Math.PI);
    context.stroke();
  }));
  POP_RINGS.forEach(({ colour, width }, i) => inPart(POP_PARTS.ring + i, () => {
    context.strokeStyle = colour;
    context.lineWidth = width;
    context.beginPath();
    context.arc(0, 0, 3.5, 0, 2 * Math.PI);
    context.stroke();
  }));
  inPart(POP_PARTS.star, () => {
    for (const [radius, colour] of [[3.7, '#ffb224'], [2.3, '#fff0b0']]) {
      context.beginPath();
      for (let i = 0; i < 8; i++) {
        const [angle, reach] = [(i / 4) * Math.PI, i % 2 === 0 ? radius : 0.36 * radius];
        context.lineTo(reach * Math.sin(angle), -reach * Math.cos(angle));
      }
      context.fillStyle = colour;
      context.fill();
    }
  });
}

// `BAR_PARTS`' columns, a bar's foot at the back.
function paintBars(context) {
  const { side: size } = BAR;
  BAR_LEVELS.forEach(({ face, side, top }, level) => {
    const y = (BAR_LEVELS.length - 1 - level) * size;
    const fill = (part, colour, length) => {
      context.fillStyle = colour;
      context.fillRect(part * size, y, size, length);
    };
    fill(BAR_PARTS.face, face, size);
    fill(BAR_PARTS.side, side, size);
    fill(BAR_PARTS.top, top, size);
    // The line between one level and the next, and round a top.
    fill(BAR_PARTS.face, '#ffffff88', 0.5);
    fill(BAR_PARTS.side, '#ffffff4d', 0.5);
    context.strokeStyle = face;
    context.lineWidth = 0.45;
    context.strokeRect(BAR_PARTS.top * size + 0.22, y + 0.22, size - 0.45, size - 0.45);
  });
}

// `BAR_TILES`' tiles side by side.
function paintBarTiles(context) {
  BAR_TILES.forEach((colour, which) => {
    context.fillStyle = colour;
    context.beginPath();
    context.roundRect(which * BAR.side + 0.6, 0.6, BAR.side - 1.2, BAR.side - 1.2, 0.5);
    context.fill();
  });
}

// `SCORCH_MARKS` varied ragged scorch segments side by side: an opaque core
// so overlapping marks fuse without seam bands, a faint outer wash and small
// cooled-ember flecks along the sides.
function paintScorch(context) {
  for (let which = 0; which < SCORCH_MARKS; which++) {
    const cx = (which + 0.5) * SCORCH.width;
    const cy = SCORCH.length / 2;
    const traceRagged = (rx, ry, shift) => {
      context.beginPath();
      const points = 40;
      for (let i = 0; i < points; i++) {
        const angle = (i / points) * 2 * Math.PI;
        const reach = 1 + 0.12 * Math.sin(5 * angle + shift) + 0.08 * Math.sin(9 * angle + 1.7 * shift);
        context.lineTo(cx + rx * reach * Math.cos(angle), cy + ry * reach * Math.sin(angle));
      }
      context.closePath();
    };
    traceRagged(1.55, 2.35, 2 * which + 1);
    context.fillStyle = '#dec0a448';
    context.fill();
    traceRagged(1.02, 2.15, 2 * which + 1);
    context.fillStyle = '#b6957c';
    context.fill();
    if (which !== 1) {
      context.fillStyle = which === 0 ? '#df8a54' : '#e3ab6b';
      context.beginPath();
      context.arc(cx + (which === 0 ? 1.65 : -1.6), cy + (which === 0 ? -0.6 : 0.7), 0.28, 0, 2 * Math.PI);
      context.fill();
    }
    if (which === 2) {
      context.fillStyle = '#d48256';
      context.beginPath();
      context.arc(cx + 1.72, cy - 0.9, 0.22, 0, 2 * Math.PI);
      context.fill();
    }
  }
}

// `FLAME_PARTS`' frames side by side: each of `FLAME_STAGES` painted in each
// of `FLAME_TONGUES`' shapes with its base at the front, then a spark and a
// puff of smoke.
function paintFlames(context) {
  const base = 1.1;
  FLAME_STAGES.forEach((layers, stage) => {
    FLAME_TONGUES.forEach((tongues, which) => {
      const middle = (stage * FLAME_TONGUES.length + which + 0.5) * FLAME.width;
      for (const [scale, colour] of layers) {
        context.fillStyle = colour;
        tongues.forEach(([across, up, half], i) => {
          const x = middle + 0.72 * across * scale;
          const tipX = middle + 1.04 * across * (0.48 + 0.52 * scale) + 0.25 * (i - 1);
          const [height, reach] = [up * scale, half * scale];
          context.beginPath();
          context.moveTo(x - reach, base);
          context.bezierCurveTo(
            x - 1.45 * reach, base + 0.35 * height,
            tipX - 0.3 * reach, base + 0.6 * height,
            tipX, base + height,
          );
          context.bezierCurveTo(
            tipX + 0.85 * reach, base + 0.6 * height,
            x + 1.45 * reach, base + 0.35 * height,
            x + reach, base,
          );
          context.fill();
        });
        context.beginPath();
        context.ellipse(middle, base + 0.1, 2.0 * scale, 1.0 * scale, 0, 0, 2 * Math.PI);
        context.fill();
      }
    });
  });

  const sparkX = (FLAME_PARTS.spark + 0.5) * FLAME.width;
  const sparkY = FLAME.length / 2;
  for (const [radius, colour] of [[2.5, '#ff981c'], [1.5, '#fff6ad']]) {
    context.fillStyle = colour;
    context.beginPath();
    for (let i = 0; i < 8; i++) {
      const angle = (i / 4) * Math.PI;
      const reach = i % 2 === 0 ? radius : 0.38 * radius;
      context.lineTo(sparkX + reach * Math.cos(angle), sparkY + reach * Math.sin(angle));
    }
    context.closePath();
    context.fill();
  }

  const smokeX = (FLAME_PARTS.smoke + 0.5) * FLAME.width;
  const smokeY = FLAME.length / 2;
  for (const [radius, colour] of [[2.5, '#998b84bb'], [2.0, '#cbbdb5bb']]) {
    context.fillStyle = colour;
    context.beginPath();
    const points = 32;
    for (let i = 0; i < points; i++) {
      const angle = (i / points) * 2 * Math.PI;
      const reach = radius * (1 + 0.14 * Math.sin(3 * angle + 1) + 0.08 * Math.sin(5 * angle));
      context.lineTo(smokeX + reach * Math.cos(angle), smokeY + reach * Math.sin(angle));
    }
    context.closePath();
    context.fill();
  }
}

// `DUST_MARKS`' marks side by side.
function paintDust(context) {
  DUST_MARKS.forEach((pixels, which) => {
    const middle = (which + 0.5) * DUST.width;
    for (const [x, y, side, colour] of pixels) {
      context.fillStyle = DUST_COLOURS[colour];
      context.fillRect(middle + x - side / 2, DUST.length / 2 + y - side / 2, side, side);
    }
  });
}

// Returns a robot of `shape` from above, in cells of 1 cm with a row of
// empty ones all round, as rows from its front, each cell `'wheel'`,
// `'body'`, `'block'`, or `null` for none.
function ghostCells(shape) {
  const wheel = {
    across: shape.track_cm / 2, along: shape.wheelbase_cm / 2,
    width: shape.wheel_width_cm / 2, length: shape.wheel_diameter_cm / 2,
  };
  const partAt = (x, y) => {
    const [across, along] = [Math.abs(x), Math.abs(y)];
    if (Math.abs(across - wheel.across) <= wheel.width && Math.abs(along - wheel.along) < wheel.length) {
      return 'wheel';
    }
    if (across < 4 && along < 8) return 'block';
    // The plate, and the axles.
    if ((across < 6 && along < 12) || (across < wheel.across && Math.abs(along - wheel.along) <= 1)) {
      return 'body';
    }
    return null;
  };
  const halfWidth = Math.ceil(wheel.across + wheel.width) + 1;
  const halfLength = Math.ceil(wheel.along + wheel.length);
  return Array.from({ length: 2 * halfLength }, (_, row) => (
    Array.from({ length: 2 * halfWidth }, (_, column) => (
      partAt(column + 0.5 - halfWidth, row + 0.5 - halfLength)))));
}

// A ghost in each of `GHOST_COLOURS`, side by side, from `cells`,
// `ghostCells`': pale round its edge, and with more of its cells gone in
// each after the second.
function paintGhosts(context, cells) {
  const width = cells[0].length;
  const mixed = (colour, other, share) => (
    `#${new THREE.Color(colour).lerp(new THREE.Color(other), share).getHexString()}`);
  GHOST_COLOURS.forEach((colour, age) => {
    const colours = {
      edge: mixed(colour, '#ffffff', 0.65), wheel: colour, body: colour, block: mixed(colour, '#1b1464', 0.3),
    };
    const gone = Math.max(0, (age - 1.5) / (GHOST_COLOURS.length - 1)) ** 1.2;
    context.globalAlpha = 0.92;
    cells.forEach((row, y) => row.forEach((part, x) => {
      if (!part || scatter(7 * x + 131 * y, 1) + 0.5 < gone) return;
      const inside = row[x - 1] && row[x + 1] && cells[y - 1][x] && cells[y + 1][x];
      context.fillStyle = colours[inside ? part : 'edge'];
      context.fillRect(age * width + x, y, 1, 1);
    }));
  });
}

// Traces a tile's outline `radius` out to its corners, the `which`th of
// those side by side.
function traceTile(context, which, radius) {
  context.beginPath();
  for (let corner = 0; corner < 6; corner++) {
    const angle = ((corner + 0.5) / 6) * 2 * Math.PI;
    context.lineTo(
      (which + 0.5) * TILE.width + radius * Math.cos(angle),
      TILE.length / 2 + radius * Math.sin(angle),
    );
  }
  context.closePath();
}

// An outline with a dot in the middle, in each of `TILE_COLOURS`.
function paintTiles(context) {
  TILE_COLOURS.forEach((colour, which) => {
    context.strokeStyle = colour;
    context.fillStyle = colour;
    context.lineWidth = 0.5;
    traceTile(context, which, TILE.length / 2 - 0.5);
    context.stroke();
    traceTile(context, which, 0.75);
    context.fill();
  });
}

function paintFlares(context) {
  const radius = TILE.length / 2 - 0.3;
  FLARES.forEach(({ colour, edge, hole, ring }, which) => {
    context.fillStyle = edge ?? colour;
    traceTile(context, which, radius);
    context.fill();
    context.fillStyle = colour;
    traceTile(context, which, radius - 0.38);
    context.fill();
    if (ring !== null) {
      context.strokeStyle = edge;
      context.lineWidth = 0.35;
      traceTile(context, which, ring);
      context.stroke();
    }
    if (hole !== null) {
      context.globalCompositeOperation = 'destination-out';
      traceTile(context, which, hole);
      context.fill();
      context.globalCompositeOperation = 'source-over';
    }
  });
}

// Traces a lumpy blob, about `radius` out, in the `which`th of the pictures
// side by side. `shape` is its place in `BLOB_SHAPES`.
function traceBlob(context, which, radius, shape) {
  context.beginPath();
  const points = 48;
  const seed = 2 * shape + 1;
  for (let i = 0; i < points; i++) {
    const angle = (i / points) * 2 * Math.PI;
    const reach = radius * (1 + 0.13 * Math.sin(3 * angle + seed) + 0.08 * Math.sin(5 * angle + 2.3 * seed));
    context.lineTo((which + 0.5) * BLOB.width + reach * Math.cos(angle), BLOB.length / 2 + reach * Math.sin(angle));
  }
  context.closePath();
}

// Fills a circle `radius` wide each way, `far` out at `angle` from the
// middle of the `which`th of the pictures side by side.
function fillSpot(context, which, angle, far, radius) {
  context.beginPath();
  context.arc(
    (which + 0.5) * BLOB.width + far * Math.cos(angle), BLOB.length / 2 + far * Math.sin(angle),
    radius, 0, 2 * Math.PI,
  );
  context.fill();
}

// A ringed stain of each of `BLOB_SHAPES`, with spots round it.
function paintStains(context) {
  BLOB_SHAPES.forEach((colour, shape) => {
    const { ring, stain } = COOLANT[colour];
    traceBlob(context, shape, 2.55, shape);
    context.fillStyle = stain;
    context.fill();
    context.strokeStyle = ring;
    context.lineWidth = 0.42;
    context.stroke();
    context.fillStyle = ring;
    fillSpot(context, shape, 0.6 + shape, 3.45, 0.32);
    fillSpot(context, shape, 2.9 + 2 * shape, 3.5, 0.24);
    fillSpot(context, shape, 4.4 + shape, 3.35, 0.38);
  });
}

// `BLOB_PARTS`' pictures side by side.
function paintBlobs(context) {
  const fill = (which, radius, shape, colour) => {
    traceBlob(context, which, radius, shape);
    context.fillStyle = colour;
    context.fill();
  };
  BLOB_SHAPES.forEach((colour, shape) => {
    const { rim, fill: inside } = COOLANT[colour];
    fill(BLOB_PARTS.rim + shape, BLOB_RADIUS, shape, rim);
    fill(BLOB_PARTS.fill + shape, BLOB_RADIUS, shape, inside);
    fill(BLOB_PARTS.drop + shape, BLOB_RADIUS, shape, rim);
    fill(BLOB_PARTS.drop + shape, 0.72 * BLOB_RADIUS, shape, inside);
  });
  context.strokeStyle = '#ffffff';
  context.fillStyle = '#ffffff';
  context.lineCap = 'round';
  context.lineWidth = 0.6;
  context.beginPath();
  context.arc((BLOB_PARTS.glint + 0.5) * BLOB.width, BLOB.length / 2, 2.35, 1.08 * Math.PI, 1.45 * Math.PI);
  context.stroke();
  fillSpot(context, BLOB_PARTS.glint, 1.6 * Math.PI, 2.35, 0.32);
}
