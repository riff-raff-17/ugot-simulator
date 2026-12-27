# 0041: The distance sensor sees things a little off its line

Status: Superseded by 0046

Supersedes [0011](0011-distance-sensor-reads-one-exact-ray.md), and
restates the parts of it that stand: exact distances, to things at least
as high as the sensor's face.

## Context

0011 read one exact ray, as arenas had only walls and boxes, and one
test of a bottle didn't say how wide the robot's beam is. Arenas now
have balls, cubes and cards, and a 4 cm ball a little off the line ahead
isn't seen, where the robot would see it.

The beam has since been measured, by turning the robot past objects 2
to 7 cm wide (see
[Robot behaviour](../robot-behaviour.md#distance-sensor)):

- How far off the line it sees an object depends less on the object's
  width than on what's behind: about 4° to the object's nearest edge
  with a wall twice as far away, and about 8° at 20 and 50 cm with
  nothing near behind.
- It reads the object or what's behind it, never a distance in between.
- A wall at an angle still reads the distance along the line. At 60°,
  the nearest point within 4° of the line would read 11 cm short of the
  robot's 112.

## Decision

- The sensor reads the exact distance along its line to the nearest
  wall, obstacle, prop or card, unless another obstacle, prop or card is
  nearer and within its beam: then the distance to the nearest part of
  that one within the beam.
- The beam reaches 4° either side of the line, or 8° for a thing when
  what the line meets is at least 2.5 times as far away.
- Walls, and the thing the line meets, are read along the line alone, so
  they read right at an angle.
- As before, only things at least as high as the sensor's face count,
  and readings are in whole millimetres, up to its range.

## Alternatives rejected

Each rule was compared with the robot's 1,739 readings from the turns,
on whether it sees the object. This decision's disagrees with 6% of
them. Its angles were chosen from the same readings; its 2.5 falls
between the backgrounds measured, about 2 and 2.9 times as far away.

- One exact ray, as 0011 has it: disagrees with 23%, always by missing
  what the robot sees.
- One width for every background: at best 9%, at 5 to 8°. Simpler, but
  a program that turns to find an edge or a gap would find it further
  from where the robot does.
- The nearest point in a cone, walls included: reads walls at an angle
  short, which the robot doesn't.
- Many rays, each weighted by how strong its echo would be, the
  strongest thing winning: nearer to how the sensor works, but it
  disagrees with 7% at best, and a student couldn't work out by hand
  what it will read.
- Adding the robot's 1 to 3 cm, or noise: as in 0011, a student comparing
  a reading with a distance set in the arena would be misled by it.

## Consequences

- A ball, a cube or a box's corner beside the line is read as on the
  robot, so a program can find one by turning until the reading drops.
- A gap reads narrower than it is, as on the robot.
- The view draws the beam as wide as it saw what it reads, so a reading
  of something beside the line doesn't look like a mistake.
- As the robot turns, a thing can come into the beam or leave it
  suddenly, when what's behind it changes.
- Boxes side by side that make up a wall at an angle read a little
  short, as the next box along is nearer than the one the line meets.
- At 1 m with nothing within range behind, the simulator sees up to 8°
  off the line, where the robot saw about 4°. Only an arena over 2.5 m
  long has room for that.

## Revisit if

- The robot is seen to read something lower than the sensor's face, such
  as a 2 cm prop, or is measured beyond 1 m.
- A model has a different distance sensor.
- [0003](0003-ideal-motion-no-physics-engine.md) is revisited.
