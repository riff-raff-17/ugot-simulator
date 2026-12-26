// The robot's screen and lights in the panel, from the `controller`
// event (view_server.py's module docstring): the screen as seen from the
// robot's left side, its front to the left, with a bar for each light
// strip round it, on the side of the controller the strip is on
// (ADR-0035). The emotions are this file's own drawings, not UBTECH's.

// How long each emotion plays once, in seconds: docs/robot-behaviour.md
// › Screen. `Controller` in controller.py ignores any other name.
const EMOTION_S = {
  WakeUp: 6.5,
  Smile: 3,
  Doubt: 2.5,
  Search: 3.5,
  Breathe: 6,
  Blink: 1,
  Resist: 2.5,
  Love: 3,
  Anger: 3,
  Proud: 2,
  Ticklish: 3,
  Weakness: 4,
  Sleep: 5.5,
  SleepCirculate: 2.5,
  Switch: 0.5,
};

// Breathing's period and flashing's, in seconds: docs/robot-behaviour.md
// › Lights.
const BREATH_S = 1;
const FLASH_S = 1 / 1.4;

// The screen's size, in cm along the robot and across it; and how many
// digits a line holds and how many lines fit: docs/robot-behaviour.md ›
// Screen.
const SCREEN_CM = { along: 5, across: 4 };
const LINE_DIGITS = 35;
const SCREEN_LINES = 12.75;

// The bezel round the screen, where the bars are, as a share of the
// canvas's width; and each bar's length, as a share of its side of the
// screen, and thickness, as a share of the bezel.
const BEZEL = 0.06;
const LONG_BAR = 0.55;
const SHORT_BAR = 0.35;
const BAR_THICKNESS = 0.4;

// An unlit strip's colour, which a lit one's is added to.
const UNLIT = [0x2a, 0x2d, 0x32];
const BEZEL_COLOUR = '#1c1e22';
const MENU_COLOUR = '#202329';
const FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif';

// The emotions' colours.
const EMOTION_BACKGROUND = '#0a1d3a';
const EYE = '#d6f1ff';
const GLOW = '#49b6ff';
const FLASH = 'rgba(190, 225, 255, ALPHA)';
// How long the pale flash an emotion starts with lasts, in seconds.
const FLASH_START_S = 0.25;

// Returns how bright a strip is with `effect`, `ageS` seconds after it
// started: 0 dark to 1 full.
function lightLevel(effect, ageS) {
  if (effect === 'breathing') return 0.5 - 0.5 * Math.cos((2 * Math.PI * ageS) / BREATH_S);
  if (effect === 'flashing') return (ageS % FLASH_S) < FLASH_S / 2 ? 1 : 0;
  return 1;
}

// Returns `colour`, '#rrggbb', at `level`, over an unlit strip, as
// '#rrggbb'.
function litColour(colour, level) {
  const channels = [1, 3, 5].map((i) => parseInt(colour.slice(i, i + 2), 16));
  return `#${channels
    .map((value, i) => Math.min(255, Math.round(UNLIT[i] + value * level)))
    .map((value) => value.toString(16).padStart(2, '0'))
    .join('')}`;
}

export class ScreenAndLights {
  // `canvas` is the panel's, as wide as the panel shows it; its height
  // is set to fit.
  constructor(canvas) {
    this.canvas = canvas;
    this._message = null;
    // The page's time, in seconds, the message arrived.
    this._receivedS = 0;
    // Whether the canvas needs drawing again, though nothing moves.
    this._changed = true;
    // The canvas's width, in CSS pixels, when last drawn.
    this._width = 0;
    // The rows `wrap` last returned, and the message and width they're for.
    this._rows = { message: null, width: 0, rows: [] };
  }

  // Takes a `controller` event's message, which arrived at the page's
  // time `nowS`, in seconds.
  set(message, nowS) {
    this._message = message;
    this._receivedS = nowS;
    this._changed = true;
  }

