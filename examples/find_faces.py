"""Registers the face in front of the robot as Ada, then turns round,
greeting each face it finds.

Start the simulator from this file's folder with
`ugot-sim --arena arenas/faces.json`, then run this file. To run it on
your robot instead, put your robot's address in `initialize()`, and
stand four printed faces, each about 5 cm from ear to ear, around the
robot, 25 cm from its camera: one straight ahead, and one to its left,
behind it and to its right.

Face recognition reports each face the camera sees: the name it was
registered under, or "Stranger", and where it is in the picture.
`face_recognition_add_name` registers the face in front of the camera
under a name, after a countdown. The robot keeps the names it's given
until they're deleted, so this program deletes Ada's at the end.
"""

from ugot import ugot

NAME = "Ada"

got = ugot.UGOT()
got.initialize("127.0.0.1")

# Loads face recognition, counts down from 3, and registers the face
# the camera sees then.
got.face_recognition_add_name(NAME)

# A quarter turn left at a time, back to where it started.
for _ in range(4):
    got.mecanum_turn_speed_times(2, 45, 90, 2)  # Left, 45°/s, for 90°.
    # Each face's name, then its centre across and down, height, width
    # and area.
    faces = got.get_face_recognition_total_info()
    if not faces:
        print("Nobody here.")
    for name, *_ in faces:
        print(f"Hello, {name}!" if name == NAME else "Hello, stranger!")

got.face_recognition_delete_name(NAME)
got.release_models()
