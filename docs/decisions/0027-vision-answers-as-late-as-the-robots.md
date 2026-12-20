# 0027: Vision answers and pictures come as late as the robot's

Status: Accepted

## Context

The simulator answered a vision inference or a picture in a few
milliseconds. The robot, over Wi-Fi, takes about 0.2 s for AprilTag,
0.1 s for colour, 0.06 s for a line and 0.02 s for a picture
([Robot behaviour](../robot-behaviour.md#camera)). So a program
polling in a loop steered hundreds of times a second in the simulator
and about 5 to 15 on the robot, never saw a stale reading, and kept a
CPU core busy.

The robot spends a model's time on every answer. A read 1 s after the
last one takes as long as one straight after, so it doesn't just wait
out what's left of that time since its last answer.

[0022](0022-the-view-draws-the-robots-camera-picture.md) keeps the
camera ideal: no noise, blur, distortion or exposure. It says nothing
about timing.

## Decision

- Each picture, and each answer of a simulated model, is worked out
  from the arena when its request comes, and sent that model's time
  after the request came. The time is fixed at the robot's median for
  reads 0.05 to 1 s apart, to the nearest 10 ms.
- Answers that run no model come at once: a model not loaded, the line
  model before its line type is set, and models not simulated.
- Requests that arrive together are each answered in their own time;
  none waits for another.
- The fake robot paces its answers unless told not to. The test
  suite's fixture tells it not to; students get no switch.
- 0022 stands. Its ideal camera still holds, and timing is new.

## Alternatives rejected

- Holding an answer only until the model's time since its last answer
  has passed (#67's first proposal): the robot's reads after a pause
  took as long as back-to-back ones.
- Copying the spread, or the slower reads after seconds of idling: it
  matters only to a program that waits seconds between reads, and the
  spread is small.
- Copying the robot's failure when two requests for one model come at
  once: vision then fails until the robot is restarted, which no
  program should be taught to expect, and it was seen once.
- Setting the times to 0 from the tests: the tests would run altered
  code.
- A command-line flag or environment variable to turn it off: students
  have no reason to.

## Consequences

- A program polling vision steers about as often as on the robot, and
  its readings are as old.
- The suite runs unpaced, so only one test checks the times.
- The times come from one Mac on one Wi-Fi network. Students on other
  networks see other times on their robots.

## Revisit if

- Students find vision programs that work on the robot too slow in the
  simulator, or the reverse.
- Robot software updates change the times.
