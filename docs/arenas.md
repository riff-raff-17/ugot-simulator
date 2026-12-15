# Arena files

An arena file describes an arena for the simulator: its size, where the
robot starts, and the boxes, props, tracks and cards in it. Start the
simulator with it:

```
ugot-sim --arena my-arena.json
```

The simulator reads the file when it starts. After changing the file,
stop the simulator with Ctrl+C and start it again. If something in the
file isn't right, the simulator says what and where, and doesn't start.

An example to start from:
[obstacle-course.json](../examples/arenas/obstacle-course.json).

## Where things are

Everything is measured in centimetres from the arena's bottom-left
corner, seen from above: `x_cm` to the right, `y_cm` up. A direction
is in degrees: 0 points up (towards +y), and larger angles turn left,
so 90 points left, 180 down and 270 right.

## The file

A file is JSON: names and text in double quotes, a comma between two
things but not after the last, and no comments.

```json
{
  "width_cm": 200,
  "depth_cm": 150,
  "start": { "x_cm": 30, "y_cm": 25, "heading_deg": 0 },
  "obstacles": [],
  "props": [],
  "tracks": [],
  "cards": []
}
```

| Name | What it is |
| --- | --- |
| `width_cm`, `depth_cm` | The floor's size, along x and along y: up to 1000 each. |
| `wall_height_cm` | How high the walls are. If left out, 15. |
| `start` | Where the robot's centre starts, and the direction it faces, `heading_deg`. If `heading_deg` is left out, 0. |
| `obstacles`, `props`, `tracks`, `cards` | Lists of what's in the arena, below. Any can be left out. |

### Obstacles

A box, its sides along the walls:

```json
{ "x_cm": 100, "y_cm": 130, "width_cm": 30, "depth_cm": 20, "height_cm": 20 }
```

`x_cm` and `y_cm` are its centre; `width_cm` is its size along x, and
`depth_cm` along y.

### Props

A ball or a cube, which colour recognition sees:

```json
{ "shape": "ball", "colour": "red", "x_cm": 130, "y_cm": 40 }
```

`shape` is `"ball"` or `"cube"`. `colour` is `"red"`, `"orange"`,
`"yellow"`, `"green"`, `"blue"` or `"purple"`. `size_cm`, a ball's
diameter or a cube's side, can be left out: a ball is 4 cm, and a cube
5 cm, as the robot was tested with.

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

A card standing on the floor with an AprilTag printed on it, which
AprilTag recognition sees:

```json
{ "tag_id": 0, "x_cm": 50, "y_cm": 148, "facing_deg": 180 }
```

`tag_id` is the tag's ID, from 0 to 9. `x_cm` and `y_cm` are the card's
middle, on the floor. `facing_deg` is the direction its face looks, one
of 0, 90, 180 or 270: a card against the top wall looks down, 180. The
card is 0.3 cm thick, so against a wall its middle is 0.15 cm from it.
`tag_cm`, the side of the tag's black square, can be left out: it's
10 cm. The card is a quarter wider than that, for its white border.

## What the simulator checks

Besides each name and value above, the simulator checks that:

- every size is more than 0;
- there are at most 255 props, and at most 255 cards;
- obstacles, props and cards are inside the walls, and don't overlap
  each other (touching is fine);
- every track's points are inside the walls, and tracks meet as above;
- the robot, at its start, doesn't overlap a wall or anything in the
  arena.
