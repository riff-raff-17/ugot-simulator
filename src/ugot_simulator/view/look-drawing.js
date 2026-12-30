// What the files that draw a look (looks.js) share: making meshes,
// mixing colours and painting on canvases.

import * as THREE from 'three';
import { share, unshare } from './robot.js';

// Sides on a look's larger round parts.
export const SEGMENTS = 32;

// Pixels per cm in the canvases names and numbers are drawn on.
export const TEXT_PX_PER_CM = 64;

// How far a flat part stands off the surface it's on, in cm, so the two
// don't flicker where they meet.
export const STAND_OFF = 0.03;

// How far, in cm, a look's parts near the light strips on the front and
// back (`Robot`'s `places.lights`) keep from them, so they show whole.
export const LIGHT_CLEARANCE = 0.2;

// Returns the colour `share` of the way from `from` to `to`, as
// '#rrggbb'.
export function mixed(from, to, share) {
  return `#${new THREE.Color(from).lerp(new THREE.Color(to), share).getHexString()}`;
}

// Returns `colour` `share` of the way to black.
export function darker(colour, share) {
  return mixed(colour, '#000000', share);
}

// Returns `colour` `share` of the way to near white, as strong as it was:
// mixed with white, orange turns pink. Orange turns a little to yellow.
export function lighter(colour, share) {
  const { h, s, l } = new THREE.Color(colour).getHSL({}, THREE.SRGBColorSpace);
  const orange = s > 0.2 && h > 0.02 && h < 0.15;
  const light = new THREE.Color().setHSL(
    orange ? h + (0.135 - h) * share * 0.8 : h, s, l + (0.97 - l) * share, THREE.SRGBColorSpace,
  );
  return `#${light.getHexString()}`;
}

// Returns how light `colour` looks, from 0 for black to 1 for white: its
// share of full light, in linear terms.
export function luminance(colour) {
  const { r, g, b } = new THREE.Color(colour);
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function mesh(geometry, material, x = 0, y = 0, z = 0) {
  const part = new THREE.Mesh(geometry, material);
  part.position.set(x, y, z);
  part.castShadow = true;
  part.receiveShadow = true;
  return part;
}

// Returns `shape`, drawn in z, y as x, y, as a solid `width` across x,
// centred on x = 0, its edges bevelled by `bevel`.
export function alongX(shape, width, bevel) {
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

// Returns the point `r` out from the middle at `angle`, as `[x, y]`.
export function polar(r, angle) {
  return [r * Math.cos(angle), r * Math.sin(angle)];
}

// Fills the shape through `points`, each `[x, y]`.
export function fillShape(context, points, colour) {
  context.fillStyle = canvasColour(colour);
  context.beginPath();
  for (const [x, y] of points) context.lineTo(x, y);
  context.fill();
}

// Returns a hexagon's corners, each `[x, y]`, `radius` out from the
// middle, the first at angle `turn`.
export function hexagon(radius, turn = 0) {
  return Array.from({ length: 6 }, (_, i) => polar(radius, turn + (i / 6) * 2 * Math.PI));
}

export function fillCircle(context, x, y, radius, colour) {
  context.fillStyle = canvasColour(colour);
  context.beginPath();
  context.arc(x, y, radius, 0, 2 * Math.PI);
  context.fill();
}

// Strokes a line, sharp at its corners, through `points`, each `[x, y]`.
export function strokeLine(context, points, width, colour) {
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
export function ribbon(points, width) {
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

// Returns `colour`, any colour three.js reads, as '#rrggbb', for a
// canvas.
export function canvasColour(colour) {
  return `#${new THREE.Color(colour).getHexString()}`;
}

// Near black and near white, for painted squares and numbers.
export const INK = '#1f2933';
export const PAPER = '#f5f7fa';

// Parts' colours that are the same in every scheme.
export const BLACK = '#0b0d13';
export const STEEL = '#aab2bd';
export const IVORY = '#f3ead2';

// Returns a canvas `size.length` by `size.height` cm, or any other unit
// `pxPerUnit` is for, painted by `paint(context)` in it: x from its left,
// y up from its bottom.
export function paintedCanvas(size, paint, pxPerUnit = TEXT_PX_PER_CM) {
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

// The most `keepPaintings` keeps of a choice's paintings: those in the
// look's colours, and those in the colours it's trying on.
const MOST_KEPT = 2;
// What `keepPaintings` keeps, by choice: each `{ shows, textures }`, the
// last used last.
const kept = new Map();
// The one of those being built with, and how many of its textures have
// been used so far; or `null` outside `keepPaintings`.
let using = null;

// Calls `build`, with the paintings it makes kept, so that the next call
// for the same `choice` and `shows` paints none and sends none to the
// graphics card, which makes the garage stutter on Windows. `shows` is all
// that the choice's paintings depend on, as a string; `build` must make
// the same ones in the same order each time.
export function keepPaintings(choice, shows, build) {
  if (!kept.has(choice)) kept.set(choice, []);
  const all = kept.get(choice);
  const at = all.findIndex((one) => one.shows === shows);
  const [paintings] = at < 0 ? [{ shows, textures: [] }] : all.splice(at, 1);
  all.push(paintings);
  if (all.length > MOST_KEPT) free(all.shift());
  using = { textures: paintings.textures, count: 0 };
  try {
    build();
  } finally {
    using = null;
  }
}

// Frees all that `keepPaintings` keeps. A robot still showing some goes on
// doing so, and frees them itself (`Robot.dispose`).
export function forgetPaintings() {
  for (const all of kept.values()) all.forEach(free);
  kept.clear();
}

function free({ textures }) {
  for (const texture of textures) {
    unshare(texture);
    // three.js sends it again if a robot still shows it.
    texture.dispose();
  }
}

// Returns a texture showing what `paint(context)` paints, as
// `paintedCanvas` takes its arguments: in `keepPaintings`, the one kept.
function paintedTexture(size, paint, pxPerUnit) {
  const texture = using?.textures[using.count]
    ?? canvasTexture(paintedCanvas(size, paint, pxPerUnit));
  if (using) {
    using.textures[using.count] = share(texture);
    using.count += 1;
  }
  return texture;
}

function canvasTexture(canvas) {
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  return texture;
}

// Returns a material showing the painting `paint(context)` makes, as
// `paintedCanvas` takes its arguments. Of the kind arena.js's `buildCard`
// gives a card's face, so that a look compiles no shader program for it.
export function paintedMaterial(size, paint, pxPerUnit) {
  return new THREE.MeshLambertMaterial({ map: paintedTexture(size, paint, pxPerUnit) });
}

// Returns a see-through material showing the painting `paint(context)`
// makes, as `paintedMaterial` does, but of `textMaterial`'s kind.
export function paintedInk(size, paint) {
  return inkMaterial(paintedTexture(size, paint));
}

// A see-through material showing `canvas`.
export function textMaterial(canvas) {
  return inkMaterial(canvasTexture(canvas));
}

// A see-through material showing `texture`. It writes no depth, so that
// where two paintings meet on one surface they don't flicker. Of the kind
// `Robot._wheelInk` is, which every robot has, so that a look compiles no
// shader program for it.
function inkMaterial(texture) {
  return new THREE.MeshStandardMaterial({
    map: texture, roughness: 1, transparent: true, depthWrite: false,
  });
}
