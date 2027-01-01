"""The vision models through the SDK: loading and releasing them, the
answers of colour recognition, single-track line following, AprilTag
recognition, face recognition and face attributes, gesture, text and
pose recognition, and registering faces.
"""

import base64
import json
import math
import time
from dataclasses import replace
from functools import partial
from types import SimpleNamespace

import pytest
import requests
from ugot.grpc_pb import vision_pb2

from ugot_simulator import camera, fake_robot, mecanum, vision
from ugot_simulator.arena import (
    CARD_THICKNESS_CM,
    DEFAULT_BODY_CM,
    DEFAULT_FACE_CM,
    Arena,
    Body,
    Card,
    Face,
    Hand,
    Obstacle,
    Pose,
    Prop,
    Tag,
    Text,
    Track,
)
from ugot_simulator.arena_file import default_arena
from ugot_simulator.registered_faces import RegisteredFaces
from ugot_simulator.vision import (
    APRILTAG_MODEL,
    COLOUR_MODEL,
    FACE_ATTRIBUTE_MODEL,
    FACE_MODEL,
    GESTURE_MODEL,
    LINE_MODEL,
    POSE_MODEL,
    SINGLE_TRACK,
    TEXT_MODEL,
)


def infer(got, model: str):
    """Sends `doModelInference` for `model` as the SDK's `get_*` methods
    do, and returns the response.
    """
    request = vision_pb2.InferenceRequest(need_pic=False)
    request.models.add().model = model
    return got.VISION.client.doModelInference(request)


def test_model_not_loaded_answers_as_the_robots(got, caplog):
    # As on the robot (docs/robot-behaviour.md › Vision), whether or not
    # the simulator models it.
    for model in (COLOUR_MODEL, "gesture"):
        response = infer(got, model)
        assert (response.code, response.msg) == (1006, "get pic failed!")
        assert not response.data.inference
    assert got.get_color_total_info() == ["", "", -1, -1, -1, -1, -1]
    assert not caplog.records


@pytest.mark.parametrize(
    "answer",
    [
        vision.apriltag_answer,
        vision.colour_answer,
        vision.face_attribute_answer,
        partial(vision.face_answer, faces=RegisteredFaces()),
        vision.gesture_answer,
        vision.line_answer,
        vision.pose_answer,
        vision.text_answer,
    ],
)
def test_every_model_sees_the_arena_and_pose_of_one_moment(answer):
    """From `Simulation.arena_and_pose` alone: `Simulation.arena` leaves
    out what the clamp has moved.
    """
    arena = default_arena()
    simulation = SimpleNamespace(arena_and_pose=lambda: (arena, arena.start))
    json.loads(answer(simulation, mecanum.CAMERA))


def test_prop_just_taken_or_put_down_is_seen_so_at_once():
    """With no ticker to bring the simulation up to date first."""
    now_s = 0.0
    right_cm, ahead_cm, _ = mecanum.ARM.jaws_cm((0, -35, -35))
    ball = Prop("ball", "red", 100 + right_cm, 50 + ahead_cm, 4)
    arena = Arena(200, 200, 15, (), Pose(100, 50, 0), props=(ball,))
    simulation = mecanum.simulation(arena, lambda: now_s, mecanum.ARM_MODEL)

    def seen() -> list | None:
        return json.loads(vision.colour_answer(simulation, mecanum.CAMERA))

    simulation.move_clamp(close=False)
    simulation.turn_joints_to({1: -35, 2: -35}, 1)
    now_s += 1
    simulation.move_clamp(close=True)
    assert seen()
    now_s += mecanum.ARM.clamp_s
    assert seen() is None
    simulation.move_clamp(close=False)
    assert seen()


def test_colour_recognition_reports_each_prop_seen_largest_first(got, caplog):
    assert got.load_models([COLOUR_MODEL])
    response = infer(got, COLOUR_MODEL)
    assert (response.code, response.msg) == (0, "success")
    [inference] = response.data.inference
    assert inference.model == COLOUR_MODEL
    # From the default arena's start: its blue cube and red ball.
    found = json.loads(inference.data)
    assert [(f["color"], f["shape"]) for f in found] == [
        ("blue", "square"),
        ("red", "ball"),
    ]
    for f in found:
        left, top, width, height = f["position"]
        assert 0 < left < camera.WIDTH_PX - width
        assert 0 < top < camera.HEIGHT_PX - height
        assert f["area"] == width * height
    assert found[0]["area"] > found[1]["area"]
    assert got.get_color_total_info()[:2] == ["Blue", "Cube"]
    assert not caplog.records


def test_nothing_seen_is_null(start_simulation, connect_sdk):
    start_simulation(arena_with())
    got = connect_sdk()
    got.load_models([COLOUR_MODEL])
    [inference] = infer(got, COLOUR_MODEL).data.inference
    assert inference.data == "null"


def test_released_model_answers_as_not_loaded(got):
    got.load_models([COLOUR_MODEL, "gesture"])
    got.release_models([COLOUR_MODEL])
    assert infer(got, COLOUR_MODEL).code == 1006
    got.load_models([COLOUR_MODEL])
    # Every model, as the SDK's `release_models()` sends no names.
    got.release_models()
    assert infer(got, COLOUR_MODEL).code == 1006
    assert infer(got, "gesture").code == 1006


def test_models_wait_to_answer_only_when_loaded_with_nothing_loaded(
    start_simulation, connect_sdk
):
    # Paced, as students' programs get it (ADR-0045).
    start_simulation(paced=True)
    got = connect_sdk()
    got.load_models([COLOUR_MODEL])
    assert infer(got, COLOUR_MODEL).code == 1006
    # Taking the place of one that isn't ready yet makes it no sooner.
    got.load_models([APRILTAG_MODEL])
    assert infer(got, APRILTAG_MODEL).code == 1006
    time.sleep(vision.VISION_START_S)
    assert infer(got, APRILTAG_MODEL).code == 0
    got.load_models([COLOUR_MODEL])
    assert infer(got, COLOUR_MODEL).code == 0
    got.release_models()
    got.load_models([COLOUR_MODEL])
    assert infer(got, COLOUR_MODEL).code == 1006


def test_loaded_model_not_simulated_is_skipped(got, caplog):
    got.load_models(["traffic_sign"])
    got.get_traffic_total_info()
    [record] = caplog.records
    assert "get_traffic_total_info" in record.getMessage()


