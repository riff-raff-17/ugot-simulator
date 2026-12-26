"""The fake robot: a gRPC server that stands in for the robot (ADR-0001),
and the HTTP server the SDK uploads pictures to.

`FakeRobot` answers every request the installed SDK can send
(invariant: every-request-answered), from the service definitions in
the SDK's `ugot.grpc_pb` modules rather than a copy of them, so
requests a newer SDK adds are answered too (ADR-0004).
"""

import contextlib
import email.message
import email.parser
import email.policy
import errno
import json
import logging
import pkgutil
import re
import socket
import socketserver
import sys
import threading
from collections.abc import Callable, Iterator
from concurrent import futures
from http.server import BaseHTTPRequestHandler
from importlib import import_module
from importlib.metadata import metadata, version
from itertools import chain

import grpc
import ugot.grpc_pb
from google.protobuf import descriptor, message_factory, text_format
from google.protobuf.message import Message
from ugot.grpc_pb import device_pb2

from ugot_simulator import camera, mecanum
from ugot_simulator.audio import Audio
from ugot_simulator.controller import Controller
from ugot_simulator.registered_faces import RegisteredFaces
from ugot_simulator.simulation import Simulation

# The SDK always connects to this port.
PORT = 50051
# The SDK uploads pictures to this port, over HTTP: only
# `face_recognition_add_name` does, with the photo it takes.
PICTURE_PORT = 7000
# How often `PictureServer`'s thread looks for `PictureServer.close`,
# which waits for it, in seconds.
_CLOSE_CHECK_S = 0.05
# The largest upload `PictureServer` reads, in bytes: many times one of
# the camera's pictures, which is all the SDK uploads.
_MAX_UPLOAD_BYTES = 2_000_000
# How long `PictureServer` waits for each part of an upload to arrive,
# and for its answer to be taken, in seconds, before it closes the
# connection.
_UPLOAD_TIMEOUT_S = 10
# Ends a warning that `PICTURE_PORT` is in use.
_AIRPLAY_HINT = (
    "On a Mac, AirPlay Receiver uses it: turn it off in System Settings, "
    "under General, AirDrop & Handoff."
)

# `ugot` releases the simulator has been tested with; any other gets a
# warning at start (ADR-0004).
TESTED_UGOT_VERSIONS = ("0.2.13",)

# Each worker answers one request at a time, and a timed or distance
# move holds its worker until the move ends
# (invariant: moves-answer-when-done).
MAX_WORKERS = 16

log = logging.getLogger(__name__)

# Answers a request; gets the request's message, returns the response's,
# or `None` for a request it doesn't model, which gets the default
# response and warning instead.
Handler = Callable[[Message, grpc.ServicerContext], Message | None]

# Requests the SDK's cleanup sends when a program ends, in text format.
# Unless a handler models them, they're answered with defaults and no
# warning: what they stop isn't simulated. A student's own
# `clear_gpio_serial()` sends the same request, and so goes unwarned too.
_CLEANUP_REQUESTS = {
    "/ModelPackage.ModelServiceGrpc/mecanumStop": 'type: "all"',
    "/GpioPackage.GpioServiceGrpc/clearAllGpioAndSerial": "",
    "/ServoPackage.ServoServiceGrpc/stopServoRotate": "is_all: true",
    "/AIVisionPackage.AIVisionServiceGrpc/releaseModel": "",
}

# Fields set in the default response where the SDK parses a text field,
# as JSON or a number, and an empty one would raise in the student's
# program (invariant: every-request-answered). Each value is what the
# SDK reads as no result, or 0.
_DEFAULT_FIELDS: dict[str, dict[str, object]] = {
    # Shared by several `invoke`s; those the SDK parses read `null` as no result.
    "/AIVisionPackage.AIVisionServiceGrpc/setModelPara": {"data": "null"},
    "/AudioPackage.AudioServiceGrpc/getAsrAndDoa": {"data": "{}"},
    "/GpioPackage.GpioServiceGrpc/readGpio": {"result": "0"},
}


