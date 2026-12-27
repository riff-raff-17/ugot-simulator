# 0026: Arenas are designed in the view, which other computers can watch alone, within limits

Status: Accepted

Supersedes [0023](0023-other-computers-can-watch-the-view-alone.md),
and restates the parts of it that stand.

## Context

Students and teachers design arenas by dragging and drawing in the
view (a design goal in [ARCHITECTURE.md](../../ARCHITECTURE.md#design-goals)).
A student designs an arena to run programs in, and changes it between
runs. The view is opened in a browser, VS Code's Integrated Browser, or
a notebook's frame, in VS Code or Jupyter. The checks take about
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

0023 left the view server open to anyone who could reach it. The
standard library's server takes every connection, each with a thread
and an open file until it ends, and a connection that sends nothing
never does, so anyone on the network could slow or stop the simulator
with many. A browser opens at most 6 connections to one server, and a
page keeps one of them, its stream. macOS lets a process have 256 files
open unless it asks for more; and when more connections arrive at once
than wait to be taken, it resets some, from any computer, where Linux
has them try again.

## Decision

- The view has an editing mode, from above, that edits the arena in
  its file's form ([Arena files](../arenas.md)), so a curve stays a
  curve.
- As the arena changes, the page sends it to the view server to check.
  The server answers with every problem it finds
  ([What the simulator checks](../arenas.md#what-the-simulator-checks)),
  and with the arena as the view's stream sends it, curves made into
  points, which the editor draws. One check at a time; the newest
  change goes next. The rules stay in Python alone.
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
  picture port at `--host`. Each page holds one stream of
  server-sent events (closed while the page is hidden, once several
  others have been shown): the arena, and again each time one is saved;
  every warning; and the state every 0.05 s. The page draws the robot
  0.1 s behind the newest state, between the two states either side of
  that moment.
- The view server holds at most 64 connections from other computers at
  once, and closes any more as they arrive, unanswered; this computer's
  are never refused. Up to 128 connections wait to be taken. It waits
  up to 10 s for each part of a request, and up to 60 s for a page to
  take each thing it writes, a file or one event, then closes the
  connection. A page at an address other than this computer's loopback
  that loses its stream says the simulator may be turning computers
  away, and tries again each second.
- Arena files:
  - An arena is a JSON file, which `ugot-sim --arena FILE` reads when
    the simulator starts. A file changed other than by the editor is
    used when it's chosen in the view again, or the simulator starts
    again. The format is [Arena files](../arenas.md).
  - Its names are those the simulator's code gives the same things,
    which the view gets too. Values the robot was tested with can be
    left out.
  - A track's points can include curves, a centre and a turn, drawn as
    short straight pieces, their points rounded to 0.01 cm so another
    track can give the end to share it.
  - What the simulator can't simulate as it should is refused, with
    every problem listed
    ([What the simulator checks](../arenas.md#what-the-simulator-checks)),
    and the default arena is held to the same checks. Boxes and cards
    stand along the walls, nothing overlaps, tracks meet only at points
    they list, and sides have a largest length.
  - A card has a field for what it shows: `tag_id` for a tag, or
    another in its place for each other kind of picture
    ([0032](0032-hands-make-the-robots-gestures-with-limits-by-gesture.md)).

## Alternatives rejected

- A file the page downloads, with the simulator started again with it:
  for each change, Ctrl+C, finding the file in Downloads and typing its
  path, spaces and all on Windows. The checks would still need the
  server, or a copy in JavaScript.
- Checking in JavaScript: a second copy of the checks, and of how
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
- Answering a refused connection, such as with a 503, so its page can
  say why: answering takes a thread, or a write on the server's own
  thread, for each, which is what the limit bounds; and a connection
  closed with its request unread is reset, which loses the answer on
  Windows.
- A limit for each address of another computer too: one computer
  couldn't then keep the rest from watching, but one with several
  addresses still could, and computers that reach the simulator through
  one address would share a limit.
- Taking no connections while at the limit, so they wait: this
  computer's would wait behind them.
- A time limit on the whole request, rather than each part: code around
  the standard library's reading, where the connection limit already
  bounds what a slow request holds.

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
- Anyone on the network can keep other computers from watching, by
  holding the connections the limit allows, but not slow or stop the
  simulator, or this computer's page. So can anyone under
  `--host 0.0.0.0`. On macOS, a flood faster than the server takes
  connections can still reset some, this computer's among them.
- A class opening the view at once can meet the limit. A page refused
  while it loads shows the browser's error until it's reloaded; one
  whose stream is refused says the simulator may be turning it away,
  and gets in once a connection closes.
- A stream to a computer that has gone to sleep or off the network ends
  after 60 s, and its page reconnects when it's back. A file that takes
  longer than 60 s to send, as `three.core.js` does slower than about
  25 kB/s, is cut off.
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
- Students need arenas larger than [Arena files](../arenas.md) allows.
- Students or teachers meet the limit: a class watching one simulator,
  or someone keeping others from watching it.
- Students can't find the address for other computers to watch at.
