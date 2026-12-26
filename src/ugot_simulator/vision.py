"""The robot's vision models: loading and releasing them, and their
answers to `doModelInference`, as the robot gives them
(docs/robot-behaviour.md › Camera).

Colour recognition is simulated: it reports each prop the camera sees
enough of, measured from where the prop shows in the picture
(ADR-0016). So is single-track line following: it reports where the
arena's tracks show on two rows of the picture, and the junctions near
enough ahead (ADR-0044). So is AprilTag recognition: it reports each
card's tag that shows whole, measured from where the tag is (ADR-0018).
So are face recognition and face attributes: they report each face card's
face that shows whole, from the card (ADR-0032), and face recognition
names the people registered in `RegisteredFaces` (ADR-0029). So is
gesture recognition: it reports the largest hand card's gesture that
shows whole, from the card (ADR-0032). So is text recognition: it reports
the lines of each text card whose text shows whole (ADR-0032). So is
pose recognition: it reports the person on each body card enough of
whose joints show, from the card (ADR-0039). Their answers come as late
as the robot's (`camera.Pace`). Other models, and double-track line
following, are tracked as loaded or not, and a loaded one still gets the
fake robot's default answer and warning.
"""

from __future__ import annotations

import json
import math
import threading
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from PIL import Image
from ugot.grpc_pb import vision_pb2

from ugot_simulator import camera, card_pictures
from ugot_simulator.arena import (
    HAND_CARD_CM,
    Arena,
    Body,
    Card,
    Face,
    Hand,
    Pose,
    Tag,
    Text,
)
from ugot_simulator.camera import Camera, Pace

if TYPE_CHECKING:
    from ugot_simulator.fake_robot import Handler
    from ugot_simulator.registered_faces import RegisteredFaces
    from ugot_simulator.simulation import Simulation

COLOUR_MODEL = "color_recognition"
LINE_MODEL = "line_recognition"
APRILTAG_MODEL = "apriltag_qrcode"
FACE_MODEL = "face_recognition"
FACE_ATTRIBUTE_MODEL = "face_attribute"
GESTURE_MODEL = "gesture"
TEXT_MODEL = "word_recognition"
POSE_MODEL = "human_pose"

# What the robot answers an inference by a model that isn't loaded; and
# by the line model until its line type is set, and by a model a later
# `load_models` call put out of use.
_NOT_LOADED = (1006, "get pic failed!")
_FAILED = (1, "failed")
# What the robot answers setting the line type, and registering a face,
# with the model not loaded.
_LINE_MODEL_NOT_LOADED = (1007, "Model has not been loaded!")
_FACE_MODEL_NOT_LOADED = (1007, "Model is not loaded!")
# The `setModelPara` request that sets the line model's line type, and
# the type for a single track, as `set_track_recognition_line` sends.
_SET_LINE_TYPE = "setTrackingColorAndLineType"
SINGLE_TRACK = 0
# The `setModelPara` requests that register a face from a picture
# uploaded, list the names registered and delete one, as
# `face_recognition_add_name`, `face_recognition_get_all_names` and
# `face_recognition_delete_name` send them; and what the robot answers
# registering a picture with no face in it, or one not uploaded, or the
# name `""`, and deleting `""` or a name with `"` in it
# (docs/robot-behaviour.md › Faces).
_REGISTER = "extractionFeatureAndSave"
_ALL_NAMES = "getAllFace"
_DELETE_NAME = "deleteFeature"
_NO_FACE = (1, "Can not find face")
_NOT_UPLOADED = (1, "Pic file is not exist")
_EMPTY_NAME = (1008, "Name  is empty")
_DELETE_EMPTY_NAME = (1008, "There is no name!")
_DELETE_QUOTED_NAME = (1, "delFace operate database failed!")

# How long after its request each simulated model's answer comes, in
# seconds: the robot's median over Wi-Fi, for reads 0.05 to 1 s apart, to
# the nearest 10 ms (docs/robot-behaviour.md › Vision). Answers that run
# no model come at once.
ANSWER_S = {
    COLOUR_MODEL: 0.1,
    LINE_MODEL: 0.06,
    APRILTAG_MODEL: 0.2,
    FACE_MODEL: 0.13,
    FACE_ATTRIBUTE_MODEL: 0.13,
    GESTURE_MODEL: 0.13,
    TEXT_MODEL: 0.18,
    POSE_MODEL: 0.09,
}
# How long after its request a model just loaded answers as not loaded,
# in seconds, for a program's first load and for the others: the
# robot's longest over Wi-Fi (docs/robot-behaviour.md › Vision,
# ADR-0030).
FIRST_LOAD_S = 1.6
LOAD_S = 0.25

