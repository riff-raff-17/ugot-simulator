# 0046: The distance sensor sees a little off its line only what's well in front

Status: Accepted

Supersedes [0041](0041-the-distance-sensor-sees-a-little-off-its-line.md),
and restates the parts of it that stand.

## Context

0041 gave the sensor a beam: 4° either side of its line, or 8° with
nothing near behind, in which it sees the nearest obstacle, prop or
card. What the line meets is read along the line alone, so that a wall
at an angle reads right, as on the robot.

A wall at an angle is often more than one thing, though: two pieces, or
a wall with a card on it. Just past the join or the card's edge, the
piece the line has left is a little nearer, and was read: up to 6 or
7 cm short at 1 m and 45°, and 11 at 60°.

The robot was then turned past a card and a 3 cm thick book against a
wall at 45°, and into an inside corner (see
[Robot behaviour](../robot-behaviour.md#distance-sensor)). It read about
the distance along its line. What it had seen off its line in the
earlier test always had something at least 1.28 times as far away
behind it.

## Decision

- The sensor reads the exact distance along its line to the nearest
  wall, obstacle, prop or card, unless another obstacle, prop or card is
  within its beam and well in front of that: then the distance to the
  nearest part of that one within the beam.
- Well in front is when what the line meets is at least 1.25 times as
  far away. The beam then reaches 4° either side of the line, or 8° when
  it's at least 2.5 times as far.
- The arena's walls, and the thing the line meets, are read along the
  line alone.
- Only things at least as high as the sensor's face count, and readings
  are in whole millimetres, up to its range.

## Alternatives rejected

Each was compared with the robot's readings past the card, the book and
two boxes, at 50 and 100 cm.

- 0041's rule, seeing anything nearer: 0.8 to 2.6 cm off on average
  (root mean square), where 1.25 times is 0.5 to 1.5 off.
- Leaving out only what's level with the surface the line meets: right
  for joins and cards, but as far off as 0041's for the book. It also
  has to work out surfaces.
- 1.15 times or less: the book at 50 cm reads short.
- 1.3 times or more: misses objects 1 m away with a wall 1.28 m away
  behind them, which the robot saw.
- For the rest, one exact ray, one width for every background, a cone
  with the walls in it, many weighted rays, and adding the robot's 1 to
  3 cm or noise: 0041's reasons stand.

## Consequences

- Walls made of several pieces, with cards on them or meeting in a
  corner read along the line, as one wall does.
- A ball, a cube or a box's corner beside the line is read as on the
  robot, so a program can find one by turning until the reading drops;
  but one close in front of a wall, such as a ball 50 cm away with the
  wall at 60, is read only once the line meets it. What the robot does
  there hasn't been measured.
- In an inside corner, the robot reads up to 3 cm short at 1 m, and the
  simulator doesn't.
- A gap reads narrower than it is, as on the robot.
- The view draws the beam as wide as it saw what it reads, so a reading
  of something beside the line doesn't look like a mistake.
- As the robot turns, a thing can come into the beam or leave it
  suddenly, when what's behind it changes.
- At 1 m with nothing within range behind, the simulator sees up to 8°
  off the line, where the robot saw about 4°. Only an arena over 2.5 m
  long has room for that.

## Revisit if

- The robot is seen to read something beside its line with a wall close
  behind, or something lower than the sensor's face, such as a 2 cm
  prop, or is measured beyond 1 m.
- A model has a different distance sensor.
- [0003](0003-ideal-motion-no-physics-engine.md) is revisited.
