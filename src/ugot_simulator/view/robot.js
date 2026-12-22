// The mecanum robot in 3D, built from simple shapes at its measured
// size, not a copy of UBTECH's design (ADR-0005): the parts it's built
// from (the controller, four motors on arms, the wheels, the camera and
// the distance sensor) where they sit on the robot, in flat colours,
// without its logos, styling or detail.
//
// In the robot's own frame, as in the scene (arena.js): forward is -z,
// right is +x and up is +y, with its centre on the floor at the origin.
//
// A look (looks.js) recolours it and adds parts at the places `Robot`
// names; nothing here depends on looks.js, so the view draws this robot
// without it.

import * as THREE from 'three';

// The robot's colours, by the name its materials go by; a `Robot` made
// with `colours` uses those in place of any of these.
export const COLOURS = {
  body: 0x62656b,
  dark: 0x45484e,
  panel: 0x303338,
  roller: 0x36383d,
  accent: 0xc47e5f,
  trim: 0x6ee6e4,
  mark: 0xe4e7eb,
};

// Sizes the `arena` event's `robot` leaves out, in cm: measured where
// docs/robot-behaviour.md › Measurements gives them, otherwise read
// off photos of the robot.
//
// The controller block: its lower part, between the motors, and the
// controller on top, from `BODY_BOTTOM` to `BODY_TOP` above the floor.
const BODY_BOTTOM = 4;
const BODY_TOP = 11.5;
const CONTROLLER = { length: 14, width: 9.5 };
const LOWER_BODY = { length: 9, width: 6, height: 3.5 };
const MOTOR_DIAMETER = 4;
// How far each motor's centre is ahead of or behind the robot's.
const MOTOR_OFFSET = 3.7;
// The camera and the distance sensor, stacked on the front, are each
// `size` square across the front and `depth` deep, where the `robot`'s
// `camera` and `distance_sensor` say.
const FRONT_MODULE = { size: 3.4, depth: 2.4 };
// The distance sensor's beam: its radius, its colour, and how opaque it is.
const BEAM = { radius: 0.3, color: 0xe5484d, opacity: 0.6 };
// How far, in 0-255 steps of red, green and blue together, a screen's
// colour must be from the top's for the arrow to take it.
const ARROW_CONTRAST = 120;
// The light strips, in the middle of each side of the controller block
// near its top (docs/robot-behaviour.md › Lights): each one's length
// on the front and back, and on the left and right; their height; how
// far below the block's top they are, to their middle; and how far they
// stand out, past a look's decals. Unlit, they're this colour. Lit, each
// has a halo, `glow` cm wide round it, as bright as the strip is lit.
const LIGHT_STRIP = {
  frontLength: 2.4, sideLength: 6, height: 0.55, below: 0.9, out: 0.2, unlit: 0x2a2d32,
  glow: 1.6,
};
// The halos' pictures, in pixels per cm.
const GLOW_PX_PER_CM = 24;

// Rollers on each wheel, as on the robot.
const ROLLERS = 12;
// How far each wheel's outer face is set into the wheel, in cm, between
// the rollers' ends: what stands on it no further out stays inside the
// robot's outline (ADR-0038).
const FACE_RECESS = 0.5;
// Sides on round parts: enough to read as round, few enough to stay
// low-poly.
export const SEGMENTS = 16;

