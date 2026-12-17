# 0023: Arenas are designed in the view, which other computers can watch alone

Status: Superseded by 0026

Supersedes [0020](0020-arenas-designed-in-the-view-saved-by-the-simulator.md),
and restates the parts of it that stand.

## Context

Students and teachers design arenas by dragging and drawing in the
view (a design goal in [ARCHITECTURE.md](../../ARCHITECTURE.md#design-goals)).
A student designs an arena to run programs in, and changes it between
runs. The view is opened in a browser, VS Code's Integrated Browser, or
a notebook's frame, in VS Code or Jupyter. `Arena.problems` takes about
1 ms for the default arena, and 0.3 s for one at the limits (255 props
and cards, 100 boxes, 960 pieces of track).

0020 put the view server at the fake robot's address. So the only way
to let another computer watch, such as a teacher's screen or a
classmate's, was `--host 0.0.0.0`, which opens the fake robot and the
picture port too: anyone on the network can then run a program on the
student's simulated robot, start the simulation again
([0021](0021-keep-position-box-in-the-view.md)), and send pictures to
port 7000. The edits the view server allows only from this computer
stay closed to them either way.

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
  starts (0021). Every page gets the new arena. Only an arena with no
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
  edits-from-this-computer). From another computer, the view only
  watches.
- The view server is the standard library's `ThreadingHTTPServer`, on
  port 8050 at the fake robot's address, or at every address with
  `ugot-sim --watch-from-network`, which leaves the fake robot and the
  picture port at `--host`. Each page holds one `/state` stream of
  server-sent events: the arena, and again each time one is saved;
  every warning; and the state every 0.05 s. The page draws the robot
  0.1 s behind the newest state, between the two states either side of
  that moment.
- Arena files:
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
  a curve becomes points, to keep in step with Python's.
- Using each change as it's made, with no save: the robot goes back to
  its start at every drag, and a half-made arena has problems.
- Changes from any computer: under `--host 0.0.0.0` or
  `--watch-from-network`, anyone on the school's network could write
  over a student's file, and any web page the student opens could try
  to.
- A WebSocket for the page's requests: two kinds of request, each
  answered once, which `fetch` sends as plain HTTP.
- A file picker for opening files: untried in the Integrated Browser and
  notebook frames, and a file it opens may be one the simulator can't
  save back to. The arena folder's list needs none.
- A forwarder on this computer (`socat`, a proxy) in front of the view,
  for watching without `--host 0.0.0.0`: the requests it passes on
  arrive from this computer, so every viewer could edit, use and delete
  arena files.
- `--view-host ADDRESS`, the view's own address: one more address for a
  student to know, where watching needs only on or off.
- The view at every address by default: anyone on the school's network
  could watch every student's simulator unasked.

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
- A computer that watches can't edit, even a teacher's.
- Under `--watch-from-network`, anyone on the network can watch: the
  arena, its file's name and the warnings, which name a skipped call's
  arguments, over plain HTTP.
- Nothing limits how many pages watch from other computers, or ends a
  connection that sends nothing, so anyone on the network can slow or
  stop the simulator with many; starting it again ends it. So can
  anyone under `--host 0.0.0.0`.
- The start message can't give the address other computers use: a
  computer with several networks, or a VPN, has more than one.
- With the firewall on, macOS and Windows ask the first time whether
  Python may accept connections. Denied, other computers can't watch,
  and the simulator can't tell.
- `--watch-from-network` with `--host 0.0.0.0` adds nothing.

## Revisit if

- Students need to design arenas on another computer than the
  simulator's, such as a teacher's screen.
- Checks on the arenas students make take long enough that problems
  lag behind a drag.
- Several programs or robots run at once.
- Students lose arena files they delete from the view: moving them to
  the bin instead takes a dependency, or code for each system.
- Arenas need rotated boxes, cards at any angle or lying flat, or
  tracks that cross anywhere.
- Students need arenas larger than `MAX_SIDE_CM`.
- Someone slows or stops a simulator by watching it from the network:
  a limit on connections from other computers, and a time limit on
  reading a request.
- Students can't find the address for other computers to watch at.
