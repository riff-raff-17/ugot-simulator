# 0030: A model just loaded is ready as late as the robot's

Status: Superseded by 0045

## Context

On the robot, a model just loaded answers as one not loaded, code 1006,
for a while, and the SDK's `get_*` methods return their empty result
meanwhile. A program's first load took up to 1.62 s, though in some
programs it was as quick as the later loads, which took up to 0.25 s
(see [Robot behaviour](../robot-behaviour.md#camera)). The simulator's
models answered at once, so a program that loads a model and reads
straight away got a reading in the simulator and nothing on the robot.
Answer times are already the robot's
([0027](0027-vision-answers-as-late-as-the-robots.md)).

## Decision

- A model answers as not loaded until it's ready: a program's first
  load the robot's longest first load after its request, every later
  load the robot's longest later load. A program starts at its
  `initialize()`, as the fake robot already takes it
  ([0021](0021-keep-position-box-in-the-view.md)).
- Models the simulator doesn't simulate wait too, before their skipped
  call warnings.
- The switch that turns 0027's answer times off turns this off too, so
  the test suite's models are ready at once.
- The examples wait longer than the first load.

## Alternatives rejected

- One wait for every load, the longest: programs that switch models
  would wait longer than on the robot every time.
- A first load slow only for colour, line and AprilTag recognition, as
  the first tests suggested: later tests found slow first loads for
  face, gesture and text recognition too.
- The robot's medians, as 0027 takes for answers: a program that reads
  too early would then work in the simulator and still read nothing on
  the robot now and then. Programs should be written for the longest.
- Copying how often a first load is quick: not predictable, and a
  program can't rely on it.

## Consequences

- A program that reads before its model is ready reads nothing, as on
  the robot.
- A program's first read of a model comes 1.6 s after loading it at the
  earliest, however quick the robot would have been.

## Revisit if

- Robot software updates change load times.
- A first load on the robot takes longer than the simulator waits.
