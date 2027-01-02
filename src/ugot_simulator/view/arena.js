// The arena in 3D: the mat and its tracks, its walls, and the boxes,
// props, cards and stars on it.
//
// The scene is in centimetres, y up, with the arena's centre at the
// origin. The arena's coordinates (arena.py's module docstring) map to
// it by `sceneX` and `sceneZ`: arena x is scene x, and arena y is
// scene -z, so a heading is a rotation about scene y.

import * as THREE from 'three';
import { Stars } from './stars.js';

// How thick the walls are, outside the arena's floor.
const WALL_THICKNESS_CM = 2;
// Pixels per centimetre in the mat's texture, and the longest the
// texture's side may be, in pixels: longer, some graphics cards draw
// it black. A mat that would be longer gets fewer pixels per
// centimetre.
const MAT_PX_PER_CM = 4;
const MAT_MOST_PX = 4096;
// How wide a track's tape is: arena.py's `TRACK_CM`.
const TRACK_CM = 2;
// The mat's lines: one every `MAT_LINE_STEP_CM`, and every
// `MAT_MAJOR_EVERY`th heavier, as camera.py's `_LINE_STEP_CM` and
// `_MAJOR_EVERY`.
export const MAT_LINE_STEP_CM = 10;
const MAT_MAJOR_EVERY = 5;
const MAT_MAJOR_STEP_CM = MAT_LINE_STEP_CM * MAT_MAJOR_EVERY;

const COLOURS = {
  mat: '#f4f1e8',
  minorLine: '#d8d3c4',
  majorLine: '#9c9583',
  label: '#6f6857',
  track: '#222222',
  wall: 0x8fa3b8,
  box: 0xa8a196,
  card: '#fafafa',
  tag: '#111111',
  ground: 0xc9d1da,
};

// Each of arena.py's `PROP_COLOURS`.
const PROP_COLOURS = {
  red: 0xe53935,
  orange: 0xfb8c00,
  yellow: 0xfdd835,
  green: 0x43a047,
  blue: 0x1e88e5,
  purple: 0x8e24aa,
};
// How many sides a ball is drawn with around, and from top to bottom.
const BALL_SEGMENTS = [24, 16];
// Pixels per cell of a card's tag in its texture.
const TAG_PX_PER_CELL = 8;
// A card's label: how far its bottom is above the card's top, in
// centimetres; its height, as a share of the view's; and its texture's
// least width and its height, in pixels.
const LABEL_ABOVE_CM = 2;
const LABEL_SCREEN_SHARE = 0.05;
const LABEL_PX = [128, 56];

export function sceneX(arena, xCm) {
  return xCm - arena.width_cm / 2;
}

export function sceneZ(arena, yCm) {
  return arena.depth_cm / 2 - yCm;
}

