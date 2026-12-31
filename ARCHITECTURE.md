# Architecture

How the simulator is built, and the rules every change keeps. What it
does for users is in the [README](README.md); what the real robot does,
which the simulator copies, is in [Robot behaviour](docs/robot-behaviour.md).

## Design goals

- Students' programs run unchanged, except for the address passed to
  `initialize()` (invariant: sdk-unmodified).
- Setup a student can do alone: one install command, one command to
  start, and messages that say what went wrong in their terms.
- Room to grow: the other models, sensors, the camera and vision,
  audio, the screen and lights, and arenas students and teachers
  design are added without reworking what came before.

## Overview

```
student program
   │  SDK
   ▼  gRPC, port 50051
┌─ simulator process ─────────────────────────┐
│  fake robot: request handlers               │
│     │ commands               ▲ readings     │
│     ▼                        │              │
│  simulation: clock, robot, arena            │
│     │ state                                 │
│     ▼                                       │
│  view server ◀─── HTTP ────▶ browser (view) │
└─────────────────────────────────────────────┘
```

Why a fake robot rather than a replacement SDK:
[0001](docs/decisions/0001-fake-robot-behind-real-sdk.md). Why Python
and a browser view:
[0040](docs/decisions/0040-a-detailed-3d-robot.md).

One process, started by one command, holds three parts:

### Fake robot

A catch-all gRPC handler built from the service definitions in the
installed SDK, so every request has a handler
(invariant: every-request-answered). Requests the simulation models go
to it; the rest get a default response. It also takes the SDK's
picture uploads on port 7000, to register faces
([0029](docs/decisions/0029-faces-registered-from-the-simulators-pictures.md)).

A program's `initialize()` starts the simulation again, unless the
view's Keep position box is ticked
([0021](docs/decisions/0021-keep-position-box-in-the-view.md)). Its
camera's pictures and vision's answers come as late as the robot's
([0027](docs/decisions/0027-vision-answers-as-late-as-the-robots.md)),
and models loaded with none loaded before them are ready as late
([0045](docs/decisions/0045-models-wait-only-when-none-was-loaded.md)).
The screen's and lights' requests change state of their own, which the
view server reads and a program starting leaves as it is
([0035](docs/decisions/0035-the-view-shows-the-robots-screen-and-lights.md)),
and so do audio's, which are answered as late as the robot's
([0037](docs/decisions/0037-sounds-and-speech-play-as-long-as-the-robots.md)).

### Simulation

Steps the robot and arena on a clock that keeps to wall-clock time
(invariant: real-time). Motion is ideal: see
[0003](docs/decisions/0003-ideal-motion-no-physics-engine.md). What's
in the arena blocks the robot by a flat outline, and the Engineer's arm
by its parts in 3D
([0048](docs/decisions/0048-things-block-the-engineers-arm.md)). One
lock guards its state, which commands change as they arrive rather
than on a tick, and a move's request waits until the move ends
(invariant: moves-answer-when-done); why is in `simulation.py`.

### View server

Serves the view on port 8050, at the fake robot's address or, with
`--watch-from-network`, at every address, and streams it the
simulation's state as server-sent events
([0026](docs/decisions/0026-other-computers-can-watch-the-view-alone-within-limits.md)),
at the names invariant: only-addresses-at-loopback allows
([0036](docs/decisions/0036-the-view-answers-names-only-when-on-the-network.md)).
The view draws it in 3D with three.js
([0040](docs/decisions/0040-a-detailed-3d-robot.md)),
copied into the package
([0006](docs/decisions/0006-three-js-in-the-package-no-js-build.md)),
and the robot's camera picture in its panel the same way; programs get
the simulator's own picture
([0022](docs/decisions/0022-the-view-draws-the-robots-camera-picture.md)).
It draws only when what it shows has changed, so code that changes the
scene has to say so, as `View` in `view.js` explains.
It changes nothing but the arena, which its editor and arena list
change through the view server
([0026](docs/decisions/0026-other-computers-can-watch-the-view-alone-within-limits.md)),
the Keep position box
([0021](docs/decisions/0021-keep-position-box-in-the-view.md)), the
robot's model
([0048](docs/decisions/0048-things-block-the-engineers-arm.md)),
the robot's screen, which a click on the panel's touches
([0035](docs/decisions/0035-the-view-shows-the-robots-screen-and-lights.md)),
and, in drive mode, how the robot and its arm move
([0047](docs/decisions/0047-drive-mode-gives-the-keyboard-the-arm-too.md)),
apart from its Start again button, which starts the simulation again,
so it can change without changing the rest of the simulation.

