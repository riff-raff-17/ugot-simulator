# 0050: Block programs are made into Python, and run, by the simulator

Status: Proposed

## Context

Programs for the simulator are Python, which is a lot to ask of
children of about 9 to 12: typing, indentation and the SDK's names, all
before the robot moves. UBTECH has a block editor for the real robot,
[uCode](https://ucode4.ubtrobot.com/gl/), a website of its own, which
looks and works like Scratch. Its manual doesn't say how it talks to the
robot, so whether it could reach the simulator isn't known.

Seen in uCode in December 2026: a UGOT project has blocks for every
model, and for much the simulator doesn't simulate, such as speech
recognition, pins and the gamepad. The mecanum's driving blocks keep
going, or take a time in seconds; none takes a distance or an angle,
which the SDK's calls do. Its “stop all” block is greyed out there, and
“Exit program” does the same. It shows a project's Python, and an empty
project's imports `uexplore_interfaces`, not the `ugot` SDK. Only an
empty project's was looked at.

Blockly, a library for block editors (Apache-2.0), is published as
files a page loads as they are, about 1 MB with what's needed here. So
it can be copied into the package, as three.js is
([0006](0006-three-js-in-the-package-no-js-build.md)). It comes with a
generator that makes Python from its own blocks, in the page.

Until now the view server has run no programs: from a page it served,
on this computer, it takes changes to the arena and a few settings
([0026](0026-other-computers-can-watch-the-view-alone-within-limits.md)).
A student's program is one they started themselves.

A program that ends has the SDK's cleanup stop the robot. One that's
killed doesn't: its cleanup never runs
([Robot behaviour](../robot-behaviour.md#lights)).

## Decision

- The simulator has a blocks page, separate from the 3D view, which
  opens it with a button. It holds the blocks, Run and Stop, and a strip
  with the distance reading, the program's variables and its messages.
  The block that's running lights up.
- Blockly is copied into the package at one version, with its licence,
  as three.js is (0006).
- The page sends the simulator blocks, never code. The simulator knows
  each block it accepts, refuses the rest, and makes the Python. What a
  student types becomes a number, a string or a variable's name of the
  simulator's making, never code.
- That Python is an ordinary student program: it calls `initialize()`,
  uses the released SDK (invariant: sdk-unmodified), and runs in a
  process of its own. The page shows it, to read only. A student can
  export it as a `.py` file, and run that on a robot by changing the
  address.
- The program runs as the page shows it, with nothing added. A thread
  beside it, in the same process, looks at which line it's at and at its
  variables, and prints them for the simulator, which knows the block
  that made each line. So a block or a value that comes and goes between
  two looks isn't seen. The distance shown is the simulator's own, and
  needs no program.
- The simulator takes blocks, and runs, stops, saves or exports them,
  only for a page it served, on the computer it runs on, as it does
  edits (invariant: edits-from-this-computer).
- One block program runs at a time. Run starts as any program does
  ([0021](0021-keep-position-box-in-the-view.md)), and takes the robot
  back from drive mode
  ([0047](0047-drive-mode-gives-the-keyboard-the-arm-too.md)). Stop ends
  the process, and the simulator then stops the wheels and arm and turns
  off the lights, as the SDK's cleanup would have. So does closing the
  page, after a few seconds, so that reloading it doesn't.
- The blocks follow uCode's, so students can move between the two: its
  categories, their order and colours, and its blocks' wording, for what
  the simulator simulates. The wording changes where uCode's is unclear
  or the block does something else. No pictures or code are copied from
  uCode.
- A program is one script, under one "When the Run button is clicked"
  block, as in uCode. Blocks outside it don't run, and are greyed out.
- A driving block says its direction, speed and time together, or keeps
  going until stopped, as uCode's do. It can take a distance or an angle
  in place of the time, which uCode's can't. Arm and clamp blocks wait
  until the movement is done, which the SDK's calls don't.
- Every block is always offered. Arm blocks on the mecanum do what the
  SDK's calls do there: nothing moves, and the view says how to choose
  the Engineer ([0048](0048-things-block-the-engineers-arm.md)).
- There is a block only for what the simulator simulates.
- Variables hold numbers, are 0 until they're set, and are shared by the
  whole program. Functions have no inputs of their own, which uCode's
  can. Lists and text have no blocks.
- A sum in a driving block's gap is rounded, as the SDK's calls take
  whole numbers. Only numbers typed in are kept within the calls'
  ranges.
- Projects are files in the arena folder, saved as arenas are, never
  over a file the student didn't open, or one that has changed since.
  They end in `.blocks`, and hold the blocks as Blockly saves them, which
  the simulator doesn't run or check: Run still sends blocks it checks.
  The browser keeps unsaved work, and the page opens with it.
- Example projects come in the package, with the arena one of them
  needs.

## Alternatives rejected

- The page making the Python, with Blockly's generator, and sending it
  to be run: less to write, but the view server would run any code it
  was sent. A gap in its check of who sent it, which now risks an arena
  file, would then let a web page run code on a student's computer.
- The page running the blocks, and sending the robot's commands one at
  a time: nothing to run on the computer, but the Python shown wouldn't
  be what ran, and the SDK's checks and waits would be written again in
  JavaScript.
- Scratch's own blocks (`scratch-blocks`): they need a JavaScript build,
  which 0006 rules out, and Scratch's own engine to run them, and make
  no Python.
- uCode, connected to the simulator: its protocol isn't documented, and
  it needs the internet.
- Running the Python uCode makes, with a `uexplore_interfaces` of the
  simulator's own: a second SDK to copy, with nothing published to copy
  it from, and programs that don't use the `ugot` SDK students go on to.
- Blocks of our own design, unlike uCode's: students who use uCode with
  the robot would learn two sets.
- Blocks in the 3D view, beside the robot: one window rather than two,
  but less room for each on a laptop, in a page that already has
  several modes.
- Several scripts and events, as Scratch has: a driving block waits
  until its move ends, so scripts need threads, which make the Python
  hard to read, and two that drive at once fight over the wheels.
- Python edited in the page and made back into blocks: most Python has
  no blocks to become. A student who's ready to edit it exports it.
- A button that runs blocks on a real robot: hardware moved from a web
  page needs safety rules and robot tests of its own.
- Projects kept in the browser alone: they can't be handed in or moved
  to another computer, and clearing the browser loses them.
- A package of its own: a second install, and it would need the view
  server and the simulator's state all the same.

## Consequences

- The simulator starts programs, where it only answered them. What
  they can do is what the blocks can.
- Each block is written twice: its shape in JavaScript, and its Python
  in the simulator, loops and sums included. A test checks that every
  block in the page has its Python.
- A uCode project can't be opened here, nor one made here in uCode:
  students build it again, from blocks that read alike.
- When uCode changes its blocks, these are brought up to date by hand,
  or drift from it.
- The Python shown comes a round trip after a change, as the arena
  editor's problems do.
- Students arrange two windows themselves. With one over the other,
  they miss what the robot does.
- A Python program can still connect while a block program runs, and
  puts the robot back under it, as any second program does (0021).
- Where nobody can edit the arena, as under `--host` with a network
  address, nobody can run blocks.
- The package is about 1 MB larger before it's compressed, and Blockly
  is upgraded by hand, as three.js is.
- A program tuned here meets the real robot's slips and slower turns
  once exported, as any does
  ([0003](0003-ideal-motion-no-physics-engine.md)).

## Revisit if

- Children can't manage two windows.
- Lessons need events, several scripts or functions with inputs.
- UBTECH documents how uCode reaches a robot, or publishes
  `uexplore_interfaces`.
- Blocks are needed on Chromebooks or tablets.
- Students want to run blocks on a robot without exporting them.
