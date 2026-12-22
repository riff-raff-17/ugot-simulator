// What the robot plays, from the `audio` event (view_server.py's module
// docstring): a line in the panel naming it, with a bar for the time it
// has left, and on the 3D robot, rings spreading while it plays and a
// bubble: with the words while speech is heard, or a note and the
// sound's or tone's name (ADR-0037). The view plays nothing: the
// robot's sounds are UBTECH's.

import * as THREE from 'three';

// `play_tone`'s beats, by how a tone's name ends.
const BEATS = { '1-8': '⅛', '1-4': '¼', '1-2': '½', 2: '2' };
// Before a sound's or tone's name in its bubble, so it isn't read as
// speech.
const NOTE = '♪';

// The rings, flat at the top of the robot's body: how many spread at
// once, how long each takes to spread, in seconds, and how far, in cm,
// out from the robot's outline turned any way; their width, as a share
// of their radius, and their colour.
const RINGS = 3;
const RING_S = 1.2;
const RING_SPREAD_CM = 20;
const RING_WIDTH = 0.06;
const RING_COLOUR = 0x49b6ff;

// The bubble: how far its bottom is above the robot's top, in cm; its
// canvas's line height, padding, widest line and tail height, in pixels;
// a line's height as a share of the view's; and the most lines it shows.
const BUBBLE_ABOVE_CM = 12;
const BUBBLE_LINE_PX = 40;
const BUBBLE_PAD_PX = 16;
const BUBBLE_WIDEST_PX = 420;
const BUBBLE_TAIL_PX = 18;
const BUBBLE_LINE_SHARE = 0.035;
const BUBBLE_LINES = 3;
const BUBBLE_FONT = `500 ${Math.round(BUBBLE_LINE_PX * 0.7)}px system-ui, sans-serif`;

export class Sound {
  constructor() {
    this._message = null;
    // The page's time, in seconds, the message arrived.
    this._receivedS = 0;
  }

  // Takes an `audio` event's message, which arrived at the page's time
  // `nowS`, in seconds.
  set(message, nowS) {
    this._message = message;
    this._receivedS = nowS;
  }

  // Returns what plays at the page's time `nowS`, `{ kind, name, heard,
  // ageS, left }`, `left` the share of its length still to play, from 1
  // to 0; or `null` for nothing.
  at(nowS) {
    const playing = this._message?.playing;
    if (!playing) return null;
    const ageS = playing.age_s + nowS - this._receivedS;
    if (ageS >= playing.length_s) return null;
    return {
      kind: playing.kind,
      name: playing.name,
      heard: ageS >= playing.heard_after_s,
      ageS,
      left: 1 - ageS / playing.length_s,
    };
  }
}

// Returns how the panel names `playing`, as `Sound.at` returns it.
export function soundLabel(playing) {
  if (playing.kind === 'speech') return `Saying “${playing.name}”`;
  if (playing.kind === 'tone') {
    const { note, beat } = toneParts(playing.name);
    return `Tone ${note}, ${beat} beat${beat === BEATS[2] ? 's' : ''}`;
  }
  return `Sound “${playing.name}”`;
}

// Returns what the bubble over the robot shows for `playing`, as
// `Sound.at` returns it.
function bubbleText(playing) {
  if (playing.kind === 'speech') return playing.name;
  if (playing.kind === 'tone') {
    const { note, beat } = toneParts(playing.name);
    return `${NOTE} ${note} ${beat}`;
  }
  return `${NOTE} ${playing.name}`;
}

// Returns a tone's note and its beat as `BEATS` writes it, from its
// name, `NOTE-BEAT`.
function toneParts(name) {
  const [note, ...rest] = name.split('-');
  const beat = rest.join('-');
  return { note, beat: BEATS[beat] ?? beat };
}