# Line following measures a picture this many times the robot's size
# (ADR-0044).
_LINE_SCALE = 0.5
# The rows line following reads, in the robot's picture.
LINE_NEAR_ROW_PX = 445
LINE_FAR_ROW_PX = 351
# The widest one stretch of track may be on the far row, and from the
# near row down, in the robot's pixels, to be the line: about three times
# the tape's width there. A wider one is a bar across the line's way, as
# at a right-angle corner, which the robot's points don't follow
# (docs/robot-behaviour.md › Line following). The two branches of a Y at
# 45 degrees, where they part, are just under it.
_WIDEST_FAR_PX = 120
_WIDEST_NEAR_PX = 195
# How far ahead of the camera a junction's centre is seen, in cm:
# between the farthest the robot saw one and the nearest it didn't
# (docs/robot-behaviour.md › Line following).
JUNCTION_SEEN_CM = 22.5
# The box around a junction, in pixels, and its label by how many
# straight pieces of track leave it (`arena.Junction`): a Y or a T, and
# a crossroad.
_JUNCTION_BOX_PX = (120, 84)
_JUNCTION_LABELS = {3: 1, 4: 0}

# How wide and high, in pixels, the part of a prop that shows must be
# for colour recognition to report it. As `camera` draws them, the robot
# reported a 4 cm ball 1 m ahead, 18 pixels across, every time; props
# 12 to 16 pixels across now and then; and props 11 or less, or a
# quarter of a ball, 9 wide, never
# (docs/robot-behaviour.md › Colour recognition).
LEAST_SIZE_PX = 17
# The shape colour recognition names for each of `arena.PROP_SHAPES`.
_SHAPE_NAMES = {"ball": "ball", "cube": "square"}

# The black square's sides, in cm, that AprilTag recognition gives a
# tag's distance for, each as if the tag were that size
# (docs/robot-behaviour.md › AprilTag recognition).
_TAG_SIZES_CM = (5, 7, 10)
# How wide and high, in pixels, a tag's black square must show for
# AprilTag recognition to report it: as `camera` draws them, enough for
# the nearer tag the robot reported, and not for the farther one it
# didn't (docs/robot-behaviour.md › AprilTag recognition).
LEAST_TAG_PX = 15
# How far from facing the lens a tag may turn, in degrees: about the
# most the robot was seen to report one at (docs/robot-behaviour.md ›
# AprilTag recognition); past that isn't known.
MOST_TAG_TURN_DEG = 70
# How near, in pixels, a tag's box may come to the picture's left and
# right sides: between where the robot didn't report one near its
# right side and where it did. Near its bottom, the robot reported one
# nearer than this, so there a tag needs only to show whole
# (docs/robot-behaviour.md › AprilTag recognition).
TAG_SIDE_PX = 34

# How wide, in pixels, a face's box must be for face recognition and face
# attributes to report it: as `camera` draws them, enough for the face
# the robot was tried with 30 cm ahead, where it found it, and not 35 cm,
# where it didn't; about the least it found alone
# (docs/robot-behaviour.md › Faces). The robot found a smaller one
# beside a larger face; here it doesn't. Near the picture's sides a face
# needs only to show whole: the robot found one whose box was nearer its
# side than `TAG_SIDE_PX`.
LEAST_FACE_PX = 51
# How far from facing the lens a face may turn, in degrees, as
# `_turned_deg` measures it, for face recognition: between where the
# robot found one and where it didn't; and for face attributes: a little
# past the most the robot was seen to find one at, as a lens above a face
# turned on the spot adds to its turn (docs/robot-behaviour.md › Faces).
# Past that isn't known.
MOST_FACE_TURN_DEG = 37
MOST_FACE_ATTRIBUTE_TURN_DEG = 50
# Face recognition's confidence for a registered person's face: within
# the robot's for a registered face, and for one just registered
# (docs/robot-behaviour.md › Faces). A stranger's is 0.
FACE_CONFIDENCE = 0.9
# Face attributes' codes for each of `arena.PEOPLE`'s genders, and for
# each of `arena.EMOTIONS` and `arena.MASKS` (docs/robot-behaviour.md ›
# Faces). Which person is which gender is the simulator's choice: the
# SDK names 0 a man and 1 a woman. A mask under the nose takes the
# robot's answer in two runs of three.
_GENDERS = {"A": 0, "B": 0, "C": 1, "D": 1}
_EMOTIONS = {"angry": 0, "happy": 1, "calm": 2, "surprised": 3}
_MASKS = {"worn": 0, "none": 1, "under the nose": 2}