  // Returns each strip's colour at the page's time `nowS`, by side, as
  // '#rrggbb', lit or not; `null` before the first message.
  lightColours(nowS) {
    if (!this._message) return null;
    const { colours, effect, effect_age_s: ageS } = this._message.lights;
    const level = lightLevel(effect, ageS + nowS - this._receivedS);
    return Object.fromEntries(
      Object.entries(colours).map(([side, colour]) => [side, litColour(colour, level)]),
    );
  }

  // Returns the screen's background colour, '#rrggbb', while one shows;
  // otherwise `null`.
  background() {
    return this._message?.screen.background ?? null;
  }

  // Draws the screen and the bars at the page's time `nowS`, if
  // anything has changed or moves.
  draw(nowS) {
    const width = this.canvas.clientWidth;
    if (width === 0 || !this._message) return;
    const emotion = this._emotionAt(nowS);
    const moving = emotion !== null || this._message.lights.effect !== 'steady';
    if (!this._changed && !moving && width === this._width) return;
    // An emotion's last picture is drawn over once it ends.
    this._changed = emotion !== null;
    const bezel = BEZEL * width;
    const screen = { x: bezel, y: bezel, width: width - 2 * bezel };
    screen.height = (screen.width * SCREEN_CM.across) / SCREEN_CM.along;
    const height = screen.height + 2 * bezel;
    if (width !== this._width) {
      this._width = width;
      const ratio = window.devicePixelRatio || 1;
      this.canvas.style.height = `${height}px`;
      this.canvas.width = Math.round(width * ratio);
      this.canvas.height = Math.round(height * ratio);
    }
    const context = this.canvas.getContext('2d');
    const scale = this.canvas.width / width;
    context.setTransform(scale, 0, 0, scale, 0, 0);

    context.fillStyle = BEZEL_COLOUR;
    roundedRect(context, 0, 0, width, height, bezel);
    context.fill();
    this._drawBars(context, screen, bezel, nowS);

    context.save();
    context.beginPath();
    context.rect(screen.x, screen.y, screen.width, screen.height);
    context.clip();
    context.translate(screen.x, screen.y);
    if (emotion) {
      drawEmotion(context, screen.width, screen.height, emotion.name, emotion.t);
    } else {
      this._drawScreen(context, screen.width, screen.height);
    }
    context.restore();
  }

  // Returns the emotion showing at `nowS`, `{ name, t }`, `t` seconds
  // into it, or `null` for none.
  _emotionAt(nowS) {
    const emotion = this._message.screen.emotion;
    if (!emotion) return null;
    const lasts = EMOTION_S[emotion.name];
    const ageS = emotion.age_s + nowS - this._receivedS;
    if (lasts === undefined) return null;
    if (emotion.loop) return { name: emotion.name, t: ageS % lasts };
    return ageS < lasts ? { name: emotion.name, t: ageS } : null;
  }

  // The bars, by side as seen from the robot's left: its right is up,
  // its front to the left.
  _drawBars(context, screen, bezel, nowS) {
    const colours = this.lightColours(nowS);
    const thickness = BAR_THICKNESS * bezel;
    const middle = (bezel - thickness) / 2;
    const long = LONG_BAR * screen.width;
    const short = SHORT_BAR * screen.height;
    const bars = {
      right: [screen.x + (screen.width - long) / 2, middle, long, thickness],
      left: [screen.x + (screen.width - long) / 2, screen.y + screen.height + middle, long, thickness],
      front: [middle, screen.y + (screen.height - short) / 2, thickness, short],
      back: [screen.x + screen.width + middle, screen.y + (screen.height - short) / 2, thickness, short],
    };
    for (const [side, [x, y, w, h]] of Object.entries(bars)) {
      const colour = colours[side];
      context.save();
      context.fillStyle = colour;
      context.shadowColor = colour;
      context.shadowBlur = thickness * 1.5;
      roundedRect(context, x, y, w, h, thickness / 2);
      context.fill();
      context.restore();
    }
  }

