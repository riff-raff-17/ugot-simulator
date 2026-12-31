# UGOT Simulator

A simulated UGOT robot on your computer. Run the programs you write
with UBTECH's `ugot` Python SDK, as `.py` scripts or Jupyter
notebooks, and see what the robot would do, without the robot.

An unofficial project, not made or supported by UBTECH.

## How it works

Your program uses the real `ugot` SDK, unchanged. Where you'd give
`initialize()` your robot's IP address, give it the simulator's:

```python
from ugot import ugot

got = ugot.UGOT()
got.initialize('127.0.0.1')  # the simulator, instead of your robot
```

`scan_device()` doesn't find the simulator
([decision 0025](https://github.com/riff-raff-17/ugot-simulator/blob/main/docs/decisions/0025-scan-device-doesnt-find-the-simulator.md)):
give `initialize()` the simulator's address yourself.

The simulated robot moves exactly as commanded. The real one speeds
up, slips and slows down as its battery runs low, and can turn slower
than it's told. Tune distances and timings on the robot itself. Why the
simulator doesn't copy this:
[decision 0003](https://github.com/riff-raff-17/ugot-simulator/blob/main/docs/decisions/0003-ideal-motion-no-physics-engine.md).

## Installation

On macOS or Windows, with Python 3.11 or later:

```
pip install ugot-simulator
```

Or, in a project that uses [uv](https://docs.astral.sh/uv/):

```
uv add ugot-simulator
```

This installs UBTECH's `ugot` SDK too, if you don't have it yet.

## Quickstart

1. Start the simulator by running this command in your terminal:

   ```
   ugot-sim
   ```

   With uv, that's `uv run ugot-sim`. If your terminal can't find
   `ugot-sim`, run `python -m ugot_simulator` instead. To design an
   arena of your own, click Edit, under Setup in the view; to start
   with one, `ugot-sim --arena my-arena.json`. How arena files work:
   [Arena files](https://github.com/riff-raff-17/ugot-simulator/blob/main/docs/arenas.md).

2. Watch the robot: open the address shown in the terminal,
   http://127.0.0.1:8050, in your browser.

   In VS Code, you can watch it beside your code: press Cmd+Option+/
   (macOS) or Ctrl+Alt+/ (Windows) to open the Integrated Browser,
   then enter the address. In a Jupyter notebook, show it in a cell:

   ```python
   from IPython.display import IFrame
   IFrame('http://127.0.0.1:8050', width=800, height=500)
   ```

   Tested with VS Code 1.148 and 1.150.

3. Run your program, with the simulator's address in `initialize()`
   (see How it works, above), or one of the
   [examples](https://github.com/riff-raff-17/ugot-simulator/tree/main/examples).

   Each time a program starts, the simulated robot goes back to its
   start. To keep it where the last program left it, tick "Keep
   position between runs", under Setup in the view's panel.

   The simulated robot starts as the mecanum. If yours is an Engineer,
   choose it in the Model list, also under Setup.

## What it simulates

For now, two of the UGOT models: the mecanum, and the Engineer, which
is the mecanum with an arm. Both have:

- **Moving:** driving, turning and strafing, and its wheel motors.
- **Sensing:** its distance sensor, and its controller's gyro and
  attitude.
- **Its camera:** its pictures, colour recognition, single-track line
  following, AprilTag recognition, face recognition and face
  attributes, registering faces too, gesture recognition, text
  recognition and pose recognition, answering as late as the robot's.
- **Its controller's screen and lights:** text, background colours
  and emotions on its screen, and its four light strips.
- **Its sounds:** built-in sounds, tones and speech, each lasting as
  long as on the robot. Your browser shows what plays, in a bubble
  over the robot, but can't play the robot's own sounds. Programs
  can read and set its volume, which is 100 each time the simulator
  starts.
- **Its list of devices.**

The Engineer also has:

- **Its arm:** its three joints, turned by angle, by position
  (`mechanical_move_axis`) or as servos, its reset, and its clamp, which
  picks up balls and cubes, carries them and puts them down. What's in
  the arena stops the arm, and nothing it touches moves.

It drives in an arena with walls, boxes, coloured balls and cubes, a
track to follow, and cards with AprilTags, drawn faces, drawn hands,
drawn people or text, shown in 3D in your browser.
There you can also:

- drive the robot with the keyboard, and move the Engineer's arm and
  clamp: click Drive, at the top of the view. A program can't move
  the robot meanwhile, and starting one takes over;
- put the robot and the arena back as they started: click Start again,
  beside Drive;
- program the robot with blocks, and see the Python they make: click
  Blocks, at the top of the view. So far there are blocks for driving,
  the distance sensor, loops and ifs, sums, variables and functions.
  The page lights up the block that's running, and shows what the
  sensor reads and the variables hold. Save keeps the blocks in a
  `.blocks` file, in the folder you started the simulator in, or beside
  your `--arena` file;
- design arenas of your own, and keep them as files;
- set a challenge with stars, which the robot collects by driving over
  them: the view counts them, and shows how long the robot took;
- give the robot a look of your own in the garage: colours, rims,
  decals, a topper, a trail and a name. It's only for show, and kept in
  your browser.

Planned: the other models (balance, transform, wheel-legged, spider,
dog).

Not planned: from vision, QR codes, double-track line following,
recognising traffic signs, licence plates and toys, and models you train
yourself (KNN), whose training pictures are on the robot; from audio,
listening, speech recognition and where a sound comes from; programs
reading UBTECH's Bluetooth gamepad; and the controller's pins and serial
port, for wiring your own electronics.
Issues labelled `help wanted` aren't planned either, but a pull
request for one is welcome.

Calls the simulator doesn't simulate yet still work: your program
keeps running, and the simulator tells you which call it skipped.

## More

- [ARCHITECTURE.md](https://github.com/riff-raff-17/ugot-simulator/blob/main/ARCHITECTURE.md):
  how the simulator is built, for contributors.
- [Robot behaviour](https://github.com/riff-raff-17/ugot-simulator/blob/main/docs/robot-behaviour.md):
  what the real robot does, which the simulator copies.
- [Decisions](https://github.com/riff-raff-17/ugot-simulator/tree/main/docs/decisions): why it's built this way.
