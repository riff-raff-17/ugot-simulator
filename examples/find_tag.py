"""Finds AprilTag 1, and drives up to it.

Start the simulator with `ugot-sim`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`, and
stand a card with tag 1 (tag36h11, its black square 10 cm across)
where the robot can turn to see it.

AprilTag recognition reports each tag the camera sees: its ID, where it
is in the picture, which way it is from the camera, and how far away it
is, worked out for a tag 5, 7 or 10 cm across. The robot turns right
until it sees tag 1, then drives towards it, turning to keep it ahead,
until it's 25 cm away.
"""

import math
import time

from ugot import ugot

TAG_ID = 1
# How far from the tag to stop, in metres.
STOP_M = 0.25

got = ugot.UGOT()
got.initialize("127.0.0.1")
got.load_models(["apriltag_qrcode"])
time.sleep(1)  # The robot needs a moment before a model answers.


def find_tag():
    """Returns which way tag `TAG_ID` is, in degrees, right of straight
    ahead, and how far away it is, in metres, or None if it isn't seen.
    """
    for tag in got.get_apriltag_total_info():
        # Its ID, then its distance for a 10 cm tag, and which way it is
        # across, in radians, are its 1st, 9th and 13th items.
        if tag[0] == TAG_ID:
            return math.degrees(tag[12]), tag[8]
    return None


# Turn right, a little at a time, until the tag is near straight ahead.
for _ in range(72):
    seen = find_tag()
    if seen and abs(seen[0]) < 15:
        break
    got.mecanum_turn_speed_times(3, 30, 5, 2)  # Right, 30°/s, for 5°.

# Drive towards it, turning towards wherever it is.
while True:
    seen = find_tag()
    if seen is None or seen[1] <= STOP_M:
        break
    right_deg, _ = seen
    got.mecanum_move_xyz(0, 10, round(-right_deg))  # Forward, 10 cm/s.
    time.sleep(0.1)

got.mecanum_stop()
