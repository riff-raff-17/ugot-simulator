"""The fake robot: a gRPC server that stands in for the robot (ADR-0001).

`FakeRobot` answers every request the installed SDK can send
(invariant: every-request-answered), from the service definitions in
the SDK's `ugot.grpc_pb` modules rather than a copy of them, so
requests a newer SDK adds are answered too (ADR-0004).
"""

import logging
import pkgutil
import threading
from collections.abc import Callable, Iterator
from concurrent import futures
from importlib import import_module
from importlib.metadata import version

import grpc
import ugot.grpc_pb
from google.protobuf import descriptor, message_factory, text_format
from google.protobuf.message import Message
from ugot.grpc_pb import device_pb2

from ugot_simulator import mecanum
from ugot_simulator.simulation import Simulation

# The SDK always connects to this port.
PORT = 50051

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
# warning: the student didn't send them, and what they stop isn't
# simulated.
_CLEANUP_REQUESTS = {
    "/ModelPackage.ModelServiceGrpc/mecanumStop": 'type: "all"',
    "/AudioPackage.AudioServiceGrpc/stopPlayAudio": "",
    "/DevicePackage.DeviceServiceGrpc/showLightEffect": "effect: 1 level: 2",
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


def ugot_version_warning() -> str | None:
    """Returns a warning when the installed `ugot` hasn't been tested."""
    installed = version("ugot")
    if installed in TESTED_UGOT_VERSIONS:
        return None
    return (
        f"ugot {installed} hasn't been tested with the simulator (tested: "
        f"{', '.join(TESTED_UGOT_VERSIONS)}). Most programs will still run; "
        "if yours doesn't, tell us which ugot version you have."
    )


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
    warning the first time each is sent.

    Responses that stream end with no messages.
    """

    def __init__(self, simulation: Simulation) -> None:
        self._methods = sdk_methods()
        self._handlers: dict[str, Handler] = {
            "/DevicePackage.DeviceServiceGrpc/getDeviceModel": _get_device_model,
            "/DevicePackage.DeviceServiceGrpc/getLanguage": _get_language,
            **mecanum.handlers(simulation),
        }
        self._cleanup_requests = {
            path: text_format.Parse(
                text, _message_class(self._methods[path].input_type)()
            )
            for path, text in _CLEANUP_REQUESTS.items()
            if path in self._methods
        }
        self._warned: set[str] = set()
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

    def _warn_once(self, path: str, request: Message) -> None:
        with self._warned_lock:
            if path in self._warned:
                return
            self._warned.add(path)
        name = path.rsplit(".", 1)[-1]
        fields = text_format.MessageToString(request, as_one_line=True)
        log.warning(
            "Not simulated yet, so skipped: %s%s. Your program carries on, and "
            "any reading it asked for is 0 or empty. Further calls to it "
            "aren't reported.",
            name,
            f" ({fields})" if fields else "",
        )


def serve(host: str, simulation: Simulation) -> grpc.Server:
    """Starts a `FakeRobot` server on `host` and `PORT`, commanding
    `simulation`.

    Raises `OSError` when the port can't be opened, such as when another
    program already listens on it.
    """
    server = grpc.server(
        futures.ThreadPoolExecutor(max_workers=MAX_WORKERS),
        # Without this, gRPC on Linux shares the port with a server
        # already on it, rather than failing.
        options=[("grpc.so_reuseport", 0)],
    )
    server.add_generic_rpc_handlers((FakeRobot(simulation),))
    try:
        server.add_insecure_port(f"{host}:{PORT}")
    except RuntimeError as error:
        raise OSError(f"can't listen on {host}:{PORT}") from error
    server.start()
    return server


def _message_class(message_descriptor: descriptor.Descriptor) -> type[Message]:
    return message_factory.GetMessageClass(message_descriptor)


# The answers below are the robot's: see docs/robot-behaviour.md.


def _get_device_model(request: Message, context) -> Message:
    return device_pb2.DeviceModelResponse(name="mecanum")


def _get_language(request: Message, context) -> Message:
    return device_pb2.GetLangResponse(code=0, lang="Global")
