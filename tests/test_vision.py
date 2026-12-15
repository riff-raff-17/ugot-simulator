"""The vision models through the SDK: loading and releasing them, and
the answers of colour recognition and single-track line following.
"""

import json
from dataclasses import replace

import pytest
from ugot.grpc_pb import vision_pb2

from ugot_simulator import camera, mecanum, vision
from ugot_simulator.arena import Obstacle, Pose, Prop, default_arena
from ugot_simulator.vision import COLOUR_MODEL, LINE_MODEL, SINGLE_TRACK


def infer(got, model: str):
    """Sends `doModelInference` for `model` as the SDK's `get_*` methods
    do, and returns the response.
    """
    request = vision_pb2.InferenceRequest(need_pic=False)
    request.models.add().model = model
    return got.VISION.client.doModelInference(request)


def test_model_not_loaded_answers_as_the_robots(got, caplog):
    # As on the robot (docs/robot-behaviour.md › Camera), whether or not
    # the simulator models it.
    for model in (COLOUR_MODEL, "gesture"):
        response = infer(got, model)
        assert (response.code, response.msg) == (1006, "get pic failed!")
        assert not response.data.inference
    assert got.get_color_total_info() == ["", "", -1, -1, -1, -1, -1]
    assert not caplog.records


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
        width, height = f["position"][2:]
        assert f["area"] == width * height
    assert found[0]["area"] > found[1]["area"]
    assert got.get_color_total_info()[:2] == ["Blue", "Cube"]
    assert not caplog.records


def test_nothing_seen_is_null(got):
    got.load_models([COLOUR_MODEL])
    # Turned to face the left wall, with no prop in view.
    got.mecanum_turn_speed_times(2, 90, 90, 2)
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


def test_loaded_model_not_simulated_is_skipped(got, caplog):
    got.load_models(["gesture"])
    got.get_gesture_result()
    [record] = caplog.records
    assert "get_gesture_result" in record.getMessage()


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
    """As the robot's: docs/robot-behaviour.md › Camera."""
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
    """As the robot's: docs/robot-behaviour.md › Camera."""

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
    # right (docs/robot-behaviour.md › Camera).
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
    assert answer["single_end"] == [320, vision.LINE_ROWS_PX[1]]


def test_row_past_a_tracks_end_takes_the_others_x():
    # Facing the end of the straight track, 19 cm ahead of the camera:
    # the near row crosses it, the far row is past it.
    answer = line_answer(Pose(152, 50, 180))
    near, far = answer["single_start"], answer["single_end"]
    assert near[0] != 320
    assert far == [near[0], vision.LINE_ROWS_PX[1]]
    assert answer["offset"] == 320 - near[0]


def test_double_track_is_skipped(got, caplog):
    got.load_models([LINE_MODEL])
    got.set_track_recognition_line(1)
    got.get_double_track_total_info()
    [record] = caplog.records
    assert "get_double_track_total_info" in record.getMessage()
