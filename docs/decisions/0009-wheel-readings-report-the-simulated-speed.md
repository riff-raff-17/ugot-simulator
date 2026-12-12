# 0009: Wheel readings report the simulated speed

Status: Accepted

## Context

The robot's `read_motor_speed` reports the speed each wheel motor
measures: about 10% under the speed `turn_motor_speed` or
`mecanum_motor_control` set, and during a chassis move 18 to 21 RPM at
10 cm/s, where 8 cm wheels need 23.9 (see
[Robot behaviour](../robot-behaviour.md)). The simulated wheels turn at
exactly the speed commanded, and the robot moves at the motion they
drive (see [0003](0003-ideal-motion-no-physics-engine.md)).

## Decision

`read_motor_speed` reports the speed the simulated wheel turns at, in
whole RPM, in its motor's own sign.

## Alternatives rejected

- Scaling the readings by the robot's two shortfalls: they're known at
  only a few speeds, and the readings would no longer match how far the
  simulated robot moves.
- Simulating the motors speeding up, slowing down and varying: the
  dynamics 0003 rejects.

## Consequences

- A program that compares wheel speeds with a threshold can behave
  differently on the robot.
- A reading right after a speed is set gets that speed; the robot's
  reads lower while the motor speeds up.

## Revisit if

- 0003 is revisited.
- Students' programs come to rely on wheel speed readings.
