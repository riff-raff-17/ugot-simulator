// Geometry in millimetres.
import * as THREE from 'three';
export function makeShoulder() {
  const { A, B, C, D, E, F, G, H, I, J, K, L, M, N, O, P, Q, R, S, T, U, V, W, X, Y, Z, rim } = {
    A: 114.4,
    B: 61.1,
    C: 23,
    D: 46,
    E: 36.75,
    F: 53,
    G: 33,
    H: 54.79,
    I: 47.66,
    J: 31.9,
    K: 45,
    L: 9.4,
    M: 61.2,
    N: 30.15,
    O: 11.2,
    P: 18.1,
    Q: 63.1,
    R: 17,
    S: 7.62,
    T: 36,
    U: 66,
    V: 36,
    W: 14.8,
    X: 3,
    Y: 26.75,
    Z: 1.5,
    rim: 2.3,
  };
  const root = new THREE.Group(),
    lock = new THREE.Group(),
    pivot = 17;
  root.add(lock);
  lock.position.y = pivot;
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
  function ring(outer, inner, y, h, m) {
    let s = new THREE.Shape();
    s.absarc(0, 0, outer - 0.16, 0, 2 * Math.PI);
    let p = new THREE.Path();
    p.absarc(0, 0, inner + 0.16, 0, 2 * Math.PI);
    s.holes.push(p);
    add(ext(s, h, 0.16), m, 0, y + h / 2).rotation.x = -Math.PI / 2;
  }
  ring(I / 2, K / 2, 0, E - L - 0.1, dark);
  ring(I / 2, K / 2, E - L, L - 2.2, dark);
  const capDepth = 2.25;
  ring(I / 2, J / 2, E - capDepth, capDepth, shell);
  add(ext(rr(I - 1, 4, 1.9), capDepth), shell, 0, E - capDepth / 2).rotation.x = -Math.PI / 2;
  add(new THREE.CylinderGeometry(0.53, 0.53, 0.16), gray, 0, E);
  for (let i = 0; i < 6; i++) {
    let a = (i * Math.PI) / 3;
    add(ext(rr(5, 3, 1), 2.1), edge, 21.6 * Math.sin(a), E - 4, 21.6 * Math.cos(a)).rotation.y = a;
  }
  const smooth = (t) => ((t = Math.max(0, Math.min(1, t))), t * t * (3 - 2 * t));
  function loft(rows, m = shell, parent = root, caps = true) {
    const xyz = [],
      idx = [];
    rows.forEach((row, i) => {
      row.forEach((p, j) => {
        xyz.push(...p);
        if (i) {
          let a = (i - 1) * 4 + j,
            b = (i - 1) * 4 + ((j + 1) % 4);
          idx.push(a, b, a + 4, b, b + 4, a + 4);
        }
      });
    });
    let n = xyz.length / 3 - 4;
    if (caps) idx.push(0, 1, 2, 0, 2, 3, n, n + 1, n + 2, n, n + 2, n + 3);
    let g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(xyz, 3));
    g.setIndex(idx);
    g = g.toNonIndexed();
    g.computeVertexNormals();
    add(g, m, 0, 0, 0, parent);
  }
  const seq = (a, b, n, fn) => Array.from({ length: n + 1 }, (_, i) => fn(a + ((b - a) * i) / n));
  const r = N / 2,
    ro = H - V,
    theta = Math.asin(((F + G) / 2 - V) / 22),
    cs = Math.cos(theta),
    sn = Math.sin(theta);
  const point = (a, b, z) => [U + a * cs - b * sn, V + a * sn + b * cs, z];
  const start = r - M,
    mid = start + r;
  for (let sign of [-1, 1]) {
    let width = (x) => B / 2 - 1.1 - (B / 2 - 1.1 - C / 2) * smooth((x - 18) / 30);
    function rail(a, lo, hi) {
      return [
        [lo, 0],
        [hi, 0],
        [hi, 1],
        [lo, 1],
      ].map(([h, inset]) => {
        let [x, y] = point(a, h, 0);
        return [x, y, sign * (width(x) - inset * (2.4 + 9.12 * smooth((x - D + 3) / 3)))];
      });
    }
    for (let side of [-1, 1]) {
      let rows = seq(start, 0, 120, (a) => {
        let dy = Math.sqrt(Math.max(0, r * r - Math.min(0, a - mid) ** 2));
        let h = side < 0 ? -Math.min(ro, (V + a * sn) / cs) : ro - 2 * smooth(-a / 40);
        return rail(a, side < 0 ? h : dy, side < 0 ? -dy : h);
      });
      loft(rows);
    }
    loft(
      seq(0, 1, 72, (t) => {
        const [xt, yt] = point(start, ro - 2, 0),
          [xb, yb] = point(start, -ro, 0);
        const h = 13 + 11 * Math.sqrt(1 - Math.pow(Math.max(0, 1 - 4 * t), 2)) + t * (yt - 24);
        return [
          [0, 0],
          [1, 0],
          [1, 1],
          [0, 1],
        ].map(([up, ins]) => {
          let x = -18 + t * (18 + (up ? xt : xb) + 0.06),
            y = up ? h : yb * smooth((t - 0.8) / 0.2);
          return [x, y, sign * (width(x) - ins * 2.4)];
        });
      }),
    );
    const badge = rr(27, 19, 8);
    add(ext(badge, 0.95), dark, -1, 13, sign * (B / 2 - 0.75)).rotation.z = 0.13;
    add(ext(rr(24, 16, 7), 0.2, 0.08), gray, -1, 13, sign * (B / 2 - 0.26)).rotation.z = 0.13;
    add(ext(rr(23, 15, 7), 0.25, 0.06), dark, -1, 13, sign * (B / 2 - 0.19)).rotation.z = 0.13;
  }
  // Cylindrical nose with a through opening
  for (let side of [-1, 1]) {
    loft(
      seq(-Math.PI / 2, Math.PI / 2, 180, (a) => {
        let z = side * (Math.abs(a) < 0.56 ? O / 2 + 0.45 : 0);
        return [
          [r, z],
          [ro, z],
          [ro, (side * C) / 2],
          [r, (side * C) / 2],
        ].map(([rad, w]) => point(rad * Math.cos(a), rad * Math.sin(a), w));
      }),
    );
  }
  const port = rr(O + 3.1, P + 2.7, 6.9);
  port.holes.push(rr(O + 0.36, P + 0.36, 5.6));
  const tube = add(ext(port, 8), shell, ...point(18, 0, 0));
  tube.rotation.order = 'ZXY';
  tube.rotation.z = theta;
  tube.rotation.y = Math.PI / 2;
  const tip = new THREE.Box3().setFromObject(tube, true).max.x;
  const correction = (A - I / 2 - tip) / cs;
  tube.geometry.translate(0, 0, correction);
  // The unmeasured hinge and the intermediate contours are visual fits.
  // Q fixes the outer crown at the open stop. Y is an independent clearance check.
  const openAngle = 1.03,
    radius = T / 2,
    center = (Q - pivot - radius) / Math.sin(openAngle),
    half = W / 2;
  // Raised edges preserve the circular outer profile. The centre is recessed.
  const bed = half - rim,
    limit = Math.asin(R / T),
    corner = 1.85;
  const hole = (a) => {
    const u = Math.max(0, radius * Math.abs(Math.sin(a)) - R / 2 + corner);
    return S / 2 - corner + Math.sqrt(Math.max(0, corner * corner - u * u));
  };
  const arc = (a, z, inset) => [
    center + (radius - inset) * Math.cos(a),
    (radius - inset) * Math.sin(a),
    z,
  ];
  const skin = [],
    quad = (a, b, c, d) => skin.push(...a, ...b, ...c, ...a, ...c, ...d);
  const pointAt = (a, z, layer) => {
    const h = radius * Math.sin(a),
      x = radius * Math.cos(a);
    // Shallow crown and soft transition to the round ends, estimated from the clip.
    const plane = radius - 3.05 - 0.002 * h * h;
    const depth = Math.max(0, x - plane) + Math.max(0, 1 - Math.abs(x - plane)) ** 2 / 4;
    if (layer === 0) return arc(a, z, 0);
    if (layer === 1) return [center + x - depth, h, z];
    const fade = smooth((Math.abs(h) - R / 2) / 5);
    return [
      center + x - depth - Z * (1 - fade + fade * Math.cos(a)),
      h - Z * fade * Math.sin(a),
      z,
    ];
  };
  for (const sign of [-1, 1]) {
    function section(a, cut) {
      const u = sign * (cut ? hole(a) : 0),
        v = sign * bed,
        w = sign * half;
      return [
        pointAt(a, u, 1),
        pointAt(a, v, 1),
        pointAt(a, v, 0),
        pointAt(a, w, 0),
        pointAt(a, w, 2),
        pointAt(a, u, 2),
      ];
    }
    for (const [a, b, cut] of [
      [-Math.PI / 2, -limit, false],
      [-limit, limit, true],
      [limit, Math.PI / 2, false],
    ]) {
      const rows = seq(a, b, 144, (t) => section(t, cut));
      for (let i = 1; i < rows.length; i++) {
        const p = rows[i - 1],
          q = rows[i];
        for (let k = 0; k < (cut ? 6 : 5); k++) quad(p[k], q[k], q[(k + 1) % 6], p[(k + 1) % 6]);
      }
    }
    for (const a of [-limit, limit]) {
      const p = section(a, true),
        q = section(a, false);
      quad(p[0], p[5], q[5], q[0]);
    }
  }
  for (const a of [-Math.PI / 2, Math.PI / 2])
    quad(arc(a, -half, 0), arc(a, half, 0), arc(a, half, Z), arc(a, -half, Z));
  const tipMesh = new THREE.BufferGeometry();
  tipMesh.setAttribute('position', new THREE.Float32BufferAttribute(skin, 3));
  tipMesh.computeVertexNormals();
  const tipPart = add(tipMesh, shell, 0, 0, 0, lock);
  root.inspectTip = (on) => {
    for (const part of root.children) part.visible = !on || part === lock;
    for (const part of lock.children) part.visible = !on || part === tipPart;
  };
  root.tipFocus = () => lock.localToWorld(new THREE.Vector3(center + radius - 8, 0, 0));
  let firstHalf;
  for (let sign of [-1, 1]) {
    // Socket-facing edge follows the cap. The outer edge flares into the slotted arch.
    const inside = I / 2 + 0.65,
      outside = 25.25 + Z / 2;
    const surface = seq(0, 1, 48, (t) => {
      const h = radius - 6 * (1 - t) ** 2;
      return [
        [inside, 0],
        [outside, 0],
        [outside, X],
        [inside, X],
      ].map(([z, u]) => [(z === inside ? 5 : 14) * t, h - u, sign * z]);
    });
    for (let i = 1; i <= 100; i++) {
      const a = (i * Math.PI) / 200,
        s = Math.sin(a),
        c = Math.cos(a);
      const xo = 14 + (center - 14) * s,
        zo = half + (outside - half) * Math.pow(c, 1.55);
      const zi = (inside * zo) / outside,
        xi = 5 + (inside - 5) * Math.sqrt(1 - (zi / inside) ** 2);
      const th = X + (Z - X) * smooth(s * 1.5);
      surface.push([
        [xi, radius, sign * zi],
        [xo, radius, sign * zo],
        [xo, radius - th, sign * zo],
        [xi, radius - th, sign * zi],
      ]);
    }
    if (sign === -1) firstHalf = surface;
    else {
      const joined = firstHalf.concat(surface.reverse());
      for (const side of [-1, 1]) {
        loft(
          joined.map((row) => row.map(([x, y, z]) => [x, side * y, z])),
          shell,
          lock,
        );
      }
    }
    add(ext(rr(9, 24, 4), Z), dark, 0, 0, sign * 25.2, lock);
    loft(
      seq(-18, 0, 40, (x) => {
        let z = Math.sqrt((I / 2) ** 2 - x * x) - 0.12,
          y =
            13 +
            11 * Math.sqrt(1 - Math.pow(Math.max(0, 1 - (4 * (x + 18)) / 32), 2)) +
            0.26 * (x + 18);
        return [
          [0, z - 0.3],
          [0, 28],
          [y, 28],
          [y, z - 0.3],
        ].map(([a, b]) => [x, a, sign * b]);
      }),
      shell,
    );
  }
  root.turn = (t) => {
    lock.rotation.z = 0.215 + t * (openAngle - 0.215);
  };
  root.turn(0);
  root.userData.mount = { theta, U, V, capSeat: E - capDepth };
  return root;
}
