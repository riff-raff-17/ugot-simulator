# 0015: Camera pictures are drawn in Python

Status: Superseded by 0022

## Context

`read_camera_data` returns the robot's camera picture, a JPEG (see
[Robot behaviour](../robot-behaviour.md#camera)), and the vision
calls still to come need what the camera sees of the arena. The view
draws the arena in 3D, but only in a browser: none may be open, as
when a notebook runs or in CI, browsers pause drawing in a tab that
isn't showing, and the page only receives
([0008](0008-view-state-by-server-sent-events.md)). Students already
have Pillow, which `ugot` installs.

## Decision

- The simulator draws each picture in Python, with Pillow, when it's
  asked for: the mat and its lines, the walls and the boxes, as flat
  shaded polygons drawn far to near, from the camera's place on the
  robot, at the robot's picture size, calibration and JPEG format.
- The camera is ideal, as motion is
  ([0003](0003-ideal-motion-no-physics-engine.md)): no noise, blur,
  lens distortion or exposure.
- The view shows the same picture, from the view server's
  `/camera.jpg`.

## Alternatives rejected

- Drawing it in the page with three.js and sending it back: needs the
  page to send, superseding 0008; no pictures without an open,
  showing page; and a round trip for each read.
- An OpenGL library in Python (moderngl, pyrender): GPU drivers and a
  context without a window on students' computers, for a large
  install.
- Casting a ray for each pixel in Python: seconds for each picture.
- Copying the robot's noise and exposure: not measured.

## Consequences

- Pictures look flatter than the view: no shadows, and the mat's
  numbers aren't drawn.
- Each new kind of arena object is drawn twice, in `view/arena.js` and
  `camera.py`, and the colours are kept in both.
- Pictures don't depend on a browser, and tests check them.
- Drawing far to near holds only for boxes upright on the floor, with
  sides along the walls, that don't overlap.

## Revisit if

- Arenas get rotated or overlapping objects, which far-to-near drawing
  can't sort.
- Textures, such as tags and signs, make drawing slow.
- Students' programs need pictures as noisy as the robot's.
