# 0033: The garage shows each choice as a picture the view draws

Status: Proposed

## Context

The garage offered each part of a look
([0024](0024-robot-looks-kept-in-each-browser.md)) as a menu of names,
so a student couldn't see what a rim called Turbine or a decal called
Side flash looks like without choosing it. Pictures of the choices have
to come from somewhere, and a look is drawn by the view's own parts,
which change as parts are added or redrawn.

## Decision

- The garage shows a part's choices as pictures, a tab of them for each
  part: the colours, rims, decals and topper. Pointing at a picture, or
  tabbing to it, puts its choice on the robot on the turntable without
  keeping it; a click or a tap keeps it.
- The view draws each picture when its tab is shown: the robot in the
  student's look with that choice, built as the robot on the turntable
  is, drawn on the view's own canvas (0024) and copied out. It's drawn
  again when the look changes.
- Pictures leave out the name, so typing one draws none of them again.

## Alternatives rejected

- Pictures shipped as image files: nothing to build as the garage
  opens, but each part added or redrawn needs its pictures made again,
  which nothing checks; they'd show one look, not the student's; and
  they'd add files to the package.
- A WebGL context of the pictures' own: it would compile every shader
  again, which is slow on Windows (0024).
- The menus, with the robot changing as a choice is made, as it already
  did: a student still chooses before seeing.

## Consequences

- Showing a tab, or changing the look, builds a robot for each of the
  tab's pictures in one frame, up to seven.
- Pointing at a picture builds the robot on the turntable again, as a
  change does.
- A picture whose look fails to build shows the robot without one, and
  warns, as the robot on the turntable does.

## Revisit if

- A part gets so many choices that building their pictures in one
  frame shows as a stall.
- Looks become something students share, where a picture of each would
  be kept anyway.
