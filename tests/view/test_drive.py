"""Drive mode and Start again in the view's page."""

import math
import time

import pytest
from playwright.sync_api import Page, expect

from ugot_simulator import mecanum, view_server
from ugot_simulator.simulation import STOPPED, Motion, Simulation

from .helpers import (
    _TWO_FRAMES,
    TIMEOUT_S,
    readings,
)

pytestmark = pytest.mark.serial


# Driving from the keyboard (ADR-0047). The simulation's clock stands
# still, so a motion steered once is kept until another.


def wait_for_motion(simulation: Simulation, expected: Motion) -> None:
    deadline = time.monotonic() + TIMEOUT_S
    while (motion := simulation.snapshot().motion) != expected:
        assert time.monotonic() < deadline, f"still {motion}, not {expected}"
        time.sleep(0.02)


def steering_sent(page: Page) -> list[str]:
    """Returns the list the page's requests to steer or clamp go in, from
    now on.
    """
    sent: list[str] = []
    page.on(
        "request",
        lambda request: (
            request.url.endswith(("/steer", "/clamp")) and sent.append(request.url)
        ),
    )
    return sent


def start_driving(page: Page) -> None:
    page.locator("#drive").click()
    expect(page.locator("#drive-bar")).to_be_visible()


def test_keys_drive_the_robot_only_in_drive_mode(page: Page, served):
    _, simulation, *_ = served
    expect(page.locator("#drive")).to_be_visible()
    expect(page.locator("#drive-bar")).to_be_hidden()
    # The simulator would ignore it.
    steered = steering_sent(page)
    page.keyboard.press("w")
    start_driving(page)
    assert steered == []

    page.keyboard.down("w")
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))
    expect(page.locator('[data-key="KeyW"]')).to_contain_class("held")
    expect(page.locator("#move-left")).to_have_text("Driven from the keyboard.")
    # No faster on a diagonal, and turning as it goes.
    page.keyboard.down("d")
    page.keyboard.down("q")
    diagonal = 30 / math.hypot(1, 1)
    wait_for_motion(simulation, mecanum.motion(diagonal, diagonal, 90))
    for key in "dqw":
        page.keyboard.up(key)
    wait_for_motion(simulation, STOPPED)

    page.locator("#drive-stop").click()
    expect(page.locator("#drive-bar")).to_be_hidden()
    assert not simulation.drive_mode


def test_held_keys_steer_again_while_held(page: Page, served):
    _, simulation, clock, _ = served
    start_driving(page)
    page.keyboard.down("w")
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))
    # Past what one request keeps the robot going for.
    clock.now_s += view_server.STEER_HOLD_S * 2
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))
    page.keyboard.up("w")
    wait_for_motion(simulation, STOPPED)


def test_fastest_speed_is_one_the_simulator_takes(page: Page, served):
    _, simulation, *_ = served
    start_driving(page)
    speed = page.locator("#drive-speed")
    expect(speed).to_have_attribute("max", str(mecanum.FASTEST_CM_S))
    # Keeps the focus, which the keys drive past.
    speed.press("End")
    page.keyboard.down("s")
    page.keyboard.down("e")
    wait_for_motion(simulation, mecanum.motion(0, -mecanum.FASTEST_CM_S, -240))


def test_controls_used_with_the_mouse_arent_outlined_while_driving(page: Page, served):
    _, simulation, *_ = served
    start_driving(page)
    speed = page.locator("#drive-speed")
    box = speed.bounding_box()
    middle_y = box["y"] + box["height"] / 2
    page.mouse.move(box["x"] + box["width"] / 3, middle_y)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"] + 5, middle_y, steps=3)
    page.mouse.up()
    page.keyboard.down("w")
    wait_for_motion(simulation, mecanum.motion(0, mecanum.FASTEST_CM_S, 0))
    expect(page.locator(":focus-visible")).to_have_count(0)

    # From the keyboard, its outline says where the focus is.
    speed.press("ArrowLeft")
    expect(page.locator("#drive-speed:focus-visible")).to_have_count(1)


def test_losing_the_focus_or_a_shortcut_lets_go_of_the_keys(page: Page, served):
    _, simulation, *_ = served
    start_driving(page)
    for let_go in (
        lambda: page.evaluate("window.dispatchEvent(new Event('blur'))"),
        lambda: page.keyboard.press("Control"),
    ):
        page.keyboard.down("w")
        wait_for_motion(simulation, mecanum.motion(0, 30, 0))
        let_go()
        wait_for_motion(simulation, STOPPED)
        page.keyboard.up("w")


def test_drive_keys_dont_choose_from_a_list_with_the_focus(page: Page, served):
    _, simulation, *_ = served
    start_driving(page)
    models = page.locator("#robot-model")
    models.focus()
    # The first letter of Engineer.
    page.keyboard.down("e")
    wait_for_motion(simulation, mecanum.motion(0, 0, -90))
    expect(models).to_have_value("mecanum")


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_keys_move_the_engineers_arm(page: Page, served):
    _, simulation, clock, _ = served
    start_driving(page)
    steps = {
        "k": lambda now, was: now.joint2 < was.joint2,
        "i": lambda now, was: now.joint2 > was.joint2,
        "j": lambda now, was: now.joint1 > was.joint1,
        "l": lambda now, was: now.joint1 < was.joint1,
    }
    for key, moved in steps.items():
        was = simulation.snapshot().arm_deg
        with page.expect_response("**/steer"):
            page.keyboard.down(key)
        expect(page.locator(f'[data-key="Key{key.upper()}"]')).to_contain_class("held")
        clock.now_s += view_server.STEER_HOLD_S / 2
        now = simulation.snapshot().arm_deg
        assert moved(now, was), f"{key}: from {was} to {now}"
        with page.expect_response("**/steer"):
            page.keyboard.up(key)
        expect(page.locator(".held")).to_have_count(0)


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_arm_moves_at_its_own_sliders_speed(page: Page, served):
    _, simulation, clock, _ = served
    start_driving(page)
    speed = page.locator("#arm-speed")
    expect(speed).to_have_attribute("max", str(mecanum.FASTEST_ARM_DEG_S))
    # The simulator takes its fastest, and its slowest.
    for end in ("max", "min"):
        speed.press("End" if end == "max" else "Home")
        deg_s = int(speed.get_attribute(end))
        expect(page.locator("#arm-speed-shown")).to_have_text(f"{deg_s}°/s")
        before = simulation.snapshot().arm_deg.joint2
        with page.expect_response("**/steer") as answer:
            page.keyboard.down("k")
        assert answer.value.ok
        clock.now_s += 0.1
        lowered = before - simulation.snapshot().arm_deg.joint2
        assert lowered == pytest.approx(deg_s * 0.1)
        with page.expect_response("**/steer"):
            page.keyboard.up("k")
        expect(page.locator(".held")).to_have_count(0)


