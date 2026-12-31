# Arena files

An arena file describes an arena for the simulator: its size, where the
robot starts, and the boxes, props, tracks, cards and stars in it. Start the
simulator with it:

```
ugot-sim --arena my-arena.json
```

The simulator reads the file when it starts. After changing the file
by hand, choose it in the view, or click Read again there if it's in
use, or start the simulator again. If something in the file isn't right, the simulator says what
and where, and doesn't start.

Examples to start from:
[obstacle-course.json](../examples/arenas/obstacle-course.json), and
[star-maze.json](../examples/arenas/star-maze.json), a maze with stars
to collect.

## Designing arenas in your browser

In the view, click **Edit**, beside the arena's name, to draw boxes,
walls, props, cards, tracks and stars from above, and to move the robot's
start; the panel lists anything the simulator can't use. Each card's
picture and name are shown behind it, or its name alone if you untick
**Card pictures**; choose a face, hand or body card and click its
picture in the panel to see all it can show.
**Save** writes the arena file in use, and **Save as…** a new one.
Either way, the simulator uses the arena at once, with the robot back
at its start. Save doesn't write over a file that has changed since you
started editing it, by hand or from another page: save as a new file
instead.

The view lists the arena files in the arena folder: the folder of the
file you started the simulator with, or else the folder you started it
in. Choose one to use it, with the robot back at its start. **Delete…**
deletes the one in use: a deleted file is gone, not in the bin.
**Default** is the arena the simulator comes with.

Only the computer the simulator runs on can edit, use or delete
arenas. A file the view saves is laid out as the example is, so a file
you wrote by hand loses its spacing, but not what it says.

## Where things are

Everything is measured in centimetres from the arena's bottom-left
corner, seen from above: `x_cm` to the right, `y_cm` up. A direction
is in degrees: 0 points up (towards +y), and larger angles turn left,
so 90 points left, 180 down and 270 right.

## The file

A file is JSON: names and text in double quotes, a comma between two
things but not after the last, no name twice in the same `{ }`, and no
comments.

```json
{
  "width_cm": 200,
  "depth_cm": 150,
  "start": { "x_cm": 30, "y_cm": 25, "heading_deg": 0 },
  "obstacles": [],
  "props": [],
  "tracks": [],
  "cards": [],
  "stars": []
}
```

| Name | What it is |
| --- | --- |
| `width_cm`, `depth_cm` | The floor's size, along x and along y: up to 1000 each. |
| `wall_height_cm` | How high the walls are: up to 1000. If left out, 15. |
| `start` | Where the robot's centre starts, and the direction it faces, `heading_deg`. If `heading_deg` is left out, 0. |
| `obstacles`, `props`, `tracks`, `cards`, `stars` | Lists of what's in the arena, below. Any can be left out. |

### Obstacles

A box, its sides along the walls:

```json
{ "x_cm": 100, "y_cm": 130, "width_cm": 30, "depth_cm": 20, "height_cm": 20 }
```

`x_cm` and `y_cm` are its centre; `width_cm` is its size along x, and
`depth_cm` along y. `height_cm` can be up to 1000.

A wall drawn in the view is a box too, 2 cm thick. Where walls meet, the
view makes one longer or shorter, or splits it in two where they cross,
so they touch without overlapping.

### Props

A ball or a cube, which colour recognition sees:

```json
{ "shape": "ball", "colour": "red", "x_cm": 130, "y_cm": 40 }
```

`shape` is `"ball"` or `"cube"`. `colour` is `"red"`, `"orange"`,
`"yellow"`, `"green"`, `"blue"` or `"purple"`. `size_cm`, a ball's
diameter or a cube's side, can be left out: a ball is 4 cm, and a cube
5 cm, as the robot was tested with.

For the Engineer to pick one up by driving up to it and lowering its arm,
leave about 6 cm between it and a wall or box behind it.

### Tracks

Black tape on the floor, which line following follows: straight pieces
from each point to the next.

```json
{ "points": [[30, 10], [30, 60], { "centre": [60, 60], "turn_deg": -90 }, [100, 90]] }
```

A point is `[x, y]`. A curve, such as the third point above, goes on
from the point before it, round `centre`, and turns `turn_deg`: left
(anticlockwise) when it's more than 0, right when less. Up to 360 either
way. It's drawn as short straight pieces, and ends at a point rounded to
0.01 cm; the next point carries on from there.

Tracks meet only at a point each of them lists, exactly. That point is
a junction when 3 pieces of track leave it (a Y or a T) or 4 (a
crossroad); line following reports it. Tracks may not cross or touch
anywhere else, and no more than 4 pieces may leave a point. A track
whose last point is its first goes round a loop.

### Cards

A card standing on the floor, with an AprilTag, a drawn face, a drawn
hand, a drawn person or text printed on it:

