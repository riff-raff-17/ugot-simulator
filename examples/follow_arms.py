"""Goes where people's arms tell it: slides the way someone points, drives
towards someone with both arms out, and finishes when someone puts both
arms up.

Start the simulator from this file's folder with
`ugot-sim --arena arenas/arms.json`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`, and the
robot on the floor with 2 m clear all round it. Face its camera, sitting
on a chair 3 m away or standing 4 m away: any closer, and your head may be
above its picture. Put your arms down to keep it still.

Pose recognition reports the joints of each person the camera sees:
where each is in the picture, which is 640 pixels across and 480 down
from its top. A joint it doesn't see is at 0, 0. When it doesn't see
someone's head, it can mix up their left and right, or guess where their
hands are, so the robot only obeys people whose nose it sees. It moves
one short step for each look, and stays where it is unless it sees a
sign.
"""

import time

from ugot import ugot

# Where some of a person's joints come, in the order pose recognition
# gives them. Left and right are the person's own.
NOSE = 2
RIGHT_HAND, RIGHT_SHOULDER, LEFT_SHOULDER, LEFT_HAND = 5, 7, 8, 10
# What a person's two arms, in alphabetical order, tell the robot.
SIGNS = {
    ("down", "right"): "slide right",
    ("down", "left"): "slide left",
    ("left", "right"): "come",
    ("up", "up"): "finish",
}
# Where the middle of the picture is, across, in pixels, and how many
# pixels it has for each degree the camera sees.
MIDDLE_X = 320
PIXELS_PER_DEGREE = 9
# How far apart someone's shoulders look, in pixels, when the robot is
# close enough: about 1.5 m from a grown-up.
CLOSE_WIDTH = 100
# Each step's speed, in cm/s, and length, in cm. A step ends by itself,
# so the robot stops even if this program does.
SPEED = 10
STEP_CM = 10
# The program ends after this many steps, or this many looks in a row,
# half a second apart, with no sign.
MOST_STEPS = 60
MOST_LOOKS = 20

got = ugot.UGOT()
got.initialize("127.0.0.1")
got.load_models(["human_pose"])
time.sleep(2)  # The robot needs a moment before a model answers.


def joint(person, number):
    """Returns how far across and down the picture a joint is."""
    return person[2 * number], person[2 * number + 1]


def arm(shoulder, hand):
    """Returns which way an arm points in the picture: "left", "right",
    "up" or "down", or "unseen" if either end isn't seen.
    """
    if shoulder == (0, 0) or hand == (0, 0):
        return "unseen"
    across = hand[0] - shoulder[0]
    down = hand[1] - shoulder[1]
    if abs(across) > abs(down):
        return "right" if across > 0 else "left"
    return "down" if down > 0 else "up"


def find_sign():
    """Returns the sign of the person nearest the middle of the picture,
    of those making one, and how many pixels right of the middle they
    are, or None if nobody is.
    """
    signs = []
    for person in got.get_pose_total_info():
        if joint(person, NOSE) == (0, 0):
            continue
        right_shoulder = joint(person, RIGHT_SHOULDER)
        left_shoulder = joint(person, LEFT_SHOULDER)
        arms = [
            arm(right_shoulder, joint(person, RIGHT_HAND)),
            arm(left_shoulder, joint(person, LEFT_HAND)),
        ]
        sign = SIGNS.get(tuple(sorted(arms)))
        width = abs(left_shoulder[0] - right_shoulder[0])
        if sign is None or (sign == "come" and width >= CLOSE_WIDTH):
            continue
        middle = (left_shoulder[0] + right_shoulder[0]) / 2
        signs.append((sign, middle - MIDDLE_X))
    return min(signs, key=lambda seen: abs(seen[1]), default=None)


steps = 0
looks = 0
last_sign = None
while steps < MOST_STEPS and looks < MOST_LOOKS:
    seen = find_sign()
    if seen is None:
        looks += 1
        time.sleep(0.5)
        continue
    looks = 0
    sign, right_px = seen
    if sign == "finish":
        print("Both arms up: here I stay.")
        break
    # Which way to go, in degrees right of straight ahead.
    if sign == "slide right":
        angle, says = 90, "Sliding right."
    elif sign == "slide left":
        angle, says = -90, "Sliding left."
    else:
        angle, says = round(right_px / PIXELS_PER_DEGREE), "Coming to you."
    if sign != last_sign:
        print(says)
        last_sign = sign
    got.mecanum_translate_speed_times(angle, SPEED, STEP_CM, 1)  # 1: for cm.
    steps += 1

got.mecanum_stop()
got.release_models()