# A robot facing up the default arena, its camera's lens at `LENS_Y_CM`.
POSE = Pose(120, 40, 0)
LENS_Y_CM = POSE.y_cm + mecanum.CAMERA.ahead_cm


@pytest.mark.parametrize(
    ("things", "reported"),
    [
        ((Prop("ball", "red", 120, LENS_Y_CM + 100 + 2, 4),), True),
        ((Prop("ball", "red", 120, LENS_Y_CM + 150 + 2, 4),), False),
        ((Prop("cube", "blue", 120, LENS_Y_CM + 150 + 2.5, 5),), False),
        (
            # A quarter of a ball 50 cm ahead shows past a box.
            (
                Prop("ball", "red", 120, LENS_Y_CM + 50 + 2, 4),
                Obstacle(118.3, LENS_Y_CM + 40, 5, 2, 10),
            ),
            False,
        ),
    ],
    ids=[
        "ball 1 m ahead",
        "ball 1.5 m ahead",
        "cube 1.5 m ahead",
        "a quarter of a ball",
    ],
)
def test_prop_is_reported_only_if_enough_of_it_shows(things, reported):
    """As the robot's: docs/robot-behaviour.md › Colour recognition."""
    arena = replace(
        default_arena(),
        obstacles=tuple(t for t in things if isinstance(t, Obstacle)),
        props=tuple(t for t in things if isinstance(t, Prop)),
    )
    simulation = mecanum.simulation(replace(arena, start=POSE))
    [shown] = camera.seen_props(arena, POSE, mecanum.CAMERA)
    answer = json.loads(vision.colour_answer(simulation, mecanum.CAMERA))
    assert (answer is not None) == reported
    if not reported:
        assert min(shown.box[2:]) < vision.LEAST_SIZE_PX


def line_answer(pose: Pose) -> dict:
    """Returns line following's answer from `pose` in the default arena."""
    simulation = mecanum.simulation(replace(default_arena(), start=pose))
    return json.loads(vision.line_answer(simulation, mecanum.CAMERA))


def test_line_model_answers_failed_until_its_line_type_is_set(got, caplog):
    """As the robot's: docs/robot-behaviour.md › Vision."""

    def answer():
        response = infer(got, LINE_MODEL)
        return response.code, response.msg, [i.data for i in response.data.inference]

    got.load_models([LINE_MODEL])
    assert answer() == (1, "failed", ["null"])
    assert got.get_single_track_total_info() == [0, 0, 0, 0]
    got.set_track_recognition_line(SINGLE_TRACK)
    assert answer()[:2] == (0, "success")
    # Releasing it forgets the line type, by name or with every model.
    for names in ([LINE_MODEL], []):
        got.release_models(names)
        got.load_models([LINE_MODEL])
        assert answer()[0] == 1
        got.set_track_recognition_line(SINGLE_TRACK)
        assert answer()[0] == 0
    assert not caplog.records


def test_line_type_and_registering_need_their_model_loaded(got):
    """As the robot's: docs/robot-behaviour.md › Vision."""
    line_type = vision_pb2.SetModelParaRequest(
        model=LINE_MODEL,
        invoke="setTrackingColorAndLineType",
        para=json.dumps({"color": 0, "line_type": SINGLE_TRACK}),
    )
    response = got.VISION.client.setModelPara(line_type)
    assert (response.code, response.msg) == (1007, "Model has not been loaded!")
    response = got.VISION.face_recognition_insert_data("Ada.jpg", "Ada")
    assert (response.code, response.msg) == (1007, "Model is not loaded!")
    # The line type wasn't kept.
    got.load_models([LINE_MODEL])
    assert infer(got, LINE_MODEL).code == 1


def test_load_puts_models_loaded_before_out_of_use(got):
    """As the robot's: docs/robot-behaviour.md › Vision."""
    got.load_models([FACE_MODEL, FACE_ATTRIBUTE_MODEL])
    # As `face_recognition_add_name` loads it.
    got.load_models([FACE_MODEL])
    assert infer(got, FACE_MODEL).code == 0
    response = infer(got, FACE_ATTRIBUTE_MODEL)
    assert (response.code, response.msg) == (1, "failed")
    got.load_models([COLOUR_MODEL])
    assert infer(got, FACE_MODEL).code == 1
    # Releasing any model leaves them not loaded.
    got.release_models([COLOUR_MODEL])
    assert infer(got, FACE_MODEL).code == 1006
    assert infer(got, FACE_ATTRIBUTE_MODEL).code == 1006
    # Loaded again, a model put out of use answers.
    got.load_models([FACE_ATTRIBUTE_MODEL])
    assert infer(got, FACE_ATTRIBUTE_MODEL).code == 0


def test_line_model_put_out_of_use_forgets_its_line_type(got):
    """As the robot's: docs/robot-behaviour.md › Vision."""
    got.load_models([LINE_MODEL])
    got.set_track_recognition_line(SINGLE_TRACK)
    got.load_models([COLOUR_MODEL])
    got.load_models([LINE_MODEL])
    assert infer(got, LINE_MODEL).code == 1
    got.set_track_recognition_line(SINGLE_TRACK)
    assert infer(got, LINE_MODEL).code == 0


@pytest.mark.parametrize(
    ("pose", "expected"),
    [
        # From the start, on the track, facing the Y 29 cm ahead.
        (default_arena().start, [0, 1, 0, 0]),
        # The Y 20 cm ahead of the camera, and its box around where it shows.
        (Pose(150, 109, 0), [0, 2, 320, 393]),
        # The crossroad 20 cm ahead, and 25 cm ahead, where it isn't seen.
        (Pose(150, 81, 180), [0, 3, 320, 393]),
        (Pose(150, 86, 180), [0, 1, 0, 0]),
        # No track in view.
        (Pose(40, 120, 0), [-1, 0, 0, 0]),
    ],
    ids=["start", "Y 20 cm ahead", "crossroad 20 cm", "crossroad 25 cm", "no track"],
)
def test_single_track_result(pose, expected, start_simulation, connect_sdk, caplog):
    start_simulation(replace(default_arena(), start=pose))
    got = connect_sdk()
    got.load_models([LINE_MODEL])
    got.set_track_recognition_line(SINGLE_TRACK)
    assert got.get_single_track_total_info() == pytest.approx(expected, abs=2)
    assert not caplog.records


