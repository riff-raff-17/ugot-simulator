// The arena's stars, which the robot collects by covering them: each
// flat on the mat until it's collected, then popping up over the robot
// and fading. The view's alone: the robot's camera doesn't see them
// (ADR-0043).

import * as THREE from 'three';

const COLOURS = { disc: '#25315b', star: '#f2b61f' };
// The picture's side, in pixels.
const PICTURE_PX = 256;
// How many sides a star's disc is drawn with.
const DISC_SIDES = 48;
// How high a star lies: over the mat, and under the robot's trail
// (`MARK_HEIGHT_CM` in trails.js).
const LYING_CM = 0.05;
// A collected star: how long it shows, in seconds, how high it starts
// and ends, and how wide it's drawn at least, in centimetres.
const POP_S = 1.1;
const POP_FROM_CM = 14;
const POP_TO_CM = 34;
const POP_LEAST_CM = 12;
// The share of `POP_S` after which it starts to fade.
const POP_FADES_AT = 0.5;

export class Stars {
  // `stars` is the `arena` event's list, and `place` returns where a point
  // of the arena, `(xCm, yCm)`, is in the scene, `[x, z]`. `picture`, if
  // given, is a previous `Stars.picture` to reuse.
  constructor(stars, place, maxAnisotropy, picture = null) {
    // Holds all it draws, which `disposeArena` frees.
    this.object = new THREE.Group();
    this.picture = null;
    this._stars = stars;
    this._places = stars.map((star) => place(star.x_cm, star.y_cm));
    // The indices `show` was last given, or `null` before it's called.
    this._collected = null;
    // When each star still popping up was collected, by its index, in the
    // page's seconds.
    this._popping = new Map();
    if (!stars.length) return;

    this.picture = picture ?? starPicture(maxAnisotropy);
    // One mesh for all of them, so they take one draw call; and lit as
    // the mat is, so it takes the mat's shader program (`View.showArena`
    // says why).
    this._lying = new THREE.Mesh(
      discsGeometry(stars.length),
      new THREE.MeshLambertMaterial({
        map: this.picture, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1,
      }),
    );
    this._lying.receiveShadow = true;
    // Its bounds change as stars move and are collected.
    this._lying.frustumCulled = false;
    this.object.add(this._lying);
    // Made hidden now, so their shader program is compiled with the
    // arena, not as the first star is collected.
    this._pops = stars.map(() => {
      const sprite = new THREE.Sprite(new THREE.SpriteMaterial({
        map: this.picture, transparent: true, depthTest: false,
      }));
      sprite.visible = false;
      // Drawn after the scene, so nothing drawn later covers it.
      sprite.renderOrder = 1;
      this.object.add(sprite);
      return sprite;
    });
    this._layOut();
  }

  // Moves each star to its `[x, z]` in `places`. Returns whether any
  // star moved.
  moveTo(places) {
    if (places.length === this._places.length
      && places.every(([x, z], i) => x === this._places[i][0] && z === this._places[i][1])) {
      return false;
    }
    this._places = places;
    if (this._stars.length) this._layOut();
    return true;
  }

  // Shows the arena without the stars at the indices `collected`. Those
  // collected since the last call pop up at the page's time `nowS`, in
  // seconds, but none at the first, as when the page has just opened.
  // Returns whether any is still popping up, so the next frame differs.
  show(collected, nowS) {
    if (!this._stars.length) return false;
    const before = this._collected;
    if (!before || before.length !== collected.length
      || before.some((index, i) => index !== collected[i])) {
      this._collected = collected;
      for (const index of this._popping.keys()) {
        if (!collected.includes(index)) this._popping.delete(index);
      }
      for (const index of before ? collected : []) {
        if (!before.includes(index)) this._popping.set(index, nowS);
      }
      this._layOut();
    }
    const wasPopping = this._pops.some((sprite) => sprite.visible);
    this._pops.forEach((sprite, index) => {
      const share = (nowS - (this._popping.get(index) ?? -Infinity)) / POP_S;
      sprite.visible = share < 1;
      if (!sprite.visible) {
        this._popping.delete(index);
        return;
      }
      const [x, z] = this._places[index];
      // Slowing as it rises.
      const risen = 1 - (1 - share) ** 3;
      sprite.position.set(x, POP_FROM_CM + risen * (POP_TO_CM - POP_FROM_CM), z);
      const size = Math.max(this._stars[index].size_cm, POP_LEAST_CM) * (0.6 + 0.4 * risen);
      sprite.scale.set(size, size, 1);
      sprite.material.opacity = Math.min(1, (1 - share) / (1 - POP_FADES_AT));
    });
    // Once more after the last goes, to draw the view without it.
    return wasPopping || this._popping.size > 0;
  }