It also serves the blocks page, whose block programs it makes into
Python and runs, each in a process of its own that connects to the fake
robot as a student's program does
([0050](docs/decisions/0050-block-programs-are-made-into-python-by-the-simulator.md)).
The blocks are drawn with Blockly, copied into the package as three.js
is.

## Platforms and SDK versions

- Students run it on macOS and Windows; development also happens on
  Linux.
- Installed with pip next to the SDK, and started with one command.
  Needs Python 3.11 or later: see
  [0007](docs/decisions/0007-require-python-3-11.md).
- Built against `ugot` 0.2.13, and accepts any later release: see
  [0004](docs/decisions/0004-any-ugot-from-0-2-13.md). A new SDK
  release may change the protocol, so each supported version is
  tested.

## Invariants

- **sdk-unmodified**: Students' programs run against the released
  `ugot` package as installed from PyPI. The simulator never patches,
  wraps or replaces it.
- **every-request-answered**: Every request the SDK can send gets a
  response the SDK accepts, and the student's program keeps running. A
  request the simulator doesn't model gets a warning naming the SDK
  methods that send it
  ([0014](docs/decisions/0014-skipped-call-warnings-once-for-each-program.md)),
  the first time those methods are named since a program started,
  unless the SDK sent it on its own, as its cleanup does when a program
  ends.
- **real-time**: Simulated time runs at wall-clock speed, because the
  SDK and students' programs wait with real `time.sleep()`. While the
  computer sleeps, it counts only the time `time.sleep()` does, by the
  clock in `clock.py`.
- **moves-answer-when-done**: A timed or distance move's request is
  answered only when the move has ended, as on the real robot (see
  [Robot behaviour](docs/robot-behaviour.md)).
- **edits-from-this-computer**: The view server lists, checks, saves,
  uses or deletes arena files, changes Keep position or the robot's
  model, touches the screen, drives the robot, starts the simulation
  again, reads, runs or stops a block program, or lists, opens or saves
  a block project, only for a request
  from a page it served, on the computer it runs on. From another
  computer or another web page, the view only watches.
- **only-addresses-at-loopback**: While the view server listens at
  this computer's loopback alone, it answers a request only when its
  `Host` is an address or `localhost`, not another name, which a web
  page could have pointed at this computer
  ([0036](docs/decisions/0036-the-view-answers-names-only-when-on-the-network.md)).

## Glossary

- **SDK**: the `ugot` Python package from UBTECH that students' programs
  import.
- **Student program**: a `.py` script or Jupyter notebook that uses the
  SDK.
- **Robot**: the physical UGOT robot.
- **Fake robot**: the simulator's gRPC server, which stands in for the
  robot on port 50051.
- **Request**: one gRPC call from the SDK to the robot or fake robot.
  Most SDK methods send one.
- **Move**: a movement that ends on its own, after a time, a distance
  or an angle. One that keeps going is a continuous move.
- **Drive mode**: while it's on, the view's keys move the robot, the
  Engineer's arm and clamp included, and programs' commands to move
  them do nothing
  ([0047](docs/decisions/0047-drive-mode-gives-the-keyboard-the-arm-too.md)).
- **Model**: the robot's build as the SDK names it (`mecanum`,
  `balance`, ...), which the `getDeviceModel` request reports. The
  view's Model list chooses among those simulated.
- **Engineer**: the model `engineer`, the mecanum with an arm and a
  clamp on top
  ([0048](docs/decisions/0048-things-block-the-engineers-arm.md)).
- **Arena**: the simulated floor with its walls, obstacles, props,
  tracks, cards and stars.
- **Arena file**: an arena written as JSON, which `ugot-sim --arena`
  reads and the view's editor saves
  ([0026](docs/decisions/0026-other-computers-can-watch-the-view-alone-within-limits.md)).
- **Arena folder**: where the view lists, uses, saves and deletes arena
  files, and the blocks page keeps its projects: the `--arena` file's folder, or the folder the simulator was
  started in.
- **Default arena**: the arena the simulator comes with,
  `default_arena`, used unless an arena file is.
- **Prop**: a ball or cube in the arena, in one of the colours colour
  recognition names, which vision sees
  ([0016](docs/decisions/0016-colour-recognition-measures-props-from-a-picture.md)),
  which blocks the robot as an obstacle does, and which the Engineer's
  clamp picks up
  ([0049](docs/decisions/0049-the-clamp-takes-what-it-closes-on.md)).
- **Track**: black tape on the arena's floor, as straight pieces
  between points, which line following follows
  ([0044](docs/decisions/0044-line-following-looks-past-a-bar-across-the-lines-way.md)).
  Not the mat's lines, which only mark distances.
- **Junction**: a point where tracks meet, and 3 straight pieces of
  them (a Y or a T) or 4 (a crossroad) leave.