```json
{ "tag_id": 0, "x_cm": 50, "y_cm": 148, "facing_deg": 180 }
{ "face": "A", "x_cm": 150, "y_cm": 148, "facing_deg": 180, "emotion": "happy" }
{ "hand": "palm", "x_cm": 250, "y_cm": 148, "facing_deg": 180 }
{ "body": "right arm up", "x_cm": 200, "y_cm": 148, "facing_deg": 180 }
{ "text": ["Turn left", "at 3"], "x_cm": 100, "y_cm": 148, "facing_deg": 180 }
```

`x_cm` and `y_cm` are the card's middle, on the floor. `facing_deg` is
the direction its face looks, one of 0, 90, 180 or 270: a card against
the top wall looks down, 180. The card is 0.3 cm thick, so against a
wall its middle is 0.15 cm from it. A card has one of `tag_id`,
`face`, `hand`, `body` or `text`:

- `tag_id` is an AprilTag's ID, from 0 to 9, which AprilTag recognition
  sees. `tag_cm`, the side of the tag's black square, can be left out:
  it's 10 cm. The card is a quarter wider than that, for its white
  border.
- `face` is one of four drawn people, `"A"` to `"D"`, which face
  recognition and face attributes see. `emotion` is
  `"happy"`, `"calm"`, `"surprised"` or `"angry"`, and `mask` is
  `"none"`, `"worn"` or `"under the nose"`; left out, they're `"calm"`
  and `"none"`. As on the robot, `get_face_characteristic_total_info`
  calls `"none"` `Mask not worn properly`, and `"under the nose"`
  `No mask`. `face_cm`, the face's width from ear to ear, can be left
  out: it's 5 cm, which the robot finds from about 12 to 30 cm, and a
  larger one from farther. The card is square, 1.6 times that.
- `hand` is the gesture a life-size hand makes, which gesture
  recognition sees, named as it names them: `"stone"`, `"scissor"`,
  `"palm"`, `"ok"`, `"good"` (thumbs up), `"chaping"` (thumbs down),
  `"1"`, `"3"`, `"4"`, `"6"`, `"7"`, `"8"`, or `"heart_two"`, two hands
  making a heart. The card is 25 cm square, and is found from about
  35 cm to at least 1 m, but `"6"` only to about 80 cm. As on the robot,
  `get_gesture_result` names only the first five, as `Stone`,
  `Scissors`, `Cloth`, `OK` and `Likes`, and returns `''` for the rest.
- `body` is how a drawn person, seen head to feet, stands, which pose
  recognition sees: `"standing"`, `"arms up"`, `"arms out"`,
  `"left arm up"`, `"right arm up"`, `"left arm out"`,
  `"right arm out"` or `"squatting"`. Left and right are the person's
  own, so the left arm is on the right as you look at the card.
  `body_cm`, the person's height standing, can be left out: it's 30 cm,
  which the robot sees whole from about 50 cm, or 60 cm with an arm up,
  and finds up to about 1.4 m. A joint outside the picture reads `0, 0`.
  The card is square, a third taller than the person.
- `text` is 1 to 3 lines, top first, which text recognition reads,
  bottom line first, as on the robot: the card above reads as
  `at 3,Turn left`. Each is up to 20 letters A to Z or a to z, digits and
  spaces, with no space at either end. `text_cm`, the height of its
  capitals, can be left out: it's 1.3 cm, which the robot reads from up
  to about 50 cm. The card is as wide as its longest line and as tall as
  its lines, with a margin round them.

### Stars

A round marker on the floor, which the robot collects by driving over
it:

```json
{ "x_cm": 125, "y_cm": 25, "size_cm": 6 }
```

`x_cm` and `y_cm` are its centre. `size_cm`, how far it is across, can be
left out: it's 6 cm, and can be up to 20.

A star is collected once all of it is under the robot, which is 21 cm
wide. So the larger the star, the more exactly the robot has to drive:

| Star | How far off its middle the robot can pass |
| --- | --- |
| 3 cm | 9 cm |
| 6 cm | 7.5 cm |
| 16 cm | 2.5 cm |

The view counts the stars collected, and once the robot has them all,
shows how long it took since the simulation started again. Programs
can't sense stars, and they aren't in the robot's camera picture: for
something to find with the camera, put a prop beside one. Version 0.16.0
and earlier can't read a file with stars in it.

In a maze, make the ways through at least 45 cm wide: the robot needs
about 36 cm to turn on the spot.

## What the simulator checks

Besides each name and value above, the simulator checks that:

- every size is more than 0;
- there are at most 255 props, 255 cards and 255 stars;
- obstacles, props and cards are inside the walls, and don't overlap
  each other (touching is fine);
- stars are inside the walls, and don't overlap an obstacle, a prop, a
  card or each other; they can lie on a track;
- every track's points are inside the walls, and tracks meet as above;
- the robot, at its start, doesn't overlap a wall or anything in the
  arena.

It names a thing by its place in its list, as the editor does: Card 2 is
the second of `cards`, and Box 2 the second of `obstacles`, or Wall 2 if
it's 2 cm thick, as walls drawn in the view are.