# How long, in pixels, the open hand's box would show on a hand card for
# gesture recognition to report the card's gesture (`_open_hand_px`), and
# how far from facing the lens, in degrees, as `_turned_deg` measures
# it, the card may turn. Far: between where the robot found an open hand
# every read and where it didn't, for every gesture found as far as it
# was tried. Turned: between where it found an open hand and a heart and
# where it didn't (docs/robot-behaviour.md › Gestures). Past what was
# tried isn't known.
LEAST_HAND_PX = 55
MOST_HAND_TURN_DEG = 45
# The gestures the robot found less far or less turned, with their own
# limits, as above: 6 between where it found 6 more often than not and
# where it mostly didn't; 6, 7 and 8 turned, between facing the lens and
# where it found none of them.
_HAND_LIMITS = {"6": (100, 15), "7": (LEAST_HAND_PX, 15), "8": (LEAST_HAND_PX, 15)}
# Gesture recognition's confidence, the same for every gesture (ADR-0032):
# within the robot's for an open hand, the gesture it was read with most.
HAND_CONFIDENCE = 0.9
# What gesture recognition answers with no hand.
_NO_HAND = {"confidence": 0, "gesture": "", "position": [0, 0, 0, 0]}

# How high, in pixels, a text card's capitals must show for text
# recognition to report its lines: as `camera` draws them, enough for the
# robot's "Start" card where it read it every time, and not where it read
# it only partly; and as far as it read it in capitals nearly twice as
# high every time (docs/robot-behaviour.md › Text recognition).
LEAST_TEXT_PX = 11
# How far from facing the lens a text card may turn, in degrees, as
# `_turned_deg` measures it: between where the robot read text and where
# it didn't (docs/robot-behaviour.md › Text recognition). Near the
# picture's sides, text needs only to show whole: the robot read it there.
MOST_TEXT_TURN_DEG = 52
# Text recognition's score, the same for every answer (ADR-0032): within
# the robot's.
TEXT_SCORE = 0.95
# What text recognition answers with no text.
_NO_TEXT = {"score": 0}

# How many of a body's joints must show for pose recognition to report
# it: as few as the robot gave for a person half past the picture's side
# (docs/robot-behaviour.md › Pose).
LEAST_BODY_JOINTS = 6
# How tall, in pixels, a body must show, or would standing, and how far
# from facing the lens its card may turn, in degrees, as `_turned_deg`
# measures it: between where the robot found a drawn person and where it
# didn't (docs/robot-behaviour.md › Pose).
LEAST_BODY_PX = 99
MOST_BODY_TURN_DEG = 37
# Pose recognition's score, as in every answer of the robot's, and what
# it gives for a joint outside the picture.
_BODY_SCORE = 1
_NO_JOINT = {"x": -1, "y": -1}

_SERVICE = "/AIVisionPackage.AIVisionServiceGrpc"


def handlers(
    simulation: Simulation, camera_: Camera, pace: Pace, faces: RegisteredFaces
) -> dict[str, Handler]:
    """Returns the handlers for the vision models' requests, by gRPC
    path, for `camera_` on the robot `simulation` moves, answering
    inferences at `pace`, and registering faces in `faces`.
    """
    requests = _Handlers(simulation, camera_, pace, faces)
    return {
        f"{_SERVICE}/loadModel": requests.load_model,
        f"{_SERVICE}/releaseModel": requests.release_model,
        f"{_SERVICE}/doModelInference": requests.do_model_inference,
        f"{_SERVICE}/setModelPara": requests.set_model_para,
    }


def colour_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what colour recognition answers for `camera_` on the
    robot `simulation` moves now: the `data` of its inference, as JSON.
    """
    arena, pose = simulation.arena_and_pose()
    seen = [
        item
        for item in camera.seen_props(arena, pose, camera_)
        if min(item.box[2:]) >= LEAST_SIZE_PX
    ]
    if not seen:
        return "null"
    objects = []
    for item in seen:
        left, top, width, height = item.box
        objects.append(
            {
                "area": width * height,
                "color": item.prop.colour,
                "position": [left, top, width, height],
                "shape": _SHAPE_NAMES[item.prop.shape],
            }
        )
    objects.sort(key=lambda found: -found["area"])
    return json.dumps(objects)


def line_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what single-track line following answers for `camera_`
    on the robot `simulation` moves now: the `data` of its inference, as
    JSON (ADR-0044).
    """
    arena, pose = simulation.arena_and_pose()
    shown = camera.seen_tracks(arena, pose, camera_, _LINE_SCALE)
    line = _line_xs(shown)
    if line is None:
        answer = {"offset": -1, "single_end": [-1, -1], "single_start": [-1, -1]}
    else:
        near, far = line
        answer = {
            "offset": camera.WIDTH_PX // 2 - (near + far) // 2,
            "single_end": [far, LINE_FAR_ROW_PX],
            "single_start": [near, LINE_NEAR_ROW_PX],
        }
    signs = _junctions_seen(arena, pose, camera_, shown)
    if signs:
        answer["traffic_sign"] = signs
    return json.dumps(answer)


