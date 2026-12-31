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
import threading
import time
from dataclasses import replace

import pytest
from PIL import Image

from ugot_simulator import card_pictures, mecanum, view_server
from ugot_simulator.arena import (
    CARD_CELLS,
    MAX_SIDE_CM,
    Body,
    Card,
    Face,
    Hand,
    Tag,
    Text,
)
from ugot_simulator.arena_file import (
    arena_from_json,
    default_arena,
    default_arena_json,
    load_arena,
)
from ugot_simulator.simulation import START_BLOCKED, WHEELS_STILL

# Longer than any response here takes, in seconds.
TIMEOUT_S = 5


def get(
    server: view_server.ViewServer,
    path: str,
    host: str | None = None,
    etag: str | None = None,
) -> http.client.HTTPResponse:
    """Sends a GET to `server` at 127.0.0.1. `host` is the `Host` header,
    by default that address and the port, and `etag` the `ETag` of the
    answer a browser has kept, if any.
    """
    connection = http.client.HTTPConnection("127.0.0.1", server.port, TIMEOUT_S)
    headers = {"Host": host, "If-None-Match": etag}
    connection.request(
        "GET", path, headers={k: v for k, v in headers.items() if v is not None}
    )
    return connection.getresponse()


def edit(
    server: view_server.ViewServer,
    method: str,
    path: str,
    body,
    host: str | None = None,
    origin: str | None = None,
    address: str = "127.0.0.1",
) -> tuple[int, dict]:
    """Sends an editor's request, as the page does, and returns the
    status and the answer. `host` is the `Host` header, by default the
    address and port connected to, and `origin` the `Origin` header, by
    default `host`'s.
    """
    connection = http.client.HTTPConnection(address, server.port, TIMEOUT_S)
    host = host or f"{address}:{server.port}"
    headers = {
        "Host": host,
        "Origin": origin or f"http://{host}",
        "Content-Type": "application/json",
    }
    connection.request(method, path, json.dumps(body), headers)
    response = connection.getresponse()
    return response.status, json.loads(response.read())


def default_value() -> dict:
    return default_arena_json()


def next_event(stream: http.client.HTTPResponse, name: str) -> dict:
    """Returns the data of the next event called `name` in `stream`."""
    return next_event_of(stream, {name})[1]


def next_event_of(
    stream: http.client.HTTPResponse, names: set[str]
) -> tuple[str, dict]:
    """Returns the name and data of the next event in `stream` called one
    of `names`.
    """
    event = data = None
    while True:
        line = stream.readline().decode()
        if not line:
            raise EOFError(f"the stream ended before any of {names}")
        field, _, value = line.rstrip("\n").partition(": ")
        if field == "event":
            event = value
        elif field == "data":
            data = value
        elif field == "":
            if event in names:
                return event, json.loads(data)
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


def test_a_file_is_sent_again_only_once_it_has_changed(served, tmp_path):
    server, *_ = served
    file = tmp_path / "view.js"
    file.write_bytes(b"old")
    server.files["/view.js"] = file
    first = get(server, "/view.js")
    assert first.read() == b"old"
    # Without both, a browser may not ask, or not say what it has kept.
    assert first.version == 11
    assert first.getheader("Cache-Control") == "no-cache"

    kept = get(server, "/view.js", etag=first.getheader("ETag"))
    assert (kept.status, kept.read()) == (304, b"")

    file.write_bytes(b"new")
    changed = get(server, "/view.js", etag=first.getheader("ETag"))
    assert (changed.status, changed.read()) == (200, b"new")
    assert changed.getheader("ETag") != first.getheader("ETag")


@pytest.mark.parametrize("path", ["/", "/arenas", "/missing.js"])
def test_a_connection_is_closed_once_answered(served, path):
    server, *_ = served
    with socket.create_connection(("127.0.0.1", server.port), TIMEOUT_S) as page:
        page.sendall(f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode())
        answer = b""
        # Times out if the server leaves the connection open.
        while received := page.recv(65536):
            answer += received
    assert b"\r\nConnection: close\r\n" in answer


def wait_for_connections_to_end() -> None:
    """Waits until every connection's thread has ended. `ViewServer.close`
    doesn't: they're daemon threads, which it leaves running.
    """
    deadline = time.monotonic() + TIMEOUT_S
    # As `socketserver.ThreadingMixIn` names the threads it starts.
    while any("process_request_thread" in t.name for t in threading.enumerate()):
        assert time.monotonic() < deadline, "a connection's thread didn't end"
        time.sleep(0.01)


def test_a_page_closing_mid_response_prints_nothing(served, capsys):
    server, *_ = served
    page = socket.create_connection(("127.0.0.1", server.port), TIMEOUT_S)
    # Closing with no linger resets the connection at once, so the
    # server answers a page that's gone, as when a browser closes or
    # reloads a tab. Windows' `linger` is two shorts, others' two ints.
    linger = struct.pack("HH" if sys.platform == "win32" else "ii", 1, 0)
    page.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, linger)
    page.sendall(b"GET /three/three.core.js HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n")
    page.close()
    # The server takes connections in order, so it has taken the closed
    # page's by the time this one is answered.
    get(server, "/three/three.core.js").read()
    wait_for_connections_to_end()
    assert capsys.readouterr().err == ""


def test_a_burst_of_connections_waits_to_be_taken(served):
    server, *_ = served
    pages = []
    try:
        # Faster than the server takes them: past the queue, macOS
        # resets some.
        for _ in range(100):
            pages.append(
                socket.create_connection(("127.0.0.1", server.port), TIMEOUT_S)
            )
        assert get(server, "/").status == 200
    finally:
        for page in pages:
            page.close()


@pytest.mark.parametrize(
    "sent",
    [b"", b"PUT /arena HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: 10\r\n\r\n"],
    ids=["nothing", "no-body"],
)
def test_a_request_that_stops_arriving_is_closed_and_prints_nothing(
    served, capsys, monkeypatch, sent
):
    server, *_ = served
    monkeypatch.setattr(view_server, "_READ_TIMEOUT_S", 0.1)
    page = socket.create_connection(("127.0.0.1", server.port), TIMEOUT_S)
    page.sendall(sent)
    assert page.recv(1) == b""
    page.close()
    wait_for_connections_to_end()
    assert capsys.readouterr().err == ""