# The SDK's `UGOT` methods that send each request, by gRPC path, which
# its warning names (ADR-0014): those of `ugot` 0.2.13, which
# `test_every_sdk_method_completes` checks against the installed SDK.
# Requests whose methods a field tells apart are in `_SENT_BY_FIELD`
# instead. A request in neither, such as one a newer SDK adds, is named
# by its request.
_SENT_BY: dict[str, tuple[str, ...]] = {
    "/AIVisionPackage.AIVisionServiceGrpc/loadModel": (
        "face_recognition_add_name",
        "get_knn_result",
        "load_models",
    ),
    "/AIVisionPackage.AIVisionServiceGrpc/openCamera": (
        "face_recognition_add_name",
        "open_camera",
    ),
    "/AIVisionPackage.AIVisionServiceGrpc/readCameraData": (
        "face_recognition_add_name",
        "read_camera_data",
    ),
    "/AIVisionPackage.AIVisionServiceGrpc/releaseModel": ("release_models",),
    "/AIVisionPackage.AIVisionServiceGrpc/trainAndSave": ("knn_train",),
    "/AudioPackage.AudioServiceGrpc/disableAudioDirection": (
        "disable_audio_direction",
    ),
    "/AudioPackage.AudioServiceGrpc/enableAudioDirection": ("enable_audio_direction",),
    "/AudioPackage.AudioServiceGrpc/getAsrAndDoa": ("start_audio_asr_doa",),
    "/AudioPackage.AudioServiceGrpc/getDirectionOfAudio": ("get_audio_direction",),
    "/AudioPackage.AudioServiceGrpc/setAudioAsr": ("start_audio_asr",),
    "/AudioPackage.AudioServiceGrpc/setAudioNlp": ("start_audio_nlp",),
    "/AudioPackage.AudioServiceGrpc/setAudioTts": ("play_audio_tts", "start_audio_nlp"),
    "/AudioPackage.AudioServiceGrpc/stopPlayAudio": ("stop_audio",),
    "/BluetoothPackage.BluetoothServiceGrpc/getBtStatus": ("get_bluetooth_status",),
    "/DevicePackage.DeviceServiceGrpc/getDeviceList": ("get_peripheral_devices_list",),
    "/DevicePackage.DeviceServiceGrpc/getDeviceModel": (
        "model_common_move",
        "perform_action",
    ),
    "/DevicePackage.DeviceServiceGrpc/getLanguage": ("initialize",),
    "/DevicePackage.DeviceServiceGrpc/getMacAddress": (
        "get_device_name",
        "get_mac_address",
    ),
    "/DevicePackage.DeviceServiceGrpc/getVolume": ("get_volume",),
    "/DevicePackage.DeviceServiceGrpc/setDisplayEmotion": ("screen_display_emotion",),
    "/DevicePackage.DeviceServiceGrpc/setDisplayUI": (
        "screen_clear",
        "screen_display_background",
        "screen_print_text",
        "screen_print_text_newline",
    ),
    "/DevicePackage.DeviceServiceGrpc/setVolume": ("set_volume",),
    "/DevicePackage.DeviceServiceGrpc/showLightColor": (
        "show_light_hsv",
        "show_light_rgb",
    ),
    "/DevicePackage.DeviceServiceGrpc/showLightEffect": (
        "show_light_hsv_effect",
        "show_light_rgb_effect",
        "turn_off_lights",
    ),
    "/GpioPackage.GpioServiceGrpc/clearAllGpioAndSerial": ("clear_gpio_serial",),
    "/GpioPackage.GpioServiceGrpc/readGpio": ("read_pin_level",),
    "/GpioPackage.GpioServiceGrpc/serialExportString": (
        "write_serial_number",
        "write_serial_string",
    ),
    "/GpioPackage.GpioServiceGrpc/serialReadByte": ("read_serial_byte",),
    "/GpioPackage.GpioServiceGrpc/serialReadString": ("read_serial_string",),
    "/GpioPackage.GpioServiceGrpc/serialReadUtil": ("read_serial_string_until",),
    "/GpioPackage.GpioServiceGrpc/setGpioExport": ("set_pin_level",),
    "/GpioPackage.GpioServiceGrpc/setGpioStartExportPwm": ("set_pin_pwm",),
    "/GpioPackage.GpioServiceGrpc/setGpioStartExportPwmWithDutyCycle": (
        "set_pin_pwm_duty_cycle",
    ),
    "/GpioPackage.GpioServiceGrpc/setSerbaud": ("set_serial_serbaud",),
    "/ModelPackage.ModelServiceGrpc/balanceKeepBalancing": (
        "balance_start_balancing",
        "balance_stop_balancing",
        "wheelleg_start_balancing",
        "wheelleg_stop_balancing",
    ),
    "/ModelPackage.ModelServiceGrpc/enableAdaptivePose": (
        "dog_adaption_control",
        "transform_adaption_control",
        "wheelleg_adaption_control",
    ),
    "/ModelPackage.ModelServiceGrpc/mecanumMotorControl": (
        "mecanum_motor_control",
        "transform_motor_control",
    ),
    "/ModelPackage.ModelServiceGrpc/mecanumStop": (
        "dog_stop",
        "mecanum_stop",
        "perform_action",
        "spider_stop",
        "stop_chassis",
    ),
    "/ModelPackage.ModelServiceGrpc/mecanumXYZControl": ("mecanum_move_xyz",),
    "/ModelPackage.ModelServiceGrpc/performAction": (
        "dog_perform_action",
        "perform_action",
    ),
    "/ModelPackage.ModelServiceGrpc/resetAcceleration": ("balance_reset_acceleration",),
    "/ModelPackage.ModelServiceGrpc/setAcceleration": ("balance_set_acceleration",),
    "/ModelPackage.ModelServiceGrpc/transformArmsControl": ("transform_arm_control",),
    "/ModelPackage.ModelServiceGrpc/transformSetHeight": (
        "transform_set_chassis_height",
        "wheelleg_set_chassis_height",
    ),
    "/ModelPackage.ModelServiceGrpc/wheelleggedRestory": (
        "dog_restory",
        "spider_restory",
        "transform_restory",
        "wheelleg_restory",
        "wheelleg_start_balancing",
    ),
    "/ModelPackage.ModelServiceGrpc/wheelleggedSetLeanAngle": (
        "dog_set_decline_angle",
        "wheelleg_set_decline_angle",
    ),
    "/NetworkPackage.NetworkServiceGrpc/getBTJoypadStatus": (
        "get_joypad_coordinate",
        "get_joypad_pressing_buttons",
    ),
    "/NetworkPackage.NetworkServiceGrpc/getReceivedBrocastMsg": (
        "get_broadcast_message",
    ),
    "/NetworkPackage.NetworkServiceGrpc/getWifiStatus": ("get_wifi_status",),
    "/NetworkPackage.NetworkServiceGrpc/sendBrocastMsg": ("send_broadcast_message",),
    "/NetworkPackage.NetworkServiceGrpc/setBrocastEnable": (
        "disable_broadcast",
        "enable_broadcast",
    ),
    "/NetworkPackage.NetworkServiceGrpc/setBrocastPort": ("set_broadcast_channel",),
    "/PowerPackage.PowerServiceGrpc/getPowerValue": ("get_power_status",),
    "/SensorPackage.SensorServiceGrpc/getAttitudeTilt": ("get_attitude",),
    "/SensorPackage.SensorServiceGrpc/getDistanceSensorValue": ("read_distance_data",),
    "/SensorPackage.SensorServiceGrpc/getIMUSensorValue": ("read_gyro_data",),
    "/ServoPackage.ServoServiceGrpc/controlSingleClamp": (
        "mechanical_clamp_close",
        "mechanical_clamp_release",
    ),
    "/ServoPackage.ServoServiceGrpc/getClampStatus": ("mechanical_get_clamp_status",),
    "/ServoPackage.ServoServiceGrpc/getMotionInfo": ("read_motor_speed",),
    "/ServoPackage.ServoServiceGrpc/roboticArmMoveToTargetPostion": (
        "mechanical_move_axis",
    ),
    "/ServoPackage.ServoServiceGrpc/roboticArmRestory": ("mechanical_arms_restory",),
    "/ServoPackage.ServoServiceGrpc/roboticArmSetJointPosition": (
        "mechanical_joint_control",
        "mechanical_single_joint_control",
    ),
}

