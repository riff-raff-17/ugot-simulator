import logging
from importlib.metadata import version

import pytest
from ugot import ugot

from ugot_simulator import fake_robot, mecanum
from ugot_simulator.arena import default_arena
from ugot_simulator.simulation import Simulation


@pytest.fixture
def robot():
    simulation = Simulation(
        default_arena(),
        mecanum.OUTLINE_CM,
        mecanum.motion_from_wheels,
        distance_sensor=mecanum.DISTANCE_SENSOR,
    )
    simulation.start()
    server = fake_robot.serve("127.0.0.1", simulation)
    yield server
    server.stop(grace=None).wait()
    simulation.close()


@pytest.fixture
def got(robot):
    got = ugot.UGOT()
    got.initialize("127.0.0.1")
    return got


def warnings(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_answers_model_and_language_as_the_robot(got):
    assert got.DEVICE.getDeviceModel() == "mecanum"
    language = got.DEVICE.getLanguage()
    assert (language.code, language.lang) == (0, "Global")


def test_unmodelled_request_warns_once_naming_it(got, caplog):
    got.turn_servo_speed(7, 30)
    got.turn_servo_speed(7, 30)

    [warning] = [w for w in warnings(caplog) if "setServoRotateBySpeed" in w]
    assert 'deviceId: "7"' in warning


def test_stream_ends_with_no_messages(got, caplog):
    assert got.knn_train("m", ["a"]) is None
    assert any("trainAndSave" in w for w in warnings(caplog))


def test_warns_about_an_untested_ugot(monkeypatch):
    monkeypatch.setattr(fake_robot, "TESTED_UGOT_VERSIONS", ("0.0.1",))
    assert f"ugot {version('ugot')} hasn't been tested" in (
        fake_robot.ugot_version_warning() or ""
    )


def test_tested_ugot_gets_no_warning(monkeypatch):
    monkeypatch.setattr(fake_robot, "TESTED_UGOT_VERSIONS", (version("ugot"),))
    assert fake_robot.ugot_version_warning() is None