@pytest.mark.parametrize(
    "path", ["/missing.js", "/../view_server.py", "/three/LICENSE", "/three/README.md"]
)
def test_only_the_views_pages_and_modules_are_served(served, path):
    server, *_ = served
    assert get(server, path).status == 404


@pytest.mark.parametrize("model", mecanum.MODELS)
def test_arena_message_names_the_robots_model(model):
    simulation = mecanum.simulation(default_arena(), model=model)
    assert view_server.arena_message(simulation)["robot"]["model"] == model


@pytest.mark.parametrize(
    ("printed", "unknown"),
    [
        (Face("D", "happy", "under the nose", 5), "face=E&emotion=calm&mask=none"),
        (Hand("heart_two"), "hand=wave"),
        (Body("left arm out", 30), "body=waving"),
        (Text(("Turn left", "at 3"), 2), "text=Caf%C3%A9"),
    ],
    ids=["face", "hand", "body", "text"],
)
def test_cards_picture_is_served_at_the_url_the_arena_gives(served, printed, unknown):
    server, *_ = served
    arena = replace(default_arena(), cards=(Card(50, 2, 0, printed),))
    [sent] = view_server.arena_json(arena)["cards"]
    answer = get(server, f"/{sent['picture_url']}")
    assert answer.status == 200
    assert answer.getheader("Content-Type") == "image/png"
    assert answer.read() == card_pictures.png(printed)
    assert get(server, f"/card-picture?{unknown}").status == 404


def test_tag_cards_picture_is_its_cells_in_a_white_border(served):
    server, *_ = served
    answer = get(server, "/card-picture?tag_id=7")
    assert answer.status == 200
    image = Image.open(io.BytesIO(answer.read())).convert("L")
    cell = image.width / CARD_CELLS
    rows = [
        "".join(
            "#"
            if image.getpixel((int((x + 0.5) * cell), int((y + 0.5) * cell))) < 128
            else "."
            for x in range(CARD_CELLS)
        )
        for y in range(CARD_CELLS)
    ]
    blank = "." * CARD_CELLS
    assert rows == [blank, *(f".{row}." for row in Tag(7, 10).cells()), blank]
    assert get(server, "/card-picture?tag_id=10").status == 404
    assert get(server, "/card-picture?tag_id=x").status == 404


def test_stream_sends_the_arena_then_the_state(served):
    server, simulation, clock, _ = served
    simulation.drive(mecanum.motion(0, 10, 0))
    simulation.turn_joints_to({0: 40}, 4)
    clock.now_s += 2
    stream = get(server, "/state")
    assert stream.getheader("Content-Type") == "text/event-stream"

    arena = next_event(stream, "arena")
    assert arena["arena"]["wall_height_cm"] == default_arena().wall_height_cm
    assert arena["arena"]["obstacles"][0]["height_cm"] == 30
    card = default_arena().cards[0]
    assert arena["arena"]["cards"][0]["cells"] == list(card.picture.cells())
    assert arena["arena"]["cards"][0]["width_cm"] == card.width_cm()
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
    assert state["arm_deg"] == pytest.approx([20, 90, 0])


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


def test_stream_sends_the_arena_file_and_what_the_editor_needs(served):
    server, *_ = served
    arena = next_event(get(server, "/state"), "arena")
    assert arena["file"] == {"name": None, "value": default_arena_json()}
    assert arena["editing"]["allowed"] is True
    assert arena["editing"]["defaults"]["ball_cm"] == 4


def test_check_answers_with_the_arena_and_its_problems(served):
    server, simulation, *_ = served
    value = default_value()
    value["obstacles"][1].update(x_cm=40, y_cm=200)
    value["tracks"] = [{"points": [[150, 20], {"centre": [150, 40], "turn_deg": 90}]}]

    status, answer = edit(server, "POST", "/arena/check", value)
    assert status == 200
    assert answer["problems"] == [
        {
            "message": "Box 1 overlaps Box 2",
            "things": [["obstacles", 0], ["obstacles", 1]],
            "at": None,
        }
    ]
    assert answer["arena"]["obstacles"][1]["y_cm"] == 200
    assert answer["arena"]["cards"][0]["cells"]
    points = answer["arena"]["tracks"][0]["points"]
    assert answer["track_ends"] == [[0, len(points) - 1]]
    # Nothing changed.
    assert simulation.arena == default_arena()


def test_check_says_what_isnt_an_arena_and_whether_the_start_is_clear(served):
    server, *_ = served
    status, answer = edit(server, "POST", "/arena/check", {"width_cm": 100})
    assert status == 200
    assert answer["arena"] is None
    assert answer["track_ends"] is None
    assert answer["problems"] == [
        {"message": 'the arena needs "depth_cm"', "things": [], "at": None}
    ]

    value = default_value()
    value["start"] = {"x_cm": 35, "y_cm": 210}
    _, answer = edit(server, "POST", "/arena/check", value)
    assert answer["problems"] == [
        {"message": START_BLOCKED, "things": [["start", 0]], "at": [35, 210]}
    ]


@pytest.mark.parametrize("side", [MAX_SIDE_CM + 1, 0])
def test_check_sends_no_arena_to_draw_with_a_side_out_of_range(served, side):
    server, *_ = served
    value = default_value()
    value["width_cm"] = side

    _, answer = edit(server, "POST", "/arena/check", value)
    assert answer["arena"] is None
    assert answer["track_ends"] is None
    assert [problem["message"] for problem in answer["problems"]] == [
        problem.message for problem in arena_from_json(value).problems()
    ]