# Requests whose `UGOT` methods a field tells apart: a function that
# returns the request's value for it, and the methods that send each
# value. A value not listed, or a field the installed SDK's request
# lacks, gets every method listed.
_SENT_BY_FIELD: dict[
    str, tuple[Callable[[Message], object], dict[object, tuple[str, ...]]]
] = {
    "/AIVisionPackage.AIVisionServiceGrpc/doModelInference": (
        lambda request: request.models[0].model if request.models else None,
        {
            "apriltag_qrcode": (
                "get_apriltag_total_info",
                "get_qrcode_apriltag_total_info",
                "get_qrcode_total_info",
            ),
            "color_recognition": ("get_color_total_info",),
            "custom_knn": ("get_knn_result",),
            "face_attribute": ("get_face_characteristic_total_info",),
            "face_recognition": ("get_face_recognition_total_info",),
            "gesture": ("get_gesture_result",),
            "human_pose": ("get_pose_total_info",),
            "line_recognition": (
                "get_double_track_total_info",
                "get_single_track_total_info",
            ),
            "lpd_recognition": ("get_license_plate_total_info",),
            "toy_recognition": ("get_toy_total_info",),
            "traffic_sign": ("get_traffic_total_info",),
            "word_recognition": ("get_words_result",),
        },
    ),
    "/AIVisionPackage.AIVisionServiceGrpc/setModelPara": (
        lambda request: request.invoke,
        {
            "KnnModelAndLabelDelete": ("knn_delete",),
            "KnnModelRename": ("knn_rename",),
            "deleteFeature": ("face_recognition_delete_name",),
            "extractionFeatureAndSave": ("face_recognition_add_name",),
            "getAllFace": (
                "face_recognition_add_name",
                "face_recognition_get_all_names",
            ),
            "knnModelAndLabelQuery": ("knn_query",),
            "setTrackingColorAndLineType": ("set_track_recognition_line",),
        },
    ),
    # `E_Audio.Type`'s values.
    "/AudioPackage.AudioServiceGrpc/playAudioFile": (
        lambda request: request.audio_type,
        {
            0: ("play_sound_upload",),
            1: ("play_record",),
            2: ("play_sound", "play_tone"),
        },
    ),
    "/ModelPackage.ModelServiceGrpc/modelCommonControl": (
        lambda request: request.type,
        {
            "balance": (
                "balance_move_speed",
                "balance_move_speed_times",
                "balance_move_turn",
                "balance_turn_speed",
                "balance_turn_speed_times",
            ),
            "dog": (
                "dog_move_speed",
                "dog_move_speed_times",
                "dog_move_turn",
                "dog_turn_speed",
                "dog_turn_speed_times",
            ),
            # `model_common_move` sends the type `getDeviceModel` answers.
            "mecanum": (
                "mecanum_move_speed",
                "mecanum_move_speed_times",
                "mecanum_move_turn",
                "mecanum_translate_speed",
                "mecanum_translate_speed_times",
                "mecanum_turn_speed",
                "mecanum_turn_speed_times",
                "model_common_move",
            ),
            "spider": (
                "spider_move_speed",
                "spider_move_speed_times",
                "spider_move_turn",
                "spider_turn_speed",
                "spider_turn_speed_times",
            ),
            "transform": (
                "transform_move_speed",
                "transform_move_speed_times",
                "transform_move_turn",
                "transform_stop",
                "transform_turn_speed",
                "transform_turn_speed_times",
            ),
            "wheel_legged": (
                "wheelleg_move_speed",
                "wheelleg_move_speed_times",
                "wheelleg_move_turn",
                "wheelleg_turn_speed",
                "wheelleg_turn_speed_times",
            ),
        },
    ),
    "/ServoPackage.ServoServiceGrpc/getServoAngle": (
        lambda request: _device_kind(request.angle_info),
        {"motor": ("read_motor_angle",), "servo": ("read_servo_angle",)},
    ),
    "/ServoPackage.ServoServiceGrpc/setServoRotateByAngle": (
        lambda request: _device_kind(request.servo_rotate),
        {"motor": ("turn_motor_angle",), "servo": ("turn_servo_angle",)},
    ),
    "/ServoPackage.ServoServiceGrpc/setServoRotateBySpeed": (
        lambda request: _device_kind(request.servo_rotate),
        {
            "motor": ("turn_motor_speed", "turn_motor_speed_times"),
            "servo": ("turn_servo_speed", "turn_servo_speed_times"),
        },
    ),
    "/ServoPackage.ServoServiceGrpc/stopServoRotate": (
        lambda request: "all" if request.is_all else _device_kind(request.servo_list),
        {
            "all": ("stop_all_servos",),
            "motor": ("stop_motor", "turn_motor_speed_times"),
            "servo": ("stop_servo", "turn_servo_speed_times"),
        },
    ),
}


