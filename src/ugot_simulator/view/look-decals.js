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
  paintedInk,
  polar,
  ribbon,
  strokeLine,
} from './look-drawing.js';
import { share } from './robot.js';

// Pixels per cm in a decal's paintings (`paintBody`, `paintCaps`, `paintArms`).
const DECAL_PX_PER_CM = 32;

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
    }, { sidesDiffer: true });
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

  // A picture that's come through broken: in slices that have slipped
  // sideways, its colours apart, with stray blocks in it. Of arrows
  // streaming back from the nose, large on the corners and smaller over the
  // ports; bars down each arm; and a smile on each cap.
  glitch({ robot, colours }) {
    const { accent, trim } = colours;
    const fringes = [[-1, trim], [1, PAPER]];
    paintBody(robot, (context, { length }) => {
      // Ink behind the corners, its edges ragged, and over the ports.
      const row = 0.2;
      for (let i = 0; i < 22; i++) {
        const [from, to] = [0.9 * scatter(i, 71), 0.9 * scatter(i, 72)];
        for (const x of [1.2, length - 6.6]) {
          paintBox(context, x + from, (i - 2) * row, 5.3 + to - from, row + 0.02, INK);
        }
      }
      paintBox(context, 6, 2.75, length - 12, 1.1, INK);
      paintBroken(context, {
        left: -0.5, right: length + 0.5, bottom: -0.4, top: 5.2, slice: 0.55, slip: 0.8, seed: 8,
      }, fringes, (fringe) => {
        for (const [x, y, half, reach, thick] of [
          [1.5, 1.75, 2.3, 1.2, 1.55], [4.25, 1.75, 2.3, 1.2, 1.55],
          [7.2, 4.05, 1.35, 0.7, 0.85], [8.95, 4.05, 1.35, 0.7, 0.85],
          [10.7, 4.05, 1.35, 0.7, 0.85], [12.45, 4.05, 1.35, 0.7, 0.85],
          [length - 6.1, 1.75, 2.2, 1.1, 1.4], [length - 3.6, 1.75, 2.2, 1.1, 1.4],
          [0.5, 4.4, 0.45, 0.3, 0.3], [length - 1.6, 4.4, 0.45, 0.3, 0.3],
        ]) {
          fillShape(context, [
            [x, y + half], [x + thick, y + half], [x + thick + reach, y],
            [x + thick, y - half], [x, y - half], [x + reach, y],
          ], fringe ?? accent);
        }
      });
      // Patches of it stuck, each `[x, y, columns, rows, seed]`.
      const block = 0.36;
      for (const [x, y, columns, rows, seed] of [
        [2.1, 0.1, 3, 3, 3], [5.3, 3.3, 5, 2, 7], [12.6, 4.3, 5, 2, 12],
        [length - 5.4, 0.3, 4, 2, 15], [length - 3.4, 3.1, 4, 2, 22],
      ]) {
        for (let i = 0; i < columns * rows; i++) {
          const pick = scatter(i, seed);
          if (pick < 0.35) continue;
          const colour = pick < 0.5 ? INK : pick < 0.7 ? trim : pick < 0.85 ? PAPER : accent;
          paintBox(
            context, x + (i % columns) * block, y + Math.floor(i / columns) * block,
            block + 0.01, block + 0.01, colour,
          );
        }
      }
      // And blocks that have come loose, on a grid.
      const cell = 0.22;
      for (let i = 0; i < 26; i++) {
        const [x, y] = [0.4 + (length - 0.8) * scatter(i, 61), 5.5 * scatter(i, 62)];
        paintBox(
          context, Math.round(x / cell) * cell, Math.round(y / cell) * cell,
          cell * (1 + Math.floor(6 * scatter(i, 63) ** 2)), cell * (scatter(i, 64) > 0.8 ? 2 : 1),
          [accent, trim, PAPER, INK][i % 4],
        );
      }
    });
    paintArms(robot, (context, { length, height }) => {
      paintBox(context, 0, 0, length, height, INK);
      paintBroken(context, {
        left: 0, right: length, bottom: 0, top: height, slice: 0.36, slip: 0.6, seed: 9,
      }, fringes, (fringe) => {
        for (let i = 0; i < 4; i++) paintBox(context, -0.2 + 1.6 * i, 0, 0.9, height, fringe ?? accent);
      });
    });
    paintCaps(robot, (context) => {
      fillCircle(context, 0, 0, 1, INK);
      context.beginPath();
      context.arc(0, 0, 0.97, 0, 2 * Math.PI);
      context.clip();
      paintBroken(context, {
        left: -1, right: 1, bottom: -1, top: 1, slice: 0.17, slip: 0.085, spread: 0.2, seed: 33,
      }, fringes, (fringe) => {
        const radius = 0.76;
        fillCircle(context, 0, 0, radius, fringe ?? accent);
        if (fringe) return;
        for (const side of [-1, 1]) {
          paintBox(context, (0.355 * side - 0.11) * radius, 0.1 * radius, 0.22 * radius, 0.46 * radius, INK);
        }
        const mouth = Array.from({ length: 17 }, (_, i) => (
          polar(0.61 * radius, Math.PI * (1.08 + (0.84 * i) / 16))
        ));
        strokeLine(context, mouth, 0.16 * radius, INK);
      });
    });
  },

  // Great waves, as a woodblock print's, that are data: circuit traces for
  // stripes, and foam that breaks into pixels, ones and noughts among its
  // spray. One rears over the nose and one over the back corner, with a
  // swell between them over the ports; traces run down each arm; and a wave
  // breaks on each cap.
  wave({ robot, colours }) {
    const shades = waterShades(colours);
    paintBody(robot, (context, { length }) => {
      const [from, to] = [5, length - 4];
      const crest = (x, y, phase) => y + 0.72 * (1 - Math.abs(Math.sin(1.05 * x + phase)) ** 0.7);
      for (const [y, phase, colour] of [
        [3.55, 0.3, shades.edge], [3.45, 0.3, PAPER], [3.3, 0.3, shades.mid],
        [3.02, 1.2, shades.edge], [2.94, 1.2, shades.deep],
      ]) {
        const line = Array.from({ length: 45 }, (_, i) => from + ((to - from) * i) / 44);
        fillShape(context, [...line.map((x) => [x, crest(x, y, phase)]), [to, 0], [from, 0]], colour);
      }
      paintTraces(context, (across, along) => {
        const x = 5.6 + (length - 10.4) * along;
        return [x, crest(x, 2.74, 1.2) - 0.75 * across];
      }, { count: 3, width: 0.07, seed: 3 }, shades);
      paintWave(context, { x: length - 3.1, y: 2.3, size: 2.35, traces: 7, seed: 30 }, shades);
      paintWave(context, { x: 10.4, y: 3.7, size: 1.25, traces: 4, seed: 20 }, shades);
      paintWave(context, { x: 4.3, y: 2.55, size: 2.7, traces: 8, seed: 10 }, shades);
    });
    paintArms(robot, (context, { length, height }) => {
      paintBox(context, 0, 0, length, height, shades.deep);
      const at = (across, along) => [
        length * (0.03 + 0.95 * along), height * (0.14 + 0.72 * across + 0.09 * Math.sin(5 * along)),
      ];
      for (const across of [0.12, 0.72]) {
        const stripe = Array.from({ length: 16 }, (_, i) => at(across, i / 14 - 0.05));
        fillShape(context, ribbon(stripe, () => 0.24 * height), shades.mid);
      }
      paintTraces(context, at, { count: 5, width: 0.055, seed: 61 }, shades);
    });
    paintCaps(robot, (context) => {
      fillCircle(context, 0, 0, 1, shades.edge);
      context.beginPath();
      context.arc(0, 0, 0.95, 0, 2 * Math.PI);
      context.clip();
      paintBox(context, -1, -1, 2, 2, shades.deep);
      // Traces running in from the edge all round.
      paintTraces(context, (across, along) => polar(
        1 - (0.25 + 0.12 * Math.sin(40 * across)) * along, 2 * Math.PI * across,
      ), { count: 16, width: 0.026, seed: 5, whole: true }, shades);
      paintWave(context, { x: 0.02, y: -0.2, size: 0.68, traces: 6, seed: 41 }, shades);
    });
  },
};

