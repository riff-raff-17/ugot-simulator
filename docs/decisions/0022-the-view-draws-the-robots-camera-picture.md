# 0022: The view draws the robot's camera picture with three.js

Status: Accepted

Supersedes [0015](0015-camera-pictures-drawn-in-python.md), and
restates the parts of it that stand.

## Context

The view's panel showed the simulator's picture (0015), fetched about
30 times a second, each a jump, while the 3D view redraws at the
screen's rate, smoothly between states, 0.1 s behind the newest one
([0020](0020-arenas-designed-in-the-view-saved-by-the-simulator.md)).

Vision's results don't come from that picture: colour recognition,
line following and AprilTag recognition each measure from a picture
of their own
([0016](0016-colour-recognition-measures-props-from-a-picture.md),
[0017](0017-line-following-measures-tracks-from-a-picture.md),
[0018](0018-apriltag-recognition-reports-tags-that-show-whole.md)).
The JPEG reaches only programs' own code, through `read_camera_data`.

A picture takes the simulator about 4 ms to draw: 60 a second, for
each open page, is 12 to 23% of a CPU core, in the process that
answers programs and keeps to wall-clock time (invariant: real-time).
A prototype drawing it in the page took the GPU 2 to 5 ms a frame,
with no frames dropped, on macOS (Chrome, Safari, VS Code's
Integrated Browser) and a weaker Windows machine (Edge).

## Decision

- The view draws the panel's picture with three.js, each time it draws
  the 3D view, from the robot's camera's place, tilt, picture size and
  focal length, which the view server sends with the arena, with the
  robot where the 3D view draws it. The robot, its trail and the cards' labels aren't
  in it.
- It's drawn first, into a corner of the 3D view's canvas, in its one
  WebGL context, and copied into the panel's canvas; then the 3D view
  is drawn over it.
- It isn't drawn while out of sight, or while the arena is being
  edited.
- What stands of 0015:
  - The pictures programs get are drawn in Python, with Pillow, when
    they're asked for: the mat and its lines, the walls and the boxes,
    as flat shaded polygons drawn far to near, from the camera's place
    on the robot, at the robot's picture size, calibration and JPEG
    format.
  - The camera is ideal, as motion is
    ([0003](0003-ideal-motion-no-physics-engine.md)): no noise, blur,
    lens distortion or exposure.

## Alternatives rejected

- The simulator's picture, fetched at the screen's rate: smaller jumps,
  still a step ahead of the 3D view, for 12 to 23% of a core for each
  open page.
- The simulator's pictures streamed (MJPEG) at an even 60 a second,
  each for the moment the 3D view draws: in step with it, for the same
  cost, and untried in Safari, VS Code and notebook frames.
- A second WebGL context for the panel: every shader compiled twice,
  which is slow on Windows, where the browser translates them for
  Direct3D.
- What stands of 0015's:
  - Drawing programs' pictures in the page and sending them back: no
    pictures without an open, showing page, and a round trip for each
    read.
  - An OpenGL library in Python (moderngl, pyrender): GPU drivers and a
    context without a window on students' computers, for a large
    install.
  - Casting a ray for each pixel in Python: seconds for each picture.
  - Copying the robot's noise and exposure: not measured.

## Consequences

- The panel's picture isn't the one programs get: it has the 3D view's
  light, shadows and mat numbers, and none of the JPEG's blocks. Where
  things show in it is the same, which a test checks; vision's results
  don't change.
- The simulator draws pictures only for programs.
- The browser's GPU draws the scene a second time for each frame drawn.
- There's no picture without WebGL2, as there's no 3D view.
- What stands of 0015's:
  - Programs' pictures look flatter than the view: no shadows, and the
    mat's numbers aren't drawn.
  - Each new kind of arena object is drawn twice, by the view and for
    programs' pictures, and the colours are kept in both.
  - Programs' pictures don't depend on a browser, and tests check them.
  - Drawing far to near holds only for boxes upright on the floor, with
    sides along the walls, that don't overlap.

## Revisit if

- A student's computer drops frames with the picture shown.
- Students need the panel to show exactly the picture their program
  gets, as to tune their own image processing.
- 0015's:
  - Arenas get rotated or overlapping objects, which far-to-near
    drawing can't sort.
  - Textures, such as tags and signs, make drawing slow.
  - Students' programs need pictures as noisy as the robot's.
