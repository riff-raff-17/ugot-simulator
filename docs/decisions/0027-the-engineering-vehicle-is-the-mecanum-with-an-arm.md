# 0027: The engineering vehicle is the mecanum with an arm, chosen in the view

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

What the arm does on the robot isn't known yet: which devices it lists,
which way each joint turns, where it starts, whether its requests wait
for the move, and what a reset does. Nothing is built on a guess
(CONTRIBUTING.md › Robot tests).

## Decision

- The simulator starts as the mecanum. The view's Model list, under
  Robot, makes it the engineering vehicle, or the mecanum again, while
  the simulator runs, from a page on this computer only, as Keep position
  ([0021](0021-keep-position-box-in-the-view.md)) is (invariant:
  edits-from-this-computer). The robot stays where it is, and every
  page draws it again, with the `arena` event.
- It drives, senses and sees as the mecanum does, with the mecanum's
  outline, sensors, camera and list of devices, and answers
  `getDeviceModel` with `engineer`, the name the SDK checks for.
- The view draws the arm from simple shapes (ADR-0005), standing up as
  in the photos its sizes are read off, scaled by the wheels' measured
  size, until the sizes are measured. In that pose it stays inside the
  robot's outline, so the robot is blocked where the mecanum is.
- The arm doesn't move yet. Its requests and the clamp's get default
  answers and skipped-call warnings (invariant: every-request-answered)
  until a robot test shows what they do, and the arm's devices join the
  list of devices once a robot lists them.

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
- Moving the arm now, by guessing its joints: students would tune
  programs to a guess.

## Consequences

- A student with an engineering vehicle chooses it in the view, sees
  its shape, and drives it as on the robot. Programs that use the arm run, but the arm stays still,
  and the view says which calls were skipped.
- The arm is drawn in the 3D view and the garage, whose camera stands
  further off for a taller robot, and a look's name floats above it. It
  isn't in the robot's camera picture: the view hides the robot to draw
  that, and in this pose the arm is above the camera's view anyway.
- `getDeviceModel`'s `engineer` rests on the SDK's code until a robot's
  answer is recorded.
- The simulator always starts as the mecanum: a student with an
  engineering vehicle chooses it again after each start.
- A program running when the model changes keeps the model the SDK
  read, which it reads once; it drives the same either way, as the SDK
  sends the mecanum's requests for both.

## Revisit if

- A robot test shows how the arm moves: a new record moves it.
- An engineering vehicle answers `getDeviceModel` with another name.
- The arm, moving, reaches past the outline or into the camera's view.
- Students with an engineering vehicle find choosing it after each start
  a chore.