// Fills a rectangle whose bottom left corner is at `x`, `y`.
function paintBox(context, x, y, width, height, colour) {
  context.fillStyle = canvasColour(colour);
  context.fillRect(x, y, width, height);
}

// Paints a picture by `paint(fringe)` in slices that have slipped sideways,
// from `bottom` to `top`: about `slice` high each, and up to 1.2 `slip`
// aside. Behind it in each are its `fringes`, each `[way, colour]`: `paint`
// is called for one with its colour, and for the picture itself with `null`,
// and a fringe is moved `way` times a share of `spread` along. `seed`
// chooses the slices.
function paintBroken(context, area, fringes, paint) {
  const { left, right, bottom, top, slice, slip, spread = slip, seed } = area;
  // Whole rows of pixels, so that no line shows where two slices meet.
  const { d, f } = context.getTransform();
  const row = 1 / Math.abs(d);
  let y = (Math.ceil(f + d * bottom) - f) / d;
  for (let i = 0; y < top; i++) {
    const high = Math.max(2, Math.round((slice * (0.25 + 1.5 * scatter(i, seed) ** 2)) / row)) * row;
    const slips = scatter(i, seed + 1) > 0.3;
    const aside = slips ? (i % 2 ? 1 : -1) * slip * (0.4 + 0.8 * scatter(i, seed + 2)) : 0;
    const apart = spread * (0.3 + 0.45 * scatter(i, seed + 3) ** 2);
    context.save();
    context.beginPath();
    context.rect(left, y, right - left, high);
    context.clip();
    context.translate(aside, 0);
    for (const [way, colour] of fringes) {
      context.save();
      context.translate(way * apart, 0);
      paint(colour);
      context.restore();
    }
    paint(null);
    context.restore();
    y += high;
  }
}

