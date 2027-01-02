// The arena's editor: the view's editing mode, from above (ADR-0026).
//
// It edits a draft of the arena in its file's form (docs/arenas.md), so
// a curve stays a curve. Each change is sent to the view server's
// `/arena/check`, one at a time, the newest change next; its answer
// lists the problems, and has the arena as the `arena` event sends it,
// curves made into points, which the 3D view draws, unless
// `ViewServer.check` gives none: the 3D view then keeps the arena it
// drew last. Its boxes, props, cards and stars are moved to where the
// draft has them without waiting for the answer (`View.placeThings`), so
// a dragged one keeps up with its outline; tracks wait, as drawing one
// again draws the whole mat's picture. The rules are the simulator's
// alone: nothing here decides what's a problem. Saving sends the draft to
// `/arena` (view_server.py's module docstring has both).
//
// The 3D view shows the arena; a canvas over it shows the editor's
// handles, outlines, cards' tiles and problems, in arena centimetres
// turned into pixels by `View.screenPoint`.

import {
  MAT_LINE_STEP_CM, gestureName, pictureImage, textName,
} from './arena.js';
import { CardChooser, cardPictureUrl, setPicture } from './card-chooser.js';

// The mat's grid that positions snap to, in cm: half its finest lines.
const GRID_CM = MAT_LINE_STEP_CM / 2;
// How near, in pixels, the pointer or an edge must come to snap to
// something, or to take hold of it.
const SNAP_PX = 8;
const HIT_PX = 8;
// The size, in pixels, of a handle and of a track's point.
const HANDLE_PX = 5;
// A card's tile on the floor plan, its picture with its name under it, or
// its name alone, in pixels: the picture's side; the name's height and
// font, the room beside it, and the widest it can be, which has to fit
// "right arm out" in each system's font, as cut short it could be "right
// arm up"; how far the tile is behind a card on a wall, and from another
// tile; and the room kept free round the arena, where the tile of a card
// on a wall fits.
const PICTURE_PX = 44;
const NAME_PX = 14;
const NAME_FONT = '600 10px system-ui, sans-serif';
const NAME_MARGIN_PX = 3;
const NAME_MOST_PX = 68;
const TILE_GAP_PX = 5;
const TILES_APART_PX = 4;
const TILE_ROOM_PX = TILE_GAP_PX + NAME_MOST_PX + 2 * NAME_MARGIN_PX + 1;
// How long a card's arrow is, in pixels, and how far behind a card in the
// open its tile is: past the arrow of one back to back with it.
const CARD_ARROW_PX = 14;
const TILE_OPEN_GAP_PX = CARD_ARROW_PX + 2;
// A box clicked rather than dragged: its sides and height, in cm.
const NEW_BOX_CM = 20;
// The least a size typed can be, in cm, and a text card's capitals.
const LEAST_CM = 1;
const LEAST_TEXT_CM = 0.5;
// How far from a wall, in cm, a new card stands against it.
const CARD_TO_WALL_CM = 15;
// How near, in cm, a thing's side is to an edge when it stands against
// it: more than `middleAgainst` and `filling` leave between them.
const AGAINST_CM = 0.005;
// How far past an edge, in cm, a thing that touches it can seem to be, as
// adding up positions isn't exact: no more than arena.py's `SAME_CM`.
const INEXACT_CM = 1e-6;
// How far apart, in pixels, the pointer must move for a press to be a
// drag rather than a click.
const DRAG_PX = 3;
// A curve's turn, dragged, in steps of degrees.
const TURN_STEP_DEG = 5;
// A curve drawn here while the simulator hasn't yet answered with its
// points: degrees per straight piece. Only for drawing it until then.
const ROUGH_CURVE_STEP_DEG = 5;

// What can be chosen together, by its field in an arena file. A track
// is chosen whole, never one of its points.
const GROUPED = ['obstacles', 'props', 'cards', 'stars', 'tracks', 'start'];
// The lists in an arena file, any of which it can leave out.
const LISTS = ['obstacles', 'props', 'tracks', 'cards', 'stars'];

const COLOURS = {
  selected: '#1f6fd6',
  problem: '#d93025',
  point: '#ffffff',
  pointEdge: '#1f2933',
  start: '#14b8a6',
  preview: 'rgba(31, 111, 214, 0.8)',
  label: 'rgba(31, 41, 51, 0.85)',
  tile: '#ffffff',
  tileEdge: '#8a94a0',
};

// Which way a card faces, `facing_deg`, in a student's words.
const FACINGS = [[0, 'Up (0°)'], [90, 'Left (90°)'], [180, 'Down (180°)'], [270, 'Right (270°)']];

// What a card can show, by the name `cardPicture` gives it, in a
// student's words; and every key an arena file gives one of them with,
// as arena_file.py's `_card` reads them.
const CARD_PICTURES = [
  ['tag', 'AprilTag'], ['face', 'Face'], ['hand', 'Hand'], ['body', 'Body'], ['text', 'Text'],
];
const CARD_PICTURE_KEYS = [
  'tag_id', 'tag_cm', 'face', 'emotion', 'mask', 'face_cm', 'hand', 'body', 'body_cm',
  'text', 'text_cm',
];
// Of what a card can show, what's chosen by picture too, in `CardChooser`.
const CHOSEN_BY_PICTURE = ['face', 'hand', 'body'];
// What a new text card says.
const NEW_TEXT = ['Start'];

// Returns what a card in an arena file shows: 'face', 'hand', 'body',
// 'text' or 'tag'.
function cardPicture(card) {
  if ('face' in card) return 'face';
  if ('text' in card) return 'text';
  if ('body' in card) return 'body';
  return 'hand' in card ? 'hand' : 'tag';
}

// Returns a card's name on the floor plan. A pose and a text say what
// they are; a gesture can be a digit alone.
function cardName(card) {
  const shows = cardPicture(card);
  if (shows === 'face') return `Face ${card.face}`;
  if (shows === 'text') return textName(card.text);
  if (shows === 'body') return card.body;
  return shows === 'hand' ? `Hand ${gestureName(card.hand)}` : `ID ${card.tag_id}`;
}

// Returns `text`, cut short with an ellipsis if it's wider than `most`
// pixels in `context`'s font, and its width.
function fitted(context, text, most) {
  let shown = text;
  let { width } = context.measureText(shown);
  for (let kept = text.length - 1; width > most && kept > 0; kept--) {
    shown = `${text.slice(0, kept).trimEnd()}…`;
    ({ width } = context.measureText(shown));
  }
  return { text: shown, width };
}

// Returns what's typed in a text card's box, `typed`, as lines a text
// card can have (arena.py's `Text`), by `rules`: characters it has no
// advance for dropped, each line cut to the most characters and
// trimmed, empty lines left out, and lines past the most left out too.
function textLines(typed, rules) {
  return typed.split('\n')
    .map((line) => [...line].filter((c) => c in rules.text_advances).join('')
      .slice(0, rules.most_line_characters).trim())
    .filter((line) => line !== '')
    .slice(0, rules.most_text_lines);
}

// The tools that add a whole thing at once. Each goes back to Select once
// it has and Shift isn't held, to change or move the thing by; walls and
// tracks are drawn on from.
const ADDS_ONE = ['box', 'prop', 'card', 'star'];
// What a tool does that trying it wouldn't show, or how to use one that
// has nothing to set (`_showMiddle`).
const HINTS = {
  select: 'Click something to change it or drag it to move it. Drag across the floor '
    + 'to choose several things.',
  box: 'Click to place a box or drag to draw your own size. Hold Shift to add more '
    + 'than one.',
  wall: 'Click where you want each corner. Press Enter when you\'re done.',
  prop: 'Hold Shift to add more than one.',
  card: 'Press R to turn a card after you place it. Hold Shift to add more than one.',
  track: 'Click to add points. Press Enter when you\'re done. Finish on the first '
    + 'point to make a loop.',
  star: 'The robot has to drive over the whole star to collect it. Programs can\'t '
    + 'sense stars. Hold Shift to add more than one.',
};

const ids = ['editor', 'editor-overlay', 'editor-file', 'editor-prop-options',
  'editor-prop-shape', 'editor-prop-colour', 'editor-track-options', 'editor-curve',
  'editor-hint', 'editor-middle', 'editor-arena', 'editor-chosen',
  'editor-selected-title', 'editor-selected', 'editor-width',
  'editor-depth', 'editor-wall-height', 'editor-undo', 'editor-redo', 'editor-empty',
  'editor-problems', 'editor-default-note', 'editor-save-as-row', 'editor-name',
  'editor-save', 'editor-save-as', 'editor-save-new', 'editor-done',
  'editor-save-status', 'editor-leave-check', 'editor-leave-message', 'editor-leave',
  'editor-stay', 'editor-pictures-shown', 'editor-fit'];

// Returns `value` rounded to `places` decimal places.
function rounded(value, places = 2) {
  const scale = 10 ** places;
  return Math.round(value * scale) / scale;
}

// Returns the middle, in cm, of a thing `size` across that stands against
// `edge` with its low side, for a `side` of -1, or its high one, for 1: to
// 0.001 cm, and short of the edge where that isn't exact, as for a text
// card's width.
function middleAgainst(edge, side, size) {
  const exact = edge - (side * size) / 2;
  const middle = rounded(exact, 3);
  return (middle - exact) * side > INEXACT_CM ? rounded(middle - side * 0.001, 3) : middle;
}

// Returns the middle and size, in cm, of a box that fills the floor from
// `low` to `high`: each to 0.001 cm, and past neither where that isn't
// exact. Requires `high` over `low`.
function filling(low, high) {
  const middle = rounded((low + high) / 2, 3);
  let size = rounded(high - low, 3);
  while (middle - size / 2 < low - INEXACT_CM || middle + size / 2 > high + INEXACT_CM) {
    size = rounded(size - 0.001, 3);
  }
  return { middle, size };
}

// Returns the point `[x, y]` moved by `dx` and `dy` cm.
function movedPoint([x, y], dx, dy) {
  return [rounded(x + dx), rounded(y + dy)];
}

// Returns a track's `points`, as an arena file gives them, moved by `dx`
// and `dy` cm, its curves' centres with them.
function movedPoints(points, dx, dy) {
  return points.map((point) => (Array.isArray(point)
    ? movedPoint(point, dx, dy)
    : { ...point, centre: movedPoint(point.centre, dx, dy) }));
}

// Returns whether boxes `a` and `b`, as `Editor._footprint` returns one,
// overlap; touching doesn't count.
function boxesOverlap(a, b) {
  return Math.abs(a.x - b.x) < (a.w + b.w) / 2 - AGAINST_CM
    && Math.abs(a.y - b.y) < (a.d + b.d) / 2 - AGAINST_CM;
}

// Returns the number typed in `input`, kept between its `min` and `max`,
// which it requires; or `null` when there's none.
function typedNumber(input) {
  const value = Number(input.value);
  if (input.value === '' || !Number.isFinite(value)) return null;
  return Math.min(Math.max(value, Number(input.min)), Number(input.max));
}

function copy(value) {
  return JSON.parse(JSON.stringify(value));
}

// Returns the unit vector a heading in degrees points along, as arena.py's
// `Pose.forward`.
function forward(headingDeg) {
  const heading = (headingDeg * Math.PI) / 180;
  return [-Math.sin(heading), Math.cos(heading)];
}

function samePoint(a, b) {
  return a[0] === b[0] && a[1] === b[1];
}

// Returns the point on the segment from `a` to `b` nearest `p`, and how
// far it is from `p`.
function nearestOnSegment(p, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const lengthSquared = dx * dx + dy * dy;
  const t = lengthSquared === 0
    ? 0
    : Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lengthSquared));
  const point = [a[0] + t * dx, a[1] + t * dy];
  return { point, distance: Math.hypot(p[0] - point[0], p[1] - point[1]) };
}

// Returns `value` rounded to `places` decimal places as Python's `round`
// rounds a float: to the nearest, from its exact value, and a tie to
// even. Requires `value` finite and under 1e21 either way, where
// `toFixed` gives its exact digits.
function pythonRound(value, places) {
  const magnitude = Math.abs(value);
  const exact = magnitude.toFixed(100);
  const cut = exact.indexOf('.') + 1 + places;
  const kept = exact.slice(0, cut).replace(/\.$/, '');
  // `toFixed` takes a tie away from zero.
  const tie = /^50*$/.test(exact.slice(cut));
  const digits = tie && Number(kept.at(-1)) % 2 === 0 ? kept : magnitude.toFixed(places);
  return Math.sign(value) * Number(digits);
}

// Returns where a curve of track from `start`, round `centre`, turning
// `turnDeg`, ends, as arena.py's `arc_points` works out its last point,
// with `rules.curve_quarter_pieces` and `rules.point_decimals`; `null`
// for a curve it refuses. The same sums in the same order, so the same
// point, but where `Math.hypot`, `Math.atan2`, `Math.cos` or `Math.sin`
// differ from Python's in the last place and that changes the rounding.
export function curveEnd(start, centre, turnDeg, rules) {
  const turn = Math.abs(turnDeg);
  if (samePoint(start, centre) || !(turn > 0 && turn <= 360)) return null;
  if (turn === 360) return [...start];
  const [x, y] = centre;
  const radius = Math.hypot(start[0] - x, start[1] - y);
  const from = Math.atan2(start[1] - y, start[0] - x);
  const pieces = Math.ceil((turn / 90) * rules.curve_quarter_pieces);
  const angle = from + (turnDeg * (Math.PI / 180) * pieces) / pieces;
  return [
    pythonRound(x + radius * Math.cos(angle), rules.point_decimals),
    pythonRound(y + radius * Math.sin(angle), rules.point_decimals),
  ];
}

// Returns where each of a track's `points`, as an arena file gives them,
// ends: a straight point where it is, and a curve's end as `curveEnd`
// works it out, or `null` where it can't.
function trackEnds(points, rules) {
  const ends = [];
  for (const point of points) {
    const last = ends.at(-1);
    if (Array.isArray(point)) ends.push(point);
    else ends.push(last ? curveEnd(last, point.centre, point.turn_deg, rules) : null);
  }
  return ends;
}

// Returns `wanted`, the middles of things in a line, in ascending order,
// each as long as its number in `lengths`, moved so that none overlaps
// the next, by the least (its squares' sum), and so that all are between
// `low` and `high`, if they fit there.
function spreadLine(wanted, lengths, [low, high]) {
  // How far each is from the first when all touch.
  const touching = [];
  lengths.forEach((length, i) => {
    touching.push(i === 0 ? 0 : touching[i - 1] + (lengths[i - 1] + length) / 2);
  });
  // Less that, they need only never fall: where they would, those in a run
  // that does all take its mean.
  const runs = [];
  wanted.forEach((value, i) => {
    let run = { mean: value - touching[i], count: 1 };
    while (runs.length && runs.at(-1).mean > run.mean) {
      const { mean, count } = runs.pop();
      const total = count + run.count;
      run = { mean: (mean * count + run.mean * run.count) / total, count: total };
    }
    runs.push(run);
  });
  const least = low + lengths[0] / 2;
  const most = high - lengths.at(-1) / 2 - touching.at(-1);
  const within = (mean) => (least > most ? mean : Math.min(Math.max(mean, least), most));
  return runs.flatMap(({ mean, count }) => Array(count).fill(within(mean)))
    .map((value, i) => value + touching[i]);
}

// Returns the middles, `[x, y]`, of rectangles, each near its own in
// `wanted`, `{ x, y, size: [width, height], across }`, so that none covers
// another: moved along x if `across`, or else along y, among those beside
// it, within `bounds`, the `[low, high]` of x and of y, where a row fits
// there; and the few that still would, to the nearest free place.
export function spreadTiles(wanted, bounds) {
  const middles = wanted.map(({ x, y }) => [x, y]);
  // How far apart along `axis` the middles of `i` and `j` are when they
  // touch.
  const touching = (i, j, axis) => (wanted[i].size[axis] + wanted[j].size[axis]) / 2;
  for (const axis of [0, 1]) {
    // Rows along `axis`, of those that overlap the row's first the other
    // way.
    const other = 1 - axis;
    const rows = [];
    [...middles.keys()]
      .filter((i) => wanted[i].across === (axis === 0))
      .sort((a, b) => middles[a][other] - middles[b][other])
      .forEach((i) => {
        const first = rows.at(-1)?.[0];
        if (first === undefined
          || middles[i][other] - middles[first][other] >= touching(i, first, other)) {
          rows.push([]);
        }
        rows.at(-1).push(i);
      });
    for (const row of rows) {
      row.sort((a, b) => middles[a][axis] - middles[b][axis]);
      const spread = spreadLine(
        row.map((i) => middles[i][axis]), row.map((i) => wanted[i].size[axis]), bounds[axis],
      );
      row.forEach((i, at) => {
        middles[i][axis] = spread[at];
      });
    }
  }
  middles.forEach((middle, i) => {
    // How near each before it can be, `[x, y, dx, dy]`: touching, but for
    // rounding. Worked out once, as many places can be tried.
    const settled = middles.slice(0, i).map(
      ([x, y], o) => [x, y, touching(i, o, 0) - 1e-6, touching(i, o, 1) - 1e-6],
    );
    const isFree = ([x, y]) => settled.every(
      ([ox, oy, dx, dy]) => Math.abs(x - ox) > dx || Math.abs(y - oy) > dy,
    );
    // The nearest free place is level with it, or touches another, each
    // way. Tries those near first, as there can be many.
    for (let reach = 2 * Math.max(...wanted[i].size); !isFree(middle); reach *= 2) {
      const near = [...settled.keys()].filter((o) => [0, 1].every(
        (axis) => Math.abs(middles[o][axis] - middle[axis]) < reach,
      ));
      const [xs, ys] = [0, 1].map((axis) => [middle[axis], ...near.flatMap((o) => [
        middles[o][axis] - touching(i, o, axis), middles[o][axis] + touching(i, o, axis),
      ])]);
      let place = null;
      let nearest = Infinity;
      for (const x of xs) {
        for (const y of ys) {
          const distance = Math.hypot(x - middle[0], y - middle[1]);
          if (distance < nearest && isFree([x, y])) {
            place = [x, y];
            nearest = distance;
          }
        }
      }
      if (place) [middle[0], middle[1]] = place;
    }
  });
  return middles;
}

