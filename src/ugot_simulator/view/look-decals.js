// The decals a look (looks.js) can have, painted on the controller
// block, the arms and the motors' caps. Only for show, and keeps to
// ADR-0038's rules for a look.
//
// In the robot's own frame, as robot.js's: forward is -z, right is +x
// and up is +y, in cm.

import * as THREE from 'three';
import {
  INK,
  LIGHT_CLEARANCE,
  PAPER,
  SEGMENTS,
  STAND_OFF,
  alongX,
  canvasColour,
  darker,
  fillCircle,
  fillShape,
  lighter,
  luminance,
  mesh,
  mixed,
  paintedCanvas,
  polar,
  ribbon,
  textMaterial,
} from './look-drawing.js';
import { share } from './robot.js';

// Each decal adds its parts to the robot; `parts` is `dressedRobot`'s.
// Each paints the controller block (`paintBody`), the dark strip along
// each arm (`paintArms`) and the motors' caps (`paintCaps`).
export const DECAL_BUILDERS = {
  // A GT racer's slashes, on ink edges so that they show on any body: its
  // nose solid in the accent colour, then bars leaning back over the ports,
  // each thinner than the last, and a slashed block on each back corner;
  // the same bars along each arm; and the look's number on the caps,
  // between slashes.
  stripes({ robot, look, colours }) {
    const { accent, trim } = colours;
    // A bar from `x` along the bottom, `width` across, from `bottom` up to
    // `top`, going `lean` cm along for each one up.
    const bar = (context, x, width, bottom, top, lean, colour) => fillShape(context, [
      [x + lean * bottom, bottom], [x + width + lean * bottom, bottom],
      [x + width + lean * top, top], [x + lean * top, top],
    ], colour);
    const lean = 0.85;
    paintBody(robot, (context, { length }) => {
      // From the edge in, each layer's back edge `back` cm along.
      for (const [back, colour] of [[3.72, INK], [3.55, PAPER], [3.22, INK], [3.02, accent]]) {
        fillShape(context, [
          [1.5, -0.2], [back, -0.2], [back + lean * 6.2, 6], [2.2, 6], [1.5, 3.4],
        ], colour);
      }
      for (const [x, width, colour] of [
        [4.7, 1.25, accent], [6.6, 0.95, accent], [8.2, 0.72, trim],
        [9.6, 0.52, accent], [10.85, 0.36, PAPER], [11.95, 0.22, accent],
      ]) {
        bar(context, x - 0.1, width + 0.2, 2.75, 6, lean, INK);
        bar(context, x, width, 2.75, 6, lean, colour);
      }
      // The back corner's, up to under the lid, its front edge `front` cm
      // from the back.
      const back = length - 1.5;
      for (const [front, colour] of [[5.8, INK], [5.62, PAPER], [5.3, INK], [5.1, accent]]) {
        fillShape(context, [
          [length - front, -0.2], [back, -0.2], [back, 3.1], [length - front + lean * 3.3, 3.1],
        ], colour);
      }
      bar(context, length - 4.1, 0.4, -0.2, 3.1, lean, INK);
    });
    paintArms(robot, (context, { length, height }) => {
      fillShape(context, [[0, 0], [length, 0], [length, height], [0, height]], INK);
      let x = -1.2;
      for (const [width, colour] of [
        [2.9, accent], [0.8, accent], [0.55, trim], [0.4, accent], [0.26, PAPER], [0.16, accent],
      ]) {
        bar(context, x, width, 0, height, 0.9 / height, colour);
        x += width + 0.24;
      }
    });
    paintCaps(robot, (context) => {
      fillCircle(context, 0, 0, 1, INK);
      context.save();
      context.beginPath();
      context.arc(0, 0, 0.93, 0, 2 * Math.PI);
      context.clip();
      for (const [x, width, colour] of [
        [-1.9, 1.3, accent], [-0.52, 0.09, PAPER], [0.7, 0.2, trim], [0.98, 0.6, accent],
      ]) bar(context, x, width, -1, 1, 0.5, colour);
      context.restore();
      paintNumber(context, String(look.number));
    });
  },

  // Forked lightning, edged in the accent colour round its `boltGlow` and
  // a pale core: across the front over its light strip, down each corner and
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

// Writes `text`, a race number, slanted, on a cap (`paintCaps`): a little
// right of its middle, between the `stripes` decal's slashes.
function paintNumber(context, text) {
  const { a, d, e, f } = context.getTransform();
  context.save();
  // In pixels, the right way up, for the font's sake.
  context.setTransform(1, 0, -0.16, 1, e + 0.1 * a, f);
  const size = -d * (text.length > 1 ? 0.72 : 1.02);
  context.font = `900 italic ${Math.round(size)}px system-ui, sans-serif`;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillStyle = PAPER;
  context.fillText(text, 0, 0.05 * size, 1.1 * a);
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

// Returns the colour a bolt glows inside its accent edge: the trim, or a
// lighter accent where the trim is darker than the accent, as the bolt
// would look dull with its middle darker than its edge.
function boltGlow({ accent, trim }) {
  return luminance(trim) < luminance(accent) ? lighter(accent, 0.45) : trim;
}

// Paints `bolts`, as `lightning` returns them, each narrowing to its tip:
// on a dark edge, the accent colour, its `boltGlow`, and a pale core.
function paintLightning(context, bolts, colours) {
  const glow = boltGlow(colours);
  // Each layer's colour, its share of a bolt's width, and its width more.
  const layers = [
    [colours.panel, 1, 0.16], [colours.accent, 1, 0],
    [glow, 0.52, 0], [lighter(glow, 0.8), 0.22, 0],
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
  fillShape(context, star(0.6 * radius), lighter(boltGlow(colours), 0.8));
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

// Returns a number from 0 to 1 that looks random, the same for the same
// `a` and `b`.
function scatter(a, b) {
  let hash = Math.imul(a, 374761393) + Math.imul(b, 668265263);
  hash = Math.imul(hash ^ (hash >>> 13), 1274126177);
  return ((hash ^ (hash >>> 16)) >>> 0) / 2 ** 32;
}
