# 0039: Whole bodies are cards, reported joint by joint

Status: Accepted

## Context

Pose recognition finds people in the robot's picture and gives each
one's joints (see [Robot behaviour](../robot-behaviour.md#pose)).
Students stand in front of the camera, which the simulator has nothing
to stand for. Faces, hands and text are cards, reported only when they
show whole
([0032](0032-hands-make-the-robots-gestures-with-limits-by-gesture.md)).

The camera is 7.5 cm above the floor, so it sees a person 170 cm tall
whole only from 3.4 m, more than most arenas have. Nearer, the robot
still reports the joints it sees.

## Decision

- A card can also show a body: a drawn person, head to feet, facing the
  camera, in one of eight poses: standing, both arms up, both arms out,
  the left or the right arm up, the left or the right arm out, or
  squatting. Left and right are the person's own, as the robot's are.
- A body has a size, its height standing, by default 30 cm. Its card is
  square, a third larger.
- The picture is drawn from its joints, once, as the other cards' are
  (0032), so its points come from the drawing.
- A body is reported when at least 6 of its joints show: in the picture,
  with nothing in front. Then every joint in the picture is given where
  it is, hidden or not, and those outside it as -1. It must also be
  large enough, and the card turned little enough, from where the robot
  stopped finding a drawn one.
- Bodies are listed largest first, each with a score of 1.
- Body cards answer pose recognition alone, and other cards don't
  answer it.

## Alternatives rejected

- Whole or nothing, as other cards: the robot gives the joints it sees,
  and programs have to handle the missing ones. A body's joints are
  known one by one, where what shows of a hand or a letter isn't.
- Hidden joints as -1: the robot did that for ankles behind its own
  table's edge, but gave a place to every other joint hidden behind
  something.
- Life-size people: they'd need arenas 4 m long, and fill the view.
- A person who walks about or changes pose: a program's readings would
  depend on when it looked, and arenas have nothing that moves by
  itself.
- Copying what the robot gets wrong: joints outside the picture placed
  inside it, one person reported twice, and points that move between
  reads.
- Answering pose for face cards, as the robot did for a photo of a
  face: a program looking for people would find them in every arena with
  faces.

## Consequences

- A program that steers by a raised arm works in the simulator as it
  does with a person in front of the robot, but not with the card
  printed: the robot found a drawn person, but gave its raised arm as
  lowered.
- With the default size, a body standing shows whole from about 50 cm,
  and is found up to about 1.4 m.
- Near the card, programs get joints as 0, 0 from the SDK, as on the
  robot.

## Revisit if

- Students need bodies that move.
- The robot is seen to leave out most hidden joints.
