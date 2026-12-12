// The mecanum robot in 3D, built from simple shapes at its measured
// size (the `arena` event's `robot`), not a copy of UBTECH's design
// (ADR-0005).
//
// In the robot's own frame, as in the scene (arena.js): forward is -z,
// right is +x and up is +y, with its centre on the floor at the origin.

import * as THREE from 'three';

const COLOURS = {
  body: 0xf5f7fa,
  shell: 0x2f80ed,
  hub: 0x52606d,
  roller: 0x1f2933,
  sensor: 0x26323f,
  lens: 0x9be7ff,
};

// Rollers on each wheel; enough to see a slow wheel turn.
const ROLLERS = 8;

export class Robot {
  // `shape` is the `arena` event's `robot`.
  constructor(shape) {
    this.object = new THREE.Group();
    this._materials = Object.fromEntries(
      Object.entries(COLOURS).map(([name, color]) => [
        name,
        new THREE.MeshLambertMaterial({ color }),
      ]),
    );
    this._buildBody(shape);
    // In the order of `Wheels` in simulation.py: lf, rf, lb, rb.
    this.wheels = [
      [-1, -1],
      [1, -1],
      [-1, 1],
      [1, 1],
    ].map(([side, end]) => this._buildWheel(shape, side, end));
  }

  // Places the robot's centre at scene `x`, `z`, facing `headingRad`
  // (positive turns left, as the arena's heading).
  setPose(x, z, headingRad) {
    this.object.position.set(x, 0, z);
    this.object.rotation.y = headingRad;
  }

  // Turns each wheel on by `turnsForward[i]` whole turns, positive
  // rolling the robot forward.
  spin(turnsForward) {
    turnsForward.forEach((turns, i) => {
      // Rolling forward, towards -z, is a negative turn about x.
      this.wheels[i].rotation.x -= turns * 2 * Math.PI;
    });
  }

  dispose() {
    this.object.traverse((object) => {
      if (object.isMesh) object.geometry.dispose();
    });
    for (const material of Object.values(this._materials)) material.dispose();
  }

  _mesh(geometry, material, x, y, z) {
    const mesh = new THREE.Mesh(geometry, this._materials[material]);
    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return mesh;
  }

  _buildBody(shape) {
    const radius = shape.wheel_diameter_cm / 2;
    // Between the wheels' inner faces, less a gap.
    const innerWidth = shape.track_cm - shape.wheel_width_cm - 0.6;
    const length = shape.length_cm;
    const top = shape.height_cm;

    // The chassis plate the wheels hang from.
    const plateBottom = radius - 1.5;
    const plateTop = radius + 1.5;
    this.object.add(this._mesh(
      new THREE.BoxGeometry(innerWidth, plateTop - plateBottom, length - 1),
      'body', 0, (plateBottom + plateTop) / 2, 0,
    ));
    // The shell on top, and its cap.
    const capHeight = 1;
    const shellTop = top - capHeight;
    this.object.add(this._mesh(
      new THREE.BoxGeometry(innerWidth - 1.5, shellTop - plateTop, length * 0.68),
      'shell', 0, (plateTop + shellTop) / 2, length * 0.04,
    ));
    this.object.add(this._mesh(
      new THREE.BoxGeometry(innerWidth - 3.5, capHeight, length * 0.55),
      'body', 0, shellTop + capHeight / 2, length * 0.04,
    ));

    // An arrow on the cap, pointing forward, to show the heading from
    // above.
    const arrow = new THREE.Shape();
    arrow.moveTo(0, 4);
    arrow.lineTo(3, -1.5);
    arrow.lineTo(-3, -1.5);
    arrow.closePath();
    const arrowMesh = this._mesh(new THREE.ShapeGeometry(arrow), 'shell', 0, top + 0.02, 0);
    // The shape is drawn in x, y, facing +z; laid flat facing up, its +y
    // points forward.
    arrowMesh.rotation.x = -Math.PI / 2;
    arrowMesh.castShadow = false;
    this.object.add(arrowMesh);

    // The distance sensor on the front, with its two lenses.
    const sensorY = plateTop + 1.8;
    const front = -length / 2;
    this.object.add(this._mesh(
      new THREE.BoxGeometry(7, 3, 1.6), 'sensor', 0, sensorY, front + 0.8,
    ));
    for (const x of [-1.8, 1.8]) {
      const lens = this._mesh(
        new THREE.CylinderGeometry(0.9, 0.9, 0.4, 12), 'lens', x, sensorY, front - 0.15,
      );
      lens.rotation.x = Math.PI / 2;
      this.object.add(lens);
    }
  }

  // `side` is -1 for left and 1 for right; `end` is -1 for front and 1
  // for back. Returns the group that turns as the wheel rolls.
  _buildWheel(shape, side, end) {
    const radius = shape.wheel_diameter_cm / 2;
    const width = shape.wheel_width_cm;
    const wheel = new THREE.Group();
    wheel.position.set(
      (side * shape.track_cm) / 2,
      radius,
      (end * shape.wheelbase_cm) / 2,
    );

    const hub = this._mesh(
      new THREE.CylinderGeometry(radius * 0.75, radius * 0.75, width * 0.9, 16),
      'hub', 0, 0, 0,
    );
    hub.rotation.z = Math.PI / 2;
    wheel.add(hub);

    // Rollers at 45°, the wheels on one diagonal mirroring the other's,
    // as mecanum wheels are. Which diagonal has which isn't checked
    // against the robot.
    const thickness = radius * 0.3;
    const tilt = (side * end > 0 ? 1 : -1) * (Math.PI / 4);
    const rollerGeometry = new THREE.BoxGeometry(width * 1.15, thickness, radius * 0.45);
    for (let i = 0; i < ROLLERS; i++) {
      const pivot = new THREE.Group();
      pivot.rotation.x = (i / ROLLERS) * 2 * Math.PI;
      const roller = this._mesh(rollerGeometry, 'roller', 0, radius - thickness / 2, 0);
      roller.rotation.y = tilt;
      pivot.add(roller);
      wheel.add(pivot);
    }
    this.object.add(wheel);
    return wheel;
  }
}
