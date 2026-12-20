# 0033: The engineering vehicle is the mecanum with an arm, chosen in the view

Status: Proposed

## Context

The engineering vehicle is the mecanum chassis with an arm on top of
the controller: three joints and a clamp (seen on one robot; see
[Robot behaviour](../robot-behaviour.md)). The SDK names it `engineer`
(`E_Model.ChassisMode`), and it checks what `getDeviceModel` answers
against that name. For an `engineer`, `model_common_move` and
`perform_action` send the mecanum's requests, and the `mecanum_`
methods send them for any model: the SDK drives it as a mecanum. The
arm and clamp have methods of their own, `mechanical_...`, sent to the
servo service.

Which way each joint turns, that its requests don't wait for the move,
and that the arm stays where it was left when switched on are in
[Robot behaviour](../robot-behaviour.md). Not known yet: which devices
the arm lists, what a reset does, where `mechanical_move_axis` measures
from, and whether a program ending, or a second
request, stops a joint partway. Nothing is built on a guess
(CONTRIBUTING.md › Robot tests).

## Decision

- The simulator starts as the mecanum. The view's Model list, under
  Robot, makes it the engineering vehicle, or the mecanum again, while
  the simulator runs, from a page on this computer only, as Keep position
  ([0021](0021-keep-position-box-in-the-view.md)) is (invariant:
  edits-from-this-computer). The robot stays where it is, and every
  page draws it again, with a `model` event of its own: sending the
  arena again would draw it all again, and put back an arena file a
  student was choosing or deleting.
- It drives, senses and sees as the mecanum does, with the mecanum's
  outline, sensors, camera and list of devices, and answers
  `getDeviceModel` with `engineer`, the name the SDK checks for.
- The view draws the arm from simple shapes (ADR-0005), standing up as
  in the photos its sizes are read off, scaled by the wheels' measured
  size, until the sizes are measured.
- `mechanical_joint_control` and `mechanical_single_joint_control` turn
  the arm's joints, each steadily from where it is to its angle over the
  request's time, ideally
  ([0003](0003-ideal-motion-no-physics-engine.md)), and are answered
  straight away. The chassis and the other joints carry on meanwhile.
- The arm starts standing up, at 0°, 90° and 0°, and does again when a
  program starts, unless Keep position
  ([0021](0021-keep-position-box-in-the-view.md)) is ticked: the robot's
  stays where it was left, so it has no start of its own.
- Until a robot test shows otherwise, a joint turned again partway goes
  on from where it is, and `stop_all_servos`, which the SDK also sends
  when a program ends, leaves the joints turning.
- The arm is only drawn: it passes through walls, things, the floor and
  the robot, and the robot is blocked where the mecanum is.
- On the mecanum, the joints' requests are skipped, with a warning that
  says how to choose the engineering vehicle.
- The clamp picks props up: see
  [0034](0034-the-clamp-holds-the-prop-its-jaws-close-on.md).
- The arm's other requests get default answers and skipped-call
  warnings (invariant: every-request-answered) until a robot test shows
  what they do, and the arm's devices join the list of devices once a
  robot lists them.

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
  a mecanum program would turn into an engineering vehicle mid-run.
- An arm on every mecanum: the mecanum has none, and would answer
  `getDeviceModel` with the wrong name.
- A module of its own for the engineering vehicle's chassis: it would
  copy the mecanum's, which the SDK drives it as.
- Guessing at the arm's reset or `mechanical_move_axis`:
  students would tune programs to a guess.
- Ending the joints' turns at `stop_all_servos`: a program that ends with
  an arm movement, which returns straight away, would hardly move it.
- Blocking the robot by the arm: the arena blocks a flat outline the
  same at every height, so an arm held above a box would be stopped by
  it.

## Consequences

- A student with an engineering vehicle chooses it in the view, sees
  its shape, drives it as on the robot and turns its arm's joints.
  Programs that use the rest of the arm run, and the view says which
  calls were skipped.
- The arm is drawn in the 3D view and the garage, whose camera stands
  further off for a taller robot, and a look's name floats above it. It
  isn't in the robot's camera picture, even lowered in front of the
  camera, where the robot's would be.
- Lowered all the way, the arm is drawn through the floor, and level, it
  reaches about 16 cm past the robot's front.
- `getDeviceModel`'s `engineer` rests on the SDK's code until a robot's
  answer is recorded.
- The simulator always starts as the mecanum: a student with an
  engineering vehicle chooses it again after each start.
- A program running when the model changes keeps the model the SDK
  read, which it reads once; it drives the same either way, as the SDK
  sends the mecanum's requests for both.

## Revisit if

- A robot test shows what the arm's other requests do, or that a joint
  turned again or a program ending does something else.
- An engineering vehicle answers `getDeviceModel` with another name.
- Students miss the arm being blocked, or showing in the camera's view.
- Students with an engineering vehicle find choosing it after each start
  a chore.