// The rings and the bubble, over the robot. `object` goes in the
// robot's object, so it moves with the robot and is hidden with it.
export class SoundMarks {
  constructor() {
    this.object = new THREE.Group();
    // A ring of radius 1, flat, which each ring scales to its radius.
    this._ringGeometry = new THREE.RingGeometry(1 - RING_WIDTH, 1, 64).rotateX(-Math.PI / 2);
    this._rings = Array.from({ length: RINGS }, () => {
      const ring = new THREE.Mesh(
        this._ringGeometry,
        new THREE.MeshBasicMaterial({
          color: RING_COLOUR,
          transparent: true,
          depthWrite: false,
          side: THREE.DoubleSide,
        }),
      );
      ring.visible = false;
      this.object.add(ring);
      return ring;
    });
    this._bubble = null;
    // The text `_bubble` shows.
    this._text = null;
    // How high the bubble's bottom is, in cm.
    this._bubbleCm = 0;
    this._reachCm = 0;
  }

  // Places the marks on a robot of `shape`, the `arena` event's `robot`,
  // which reaches `robotHeight` cm high: the rings round its body, and the
  // bubble above all of it, its arm too.
  setShape(shape, robotHeight) {
    this._bubbleCm = robotHeight + BUBBLE_ABOVE_CM;
    // How far the robot reaches from its centre, in cm, turned any way.
    this._reachCm = Math.hypot(shape.length_cm, shape.width_cm) / 2;
    for (const ring of this._rings) ring.position.y = shape.height_cm;
    if (this._bubble) this._bubble.position.y = this._bubbleCm;
  }

  // Shows `playing`, as `Sound.at` returns it; returns whether the
  // bubble shows.
  update(playing) {
    const sounding = playing !== null && playing.heard;
    this._rings.forEach((ring, i) => {
      ring.visible = sounding;
      if (!sounding) return;
      const t = ((playing.ageS / RING_S) + i / RINGS) % 1;
      const radius = this._reachCm + RING_SPREAD_CM * t;
      ring.scale.set(radius, 1, radius);
      ring.material.opacity = 0.8 * (1 - t);
    });
    const text = sounding ? bubbleText(playing) : null;
    if (text !== null && text !== this._text) this._showBubble(text);
    if (this._bubble) this._bubble.visible = text !== null;
    return text !== null;
  }

  // Frees the GPU memory the marks hold.
  dispose() {
    for (const ring of this._rings) ring.material.dispose();
    this._ringGeometry.dispose();
    this._disposeBubble();
  }

  _showBubble(text) {
    this._disposeBubble();
    this._text = text;
    const canvas = bubbleCanvas(text);
    const texture = new THREE.CanvasTexture(canvas);
    texture.colorSpace = THREE.SRGBColorSpace;
    const bubble = new THREE.Sprite(
      new THREE.SpriteMaterial({ map: texture, sizeAttenuation: false, depthTest: false }),
    );
    // A share of the view's height per canvas pixel.
    const share = BUBBLE_LINE_SHARE / BUBBLE_LINE_PX;
    const reach = this._reachCm;
    // As looks.js's `nameTag` is sized: with `sizeAttenuation` off,
    // a sprite's scale is a share of the view through a perspective
    // camera, from its field of view, and in centimetres through an
    // orthographic one. A bubble that can't be sized hides rather than
    // stop the view drawing.
    bubble.onBeforeRender = (renderer, scene, camera) => {
      try {
        const scale = camera.isOrthographicCamera
          ? (share * canvas.height * (camera.top - camera.bottom)) / camera.zoom
          : 2 * share * canvas.height * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
        bubble.scale.set((scale * canvas.width) / canvas.height, scale, 1);
        // Its tail's tip at its position, or lower where its top would
        // be cut off by the view's; seen from straight above, up the
        // screen from the robot's centre, clear of the robot.
        const below = camera.isOrthographicCamera
          ? -reach / scale
          : shareAbove(bubble, camera, share * canvas.height);
        bubble.center.set(0.5, below);
        bubble.updateMatrixWorld();
      } catch (error) {
        bubble.visible = false;
        console.warn('The sound\'s bubble could not be drawn, so it is hidden.', error);
      }
    };
    bubble.position.y = this._bubbleCm;
    // Drawn after the scene, so nothing drawn later covers it.
    bubble.renderOrder = 2;
    this._bubble = bubble;
    this.object.add(bubble);
  }

