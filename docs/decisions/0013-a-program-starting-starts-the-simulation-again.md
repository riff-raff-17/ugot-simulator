# 0013: A program starting starts the simulation again

Status: Superseded by 0021

## Context

A student changes a program and runs it again, many times. The robot
keeps its place, yaw and wheel angles from one program to the next (see
[Robot behaviour](../robot-behaviour.md#requests)), and the student
carries it back by hand. The simulated robot could only be put back by
restarting the simulator. The SDK shows a program starting in one way:
`initialize()` sends `getLanguage`, which no other method sends.

## Decision

- A `getLanguage` request starts the simulation again: the robot
  stopped at the arena's start, its yaw and wheel angles at 0, any move
  waiting ended, and the simulation's time at 0, which makes the view
  clear its trail.
- `ugot-sim --keep-position` turns this off, for a program that carries
  on from where another left the robot.

## Alternatives rejected

- Keeping the robot's place, as the robot does, with a flag to put it
  back: running a program again is the common case, and would need the
  flag.
- A reset button in the view: a click before each run, and the page
  can't send commands (see
  [0008](0008-view-state-by-server-sent-events.md)).
- Putting the robot back when a program ends: a notebook's program
  doesn't end, and the student couldn't see where a program left it.

## Consequences

- Yaw and wheel angles read 0 at each program's start, where the
  robot's carry on from switch-on.
- In a notebook, running the `initialize()` cell again puts the robot
  back and stops it, even where the robot would keep moving.
- A second program connecting puts the robot back under the first.
- A test through the SDK fails if a release's `initialize()` stops
  sending `getLanguage` (see [0004](0004-any-ugot-from-0-2-13.md)).

## Revisit if

- The page can send commands: a "Keep position" box could replace the
  flag.
- A `ugot` release sends `getLanguage` from another method, or stops
  sending it from `initialize()`.
- Several programs or robots connect at once.
