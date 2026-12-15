"""The view server, serving a simulation on a clock the tests set."""

import http.client
import io
import json
import logging
import posixpath
import re
import socket
import struct
import sys

import pytest
from PIL import Image

from ugot_simulator import camera, mecanum, view_server
from ugot_simulator.arena import default_arena

# Longer than any response here takes, in seconds.
TIMEOUT_S = 5


def get(server: view_server.ViewServer, path: str) -> http.client.HTTPResponse:
    connection = http.client.HTTPConnection("127.0.0.1", server.port, TIMEOUT_S)
    connection.request("GET", path)
    return connection.getresponse()


def next_event(stream: http.client.HTTPResponse, name: str) -> dict:
    """Returns the data of the next event called `name` in `stream`."""
    event = data = None
    while True:
        line = stream.readline().decode()
        if not line:
            raise EOFError(f"the stream ended before a {name} event")
        field, _, value = line.rstrip("\n").partition(": ")
        if field == "event":
            event = value
        elif field == "data":
            data = value
        elif field == "":
            if event == name:
                return json.loads(data)
            event = data = None


def test_every_module_the_page_loads_is_served(served):
    server, *_ = served
    page = get(server, "/")
    assert page.status == 200
    assert page.getheader("Content-Type") == "text/html; charset=utf-8"
    html = page.read().decode()
    import_map = json.loads(
        re.search(r'<script type="importmap">(.*?)</script>', html, re.DOTALL)[1]
    )["imports"]
    [entry] = re.findall(r'<script type="module" src="\./([^"]+)"', html)

    def resolve(specifier: str, importer: str) -> str:
        if specifier.startswith("."):
            return posixpath.normpath(
                posixpath.join(posixpath.dirname(importer), specifier)
            )
        for prefix, target in import_map.items():
            if specifier == prefix or (
                prefix.endswith("/") and specifier.startswith(prefix)
            ):
                return resolve(
                    "./" + target.removeprefix("./") + specifier[len(prefix) :], "/"
                )
        raise AssertionError(
            f"{importer} imports {specifier}, which the page can't find"
        )

    loaded = set()
    to_load = [resolve(f"./{entry}", "/")]
    while to_load:
        path = to_load.pop()
        if path in loaded:
            continue
        loaded.add(path)
        response = get(server, path)
        assert response.status == 200, path
        assert response.getheader("Content-Type") == "text/javascript; charset=utf-8"
        source = response.read().decode()
        for specifier in re.findall(r"""\bfrom\s*['"]([^'"]+)['"]""", source):
            to_load.append(resolve(specifier, path))

    assert {
        "/view.js",
        "/three/three.core.js",
        "/three/addons/controls/OrbitControls.js",
    } <= loaded


def test_camera_picture_is_served(served):
    server, *_ = served
    response = get(server, "/camera.jpg?1")
    assert response.status == 200
    assert response.getheader("Content-Type") == "image/jpeg"
    image = Image.open(io.BytesIO(response.read()))
    assert image.size == (camera.WIDTH_PX, camera.HEIGHT_PX)


def test_a_page_closing_mid_response_prints_nothing(served, capsys):
    server, *_ = served
    page = socket.create_connection(("127.0.0.1", server.port), TIMEOUT_S)
    # Closing with no linger resets the connection at once, so the
    # server answers a page that's gone, as when a browser closes or
    # reloads a tab. Windows' `linger` is two shorts, others' two ints.
    linger = struct.pack("HH" if sys.platform == "win32" else "ii", 1, 0)
    page.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
    page.sendall(b"GET /camera.jpg HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
    page.close()
    # The server takes connections in order, so it has taken the closed
    # page's by the time this one is answered.
    get(server, "/camera.jpg").read()
    server.close()  # Waits for each connection's thread to end.
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "path", ["/missing.js", "/../view_server.py", "/three/LICENSE", "/three/README.md"]
)
def test_only_the_views_pages_and_modules_are_served(served, path):
    server, *_ = served
    assert get(server, path).status == 404


def test_stream_sends_the_arena_then_the_state(served):
    server, simulation, clock, _ = served
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 2
    stream = get(server, "/state")
    assert stream.getheader("Content-Type") == "text/event-stream"

    arena = next_event(stream, "arena")
    assert arena["arena"]["wall_height_cm"] == default_arena().wall_height_cm
    assert arena["arena"]["obstacles"][0]["height_cm"] == 30
    card = default_arena().cards[0]
    assert arena["arena"]["cards"][0]["cells"] == list(card.tag_cells())
    assert arena["arena"]["cards"][0]["size_cm"] == card.size_cm()
    assert arena["robot"]["height_cm"] == mecanum.HEIGHT_CM
    assert arena["robot"]["distance_sensor"]["ahead_cm"] == (
        mecanum.DISTANCE_SENSOR.ahead_cm
    )
    assert arena["robot"]["camera"]["height_cm"] == mecanum.CAMERA.height_cm

    state = next_event(stream, "state")
    assert state["time_s"] == pytest.approx(2)
    start = default_arena().start
    assert state["pose"] == pytest.approx(
        {"x_cm": start.x_cm, "y_cm": start.y_cm + 20, "heading_deg": 0}
    )
    assert state["motion"]["forward_cm_s"] == 10
    assert state["motion"]["wheel_rpm"] == pytest.approx(
        list(mecanum.motion(0, 10, 0).wheel_rpm)
    )
    assert state["move_left_s"] is None
    assert state["blocked"] is False
    assert state["wheel_deg"] == pytest.approx(list(simulation.snapshot().wheel_deg))
    assert state["distance_cm"] == pytest.approx(simulation.snapshot().distance_cm)


def test_stream_sends_warnings_from_before_and_after_it_opened(served):
    server, _, _, warning_log = served
    logger = logging.getLogger("test_view_server")
    logger.addHandler(warning_log)
    try:
        logger.warning("before %s", "opening")
        stream = get(server, "/state")
        assert next_event(stream, "warning") == {
            "message": "before opening",
            "from_program": False,
        }
        logger.info("not a warning")
        logger.warning("after")
        assert next_event(stream, "warning")["message"] == "after"
    finally:
        logger.removeHandler(warning_log)


def test_program_starting_forgets_the_warnings_from_programs(served):
    server, _, _, warning_log = served
    logger = logging.getLogger("test_view_server")
    logger.addHandler(warning_log)
    try:
        logger.warning("the simulator's")
        logger.warning("a program's", extra={"from_program": True})
        stream = get(server, "/state")
        assert next_event(stream, "warning")["message"] == "the simulator's"
        assert next_event(stream, "warning") == {
            "message": "a program's",
            "from_program": True,
        }

        warning_log.program_started()
        assert next_event(stream, "program") == {}
        logger.warning("the next program's", extra={"from_program": True})
        assert next_event(stream, "warning")["message"] == "the simulator's"
        assert next_event(stream, "warning")["message"] == "the next program's"
    finally:
        logger.removeHandler(warning_log)


def test_closing_ends_the_streams(served):
    server, *_ = served
    stream = get(server, "/state")
    next_event(stream, "state")
    server.close()

    with pytest.raises(EOFError):
        next_event(stream, "never sent")