// Returns a group holding `arena`, as the `arena` event sends one, with
// the cards' ID labels in a group of their own, its
// `userData.cardLabels`, and the meshes of its boxes, props and cards,
// each in the order of the arena's, in its `userData.obstacles`,
// `userData.props` and `userData.cards`; and its `Stars`, in its
// `userData.stars`. `maxAnisotropy` is the renderer's, for a mat that
// stays sharp seen at a low angle. `shown`, a group this returned that
// the new one replaces, if any, lends it unchanged mat, card, label and
// star textures, as drawing and uploading new ones is slow for some
// computers' GPUs. Pass the new group to `disposeArena` with `shown`.
// Calls `onPicture` each time a card's picture that hadn't loaded yet
// shows on its card.
export function buildArena(arena, maxAnisotropy, shown = null, onPicture = () => {}) {
  const group = new THREE.Group();
  const prior = shown?.userData.textures;
  const textures = new Map();
  group.userData.textures = textures;
  group.userData.disposed = false;
  const reuse = (key, make) => {
    const texture = textures.get(key) ?? prior?.get(key) ?? make();
    textures.set(key, texture);
    return texture;
  };

  const matKey = `mat:${JSON.stringify([arena.width_cm, arena.depth_cm, arena.tracks])}`;
  const matPicture = reuse(matKey, () => matTexture(arena, maxAnisotropy));
  const mat = new THREE.Mesh(
    new THREE.PlaneGeometry(arena.width_cm, arena.depth_cm),
    new THREE.MeshLambertMaterial({ map: matPicture }),
  );
  mat.rotation.x = -Math.PI / 2;
  mat.receiveShadow = true;
  group.add(mat);

  // The ground around the arena, just below the mat. It's drawn first,
  // leaving the depth buffer as it was, so everything drawn after covers
  // it: seen from far away, as a large arena is, the depth buffer can't
  // tell it from the mat, and it would show through in patches.
  const groundSize = 4 * Math.max(arena.width_cm, arena.depth_cm);
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(groundSize, groundSize),
    new THREE.MeshLambertMaterial({ color: COLOURS.ground, depthWrite: false }),
  );
  ground.renderOrder = -1;
  ground.rotation.x = -Math.PI / 2;
  ground.position.y = -0.05;
  ground.receiveShadow = true;
  group.add(ground);

  const wallMaterial = new THREE.MeshLambertMaterial({ color: COLOURS.wall });
  const height = arena.wall_height_cm;
  const outerWidth = arena.width_cm + 2 * WALL_THICKNESS_CM;
  const walls = [
    // Along x, beyond y = 0 and y = depth.
    [outerWidth, WALL_THICKNESS_CM, 0, arena.depth_cm / 2 + WALL_THICKNESS_CM / 2],
    [outerWidth, WALL_THICKNESS_CM, 0, -arena.depth_cm / 2 - WALL_THICKNESS_CM / 2],
    // Along y, beyond x = 0 and x = width.
    [WALL_THICKNESS_CM, arena.depth_cm, -arena.width_cm / 2 - WALL_THICKNESS_CM / 2, 0],
    [WALL_THICKNESS_CM, arena.depth_cm, arena.width_cm / 2 + WALL_THICKNESS_CM / 2, 0],
  ];
  for (const [sizeX, sizeZ, x, z] of walls) {
    const wall = new THREE.Mesh(new THREE.BoxGeometry(sizeX, height, sizeZ), wallMaterial);
    wall.position.set(x, height / 2, z);
    wall.castShadow = true;
    wall.receiveShadow = true;
    group.add(wall);
  }

  const boxMaterial = new THREE.MeshLambertMaterial({ color: COLOURS.box });
  group.userData.obstacles = arena.obstacles.map((obstacle) => {
    const box = new THREE.Mesh(
      new THREE.BoxGeometry(obstacle.width_cm, obstacle.height_cm, obstacle.depth_cm),
      boxMaterial,
    );
    standObstacle(arena, obstacle, box, obstacle.x_cm, obstacle.y_cm);
    box.castShadow = true;
    box.receiveShadow = true;
    group.add(box);
    return box;
  });

  group.userData.props = arena.props.map((prop) => {
    const size = prop.size_cm;
    const geometry =
      prop.shape === 'ball'
        ? new THREE.SphereGeometry(size / 2, ...BALL_SEGMENTS)
        : new THREE.BoxGeometry(size, size, size);
    const mesh = new THREE.Mesh(
      geometry,
      new THREE.MeshLambertMaterial({ color: PROP_COLOURS[prop.colour] }),
    );
    standProp(arena, prop, mesh, prop.x_cm, prop.y_cm);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    group.add(mesh);
    return mesh;
  });

  const labels = new THREE.Group();
  group.userData.cards = arena.cards.map((card) => {
    const mesh = buildCard(arena, card, onPicture, group, textures, prior, reuse);
    group.add(mesh);
    labels.add(buildCardLabel(arena, card, reuse));
    return mesh;
  });
  group.add(labels);
  group.userData.cardLabels = labels;

  const place = (xCm, yCm) => [sceneX(arena, xCm), sceneZ(arena, yCm)];
  const stars = new Stars(arena.stars, place, maxAnisotropy, prior?.get('star') ?? null);
  if (stars.picture) textures.set('star', stars.picture);
  group.userData.stars = stars;
  group.add(stars.object);
  return group;
}

