// Geometry in millimetres.
import * as THREE from 'three';
export const dims = {
  A: 118.2,
  B: 48.35,
  C: 32.1,
  D: 31.3,
  E: 62.1,
  F: 33.15,
  G: 23.1,
  H: 9.6,
  I: 39.8,
  J: 62.6,
  K: 49.3,
  L: 39.6,
  M: 5.2,
  N: 8.9,
  O: 48.3,
  P: 21.88,
  Q: 14.2,
  R: 18.1,
  S: 10.9,
  T: 3.5,
  U: 10.1,
};
export function makeArm() {
  const { A, B, C, D, E, F, G, H, I, J, K, L, M, N, O, P, Q, R, S, T, U } = dims;
  const root = new THREE.Group(),
    c = A - B / 2,
    r = B / 2,
    w = O / 2,
    h = D / 2,
    nose = A - B - E;
  const mat = (color) =>
    new THREE.MeshStandardMaterial({ color, roughness: 0.53, side: THREE.DoubleSide });
  const shell = mat(0x333a47),
    inner = mat(0x242a35);
  function add(g, m, x = 0, y = 0, z = 0) {
    const mesh = new THREE.Mesh(g, m);
    root.add(mesh);
    mesh.position.set(x, y, z);
    return mesh;
  }
  function extr(s, t, b = 0.23) {
    return new THREE.ExtrudeGeometry(s, {
      depth: t - 2 * b,
      curveSegments: 30,
      bevelSize: b,
      bevelThickness: b,
      bevelSegments: 2,
    }).translate(0, 0, b);
  }
  function flat(s, y, t, m = shell, b = 0.23) {
    const obj = add(extr(s, t, b), m, 0, y);
    obj.rotation.x = -Math.PI / 2;
    return obj;
  }
  function rounded(a, b, rad) {
    const s = new THREE.Shape();
    for (const [i, x, y] of [
      [0, 1, 1],
      [1, -1, 1],
      [2, -1, -1],
      [3, 1, -1],
    ])
      s.absarc(
        x * (a / 2 - rad),
        y * (b / 2 - rad),
        rad,
        (i * Math.PI) / 2,
        ((i + 1) * Math.PI) / 2,
      );
    s.closePath();
    return s;
  }
  const port = rounded(P - 0.4, Q - 0.4, 5);
  port.holes.push(rounded(R + 0.4, S + 0.4, 4.3));
  add(extr(port, nose + 0.1, 0.2), shell, 0, G / 2).rotation.y = Math.PI / 2;
  add(extr(rounded(R + 0.6, S + 0.6, 4), 0.3, 0), mat(0x0b1018), 2.5, G / 2).rotation.y =
    Math.PI / 2;
  const frame = new THREE.Shape();
  frame.moveTo(I, w - 0.25);
  frame.bezierCurveTo(16, w - 0.25, 3, 18, 3, 0);
  frame.bezierCurveTo(3, -18, 16, -w + 0.25, I, -w + 0.25);
  frame.lineTo(I, -h - 0.25);
  frame.lineTo(nose + h, -h - 0.25);
  frame.absarc(nose + h, 0, h + 0.25, -Math.PI / 2, Math.PI / 2, true);
  frame.lineTo(I, h + 0.25);
  frame.closePath();
  flat(frame, 0, G, shell, 0.25);
  const wall = 2,
    rb = r - 0.6,
    lowY = 4.16,
    highY = G - 4.72;
  const gap = 6,
    shoulderX = I + 0.25 + gap;
  // One locking piece. Its outer edge passes the end of the fixed rail
  // with 6 mm clearance at the inside edge of each rail.
  const lock = new THREE.Shape();
  lock.moveTo(shoulderX, h);

  // Both edges of each lip trace the same rounded wall, easing into the stripe.
  function curve(t, offset = 0) {
    const u = 1 - t;
    const x =
      u ** 3 * shoulderX +
      3 * u * u * t * (shoulderX + 5) +
      3 * u * t * t * (shoulderX + 10) +
      t ** 3 * (c - 30);
    const z = u ** 3 * h + 3 * u * u * t * (h + 5.8) + (3 * u * t * t + t ** 3) * r;
    return [x - offset * u * u, z];
  }
  function follow(path, side, offset, reverse = false) {
    for (let i = 0; i <= 32; i++) {
      const [x, z] = curve(reverse ? 1 - i / 32 : i / 32, offset);
      path.lineTo(x, side * z);
    }
  }
  follow(lock, 1, 0);
  lock.lineTo(c, r);
  lock.absarc(c, 0, r, Math.PI / 2, -Math.PI / 2, true);
  follow(lock, -1, 0, true);
  const xInside = c - Math.sqrt(r * r - h * h),
    innerEnd = L + M + 10;
  lock.lineTo(xInside, -h);
  lock.absarc(c, 0, r, Math.PI + Math.asin(h / r), Math.PI - Math.asin(h / r), true);
  lock.lineTo(shoulderX, h);
  lock.closePath();
  const bore = new THREE.Path();
  bore.absarc(c, 0, r - wall, 0, Math.PI * 2);
  lock.holes.push(bore);
  // Paint the stripe directly on the outer faces, using local coordinates.
  const coating = inner.clone();
  coating.onBeforeCompile = (shader) => {
    shader.vertexShader =
      'varying vec3 localPoint;\n' +
      shader.vertexShader.replace(
        '#include <begin_vertex>',
        '#include <begin_vertex>\nlocalPoint=position;',
      );
    shader.fragmentShader =
      'varying vec3 localPoint;\n' +
      shader.fragmentShader.replace(
        '#include <color_fragment>',
        `
   #include <color_fragment>
   float radial=length(vec2(max(0.0,localPoint.x-${c.toFixed(6)}),localPoint.y));
   float distanceToLine=length(vec2(max(0.0,${(J + T / 2).toFixed(6)}-localPoint.x),localPoint.z-${(U + T / 2 - lowY).toFixed(6)}));
   float aa=max(fwidth(distanceToLine)*0.5,0.001);
   if(radial>${(r - 0.15).toFixed(6)}) diffuseColor.rgb=mix(diffuseColor.rgb,vec3(1.,.283,.023),1.-smoothstep(${T / 2}-aa,${T / 2}+aa,distanceToLine));
  `,
      );
  };
  const latch = flat(lock, lowY, highY - lowY, coating, 0);
  latch.name = 'Servo locking sleeve';
  const collar = (y1, y2, a, b) => {
    add(new THREE.CylinderGeometry(b, a, y2 - y1, 120, 1, true), inner, c, (y1 + y2) / 2);
    add(
      new THREE.CylinderGeometry(b - wall, a - wall, y2 - y1, 120, 1, true),
      inner,
      c,
      (y1 + y2) / 2,
    );
  };
  collar(0, lowY, rb, r);
  collar(highY, F - 2.84, r, rb);
  add(new THREE.RingGeometry(rb - wall, rb, 120), shell, c).rotation.x = Math.PI / 2;
  const cap = new THREE.Shape();
  cap.absarc(c, 0, rb - 0.25, 0, Math.PI * 2);
  const hole = new THREE.Path();
  hole.absarc(c, 0, C / 2 + 0.25, 0, Math.PI * 2, true);
  cap.holes.push(hole);
  flat(cap, F - 3.2, 3.2, shell, 0.25);
  for (const sign of [-1, 1]) {
    // End the rails inside the wall so they cannot protrude into the bore.
    function tangentRail(start, z0, z1, y, height, material) {
      const s = new THREE.Shape();
      s.moveTo(start, sign * z0);
      for (let i = 0; i <= 40; i++) {
        const z = z0 + ((z1 - z0) * i) / 40;
        s.lineTo(c - Math.sqrt(Math.max(0, (r - 1.15) ** 2 - z * z)), sign * z);
      }
      s.lineTo(start, sign * z1);
      s.closePath();
      flat(s, y, height, material, 0);
    }
    // Rounded returns on the fixed frame, continuous through the rail depth.
    const bottom = 4.1,
      topEdge = G - 4.65,
      fillet = gap / 2;
    const corner = new THREE.Shape();
    const edge = I + 0.25;
    corner.moveTo(I - 0.22, bottom - 0.12);
    corner.lineTo(edge + fillet, bottom - 0.12);
    corner.absarc(edge + fillet, bottom + fillet, fillet, -Math.PI / 2, -Math.PI, true);
    corner.lineTo(edge, topEdge - fillet);
    corner.absarc(edge + fillet, topEdge - fillet, fillet, Math.PI, Math.PI / 2, true);
    corner.lineTo(edge + fillet, topEdge + 0.12);
    corner.lineTo(I - 0.22, topEdge + 0.12);
    corner.closePath();
    // Relieve the hidden edge of the fillet along the sweep of the bridge.
    const trim = extr(corner, w - h, 0),
      verts = trim.attributes.position;
    for (let i = 0; i < verts.count; i++) {
      const z = sign === 1 ? h + verts.getZ(i) : w - verts.getZ(i);
      const limit = edge + 1.42 + (z - h) * 0.2;
      verts.setX(i, Math.min(verts.getX(i), limit));
    }
    trim.computeVertexNormals();
    add(trim, shell, 0, 0, sign === 1 ? h : -w);
    // Short flanges follow the curved end of the sliding piece.
    const tab = new THREE.Shape();
    tab.moveTo(shoulderX - 1.7, sign * h);
    follow(tab, sign, 1.7);
    follow(tab, sign, -0.24, true);
    tab.lineTo(shoulderX - 0.6, sign * (h - 1.15));
    tab.quadraticCurveTo(shoulderX - 2.2, sign * (h - 1.6), shoulderX - 1.7, sign * h);
    tab.closePath();
    for (const y of [lowY + 0.08, highY - 1.6]) {
      latch.attach(flat(tab, y, 1.52, inner, 0));
    }
    tangentRail(I, h, w, 0, 4.1, shell);
    // A continuous shoulder runs from the rail into the round collar.
    const smooth = (t) => t * t * (3 - 2 * t);
    const points = [],
      indices = [];
    for (let i = 0; i <= 48; i++) {
      const t = i / 48,
        u = smooth(t);
      const x = i === 0 ? I - 0.1 : c - 28 + 16 * t;
      const top = G + (F - G - 0.04) * u;
      const out = w - 4.7 * u;
      const inside = Math.max(h + 0.05, Math.sqrt(Math.max(0, (r - 1.45) ** 2 - (x - c) ** 2)));
      const low = G - 4.65;
      const section = [
        [inside, low],
        [inside, top - 0.3],
        [inside + 0.3, top],
        [out - 0.3, top],
        [out, top - 0.3],
        [out, low],
      ];
      for (const [z, y] of section) points.push(x, y, sign * z);
      if (i)
        for (let j = 0; j < 6; j++) {
          const k = (i - 1) * 6 + j,
            l = (i - 1) * 6 + ((j + 1) % 6);
          indices.push(k, l, l + 6, k, l + 6, k + 6);
        }
    }
    for (const base of [0, 48 * 6])
      for (let i = 1; i < 5; i++) indices.push(base, base + i, base + i + 1);
    const shoulder = new THREE.BufferGeometry();
    shoulder.setAttribute('position', new THREE.Float32BufferAttribute(points, 3));
    shoulder.setIndex(indices);
    const faces = shoulder.toNonIndexed();
    faces.computeVertexNormals();
    add(faces, shell);
  }
  // Build the curved bridge in strips around a genuine through-opening.
  const width = 15.8,
    height = 5.8,
    cornerRadius = 1.5;
  const half = (highY - lowY) / 2,
    mid = (lowY + highY) / 2;
  const bridge = [],
    zs = [-h, h];
  for (let i = -40; i <= 40; i++) zs.push((i * width) / 80);
  for (let j = 0; j <= 16; j++) {
    const z = width / 2 - cornerRadius + cornerRadius * Math.sin((j * Math.PI) / 32);
    zs.push(z, -z);
  }
  for (let j = 1; j < 18; j++) {
    const z = width / 2 + ((h - width / 2) * j) / 18;
    zs.push(z, -z);
  }
  const cuts = [...new Set(zs)].sort((a, b) => a - b);
  function pt(z, y, back) {
    const x0 = back ? L + M : L,
      x1 = back ? innerEnd : shoulderX;
    return [x0 + (x1 - x0) * (z / h) ** 2, mid + y, z];
  }
  function quad(a, b, c, d) {
    bridge.push(...a, ...b, ...c, ...a, ...c, ...d);
  }
  function slot(z) {
    const dx = Math.max(0, Math.abs(z) - width / 2 + cornerRadius);
    return height / 2 - cornerRadius + Math.sqrt(Math.max(0, cornerRadius ** 2 - dx ** 2));
  }
  for (let i = 1; i < cuts.length; i++) {
    const a = cuts[i - 1],
      b = cuts[i],
      hole = Math.abs((a + b) / 2) < width / 2;
    for (const sign of [-1, 1]) {
      const u = sign * half,
        va = hole ? sign * slot(a) : 0,
        vb = hole ? sign * slot(b) : 0;
      for (const side of [0, 1])
        quad(pt(a, va, side), pt(b, vb, side), pt(b, u, side), pt(a, u, side));
      quad(pt(a, u, 0), pt(b, u, 0), pt(b, u, 1), pt(a, u, 1));
      if (hole) quad(pt(a, va, 1), pt(b, vb, 1), pt(b, vb, 0), pt(a, va, 0));
    }
  }
  for (const z of [-width / 2, width / 2]) {
    const v = slot(z);
    quad(pt(z, -v, 0), pt(z, v, 0), pt(z, v, 1), pt(z, -v, 1));
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(bridge, 3));
  g.computeVertexNormals();
  latch.attach(add(g, inner));
  const pivot = new THREE.Group();
  pivot.position.x = c;
  root.add(pivot);
  pivot.attach(latch);
  root.turn = (u) => {
    pivot.rotation.y = (u * Math.PI) / 4;
  };
  return root;
}
