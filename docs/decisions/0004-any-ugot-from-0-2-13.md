# 0004: Accept any ugot from 0.2.13 on

Status: Accepted

## Context

The simulator builds its fake robot from the installed `ugot` package's
service definitions (see [0001](0001-fake-robot-behind-real-sdk.md)), so
it depends on `ugot`. That dependency's version range decides what pip
does to the SDK a student already has when they install the simulator.
Students' programs run against the SDK they use with the robot
(invariant: sdk-unmodified). Because the catch-all handler is built from
the installed SDK, requests a new release adds still get answered.

## Decision

The simulator requires `ugot>=0.2.13`, with no upper bound.

## Alternatives rejected

- An upper bound (`<0.3`): guards against a release that changes the
  protocol, but installing the simulator would downgrade a student's
  newer `ugot`, so their program would run against a different SDK from
  the one they use with the robot.
- An exact pin (`==0.2.13`): the same problem, at every SDK release.

## Consequences

- A student can have an SDK release that hasn't been tested with the
  simulator, which says so when it starts.
- The lower bound rises only when an old version stops being tested.

## Revisit if

- An SDK release breaks the simulator in a way the catch-all handler
  can't absorb, and students hit it before a fix can ship.
