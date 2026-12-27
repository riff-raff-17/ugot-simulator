# 0045: A model just loaded waits to answer only when none was loaded

Status: Accepted

Supersedes [0030](0030-a-model-just-loaded-is-ready-as-late-as-the-robots.md),
and restates the parts of it that stand.

## Context

On the robot, a model just loaded can answer as one not loaded, code
1006, for a while, and the SDK's `get_*` methods return their empty
result meanwhile. 0030 took this to depend on whether the load was the
program's first: 1.6 s for that one, 0.25 s for the others. Later loads
of the pose model then took 1.5 s.

A test that timed loads by what came before them found it's whether any
model was loaded already (see
[Robot behaviour](../robot-behaviour.md#vision)):

- With none loaded, the model mostly answers 0.5 to 1.7 s later.
- In another model's place, it answers as soon as the load does, after
  about 0.15 s, however long the other had gone unread.
- Straight after every model is released, it's either: 12 of 14 loads
  answered at once, and 2 took 1.4 s.

## Decision

- A model loaded while another is loaded answers as soon as its load
  has been answered.
- Models loaded while none is answer as not loaded for the longest the
  robot has taken, whether the load is a program's first or follows a
  release, however soon. A model that then takes their place is ready
  no sooner than they would have been.
- Loading takes the robot's median time to answer.
- Models the simulator doesn't simulate wait too, before their skipped
  call warnings.
- The switch that turns
  [0027](0027-vision-answers-as-late-as-the-robots.md)'s answer times off
  turns this off too, so the test suite's models are ready at once.
- The examples wait longer than the longest wait.

## Alternatives rejected

- The longest wait for every load: programs that switch models would
  read nothing for 1.8 s that the robot answers in.
- Keeping 0030's two waits: a program that releases its models and loads
  others works in the simulator, and now and then reads nothing on the
  robot; and one that switches without releasing reads nothing for
  0.25 s, where the robot answers.
- Answering at once straight after a release, as the robot mostly does:
  a program that reads too early would work in the simulator and fail
  on the robot now and then. Programs should be written for the longest.
- The robot's median wait: the same.

## Consequences

- A program that switches models with `load_models` alone can read the
  new one straight away; one that calls `release_models` first has to
  wait, though the robot is often quicker.
- A first load is often ready sooner on the robot than here.

## Revisit if

- Robot software updates change load times.
- A load on the robot takes longer than the simulator waits, or a model
  loaded in another's place answers as not loaded.