@pytest.mark.parametrize(
    ("x_cm", "robot_offset"),
    # How the robot's offset changed, slid 2 cm to its left and to its
    # right (docs/robot-behaviour.md › Line following).
    [(148, -42), (152, 49)],
    ids=["2 cm left", "2 cm right"],
)
def test_offset_slid_off_the_track_is_as_the_robots(x_cm, robot_offset):
    answer = line_answer(Pose(x_cm, 100, 0))
    assert answer["offset"] == pytest.approx(robot_offset, abs=8)
    near, far = answer["single_start"], answer["single_end"]
    assert answer["offset"] == 320 - (near[0] + far[0]) // 2
    # Measured, as the robot's, in a picture half its size.
    assert near[0] % 2 == 0 and far[0] % 2 == 0


def test_row_across_a_ys_branches_reads_between_them():
    # The Y 20 cm ahead: the far row, about 26 cm ahead, crosses both its
    # branches, and none of the track shows on it in between.
    answer = line_answer(Pose(150, 109, 0))
    assert answer["single_end"] == [320, vision.LINE_FAR_ROW_PX]


def test_row_past_a_tracks_end_takes_the_others_x():
    # Facing the end of the straight track, 19 cm ahead of the camera:
    # the near row crosses it, the far row is past it.
    answer = line_answer(Pose(152, 50, 180))
    near, far = answer["single_start"], answer["single_end"]
    assert near[0] != 320
    assert far == [near[0], vision.LINE_FAR_ROW_PX]
    assert answer["offset"] == 320 - near[0]


@pytest.mark.parametrize("side", [-1, 1], ids=["left", "right"])
def test_right_angle_corners_bar_doesnt_pull_the_offset(side):
    # As on the robot, with the bar's middle from just short of the near
    # row to past the far one (docs/robot-behaviour.md › Line following).
    start = Pose(150, 60, 0)
    empty = Arena(300, 240, 15, (), start)
    for half_cm in range(29, 60):
        bar_y_cm = start.y_cm + mecanum.CAMERA.ahead_cm + half_cm / 2
        track = Track(((150, 45), (150, bar_y_cm), (150 + side * 40, bar_y_cm)))
        arena = replace(empty, tracks=(track,))
        answer = json.loads(
            vision.line_answer(mecanum.simulation(arena), mecanum.CAMERA)
        )
        assert answer["single_start"] != [-1, -1], f"{half_cm / 2} cm ahead"
        assert answer["single_end"] != [-1, -1], f"{half_cm / 2} cm ahead"
        assert answer["offset"] == pytest.approx(0, abs=2), f"{half_cm / 2} cm ahead"


def test_track_starting_past_the_near_row_isnt_seen():
    # As on the robot (ADR-0044): a track whose end is 20 cm ahead of the
    # camera crosses the far row alone.
    def answer(ahead_cm: float) -> dict:
        start = Pose(150, 100, 0)
        end_y_cm = start.y_cm + mecanum.CAMERA.ahead_cm + ahead_cm
        track = Track(((150, end_y_cm), (150, end_y_cm + 60)))
        arena = replace(default_arena(), tracks=(track,), start=start)
        simulation = mecanum.simulation(arena)
        return json.loads(vision.line_answer(simulation, mecanum.CAMERA))

    assert answer(10)["single_start"] == [320, vision.LINE_NEAR_ROW_PX]
    assert answer(20) == {
        "offset": -1,
        "single_end": [-1, -1],
        "single_start": [-1, -1],
    }


def test_junction_hidden_behind_a_box_isnt_reported():
    def seen(*obstacles: Obstacle) -> dict:
        arena = replace(default_arena(), obstacles=obstacles, start=Pose(150, 109, 0))
        return json.loads(vision.line_answer(mecanum.simulation(arena), mecanum.CAMERA))

    assert "traffic_sign" in seen()
    # Across the track, between the lens and the Y 20 cm ahead of it.
    assert "traffic_sign" not in seen(Obstacle(150, 134, 10, 3, 5))


def test_double_track_is_skipped(got, caplog):
    got.load_models([LINE_MODEL])
    got.set_track_recognition_line(1)
    got.get_double_track_total_info()
    [record] = caplog.records
    assert "get_double_track_total_info" in record.getMessage()


# The card the robot was tested with: tag 3, its black square 4.1 cm
# across (docs/robot-behaviour.md › AprilTag recognition).
ROBOTS_TAG_CM = 4.1


def card_ahead(ahead_cm: float, right_cm: float = 0, tag_id: int = 3) -> Card:
    """Returns the robot's card `ahead_cm` ahead of `POSE`'s lens, face to
    face, and `right_cm` to its right, facing it.
    """
    return Card(
        POSE.x_cm + right_cm,
        LENS_Y_CM + ahead_cm + CARD_THICKNESS_CM / 2,
        180,
        Tag(tag_id, ROBOTS_TAG_CM),
    )


def apriltag_answer(*things, pose: Pose = POSE) -> list[dict]:
    """Returns AprilTag recognition's tags from `pose`, with `things`
    alone in the default arena, or [] for its `null`.
    """
    arena = replace(
        default_arena(),
        start=pose,
        obstacles=tuple(t for t in things if isinstance(t, Obstacle)),
        props=tuple(t for t in things if isinstance(t, Prop)),
        cards=tuple(t for t in things if isinstance(t, Card)),
        tracks=(),
    )
    answer = json.loads(
        vision.apriltag_answer(mecanum.simulation(arena), mecanum.CAMERA)
    )
    return [] if answer is None else answer["apriltag"]


@pytest.mark.parametrize(
    ("ahead_cm", "robots"),
    [
        (
            30,
            {
                "center_y": 300.6,
                "position": [304, 269, 64, 62],
                "instance": [0.377, 0.527, 0.753],
                "bearing_v": 0.132,
            },
        ),
        (
            50,
            {
                "center_y": 273.1,
                "position": [318, 253, 39, 39],
                "instance": [0.616, 0.862, 1.232],
                "bearing_v": 0.073,
            },
        ),
    ],
    ids=["30 cm", "50 cm"],
)
def test_apriltag_reports_a_tag_ahead_as_the_robot_did(ahead_cm, robots):
    """The robot's readings:
    docs/robot-behaviour.md › AprilTag recognition. Across, it showed
    things straight ahead about 16 pixels right of the middle, which the
    simulator doesn't copy.
    """
    [tag] = apriltag_answer(card_ahead(ahead_cm))
    assert tag["id"] == 3
    assert tag["center"] == pytest.approx([320, robots["center_y"]], abs=5)
    left, top, width, height = tag["position"]
    assert [width, height] == pytest.approx(robots["position"][2:], abs=2)
    assert left + width / 2 == pytest.approx(tag["center"][0], abs=1)
    assert top + height / 2 == pytest.approx(tag["center"][1], abs=1)
    assert tag["instance"] == pytest.approx(robots["instance"], rel=0.03)
    assert tag["bearingAngle"] == pytest.approx([0, robots["bearing_v"]], abs=0.01)
    # As the robot's, square on: about π, then 0, and the camera's tilt
    # down, as if the tag leaned towards it.
    assert tag["pose_ypr"] == pytest.approx(
        [math.pi, 0, math.radians(mecanum.CAMERA.tilt_down_deg)], abs=0.01
    )


