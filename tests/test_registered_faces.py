"""Faces registered under names, and the pictures they're registered
from (ADR-0029).
"""

from ugot_simulator.arena import Pose
from ugot_simulator.arena_file import default_arena
from ugot_simulator.registered_faces import (
    PICTURES_KEPT,
    UPLOADS_KEPT,
    RegisteredFaces,
)

ARENA = default_arena()


def test_person_answers_to_the_name_registered_last():
    faces = RegisteredFaces()
    faces.register("Ada", "A")
    faces.register("Bo", "B")
    faces.register("Ann", "A")
    assert faces.names() == ["Ada", "Bo", "Ann"]
    assert faces.name_of("A") == "Ann"
    faces.delete("Ann")
    assert faces.name_of("A") == "Ada"
    assert faces.name_of("C") == ""


def test_name_registered_again_leaves_its_last_person():
    faces = RegisteredFaces()
    faces.register("Ada", "A")
    faces.register("Bo", "B")
    faces.register("Ada", "B")
    assert faces.names() == ["Bo", "Ada"]
    assert faces.name_of("A") == ""
    assert faces.name_of("B") == "Ada"


def test_deleting_a_name_not_registered_changes_nothing():
    faces = RegisteredFaces()
    faces.register("Ada", "A")
    faces.delete("Bo")
    assert faces.names() == ["Ada"]


def test_upload_is_known_only_as_one_of_the_last_pictures_sent():
    faces = RegisteredFaces()
    pictures = [bytes([number]) for number in range(PICTURES_KEPT + 2)]
    for number, picture in enumerate(pictures[:PICTURES_KEPT]):
        faces.sent(picture, ARENA, Pose(number, 0, 0))
    # Sending picture 0 again refreshes it, so picture 1 is dropped first.
    faces.sent(pictures[0], ARENA, Pose(99, 0, 0))
    faces.sent(pictures[PICTURES_KEPT], ARENA, Pose(PICTURES_KEPT, 0, 0))
    faces.uploaded("refreshed.jpg", pictures[0])
    faces.uploaded("dropped.jpg", pictures[1])
    faces.uploaded("newest.jpg", pictures[PICTURES_KEPT])
    faces.uploaded("other.jpg", b"a photo the camera didn't take")
    assert faces.drawn_from("dropped.jpg") is None
    assert faces.drawn_from("other.jpg") is None
    assert faces.drawn_from("missing.jpg") is None
    assert faces.drawn_from("refreshed.jpg")[1].x_cm == 99
    arena, pose = faces.drawn_from("newest.jpg")
    assert arena is ARENA
    assert pose.x_cm == PICTURES_KEPT


def test_only_the_last_uploads_are_kept():
    faces = RegisteredFaces()
    faces.sent(b"picture", ARENA, ARENA.start)
    for number in range(UPLOADS_KEPT):
        faces.uploaded(f"{number}.jpg", b"picture")
    # Uploading 0.jpg again refreshes it, so 1.jpg is dropped first.
    faces.uploaded("0.jpg", b"picture")
    faces.uploaded(f"{UPLOADS_KEPT}.jpg", b"picture")
    assert faces.drawn_from("0.jpg") is not None
    assert faces.drawn_from("1.jpg") is None
    assert faces.drawn_from("2.jpg") is not None


def test_upload_under_a_name_used_before_takes_its_place():
    faces = RegisteredFaces()
    faces.sent(b"first", ARENA, ARENA.start)
    faces.uploaded("Ada.jpg", b"first")
    faces.uploaded("Ada.jpg", b"not sent")
    assert faces.drawn_from("Ada.jpg") is None
