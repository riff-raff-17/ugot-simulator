# 0035: The simulator keeps the robot's screen and lights, and the view shows them

Status: Accepted

## Context

The robot's controller has a screen, which programs write text on,
fill with a colour and play emotions on, and four light strips, which
they colour and make breathe or flash
([Robot behaviour](../robot-behaviour.md#controller)). Until now the
simulator skipped those requests, with a warning.

On the robot, text and backgrounds are drawn on one layer and an
emotion plays over it; a looping emotion outlasts the program, and
only another emotion or a touch on the screen ends it. Text and
emotions face different ways on the screen, a quarter turn apart. The
screen and lights stay as they are when a program starts, though the
simulation starts again then ([0021](0021-keep-position-box-in-the-view.md)).

The view's panel already draws the camera's picture
([0022](0022-the-view-draws-the-robots-camera-picture.md)). The 3D
robot's top keeps the heading arrow and the name
([0024](0024-robot-looks-kept-in-each-browser.md)). The page gets the
simulation's state as server-sent events
([0026](0026-other-computers-can-watch-the-view-alone-within-limits.md)).

## Decision

- The simulator keeps the screen's and lights' state as the robot does
  ([Screen](../robot-behaviour.md#screen),
  [Lights](../robot-behaviour.md#lights)), and answers their requests
  at once. A program starting changes neither, whether or not Keep
  position is ticked. When the simulator starts, the screen shows the
  menu (below) and the lights are off.
- The view server sends that state as an event of its own, each time
  it changes, at most once each time it sends
  the simulation's state, with how long ago an emotion or a light
  effect started; the page counts on from when it arrives, and
  animates them. The simulator keeps only the text that can still
  show: the last lines, and the end of a very long one.
- The panel draws the screen, in a section of its own, as seen from the
  robot's left side: text upright, and emotions turned a quarter turn,
  as on the robot. The browser lays the text out, in a font sized so
  that a line holds as many digits, and the screen as many lines, as
  the robot's ([Screen](../robot-behaviour.md#screen)), wrapping and
  scrolling as the robot does. The 3D robot shows only the screen's
  background colour, on its heading arrow, unless it's too near the
  colour of the robot's top for the arrow to show.
- Emotions are the simulator's own drawings: one pair of glowing eyes
  that changes shape (round, arched, heart, slit, closed), with a "z"
  and an anger mark, each emotion roughly as the robot's, and lasting
  as long. A name the robot doesn't know shows nothing and ends
  nothing.
- Until a program draws, the screen shows a stand-in for the robot's
  menu: a dim "Menu". Clicking the panel's screen touches it, as on the
  robot: the menu comes back, ending what a program drew, a loop and
  the background colour included. Only a page the view server served,
  on its computer, can (invariant: edits-from-this-computer); other
  computers watch.
- The lights show as four glowing strips on the 3D robot's controller,
  where the robot's are, and as four bars round the panel's screen.
- `stopDisplayUI`, which the SDK never sends, stays skipped. Audio is
  for later (#154).

## Alternatives rejected

- The screen on the 3D robot: at 5 by 4 cm it's too small to read, and
  the robot's top keeps the heading arrow and the name (0024).
- The background colour on the robot's dark top, round the arrow: a
  light colour would hide a light arrow, and a look's name is written
  there.
- The screen as seen from behind, emotions upright: text, which
  programs write more, would be sideways.
- Copying the robot's menu or emotions: they're UBTECH's.
- The emotion's name, written on the screen, in place of drawings:
  less like the robot.
- Starting the screen and lights again with the simulation, as 0021
  does for the robot's place: the robot keeps them, and a program may
  leave the screen drawn for the next.
- Sending them in the state every 0.05 s: they change only on a
  request, and the text can be long.
- Sending the simulation's time an emotion or effect started: that
  time starts again at 0 with the simulation, which the screen and
  lights outlive.
- The lights on the 3D robot alone: they face out from the
  controller's sides, so the view turned to some angles hides them.

## Consequences

- A looping emotion outlasts programs, as on the robot; a click on the
  panel's screen ends it.
- The view server takes one more change from a page, the touch, besides
  the arena and Keep position.
- Lines break where the browser's font fills them, which may differ
  from the robot's by a character or two, and between computers.
- The emotions look unlike the robot's; their times match to about
  0.5 s.
- Untested on the robot, and assumed: a name it doesn't know ends no
  emotion; text sent during a loop shows once the loop ends; a clear
  ends no emotion played once; and an emotion plays over the menu,
  which shows again after it.

## Revisit if

- Students want the screen on the 3D robot, or the other way round.
- The robot is seen to break lines or scroll otherwise.
- A robot test finds an unknown name or text during a loop doing
  otherwise.
- Audio (#154) needs state shown the same way.
