# UGOT Simulator

A simulated UGOT robot on your computer. Run the programs you write
with UBTECH's `ugot` Python SDK, as `.py` scripts or Jupyter
notebooks, and see what the robot would do, without the robot.

An unofficial project, not made or supported by UBTECH. **Work in
progress: not usable yet.**

## How it works

Your program uses the real `ugot` SDK, unchanged. Where you'd give
`initialize()` your robot's address, give it the simulator's:

```python
from ugot import ugot

got = ugot.UGOT()
got.initialize('127.0.0.1')  # the simulator, instead of your robot
```

The simulated robot moves exactly as commanded. The real one speeds
up, slips and slows down as its battery runs low, so tune distances and
timings on the robot itself. Why:
[decision 0003](docs/decisions/0003-ideal-motion-no-physics-engine.md).

## What it simulates

First, the mecanum chassis: driving, turning and strafing, and its
wheel motors, in an arena with walls and obstacles, shown in your
browser.

Planned after that: the other models (balance, transform,
wheel-legged, spider, dog, engineer), sensors, the camera and vision,
audio, the screen and lights, arenas you design, and a 3D view.

Calls the simulator doesn't simulate yet still work: your program
keeps running, and the simulator tells you which call it skipped.

## Requirements

macOS or Windows, with Python 3.10 or later and the `ugot` package.

## More

- [ARCHITECTURE.md](ARCHITECTURE.md): how the simulator is built, for
  contributors.
- [Robot behaviour](docs/robot-behaviour.md): what the real robot
  does, which the simulator copies.
- [Decisions](docs/decisions/): why it's built this way.
