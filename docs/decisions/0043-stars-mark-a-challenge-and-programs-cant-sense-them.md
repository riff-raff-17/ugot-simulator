# 0043: Stars mark a challenge's places, and programs can't sense them

Status: Accepted

## Context

A challenge such as "drive to this place" has one answer, which can be
written into a program as fixed moves, and nothing says whether the
robot got there. Teachers want to mark places in an arena, one or many,
and see which the robot has reached: every branch of a maze, or the
spot in front of a red ball.

What programs sense in the arena copies what the real robot senses:
props for colour recognition
([0016](0016-colour-recognition-measures-props-from-a-picture.md)),
tracks, and cards. The SDK has no request for a score.

## Decision

- An arena can have stars: round markers flat on the floor. The robot
  collects one by covering all of it, which driving across it does, or
  driving with the keyboard
  ([0047](0047-drive-mode-gives-the-keyboard-the-arm-too.md)).
- So a star's size sets how exactly the robot has to drive: a larger one
  leaves it less room to either side. It's kept smaller than the robot
  is wide.
- Stars are for the people watching. They block nothing, no sensor or
  vision model sees them, and they're neither in the robot's camera
  picture nor in the view's copy of it. What a program is to find by
  its sensors is a prop, a track or a card, with a star where the robot
  should end up.
- The simulation decides what's collected, and when the last one was, so
  every page shows the same score. The view shows it over the arena.
- Starting the simulation again puts them all back: they stay collected
  only where the robot stays where it is
  ([0021](0021-keep-position-box-in-the-view.md)).

## Alternatives rejected

- Coins, or another thing in a prop's colour: one large coin in front of
  a ball says little, and a gold one is near the yellow ball's colour.
- Stars that colour recognition sees: whether the robot sees a flat disc,
  and as what shape, isn't measured, and props already do this.
- Showing them in the camera's picture alone: a student would see one
  there and not know why colour recognition ignores it.
- Balls and cubes that vanish when touched: they block the robot, and the
  real ones don't vanish.
- Collecting a star once its middle is under the robot: 10 cm off to the
  side would do whatever its size, too far to show that a robot lined
  up with something.
- A way for programs to ask for the score: the SDK has none
  (invariant: sdk-unmodified), and the program wouldn't run on the robot.

## Consequences

- A star shows neither which way the robot faced nor that it stopped
  there.
- A program can't tell that it's done: it has to know from its sensors,
  or from how the challenge is set.
- Simulators from before stars refuse an arena file that has them.
- On the real robot, a paper disc can stand in for one, with someone
  watching.

## Revisit if

- Challenges need stars collected in order, or stopped at.
- Teachers want points, time limits or scores kept.
