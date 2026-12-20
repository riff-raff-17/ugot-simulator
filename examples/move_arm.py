"""Moves the engineering vehicle's arm: one joint at a time, then all
three together.

Start the simulator with `ugot-sim`, choose Engineering vehicle in the
view's Model list, under Robot, then run this file. To run it on your
robot instead, put your robot's address in `initialize()`, and keep the
space around the arm clear.

The arm has three joints, each turned to an angle in degrees:

- Joint 1 turns the whole arm: -90 is right, 0 ahead and 90 left.
- Joint 2 raises and lowers the arm: 0 is level, 90 straight up, and
  below 0 it reaches down. It turns from -80 to 110.
- Joint 3 bends the arm in the middle: 0 is straight, above 0 bends it
  up and below 0 down. It turns from -90 to 90.

Arm commands don't wait for the arm, so the program waits while it
moves.
"""

import time

from ugot import ugot

got = ugot.UGOT()
got.initialize("127.0.0.1")


def move_joint(joint, angle, seconds):
    """Turns one joint, and waits until it's there."""
    got.mechanical_single_joint_control(joint, angle, int(seconds * 1000))
    time.sleep(seconds + 0.2)


def move_arm(angle1, angle2, angle3, seconds):
    """Turns all three joints together, and waits until they're there."""
    got.mechanical_joint_control(angle1, angle2, angle3, int(seconds * 1000))
    time.sleep(seconds + 0.2)


print("Arm level, straight out in front")
move_arm(0, 0, 0, 2)

print("Joint 1: left, right, then ahead again")
move_joint(1, 60, 1)
move_joint(1, -60, 2)
move_joint(1, 0, 1)

print("Joint 2: up, then level again")
move_joint(2, 60, 1)
move_joint(2, 0, 1)

print("Joint 3: up, then straight again")
move_joint(3, 60, 1)
move_joint(3, 0, 1)

print("All three together: reach down to the left, then lift")
move_arm(45, -20, -20, 1.5)
move_arm(0, 90, -90, 2)