// Returns the `wave` decal's shades of whichever of the accent colour and
// the trim is nearer the sea's.
function waterShades({ accent, trim }) {
  const SEA_HUE = 0.57;
  const [far, near] = [trim, accent].map((colour) => {
    const off = Math.abs(new THREE.Color(colour).getHSL({}).h - SEA_HUE);
    return Math.min(off, 1 - off);
  });
  const water = far < near ? trim : accent;
  return {
    edge: darker(water, 0.78), deep: darker(water, 0.6), mid: darker(water, 0.12), pale: lighter(water, 0.5),
  };
}

// Paints `count` circuit traces, `width` thick, each with a pad at its end
// and every other one at its start too. `at(across, along)`, each from 0 to
// 1, is the point that far across them all and along one: each runs from
// near 0 to near 1, stepping aside once on the way, or, if `whole`, from 0
// to 1 without a pad at its start. `seed` chooses where.
function paintTraces(context, at, { count, width, seed, whole = false }, { deep, pale }) {
  const lines = Array.from({ length: count }, (_, i) => {
    const from = whole ? 0 : 0.02 + 0.22 * scatter(i, seed);
    const to = whole ? 1 : 0.97 - 0.3 * scatter(i, seed + 1);
    const step = from + (to - from) * (0.35 + 0.35 * scatter(i, seed + 2));
    const before = [0, 0.25, 0.5, 0.75, 1].map((t) => from + (step - from) * t);
    const after = [0, 0.25, 0.5, 0.75, 1].map((t) => step + 0.06 + (to - step - 0.06) * t);
    return [
      ...before.map((along) => at(i / count, along)), ...after.map((along) => at((i + 0.75) / count, along)),
    ];
  });
  // Those of a colour in one stroke.
  [pale, PAPER].forEach((colour, which) => {
    const chosen = lines.filter((_, i) => (i % 3 === 1) === (which === 1));
    context.strokeStyle = colour;
    context.lineWidth = width;
    context.lineJoin = 'round';
    context.beginPath();
    for (const line of chosen) line.forEach(([x, y], i) => (i ? context.lineTo(x, y) : context.moveTo(x, y)));
    context.stroke();
    const pads = lines.flatMap((line, i) => (
      chosen.includes(line) ? [line.at(-1), ...(i % 2 && !whole ? [line[0]] : [])] : []
    ));
    fillCircles(context, pads.map(([x, y]) => [x, y, 1.8 * width]), colour);
    fillCircles(context, pads.map(([x, y]) => [x, y, 0.8 * width]), deep);
  });
}

// Fills `circles`, each `[x, y, radius]`, in one path.
function fillCircles(context, circles, colour) {
  context.fillStyle = colour;
  context.beginPath();
  for (const [x, y, radius] of circles) {
    context.moveTo(x + radius, y);
    context.arc(x, y, radius, 0, 2 * Math.PI);
  }
  context.fill();
}

// Returns `steps` + 1 points along the curve of four `points`, each
// `[x, y]`, from `from` of the way along it.
function curved(points, steps, from = 0) {
  const curve = new THREE.CubicBezierCurve(...points.map(([x, y]) => new THREE.Vector2(x, y)));
  return Array.from({ length: steps + 1 }, (_, i) => curve.getPoint(from + ((1 - from) * i) / steps).toArray());
}

