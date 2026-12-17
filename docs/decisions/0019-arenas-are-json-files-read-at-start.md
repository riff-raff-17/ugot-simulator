# 0019: Arenas are JSON files, read when the simulator starts

Status: Superseded by 0020

## Context

Students and teachers are to design arenas of their own (a design goal
in [ARCHITECTURE.md](../../ARCHITECTURE.md#design-goals)), in the end by
dragging and drawing in the view, a larger piece of work. Until then the
simulator has one arena, `default_arena` in `arena.py`, built in Python.
An arena is plain data there: a floor, walls, obstacles, props, tracks
and cards, which the camera, vision, the distance sensor and the view
all read from `Arena`. Each has rules the rest relies on: boxes and
cards' footprints sit along the walls and don't overlap, which the
camera's far-to-near drawing needs
([0015](0015-camera-pictures-drawn-in-python.md)), and tracks meet only
at points they share
([0017](0017-line-following-measures-tracks-from-a-picture.md)).
Students run the simulator on macOS and Windows, installed with pip.

## Decision

- An arena is a JSON file, which `ugot-sim --arena FILE` reads when
  the simulator starts; to use a changed file, the simulator is started
  again. The format is [Arena files](../arenas.md), for students and
  teachers; `arena_file.py` reads it.
- Its names are those `arena.py` gives the same things, which the
  `arena` event sends the view, so each has one spelling everywhere.
  Values the robot was tested with, such as a ball's size, can be left
  out.
- A track's points can include curves, a centre and a turn, drawn as
  short straight pieces as the default arena's are, their points
  rounded to 0.01 cm so another track can give the end to share it.
- What the simulator can't simulate as it should is refused, with
  every problem listed in a student's terms: `Arena.problems`, which
  the default arena is held to as well. So a file keeps to what the
  default arena does: boxes and cards along the walls, nothing
  overlapping, tracks meeting only at points they list, and sides of
  at most `MAX_SIDE_CM`, beyond which the camera's pictures and the
  view's mat grow too costly.
- A card has `tag_id` for its tag. A picture card would have a field
  of its own in its place, so files written now still load.
- The editor, when it comes, writes and reads the same format.

## Alternatives rejected

- TOML: the standard library reads it, and it allows comments, but
  neither Python's nor JavaScript's writes it, and an editor's save
  would drop the comments anyway.
- A Python file that builds an `Arena`: `arena.py`'s classes would
  become an interface students' files depend on, and loading an arena
  would run its code.
- YAML: a dependency, and indentation that's easy to get wrong.
- The editor first, with no file: designs still need saving and
  sharing, and the checks, so the file comes first either way, and
  arrives sooner on its own.
- Reading the file again each time a program starts, as the
  simulation starts again
  ([0013](0013-a-program-starting-starts-the-simulation-again.md)):
  the view gets the arena once for each connection, so a changed one
  needs a change there too. Left for the editor, which needs it.

## Consequences

- A file can't hold comments. The guide stands in for them.
- A student writing a file by hand meets JSON's commas; the simulator
  names the line and says what's likely wrong.
- A file that crosses tracks or overlaps boxes, which the simulator
  would draw or follow wrongly, doesn't load, where the default arena's
  Python could build one.
- Adding a field is safe for files already written; renaming or
  removing one breaks them.

## Revisit if

- The editor is built: it changes the arena while the simulator runs.
- Arenas students design need rotated boxes, cards at any angle or
  lying flat, or tracks that cross anywhere (the Revisit if of 0015,
  0017 and 0018).
- Students need arenas larger than `MAX_SIDE_CM`.
