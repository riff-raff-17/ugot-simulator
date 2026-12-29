# 0047: Drive mode gives the keyboard the wheels, arm and clamp, and a program starting takes them back

Status: Accepted

Supersedes [0042](0042-drive-mode-gives-the-keyboard-the-wheels.md),
and restates the parts of it that stand.

## Context

0042 let the view's keys drive the robot, in a drive mode that decides
whether they or programs have its wheels. The Engineer's arm
([0033](0033-the-engineer-is-the-mecanum-with-an-arm.md)) and clamp
([0034](0034-the-clamp-holds-the-prop-its-jaws-close-on.md)) stayed with
programs, so picking something up still took one
([#229](https://github.com/riff-raff-17/ugot-simulator/issues/229)).

The arm has three joints. It starts standing straight up, with the
clamp far above anything on the floor, and what it picks up has to be
within about 2 cm of where its jaws meet. The robot can drive sideways,
so it can line up with something without turning the arm.

The simulator can tell when a program starts, by the request
`initialize()` sends
([0021](0021-keep-position-box-in-the-view.md)), but not when one has
ended: a killed program sends nothing, and a notebook's doesn't end when
its cells finish. The real robot has nothing this copies.

## Decision

- The simulation has a drive mode, off when the simulator starts, which
  decides who moves the robot: its wheels, and the Engineer's arm and
  clamp. Off, programs do, and the keys do nothing. On, the view's keys
  do.
- In drive mode, a program keeps running and everything else it asks
  for is answered as usual, sensors, camera, and where the arm and clamp
  are included. Its requests to move the robot, its arm or its clamp
  change nothing, and draw a warning, once each time drive mode is
  turned on. A move is still answered only once its time is up
  (invariant: moves-answer-when-done). A stop is ignored without a
  warning, as the SDK sends some when a program ends.
- Turning drive mode on or off stops the robot and its arm where they
  are. Turning it on ends the move in progress. A clamp opening or
  closing finishes, and what it holds stays in it.
- A program starting turns it off, whether or not Keep position is
  ticked. It can be turned on again while the program runs.
- One pair of keys raises and lowers the arm along one path: from
  straight up, through a place to carry something, to where the jaws
  close on what's on the floor in front. The path ends low and near
  enough to pick up a ball or cube the robot has driven up against. An
  arm that a program left off the path goes to the nearest point on it
  first.
- Another pair turns the arm left and right, whatever its height.
  Turned back towards straight ahead, it stops there until the key is
  pressed again: by eye, it would be a few degrees out, enough to miss a
  ball.
- The arm's speed is set apart from the robot's, up to the fastest a
  robot's joint was measured turning (see
  [Servos](../robot-behaviour.md#servos)).
- One key opens the clamp or closes it. The simulation decides which, as
  what the page knows is a moment old.
- The page steers by sending what the held keys ask for, the wheels and
  the arm together, again and again, one request at a time. The
  simulation keeps to each for half a second, so the robot and its arm
  stop by themselves when the page closes or can't be heard from. It
  takes no motion faster than the SDK lets a program ask for.
- Only a page the view server served, on its computer, can turn drive
  mode on or off, or steer (invariant: edits-from-this-computer). Every
  page shows that the robot is being driven.
- The view's controls for it are over the 3D view, not in the panel, so
  they show with the panel hidden, and take none of its height. The
  arm's show only for the Engineer.

## Alternatives rejected

- Raising and lowering alone, as strafing lines the robot up: it can't
  put something down beside the robot, or show what turning the arm
  does.
- A key each way for each joint: they reach more places, but take six
  keys, and picking something up takes two joints turned together.
- The arrow keys for the arm: they set the speed when its slider has the
  focus, which someone without a mouse needs.
- The driving keys with Shift held for the arm: the robot couldn't be
  driven while the arm moves.
- Ending the path where `examples/pick_and_place.py` reaches: it misses
  a ball the robot has driven up against, and people will drive until
  it stops them.
- One speed for the robot and its arm: moving the arm slowly to pick
  something up would mean driving as slowly.
- Leaving the arm to programs in drive mode, as 0042 did: two commands
  at once would turn its joints.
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
  in between: one lost, as when the page closes, leaves it moving.
- A WebSocket: the standard library's server has none, and a few small
  requests a second to this computer cost little.

## Consequences

- Something can be picked up, carried and put down without a program.
- With the arm turned about 40° either way, its jaws come down on the
  robot's front corner, where nothing can stand to be picked up, and
  what's let go of lands a centimetre or two away.
- While the Engineer is driven, the clamp's key doesn't press a button
  or tick a box that has the focus.
- Reading a joint's servo doesn't stop it in drive mode, as it does
  otherwise.
- Drive mode stays on when its page closes, as other pages may show it.
  A program already running can't move the robot until it's turned off,
  which the warning says.
- Driving to a place and running a program from there takes Keep
  position; without it, the program starts from the arena's start.
- A continuous move or an arm's turn a program had started isn't taken
  up again when drive mode is turned off.
- Two pages on this computer can both steer, and the newest request
  wins.
- A request that takes longer than half a second makes the robot
  stutter.

## Revisit if

- Gamepads are simulated for programs
  ([#84](https://github.com/riff-raff-17/ugot-simulator/issues/84)), or a
  gamepad should steer too.
- Students want to reach places the arm's one path doesn't.
- A teacher needs to drive from another computer.
- Several robots run at once.
