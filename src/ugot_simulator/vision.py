"""The robot's vision models: loading and releasing them, and their
answers to `doModelInference`, as the robot gives them
(docs/robot-behaviour.md › Camera).

Colour recognition is simulated: it reports each prop the camera sees
enough of, measured from where the prop shows in the picture
(ADR-0016). So is single-track line following: it reports where the
arena's tracks show on two rows of the picture, and the junctions near
enough ahead (ADR-0017). Other models, and double-track line following,
are tracked as loaded or not, and a loaded one still gets the fake
robot's default answer and warning.
"""

from __future__ import annotations

import json
import threading
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from PIL import Image
from ugot.grpc_pb import vision_pb2

from ugot_simulator import camera
from ugot_simulator.arena import Arena, Pose
from ugot_simulator.camera import Camera

if TYPE_CHECKING:
    from ugot_simulator.fake_robot import Handler
    from ugot_simulator.simulation import Simulation

COLOUR_MODEL = "color_recognition"
LINE_MODEL = "line_recognition"

# What the robot answers an inference by a model that isn't loaded, and
# by the line model until its line type is set.
_NOT_LOADED = (1006, "get pic failed!")
_NO_LINE_TYPE = (1, "failed")
# The `setModelPara` request that sets the line model's line type, and
# the type for a single track, as `set_track_recognition_line` sends.
_SET_LINE_TYPE = "setTrackingColorAndLineType"
SINGLE_TRACK = 0

# Line following measures a picture this many times the robot's size
# (ADR-0017). Its rows, in the robot's picture: first the near one
# (`single_start`), then the far one (`single_end`).
_LINE_SCALE = 0.5
LINE_ROWS_PX = (445, 351)
# How far ahead of the camera a junction's centre is seen, in cm:
# between the farthest the robot saw one and the nearest it didn't
# (docs/robot-behaviour.md › Camera).
JUNCTION_SEEN_CM = 22.5
# The box around a junction, in pixels, and its label by how many
# straight pieces of track leave it (`arena.Junction`): a Y or a T, and
# a crossroad. A corner, 2, is no junction.
_JUNCTION_BOX_PX = (120, 84)
_JUNCTION_LABELS = {3: 1, 4: 0}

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
        f"{_SERVICE}/setModelPara": requests.set_model_para,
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


def line_answer(simulation: Simulation, camera_: Camera) -> str:
    """Returns what single-track line following answers for `camera_`
    on the robot `simulation` moves now: the `data` of its inference, as
    JSON (ADR-0017).
    """
    arena = simulation.arena
    pose = simulation.snapshot().pose
    shown = camera.seen_tracks(arena, pose, camera_, _LINE_SCALE)
    near, far = (_track_x(shown, row) for row in LINE_ROWS_PX)
    near = far if near is None else near
    far = near if far is None else far
    if near is None:
        answer = {"offset": -1, "single_end": [-1, -1], "single_start": [-1, -1]}
    else:
        answer = {
            "offset": camera.WIDTH_PX // 2 - (near + far) // 2,
            "single_end": [far, LINE_ROWS_PX[1]],
            "single_start": [near, LINE_ROWS_PX[0]],
        }
    signs = _junctions_seen(arena, pose, camera_, shown)
    if signs:
        answer["traffic_sign"] = signs
    return json.dumps(answer)


def _track_x(shown: Image.Image, row_px: int) -> int | None:
    """Returns the mean x, in the robot's picture, of the pixels of
    `seen_tracks`' image `shown` on its row for the robot's `row_px`,
    rounded to an even number; `None` if none is a track.
    """
    row = shown.crop(
        (0, int(row_px * _LINE_SCALE), shown.width, int(row_px * _LINE_SCALE) + 1)
    )
    columns = [column for column, value in enumerate(row.tobytes()) if value]
    if not columns:
        return None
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
    cleanup, which releases them all. Releasing the line model forgets
    its line type, as the robot's does.
    """

    def __init__(self, simulation: Simulation, camera_: Camera) -> None:
        self._simulation = simulation
        self._camera = camera_
        self._loaded: set[str] = set()
        # The line model's line type, `None` until it's set.
        self._line_type: int | None = None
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
            if LINE_MODEL not in self._loaded:
                self._line_type = None
        return vision_pb2.ReleaseModelResponse()

    def do_model_inference(self, request: Message, context) -> Message | None:
        models = [info.model for info in request.models]
        with self._lock:
            loaded = all(model in self._loaded for model in models)
            line_type = self._line_type
        if not loaded:
            code, msg = _NOT_LOADED
            return vision_pb2.InferenceResponse(code=code, msg=msg)
        if models == [COLOUR_MODEL]:
            data = colour_answer(self._simulation, self._camera)
        elif models == [LINE_MODEL] and line_type is None:
            code, msg = _NO_LINE_TYPE
            response = vision_pb2.InferenceResponse(code=code, msg=msg)
            response.data.inference.add(model=LINE_MODEL, data="null")
            return response
        elif models == [LINE_MODEL] and line_type == SINGLE_TRACK:
            data = line_answer(self._simulation, self._camera)
        else:
            return None
        response = vision_pb2.InferenceResponse(code=0, msg="success")
        response.data.inference.add(model=models[0], data=data)
        return response

    def set_model_para(self, request: Message, context) -> Message | None:
        if request.invoke != _SET_LINE_TYPE:
            return None
        # What the robot does with a line type other than the SDK's 0 or
        # 1, or with no model loaded, isn't known: here it's kept.
        line_type = json.loads(request.para).get("line_type")
        with self._lock:
            self._line_type = line_type
        return vision_pb2.SetModelParaResponse(code=0, msg="success!", data="null")
