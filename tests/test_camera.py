"""The robot's camera: the pictures it takes of the arena, and its
requests through the SDK.
"""

import io
from dataclasses import replace

from PIL import Image, JpegImagePlugin

from ugot_simulator import camera, mecanum
from ugot_simulator.arena import Obstacle, Pose, default_arena


def test_picture_is_the_robots_jpeg():
    arena = default_arena()
    jpeg = camera.picture(arena, arena.start, mecanum.CAMERA)
    image = Image.open(io.BytesIO(jpeg))
    assert image.format == "JPEG"
    assert image.size == (camera.WIDTH_PX, camera.HEIGHT_PX)
    assert image.mode == "RGB"
    # 4:2:2, as the robot's.
    assert JpegImagePlugin.get_sampling(image) == 1


def test_picture_shows_the_mat_below_and_the_wall_ahead():
    arena = default_arena()
    # Facing the far wall, with nothing between.
    image = camera.draw(arena, arena.start, mecanum.CAMERA)
    above_wall, wall, mat = (image.getpixel((300, y)) for y in (20, 220, 470))
    assert above_wall != wall != mat
    # The mat is pale, and the wall a darker blue-grey.
    assert min(mat) > 200
    assert max(wall) < 200 and wall[2] > wall[0]


def test_box_is_drawn_over_a_box_it_hides():
    # A box whose nearest point is farther from the lens than another
    # box's still hides part of it: drawn nearest last, the other would
    # cover it. A long, thin, tall box, and beyond it a short wide box,
    # whose top shows where the tall box doesn't hide it.
    tall = Obstacle(x_cm=61, y_cm=104, width_cm=2, depth_cm=92, height_cm=30)
    short = Obstacle(x_cm=66.25, y_cm=60, width_cm=7.5, depth_cm=20, height_cm=5)
    # The lens at (50, 50), facing up and right, at 45°.
    lens = mecanum.CAMERA.ahead_cm * 0.5**0.5
    pose = Pose(50 - lens, 50 - lens, -45)
    # Where a line of sight 5° left of the middle, past the tall box,
    # would reach the short box's top.
    pixel = (280, 276)

    def seen(*obstacles: Obstacle):
        arena = replace(default_arena(), obstacles=obstacles)
        return camera.draw(arena, pose, mecanum.CAMERA).getpixel(pixel)

    assert seen(tall) != seen(short)
    assert seen(tall, short) == seen(tall)
    assert seen(short, tall) == seen(tall)


def test_camera_is_read_once_it_is_opened(got, caplog):
    # As on the robot (docs/robot-behaviour.md › Camera).
    assert got.read_camera_data() is None

    got.open_camera()
    image = Image.open(io.BytesIO(got.read_camera_data()))
    assert image.size == (camera.WIDTH_PX, camera.HEIGHT_PX)
    assert not caplog.records
