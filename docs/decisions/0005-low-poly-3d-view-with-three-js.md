# 0005: Low-poly 3D view with three.js

Status: Superseded by 0040

Supersedes [0002](0002-python-simulator-browser-view.md), and restates
the part of it that stands: a Python simulator with a browser view.

## Context

The simulator can be written in any language; students' programs are
Python either way. The simulator has to speak the robot's gRPC protocol,
whose definitions the `ugot` package ships only as compiled Python
modules (no `.proto` files). Students already have Python with `grpcio`
and `protobuf`, installed as `ugot`'s dependencies. It has to run on
macOS and Windows.

A flat top-down view shows where the robot is, but little of how it
moves, and a view that looks good helps students understand what their
program does. three.js draws a 3D scene with lighting, shadows and
camera controls, so a simple 3D view costs about as much to build as a
polished 2D one; building 2D first and 3D later builds the view twice.

## Decision

- The simulator is written in Python and uses the `ugot` package's own
  message and service definitions.
- The view is a web page the simulator serves locally. The browser
  draws it in 3D with three.js, which needs WebGL2, in a low-poly
  style: simple shapes, flat colours and soft shadows. A top-down
  camera gives the 2D view.
- The robot is built from simple shapes at its measured size (see
  [Robot behaviour](../robot-behaviour.md)), not a copy of UBTECH's
  design.

How three.js is shipped: [0006](0006-three-js-in-the-package-no-js-build.md).

## Alternatives rejected

- Go, Rust or C#: a single binary, but the `.proto` files would have to
  be rebuilt from the compiled definitions and kept in step with each
  SDK release, and students would install a second program.
- A game engine (Godot, Unity): 3D and physics built in, but a large
  install per student, and the same protocol definition problem.
- A Python desktop window (pygame, tkinter): no browser needed, but 3D
  would mean rewriting the view, GUI packaging differs per platform, and
  it can't be viewed from a machine without a display.
- A 2D view first, then 3D (0002's plan): the view is built twice, and
  the first one is flat.
- A 2.5D drawing (isometric, raised walls) without a library: depth
  without a dependency, but turning the robot and drawing shapes in
  front-to-back order are written by hand, for a weaker result than
  three.js gives.
- A detailed model of the robot: needs modelling tools and a way to
  ship the files, and UBTECH's design isn't ours to copy.

## Consequences

- Installing the simulator adds one Python package next to `ugot`.
- The project has two languages: Python for the simulator, JavaScript
  for the view.
- The view reads state, and changes only what
  [ARCHITECTURE.md › View server](../../ARCHITECTURE.md#view-server)
  lists, so it can change, or another view can sit beside it, without
  changes to the simulation.
- A browser without WebGL2 can't show the view; the page says so.
- How the view looks is checked by hand; tests cover the state it
  reads.

## Revisit if

- The simulation needs speed Python can't give, such as many robots or
  a physics engine (see [0003](0003-ideal-motion-no-physics-engine.md)).
- The SDK starts shipping `.proto` files and a single-binary install
  becomes important.
- Students' computers often can't run WebGL2.