def apriltag_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what AprilTag recognition answers for `camera_` on the
    robot `simulation` moves now: the `data` of its inference, as JSON
    (ADR-0018).
    """
    arena, pose = simulation.arena_and_pose()
    eye, right, up, ahead = camera.lens(pose, camera_)
    tags = []
    for card in camera.seen_tags(arena, pose, camera_):
        tag = card.picture
        assert isinstance(tag, Tag)
        middle = card.face_point(0, card.height_cm() / 2)
        distance_cm = math.dist(eye, middle)
        corners = [
            camera.where_shown(pose, camera_, c) for c in camera.tag_square(card)
        ]
        left = math.floor(min(x for x, _ in corners))
        top = math.floor(min(y for _, y in corners))
        width = math.ceil(max(x for x, _ in corners)) - left
        height = math.ceil(max(y for _, y in corners)) - top
        if (
            min(width, height) < LEAST_TAG_PX
            or _turned_deg(card, eye, middle) > MOST_TAG_TURN_DEG
            or left < TAG_SIDE_PX
            or left + width > camera.WIDTH_PX - TAG_SIDE_PX
        ):
            continue
        x, y = camera.where_shown(pose, camera_, middle)
        tags.append(
            {
                "bearingAngle": [
                    math.atan((x - camera.WIDTH_PX / 2) / camera.FOCAL_PX),
                    math.atan((y - camera.HEIGHT_PX / 2) / camera.FOCAL_PX),
                ],
                "center": [x, y],
                "id": tag.tag_id,
                "instance": [
                    distance_cm / 100 * size / tag.tag_cm for size in _TAG_SIZES_CM
                ],
                "pose_ypr": _tag_angles(card, right, up, ahead),
                "position": [left, top, width, height],
            }
        )
    if not tags:
        return "null"
    tags.sort(key=lambda tag: -tag["position"][2] * tag["position"][3])
    return json.dumps({"apriltag": tags})


def face_answer(simulation: Simulation, camera_: Camera, faces: RegisteredFaces) -> str:
    """Returns what face recognition answers for `camera_` on the robot
    `simulation` moves now, naming the people registered in `faces`: the
    `data` of its inference, as JSON (ADR-0032).
    """
    arena, pose = simulation.arena_and_pose()
    shown = _faces_shown(arena, pose, camera_, MOST_FACE_TURN_DEG)
    if not shown:
        return "null"
    answer = []
    for face, box in shown:
        name = faces.name_of(face.person)
        answer.append(
            {
                "confidence": FACE_CONFIDENCE if name else 0,
                "name": name,
                "position": box,
            }
        )
    return json.dumps(answer)


def face_attribute_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what face attributes answer for `camera_` on the robot
    `simulation` moves now: the `data` of its inference, as JSON
    (ADR-0032).
    """
    arena, pose = simulation.arena_and_pose()
    shown = _faces_shown(arena, pose, camera_, MOST_FACE_ATTRIBUTE_TURN_DEG)
    if not shown:
        return "null"
    return json.dumps(
        [
            {
                "emotion": _EMOTIONS[face.emotion],
                "gender": _GENDERS[face.person],
                "mask": _MASKS[face.mask],
                "position": box,
            }
            for face, box in shown
        ]
    )


def _faces_shown(
    arena: Arena, pose: Pose, camera_: Camera, most_turn_deg: float
) -> list[tuple[Face, list[int]]]:
    """Returns each face of `arena`'s face cards that a face model
    reports in the picture `camera_` takes on a robot at `pose`, with its
    box, largest first: its box shows whole (`camera.seen_faces`), is at
    least `LEAST_FACE_PX` wide, and is turned at most `most_turn_deg`
    from facing the lens.

    The box is centred where the middle of `camera.face_box` shows, and
    sized as if it faced the lens: the robot's box for a turned face
    narrowed far less than a flat card's does
    (docs/robot-behaviour.md › Faces).
    """
    eye, _, _, ahead = camera.lens(pose, camera_)
    shown = []
    for card in camera.seen_faces(arena, pose, camera_):
        face = card.picture
        assert isinstance(face, Face)
        corners = camera.face_box(card)
        middle = tuple(sum(axis) / len(corners) for axis in zip(*corners, strict=True))
        x, y = camera.where_shown(pose, camera_, middle)
        depth_cm = sum((m - e) * a for m, e, a in zip(middle, eye, ahead, strict=True))
        px_per_cm = camera.FOCAL_PX / depth_cm
        width = round(math.dist(corners[0], corners[1]) * px_per_cm)
        height = round(math.dist(corners[1], corners[2]) * px_per_cm)
        if width < LEAST_FACE_PX or _turned_deg(card, eye, middle) > most_turn_deg:
            continue
        shown.append(
            (face, [round(x - width / 2), round(y - height / 2), width, height])
        )
    shown.sort(key=lambda face_and_box: -face_and_box[1][2] * face_and_box[1][3])
    return shown