  // The menu's stand-in, or the text on its background.
  _drawScreen(context, width, height) {
    const { menu, lines, background } = this._message.screen;
    context.fillStyle = menu ? MENU_COLOUR : (background ?? '#000000');
    context.fillRect(0, 0, width, height);
    if (menu) {
      context.fillStyle = 'rgba(255, 255, 255, 0.35)';
      context.font = `${Math.round(height / 7)}px ${FONT}`;
      context.textAlign = 'center';
      context.textBaseline = 'middle';
      context.fillText('Menu', width / 2, height / 2);
      return;
    }
    // A font sized so a line holds `LINE_DIGITS` digits.
    context.font = `100px ${FONT}`;
    const digitsWidth = context.measureText('0'.repeat(LINE_DIGITS)).width;
    const size = (100 * width) / digitsWidth;
    context.font = `${size}px ${FONT}`;
    context.textAlign = 'left';
    context.textBaseline = 'top';
    const cached = this._rows;
    if (cached.message !== this._message || cached.width !== width) {
      this._rows = { message: this._message, width, rows: wrap(context, lines, width) };
    }
    const { rows } = this._rows;
    const lineHeight = height / SCREEN_LINES;
    // Past the screen's foot, the newest row is at the bottom.
    const top = Math.min(0, height - rows.length * lineHeight);
    rows.forEach((row, i) => {
      const y = top + i * lineHeight + (lineHeight - size) / 2;
      if (y + lineHeight < 0) return;
      for (const { text, colour, x } of row) {
        context.fillStyle = colour;
        context.fillText(text, x, y);
      }
    });
  }
}

// Returns `lines`, each a list of runs `{ text, colour }`, broken into
// rows of `width` at any character, as the robot breaks a long line;
// each row a list of `{ text, colour, x }`. A last line left empty by a
// new line makes no row.
function wrap(context, lines, width) {
  const rows = [];
  const shown = lines.at(-1)?.length === 0 ? lines.slice(0, -1) : lines;
  for (const line of shown) {
    let row = [];
    let x = 0;
    for (const { text, colour } of line) {
      const runWidth = context.measureText(text).width;
      if (x + runWidth <= width) {
        row.push({ text, colour, x });
        x += runWidth;
        continue;
      }
      let piece = '';
      let pieceX = x;
      for (const character of text) {
        const advance = context.measureText(character).width;
        if (x + advance > width && x > 0) {
          if (piece) row.push({ text: piece, colour, x: pieceX });
          rows.push(row);
          [row, piece, x, pieceX] = [[], '', 0, 0];
        }
        piece += character;
        x += advance;
      }
      if (piece) row.push({ text: piece, colour, x: pieceX });
    }
    rows.push(row);
  }
  return rows;
}

function roundedRect(context, x, y, width, height, radius) {
  context.beginPath();
  context.roundRect(x, y, width, height, radius);
}

// Draws emotion `name`, `t` seconds in, on a screen `width` by `height`.
// Upright for someone behind the robot, as on the robot: turned a quarter
// turn, its top to the robot's front, the screen's left here.
function drawEmotion(context, width, height, name, t) {
  context.fillStyle = EMOTION_BACKGROUND;
  context.fillRect(0, 0, width, height);
  context.save();
  context.translate(width / 2, height / 2);
  context.rotate(-Math.PI / 2);
  // Now `height` across and `width` down, centred on the origin.
  const face = new Face(context, height, width);
  EMOTION_DRAWINGS[name](face, t, EMOTION_S[name]);
  context.restore();
  const flashS = name === 'Switch' ? EMOTION_S.Switch : FLASH_START_S;
  if (t < flashS) {
    context.fillStyle = FLASH.replace('ALPHA', String(0.8 * (1 - t / flashS)));
    context.fillRect(0, 0, width, height);
  }
}

