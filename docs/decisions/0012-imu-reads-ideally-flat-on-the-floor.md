# 0012: The gyro and attitude read ideally, flat on the floor

Status: Accepted

## Context

The robot's controller has a gyro and accelerometer, read by
`read_gyro_data`, and reports how it lies by `get_attitude` (see
[Robot behaviour](../robot-behaviour.md#requests)). On the robot, flat
and still, the accelerometer reads about 9.9 m/s² up, pitch and roll
drift within 1.5° of 0, and the readings vary while it drives. Its
first attitude reading after switch-on reports nothing; later ones
report screen up. The simulated robot moves ideally on a flat floor
([0003](0003-ideal-motion-no-physics-engine.md)): it never tilts, and
its speed changes at once.

## Decision

- Yaw is how far the robot has turned since the simulation started,
  from -180 to 180, as the robot's counts from switch-on.
- The turn rate (`gyro_z`) is how fast the robot actually turned, so
  it reads 0 when a wall stops a turn, as the robot's gyro would,
  rather than the rate commanded.
- Pitch, roll, the other turn rates and the acceleration along the
  floor are 0; the acceleration up is standard gravity.
- Attitude always reports screen up and nothing else.

## Alternatives rejected

- Copying the robot's offsets and drift: measured once, on one
  robot, and a program tuned on them would learn nothing it could use
  on another.
- The turn rate commanded: simpler, but it would read a turn while
  yaw stays put against a wall.
- Acceleration from changes of speed: under 0003 they're instant, so
  it would be 0 or infinite.
- Copying the empty first attitude reading: it depends on when the
  robot was switched on, which the simulator has no counterpart for.

## Consequences

- A program that detects a bump or a tilt from the accelerometer or
  attitude never sees one in the simulator.
- A program that waits for the first attitude reading to change
  behaves differently on the robot.

## Revisit if

- Arenas get slopes or bumps, or the robot can be lifted.
- 0003 is revisited.
