"""Drives the four wheel motors directly: forward, then a spin on the spot.

Start the simulator with `ugot-sim`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`.

Wheel speeds are in RPM, turns of the wheel per minute. Each wheel
keeps the speed it was last given until it's given another, or the
robot is stopped.
"""

import time

from ugot import ugot

# The wheel motors' IDs on the mecanum robot.
FRONT_LEFT, BACK_LEFT, BACK_RIGHT, FRONT_RIGHT = 11, 31, 41, 61

got = ugot.UGOT()
got.initialize("127.0.0.1")

# All four wheels at 30 RPM, front left, front right, back left, back
# right: the robot drives forward.
got.mecanum_motor_control(30, 30, 30, 30)
time.sleep(2)

# A motor's own positive speed turns the left wheels backwards. With the
# left wheels backwards and the right ones still forwards, the robot
# spins left on the spot.
got.turn_motor_speed([FRONT_LEFT, BACK_LEFT], 30)
time.sleep(1)
print("Wheel speeds, in RPM:")
print(got.read_motor_speed([FRONT_LEFT, BACK_LEFT, BACK_RIGHT, FRONT_RIGHT]))
time.sleep(1)

got.mecanum_stop()
