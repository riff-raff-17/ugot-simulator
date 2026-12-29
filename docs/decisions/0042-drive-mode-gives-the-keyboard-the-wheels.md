# 0042: Drive mode gives the keyboard the wheels, and a program starting takes them back

Status: Superseded by 0047

## Context

Only a program could move the robot, so trying out an arena, lining up a
camera picture or seeing what a sensor reads somewhere else took one
([#225](https://github.com/riff-raff-17/ugot-simulator/issues/225)). The
view already changes things in the simulator, from this computer only
([0021](0021-keep-position-box-in-the-view.md),
[0026](0026-other-computers-can-watch-the-view-alone-within-limits.md)).

The keyboard and a program can both want the wheels. The simulator can
tell when a program starts, by the request `initialize()` sends (0021),
but not when one has ended: a killed program sends nothing, and a
notebook's doesn't end when its cells finish.

The real robot has nothing this copies. Its Bluetooth gamepad is read by
programs, which is another feature
([#84](https://github.com/riff-raff-17/ugot-simulator/issues/84)).

## Decision

- The simulation has a drive mode, off when the simulator starts, which
  decides who has the wheels. Off, programs do, and the keys do nothing.
  On, the view's keys do.
- In drive mode, a program keeps running and everything else it asks
  for is answered as usual, sensors, camera and arm included. Its
  requests to move the chassis or turn its wheels change nothing, and
  draw a warning, once each time drive mode is turned on. A move is
  still answered only once its time is up (invariant:
  moves-answer-when-done). A stop is ignored without a warning, as the
  SDK sends some when a program ends.
- Turning drive mode on or off stops the robot. Turning it on ends the
  move in progress.
- A program starting turns it off, whether or not Keep position is
  ticked. It can be turned on again while the program runs.
- The page steers by sending the motion the held keys ask for, again
  and again, one request at a time. The simulation keeps to each for
  half a second, so the robot stops by itself when the page closes or
  can't be heard from. It takes no motion faster than the SDK lets a
  program ask for.
- Only a page the view server served, on its computer, can turn drive
  mode on or off, or steer (invariant: edits-from-this-computer). Every
  page shows that the robot is being driven.
- The view's controls for it are over the 3D view, not in the panel, so
  they show with the panel hidden, and take none of its height.

## Alternatives rejected

- Keeping drive mode from being turned on while a program runs: with no
  way to tell that one has ended, a killed program or a notebook would
  lock the student out.
- Refusing programs in drive mode, with an error from `initialize()` or
  from each call: the program would stop, against invariant:
  every-request-answered, and a student couldn't watch what a program's
  sensors read while driving.
- Leaving drive mode on when a program starts: one left on by mistake
  looks like a broken program.
- Letting the newest command win, with no mode: a key pressed by
  accident would end a program's move early, and the program would
  carry on as if it had finished.
- Answering a skipped move at once: a program would run through its
  moves in no time, its waits and readings no longer in step.
- Requests for a key pressed and a key released, with the robot moving
  in between: one lost, as when the page closes, leaves it driving.
- A WebSocket: the standard library's server has none, and a few small
  requests a second to this computer cost little.

## Consequences

- The view now moves the robot, where it only changed the arena and
  settings.
- Drive mode stays on when its page closes, as other pages may show it.
  A program already running can't move the robot until it's turned off,
  which the warning says.
- Driving to a place and running a program from there takes Keep
  position; without it, the program starts from the arena's start.
- A continuous move a program had started isn't taken up again when
  drive mode is turned off.
- Two pages on this computer can both steer, and the newest request
  wins.
- A request that takes longer than half a second makes the robot
  stutter.

## Revisit if

- The arm gets keys: a program's arm requests would then need the same
  rule.
- Gamepads are simulated for programs (#84), or a gamepad should steer
  too.
- A teacher needs to drive from another computer.
- Several robots run at once.