- **Card**: an upright card in the arena with a picture on it: an
  AprilTag, which AprilTag recognition sees
  ([0018](docs/decisions/0018-apriltag-recognition-reports-tags-that-show-whole.md)),
  a drawn face, a drawn hand or text
  ([0032](docs/decisions/0032-hands-make-the-robots-gestures-with-limits-by-gesture.md)),
  or a body, a drawn person head to feet, which pose recognition sees
  ([0039](docs/decisions/0039-bodies-are-cards-with-joints-reported-where-they-show.md)).
  It blocks the robot as an obstacle does.
- **Star**: a round marker flat on the arena's floor, which the robot
  collects by covering all of it. Programs can't sense it
  ([0043](docs/decisions/0043-stars-mark-a-challenge-and-programs-cant-sense-them.md)).
- **Simulation**: the arena, the simulated robot in it and the clock
  that moves it.
- **View**: the web page that shows the simulation.
- **Look**: the robot's colours, parts, trail and name as the view
  draws them, chosen in the garage and kept in the browser; only for
  show
  ([0038](docs/decisions/0038-robot-looks-have-a-trail-and-stay-in-each-browser.md)).
  Not a model, which is the robot's build.
- **Trail**: what the robot leaves on the mat as it drives, in the view
  alone. Not a track.
- **Garage**: the view's mode for choosing the robot's look.
- **Screen**: the touch screen on the robot's controller, which
  programs write text on, fill with a colour and play emotions on
  ([0035](docs/decisions/0035-the-view-shows-the-robots-screen-and-lights.md)).
- **Emotion**: an animation the screen plays, by its name in
  `screen_display_emotion`. Not a face card's emotion, the face's
  expression that vision reports.
- **Lights**: the four light strips on the sides of the robot's
  controller, which programs colour and make breathe or flash.
- **Audio**: what the robot plays, one at a time: its built-in sounds,
  tones and speech
  ([0037](docs/decisions/0037-sounds-and-speech-play-as-long-as-the-robots.md)).
  The view shows it but plays nothing.

## Decisions