def test_apriltag_bearings_and_turn_are_signed_as_the_robots():
    """Right of the middle and below it, the bearings are positive; a
    tag whose face turns to the picture's left has a positive turn
    (docs/robot-behaviour.md › AprilTag recognition).
    """
    [tag] = apriltag_answer(card_ahead(30, right_cm=10))
    assert tag["bearingAngle"][0] > 0
    assert tag["bearingAngle"][1] > 0
    assert tag["bearingAngle"][0] == pytest.approx(
        math.atan((tag["center"][0] - 320) / camera.FOCAL_PX)
    )
    # The robot turned 20° right: the card's face now turns to the
    # picture's right, and shows left of the middle.
    [tag] = apriltag_answer(card_ahead(30), pose=replace(POSE, heading_deg=-20))
    assert tag["bearingAngle"][0] < 0
    assert tag["pose_ypr"][1] == pytest.approx(math.radians(-20), abs=0.01)


def facing_turned(card: Card, turn_deg: float, ahead_cm: float = 30) -> Pose:
    """Returns where a robot looks straight at `card` from `ahead_cm`
    ahead of its lens, with the card's face turned `turn_deg` from facing
    it, as the robot's prints were turned on the spot.
    """
    heading = math.radians(turn_deg)
    forward_x, forward_y = -math.sin(heading), math.cos(heading)
    back_cm = mecanum.CAMERA.ahead_cm + ahead_cm
    face_x, face_y, _ = card.face_point(0, 0)
    return Pose(face_x - back_cm * forward_x, face_y - back_cm * forward_y, turn_deg)


@pytest.mark.parametrize(
    ("things", "pose", "reported"),
    [
        ((card_ahead(125),), POSE, True),
        ((card_ahead(150),), POSE, False),
        # Its bottom left corner behind a 3 cm box.
        (
            (card_ahead(30), Obstacle(POSE.x_cm - 2, LENS_Y_CM + 25, 3, 3, 3)),
            POSE,
            False,
        ),
        # All of it in the picture, near its right side, and its left.
        ((card_ahead(30, right_cm=17),), POSE, False),
        ((card_ahead(30, right_cm=-17),), POSE, False),
        # Its right edge past the picture's.
        ((card_ahead(30, right_cm=21),), POSE, False),
        # Near enough to show large either way (`MOST_TAG_TURN_DEG`).
        ((card_ahead(15),), facing_turned(card_ahead(15), 65, ahead_cm=15), True),
        ((card_ahead(15),), facing_turned(card_ahead(15), 75, ahead_cm=15), False),
        ((replace(card_ahead(30), facing_deg=0),), POSE, False),
    ],
    ids=[
        "1.25 m ahead",
        "1.5 m ahead",
        "a corner hidden",
        "near the right side",
        "near the left side",
        "cut off",
        "turned 65°",
        "turned 75°",
        "from behind",
    ],
)
def test_apriltag_is_reported_only_if_whole_large_and_inside_enough(
    things, pose, reported
):
    """As the robot's: docs/robot-behaviour.md › AprilTag recognition."""
    assert (apriltag_answer(*things, pose=pose) != []) == reported


def test_apriltag_reports_tags_largest_first(got, caplog):
    nearer, farther = card_ahead(30, right_cm=-8, tag_id=1), card_ahead(50, 10, 2)
    tags = apriltag_answer(farther, nearer)
    assert [tag["id"] for tag in tags] == [1, 2]
    # Through the SDK, from the default arena's start: its tag 0, on the
    # far wall, straight ahead.
    assert got.load_models([APRILTAG_MODEL])
    [[tag_id, *_, distance10, _, _, _, _, _]] = got.get_apriltag_total_info()
    lens_y = default_arena().start.y_cm + mecanum.CAMERA.ahead_cm
    assert tag_id == 0
    assert distance10 == pytest.approx(
        (default_arena().depth_cm - lens_y) / 100, abs=0.02
    )
    # There are no QR codes.
    assert got.get_qrcode_total_info() == []
    assert got.get_qrcode_apriltag_total_info()[:2] == ["", 0]
    assert not caplog.records


def test_answers_come_as_late_as_the_robots(start_simulation, connect_sdk):
    # Paced, as students' programs get it (ADR-0027).
    start_simulation(paced=True)
    got = connect_sdk()

    def took_s(call) -> float:
        # As `camera.Pace`'s clock, which says why.
        start = time.perf_counter()
        call()
        return time.perf_counter() - start

    got.load_models(list(vision.ANSWER_S))
    time.sleep(vision.VISION_START_S)
    got.set_track_recognition_line(SINGLE_TRACK)
    for model, answer_s in vision.ANSWER_S.items():
        assert took_s(lambda model=model: infer(got, model)) >= answer_s
    # Not `got.open_camera`, which sleeps; `test_camera.py` checks it.
    got.VISION.openCamera()
    assert took_s(got.read_camera_data) >= camera.PICTURE_S


def face_card(
    ahead_cm: float,
    right_cm: float = 0,
    person: str = "A",
    emotion: str = "calm",
    mask: str = "none",
) -> Card:
    """Returns a card with `person`'s face, as big as the robot was tested
    with, `ahead_cm` ahead of `POSE`'s lens, face to face, and
    `right_cm` to its right, facing it.
    """
    return Card(
        POSE.x_cm + right_cm,
        LENS_Y_CM + ahead_cm + CARD_THICKNESS_CM / 2,
        180,
        Face(person, emotion, mask, DEFAULT_FACE_CM),
    )