def gesture_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what gesture recognition answers for `camera_` on the
    robot `simulation` moves now: the `data` of its inference, as JSON,
    for the largest hand card it reports, whose hands' box shows whole
    (`camera.seen_hands`), within its gesture's limits (`LEAST_HAND_PX`,
    `MOST_HAND_TURN_DEG`). A heart's second hand's key points are its
    `keypoints_2` (ADR-0032).
    """
    arena, pose = simulation.arena_and_pose()
    eye, _, _, ahead = camera.lens(pose, camera_)
    largest: tuple[float, dict] | None = None
    for card in camera.seen_hands(arena, pose, camera_):
        hand = card.picture
        assert isinstance(hand, Hand)
        corners = camera.hand_box(card)
        middle = tuple(sum(axis) / len(corners) for axis in zip(*corners, strict=True))
        least_px, most_turn_deg = _HAND_LIMITS.get(
            hand.gesture, (LEAST_HAND_PX, MOST_HAND_TURN_DEG)
        )
        if (
            _open_hand_px(middle, eye, ahead) < least_px
            or _turned_deg(card, eye, middle) > most_turn_deg
        ):
            continue
        shown = [camera.where_shown(pose, camera_, corner) for corner in corners]
        left, top = min(x for x, _ in shown), min(y for _, y in shown)
        width = max(x for x, _ in shown) - left
        height = max(y for _, y in shown) - top
        answer: dict = {"confidence": HAND_CONFIDENCE, "gesture": hand.gesture}
        for number, keypoints in enumerate(camera.hand_keypoints(card), 1):
            key = "keypoints" if number == 1 else f"keypoints_{number}"
            answer[key] = [
                dict(zip("xy", camera.where_shown(pose, camera_, point), strict=True))
                for point in keypoints
            ]
        answer["position"] = [left, top, width, height]
        if largest is None or width * height > largest[0]:
            largest = (width * height, answer)
    return json.dumps(_NO_HAND if largest is None else largest[1])


def text_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what text recognition answers for `camera_` on the robot
    `simulation` moves now: the `data` of its inference, as JSON, with a
    line of `words` for each line of each text card it reports, whose
    text's box shows whole (`camera.seen_texts`), within its limits
    (`LEAST_TEXT_PX`, `MOST_TEXT_TURN_DEG`). Lines come bottom first; of
    lines whose capitals share a height in the picture, the right one
    first (ADR-0032).
    """
    arena, pose = simulation.arena_and_pose()
    eye, _, _, ahead = camera.lens(pose, camera_)
    # Each line reported: its capitals' top and bottom in the picture, the
    # middle of its capitals across, and its text.
    shown: list[tuple[float, float, float, str]] = []
    for card in camera.seen_texts(arena, pose, camera_):
        text = card.picture
        assert isinstance(text, Text)
        corners = camera.text_box(card)
        middle = tuple(sum(axis) / len(corners) for axis in zip(*corners, strict=True))
        depth_cm = sum((m - e) * a for m, e, a in zip(middle, eye, ahead, strict=True))
        if (
            text.text_cm * camera.FOCAL_PX / depth_cm < LEAST_TEXT_PX
            or _turned_deg(card, eye, middle) > MOST_TEXT_TURN_DEG
        ):
            continue
        for line, capitals in zip(text.lines, camera.text_capitals(card), strict=True):
            points = [camera.where_shown(pose, camera_, corner) for corner in capitals]
            xs = [x for x, _ in points]
            ys = [y for _, y in points]
            shown.append((min(ys), max(ys), sum(xs) / len(xs), line))
    if not shown:
        return json.dumps(_NO_TEXT)
    # Rows of lines whose capitals share a height with the row's lowest
    # line's, lowest first.
    rows: list[list[tuple[float, float, float, str]]] = []
    for line in sorted(shown, key=lambda line: -line[1]):
        if rows and line[0] < rows[-1][0][1] and line[1] > rows[-1][0][0]:
            rows[-1].append(line)
        else:
            rows.append([line])
    words = [line[3] for row in rows for line in sorted(row, key=lambda line: -line[2])]
    return json.dumps({"score": TEXT_SCORE, "words": words})


