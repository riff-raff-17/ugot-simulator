# 0029: Faces are registered from the simulator's pictures, until it stops

Status: Accepted

## Context

`face_recognition_add_name` reads a picture, uploads it on port 7000,
and asks the robot to register the face in it under a name (see
[Robot behaviour](../robot-behaviour.md#camera)). Face recognition then
answers with that name. The robot keeps names until they're deleted.
The fake robot refuses uploads, so the SDK says the upload failed.
Faces are drawn people on cards
([0028](0028-faces-hands-and-text-are-cards-reported-whole.md)), so
nothing in the picture's bytes says who is in it.

## Decision

- The fake robot accepts uploads on port 7000 and answers as the robot
  does.
- It remembers which faces showed whole in each of the last few
  pictures it sent, by the JPEG's bytes. `extractionFeatureAndSave`
  registers the largest face in the uploaded picture. With none, or
  for a picture it didn't send, it answers as the robot does with no
  face.
- A name belongs to a drawn person. `getAllFace` lists the names, and
  `deleteFeature` removes one. A person registered under two names
  answers to the later one.
- Names last until the simulator stops. A program starting, or the
  arena changing, keeps them; each run of the simulator starts with
  none.

## Alternatives rejected

- Registering whoever shows when `extractionFeatureAndSave` comes:
  simpler, but it would register a face from a photo a student
  uploads.
- Marking each JPEG with the faces it shows: no memory needed, but the
  pictures would differ from the robot's.
- Keeping names in a file in the arena folder: another file in
  students' folders, and names left by someone else. Registering again
  takes seconds.

## Consequences

- Registering, naming and deleting work as on the robot within one
  run. Names registered on the robot aren't in the simulator.
- The SDK still writes `<name>.jpg` into its own folder, as it does
  with the robot.

## Revisit if

- Lessons register names in one session and use them in another.