def ugot_version_warning() -> str | None:
    """Returns a warning when the installed `ugot` hasn't been tested."""
    installed = version("ugot")
    if installed in TESTED_UGOT_VERSIONS:
        return None
    return (
        f"ugot {installed} hasn't been tested with the simulator (tested: "
        f"{', '.join(TESTED_UGOT_VERSIONS)}). Most programs will still run; "
        f"if yours doesn't, report it: {_bug_report_url()}"
    )


def _bug_report_url() -> str:
    """Returns the address of a new issue with the bug report form,
    `.github/ISSUE_TEMPLATE/bug_report.yml`, from pyproject.toml's
    `Issues`.
    """
    urls = metadata("ugot-simulator").get_all("Project-URL")
    issues = dict(url.split(", ", 1) for url in urls)["Issues"]
    return f"{issues}/new?template=bug_report.yml"


def sdk_methods() -> dict[str, descriptor.MethodDescriptor]:
    """Returns every method of the installed SDK's services, by gRPC path."""
    methods = {}
    for module_info in pkgutil.iter_modules(ugot.grpc_pb.__path__):
        if not module_info.name.endswith("_pb2"):
            continue
        module = import_module(f"{ugot.grpc_pb.__name__}.{module_info.name}")
        for service in module.DESCRIPTOR.services_by_name.values():
            for method in service.methods:
                methods[f"/{service.full_name}/{method.name}"] = method
    return methods


