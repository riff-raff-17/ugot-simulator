// Geometry in millimetres.
import * as THREE from 'three';

// Millimetres. Origin at the centre of the foot, +Y toward the orange face.
export function makeServo(ink = '#ff9a44') {
  const root = new THREE.Group(),
    crown = new THREE.Group();
  root.add(crown);
  crown.name = 'Movable top';
  const material = (color) => new THREE.MeshStandardMaterial({ color, roughness: 0.58 });
  const grey = material(0x353943),
    shell = material(0x303440),
    dark = material(0x171a21);
  const black = material(0x090b10),
    steel = material(0x777982);
  const pi = Math.PI,
    deg = pi / 180;
  function add(parent, geometry, mat, y) {
    const mesh = new THREE.Mesh(geometry, mat);
    parent.add(mesh);
    mesh.position.y = y;
    return mesh;
  }
  function drum(parent, r, low, high, mat, b = 0.2) {
    const profile = [
      [0, low],
      [r - b, low],
      [r, low + b],
      [r, high - b],
      [r - b, high],
      [0, high],
    ];
    return add(
      parent,
      new THREE.LatheGeometry(
        profile.map((p) => new THREE.Vector2(...p)),
        64,
      ),
      mat,
      0,
    );
  }
  drum(root, 14.4, 0, 17.8, grey, 0.35);
  function rounded(w, h, r) {
    const s = new THREE.Shape(),
      x = w / 2 - r,
      y = h / 2 - r;
    [
      [x, y],
      [-x, y],
      [-x, -y],
      [x, -y],
    ].forEach(([a, b], i) => s.absarc(a, b, r, (i * pi) / 2, ((i + 1) * pi) / 2, false));
    s.closePath();
    return s;
  }
  for (const sign of [-1, 1]) {
    const port = new THREE.Group();
    port.rotation.y = (sign * pi) / 2;
    port.position.y = 5.6;
    root.add(port);
    function sleeve(shape, hole, from, to, mat, bevel = 0) {
      if (hole) shape.holes.push(hole);
      const g = new THREE.ExtrudeGeometry(shape, {
        depth: to - from - 2 * bevel,
        curveSegments: 4,
        bevelEnabled: !!bevel,
        bevelSize: bevel,
        bevelThickness: bevel,
        bevelSegments: 1,
      });
      add(port, g, mat, 0).position.z = from + bevel;
    }
    sleeve(rounded(16.6, 10.8, 4.1), rounded(14.9, 8.2, 3.2), 10, 20, grey, 0.2);
    sleeve(rounded(15.3, 8.6, 3.3), null, 13, 14.6, black);
    sleeve(rounded(8.6, 3.1, 1.35), rounded(8.15, 2.65, 1.15), 14.55, 15.15, steel);
    sleeve(rounded(6.2, 0.65, 0.28), null, 14.6, 15.05, shell);
    for (const x of [-0.95, 0.95])
      for (const y of [-3.7, 3.7])
        add(port, new THREE.BoxGeometry(1, 1, 2.8), shell, y).position.set(x, y, 18.2);
  }
  drum(root, 20, 17.8, 30.8, grey, 0.32);
  drum(root, 18.95, 30.8, 31.5, dark);
  drum(crown, 20, 31.5, 33.85, shell);
  drum(crown, 19.25, 33.65, 42.85, shell);
  drum(crown, 15.4, 42.55, 48.5, shell);
  // Each blade has a short lip over the recessed part of the collar.
  function arc(inner, outer, start, end, low, high, mat) {
    const s = new THREE.Shape();
    s.absarc(0, 0, outer - 0.14, start * deg, end * deg, false);
    s.absarc(0, 0, inner, end * deg, start * deg, true);
    s.closePath();
    const g = new THREE.ExtrudeGeometry(s, {
      depth: high - low - 0.28,
      curveSegments: 9,
      bevelSize: 0.14,
      bevelThickness: 0.14,
      bevelSegments: 1,
    });
    add(crown, g, mat, low + 0.14).rotation.x = -pi / 2;
  }
  for (let a = 0; a < 360; a += 120) {
    arc(18.8, 20, a + 21, a + 109, 33.65, 43.85, grey);
    arc(14.8, 19.25, a + 1, a + 45, 42.75, 48.49, shell);
    arc(14.8, 19.25, a - 34, a + 1, 46.7, 48.49, shell);
  }
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1024;
  const ctx = canvas.getContext('2d');
  ctx.translate(512, 512);
  ctx.scale(32, 32);
  function ring(r, width, color) {
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.beginPath();
    ctx.arc(0, 0, r, 0, 2 * pi);
    ctx.stroke();
  }
  ring(12.3, 3.7, ink);
  ctx.globalCompositeOperation = 'destination-out';
  ring(11.55, 0.23, 'black');
  for (let i = 0; i < 3; i++) {
    ctx.beginPath();
    ctx.lineWidth = 0.64;
    ctx.arc(0, 0, 11.5, 0, 90 * deg);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(9.2, 6.3);
    ctx.lineTo(9.15, 8.2);
    ctx.quadraticCurveTo(9.15, 8.6, 8.7, 8.95);
    ctx.lineTo(6.1, 11.1);
    ctx.quadraticCurveTo(5.7, 11.4, 5.2, 11.2);
    ctx.lineTo(3.8, 10.55);
    ctx.closePath();
    ctx.fill();
    ctx.rotate((2 * pi) / 3);
  }
  ctx.globalCompositeOperation = 'source-over';
  ring(10.78, 0.67, ink);
  const map = new THREE.CanvasTexture(canvas);
  map.anisotropy = 8;
  map.colorSpace = THREE.SRGBColorSpace;
  const paint = new THREE.MeshStandardMaterial({
    map,
    transparent: true,
    polygonOffset: true,
    polygonOffsetFactor: -1,
    polygonOffsetUnits: -1,
    roughness: 0.65,
  });
  add(crown, new THREE.CircleGeometry(16, 64), paint, 48.5).rotation.set(-pi / 2, 0, -0.52);
  return root;
}