// Returns whether `a` and `b`, as the `arena` event and `/arena/check`
// send them, need no `buildArena` between them: everything drawn in 3D
// has the same size, tracks, counts, shapes, colours and card pictures,
// so `placeThings` puts every box, prop, card and star where `b` has it.
export function sameArenaStructure(a, b) {
  if (!a || !b) return false;
  if (a === b) return true;
  if (a.width_cm !== b.width_cm || a.depth_cm !== b.depth_cm
    || a.wall_height_cm !== b.wall_height_cm
    || a.obstacles.length !== b.obstacles.length
    || a.props.length !== b.props.length
    || a.tracks.length !== b.tracks.length
    || a.cards.length !== b.cards.length
    || a.stars.length !== b.stars.length) {
    return false;
  }
  for (let i = 0; i < a.obstacles.length; i++) {
    const ao = a.obstacles[i];
    const bo = b.obstacles[i];
    if (ao.width_cm !== bo.width_cm || ao.depth_cm !== bo.depth_cm
      || ao.height_cm !== bo.height_cm) {
      return false;
    }
  }
  for (let i = 0; i < a.props.length; i++) {
    const ap = a.props[i];
    const bp = b.props[i];
    if (ap.shape !== bp.shape || ap.colour !== bp.colour || ap.size_cm !== bp.size_cm) {
      return false;
    }
  }
  for (let i = 0; i < a.tracks.length; i++) {
    const ap = a.tracks[i].points;
    const bp = b.tracks[i].points;
    if (ap.length !== bp.length) return false;
    for (let j = 0; j < ap.length; j++) {
      if (ap[j][0] !== bp[j][0] || ap[j][1] !== bp[j][1]) return false;
    }
  }
  for (let i = 0; i < a.cards.length; i++) {
    const ac = a.cards[i];
    const bc = b.cards[i];
    if (ac.width_cm !== bc.width_cm || ac.height_cm !== bc.height_cm
      || ac.thickness_cm !== bc.thickness_cm
      || ('cells' in ac) !== ('cells' in bc)) {
      return false;
    }
    if ('cells' in ac) {
      if (ac.cells.length !== bc.cells.length) return false;
      for (let j = 0; j < ac.cells.length; j++) {
        if (ac.cells[j] !== bc.cells[j]) return false;
      }
    } else if (ac.picture_url !== bc.picture_url) {
      return false;
    }
    if (JSON.stringify(ac.picture) !== JSON.stringify(bc.picture)) return false;
  }
  for (let i = 0; i < a.stars.length; i++) {
    if (a.stars[i].size_cm !== b.stars[i].size_cm) return false;
  }
  return true;
}

// Moves the boxes, props, cards, card labels and stars of `group`, which
// `buildArena` returned for `arena`, to where `draft`, the editor's or a
// structurally matching arena, has them: a box with the draft's width
// and depth, and a card facing as it does there. Every other size is
// `arena`'s, as a draft can leave out a prop's and has no card's. A kind
// the draft has more or fewer of stays where it is, as which mesh is
// whose isn't known. Returns whether anything in `group` moved or scaled.
export function placeThings(group, arena, draft) {
  let moved = false;
  const place = (kind, stand) => {
    if (draft[kind].length !== arena[kind].length) return;
    group.userData[kind].forEach((mesh, i) => {
      if (stand(arena[kind][i], mesh, draft[kind][i], i)) moved = true;
    });
  };
  place('obstacles', (built, mesh, to) => {
    // One built with no width or depth can't be scaled to have some.
    if (!built.width_cm || !built.depth_cm) return false;
    const x = sceneX(arena, to.x_cm);
    const y = built.height_cm / 2;
    const z = sceneZ(arena, to.y_cm);
    const sx = to.width_cm / built.width_cm;
    const sz = to.depth_cm / built.depth_cm;
    if (mesh.position.x === x && mesh.position.y === y && mesh.position.z === z
      && mesh.scale.x === sx && mesh.scale.y === 1 && mesh.scale.z === sz) {
      return false;
    }
    mesh.position.set(x, y, z);
    mesh.scale.set(sx, 1, sz);
    return true;
  });
  place('props', (built, mesh, to) => {
    const x = sceneX(arena, to.x_cm);
    const y = built.size_cm / 2;
    const z = sceneZ(arena, to.y_cm);
    if (mesh.position.x === x && mesh.position.y === y && mesh.position.z === z
      && mesh.quaternion.x === 0 && mesh.quaternion.y === 0
      && mesh.quaternion.z === 0 && mesh.quaternion.w === 1) {
      return false;
    }
    standProp(arena, built, mesh, to.x_cm, to.y_cm);
    return true;
  });
  place('cards', (built, mesh, to, i) => {
    const x = sceneX(arena, to.x_cm);
    const y = built.height_cm / 2;
    const z = sceneZ(arena, to.y_cm);
    const rotationY = (to.facing_deg * Math.PI) / 180 + Math.PI;
    if (mesh.position.x === x && mesh.position.y === y && mesh.position.z === z
      && mesh.rotation.y === rotationY) {
      return false;
    }
    standCard(arena, built, mesh, to.x_cm, to.y_cm, to.facing_deg);
    group.userData.cardLabels.children[i].position.set(
      x,
      built.height_cm + LABEL_ABOVE_CM,
      z,
    );
    return true;
  });
  if (draft.stars.length === arena.stars.length) {
    if (group.userData.stars.moveTo(
      draft.stars.map((star) => [sceneX(arena, star.x_cm), sceneZ(arena, star.y_cm)]),
    )) {
      moved = true;
    }
  }
  return moved;
}

