"""The robot's camera: the pictures it takes of the arena, where props,
tracks, tags, faces, hands, text and bodies show in them, and its requests
through the SDK.
"""

import io
from dataclasses import replace

import pytest
from PIL import Image, ImageChops, JpegImagePlugin

from ugot_simulator import camera, card_pictures, mecanum
from ugot_simulator.arena import (
    GESTURES,
    POSTURES,
    Arena,
    Body,
    Card,
    Face,
    Hand,
    Obstacle,
    Pose,
    Prop,
    Tag,
    Text,
    Track,
)
from ugot_simulator.arena_file import default_arena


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
    arena = replace(default_arena(), tracks=(), cards=())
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


def test_card_touching_a_wall_shows_from_the_side():
    # The wall's upper side is at 256 cm and so is the card's back, but
    # worked out with floats, the card's back comes out inside the wall.
    # From the side, the wall's nearest point is nearer than the card's.
    wall = Obstacle(x_cm=150, y_cm=255, width_cm=200, depth_cm=2, height_cm=15)
    card = Card(150, 256.15, 0, Tag(0, 10))
    assert card.y_cm - card.footprint().depth_cm / 2 < 256
    pose = Pose(80, 330, 225)
    arena = Arena(300, 400, 15, (wall,), pose, cards=(card,))
    assert arena.problems() == []

    middle = camera.where_shown(
        pose, mecanum.CAMERA, card.face_point(0, card.height_cm() / 2)
    )
    pixel = tuple(round(c) for c in middle)
    drawn = camera.draw(arena, pose, mecanum.CAMERA).getpixel(pixel)
    without_wall = replace(arena, obstacles=())
    assert drawn == camera.draw(without_wall, pose, mecanum.CAMERA).getpixel(pixel)


def test_box_out_of_the_picture_doesnt_change_it():
    # Four boxes round the lens, each able to hide the next, so no order
    # suits them all: a low kerb ahead, a wall behind the card the lens
    # looks at, a wall beside the robot and one behind it.
    kerb = Obstacle(x_cm=84, y_cm=119.5, width_cm=88, depth_cm=3, height_cm=1)
    beyond = Obstacle(x_cm=136.5, y_cm=135, width_cm=3, depth_cm=130, height_cm=30)
    beside = Obstacle(x_cm=116, y_cm=63.5, width_cm=88, depth_cm=3, height_cm=30)
    behind = Obstacle(x_cm=67.5, y_cm=77.5, width_cm=3, depth_cm=75, height_cm=30)
    card = Card(130.15, 140, 90, Tag(3, 20))
    # The lens at (100, 100), looking at the card's middle.
    pose = Pose(93.4, 91.2, -36.87)
    arena = Arena(240, 240, 15, (kerb, beyond, beside, behind), pose, cards=(card,))
    assert arena.problems() == []

    whole = camera.draw(arena, pose, mecanum.CAMERA)
    in_view = replace(arena, obstacles=(kerb, beyond, beside))
    without = camera.draw(in_view, pose, mecanum.CAMERA)
    assert ImageChops.difference(whole, without).getbbox() is None
    # The tag's middle, black, rather than the wall beyond drawn over it.
    middle = camera.where_shown(
        pose, mecanum.CAMERA, card.face_point(0, card.height_cm() / 2)
    )
    assert max(whole.getpixel(tuple(round(c) for c in middle))) < 50


def test_box_that_ends_a_pixels_part_past_the_pictures_edge_is_drawn_there():
    # Its side falls a fifth of a pixel left of the picture, and is
    # drawn in the pixels it rounds to: the picture's first column.
    box = Obstacle(x_cm=80, y_cm=95, width_cm=3, depth_cm=60, height_cm=1)
    pose = Pose(140.42886, 75.8125, 19.70614)
    empty = Arena(240, 240, 15, (), pose)
    without = camera.draw(empty, pose, mecanum.CAMERA)
    with_box = camera.draw(replace(empty, obstacles=(box,)), pose, mecanum.CAMERA)
    assert with_box.getpixel((0, 281)) != without.getpixel((0, 281))
    assert with_box.getpixel((1, 281)) == without.getpixel((1, 281))


