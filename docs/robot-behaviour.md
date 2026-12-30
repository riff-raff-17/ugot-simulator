# Robot behaviour

What the real robot does on its side of a request, which the SDK's
code doesn't show, and which the simulator copies. Everything here was
confirmed on a real robot; anything the simulator needs that isn't
here is tested on one before it's relied on.

## Requests

### Moving

- Every movement method whose name ends in `_times` (by time or by
  distance) doesn't return until the move has ended.
- In the `_times` methods, `unit` 0 is seconds, 1 centimetres and 2
  degrees. A distance or angle move at speed 0 returns at once; a
  timed one waits its time, its wheels still.
- A timed, distance or angle move ends early, and its request is
  answered, when a stop, another such move or `mecanum_motor_control`
  is sent. A continuous move or `mecanum_move_xyz` takes over its
  motion, but its request keeps waiting, past its time, until one of
  those is sent.
- Moving while turning (`mecanum_move_turn`, `mecanum_move_xyz`) drives
  an arc: the speeds are in the robot's own frame.
- Against a wall, a timed move ends on time. In a distance move the
  wheels keep turning against the wall, and when the move ends varies:
  a 20 cm move at 10 cm/s, which takes 2.55 s unblocked, ended after
  2.9 to 4.8 s, and once hadn't ended after 3 s.
- A continuous move keeps going until a request stops it. When a `.py`
  program ends, the SDK's cleanup sends stop requests and the robot
  stops; a notebook's program doesn't end when its cells finish, so the
  robot keeps moving.
- Linear speeds are in centimetres per second.
- `mecanum_move_xyz`: positive `y_speed` drives forward, positive
  `x_speed` strafes right, and `z_speed` is in degrees per second,
  positive turning left.
- `mecanum_translate_speed`'s angle is 0° straight ahead and positive
  to the right: 90° strafes right.

### Distance sensor

- The distance sensor reads centimetres to one decimal place, from 0
  to 250.0, and reads 250.0 with nothing in range; an ID with no
  distance sensor reads -1. It reads along the line straight ahead of
  its face: a wall square-on read 1 to 2 cm over at 20 and 50 cm, and
  3 over at 100. Paper at 1 cm read 2.2, and touching, 0.0. A wall at
  an angle reads the distance along that line, to 60° at least. A 7 cm
  bottle 50 cm ahead was seen with its centre 10 cm off that line, and
  not at 15.
- Turned past an object, it read the object until its nearest edge was
  this far off the line, whether the object was 2 or 7 cm wide:

  | Object                          | Behind it                 | Off the line |
  |---------------------------------|---------------------------|--------------|
  | 20 cm ahead                     | nothing nearer than 1.3 m | 8 to 10°     |
  | 50 cm ahead                     | nothing nearer than 1.3 m | 8 to 9°      |
  | 100 cm ahead                    | nothing nearer than 1.3 m | about 4°     |
  | 50 cm ahead                     | a wall 100 cm ahead       | about 4°     |
  | Two boxes 10 cm apart, at 50 cm | a wall 100 cm ahead       | 2 to 3°      |
  | Two boxes 20 cm apart, at 50 cm | nothing nearer than 1.5 m | 6 to 7°      |

  Then it read what was behind, or 250.0, with no distances in between.
  Aimed between the boxes, it read the wall, or 250.0 with none there.
  This was with the sensor 3.5 cm above the floor, where an uneven floor
  gave stray readings of 23 to 40 cm.
- Turned slowly past the edge of something against a wall, the wall at
  about 45° and 50 or 100 cm ahead, it read about the distance along its
  line, not the edge's: past a paper card, to within 1.5 cm, and past a
  book 3 cm thick, to within 3 cm. In an inside corner it read up to
  1 cm short at 50 cm, and 3 at 100.
- On the Engineer, with the arm down to pick something up in front of it
  (joints 2 and 3 at -20 and -50), it read 10.4 with the clamp closed
  and 8.4 with it closed on a 5 cm cube, and nothing nearby with it
  open. With the cube held higher, at 30 and -90 or at 45 and -45, it
  read nothing nearby.

### Gyro and attitude

- `read_gyro_data`'s yaw is in degrees from -180 to 180, rising as the
  robot turns left. It starts at 0 when the robot is switched on and
  follows every turn since, by hand too; a program connecting doesn't
  start it again. `gyro_z` is in radians per second, positive turning
  left. Acceleration is in m/s², z about 9.9 at rest. Flat, pitch and
  roll stay within 1.5° of 0.
- `get_attitude`, flat and still, reports only screen up, except its
  first reading after switch-on, which reports nothing. Turning and
  driving don't count as shaking.

### Motors

- `turn_motor_angle` and `turn_servo_angle` return straight away when
  `wait` is false; with `wait` true, the SDK itself sleeps for
  `duration_ms`.
- `turn_motor_speed` and `mecanum_motor_control` speeds are in RPM.
  `read_motor_speed` reports the speed the motor measures, about 10%
  under the speed set: 17 to 18 RPM at 20.
- `turn_motor_angle` turns to an absolute angle, by that angle less the
  one `read_motor_angle` would report, so 170 to -170 is nearly a whole
  turn, never the short way. `read_motor_angle` reports angles from
  -180 to 180, wrapping with each whole turn, from wherever the motor
  was at power-on. A motor's angle rises as it turns at a positive
  speed.
- Turned to 180 from 0, the front wheels read 179, and the same call
  again didn't turn them. Turned to -180, they read -180, once 179;
  the same call again turned the front left a whole turn and not the
  front right. Each was the same in two runs: a motor stops a little
  short of its angle or a little past it.
- From 180, turned to 90, both front wheels turned a quarter turn back,
  and from -180 to -90 too.

### Devices and model

- `get_peripheral_devices_list` reports each device's type, ID,
  firmware version and serial number.
- A device's ID is its port number followed by its place in the chain
  on that port: 12 is the second device on port 1.
