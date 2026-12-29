import * as THREE from 'three';
import { Robot, COLOURS, partMaterial } from '../../src/ugot_simulator/view/robot.js';
import { dims, makeArm } from './universal.js';
import { makeServo } from './servo.js';

// Reuse the view's centimetre chassis in this millimetre preview. Keep both
// drive options outside the simulator until the seating depths are measured.
export function makeController(layout) {
  const unit = Object.create(Robot.prototype);
  const colours = {
    ...COLOURS,
    glass: 0x303846,
    lens: 0x101327,
    lid: COLOURS.body,
    screen: 0x464851,
  };
  unit._materials = Object.fromEntries(
    Object.entries(colours).map(([k, v]) => [k, partMaterial(k, v)]),
  );
  unit._buildArm = () => {};
  if (layout !== 'standard') unit._buildDrive = () => {};
  if (layout === 'arm') {
    unit._buildWheel = () => new THREE.Group();
    unit._buildFront = () => {};
  }
  if (layout === 'fit') {
    // Leave the centre of the wheel cover open for the blue motor face.
    unit._buildWheel = function (...args) {
      const wheel = Robot.prototype._buildWheel.apply(this, args);
      const cover = this.wheelFaces.at(-1).group;
      const face = cover.children[0],
        opening = cover.children[1].geometry.parameters.innerRadius;
      face.geometry = new THREE.RingGeometry(opening, face.geometry.parameters.radius, 72);
      return wheel;
    };
  }
  unit._build({
    model: 'engineer',
    height_cm: 12,
    track_cm: 18,
    wheelbase_cm: 21,
    wheel_diameter_cm: 8,
    wheel_width_cm: 3,
    camera: { height_cm: 7.5 },
    distance_sensor: { height_cm: 3, ahead_cm: 11 },
  });
  // The unlit halos add alpha over the preview's transparent background.
  for (const halo of Object.values(unit._halos)) halo.visible = false;
  const drives = [];
  const radius = 40,
    reach = 105 - 34.5,
    drop = 65 - radius,
    distance = Math.hypot(reach, drop);
  const pivot = dims.A - dims.B / 2,
    face = 90 + 15 - 1.4,
    foot = face - 48.5,
    inside = foot + 5.6 - dims.G / 2;
  if (layout === 'fit')
    for (const wheel of unit.wheels) {
      const end = Math.sign(wheel.position.z),
        side = Math.sign(wheel.position.x);
      const group = new THREE.Group();
      unit.object.add(group);
      group.scale.setScalar(0.1);
      group.position.set(0, 6.5, end * 3.45);
      const axis = new THREE.Vector3(0, drop, -end * reach).normalize();
      const outward = new THREE.Vector3(side, 0, 0);
      group.quaternion.setFromRotationMatrix(
        new THREE.Matrix4().makeBasis(axis, outward, axis.clone().cross(outward)),
      );
      const arm = makeArm(),
        servo = makeServo(),
        motor = makeServo('#418cc5');
      arm.position.set(-pivot, inside, 0);
      servo.position.set(0, inside + dims.F - 3.2 - 48.5, 0);
      motor.position.set(-distance, foot, 0);
      motor.rotation.y = Math.PI / 2;
      group.add(arm, servo, motor);
      const crown = motor.getObjectByName('Movable top');
      drives.push({ arm, servo, motor, crown, side });
    }
  const rotate = unit.setWheelAngles.bind(unit);
  unit.setWheelAngles = (angles) => {
    rotate(angles);
    drives.forEach(({ crown, side }, i) => (crown.rotation.y = side * unit.wheels[i].rotation.x));
  };
  unit.drives = drives;
  const root = new THREE.Group();
  unit.object.rotation.y = Math.PI / 2;
  unit.object.scale.setScalar(10);
  unit.object.position.y = -116.4;
  root.add(unit.object);
  root.drive = unit;
  function pad(width, height, depth, radius, x, y, z, material) {
    const p = unit._layer(width, depth, radius, y - height / 2, y + height / 2, material, z);
    p.position.x = x;
    return p;
  }
  // Closed retainer above the four tabs.
  for (const side of [-1, 1]) {
    pad(0.3, 0.21, 7.12, 0.12, side * 3.99, 11.97, 0, 'lid');
    pad(0.45, 0.4, 7.25, 0.17, side * 4.28, 11.82, 0, 'body');
    pad(0.9, 0.37, 0.46, 0.18, side * 3.58, 11.82, 3.82, 'dark');
  }
  pad(4.68, 0.4, 1.27, 0.3, 0, 11.86, 5.28, 'body');
  pad(1.76, 0.21, 0.52, 0.1, 0, 12.105, -5.55, 'dark');
  return root;
}
