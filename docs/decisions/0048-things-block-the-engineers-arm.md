# 0048: The Engineer is the mecanum with an arm, which things in the arena block

Status: Accepted

Supersedes [0033](0033-the-engineer-is-the-mecanum-with-an-arm.md), and
restates the parts of it that stand.

## Context

0033 made the Engineer the mecanum with an arm that is only drawn: it
passed through walls, boxes, cards, balls and cubes, and so did what its
clamp held ([0034](0034-the-clamp-holds-the-prop-its-jaws-close-on.md)).
Driving with the keyboard
([0047](0047-drive-mode-gives-the-keyboard-the-arm-too.md)) made that easy
to see: fingers inside the cube someone was trying to pick up. 0033 was to
be revisited if students missed the arm being blocked, and someone who
uses the simulator has asked for it.

0033 rejected blocking the robot by its arm because the arena blocks a
flat outline, the same at every height. That holds for the outline, not
for the arm's own parts, whose sizes and places are measured (see
[Arm parts](../robot-behaviour.md#arm-parts)).

What the robot's arm does against something, whether it stalls, pushes it
away or goes on once it's gone, isn't known, and finding out would stall
its servos.

## Decision

- The simulator starts as the mecanum. The view's Model list makes it
  the Engineer, or the mecanum again, while the simulator runs, from a
  page on this computer only (invariant: edits-from-this-computer). The
  robot stays where it is, and every page draws it again.
- It drives, senses and sees as the mecanum does, with the mecanum's
  outline, sensors and camera, and answers `getDeviceModel` with
  `engineer`, as the robot does. It lists the mecanum's devices, then
  the arm's three servos and its clamp. On the mecanum, the arm's
  requests are skipped, with a warning that says how to choose the
  Engineer.
- The view draws the arm on the mecanum
  ([0040](0040-a-detailed-3d-robot.md)), at its measured
  [lengths](../robot-behaviour.md#arm-lengths) and
  [sizes](../robot-behaviour.md#arm-parts).
- The arm's requests turn its joints as the robot's do, ideally
  ([0003](0003-ideal-motion-no-physics-engine.md)), and are answered
  straight away: by angle, as [servos](../robot-behaviour.md#servos), by
  [position](../robot-behaviour.md#positions) and by its
  [reset](../robot-behaviour.md#reset). A joint turned again partway goes
  on from where it is, and one turned past its range stops at its end.
  Asked for a position out of reach, the arm stays still, as the robot's
  does, and the simulator says so, as the robot doesn't.
- The arm starts standing up, and does again when a program starts,
  unless Keep position ([0021](0021-keep-position-box-in-the-view.md)) is
  ticked. `stop_all_servos`, which the SDK also sends when a program ends,
  stops the joints where they are, and leaves the clamp moving.
- Walls, boxes, cards, balls and cubes block the arm and what its clamp
  holds, at their real heights, and none of them moves. A turn that would
  take the arm into one ends there. The robot stops where its arm meets
  one, as where its outline does.
- Joint 1 is stopped apart from joints 2 and 3, which are stopped
  together, so an arm resting on something can still turn aside.
- A stopped turn is over: the arm stays there until the next command,
  even once its way is clear. In drive mode, a key still held tries again.
- The clamp goes round a ball or cube it's lined up to pick up:
  [0049](0049-the-clamp-takes-what-it-closes-on.md).
- An arm already in something, as a cube just picked up against a wall
  can be, is stopped only from going deeper, so it can come away.
- The arm passes through the floor and through the robot itself.
- A program isn't told its arm was stopped, as nothing the robot answers
  says so. The simulator warns, once for each run, and the view says what
  the arm is against.

## Alternatives rejected

- Leaving the arm only drawn, as 0033 did: programs with the arm in the
  wrong place looked right.
- A physics engine, so things are pushed: see 0003.
- Going on with a stopped turn once its way is clear, as a servo might:
  the arm would move long after the command that asked for it.
- Stopping all three joints together: an arm resting on a box couldn't be
  turned off it.
- Blocking the arm by the floor: a cube held at the height it's picked up
  at is already a centimetre in it, tilted as the clamp is.
- Blocking the arm by the robot: with the arm lowered, turning it takes
  the clamp through a front wheel, so it couldn't be turned.
- An error, or a different answer, when the arm is stopped: against what
  the robot answers.
- Choosing the model with a command-line option, starting again when it
  changes, or changing it from any computer: see 0033.
- Choosing the model by what a program calls: the SDK asks the robot its
  model, so a mecanum program would turn into an Engineer mid-run.

## Consequences

- With the arm lowered or level in front, the robot stops up to about
  15 cm further from a wall, a box or a card as high as the arm. After
  `mechanical_arms_restory` it's about 12.
- Lowering the arm in front of the robot, it reaches further out partway
  down than at the bottom. So a ball or cube with less than about 6 cm
  between it and a wall or box behind it can't be reached by driving up to
  it and lowering the arm: lower it first, then drive in. Back away before
  lifting it again.
- The open fingers need room beside what they go round: about 3.5 cm
  between 5 cm cubes in a row, to pick up one of them from the keyboard.
- Open fingers can wedge across a low, thin wall between them, where no key
  lifts them off. Backing away can free them, and Start again does.
- A program written when the arm passed through things may now stop
  partway, with a warning.
- The arm's parts count as boxes, a little bigger than drawn where they
  are rounded.
- The arm isn't in the robot's camera picture, and the distance sensor
  doesn't see it.
- A program that picks something up can need its angles or its place
  tuned on the robot, by a centimetre or two.
- A program must wait for its last arm movement, or it ends with the arm
  stopped partway, as on the robot.
- A student with an Engineer chooses it again after each start.
- A program running when the model changes keeps the model the SDK read;
  it drives the same either way.

## Revisit if

- A robot shows what its arm does against something.
- A robot test shows what a servo turned past its joint's range does.
- Students find picking things up beside a wall too hard.
- Students miss the arm showing in the camera's view
  ([#266](https://github.com/riff-raff-17/ugot-simulator/issues/266)).
- Students with an Engineer find choosing it after each start a chore.
