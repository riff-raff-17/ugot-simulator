# 0049: The clamp takes hold of what it closes on

Status: Accepted

Supersedes [0034](0034-the-clamp-holds-the-prop-its-jaws-close-on.md), and
restates the parts of it that stand.

## Context

0034 had the clamp take hold of a prop only when the point where its jaws
meet is inside it, and pass through every other. Now that props block the
arm ([0048](0048-things-block-the-engineers-arm.md)), its fingers can't
pass through one.

Blocking them strictly would make a cube nearly impossible to pick up
from the keyboard. The open fingers make a V, narrower towards the clamp's
body: by their drawn sizes, coming down on a 5 cm cube along drive mode's
path, they clear it only within about 0.5 cm of the middle, where 0034
picked it up within 2.5. And closing on anything not quite in the middle,
one finger would touch first and stop.

How well the robot's clamp grips isn't known. On one robot, it closed
above a 4 cm ball with joints 2 and 3 at -20 and -50
([Robot behaviour](../robot-behaviour.md#arm-lengths)).

## Decision

- A clamp that is open, or opening, goes round a ball or cube it is lined
  up with: one no wider than it opens, with the plane halfway between its
  fingers through it. Any other blocks it, and so does every one when the
  clamp is closed.
- Closing, it takes hold of one it's lined up with, once its jaws are as
  close as the prop is wide, if the point where they meet is inside it, or
  as soon after as any of the clamp touches it: the nearest by its middle,
  if there are several. It must have started closing from wider than the
  prop.
- Closing on, or opening against, anything else, it stops there, and goes
  on once there's room. Its status is what it was told, as the robot's is.
- What it holds stays in it, by its middle and square to the jaws,
  wherever the arm and the robot go, until the clamp opens, a program
  starts (unless Keep position
  ([0021](0021-keep-position-box-in-the-view.md)) is ticked), or the
  model changes, which leaves the clamp closed. It never slips, and is
  blocked as the arm is.
- Let go of, it stands on the floor straight under the jaws, square to
  the walls, from any height, or at the nearest place with room. With no
  room anywhere, the clamp stays closed on it, even as the model changes.
- The simulation keeps the arena as it was read, and the arena as it is
  now, with each prop where it was put down and without the one in the
  clamp. Vision, the camera's pictures, the distance sensor and blocking
  read the second. The view is sent what has moved with each state.
- `mechanical_get_clamp_status` answers 1 for a clamp closed or closing,
  as it starts, and with a prop in it, and 0 for one open or opening.

## Alternatives rejected

- Blocking the fingers strictly, by their drawn sizes: the Context says
  why.
- Stopping the jaws against a prop only their tips touch, without taking
  hold: it looks gripped, and stays behind when the arm rises.
- Counting a clamp still opening as closed: a program that lowers the arm
  straight after `mechanical_clamp_release` would stop on top of what it's
  picking up, for want of a wait.
- Taking the nearest prop within some distance of the clamp: students'
  programs would work here with the arm in the wrong place, and not on
  the robot.
- A physics engine, sending the view a new arena for each prop moved, and
  stacking what's let go of: see 0034.

## Consequences

- It's more forgiving than the robot: a prop is picked up from anywhere
  between the fingers, by their tips too, and one too heavy or smooth for
  the robot's clamp all the same.
- A prop off the middle can have a finger in it, by up to 2 cm for a 5 cm
  cube at its furthest aside, until the clamp closes, which brings it to
  the middle.
- A clamp resting on a prop it isn't lined up with stays open when told to
  close, until the arm rises.
- A cube turned from the jaws is as wide to them as one square to them.
- What the clamp holds isn't in the robot's camera picture, as the arm
  isn't.

## Revisit if

- A robot shows how well its clamp grips.
- Students want to stack cubes.
