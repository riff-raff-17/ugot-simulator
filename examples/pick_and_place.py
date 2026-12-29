"""Picks things up with the Engineer's clamp: moves a cube to the left,
then carries a ball forward.

Start the simulator from this file's folder with
`ugot-sim --arena arenas/pick-and-place.json`, choose Engineer in the
view's Model list, under Setup, then run this file. To run it on your
robot instead, put your robot's address in `initialize()`, keep the
space around the arm clear, and stand a 5 cm cube straight ahead,
2.5 cm from its front wheels, and a 4 cm ball beside its front right
wheel, 2 cm from it. If the clamp misses one, move it a little: the
robot's arm can reach a centimetre or two from where the simulator's does.

The clamp takes hold of a cube or a ball when it closes with its jaws
around it, and lets go when it opens. Like the arm's commands, the
clamp's don't wait, so the program waits for both.
"""

import time

from ugot import ugot

got = ugot.UGOT()
got.initialize("127.0.0.1")


def move_arm(angle1, angle2, angle3, seconds):
    """Turns the arm's three joints, and waits until they're there."""
    got.mechanical_joint_control(angle1, angle2, angle3, int(seconds * 1000))
    time.sleep(seconds + 0.2)


def open_clamp():
    got.mechanical_clamp_release()
    time.sleep(0.8)


def close_clamp():
    got.mechanical_clamp_close()
    time.sleep(0.8)


def pick_up(turn):
    """Picks up what's on the floor with the arm turned to `turn`: above
    it, down around it, close, then lift.
    """
    open_clamp()
    move_arm(turn, 30, -90, 1.5)
    move_arm(turn, -35, -35, 1)
    close_clamp()
    move_arm(turn, 45, -45, 1)


def put_down(turn):
    """Puts down what the clamp holds, with the arm turned to `turn`."""
    move_arm(turn, 45, -45, 1)
    move_arm(turn, -35, -35, 1)
    open_clamp()
    move_arm(turn, 45, -45, 1)


print("Moving the cube to the left")
pick_up(0)
put_down(60)

print("Carrying the ball forward")
pick_up(-60)
move_arm(0, 45, -45, 1)
got.mecanum_move_speed_times(0, 20, 40, 1)  # Forward, 20 cm/s, for 40 cm.
put_down(0)