// The editing mode. Calls `onStop` once it has stopped.
export class Editor {
  constructor(view, onStop) {
    this._view = view;
    this._onStop = onStop;
    this._elements = Object.fromEntries(ids.map((id) => [id, document.getElementById(id)]));
    this._overlay = this._elements['editor-overlay'];
    this._chooser = new CardChooser(document.getElementById('card-chooser'));
    this.editing = false;
    this._tool = 'select';
    // What `_copy` or `_paste` last kept for `_paste`, or `null`. Not
    // `start`'s to clear, so things can be pasted into another arena.
    this._copied = null;
    // What the field with the focus read when it got it, or when it was
    // last kept or shown (`_isBeingTyped`).
    this._settledText = '';
    // Whether the 2D overlay needs redrawing, its last device pixel
    // ratio, and card images already watched for `load`.
    this._overlayDirty = false;
    this._overlayScale = 0;
    this._watchedImages = new WeakSet();
    this._listen();
  }

  _markOverlayDirty() {
    this._overlayDirty = true;
  }

  // Draws the 2D overlay if anything it shows has changed since the last
  // frame, or if the device pixel ratio changed.
  drawOverlay() {
    const scale = window.devicePixelRatio || 1;
    if (!this._overlayDirty && scale === this._overlayScale) return;
    this._overlayDirty = false;
    this._overlayScale = scale;
    this._drawOverlay(scale);
  }

  // Starts editing the arena in `message`, an `arena` event's.
  start(message) {
    this.editing = true;
    this._rules = message.editing;
    this._robot = message.robot;
    // The file's JSON as editing started from it, or as last saved: Save
    // sends it, and the server refuses to write over a file that no
    // longer holds it (`ViewServer.save`).
    this._base = message.file.value;
    this._draft = copy(message.file.value);
    // A file can leave out any of these lists (docs/arenas.md › The
    // file); the editor adds to them, and isn't changed by filling them
    // in.
    for (const key of LISTS) this._draft[key] ??= [];
    this._savedJson = JSON.stringify(this._draft);
    // The file the draft saves to, kept while editing, though another
    // page may have the simulator use another: the server then refuses
    // to save over that one, and the student saves as a new file.
    this._fileName = message.file.name;
    this._history = [];
    this._future = [];
    this._selected = null;
    // Things chosen together, each as `_selected` names one, when more
    // than one is; `_selected` is then `null`.
    this._group = [];
    // What `_showSelected` last built, and how to update it in place.
    this._selectedLayout = null;
    this._selectedUpdates = [];
    // Each card's picture, in the order of the draft's cards.
    this._cardImages = [];
    // Each card's name, as `fitted` returns it, in the same order.
    this._cardNames = [];
    // What `_tiles` last returned, and what for, as JSON.
    this._spread = null;
    this._spreadFor = null;
    this._drawing = null;
    this._gesture = null;
    this._pointer = null;
    // Whether Alt was held at the last key or pointer move: the preview
    // then snaps to nothing, as what's added then doesn't.
    this._free = false;
    // Whether the tool has added something and is still on only because
    // Shift was held (`_backIfShiftLetGo`).
    this._keptOn = false;
    // A new star's size, in cm: the last chosen one's, or `undefined` for
    // the default.
    this._starCm = undefined;
    // What a new card shows: the picture keys (`CARD_PICTURE_KEYS`) of
    // the last chosen card, or `null` for an AprilTag.
    this._cardTemplate = null;
    // The newest answer from `/arena/check`, with the draft it's about.
    this._answer = null;
    this._checking = false;
    this._checkWanted = false;
    this._saving = false;
    // Whether the panel shows where to name a new file, beside Save.
    this._savingAs = false;
    this._elements['editor-name'].value = '';
    this._fillChoices();
    this._setTool('select');
    this._elements.editor.hidden = false;
    this._elements['editor-leave-check'].hidden = true;
    this._showStatus('');
    this._overlayDirty = true;
    this._overlayScale = 0;
    this._overlay.hidden = false;
    this._view.setEditing(true, TILE_ROOM_PX);
    // From above, a card's label would cover it: `_drawTiles` names it.
    this._view.setCardLabelsShown(false);
    this._view.onFrame = () => this._markOverlayDirty();
    this._changed();
  }

  // Checks the draft again if the last check couldn't reach the
  // simulator. Requires the simulator to be reachable again, as when its
  // stream has sent an `arena` event.
  checkAgainIfFailed() {
    if (this.editing && this._answer?.failed) this._check();
  }

  _stop() {
    this.editing = false;
    this._overlayDirty = false;
    this._elements.editor.hidden = true;
    this._overlay.hidden = true;
    this._chooser.close();
    this._view.setEditing(false);
    this._view.canvas.style.cursor = '';
    this._onStop();
  }

  _dirty() {
    return JSON.stringify(this._draft) !== this._savedJson;
  }

  // --- The panel ---

  _listen() {
    const e = this._elements;
    for (const button of document.querySelectorAll('[data-tool]')) {
      button.addEventListener('click', () => this._setTool(button.dataset.tool));
    }
    e['editor-curve'].addEventListener('change', () => {
      if (this._drawing) this._drawing.curve = e['editor-curve'].checked;
      this._markOverlayDirty();
    });
    e['editor-pictures-shown'].addEventListener('change', () => this._markOverlayDirty());
    e['editor-fit'].addEventListener('click', () => this._fitView());
    const arenaField = (element, key, optional) => {
      element.addEventListener('change', () => {
        this._change(() => {
          if (optional && element.value === '') delete this._draft[key];
          else this._draft[key] = typedNumber(element) ?? this._draft[key];
        });
        // What's kept, though the field may still have the focus.
        element.value = this._draft[key] ?? '';
      });
    };
    arenaField(e['editor-width'], 'width_cm', false);
    arenaField(e['editor-depth'], 'depth_cm', false);
    arenaField(e['editor-wall-height'], 'wall_height_cm', true);
    e['editor-undo'].addEventListener('click', () => this._undo());
    e['editor-redo'].addEventListener('click', () => this._redo());
    e['editor-empty'].addEventListener('click', () => this._empty());
    e['editor-save'].addEventListener('click', () => this._save(false));
    e['editor-save-new'].addEventListener('click', () => this._save(true));
    e['editor-save-as'].addEventListener('click', () => {
      this._savingAs = !this._savingAs;
      this._showFile();
      if (this._savingAs) e['editor-name'].focus();
    });
    e['editor-name'].addEventListener('input', () => this._showSaveState());
    e['editor-name'].addEventListener('keydown', (event) => {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      if (!e['editor-save-new'].disabled) this._save(true);
    });
    e['editor-done'].addEventListener('click', () => {
      if (!this._dirty()) {
        this._stop();
        return;
      }
      e['editor-leave-message'].textContent = this._fileName
        ? 'Your changes aren\'t saved yet. Save them first, or leave without saving.'
        : 'Your changes aren\'t saved: the default arena can\'t be changed. '
          + 'Name a new file above to save them, or leave without saving.';
      e['editor-leave-check'].hidden = false;
      // In a window too short for the panel, it can be out of sight.
      e['editor-leave-check'].scrollIntoView({ block: 'nearest' });
    });
    e['editor-leave'].addEventListener('click', () => this._stop());
    e['editor-stay'].addEventListener('click', () => {
      e['editor-leave-check'].hidden = true;
      if (!this._fileName) e['editor-name'].focus();
    });

    const canvas = this._view.canvas;
    canvas.addEventListener('pointerdown', (event) => this._onPointerDown(event));
    canvas.addEventListener('pointermove', (event) => this._onPointerMove(event));
    canvas.addEventListener('pointerup', (event) => this._onPointerUp(event));
    canvas.addEventListener('pointerleave', () => {
      if (this.editing && !this._gesture && this._pointer !== null) {
        this._pointer = null;
        this._markOverlayDirty();
      }
    });
    canvas.addEventListener('dblclick', (event) => {
      if (!this.editing) return;
      if (this._drawing) this._endDrawing();
      else if (this._tool === 'select') this._insertTrackPointAt(this._at(event), event.altKey);
    });
    window.addEventListener('keydown', (event) => this._onKey(event));
    // On the window, so a field's own handler has put what's kept in it.
    for (const type of ['focusin', 'change']) {
      window.addEventListener(type, ({ target }) => {
        if (target === document.activeElement) this._settledText = target.value;
      });
    }
    for (const type of ['keydown', 'keyup']) {
      window.addEventListener(type, (event) => {
        if (this._free !== event.altKey) {
          this._free = event.altKey;
          if (this.editing) this._markOverlayDirty();
        }
        this._backIfShiftLetGo(event);
      });
    }
    window.addEventListener('beforeunload', (event) => {
      if (this.editing && this._dirty()) event.preventDefault();
    });
  }

  // Returns whether `element` is a field with something typed in it that
  // hasn't been kept yet.
  _isBeingTyped(element) {
    return document.activeElement === element && element.value !== this._settledText;
  }

  // Shows `value` in the field `element`, unless it's being typed into.
  _showInField(element, value) {
    if (this._isBeingTyped(element)) return;
    element.value = value;
    if (document.activeElement === element) this._settledText = element.value;
  }

  _fillChoices() {
    const fill = (select, values) => {
      select.replaceChildren(...values.map((value) => new Option(value, value)));
    };
    fill(this._elements['editor-prop-shape'], this._rules.prop_shapes);
    fill(this._elements['editor-prop-colour'], this._rules.prop_colours);
  }

  // Takes up `tool`. One that adds things leaves nothing chosen, so the
  // panel shows what it would add; Select keeps what's chosen.
  _setTool(tool) {
    if (this._drawing) this._endDrawing();
    this._keptOn = false;
    this._tool = tool;
    for (const button of document.querySelectorAll('[data-tool]')) {
      button.setAttribute('aria-pressed', String(button.dataset.tool === tool));
    }
    this._elements['editor-hint'].textContent = HINTS[tool];
    this._view.canvas.style.cursor = tool === 'select' ? '' : 'crosshair';
    if (tool === 'select') this._showSelected();
    else this._select(null);
  }

  // Goes back to Select if only Shift kept the tool on, and `event`, a
  // key's or the pointer's, says it's no longer held. The pointer's too, as
  // the page isn't told of a key let go in another window. Not during a
  // `_gesture`, so that a box being drawn is still added.
  _backIfShiftLetGo(event) {
    if (this.editing && this._keptOn && !event.shiftKey && !this._gesture) {
      this._setTool('select');
    }
  }

  // Shows the parts of the panel's middle that apply: what's chosen, or
  // else what the tool has to set, which for Select is the arena's size.
  // A track's is shown while it's drawn too, though it's then chosen.
  _showMiddle() {
    const e = this._elements;
    const tool = this._tool;
    const chosen = Boolean(this._selected) || this._group.length > 0;
    e['editor-chosen'].hidden = !chosen;
    e['editor-prop-options'].hidden = chosen || tool !== 'prop';
    e['editor-track-options'].hidden = tool !== 'track';
    e['editor-arena'].hidden = chosen || tool !== 'select';
  }

  _showFile() {
    const e = this._elements;
    e['editor-file'].textContent = this._fileName ? `Saves to ${this._fileName}.` : '';
    e['editor-file'].hidden = !this._fileName;
    e['editor-default-note'].hidden = Boolean(this._fileName);
    e['editor-save'].hidden = !this._fileName;
    e['editor-save-as'].hidden = !this._fileName;
    e['editor-save-as-row'].hidden = Boolean(this._fileName) && !this._savingAs;
  }

  _showArenaFields() {
    const e = this._elements;
    const draft = this._draft;
    for (const [element, value] of [
      [e['editor-width'], draft.width_cm],
      [e['editor-depth'], draft.depth_cm],
      [e['editor-wall-height'], draft.wall_height_cm],
    ]) {
      this._showInField(element, value ?? '');
    }
    e['editor-wall-height'].placeholder = this._rules.defaults.wall_height_cm;
    e['editor-width'].max = e['editor-depth'].max = this._rules.max_side_cm;
    e['editor-wall-height'].max = this._rules.max_height_cm;
    e['editor-undo'].disabled = this._history.length === 0;
    e['editor-redo'].disabled = this._future.length === 0;
  }

  // Shows the fields of what's chosen. While the same thing stays chosen,
  // with the same fields, it updates them in place rather than building
  // them again: a field that's removed loses the focus, and what's typed
  // in it, and the page's keys go to `_onKey`, where Backspace deletes.
  _showSelected() {
    this._markOverlayDirty();
    const selected = this._selected;
    const item = selected ? this._item(selected) : null;
    this._showMiddle();
    // The next prop, star or card is as the last one chosen is now,
    // changed or undone.
    if (selected?.kind === 'props') {
      this._elements['editor-prop-shape'].value = item.shape;
      this._elements['editor-prop-colour'].value = item.colour;
    } else if (selected?.kind === 'stars') {
      this._starCm = item.size_cm;
    } else if (selected?.kind === 'cards') {
      this._cardTemplate = {};
      for (const key of CARD_PICTURE_KEYS) {
        if (key in item) this._cardTemplate[key] = copy(item[key]);
      }
    }
    const layout = JSON.stringify([
      this._group,
      selected,
      selected?.point === undefined ? null : Array.isArray(item.points[selected.point]),
      selected?.kind === 'tracks' && selected.point !== undefined
        ? this._isOpenTrackEnd(selected.index, selected.point) : null,
      selected?.kind === 'props' ? item.shape : null,
      selected?.kind === 'cards' ? cardPicture(item) : null,
    ]);
    if (layout === this._selectedLayout) {
      for (const update of this._selectedUpdates) update();
      return;
    }
    this._selectedLayout = layout;
    this._selectedUpdates = [];
    this._buildSelected();
    this._elements['editor-middle'].scrollTop = 0;
  }