  // Lays each star not collected on the mat; the others have no size.
  _layOut() {
    const { position } = this._lying.geometry.attributes;
    let vertex = 0;
    this._stars.forEach((star, index) => {
      const [x, z] = this._places[index];
      const radius = this._collected?.includes(index) ? 0 : star.size_cm / 2;
      position.setXYZ(vertex++, x, LYING_CM, z);
      for (let side = 0; side < DISC_SIDES; side++) {
        const [right, up] = onDisc(side);
        position.setXYZ(vertex++, x + radius * right, LYING_CM, z - radius * up);
      }
    });
    position.needsUpdate = true;
  }
}

// Returns the corner before side `side` of a disc of radius 1, `[right, up]`.
function onDisc(side) {
  const angle = (2 * Math.PI * side) / DISC_SIDES;
  return [Math.cos(angle), Math.sin(angle)];
}

// Returns the geometry of `count` discs lying flat, facing up, each with
// the whole picture on it, for `Stars._layOut` to place: a middle, then
// its corners.
function discsGeometry(count) {
  const perDisc = DISC_SIDES + 1;
  const uvs = [];
  const corners = [];
  for (let disc = 0; disc < count; disc++) {
    const middle = disc * perDisc;
    uvs.push(0.5, 0.5);
    for (let side = 0; side < DISC_SIDES; side++) {
      const [right, up] = onDisc(side);
      // Just inside the picture's disc, whose edge is blurred.
      uvs.push(0.5 + 0.49 * right, 0.5 + 0.49 * up);
      corners.push(middle, middle + 1 + side, middle + 1 + ((side + 1) % DISC_SIDES));
    }
  }
  const vertices = count * perDisc;
  const normals = new Float32Array(3 * vertices);
  for (let vertex = 0; vertex < vertices; vertex++) normals[3 * vertex + 1] = 1;
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute('position', new THREE.BufferAttribute(new Float32Array(3 * vertices), 3));
  geometry.setAttribute('normal', new THREE.BufferAttribute(normals, 3));
  geometry.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(uvs), 2));
  geometry.setIndex(corners);
  return geometry;
}

// Returns a star's picture: a gold star and ring on a disc as wide as
// the picture, and nothing round it.
function starPicture(maxAnisotropy) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = PICTURE_PX;
  const context = canvas.getContext('2d');
  // The disc's middle is at 0, and its edge at 1.
  context.setTransform(PICTURE_PX / 2, 0, 0, PICTURE_PX / 2, PICTURE_PX / 2, PICTURE_PX / 2);
  context.fillStyle = COLOURS.disc;
  context.beginPath();
  context.arc(0, 0, 1, 0, 2 * Math.PI);
  context.fill();
  context.strokeStyle = COLOURS.star;
  context.lineWidth = 0.07;
  context.beginPath();
  context.arc(0, 0, 0.87, 0, 2 * Math.PI);
  context.stroke();
  context.fillStyle = COLOURS.star;
  context.beginPath();
  for (let corner = 0; corner < 10; corner++) {
    // From the top, its points and the corners between them by turns.
    const radius = corner % 2 ? 0.32 : 0.7;
    const angle = (corner * Math.PI) / 5;
    context.lineTo(radius * Math.sin(angle), -radius * Math.cos(angle));
  }
  context.closePath();
  context.fill();
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = maxAnisotropy;
  return texture;
}
