"""The robot's vision models: loading and releasing them, and their
answers to `doModelInference`, as the robot gives them
(docs/robot-behaviour.md › Camera).

Colour recognition is simulated: it reports each prop the camera sees
enough of, measured from where the prop shows in the picture
(ADR-0016). Other
models are tracked as loaded or not, and a loaded one still gets the
fake robot's default answer and warning.
"""

from __future__ import annotations

import json
import threading
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from ugot.grpc_pb import vision_pb2

from ugot_simulator import camera
from ugot_simulator.camera import Camera

if TYPE_CHECKING:
    from ugot_simulator.fake_robot import Handler
    from ugot_simulator.simulation import Simulation

COLOUR_MODEL = "color_recognition"

# What the robot answers an inference by a model that isn't loaded.
_NOT_LOADED = (1006, "get pic failed!")
# How wide and high, in pixels, the part of a prop that shows must be
# for colour recognition to report it. As `camera` draws them, the robot
# reported a 4 cm ball 1 m ahead, 18 pixels across, every time; props
# 12 to 16 pixels across now and then; and props 11 or less, or a
# quarter of a ball, 9 wide, never (docs/robot-behaviour.md › Camera).
LEAST_SIZE_PX = 17
# The shape colour recognition names for each of `arena.PROP_SHAPES`.
_SHAPE_NAMES = {"ball": "ball", "cube": "square"}

_SERVICE = "/AIVisionPackage.AIVisionServiceGrpc"


def handlers(simulation: Simulation, camera_: Camera) -> dict[str, Handler]:
    """Returns the handlers for the vision models' requests, by gRPC
    path, for `camera_` on the robot `simulation` moves.
    """
    requests = _Handlers(simulation, camera_)
    return {
        f"{_SERVICE}/loadModel": requests.load_model,
        f"{_SERVICE}/releaseModel": requests.release_model,
        f"{_SERVICE}/doModelInference": requests.do_model_inference,
    }


def colour_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what colour recognition answers for `camera_` on the
    robot `simulation` moves now: the `data` of its inference, as JSON.
    """
    seen = [
        item
        for item in camera.seen_props(
            simulation.arena, simulation.snapshot().pose, camera_
        )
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


class _Handlers:
    """The models' requests. A model stays loaded until it's released,
    when a program starts too: what ends a program's models is the SDK's
    cleanup, which releases them all.
    """

    def __init__(self, simulation: Simulation, camera_: Camera) -> None:
        self._simulation = simulation
        self._camera = camera_
        self._loaded: set[str] = set()
        self._lock = threading.Lock()

    def load_model(self, request: Message, context) -> Message:
        with self._lock:
            self._loaded.update(info.model for info in request.models)
        return vision_pb2.LoadModelResponse()

    def release_model(self, request: Message, context) -> Message:
        with self._lock:
            # `release_models()` with no names sends none, for every model.
            if request.models:
                self._loaded.difference_update(request.models)
            else:
                self._loaded.clear()
        return vision_pb2.ReleaseModelResponse()

    def do_model_inference(self, request: Message, context) -> Message | None:
        models = [info.model for info in request.models]
        with self._lock:
            loaded = all(model in self._loaded for model in models)
        if not loaded:
            code, msg = _NOT_LOADED
            return vision_pb2.InferenceResponse(code=code, msg=msg)
        if models != [COLOUR_MODEL]:
            return None
        response = vision_pb2.InferenceResponse(code=0, msg="success")
        response.data.inference.add(
            model=COLOUR_MODEL, data=colour_answer(self._simulation, self._camera)
        )
        return response
