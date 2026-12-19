"""Plays rock, paper, scissors against the hands around the robot: turns
to each, reads its gesture, and plays the move that beats it.

Start the simulator from this file's folder with
`ugot-sim --arena arenas/hands.json`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`, and
hold up a fist, scissors, an open hand and a thumbs up in turn, about
40 cm from its camera, each time it stops.

Gesture recognition reports the gesture of the largest hand the camera
sees. `get_gesture_result` names it in the robot's language: in English,
"Stone" for rock, "Scissors", "Cloth" for paper, "OK" or "Likes" for a
thumbs up; and "" for no hand, or one it doesn't name.
"""

import time

from ugot import ugot

# The move that beats each, by the name `get_gesture_result` gives it,
# and how this program says each.
BEATS = {"Stone": "Cloth", "Scissors": "Stone", "Cloth": "Scissors"}
SAID = {"Stone": "rock", "Scissors": "scissors", "Cloth": "paper"}

got = ugot.UGOT()
got.initialize("127.0.0.1")

got.load_models(["gesture"])
# A model just loaded answers nothing for a moment.
time.sleep(2)

# Reads the hand ahead, then turns a quarter turn left to the next, back
# to where it started.
for _ in range(4):
    gesture = got.get_gesture_result()
    if gesture in BEATS:
        print(f"You play {SAID[gesture]}, I play {SAID[BEATS[gesture]]}. I win!")
    elif gesture:
        print(f"{gesture}? That's not a move.")
    else:
        print("Nobody here.")
    got.mecanum_turn_speed_times(2, 45, 90, 2)  # Left, 45°/s, for 90°.

got.release_models()
