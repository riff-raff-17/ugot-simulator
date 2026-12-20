"""Finds the red ball, and drives up to it.

Start the simulator with `ugot-sim`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`, and a
red ball on the floor where the robot can turn to see it.

Colour recognition reports the biggest coloured ball or cube the camera
sees: its colour, its shape, and where it is in the picture, which is
640 pixels across. The robot turns until the ball is near the middle,
then drives towards it, turning to keep it there, until it looks big.
"""

import time

from ugot import ugot

# Where the middle of the picture is, across, in pixels.
MIDDLE_X = 320
# How wide the ball looks when the robot is close: about 20 cm away.
CLOSE_WIDTH = 90

got = ugot.UGOT()
got.initialize("127.0.0.1")
got.load_models(["color_recognition"])
time.sleep(2)  # The robot needs a moment before a model answers.


def red_ball_x():
    """Returns where the red ball is across the picture, and how wide it
    looks, or None if it isn't seen.
    """
    # Its colour, shape, centre across and down, height, width and area.
    colour, shape, x, _, _, width, _ = got.get_color_total_info()
    if colour == "Red" and shape == "Ball":
        return x, width
    return None


# Turn left, a little at a time, until the ball is near the middle.
for _ in range(72):
    seen = red_ball_x()
    if seen and abs(seen[0] - MIDDLE_X) < 100:
        break
    got.mecanum_turn_speed_times(2, 30, 5, 2)  # Left, 30°/s, for 5°.

# Drive towards it, turning towards wherever it is in the picture.
while True:
    seen = red_ball_x()
    if seen is None or seen[1] >= CLOSE_WIDTH:
        break
    x, width = seen
    turn = (MIDDLE_X - x) / 10  # Degrees a second, left when it's left.
    got.mecanum_move_xyz(0, 10, round(turn))  # Forward, 10 cm/s.
    time.sleep(0.1)

got.mecanum_stop()