class FakeRobot(grpc.GenericRpcHandler):
    """Answers every request: modelled ones by their handler, the rest
    with a default response and, unless it's in `_CLEANUP_REQUESTS`, a
    warning naming the `UGOT` methods that send it (`_sent_by`), the
    first time those methods are named since a program started
    (ADR-0014).

    Responses that stream end with no messages.

    A `getLanguage` request is taken as a program starting: it turns
    drive mode off (ADR-0042), starts the simulation again, unless
    `keep_position` is set when it comes (ADR-0021), calls `on_program_start`, and makes the next model load
    a program's first (`camera.Pace.start_program`).

    Unless `paced` is false, the camera's and vision's answers come as
    late as the robot's, and models just loaded are ready as late
    (`camera.Pace`).

    Faces are registered in `faces`, which a `PictureServer` shares.
    The screen's and lights' requests change `controller`, and the
    sounds', speech's and volume's `audio`, which a program starting
    leaves as they are (ADR-0035, ADR-0037).
    """

    def __init__(
        self,
        simulation: Simulation,
        keep_position: threading.Event | None = None,
        on_program_start: Callable[[], None] | None = None,
        paced: bool = True,
        faces: RegisteredFaces | None = None,
        controller: Controller | None = None,
        audio: Audio | None = None,
    ) -> None:
        self._methods = sdk_methods()
        self._simulation = simulation
        self._keep_position = (
            threading.Event() if keep_position is None else keep_position
        )
        self._on_program_start = on_program_start
        self._pace = camera.Pace(paced)
        self._handlers: dict[str, Handler] = {
            "/DevicePackage.DeviceServiceGrpc/getDeviceModel": self._get_device_model,
            "/DevicePackage.DeviceServiceGrpc/getLanguage": self._get_language,
            **mecanum.handlers(
                simulation,
                self._pace,
                RegisteredFaces() if faces is None else faces,
                self.warn_once,
            ),
            **(Controller() if controller is None else controller).handlers(),
            **(Audio() if audio is None else audio).handlers(
                self._pace, self.warn_once
            ),
        }
        self._cleanup_requests = {
            path: text_format.Parse(
                text, _message_class(self._methods[path].input_type)()
            )
            for path, text in _CLEANUP_REQUESTS.items()
            if path in self._methods
        }
        # The skipped calls `_warn_once` has warned of since a program
        # started, and the keys `warn_once` has.
        self._warned: set[str] = set()
        self._warned_keys: set[str] = set()
        self._warned_lock = threading.Lock()

    def service(self, handler_call_details):
        path = handler_call_details.method
        method = self._methods.get(path)
        if method is None:
            return None  # Not the SDK's: gRPC answers UNIMPLEMENTED.
        request_class = _message_class(method.input_type)
        response_class = _message_class(method.output_type)

        if method.server_streaming:

            def answer_stream(request: Message, context) -> Iterator[Message]:
                self._warn_once(path, request)
                return iter(())

            return grpc.unary_stream_rpc_method_handler(
                answer_stream,
                request_deserializer=request_class.FromString,
                response_serializer=response_class.SerializeToString,
            )

        handler = self._handlers.get(path)

        def answer(request: Message, context) -> Message:
            if handler is not None:
                response = handler(request, context)
                if response is not None:
                    return response
            if request != self._cleanup_requests.get(path):
                self._warn_once(path, request)
            return response_class(**_DEFAULT_FIELDS.get(path, {}))

        return grpc.unary_unary_rpc_method_handler(
            answer,
            request_deserializer=request_class.FromString,
            response_serializer=response_class.SerializeToString,
        )

    def _get_language(self, request: Message, context) -> Message:
        # The SDK sends this from `initialize` alone, as `_SENT_BY`
        # records, so it marks a program starting.
        with self._warned_lock:
            self._warned.clear()
            self._warned_keys.clear()
        self._pace.start_program()
        if self._on_program_start is not None:
            self._on_program_start()
        self._simulation.set_drive_mode(False)
        if not self._keep_position.is_set():
            self._simulation.reset()
        # The robot's answer: docs/robot-behaviour.md › Devices and model.
        return device_pb2.GetLangResponse(code=0, lang="Global")

    def _get_device_model(self, request: Message, context) -> Message:
        # Each model's name in `mecanum.MODELS` is the robot's answer
        # (docs/robot-behaviour.md › Devices and model).
        return device_pb2.DeviceModelResponse(name=self._simulation.model)

    def warn_once(self, key: str, message: str) -> None:
        """Warns with `message` the first time `key` is given since a
        program started, as `view_server.WarningLog` shows a program's
        warnings.
        """
        with self._warned_lock:
            if key in self._warned_keys:
                return
            self._warned_keys.add(key)
        log.warning(message, extra={"from_program": True})

    def _warn_once(self, path: str, request: Message) -> None:
        name = _sent_by(path, request)
        with self._warned_lock:
            if name in self._warned:
                return
            first = not self._warned
            self._warned.add(name)
        fields = text_format.MessageToString(request, as_one_line=True)
        # `from_program`, as `view_server.WarningLog` reads it.
        extra = {"from_program": True}
        if path in mecanum.ARM_PATHS and self._simulation.model != mecanum.ARM_MODEL:
            log.warning(
                "The simulated robot has no arm, so skipped: %s. To give it "
                "one, choose Engineer in the Model list, under Setup in "
                "the view.",
                name,
                extra=extra,
            )
        else:
            log.warning(
                "Not simulated yet, so skipped: %s%s.",
                name,
                f" ({fields})" if fields else "",
                extra=extra,
            )
        if first:
            # Information, which `view_server.WarningLog` doesn't keep: the
            # view's `skipped-note` says this instead.
            log.info(
                "Skipped calls don't stop your program, and any reading they "
                "asked for is 0 or empty. Each is reported once for each run of "
                "your program."
            )