def arena_with(*things, pose: Pose = POSE) -> Arena:
    """Returns the default arena with `things` alone in it, and the robot
    starting at `pose`.
    """
    return replace(
        default_arena(),
        start=pose,
        obstacles=tuple(t for t in things if isinstance(t, Obstacle)),
        props=tuple(t for t in things if isinstance(t, Prop)),
        cards=tuple(t for t in things if isinstance(t, Card)),
        tracks=(),
    )


def face_answers(
    *things, pose: Pose = POSE, faces: RegisteredFaces | None = None
) -> tuple[list[dict], list[dict]]:
    """Returns face recognition's and face attributes' faces from `pose`,
    with `things` alone in the default arena and the people registered
    in `faces`, each [] for its `null`.
    """
    simulation = mecanum.simulation(arena_with(*things, pose=pose))
    named = json.loads(
        vision.face_answer(simulation, mecanum.CAMERA, faces or RegisteredFaces())
    )
    attributes = json.loads(vision.face_attribute_answer(simulation, mecanum.CAMERA))
    return named or [], attributes or []


@pytest.mark.parametrize(
    ("ahead_cm", "robots_width", "robots_height"),
    [
        (15, (105, 118), (139, 148)),
        (20, (82, 90), (101, 116)),
        (30, (54, 61), (64, 75)),
    ],
    ids=["15 cm", "20 cm", "30 cm"],
)
def test_face_ahead_is_reported_as_the_robot_did(ahead_cm, robots_width, robots_height):
    """The robot's boxes: docs/robot-behaviour.md › Faces. An
    unregistered face is a stranger's, named "" with no confidence.
    """
    [named], [attributes] = face_answers(face_card(ahead_cm))
    left, top, width, height = named["position"]
    assert robots_width[0] <= width <= robots_width[1]
    assert robots_height[0] <= height <= robots_height[1]
    assert left + width / 2 == pytest.approx(camera.WIDTH_PX / 2, abs=1)
    assert 0 < top < camera.HEIGHT_PX - height
    assert named["name"] == ""
    assert named["confidence"] == 0
    assert attributes["position"] == named["position"]


@pytest.mark.parametrize(
    ("card", "pose", "named", "attributes"),
    [
        (face_card(33), POSE, True, True),
        (face_card(35), POSE, False, False),
        # All of it in the picture, near its right side.
        (face_card(30, right_cm=19), POSE, True, True),
        # Its box's right edge past the picture's.
        (face_card(30, right_cm=20), POSE, False, False),
        (face_card(30), facing_turned(face_card(30), 30), True, True),
        (face_card(30), facing_turned(face_card(30), 45), False, True),
        (face_card(30), facing_turned(face_card(30), 60), False, False),
        (replace(face_card(30), facing_deg=0), POSE, False, False),
    ],
    ids=[
        "33 cm ahead",
        "35 cm ahead",
        "near the side",
        "cut off",
        "turned 30°",
        "turned 45°",
        "turned 60°",
        "from behind",
    ],
)
def test_face_is_reported_only_if_whole_large_and_facing_enough(
    card, pose, named, attributes
):
    """As the robot's: docs/robot-behaviour.md › Faces. Face attributes
    find faces turned farther than face recognition does.
    """
    answers = face_answers(card, pose=pose)
    assert [answer != [] for answer in answers] == [named, attributes]


def test_face_with_its_lower_half_hidden_isnt_reported():
    """As the robot's: docs/robot-behaviour.md › Faces."""
    low_box = Obstacle(POSE.x_cm, LENS_Y_CM + 25, 10, 1, 3)
    assert face_answers(face_card(30), low_box) == ([], [])


@pytest.mark.parametrize(
    ("face", "codes"),
    [
        (("A", "happy", "none"), (0, 1, 1)),
        (("B", "calm", "worn"), (0, 2, 0)),
        (("C", "surprised", "under the nose"), (1, 3, 2)),
        (("D", "angry", "none"), (1, 0, 1)),
    ],
)
def test_face_attributes_are_the_robots_codes(face, codes):
    """Gender, emotion and mask, as `vision`'s tables give them."""
    person, emotion, mask = face
    _, [attributes] = face_answers(face_card(25, 0, person, emotion, mask))
    assert (attributes["gender"], attributes["emotion"], attributes["mask"]) == codes


def test_faces_are_listed_largest_first():
    nearer = face_card(20, right_cm=-6, person="A")
    farther = face_card(30, right_cm=6, person="C")
    named, attributes = face_answers(farther, nearer)
    assert [answer["position"][2] for answer in named] == [86, 58]
    assert [answer["gender"] for answer in attributes] == [0, 1]
    assert named[0]["position"][0] < named[1]["position"][0]


def upload(address: str, file_name: str, picture: bytes) -> dict:
    """Uploads `picture` as `file_name` to the picture port at `address`,
    as `face_recognition_add_name` does, and returns the answer.
    """
    response = requests.post(
        f"http://{address}:{fake_robot.PICTURE_PORT}/vision/picture",
        files={"file": (file_name, picture)},
        timeout=5,
    )
    return response.json()


def register(got, address: str, name: str) -> vision_pb2.SetModelParaResponse:
    """Registers the face in the camera's picture now under `name`, by
    the picture port at `address`, as
    `face_recognition_add_name` does, without its countdown or the file
    it writes beside the SDK.
    """
    got.load_models([FACE_MODEL])
    # Not `got.open_camera`, which then sleeps.
    got.VISION.openCamera()
    picture = base64.b64decode(got.VISION.readCameraData().pdata)
    assert upload(address, f"{name}.jpg", picture) == {"code": 0, "msg": "success."}
    return got.VISION.face_recognition_insert_data(f"{name}.jpg", name)


@pytest.mark.usefixtures("picture_server")
def test_registered_face_is_named_until_deleted(
    start_simulation, connect_sdk, simulator_address
):
    """As the robot's: docs/robot-behaviour.md › Faces (ADR-0029)."""
    simulation = start_simulation(arena_with(face_card(25, person="B")))
    got = connect_sdk()
    # Listing works before loading `FACE_MODEL`, as the SDK does.
    assert got.face_recognition_get_all_names() == []
    assert got.load_models([FACE_MODEL])

    response = register(got, simulator_address, "Ada")
    [stranger] = json.loads(
        vision.face_answer(simulation, mecanum.CAMERA, RegisteredFaces())
    )
    assert (response.code, response.msg) == (0, "success")
    assert json.loads(response.data) == {"position": stranger["position"]}
    assert got.face_recognition_get_all_names() == ["Ada"]
    [[name, *_]] = got.get_face_recognition_total_info()
    assert name == "Ada"
    # Another program starting keeps the names.
    got = connect_sdk()
    assert got.face_recognition_get_all_names() == ["Ada"]
    assert got.load_models([FACE_MODEL])
    [named] = json.loads(infer(got, FACE_MODEL).data.inference[0].data)
    assert named["confidence"] == vision.FACE_CONFIDENCE

    # Deleting also works with `FACE_MODEL` released.
    got.release_models()
    got.face_recognition_delete_name("Ada")
    assert got.face_recognition_get_all_names() == []
    assert got.load_models([FACE_MODEL])
    [[name, *_]] = got.get_face_recognition_total_info()
    assert name != "Ada"


