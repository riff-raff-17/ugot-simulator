"""Picks things up with the engineering vehicle's clamp: moves a cube to
the left, then carries a ball forward.

Start the simulator with
`ugot-sim --arena examples/arenas/pick-and-place.json`, choose
Engineering vehicle in the view's Model list, under Robot, then run this
file.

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
    move_arm(turn, -10, -70, 1)
    close_clamp()
    move_arm(turn, 45, -45, 1)


def put_down(turn):
    """Puts down what the clamp holds, with the arm turned to `turn`."""
    move_arm(turn, 45, -45, 1)
    move_arm(turn, -10, -70, 1)
    open_clamp()
    move_arm(turn, 45, -45, 1)


print("Moving the cube to the left")
pick_up(0)
put_down(60)

print("Carrying the ball forward")
pick_up(-60)
move_arm(0, 45, -45, 1)
got.mecanum_move_speed_times(0, 20, 40, 1)
put_down(0)
