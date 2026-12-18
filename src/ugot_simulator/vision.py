"""The robot's vision models: loading and releasing them, and their
answers to `doModelInference`, as the robot gives them
(docs/robot-behaviour.md › Camera).

Colour recognition is simulated: it reports each prop the camera sees
enough of, measured from where the prop shows in the picture
(ADR-0016). So is single-track line following: it reports where the
arena's tracks show on two rows of the picture, and the junctions near
enough ahead (ADR-0017). So is AprilTag recognition: it reports each
card's tag that shows whole, measured from where the tag is (ADR-0018).
Their answers come as late as the robot's (`camera.Pace`). Other models,
and double-track line following, are tracked as loaded or not, and a
loaded one still gets the fake robot's default answer and warning.
"""

from __future__ import annotations

import json
import math
import threading
from typing import TYPE_CHECKING

from google.protobuf.message import Message
from PIL import Image
from ugot.grpc_pb import vision_pb2

from ugot_simulator import camera
from ugot_simulator.arena import Arena, Pose, Tag
from ugot_simulator.camera import Camera, Pace

if TYPE_CHECKING:
    from ugot_simulator.fake_robot import Handler
    from ugot_simulator.simulation import Simulation

COLOUR_MODEL = "color_recognition"
LINE_MODEL = "line_recognition"
APRILTAG_MODEL = "apriltag_qrcode"

# What the robot answers an inference by a model that isn't loaded, and
# by the line model until its line type is set.
_NOT_LOADED = (1006, "get pic failed!")
_NO_LINE_TYPE = (1, "failed")
# The `setModelPara` request that sets the line model's line type, and
# the type for a single track, as `set_track_recognition_line` sends.
_SET_LINE_TYPE = "setTrackingColorAndLineType"
SINGLE_TRACK = 0

# How long after its request each simulated model's answer comes, in
# seconds: the robot's median over Wi-Fi, for reads 0.05 to 1 s apart, to
# the nearest 10 ms (docs/robot-behaviour.md › Camera). Answers that run
# no model come at once.
ANSWER_S = {COLOUR_MODEL: 0.1, LINE_MODEL: 0.06, APRILTAG_MODEL: 0.2}
# How long after its request a model just loaded answers as not loaded,
# in seconds, for a program's first load and for the others: the
# robot's longest over Wi-Fi (docs/robot-behaviour.md › Camera,
# ADR-0030).
FIRST_LOAD_S = 1.6
LOAD_S = 0.25

# Line following measures a picture this many times the robot's size
# (ADR-0017).
_LINE_SCALE = 0.5
# The rows line following reads, in the robot's picture.
LINE_NEAR_ROW_PX = 445
LINE_FAR_ROW_PX = 351
# How far ahead of the camera a junction's centre is seen, in cm:
# between the farthest the robot saw one and the nearest it didn't
# (docs/robot-behaviour.md › Camera).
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
# quarter of a ball, 9 wide, never (docs/robot-behaviour.md › Camera).
LEAST_SIZE_PX = 17
# The shape colour recognition names for each of `arena.PROP_SHAPES`.
_SHAPE_NAMES = {"ball": "ball", "cube": "square"}

# The black square's sides, in cm, that AprilTag recognition gives a
# tag's distance for, each as if the tag were that size
# (docs/robot-behaviour.md › Camera).
_TAG_SIZES_CM = (5, 7, 10)
# How wide and high, in pixels, a tag's black square must show for
# AprilTag recognition to report it: as `camera` draws them, enough for
# the nearer tag the robot reported, and not for the farther one it
# didn't (docs/robot-behaviour.md › Camera).
LEAST_TAG_PX = 15
# How far from facing the lens a tag may turn, in degrees: about the
# most the robot was seen to report one at (docs/robot-behaviour.md ›
# Camera); past that isn't known.
MOST_TAG_TURN_DEG = 70
# How near, in pixels, a tag's box may come to the picture's left and
# right sides: between where the robot didn't report one near its
# right side and where it did. Near its bottom, the robot reported one
# nearer than this, so there a tag needs only to show whole
# (docs/robot-behaviour.md › Camera).
TAG_SIDE_PX = 34