- [0001: A fake robot behind the real SDK](docs/decisions/0001-fake-robot-behind-real-sdk.md)
- [0002: Python simulator with a browser view](docs/decisions/0002-python-simulator-browser-view.md) (superseded by 0005)
- [0003: Ideal motion, no physics engine](docs/decisions/0003-ideal-motion-no-physics-engine.md)
- [0004: Accept any ugot from 0.2.13 on](docs/decisions/0004-any-ugot-from-0-2-13.md)
- [0005: Low-poly 3D view with three.js](docs/decisions/0005-low-poly-3d-view-with-three-js.md) (superseded by 0040)
- [0006: three.js in the package, no JavaScript build](docs/decisions/0006-three-js-in-the-package-no-js-build.md)
- [0007: Require Python 3.11 or later](docs/decisions/0007-require-python-3-11.md)
- [0008: The view gets the state by server-sent events](docs/decisions/0008-view-state-by-server-sent-events.md) (superseded by 0020)
- [0009: Wheel readings report the simulated speed](docs/decisions/0009-wheel-readings-report-the-simulated-speed.md)
- [0010: Skipped-call warnings name SDK methods from a table](docs/decisions/0010-skipped-call-warnings-name-sdk-methods.md) (superseded by 0014)
- [0011: The distance sensor reads one exact ray](docs/decisions/0011-distance-sensor-reads-one-exact-ray.md) (superseded by 0041)
- [0012: The gyro and attitude read ideally, flat on the floor](docs/decisions/0012-imu-reads-ideally-flat-on-the-floor.md)
- [0013: A program starting starts the simulation again](docs/decisions/0013-a-program-starting-starts-the-simulation-again.md) (superseded by 0021)
- [0014: Skipped-call warnings name SDK methods, once for each program](docs/decisions/0014-skipped-call-warnings-once-for-each-program.md)
- [0015: Camera pictures are drawn in Python](docs/decisions/0015-camera-pictures-drawn-in-python.md) (superseded by 0022)
- [0016: Colour recognition measures props from a picture of their own](docs/decisions/0016-colour-recognition-measures-props-from-a-picture.md)
- [0017: Line following measures tracks from a picture of their own](docs/decisions/0017-line-following-measures-tracks-from-a-picture.md) (superseded by 0031)
- [0018: AprilTag recognition reports tags that show whole](docs/decisions/0018-apriltag-recognition-reports-tags-that-show-whole.md)
- [0019: Arenas are JSON files, read when the simulator starts](docs/decisions/0019-arenas-are-json-files-read-at-start.md) (superseded by 0020)
- [0020: Arenas are designed in the view, and the simulator checks, saves and uses them](docs/decisions/0020-arenas-designed-in-the-view-saved-by-the-simulator.md) (superseded by 0023)
- [0021: A program starting starts the simulation again, unless Keep position is ticked](docs/decisions/0021-keep-position-box-in-the-view.md)
- [0022: The view draws the robot's camera picture with three.js](docs/decisions/0022-the-view-draws-the-robots-camera-picture.md)
- [0023: Arenas are designed in the view, which other computers can watch alone](docs/decisions/0023-other-computers-can-watch-the-view-alone.md) (superseded by 0026)
- [0024: Robot looks are only for show, and kept in each browser](docs/decisions/0024-robot-looks-kept-in-each-browser.md) (superseded by 0038)
- [0025: `scan_device()` doesn't find the simulator](docs/decisions/0025-scan-device-doesnt-find-the-simulator.md)
- [0026: Arenas are designed in the view, which other computers can watch alone, within limits](docs/decisions/0026-other-computers-can-watch-the-view-alone-within-limits.md)
- [0027: Vision answers and pictures come as late as the robot's](docs/decisions/0027-vision-answers-as-late-as-the-robots.md)
- [0028: Faces, hands and text are cards, reported when they show whole](docs/decisions/0028-faces-hands-and-text-are-cards-reported-whole.md) (superseded by 0032)
- [0029: Faces are registered from the simulator's pictures, until it stops](docs/decisions/0029-faces-registered-from-the-simulators-pictures.md)
- [0030: A model just loaded is ready as late as the robot's](docs/decisions/0030-a-model-just-loaded-is-ready-as-late-as-the-robots.md) (superseded by 0045)
- [0031: Line following measures tracks from a picture of their own, from the near row](docs/decisions/0031-line-following-sees-tracks-from-the-near-row.md) (superseded by 0044)
- [0032: Faces, hands and text are cards reported whole; hands make the robot's thirteen gestures, with limits by gesture](docs/decisions/0032-hands-make-the-robots-gestures-with-limits-by-gesture.md)
- [0033: The Engineer is the mecanum with an arm, chosen in the view](docs/decisions/0033-the-engineer-is-the-mecanum-with-an-arm.md) (superseded by 0048)
- [0034: The clamp holds the prop its jaws close on](docs/decisions/0034-the-clamp-holds-the-prop-its-jaws-close-on.md) (superseded by 0049)
- [0035: The simulator keeps the robot's screen and lights, and the view shows them](docs/decisions/0035-the-view-shows-the-robots-screen-and-lights.md)
- [0036: The view answers at a name other than `localhost` only when it's on the network](docs/decisions/0036-the-view-answers-names-only-when-on-the-network.md)
- [0037: Sounds and speech play as long as the robot's, and the view shows what plays](docs/decisions/0037-sounds-and-speech-play-as-long-as-the-robots.md)
- [0038: Robot looks have a trail too, are only for show, and stay in each browser](docs/decisions/0038-robot-looks-have-a-trail-and-stay-in-each-browser.md)
- [0039: Whole bodies are cards, reported joint by joint](docs/decisions/0039-bodies-are-cards-with-joints-reported-where-they-show.md)
- [0040: A detailed 3D robot, in a view drawn with three.js](docs/decisions/0040-a-detailed-3d-robot.md)
- [0041: The distance sensor sees things a little off its line](docs/decisions/0041-the-distance-sensor-sees-a-little-off-its-line.md) (superseded by 0046)
- [0042: Drive mode gives the keyboard the wheels, and a program starting takes them back](docs/decisions/0042-drive-mode-gives-the-keyboard-the-wheels.md) (superseded by 0047)
- [0043: Stars mark a challenge's places, and programs can't sense them](docs/decisions/0043-stars-mark-a-challenge-and-programs-cant-sense-them.md)
- [0044: Line following measures tracks from a picture of their own, and looks past a bar across the line's way](docs/decisions/0044-line-following-looks-past-a-bar-across-the-lines-way.md)
- [0045: A model just loaded waits to answer only when none was loaded](docs/decisions/0045-models-wait-only-when-none-was-loaded.md)
- [0046: The distance sensor sees a little off its line only what's well in front](docs/decisions/0046-the-distance-sensor-sees-off-its-line-whats-well-in-front.md)
- [0047: Drive mode gives the keyboard the wheels, arm and clamp, and a program starting takes them back](docs/decisions/0047-drive-mode-gives-the-keyboard-the-arm-too.md)
- [0048: The Engineer is the mecanum with an arm, which things in the arena block](docs/decisions/0048-things-block-the-engineers-arm.md)
- [0049: The clamp takes hold of what it closes on](docs/decisions/0049-the-clamp-takes-what-it-closes-on.md)
- [0050: Block programs are made into Python, and run, by the simulator](docs/decisions/0050-block-programs-are-made-into-python-by-the-simulator.md)
