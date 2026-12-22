# 0034: The clamp holds the prop its jaws close on

Status: Proposed

## Context

The Engineer's arm ([0033](0033-the-engineer-is-the-mecanum-with-an-arm.md))
ends in a clamp, which students pick balls and cubes up with. What is
known of it is in [Robot behaviour](../robot-behaviour.md): its requests
return straight away, how far it opens and how fast it closes, that
it's closed when the robot is switched on, and that its status reads 1
closed, with a cube in it too, and 0 open. How well it grips isn't
known.

The simulation has no physics engine
([0003](0003-ideal-motion-no-physics-engine.md)), and until now an
arena's props never moved: vision, the distance sensor and what blocks
the robot all read them from the arena.

## Decision

- The clamp takes hold of a prop as it closes, once its jaws have
  reached the prop's sides, if the point where they meet is inside the
  prop: the nearest prop by its middle, if there are several. Closed
  beside or above one, it misses. It must be opened first, wider than
  the prop: a prop wider than the clamp opens is missed, as is one a
  closed or half-open clamp is moved into.
- A prop it holds stays in it, by its middle and square to the jaws,
  wherever the arm and the robot go, until the clamp opens, a program
  starts (unless Keep position
  ([0021](0021-keep-position-box-in-the-view.md)) is ticked), or the
  model changes, which leaves the clamp closed, as it starts. It never
  slips.
- Let go of, it stands on the floor straight under the jaws, square to
  the walls, from any height. With no room there, because of a wall, a
  box, another prop, a card or the robot, it stands at the nearest place
  with room. With no room anywhere, the clamp stays closed on it, even
  as the model changes: the mecanum then keeps it until a program starts,
  or until it's the Engineer again and opens the clamp.
- The simulation keeps `arena`, as it was read, and the arena as it is
  now, with each prop where it was put down and without the one in the
  clamp. Vision, the camera's pictures, the distance sensor and blocking
  read the second, so a prop put down counts for them all, and one in
  the clamp for none. Vision and the camera take it together with the
  robot's pose, from one moment (`Simulation.arena_and_pose`). The view
  is sent what has moved with each state, not a new arena.
- `mechanical_get_clamp_status` answers 1 for a clamp closed or closing,
  as it starts, and with a prop in it, and 0 for one open or opening.

## Alternatives rejected

- A physics engine, so props are gripped, slip, fall and are pushed: see
  0003. It would turn a program that works into one that works
  sometimes.
- Taking the nearest prop within some distance of the clamp: students'
  programs would work here with the arm in the wrong place, and not on
  the robot.
- Sending the view a new arena for each prop moved: the view starts its
  trail and its cameras again for one.
- Stacking what's let go of on what's under it: props and obstacles
  stand on the floor everywhere else, from arena files to line
  following's hidden track. It can be added later.

## Consequences

- Programs need the jaws within about 2 cm of the middle of a ball or
  cube of the default size.
- A cube turned from the jaws is as wide to them as one square to them.
- A prop too heavy or smooth for the robot's clamp is picked up here all
  the same.
- What the clamp holds isn't in the robot's camera picture, as the arm
  isn't, and passes through things, as the arm does.

## Revisit if

- Students want to stack cubes.