// Stands `obstacle`'s `mesh` on the floor, its centre at `xCm`, `yCm` in
// the arena.
function standObstacle(arena, obstacle, mesh, xCm, yCm) {
  mesh.position.set(sceneX(arena, xCm), obstacle.height_cm / 2, sceneZ(arena, yCm));
}

// Stands `card`'s `mesh` on the floor, its centre at `xCm`, `yCm` in the
// arena, its face looking along `facingDeg`.
function standCard(arena, card, mesh, xCm, yCm, facingDeg) {
  mesh.position.set(sceneX(arena, xCm), card.height_cm / 2, sceneZ(arena, yCm));
  mesh.rotation.y = (facingDeg * Math.PI) / 180 + Math.PI;
}

// Stands `prop`'s `mesh` on the floor, its centre at `xCm`, `yCm` in the
// arena.
export function standProp(arena, prop, mesh, xCm, yCm) {
  mesh.position.set(sceneX(arena, xCm), prop.size_cm / 2, sceneZ(arena, yCm));
  mesh.quaternion.identity();
}

// Returns a hand card's gesture, as gesture recognition names it, in a
// student's words.
export function gestureName(gesture) {
  return gesture === 'heart_two' ? 'heart' : gesture;
}

// Returns a text card's `lines`, top first, as its label names them: its
// top line in quotes, and an ellipsis if there are more.
export function textName(lines) {
  return `"${lines[0]}"${lines.length > 1 ? ' …' : ''}`;
}

// Returns a mesh for one of the `arena` event's cards, as camera.py's
// `_draw_things` draws it: white, with its tag or picture on its face.
function buildCard(arena, card, onPicture, group, textures, prior, reuse) {
  const plain = new THREE.MeshLambertMaterial({ color: COLOURS.card });
  let face;
  if ('cells' in card) {
    const key = `tag:${JSON.stringify([card.width_cm, card.picture.tag_cm, card.cells])}`;
    face = new THREE.MeshLambertMaterial({ map: reuse(key, () => tagTexture(card)) });
  } else {
    face = pictureFace(card, onPicture, group, textures, prior);
  }
  // BoxGeometry's sides, in order: +x, -x, +y, -y, +z and -z; +z, the
  // face, is turned to where the card faces.
  const mesh = new THREE.Mesh(
    new THREE.BoxGeometry(card.width_cm, card.height_cm, card.thickness_cm),
    [plain, plain, plain, plain, face, plain],
  );
  standCard(arena, card, mesh, card.x_cm, card.y_cm, card.facing_deg);
  mesh.castShadow = true;
  mesh.receiveShadow = true;
  return mesh;
}

// Returns a label above a card naming its tag's ID, the person on a face
// card, a hand card's gesture, a body card's pose or a text card's text,
// as the editor's `cardName` does, the same size on screen however far
// away, and never hidden. The view's alone: the robot's camera doesn't
// see it.
function buildCardLabel(arena, card, reuse) {
  const { picture } = card;
  let text;
  if ('tag_id' in picture) text = `ID ${picture.tag_id}`;
  else if ('gesture' in picture) text = `Hand ${gestureName(picture.gesture)}`;
  else if ('posture' in picture) text = picture.posture;
  else if ('lines' in picture) text = textName(picture.lines);
  else text = `Face ${picture.person}`;
  const texture = reuse(`label:${text}`, () => labelTexture(text));
  const { width, height } = texture.image;
  const label = new THREE.Sprite(
    new THREE.SpriteMaterial({ map: texture, sizeAttenuation: false, depthTest: false }),
  );
  // With `sizeAttenuation` off, a sprite's scale is a share of the view
  // through a perspective camera, from its field of view, and in
  // centimetres through an orthographic one.
  label.onBeforeRender = (renderer, scene, camera) => {
    const scale = camera.isOrthographicCamera
      ? (LABEL_SCREEN_SHARE * (camera.top - camera.bottom)) / camera.zoom
      : 2 * LABEL_SCREEN_SHARE * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
    label.scale.set((scale * width) / height, scale, 1);
    label.updateMatrixWorld();
  };
  // Its bottom at its position, so it grows up from above the card,
  // however small the card shows, rather than down over it.
  label.center.set(0.5, 0);
  label.position.set(
    sceneX(arena, card.x_cm),
    card.height_cm + LABEL_ABOVE_CM,
    sceneZ(arena, card.y_cm),
  );
  // Drawn after the scene, so nothing drawn later covers it.
  label.renderOrder = 1;
  return label;
}