@pytest.mark.parametrize("served", ["engineer"], indirect=True)
def test_space_switches_the_clamp_once_a_press_and_presses_no_button(
    page: Page, served
):
    _, simulation, *_ = served
    start_driving(page)
    page.locator("#drive-stop").focus()
    for closes in (False, True):
        with page.expect_response("**/clamp"):
            page.keyboard.down(" ")
        # Held, a key is pressed again and again.
        page.keyboard.down(" ")
        page.keyboard.up(" ")
        page.evaluate(_TWO_FRAMES)
        assert simulation.clamp_closes() == closes
    assert simulation.drive_mode
    expect(page.locator("#drive-bar")).to_be_visible()


def test_arm_keys_come_and_go_with_the_engineer(page: Page, served):
    server, simulation, *_ = served
    start_driving(page)
    arm_controls = page.locator("#arm-controls")
    expect(arm_controls).to_be_hidden()
    steered = steering_sent(page)
    page.keyboard.press("k")
    page.keyboard.press(" ")
    page.evaluate(_TWO_FRAMES)
    assert steered == []

    server.set_model("engineer")
    expect(arm_controls).to_be_visible()
    page.keyboard.down("w")
    page.keyboard.down("k")
    expect(page.locator(".held")).to_have_count(2)
    # Let go of the arm's key alone.
    server.set_model("mecanum")
    expect(arm_controls).to_be_hidden()
    expect(page.locator(".held")).to_have_count(1)
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))


@pytest.mark.parametrize("button", ["#edit-arena", "#open-garage"])
def test_leaving_the_arena_turns_drive_mode_off_and_hides_its_buttons(
    page: Page, served, button
):
    _, simulation, *_ = served
    start_driving(page)
    page.locator(button).click()
    expect(page.locator("#drive-bar")).to_be_hidden()
    expect(page.locator("#drive")).to_be_hidden()
    expect(page.locator("#start-again")).to_be_hidden()
    deadline = time.monotonic() + TIMEOUT_S
    while simulation.drive_mode:
        assert time.monotonic() < deadline, "drive mode is still on"
        time.sleep(0.02)

    # As another page driving: this one's keys are its editor's or garage's.
    steered = steering_sent(page)
    simulation.set_drive_mode(True)
    page.wait_for_function("window.driveModeSent", timeout=TIMEOUT_S * 1000)
    page.keyboard.press("w")
    page.evaluate(_TWO_FRAMES)
    assert steered == []


def test_start_again_puts_the_robot_back_and_leaves_drive_mode_on(page: Page, served):
    _, simulation, clock, _ = served
    start = simulation.snapshot()
    simulation.start_move(mecanum.motion(0, 10, 0), 5)
    clock.now_s += 5
    start_driving(page)
    # The default arena's too, which has no file to read again.
    page.locator("#start-again").click()
    deadline = time.monotonic() + TIMEOUT_S
    while (again := simulation.snapshot()).start_id == start.start_id:
        assert time.monotonic() < deadline, "the simulation hasn't started again"
        time.sleep(0.02)
    assert again.pose == start.pose
    expect(page.locator("#position")).to_have_text(readings(start)["#position"])

    page.keyboard.down("w")
    wait_for_motion(simulation, mecanum.motion(0, 30, 0))
    expect(page.locator(":focus-visible")).to_have_count(0)


def test_page_on_another_computer_only_says_the_robot_is_driven(
    open_page, served, monkeypatch
):
    _, simulation, *_ = served
    monkeypatch.setattr(view_server._Handler, "_from_this_computer", lambda _: False)
    # 403 on `/arenas` logs a browser error; ignore that expected error while
    # still failing on uncaught exceptions.
    page = open_page(ignore_console_errors=True)
    expect(page.locator("#connection")).to_contain_class("connected")
    expect(page.locator("#edit-arena")).to_be_disabled()
    expect(page.locator("#robot-model")).to_be_disabled()
    expect(page.locator("#keep-position")).to_be_disabled()
    expect(page.locator("#screen")).not_to_contain_class("touchable")
    expect(page.locator("#arena-files")).to_be_hidden()

    simulation.set_drive_mode(True)
    expect(page.locator("#drive-watching")).to_be_visible()
    expect(page.locator("#drive-controls")).to_be_hidden()
    expect(page.locator("#drive")).to_be_hidden()
    expect(page.locator("#start-again")).to_be_hidden()

    steered = steering_sent(page)
    page.keyboard.press("w")
    page.evaluate(_TWO_FRAMES)
    assert steered == []
    assert simulation.snapshot().motion == STOPPED
