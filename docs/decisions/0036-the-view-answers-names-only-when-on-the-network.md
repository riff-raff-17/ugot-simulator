# 0036: The view answers at a name other than `localhost` only when it's on the network

Status: Accepted

## Context

The view server takes edits only from a page it served, on the
computer it runs on
([0026](0026-other-computers-can-watch-the-view-alone-within-limits.md)).
For that it refuses an edit whose `Host` is a name other than
`localhost`: a web page can point a name it owns at 127.0.0.1, and the
student's browser then takes the view for that page's own. The page's
files, its card pictures and the stream had no such check. So such a
page, once a student opened it while the simulator ran, could read
the stream: the arena, the arena file's name and contents, the
warnings and the robot's state. Not every browser stops a page from
reaching this computer on its own.

At the default address only this computer can reach the view. Under
`--watch-from-network`, or `--host` at another address, other
computers can, and anyone on the network can read the stream by
design (0026).

## Decision

- While the view server listens at this computer's loopback alone, it
  refuses every request whose `Host` is neither an address nor
  `localhost`: the page, its files, card pictures and the stream. It
  answers 403, as it does a refused edit, with where to open the view:
  `http://127.0.0.1:8050` or `http://localhost:8050`.
- Where other computers can reach it, it answers at any name, as
  before. Edits stay refused under a name, in every mode (0026).
- The page shows nothing new: a page the view serves at such a name is
  refused as it loads.

## Alternatives rejected

- Leaving the stream open: a web page at a name pointed here reads
  the arena file and the warnings, which name a skipped call's
  arguments.
- Refusing the stream alone: the page's files and card pictures hold
  nothing private, but a page opened at such a name would load and
  never connect, saying the simulator may not be running. Refused
  whole, it says where to open the view.
- Refusing such names in every mode: other computers that reach the
  simulator by its name on the network, such as `name.local`, couldn't
  watch, and there anyone on the network can read the stream anyway.
- Going by `--watch-from-network` alone: under `--host 0.0.0.0` other
  computers reach the view too, and would lose watching by name.
- Checking `Origin`: to the browser, a page at a name pointed here is
  the view's own origin, so its `Origin` matches its `Host`.
- A list of names allowed: something for students to set, for a case
  none has met.

## Consequences

- At the default address, a name pointed at this computer, such as one
  in the hosts file or `sim.localhost`, no longer opens the view; the
  answer says where to open it. So is a request with no `Host`.
- Under `--watch-from-network` or `--host 0.0.0.0`, a web page at a
  name pointed here can still read the stream, as anyone on the
  network can.
- A page left open at such a name while the simulator starts again at
  the default address loses its stream for good: a browser doesn't
  retry a stream refused, though the page still says it's trying
  again. Reloading it shows where to open the view.

## Revisit if

- Students need to open the view at another name on their own
  computer, such as through a remote editor's port forwarding or a
  notebook server that serves it under its own name.
