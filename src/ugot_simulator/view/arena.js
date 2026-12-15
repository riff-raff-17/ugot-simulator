// The arena in 3D: the mat, its walls, and the boxes and props on it.
//
// The scene is in centimetres, y up, with the arena's centre at the
// origin. The arena's coordinates (arena.py's module docstring) map to
// it by `sceneX` and `sceneZ`: arena x is scene x, and arena y is
// scene -z, so a heading is a rotation about scene y.

import * as THREE from 'three';

// How thick the walls are, outside the arena's floor.
const WALL_THICKNESS_CM = 2;
// Pixels per centimetre in the mat's texture.
const MAT_PX_PER_CM = 4;

const COLOURS = {
  mat: '#f4f1e8',
  minorLine: '#d8d3c4',
  majorLine: '#9c9583',
  label: '#6f6857',
  wall: 0x8fa3b8,
  box: 0xa8a196,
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

export function sceneX(arena, xCm) {
  return xCm - arena.width_cm / 2;
}

export function sceneZ(arena, yCm) {
  return arena.depth_cm / 2 - yCm;
}

// Returns a group holding the arena, built from the `arena` event's
// `arena`. `maxAnisotropy` is the renderer's, for a mat that stays sharp
// seen at a low angle.
export function buildArena(arena, maxAnisotropy) {
  const group = new THREE.Group();

  const mat = new THREE.Mesh(
    new THREE.PlaneGeometry(arena.width_cm, arena.depth_cm),
    new THREE.MeshLambertMaterial({ map: matTexture(arena, maxAnisotropy) }),
  );
  mat.rotation.x = -Math.PI / 2;
  mat.receiveShadow = true;
  group.add(mat);

  // The ground around the arena, just below the mat.
  const groundSize = 4 * Math.max(arena.width_cm, arena.depth_cm);
  const ground = new THREE.Mesh(
    new THREE.PlaneGeometry(groundSize, groundSize),
    new THREE.MeshLambertMaterial({ color: COLOURS.ground }),
  );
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
  for (const obstacle of arena.obstacles) {
    const box = new THREE.Mesh(
      new THREE.BoxGeometry(obstacle.width_cm, obstacle.height_cm, obstacle.depth_cm),
      boxMaterial,
    );
    box.position.set(
      sceneX(arena, obstacle.x_cm),
      obstacle.height_cm / 2,
      sceneZ(arena, obstacle.y_cm),
    );
    box.castShadow = true;
    box.receiveShadow = true;
    group.add(box);
  }

  for (const prop of arena.props) {
    const size = prop.size_cm;
    const geometry =
      prop.shape === 'ball'
        ? new THREE.SphereGeometry(size / 2, ...BALL_SEGMENTS)
        : new THREE.BoxGeometry(size, size, size);
    const mesh = new THREE.Mesh(
      geometry,
      new THREE.MeshLambertMaterial({ color: PROP_COLOURS[prop.colour] }),
    );
    mesh.position.set(sceneX(arena, prop.x_cm), size / 2, sceneZ(arena, prop.y_cm));
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    group.add(mesh);
  }
  return group;
}

// Frees the GPU memory of a group `buildArena` returned.
export function disposeArena(group) {
  group.traverse((object) => {
    if (!object.isMesh) return;
    object.geometry.dispose();
    if (object.material.map) object.material.map.dispose();
    object.material.dispose();
  });
}

// A mat like a competition one: a line every 10 cm, a heavier one every
// 50 cm, labelled in centimetres from the arena's origin, its bottom
// left corner seen from above.
function matTexture(arena, maxAnisotropy) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.round(arena.width_cm * MAT_PX_PER_CM);
  canvas.height = Math.round(arena.depth_cm * MAT_PX_PER_CM);
  const context = canvas.getContext('2d');
  const px = (cm) => cm * MAT_PX_PER_CM;
  // Canvas rows go down from the arena's far side, y = depth.
  const row = (yCm) => px(arena.depth_cm - yCm);

  context.fillStyle = COLOURS.mat;
  context.fillRect(0, 0, canvas.width, canvas.height);

  for (const major of [false, true]) {
    context.strokeStyle = major ? COLOURS.majorLine : COLOURS.minorLine;
    context.lineWidth = major ? 3 : 1.5;
    context.beginPath();
    for (let x = 10; x < arena.width_cm; x += 10) {
      if ((x % 50 === 0) !== major) continue;
      context.moveTo(px(x), 0);
      context.lineTo(px(x), canvas.height);
    }
    for (let y = 10; y < arena.depth_cm; y += 10) {
      if ((y % 50 === 0) !== major) continue;
      context.moveTo(0, row(y));
      context.lineTo(canvas.width, row(y));
    }
    context.stroke();
  }

  context.fillStyle = COLOURS.label;
  context.font = `${px(3.5)}px system-ui, sans-serif`;
  context.textBaseline = 'bottom';
  context.textAlign = 'left';
  context.fillText('0 cm', px(1), row(0) - px(1));
  context.textAlign = 'center';
  for (let x = 50; x < arena.width_cm; x += 50) {
    context.fillText(String(x), px(x), row(0) - px(1));
  }
  context.textAlign = 'left';
  context.textBaseline = 'middle';
  for (let y = 50; y < arena.depth_cm; y += 50) {
    context.fillText(String(y), px(1), row(y) - px(2.5));
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = maxAnisotropy;
  return texture;
}