// Each emotion's drawing, roughly as the robot's (docs/robot-behaviour.md
// › Screen): given a `Face`, the time into it, and how long it lasts,
// all in seconds.
const EMOTION_DRAWINGS = {
  WakeUp(face, t) {
    // Opening, a blink, then looking round.
    let open = Math.min(t / 1.5, 1);
    if (t > 3 && t < 3.4) open = blink((t - 3) / 0.4);
    const look = t > 4 ? 0.35 * Math.sin((t - 4) * 2.5) : 0;
    face.eyes({ open, lookX: look });
  },
  Smile(face) {
    face.eyes({ shape: 'arch' });
  },
  Doubt(face) {
    face.eyes({ open: [1, 0.55], tilt: 0.15 });
    face.mark('?', 0.36, -0.32);
  },
  Search(face, t, lasts) {
    face.eyes({ lookX: 0.5 * Math.sin((3 * Math.PI * t) / lasts) });
  },
  Breathe(face, t, lasts) {
    face.eyes({ alpha: 0.35 + 0.65 * (0.5 + 0.5 * Math.cos((2 * Math.PI * t) / lasts)) });
  },
  Blink(face, t, lasts) {
    face.eyes({ open: blink(t / lasts) });
  },
  Resist(face, t) {
    face.eyes({ shape: 'slit', lookX: -0.4 + 0.06 * Math.sin(t * 14), tilt: 0.3 });
  },
  Love(face, t) {
    face.eyes({ shape: 'heart', scale: 1 + 0.08 * Math.sin(t * 8) });
    for (const [x, start] of [[-0.3, 0], [0.05, 0.9], [0.32, 1.7]]) {
      const rise = ((t + start) % 2.2) / 2.2;
      face.heart(x, 0.4 - 0.75 * rise, 0.1, 1 - rise);
    }
  },
  Anger(face, t) {
    face.eyes({ shape: 'flat', lookX: 0.03 * Math.sin(t * 30) });
    face.angerMark(0.34, -0.3);
  },
  Proud(face) {
    face.eyes({ lookY: -0.3 });
    face.arc(-0.33);
  },
  Ticklish(face, t) {
    face.eyes({ shape: 'squint', lookY: 0.05 * Math.sin(t * 16) });
  },
  Weakness(face, t, lasts) {
    face.eyes({ open: 0.45, lookY: 0.15 + 0.1 * (t / lasts), alpha: 0.6 });
  },
  Sleep(face, t, lasts) {
    face.eyes({ open: Math.max(1 - t / (0.8 * lasts), 0.06) });
  },
  SleepCirculate(face, t, lasts) {
    const rise = t / lasts;
    face.mark('z', -0.1 + 0.2 * rise, 0.25 - 0.5 * rise, 1 - rise, 0.5 + 0.5 * rise);
  },
  Switch() {},
};

// How open an eye is, `share` through one blink: shut halfway.
function blink(share) {
  return Math.abs(1 - 2 * Math.min(Math.max(share, 0), 1));
}

// A pair of glowing eyes, and marks beside them, on a face `width` across
// and `height` down, centred on the origin. Places are shares of
// `width`, from the middle; down is +y.
class Face {
  constructor(context, width, height) {
    this._context = context;
    this._width = width;
    this._height = height;
    this._radius = 0.13 * width;
  }

