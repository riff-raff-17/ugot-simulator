"""Follows the track: takes the Y's left branch, turns left onto the
loop where the branch joins it, and stops at the crossroad.

Start the simulator with `ugot-sim`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`, and
the robot on a track of black tape, about 2 cm wide, laid out like the
simulator's.

Line following looks at the track about 15 and 26 cm ahead of the
camera. Its offset says how far the track is from the middle of the
picture, in pixels: positive when it's to the left. The robot turns
towards it, more the further off it is. Line following also says when
a junction is near: a Y (or a T) or a crossroad.
"""

import time

from ugot import ugot

# Forward speed, in cm/s, and how fast to turn for each pixel of offset,
# in degrees a second.
SPEED = 12
TURN_PER_PIXEL = 0.5
# The junction types line following reports.
Y_JUNCTION = 2
CROSSROAD = 3
# How far the robot drives once it sees a junction, so that it's over
# the junction when it turns.
TO_JUNCTION_CM = 30

got = ugot.UGOT()
got.initialize("127.0.0.1")
got.load_models(["line_recognition"])
got.set_track_recognition_line(0)  # A single track.
time.sleep(2)  # The robot needs a moment before a model answers.


def follow_until(junction):
    """Follows the track until line following sees `junction`."""
    while True:
        offset, seen, _, _ = got.get_single_track_total_info()
        if seen == junction:
            return
        turn = offset * TURN_PER_PIXEL  # Left when the track is left.
        got.mecanum_move_xyz(0, SPEED, round(turn))
        time.sleep(0.05)


def turn_left_at_junction(degrees):
    """Drives onto the junction ahead, then turns left by `degrees`."""
    got.mecanum_move_speed_times(0, SPEED, TO_JUNCTION_CM, 1)  # Forward, for cm.
    got.mecanum_turn_speed_times(2, 45, degrees, 2)  # Left, 45°/s, for degrees.


follow_until(Y_JUNCTION)
turn_left_at_junction(32)  # Onto the Y's left branch.
follow_until(Y_JUNCTION)  # Where the branch joins the loop.
turn_left_at_junction(58)  # Onto the loop.
follow_until(CROSSROAD)
got.mecanum_stop()
