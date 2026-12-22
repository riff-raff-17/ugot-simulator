# 0040: A detailed 3D robot, in a view drawn with three.js

Status: Accepted

Supersedes [0005](0005-low-poly-3d-view-with-three-js.md), and restates
the parts of it that stand: a Python simulator, with a browser view
drawn in 3D.

## Context

0005 built the robot from simple shapes in flat colours, as a detailed
model needed modelling tools and a way to ship its files, and UBTECH's
design isn't ours to copy. It showed where the robot was and which way
it faced, but a student with the robot in front of them saw little of
it on the screen: not the wheels' angled rollers, which are what let it
drive sideways, nor the controller's shape.

A collaborator has since drawn and modelled its parts themself. They're
built in code, from three.js's own shapes, so there are no files to ship
and no tools to run.

What else led to 0005 still holds. The simulator can be written in any
language, but it has to speak the robot's gRPC protocol, whose
definitions the `ugot` package ships only as compiled Python modules.
Students already have Python with `grpcio` and `protobuf`, installed as
`ugot`'s dependencies, on macOS and Windows. three.js draws a 3D scene
with lighting, shadows and camera controls.

## Decision

- The robot is drawn in enough detail to be recognised beside the real
  one: its controller, arms, wheels, rollers, camera and distance
  sensor, at its measured size where it has been measured (see
  [Robot behaviour](../robot-behaviour.md#measurements)).
- Its shapes are the project's own work, from photos, measurements and
  drawings made for it, and written in code. None comes from UBTECH's
  files or anyone else's, and it shows no logo or brand name.
- It's only for show. How the robot moves, what stops it and what its
  sensors read come from the simulation's own sizes, so a change to how
  it's drawn changes none of them.
- What stands of 0005:
  - The simulator is written in Python and uses the `ugot` package's
    own message and service definitions.
  - The view is a web page the simulator serves locally. The browser
    draws it in 3D with three.js, which needs WebGL2. The arena stays
    low-poly: simple shapes, flat colours and soft shadows. A top-down
    camera gives the 2D view.

How three.js is shipped: [0006](0006-three-js-in-the-package-no-js-build.md).

## Alternatives rejected

- 0005's robot of simple shapes: quicker to build and draw, but harder
  to match to the real one.
- UBTECH's model, or one made from its files: not ours to copy or give
  away.
- A model file, such as glTF: a loader and the file to ship with the
  package (0006), and its colours and parts harder for a look to change
  ([0038](0038-robot-looks-have-a-trail-and-stay-in-each-browser.md)).
- From 0005:
  - Go, Rust or C#: a single binary, but the `.proto` files would have
    to be rebuilt from the compiled definitions and kept in step with
    each SDK release, and students would install a second program.
  - A game engine (Godot, Unity): 3D and physics built in, but a large
    install per student, and the same protocol definition problem.
  - A Python desktop window (pygame, tkinter): no browser needed, but
    3D would mean rewriting the view, GUI packaging differs per
    platform, and it can't be viewed from a machine without a display.
  - A 2D view, alone or first: it shows little of how the robot moves,
    and building it first builds the view twice.
  - A 2.5D drawing without a library: turning the robot and drawing
    shapes in front-to-back order are written by hand, for a weaker
    result than three.js gives.

## Consequences

- Installing the simulator adds one Python package next to `ugot`.
- The project has two languages: Python for the simulator, JavaScript
  for the view.
- The robot has about four times the triangles it had, and its shapes
  take longer to build. They're built once, and every robot shares them,
  as the garage makes one for each picture and each choice tried on. It
  takes fewer draw calls than before.
- A look's parts and decals have to fit the robot's real surfaces rather
  than a plain block, so a change to its shape can mean changing them.
- The view reads state, and changes only what
  [ARCHITECTURE.md › View server](../../ARCHITECTURE.md#view-server)
  lists, so it can change, or another view can sit beside it, without
  changes to the simulation.
- A browser without WebGL2 can't show the view; the page says so.
- How the view looks is checked by hand; tests cover the state it reads,
  and that no look reaches outside the robot's outline.

## Revisit if

- The view is slow on students' computers.
- UBTECH objects to the robot being shown in this detail, or offers a
  model the project may ship.
- The simulation needs speed Python can't give, such as many robots or
  a physics engine (see [0003](0003-ideal-motion-no-physics-engine.md)).
- The SDK starts shipping `.proto` files and a single-binary install
  becomes important.
- Students' computers often can't run WebGL2.