  // Builds the fields of what's chosen. Requires `_selectedUpdates`
  // emptied first. Each field finds what it's about as it's read or
  // changed, as undoing and redoing replace the draft whole.
  _buildSelected() {
    const container = this._elements['editor-selected'];
    const title = this._elements['editor-selected-title'];
    const selected = this._selected;
    this._chooser.close();
    container.replaceChildren();
    if (this._group.length) {
      title.textContent = `${this._group.length} things chosen`;
      this._buildGroupFields(container);
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.textContent = 'Delete';
      remove.addEventListener('click', () => this._deleteSelected());
      const buttons = document.createElement('div');
      buttons.className = 'buttons';
      buttons.append(remove);
      container.append(buttons);
      return;
    }
    if (!selected) return;
    const item = () => this._item(selected);
    // Where the next field goes.
    let fields = container;
    // Shows `element`'s value from `read`, now and at each
    // `_showSelected`, unless it's being typed into.
    const shown = (element, read) => {
      const update = () => this._showInField(element, read());
      update();
      this._selectedUpdates.push(update);
    };
    // Keeps what's typed between `range`'s numbers, `[least, most]`: an
    // absurd one can stop the page, as a curve is drawn here piece by
    // piece. The simulator still checks what's kept. `joined`, for a field
    // of the chosen track's point: tracks that join it there still do
    // (`_followJoins`).
    const number = (label, key, range, {
      optional = false, placeholder = '', target = item, joined = false,
    } = {}) => {
      const input = document.createElement('input');
      input.type = 'number';
      input.step = 'any';
      [input.min, input.max] = range;
      input.placeholder = placeholder;
      shown(input, () => target()[key] ?? '');
      input.addEventListener('change', () => {
        this._change(() => {
          const before = joined ? copy(this._draft) : null;
          if (input.value === '' && optional) delete target()[key];
          else target()[key] = typedNumber(input) ?? target()[key];
          if (joined) this._followJoins(before, selected.index, selected.point);
        });
        // What's kept, though the field may still have the focus.
        input.value = target()[key] ?? '';
      });
      fields.append(field(label, input));
    };
    const choice = (
      label, key, options, parse = (value) => value, fallback = undefined,
      listed = (value) => value,
    ) => {
      const select = document.createElement('select');
      for (const [value, text] of options) select.append(new Option(text, value));
      shown(select, () => listed(item()[key] ?? fallback));
      select.addEventListener('change', () => this._change(() => {
        item()[key] = parse(select.value);
      }));
      fields.append(field(label, select));
    };
    const field = (label, input) => {
      const wrapper = document.createElement('label');
      wrapper.className = 'field';
      wrapper.append(label, input);
      return wrapper;
    };
    const { defaults, max_side_cm: mostSide } = this._rules;
    const { width_cm: width, depth_cm: depth } = this._draft;
    const alongX = [0, width];
    const alongY = [0, depth];
    const size = [LEAST_CM, Math.max(width, depth)];
    const turn = [-360, 360];
    if (selected.kind === 'start') {
      title.textContent = 'The robot\'s start';
      number('x, cm', 'x_cm', alongX);
      number('y, cm', 'y_cm', alongY);
      number('Heading, °', 'heading_deg', turn, { optional: true, placeholder: 0 });
    } else if (selected.kind === 'obstacles') {
      // As `Arena.problems` names it: its sizes can make it one or the
      // other.
      const showTitle = () => {
        const { width_cm: width, depth_cm: depth } = item();
        const isWall = [width, depth].includes(this._rules.wall_thickness_cm);
        title.textContent = `${isWall ? 'Wall' : 'Box'} ${selected.index + 1}`;
      };
      showTitle();
      this._selectedUpdates.push(showTitle);
      number('x, cm', 'x_cm', alongX);
      number('y, cm', 'y_cm', alongY);
      number('Width, cm', 'width_cm', size);
      number('Depth, cm', 'depth_cm', size);
      number('Height, cm', 'height_cm', [LEAST_CM, this._rules.max_height_cm]);
    } else if (selected.kind === 'props') {
      title.textContent = `Prop ${selected.index + 1}`;
      choice('Shape', 'shape', this._rules.prop_shapes.map((shape) => [shape, shape]));
      choice('Colour', 'colour', this._rules.prop_colours.map((colour) => [colour, colour]));
      number('x, cm', 'x_cm', alongX);
      number('y, cm', 'y_cm', alongY);
      number('Size, cm', 'size_cm', size, {
        optional: true,
        placeholder: item().shape === 'cube' ? defaults.cube_cm : defaults.ball_cm,
      });
    } else if (selected.kind === 'stars') {
      title.textContent = `Star ${selected.index + 1}`;
      number('x, cm', 'x_cm', alongX);
      number('y, cm', 'y_cm', alongY);
      number('Size, cm', 'size_cm', [LEAST_CM, this._rules.max_star_cm], {
        optional: true, placeholder: defaults.star_cm,
      });
    } else if (selected.kind === 'cards') {
      title.textContent = `Card ${selected.index + 1}`;
      const shows = document.createElement('select');
      for (const [value, text] of CARD_PICTURES) shows.append(new Option(text, value));
      shown(shows, () => cardPicture(item()));
      shows.addEventListener('change', () => this._change(() => {
        const card = item();
        for (const key of CARD_PICTURE_KEYS) delete card[key];
        if (shows.value === 'face') card.face = this._rules.people[0];
        else if (shows.value === 'hand') card.hand = this._rules.gestures[0];
        else if (shows.value === 'body') card.body = this._rules.postures[0];
        else if (shows.value === 'text') card.text = [...NEW_TEXT];
        else card.tag_id = this._nextTagId();
      }));
      // Its picture, with the first two menus beside it.
      const beside = document.createElement('div');
      beside.className = 'beside';
      const top = document.createElement('div');
      top.className = 'card-top';
      top.append(this._cardPreview(selected), beside);
      container.append(top);
      beside.append(field('Shows', shows));
      fields = beside;
      for (const { label, key, options, parse, fallback } of this._cardMenus(item())) {
        choice(label, key, options, parse, fallback);
        fields = container;
      }
      fields = container;
      if (cardPicture(item()) === 'text') {
        const text = document.createElement('textarea');
        text.rows = this._rules.most_text_lines;
        shown(text, () => item().text.join('\n'));
        text.addEventListener('change', () => {
          this._change(() => {
            const lines = textLines(text.value, this._rules);
            if (lines.length) item().text = lines;
          });
          // What's kept, though the box may still have the focus.
          text.value = item().text.join('\n');
        });
        container.append(field('Lines', text));
      }
      number('x, cm', 'x_cm', alongX);
      number('y, cm', 'y_cm', alongY);
      // A file may give one of `FACINGS` a whole turn or more off, as -90.
      choice('Facing', 'facing_deg', FACINGS, Number, undefined,
        (deg) => ((deg % 360) + 360) % 360);
      if (cardPicture(item()) === 'face') {
        number('Face width, cm', 'face_cm', size, { optional: true, placeholder: defaults.face_cm });
      } else if (cardPicture(item()) === 'tag') {
        number('Tag size, cm', 'tag_cm', size, { optional: true, placeholder: defaults.tag_cm });
      } else if (cardPicture(item()) === 'body') {
        number('Height, cm', 'body_cm', size, { optional: true, placeholder: defaults.body_cm });
      } else if (cardPicture(item()) === 'text') {
        number('Capitals, cm', 'text_cm', [LEAST_TEXT_CM, size[1]], {
          optional: true, placeholder: defaults.text_cm,
        });
      }
    } else if (selected.kind === 'tracks') {
      title.textContent = `Track ${selected.index + 1}`;
      const count = document.createElement('p');
      count.className = 'note';
      const showCount = () => {
        count.textContent = `${item().points.length} points.`;
      };
      showCount();
      this._selectedUpdates.push(showCount);
      container.append(count);
      if (selected.point !== undefined) {
        const point = () => item().points[selected.point];
        if (Array.isArray(point())) {
          number(`Point ${selected.point + 1} x`, 0, alongX, { target: point, joined: true });
          number(`Point ${selected.point + 1} y`, 1, alongY, { target: point, joined: true });
        } else {
          // A shallow curve's can be outside the walls.
          const centre = [-mostSide, 2 * mostSide];
          number('Centre x', 0, centre, { target: () => point().centre, joined: true });
          number('Centre y', 1, centre, { target: () => point().centre, joined: true });
          number('Turn, °', 'turn_deg', turn, { target: point, joined: true });
        }
      }
    }
    if (selected.kind !== 'start') {
      const buttons = document.createElement('div');
      buttons.className = 'buttons';
      if (selected.kind === 'tracks' && selected.point !== undefined
        && this._isOpenTrackEnd(selected.index, selected.point)) {
        const cont = document.createElement('button');
        cont.type = 'button';
        cont.id = 'editor-continue-track';
        cont.textContent = 'Continue track';
        cont.addEventListener('click', () => this._continueTrack(selected.index, selected.point));
        buttons.append(cont);
      }
      const remove = document.createElement('button');
      remove.type = 'button';
      remove.textContent = selected.point === undefined ? 'Delete' : 'Delete the point';
      remove.addEventListener('click', () => this._deleteSelected());
      buttons.append(remove);
      container.append(buttons);
    }
  }

  // Builds shared editable fields for `_group` when every chosen thing
  // is of the same kind. Requires `_selectedUpdates` emptied first.
  _buildGroupFields(container) {
    const kinds = new Set(this._group.map((thing) => thing.kind));
    if (kinds.size !== 1) return;
    const [kind] = kinds;
    const items = () => this._group.map((thing) => this._item(thing));
    const field = (label, input) => {
      const wrapper = document.createElement('label');
      wrapper.className = 'field';
      wrapper.append(label, input);
      return wrapper;
    };
    const shown = (element, read) => {
      const update = () => this._showInField(element, read());
      update();
      this._selectedUpdates.push(update);
    };
    const groupNumber = (label, key, range, { optional = false, placeholder = () => '' } = {}) => {
      const input = document.createElement('input');
      input.type = 'number';
      input.step = 'any';
      [input.min, input.max] = range;
      const update = () => {
        const values = items().map((it) => it[key]);
        const same = values.every((value) => value === values[0]);
        input.placeholder = same ? String(placeholder()) : 'Mixed';
        this._showInField(input, same ? (values[0] ?? '') : '');
      };
      update();
      this._selectedUpdates.push(update);
      input.addEventListener('change', () => {
        if (input.value === '') {
          if (optional) {
            this._change(() => {
              for (const it of items()) delete it[key];
            });
          }
          update();
          return;
        }
        const value = typedNumber(input);
        if (value !== null) {
          this._change(() => {
            for (const it of items()) it[key] = value;
          });
        }
        update();
      });
      container.append(field(label, input));
    };
    const groupChoice = (
      label, key, options, parse = (value) => value, fallback = undefined,
      listed = (value) => value, apply = null,
    ) => {
      const select = document.createElement('select');
      const mixed = new Option('Mixed', '', false, false);
      mixed.disabled = true;
      mixed.hidden = true;
      select.append(mixed);
      for (const [value, text] of options) select.append(new Option(text, value));
      shown(select, () => {
        const values = items().map((it) => String(listed(it[key] ?? fallback)));
        return values.every((v) => v === values[0]) ? values[0] : '';
      });
      select.addEventListener('change', () => {
        if (select.value === '') return;
        const parsed = parse(select.value);
        this._change(() => {
          if (apply) {
            this._group.forEach((thing) => apply(thing, parsed));
          } else {
            for (const it of items()) it[key] = parsed;
          }
        });
      });
      container.append(field(label, select));
    };
    const { defaults } = this._rules;
    const size = [LEAST_CM, Math.max(this._draft.width_cm, this._draft.depth_cm)];
    if (kind === 'obstacles') {
      groupNumber('Height, cm', 'height_cm', [LEAST_CM, this._rules.max_height_cm]);
    } else if (kind === 'props') {
      groupChoice('Shape', 'shape', this._rules.prop_shapes.map((shape) => [shape, shape]));
      groupChoice('Colour', 'colour', this._rules.prop_colours.map((colour) => [colour, colour]));
      groupNumber('Size, cm', 'size_cm', size, {
        optional: true,
        placeholder: () => {
          const shapes = items().map((it) => it.shape);
          if (!shapes.every((s) => s === shapes[0])) return '';
          return shapes[0] === 'cube' ? defaults.cube_cm : defaults.ball_cm;
        },
      });
    } else if (kind === 'stars') {
      groupNumber('Size, cm', 'size_cm', [LEAST_CM, this._rules.max_star_cm], {
        optional: true,
        placeholder: () => defaults.star_cm,
      });
    } else if (kind === 'cards') {
      groupChoice(
        'Facing', 'facing_deg', FACINGS, Number, undefined,
        (deg) => ((deg % 360) + 360) % 360,
        (thing, deg) => {
          const card = this._item(thing);
          const was = this._footprint('cards', card);
          const against = [0, 1].map((axis) => this._against(axis, was, thing));
          card.facing_deg = deg;
          const now = this._footprint('cards', card);
          if (against[0]) card.x_cm = middleAgainst(against[0].edge, against[0].side, now.w);
          if (against[1]) card.y_cm = middleAgainst(against[1].edge, against[1].side, now.d);
        },
      );
    }
  }

  // Returns the menus of what `card` shows: each one's label, its key in
  // an arena file, its options, `[value, text]`, the value of a key left
  // out, and how to read a value back from its text, if it's not text.
  _cardMenus(card) {
    const rules = this._rules;
    const named = (values) => values.map((value) => [value, value]);
    const menus = {
      tag: [{
        label: 'Tag ID',
        key: 'tag_id',
        options: Array.from({ length: rules.tag_ids }, (_, id) => [id, String(id)]),
        parse: Number,
      }],
      face: [
        { label: 'Person', key: 'face', options: named(rules.people) },
        {
          label: 'Emotion', key: 'emotion', options: named(rules.emotions),
          fallback: rules.defaults.emotion,
        },
        {
          label: 'Mask', key: 'mask', options: named(rules.masks),
          fallback: rules.defaults.mask,
        },
      ],
      hand: [{
        label: 'Gesture', key: 'hand', options: rules.gestures.map((g) => [g, gestureName(g)]),
      }],
      body: [{ label: 'Pose', key: 'body', options: named(rules.postures) }],
      text: [],
    };
    return menus[cardPicture(card)];
  }

  // Returns the picture of the chosen card, `selected`, which
  // `_showSelected` updates; for a face, hand or body, a button that
  // opens the chooser, or closes it. Requires `_selectedUpdates` to be
  // for `selected`, showing the kind of picture it does now.
  _cardPreview(selected) {
    const card = () => this._item(selected);
    const defaults = this._rules.defaults;
    const image = document.createElement('img');
    const chooses = CHOSEN_BY_PICTURE.includes(cardPicture(card()));
    const preview = document.createElement(chooses ? 'button' : 'div');
    preview.className = 'preview';
    preview.append(image);
    const update = () => {
      setPicture(image, cardPictureUrl(card(), defaults));
      image.alt = cardName(card());
      this._chooser.update(card());
    };
    update();
    this._selectedUpdates.push(update);
    if (!chooses) return preview;
    const all = document.createElement('span');
    all.textContent = 'See all…';
    preview.append(all);
    preview.type = 'button';
    preview.setAttribute('aria-expanded', 'false');
    preview.addEventListener('click', () => {
      if (this._chooser.isOpen) {
        this._chooser.close();
        return;
      }
      preview.setAttribute('aria-expanded', 'true');
      this._chooser.open({
        title: `Card ${selected.index + 1} shows`,
        menus: this._cardMenus(card()),
        card: card(),
        defaults,
        choose: (key, value) => this._change(() => {
          card()[key] = value;
        }),
        onClose: (focused) => {
          preview.setAttribute('aria-expanded', 'false');
          if (focused) preview.focus();
        },
      });
    });
    return preview;
  }

  _showProblems() {
    this._markOverlayDirty();
    const list = this._elements['editor-problems'];
    const answer = this._answer;
    if (!answer) {
      list.replaceChildren();
      return;
    }
    if (answer.failed) {
      const item = document.createElement('li');
      item.textContent = 'Can\'t reach the simulator to check the arena. Is it running?';
      list.replaceChildren(item);
      return;
    }
    if (answer.problems.length === 0) {
      const item = document.createElement('li');
      item.className = 'none';
      item.textContent = 'None: the simulator can use this arena.';
      list.replaceChildren(item);
      return;
    }
    list.replaceChildren(...answer.problems.map((problem) => {
      const item = document.createElement('li');
      // Each problem is a sentence of its own in the list.
      item.textContent = problem.message[0].toUpperCase() + problem.message.slice(1);
      item.title = 'Click to choose what it\'s about';
      item.addEventListener('click', () => {
        const [kind, index] = problem.things[0] ?? [];
        if (kind) this._select({ kind, index });
      });
      return item;
    }));
  }

  _showSaveState() {
    const e = this._elements;
    const usable = !this._saving && this._answerIsCurrent() && this._answer.problems.length === 0;
    const dirty = this._dirty();
    e['editor-save'].disabled = !usable || !dirty;
    e['editor-save'].textContent = dirty ? 'Save' : 'Saved';
    e['editor-save-new'].disabled = !usable || e['editor-name'].value.trim() === '';
    e['editor-done'].classList.toggle('danger', dirty);
  }

  _showStatus(text, failed = false) {
    const status = this._elements['editor-save-status'];
    status.textContent = text;
    status.classList.toggle('failed', failed);
    // In a window too short for the panel, it can be out of sight.
    if (text) status.scrollIntoView({ block: 'nearest' });
  }

  // --- Changes ---

  // Makes a change to the draft with `change`, which can be undone.
  _change(change) {
    const before = JSON.stringify(this._draft);
    change();
    this._committed(before);
  }

  // Keeps `before`, the draft's JSON before a change, for undoing it,
  // with what's chosen (`_step`), which requires it to be in `before`
  // too.
  _committed(before) {
    if (JSON.stringify(this._draft) !== before) {
      this._history.push(this._step(before));
      this._future = [];
    }
    this._changed();
  }

  // Returns a step of `_history` or `_future`: the draft's JSON `json`,
  // with what's chosen now.
  _step(json) {
    return { json, selected: this._selected, group: this._group };
  }

  // Shows the draft as it now is, and checks it.
  _changed() {
    if (this._drawing && this._drawing.index !== null
      && !this._draft.tracks[this._drawing.index]) {
      this._drawing = null;
    }
    if (this._selected && !this._item(this._selected)) this._selected = null;
    if (this._group.some((thing) => !this._item(thing))) this._group = [];
    if (this._selected?.point !== undefined
      && this._selected.point >= this._item(this._selected).points.length) {
      this._selected = { kind: 'tracks', index: this._selected.index };
    }
    this._cardImages = this._draft.cards
      .map((card) => pictureImage(cardPictureUrl(card, this._rules.defaults)));
    for (const image of this._cardImages) {
      if ((image.complete && image.naturalWidth) || this._watchedImages.has(image)) continue;
      this._watchedImages.add(image);
      image.addEventListener('load', () => {
        if (this.editing) this._markOverlayDirty();
      }, { once: true });
    }
    const context = this._overlay.getContext('2d');
    context.font = NAME_FONT;
    this._cardNames = this._draft.cards
      .map((card) => fitted(context, cardName(card), NAME_MOST_PX));
    this._markOverlayDirty();
    this._showFile();
    this._showArenaFields();
    this._showSelected();
    this._showSaveState();
    // What it said of the last save, or a failed one, is about another draft.
    this._showStatus('');
    this._check();
  }

  _undo() {
    if (this._drawing) this._endDrawing();
    if (!this._history.length) return;
    this._future.push(this._step(JSON.stringify(this._draft)));
    this._goTo(this._history.pop());
  }

  _redo() {
    if (this._drawing) this._endDrawing();
    if (!this._future.length) return;
    this._history.push(this._step(JSON.stringify(this._draft)));
    this._goTo(this._future.pop());
  }

  // Takes the draft from `step`, from `_step`. What's chosen stays
  // chosen where it's found unchanged in it, at its index or another;
  // otherwise what was chosen with `step` is.
  _goTo(step) {
    const chosen = this._selected ? [this._selected] : this._group;
    const items = chosen.map((thing) => JSON.stringify(this._item(thing)));
    this._draft = JSON.parse(step.json);
    const found = chosen.map((thing, i) => this._findAgain(thing, items[i]));
    if (chosen.length && found.every(Boolean)) {
      if (this._selected) this._selected = found[0];
      else this._group = found;
    } else {
      this._selected = step.selected;
      this._group = step.group;
    }
    this._changed();
  }

  // Returns `thing`, as `_selected` names one, at the index where the
  // draft has `json`, its item's JSON: its own index if that has it, or
  // the first that does; or `null`. The start is always found.
  _findAgain(thing, json) {
    if (thing.kind === 'start' || JSON.stringify(this._item(thing)) === json) return thing;
    const index = this._draft[thing.kind].findIndex((item) => JSON.stringify(item) === json);
    return index < 0 ? null : { ...thing, index };
  }

  _empty() {
    if (this._drawing) this._endDrawing();
    this._group = [];
    this._change(() => {
      const draft = this._draft;
      draft.start = { x_cm: rounded(draft.width_cm / 2), y_cm: rounded(draft.depth_cm / 2) };
      for (const key of LISTS) draft[key] = [];
    });
    this._selected = null;
    this._showSelected();
  }

  _select(selected) {
    this._selected = selected;
    this._group = [];
    this._showSelected();
  }

  // Chooses `things`: one as `_select` does, or several together.
  _choose(things) {
    if (things.length === 1) {
      this._select(things[0]);
      return;
    }
    this._selected = null;
    this._group = things;
    this._showSelected();
  }

  _inGroup(kind, index) {
    return this._group.some((thing) => thing.kind === kind && thing.index === index);
  }

