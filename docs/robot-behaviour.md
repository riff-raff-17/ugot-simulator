# Robot behaviour

What the real robot does on its side of a request, which the SDK's
code doesn't show, and which the simulator copies. Everything here was
confirmed on a real robot; anything the simulator needs that isn't
here is tested on one before it's relied on.

## Requests

- Every movement method whose name ends in `_times` (by time or by
  distance) doesn't return until the move has ended.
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
- The distance sensor reads centimetres to two decimal places, from 0
  to 250.0, and reads 250.0 with nothing in range.
- A device's ID is its port number followed by its place in the chain
  on that port: 12 is the second device on port 1.
- `turn_motor_speed` and `mecanum_motor_control` speeds are in RPM, and
  `read_motor_speed` reports the speed that was set.
- `turn_motor_angle` turns to an absolute angle, not by one, and
  `read_motor_angle` reports angles from -180 to 180.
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
robot straight forwards.

Measurements, in centimetres: 29 long and 21 wide overall, wheels 8 in
diameter, wheel centres 18 apart side to side and 21 apart front to
back. The distance sensor is on the front.
