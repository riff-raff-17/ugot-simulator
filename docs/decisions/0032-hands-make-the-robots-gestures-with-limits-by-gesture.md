# 0032: Faces, hands and text are cards reported whole; hands make the robot's thirteen gestures, with limits by gesture

Status: Accepted

Supersedes [0028](0028-faces-hands-and-text-are-cards-reported-whole.md),
and restates the parts of it that stand.

## Context

Face, face attribute, gesture and text recognition find faces, hands
and writing in the robot's picture (see
[Robot behaviour](../robot-behaviour.md#camera)). Students try them
with faces, hands and printed words held up to the camera, which the
simulator has nothing to stand for. Tag cards
([0018](0018-apriltag-recognition-reports-tags-that-show-whole.md))
are upright cards whose answers are worked out from where the tag is,
not from the picture. The view and programs' pictures are drawn
separately, each arena object twice
([0022](0022-the-view-draws-the-robots-camera-picture.md)).

0028 gave hands the nine gestures the robot was first seen to name.
The UGOT app's gesture chart lists five more; on the robot, four of
them answered: a heart made with both hands, as one answer for the two,
and 6, 7 and 8. It doesn't know 9. 6, 7 and 8 weren't found turned
30°, and 6 not as far as the others
([Robot behaviour](../robot-behaviour.md#gestures)).

## Decision

- A card shows an AprilTag, as now, or a face, a hand or text. Every
  card stands as tag cards do; arena files keep today's tag cards as
  they are.
  - A face is one of a few drawn people, each with a gender, an
    emotion (happy, calm, surprised or angry) and a mask (none, worn,
    or under the nose).
  - A hand makes one of the thirteen gestures the robot named, by its
    label: stone, scissor, palm, ok, good, chaping, 1, 3, 4, 6, 7, 8,
    or heart_two, two hands making a heart on one card.
  - Text is a few lines of Latin letters, digits and spaces, typed in
    the editor.
  - Faces and text have a size, as a tag card's tag has, by default
    the size the robot was tried with; hands are life-size, on cards
    of one size.
- The simulator draws each card's picture once, as an image, with
  Pillow. Programs' pictures paste it, warped to where the card shows,
  far to near. The view loads the same image from the view server, as
  a texture.
- A face, hand or text is reported when its box shows whole, checked
  as a tag's square is (0018). Its box must also be large enough, and
  the card turned little enough, for each kind of recognition, from
  where the robot stopped finding one. For hands, both limits are by
  gesture: how far by how long the open hand's box would show on the
  card, so it's a distance, the same for a fist as for an open hand.
- Answers are worked out from the card:
  - boxes from where the drawn face's or hands' box is;
  - gender from the drawn person, and emotion and mask from the card,
    in the robot's codes;
  - a hand's 21 key points from where its drawing puts them; a heart's
    second hand's as `keypoints_2`, the hand on the picture's right
    first, as the robot's mostly were;
  - a fixed confidence or score;
  - a face's name if its person is registered
    ([0029](0029-faces-registered-from-the-simulators-pictures.md)),
    `""` and 0 otherwise.
- Faces are listed largest first. Of several hand cards, only the
  largest is reported, a heart's by its box round both hands. Each line
  of text is an entry of its own, bottom line first; of lines at one
  height, the right one first.

## Alternatives rejected

- Running real face, hand and text models on the picture: the robot's
  aren't available, others answer differently, and students would
  have to install them.
- Drawing each picture twice, with Pillow and in the browser, as other
  objects are (0022): faces and hands drawn and kept alike in both, and
  text in the browser's fonts, which differ from Pillow's and between
  computers.
- Polygons, as for tags' cells: letters would need a font's outlines.
- Photos of real people and hands: whose they are, and their licences.
- Copying what the robot does with a partly hidden hand or text (a
  hand cut off, letters read as far as they show): it needs what
  shows of each finger and letter. Whole or nothing is what tags do.
- Two hands answered as one, with a box around both, as the robot
  sometimes did: no hand has that box, and it was seen in one setup.
  A heart is the exception, the robot's answer for it.
- A heart from two hand cards side by side: the simulator would have
  to pair cards, and the robot found a heart only with the hands
  touching.
- The chart's 9: the robot doesn't know it.
- 6 tipped, as the chart draws it: the robot found it upright too, more
  surely.
- 7 seen from in front: the robot was shown it from the side, as the
  chart draws it.
- One limit for every gesture: the robot found 6, 7 and 8 less turned,
  and 6 less far.
- Joining words on cards side by side into one entry, as the robot did
  once: with cards farther apart it didn't, and how close they must be
  wasn't measured.
- Hand cards of any size: a hand's size wasn't varied on the robot, so
  its limit at another size isn't known.

## Consequences

- A hand or text cut off or partly hidden isn't reported, where the
  robot reports what shows, sometimes as another gesture.
- Cards stand on the floor and the camera is low, so an upright hand
  shows whole only from about a third of a metre, where the robot found
  hands held up nearer.
- How far 7, 8 and a heart are found past 1 m, and the farthest 6 is
  found, are guesses between readings, as limits for other cards are.
- Whole bodies are cards too, reported joint by joint instead of whole
  ([0039](0039-bodies-are-cards-with-joints-reported-where-they-show.md)).
- Text answers have no partial words, no misreadings, no stray text
  from the background and no lines out of order.
- Programs' pictures get textures, so 0022's Revisit if about slow
  textures applies; the cost of pasting each card is to be measured.
- Face and text limits scale with a card's size, as tags' do. The
  robot found a face printed twice as big as far away as its box
  stayed 50 pixels across, as the smaller one's did; a word twice as
  big, at least as far as its capitals stayed 12 pixels high.

## Revisit if

- Students need partly hidden hands or text.
- Pasting cards makes pictures slow.
- The robot is seen to name a gesture not listed, or to find one
  farther or more turned than its limits.