def test_face_characteristics_come_through_the_sdk(start_simulation, connect_sdk):
    start_simulation(arena_with(face_card(25, person="B", emotion="calm", mask="worn")))
    got = connect_sdk()
    assert got.load_models([FACE_ATTRIBUTE_MODEL])
    [[gender, mask, emotion, center_x, center_y, height, width, area]] = (
        got.get_face_characteristic_total_info()
    )
    assert (gender, mask, emotion) == ("Male", "Wearing masks", "Calm")
    assert center_x == pytest.approx(camera.WIDTH_PX / 2, abs=1)
    assert 0 < center_y < camera.HEIGHT_PX
    assert area == width * height > 0


@pytest.mark.usefixtures("picture_server")
def test_registering_with_two_faces_picks_the_largest(
    start_simulation, connect_sdk, simulator_address
):
    nearer = face_card(20, right_cm=-6, person="A")
    farther = face_card(30, right_cm=6, person="C")
    start_simulation(arena_with(farther, nearer))
    got = connect_sdk()
    assert register(got, simulator_address, "Ada").code == 0
    found = got.get_face_recognition_total_info()
    assert [row[0] for row in found] == ["Ada", "Stranger"]


@pytest.mark.usefixtures("picture_server")
def test_picture_with_no_face_or_not_the_cameras_registers_none(
    start_simulation, connect_sdk, simulator_address
):
    """As the robot answers a picture with no face in it:
    docs/robot-behaviour.md › Faces (ADR-0029).
    """
    start_simulation(arena_with())
    got = connect_sdk()
    response = register(got, simulator_address, "Ada")
    assert (response.code, response.msg, response.data) == (
        1,
        "Can not find face",
        "null",
    )
    # A photo of the student's own, say, which the camera didn't take.
    assert upload(simulator_address, "Bo.jpg", b"not the camera's picture")["code"] == 0
    response = got.VISION.face_recognition_insert_data("Bo.jpg", "Bo")
    assert response.code == 1
    assert got.face_recognition_get_all_names() == []


@pytest.mark.usefixtures("picture_server")
@pytest.mark.parametrize("name", ["a\\b", " Ada"], ids=["backslash", "leading space"])
def test_face_is_registered_under_its_name_as_typed(
    name, start_simulation, connect_sdk, simulator_address
):
    """As the robot's: docs/robot-behaviour.md › Faces."""
    start_simulation(arena_with(face_card(25)))
    got = connect_sdk()
    assert register(got, simulator_address, name).code == 0
    assert got.face_recognition_get_all_names() == [name]


@pytest.mark.usefixtures("picture_server")
def test_empty_name_and_one_with_a_quote_are_turned_down(
    start_simulation, connect_sdk, simulator_address
):
    """As the robot's: docs/robot-behaviour.md › Faces."""
    start_simulation(arena_with(face_card(25)))
    got = connect_sdk()
    answers = [register(got, simulator_address, name) for name in ['a"b', ""]]
    assert [(answer.code, answer.msg) for answer in answers] == [
        (1, "Pic file is not exist"),
        (1008, "Name  is empty"),
    ]
    assert got.face_recognition_get_all_names() == []
    answers = [got.VISION.face_recognition_delete_name(name) for name in ['a"b', ""]]
    assert [(answer.code, answer.msg) for answer in answers] == [
        (1, "delFace operate database failed!"),
        (1008, "There is no name!"),
    ]


@pytest.mark.usefixtures("picture_server")
@pytest.mark.parametrize(
    ("name", "code", "names"),
    # A whole number as the robot does (docs/robot-behaviour.md › Faces);
    # what it does with another isn't known.
    [(5, 0, ["5"]), (5.5, 1, [])],
    ids=["whole number", "other number"],
)
def test_face_registered_and_deleted_under_a_number(
    name, code, names, start_simulation, connect_sdk, simulator_address
):
    # As `face_recognition_add_name(5)` sends it.
    start_simulation(arena_with(face_card(25)))
    got = connect_sdk()
    assert register(got, simulator_address, name).code == code
    assert got.face_recognition_get_all_names() == names
    got.face_recognition_delete_name(name)
    assert got.face_recognition_get_all_names() == []


def hand_card(ahead_cm: float, right_cm: float = 0, gesture: str = "palm") -> Card:
    """Returns a hand card making `gesture`, `ahead_cm` ahead of `POSE`'s
    lens, face to face, and `right_cm` to its right, facing it.
    """
    return Card(
        POSE.x_cm + right_cm,
        LENS_Y_CM + ahead_cm + CARD_THICKNESS_CM / 2,
        180,
        Hand(gesture),
    )


def gesture_answer(*things, pose: Pose = POSE) -> dict:
    """Returns gesture recognition's answer from `pose`, with `things`
    alone in the default arena.
    """
    simulation = mecanum.simulation(arena_with(*things, pose=pose))
    return json.loads(vision.gesture_answer(simulation, mecanum.CAMERA))


def test_no_hand_is_answered_as_the_robot_did():
    """docs/robot-behaviour.md › Gestures."""
    assert gesture_answer() == {
        "confidence": 0,
        "gesture": "",
        "position": [0, 0, 0, 0],
    }


def test_hand_is_reported_with_its_key_points_in_its_box():
    """As the robot's: docs/robot-behaviour.md › Gestures. The open
    hand's box is as long as the robot's for an open hand 60 cm ahead,
    there held sideways, was wide.
    """
    answer = gesture_answer(hand_card(60))
    assert list(answer) == ["confidence", "gesture", "keypoints", "position"]
    assert answer["gesture"] == "palm"
    assert answer["confidence"] == vision.HAND_CONFIDENCE
    left, top, width, height = answer["position"]
    assert height == pytest.approx(134, abs=6)
    assert left + width / 2 == pytest.approx(camera.WIDTH_PX / 2, abs=width / 4)
    assert len(answer["keypoints"]) == 21
    for point in answer["keypoints"]:
        assert left <= point["x"] <= left + width
        assert top <= point["y"] <= top + height
    # Its wrist, the first, at the box's bottom, as the robot's.
    assert answer["keypoints"][0]["y"] == pytest.approx(top + height, abs=2)