  // `shape`: 'round' (opened to `open`, one share or one for each eye),
  // 'arch', 'slit', 'heart', 'flat' or 'squint'; `lookX` and `lookY`
  // move both eyes; `tilt` turns them, mirrored, in radians; `alpha`
  // fades them; `scale` sizes them.
  eyes({ shape = 'round', open = 1, lookX = 0, lookY = 0, tilt = 0, alpha = 1, scale = 1 } = {}) {
    const context = this._context;
    const w = this._width;
    const r = this._radius * scale;
    [-1, 1].forEach((side, i) => {
      context.save();
      context.globalAlpha = alpha;
      context.translate((side * 0.22 + lookX * 0.25) * w, (lookY * 0.25 - 0.05) * w);
      context.rotate(side * tilt);
      this._glow();
      const opened = Array.isArray(open) ? open[i] : open;
      if (shape === 'round') {
        context.beginPath();
        context.ellipse(0, 0, r, Math.max(r * opened, r * 0.08), 0, 0, 2 * Math.PI);
        context.fill();
      } else if (shape === 'arch') {
        context.beginPath();
        context.lineWidth = r * 0.45;
        context.lineCap = 'round';
        context.arc(0, r * 0.4, r * 0.8, Math.PI * 1.1, Math.PI * 1.9);
        context.stroke();
      } else if (shape === 'slit') {
        context.beginPath();
        context.ellipse(0, 0, r, r * 0.28, 0, 0, 2 * Math.PI);
        context.fill();
      } else if (shape === 'heart') {
        heartPath(context, 0, 0, r * 2.2);
        context.fill();
      } else if (shape === 'flat') {
        // Round, its top cut by a brow sloping down to the middle.
        const [outer, inner] = [-0.6 * r, 0];
        context.beginPath();
        context.arc(0, 0, r, 0, 2 * Math.PI);
        context.clip();
        context.beginPath();
        context.moveTo(-r, side < 0 ? outer : inner);
        context.lineTo(r, side < 0 ? inner : outer);
        context.lineTo(r, r);
        context.lineTo(-r, r);
        context.closePath();
        context.fill();
      } else if (shape === 'squint') {
        context.beginPath();
        context.lineWidth = r * 0.4;
        context.lineCap = 'round';
        context.lineJoin = 'round';
        context.moveTo(-side * r * 0.7, -r * 0.6);
        context.lineTo(side * r * 0.5, 0);
        context.lineTo(-side * r * 0.7, r * 0.6);
        context.stroke();
      }
      context.restore();
    });
  }

  // `text` at (`x`, `y`), faded to `alpha` and sized by `scale`.
  mark(text, x, y, alpha = 1, scale = 1) {
    const context = this._context;
    context.save();
    context.globalAlpha = Math.max(alpha, 0);
    this._glow();
    context.font = `bold ${Math.round(0.3 * this._width * scale)}px ${FONT}`;
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    context.fillText(text, x * this._width, y * this._width);
    context.restore();
  }

  // A small heart at (`x`, `y`), `size` across, faded to `alpha`.
  heart(x, y, size, alpha) {
    const context = this._context;
    context.save();
    context.globalAlpha = Math.max(alpha, 0);
    this._glow();
    context.fillStyle = '#ff8fb8';
    heartPath(context, x * this._width, y * this._width, size * this._width);
    context.fill();
    context.restore();
  }

  // An arc above the eyes, at `y`.
  arc(y) {
    const context = this._context;
    const w = this._width;
    context.save();
    this._glow();
    context.beginPath();
    context.lineWidth = 0.03 * w;
    context.lineCap = 'round';
    context.arc(0, y * w + 0.3 * w, 0.38 * w, Math.PI * 1.25, Math.PI * 1.75);
    context.stroke();
    context.restore();
  }

  // Four short strokes round a gap, in red, at (`x`, `y`).
  angerMark(x, y) {
    const context = this._context;
    const w = this._width;
    const size = 0.05 * w;
    context.save();
    context.translate(x * w, y * w);
    context.strokeStyle = '#ff5a5a';
    context.shadowColor = '#ff5a5a';
    context.shadowBlur = size;
    context.lineWidth = size * 0.5;
    context.lineCap = 'round';
    for (let i = 0; i < 4; i++) {
      context.rotate(Math.PI / 2);
      context.beginPath();
      context.moveTo(size * 0.5, -size * 1.3);
      context.quadraticCurveTo(size * 0.5, -size * 0.5, size * 1.3, -size * 0.5);
      context.stroke();
    }
    context.restore();
  }

  _glow() {
    const context = this._context;
    context.fillStyle = EYE;
    context.strokeStyle = EYE;
    context.shadowColor = GLOW;
    context.shadowBlur = this._radius * 0.6;
  }
}

// A heart's path centred at (`x`, `y`), `size` across.
function heartPath(context, x, y, size) {
  const s = size / 2;
  context.beginPath();
  context.moveTo(x, y + s * 0.9);
  context.bezierCurveTo(x - s * 1.4, y - s * 0.1, x - s * 0.6, y - s * 1.2, x, y - s * 0.45);
  context.bezierCurveTo(x + s * 0.6, y - s * 1.2, x + s * 1.4, y - s * 0.1, x, y + s * 0.9);
  context.closePath();
}