# A robot at the bottom of the default arena, facing up it, its camera's
# lens at `LENS_Y_CM`, with nothing ahead but what a test puts there.
POSE = Pose(120, 40, 0)
LENS_Y_CM = POSE.y_cm + mecanum.CAMERA.ahead_cm


def seen(*things: Obstacle | Prop) -> list[tuple[int, int, int, int]]:
    """Returns the boxes of the props among `things` that show from `POSE`."""
    arena = replace(
        default_arena(),
        obstacles=tuple(t for t in things if isinstance(t, Obstacle)),
        props=tuple(t for t in things if isinstance(t, Prop)),
    )
    return [item.box for item in camera.seen_props(arena, POSE, mecanum.CAMERA)]


def test_prop_is_drawn_in_its_colour():
    ball = Prop("ball", "red", 120, LENS_Y_CM + 30, 4)
    arena = replace(default_arena(), obstacles=(), props=(ball,))
    [(left, top, width, height)] = seen(ball)
    middle = (left + width // 2, top + height // 2)
    red, green, blue = camera.draw(arena, POSE, mecanum.CAMERA).getpixel(middle)
    assert red > 200 and green < 100 and blue < 100


def test_prop_behind_a_box_shows_only_past_it():
    ball = Prop("ball", "red", 120, LENS_Y_CM + 60, 4)
    [(left, top, width, height)] = seen(ball)
    # A box in front, covering the ball's left half.
    box = Obstacle(117.5, LENS_Y_CM + 30, 5, 2, 10)
    [(left_past, top_past, width_past, height_past)] = seen(ball, box)
    assert left_past + width_past == left + width
    assert width_past == pytest.approx(width / 2, abs=2)
    assert top_past == top
    assert height_past == pytest.approx(height, abs=1)
    # Moved to cover all of it.
    assert seen(ball, replace(box, x_cm=120)) == []


def test_prop_partly_out_of_the_picture_shows_to_its_edge():
    # How far left of the line ahead the picture's left edge is, 30 cm
    # ahead of the lens.
    edge_cm = 30 * (camera.WIDTH_PX / 2) / camera.FOCAL_PX
    ball = Prop("ball", "red", 120 - edge_cm, LENS_Y_CM + 30, 4)
    [(left, _, width, height)] = seen(ball)
    assert left == 0
    # Its right half: so far off the middle, it shows wider than half
    # its height, and narrower than all of it.
    assert height / 2 < width < height


# The robot's answers in docs/robot-behaviour.md › Colour recognition,
# for the props it was tested with, straight ahead, by distance from the
# camera's face to their nearest side: each a prop, the height in the
# picture of its boxes' centre, and their least and greatest sizes, in
# pixels.
ROBOT_BOXES = [
    (Prop("ball", "red", 120, LENS_Y_CM + 30 + 2, 4), 303, (60, 71), (60, 71)),
    (Prop("ball", "red", 120, LENS_Y_CM + 60 + 2, 4), 260, (40, 41), (37, 40)),
    (Prop("ball", "red", 120, LENS_Y_CM + 100 + 2, 4), 247, (24, 27), (24, 26)),
    (Prop("cube", "red", 120, LENS_Y_CM + 30 + 1.5, 3), 312, (54, 56), (57, 59)),
]
# How far the centres may differ, in pixels; and how much larger than
# the simulator's the robot's boxes may be, past the object.
CENTRE_PX = 6
ROBOT_MARGIN_PX = 14


@pytest.mark.parametrize(
    ("prop", "centre_y", "widths", "heights"),
    ROBOT_BOXES,
    ids=["ball 30 cm", "ball 60 cm", "ball 1 m", "cube 30 cm"],
)
def test_prop_shows_where_the_robots_did(prop, centre_y, widths, heights):
    """Guards the camera's place and calibration against the robot's
    answers. Across, the robot's boxes are off by where the props were
    placed, so only their height in the picture and their size count.
    """
    [(_, top, width, height)] = seen(prop)
    assert top + height / 2 == pytest.approx(centre_y, abs=CENTRE_PX)
    for size, robots in ((width, widths), (height, heights)):
        assert size <= min(robots) and max(robots) <= size + ROBOT_MARGIN_PX


def test_track_is_drawn_dark_on_the_mat():
    # The default arena's start is on a track, facing along it.
    arena = default_arena()
    image = camera.draw(arena, arena.start, mecanum.CAMERA)
    track, mat = image.getpixel((320, 470)), image.getpixel((100, 470))
    assert max(track) < 60 and min(mat) > 200


def test_track_shows_only_where_nothing_hides_it():
    pose = Pose(120, 40, 0)
    track = Track(((120, 50), (120, 150)))
    # Low, so the track shows beyond it.
    box = Obstacle(120, 75, 10, 4, 2)
    arena = replace(default_arena(), obstacles=(box,), props=(), tracks=(track,))
    shown = camera.seen_tracks(arena, pose, mecanum.CAMERA, 1)
    # Down the middle of the picture: the track, the box, then the track.
    column = [shown.getpixel((320, y)) for y in range(camera.HEIGHT_PX)]
    runs = [value for i, value in enumerate(column) if i == 0 or value != column[i - 1]]
    assert runs == [0, 255, 0, 255]


class FakeTime:
    """A clock and a sleep for `camera.Pace`, which take no real time."""

    def __init__(self) -> None:
        self.now_s = 100.0
        self.slept_s: list[float] = []

    def clock(self) -> float:
        return self.now_s

    def sleep(self, seconds: float) -> None:
        self.slept_s.append(seconds)
        self.now_s += seconds


@pytest.mark.parametrize(
    ("paced", "took_s", "slept_s"),
    [
        # What's left of its time once the answer was worked out.
        (True, 0.03, [pytest.approx(0.07)]),
        # Worked out after its time had passed: at once.
        (True, 0.15, []),
        (False, 0.03, []),
    ],
    ids=["paced", "late", "unpaced"],
)
def test_answer_goes_out_its_time_after_its_request(paced, took_s, slept_s):
    fake = FakeTime()
    pace = camera.Pace(paced, fake.clock, fake.sleep)
    came_s = pace.now()
    fake.now_s += took_s
    pace.answer(came_s, 0.1)
    assert fake.slept_s == slept_s


def test_camera_is_read_once_it_is_opened(got, caplog):
    # As on the robot (docs/robot-behaviour.md › Pictures).
    assert got.read_camera_data() is None

    got.open_camera()
    image = Image.open(io.BytesIO(got.read_camera_data()))
    assert image.size == (camera.WIDTH_PX, camera.HEIGHT_PX)
    assert not caplog.records


def test_camera_left_open_is_read_until_closed(robot, connect_sdk):
    # As on the robot (docs/robot-behaviour.md › Pictures): a program
    # killed before the SDK's cleanup leaves the camera open. Not
    # `open_camera()`, which sleeps; `test_camera_is_read_once_it_is_opened`
    # checks it.
    killed = connect_sdk()
    client_id = killed.VISION.openCamera()
    got = connect_sdk()
    assert got.read_camera_data() is not None

    got.VISION.closeCamera(client_id)
    assert got.read_camera_data() is None


def test_face_card_reaching_behind_the_lens_is_drawn_without_its_picture():
    # Along the robot's right side, facing it, from behind the lens at
    # (100, 100) to where the picture's right side takes it in: its
    # picture can't be placed, so its white shows.
    card = Card(110.65, 106.6, 90, Face("A", "calm", "none", 12))
    arena = replace(default_arena(), obstacles=(), props=(), cards=(card,))
    without = replace(arena, cards=())
    pose = Pose(100, 100 - mecanum.CAMERA.ahead_cm, 0)
    assert camera.draw(arena, pose, mecanum.CAMERA) != camera.draw(
        without, pose, mecanum.CAMERA
    )


@pytest.mark.parametrize(
    ("pose", "facing_deg", "card_x_cm", "card_y_cm"),
    [(Pose(100, 50, 0), 180, 100, 80), (Pose(100, 50, 90), 270, 70, 50)],
    ids=["facing down", "facing right"],
)
def test_face_card_shows_its_picture_upright_where_it_stands(
    pose, facing_deg, card_x_cm, card_y_cm
):
    # Person C, as `card_pictures` draws them: yellow hair above, skin in
    # the middle, a green shirt below.
    card = Card(card_x_cm, card_y_cm, facing_deg, Face("C", "calm", "none", 10))
    arena = replace(default_arena(), obstacles=(), props=(), tracks=(), cards=(card,))
    image = camera.draw(arena, pose, mecanum.CAMERA)

    def colour(across: float, down: float) -> tuple[int, int, int]:
        # `across` and `down` are shares of the card's face from its top
        # left, as seen from in front.
        point = card.face_point(
            (across - 0.5) * card.width_cm(), (1 - down) * card.height_cm()
        )
        x, y = camera.where_shown(pose, mecanum.CAMERA, point)
        return image.getpixel((round(x), round(y)))

    hair, skin, shirt = colour(0.5, 0.17), colour(0.5, 0.5), colour(0.5, 0.97)
    assert min(hair[:2]) > 1.6 * hair[2]
    assert skin[0] > skin[1] > skin[2] and skin[1] < 1.6 * skin[2]
    assert shirt[1] > 1.4 * max(shirt[0], shirt[2])
    assert camera.seen_tags(arena, pose, mecanum.CAMERA) == []


@pytest.mark.parametrize(
    ("pose", "card"),
    [
        # Facing up the arena, and a card facing back down it.
        (Pose(100, 50, 0), Card(100, 100, 180, Tag(3, 4))),
        # Facing left, and a card facing right.
        (Pose(100, 50, 90), Card(50, 50, 270, Tag(7, 4))),
    ],
    ids=["facing down", "facing right"],
)
def test_card_shows_its_tags_cells_as_seen_from_in_front(pose, card):
    arena = replace(default_arena(), obstacles=(), props=(), tracks=(), cards=(card,))
    image = camera.draw(arena, pose, mecanum.CAMERA).convert("L")
    corners = [
        camera.where_shown(pose, mecanum.CAMERA, c) for c in camera.tag_square(card)
    ]
    (left, top), _, (right, bottom), _ = corners
    cells = len(card.picture.cells())

    def cell(row: int, column: int) -> str:
        x = left + (column + 0.5) * (right - left) / cells
        y = top + (row + 0.5) * (bottom - top) / cells
        return "#" if image.getpixel((round(x), round(y))) < 128 else "."

    shown = tuple(
        "".join(cell(row, column) for column in range(cells)) for row in range(cells)
    )
    assert shown == card.picture.cells()
    assert camera.seen_tags(arena, pose, mecanum.CAMERA) == [card]


def test_hand_card_shows_its_picture_where_it_stands():
    # An open hand, 45 cm ahead of the lens, facing it.
    pose = Pose(100, 50, 0)
    card = Card(100, 50 + mecanum.CAMERA.ahead_cm + 45, 180, Hand("palm"))
    arena = replace(default_arena(), obstacles=(), props=(), tracks=(), cards=(card,))
    image = camera.draw(arena, pose, mecanum.CAMERA)
    [keypoints] = camera.hand_keypoints(card)

    def colour(point: tuple[float, float, float]) -> tuple[int, int, int]:
        x, y = camera.where_shown(pose, mecanum.CAMERA, point)
        return image.getpixel((round(x), round(y)))

    # Skin at its middle finger's middle joint and off-centre thumb tip,
    # and the card's white above the hand and opposite the thumb (not mirrored).
    thumb = keypoints[4]
    opposite_thumb = (2 * card.x_cm - thumb[0], thumb[1], thumb[2])
    skin = colour(keypoints[10])
    thumb_skin = colour(thumb)
    above = colour(card.face_point(0, card.height_cm()))
    beside = colour(opposite_thumb)
    assert skin[0] > skin[1] > skin[2]
    assert thumb_skin[0] > thumb_skin[1] > thumb_skin[2]
    assert min(above) > 200
    assert min(beside) > 200
    assert camera.seen_hands(arena, pose, mecanum.CAMERA) == [card]
    assert camera.seen_faces(arena, pose, mecanum.CAMERA) == []


@pytest.mark.parametrize(
    ("person", "emotion", "mask"),
    [
        ("B", "calm", "worn"),
        ("A", "surprised", "none"),
        ("D", "angry", "under the nose"),
    ],
)
def test_face_pictures_draw_each_person_emotion_and_mask(person, emotion, mask):
    picture = card_pictures.picture(Face(person, emotion, mask, 10))
    assert picture.size == (card_pictures.PICTURE_PX, card_pictures.PICTURE_PX)
    assert picture.mode == "RGB"


@pytest.mark.parametrize("gesture", GESTURES)
def test_hands_key_points_are_on_the_drawn_hands_in_their_box(gesture):
    """ADR-0032: key points from where the drawing puts them; the box
    round all of them, as the robot's.
    """
    picture = card_pictures.picture(Hand(gesture))
    left, top, right, bottom = card_pictures.hand_box(gesture)
    hands = card_pictures.hand_keypoints(gesture)
    assert [len(hand) for hand in hands] == [21] * (2 if gesture == "heart_two" else 1)
    for hand in hands:
        for across, down in hand:
            assert left <= across <= right
            assert top <= down <= bottom
            pixel = picture.getpixel(
                (
                    int(across * card_pictures.PICTURE_PX),
                    int(down * card_pictures.PICTURE_PX),
                )
            )
            assert pixel != (255, 255, 255)


@pytest.mark.parametrize("posture", POSTURES)
def test_bodys_joints_are_on_the_drawn_person(posture):
    """ADR-0039: the points are where the drawing puts them."""
    picture = card_pictures.picture(Body(posture, 30))
    joints = card_pictures.body_joints(posture)
    assert len(joints) == 18
    for across, down in joints:
        pixel = picture.getpixel(
            (int(across * picture.width), int(down * picture.height))
        )
        assert pixel != (255, 255, 255)


def test_body_card_counts_the_joints_that_show():
    pose = Pose(100, 50, 0)
    lens_y_cm = 50 + mecanum.CAMERA.ahead_cm
    card = Card(100, lens_y_cm + 80, 180, Body("standing", 30))
    alone = replace(default_arena(), obstacles=(), props=(), tracks=(), cards=(card,))
    without = replace(alone, cards=())
    assert camera.draw(alone, pose, mecanum.CAMERA) != camera.draw(
        without, pose, mecanum.CAMERA
    )
    assert camera.seen_bodies(alone, pose, mecanum.CAMERA) == [(card, 18)]
    # A box in front of its knees and ankles.
    hidden = replace(alone, obstacles=(Obstacle(100, lens_y_cm + 60, 30, 2, 9.5),))
    assert camera.seen_bodies(hidden, pose, mecanum.CAMERA) == [(card, 14)]
    away = replace(alone, cards=(replace(card, facing_deg=0),))
    assert camera.seen_bodies(away, pose, mecanum.CAMERA) == []


def test_text_card_shows_its_text_where_it_stands():
    # Two lines, 30 cm ahead of the lens, facing it.
    pose = Pose(100, 50, 0)
    text = Text(("HI", "LO"), 2)
    card = Card(100, 50 + mecanum.CAMERA.ahead_cm + 30, 180, text)
    arena = replace(default_arena(), obstacles=(), props=(), tracks=(), cards=(card,))
    image = camera.draw(arena, pose, mecanum.CAMERA).convert("L")
    corners = camera.text_box(card)

    def darkest(capitals: list[tuple[float, float, float]]) -> int:
        points = [camera.where_shown(pose, mecanum.CAMERA, c) for c in capitals]
        xs, ys = [round(x) for x, _ in points], [round(y) for _, y in points]
        return image.crop((min(xs), min(ys), max(xs), max(ys))).getextrema()[0]

    # Ink in each line's capitals; the card's white round the text.
    assert all(darkest(line) < 100 for line in camera.text_capitals(card))
    left, top = camera.where_shown(pose, mecanum.CAMERA, corners[0])
    assert image.getpixel((round(left) - 3, round(top) - 3)) > 200
    assert camera.seen_texts(arena, pose, mecanum.CAMERA) == [card]
    assert camera.seen_hands(arena, pose, mecanum.CAMERA) == []


@pytest.mark.parametrize("lines", [("Start",), ("Turn left", "at the", "GATE 3")])
def test_text_cards_picture_is_its_cards_shape(lines):
    picture = card_pictures.picture(Text(lines, 1))
    width_cm, height_cm = Text(lines, 1).card_cm()
    assert picture.width / picture.height == pytest.approx(
        width_cm / height_cm, rel=0.01
    )