// Returns a card label's texture for `text`.
function labelTexture(text) {
  const [leastWidth, height] = LABEL_PX;
  const font = `600 ${Math.round(height * 0.6)}px system-ui, sans-serif`;
  const measure = document.createElement('canvas').getContext('2d');
  measure.font = font;
  // As wide as its text needs, with a margin of half its height.
  const width = Math.max(leastWidth, Math.ceil(measure.measureText(text).width + height / 2));
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext('2d');
  context.fillStyle = 'rgba(255, 255, 255, 0.9)';
  context.strokeStyle = COLOURS.tag;
  context.lineWidth = 3;
  context.beginPath();
  context.roundRect(2, 2, width - 4, height - 4, 12);
  context.fill();
  context.stroke();
  context.fillStyle = COLOURS.tag;
  context.font = font;
  context.textAlign = 'center';
  context.textBaseline = 'middle';
  context.fillText(text, width / 2, height / 2);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

// Returns a tag card's face: its tag's `cells` in the middle of a white
// square `width_cm` across.
function tagTexture(card) {
  const cells = card.cells.length;
  const tagCm = card.picture.tag_cm;
  const cellCm = tagCm / cells;
  const border = Math.round((card.width_cm - tagCm) / 2 / cellCm);
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = (cells + 2 * border) * TAG_PX_PER_CELL;
  const context = canvas.getContext('2d');
  context.fillStyle = COLOURS.card;
  context.fillRect(0, 0, canvas.width, canvas.height);
  context.fillStyle = COLOURS.tag;
  card.cells.forEach((row, y) => {
    [...row].forEach((cell, x) => {
      if (cell !== '#') return;
      context.fillRect(
        (border + x) * TAG_PX_PER_CELL,
        (border + y) * TAG_PX_PER_CELL,
        TAG_PX_PER_CELL,
        TAG_PX_PER_CELL,
      );
    });
  });
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.magFilter = THREE.NearestFilter;
  return texture;
}

// Each card picture's image, by its URL: loaded once, as an arena is
// built again each time the editor changes it.
const pictures = new Map();

// Returns a texture of one pixel, the colour of a card.
function blankTexture() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const context = canvas.getContext('2d');
  context.fillStyle = COLOURS.card;
  context.fillRect(0, 0, 1, 1);
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

// Returns the image of the card picture at `url`, which may not have
// loaded yet. One that failed to load is asked for again, so requires
// calling when a card changes, not at each frame.
export function pictureImage(url) {
  let image = pictures.get(url);
  if (!image || (image.complete && !image.naturalWidth)) {
    image = new Image();
    image.src = url;
    pictures.set(url, image);
  }
  return image;
}

function loadedPictureTexture(image) {
  const texture = new THREE.Texture(image);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  return texture;
}

// Returns the face material for a picture card, reusing `prior`'s or
// `textures`'s loaded texture for `card.picture_url` when available, or
// showing `blankTexture` until the image loads so the material compiles
// no shader again. Calls `onPicture` once an unloaded image shows.
function pictureFace(card, onPicture, group, textures, prior) {
  const key = `picture:${card.picture_url}`;
  const existing = textures.get(key) ?? prior?.get(key);
  if (existing) {
    textures.set(key, existing);
    return new THREE.MeshLambertMaterial({ map: existing });
  }
  const image = pictureImage(card.picture_url);
  if (image.complete && image.naturalWidth) {
    const texture = loadedPictureTexture(image);
    textures.set(key, texture);
    return new THREE.MeshLambertMaterial({ map: texture });
  }
  const material = new THREE.MeshLambertMaterial({ map: blankTexture() });
  image.addEventListener('load', () => {
    if (group.userData.disposed) return;
    let texture = textures.get(key);
    if (!texture) {
      texture = loadedPictureTexture(image);
      textures.set(key, texture);
    }
    material.map.dispose();
    material.map = texture;
    onPicture();
  }, { once: true });
  return material;
}

// Frees the GPU memory of a group `buildArena` returned, except textures
// that `successor`, the group that replaces it, reused.
export function disposeArena(group, successor = null) {
  group.userData.disposed = true;
  const kept = new Set(successor?.userData.textures?.values());
  const disposed = new Set();
  const drop = (texture) => {
    if (!texture || kept.has(texture) || disposed.has(texture)) return;
    disposed.add(texture);
    texture.dispose();
  };
  group.traverse((object) => {
    if (object.isSprite) {
      // Sprites share one geometry, which stays.
      drop(object.material.map);
      object.material.dispose();
      return;
    }
    if (!object.isMesh) return;
    object.geometry.dispose();
    // A card's mesh has a material for each side.
    for (const material of [object.material].flat()) {
      drop(material.map);
      material.dispose();
    }
  });
}

// A mat like a competition one: lines as `MAT_LINE_STEP_CM` says, the
// heavier ones labelled in centimetres from the arena's origin, its
// bottom left corner seen from above; and the arena's tracks on it, as
// camera.py's `_track_shapes` draws them.
function matTexture(arena, maxAnisotropy) {
  const canvas = document.createElement('canvas');
  const longestCm = Math.max(arena.width_cm, arena.depth_cm);
  const pxPerCm = Math.min(MAT_PX_PER_CM, MAT_MOST_PX / Math.max(longestCm, 1));
  canvas.width = Math.round(arena.width_cm * pxPerCm);
  canvas.height = Math.round(arena.depth_cm * pxPerCm);
  const context = canvas.getContext('2d');
  const px = (cm) => cm * pxPerCm;
  // Canvas rows go down from the arena's far side, y = depth.
  const row = (yCm) => px(arena.depth_cm - yCm);

  context.fillStyle = COLOURS.mat;
  context.fillRect(0, 0, canvas.width, canvas.height);

  for (const major of [false, true]) {
    context.strokeStyle = major ? COLOURS.majorLine : COLOURS.minorLine;
    context.lineWidth = major ? 3 : 1.5;
    context.beginPath();
    for (let x = MAT_LINE_STEP_CM; x < arena.width_cm; x += MAT_LINE_STEP_CM) {
      if ((x % MAT_MAJOR_STEP_CM === 0) !== major) continue;
      context.moveTo(px(x), 0);
      context.lineTo(px(x), canvas.height);
    }
    for (let y = MAT_LINE_STEP_CM; y < arena.depth_cm; y += MAT_LINE_STEP_CM) {
      if ((y % MAT_MAJOR_STEP_CM === 0) !== major) continue;
      context.moveTo(0, row(y));
      context.lineTo(canvas.width, row(y));
    }
    context.stroke();
  }

  drawTracks(context, arena.tracks, px, row);

  context.fillStyle = COLOURS.label;
  context.font = `${px(3.5)}px system-ui, sans-serif`;
  context.textBaseline = 'bottom';
  context.textAlign = 'left';
  context.fillText('0 cm', px(1), row(0) - px(1));
  context.textAlign = 'center';
  for (let x = MAT_MAJOR_STEP_CM; x < arena.width_cm; x += MAT_MAJOR_STEP_CM) {
    context.fillText(String(x), px(x), row(0) - px(1));
  }
  context.textAlign = 'left';
  context.textBaseline = 'middle';
  for (let y = MAT_MAJOR_STEP_CM; y < arena.depth_cm; y += MAT_MAJOR_STEP_CM) {
    context.fillText(String(y), px(1), row(y) - px(2.5));
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = maxAnisotropy;
  return texture;
}

// Draws `tracks` on the mat's canvas: each straight piece square at its
// ends, and a round where two or more pieces meet. `px` and `row` turn
// arena centimetres into the canvas's columns and rows.
function drawTracks(context, tracks, px, row) {
  context.strokeStyle = COLOURS.track;
  context.fillStyle = COLOURS.track;
  context.lineWidth = px(TRACK_CM);
  context.lineCap = 'butt';
  const ends = new Map();
  for (const track of tracks) {
    for (let i = 1; i < track.points.length; i++) {
      const [x0, y0] = track.points[i - 1];
      const [x1, y1] = track.points[i];
      context.beginPath();
      context.moveTo(px(x0), row(y0));
      context.lineTo(px(x1), row(y1));
      context.stroke();
      for (const [x, y] of [track.points[i - 1], track.points[i]]) {
        const key = `${x},${y}`;
        ends.set(key, { x, y, count: (ends.get(key)?.count ?? 0) + 1 });
      }
    }
  }
  for (const { x, y, count } of ends.values()) {
    if (count < 2) continue;
    context.beginPath();
    context.arc(px(x), row(y), px(TRACK_CM / 2), 0, 2 * Math.PI);
    context.fill();
  }
}
