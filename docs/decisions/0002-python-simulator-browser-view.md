# 0002: Python simulator with a browser view

Status: Superseded by 0005

## Context

The simulator can be written in any language; students' programs are
Python either way. The simulator has to speak the robot's gRPC protocol,
whose definitions the `ugot` package ships only as compiled Python
modules (no `.proto` files). Students already have Python with `grpcio`
and `protobuf`, installed as `ugot`'s dependencies. It has to run on
macOS and Windows, with a 2D view first and 3D later.

## Decision

The simulator is written in Python and uses the `ugot` package's own
message and service definitions. The view is a web page the simulator
serves locally and the browser draws: 2D first, then 3D with a WebGL
library, both fed the same robot and arena state.

## Alternatives rejected

- Go, Rust or C#: a single binary, but the `.proto` files would have to
  be rebuilt from the compiled definitions and kept in step with each
  SDK release, and students would install a second program.
- A game engine (Godot, Unity): 3D and physics built in, but a large
  install per student, and the same protocol definition problem.
- A Python desktop window (pygame, tkinter): no browser needed, but 3D
  would mean rewriting the view, GUI packaging differs per platform, and
  it can't be viewed from a machine without a display.

## Consequences

- Installing the simulator adds one Python package next to `ugot`.
- The project has two languages: Python for the simulator, JavaScript
  for the view.
- The view only reads state, so a 3D view can replace or sit beside
  the 2D one without changes to the simulation.

## Revisit if

- The simulation needs speed Python can't give, such as many robots or
  a physics engine (see [0003](0003-ideal-motion-no-physics-engine.md)).
- The SDK starts shipping `.proto` files and a single-binary install
  becomes important.
