# 0033: The Engineer is the mecanum with an arm, chosen in the view

Status: Accepted

## Context

The Engineer is the mecanum chassis with an arm on top of the
controller: three joints and a clamp (seen on one robot; see
[Robot behaviour](../robot-behaviour.md)). The SDK names it `engineer`
(`E_Model.ChassisMode`), and it checks what `getDeviceModel` answers
against that name. For an `engineer`, `model_common_move` and
`perform_action` send the mecanum's requests, and the `mecanum_` methods
send them for any model: the SDK drives it as a mecanum. The arm and
clamp have methods of their own, `mechanical_...`, sent to the servo
service.

Which way each joint turns, how long the arm is, that its requests
don't wait for the move, that a second one turns a joint from where it
is, that `stop_all_servos` stops the arm where it is, that the arm stays
where it was left when switched on, and which devices it lists are in
[Robot behaviour](../robot-behaviour.md). Not known yet: what a reset
does, where `mechanical_move_axis` measures from, what
`stop_all_servos` does to the clamp, and where the column joint 1 turns
stands. Nothing is built on a guess (CONTRIBUTING.md › Robot tests), but
for the last.

## Decision

- The simulator starts as the mecanum. The view's Model list makes it
  the Engineer, or the mecanum again, while the simulator runs, from a
  page on this computer only, as Keep position
  ([0021](0021-keep-position-box-in-the-view.md)) is (invariant:
  edits-from-this-computer). The robot stays where it is, and every page
  draws it again, with a `model` event of its own: sending the arena
  again would draw it all again, and put back an arena file a student
  was choosing or deleting.
- It drives, senses and sees as the mecanum does, with the mecanum's
  outline, sensors and camera, and answers `getDeviceModel` with
  `engineer`, as the robot does. It lists the mecanum's devices, then
  the arm's three servos and its clamp.
- The view draws the arm on the mecanum
  ([0040](0040-a-detailed-3d-robot.md)), from simple shapes, its joints
  and jaws where the measured lengths put them (see
  [Arm lengths](../robot-behaviour.md#arm-lengths)). The sizes of its
  parts are read off photos, scaled by the wheels' measured size, until
  they're measured.
- The column stands where it was measured on a robot (see
  [Arm lengths](../robot-behaviour.md#arm-lengths)): it places the jaws
  when joint 1 is turned. With the arm facing forward it makes no
  difference.
- `mechanical_joint_control` and `mechanical_single_joint_control` turn
  the arm's joints, each steadily from where it is to its angle over the
  request's time, ideally
  ([0003](0003-ideal-motion-no-physics-engine.md)), and are answered
  straight away. The chassis and the other joints carry on meanwhile.
- The arm starts standing up, at 0°, 90° and 0°, and does again when a
  program starts, unless Keep position
  ([0021](0021-keep-position-box-in-the-view.md)) is ticked: the robot's
  stays where it was left, so it has no start of its own.
- A joint turned again partway goes on from where it is.
  `stop_all_servos`, which the SDK also sends when a program ends, stops
  the joints where they are, and leaves the clamp moving, as the robot's
  does.
- The arm is only drawn: it passes through walls, things, the floor and
  the robot, and the robot is blocked where the mecanum is.
- On the mecanum, the arm's requests are skipped, with a warning that
  says how to choose the Engineer.
- The clamp picks props up: see
  [0034](0034-the-clamp-holds-the-prop-its-jaws-close-on.md).
- `mechanical_arms_restory` and `mechanical_move_axis` turn the joints
  as the robot's do (see [Reset](../robot-behaviour.md#reset) and
  [Positions](../robot-behaviour.md#positions)). Asked for a position
  out of reach, the arm stays still, as the robot's does, and the
  simulator says so, as the robot doesn't.
- The joints answer as servos too (see
  [Servos](../robot-behaviour.md#servos)), turning at exactly the speed
  asked for. One turned past its joint's range stops at its end, as what
  the robot's does isn't known.

## Alternatives rejected

- Choosing the model when the simulator starts, with a command-line
  option: switching would mean stopping it, and students would need to
  know the option; the Model list does without it.
- Starting the simulation again when the model changes, as using an
  arena does: the chassis is the same, so the robot can stay where it
  is.
- Changing it from any computer: a computer that watches doesn't
  change what programs are told
  ([0026](0026-other-computers-can-watch-the-view-alone-within-limits.md)).
- Choosing it by what a program calls, such as `mechanical_...`: the
  SDK asks the robot its model, so a program can't say which it is, and
  a mecanum program would turn into an Engineer mid-run.
- An arm on every mecanum: the mecanum has none, and would answer
  `getDeviceModel` with the wrong name.
- A module of its own for the Engineer's chassis: it would copy the
  mecanum's, which the SDK drives it as.
- Guessing at the arm's reset or `mechanical_move_axis`: students would
  tune programs to a guess.
- Leaving joint 1 out until the column is measured: the arm would only
  face forward, for the sake of one number, which is easy to correct.
- Leaving the joints turning at `stop_all_servos`, so a program that
  ends with an arm movement, which returns straight away, finishes it:
  on the robot it barely moves the arm, and students would find that out
  only there.
- Blocking the robot by the arm: the arena blocks a flat outline the
  same at every height, so an arm held above a box would be stopped by
  it.

## Consequences

- A student with an Engineer chooses it in the view, sees its shape,
  drives it as on the robot and turns its arm's joints. Programs that
  use the rest of the arm run, and the view says which calls were
  skipped.
- The arm is drawn in the 3D view and the garage, whose camera stands
  further off for a taller robot, and a look's name floats above it. It
  isn't in the robot's camera picture, even lowered in front of the
  camera, where the robot's would be.
- The arm stands where the heading arrow would be, so the Engineer has
  none, and the screen's background colour
  ([0035](0035-the-view-shows-the-robots-screen-and-lights.md)) shows in
  the panel alone.
- A program that picks something up can need its angles or its place
  tuned on the robot, by a centimetre or two.
- Lowered all the way, the arm is drawn through the floor, and level, it
  reaches about 13 cm past the robot's front.
- A program must wait for its last arm movement, as with `time.sleep()`,
  or it ends with the arm stopped partway, as on the robot.
- The simulator always starts as the mecanum: a student with an
  Engineer chooses it again after each start.
- A program running when the model changes keeps the model the SDK
  read, which it reads once; it drives the same either way, as the SDK
  sends the mecanum's requests for both.

## Revisit if

- A robot test shows what a servo turned past its joint's range does.
- Students miss the arm being blocked, or showing in the camera's view.
- Students with an Engineer find choosing it after each start a chore.