  // Adds `thing` to what's chosen, or takes it away if it's there. A
  // chosen track's point counts as its track.
  _toggleChosen(thing) {
    const selected = this._selected;
    const chosen = this._group.length ? [...this._group]
      : selected && GROUPED.includes(selected.kind)
        ? [{ kind: selected.kind, index: selected.index }] : [];
    const at = chosen.findIndex((other) => other.kind === thing.kind && other.index === thing.index);
    if (at >= 0) chosen.splice(at, 1);
    else chosen.push({ kind: thing.kind, index: thing.index });
    if (chosen.length) this._choose(chosen);
    else this._select(null);
  }

  // Chooses every box, prop, card and star that the rectangle from `a` to
  // `b` reaches, every track wholly in it, curves and all, and the start
  // if its centre is in it. A track only partly in it isn't chosen: one
  // running across the floor would be, whatever else was meant.
  _chooseIn(a, b) {
    const [x0, x1] = [Math.min(a[0], b[0]), Math.max(a[0], b[0])];
    const [y0, y1] = [Math.min(a[1], b[1]), Math.max(a[1], b[1])];
    const things = [];
    for (const kind of ['obstacles', 'props', 'cards', 'stars']) {
      this._draft[kind].forEach((item, index) => {
        const box = this._footprint(kind, item);
        if (box.x + box.w / 2 >= x0 && box.x - box.w / 2 <= x1
          && box.y + box.d / 2 >= y0 && box.y - box.d / 2 <= y1) {
          things.push({ kind, index });
        }
      });
    }
    this._draft.tracks.forEach((_, index) => {
      const inside = this._trackPoints(index).points
        .every(([x, y]) => x >= x0 && x <= x1 && y >= y0 && y <= y1);
      if (inside) things.push({ kind: 'tracks', index });
    });
    const start = this._draft.start;
    if (start.x_cm >= x0 && start.x_cm <= x1 && start.y_cm >= y0 && start.y_cm <= y1) {
      things.push({ kind: 'start', index: 0 });
    }
    if (things.length) this._choose(things);
    else this._select(null);
  }

  // Chooses everything in the arena, switching to Select so it can be
  // dragged or deleted at once.
  _selectAll() {
    this._setTool('select');
    const things = [
      ...LISTS.flatMap((kind) => this._draft[kind].map((_, index) => ({ kind, index }))),
      { kind: 'start', index: 0 },
    ];
    this._choose(things);
  }

  // Moves what's chosen by `dx` and `dy` cm, pulling joined tracks along.
  _nudge(dx, dy) {
    if (this._group.length) {
      const tracks = this._trackMove(this._group
        .filter((thing) => thing.kind === 'tracks')
        .map((thing) => thing.index));
      this._change(() => {
        for (const thing of this._group) {
          if (thing.kind === 'tracks') continue;
          const item = this._item(thing);
          item.x_cm = rounded(item.x_cm + dx, 3);
          item.y_cm = rounded(item.y_cm + dy, 3);
        }
        this._moveTracks(tracks, dx, dy);
      });
      return;
    }
    const selected = this._selected;
    if (!selected) return;
    if (selected.kind === 'tracks') {
      if (selected.point === undefined) {
        const move = this._trackMove([selected.index]);
        this._change(() => this._moveTracks(move, dx, dy));
        return;
      }
      const before = copy(this._draft);
      const element = this._draft.tracks[selected.index].points[selected.point];
      this._change(() => {
        if (Array.isArray(element)) {
          const was = [...element];
          const target = movedPoint(was, dx, dy);
          before.tracks.forEach((other, index) => {
            other.points.forEach((point, at) => {
              if (Array.isArray(point) && samePoint(point, was)) {
                this._draft.tracks[index].points[at] = [...target];
              }
            });
          });
        } else {
          element.centre = movedPoint(element.centre, dx, dy);
          this._followJoins(before, selected.index, selected.point);
        }
      });
      return;
    }
    this._change(() => {
      const item = this._item(selected);
      item.x_cm = rounded(item.x_cm + dx, 3);
      item.y_cm = rounded(item.y_cm + dy, 3);
    });
  }

  _fitView() {
    this._view.fitTop();
    this._markOverlayDirty();
  }

  _saveShortcut() {
    const e = this._elements;
    if (!this._fileName || this._savingAs) {
      if (e['editor-name'].value.trim() === '') {
        e['editor-name'].focus();
        e['editor-name'].scrollIntoView({ block: 'nearest' });
      } else if (!e['editor-save-new'].disabled) {
        this._save(true);
      }
      return;
    }
    if (!e['editor-save'].disabled) this._save(false);
  }

  _deleteSelected() {
    if (this._drawing) this._endDrawing();
    if (this._group.length) {
      const group = this._group;
      this._change(() => {
        // From the last, so each index still names its thing.
        const removed = group.filter((thing) => thing.kind !== 'start')
          .sort((a, b) => b.index - a.index);
        for (const { kind, index } of removed) this._draft[kind].splice(index, 1);
      });
      this._select(null);
      return;
    }
    const selected = this._selected;
    if (!selected || selected.kind === 'start') return;
    this._change(() => {
      const list = this._draft[selected.kind];
      if (selected.point === undefined) {
        list.splice(selected.index, 1);
        return;
      }
      const track = list[selected.index];
      track.points.splice(selected.point, 1);
      if (track.points.length < 2) list.splice(selected.index, 1);
    });
    this._selected = null;
    this._showSelected();
  }

  // Keeps what's chosen for `_paste`, a track whole though one of its
  // points is chosen. Not the start, as an arena has one: with nothing
  // else chosen, what was kept before stays.
  _copy() {
    const chosen = (this._selected ? [this._selected] : this._group)
      .filter(({ kind }) => kind !== 'start');
    if (!chosen.length) return;
    const reached = chosen.flatMap((thing) => {
      if (thing.kind === 'tracks') return this._trackPoints(thing.index).points;
      const { x, y, w, d } = this._footprint(thing.kind, this._item(thing));
      return [[x - w / 2, y - d / 2], [x + w / 2, y + d / 2]];
    });
    this._copied = {
      things: chosen.map((thing) => ({ kind: thing.kind, item: copy(this._item(thing)) })),
      // The corners of the rectangle they fill, in cm, and where the
      // pointer was.
      low: [0, 1].map((axis) => Math.min(...reached.map((point) => point[axis]))),
      high: [0, 1].map((axis) => Math.max(...reached.map((point) => point[axis]))),
      pointer: this._pointer,
    };
  }

  // Adds what `_copied` has, moved as `_pasteMove` says, and chooses it,
  // with Select to drag it by. A card whose tag ID another card has gets
  // one of its own. The next paste goes on from this one.
  _paste() {
    // While something is held, its drag has a change of its own to keep.
    if (!this._copied || this._gesture) return;
    this._setTool('select');
    const copied = this._copied;
    const [dx, dy] = this._pasteMove(copied);
    const pasted = [];
    this._change(() => {
      for (const { kind, item } of copied.things) {
        if (kind === 'tracks') item.points = movedPoints(item.points, dx, dy);
        else [item.x_cm, item.y_cm] = [rounded(item.x_cm + dx, 3), rounded(item.y_cm + dy, 3)];
        const list = this._draft[kind];
        if (kind === 'cards' && 'tag_id' in item
          && list.some((card) => card.tag_id === item.tag_id)) {
          item.tag_id = this._nextTagId();
        }
        pasted.push({ kind, index: list.length });
        list.push(copy(item));
      }
    });
    this._choose(pasted);
    copied.low = [copied.low[0] + dx, copied.low[1] + dy];
    copied.high = [copied.high[0] + dx, copied.high[1] + dy];
    copied.pointer = this._pointer;
  }

  // Returns how far, in cm along x and y, to move what `copied`, from
  // `_copied`, has: its middle to the pointer, inside the walls if it
  // fits between them; or, with the pointer off the floor or where it
  // was, to the nearest free place (`_freeMove`). By whole steps of the
  // grid, so what's on it stays on it, but for keeping inside the walls:
  // then to 0.01 cm, as a track's points are.
  _pasteMove(copied) {
    const { low, high, pointer } = copied;
    const sides = [this._draft.width_cm, this._draft.depth_cm];
    const p = this._pointer;
    const onFloor = p && p.every((at, axis) => at >= 0 && at <= sides[axis]);
    const still = p && pointer
      && Math.hypot(p[0] - pointer[0], p[1] - pointer[1]) < this._cm(DRAG_PX);
    // With no free place, a step from where it is, to show there are two.
    let move = low.map((at) => (at >= GRID_CM ? -GRID_CM : GRID_CM));
    if (onFloor && !still) {
      move = p.map((at, axis) => this._snapGrid(at - (low[axis] + high[axis]) / 2));
    } else {
      const free = this._freeMove(copied);
      if (free) return free;
    }
    return move.map((by, axis) => (high[axis] - low[axis] > sides[axis] ? by
      : Math.min(
        Math.max(by, Math.ceil((-low[axis] - INEXACT_CM) * 100) / 100),
        Math.floor((sides[axis] - high[axis] + INEXACT_CM) * 100) / 100,
      )));
  }

  // Returns the least move, as `_pasteMove` does, that takes what
  // `copied` has to a place inside the walls where it overlaps nothing,
  // nor the robot at the start, and none of its tracks is on one like
  // it; or `null`. That's no move once what was there is deleted, or its
  // paste undone. Of moves as far, right comes first, then left, so a
  // row fills before the next one down.
  _freeMove({ things, low, high }) {
    const sides = [this._draft.width_cm, this._draft.depth_cm];
    const steps = [0, 1].map(
      (axis) => (Math.floor((high[axis] - low[axis]) / GRID_CM) + 1) * GRID_CM,
    );
    // Along each axis, the moves that stay inside the walls: none, then
    // each way in turn, right and down first.
    const [movesX, movesY] = [0, 1].map((axis) => {
      const moves = [];
      // Copied in a larger arena, it can be outside this one.
      const most = Math.max(sides[axis], high[axis]);
      for (let by = 0; by <= most; by += steps[axis]) {
        for (const move of by === 0 ? [0] : axis === 0 ? [by, -by] : [-by, by]) {
          if (low[axis] + move >= -INEXACT_CM
            && high[axis] + move <= sides[axis] + INEXACT_CM) moves.push(move);
        }
      }
      return moves;
    });
    const moves = movesY.flatMap((dy) => movesX.map((dx) => [dx, dy]))
      .sort((a, b) => Math.hypot(...a) - Math.hypot(...b));

    const corners = this._startCorners();
    const [xs, ys] = [0, 1].map((axis) => corners.map((corner) => corner[axis]));
    const { x_cm: x, y_cm: y } = this._draft.start;
    const taken = [
      { x, y, w: Math.max(...xs) - Math.min(...xs), d: Math.max(...ys) - Math.min(...ys) },
      ...['obstacles', 'props', 'cards', 'stars'].flatMap(
        (kind) => this._draft[kind].map((item) => this._footprint(kind, item)),
      ),
    ];
    const tracks = new Set(this._draft.tracks.map(({ points }) => JSON.stringify(points)));
    const boxes = things.filter(({ kind }) => kind !== 'tracks')
      .map(({ kind, item }) => this._footprint(kind, item));
    const lines = things.filter(({ kind }) => kind === 'tracks').map(({ item }) => item.points);
    return moves.find(([dx, dy]) => boxes.every((box) => {
      const moved = { ...box, x: box.x + dx, y: box.y + dy };
      return !taken.some((other) => boxesOverlap(moved, other));
    }) && !lines.some((points) => tracks.has(JSON.stringify(movedPoints(points, dx, dy)))))
      ?? null;
  }

  // Turns `thing` (a box, card or the start) a quarter turn left, or
  // right when `right`, without making a change of its own. A box or
  // card turns about its middle, and one that stood against a wall or a
  // thing then moves to stand against it again.
  _turnThing(thing, right) {
    if (thing.kind === 'obstacles') {
      const box = this._item(thing);
      if (box.width_cm === box.depth_cm) return;
      const was = this._footprint('obstacles', box);
      const against = [0, 1].map((axis) => this._against(axis, was, thing));
      [box.width_cm, box.depth_cm] = [box.depth_cm, box.width_cm];
      const now = this._footprint('obstacles', box);
      if (against[0]) box.x_cm = middleAgainst(against[0].edge, against[0].side, now.w);
      if (against[1]) box.y_cm = middleAgainst(against[1].edge, against[1].side, now.d);
    } else if (thing.kind === 'cards') {
      const card = this._item(thing);
      const was = this._footprint('cards', card);
      const against = [0, 1].map((axis) => this._against(axis, was, thing));
      card.facing_deg = (((card.facing_deg + (right ? -90 : 90)) % 360) + 360) % 360;
      const box = this._footprint('cards', card);
      if (against[0]) card.x_cm = middleAgainst(against[0].edge, against[0].side, box.w);
      if (against[1]) card.y_cm = middleAgainst(against[1].edge, against[1].side, box.d);
    } else if (thing.kind === 'start') {
      const start = this._draft.start;
      const heading = (((start.heading_deg ?? 0) + (right ? -90 : 90)) % 360 + 360) % 360;
      if (heading === 0) delete start.heading_deg;
      else start.heading_deg = heading;
    }
  }

  // Turns what's chosen (a box, card, the start, or all turnable things
  // in a group) a quarter turn left, or right when `right`.
  _turnSelected(right) {
    if (this._group.length) {
      if (this._gesture?.group) return;
      this._change(() => {
        for (const thing of this._group) this._turnThing(thing, right);
      });
      return;
    }
    const selected = this._selected;
    if (!selected) return;
    // Mid-resize keeps `original`'s sides; don't swap them underfoot.
    if (selected.kind === 'obstacles' && this._gesture?.hit?.edge) return;
    this._change(() => this._turnThing(selected, right));
  }

  // --- Checking and saving ---

  _check() {
    this._view.placeThings(this._draft);
    this._checkWanted = true;
    if (!this._checking) this._sendCheck();
  }

