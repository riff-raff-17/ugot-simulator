# 0018: AprilTag recognition reports tags that show whole

Status: Accepted

## Context

AprilTag recognition reports each tag the camera sees: its ID, its box
and centre in the picture's pixels, its bearings, its distance and its
pose (see [Robot behaviour](../robot-behaviour.md#camera)). The robot
finds tags in its picture, with a detector whose settings aren't known.
It reported none with any part hidden, nor one near the picture's
sides. In the simulator, tags are printed on cards, the arena's first
upright objects with a picture on them. The camera's pictures are drawn
in Python ([0015](0015-camera-pictures-drawn-in-python.md)), and colour
recognition and line following answer from a picture of their own
([0016](0016-colour-recognition-measures-props-from-a-picture.md),
[0017](0017-line-following-measures-tracks-from-a-picture.md)).

## Decision

- Cards stand on the floor, facing along a wall, each with a tag36h11
  tag and a white border a cell wide. The tag's cells are drawn as flat
  polygons, not a texture, so far-to-near drawing (0022) holds.
- A tag is reported when its black square shows whole: its face towards
  the lens, all of it in the picture, and nothing in front of any of
  it. The simulator draws the arena's boxes, props and cards a second
  time, far to near, with each tag's square in a value of its own, and
  compares how many pixels each fills with its square drawn alone. It
  must also be large enough, turned little enough, and far enough from
  the picture's sides, from where the robot stopped seeing one
  ([AprilTag recognition](../robot-behaviour.md#apriltag-recognition)).
- Its fields are worked out from where the tag is: the box from its
  black square's corners, the centre from its middle, the bearings from
  the centre through the camera's calibration, the distances from the
  lens to its middle, scaled for 5, 7 and 10 cm tags, and the pose
  angles in the robot's convention.
- Tags are listed largest first, as the robot's were. There are no QR
  codes, so the QR methods find none.

## Alternatives rejected

- Boxes from the pixels that show, as colour recognition's: a tag partly
  hidden isn't reported, so where it shows is where it is, and the
  exact projection gives the centre as the robot does, not rounded to a
  pixel.
- Decoding tags from the drawn picture, as the robot does: it needs an
  AprilTag library students don't have, and the robot's detector
  settings aren't known.
- Cards at any angle: far-to-near drawing (0022), and the arena's
  collision and distance code, take sides along the walls; turning the
  robot gives every angle to a card.
- Drawing the tag as a texture: polygons for its cells are exact, and
  cheap.

## Consequences

- The robot's lens, and its camera pointing about 2.5° left, aren't
  copied, so near the picture's sides the robot's boxes run narrower
  than the simulator's.
- Each answer draws a second picture only when a card's tag is whole in
  the picture: about 1 ms.
- Picture cards are cards too, with another picture on them, as a
  texture
  ([0032](0032-hands-make-the-robots-gestures-with-limits-by-gesture.md)).

## Revisit if

- Arenas students design need cards at any angle, or lying flat.
- Picture cards need textures, as 0022's Revisit if names.
- Students' programs need tags the robot can read when partly hidden.