  _disposeBubble() {
    if (!this._bubble) return;
    this.object.remove(this._bubble);
    this._bubble.material.map.dispose();
    this._bubble.material.dispose();
    this._bubble = null;
    this._text = null;
  }
}

// Returns how much of `bubble` would be above the top of what `camera`, a
// perspective one, shows, with its bottom at its position, as a share of
// its height. That height is `height`, a share of the view's.
function shareAbove(bubble, camera, height) {
  const { y } = new THREE.Vector3().setFromMatrixPosition(bubble.matrixWorld).project(camera);
  // From -1 to 1 up the view, as a share of its height.
  const bottom = (y + 1) / 2;
  return Math.max(0, (bottom + height - 1) / height);
}

// Returns a canvas with a bubble showing `text`, with its tail
// at the middle of its bottom edge.
function bubbleCanvas(text) {
  const measure = document.createElement('canvas').getContext('2d');
  measure.font = BUBBLE_FONT;
  const lines = wrap(measure, text, BUBBLE_WIDEST_PX);
  const textWidth = Math.max(...lines.map((line) => measure.measureText(line).width));
  const canvas = document.createElement('canvas');
  canvas.width = Math.ceil(Math.max(textWidth, BUBBLE_LINE_PX) + 2 * BUBBLE_PAD_PX);
  canvas.height = lines.length * BUBBLE_LINE_PX + 2 * BUBBLE_PAD_PX + BUBBLE_TAIL_PX;
  const context = canvas.getContext('2d');
  const boxHeight = canvas.height - BUBBLE_TAIL_PX;
  const middle = canvas.width / 2;
  context.fillStyle = 'rgba(255, 255, 255, 0.95)';
  context.strokeStyle = '#1f2933';
  context.lineWidth = 3;
  context.beginPath();
  context.roundRect(2, 2, canvas.width - 4, boxHeight - 4, 14);
  context.moveTo(middle - BUBBLE_TAIL_PX, boxHeight - 2);
  context.lineTo(middle, canvas.height - 2);
  context.lineTo(middle + BUBBLE_TAIL_PX * 0.4, boxHeight - 2);
  context.fill();
  context.stroke();
  // The tail's join with the box, drawn over the box's edge.
  context.fillRect(middle - BUBBLE_TAIL_PX + 2, boxHeight - 6, BUBBLE_TAIL_PX * 1.4 - 4, 6);
  context.fillStyle = '#1f2933';
  context.font = BUBBLE_FONT;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  lines.forEach((line, i) => {
    context.fillText(line, middle, BUBBLE_PAD_PX + (i + 0.5) * BUBBLE_LINE_PX);
  });
  return canvas;
}

// Returns `text` in lines no wider than `width` in `context`'s font:
// broken between words, or inside a word too wide for a line, as text
// without spaces is; at most `BUBBLE_LINES`, the last ending in "…" if
// any are left out.
function wrap(context, text, width) {
  const fits = (text) => context.measureText(text).width <= width;
  const lines = [];
  let line = '';
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const joined = line ? `${line} ${word}` : word;
    if (fits(joined)) {
      line = joined;
      continue;
    }
    if (line) lines.push(line);
    line = '';
    for (const character of word) {
      if (line && !fits(line + character)) {
        lines.push(line);
        line = '';
      }
      line += character;
    }
  }
  if (line) lines.push(line);
  if (lines.length <= BUBBLE_LINES) return lines.length ? lines : [''];
  const shown = lines.slice(0, BUBBLE_LINES);
  let last = shown[BUBBLE_LINES - 1];
  while (last && !fits(`${last}…`)) last = last.slice(0, -1);
  shown[BUBBLE_LINES - 1] = `${last}…`;
  return shown;
}