def serve(
    host: str,
    simulation: Simulation,
    keep_position: threading.Event | None = None,
    on_program_start: Callable[[], None] | None = None,
    paced: bool = True,
    faces: RegisteredFaces | None = None,
    controller: Controller | None = None,
    audio: Audio | None = None,
) -> grpc.Server:
    """Starts a `FakeRobot` server on `host` and `PORT`, commanding
    `simulation`, with `keep_position`, `on_program_start`, `paced`,
    `faces`, `controller` and `audio` as `FakeRobot` takes them.

    Raises `OSError` when the port can't be opened, such as when another
    program already listens on it.
    """
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=MAX_WORKERS),
        # Without this, gRPC on Linux shares the port with a server
        # already on it, rather than failing.
        options=[("grpc.so_reuseport", 0)],
    )
    server.add_generic_rpc_handlers(
        (
            FakeRobot(
                simulation,
                keep_position,
                on_program_start,
                paced,
                faces,
                controller,
                audio,
            ),
        )
    )
    try:
        server.add_insecure_port(f"{host}:{PORT}")
    except RuntimeError as error:
        raise OSError(f"can't listen on {host}:{PORT}") from error
    server.start()
    return server


class PictureServer(socketserver.ThreadingTCPServer):
    """Takes the pictures the SDK uploads, on a thread of its own, into
    `faces` (`RegisteredFaces.uploaded`), and answers as the robot does
    (ADR-0029). With nothing listening, `face_recognition_add_name`
    raises (invariant: every-request-answered).
    """

    daemon_threads = True
    # As `view_server.ViewServer`'s, for the same reasons.
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, host: str, faces: RegisteredFaces) -> None:
        """Raises `OSError` when `PICTURE_PORT` can't be opened, such as
        when another program already listens on it.
        """
        if ":" in host:
            self.address_family = socket.AF_INET6
        super().__init__((host, PICTURE_PORT), _PictureHandler)
        self.faces = faces
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self.serve_forever,
            args=(_CLOSE_CHECK_S,),
            name="picture server",
            daemon=True,
        )
        self._thread.start()

    def close(self) -> None:
        if self._thread is not None:
            self.shutdown()
            self._thread.join()
        self.server_close()