_SERVICE = "/AIVisionPackage.AIVisionServiceGrpc"


def handlers(simulation: Simulation, camera_: Camera, pace: Pace) -> dict[str, Handler]:
    """Returns the handlers for the vision models' requests, by gRPC
    path, for `camera_` on the robot `simulation` moves, answering
    inferences at `pace`.
    """
    requests = _Handlers(simulation, camera_, pace)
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
    near = _track_x(shown, LINE_NEAR_ROW_PX)
    far = _track_x(shown, LINE_FAR_ROW_PX)
    near = far if near is None else near
    far = near if far is None else far
    if near is None:
        answer = {"offset": -1, "single_end": [-1, -1], "single_start": [-1, -1]}
    else:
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
    pose = simulation.snapshot().pose
    eye, right, up, ahead = camera.lens(pose, camera_)
    tags = []
    for card in camera.seen_tags(simulation.arena, pose, camera_):
        tag = card.picture
        assert isinstance(tag, Tag)
        middle = card.face_point(0, card.height_cm() / 2)
        to_eye = [e - m for e, m in zip(eye, middle, strict=True)]
        distance_cm = math.sqrt(sum(v * v for v in to_eye))
        facing_x, facing_y = card.facing()
        turned_deg = math.degrees(
            math.acos((to_eye[0] * facing_x + to_eye[1] * facing_y) / distance_cm)
        )
        corners = [
            camera.where_shown(pose, camera_, c) for c in camera.tag_square(card)
        ]
        left = math.floor(min(x for x, _ in corners))
        top = math.floor(min(y for _, y in corners))
        width = math.ceil(max(x for x, _ in corners)) - left
        height = math.ceil(max(y for _, y in corners)) - top
        if (
            min(width, height) < LEAST_TAG_PX
            or turned_deg > MOST_TAG_TURN_DEG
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


def _tag_angles(card, right, up, ahead) -> list[float]:
    """Returns AprilTag recognition's `pose_ypr` for `card`, seen by a
    camera whose picture's right and up, and where it looks, point along
    the unit vectors `right`, `up` and `ahead`, in radians, as the
    robot's readings show them (docs/robot-behaviour.md › Camera): how
    far the tag is turned about the line ahead, π when upright; how far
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
    cleanup, which releases them all. A model just loaded answers as not
    loaded until it's ready (`Pace.ready_s`). Releasing the line model
    forgets its line type, as the robot's does.
    """

    def __init__(self, simulation: Simulation, camera_: Camera, pace: Pace) -> None:
        self._simulation = simulation
        self._camera = camera_
        self._pace = pace
        # The loaded models, and when each is ready, a time from
        # `Pace.now`.
        self._ready_s: dict[str, float] = {}
        # The line model's line type, `None` until it's set.
        self._line_type: int | None = None
        self._lock = threading.Lock()

    def load_model(self, request: Message, context) -> Message:
        ready_s = self._pace.ready_s(self._pace.now(), FIRST_LOAD_S, LOAD_S)
        with self._lock:
            for info in request.models:
                # Whether loading a model already loaded makes the robot's
                # wait again isn't known: here it doesn't.
                self._ready_s.setdefault(info.model, ready_s)
        return vision_pb2.LoadModelResponse()

    def release_model(self, request: Message, context) -> Message:
        with self._lock:
            # `release_models()` with no names sends none, for every model.
            if request.models:
                for model in request.models:
                    self._ready_s.pop(model, None)
            else:
                self._ready_s.clear()
            if LINE_MODEL not in self._ready_s:
                self._line_type = None
        return vision_pb2.ReleaseModelResponse()

    def do_model_inference(self, request: Message, context) -> Message | None:
        came_s = self._pace.now()
        models = [info.model for info in request.models]
        with self._lock:
            loaded = all(
                model in self._ready_s and self._ready_s[model] <= came_s
                for model in models
            )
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
        elif models == [APRILTAG_MODEL]:
            data = apriltag_answer(self._simulation, self._camera)
        else:
            return None
        response = vision_pb2.InferenceResponse(code=0, msg="success")
        response.data.inference.add(model=models[0], data=data)
        self._pace.answer(came_s, ANSWER_S[models[0]])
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