- A robot built as a mecanum answers `getDeviceModel` with the name
  `mecanum`, and one built as an Engineer with `engineer`. The
  mecanum answers `getLanguage` with code 0 and language `Global`.

## Mecanum robot

### Wheels

Wheel motors, seen from above with the front at the top:

| Wheel       | ID | Positive speed drives it |
|-------------|----|--------------------------|
| Front left  | 11 | backwards                |
| Back left   | 31 | backwards                |
| Back right  | 41 | forwards                 |
| Front right | 61 | forwards                 |

`mecanum_motor_control` with four equal positive speeds drives the
robot straight forwards: at 60 RPM, about 25 cm/s, as 8 cm wheels
would.

Strafing right turns the front left and back right wheels forwards and
the others backwards. Turning left turns the left wheels backwards and
the right ones forwards.

On the floor, all four wheels at 20 RPM forwards for 2 s drove the
robot 17.5 cm; the front left alone mostly slipped, turning the robot
slightly right.

### Chassis moves

During a chassis move, `read_motor_speed` reports each wheel motor in
its own sign, below what 8 cm wheels need for the commanded speed: 18
to 21 RPM at 10 cm/s, where they need 23.9. Distance and angle moves
take about 0.5 s longer than distance over speed.

Below 5 cm/s, the least the SDK's docs give, in two runs: lifted, at
1 cm/s one wheel barely turned and every wheel read 0 RPM; from 2 cm/s
all four turned, reading 1 to 4 RPM at 2 cm/s, 3 to 6 at 3, 5 to 8 at 4
and 8 to 9 at 5. On the floor, 1 cm/s for 3 s didn't move the robot,
and its move returned after 3.9 s; 4 cm/s for 3 s moved it 8.8 cm.

`mecanum_turn_speed` at 45°/s turned at about 38.5°/s, by the gyro and
by eye; angle moves still turn the whole angle.

A chassis move (any `mecanum_` move but `mecanum_motor_control`)
holds all four wheels until `mecanum_stop`, even once a timed move has
ended. Meanwhile `turn_motor_speed`, `turn_motor_angle`, `stop_motor`
and angle readings leave the wheels as they are, beyond a jump of a
moment, and don't end a timed move; `stop_all_servos` neither stops a
move nor lets go of the wheels.

Otherwise each wheel keeps the speed it was last given:
`mecanum_motor_control` sets all four, and `turn_motor_speed`,
`turn_motor_angle` and `stop_motor` the wheels they name, the others
keeping theirs. `stop_all_servos` stops them all. After
`mecanum_motor_control`, `mecanum_stop` stops every wheel, those
`turn_motor_speed` set since included; without it, `mecanum_stop`
leaves wheels `turn_motor_speed` set turning. Reading a wheel's angle
stops it, and a `turn_motor_angle` in progress on it. A chassis move
takes over every wheel.

### Devices

Its devices, in the order it lists them: the battery (type `power`,
ID 71, firmware `1.0.17`), the wheel motors (type `motor`, IDs 41, 31,
11 and 61, firmware `V2.1.7_S_20230529`), and an infrared distance
sensor (type `Infrared`, ID 21, firmware `V1.1.8`).

### Measurements

Measurements, in centimetres: 29 long, 21 wide and 12 high overall,
wheels 8 in diameter and 3 wide, wheel centres 18 apart side to side
and 21 apart front to back. The controller block is 14 long, 9.5 wide
and 7.5 high, 4 above the floor, centred between the wheel centres
front to back. The camera and the distance sensor, the same size, are
stacked on the front; the two modules can swap places, and this build
has the camera on top. Both faces are 18 ahead of the back of the
controller block, the camera's centre 7.5 above the floor and the
distance sensor's 3. The readings above were taken with the distance
sensor on top.

