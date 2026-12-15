"""The vision models through the SDK: loading and releasing them, and
colour recognition's answers.
"""

import json
from dataclasses import replace

import pytest
from ugot.grpc_pb import vision_pb2

from ugot_simulator import camera, mecanum, vision
from ugot_simulator.arena import Obstacle, Pose, Prop, default_arena
from ugot_simulator.vision import COLOUR_MODEL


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
