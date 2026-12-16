# 0021: A program starting starts the simulation again, unless Keep position is ticked

Status: Accepted

Supersedes [0013](0013-a-program-starting-starts-the-simulation-again.md),
and restates the parts of it that stand.

## Context

A student changes a program and runs it again, many times. 0013 had a
program starting put the simulated robot back at its start, and
`ugot-sim --keep-position` turned that off, for a program that carries
on from where another left the robot. Its Revisit if was the page
sending commands, which it does since
[0020](0020-arenas-designed-in-the-view-saved-by-the-simulator.md),
from this computer only. The flag can only be changed by starting the
simulator again, and nobody is known to use it.

## Decision

- A `getLanguage` request, which the SDK sends from `initialize()`
  alone, starts the simulation again: the robot stopped at the arena's
  start, its yaw and wheel angles at 0, any move waiting ended, and the
  simulation's time at 0, which makes the view clear its trail.
- Unless the view's Keep position box is ticked when the request comes.
  The simulator holds the setting, which every page shows; only a page
  it served, on the computer it runs on, can change it (invariant:
  edits-from-this-computer). It starts unticked each time the simulator
  starts, and isn't saved.
- `ugot-sim --keep-position` goes, with no message of its own.

## Alternatives rejected

- Keeping the flag, to tick the box at start: a second way to do one
  thing, for an option nobody is known to use.
- A message for the flag, pointing to the box: code for a case almost
  nobody meets; argparse's error already names the option.
- Saving the box between runs: a settings file, for a setting nobody
  yet needs on at every start.
- A setting for each page: the fake robot answers every page's
  programs alike.
- Keeping the robot's place, as the robot does, with a box to put it
  back (0013's): running a program again is the common case.
- Putting the robot back when a program ends (0013's): a notebook's
  program doesn't end, and the student couldn't see where a program
  left it.

## Consequences

- Yaw and wheel angles read 0 at each program's start, unless the box
  is ticked, where the robot's carry on from switch-on.
- In a notebook, running the `initialize()` cell again puts the robot
  back and stops it, even where the robot would keep moving.
- A second program connecting puts the robot back under the first.
- A test through the SDK fails if a release's `initialize()` stops
  sending `getLanguage` (see [0004](0004-any-ugot-from-0-2-13.md)).
- A command or script with `--keep-position` stops with argparse's
  error.
- A student who wants the robot kept at every start ticks the box after
  starting the simulator.
- Under `--host 0.0.0.0`, a computer that watches can't change the box,
  even a teacher's.

## Revisit if

- A `ugot` release sends `getLanguage` from another method, or stops
  sending it from `initialize()`.
- Several programs or robots connect at once.
- Students want Keep position ticked at every start.
