# 0020: Arenas are designed in the view, and the simulator checks, saves and uses them

Status: Superseded by 0023

Supersedes [0008](0008-view-state-by-server-sent-events.md) and
[0019](0019-arenas-are-json-files-read-at-start.md), and restates the
parts of them that stand.

## Context

Students and teachers are to design arenas by dragging and drawing in
the view (a design goal in [ARCHITECTURE.md](../../ARCHITECTURE.md#design-goals)).
Arena files came first (0019): JSON, checked by `Arena.problems` in a
student's terms, read when the simulator starts. The view only read:
one stream of server-sent events, with the arena once for each
connection (0008). Both records left the editor's needs to it: 0008's
Revisit if, a page that sends commands; 0019's, an editor that changes
the arena while the simulator runs.

A student designs an arena to run programs in, and changes it between
runs. The view is opened in a browser, VS Code's Integrated Browser, or
a notebook's frame, in VS Code or Jupyter. `--host 0.0.0.0` lets other
computers connect, to watch and to run programs, which already lets
them drive the robot and start the simulation again (0013).
`Arena.problems` takes about 1 ms for the default arena, and 0.3 s for
one at the limits (255 props and cards, 100 boxes, 960 pieces of
track).

## Decision

- The view has an editing mode, from above, that edits the arena in
  its file's form ([Arena files](../arenas.md)), so a curve stays a
  curve.
- As the arena changes, the page sends it to the view server to check.
  The server answers with what `arena_from_json` refuses,
  `Arena.problems`, and whether the robot's start is clear, and with
  the arena as the `arena` event sends it, curves made into points,
  which the editor draws. One check at a time; the newest change goes
  next. The rules stay in Python alone.
- Saving sends it again: the server checks it, writes the file, and
  the simulation takes the arena and starts again, as when a program
  starts (0013). Every page gets the new arena. Only an arena with no
  problems is saved.
- Arena files are kept in the arena folder: the `--arena` file's, or
  the folder the simulator was started in. The view lists the arena
  files there and the default arena, and has the simulator use
  one, or deletes a file, once the student says so. A save writes the
  file in use, or a new file in that folder, never over another, and
  the terminal prints the command that starts with it. Using a file, or
  deleting the one in use, starts the simulation again; deleting it
  goes back to the default arena, which can't be deleted.
- The server lists, checks, saves, uses or deletes arena files only for
  a page it served, on the computer it runs on (invariant:
  edits-from-this-computer). From another computer, under
  `--host 0.0.0.0`, the view only watches.
- What stands of 0008: the view server is the standard library's
  `ThreadingHTTPServer`, on port 8050 at the fake robot's address.
  Each page holds one `/state` stream of server-sent events: the arena,
  and again each time one is saved; every warning; and the state every
  0.05 s. The page draws the robot 0.1 s behind the newest state,
  between the two states either side of that moment.
- What stands of 0019:
  - An arena is a JSON file, which `ugot-sim --arena FILE` reads when
    the simulator starts. A file changed other than by the editor is
    used when it's chosen in the view again, or the simulator starts
    again. The format is
    [Arena files](../arenas.md); `arena_file.py` reads it.
  - Its names are those `arena.py` gives the same things, which the
    `arena` event sends. Values the robot was tested with can be left
    out.
  - A track's points can include curves, a centre and a turn, drawn as
    short straight pieces, their points rounded to 0.01 cm so another
    track can give the end to share it.
  - What the simulator can't simulate as it should is refused, with
    every problem listed: `Arena.problems`, which the default arena is
    held to as well. Boxes and cards stand along the walls, nothing
    overlaps, tracks meet only at points they list, and sides are at
    most `MAX_SIDE_CM`.
  - A card has `tag_id` for its tag. A picture card would have a field
    of its own in its place.

## Alternatives rejected

- A file the page downloads, with the simulator started again with it:
  for each change, Ctrl+C, finding the file in Downloads and typing its
  path, spaces and all on Windows. The checks would still need the
  server, or a copy in JavaScript.
- Checking in JavaScript: a second copy of `Arena.problems`, and of how
  a curve becomes points, to keep in step with Python's, as the
  camera's colours already are (0015).
- Using each change as it's made, with no save: the robot goes back to
  its start at every drag, and a half-made arena has problems.
- Changes from any computer: under `--host 0.0.0.0`, anyone on the
  school's network could write over a student's file, and any web page
  the student opens could try to.
- A WebSocket for the page's requests: two kinds of request, each
  answered once, which `fetch` sends as plain HTTP.
- A file picker for opening files: untried in the Integrated Browser and
  notebook frames, and a file it opens may be one the simulator can't
  save back to. The arena folder's list needs none.

## Consequences

- The view no longer only reads. A save puts the robot under a running
  program back at the new start, its moves ended.
- The view server writes and deletes files: only arena files in the
  arena folder; it writes only arenas the checks pass, and the view
  deletes one only once the student has said so.
- A file deleted from the view is gone, not in the computer's bin.
- An arena file outside the arena folder is used with `--arena`.
- A save writes the file in the editor's layout: a hand-written file
  loses its spacing and the order of its names, though nothing it says.
- An arena with problems can't be saved; it's kept only while its page
  is open.
- Problems show one round trip after a change: milliseconds, up to
  about 0.3 s for an arena at the limits.
- Under `--host 0.0.0.0`, a computer that watches can't edit, even a
  teacher's.

## Revisit if

- Students need to design arenas on another computer than the
  simulator's, such as a teacher's screen.
- Checks on the arenas students make take long enough that problems
  lag behind a drag.
- Several programs or robots run at once.
- Students lose arena files they delete from the view: moving them to
  the bin instead takes a dependency, or code for each system.
- Arenas need rotated boxes, cards at any angle or lying flat, or
  tracks that cross anywhere (0019's).
- Students need arenas larger than `MAX_SIDE_CM` (0019's).
