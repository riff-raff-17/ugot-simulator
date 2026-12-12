"""Drives a square, 30 cm on each side, and ends where it started.

Start the simulator with `ugot-sim`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`.

Moves by distance or angle wait until the move is done before the next
line runs, so the moves happen one after another.
"""

from ugot import ugot

got = ugot.UGOT()
got.initialize("127.0.0.1")

for _ in range(4):
    got.mecanum_move_speed_times(0, 20, 30, 1)  # Forward, 20 cm/s, for 30 cm.
    got.mecanum_turn_speed_times(3, 90, 90, 2)  # Right, 90°/s, for 90°.

got.mecanum_stop()