// A breaking wave's outline, as four curves in turn, in shares of its
// size from its middle: up its back, over its lip to the tip, back under
// that, and down its face.
const WAVE = {
  back: [[-2.6, -1.1], [-1.5, -0.9], [-1.1, 0.75], [-0.05, 1.02]],
  lip: [[-0.05, 1.02], [0.6, 1.18], [1.2, 0.85], [1.28, 0.2]],
  under: [[1.28, 0.2], [1.02, 0.52], [0.72, 0.6], [0.48, 0.42]],
  face: [[0.48, 0.42], [0, 0.05], [0, -0.7], [0.75, -1.1]],
  // Where its stripes end across from its back: up inside its face.
  inside: [[0.6, -1.1], [0.02, -0.65], [0.02, 0.1], [0.62, 0.72]],
  // A pixel of its foam and spray.
  pixel: 0.095,
};

// Paints a wave breaking towards the painting's left, its middle at `x`,
// `y`, with `traces` circuit traces up it. `seed` chooses its foam.
function paintWave(context, { x, y, size, traces, seed }, shades) {
  const { back, lip, under, face, inside, pixel } = WAVE;
  const at = ([alongX, up]) => [x - size * alongX, y + size * up];
  const outline = [...curved(back, 14), ...curved(lip, 8), ...curved(under, 6), ...curved(face, 10)];
  fillShape(context, outline.map(at), shades.deep);
  const stripe = (across) => back.map(([backX, backY], i) => [
    backX + (inside[i][0] - backX) * across, backY + (inside[i][1] - backY) * across,
  ]);
  for (const across of [0.16, 0.5, 0.84]) {
    const width = (t) => 0.24 * (0.35 + 1.1 * Math.sin(0.85 * Math.PI * t));
    fillShape(context, ribbon(curved(stripe(across), 12), width).map(at), shades.mid);
  }
  paintTraces(context, (across, along) => {
    const curve = new THREE.CubicBezierCurve(
      ...stripe(0.06 + 0.9 * across).map((point) => new THREE.Vector2(...point)),
    );
    return at(curve.getPoint(along).toArray());
  }, { count: traces, width: 0.036 * size, seed }, shades);
  paintFoam(context, at, size, seed, shades);

  // Spray over its lip and ahead of it: noughts and ones, each alone in a
  // square of 4 by 4 pixels, then pixels clear of those.
  const unit = pixel * size;
  const digits = [
    [[0, 0, 2.4, 0.8], [0, 2.4, 2.4, 0.8], [0, 0, 0.8, 3.2], [1.6, 0, 0.8, 3.2]],
    [[0, 0, 0.8, 3.2]],
  ];
  const taken = new Set();
  for (let i = 0; i < 30; i++) {
    let [column, row] = [0.1 + 1.9 * scatter(i, seed + 5), 0.1 + 1.45 * scatter(i, seed + 6)]
      .map((share) => Math.round(share / pixel));
    if (row * pixel < 1.12 && column * pixel < 1.4) continue;
    const square = `${Math.floor(column / 4)},${Math.floor(row / 4)}`;
    if (taken.has(square)) continue;
    const digit = i < 12 ? digits[i % 2] : null;
    if (digit) {
      taken.add(square);
      [column, row] = [4 * Math.floor(column / 4) + 3, 4 * Math.floor(row / 4)];
    }
    const [left, bottom] = at([column * pixel, row * pixel]);
    for (const [right, above, width, height] of digit ?? [[0, 0, 1, 1]]) {
      paintBox(
        context, left + right * unit, bottom + above * unit, width * unit, height * unit,
        i % 3 ? PAPER : shades.pale,
      );
    }
  }
}

