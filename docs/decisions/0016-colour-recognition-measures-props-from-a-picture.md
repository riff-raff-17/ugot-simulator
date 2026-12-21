# 0016: Colour recognition measures props from a picture of their own

Status: Accepted

## Context

Colour recognition reports each coloured object the camera sees: its
colour, its shape, its box in the picture's pixels and its area (see
[Robot behaviour](../robot-behaviour.md#camera)). The robot finds them
by colour in its picture. In the simulator, the objects it can see are
the arena's props: balls and cubes in the six colours it names. The
camera's pictures are drawn in Python
([0015](0015-camera-pictures-drawn-in-python.md)). A prop can be partly
hidden by a box or another prop, or partly out of the picture, and
students' programs steer by where it shows.

## Decision

- Answers come from which prop each pixel shows. The simulator draws
  everything standing in the arena a second time, far to near, as the
  picture is drawn, at the picture's size, with each prop in a value
  of its own and everything else in 0. A prop's box is the least
  rectangle that holds its pixels. A prop is reported only if that
  is at least as wide and high as the smallest the robot reported
  every time
  ([Colour recognition](../robot-behaviour.md#colour-recognition)),
  which is a 4 cm ball about 1 m ahead, or half of one 50 cm ahead.
- Only props are reported, each by its own colour and shape. Walls,
  boxes and the mat never are, whatever colour they're drawn in. Two
  props of one colour that touch in the picture are two, as on the
  robot.
- Boxes are exact, as the camera is ideal (0022). `area` is width ×
  height, which is what the SDK works out itself.
- Answers are listed largest first. The robot's are in no order of
  size, and the SDK keeps the largest either way.

## Alternatives rejected

- Projecting each prop's corners, or its outline, and taking their
  bounds: no second picture, but wrong for a prop partly hidden, and
  needs cutting off at the picture's edges.
- Finding colours in the drawn picture, as the robot does: the robot's
  colour ranges aren't known, walls and boxes could be found, and it
  needs an image library students don't have, or seconds in plain
  Python.
- Boxes as large as the robot's: they ran 2 to 13 pixels past the
  object, from read to read and with distance, so any margin added
  would be a guess at one of them.
- Reporting smaller props now and then, as the robot did: answers
  that change while nothing moves, which a student can't explain from
  the program.

## Consequences

- A prop partly hidden, or partly out of the picture, is reported by
  the part that shows.
- Each answer draws a second picture, without smoothing: under 1 ms
  for the default arena, against about 3 ms for a camera picture.
- The robot's boxes run a few pixels larger than the simulator's, and
  its `area` a little more than width × height. A program that waits
  for a box to grow to a size stops a little nearer in the simulator.
- The robot sometimes sees props a little smaller than the simulator
  does, out to about 1.5 m for a 4 cm ball, where the simulator sees
  it to about 1.1 m.

## Revisit if

- Arenas get objects in props' colours that aren't props, such as
  picture cards in colour, which the robot would report.
- Students' programs need boxes as large as the robot's.
