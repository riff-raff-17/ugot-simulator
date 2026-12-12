"""Slides sideways, then drives a quarter circle to the left.

Start the simulator with `ugot-sim`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`.

A mecanum robot can move sideways without turning. `mecanum_move_xyz`
keeps the robot moving until another command, so the program waits
while it drives, then stops it.
"""

import time

from ugot import ugot

got = ugot.UGOT()
got.initialize("127.0.0.1")

# Slide right: 90° is to the robot's right. 15 cm/s, for 30 cm.
got.mecanum_translate_speed_times(90, 15, 30, 1)

# Forward at 15 cm/s while turning left at 30°/s: an arc. After 3 s it
# has turned 90°, a quarter circle.
got.mecanum_move_xyz(0, 15, 30)
time.sleep(3)

got.mecanum_stop()