def test_save_writes_a_new_file_then_uses_its_arena(served, tmp_path, capsys):
    server, simulation, *_ = served
    stream = get(server, "/state")
    next_event(stream, "arena")
    value = default_value()
    value["start"]["x_cm"] = 140

    status, answer = edit(server, "PUT", "/arena", {"value": value, "name": "my maze"})
    assert status == 200
    assert answer == {"name": "my maze.json"}
    path = tmp_path / "my maze.json"
    assert load_arena(path)[1] == value
    assert simulation.arena.start.x_cm == 140
    assert simulation.snapshot().pose.x_cm == 140
    assert f'ugot-sim --arena "{path}"' in capsys.readouterr().out

    sent = next_event(stream, "arena")
    assert sent["arena"]["start"]["x_cm"] == 140
    assert sent["file"] == {"name": "my maze.json", "value": value}

    # Saved again to the file in use, named as the page knows it, with
    # what the page saved last.
    base = json.loads(json.dumps(value))
    value["start"]["x_cm"] = 130
    body = {"value": value, "file": "my maze.json", "base": base}
    status, answer = edit(server, "PUT", "/arena", body)
    assert (status, answer) == (200, {"name": "my maze.json"})
    assert load_arena(path)[1] == value
    assert [file.name for file in tmp_path.iterdir()] == ["my maze.json"]

    # Saved as a new file, which is used from then on.
    value["start"]["x_cm"] = 120
    status, answer = edit(server, "PUT", "/arena", {"value": value, "name": "other"})
    assert (status, answer) == (200, {"name": "other.json"})
    assert load_arena(tmp_path / "other.json")[1] == value
    assert server.arena_path == tmp_path / "other.json"


def test_save_to_a_file_no_longer_in_use_is_refused(served, tmp_path):
    server, simulation, *_ = served
    value = default_value()
    # The default arena has no file.
    status, answer = edit(server, "PUT", "/arena", {"value": value, "file": None})
    assert status == 409
    assert "save them as a new file" in answer["error"]

    edit(server, "PUT", "/arena", {"value": value, "name": "first"})
    edit(server, "PUT", "/arena", {"value": value, "name": "second"})
    # A page that still edits the first.
    value["start"]["x_cm"] = 140
    status, answer = edit(
        server, "PUT", "/arena", {"value": value, "file": "first.json"}
    )
    assert status == 409
    assert "now uses second.json" in answer["error"]
    assert simulation.arena.start.x_cm == default_arena().start.x_cm


def test_save_over_a_file_changed_since_editing_started_is_refused(served, tmp_path):
    server, simulation, *_ = served
    base = default_value()
    edit(server, "PUT", "/arena", {"value": base, "name": "maze"})
    path = tmp_path / "maze.json"
    # A box added by hand, or by another page.
    by_hand = json.loads(path.read_text(encoding="utf-8"))
    by_hand["obstacles"].append(
        {"x_cm": 150, "y_cm": 200, "width_cm": 10, "depth_cm": 10, "height_cm": 10}
    )
    write_arena(tmp_path, "maze.json", by_hand)

    value = default_value()
    value["start"]["x_cm"] = 140
    body = {"value": value, "file": "maze.json", "base": base}
    status, answer = edit(server, "PUT", "/arena", body)
    assert status == 409
    assert "maze.json has changed since you started editing it" in answer["error"]
    assert json.loads(path.read_text(encoding="utf-8")) == by_hand
    assert simulation.arena.start.x_cm == default_arena().start.x_cm

    # Gone: saving writes it again.
    path.unlink()
    status, _ = edit(server, "PUT", "/arena", body)
    assert status == 200
    assert load_arena(path)[1] == value


def test_save_over_a_file_given_a_name_twice_by_hand_is_refused(served, tmp_path):
    server, *_ = served
    base = default_value()
    edit(server, "PUT", "/arena", {"value": base, "name": "maze"})
    path = tmp_path / "maze.json"
    # Python's `json` alone reads the same JSON as before.
    by_hand = path.read_text(encoding="utf-8").replace(
        '"props"', '"props": [], "props"', 1
    )
    assert json.loads(by_hand) == base
    path.write_text(by_hand, encoding="utf-8")

    body = {"value": base, "file": "maze.json", "base": base}
    status, answer = edit(server, "PUT", "/arena", body)
    assert status == 409
    assert "maze.json has changed since you started editing it" in answer["error"]
    assert path.read_text(encoding="utf-8") == by_hand


def test_arena_with_problems_isnt_saved(served, tmp_path):
    server, simulation, *_ = served
    value = default_value()
    value["obstacles"][1].update(x_cm=40, y_cm=200)
    status, answer = edit(server, "PUT", "/arena", {"value": value, "name": "maze"})
    assert status == 409
    assert answer["problems"][0]["message"] == "Box 1 overlaps Box 2"
    assert list(tmp_path.iterdir()) == []
    assert simulation.arena == default_arena()


@pytest.mark.parametrize(
    "name",
    ["", " maze", "maze ", "-maze", "../maze", "a/b", "maze.json", "NUL", "x" * 101],
)
def test_new_file_with_a_name_it_cant_have_isnt_saved(served, tmp_path, name):
    server, *_ = served
    status, answer = edit(
        server, "PUT", "/arena", {"value": default_value(), "name": name}
    )
    assert status == 400
    assert answer["error"]
    assert list(tmp_path.iterdir()) == []


def test_new_file_isnt_saved_over_one_already_there(served, tmp_path):
    server, *_ = served
    (tmp_path / "maze.json").write_text("mine", encoding="utf-8")
    status, answer = edit(
        server, "PUT", "/arena", {"value": default_value(), "name": "maze"}
    )
    assert status == 400
    assert "already a file called maze.json" in answer["error"]
    assert (tmp_path / "maze.json").read_text(encoding="utf-8") == "mine"


# invariant: edits-from-this-computer
@pytest.mark.parametrize(
    ("host", "origin"),
    [
        # Another web page sending to the simulator.
        (None, "http://example.com"),
        # A web page at a name it has pointed at this computer.
        ("example.com:8050", None),
        # No address or name at all.
        ("[", None),
    ],
)
@pytest.mark.parametrize(
    ("method", "path"), [("POST", "/arena/check"), ("PUT", "/arena")]
)
def test_edit_from_another_web_page_is_refused(
    served, tmp_path, host, origin, method, path
):
    server, simulation, *_ = served
    body = {"value": default_value(), "name": "maze"}
    status, _ = edit(server, method, path, body, host, origin)
    assert status == 403
    assert list(tmp_path.iterdir()) == []
    assert simulation.arena == default_arena()


# invariant: edits-from-this-computer
def test_edit_at_localhost_is_taken(served):
    # As a page opened at `localhost`, rather than an address, sends it.
    server, *_ = served
    status, answer = edit(
        server, "POST", "/arena/check", default_value(), f"localhost:{server.port}"
    )
    assert (status, answer["problems"]) == (200, [])