export class Robot {
  // `shape` is the `arena` event's `robot`; `colours` maps any of
  // `COLOURS`' names to a colour three.js reads, such as 0x62656b or
  // '#62656b'.
  constructor(shape, colours = {}) {
    this.object = new THREE.Group();
    this._materials = Object.fromEntries(
      Object.entries({ ...COLOURS, ...colours }).map(([name, color]) => [
        name,
        new THREE.MeshLambertMaterial({ color }),
      ]),
    );
    // Where a look's parts go, in cm in the robot's frame. `top`: the
    // controller's dark top, at height `y`, `width` across and `length`
    // long, centred at `z`; the heading arrow on it ends at `arrowBack`.
    // `controller`: the block under it, from `bottom` to `top`, `width`
    // across and `length` long, its upright edges rounded to `radius`.
    // `arms`: one for each motor's arm, in the order of `wheels`, each
    // `{ group, strip, backward }`. In `group`, the dark strip along the
    // arm's top, facing +y, runs along z from `strip.from` to `strip.to`,
    // `strip.width` across centred on x = 0, and nothing on it is higher
    // than `strip.y`; `backward`, -1 or 1, is the way along z towards
    // the robot's back. `lights`: the light strips, from height `bottom`
    // to `top`, each centred on its side of the controller, `frontLength`
    // long on the front and back and `sideLength` on the left and right.
    this.places = { arms: [] };
    // The light strips' materials, and their halos', by side.
    this._lights = {};
    this._halos = {};
    this._buildBody(shape);
    this._buildLights();
    this._buildFront(shape);
    // In the order of `Wheels` in simulation.py.
    const corners = [
      [-1, -1],
      [1, -1],
      [-1, 1],
      [1, 1],
    ];
    for (const [side, end] of corners) this._buildDrive(shape, side, end);
    // Each wheel's outer face: `group`, which a look may hide and draw
    // another face in place of, in the wheel's group so it turns with
    // it; `side`, -1 for left and 1 for right; `x`, where the face is in
    // the wheel's group; and `depth`, in cm, how far out from it a part
    // may stand.
    this.wheelFaces = [];
    // A look's label above the robot, or `null` for none.
    this.nameTag = null;
    // A look's parts that turn as the robot drives, each
    // `{ object, ratio }`: `setWheelAngles` turns `object` about its own
    // z axis to the wheels' mean angle times `ratio`.
    this.spinners = [];
    this.wheels = corners.map(([side, end]) => this._buildWheel(shape, side, end));
  }

  // Places the robot's centre at scene `x`, `z`, facing `headingRad`
  // (positive turns left, as the arena's heading).
  setPose(x, z, headingRad) {
    this.object.position.set(x, 0, z);
    this.object.rotation.y = headingRad;
  }

  // Turns each wheel to `wheelDeg[i]`, in degrees from where it was
  // built, positive rolling the robot forward, as `Snapshot.wheel_deg`
  // in simulation.py, and each of `spinners` with them.
  setWheelAngles(wheelDeg) {
    wheelDeg.forEach((deg, i) => {
      // Rolling forward, towards -z, is a negative turn about x.
      this.wheels[i].rotation.x = -THREE.MathUtils.degToRad(deg);
    });
    if (this.spinners.length === 0) return;
    const meanDeg = wheelDeg.reduce((sum, deg) => sum + deg, 0) / wheelDeg.length;
    for (const { object, ratio } of this.spinners) {
      object.rotation.z = THREE.MathUtils.degToRad(meanDeg) * ratio;
    }
  }

  // Draws the distance sensor's beam `distanceCm` long, or none for
  // `null`.
  setDistance(distanceCm) {
    this._beam.visible = distanceCm !== null;
    if (distanceCm !== null) this._beam.scale.z = Math.max(distanceCm, 0.01);
  }

  // Lights each strip in `colours`, by side ('front', 'back', 'left' or
  // 'right'), as a colour three.js reads, such as '#62656b'; `null`
  // leaves them unlit.
  setLights(colours) {
    const unlit = new THREE.Color(LIGHT_STRIP.unlit);
    for (const [side, material] of Object.entries(this._lights)) {
      material.color.set(colours ? colours[side] : LIGHT_STRIP.unlit);
      // Added to what's behind it: the light alone, black when unlit.
      this._halos[side].color.copy(material.color).sub(unlit);
    }
  }

  // Draws the heading arrow in `colour`, the screen's background as a
  // colour three.js reads, such as '#0000ff'; or, for `null` or a colour
  // too near the top's to show on it, in its own.
  setScreenColour(colour) {
    const own = this._materials.mark.color;
    if (colour === null) {
      this._arrow.color.copy(own);
      return;
    }
    const wanted = new THREE.Color(colour);
    const [hex, topHex] = [wanted, this._materials.panel.color]
      .map((c) => c.getHex(THREE.SRGBColorSpace));
    const apart = Math.hypot(
      ...[16, 8, 0].map((shift) => ((hex >> shift) & 255) - ((topHex >> shift) & 255)),
    );
    this._arrow.color.copy(apart < ARROW_CONTRAST ? own : wanted);
  }

  // Frees the GPU memory of everything in `object`, a look's parts
  // included.
  dispose() {
    const owned = new Set();
    this.object.traverse((object) => {
      // Sprites share one geometry, which stays.
      if (object.isMesh) owned.add(object.geometry);
      if (!object.isMesh && !object.isSprite) return;
      for (const material of [object.material].flat()) {
        owned.add(material);
        if (material.map) owned.add(material.map);
      }
    });
    for (const material of Object.values(this._materials)) owned.add(material);
    for (const resource of owned) resource.dispose();
  }

