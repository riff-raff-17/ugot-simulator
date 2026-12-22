# 0038: Robot looks have a trail too, are only for show, and stay in each browser

Status: Accepted

## Context

[0024](0024-robot-looks-kept-in-each-browser.md) gave the robot a look:
colours, a rim, a decal, a topper and a name, each part inside the
robot's outline seen from above. The view also draws the path the robot
has driven, as a plain line on the mat, the same for everyone. Students
like to make the robot their own, and a trail shows off how their
program drives, which nothing on the robot itself does.

A trail isn't part of the robot: it lies on the mat, outside the
outline, where the arena has things of its own that programs see. The
camera's pictures are drawn without it
([0022](0022-the-view-draws-the-robots-camera-picture.md)).

## Decision

- A look has a trail as well: what the robot leaves on the mat as it
  drives. The student chooses it in the garage, where the robot drives
  on a rolling road while trails are shown. The default is the plain
  line there was before.
- A trail shows the path the robot drove, and may show more, such as
  the way it faced or where its wheels went. It's quiet enough to leave
  the arena easy to read: one that isn't, such as fire, dies down to
  faint marks within a couple of seconds, and doesn't flicker for
  someone whose computer asks for less motion.
- None could be taken for a track's black tape, and none is in the
  robot's camera picture or in what programs see.
- Choosing another trail draws the whole path again in it.
- Trails are drawn with a kind of material the robot already uses, so
  choosing one compiles no shader program.
- What stands of 0024:
  - The view has a garage: the robot alone on a turntable, where a
    student chooses its look: a colour scheme, or a body and an accent
    colour of their own; a rim; a decal; a topper; and a name. The name
    is written on the robot's top, or on the spoiler's wing, and floats
    above the robot as a tag, the same size on screen in every view,
    which the panel's Name tag box hides.
  - A look is kept in the browser, for that browser alone. The
    simulator never sees it.
  - A look is only for show. Every part on the robot stays inside its
    outline seen from above. The heading arrow, the distance sensor's
    beam, the rollers' angle and something on each wheel that shows it
    turning stay. No part looks like a light, a screen or a sensor. The
    default look is the robot
    [0005](0005-low-poly-3d-view-with-three-js.md) describes,
    unchanged: 0005 stands.
  - Looks and the garage are files of their own, loaded apart from the
    rest of the view. Where they fail to load, or a look fails to build
    or draw, the view draws the robot without a look, or with the
    default trail, and warns in the browser's console.
  - The garage draws on the view's own canvas, with the view's kinds of
    lights, so its robot uses the shader programs the view has
    compiled.

## Alternatives rejected

- Light under the robot, or a trail that glows: it could be taken for
  the light strips, which programs control.
- Bold trails for their whole length, such as a wide circuit board or
  lasting flames: tried as pictures, they drew the eye from the robot
  and the arena.
- Trails in the look's own colours: some would hardly show on the
  cream mat, and a black one could be taken for tape.
- From 0024:
  - The look kept by the simulator, so every page shows it: a request
    and a saved setting for something only for show, which a page on
    another computer couldn't change (invariant:
    edits-from-this-computer), so a watcher couldn't choose their own.
  - The look in the arena file: the arena is the place, not the robot,
    and a student uses several arenas.
  - Imported 3D models: three.js's loader and the models shipped in the
    package ([0006](0006-three-js-in-the-package-no-js-build.md)), their
    licences, and bodies larger than the outline, which would seem to go
    through walls.
  - A canvas of the garage's own: a second WebGL context compiles every
    shader again, which is slow on Windows.

## Consequences

- Each browser shows its own look: a teacher's screen watching a
  student's simulator shows the teacher's look, or none. A private
  window may forget it when closed.
- A look that fails shows only as the robot without one, or its default
  trail, and a warning in the console: the tests build every choice,
  and fail on a warning.
- The name tag can cover other things in the view, as the cards' labels
  do, until the Name tag box is unticked. So can a trail, until the
  Trail box is unticked, or it's cleared.
- The robot is built again on each change in the garage, and when it
  closes.
- A trail is unlit, so the robot's shadow doesn't darken it.
- The view keeps the robot's path, up to a limit, to draw it again.

## Revisit if

- Teachers want one look for a whole class, or students want theirs to
  show on the computers watching.
- Several robots run at once, which looks could tell apart, and the
  simulator would then need to know.
- Students want a body of another shape than the robot's.
- A trail that changes with time slows the view on students' computers.