# invariant: only-addresses-at-loopback
@pytest.mark.parametrize("path", ["/", "/view.js", "/card-picture?hand=palm", "/state"])
def test_a_name_pointed_at_this_computer_is_refused(served, path):
    # As a web page at a name it has pointed at this computer sends it.
    server, *_ = served
    answer = get(server, path, f"example.com:{server.port}")
    assert answer.status == 403
    assert f"http://localhost:{server.port}" in json.loads(answer.read())["error"]


# invariant: only-addresses-at-loopback
@pytest.mark.parametrize("host", ["localhost", "127.0.0.1"])
def test_the_view_is_served_at_localhost_and_an_address(served, host):
    server, *_ = served
    at = f"{host}:{server.port}"
    for path in ("/", "/view.js", "/card-picture?hand=palm"):
        assert get(server, path, at).status == 200
    assert next_event(get(server, "/state", at), "arena")["editing"]["allowed"]


# invariant: only-addresses-at-loopback
def test_a_name_still_watches_where_other_computers_can(tmp_path):
    # As another computer that reaches the simulator by its name on the
    # network, under `--watch-from-network`, sends it.
    simulation = mecanum.simulation(default_arena())
    server = view_server.ViewServer(
        "0.0.0.0",
        0,
        simulation,
        view_server.WarningLog(),
        default_value(),
        None,
        tmp_path,
    )
    server.start()
    try:
        at = f"example.com:{server.port}"
        assert get(server, "/", at).status == 200
        arena = next_event(get(server, "/state", at), "arena")
        assert arena["editing"]["allowed"] is False
    finally:
        server.close()


def test_request_larger_than_the_most_read_is_refused_unread(served):
    server, *_ = served
    sent = http.client.HTTPConnection("127.0.0.1", server.port, TIMEOUT_S)
    sent.putrequest("PUT", "/arena")
    sent.putheader("Content-Length", str(view_server._MAX_REQUEST_BYTES + 1))
    sent.endheaders()
    assert sent.getresponse().status == 413
    sent.close()


