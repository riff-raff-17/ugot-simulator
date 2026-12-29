// Geometry in millimetres.
import * as THREE from 'three';
export const mm = {
  A: 145.8,
  B: 51.7,
  C: 35.6,
  D: 35.6,
  E: 7,
  F: 109,
  G: 48.3,
  H: 30.1,
  I: 12.1,
  J: 9,
  K: 18.3,
  L: 73,
  M: 81.7,
  N: 58.2,
  O: 95.6,
  P: 98.9,
  Q: 12.57,
  R: 22.17,
  S: 2.9,
  T: 12.1,
  U: 25,
};
export function makeGripper() {
  const { A, B, C, D, E, F, G, H, I, J, K, L, M, N, O, P, Q, R, S, T, U } = mm;
  const model = new THREE.Group();
  const mat = (color) => new THREE.MeshStandardMaterial({ color, roughness: 0.55 });
  const graphite = mat(0x333946),
    rubber = mat(0x141923),
    orange = mat(0xf28a32),
    edge = mat(0x272e3a);
  function mesh(group, g, m, x = 0, y = 0, z = 0) {
    const obj = new THREE.Mesh(g, m);
    obj.position.set(x, y, z);
    group.add(obj);
    return obj;
  }
  const box = (group, m, w, h, t, ...xyz) => mesh(group, new THREE.BoxGeometry(w, h, t), m, ...xyz);
  function extr(s, h, b = 0.25) {
    return new THREE.ExtrudeGeometry(s, {
      depth: h - 2 * b,
      bevelThickness: b,
      bevelSize: b,
      bevelSegments: 3,
      curveSegments: 48,
    }).translate(0, 0, -h / 2 + b);
  }
  function rounded(x, y, w, h, r) {
    const s = new THREE.Shape();
    s.moveTo(x + r, y);
    s.lineTo(x + w - r, y);
    s.quadraticCurveTo(x + w, y, x + w, y + r);
    s.lineTo(x + w, y + h - r);
    s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    s.lineTo(x + r, y + h);
    s.quadraticCurveTo(x, y + h, x, y + h - r);
    s.lineTo(x, y + r);
    s.quadraticCurveTo(x, y, x + r, y);
    return s;
  }
  const rim = C / 2 + E,
    rad = G / 2;
  function ring(front, back, hole) {
    const s = new THREE.Shape();
    s.absarc(0, 0, rad - 0.32, 0, 2 * Math.PI, false);
    const t = new THREE.Path();
    t.absarc(0, 0, hole + 0.32, 0, Math.PI * 2, true);
    s.holes.push(t);
    return mesh(model, extr(s, front - back, 0.32), graphite, 0, 0, (front + back) / 2);
  }
  const socket = ring(rim - 7, rim - D, 22.7);
  ring(rim, rim - 7, 16.1);
  mesh(model, extr(rounded(-20, -1.5, 40, 3, 1), 3, 0.24), graphite, 0, 0, rim - 1.6).rotation.z =
    0.14;
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI) / 4;
    box(model, edge, 1.5, 1.1, 25, 22 * Math.cos(a), 22 * Math.sin(a), rim - D + 14).rotation.z = a;
  }
  const rear = L - B,
    r = C / 2 - 1,
    s = new THREE.Shape();
  s.moveTo(-L + C / 2, r);
  s.absarc(-L + C / 2, 0, r, Math.PI / 2, Math.PI * 1.5, false);
  s.lineTo(-rear - 5, -r);
  s.quadraticCurveTo(-rear - 1, -r, -rear - 1, -r + 4);
  s.lineTo(-rear - 1, r - 4);
  s.quadraticCurveTo(-rear - 1, r, -rear - 5, r);
  s.closePath();
  const body = mesh(model, extr(s, H, 1), graphite);
  body.rotation.x = -Math.PI / 2;
  const block = mesh(
    model,
    extr(rounded(-K / 2 + 0.6, -12, K - 1.2, 24, 1.6), J, 0.6),
    graphite,
    -rear - K / 2 - 2,
    H / 2 + J / 2,
    0,
  );
  block.rotation.x = -Math.PI / 2;
  mesh(model, extr(rounded(-7, -3, 14, 6, 2.9), 0.5, 0.12), rubber, -48, 6, C / 2);
  mesh(model, extr(rounded(-4.4, -1.5, 8.8, 3, 1.45), 0.6, 0.12), edge, -48, 6, C / 2 + 0.05);
  mesh(model, extr(rounded(-3.6, -0.95, 7.2, 1.9, 0.8), 0.6, 0.08), rubber, -48, 6, C / 2 + 0.2);
  mesh(model, extr(rounded(-72, -4, 18, 8, 1), 0.36, 0.1), edge, 0, H / 2, 0).rotation.x =
    -Math.PI / 2;
  const fingers = [];
  const tip = A - rad - F,
    outer = U / 2 - Q / 2,
    half = R / 2;
  const jawAngle = Math.asin((P - M) / 2 / Math.hypot(tip, 1.2)) - Math.atan2(1.2, tip);
  const lip = Q / 2 - 0.25 - 2.1 * Math.exp((-half * half) / 23);
  const padAngle = Math.asin((M - N) / 2 / Math.hypot(half, lip)) - Math.atan2(lip, half);
  for (const sign of [-1, 1]) {
    const side = new THREE.Group();
    model.add(side);
    side.scale.z = sign;
    const finger = new THREE.Group();
    side.add(finger);
    fingers.push(finger);
    const blade = new THREE.Shape();
    blade.moveTo(49, outer);
    blade.lineTo(14, outer);
    blade.bezierCurveTo(0, outer, -6, 5.4, -tip, 1.2);
    blade.lineTo(-tip + 1.5, -1.15);
    blade.bezierCurveTo(-5, 2.5, 0, outer - S, 14, outer - S);
    blade.lineTo(49, outer - S);
    blade.closePath();
    const arm = mesh(finger, extr(blade, I, 0), graphite);
    arm.rotation.x = Math.PI / 2;
    mesh(finger, new THREE.CylinderGeometry(1.6, 1.6, I, 24), edge);
    mesh(finger, new THREE.CylinderGeometry(0.64, 0.64, I + 0.05, 16), graphite);
    box(finger, graphite, 2, I - 1, 3.8, 0, 0, 2);
    const pad = new THREE.Group();
    finger.add(pad);
    finger.pad = pad;
    function band(len, height, depth, thickness, m) {
      const t = new THREE.Shape();
      function edgeAt(u) {
        return -Q / 2 + depth + 2.1 * Math.exp((-u * u) / 23);
      }
      for (let j = 0; j <= 36; j++) {
        const u = len * (j / 36 - 0.5);
        t[j ? 'lineTo' : 'moveTo'](u, edgeAt(u));
      }
      for (let j = 36; j >= 0; j--) {
        const u = len * (j / 36 - 0.5);
        t.lineTo(u, edgeAt(u) + thickness);
      }
      t.closePath();
      mesh(pad, extr(t, height, 0), m).rotation.x = Math.PI / 2;
    }
    band(R, T, 0.25, 1.65, orange);
    band(R - 1.3, T - 1.35, 0, 0.5, rubber);
    box(pad, orange, 3, T - 2, 3.5, 0, 0, -1.65);
  }
  // Circular interpolation through measured pin positions, for display only.
  const k = 0.5 / Math.tan(jawAngle / 2);
  const cx = -(F + O) / 2 + (k * (M - Q)) / 2,
    cz = (M + Q) / 4 - k * (F - O);
  model.pose = (value) => {
    const u = Number(value),
      theta = u * jawAngle;
    const x = cx + (-F - cx) * Math.cos(theta) + (Q / 2 - cz) * Math.sin(theta);
    const z = cz - (-F - cx) * Math.sin(theta) + (Q / 2 - cz) * Math.cos(theta);
    for (const f of fingers) {
      f.position.set(x, 0, z);
      f.rotation.y = theta;
      f.pad.rotation.y = u * (padAngle - jawAngle);
    }
  };
  const size = (o) => new THREE.Box3().setFromObject(o, true).getSize(new THREE.Vector3());
  model.pose(false);
  model.updateMatrixWorld(true);
  model.pose(true);
  model.updateMatrixWorld(true);
  const check = (key, val) => {
    if (Math.abs(val - mm[key]) > 0.01) throw Error(key + ' differs: ' + val);
  };
  const ext = (o) => new THREE.Box3().setFromObject(o, true);
  const pin = () => fingers[1].getWorldPosition(new THREE.Vector3());
  check('M', pin().z * 2);
  check('N', ext(fingers[1].pad).min.z * 2);
  check('O', -pin().x);
  check('P', size(model).z);
  model.pose(false);
  model.updateMatrixWorld(true);
  check('A', size(model).x);
  check('B', size(body).x);
  check('C', size(body).z);
  check('D', ext(model).max.z - ext(socket).min.z);
  check('E', ext(model).max.z - ext(body).max.z);
  check('F', -pin().x);
  check('G', size(socket).y);
  check('H', size(body).y);
  check('I', size(fingers[1].children[0]).y);
  check('J', size(block).y);
  check('K', size(block).x);
  check('L', -ext(body).min.x);
  check('Q', pin().z * 2);
  check('R', size(fingers[1].pad).x);
  check('T', size(fingers[1].pad).y);
  check('U', ext(fingers[1]).max.z * 2);
  const wall = fingers[1].children[0].geometry.attributes.position;
  const ends = Array.from({ length: wall.count }, (_, i) => i)
    .filter((i) => wall.getX(i) > 48)
    .map((i) => wall.getY(i));
  check('S', Math.max(...ends) - Math.min(...ends));
  return model;
}