def serve_pictures(host: str, faces: RegisteredFaces) -> list[PictureServer]:
    """Starts a `PictureServer` on `host` and `PICTURE_PORT`, taking
    pictures into `faces`, and returns those started. Where `host`
    serves programs that connect to `localhost`, one listens at `::1`
    too, which `localhost` can mean first. Uploads that won't arrive get
    a warning.

    On a Mac, AirPlay Receiver listens on the port at every address.
    `0.0.0.0` then can't be opened, but `127.0.0.1` and `::1` can, and a
    server there gets the connections made to them. So `0.0.0.0` falls
    back to `127.0.0.1`: at the computer's address on its network, a
    server could take AirPlay's own connections.
    """
    servers = []
    try:
        servers.append(PictureServer(host, faces))
    except OSError:
        if host == "0.0.0.0":
            with contextlib.suppress(OSError):
                servers.append(PictureServer("127.0.0.1", faces))
        if not servers:
            log.warning(
                "Port %d is in use, so face_recognition_add_name will stop your "
                "program with an error. %s",
                PICTURE_PORT,
                _AIRPLAY_HINT,
            )
            return []
        log.warning(
            "Port %d is in use, so face_recognition_add_name will stop your "
            "program with an error, unless it runs on this computer and uses "
            "got.initialize('127.0.0.1'). %s",
            PICTURE_PORT,
            _AIRPLAY_HINT,
        )
    if host in ("127.0.0.1", "localhost", "0.0.0.0"):
        try:
            servers.append(PictureServer("::1", faces))
        except OSError as error:
            # Without IPv6, `localhost` is 127.0.0.1 alone.
            if error.errno not in (errno.EADDRNOTAVAIL, errno.EAFNOSUPPORT):
                log.warning(
                    "Port %d is in use at ::1, so face_recognition_add_name may "
                    "stop a program that connects to localhost with an error. "
                    "Use got.initialize('127.0.0.1') instead.",
                    PICTURE_PORT,
                )
    for server in servers:
        server.start()
    return servers