@pytest.mark.parametrize(
    ("card", "pose", "reported"),
    [
        (hand_card(140), POSE, True),
        (hand_card(150), POSE, False),
        (hand_card(140, gesture="heart_two"), POSE, True),
        (hand_card(75, gesture="6"), POSE, True),
        (hand_card(85, gesture="6"), POSE, False),
        # Its fingertips above the picture.
        (hand_card(30), POSE, False),
        (hand_card(60), facing_turned(hand_card(60), 40, ahead_cm=60), True),
        (hand_card(60), facing_turned(hand_card(60), 50, ahead_cm=60), False),
        (
            hand_card(60, gesture="8"),
            facing_turned(hand_card(60), 10, ahead_cm=60),
            True,
        ),
        (
            hand_card(60, gesture="8"),
            facing_turned(hand_card(60), 20, ahead_cm=60),
            False,
        ),
        (replace(hand_card(60), facing_deg=0), POSE, False),
    ],
    ids=[
        "1.4 m",
        "1.5 m",
        "heart 1.4 m",
        "6 at 75 cm",
        "6 at 85 cm",
        "30 cm",
        "turned 40°",
        "turned 50°",
        "8 turned 10°",
        "8 turned 20°",
        "from behind",
    ],
)
def test_hand_is_reported_only_if_whole_and_within_its_gestures_limits(
    card, pose, reported
):
    """`LEAST_HAND_PX`, `MOST_HAND_TURN_DEG` and `vision._HAND_LIMITS`:
    docs/robot-behaviour.md › Gestures.
    """
    answer = gesture_answer(card, pose=pose)
    assert answer["gesture"] == (card.picture.gesture if reported else "")


def test_heart_is_one_answer_for_both_hands_the_right_one_first():
    """As the robot's mostly were: docs/robot-behaviour.md › Gestures."""
    answer = gesture_answer(hand_card(50, gesture="heart_two"))
    assert list(answer) == [
        "confidence",
        "gesture",
        "keypoints",
        "keypoints_2",
        "position",
    ]
    assert answer["gesture"] == "heart_two"
    right, left = answer["keypoints"], answer["keypoints_2"]
    assert len(right) == len(left) == 21
    assert right[0]["x"] > camera.WIDTH_PX / 2 > left[0]["x"]


def test_largest_hand_card_alone_is_reported(start_simulation, connect_sdk):
    nearer = hand_card(40, right_cm=-14, gesture="stone")
    farther = hand_card(70, right_cm=14, gesture="palm")
    assert gesture_answer(farther, nearer)["gesture"] == "stone"
    assert gesture_answer(nearer, farther)["gesture"] == "stone"
    # Through the SDK, which names it.
    start_simulation(arena_with(farther, nearer))
    got = connect_sdk()
    assert got.load_models([GESTURE_MODEL])
    assert got.get_gesture_result() == "Stone"


def text_card(
    ahead_cm: float,
    right_cm: float = 0,
    lines: tuple[str, ...] = ("Start",),
    text_cm: float = 1.3,
) -> Card:
    """Returns a card with `lines`, its capitals `text_cm` high, as the
    robot's "Start" card's were by default, `ahead_cm` ahead of `POSE`'s
    lens, face to face, and `right_cm` to its right, facing it.
    """
    return Card(
        POSE.x_cm + right_cm,
        LENS_Y_CM + ahead_cm + CARD_THICKNESS_CM / 2,
        180,
        Text(lines, text_cm),
    )


def text_answer(*things, pose: Pose = POSE) -> dict:
    """Returns text recognition's answer from `pose`, with `things` alone
    in the default arena.
    """
    simulation = mecanum.simulation(arena_with(*things, pose=pose))
    return json.loads(vision.text_answer(simulation, mecanum.CAMERA))


def words(*things, pose: Pose = POSE) -> list[str]:
    """Returns text recognition's `words` from `pose`, with `things` alone
    in the default arena, [] for none.
    """
    answer = text_answer(*things, pose=pose)
    return answer.get("words", [])


def test_no_text_is_answered_as_the_robot_did():
    """docs/robot-behaviour.md › Text recognition."""
    assert text_answer() == {"score": 0}


def test_text_is_reported_with_its_score():
    assert text_answer(text_card(30)) == {
        "score": vision.TEXT_SCORE,
        "words": ["Start"],
    }


@pytest.mark.parametrize(
    ("card", "pose", "reported"),
    [
        (text_card(15), POSE, True),
        (text_card(50), POSE, True),
        (text_card(55), POSE, False),
        (text_card(90, text_cm=2.3), POSE, True),
        (text_card(100, text_cm=2.3), POSE, False),
        (text_card(30, right_cm=-18), POSE, True),
        # Partly past the picture's left side.
        (text_card(30, right_cm=-21), POSE, False),
        (text_card(30), facing_turned(text_card(30), 45), True),
        (text_card(30), facing_turned(text_card(30), 60), False),
        (replace(text_card(30), facing_deg=0), POSE, False),
    ],
    ids=[
        "15 cm",
        "50 cm",
        "55 cm",
        "2.3 cm at 90 cm",
        "2.3 cm at 1 m",
        "18 cm left",
        "21 cm left",
        "turned 45°",
        "turned 60°",
        "from behind",
    ],
)
def test_text_is_reported_only_if_whole_and_within_its_limits(card, pose, reported):
    """`LEAST_TEXT_PX` and `MOST_TEXT_TURN_DEG`: docs/robot-behaviour.md ›
    Text recognition.
    """
    assert words(card, pose=pose) == (["Start"] if reported else [])


def test_text_partly_hidden_isnt_reported():
    """ADR-0032: whole or nothing, where the robot read what showed."""
    card = text_card(40)
    # A box just in front, about as high as the letters' middle.
    box = Obstacle(card.x_cm, LENS_Y_CM + 38, 10, 2, 2)
    assert words(card) == ["Start"]
    assert words(card, box) == []