// Paints the foam along a wave's lip (`paintWave`, whose `at` maps its
// shares to the painting): round on its back, and in pixels, with fingers
// reaching down, towards its tip.
function paintFoam(context, at, size, seed, shades) {
  const { back, lip, under, pixel } = WAVE;
  const rim = [...curved(back, 7, 0.55), ...curved(lip, 9).slice(1), ...curved(under, 4).slice(1, 3)];
  const round = rim.slice(0, 9).map(([alongX, up], i) => (
    [...at([alongX, up]), size * Math.min(1, 0.35 + i / 8) * (0.09 + 0.055 * scatter(i, seed + 2))]
  ));
  // The columns filled in each row, by the row's place up the grid.
  const rows = new Map();
  const fill = (column, row) => {
    if (!rows.has(row)) rows.set(row, new Set());
    rows.get(row).add(column);
  };
  rim.forEach(([alongX, up], i) => {
    const [column, row] = [Math.round(alongX / pixel), Math.round(up / pixel)];
    if (i >= 8) for (const [dx, dy] of [[0, 0], [1, 0], [-1, 0], [0, 1], [0, -1]]) fill(column + dx, row + dy);
    if (i < 6 || i > rim.length - 2) return;
    const angle = -0.55 - 1.5 * ((i - 5) / rim.length) - 0.5 * scatter(i, seed);
    const long = 0.22 + 0.24 * scatter(i, seed + 1);
    for (let step = 0; step <= 5; step++) {
      const [dx, dy] = polar((long * step) / 5, angle - (step > 3 ? 0.5 : 0));
      const [fingerColumn, fingerRow] = [Math.round((alongX + dx) / pixel), Math.round((up + dy) / pixel)];
      fill(fingerColumn, fingerRow);
      if (step < 3) fill(fingerColumn + 1, fingerRow);
    }
  });
  // A row's neighbours as one box.
  const runs = [...rows].flatMap(([row, columns]) => {
    const found = [];
    for (const column of [...columns].sort((a, b) => a - b)) {
      const last = found.at(-1);
      if (last && last.to === column - 1) last.to = column;
      else found.push({ row, from: column, to: column });
    }
    return found;
  });
  const cell = pixel * size;
  for (const [more, colour] of [[0.035 * size, shades.edge], [0.005, PAPER]]) {
    fillCircles(context, round.map(([x, y, radius]) => [x, y, radius + more]), colour);
    for (const { row, from, to } of runs) {
      // `at` runs right to left, so the last column is the leftmost.
      const [left, middle] = at([to * pixel, row * pixel]);
      paintBox(
        context, left - cell / 2 - more, middle - cell / 2 - more,
        (to - from + 1) * cell + 2 * more, cell + 2 * more, colour,
      );
    }
  }
}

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
// and the light strips on the front and back clear. Both halves show one
// painting, the left's, unless `sidesDiffer`.
function paintBody(robot, paint, { sidesDiffer = false } = {}) {
  const { controller, lights, top } = robot.places;
  const { bottom, widest } = controller;
  let material = null;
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
    if (material === null || sidesDiffer) {
      material = paintedInk(size, (context) => {
        paint(context, size, side);
        const half = lights.length / 2 + LIGHT_CLEARANCE;
        const from = lights.bottom - LIGHT_CLEARANCE - bottom;
        const high = lights.top - lights.bottom + 2 * LIGHT_CLEARANCE;
        context.clearRect(0, from, half, high);
        context.clearRect(length - half, from, half, high);
      }, DECAL_PX_PER_CM);
    }
    robot.object.add(painted(shape, material));
  }
}

// Paints the motors' caps, all four alike, by `paint(context)`, in shares
// of a cap's radius from its middle: x to the right and y up.
function paintCaps(robot, paint) {
  const { motorCaps } = robot.places;
  const { radius } = motorCaps[0];
  const material = paintedInk({ length: 2 * radius, height: 2 * radius }, (context) => {
    context.translate(radius, radius);
    context.scale(radius, radius);
    paint(context);
  }, DECAL_PX_PER_CM);
  const geometry = keptShape(motorCaps, 'cap', () => new THREE.CircleGeometry(radius, SEGMENTS));
  for (const { side, x, y, z } of motorCaps) {
    const cap = painted(geometry, material);
    cap.position.set(x + side * STAND_OFF, y, z);
    cap.rotation.y = (side * Math.PI) / 2;
    robot.object.add(cap);
  }
}

// Paints the dark strip along each arm's top, all four alike, by
// `paint(context, size)`: `paintedCanvas`'s `paint`, on a space
// `size.length` by `size.height` cm, x back from the strip's front end and
// y across it.
function paintArms(robot, paint) {
  const { arms } = robot.places;
  const size = { length: arms[0].strip.to - arms[0].strip.from, height: arms[0].strip.width };
  const material = paintedInk(size, (context) => {
    context.beginPath();
    context.rect(0, 0, size.length, size.height);
    context.clip();
    paint(context, size);
  }, DECAL_PX_PER_CM);
  for (const { group, strip, backward } of arms) {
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
    group.add(painted(shape, material));
  }
}

// Returns a number from 0 to 1 that looks random, the same for the same
// `a` and `b`.
function scatter(a, b) {
  let hash = Math.imul(a, 374761393) + Math.imul(b, 668265263);
  hash = Math.imul(hash ^ (hash >>> 13), 1274126177);
  return ((hash ^ (hash >>> 16)) >>> 0) / 2 ** 32;
}
