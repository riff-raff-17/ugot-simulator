# Robot behaviour

What the real robot does on its side of a request, which the SDK's
code doesn't show, and which the simulator copies. Everything here was
confirmed on a real robot; anything the simulator needs that isn't
here is tested on one before it's relied on.

## Requests

- Every movement method whose name ends in `_times` (by time or by
  distance) doesn't return until the move has ended.
- In the `_times` methods, `unit` 0 is seconds, 1 centimetres and 2
  degrees. A distance or angle move at speed 0 returns at once.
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
- `turn_motor_angle` and `turn_servo_angle` return straight away when
  `wait` is false; with `wait` true, the SDK itself sleeps for
  `duration_ms`.
- Linear speeds are in centimetres per second.
- `mecanum_move_xyz`: positive `y_speed` drives forward, positive
  `x_speed` strafes right, and `z_speed` is in degrees per second,
  positive turning left.
- `mecanum_translate_speed`'s angle is 0° straight ahead and positive
  to the right: 90° strafes right.
- The distance sensor reads centimetres to one decimal place, from 0
  to 250.0, and reads 250.0 with nothing in range; an ID with no
  distance sensor reads -1. It reads along the line straight ahead of
  its face: a wall square-on read 1 to 2 cm over at 20 and 50 cm, and
  3 over at 100. Paper at 1 cm read 2.2, and touching, 0.0. A wall at
  an angle reads the distance along that line, to 60° at least. A 7 cm
  bottle 50 cm ahead was seen with its centre 10 cm off that line, and
  not at 15.
- `read_gyro_data`'s yaw is in degrees from -180 to 180, rising as the
  robot turns left. It starts at 0 when the robot is switched on and
  follows every turn since, by hand too; a program connecting doesn't
  start it again. `gyro_z` is in radians per second, positive turning
  left. Acceleration is in m/s², z about 9.9 at rest. Flat, pitch and
  roll stay within 1.5° of 0.
- `get_attitude`, flat and still, reports only screen up, except its
  first reading after switch-on, which reports nothing. Turning and
  driving don't count as shaking.
- `get_peripheral_devices_list` reports each device's type, ID,
  firmware version and serial number.
- A device's ID is its port number followed by its place in the chain
  on that port: 12 is the second device on port 1.
- `turn_motor_speed` and `mecanum_motor_control` speeds are in RPM.
  `read_motor_speed` reports the speed the motor measures, about 10%
  under the speed set: 17 to 18 RPM at 20.
- `turn_motor_angle` turns to an absolute angle, by that angle less the
  one `read_motor_angle` would report, so 170 to -170 is nearly a whole
  turn, never the short way. `read_motor_angle` reports angles from
  -180 to 180, wrapping with each whole turn, from wherever the motor
  was at power-on. A motor's angle rises as it turns at a positive
  speed.
- A robot built as a mecanum answers `getDeviceModel` with the name
  `mecanum`, and `getLanguage` with code 0 and language `Global`.

## Mecanum robot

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

During a chassis move, `read_motor_speed` reports each wheel motor in
its own sign, below what 8 cm wheels need for the commanded speed: 18
to 21 RPM at 10 cm/s, where they need 23.9. Distance and angle moves
take about 0.5 s longer than distance over speed.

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

Its devices, in the order it lists them: the battery (type `power`,
ID 71, firmware `1.0.17`), the wheel motors (type `motor`, IDs 41, 31,
11 and 61, firmware `V2.1.7_S_20230529`), and an infrared distance
sensor (type `Infrared`, ID 21, firmware `V1.1.8`).

`mecanum_turn_speed` at 45°/s turned at about 38.5°/s, by the gyro and
by eye; angle moves still turn the whole angle.

On the floor, all four wheels at 20 RPM forwards for 2 s drove the
robot 17.5 cm; the front left alone mostly slipped, turning the robot
slightly right.

Measurements, in centimetres: 29 long, 21 wide and 12 high overall,
wheels 8 in diameter and 3 wide, wheel centres 18 apart side to side
and 21 apart front to back. The controller block is 14 long, 9.5 wide
and 7.5 high, 4 above the floor, and the motors are 4 in diameter. The
camera and the distance sensor, the same size, are stacked on the
front; the two modules can swap places, and this build has the camera
on top. Both faces are 18 ahead of the back of the controller block,
the camera's centre 7.5 above the floor and the distance sensor's 3.
The readings above were taken with the distance sensor on top.

## Camera

On robot software V1.15.2.1.

- Before `open_camera`, `readCameraData` answers code -1, `failed`, and
  `read_camera_data` returns `None`. `open_camera` gives a client ID,
  counting up across programs (1, later 17). Then `readCameraData`
  answers code 0, `success`, with `nDataLen` the JPEG's size in bytes.
  Right after `open_camera`, a read sometimes brings nothing.
- Pictures are 640 by 480 colour JPEGs, 4:2:2, with quality 20's
  quantization tables rounded down, 12 to 14 KB. A read takes 11 to
  82 ms over Wi-Fi, a median of 23 ms with reads 0.05 to 1 s apart and
  about 78 ms 3 s apart; the first after opening about 0.3 s. Each read
  brings a new picture, even back to back.
- Its calibration, from the AprilTag bearings below: a focal length of
  456 pixels, centred at (320, 240), so it sees 70° across and 56° up
  and down. On top of this build it points about 2° below level, and
  sees the floor from 12.5 cm ahead of its face. Things placed
  straight ahead, from 30 cm to 1.5 m, showed at x 335 to 349, as if
  it pointed about 2.5° left.

Vision, by `doModelInference`, whose `data` is JSON, with boxes as
`[x, y, width, height]` in the picture's pixels, and `null` when
nothing is seen:

- A model that isn't loaded answers code 1006, `get pic failed!`, and
  the SDK returns its empty result; so does one just loaded, whichever
  model it is. A program's first load did for 0.58 to 1.62 s in 9 runs
  of 13, and for 0.11 to 0.19 s in the others; every later load, for
  0.09 to 0.25 s. The line model answers code 1, `failed`, with data
  `null`, until `set_track_recognition_line` sets its line type, and
  again once it's released, by name or with every model, and loaded
  again. Twice, line and text
  recognition answered 1006 for minutes while the program also read
  pictures; released, loaded again and read without pictures, they
  worked.
- An answer takes its model's time every time, not just what's left of
  it since the last. Over Wi-Fi from a Mac, medians with reads 0.05 to
  1 s apart: AprilTag 195 ms, colour 99, single-track line 63; back to
  back 174, 79 and 42; 3 s apart 256, 154 and 109. Answers that run no
  model took the network's time alone, about 20 ms.
- Two requests for one model at once both answered code 103 after
  166 ms. After that, every inference and every model load answered
  107, `Call not found.`, in that program and the next, until the robot
  was restarted; pictures still came (seen once). With colour loaded
  and then AprilTag by a second `load_models`, colour answered code 1
  at once (seen once).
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
- Single-track line following, on black tape 2 cm wide, reports the
  line's points on rows about 445 and 351, about 15 and 26 cm ahead of
  the camera, and an `offset` of 320 less their mean x; every x was
  even. On a row across a Y's two branches, the point is between them.
  With the line ending before the far row, or turning a right angle,
  the far point took the near one's x. Now and then both rows were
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
- Text recognition reports the words, bottom line first, with a
  score.
