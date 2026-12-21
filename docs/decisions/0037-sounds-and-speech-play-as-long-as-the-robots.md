# 0037: Sounds and speech play as long as the robot's, and the view shows what plays

Status: Accepted

## Context

Until now the simulator skipped the audio requests, with a warning,
and answered them at once. On the robot
([Audio](../robot-behaviour.md#audio)), a sound's, tone's or speech's
request is answered only once it has played, from under a second to
19 s for a sound, and several seconds for speech, which is first
heard 1.5 to 2 s after it's sent. So `wait=True` holds a program up
that long, and a program that plays a sound and moves on hears it
play on. The robot plays one thing at a time: something new ends what
plays, after about 0.6 s, and `stop_audio` ends it after about 0.9 s.
What plays outlives its program. 11 of the sound names the SDK lists,
and its tones of one beat, aren't on the robot, which answers them
with an error the SDK drops, so the program hears nothing and isn't
told.

The robot's sounds are UBTECH's: the simulator can't ship them.
[0035](0035-the-view-shows-the-robots-screen-and-lights.md) keeps the
screen and lights as state of their own, which a program starting
leaves as it is and the view server sends as an event of its own; it
left audio for later. [0027](0027-vision-answers-as-late-as-the-robots.md)
paces the robot's delays, which the test suite turns off.

## Decision

- The simulator keeps what plays, one sound, tone or speech at a time,
  as the robot does: each built-in sound and tone plays for the
  robot's time, and its request is answered when it ends. Something
  new ends what plays, which is answered then, and then plays; a stop
  ends it. A program starting or ending leaves it playing.
- Speech is heard 1.5 s after its request, and its request is answered
  after a time worked out from its text: a fixed part, and a part for
  each character, a digit counting as several, as it's spoken as a
  word, and a Chinese character as several more. Fitted to English,
  Chinese and numbers on the robot. Speech ended before it's heard
  answers with the robot's error. Speech that would last past the
  robot's 60 s from its request is cut off then, and answers with the
  robot's error, with a warning, as the SDK drops the error. The
  longer wait before long text is heard isn't copied: it changes only
  when the view shows the words, and it varies with the network.
- A sound or tone the robot hasn't got answers at once with the
  robot's error, and a warning names it, once for each program. Uploaded
  files and recordings, which the simulator hasn't got, stay skipped,
  with the usual warning.
- How long a sound or speech plays is real time, as a move's is. The
  robot's delays (before speech is heard, before something new or a
  stop ends what plays) are paced as 0027's are, so the test suite
  doesn't wait for them.
- The view server sends what plays as an event of its own, with how
  long ago it started, as 0035's do.
- The view plays nothing. Its panel names what plays, under the
  screen, with a bar for the time it has left. On the 3D robot, rings
  spread across the floor round it while something plays, and a bubble
  above it, in the name tag's place, shows speech's words while
  they're heard, or a note and a sound's or tone's name, so sounds are
  told apart and not taken for speech.
- Volume, listening, speech recognition and sound direction stay
  skipped.

## Alternatives rejected

- Answering at once, as before: a program with `wait=True` would run
  ahead of the robot, and one playing sounds one after another would
  hear none cut off.
- Playing the sounds in the browser, the robot's or stand-ins (tones
  through Web Audio, speech through the browser's voice): the robot's
  are UBTECH's; the browser's voice doesn't last as long as the
  robot's; a browser plays nothing before a click on the page; and
  every computer watching would play them too.
- Timing speech by its words: Chinese has no spaces between them, and
  digits are spoken as several words.
- Copying the spread of speech's times between runs, or a first run's
  slower times: they change with the network, as vision's do (0027).
- Stopping what plays when a program starts, as 0021 starts the
  simulation again: the robot plays on.
- Rings round the robot's top facing the camera: as they spread they
  sink into the floor.
- The bubble beside the name tag: they'd cover each other from some
  angles.
- Pictures for each sound, such as an animal's emoji: they look
  different, or not at all, from one computer to the next.

## Consequences

- A program with `wait=True` waits as long as on the robot, and one
  without hears, in the view, the cut-offs the robot makes.
- The fake robot holds a request for as long as its sound plays, as it
  does a move's.
- Speech's times match the robot's to within about 1 s, for English,
  Chinese and numbers on one Mac's Wi-Fi; other languages, such as
  Japanese, are assumed to take as long as Chinese, untested.
- A student sees, in a warning, which of the SDK's sounds the robot
  hasn't got.
- The suite runs unpaced, so only one test checks the robot's delays.

## Revisit if

- Students want to hear sounds in the browser, or teachers want them
  kept silent.
- Robot software updates change the sounds, or their times.
- Speech in another language is found to take much longer or shorter
  on the robot.
