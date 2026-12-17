# 0024: Robot looks are only for show, and kept in each browser

Status: Accepted

## Context

Students like to make the robot their own. The view draws it from
simple shapes at its measured size
([0005](0005-low-poly-3d-view-with-three-js.md)). Nothing a program
reads comes from that drawing: the camera's pictures are drawn without
the robot ([0022](0022-the-view-draws-the-robots-camera-picture.md)),
and the robot bumps into things by its outline seen from above.

Several pages can watch one simulator, from this computer or others
([0023](0023-other-computers-can-watch-the-view-alone.md)). A look is
only for fun, so a fault in one must never stop the view showing the
simulation.

## Decision

- The view has a garage: the robot alone on a turntable, where a
  student chooses its look: a colour scheme, or a body and an accent
  colour of their own; a rim; a decal; a topper; and a name. The name
  is written on the robot's top, or on the spoiler's wing, and floats
  above the robot as a tag, the same size on screen in every view,
  which the panel's Name tag box, under Show, hides.
- A look is kept in the browser, for that browser alone. The simulator
  never sees it.
- A look is only for show. Every part stays inside the robot's outline
  seen from above. The heading arrow, the distance sensor's beam, the
  rollers' angle and something on each wheel that shows it turning
  stay. No part looks like a light, a screen or a sensor. The default
  look is the robot 0005 describes, unchanged: 0005 stands.
- Looks and the garage are files of their own, loaded apart from the
  rest of the view. Where they fail to load, or a look fails to build
  or draw, the view draws the robot without a look, and warns in the
  browser's console.
- The garage draws on the view's own canvas, with the view's kinds of
  lights, so its robot uses the shader programs the view has compiled.

## Alternatives rejected

- The look kept by the simulator, so every page shows it: a request
  and a saved setting for something only for show, which a page on
  another computer couldn't change (invariant:
  edits-from-this-computer), so a watcher couldn't choose their own.
- The look in the arena file: the arena is the place, not the robot,
  and a student uses several arenas.
- Imported 3D models: three.js's loader and the models shipped in the
  package ([0006](0006-three-js-in-the-package-no-js-build.md)), their
  licences, and bodies larger than the outline, which would seem to go
  through walls.
- A canvas of the garage's own: a second WebGL context compiles every
  shader again, which is slow on Windows.

## Consequences

- Each browser shows its own look: a teacher's screen watching a
  student's simulator shows the teacher's look, or none. A private
  window may forget it when closed.
- A look that fails shows only as the robot without one, and a warning
  in the console: the tests build every choice, and fail on a warning.
- The name tag can cover other things in the view, as the cards' ID
  labels do, until the Name tag box is unticked.
- The robot is built again on each change in the garage, and when it
  closes.

## Revisit if

- Teachers want one look for a whole class, or students want theirs to
  show on the computers watching.
- Several robots run at once, which looks could tell apart, and the
  simulator would then need to know.
- Students want a body of another shape than the robot's.
