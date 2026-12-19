"""Follows signs: drives ahead, reading the text in view, and turns where
a sign says Left or Right, until one says Stop.

Start the simulator from this file's folder with
`ugot-sim --arena arenas/signs.json`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`, and
stand cards saying Right, Left and Stop in its way, their capitals
about 1.3 cm high: it reads them from about 50 cm.

Text recognition reads each line of text the camera sees.
`get_words_result` gives them joined by commas, bottom line first, and
"" when there's none.
"""

import time

from ugot import ugot

got = ugot.UGOT()
got.initialize("127.0.0.1")

got.load_models(["word_recognition"])
# A model just loaded answers nothing for a moment.
time.sleep(2)

# At most this many steps, in case it never sees Stop.
for _ in range(40):
    words = got.get_words_result().split(",")
    if "Stop" in words:
        print("Stop. Here I stay.")
        break
    if "Left" in words:
        print("Turning left.")
        got.mecanum_turn_speed_times(2, 90, 90, 2)  # Left, 90°/s, for 90°.
    elif "Right" in words:
        print("Turning right.")
        got.mecanum_turn_speed_times(3, 90, 90, 2)  # Right, 90°/s, for 90°.
    got.mecanum_move_speed_times(0, 20, 10, 1)  # Forward, 20 cm/s, for 10 cm.

got.mecanum_stop()
got.release_models()
