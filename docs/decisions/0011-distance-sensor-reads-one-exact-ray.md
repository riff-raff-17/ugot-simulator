# 0011: The distance sensor reads one exact ray

Status: Superseded by 0041

## Context

The robot's infrared distance sensor reads along the line straight
ahead of its face (see
[Robot behaviour](../robot-behaviour.md#requests)): a wall at 60° to it
read the distance along that line, where the nearest point within a
cone would have read about three quarters of it. Its beam still has
some width: a 7 cm bottle 50 cm ahead was seen with its centre 10 cm
off the line. Its readings run 1 to 3 cm over the distance measured
by hand, and vary by a few millimetres. Motion in the simulator is
ideal ([0003](0003-ideal-motion-no-physics-engine.md)).

## Decision

The simulated sensor reads the exact distance along one ray, from the
centre of its face straight ahead, to the nearest wall or obstacle at
least as high as the face, in whole millimetres, up to its range.

## Alternatives rejected

- A cone, reading the nearest point within it: it would see narrow
  objects off the line as the robot does, but read walls at an angle
  short, which the robot doesn't.
- Several rays, reading the one along the line unless another hits
  something much nearer: closer to the robot for narrow objects, but
  the arena has only walls and boxes, and how much nearer would be a
  guess from one test.
- Adding the robot's 1 to 3 cm, or noise: known at three distances
  only, and a student comparing a reading with a distance set in the
  arena would be misled by it.

## Consequences

- A narrow object, or a box's corner, a little off the line ahead is
  seen by the robot but not by the simulator.
- A program that stops at a reading tuned on the robot can stop 1 to
  3 cm further from a wall in the simulator.

## Revisit if

- Arenas get narrow objects, such as posts or cans.
- 0003 is revisited.