  _mesh(geometry, material, x, y, z) {
    const mesh = new THREE.Mesh(geometry, this._materials[material]);
    mesh.position.set(x, y, z);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    return mesh;
  }

  // A flat ring of radii `inner` to `outer` at `x`, facing out to
  // `side` (-1 for left, 1 for right).
  _ring(inner, outer, material, side, x) {
    const ring = this._mesh(new THREE.RingGeometry(inner, outer, SEGMENTS), material, x, 0, 0);
    // The ring faces +z; turned to face out.
    ring.rotation.y = (side * Math.PI) / 2;
    ring.castShadow = false;
    return ring;
  }

  _buildBody(shape) {
    const lowerTop = BODY_BOTTOM + LOWER_BODY.height;
    this.object.add(this._mesh(
      roundedBlock(LOWER_BODY.width, LOWER_BODY.height, LOWER_BODY.length, 1.5),
      'body', 0, (BODY_BOTTOM + lowerTop) / 2, 0,
    ));
    const controllerRadius = 3.5;
    this.object.add(this._mesh(
      roundedBlock(CONTROLLER.width, BODY_TOP - lowerTop, CONTROLLER.length, controllerRadius),
      'body', 0, (lowerTop + BODY_TOP) / 2, 0,
    ));
    // The controller's dark top, set back a little, up to the robot's
    // height.
    const top = shape.height_cm;
    const panelZ = 0.8;
    const panel = { width: CONTROLLER.width - 2.5, length: CONTROLLER.length - 4 };
    this.object.add(this._mesh(
      roundedBlock(panel.width, top - BODY_TOP, panel.length, 2.5),
      'panel', 0, (BODY_TOP + top) / 2, panelZ,
    ));

    // An arrow on the top, pointing forward, to show the heading from
    // above. The robot has none. Its back edge is `arrowBack` behind
    // the panel's centre.
    const arrowBack = 1.5;
    const arrow = new THREE.Shape();
    arrow.moveTo(0, 3);
    arrow.lineTo(2.2, -arrowBack);
    arrow.lineTo(-2.2, -arrowBack);
    arrow.closePath();
    const arrowMesh = this._mesh(new THREE.ShapeGeometry(arrow), 'mark', 0, top + 0.02, panelZ);
    // Its own, for `setScreenColour`.
    arrowMesh.material = this._materials.mark.clone();
    this._arrow = arrowMesh.material;
    // The shape is drawn in x, y, facing +z; laid flat facing up, its +y
    // points forward.
    arrowMesh.rotation.x = -Math.PI / 2;
    arrowMesh.castShadow = false;
    this.object.add(arrowMesh);

    this.places.top = {
      y: top,
      z: panelZ,
      width: panel.width,
      length: panel.length,
      arrowBack: panelZ + arrowBack,
    };
    this.places.controller = {
      bottom: lowerTop,
      top: BODY_TOP,
      width: CONTROLLER.width,
      length: CONTROLLER.length,
      radius: controllerRadius,
    };
  }

  // A strip on each side of the controller block, glowing in its own
  // colour whatever the lighting.
  _buildLights() {
    const { frontLength, sideLength, height, below, out, glow } = LIGHT_STRIP;
    const y = BODY_TOP - below;
    this.places.lights = {
      bottom: y - height / 2,
      top: y + height / 2,
      frontLength,
      sideLength,
    };
    const strips = {
      front: [frontLength, 0, -CONTROLLER.length / 2],
      back: [frontLength, 0, CONTROLLER.length / 2],
      left: [sideLength, -CONTROLLER.width / 2, 0],
      right: [sideLength, CONTROLLER.width / 2, 0],
    };
    for (const [side, [length, x, z]] of Object.entries(strips)) {
      const material = new THREE.MeshBasicMaterial({ color: LIGHT_STRIP.unlit });
      // Half inside the block, half standing out.
      const across = side === 'front' || side === 'back';
      const geometry = across
        ? new THREE.BoxGeometry(length, height, 2 * out)
        : new THREE.BoxGeometry(2 * out, height, length);
      const strip = new THREE.Mesh(geometry, material);
      strip.position.set(x, y, z);
      this.object.add(strip);
      this._lights[side] = material;

      // The halo, flat against the strip's face, facing out.
      const halo = new THREE.MeshBasicMaterial({
        map: glowTexture(length, height, glow),
        color: 0x000000,
        transparent: true,
        depthWrite: false,
        blending: THREE.AdditiveBlending,
      });
      const plane = new THREE.Mesh(
        new THREE.PlaneGeometry(length + 2 * glow, height + 2 * glow),
        halo,
      );
      const outward = { front: Math.PI, back: 0, left: -Math.PI / 2, right: Math.PI / 2 }[side];
      plane.rotation.y = outward;
      const face = out + 0.01;
      plane.position.set(x + Math.sin(outward) * face, y, z + Math.cos(outward) * face);
      this.object.add(plane);
      this._halos[side] = halo;
    }
  }

