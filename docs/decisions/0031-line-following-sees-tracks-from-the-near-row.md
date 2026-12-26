# 0031: Line following measures tracks from a picture of their own, from the near row

Status: Superseded by 0044

Supersedes [0017](0017-line-following-measures-tracks-from-a-picture.md),
and restates the parts of it that stand.

## Context

Single-track line following reports where the line shows on two rows
of the picture, an offset from their mean, and the junctions near
ahead (see [Robot behaviour](../robot-behaviour.md#camera)). The
robot finds them in its picture, with a model whose workings aren't
known. In the simulator, the lines are the arena's tracks: black tape
on the mat, drawn in the camera's pictures
([0015](0015-camera-pictures-drawn-in-python.md)). Colour recognition
answers from a picture of its own
([0016](0016-colour-recognition-measures-props-from-a-picture.md)).
A box or prop can hide part of a track, and students' programs steer
by the offset and turn at junctions.

0017 had both points take the x of whichever row showed a track. The
robot does that for a track that ends before the far row, but a track
that starts past the near row, across the far row alone, it doesn't
report at all.

## Decision

- Tracks are straight pieces of 2 cm tape between points. They meet
  only at points they share, and a junction's kind comes from how many
  pieces leave it: 3, a Y or a T, is label 1, and 4, a crossroad, is
  label 0, as the robot labelled them. Junctions aren't recognised
  from the picture.
- Points come from which pixels show a track. The simulator draws the
  tracks, then everything standing in the arena over them, far to
  near, in a second picture half the robot's size, as the robot
  measures one: every x it reported was even. Each point is the mean
  x of the track's pixels on its row, so a row across a Y's two
  branches reads between them, as on the robot. The rows are fixed,
  at 445 and 351. When the near row shows a track and the far row
  doesn't, the far point takes the near one's x. When the near row
  shows none, no line is seen: both points are `[-1, -1]` and the
  offset -1, whatever the far row shows.
- A junction is reported when its centre shows in the picture, not
  hidden, near enough ahead of the camera, from where the robot stopped
  reporting one ([Line following](../robot-behaviour.md#line-following)),
  with the robot's 120 by 84 box centred on it.
- Releasing the line model forgets its line type, as on the robot.
  Double-track line following isn't simulated: it gets the default
  answer and a warning.

## Alternatives rejected

- Finding dark pixels in the drawn picture, as the robot does: the
  mat's lines and the boxes would count, and the robot's thresholds
  aren't known.
- Recognising junctions by their shape in the picture: the robot's
  model isn't known. It read a Y whose centre was just below the
  picture as a crossroad; copying that would need guesses at where it
  stops.
- Rows that move as the robot's did, about 15 pixels lower now and
  then: the SDK returns only the offset, not the points.
- Keeping 0017's rule, a track on the far row alone seen as a line:
  a program would follow a line ahead in the simulator that the robot
  doesn't see until it's nearer.

## Consequences

- Tracks that cross without sharing a point aren't a junction.
- A Y just below the picture isn't reported, where the robot reported
  a crossroad.
- A track that starts 15 to 26 cm ahead of the camera isn't seen until
  the robot is nearer it, as on the robot.
- Each answer draws a second picture: about 1.4 ms for the default
  arena, against about 3.6 ms for a camera picture.

## Revisit if

- Arenas students design need tracks that cross anywhere, or curves
  drawn other than as straight pieces.
- Students' programs depend on the robot's reading of a Y close ahead
  as a crossroad.
- Double-track line following is planned.
- The robot reports a track on the far row alone on another floor:
  on the grey floor it was tested on, it found even a track crossing
  both rows in only 5 reads of 9.