def this_computers_other_address() -> str | None:
    """Returns an address of this computer's other than its loopback, the
    one it would reach the internet from, or `None` when it has none.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            # Sends nothing: a UDP socket only picks its own address.
            probe.connect(("192.0.2.1", 9))
        except OSError:
            return None
        address = probe.getsockname()[0]
    return None if address.startswith("127.") else address


def seem_from_another_computer(
    server: view_server.ViewServer, monkeypatch, address: str
) -> None:
    """Has `server` take each connection opened to `address` as another
    computer's, which a test has none of.
    """
    accept = server.get_request

    def get_request():
        connection, client_address = accept()
        if connection.getsockname()[0] == address:
            # An address no computer has.
            client_address = ("192.0.2.7", client_address[1])
        return connection, client_address

    monkeypatch.setattr(server, "get_request", get_request)


# invariant: edits-from-this-computer
def test_edit_from_another_computer_is_refused(tmp_path, monkeypatch):
    address = this_computers_other_address()
    if address is None:
        pytest.skip("this computer has no address but its loopback")
    simulation = mecanum.simulation(default_arena())
    server = view_server.ViewServer(
        "0.0.0.0",
        0,
        simulation,
        view_server.WarningLog(),
        default_value(),
        None,
        tmp_path,
    )
    seem_from_another_computer(server, monkeypatch, address)
    server.start()
    try:
        connection = http.client.HTTPConnection(address, server.port, TIMEOUT_S)
        connection.request("GET", "/state")
        assert (
            next_event(connection.getresponse(), "arena")["editing"]["allowed"] is False
        )

        body = {"value": default_value(), "name": "maze"}
        status, _ = edit(server, "PUT", "/arena", body, address=address)
        assert status == 403
        assert list(tmp_path.iterdir()) == []
    finally:
        server.close()


# invariant: edits-from-this-computer
def test_edit_from_this_computers_network_address_is_taken(tmp_path, monkeypatch):
    # As a browser on this computer sends it under `--host` with that
    # address.
    address = this_computers_other_address()
    if address is None:
        pytest.skip("this computer has no address but its loopback")
    # Nor is it held to other computers' limit.
    monkeypatch.setattr(view_server, "_MOST_FROM_OTHER_COMPUTERS", 0)
    server = view_server.ViewServer(
        address,
        0,
        mecanum.simulation(default_arena()),
        view_server.WarningLog(),
        default_value(),
        None,
        tmp_path,
    )
    server.start()
    try:
        connection = http.client.HTTPConnection(address, server.port, TIMEOUT_S)
        connection.request("GET", "/state")
        assert (
            next_event(connection.getresponse(), "arena")["editing"]["allowed"] is True
        )

        body = {"value": default_value(), "name": "maze"}
        status, _ = edit(server, "PUT", "/arena", body, address=address)
        assert status == 200
        assert load_arena(tmp_path / "maze.json")[1] == default_value()

        status, _ = edit(
            server,
            "POST",
            "/keep-position",
            {"keep": True},
            origin="http://example.com",
            address=address,
        )
        assert status == 403
    finally:
        server.close()


def test_connection_ended_before_its_taken_doesnt_stop_the_server(served):
    server, *_ = served
    with socket.socket() as ended:
        pass
    with pytest.raises(OSError):
        ended.getsockname()
    # Raised here, it would end the server's thread.
    server.verify_request(ended, ("192.0.2.7", 50000))


def test_connections_from_other_computers_past_the_most_are_closed(
    tmp_path, monkeypatch
):
    address = this_computers_other_address()
    if address is None:
        pytest.skip("this computer has no address but its loopback")
    monkeypatch.setattr(view_server, "_MOST_FROM_OTHER_COMPUTERS", 2)
    simulation = mecanum.simulation(default_arena())
    server = view_server.ViewServer(
        "0.0.0.0",
        0,
        simulation,
        view_server.WarningLog(),
        default_value(),
        None,
        tmp_path,
    )
    seem_from_another_computer(server, monkeypatch, address)
    server.start()
    held = [
        socket.create_connection((address, server.port), TIMEOUT_S) for _ in range(2)
    ]
    try:
        # The server takes connections in order, so this one after both.
        with socket.create_connection((address, server.port), TIMEOUT_S) as refused:
            assert refused.recv(1) == b""
        assert get(server, "/").status == 200

        held[0].sendall(b"GET / HTTP/1.0\r\n\r\n")
        while held[0].recv(65536):
            pass
        connection = http.client.HTTPConnection(address, server.port, TIMEOUT_S)
        connection.request("GET", "/")
        assert connection.getresponse().status == 200
    finally:
        for page in held:
            page.close()
        server.close()


def write_arena(folder, name: str, value) -> None:
    (folder / name).write_text(json.dumps(value), encoding="utf-8")


SMALL = {"width_cm": 100, "depth_cm": 80, "start": {"x_cm": 50, "y_cm": 40}}


def test_arena_file_in_use_is_listed_and_used_whatever_its_name(tmp_path):
    # As `ugot-sim --arena maze.txt` starts with it.
    write_arena(tmp_path, "maze.txt", SMALL)
    write_arena(tmp_path, "notes.txt", SMALL)
    arena, value = load_arena(tmp_path / "maze.txt")
    server = view_server.ViewServer(
        "127.0.0.1",
        0,
        mecanum.simulation(arena),
        view_server.WarningLog(),
        value,
        tmp_path / "maze.txt",
        tmp_path,
    )
    try:
        assert server.arena_files() == ["maze.txt"]
        assert server.use("maze.txt") == (200, {"name": "maze.txt"})
    finally:
        server.server_close()


def test_arena_files_are_listed_and_used_by_name(served, tmp_path, capsys):
    server, simulation, *_ = served
    stream = get(server, "/state")
    next_event(stream, "arena")
    write_arena(tmp_path, "small.json", SMALL)
    write_arena(tmp_path, "Line follow.json", default_value())
    # Not arenas: neither is listed, nor can be used or deleted.
    write_arena(tmp_path, "settings.json", {"theme": "dark"})
    write_arena(tmp_path, "notes.txt", default_value())

    listing = json.loads(get(server, "/arenas").read())
    assert listing == {
        "folder": str(tmp_path),
        "files": ["Line follow.json", "small.json"],
        "current": None,
    }

    status, answer = edit(server, "POST", "/arena/use", {"file": "small.json"})
    assert (status, answer) == (200, {"name": "small.json"})
    assert simulation.arena.width_cm == 100
    assert simulation.snapshot().pose.x_cm == 50
    assert next_event(stream, "arena")["file"] == {"name": "small.json", "value": SMALL}
    assert "Using the arena in" in capsys.readouterr().out

    status, answer = edit(server, "POST", "/arena/use", {"file": None})
    assert (status, answer) == (200, {"name": None})
    assert simulation.arena == default_arena()
    # In file form, so the editor shows its curves as curves.
    assert next_event(stream, "arena")["file"] == {
        "name": None,
        "value": default_arena_json(),
    }

    for file in ("settings.json", "notes.txt", "../small.json"):
        status, _ = edit(server, "POST", "/arena/use", {"file": file})
        assert status == 404


def test_arena_file_that_cant_be_used_says_why_and_changes_nothing(served, tmp_path):
    server, simulation, *_ = served
    value = default_value()
    value["obstacles"][1].update(x_cm=40, y_cm=200)
    write_arena(tmp_path, "overlap.json", value)
    blocked = default_value()
    blocked["start"] = {"x_cm": 35, "y_cm": 210}
    write_arena(tmp_path, "blocked.json", blocked)

    status, answer = edit(server, "POST", "/arena/use", {"file": "overlap.json"})
    assert status == 409
    assert "Box 1 overlaps Box 2" in answer["error"]
    status, answer = edit(server, "POST", "/arena/use", {"file": "blocked.json"})
    assert status == 409
    assert START_BLOCKED in answer["error"]
    assert simulation.arena == default_arena()
    assert server.arena_path is None


def test_arena_file_with_a_json_mistake_is_listed_and_says_where(served, tmp_path):
    server, simulation, *_ = served
    # A comma after the last thing, as typed by hand.
    text = json.dumps(SMALL)[:-1] + ', "props": [],}'
    (tmp_path / "typo.json").write_text(text, encoding="utf-8")
    (tmp_path / "other.json").write_text('{"theme": "dark",}', encoding="utf-8")

    assert json.loads(get(server, "/arenas").read())["files"] == ["typo.json"]
    status, answer = edit(server, "POST", "/arena/use", {"file": "typo.json"})
    assert status == 409
    assert "line 1, column" in answer["error"]
    assert simulation.arena == default_arena()


def test_arena_file_in_use_is_listed_whatever_it_holds_and_says_whats_wrong(
    served, tmp_path
):
    server, simulation, *_ = served
    write_arena(tmp_path, "small.json", SMALL)
    edit(server, "POST", "/arena/use", {"file": "small.json"})

    # One of the names `_looks_like_an_arena` goes by, misspelt by hand.
    misspelt = {"widht_cm" if key == "width_cm" else key: SMALL[key] for key in SMALL}
    write_arena(tmp_path, "small.json", misspelt)
    write_arena(tmp_path, "other.json", misspelt)
    assert json.loads(get(server, "/arenas").read())["files"] == ["small.json"]
    status, answer = edit(server, "POST", "/arena/use", {"file": "small.json"})
    assert status == 409
    assert '"widht_cm", which isn\'t a name it can have' in answer["error"]

    (tmp_path / "small.json").unlink()
    assert json.loads(get(server, "/arenas").read())["files"] == ["small.json"]
    status, answer = edit(server, "POST", "/arena/use", {"file": "small.json"})
    assert status == 409
    assert "can't read" in answer["error"]
    assert simulation.arena.width_cm == 100


def test_deleting_the_arena_file_in_use_goes_back_to_the_simulators_own(
    served, tmp_path
):
    server, simulation, *_ = served
    write_arena(tmp_path, "small.json", SMALL)
    write_arena(tmp_path, "other.json", SMALL)
    write_arena(tmp_path, "settings.json", {"theme": "dark"})
    edit(server, "POST", "/arena/use", {"file": "small.json"})

    status, answer = edit(server, "POST", "/arena/delete", {"file": "other.json"})
    assert (status, answer) == (200, {"name": "small.json"})
    assert simulation.arena.width_cm == 100

    status, answer = edit(server, "POST", "/arena/delete", {"file": "small.json"})
    assert (status, answer) == (200, {"name": None})
    assert simulation.arena == default_arena()
    assert server.arena_path is None

    status, _ = edit(server, "POST", "/arena/delete", {"file": "settings.json"})
    assert status == 404
    assert [file.name for file in tmp_path.iterdir()] == ["settings.json"]


# invariant: edits-from-this-computer
def test_arena_files_from_another_web_page_are_refused(served, tmp_path):
    server, *_ = served
    write_arena(tmp_path, "small.json", SMALL)
    for path in ("/arena/use", "/arena/delete"):
        status, _ = edit(
            server, "POST", path, {"file": "small.json"}, origin="http://example.com"
        )
        assert status == 403
    connection = http.client.HTTPConnection("127.0.0.1", server.port, TIMEOUT_S)
    connection.request("GET", "/arenas", headers={"Host": f"example.com:{server.port}"})
    assert connection.getresponse().status == 403
    assert (tmp_path / "small.json").exists()


def test_keep_position_is_set_and_cleared_and_every_page_told(served):
    server, *_ = served
    stream = get(server, "/state")
    assert next_event(stream, "keep-position") == {"keep": False}

    status, answer = edit(server, "POST", "/keep-position", {"keep": True})
    assert (status, answer) == (200, {"keep": True})
    assert server.keep_position.is_set()
    assert next_event(stream, "keep-position") == {"keep": True}

    edit(server, "POST", "/keep-position", {"keep": False})
    assert not server.keep_position.is_set()
    assert next_event(stream, "keep-position") == {"keep": False}

    status, _ = edit(server, "POST", "/keep-position", {"keep": "yes"})
    assert status == 400
    assert not server.keep_position.is_set()


def test_model_is_changed_where_the_robot_is_and_every_page_told(served):
    server, simulation, clock, _ = served
    simulation.drive(mecanum.motion(0, 10, 0))
    clock.now_s += 1
    simulation.stop()
    pose = simulation.snapshot().pose
    stream = get(server, "/state")
    arena = next_event(stream, "arena")
    assert (arena["models"], arena["robot"]["model"]) == (
        ["mecanum", "engineer"],
        "mecanum",
    )
    assert next_event(stream, "model") == {"model": "mecanum"}

    status, answer = edit(server, "POST", "/model", {"model": "engineer"})
    assert (status, answer) == (200, {"model": "engineer"})
    assert simulation.model == "engineer"
    # The arena isn't sent again with it.
    assert next_event_of(stream, {"arena", "model"}) == (
        "model",
        {"model": "engineer"},
    )
    assert simulation.snapshot().pose == pose

    status, _ = edit(server, "POST", "/model", {"model": "balance"})
    assert status == 400
    assert simulation.model == "engineer"


def test_model_changed_and_changed_back_is_still_sent(served):
    server, *_ = served
    stream = get(server, "/state")
    next_event(stream, "model")
    # Sooner than the stream looks again.
    server.set_model("engineer")
    server.set_model("mecanum")
    assert next_event(stream, "model") == {"model": "mecanum"}


# invariant: edits-from-this-computer
def test_model_from_another_web_page_is_refused(served):
    server, simulation, *_ = served
    status, _ = edit(
        server, "POST", "/model", {"model": "engineer"}, origin="http://example.com"
    )
    assert status == 403
    assert simulation.model == "mecanum"


# invariant: edits-from-this-computer
def test_keep_position_from_another_web_page_is_refused(served):
    server, *_ = served
    status, _ = edit(
        server, "POST", "/keep-position", {"keep": True}, origin="http://example.com"
    )
    assert status == 403
    assert not server.keep_position.is_set()


def test_the_screen_and_lights_are_sent_and_again_when_they_change(served):
    server, *_ = served
    stream = get(server, "/state")
    assert next_event(stream, "controller")["screen"]["menu"] is True

    server.controller.print_text("Hi", "#ffffff", False)
    screen = next_event(stream, "controller")["screen"]
    assert (screen["menu"], screen["lines"]) == (
        False,
        [[{"text": "Hi", "colour": "#ffffff"}]],
    )


def test_what_plays_is_sent_and_again_when_it_changes(served):
    server, *_ = served
    stream = get(server, "/state")
    assert next_event(stream, "audio") == {"playing": None}

    server.audio.play("speech", "Hello", 2.0, 1.5)
    playing = next_event(stream, "audio")["playing"]
    assert (playing["kind"], playing["name"], playing["heard_after_s"]) == (
        "speech",
        "Hello",
        pytest.approx(1.5),
    )
    assert playing["length_s"] == pytest.approx(3.5)

    server.audio.stop()
    assert next_event(stream, "audio") == {"playing": None}


def test_a_touch_brings_the_menu_back_and_every_page_is_told(served):
    server, *_ = served
    server.controller.print_text("Hi", "#ffffff", False)
    stream = get(server, "/state")
    assert next_event(stream, "controller")["screen"]["menu"] is False

    assert edit(server, "POST", "/touch-screen", {}) == (200, {})
    assert next_event(stream, "controller")["screen"]["menu"] is True


# invariant: edits-from-this-computer
def test_a_touch_from_another_web_page_is_refused(served):
    server, *_ = served
    server.controller.print_text("Hi", "#ffffff", False)
    status, _ = edit(server, "POST", "/touch-screen", {}, origin="http://example.com")
    assert status == 403
    assert server.controller.message()[1]["screen"]["menu"] is False


FORWARD = {
    "right_cm_s": 0,
    "forward_cm_s": 30,
    "left_turn_deg_s": 0,
    "arm_up_deg_s": 0,
    "arm_left_deg_s": 0,
}


def test_drive_mode_is_turned_on_and_off_and_every_page_told(served):
    server, simulation, *_ = served
    stream = get(server, "/state")
    assert next_event(stream, "drive-mode") == {"on": False}

    assert edit(server, "POST", "/drive-mode", {"on": True}) == (200, {"on": True})
    assert simulation.drive_mode
    assert next_event(stream, "drive-mode") == {"on": True}

    # As a program starting does.
    simulation.set_drive_mode(False)
    assert next_event(stream, "drive-mode") == {"on": False}

    status, _ = edit(server, "POST", "/drive-mode", {"on": "yes"})
    assert status == 400
    assert not simulation.drive_mode


def test_steering_moves_the_robot_in_drive_mode_until_not_renewed(served):
    server, simulation, clock, _ = served
    start = simulation.snapshot().pose
    assert edit(server, "POST", "/steer", FORWARD) == (200, {"on": False})
    clock.now_s += 1
    assert simulation.snapshot().pose == start

    simulation.set_drive_mode(True)
    assert edit(server, "POST", "/steer", FORWARD) == (200, {"on": True})
    clock.now_s += 10
    pose = simulation.snapshot().pose
    assert (pose.x_cm, pose.y_cm) == pytest.approx(
        (start.x_cm, start.y_cm + 30 * view_server.STEER_HOLD_S)
    )


@pytest.mark.parametrize(
    "request_",
    [
        {},
        [],
        {"right_cm_s": 0, "forward_cm_s": 30},
        FORWARD | {"forward_cm_s": "30"},
        FORWARD | {"forward_cm_s": True},
        FORWARD | {"forward_cm_s": float("nan")},
        FORWARD | {"forward_cm_s": mecanum.FASTEST_CM_S + 1},
        FORWARD | {"left_turn_deg_s": -mecanum.FASTEST_TURN_DEG_S - 1},
        {name: way for name, way in FORWARD.items() if name != "arm_up_deg_s"},
        FORWARD | {"arm_up_deg_s": mecanum.FASTEST_ARM_DEG_S + 1},
        FORWARD | {"arm_left_deg_s": -mecanum.FASTEST_ARM_DEG_S - 1},
    ],
)
def test_steering_past_what_the_robot_can_do_is_refused(served, request_):
    server, simulation, *_ = served
    simulation.set_drive_mode(True)
    status, _ = edit(server, "POST", "/steer", request_)
    assert status == 400
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL


@pytest.mark.parametrize("model", mecanum.MODELS)
def test_arm_and_clamp_are_driven_on_the_model_with_an_arm_alone(served, model):
    server, simulation, clock, _ = served
    simulation.use_model(model)
    assert edit(server, "POST", "/clamp", {}) == (200, {"on": False})
    simulation.set_drive_mode(True)
    before = simulation.snapshot()
    lower = FORWARD | {"arm_up_deg_s": -60, "arm_left_deg_s": 45.5}
    assert edit(server, "POST", "/steer", lower) == (200, {"on": True})
    assert edit(server, "POST", "/clamp", {}) == (200, {"on": True})
    clock.now_s += 10
    after = simulation.snapshot()
    has_arm = model == mecanum.ARM_MODEL
    assert (after.arm_deg != before.arm_deg) == has_arm
    assert (after.clamp_cm > 0) == has_arm


# invariant: edits-from-this-computer
def test_driving_from_another_web_page_is_refused(served):
    server, simulation, *_ = served
    origin = "http://example.com"
    status, _ = edit(server, "POST", "/drive-mode", {"on": True}, origin=origin)
    assert status == 403
    assert not simulation.drive_mode

    simulation.set_drive_mode(True)
    status, _ = edit(server, "POST", "/steer", FORWARD, origin=origin)
    assert status == 403
    simulation.use_model(mecanum.ARM_MODEL)
    status, _ = edit(server, "POST", "/clamp", {}, origin=origin)
    assert status == 403
    assert simulation.clamp_closes()
    assert simulation.snapshot().motion.wheel_rpm == WHEELS_STILL


# invariant: edits-from-this-computer
def test_only_this_servers_page_starts_the_simulation_again(served):
    server, simulation, clock, _ = served
    simulation.start_move(mecanum.motion(0, 10, 0), 5)
    clock.now_s += 5
    moved = simulation.snapshot()

    origin = "http://example.com"
    status, _ = edit(server, "POST", "/start-again", {}, origin=origin)
    assert status == 403
    assert simulation.snapshot() == moved

    assert edit(server, "POST", "/start-again", {}) == (200, {})
    again = simulation.snapshot()
    assert again.pose == simulation.arena.start != moved.pose
    assert again.start_id != moved.start_id


DRIVE_20_CM = {
    "type": "drive_for",
    "fields": {"direction": "forward", "unit": "cm"},
    "values": {"speed": 40, "amount": 20},
}
FOREVER = {"type": "forever", "fields": {}, "body": []}


def test_blocks_are_answered_with_their_python_and_not_run(served):
    server, *_ = served
    script = {"script": [DRIVE_20_CM]}
    status, answer = edit(server, "POST", "/blocks/python", script)
    assert status == 200
    assert "got.mecanum_move_speed_times(0, 40, 20, 1)" in answer["python"]
    assert server.block_runner.message()[1]["state"] == "idle"


@pytest.mark.parametrize("path", [("/blocks/python", 200), ("/blocks/run", 400)])
@pytest.mark.parametrize("body", [[], {}, {"script": "import os"}])
def test_blocks_that_cant_be_read_are_refused(served, path, body):
    server, *_ = served
    path, expected = path
    status, answer = edit(server, "POST", path, body)
    assert status == expected
    assert answer.keys() == {"error"}
    assert server.block_runner.message()[1]["state"] == "idle"


def test_blocks_from_another_web_page_are_refused(served):
    server, *_ = served
    origin = "http://example.com"
    for path in ("/blocks/python", "/blocks/run", "/blocks/stop"):
        status, _ = edit(server, "POST", path, {"script": []}, origin=origin)
        assert status == 403
    assert get(server, "/blocks/state", host="example.com").status == 403
    assert server.block_runner.message()[1]["state"] == "idle"


def project(**workspace) -> dict:
    return {"version": 1, "workspace": workspace}


def save_project(server, value, **request) -> tuple[int, dict]:
    return edit(server, "PUT", "/blocks/project", {"value": value, **request})


def open_project(server, file) -> tuple[int, dict]:
    return edit(server, "POST", "/blocks/open", {"file": file})


def test_a_block_project_is_saved_and_opened(served):
    server, *_ = served
    first, second = project(blocks={"x": 1.5}), project(variables=[{"name": "速度"}])
    assert save_project(server, first, name="my maze") == (
        200,
        {"name": "my maze.blocks"},
    )
    assert save_project(server, second, file="my maze.blocks", base=first)[0] == 200
    listed = json.loads(get(server, "/blocks/projects").read())
    assert listed == {"folder": str(server.arena_folder), "files": ["my maze.blocks"]}
    assert open_project(server, "my maze.blocks") == (
        200,
        {"name": "my maze.blocks", "value": second},
    )
    # A project isn't an arena.
    assert "my maze.blocks" not in server.arena_files()


def test_saving_a_project_keeps_whats_there(served):
    server, *_ = served
    first, second = project(blocks={"a": 1}), project(blocks={"a": 2})
    path = server.arena_folder / "maze.blocks"
    save_project(server, first, name="maze")
    status, answer = save_project(server, second, name="maze")
    assert status == 400 and "already" in answer["error"]
    status, answer = save_project(server, second, file="maze.blocks", base=second)
    assert status == 409 and "changed" in answer["error"]
    path.write_text("not JSON", encoding="utf-8")
    assert save_project(server, second, file="maze.blocks", base=first)[0] == 409
    assert path.read_text(encoding="utf-8") == "not JSON"
    # One that's gone is written again.
    path.unlink()
    assert save_project(server, second, file="maze.blocks", base=first)[0] == 200
    assert open_project(server, "maze.blocks")[1]["value"] == second


def test_projects_stay_in_the_arena_folder(served):
    server, *_ = served
    outside = server.arena_folder.parent / "outside.blocks"
    outside.write_text(json.dumps(project()), encoding="utf-8")
    names = ("../outside", "..\\outside", "", "con", "a/b", str(outside)[:-7])
    for name in names:
        assert save_project(server, project(blocks={}), name=name)[0] == 400
        assert save_project(server, project(), file=f"{name}.blocks")[0] == 400
        assert open_project(server, f"{name}.blocks")[0] == 404
    assert save_project(server, project(), name=3)[0] == 400
    for file in (None, ["x"], "arena.json"):
        assert save_project(server, project(), file=file)[0] == 400
        assert open_project(server, file)[0] == 404
    assert json.loads(outside.read_text(encoding="utf-8")) == project()
    assert server.project_files() == []


def test_only_block_projects_are_saved_and_opened(served):
    server, *_ = served
    for value in (None, [], {}, {"version": 2, "workspace": {}}, {"version": 1}):
        assert save_project(server, value, name="odd")[0] == 400
        path = server.arena_folder / "odd.blocks"
        path.write_text(json.dumps(value), encoding="utf-8")
        status, answer = open_project(server, "odd.blocks")
        assert status == 409 and "isn't a block project" in answer["error"]
        path.unlink()


def test_projects_are_only_for_this_servers_pages(served):
    server, *_ = served
    request = {"value": project(), "name": "maze", "file": "maze.blocks"}
    origin = "http://example.com"
    assert edit(server, "PUT", "/blocks/project", request, origin=origin)[0] == 403
    assert edit(server, "POST", "/blocks/open", request, origin=origin)[0] == 403
    assert get(server, "/blocks/projects", host="example.com").status == 403
    assert server.project_files() == []


def test_a_block_program_drives_the_robot(
    start_simulation, simulator_address, tmp_path
):
    simulation = start_simulation()
    server = view_server.ViewServer(
        "127.0.0.1",
        0,
        simulation,
        view_server.WarningLog(),
        default_arena_json(),
        None,
        tmp_path,
        robot_address=simulator_address,
    )
    server.start()
    try:
        stream = get(server, "/blocks/state")
        assert next_event(stream, "program")["state"] == "idle"
        start = simulation.snapshot().pose

        assert edit(server, "POST", "/blocks/run", {"script": [DRIVE_20_CM]})[0] == 200
        assert next_event(stream, "program")["state"] == "running"
        assert next_event(stream, "program") == {"state": "finished", "error": None}
        end = simulation.snapshot().pose
        forward_x, forward_y = start.forward()
        assert end.x_cm == pytest.approx(start.x_cm + 20 * forward_x, abs=0.1)
        assert end.y_cm == pytest.approx(start.y_cm + 20 * forward_y, abs=0.1)

        # Up to the wall ahead, by the distance sensor, in a function.
        approach = {
            "name": "approach",
            "body": [
                {
                    "type": "drive",
                    "fields": {"direction": "forward"},
                    "values": {"speed": 40},
                },
                {
                    "type": "wait_until",
                    "values": {
                        "test": {
                            "type": "distance_is",
                            "fields": {"sensor": "21", "sign": "less"},
                            "values": {"cm": 50},
                        }
                    },
                },
                {"type": "exit"},
            ],
        }
        call = {"type": "call", "fields": {"name": "approach"}}
        program = {"script": [call, FOREVER], "functions": [approach]}
        assert simulation.snapshot().distance_cm > 60
        assert edit(server, "POST", "/blocks/run", program)[0] == 200
        assert next_event(stream, "program")["state"] == "running"
        assert next_event(stream, "program") == {"state": "finished", "error": None}
        assert 20 < simulation.snapshot().distance_cm < 50
        assert simulation.snapshot().motion.forward_cm_s == 0

        keeps_going = {
            "type": "turn",
            "fields": {"turn": "left"},
            "values": {"speed": 90},
        }
        script = {"script": [keeps_going, FOREVER]}
        assert edit(server, "POST", "/blocks/run", script)[0] == 200
        assert next_event(stream, "program")["state"] == "running"
        deadline = time.monotonic() + 20
        while not simulation.snapshot().motion.left_turn_deg_s:
            assert time.monotonic() < deadline, "the robot never turned"
            time.sleep(0.02)
        server.controller.set_lights({"front": 0xFF0000})

        assert edit(server, "POST", "/blocks/stop", {}) == (200, {})
        assert next_event(stream, "program")["state"] == "stopped"
        assert simulation.snapshot().motion.left_turn_deg_s == 0
        colours = server.controller.message()[1]["lights"]["colours"]
        assert set(colours.values()) == {"#000000"}
        stream.close()
    finally:
        server.close()


def test_a_page_that_goes_is_no_longer_counted(served, monkeypatch):
    monkeypatch.setattr(view_server, "_STILL_THERE_S", 0.05)
    server, *_ = served
    gone = threading.Event()
    monkeypatch.setattr(server.block_runner, "page_closed", gone.set)
    stream = get(server, "/blocks/state")
    next_event(stream, "program")
    stream.close()
    assert gone.wait(TIMEOUT_S)