  // The camera and the distance sensor on the front, and the sensor's
  // beam.
  _buildFront(shape) {
    const { size, depth } = FRONT_MODULE;
    const front = shape.distance_sensor.ahead_cm;
    const z = -front + depth / 2;
    // Rounded at the edges seen from the front.
    const block = (width, height, length, radius) =>
      roundedBlock(width, length, height, radius).rotateX(Math.PI / 2);
    // A module's mount, back to the controller block from a module level
    // with it or higher, otherwise to the lower body.
    const mount = (y) => {
      const back = y >= BODY_BOTTOM + LOWER_BODY.height
        ? -CONTROLLER.length / 2 + 0.5
        : -LOWER_BODY.length / 2 + 0.5;
      this.object.add(this._mesh(
        new THREE.BoxGeometry(2, 2, back - (z + depth / 2)),
        'dark', 0, y, (z + depth / 2 + back) / 2,
      ));
    };

    // The camera: a dark face in an accent-coloured frame. The body's
    // front is set back inside the frame: level with the frame's, the two
    // faces would flicker, the GPU unable to tell which is nearer.
    const cameraY = shape.camera.height_cm;
    const frameDepth = 0.6;
    const setBack = frameDepth / 2;
    this.object.add(this._mesh(
      block(size - 0.3, size - 0.3, depth - setBack, 0.6), 'body', 0, cameraY, z + setBack / 2,
    ));
    mount(cameraY);
    this.object.add(this._mesh(
      block(size, size, frameDepth, 0.7), 'accent', 0, cameraY, -front + frameDepth / 2,
    ));
    this.object.add(this._mesh(
      block(size - 1, size - 1, 0.1, 0.4), 'panel', 0, cameraY, -front - 0.05,
    ));

    // The distance sensor: accent-coloured, with a dark slit across its face.
    const sensorY = shape.distance_sensor.height_cm;
    this.object.add(this._mesh(block(size, size, depth, 0.7), 'accent', 0, sensorY, z));
    this.object.add(this._mesh(
      new THREE.BoxGeometry(size * 0.65, 0.45, 0.1), 'panel', 0, sensorY, -front - 0.05,
    ));
    mount(sensorY);

    // The beam: 1 cm long, ahead of the sensor's face, until
    // `setDistance` stretches it.
    const beamGeometry = new THREE.CylinderGeometry(BEAM.radius, BEAM.radius, 1, 8)
      .rotateX(Math.PI / 2)
      .translate(0, 0, -0.5);
    this._beam = new THREE.Mesh(beamGeometry, new THREE.MeshBasicMaterial({
      color: BEAM.color, transparent: true, opacity: BEAM.opacity,
    }));
    this._beam.position.set(0, sensorY, -front - 0.1);
    this._beam.visible = false;
    this.object.add(this._beam);
  }