def pose_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what pose recognition answers for `camera_` on the robot
    `simulation` moves now: the `data` of its inference, as JSON, for the
    person on each body card it reports, largest first, by the box round
    their joints in the picture: one with at least `LEAST_BODY_JOINTS`
    showing (`camera.seen_bodies`), within its limits (`LEAST_BODY_PX`,
    `MOST_BODY_TURN_DEG`). A joint in the picture is given where it is,
    hidden or not (ADR-0039).
    """
    arena, pose = simulation.arena_and_pose()
    eye, _, _, ahead = camera.lens(pose, camera_)
    people: list[tuple[float, dict]] = []
    for card, joints_shown in camera.seen_bodies(arena, pose, camera_):
        body = card.picture
        assert isinstance(body, Body)
        middle = card.face_point(0, card.height_cm() / 2)
        if (
            joints_shown < LEAST_BODY_JOINTS
            or _turned_deg(card, eye, middle) > MOST_BODY_TURN_DEG
        ):
            continue
        depth_cm = sum((m - e) * a for m, e, a in zip(middle, eye, ahead, strict=True))
        if body.body_cm * camera.FOCAL_PX / depth_cm < LEAST_BODY_PX:
            continue
        points = [
            camera.where_shown(pose, camera_, joint)
            for joint in camera.body_joints(card)
        ]
        given = [point for point in points if camera.in_picture(point)]
        xs, ys = [x for x, _ in given], [y for _, y in given]
        people.append(
            (
                (max(xs) - min(xs)) * (max(ys) - min(ys)),
                {
                    "keypoint": [
                        dict(zip("xy", point, strict=True))
                        if camera.in_picture(point)
                        else _NO_JOINT
                        for point in points
                    ],
                    "score": _BODY_SCORE,
                },
            )
        )
    if not people:
        return "null"
    people.sort(key=lambda size_and_person: -size_and_person[0])
    return json.dumps([person for _, person in people])


def _open_hand_px(
    middle: tuple[float, float, float],
    eye: tuple[float, float, float],
    ahead: tuple[float, float, float],
) -> float:
    """Returns how long, in pixels, the open hand's box would show at
    `middle`, facing a lens at `eye` looking along `ahead`.
    """
    _, top, _, bottom = card_pictures.hand_box("palm")
    depth_cm = sum((m - e) * a for m, e, a in zip(middle, eye, ahead, strict=True))
    return (bottom - top) * HAND_CARD_CM * camera.FOCAL_PX / depth_cm


def _turned_deg(
    card: Card, eye: tuple[float, float, float], point: tuple[float, float, float]
) -> float:
    """Returns how far `card`'s face is turned from facing a lens at
    `eye`, seen from `point` on it, in degrees.
    """
    to_eye = [e - p for e, p in zip(eye, point, strict=True)]
    facing_x, facing_y = card.facing()
    return math.degrees(
        math.acos((to_eye[0] * facing_x + to_eye[1] * facing_y) / math.dist(eye, point))
    )


def _tag_angles(card, right, up, ahead) -> list[float]:
    """Returns AprilTag recognition's `pose_ypr` for `card`, seen by a
    camera whose picture's right and up, and where it looks, point along
    the unit vectors `right`, `up` and `ahead`, in radians, as the
    robot's readings show them
    (docs/robot-behaviour.md › AprilTag recognition): how far the tag is
    turned about the line ahead, π when upright; how far
    its face is turned about the picture's up, positive towards the
    picture's left; and how far it leans about the picture's right,
    positive with its top towards the lens.

    They're the angles of the rotation whose rows are the tag's axes
    (left as seen from in front, up, and into its face) in the camera's
    (the picture's right and down, and ahead), taken as turns about y,
    then x, then z.
    """
    facing_x, facing_y = card.facing()
    tag_axes = (
        (facing_y, -facing_x, 0.0),
        (0.0, 0.0, 1.0),
        (-facing_x, -facing_y, 0.0),
    )
    camera_axes = (right, tuple(-v for v in up), ahead)
    m = [
        [sum(a * b for a, b in zip(tag, cam, strict=True)) for cam in camera_axes]
        for tag in tag_axes
    ]
    return [
        math.atan2(m[1][0], m[1][1]),
        math.atan2(m[0][2], m[2][2]),
        math.asin(max(-1.0, min(1.0, -m[1][2]))),
    ]


def _line_xs(shown: Image.Image) -> tuple[int, int] | None:
    """Returns the x of the line's near and far points in the robot's
    picture, from `seen_tracks`' image `shown`; `None` if no line is seen
    (ADR-0044).
    """
    row_px = LINE_NEAR_ROW_PX
    near = _track_columns(shown, row_px)
    # Below a bar, the line's own piece of track that leads to it.
    while _widest_px(near) > _WIDEST_NEAR_PX:
        row_px += round(1 / _LINE_SCALE)
        if row_px >= camera.HEIGHT_PX:
            return None
        near = _track_columns(shown, row_px)
    if not near:
        return None
    far = _track_columns(shown, LINE_FAR_ROW_PX)
    if not far or _widest_px(far) > _WIDEST_FAR_PX:
        far = near
    return _mean_x(near), _mean_x(far)


def _track_columns(shown: Image.Image, row_px: int) -> list[int]:
    """Returns the columns of `seen_tracks`' image `shown` where a track
    shows on its row for the robot's `row_px`, left to right.
    """
    row = int(row_px * _LINE_SCALE)
    pixels = shown.crop((0, row, shown.width, row + 1)).tobytes()
    return [column for column, value in enumerate(pixels) if value]


def _widest_px(columns: list[int]) -> float:
    """Returns the width of the widest stretch of `columns`, from
    `_track_columns`, without a gap, in the robot's pixels; 0 for none.
    """
    widest = width = 0
    last = None
    for column in columns:
        width = width + 1 if last is not None and column == last + 1 else 1
        widest = max(widest, width)
        last = column
    return widest / _LINE_SCALE


def _mean_x(columns: list[int]) -> int:
    """Returns the mean of `columns`, from `_track_columns`, as an x in
    the robot's picture, rounded to an even number. Requires at least one.
    """
    return 2 * round(sum(columns) / len(columns) / (2 * _LINE_SCALE))


def _junctions_seen(
    arena: Arena, pose: Pose, camera_: Camera, shown: Image.Image
) -> list[dict]:
    """Returns line following's `traffic_sign` for each junction of
    `arena` whose centre shows in `seen_tracks`' image `shown`, at most
    `JUNCTION_SEEN_CM` ahead of `camera_`.
    """
    forward_x, forward_y = pose.forward()
    signs = []
    for junction in arena.junctions():
        label = _JUNCTION_LABELS.get(junction.branches)
        ahead_cm = (
            (junction.x_cm - pose.x_cm) * forward_x
            + (junction.y_cm - pose.y_cm) * forward_y
            - camera_.ahead_cm
        )
        if label is None or ahead_cm > JUNCTION_SEEN_CM:
            continue
        where = camera.where_shown(pose, camera_, (junction.x_cm, junction.y_cm, 0.0))
        if where is None:
            continue
        x, y = where
        if not (0 <= x < camera.WIDTH_PX and 0 <= y < camera.HEIGHT_PX):
            continue
        if not shown.getpixel((int(x * _LINE_SCALE), int(y * _LINE_SCALE))):
            continue
        width, height = _JUNCTION_BOX_PX
        signs.append(
            {
                "label": label,
                "position": [
                    round(x) - width // 2,
                    round(y) - height // 2,
                    width,
                    height,
                ],
            }
        )
    return signs


class _Handlers:
    """The models' requests. A model stays loaded until it's released,
    when a program starts too: what ends a program's models is the SDK's
    cleanup, which releases them all. A model just loaded answers as not
    loaded until it's ready (`Pace.ready_s`). A `load_models` call puts
    the models loaded before it but not in it out of use, until they're
    loaded again or a model is released. Putting the line model out of
    use, or releasing it, forgets its line type. All as the robot's do
    (docs/robot-behaviour.md › Vision).
    """

    def __init__(
        self,
        simulation: Simulation,
        camera_: Camera,
        pace: Pace,
        faces: RegisteredFaces,
    ) -> None:
        self._simulation = simulation
        self._camera = camera_
        self._pace = pace
        self._faces = faces
        # The loaded models, and when each is ready, a time from
        # `Pace.now`; and the models a later load put out of use.
        self._ready_s: dict[str, float] = {}
        self._out_of_use: set[str] = set()
        # The line model's line type, `None` until it's set.
        self._line_type: int | None = None
        self._lock = threading.Lock()

    def load_model(self, request: Message, context) -> Message:
        ready_s = self._pace.ready_s(self._pace.now(), FIRST_LOAD_S, LOAD_S)
        models = [info.model for info in request.models]
        with self._lock:
            for model in [model for model in self._ready_s if model not in models]:
                del self._ready_s[model]
                self._out_of_use.add(model)
                if model == LINE_MODEL:
                    self._line_type = None
            for model in models:
                self._out_of_use.discard(model)
                # Loading a model already loaded doesn't make it wait again.
                self._ready_s.setdefault(model, ready_s)
        return vision_pb2.LoadModelResponse()

    def release_model(self, request: Message, context) -> Message:
        with self._lock:
            # `release_models()` with no names sends none, for every model.
            if request.models:
                for model in request.models:
                    self._ready_s.pop(model, None)
            else:
                self._ready_s.clear()
            if not request.models or LINE_MODEL in request.models:
                self._line_type = None
            self._out_of_use.clear()
        return vision_pb2.ReleaseModelResponse()

    def do_model_inference(self, request: Message, context) -> Message | None:
        came_s = self._pace.now()
        models = [info.model for info in request.models]
        with self._lock:
            loaded = all(
                model in self._ready_s and self._ready_s[model] <= came_s
                for model in models
            )
            out_of_use = any(model in self._out_of_use for model in models)
            line_type = self._line_type
        if out_of_use or (models == [LINE_MODEL] and loaded and line_type is None):
            code, msg = _FAILED
            response = vision_pb2.InferenceResponse(code=code, msg=msg)
            for model in models:
                response.data.inference.add(model=model, data="null")
            return response
        if not loaded:
            code, msg = _NOT_LOADED
            return vision_pb2.InferenceResponse(code=code, msg=msg)
        if models == [COLOUR_MODEL]:
            data = colour_answer(self._simulation, self._camera)
        elif models == [LINE_MODEL] and line_type == SINGLE_TRACK:
            data = line_answer(self._simulation, self._camera)
        elif models == [APRILTAG_MODEL]:
            data = apriltag_answer(self._simulation, self._camera)
        elif models == [FACE_MODEL]:
            data = face_answer(self._simulation, self._camera, self._faces)
        elif models == [FACE_ATTRIBUTE_MODEL]:
            data = face_attribute_answer(self._simulation, self._camera)
        elif models == [GESTURE_MODEL]:
            data = gesture_answer(self._simulation, self._camera)
        elif models == [TEXT_MODEL]:
            data = text_answer(self._simulation, self._camera)
        elif models == [POSE_MODEL]:
            data = pose_answer(self._simulation, self._camera)
        else:
            return None
        response = vision_pb2.InferenceResponse(code=0, msg="success")
        response.data.inference.add(model=models[0], data=data)
        self._pace.answer(came_s, ANSWER_S[models[0]])
        return response

    def set_model_para(self, request: Message, context) -> Message | None:
        # Listing and deleting names answer whether face recognition is
        # loaded or not: the SDK lists the names before loading it.
        # Registering a face, and setting the line type, need the model
        # loaded, though not yet ready.
        if request.invoke == _REGISTER and not self._is_loaded(FACE_MODEL):
            code, msg = _FACE_MODEL_NOT_LOADED
            return vision_pb2.SetModelParaResponse(code=code, msg=msg, data="null")
        if request.invoke == _SET_LINE_TYPE and not self._is_loaded(LINE_MODEL):
            code, msg = _LINE_MODEL_NOT_LOADED
            return vision_pb2.SetModelParaResponse(code=code, msg=msg, data="null")
        if request.invoke == _REGISTER:
            return self._register(json.loads(request.para))
        if request.invoke == _ALL_NAMES:
            return vision_pb2.SetModelParaResponse(
                code=0, msg="success", data=json.dumps(self._faces.names())
            )
        if request.invoke == _DELETE_NAME:
            return self._delete(_face_name(json.loads(request.para)))
        if request.invoke != _SET_LINE_TYPE:
            return None
        # What the robot does with a line type other than the SDK's 0 or
        # 1 isn't known: here it's kept.
        line_type = json.loads(request.para).get("line_type")
        with self._lock:
            self._line_type = line_type
        return vision_pb2.SetModelParaResponse(code=0, msg="success!", data="null")

    def _is_loaded(self, model: str) -> bool:
        """Returns whether `model` is loaded, ready or not."""
        with self._lock:
            return model in self._ready_s

    def _register(self, para: dict) -> Message:
        """Registers the largest face face recognition reports in the
        picture uploaded as `para`'s `img` under its `name`, as the
        robot does; with none, or for a picture the camera didn't send,
        answers as the robot does with no face (ADR-0029).
        """
        name = _face_name(para)
        # The robot's answer for `""` came with a picture uploaded: which
        # it checks first isn't known.
        if name == "":
            return _para_answer(_EMPTY_NAME)
        if not self._faces.was_uploaded(para.get("img")):
            return _para_answer(_NOT_UPLOADED)
        drawn = self._faces.drawn_from(para.get("img"))
        shown = (
            []
            if drawn is None or not isinstance(name, str)
            else _faces_shown(*drawn, self._camera, MOST_FACE_TURN_DEG)
        )
        if not shown:
            return _para_answer(_NO_FACE)
        face, box = shown[0]
        self._faces.register(name, face.person)
        return vision_pb2.SetModelParaResponse(
            code=0, msg="success", data=json.dumps({"position": box})
        )

    def _delete(self, name) -> Message:
        """Deletes `name`, answering as the robot does: also for a name
        not registered, but for `""` and names with `"` in them.
        """
        if name == "":
            return _para_answer(_DELETE_EMPTY_NAME)
        # Seen on the robot for a name not registered, the only kind the
        # SDK leaves: it uploads the picture for a name with `"` under
        # another file name, so registering it answers `_NOT_UPLOADED`.
        if isinstance(name, str) and '"' in name:
            return _para_answer(_DELETE_QUOTED_NAME)
        self._faces.delete(name)
        return vision_pb2.SetModelParaResponse(code=0, msg="success", data="null")


def _face_name(para: dict) -> object:
    """Returns the name in `para`, sent to register or delete a face: a
    whole number as its digits, as the robot takes one
    (docs/robot-behaviour.md › Faces), and anything else as it is.
    """
    name = para.get("name")
    return str(name) if type(name) is int else name


def _para_answer(answer: tuple[int, str]) -> Message:
    """Returns a `setModelPara` answer with `answer`'s code and message,
    and no data.
    """
    code, msg = answer
    return vision_pb2.SetModelParaResponse(code=code, msg=msg, data="null")
