# 0001: A fake robot behind the real SDK

Status: Accepted

## Context

Students program the UGOT robot with the `ugot` SDK, a thin gRPC
client: `initialize(ip)` connects to port 50051 at that address, and
most SDK methods check and clamp their arguments, then send a request
to one of ten services on the robot. The simulator's goal is
to run students' programs unchanged on a computer without the robot.

## Decision

The simulator is a gRPC server that stands in for the robot on port
50051. Students install the real `ugot` package and pass the
simulator's address (`127.0.0.1`) to `initialize()`. A catch-all
handler, built from the service definitions the `ugot` package ships,
answers every request: modelled ones by the simulation, the rest with
a default response and a warning.

## Alternatives rejected

- A replacement `ugot` package with the same API: about 4,000 lines of
  argument checks, clamping and waits to rewrite and keep in step with
  each SDK release, and students' programs would run against our copy
  rather than the SDK they use on the robot.
- Patching the SDK's client classes at import time: depends on the
  SDK's private internals, and still changes how students start their
  programs.

## Consequences

- The SDK's own checks, clamping and waits run exactly as they do with
  the robot.
- What happens on the robot's side of a request (whether it blocks,
  what it returns) can't be read from the SDK; it has to be learned
  from a real robot and recorded in
  [Robot behaviour](../robot-behaviour.md).
- The protocol is the SDK version's: a new SDK release may add or
  change requests, so supported versions are tested.

## Revisit if

- An SDK release stops using gRPC, or authenticates or encrypts the
  connection.
- Students need to run where a local port can't be opened.