  // The motor beside the body that drives a wheel, and the arm from it
  // down to the wheel; `side` and `end` as `_buildWheel`'s.
  _buildDrive(shape, side, end) {
    const radius = MOTOR_DIAMETER / 2;
    const motorY = BODY_BOTTOM + radius;
    const motorZ = end * MOTOR_OFFSET;
    // The arm runs just inside the wheel; the motor fills the space
    // between it and the lower body.
    const armWidth = 2.6;
    const armOuter = (shape.track_cm - shape.wheel_width_cm) / 2 - 0.3;
    const armX = side * (armOuter - armWidth / 2);
    const motorInner = LOWER_BODY.width / 2;
    const motorOuter = armOuter - armWidth;

    const motor = this._mesh(
      new THREE.CylinderGeometry(radius, radius, motorOuter - motorInner, SEGMENTS),
      'body', (side * (motorInner + motorOuter)) / 2, motorY, motorZ,
    );
    motor.rotation.z = Math.PI / 2;
    this.object.add(motor);

    // The arm's round end over the motor, with a ring on its outer face.
    const boss = this._mesh(
      new THREE.CylinderGeometry(radius, radius, armWidth, SEGMENTS),
      'body', armX, motorY, motorZ,
    );
    boss.rotation.z = Math.PI / 2;
    this.object.add(boss);
    const ring = this._ring(radius * 0.5, radius * 0.7, 'accent', side, 0);
    ring.position.set(armX + side * (armWidth / 2 + 0.02), motorY, motorZ);
    this.object.add(ring);

    // The arm, from the motor's centre down to the wheel's axle and a
    // little past it. `toward` turns the arm's +z towards the robot's
    // end, keeping its +y up; `slope` tilts it down to the axle.
    const axleY = shape.wheel_diameter_cm / 2;
    const axleZ = (end * shape.wheelbase_cm) / 2;
    const run = Math.abs(axleZ - motorZ);
    const drop = motorY - axleY;
    const length = Math.hypot(run, drop) + 1.7;
    const toward = new THREE.Group();
    toward.position.set(armX, motorY, motorZ);
    toward.rotation.y = end < 0 ? Math.PI : 0;
    const slope = new THREE.Group();
    slope.rotation.x = Math.atan2(drop, run);
    toward.add(slope);
    const thickness = 2;
    slope.add(this._mesh(
      new THREE.BoxGeometry(armWidth, thickness, length), 'body', 0, 0, length / 2,
    ));
    // A dark strip along its top, with an accent-coloured line down the
    // middle.
    const stripFrom = 0.5;
    const stripLength = length * 0.55;
    const stripWidth = armWidth - 0.6;
    slope.add(this._mesh(
      new THREE.BoxGeometry(stripWidth, 0.2, stripLength),
      'dark', 0, thickness / 2 + 0.1, stripFrom + stripLength / 2,
    ));
    const lineHeight = 0.22;
    slope.add(this._mesh(
      new THREE.BoxGeometry(0.3, lineHeight, stripLength * 0.8),
      'accent', 0, thickness / 2 + 0.01 + lineHeight / 2, stripFrom + stripLength / 2,
    ));
    this.object.add(toward);
    this.places.arms.push({
      group: slope,
      strip: {
        from: stripFrom,
        to: stripFrom + stripLength,
        width: stripWidth,
        y: thickness / 2 + 0.01 + lineHeight,
      },
      backward: end,
    });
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
    // Round parts here are built around y, then turned to the axle, x.
    const axial = (mesh) => {
      mesh.rotation.z = Math.PI / 2;
      wheel.add(mesh);
    };

    const faceWidth = width - 2 * FACE_RECESS;
    // A plate at each face, set in between the rollers' ends, and the
    // hub between them, its ends inside the plates: level with the
    // plates' faces, they would flicker, the GPU unable to tell which is
    // nearer.
    const plateWidth = 0.4;
    axial(this._mesh(
      new THREE.CylinderGeometry(radius * 0.6, radius * 0.6, faceWidth - plateWidth, SEGMENTS),
      'dark', 0, 0, 0,
    ));
    for (const plateSide of [-1, 1]) {
      axial(this._mesh(
        new THREE.CylinderGeometry(radius * 0.92, radius * 0.92, plateWidth, ROLLERS),
        'body', plateSide * (faceWidth / 2 - plateWidth / 2), 0, 0,
      ));
    }
    // On the outer face: a dark centre, rings, and a bar across it that
    // shows the wheel turning.
    const faceX = side * (faceWidth / 2);
    const faceGroup = new THREE.Group();
    const centre = this._mesh(
      new THREE.CylinderGeometry(radius * 0.44, radius * 0.44, 0.1, SEGMENTS),
      'panel', faceX, 0, 0,
    );
    centre.rotation.z = Math.PI / 2;
    faceGroup.add(centre);
    faceGroup.add(this._ring(radius * 0.66, radius * 0.72, 'trim', side, faceX + side * 0.06));
    faceGroup.add(this._ring(radius * 0.28, radius * 0.34, 'trim', side, faceX + side * 0.06));
    const bar = this._mesh(
      new THREE.BoxGeometry(0.3, radius * 1.3, 0.45), 'body', faceX + side * 0.15, 0, 0,
    );
    bar.rotation.x = Math.PI / 4;
    faceGroup.add(bar);
    wheel.add(faceGroup);
    this.wheelFaces.push({ group: faceGroup, side, x: faceX, depth: FACE_RECESS });

    // Rollers at 45°, the wheels on one diagonal mirroring the other's,
    // as mecanum wheels are. Seen from above, the top rollers of the
    // front left and back right wheels run from front left to back
    // right, as on the robot, and as `mecanum.motion`'s wheel speeds
    // need.
    const rollerRadius = 0.8;
    const rollerTilt = Math.PI / 4;
    const tilt = -side * end * rollerTilt;
    // As long as fits in the wheel's width at that tilt, ends included.
    const rollerLength = (width - 2 * rollerRadius * Math.sin(rollerTilt)) / Math.cos(rollerTilt);
    // Barrel-shaped, as a mecanum wheel's rollers are: tilted, a straight
    // roller's ends would stand out past the wheel's round. At `along` cm
    // from its middle, a roller's axis is `Math.hypot(rollerAxis, along *
    // sin(tilt))` from the wheel's, so its radius there is what's left of
    // the wheel's. It's widest in its middle, at `rollerRadius`, which
    // `rollerLength` is sized for.
    const rollerAxis = radius - rollerRadius;
    const profile = [new THREE.Vector2(0, -rollerLength / 2)];
    const steps = 4;
    for (let i = 0; i <= steps; i++) {
      const along = (i / steps - 0.5) * rollerLength;
      const reach = Math.hypot(rollerAxis, along * Math.sin(rollerTilt));
      profile.push(new THREE.Vector2(radius - reach, along));
    }
    profile.push(new THREE.Vector2(0, rollerLength / 2));
    const rollerGeometry = new THREE.LatheGeometry(profile, 8).rotateZ(Math.PI / 2);
    for (let i = 0; i < ROLLERS; i++) {
      const pivot = new THREE.Group();
      pivot.rotation.x = (i / ROLLERS) * 2 * Math.PI;
      const roller = this._mesh(rollerGeometry, 'roller', 0, rollerAxis, 0);
      roller.rotation.y = tilt;
      pivot.add(roller);
      wheel.add(pivot);
    }
    this.object.add(wheel);
    return wheel;
  }
}