The arms that hold the wheels are the same piece as the Engineer's link
from the shoulder to the elbow ([Arm parts](#arm-parts)). Measured on an
Engineer, with a ruler and calipers, to within a few millimetres: each
is 11.7 long, 0.35 to 0.4 of it the raised socket on its tip, 4.8 high,
and 2.4 across, or 3.4 round its motor. The motors' round ends are 4.7
in diameter, their centres 7.3 apart front to back and 6.15 above the
surface, and their outer faces 15.2 apart side to side. That puts a
motor's axis 7.2 from its wheel's.

Not measured: the sizes of the wheels' rollers and covers, and the
controller's shape within the block above.

## Engineer

The mecanum's chassis, with an arm on top of the controller, in front
of its screen: a column it turns on, then a shoulder and an elbow that
raise it, a wrist, and a clamp whose two fingers meet at the tip. In
photos of one robot, it stands straight up above the camera, the clamp
in line with the robot's middle. The readings on stopping, the clamp's
status, the arm's lengths and the devices are from one robot, on robot
software 1.15.2.1C with `ugot` 0.2.13. Those said to be from another
robot are without its software's version.

### Joints

The arm's joints, by `mechanical_joint_control` and
`mechanical_single_joint_control`, in degrees:

| Joint           | At 0                       | Positive turns it |
|-----------------|----------------------------|-------------------|
| 1, the column   | facing forward             | left              |
| 2, the shoulder | level                      | up                |
| 3, the elbow    | in line with the upper arm | up                |

With all three at 0, the arm points straight out in front. Both methods
return straight away, in about 0.02 s, with the arm still moving. Sent
again partway, they turn the arm from where it is, straight away.
Switched on, another robot's arm stayed where it was left.

`stop_all_servos`, sent 1 s into a 3 s rise, stopped the arm where it
was, and was answered after 0.53 s. The SDK sends the same request when
a program ends. `mecanum_stop` and `stop_chassis` left the arm rising.

### Clamp

`mechanical_clamp_close` and `mechanical_clamp_release` return straight
away too, in about 0.02 s. The clamp takes under 0.5 s from fully open
to closed (on another robot, about 0.5 s, and it was closed when that
robot was switched on). Fully open, its jaws are 7.5 cm apart (on
another robot, about 8) and the ends of its fingers about 10 cm; a 4 cm
and a 5 cm prop both fit between them.

`mechanical_get_clamp_status` reads 1 closed, closed on a cube
included, and 0 open.

`stop_all_servos`, sent as soon as the clamp was told to open or close,
didn't stop it: it opened and closed all the way.

### Reset

`mechanical_arms_restory` turns the joints to 0, -51 and 50: the arm
folded down, its jaws level and facing forward. It returns straight
away, in about 0.02 s. From 0, 45 and -45, the arm was still turning
0.4 s after, and there by 0.7. The clamp stays as it was: open, or
closed on a cube, which it kept.

### Positions

`mechanical_move_axis(r, h, theta, duration)` returns in 0.02 to 0.5 s,
with the arm still moving. `theta` is joint 1's angle, in radians,
positive to the left. `r` and `h`, in centimetres, are where the jaws
go: `h` up from the shoulder's axis, and `r` outwards from 6.7 behind
it, 0.6 ahead of where the column's middle was measured, with the elbow
bent up. Worked out so, with the lengths measured
([Arm lengths](#arm-lengths)), the joints' angles are within 1.5° of
what the servos read at all 11 positions tried.

For a position out of its reach, the arm stays still, and the answer is
the usual one, with code 0: 22, 10 and 24.9, 18.2 are too far for its
lengths, and 15, 10 would take joint 3 past 90°.

### Servos

The joints answer as servos too: joint 1 is servo 51, joint 2 is 52 and
joint 3 is 53. What `read_servo_angle` reads, and `turn_servo_angle`
turns to, is 90 less joint 1's angle, -80 less joint 2's, and joint 3's
own.

- `read_servo_angle` stops the joint where it is, as
  `read_motor_angle` does a wheel motor.
- `turn_servo_angle` and `mechanical_single_joint_control`, sent while
  the other was turning a joint, each took over straight away.
- `turn_servo_speed`'s speeds are in RPM, and a positive one raises the
  servo's angle. The elbow turned at about 1.5 RPM at 3, 3.5 at 5, 8.6
  at 10 and 20 at 20.
- `stop_servo`, sent partway up, stopped the arm, and it held its place,
  sinking 1° at most in 3 s, with `lock` on or off. With it off, one
  joint was loose to the hand.
- A failing servo doesn't say so. With one, joint 1 now and then stayed
  still or stopped partway, though the move was answered as usual, with
  code 0, and the servo's fault code read 0. On another arm,
  `read_servo_angle` gave `{}` at times, and `mechanical_move_axis` was
  once answered with code -102, `Robotic Arm does not exist`, which the
  SDK doesn't pass on. Where the joints are a moment after a move shows
  it.
- Not tested: a servo turned past its joint's range.

### Arm lengths

Read off the arm with a ruler, between the points its joints turn about:
7 cm from the shoulder to the elbow, and 11 from there to where the jaws
meet, the middle of their pads. The shoulder's axis was 17 above the
surface it stood on, and 3.2 behind the front wheels' tips, where the
jaws' positions below put it 4.7 behind.

Where the jaws were, by a ruler, in centimetres ahead of the front
wheels' tips, which are 14.5 ahead of the robot's centre, and above the
surface, with the clamp closed and the joints at each of these angles;
and where the lengths below put them:

| Joints 1, 2, 3 | Ahead, measured | Up, measured | Ahead, worked out | Up, worked out |
|----------------|-----------------|--------------|-------------------|----------------|
| 0, 90, 0       | -6.5            | 36           | -4.7              | 35.6           |
| 0, 0, 0        | 14              | not read     | 13.5              | 17.4           |
| 0, 7, 49       | 8.5             | 28           | 8.6               | 27.5           |
| 0, -17, 58     | 10.5            | 22           | 10.5              | 22.6           |
| 0, 0, -70      | 6.5             | 7            | 6.2               | 7.0            |
| 0, -20, -50    | 6.5             | 4.5          | 5.8               | 4.5            |
| 0, -30, -40    | 5.5             | 3            | 5.2               | 3.4            |
| 0, -35, -35    | 5               | 3            | 4.9               | 2.9            |
| 0, -40, -30    | 4.5             | 2            | 4.5               | 2.4            |
| 0, -45, -25    | 4               | 2            | 4.1               | 1.9            |

And with another arm, on the same robot:

| Joints 1, 2, 3 | Ahead, measured | Up, measured | Ahead, worked out | Up, worked out |
|----------------|-----------------|--------------|-------------------|----------------|
| 0, 90, 0       | -9.5            | 37           | -4.7              | 35.6           |
| 0, 0, 0        | 14.5            | 19           | 13.5              | 17.4           |
| 0, 45, -45     | 10              | 24           | 11.4              | 22.4           |
| 0, 30, -90     | 7               | 11.5         | 7.0               | 11.3           |

The lengths that fit them best: the shoulder's axis 9.8 ahead of the
robot's centre and 17.4 above the floor, 7.1 from it to the elbow's, and
11.1 from there to where the jaws meet. They put the jaws within 1 cm of
the first arm's readings, but 2 with it straight up, and within 2 of the
other's, but 5 with it straight up.

Open, the jaws' pads are nearer the arm: at 0, 0 and -70 and at 0, -20
and -50, they were 0.5 to 1 higher than closed.

The column's middle stands 2.5 ahead of the robot's centre, on its
middle line. By a ruler, the column's edges were 10 and 14.5 behind the
front wheels' tips. With joints 2 and 3 at 0 and -70, the jaws were 12
behind the tips with joint 1 at 90 and 11.5 with it at -90, where that
column puts them at 12. On both sides they were 7.5 out from the wheels
and 6 up, where it puts them at 7.7 and 7.

From the back of the column to the shoulder's axis was 8.8. That puts
the axis 6.4 ahead of the column's middle, where the lengths above put
it 7.3 ahead. Moving the column to match would put the jaws further from
the readings with joint 1 turned.

To pick up, with joints 2 and 3 at -35 and -35, the clamp held a 4 cm
ball, by about a third of the way down it, and a 5 cm cube. At -20 and
-50 it closed above the ball.

### Arm parts

Measured by a collaborator, in centimetres:

- The column is 4.8 across, and the piece from it to the shoulder 6.1
  across at its widest and 2.3 at the shoulder, where it's 3.8 high.
- The link from the shoulder to the elbow is 11.8 long overall, 4.8 high
  and 2.3 across, or 3.3 round the shoulder's servo.
- The clamp is 14.6 long closed, from the back of the elbow's servo to
  the ends of its fingers. Its body is 3.6 across and 3 high, and its
  fingers 1.2 high, with pads 2.2 long.

### Arm devices

It lists ten devices: the mecanum's six ([Devices](#devices)), three
servos (IDs 51, 52 and 53, firmware `V2.1.9_T_20231110`), and the clamp
(type `Clamp`, ID 51, firmware `V1.2.7`).

## Controller

### Screen

- The screen, on top of the controller, is 5 cm along the robot and
  4 cm across. Until a program draws on it, it shows the robot's own
  touch menu. Touching it brings the menu back, ending what a program
  drew, background colour included, and so does `stopDisplayUI`, which
  the SDK never sends. A program connecting or ending leaves the screen
  as it is.
- Every `screen_` request was answered at once, in 0.01 to 0.16 s
  (once 0.33 s): `success`, and `Ok.` for `screen_display_emotion`,
  before its emotion played. A name it doesn't know also answered
  `Ok.`, and showed nothing.
- `screen_clear` makes the screen black, but keeps its background
  colour: the next text brings it back, on its own (seen twice). Text
  is drawn with its tops towards the robot's right, from the screen's
  corner at the robot's front right, reading towards its back; capitals
  are about 3 mm high. `screen_print_text` carries on the line, and
  `screen_print_text_newline` starts a new line after its text. A line
  holds 35 digits, and longer text wraps. 12 lines and three quarters
  of another fit; past that, the text scrolls up, the newest line at
  the bottom. `screen_display_background` fills the screen with its
  colour behind the text already there, which stays.
- An emotion covers the screen with a blue of its own, its eyes white
  and outlined in orange, upright for someone behind the robot (the
  UBTECH label below the screen is at the back). It starts with the
  screen flashing pale blue. Once it ends, the text and background
  under it show again, with a background sent while it played. Played
  once, emotions lasted, from a video, to about 0.5 s:

  | Emotion        | Lasted | Shows                                        |
  |----------------|--------|----------------------------------------------|
  | WakeUp         | 6.5 s  | eyes opening, blinking, looking around       |
  | Smile          | 3 s    | eyes arched into a smile                     |
  | Doubt          | 2.5 s  | eyes tilted, a small mark beside them        |
  | Search         | 3.5 s  | eyes looking left and right                  |
  | Breathe        | 6 s    | eyes slowly fading pale and back             |
  | Blink          | 1 s    | one blink                                    |
  | Resist         | 2.5 s  | eyes turned away and slanted                 |
  | Love           | 3 s    | heart eyes, small hearts floating up         |
  | Anger          | 3 s    | flat-topped eyes, an anger mark              |
  | Proud          | 2 s    | eyes looking up, an arc above them           |
  | Ticklish       | 3 s    | squinting, laughing eyes                     |
  | Weakness       | 4 s    | drooping eyes, with no orange outline        |
  | Sleep          | 5.5 s  | eyes slowly closing                          |
  | SleepCirculate | 2.5 s  | no eyes, a "z" drifting up                   |
  | Switch         | 0.5 s  | a pale flash alone                           |

- Text sent while an emotion plays once ends it, and shows. An emotion
  on a loop goes on until another emotion is sent, which then plays in
  its place: text sent meanwhile doesn't show, and neither a background,
  `screen_clear` nor a program ending stops it (each seen once or
  twice).

### Lights

- Four strips, each in the middle of one side of the controller block,
  near its top, facing out: a short one on the front and on the back,
  in the slot above the window there, and a longer one along each side,
  under the ports. The SDK's light IDs don't follow the robot: 0 (`top`)
  is on its right, 1 (`left`) the front, 2 (`right`) the back and 3
  (`bottom`) the left.
- `show_light_rgb` sets the strips it names and leaves the others as
  they are, at a brightness that falls with the values: red 60 was dim,
  10 dimmer, 0 off. `show_light_rgb_effect` sets all four: effect 0
  steady, 1 off, 2 breathing, about once a second and fully dark
  between, and 3 flashing, about 1.4 times a second, as long on as
  off. Setting one strip while all four breathe stops the breathing:
  the other three stay lit, steady. Each request answered `success` in
  0.01 to 0.05 s.
- No light is on until a program sets one. A program connecting leaves
  the lights as they are; one ending turns them off, through the SDK's
  cleanup, and one killed leaves them on.

### Audio

- `play_sound` and `play_tone` send a sound by its name; `play_tone`'s
  is its note and beat, as `C5-1-4`. Without `wait`, the SDK sends the
  same request from a thread of its own. The request is answered
  `success` once the sound has ended. Seconds to the answer, at volume
  100, from one of each (the dog's four alone: 1.32 to 1.39):
  - Animals: bear 1.6, bird 0.8, chicken 3.1, cow 2.4, dog 1.3,
    elephant 2.9, giraffe 1.6, horse 1.3, lion 3.2, monkey 0.9, pig
    1.1, rhinoceros 1.6, sealions 2.0, tiger 2.2, walrus 1.1.
  - Commands: complete 3.2, cover 2.1, move 4.8, received 2.7, support
    2.3, transfiguration 2.7, yes 1.8.
  - Emotions: happy 1.7, yawn 2.7, snoring 3.7, surprise 2.2, angry
    3.2, fail 4.9, lose 2.1, doubt 1.7, nonsense 2.5, cheerful 2.7,
    flexin 19.2.
  - Machines: ambulance 6.6, doorbell 2.7, engine 3.0, laser 2.7,
    meebot 1.4, ringtones 3.5, robot 3.2, wave 3.4.
- Tones go from C5 up a scale to C6. Seconds to the answer by beat,
  from four of each on C5: an eighth 0.66 to 0.72, a half 0.68 to 0.74,
  two beats 2.31 to 2.57. A quarter took 0.79 to 1.07 on C5 and 0.79
  to 1.35 on the other notes. Each beat's tones sounded alike, and
  longer beats longer, though their answers don't all show it.
- The SDK's other sound names aren't on the robot: acting cute, come
  and play, london bridge, yankee doodle, busy tone, car horn, car
  horn1, police car 1, police car 2, telephone call, touch tone. Nor
  is a tone of one beat (`play_tone(tone, 3)`, `C5-1`), on any note,
  nor C4. Those names, any other the robot hasn't got, and an uploaded
  file or a recording that isn't there are answered `code -1`, `File
  is not exist!`, in 0.02 to 0.2 s, and play nothing.
- `play_audio_tts`, in either voice, is heard 0.7 to 2.5 s after its
  request, half the time 1.5 to 2.0 s, by a press of Enter, and is
  answered `success` once the speech ends. In the last of three runs:

  | Text                                                    | Answered after |
  |---------------------------------------------------------|----------------|
  | Hello                                                   | 3.9 s          |
  | Hello, I am a robot. (5 words)                          | 3.7 s          |
  | This is a long sentence that will be stopped... (12)    | 5.6 s          |
  | Hello, I am a robot. I can drive, see and talk... (20)  | 9.3 s          |
  | 你好，我是机器人。                                        | 4.1 s          |
  | 我是一个机器人，我会开车，会看东西，也会说话。               | 7.6 s          |
  | 12345 (said "twelve thousand, three hundred forty five") | 5.3 s         |
  | Pi is 3.14, and 7 times 8 is 56.                        | 6.3 s          |

  In another run, the 5-word sentence took 3.6 to 4.6 s and the 12-word
  one 5.2 to 5.3 s; in one slower all through, the 5-word sentence took
  3.9 to 6.1 s and the 20-word one 10.0 s. Empty text is answered `code
  -1`, `parameter is error!`, at once, and nothing is heard.
- Speech is cut off 60 s after its request, mid-word, and answered
  `code -1`, `network timeout`. Longer text is heard later, so less of
  it is spoken by then. Counted text, "Number 1. Number 2. ...", each
  number taking about 1.35 s to say:

  | Text            | Heard after | Answered after            | Last number heard |
  |-----------------|-------------|---------------------------|-------------------|
  | 254 characters  | 2.2 s       | 34.3 s, `success`         | 24, all of it     |
  | 507 characters  | 9.8 s       | 60.2 s, `network timeout` | 36 of 47          |
  | 1002 characters | 14.2 s      | 60.9 s, `network timeout` | 34 of 92          |
- A sound or speech sent while another plays ends it 0.4 to 0.8 s
  later and then plays in full; the ended one's request is answered
  then, `success`, or for speech not yet heard, `code -1`, `Something
  is error`. Seen for sounds over sounds and speech, and speech over
  sounds and speech, two to four times each; once, the dog over a
  sound wasn't heard, though its request took as long as after the
  others.
- Speech sent on every pass of a loop, without `wait`, didn't slow the
  distance readings in it, in two runs: a median of 20 to 23 ms, as with
  no speech, and 143 at most. Sent about 8 or 45 times a second, "Hello"
  was never heard, and each request was answered `code -1`, `Something
  is error`, mostly within 0.5 s, though in one run some took up to
  5.2 s. Sent once a second, it was heard two or three times in six.
- `stop_audio` ends what plays straight away, as heard. Its request,
  and the one it ended, are answered 0.4 to 1.7 s after it was sent,
  most often about 0.9 s. With nothing playing, it's answered `success`
  in 0.02 to 0.64 s.
- A sound goes on playing when its program ends, when the program is
  killed, and when another program connects. The SDK's cleanup sends a
  stop only once a program's audio connection is let go, which the
  SDK's thread for a sound playing without `wait` keeps.
- `set_volume` takes effect at once: `get_volume` then answered the
  volume set, exactly, for 100, 75, 50, 40, 33, 30, 1 and 0. A sound was
  quieter at 50 than at 100, and at 20 than at 50. At 0 it was silent,
  though its request took as long, and `isMute` stayed false.
  `setVolume` answers `success`, with volume 0 whatever it set. The
  volume stays as set when the program that set it ends, when another
  starts, and when the robot is switched off and on.

## Camera

On robot software V1.15.2.1.

### Pictures

- Before `open_camera`, `readCameraData` answers code -1, `failed`, and
  `read_camera_data` returns `None`. `open_camera` gives a client ID,
  counting up across programs (1, later 17). Then `readCameraData`
  answers code 0, `success`, with `nDataLen` the JPEG's size in bytes.
  Right after `open_camera`, a read sometimes brings nothing.
- A program that ends closes the camera, through the SDK's cleanup.
  One killed first leaves it open: the next program's reads bring
  pictures without `open_camera`, until `closeCamera` with the killed
  program's client ID closes it (seen once).
- Pictures are 640 by 480 colour JPEGs, 4:2:2, with quality 20's
  quantization tables rounded down, 12 to 14 KB. A read takes 11 to
  82 ms over Wi-Fi, a median of 23 ms with reads 0.05 to 1 s apart and
  about 78 ms 3 s apart; the first after opening about 0.3 s. Each read
  brings a new picture, even back to back.

### Calibration

- Its calibration, from the AprilTag bearings below: a focal length of
  456 pixels, centred at (320, 240), so it sees 70° across and 56° up
  and down. On top of this build it points about 2° below level, and
  sees the floor from 12.5 cm ahead of its face. Things placed
  straight ahead, from 30 cm to 1.5 m, showed at x 335 to 349, as if
  it pointed about 2.5° left.

### Vision

Vision, by `doModelInference`, whose `data` is JSON, with boxes as
`[x, y, width, height]` in the picture's pixels, and `null` when
nothing is seen:

- A model that isn't loaded answers code 1006, `get pic failed!`, and
  the SDK returns its empty result. So does one just loaded, whichever
  model it is, when no model was loaded before it: for 0.5 to 1.7 s
  after a program's first load, though 6 of 25 answered at once, and
  for 0.75 to 1 s after a load 1 to 3 s after every model was released.
  Loaded straight after a release, 12 of 14 answered at once, and the
  others after 1.4 s, or up to 1.7 in other tests. One loaded in
  another's place, with no release, answered as soon as the load was
  answered, in 0.06 to 0.3 s, a median of 0.15, and so did one loaded
  15 s after the last read. The line model answers code 1, `failed`,
  with data `null`, until `set_track_recognition_line` sets its line
  type, and again once it's released, by name or with every model, and
  loaded again. Set with the line model not loaded, the line type
  answered code 1007, `Model has not been loaded!`, and wasn't kept:
  loaded, the model answered code 1. Twice, line and text recognition
  answered 1006 for minutes while the program also read pictures;
  released, loaded again and read without pictures, they worked.
- An answer takes its model's time every time, not just what's left of
  it since the last. Answers that run no model took the network's time
  alone, 15 to 45 ms. Over Wi-Fi from a Mac, medians in milliseconds,
  by the time between reads:

  | Model             | Back to back | 0.05 to 1 s | 3 s |
  |-------------------|--------------|-------------|-----|
  | AprilTag          | 174          | 195         | 256 |
  | Colour            | 79           | 99          | 154 |
  | Single-track line | 42           | 63          | 109 |
  | Face              | 88           | 127         | 189 |
  | Face attributes   | 91           | 132         | 177 |
  | Gestures          | 93           | 134         | 202 |
  | Text              | 176          | 185         | 241 |
  | Pose              | 70           | 94          | 147 |

- Two requests for one model at once both answered code 103 after
  166 ms. After that, every inference and every model load answered
  107, `Call not found.`, in that program and the next, until the robot
  was restarted; pictures still came (seen once). With colour loaded
  and then AprilTag by a second `load_models`, colour answered code 1
  at once (seen twice).
- Models loaded in one `load_models` call all answered (the two face
  models, and colour with AprilTag), and loading a
  model already loaded didn't make it wait again. A `load_models` call
  put the models loaded before it but not in it out of use: they
  answered code 1, `failed`, with data `null`. Face attributes did
  after a load of face recognition alone, as
  `face_recognition_add_name` sends, and both face models after a load
  of colour (each seen once). A model out of use answered again once
  it was loaded again; the line model, though, had forgotten its line
  type, and answered code 1 until it was set again. Releasing colour
  left the line model, out of use, answering 1006 (seen twice). With
  face recognition not loaded,
  `getAllFace` and `deleteFeature` still answered, and
  `extractionFeatureAndSave` answered code 1007, `Model is not
  loaded!`.

### Colour recognition

- Colour recognition reports every object it sees, each with its
  `color`, its `shape` (`ball` or `square`), its box (`position`) and
  `area`, without `open_camera`, in no order of size; the SDK keeps
  the largest. It named red, orange, yellow, green, blue and purple;
  cubes with rounded edges came out as balls. `area` is 1 to 4% more
  than width × height, and the SDK works out width × height instead.
  Boxes run 2 to 13 pixels past the object, most at its top.
- It reports an object cut off at the picture's edge, from x 0, and
  one partly hidden by what shows: half a ball 50 cm ahead, but not a
  quarter. A red ball and a red cube touching, or one behind the
  other, came out as two. By distance from the camera's face to the
  object's nearest side, straight ahead, with sizes in pixels:

  | Object              | Ahead  | Width    | Height   | Centre, down | Reported     |
  |---------------------|--------|----------|----------|--------------|--------------|
  | Red ball, 4 cm      | 30 cm  | 60 to 71 | 60 to 71 | 302 to 304   | every read   |
  | Red ball, 4 cm      | 50 cm  | 37 to 42 | 40 to 42 | about 262    | every read   |
  | Red ball, 4 cm      | 60 cm  | 40 to 41 | 37 to 40 | about 260    | every read   |
  | Red ball, 4 cm      | 1 m    | 24 to 27 | 24 to 26 | about 247    | every read   |
  | Red ball, 4 cm      | 1.5 m  | 18       | 18       | about 240    | 1 read in 4  |
  | Red ball, 4 cm      | 2 m    |          |          |              | never        |
  | Red cube, 3 cm side | 30 cm  | 54 to 56 | 57 to 59 | about 312    | every read   |
  | Blue cube, 5 cm side| 1.5 m  | 19 to 21 | 20       | about 238    | 2 reads in 4 |
  | Blue cube, 5 cm side| 2 m    |          |          |              | never        |

### AprilTag recognition

- AprilTag (`apriltag_qrcode`) reads tag36h11 tags. For each, it
  reports `id`; `center`; `position`, the black square's box;
  `bearingAngle`, atan((centre − 320) / 456) across and
  atan((centre − 240) / 456) down, in radians; `instance`, its distance
  in metres if its black square were 5, 7 or 10 cm across (one reading
  in the ratio 5 : 7 : 10); and `pose_ypr`, in radians: about π
  upright, then its turn about the picture's up, positive with its face
  towards the picture's left, then its lean, positive with its top
  towards the camera. With none, `null`; two came largest first. A
  printed 5 cm card, its black square 4.1 cm, 30 cm ahead read 0.38
  for 5 cm: the true distance × 5/4.1.
- That tag was reported 16 pixels across, 1.25 m away, every read, and
  never at 1.5 m; still reported turned about 75° (68° by its own
  reading). With any part hidden (a cube on a corner, a pencil across
  the middle or the black edge) it wasn't. All of it showing, it wasn't
  within 26 pixels of the picture's right side, and was at 42; it was
  at 75 pixels from the left side, and at 22 from the bottom.

### Line following

- Single-track line following, on black tape 2 cm wide, reports the
  line's points on rows about 445 and 351, about 15 and 26 cm ahead of
  the camera, and an `offset` of 320 less their mean x; every x was
  even. On a row across a Y's two branches, the point is between them.
  With the line ending before the far row, or turning a right angle,
  the far point took the near one's x. So it did, to within 8 pixels,
  with a corner's bar 23 to 29 cm ahead, lying right across the far row
  at 23 and 24. Nearer, with the bar 12 to 14 cm ahead, lying across the
  near row, the near point stayed within about 25 pixels of the middle
  of the line's own piece, and the far one within 24 of the near one.
  With it 15 and 16 cm ahead, just above the near row, the far point was
  pulled towards it, by 6 to 108 pixels, differing between readings with
  the robot still. With the line starting past the
  near row, 20 cm ahead, across the far row alone, no line was
  reported at all, straight or turned 20°, in every read of two runs.
  On a grey concrete floor, a line from 10 cm ahead, across both rows,
  was found in 5 reads of 9. Now and then both rows were
  about 15 pixels lower. With no line, the points are `[-1, -1]` and
  the offset -1. Slid 2 cm to its left, the offset fell by 42; 2 cm to
  its right, it rose by 49.
- A junction whose centre is 15 or 20 cm ahead adds a `traffic_sign`
  120 by 84 pixels around it: label 1 for a Y, seen from its stem or
  along a branch, and for a T, from its stem or along its bar; 0 for a
  crossroad. 25 cm or more ahead, neither is seen, nor a crossroad
  10 cm ahead, below the picture; a Y 10 cm ahead, its branches alone
  showing, came out as a crossroad. A right-angle corner is no
  junction.
- Set to a double track, line following reports a single line as a
  double one, with `double_start` and `double_end`.

### Faces

- Face recognition (`face_recognition`) reports each face with its
  `name`, `confidence` and `position`. Two came in no order of size or
  place; the SDK sorts them largest first. A registered face came with
  its name at 0.81 to 0.96; another came with `""` and 0, which the SDK
  calls a stranger. A different face came as a registered one at 0.75
  to 0.80, up close, and as a stranger from farther.
- On a printed face 5 cm from ear to ear and 6 cm from chin to the top
  of its hair, the box was about 3.8 cm across and 4.7 high: 54 to 61
  by 64 to 75 pixels at 30 cm, 82 to 90 by 101 to 116 at 20, and 105
  to 118 by 139 to 148 at 15; none was found at 35 cm or farther. On a
  print 10 cm by 14 cm, it was about 8.5 cm across: 95 by 118 pixels
  at 40 cm, 64 by 74 at 60 and 51 by 60 at 75; none at 80. The least
  found alone was 50 pixels across, and 43 beside a larger face. One
  with its box at x 43 was found, but not 3 cm farther left, past the
  picture's side. Turned 30° it was found, its box as wide as square on
  (58 to 61 pixels at 30 cm); turned 45° or more, or with
  its lower half, its left half or its eyes hidden, it wasn't.
- Face attributes (`face_attribute`) report each face's `gender`,
  `mask`, `emotion` and `position`. Faces were found as far away as
  face recognition finds them, and still turned 45°, the printed face's
  box then 50 to 52 pixels across at 30 cm.
  - `mask`: 0 with a mask over nose and mouth; 1 without one, with
    glasses, or with a hand over the mouth. With it under the nose, 2,
    and on the chin, 1, in two runs of a test; in another, each the
    other way round. The SDK names 1 "not worn properly" and 2 "no
    mask", which these answers read the other way round.
  - `emotion`: 0 for angry faces, 1 for smiling, 2 for calm and 3 for
    surprised, every read, each face held until it was read; faces
    changing while they were read came out wrong.
  - `gender`: 0 or 1, which stayed the same for one face, but not
    always.
- `face_recognition_add_name` uploads its picture to `vision/picture`
  on port 7000, answered `{"code": 0, "msg": "success."}`. It then
  sends `setModelPara`, invoke `extractionFeatureAndSave`, with
  `{"img", "name"}`: code 0 and the face's box as
  `{"position": [...]}`, or with no face in the picture code 1,
  `Can not find face`, data `null`. Just registered, the face came by
  its name at 0.87 to 0.96. `getAllFace` lists the names, which stay on
  the robot. `deleteFeature` removes one, answering code 0 also for a
  name that isn't there; the deleted face came as a stranger.
- A picture uploaded under a name already used takes its place: after a
  blank one, `7.jpg` was answered `Can not find face` (replacing seen
  twice). Nothing in the SDK deletes an upload.
- Names with `\` or a leading space registered, and were listed and
  recognised as typed. For a name with `"`, the SDK's upload sends the
  file name with `%22` in its place, which the robot keeps, so
  `extractionFeatureAndSave` answered code 1, `Pic file is not exist`,
  as it does for any picture not uploaded. `""` answered code 1008,
  `Name  is empty` (two spaces), and wasn't registered. `deleteFeature`
  answered `""` with code 1008, `There is no name!`, and a name with
  `"`, not registered, with code 1, `delFace operate database failed!`
  (each seen once).
- The name 7, a number, registered the face, which came as `"7"`, as it
  was listed; `deleteFeature` deleted it by the number 7 and by `"7"`
  (each seen once). A face registered under two names came as one or the
  other from one reading to the next.

### Gestures

- Gesture recognition (`gesture`) reports one hand: `gesture`,
  `confidence`, `position` in fractions of a pixel, and 21
  `keypoints`. With none: `gesture` `""`, confidence 0, position
  zeros, and no key points.
  - Labels: `stone`, `scissor`, `palm`, `ok`, `good` (thumbs up),
    `chaping` (thumbs down), `1`, `3`, `4`, and the UGOT app's
    gesture chart's `6`, `7`, `8` and heart, as `heart_two`; plus
    `" "` for hands it wasn't sure of. The SDK names the first five and
    returns `''` for the rest. The chart's 9, the index finger up and
    hooked, came as nothing, once as `1`. A scissors hand once came as
    `8`.
  - An open hand came as `palm` from the front, from the back and
    turned 30°; turned 60°, as `" "`. Pointing down, or making the
    phone sign, nothing.
  - The chart's 6 (thumb and little finger out), upright or tipped as
    the chart shows it, came as `6` at 30 cm; at 60 cm as `6` at 0.5
    to 0.72 or `" "`, and at 1 m mostly `" "`, once `8`. 7 (thumb,
    index and middle fingertips pinched, seen from the side) came as
    `7` at 30 cm and at 1 m every read, and at 60 cm in 1 read of 3.
    8 (index pointing sideways, either way, thumb up) came as `8` at
    30 cm, 60 cm and 1 m every read, its box 124 by 112 pixels at
    60 cm and 72 by 65 at 1 m. Turned about 30°, still in view, none
    of 6, 7 and 8 was found at all (each seen once).
  - Both hands making a heart, fingers touching at the top and thumbs
    at the bottom, came as one answer, `heart_two` at 1.0, with
    `keypoints_2` and a box around both: about 355 by 170 pixels at
    30 cm, 170 by 91 at 60 cm and 105 by 64 at 1 m, every read, and
    still turned 30°. `keypoints` was the hand on the picture's right
    in 10 reads of 16 and the left in 3; in the other 3, both were the
    left hand. One hand's half of it came as `chaping`.
- An open hand's box, held with its fingers to the picture's left, as
  its key points show, was about 18 cm across and 15 high: 265 by 219
  pixels at 30 cm, 134 by 119 at 60 and 82 by 73 at 1 m, every read.
  At 1.5 m, 51 to 57 pixels across, it came as `palm` or `ok` in one
  run, and not at all in another. Cut off at the picture's side, it
  still came, from x 0; mostly cut off, as `good`. Half hidden, it was
  still `palm`. Two hands came as one answer with one hand's gesture,
  sometimes with `keypoints_2` and a box around both.

### Text recognition

- Text recognition (`word_recognition`) reports `words`, one entry for
  each line, and a `score` of 0.76 to 1. With none, `{"score": 0}`,
  which the SDK returns as `''`. It reads any text in view, such as a
  sign in the background.
- Lines came bottom line first: on one card; on two cards one above
  another, either way round, touching or 3 cm apart; on two side by
  side at different heights, either way round; and on three one above
  another in two orders. "Left" over "Right" over "Start" came as
  "Start", "Left", "Right" (seen once). Words on two cards side by side
  at one height came as one entry, joined by a space; on two cards
  8.7 cm wide, as two, the right one first (each seen once).
- "Start", in capitals 1.3 cm high and 3.7 cm wide in all, was read
  from 15 to 50 cm. At 55 cm it was read partly (`Star`, `Stan`), in
  another run not even at 50 cm, and never at 60 or farther. In
  capitals 2.3 cm high and 7 cm wide, it was read every time at 80 and
  90 cm, and in 5 reads of 9 from 1 to 1.2 m, some as `Star` or
  `start`. It was read 21 cm to the left at 30 cm, near the picture's
  side, and turned 45°; not turned 60°, upside down or on its side.
  With its last two letters hidden, it read `Sta`; with their lower
  half hidden, nothing.

### Pose

- Pose recognition (`human_pose`) reports each person with a `score`, 1
  in every read, and 18 points as `keypoint`, in the order of the SDK's
  `E_Vision.Pose`, `{"x": -1, "y": -1}` for one it doesn't give. With
  nobody, `null`. The SDK leaves out the neck, and makes -1 a 0. Right
  and left are the person's own, with their back turned too. Points
  moved by up to about 10 pixels between reads of someone standing
  still.
- Several people came largest first, by the box round their points, in
  56 reads of 56, whichever side the nearer one was on.
- The camera 83 cm up, a person 178 cm tall was found every read from 50
  cm to 4 m, the farthest tried: facing it, side on, with their back
  turned, squatting, and with one arm or both up or out, each arm where
  it was.
- Joints hidden behind something mostly came all the same, about where
  they were: legs or one shin behind furniture, a hand behind the back,
  a face behind paper. A body hidden from the chest down came whole, as
  if standing. Ankles behind the edge of the robot's own table came as
  -1 in 35 reads of 35 in one run, and in 3 of 5, one or both, in
  another. Turned away, eyes came as -1, and the far eye and ear side
  on.
- Joints outside the picture mostly came as -1: at 50 cm, only elbows,
  wrists, hips and knees were given. Not always: at 1 and 1.25 m the
  shoulders, above the picture, came just inside its top; at 75 cm, and
  in one run at 1 m, a face came as low as the shoulders or lower. What
  looked like someone half past the picture's right side came with as
  few as 6 points, some up to 11 pixels past it.
- The robot on the floor, its camera 8 cm up, a person 172 cm tall came
  with each arm where it was, down, out or up, sitting 3 m away (25 reads
  of 25) and standing 4 m away (20 of 20). Standing 3 m away, their head
  was above the picture and their shoulders at its top: right and left
  came swapped in 5 reads of 25, and hands raised above the picture came
  inside it, near the shoulders.
- One person sometimes came twice, whole and again with fewer points:
  with their legs hidden, in 5 reads of 10.
- A drawn person was found too. 11.5 cm tall on a phone, it was found
  every read from 23 to 51 cm, about 100 pixels tall, its nose and
  ankles as far apart as the drawing's within 10 pixels; and not at 55,
  60 or 67 cm. Turned 30° it was found in 3 reads of 5; turned 45° or
  60°, never. Its raised arm came as lowered in 18 reads of 18.
- A photo of a face alone came as a person: face, neck and shoulders,
  the rest -1.