def test_lines_come_bottom_first_and_at_one_height_right_first():
    """As the robot's: docs/robot-behaviour.md › Text recognition."""
    assert words(text_card(40, lines=("Turn left", "at the", "GATE 3"))) == [
        "GATE 3",
        "at the",
        "Turn left",
    ]
    left, right = (
        text_card(30, right_cm=-5, lines=("Left",)),
        text_card(30, right_cm=5, lines=("Right",)),
    )
    assert words(left, right) == ["Right", "Left"]
    # Slightly staggered in distance, their capitals still overlap in height.
    assert words(left, replace(right, y_cm=right.y_cm + 2)) == ["Right", "Left"]
    # Farther, so higher in the picture.
    assert words(left, replace(right, y_cm=right.y_cm + 15)) == ["Left", "Right"]
    assert words(replace(left, y_cm=left.y_cm + 15), right) == ["Right", "Left"]


def test_text_comes_through_the_sdk_as_the_robots_does(start_simulation, connect_sdk):
    start_simulation(arena_with(text_card(40, lines=("Left", "Right"))))
    got = connect_sdk()
    assert got.load_models([TEXT_MODEL])
    # Joined by the SDK, bottom line first.
    assert got.get_words_result() == "Right,Left"


# A body's points, as the SDK's `E_Vision.Pose` numbers them.
NOSE, RIGHT_SHOULDER, RIGHT_WRIST, LEFT_SHOULDER, LEFT_WRIST = 0, 2, 4, 5, 7
RIGHT_HIP, RIGHT_ANKLE, LEFT_ANKLE = 8, 10, 13


def body_card(
    ahead_cm: float,
    right_cm: float = 0,
    posture: str = "standing",
    body_cm: float = DEFAULT_BODY_CM,
) -> Card:
    """Returns a card with a person `body_cm` tall in `posture`,
    `ahead_cm` ahead of `POSE`'s lens, face to face, and `right_cm` to
    its right, facing it.
    """
    return Card(
        POSE.x_cm + right_cm,
        LENS_Y_CM + ahead_cm + CARD_THICKNESS_CM / 2,
        180,
        Body(posture, body_cm),
    )


def people(*things, pose: Pose = POSE) -> list[list[tuple[float, float]]]:
    """Returns each person's 18 points in pose recognition's answer from
    `pose`, with `things` alone in the default arena, [] for none.
    """
    simulation = mecanum.simulation(arena_with(*things, pose=pose))
    answer = json.loads(vision.pose_answer(simulation, mecanum.CAMERA))
    if answer is None:
        return []
    assert all(person["score"] == 1 for person in answer)
    return [[(p["x"], p["y"]) for p in person["keypoint"]] for person in answer]


def test_no_body_is_answered_as_the_robot_did():
    """docs/robot-behaviour.md › Pose."""
    simulation = mecanum.simulation(arena_with(pose=POSE))
    assert vision.pose_answer(simulation, mecanum.CAMERA) == "null"


def test_bodys_right_and_left_are_its_own():
    """As the robot's: docs/robot-behaviour.md › Pose. It faces the robot,
    so its right is on the picture's left.
    """
    [joints] = people(body_card(80, posture="right arm up"))
    assert len(joints) == 18
    assert joints[RIGHT_SHOULDER][0] < joints[LEFT_SHOULDER][0]
    assert joints[RIGHT_WRIST][1] < joints[NOSE][1]
    assert joints[LEFT_WRIST][1] > joints[LEFT_SHOULDER][1]


@pytest.mark.parametrize(
    ("card", "pose", "reported"),
    [
        (body_card(135), POSE, True),
        (body_card(142), POSE, False),
        # As far, in its own heights, as the robot found a drawn person,
        # and where it didn't.
        (body_card(51, body_cm=11.5), POSE, True),
        (body_card(55, body_cm=11.5), POSE, False),
        (body_card(80), facing_turned(body_card(80), 30, ahead_cm=80), True),
        (body_card(80), facing_turned(body_card(80), 45, ahead_cm=80), False),
        (replace(body_card(80), facing_deg=0), POSE, False),
    ],
    ids=[
        "1.35 m",
        "1.42 m",
        "11.5 cm at 51 cm",
        "11.5 cm at 55 cm",
        "turned 30°",
        "turned 45°",
        "from behind",
    ],
)
def test_body_is_reported_only_within_its_limits(card, pose, reported):
    """`LEAST_BODY_PX` and `MOST_BODY_TURN_DEG`: docs/robot-behaviour.md ›
    Pose.
    """
    assert len(people(card, pose=pose)) == reported


def test_joints_outside_the_picture_are_minus_1():
    """ADR-0039."""
    # So near that its head and shoulders are above the picture.
    [joints] = people(body_card(25))
    assert joints[NOSE] == joints[RIGHT_SHOULDER] == (-1, -1)
    x, y = joints[RIGHT_HIP]
    assert 0 <= x < camera.WIDTH_PX
    assert 0 <= y < camera.HEIGHT_PX


def test_hidden_joints_are_given_where_they_are_while_enough_show():
    """ADR-0039."""
    card = body_card(80)
    [joints] = people(card)
    # Boxes leaving 14, `LEAST_BODY_JOINTS`, and one fewer joint showing.
    legs = Obstacle(card.x_cm, LENS_Y_CM + 60, 30, 2, 10)
    six = Obstacle(card.x_cm, LENS_Y_CM + 60, 30, 2, 20.7)
    five = Obstacle(card.x_cm, LENS_Y_CM + 60, 30, 2, 20.9)
    assert people(card, legs) == [joints]
    assert people(card, six) == [joints]
    assert people(card, five) == []


def test_bodies_come_largest_first():
    """As the robot's: docs/robot-behaviour.md › Pose."""
    nearer, farther = body_card(70, right_cm=-22), body_card(100, right_cm=22)
    for cards in ((nearer, farther), (farther, nearer)):
        first, second = people(*cards)
        assert first[NOSE][0] < camera.WIDTH_PX / 2 < second[NOSE][0]


def test_body_comes_through_the_sdk_as_the_robots_does(start_simulation, connect_sdk):
    start_simulation(arena_with(body_card(80, posture="left arm up")))
    got = connect_sdk()
    assert got.load_models([POSE_MODEL])
    [found] = got.get_pose_total_info()
    # 17 points, without the neck, from the right ear, in the order the
    # SDK's docstring gives.
    assert len(found) == 34
    right_hand_y, left_hand_y, nose_y = found[11], found[21], found[5]
    assert left_hand_y < nose_y < right_hand_y