// Returns a halo's picture for a strip `length` by `height` cm: white,
// strongest over the strip and fading out to `glow` cm round it, on
// black, which adds nothing.
function glowTexture(length, height, glow) {
  const canvas = document.createElement('canvas');
  canvas.width = Math.round((length + 2 * glow) * GLOW_PX_PER_CM);
  canvas.height = Math.round((height + 2 * glow) * GLOW_PX_PER_CM);
  const context = canvas.getContext('2d');
  context.fillStyle = '#000';
  context.fillRect(0, 0, canvas.width, canvas.height);
  const inset = glow * GLOW_PX_PER_CM;
  context.fillStyle = '#fff';
  context.shadowColor = '#fff';
  context.shadowBlur = inset * 0.8;
  // Each fill adds to the glow near the strip.
  for (let i = 0; i < 4; i++) {
    context.beginPath();
    context.roundRect(
      inset, inset, canvas.width - 2 * inset, canvas.height - 2 * inset,
      (height * GLOW_PX_PER_CM) / 2,
    );
    context.fill();
  }
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  return texture;
}

// A box `width` by `height` by `depth` (along x, y and z), centred on
// the origin, with its upright edges rounded to `radius`.
function roundedBlock(width, height, depth, radius) {
  const w = width / 2 - radius;
  const d = depth / 2 - radius;
  const outline = new THREE.Shape();
  outline.moveTo(-w, -depth / 2);
  outline.lineTo(w, -depth / 2);
  outline.absarc(w, -d, radius, -Math.PI / 2, 0);
  outline.lineTo(width / 2, d);
  outline.absarc(w, d, radius, 0, Math.PI / 2);
  outline.lineTo(-w, depth / 2);
  outline.absarc(-w, d, radius, Math.PI / 2, Math.PI);
  outline.lineTo(-width / 2, -d);
  outline.absarc(-w, -d, radius, Math.PI, 1.5 * Math.PI);
  const geometry = new THREE.ExtrudeGeometry(outline, {
    depth: height,
    bevelEnabled: false,
    curveSegments: 3,
  });
  // Extruded from the outline in x, y along +z: stood up and centred.
  geometry.rotateX(-Math.PI / 2);
  geometry.translate(0, -height / 2, 0);
  return geometry;
}