class _PictureHandler(BaseHTTPRequestHandler):
    server: PictureServer

    def setup(self) -> None:
        super().setup()
        # `handle_one_request` ends a request that meets it.
        self.connection.settimeout(_UPLOAD_TIMEOUT_S)

    def do_POST(self) -> None:
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        if 0 <= length <= _MAX_UPLOAD_BYTES:
            # Read whole, so the SDK has sent it all before the answer.
            body = self.rfile.read(length)
            upload = _uploaded_file(self.headers.get("Content-Type", ""), body)
        else:
            # Left unread, so nothing more can be read from the connection.
            upload = None
            self.close_connection = True
        if upload is None:
            # The SDK reads any `code` but 0 as a failed upload.
            answer = {"code": 1, "msg": "no file in the upload"}
        else:
            self.server.faces.uploaded(*upload)
            # The robot's answer: docs/robot-behaviour.md › Faces.
            answer = {"code": 0, "msg": "success."}
        body = json.dumps(answer).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args) -> None:
        pass  # The terminal is for what students need to see.


def _uploaded_file(content_type: str, body: bytes) -> tuple[str, bytes] | None:
    """Returns the first file's name and bytes in an upload whose
    `Content-Type` header is `content_type`, as the SDK sends it:
    `multipart/form-data`. `None` if it has no file.
    """
    message = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body
    )
    if not message.is_multipart():
        return None
    for part in message.iter_parts():
        file_name = _file_name(part)
        if file_name is not None:
            return file_name, part.get_payload(decode=True)
    return None


def _file_name(part: email.message.Message) -> str | None:
    """Returns the file name `part` of an upload was sent under, as the
    robot reads it: as sent, where `get_filename` drops backslashes and
    leading spaces (docs/robot-behaviour.md › Faces). `None` if it has
    none.
    """
    for key, value in part.raw_items():
        if key.lower() != "content-disposition":
            continue
        # The SDK's `requests` quotes it, with `"` sent as `%22`.
        quoted = re.search(r'\bfilename="([^"]*)"', value)
        if quoted is not None:
            # The parser keeps the bytes it can't read as ASCII as
            # surrogates.
            raw = quoted.group(1).encode("ascii", "surrogateescape")
            try:
                return raw.decode("utf-8")
            except UnicodeDecodeError:
                break
    return part.get_filename()


def _message_class(message_descriptor: descriptor.Descriptor) -> type[Message]:
    return message_factory.GetMessageClass(message_descriptor)


def _sent_by(path: str, request: Message) -> str:
    """Returns the `UGOT` methods that send `request`, for a warning to
    name, or the request's name when they're unknown.
    """
    methods = _SENT_BY.get(path, ())
    if path in _SENT_BY_FIELD:
        field, by_value = _SENT_BY_FIELD[path]
        try:
            methods = by_value.get(field(request), ())
        except AttributeError:
            methods = ()
        # Each method once, as some send several values.
        methods = methods or tuple(
            dict.fromkeys(chain.from_iterable(by_value.values()))
        )
    if not methods:
        return path.rsplit(".", 1)[-1]
    if len(methods) == 1:
        return methods[0]
    return f"{', '.join(methods[:-1])} or {methods[-1]}"


def _device_kind(devices) -> str | None:
    """Returns whether the first of `devices`, the devices a servo request
    names, is a `"motor"` or a `"servo"`, or `None` when it names none.
    """
    if not devices:
        return None
    return "motor" if devices[0].dev == mecanum.MOTOR_DEV else "servo"
