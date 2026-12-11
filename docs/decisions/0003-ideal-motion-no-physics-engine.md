# 0003: Ideal motion, no physics engine

Status: Accepted

## Context

Students use the simulator to test their programs' logic: the order of
moves, timing, distances, turns and, later, reactions to sensors. The
real robot also has acceleration, wheel slip and speed that varies with
the battery, none of which we have measurements for.

## Decision

The robot moves exactly at the velocities its requests command, after
the SDK's clamping. Timed and distance moves end exactly at the
commanded time or distance. Walls and obstacles stop motion into them,
without bouncing or being pushed.

## Alternatives rejected

- A physics engine (Box2D, PyBullet, MuJoCo): a heavy dependency, with
  friction and motor parameters we can't measure, so results would
  still differ from the robot while being harder to explain.
- Simple dynamics (acceleration limits, slip): the numbers would be
  guesses until measured on a real robot.

## Consequences

- A program that works in the simulator may stop short of or overshoot
  its target on the real robot; tuning still needs the hardware.
- What the simulator does can be explained from the program alone,
  which suits students debugging their logic.

## Revisit if

- Measurements from a real robot become available, and students'
  programs often fail on the robot for reasons the simulator hides.
- A model that balances or walks (balance, wheel-legged, spider, dog)
  comes into scope, since those depend on dynamics.
