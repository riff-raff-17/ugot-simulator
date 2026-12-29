// Geometry in millimetres.
import * as THREE from 'three';
export function makeBracket() {
  const { A, B, C, D, E, F, G, H, I, J, K, L, M, N, O, P, Q, R, S, T, U } = {
    A: 100.7,
    B: 81.4,
    C: 48.4,
    D: 42,
    E: 45.4,
    F: 31.4,
    G: 15.5,
    H: 12.5,
    I: 18.4,
    J: 10.4,
    K: 25.4,
    L: 15.4,
    M: 34.3,
    N: 15.4,
    O: 74.5,
    P: 16.4,
    Q: 10.6,
    R: 2.5,
    S: 3.1,
    T: 31.1,
    U: 45.4,
  };
  const root = new THREE.Group();
  const mat = (c) =>
    new THREE.MeshStandardMaterial({ color: c, roughness: 0.5, side: THREE.DoubleSide });
  const shell = mat(0x383e49),
    dark = mat(0x262c37),
    edge = mat(0x171d27),
    gray = mat(0x687182);
  function add(g, m = shell, x = 0, y = 0, z = 0, parent = root) {
    const obj = new THREE.Mesh(g, m);
    parent.add(obj);
    obj.position.set(x, y, z);
    return obj;
  }
  function rr(w, h, r, x = 0, y = 0) {
    let s = new THREE.Shape();
    for (let i = 0; i < 4; i++)
      s.absarc(
        x + (i == 0 || i == 3 ? 1 : -1) * (w / 2 - r),
        y + (i < 2 ? 1 : -1) * (h / 2 - r),
        r,
        (i * Math.PI) / 2,
        ((i + 1) * Math.PI) / 2,
      );
    s.closePath();
    return s;
  }
  function ext(s, t, b = 0.18) {
    return new THREE.ExtrudeGeometry(s, {
      depth: t - 2 * b,
      bevelThickness: b,
      bevelSize: b,
      bevelSegments: 3,
      curveSegments: 24,
    }).translate(0, 0, b - t / 2);
  }

  const brass = mat(0xbe874c),
    c = E / 2,
    w = O / 2,
    inner = D / 2,
    far = E + C,
    back = A - far;
  const flat = (s, y, t, m = shell, b = 0.16) => {
    const a = add(ext(s, t, b), m, 0, y + t / 2);
    a.rotation.x = -Math.PI / 2;
    return a;
  };
  const circle = (x, z, r) => {
    const p = new THREE.Shape();
    p.absarc(x, z, r, 0, 2 * Math.PI);
    return p;
  };
  const plate = (x, z, a, b, r, y, h, m = shell) =>
    flat(rr(a - 0.3, b - 0.3, r, x, z), y, h, m, 0.15);
  const side = (s, z, t, m = shell, b = 0.14) => add(ext(s, t, b), m, 0, 0, z);
  const pads = [
    [40, 25.3],
    [92, 25.3],
    [40, -25.3],
    [92, -25.3],
  ];
  const bores = [
    [57, 25.4],
    [57, -25.4],
    [A - back / 2, 0],
  ];
  const rail = new THREE.Shape();
  const outer = A - 0.16,
    stop = far + 0.16,
    a = D / 2 + 0.16;
  rail.moveTo(26, a);
  rail.lineTo(stop - 4, a);
  rail.quadraticCurveTo(stop, a, stop, a - 4);
  rail.lineTo(stop, -a + 4);
  rail.quadraticCurveTo(stop, -a, stop - 4, -a);
  rail.lineTo(26, -a);
  rail.lineTo(26, -30.5);
  rail.lineTo(outer - 10, -30.5);
  rail.quadraticCurveTo(outer, -30.5, outer, -20.5);
  rail.lineTo(outer, 20.5);
  rail.quadraticCurveTo(outer, 30.5, outer - 10, 30.5);
  rail.lineTo(26, 30.5);
  rail.closePath();
  for (const [x, z] of [...pads, ...bores]) rail.holes.push(circle(x, z, 2.18));
  flat(rail, 8, H - 8);
  for (const [x, z] of pads) {
    const boss = rr(10.4, 9.6, 3.5, x, z);
    boss.holes.push(circle(x, z, 2.2));
    flat(boss, H - 0.1, G - H + 0.1);
    const dx = x < 50 ? 1 : -1;
    const ramp = new THREE.Shape();
    ramp.moveTo(x + dx * 2.5, H - 0.3);
    ramp.lineTo(x + dx * 2.5, G - 0.17);
    ramp.bezierCurveTo(x + dx * 6, G - 0.17, x + dx * 7, H, x + dx * 10, H);
    ramp.lineTo(x + dx * 10, H - 0.3);
    ramp.closePath();
    side(ramp, z, 8.7, shell, 0.1);
    const insert = circle(x, z, 1.97);
    insert.holes.push(circle(x, z, 1.37));
    flat(insert, 8, G - 8, brass, 0.06);
    for (let i = 0; i < 5; i++)
      add(new THREE.TorusGeometry(1.32, 0.1, 6, 32), brass, x, G - 0.6 - i * 0.62, -z).rotation.x =
        Math.PI / 2;
  }
  for (const sign of [-1, 1]) {
    const flange = new THREE.Shape();
    flange.moveTo(14, sign * 19);
    flange.lineTo(26, sign * (w - 0.18));
    flange.lineTo(90.5, sign * (w - 0.18));
    flange.lineTo(94, sign * 29);
    flange.lineTo(37, sign * 28.2);
    flange.lineTo(34, sign * 19);
    flange.closePath();
    const flangeMesh = flat(flange, 5, 2.5);
    const pos = flangeMesh.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++)
      pos.setZ(i, pos.getZ(i) + 0.47 * Math.min(10, w - Math.abs(pos.getY(i))));
    flangeMesh.geometry.computeVertexNormals();
    plate(59, sign * 29.8, 64, 2.3, 0.75, 7.4, 4.95);
    plate(72, sign * 25.4, 18, 1.4, 0.5, H - 0.1, 0.31, shell);
    for (const [x, len] of [
      [K, L],
      [K + L + M, N],
    ]) {
      plate(x + len / 2, sign * (w - 1.25), len, 2.5, 0.65, 1.25, 4.5);
      const foot = new THREE.Shape();
      foot.moveTo(x + 0.14, w - 2.4);
      foot.lineTo(x + len - 0.14, w - 2.4);
      foot.lineTo(x + len - 0.14, w + 0.9);
      foot.lineTo(x + len - 2, B / 2 - 0.14);
      foot.lineTo(x + 2, B / 2 - 0.14);
      foot.lineTo(x + 0.14, w + 0.9);
      foot.closePath();
      flat(foot, 0, 1.85, dark, 0.14).scale.y = sign;
    }
    for (let x = 46; x < 88; x += 6)
      if (Math.abs(x - 57) > 3) plate(x, sign * 25.3, 1, 8, 0.28, 7.35, 0.74, dark);
  }

  const floor = 9.1,
    low = 17.6,
    high = low + J,
    bore = 19.6;
  plate(c, 0, E - 1, U - 1, 12, floor, low - floor, dark).name = 'Socket floor';
  function collar(y, h, shrink, m) {
    const body = rr(E - 0.32 - shrink, U - 0.32 - shrink, 12, c, 0);
    body.holes.push(circle(c, 0, bore + 0.16));
    flat(body, y, h, m);
  }
  collar(high, F - high, 0, dark);
  function halfRing(gap, y, h, shrink, m) {
    const a = c - 0.12 - shrink,
      rad = 12,
      b = a - rad,
      r = bore + 0.12;
    const shape = new THREE.Shape(),
      q = gap + 0.12,
      ang = Math.acos(q / r);
    shape.moveTo(c + q, -a);
    shape.lineTo(c + b, -a);
    shape.absarc(c + b, -b, rad, -Math.PI / 2, 0);
    shape.lineTo(c + a, b);
    shape.absarc(c + b, b, rad, 0, Math.PI / 2);
    shape.lineTo(c + q, a);
    shape.lineTo(c + q, r * Math.sin(ang));
    shape.absarc(c, 0, r, ang, -ang, true);
    shape.closePath();
    for (const sign of [-1, 1]) {
      const a = flat(shape, y, h, m, 0.12);
      a.scale.x = sign;
      if (sign < 0) a.position.x = E;
    }
  }
  halfRing(I / 2, low, 5.23, 0.45, dark);
  halfRing(I / 2, low + 5.22, J - 5.22, 0, dark);
  for (const sgn of [-1, 1])
    for (const h of [-1, 1]) {
      const bevel = new THREE.Shape(),
        x = c + (sgn * I) / 2,
        y = h > 0 ? low : high;
      bevel.moveTo(x + sgn * 0.3, y - h * 0.25);
      bevel.lineTo(x - sgn * 3.4, y - h * 0.25);
      bevel.quadraticCurveTo(x, y, x + sgn * 0.02, y + h * 3.4);
      bevel.lineTo(x + sgn * 0.3, y + h * 3.4);
      bevel.closePath();
      for (const z of [-20, 20]) side(bevel, z, 4.45, dark, 0.035);
    }
  for (const sign of [-1, 1]) {
    const r = T / 2 + 0.12,
      lip = new THREE.Shape();
    lip.absarc(c, 0, 19.84, -1.0, 1);
    lip.absarc(c, 0, r, 1, -1, true);
    lip.closePath();
    const l = flat(lip, F - 2.25, 2.25, shell, 0.12);
    l.scale.x = sign;
    if (sign < 0) l.position.x = E;
    for (let j = -3; j <= 3; j++) {
      let a = j * 0.26;
      const rib = plate(
        c + sign * 19.3 * Math.cos(a),
        19.3 * Math.sin(a),
        1.35,
        1,
        0.28,
        low,
        F - 2.35 - low,
        edge,
      );
      const g = rib.geometry;
      g.translate(-c - sign * 19.3 * Math.cos(a), -19.3 * Math.sin(a), 0);
      rib.rotation.order = 'YXZ';
      rib.rotation.y = sign * a;
      rib.position.x = c + sign * 19.3 * Math.cos(a);
      rib.position.z = -19.3 * Math.sin(a);
    }
    for (const other of [-1, 1])
      for (let j = 1; j < 10; j++) {
        let a = (j * Math.PI) / 20;
        add(
          new THREE.CylinderGeometry(0.54, 0.54, F - 20.3, 12),
          dark,
          c + sign * (c - 12.41 + 12 * Math.cos(a)),
          (F + 18.7) / 2,
          other * (c - 12.41 + 12 * Math.sin(a)),
        );
      }
  }
  const x = 0.65,
    y = floor - S - R;
  const hook = new THREE.Shape();
  hook.moveTo(x, floor);
  hook.lineTo(x, y + 1);
  hook.quadraticCurveTo(x, y, x + 1, y);
  hook.lineTo(x + Q - 0.24, y);
  hook.lineTo(x + Q - 0.24, y + R - 0.24);
  hook.lineTo(x + 2.55, y + R - 0.24);
  hook.lineTo(x + 2.55, floor);
  hook.closePath();
  side(hook, 0, P - 0.24, dark, 0.12);
  for (const z of [-4, 0, 4]) plate(x + 0.03, z, 0.87, 0.8, 0.2, y + 0.1, S + R, edge);
  for (const z of [-13, 13])
    for (const x of [11, 34]) {
      add(new THREE.CylinderGeometry(2.45, 2.45, 0.5, 32), edge, x, floor - 0.18, z);
      add(new THREE.CylinderGeometry(1.65, 1.65, 0.53, 24), dark, x, floor - 0.25, z);
      for (let a of [0, Math.PI / 2])
        add(new THREE.BoxGeometry(2, 0.2, 0.35), edge, x, floor - 0.52, z).rotation.y = a;
    }
  return root;
}