  async _sendCheck() {
    this._checking = true;
    this._checkWanted = false;
    const sent = JSON.stringify(this._draft);
    try {
      const response = await fetch('arena/check', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: sent,
      });
      const answer = await response.json();
      if (!response.ok) throw new Error(answer.error);
      this._answer = { sent, ...answer };
      if (this.editing && answer.arena) {
        // The draft may have changed since it was sent.
        this._view.updateArena(answer.arena, this._draft);
      }
    } catch {
      this._answer = { sent, failed: true, problems: [] };
    }
    this._checking = false;
    if (!this.editing) return;
    this._showProblems();
    this._showSaveState();
    if (this._checkWanted) this._sendCheck();
  }

  // Returns whether the newest answer is about the draft as it is.
  _answerIsCurrent() {
    return Boolean(this._answer) && !this._answer.failed
      && this._answer.sent === JSON.stringify(this._draft);
  }

  // Saves the draft to the file it was read from, or `asNew`, to a new
  // file named in the panel.
  async _save(asNew) {
    // Without a list of no stars, which simulators from before stars
    // refuse.
    const { stars, ...rest } = this._draft;
    const value = copy(stars.length ? this._draft : rest);
    const body = { value };
    // The server adds `.json`, which a student may type too.
    if (asNew) body.name = this._elements['editor-name'].value.trim().replace(/\.json$/i, '').trim();
    else Object.assign(body, { file: this._fileName, base: this._base });
    const sent = JSON.stringify(this._draft);
    this._saving = true;
    this._showSaveState();
    this._showStatus('Saving…');
    try {
      const response = await fetch('arena', {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      const answer = await response.json();
      if (response.ok) {
        this._savedJson = sent;
        this._base = value;
        this._fileName = answer.name;
        this._savingAs = false;
        this._elements['editor-name'].value = '';
        this._showStatus(`Saved to ${answer.name}. The simulator now uses this arena, `
          + 'with the robot at its start.');
        // What changed during the save is still unsaved.
        if (!this._dirty()) this._elements['editor-leave-check'].hidden = true;
      } else if (answer.problems) {
        this._answer = { sent, problems: answer.problems };
        this._showProblems();
        this._showStatus('Not saved: the arena has problems.', true);
      } else {
        this._showStatus(`Not saved. ${answer.error}`, true);
      }
    } catch {
      this._showStatus('Not saved: can\'t reach the simulator. Is it running?', true);
    }
    this._saving = false;
    this._showFile();
    this._showSaveState();
  }

  // --- What's where ---

  // Returns the draft's item `selected` names, or `undefined`.
  _item(selected) {
    if (selected.kind === 'start') return this._draft.start;
    return this._draft[selected.kind]?.[selected.index];
  }

  // Returns the box an obstacle, prop or card fills on the floor, or a
  // star fits in: its centre and its sizes along x and y, in cm.
  _footprint(kind, item) {
    const defaults = this._rules.defaults;
    if (kind === 'obstacles') {
      return { x: item.x_cm, y: item.y_cm, w: item.width_cm, d: item.depth_cm };
    }
    if (kind === 'props') {
      const size = item.size_cm ?? (item.shape === 'cube' ? defaults.cube_cm : defaults.ball_cm);
      return { x: item.x_cm, y: item.y_cm, w: size, d: size };
    }
    if (kind === 'stars') {
      const size = item.size_cm ?? defaults.star_cm;
      return { x: item.x_cm, y: item.y_cm, w: size, d: size };
    }
    const sizes = {
      face: () => (item.face_cm ?? defaults.face_cm) * this._rules.card_cm_per_face_cm,
      hand: () => this._rules.hand_card_cm,
      body: () => (item.body_cm ?? defaults.body_cm) * this._rules.card_cm_per_body_cm,
      text: () => {
        const { text_advances: advances, text_margin: margin } = this._rules;
        const longest = Math.max(...item.text.map(
          (line) => [...line].reduce((length, c) => length + (advances[c] ?? 0), 0),
        ));
        return (longest + 2 * margin) * (item.text_cm ?? defaults.text_cm);
      },
      tag: () => (item.tag_cm ?? defaults.tag_cm) * this._rules.card_cm_per_tag_cm,
    };
    const size = sizes[cardPicture(item)]();
    const thickness = this._rules.card_thickness_cm;
    const alongX = Math.round(item.facing_deg / 90) % 2 === 0;
    return {
      x: item.x_cm,
      y: item.y_cm,
      w: alongX ? size : thickness,
      d: alongX ? thickness : size,
    };
  }

  // Returns the corners of the robot at the start, in cm.
  _startCorners() {
    const start = this._draft.start;
    const [fx, fy] = forward(start.heading_deg ?? 0);
    const [rx, ry] = [fy, -fx];
    const halfLength = this._robot.length_cm / 2;
    const halfWidth = this._robot.width_cm / 2;
    return [[1, 1], [1, -1], [-1, -1], [-1, 1]].map(([along, across]) => [
      start.x_cm + along * halfLength * fx + across * halfWidth * rx,
      start.y_cm + along * halfLength * fy + across * halfWidth * ry,
    ]);
  }

  // Returns each track's points, its curves made into points, and the
  // index among them at which each of the draft's points ends: the
  // simulator's, from the newest answer, if it's about the draft as it
  // is; otherwise a rough drawing of the curves, until it answers.
  _trackPoints(index) {
    if (this._answerIsCurrent() && this._answer.arena) {
      return {
        points: this._answer.arena.tracks[index].points,
        ends: this._answer.track_ends[index],
      };
    }
    const points = [];
    const ends = [];
    for (const point of this._draft.tracks[index].points) {
      if (Array.isArray(point)) {
        points.push(point);
      } else if (!points.length) {
        // A curve first, from no point, which the simulator refuses: its
        // centre stands in for it, so the draft can be drawn and chosen
        // while the problem is put right.
        points.push(point.centre);
      } else {
        const [cx, cy] = point.centre;
        const [sx, sy] = points[points.length - 1];
        const radius = Math.hypot(sx - cx, sy - cy);
        const from = Math.atan2(sy - cy, sx - cx);
        const steps = Math.max(1, Math.ceil(Math.abs(point.turn_deg) / ROUGH_CURVE_STEP_DEG));
        for (let i = 1; i <= steps; i++) {
          const angle = from + ((point.turn_deg * Math.PI) / 180) * (i / steps);
          points.push([cx + radius * Math.cos(angle), cy + radius * Math.sin(angle)]);
        }
      }
      ends.push(points.length - 1);
    }
    return { points, ends };
  }

  // Returns the arena point under the pointer `event`.
  _at(event) {
    return this._view.arenaPoint(event.clientX, event.clientY);
  }

  // Returns how many cm `px` pixels are, seen from above.
  _cm(px) {
    return px / this._view.pxPerCm();
  }

  // Returns what's at the arena point `p`: the topmost thing, as
  // `selected` names it, with `edge` for a chosen box's edge or corner,
  // or `centre` for a chosen curve's centre.
  _hit(p) {
    const tolerance = this._cm(HIT_PX);
    const selected = this._selected;
    if (selected?.kind === 'obstacles' && selected.point === undefined) {
      const box = this._footprint('obstacles', this._item(selected));
      const edge = this._edgeAt(box, p, tolerance);
      if (edge) return { ...selected, edge };
    }
    if (selected?.kind === 'tracks' && selected.point !== undefined) {
      const element = this._item(selected).points[selected.point];
      if (!Array.isArray(element)) {
        const [cx, cy] = element.centre;
        if (Math.hypot(p[0] - cx, p[1] - cy) <= tolerance) return { ...selected, centre: true };
      }
    }
    // Track points first: they're small, and sit on other things.
    for (let index = this._draft.tracks.length - 1; index >= 0; index--) {
      const { points, ends } = this._trackPoints(index);
      for (let point = ends.length - 1; point >= 0; point--) {
        const [x, y] = points[ends[point]];
        if (Math.hypot(p[0] - x, p[1] - y) <= tolerance) return { kind: 'tracks', index, point };
      }
    }
    if (this._insideStart(p)) return { kind: 'start', index: 0 };
    for (const kind of ['cards', 'tiles', 'props', 'obstacles', 'stars']) {
      if (kind === 'tiles') {
        const index = this._tileAt(p);
        if (index !== null) return { kind: 'cards', index };
        continue;
      }
      const items = this._draft[kind];
      for (let index = items.length - 1; index >= 0; index--) {
        const box = this._footprint(kind, items[index]);
        // Cards are thin: easier to take hold of with the tolerance.
        const margin = kind === 'cards' ? tolerance : 0;
        if (Math.abs(p[0] - box.x) <= box.w / 2 + margin
          && Math.abs(p[1] - box.y) <= box.d / 2 + margin) {
          return { kind, index };
        }
      }
    }
    for (let index = this._draft.tracks.length - 1; index >= 0; index--) {
      const { points } = this._trackPoints(index);
      for (let i = 1; i < points.length; i++) {
        if (nearestOnSegment(p, points[i - 1], points[i]).distance <= tolerance) {
          return { kind: 'tracks', index };
        }
      }
    }
    return null;
  }

  // Returns whether the floor plan shows the cards' pictures.
  _picturesShown() {
    return this._elements['editor-pictures-shown'].checked;
  }

  // Returns each card's tile on the floor plan, by its middle and size, in
  // pixels as `View.screenPoint` gives them: behind the card, so one on a
  // wall has its tile outside the arena, unless `moved` to clear another's
  // or to stay in the room `setEditing` keeps.
  _tiles() {
    const { width_cm: widthCm, depth_cm: depthCm } = this._draft;
    const wanted = this._draft.cards.map((card, index) => {
      const nameWidth = this._cardNames[index].width + 2 * NAME_MARGIN_PX;
      const [w, h] = this._picturesShown()
        ? [Math.max(PICTURE_PX, nameWidth), PICTURE_PX + NAME_PX]
        : [nameWidth, NAME_PX];
      const [x, y] = this._view.screenPoint(card.x_cm, card.y_cm);
      const [fx, fy] = forward(card.facing_deg);
      // To the wall behind the card, in cm.
      const behind = Math.abs(fy) > 0.5
        ? (fy > 0 ? card.y_cm : depthCm - card.y_cm)
        : (fx > 0 ? card.x_cm : widthCm - card.x_cm);
      const gap = Math.min(
        Math.max(behind * this._view.pxPerCm(), TILE_GAP_PX), TILE_OPEN_GAP_PX,
      );
      // Screen y grows down, where the arena's y grows up.
      return {
        x: x - fx * (gap + w / 2),
        y: y + fy * (gap + h / 2),
        size: [w + TILES_APART_PX, h + TILES_APART_PX],
        across: Math.abs(fy) > 0.5,
      };
    });
    const room = TILE_ROOM_PX + TILES_APART_PX / 2;
    const [left, bottom] = this._view.screenPoint(0, 0);
    const [right, top] = this._view.screenPoint(widthCm, depthCm);
    const bounds = [[left - room, right + room], [top - room, bottom + room]];
    // Kept until they move: `spreadTiles` is slow for a crowd of hundreds.
    const spreadFor = JSON.stringify([wanted, bounds]);
    if (spreadFor !== this._spreadFor) {
      this._spreadFor = spreadFor;
      this._spread = spreadTiles(wanted, bounds).map(([x, y], i) => ({
        x,
        y,
        w: wanted[i].size[0] - TILES_APART_PX,
        h: wanted[i].size[1] - TILES_APART_PX,
        moved: Math.hypot(x - wanted[i].x, y - wanted[i].y) > 1,
      }));
    }
    return this._spread;
  }

  // Returns the index of the card whose tile is at the arena point `p`, or
  // `null`, as for a name alone.
  _tileAt(p) {
    if (!this._picturesShown()) return null;
    const [px, py] = this._view.screenPoint(...p);
    const index = this._tiles().findIndex(
      ({ x, y, w, h }) => Math.abs(px - x) <= w / 2 && Math.abs(py - y) <= h / 2,
    );
    return index < 0 ? null : index;
  }

  _insideStart(p) {
    const start = this._draft.start;
    const [fx, fy] = forward(start.heading_deg ?? 0);
    const dx = p[0] - start.x_cm;
    const dy = p[1] - start.y_cm;
    const along = dx * fx + dy * fy;
    const across = dx * fy - dy * fx;
    return Math.abs(along) <= this._robot.length_cm / 2
      && Math.abs(across) <= this._robot.width_cm / 2;
  }

  // Returns which of `box`'s edges or corners `p` is on: 'left',
  // 'right', 'bottom', 'top', or a corner such as 'top-left'; or `null`.
  // Only the axes `_sizable` allows.
  _edgeAt(box, p, tolerance) {
    const sizable = this._sizable(box, tolerance);
    const withinX = Math.abs(p[0] - box.x) <= box.w / 2 + tolerance;
    const withinY = Math.abs(p[1] - box.y) <= box.d / 2 + tolerance;
    const xEdge = sizable.x && withinY
      ? (Math.abs(p[0] - (box.x - box.w / 2)) <= tolerance ? 'left'
        : Math.abs(p[0] - (box.x + box.w / 2)) <= tolerance ? 'right' : null)
      : null;
    const yEdge = sizable.y && withinX
      ? (Math.abs(p[1] - (box.y - box.d / 2)) <= tolerance ? 'bottom'
        : Math.abs(p[1] - (box.y + box.d / 2)) <= tolerance ? 'top' : null)
      : null;
    if (xEdge && yEdge) return `${yEdge}-${xEdge}`;
    return xEdge ?? yEdge;
  }

  // Returns whether `box`'s edges across x (left and right) and across y
  // (bottom and top) can be taken hold of to size it: only where the box
  // is wide enough that, between them, there's as much again to take
  // hold of to move it: not across a wall, unless zoomed in far.
  _sizable(box, tolerance) {
    return { x: box.w >= 3 * tolerance, y: box.d >= 3 * tolerance };
  }

  // --- Snapping ---

  // Returns the edges along `axis` (0 for x, 1 for y) that a thing snaps
  // to or stands against: the walls', and those of the obstacles, props
  // and cards beside it, but those in `except`, a list of things as `_selected` names
  // one. `across` is the thing's centre and size along the other axis;
  // a thing is beside it when it reaches within `SNAP_PX` of that.
  _edges(axis, except, [acrossCentre, acrossSize]) {
    const edges = [0, axis === 0 ? this._draft.width_cm : this._draft.depth_cm];
    const reach = this._cm(SNAP_PX) + acrossSize / 2;
    for (const kind of ['obstacles', 'props', 'cards']) {
      this._draft[kind].forEach((item, index) => {
        if (except?.some((thing) => thing.kind === kind && thing.index === index)) return;
        const box = this._footprint(kind, item);
        const [centre, size, otherCentre, otherSize] = axis === 0
          ? [box.x, box.w, box.y, box.d]
          : [box.y, box.d, box.x, box.w];
        if (Math.abs(otherCentre - acrossCentre) > reach + otherSize / 2) return;
        edges.push(centre - size / 2, centre + size / 2);
      });
    }
    return edges;
  }

  // Returns whether `box`, as `_footprint` returns one, overlaps an
  // obstacle, prop or card other than `thing` (`boxesOverlap`).
  _overlapsAny(box, thing) {
    return ['obstacles', 'props', 'cards'].some((kind) => this._draft[kind].some((item, index) => {
      if (thing.kind === kind && thing.index === index) return false;
      return boxesOverlap(box, this._footprint(kind, item));
    }));
  }

  // Returns which side of `thing`, whose footprint is `box`
  // (`_footprint`), stands against an edge along `axis` (`_edges`, but
  // its own), and that edge: `{ side, edge }`, `side` -1 for its low
  // side and 1 for its high one; or `null`.
  _against(axis, box, thing) {
    const [centre, size, across] = axis === 0
      ? [box.x, box.w, [box.y, box.d]]
      : [box.y, box.d, [box.x, box.w]];
    for (const edge of this._edges(axis, [thing], across)) {
      for (const side of [-1, 1]) {
        if (Math.abs(centre + (side * size) / 2 - edge) < AGAINST_CM) return { side, edge };
      }
    }
    return null;
  }

  // Returns `centre` moved along `axis` so that one side of a thing
  // `size` across meets an edge within reach (`_edges`, with `across`),
  // or else so that its low side, or its centre when `byCentre`, is on
  // the grid; then moved inside the walls, if it fits between them, as
  // meeting a wall's edge from outside, or the grid on or past a wall,
  // would put it in the wall. Neither when `free`: to 0.1 cm.
  _snapAxis(centre, size, axis, across, except, free, byCentre) {
    if (free) return rounded(centre, 1);
    const reach = this._cm(SNAP_PX);
    let best = null;
    for (const edge of this._edges(axis, except, across)) {
      for (const side of [-1, 1]) {
        const moved = middleAgainst(edge, side, size);
        const distance = Math.abs(moved - centre);
        if (distance <= reach && (best === null || distance < best.distance)) {
          best = { moved, distance };
        }
      }
    }
    let snapped;
    if (best) snapped = best.moved;
    else if (byCentre) snapped = Math.round(centre / GRID_CM) * GRID_CM;
    else snapped = Math.round((centre - size / 2) / GRID_CM) * GRID_CM + size / 2;
    const length = axis === 0 ? this._draft.width_cm : this._draft.depth_cm;
    if (size <= length) {
      snapped = Math.min(
        Math.max(snapped, middleAgainst(0, -1, size)),
        middleAgainst(length, 1, size),
      );
    }
    return rounded(snapped, 3);
  }

  _snapGrid(value, free) {
    return free ? rounded(value, 1) : rounded(Math.round(value / GRID_CM) * GRID_CM);
  }

  // Returns where a track's point placed at `p` goes: onto a point of a
  // track within reach, exactly, so the tracks share it; or onto a
  // straight piece within reach, with `insert` saying where in which
  // track to add it; or onto the grid. Neither onto the point `except`
  // names, `[track, point]`. `free` snaps to nothing.
  _snapTrackPoint(p, free, except) {
    if (free) return { point: [rounded(p[0], 1), rounded(p[1], 1)] };
    const reach = this._cm(SNAP_PX);
    let best = null;
    this._draft.tracks.forEach((_, index) => {
      const { points, ends } = this._trackPoints(index);
      const exceptPoint = except && except[0] === index ? points[ends[except[1]]] : null;
      for (const point of points) {
        if (exceptPoint && samePoint(point, exceptPoint)) continue;
        const distance = Math.hypot(p[0] - point[0], p[1] - point[1]);
        if (distance <= reach && (!best || distance < best.distance)) best = { point, distance };
      }
    });
    if (best) return { point: [...best.point] };
    const grid = [this._snapGrid(p[0]), this._snapGrid(p[1])];
    for (let index = 0; index < this._draft.tracks.length; index++) {
      const track = this._draft.tracks[index];
      const { points, ends } = this._trackPoints(index);
      for (let element = 1; element < track.points.length; element++) {
        // Only a straight piece: a curve's points are the simulator's.
        if (!Array.isArray(track.points[element])) continue;
        const a = points[ends[element - 1]];
        const b = points[ends[element]];
        const near = nearestOnSegment(p, a, b);
        if (near.distance > reach) continue;
        // The grid's point, if it's on the piece; or the nearest.
        const onGrid = nearestOnSegment(grid, a, b).distance < 0.01;
        const point = onGrid ? grid : [rounded(near.point[0], 1), rounded(near.point[1], 1)];
        if (samePoint(point, a) || samePoint(point, b)) return { point: [...point] };
        return { point, insert: { track: index, before: element } };
      }
    }
    return { point: grid };
  }

  // Adds each point to a track's straight piece, as `_snapTrackPoint`'s
  // `insert` beside it says, without making a change of its own. Each
  // `insert` is as the draft was before any of them.
  _insert(...inserts) {
    const later = inserts
      .filter(([, insert]) => insert)
      .sort(([, a], [, b]) => b.track - a.track || b.before - a.before);
    for (const [point, insert] of later) {
      this._draft.tracks[insert.track].points.splice(insert.before, 0, [...point]);
    }
  }

  // --- The pointer ---

  _onPointerDown(event) {
    if (!this.editing || event.button !== 0) return;
    // A field being typed into keeps what's typed: blurring it fires its
    // `change` now, before this press chooses or changes anything. The
    // browser blurs it only after this handler, by when choosing another
    // thing has removed it, and Safari then drops what was typed.
    document.activeElement?.blur?.();
    if (this._chooser.isOpen) {
      // Only that: not choosing something else, or adding something.
      this._chooser.close();
      return;
    }
    const p = this._at(event);
    this._pointer = p;
    this._markOverlayDirty();
    this._gesture = {
      start: p,
      startClient: [event.clientX, event.clientY],
      dragged: false,
      before: JSON.stringify(this._draft),
    };
    if (this._tool === 'select') {
      const hit = this._hit(p);
      const groupable = hit && !hit.edge && !hit.centre && GROUPED.includes(hit.kind)
        && (hit.point === undefined || hit.kind === 'tracks');
      if (event.shiftKey) {
        if (groupable) this._toggleChosen(hit);
      } else if (groupable && this._inGroup(hit.kind, hit.index)) {
        // Takes hold of them all, by this one; a track by the whole of it.
        const thing = { kind: hit.kind, index: hit.index };
        this._gesture.hit = thing;
        this._gesture.original = copy(this._item(thing));
        this._gesture.group = this._group.map((other) => ({
          ...other,
          original: copy(this._item(other)),
        }));
        this._gesture.tracks = this._trackMove(this._group
          .filter((other) => other.kind === 'tracks')
          .map((other) => other.index));
      } else if (hit) {
        this._select({ kind: hit.kind, index: hit.index, point: hit.point });
        this._gesture.hit = hit;
        this._gesture.original = copy(this._item(hit));
        if (hit.kind === 'tracks' && hit.point === undefined) {
          this._gesture.tracks = this._trackMove([hit.index]);
        }
      } else {
        this._select(null);
        this._gesture.marquee = true;
      }
    }
    this._view.canvas.setPointerCapture(event.pointerId);
  }

  _onPointerMove(event) {
    if (!this.editing) return;
    const p = this._at(event);
    this._pointer = p;
    this._free = event.altKey;
    this._markOverlayDirty();
    this._backIfShiftLetGo(event);
    const gesture = this._gesture;
    if (!gesture) {
      if (this._tool === 'select') {
        const hit = this._hit(p);
        const cursors = {
          left: 'ew-resize',
          right: 'ew-resize',
          bottom: 'ns-resize',
          top: 'ns-resize',
          'top-left': 'nwse-resize',
          'bottom-right': 'nwse-resize',
          'top-right': 'nesw-resize',
          'bottom-left': 'nesw-resize',
        };
        this._view.canvas.style.cursor = hit ? (cursors[hit.edge] ?? 'move') : '';
      }
      return;
    }
    const moved = Math.hypot(
      event.clientX - gesture.startClient[0],
      event.clientY - gesture.startClient[1],
    );
    if (moved >= DRAG_PX) gesture.dragged = true;
    if (!gesture.dragged) return;
    if (this._tool === 'select' && gesture.group) {
      this._dragGroup(gesture, p, event.altKey);
      this._check();
    } else if (this._tool === 'select' && gesture.hit) {
      this._drag(gesture, p, event.altKey);
      this._showSelected();
      this._check();
    }
  }

  _onPointerUp(event) {
    if (!this.editing || event.button !== 0 || !this._gesture) return;
    const gesture = this._gesture;
    this._gesture = null;
    this._markOverlayDirty();
    const p = this._at(event);
    const free = event.altKey;
    if (this._tool === 'select') {
      if (gesture.marquee && gesture.dragged) {
        this._chooseIn(gesture.start, p);
      } else if (gesture.dragged) {
        if (gesture.insert) this._insert(gesture.insert);
        this._committed(gesture.before);
      }
    } else if (this._tool === 'box') {
      this._addBox(gesture, p, free);
    } else if (this._tool === 'wall') {
      // A drag too short for a wall is a click that slipped.
      const drawn = gesture.dragged && !this._drawing
        && this._addWall(this._wallPoint(gesture.start, free), p, free);
      if (!drawn) this._addWallPoint(p, free);
    } else if (this._tool === 'prop') {
      this._addProp(p, free);
    } else if (this._tool === 'card') {
      this._addCard(p, free);
    } else if (this._tool === 'star') {
      this._addStar(p, free);
    } else if (this._tool === 'track') {
      this._addTrackPoint(p, free);
    }
    // A box too small to add leaves the tool on, to try again.
    const added = ADDS_ONE.includes(this._tool)
      && JSON.stringify(this._draft) !== gesture.before;
    if (added) this._keptOn = true;
    this._backIfShiftLetGo(event);
  }

  // Moves what `gesture` took hold of to follow the pointer at `p`.
  _drag(gesture, p, free) {
    const hit = gesture.hit;
    const original = gesture.original;
    const dx = p[0] - gesture.start[0];
    const dy = p[1] - gesture.start[1];
    const item = this._item(hit);
    if (hit.kind === 'start') {
      item.x_cm = this._snapGrid(original.x_cm + dx, free);
      item.y_cm = this._snapGrid(original.y_cm + dy, free);
    } else if (hit.kind === 'tracks') {
      if (hit.point !== undefined) this._dragTrackPoint(hit, original, p, free);
      else this._moveTracks(gesture.tracks, this._snapGrid(dx, free), this._snapGrid(dy, free));
    } else if (hit.edge) {
      this._dragEdge(hit, original, p, free);
    } else {
      // Its sizes as it is now, not `original`'s: a box or card turned
      // (`_turnSelected`) while held swaps them.
      const box = this._footprint(hit.kind, item);
      const byCentre = hit.kind !== 'obstacles';
      const y = original.y_cm + dy;
      item.x_cm = this._snapAxis(original.x_cm + dx, box.w, 0, [y, box.d], [hit], free, byCentre);
      item.y_cm = this._snapAxis(y, box.d, 1, [item.x_cm, box.w], [hit], free, byCentre);
    }
  }

  // Moves every thing in `gesture.group` by as far as the one it took
  // hold of moves, which snaps as it would alone, but not to the others.
  // Taken hold of by a track, they move by whole steps of the grid, so
  // its points on the grid stay on it.
  _dragGroup(gesture, p, free) {
    const hit = gesture.hit;
    const original = gesture.original;
    const dx = p[0] - gesture.start[0];
    const dy = p[1] - gesture.start[1];
    let moveX;
    let moveY;
    if (hit.kind === 'tracks') {
      [moveX, moveY] = [this._snapGrid(dx, free), this._snapGrid(dy, free)];
    } else {
      let to;
      if (hit.kind === 'start') {
        to = [this._snapGrid(original.x_cm + dx, free), this._snapGrid(original.y_cm + dy, free)];
      } else {
        const box = this._footprint(hit.kind, original);
        const byCentre = hit.kind !== 'obstacles';
        const y = original.y_cm + dy;
        const x = this._snapAxis(original.x_cm + dx, box.w, 0, [y, box.d], gesture.group, free, byCentre);
        to = [x, this._snapAxis(y, box.d, 1, [x, box.w], gesture.group, free, byCentre)];
      }
      [moveX, moveY] = [to[0] - original.x_cm, to[1] - original.y_cm];
      if (gesture.tracks.tracks.length) {
        // To 0.01 cm, as a track's points are, and short of the edge it
        // came up to rather than past it.
        [moveX, moveY] = [moveX, moveY]
          .map((move) => Math.trunc(rounded(move * 100, 4)) / 100);
      }
    }
    for (const thing of gesture.group) {
      if (thing.kind === 'tracks') continue;
      const item = this._item(thing);
      item.x_cm = rounded(thing.original.x_cm + moveX, 3);
      item.y_cm = rounded(thing.original.y_cm + moveY, 3);
    }
    this._moveTracks(gesture.tracks, moveX, moveY);
  }

  // Returns what `_moveTracks` needs to move the tracks `indices`, as the
  // draft has them now: their points, and each point of another track
  // that's one of their points, where it joins them. A join at one of
  // their curves' ends is found only once the simulator has answered
  // for the draft as it is (`_trackPoints`): until then, the curve's end
  // is a rough one, which no other track's point is.
  _trackMove(indices) {
    const moving = new Set(indices);
    const tracks = indices.map((index) => ({
      index,
      points: copy(this._draft.tracks[index].points),
    }));
    const ends = indices.flatMap((index) => {
      const { points, ends: at } = this._trackPoints(index);
      return at.map((end) => points[end]);
    });
    const joins = [];
    this._draft.tracks.forEach((track, index) => {
      if (moving.has(index)) return;
      track.points.forEach((point, at) => {
        if (Array.isArray(point) && ends.some((end) => samePoint(end, point))) {
          joins.push({ index, at, point: [...point] });
        }
      });
    });
    return { tracks, joins };
  }

  // Moves the tracks of `move`, from `_trackMove`, by `dx` and `dy` cm
  // from where they were, their curves' centres with them, and pulls
  // the points that join them along. A join at another track's curve's
  // end can't follow: the simulator works that end out from the curve.
  _moveTracks(move, dx, dy) {
    for (const { index, points } of move.tracks) {
      this._draft.tracks[index].points = movedPoints(points, dx, dy);
    }
    for (const { index, at, point } of move.joins) {
      this._draft.tracks[index].points[at] = movedPoint(point, dx, dy);
    }
  }

  // Moves one or two of a box's edges, keeping each opposite one where
  // it was.
  _dragEdge(hit, original, p, free) {
    const item = this._item(hit);
    const edges = hit.edge.split('-');
    // Returns the box's sides along `axis` with the dragged one at
    // `edge`: at least 1 cm apart, as a box of no size can't be taken
    // hold of.
    const sidesFor = (axis, edge, movingLow) => {
      const [centreKey, sizeKey] = axis === 0 ? ['x_cm', 'width_cm'] : ['y_cm', 'depth_cm'];
      const low = original[centreKey] - original[sizeKey] / 2;
      const high = original[centreKey] + original[sizeKey] / 2;
      return movingLow ? [Math.min(edge, high - 1), high] : [low, Math.max(edge, low + 1)];
    };
    const sizeAxis = (side, across) => {
      const horizontal = side === 'left' || side === 'right';
      const axis = horizontal ? 0 : 1;
      const [centreKey, sizeKey] = horizontal ? ['x_cm', 'width_cm'] : ['y_cm', 'depth_cm'];
      const movingLow = side === 'left' || side === 'bottom';
      const sides = (edge) => sidesFor(axis, edge, movingLow);
      let edge = p[axis];
      if (free) {
        edge = rounded(edge, 1);
      } else {
        const reach = this._cm(SNAP_PX);
        const near = this._edges(axis, [hit], across)
          .filter((other) => Math.abs(other - edge) <= reach)
          .sort((a, b) => Math.abs(a - edge) - Math.abs(b - edge));
        // Both sides of a wall can be within reach: the one that stops
        // short of it, rather than the one across it.
        const clear = near.find((other) => {
          const [from, to] = sides(other);
          const [centre, size] = [(from + to) / 2, to - from];
          return !this._overlapsAny(horizontal
            ? { x: centre, y: across[0], w: size, d: across[1] }
            : { x: across[0], y: centre, w: across[1], d: size }, hit);
        });
        edge = clear ?? near[0] ?? this._snapGrid(edge);
      }
      const { middle, size } = filling(...sides(edge));
      item[centreKey] = middle;
      item[sizeKey] = size;
    };
    const xSide = edges.find((side) => side === 'left' || side === 'right');
    const ySide = edges.find((side) => side === 'bottom' || side === 'top');
    if (xSide) {
      const [y0, y1] = ySide
        ? sidesFor(1, p[1], ySide === 'bottom')
        : [original.y_cm - original.depth_cm / 2, original.y_cm + original.depth_cm / 2];
      sizeAxis(xSide, [(y0 + y1) / 2, y1 - y0]);
    }
    if (ySide) {
      const acrossX = xSide ? [item.x_cm, item.width_cm] : [original.x_cm, original.width_cm];
      sizeAxis(ySide, acrossX);
    }
  }

  // Moves a track's point, and every straight point of every track
  // that's the same point, so tracks that share it still do. A curve's
  // point is its end: moving it changes how far the curve turns.
  _dragTrackPoint(hit, original, p, free) {
    const track = this._draft.tracks[hit.index];
    const element = track.points[hit.point];
    const originalElement = original.points[hit.point];
    // The draft before the drag.
    const before = JSON.parse(this._gesture?.before ?? JSON.stringify(this._draft));
    if (!Array.isArray(element)) {
      if (hit.centre) {
        element.centre = [this._snapGrid(p[0], free), this._snapGrid(p[1], free)];
        this._followJoins(before, hit.index, hit.point);
        return;
      }
      // A curve first in a track isn't one the simulator reads.
      if (hit.point === 0) return;
      const { points, ends } = this._trackPoints(hit.index);
      const from = points[ends[hit.point - 1]];
      const [cx, cy] = element.centre;
      const start = Math.atan2(from[1] - cy, from[0] - cx);
      const at = Math.atan2(p[1] - cy, p[0] - cx);
      let turn = ((at - start) * 180) / Math.PI;
      // The same way round as it was, by a step.
      turn = originalElement.turn_deg > 0 ? ((turn % 360) + 360) % 360 : -((((-turn) % 360) + 360) % 360);
      const step = free ? 1 : TURN_STEP_DEG;
      turn = Math.round(turn / step) * step;
      if (turn === 0) turn = originalElement.turn_deg > 0 ? step : -step;
      element.turn_deg = turn;
      this._followJoins(before, hit.index, hit.point);
      return;
    }
    const { point: target, insert } = this._snapTrackPoint(p, free, [hit.index, hit.point]);
    // Onto another track's straight piece: that track gets the point when
    // the drag ends, as when a track is drawn from there (`_onPointerUp`).
    if (this._gesture) {
      this._gesture.insert = insert && insert.track !== hit.index ? [target, insert] : null;
    }
    const was = originalElement;
    // Every point that was the same point, from the draft before the drag.
    before.tracks.forEach((other, index) => {
      other.points.forEach((point, at) => {
        if (Array.isArray(point) && samePoint(point, was)) {
          this._draft.tracks[index].points[at] = [...target];
        }
      });
    });
  }

  // Moves every straight point of every track that was where point
  // `element` of track `index` ended in `before`, a copy of the draft
  // before that point changed, to where it ends now, so tracks that
  // joined it there still do. Not that point itself, nor, for a curve's
  // end, the straight point the curve is worked out from (`trackEnds`):
  // moving that would move the end again.
  _followJoins(before, index, element) {
    const points = this._draft.tracks[index].points;
    const was = trackEnds(before.tracks[index].points, this._rules)[element];
    const now = trackEnds(points, this._rules)[element];
    if (!was || !now) return;
    let from = element;
    while (from > 0 && !Array.isArray(points[from])) from--;
    before.tracks.forEach((track, other) => {
      track.points.forEach((point, at) => {
        if (Array.isArray(point) && samePoint(point, was) && !(other === index && at === from)) {
          this._draft.tracks[other].points[at] = [...now];
        }
      });
    });
  }

  _placedBox(p, free) {
    return {
      x_cm: this._snapAxis(p[0], NEW_BOX_CM, 0, [p[1], NEW_BOX_CM], null, free, false),
      y_cm: this._snapAxis(p[1], NEW_BOX_CM, 1, [p[0], NEW_BOX_CM], null, free, false),
      width_cm: NEW_BOX_CM,
      depth_cm: NEW_BOX_CM,
      height_cm: NEW_BOX_CM,
    };
  }

  _addBox(gesture, p, free) {
    const obstacle = gesture.dragged
      ? this._draggedBox(gesture.start, p, free)
      : this._placedBox(p, free);
    if (!obstacle) return;
    this._change(() => this._draft.obstacles.push(obstacle));
    this._select({ kind: 'obstacles', index: this._draft.obstacles.length - 1 });
  }

  // Returns the box a drag from `start` to `end` fills, its sides on the
  // grid unless `free`; `null` when it's under 1 cm across either way.
  _draggedBox(start, end, free) {
    const x0 = this._snapGrid(Math.min(start[0], end[0]), free);
    const x1 = this._snapGrid(Math.max(start[0], end[0]), free);
    const y0 = this._snapGrid(Math.min(start[1], end[1]), free);
    const y1 = this._snapGrid(Math.max(start[1], end[1]), free);
    if (x1 - x0 < 1 || y1 - y0 < 1) return null;
    return {
      x_cm: rounded((x0 + x1) / 2),
      y_cm: rounded((y0 + y1) / 2),
      width_cm: rounded(x1 - x0),
      depth_cm: rounded(y1 - y0),
      height_cm: NEW_BOX_CM,
    };
  }

  // Returns where a wall drawn from `p` starts: on the grid unless `free`,
  // and not outside the arena.
  _wallPoint(p, free) {
    return [this._draft.width_cm, this._draft.depth_cm]
      .map((length, axis) => Math.min(Math.max(this._snapGrid(p[axis], free), 0), length));
  }

  // Returns where a wall drawn from `start`, from `_wallPoint`, to `p`
  // ends: along x or y from `start`, whichever `p` is further along.
  _wallEnd(start, p, free) {
    const [x, y] = this._wallPoint(p, free);
    const alongX = Math.abs(p[0] - start[0]) >= Math.abs(p[1] - start[1]);
    return alongX ? [x, start[1]] : [start[0], y];
  }

  // Returns the wall from `start` to `end`, in line along x or y, joined
  // to the obstacles it meets, so that none overlap: `{ walls, joined }`.
  // `walls` are the boxes it fills, in order along it: none where an
  // obstacle already stands, so two for a wall that crosses another, or
  // none at all. `joined` has the obstacles it changes, by index: a wall
  // across it that ends on its middle line goes on to fill the corner, or
  // stops at its side where it carries on past. Unless `free`, its own
  // ends go on to an edge they'd stop just short of. `null` when it's
  // under 1 cm long.
  //
  // A wall is a box, so files, the camera and vision need nothing new;
  // a `walls` list of its own could be drawn as the arena's walls are,
  // at the cost of a new kind in the file format, `Arena`, `camera.py` and
  // the view.
  _wall(start, end, free) {
    const alongX = start[1] === end[1];
    const [along, across] = alongX ? [0, 1] : [1, 0];
    const drawnFrom = Math.min(start[along], end[along]);
    const drawnTo = Math.max(start[along], end[along]);
    if (drawnTo - drawnFrom < 1) return null;
    const middle = start[across];
    const thickness = this._rules.wall_thickness_cm;
    const half = thickness / 2;
    const [lengthAlong, lengthAcross] = alongX
      ? [this._draft.width_cm, this._draft.depth_cm]
      : [this._draft.depth_cm, this._draft.width_cm];

    // The obstacles as the box each fills: from `a0` to `a1` along the
    // wall, and `c0` to `c1` across it.
    const boxes = this._draft.obstacles.map((item) => {
      const { x, y, w, d } = this._footprint('obstacles', item);
      const [a, c, sizeAlong, sizeAcross] = alongX ? [x, y, w, d] : [y, x, d, w];
      return {
        a0: a - sizeAlong / 2, a1: a + sizeAlong / 2, c0: c - sizeAcross / 2, c1: c + sizeAcross / 2,
      };
    });
    const overlap = (one, other) => one.a0 < other.a1 - AGAINST_CM && other.a0 < one.a1 - AGAINST_CM
      && one.c0 < other.c1 - AGAINST_CM && other.c0 < one.c1 - AGAINST_CM;
    // Returns the obstacle that fills `box`, `height` high.
    const obstacle = ({ a0, a1, c0, c1 }, height) => {
      const { middle: a, size: sizeAlong } = filling(a0, a1);
      const { middle: c, size: sizeAcross } = filling(c0, c1);
      return {
        x_cm: alongX ? a : c,
        y_cm: alongX ? c : a,
        width_cm: alongX ? sizeAlong : sizeAcross,
        depth_cm: alongX ? sizeAcross : sizeAlong,
        height_cm: height,
      };
    };

    const joined = new Map();
    boxes.forEach((box, index) => {
      if (Math.abs(box.a1 - box.a0 - thickness) > AGAINST_CM) return;
      const at = (box.a0 + box.a1) / 2;
      if (at <= drawnFrom - half || at >= drawnTo + half) return;
      const atEnd = at < drawnFrom + half || at > drawnTo - half;
      const by = atEnd ? half : -half;
      const changed = { ...box };
      if (Math.abs(box.c0 - middle) < AGAINST_CM) changed.c0 -= by;
      else if (Math.abs(box.c1 - middle) < AGAINST_CM) changed.c1 += by;
      else return;
      if (changed.c1 - changed.c0 < 1 || changed.c0 < 0 || changed.c1 > lengthAcross) return;
      if (boxes.some((other, i) => i !== index && overlap(changed, other))) return;
      boxes[index] = changed;
      joined.set(index, obstacle(changed, this._draft.obstacles[index].height_cm));
    });

    const beside = boxes
      .filter(({ c0, c1 }) => c0 < middle + half - AGAINST_CM && c1 > middle - half + AGAINST_CM)
      .sort((a, b) => a.a0 - b.a0);
    let [from, to] = [drawnFrom, drawnTo];
    if (!free) {
      // Returns the nearest of `edges` on from `end`, the way `way` goes
      // (1 or -1), within half a grid's step; or `end`.
      const onTo = (end, edges, way) => {
        const gaps = edges.map((edge) => (edge - end) * way)
          .filter((gap) => gap >= 0 && gap <= GRID_CM / 2);
        return gaps.length ? end + way * Math.min(...gaps) : end;
      };
      from = onTo(from, [0, ...beside.map(({ a1 }) => a1)], -1);
      to = onTo(to, [lengthAlong, ...beside.map(({ a0 }) => a0)], 1);
    }
    const walls = [];
    const add = (a0, a1) => {
      // Not a stub past the obstacle an end is in.
      if (Math.min(a1, drawnTo) - Math.max(a0, drawnFrom) < 1) return;
      walls.push(obstacle(
        { a0, a1, c0: middle - half, c1: middle + half },
        this._draft.wall_height_cm ?? this._rules.defaults.wall_height_cm,
      ));
    };
    for (const { a0, a1 } of beside) {
      if (a1 <= from) continue;
      if (a0 >= to) break;
      add(from, a0);
      from = a1;
    }
    add(from, to);
    return { walls, joined };
  }

  // Adds the wall from `start`, from `_wallPoint`, to where `_wallEnd` has
  // it end, and chooses it. Returns that end, or `null` when it's too
  // short for a wall.
  _addWall(start, p, free) {
    const end = this._wallEnd(start, p, free);
    const wall = this._wall(start, end, free);
    if (!wall) return null;
    const obstacles = this._draft.obstacles;
    const first = obstacles.length;
    this._change(() => {
      for (const [index, obstacle] of wall.joined) obstacles[index] = obstacle;
      obstacles.push(...wall.walls);
    });
    if (wall.walls.length) {
      this._choose(wall.walls.map((_, i) => ({ kind: 'obstacles', index: first + i })));
    } else {
      this._select(null);
    }
    return end;
  }

  // Starts drawing walls at `p`, or adds one from the last point to it.
  _addWallPoint(p, free) {
    if (!this._drawing) {
      // `index` is a track's: `null`, as none is being drawn. `before` has
      // the obstacles as they were before each wall.
      this._drawing = { index: null, points: [this._wallPoint(p, free)], before: [] };
      return;
    }
    const { points, before } = this._drawing;
    const obstacles = copy(this._draft.obstacles);
    const end = this._addWall(points.at(-1), p, free);
    if (!end) return;
    points.push(end);
    before.push(obstacles);
    if (samePoint(end, points[0])) this._endDrawing();
  }

  _placedProp(p, free) {
    const prop = {
      shape: this._elements['editor-prop-shape'].value,
      colour: this._elements['editor-prop-colour'].value,
    };
    const size = this._footprint('props', prop).w;
    prop.x_cm = this._snapAxis(p[0], size, 0, [p[1], size], null, free, true);
    prop.y_cm = this._snapAxis(p[1], size, 1, [prop.x_cm, size], null, free, true);
    return prop;
  }

  _addProp(p, free) {
    const prop = this._placedProp(p, free);
    this._change(() => this._draft.props.push(prop));
    this._select({ kind: 'props', index: this._draft.props.length - 1 });
  }

  _placedStar(p, free) {
    const star = this._starCm === undefined ? {} : { size_cm: this._starCm };
    const size = this._footprint('stars', star).w;
    star.x_cm = this._snapAxis(p[0], size, 0, [p[1], size], null, free, true);
    star.y_cm = this._snapAxis(p[1], size, 1, [star.x_cm, size], null, free, true);
    return star;
  }

  _addStar(p, free) {
    const star = this._placedStar(p, free);
    this._change(() => this._draft.stars.push(star));
    this._select({ kind: 'stars', index: this._draft.stars.length - 1 });
  }

  _placedCard(p, free) {
    const { width_cm: width, depth_cm: depth } = this._draft;
    // The nearest wall, and the way a card against it faces: away.
    const walls = [[p[0], 270], [width - p[0], 90], [p[1], 0], [depth - p[1], 180]];
    const [distance, facing] = walls.reduce((a, b) => (b[0] < a[0] ? b : a));
    const card = this._cardTemplate
      ? { ...copy(this._cardTemplate), facing_deg: facing }
      : { tag_id: this._nextTagId(), facing_deg: facing };
    if ('tag_id' in card) card.tag_id = this._nextTagId();
    const box = this._footprint('cards', card);
    if (distance <= CARD_TO_WALL_CM && !free) {
      const half = facing === 270 || facing === 90 ? box.w / 2 : box.d / 2;
      card.x_cm = facing === 270 ? half : facing === 90 ? width - half
        : this._snapAxis(p[0], box.w, 0, [p[1], box.d], null, free, true);
      card.y_cm = facing === 0 ? half : facing === 180 ? depth - half
        : this._snapAxis(p[1], box.d, 1, [p[0], box.w], null, free, true);
      card.x_cm = rounded(card.x_cm, 3);
      card.y_cm = rounded(card.y_cm, 3);
    } else {
      card.x_cm = this._snapAxis(p[0], box.w, 0, [p[1], box.d], null, free, true);
      card.y_cm = this._snapAxis(p[1], box.d, 1, [card.x_cm, box.w], null, free, true);
    }
    return card;
  }

  _addCard(p, free) {
    const card = this._placedCard(p, free);
    this._change(() => this._draft.cards.push(card));
    this._select({ kind: 'cards', index: this._draft.cards.length - 1 });
  }

  // Returns the lowest tag ID no card has, or 0 if every one has.
  _nextTagId() {
    const used = new Set(this._draft.cards.map((card) => card.tag_id));
    for (let id = 0; id < this._rules.tag_ids; id++) if (!used.has(id)) return id;
    return 0;
  }

  // Returns whether `point` of track `index` is the first or last point
  // of a non-loop track, which can be drawn on from.
  _isOpenTrackEnd(index, point) {
    const track = this._draft.tracks[index];
    if (!track || track.points.length < 2) return false;
    if (point !== 0 && point !== track.points.length - 1) return false;
    if (!Array.isArray(track.points[0])) return false;
    const ends = trackEnds(track.points, this._rules);
    const first = ends[0];
    const last = ends.at(-1);
    return Boolean(first && last) && !samePoint(first, last);
  }

  // Starts drawing on from an open end (`point` 0 or last) of track
  // `index`, keeping the track chosen.
  _continueTrack(index, point) {
    if (!this._isOpenTrackEnd(index, point)) return;
    this._setTool('track');
    this._drawing = {
      index,
      atStart: point === 0,
      curve: this._elements['editor-curve'].checked,
    };
    this._select({ kind: 'tracks', index });
  }

  // Inserts a point into a straight track piece at `p` (snapped to the
  // grid if on the piece, unless `free`) and chooses it.
  _insertTrackPointAt(p, free) {
    const hit = this._hit(p);
    if (hit?.kind !== 'tracks' || hit.point !== undefined) return;
    const tolerance = this._cm(HIT_PX);
    const grid = [this._snapGrid(p[0]), this._snapGrid(p[1])];
    const track = this._draft.tracks[hit.index];
    const { points, ends } = this._trackPoints(hit.index);
    for (let element = 1; element < track.points.length; element++) {
      if (!Array.isArray(track.points[element])) continue;
      const a = points[ends[element - 1]];
      const b = points[ends[element]];
      const near = nearestOnSegment(p, a, b);
      if (near.distance > tolerance) continue;
      const onGrid = !free && nearestOnSegment(grid, a, b).distance < 0.01;
      const point = onGrid ? grid : [rounded(near.point[0], 1), rounded(near.point[1], 1)];
      if (samePoint(point, a) || samePoint(point, b)) return;
      this._change(() => track.points.splice(element, 0, point));
      this._select({ kind: 'tracks', index: hit.index, point: element });
      return;
    }
  }

  // Returns the point that the track being drawn (`drawing`) continues
  // from.
  _drawingEnd(drawing) {
    if (drawing.index === null) return drawing.first;
    const { points } = this._trackPoints(drawing.index);
    return drawing.atStart ? points[0] : points.at(-1);
  }

  _addTrackPoint(p, free) {
    const drawing = this._drawing;
    if (!drawing) {
      const { point, insert } = this._snapTrackPoint(p, free);
      this._drawing = {
        index: null,
        first: point,
        insert,
        curve: this._elements['editor-curve'].checked,
      };
      return;
    }
    if (drawing.index === null) {
      const { point, insert } = this._snapTrackPoint(p, free);
      if (samePoint(point, drawing.first)) return;
      this._change(() => {
        // Tracks that a new one joins partway get the point too.
        this._insert([point, insert], [drawing.first, drawing.insert]);
        this._draft.tracks.push({ points: [[...drawing.first], point] });
      });
      drawing.index = this._draft.tracks.length - 1;
      this._select({ kind: 'tracks', index: drawing.index });
      return;
    }
    const track = this._draft.tracks[drawing.index];
    const { points } = this._trackPoints(drawing.index);
    const activeEnd = drawing.atStart ? points[0] : points.at(-1);
    const otherEnd = drawing.atStart ? points.at(-1) : points[0];
    if (drawing.curve) {
      const curve = this._curveTo(drawing.index, p, free, drawing.atStart);
      if (curve) {
        if (!drawing.atStart) {
          this._change(() => track.points.push(curve));
          return;
        }
        const newStart = curveEnd(activeEnd, curve.centre, curve.turn_deg, this._rules);
        if (!newStart) return;
        const reversed = { centre: curve.centre, turn_deg: -curve.turn_deg };
        const joinedEnd = curveEnd(newStart, reversed.centre, reversed.turn_deg, this._rules);
        this._change(() => {
          track.points.splice(0, 1, newStart, reversed);
          if (joinedEnd && !samePoint(joinedEnd, activeEnd)) {
            this._draft.tracks.forEach((other, index) => {
              if (index === drawing.index) return;
              other.points.forEach((pt, at) => {
                if (Array.isArray(pt) && samePoint(pt, activeEnd)) {
                  other.points[at] = [...joinedEnd];
                }
              });
            });
          }
        });
        return;
      }
    }
    const endIndex = drawing.atStart ? 0 : track.points.length - 1;
    const { point, insert } = this._snapTrackPoint(p, free, [drawing.index, endIndex]);
    if (samePoint(point, activeEnd)) return;
    const closes = samePoint(point, otherEnd);
    this._change(() => {
      if (insert?.track !== drawing.index) this._insert([point, insert]);
      if (drawing.atStart) track.points.unshift(point);
      else track.points.push(point);
    });
    if (closes) this._endDrawing();
  }

  // Returns a curve from the active end of track `index` (its first
  // point when `atStart`, else its last), going on in the direction it
  // ends in, to near `p`: as near as its centre and turn, rounded as a
  // file has them, allow. `null` when the track has no direction yet, or
  // `p` is straight ahead or behind.
  _curveTo(index, p, free, atStart = false) {
    const { points } = this._trackPoints(index);
    if (points.length < 2) return null;
    const end = atStart ? points[0] : points[points.length - 1];
    const before = atStart ? points[1] : points[points.length - 2];
    const length = Math.hypot(end[0] - before[0], end[1] - before[1]);
    const direction = [(end[0] - before[0]) / length, (end[1] - before[1]) / length];
    const target = free ? p : [this._snapGrid(p[0]), this._snapGrid(p[1])];
    // Left of the direction, where a left turn's centre is.
    const left = [-direction[1], direction[0]];
    const to = [target[0] - end[0], target[1] - end[1]];
    const sideways = to[0] * left[0] + to[1] * left[1];
    if (Math.abs(sideways) < 0.5) return null;
    // The circle that leaves `end` along `direction` and meets `target`.
    const radius = (to[0] * to[0] + to[1] * to[1]) / (2 * sideways);
    const centre = [end[0] + left[0] * radius, end[1] + left[1] * radius];
    const from = Math.atan2(end[1] - centre[1], end[0] - centre[0]);
    const at = Math.atan2(target[1] - centre[1], target[0] - centre[0]);
    let turn = ((at - from) * 180) / Math.PI;
    turn = radius > 0 ? ((turn % 360) + 360) % 360 : -((((-turn) % 360) + 360) % 360);
    turn = rounded(turn, free ? 1 : 0);
    if (turn === 0) return null;
    return { centre: [rounded(centre[0], 1), rounded(centre[1], 1)], turn_deg: turn };
  }

  // Takes back the last point of the track being drawn, and the track
  // itself when it would have one point left, or the last wall, drawing on
  // from there.
  _removeLastDrawn() {
    const drawing = this._drawing;
    if (drawing.points) {
      drawing.points.pop();
      const before = drawing.before.pop();
      if (before) this._change(() => { this._draft.obstacles = before; });
      else this._endDrawing();
      return;
    }
    if (drawing.index === null) {
      this._endDrawing();
      return;
    }
    const tracks = this._draft.tracks;
    const track = tracks[drawing.index];
    if (drawing.atStart) {
      const removed = track.points.length <= 2;
      const kept = trackEnds(track.points, this._rules).at(-1);
      this._change(() => {
        if (removed) {
          tracks.splice(drawing.index, 1);
        } else if (!Array.isArray(track.points[1])) {
          const next = curveEnd(
            track.points[0], track.points[1].centre, track.points[1].turn_deg, this._rules,
          );
          if (next) track.points.splice(0, 2, next);
          else track.points.shift();
        } else {
          track.points.shift();
        }
      });
      if (removed && kept) {
        this._drawing = { index: null, first: [...kept], insert: null, curve: drawing.curve };
      } else if (removed) {
        this._endDrawing();
      }
      return;
    }
    const first = track.points[0];
    const removed = track.points.length <= 2;
    this._change(() => {
      if (removed) tracks.splice(drawing.index, 1);
      else track.points.pop();
    });
    if (removed) {
      this._drawing = { index: null, first: [...first], insert: null, curve: drawing.curve };
    }
  }

  _endDrawing() {
    if (!this._drawing) return;
    this._drawing = null;
    this._markOverlayDirty();
  }

  _onKey(event) {
    if (!this.editing) return;
    if (event.key === 'Escape' && this._chooser.isOpen) {
      this._chooser.close();
      return;
    }
    const focused = document.activeElement;
    const typing = ['INPUT', 'SELECT', 'TEXTAREA'].includes(focused?.tagName)
      && focused.type !== 'checkbox';
    const command = event.ctrlKey || event.metaKey;
    // A list keeps the focus once chosen from, and then has no use for Esc.
    const leavesTool = event.key === 'Escape' && focused?.tagName === 'SELECT'
      && this._tool !== 'select';
    // Until what's typed is kept, undoing it is the field's.
    const undoable = !(typing && this._isBeingTyped(focused));
    if (command && !event.shiftKey && !event.altKey && event.key.toLowerCase() === 's') {
      event.preventDefault();
      this._saveShortcut();
    } else if (command && event.key.toLowerCase() === 'z' && undoable) {
      event.preventDefault();
      if (event.shiftKey) this._redo();
      else this._undo();
    } else if (command && event.key.toLowerCase() === 'y' && undoable) {
      event.preventDefault();
      this._redo();
    } else if (command && !typing && !event.shiftKey && !event.altKey
      && event.key.toLowerCase() === 'a') {
      event.preventDefault();
      this._selectAll();
    } else if (command && !typing && !event.shiftKey && !event.altKey
      && event.key.toLowerCase() === 'c') {
      // Text selected on the page is still the browser's to copy.
      if (String(window.getSelection()) === '') event.preventDefault();
      this._copy();
    } else if (command && !typing && !event.shiftKey && !event.altKey
      && event.key.toLowerCase() === 'v') {
      event.preventDefault();
      if (!event.repeat) this._paste();
    } else if ((typing && !leavesTool) || command) {
      // Keys typed into a field are the field's.
    } else if (event.key === 'Escape' || event.key === 'Enter') {
      if (this._drawing) this._endDrawing();
      else if (event.key === 'Escape' && this._tool !== 'select') this._setTool('select');
      else if (event.key === 'Escape') this._select(null);
    } else if (event.key === 'Delete' || event.key === 'Backspace') {
      event.preventDefault();
      if (this._drawing) this._removeLastDrawn();
      else this._deleteSelected();
    } else if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)
      && !this._drawing && !this._gesture && (this._selected || this._group.length)) {
      event.preventDefault();
      const step = event.altKey ? 1 : GRID_CM;
      const moves = {
        ArrowLeft: [-step, 0],
        ArrowRight: [step, 0],
        ArrowUp: [0, step],
        ArrowDown: [0, -step],
      };
      this._nudge(...moves[event.key]);
    } else if (event.key.toLowerCase() === 'r') {
      this._turnSelected(event.shiftKey);
    } else if (event.key.toLowerCase() === 'c') {
      const curve = this._elements['editor-curve'];
      curve.checked = !curve.checked;
      if (this._drawing) this._drawing.curve = curve.checked;
      this._markOverlayDirty();
    } else if (event.key === '0' && !event.altKey) {
      this._fitView();
    }
  }

  // --- The overlay ---

  _drawOverlay(scale) {
    const canvas = this._overlay;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (canvas.width !== Math.round(width * scale) || canvas.height !== Math.round(height * scale)) {
      canvas.width = Math.round(width * scale);
      canvas.height = Math.round(height * scale);
    }
    const context = canvas.getContext('2d');
    context.setTransform(scale, 0, 0, scale, 0, 0);
    context.clearRect(0, 0, width, height);
    const at = (x, y) => this._view.screenPoint(x, y);

    const problemThings = new Set();
    const problemPoints = [];
    if (this._answerIsCurrent()) {
      for (const problem of this._answer.problems) {
        for (const [kind, index] of problem.things) problemThings.add(`${kind} ${index}`);
        if (problem.at) problemPoints.push(problem.at);
      }
    }

    // First, so what can be taken hold of is over them.
    this._drawTiles(context, problemThings);

    // The robot's start.
    const corners = this._startCorners().map(([x, y]) => at(x, y));
    context.lineWidth = 2;
    context.strokeStyle = problemThings.has('start 0') ? COLOURS.problem
      : this._selected?.kind === 'start' || this._inGroup('start', 0) ? COLOURS.selected
        : COLOURS.start;
    context.setLineDash([6, 4]);
    polygon(context, corners);
    context.stroke();
    context.setLineDash([]);
    const start = this._draft.start;
    const [fx, fy] = forward(start.heading_deg ?? 0);
    const half = this._robot.length_cm / 2;
    arrow(context, at(start.x_cm, start.y_cm), at(start.x_cm + fx * half, start.y_cm + fy * half));

    // Things with problems, and what's chosen.
    for (const kind of ['obstacles', 'props', 'cards', 'stars']) {
      this._draft[kind].forEach((item, index) => {
        const chosen = this._selected?.kind === kind && this._selected.index === index;
        const problem = problemThings.has(`${kind} ${index}`);
        const grouped = this._inGroup(kind, index);
        if (!chosen && !problem && !grouped) return;
        const box = this._footprint(kind, item);
        const [x0, y0] = at(box.x - box.w / 2, box.y + box.d / 2);
        const [x1, y1] = at(box.x + box.w / 2, box.y - box.d / 2);
        context.lineWidth = 2;
        context.strokeStyle = problem ? COLOURS.problem : COLOURS.selected;
        if (kind === 'stars') {
          context.beginPath();
          context.arc((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 + 2, 0, 2 * Math.PI);
          context.stroke();
        } else {
          context.strokeRect(x0 - 2, y0 - 2, x1 - x0 + 4, y1 - y0 + 4);
        }
        if (chosen && kind === 'obstacles') {
          context.fillStyle = COLOURS.selected;
          const sizable = this._sizable(box, this._cm(HIT_PX));
          const handles = [
            ...(sizable.x ? [[x0, (y0 + y1) / 2], [x1, (y0 + y1) / 2]] : []),
            ...(sizable.y ? [[(x0 + x1) / 2, y0], [(x0 + x1) / 2, y1]] : []),
            ...(sizable.x && sizable.y ? [[x0, y0], [x1, y0], [x0, y1], [x1, y1]] : []),
          ];
          for (const [hx, hy] of handles) {
            context.fillRect(hx - HANDLE_PX, hy - HANDLE_PX, 2 * HANDLE_PX, 2 * HANDLE_PX);
          }
        }
      });
    }

    // Tracks: the chosen ones' lines, and every track's points.
    this._draft.tracks.forEach((track, index) => {
      const { points, ends } = this._trackPoints(index);
      const chosen = this._selected?.kind === 'tracks' && this._selected.index === index;
      const grouped = this._inGroup('tracks', index);
      const problem = problemThings.has(`tracks ${index}`);
      if (chosen || grouped || problem) {
        context.lineWidth = 3;
        context.strokeStyle = problem && !chosen && !grouped ? COLOURS.problem : COLOURS.selected;
        context.beginPath();
        points.forEach(([x, y], i) => {
          const [sx, sy] = at(x, y);
          if (i === 0) context.moveTo(sx, sy);
          else context.lineTo(sx, sy);
        });
        context.stroke();
      }
      ends.forEach((end, element) => {
        const [sx, sy] = at(...points[end]);
        const pointChosen = chosen && this._selected.point === element;
        context.fillStyle = pointChosen ? COLOURS.selected : COLOURS.point;
        context.strokeStyle = COLOURS.pointEdge;
        context.lineWidth = 1.5;
        context.beginPath();
        if (Array.isArray(track.points[element])) {
          context.arc(sx, sy, HANDLE_PX, 0, 2 * Math.PI);
        } else {
          // A curve's end: a diamond.
          polygon(context, [[sx, sy - HANDLE_PX - 1], [sx + HANDLE_PX + 1, sy],
            [sx, sy + HANDLE_PX + 1], [sx - HANDLE_PX - 1, sy]]);
        }
        context.fill();
        context.stroke();
        if (pointChosen && !Array.isArray(track.points[element])) {
          const [cx, cy] = at(...track.points[element].centre);
          context.fillStyle = COLOURS.point;
          context.strokeStyle = COLOURS.selected;
          context.lineWidth = 1.5;
          context.beginPath();
          context.arc(cx, cy, HANDLE_PX + 1, 0, 2 * Math.PI);
          context.fill();
          context.stroke();
          context.beginPath();
          context.moveTo(cx - HANDLE_PX + 1, cy);
          context.lineTo(cx + HANDLE_PX - 1, cy);
          context.moveTo(cx, cy - HANDLE_PX + 1);
          context.lineTo(cx, cy + HANDLE_PX - 1);
          context.stroke();
        }
      });
    });

    this._drawBoxes(context, at);
    this._drawCards(context, at);

    for (const [x, y] of problemPoints) {
      const [sx, sy] = at(x, y);
      context.strokeStyle = COLOURS.problem;
      context.lineWidth = 2.5;
      context.beginPath();
      context.arc(sx, sy, 2 * HANDLE_PX, 0, 2 * Math.PI);
      context.stroke();
    }

    this._drawPreview(context, at);
    this._drawPointerLabel(context, at, width, height);
  }

  // Outlines each obstacle, so that a thin wall stands out from the mat's
  // lines, which are near its colour.
  _drawBoxes(context, at) {
    context.lineWidth = 1.5;
    context.strokeStyle = COLOURS.pointEdge;
    for (const obstacle of this._draft.obstacles) {
      const [x0, y0] = at(obstacle.x_cm - obstacle.width_cm / 2, obstacle.y_cm + obstacle.depth_cm / 2);
      const [x1, y1] = at(obstacle.x_cm + obstacle.width_cm / 2, obstacle.y_cm - obstacle.depth_cm / 2);
      context.strokeRect(x0, y0, x1 - x0, y1 - y0);
    }
  }

  // Draws each card's tile behind it, with an outline in the colour of
  // what's in `problemThings`, `kind index`, or chosen, and a line of it
  // to the card from one moved aside, under every tile.
  _drawTiles(context, problemThings) {
    const tiles = this._tiles();
    const outline = (index) => {
      const chosen = this._inGroup('cards', index)
        || (this._selected?.kind === 'cards' && this._selected.index === index);
      const problem = problemThings.has(`cards ${index}`);
      context.lineWidth = chosen || problem ? 2 : 1;
      context.strokeStyle = problem ? COLOURS.problem
        : chosen ? COLOURS.selected : COLOURS.tileEdge;
    };
    this._draft.cards.forEach((card, index) => {
      const { x, y, moved } = tiles[index];
      if (!moved) return;
      outline(index);
      context.beginPath();
      context.moveTo(...this._view.screenPoint(card.x_cm, card.y_cm));
      context.lineTo(x, y);
      context.stroke();
    });
    context.imageSmoothingQuality = 'high';
    context.font = NAME_FONT;
    context.textAlign = 'center';
    context.textBaseline = 'middle';
    tiles.forEach(({ x, y, w, h }, index) => {
      outline(index);
      context.beginPath();
      context.roundRect(x - w / 2, y - h / 2, w, h, 4);
      context.fillStyle = COLOURS.tile;
      context.fill();
      const image = this._cardImages[index];
      // Not one that hasn't loaded, or failed to.
      if (this._picturesShown() && image.naturalWidth) {
        const scale = (PICTURE_PX - 4) / Math.max(image.naturalWidth, image.naturalHeight);
        const [width, height] = [image.naturalWidth * scale, image.naturalHeight * scale];
        const middle = y - h / 2 + PICTURE_PX / 2;
        context.drawImage(image, x - width / 2, middle - height / 2, width, height);
      }
      context.fillStyle = COLOURS.pointEdge;
      context.fillText(this._cardNames[index].text, x, y + (h - NAME_PX) / 2);
      context.stroke();
    });
    context.textAlign = 'left';
  }

  // Outlines each card, which is thin from above, with an arrow the way
  // its face looks.
  _drawCards(context, at) {
    for (const card of this._draft.cards) {
      const box = this._footprint('cards', card);
      const [x0, y0] = at(box.x - box.w / 2, box.y + box.d / 2);
      const [x1, y1] = at(box.x + box.w / 2, box.y - box.d / 2);
      context.lineWidth = 1.5;
      context.strokeStyle = COLOURS.pointEdge;
      context.strokeRect(x0 - 1, y0 - 1, x1 - x0 + 2, y1 - y0 + 2);
      const [fx, fy] = forward(card.facing_deg);
      const [cx, cy] = at(card.x_cm, card.y_cm);
      // Screen y grows down, where the arena's y grows up.
      const [dx, dy] = [fx, -fy];
      arrow(context, [cx, cy], [cx + dx * CARD_ARROW_PX, cy + dy * CARD_ARROW_PX]);
    }
  }

  // Draws what the tool would add where the pointer is.
  _drawPreview(context, at) {
    const p = this._pointer;
    if (!p) return;
    context.strokeStyle = COLOURS.preview;
    context.lineWidth = 2;
    context.setLineDash([5, 4]);
    const outline = (box) => {
      const [x0, y0] = at(box.x_cm - box.width_cm / 2, box.y_cm + box.depth_cm / 2);
      const [x1, y1] = at(box.x_cm + box.width_cm / 2, box.y_cm - box.depth_cm / 2);
      context.strokeRect(x0, y0, x1 - x0, y1 - y0);
    };
    const gesture = this._gesture;
    if (gesture?.marquee && gesture.dragged) {
      const [x0, y0] = at(Math.min(gesture.start[0], p[0]), Math.max(gesture.start[1], p[1]));
      const [x1, y1] = at(Math.max(gesture.start[0], p[0]), Math.min(gesture.start[1], p[1]));
      context.fillStyle = 'rgba(31, 111, 214, 0.08)';
      context.fillRect(x0, y0, x1 - x0, y1 - y0);
      context.strokeRect(x0, y0, x1 - x0, y1 - y0);
    } else if (this._tool === 'box') {
      const box = gesture?.dragged
        ? this._draggedBox(gesture.start, p, this._free)
        : this._placedBox(p, this._free);
      if (box) outline(box);
    } else if (this._tool === 'prop') {
      const prop = this._placedProp(p, this._free);
      const box = this._footprint('props', prop);
      const [x0, y0] = at(box.x - box.w / 2, box.y + box.d / 2);
      const [x1, y1] = at(box.x + box.w / 2, box.y - box.d / 2);
      if (prop.shape === 'ball') {
        context.beginPath();
        context.arc((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, 0, 2 * Math.PI);
        context.stroke();
      } else {
        context.strokeRect(x0, y0, x1 - x0, y1 - y0);
      }
    } else if (this._tool === 'star') {
      const star = this._placedStar(p, this._free);
      const box = this._footprint('stars', star);
      const [x0, y0] = at(box.x - box.w / 2, box.y + box.d / 2);
      const [x1, y1] = at(box.x + box.w / 2, box.y - box.d / 2);
      context.beginPath();
      context.arc((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, 0, 2 * Math.PI);
      context.stroke();
    } else if (this._tool === 'card') {
      const card = this._placedCard(p, this._free);
      const box = this._footprint('cards', card);
      const [x0, y0] = at(box.x - box.w / 2, box.y + box.d / 2);
      const [x1, y1] = at(box.x + box.w / 2, box.y - box.d / 2);
      context.strokeRect(x0 - 1, y0 - 1, x1 - x0 + 2, y1 - y0 + 2);
      const [fx, fy] = forward(card.facing_deg);
      const [cx, cy] = at(card.x_cm, card.y_cm);
      context.setLineDash([]);
      arrow(context, [cx, cy], [cx + fx * CARD_ARROW_PX, cy - fy * CARD_ARROW_PX]);
    } else if (this._tool === 'wall') {
      const start = this._drawing?.points.at(-1)
        ?? this._wallPoint(gesture?.dragged ? gesture.start : p, this._free);
      if (this._drawing || gesture?.dragged) {
        this._wall(start, this._wallEnd(start, p, this._free), this._free)?.walls.forEach(outline);
      }
      // Where the wall starts, or would.
      context.setLineDash([]);
      context.beginPath();
      context.arc(...at(...start), HANDLE_PX, 0, 2 * Math.PI);
      context.stroke();
    } else if (this._tool === 'track' && this._drawing) {
      const drawing = this._drawing;
      const from = this._drawingEnd(drawing);
      const curve = drawing.curve && drawing.index !== null
        ? this._curveTo(drawing.index, p, this._free, drawing.atStart) : null;
      context.beginPath();
      context.moveTo(...at(...from));
      if (curve) {
        const [cx, cy] = curve.centre;
        const radius = Math.hypot(from[0] - cx, from[1] - cy);
        const start = Math.atan2(from[1] - cy, from[0] - cx);
        const steps = Math.max(1, Math.ceil(Math.abs(curve.turn_deg) / ROUGH_CURVE_STEP_DEG));
        for (let i = 1; i <= steps; i++) {
          const angle = start + ((curve.turn_deg * Math.PI) / 180) * (i / steps);
          context.lineTo(...at(cx + radius * Math.cos(angle), cy + radius * Math.sin(angle)));
        }
      } else {
        context.lineTo(...at(...this._snapTrackPoint(p, this._free).point));
      }
      context.stroke();
    }
    context.setLineDash([]);
  }

  // Returns the pointer readout text: coordinates, plus the live size
  // while drawing or resizing a box, or length while drawing a wall or
  // straight track piece.
  _pointerLabelText() {
    const p = this._pointer;
    if (!p) return '';
    const coords = `x ${p[0].toFixed(1)}, y ${p[1].toFixed(1)}`;
    const fmt = (cm) => `${rounded(cm, 1)}`;
    const gesture = this._gesture;
    if (this._tool === 'select' && gesture?.dragged && gesture.hit?.edge) {
      const box = this._item(gesture.hit);
      return `${coords} · ${fmt(box.width_cm)} × ${fmt(box.depth_cm)} cm`;
    }
    if (this._tool === 'box' && gesture?.dragged) {
      const box = this._draggedBox(gesture.start, p, this._free);
      if (box) return `${coords} · ${fmt(box.width_cm)} × ${fmt(box.depth_cm)} cm`;
    }
    if (this._tool === 'wall' && (this._drawing || gesture?.dragged)) {
      const start = this._drawing?.points.at(-1)
        ?? this._wallPoint(gesture.start, this._free);
      const end = this._wallEnd(start, p, this._free);
      const length = Math.hypot(end[0] - start[0], end[1] - start[1]);
      if (length >= 1) return `${coords} · ${fmt(length)} cm`;
    }
    if (this._tool === 'track' && this._drawing) {
      const drawing = this._drawing;
      const from = this._drawingEnd(drawing);
      const curve = drawing.curve && drawing.index !== null
        ? this._curveTo(drawing.index, p, this._free, drawing.atStart) : null;
      if (!curve) {
        const to = this._snapTrackPoint(p, this._free).point;
        const length = Math.hypot(to[0] - from[0], to[1] - from[1]);
        if (length > 0) return `${coords} · ${fmt(length)} cm`;
      }
    }
    return coords;
  }

  // Shows where the pointer is on the floor, in cm, kept inside the
  // canvas near its right and bottom edges.
  _drawPointerLabel(context, at, canvasWidth, canvasHeight) {
    const text = this._pointerLabelText();
    if (!text) return;
    const [sx, sy] = at(...this._pointer);
    context.font = '12px system-ui, sans-serif';
    const boxWidth = context.measureText(text).width + 8;
    const boxHeight = 18;
    const margin = 4;
    const left = sx + 12 + boxWidth > canvasWidth - margin
      ? Math.max(margin, sx - 12 - boxWidth)
      : Math.max(margin, sx + 12);
    const top = sy + 12 + boxHeight > canvasHeight - margin
      ? Math.max(margin, sy - 12 - boxHeight)
      : Math.max(margin, sy + 12);
    context.fillStyle = COLOURS.label;
    context.fillRect(left, top, boxWidth, boxHeight);
    context.fillStyle = '#ffffff';
    context.textBaseline = 'middle';
    context.fillText(text, left + 4, top + boxHeight / 2);
  }
}

function polygon(context, points) {
  context.beginPath();
  points.forEach(([x, y], i) => (i === 0 ? context.moveTo(x, y) : context.lineTo(x, y)));
  context.closePath();
}

function arrow(context, [x0, y0], [x1, y1]) {
  const angle = Math.atan2(y1 - y0, x1 - x0);
  const head = 8;
  context.beginPath();
  context.moveTo(x0, y0);
  context.lineTo(x1, y1);
  context.lineTo(x1 - head * Math.cos(angle - 0.5), y1 - head * Math.sin(angle - 0.5));
  context.moveTo(x1, y1);
  context.lineTo(x1 - head * Math.cos(angle + 0.5), y1 - head * Math.sin(angle + 0.5));
  context.stroke();
}
