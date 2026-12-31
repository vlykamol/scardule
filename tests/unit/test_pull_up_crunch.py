"""Tests for the pull-up and crunch files, with stick figures doing them well and badly."""

import math
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import create_exercise
from activity_intelligence.pose.mediapipe_estimator import MediaPipePoseEstimator

FRAME = timedelta(seconds=1 / 20)
BAR = 0.1


class Person:
    """Feeds an exercise one figure per frame at 20 frames per second."""

    def __init__(self, name):
        self.exercise = create_exercise(name)
        self.now = datetime(2026, 1, 1)

    def show(self, image, world=None, confidence=0.9):
        pose = PoseResult(1, self.now, image, confidence, world or image)
        self.status = self.exercise.process_frame(pose)
        self.now += FRAME

    @property
    def result(self):
        """(reps, reps done right, missed reps by reason)"""
        summary = self.exercise.get_summary()
        return summary["total_reps"], summary["valid_reps"], summary["missed"]


def landmarks(points, side="left"):
    return {f"{side}_{name}": Landmark(x, y, 0.0, 0.9) for name, (x, y) in points.items()}


def there_and_back(peak, steps=10):
    """0 up to `peak` and back to 0, then a short rest."""
    up = [peak * i / steps for i in range(steps + 1)]
    return [*up, *reversed(up), 0, 0, 0]


def arms(elbow_angle, shoulder_y, hands_y, swing=0.0):
    """Picture and 3D joints of someone facing the camera, with their arms in a given pose."""
    reach = min(abs(hands_y - shoulder_y), 0.3)
    middle = (shoulder_y + hands_y) / 2
    image = landmarks(
        {
            "mouth": (0.45, shoulder_y - 0.08),
            "shoulder": (0.5, shoulder_y),
            "elbow": (0.5 + math.sqrt(0.15**2 - (reach / 2) ** 2), middle),
            "wrist": (0.5, hands_y),
            "hip": (0.5 + swing, shoulder_y + 0.3),
            "knee": (0.5, shoulder_y + 0.5),
            "ankle": (0.5, shoulder_y + 0.7),
        }
    )
    theta = math.radians(elbow_angle)
    world = landmarks(
        {
            "shoulder": (0.0, 0.0),
            "elbow": (0.0, 0.3),
            "wrist": (0.3 * math.sin(theta), 0.3 - 0.3 * math.cos(theta)),
        }
    )
    return image, world


def hanging(pull, swing=0.0):
    """On the bar. pull = 0 is a dead hang, 1 has the shoulders up by the hands."""
    return arms(170 - 100 * pull, BAR + 0.02 + 0.28 * (1 - pull), BAR, swing * pull)


def standing(hands):
    """On the floor. hands = 0 is straight up, 1 is down at the sides."""
    return arms(170 - 100 * math.sin(math.pi * hands), 0.4, 0.1 + 0.6 * hands)


@pytest.mark.parametrize(
    ("peak", "swing", "expected"),
    [
        pytest.param(1.0, 0.0, (3, 3, {}), id="full pull-ups"),
        pytest.param(0.65, 0.0, (0, 0, {"pull higher": 3}), id="half pull-ups"),
        pytest.param(0.0, 0.0, (0, 0, {}), id="dead hang"),
        pytest.param(1.0, 0.35, (3, 0, {}), id="swinging counts, but not as done right"),
    ],
)
def test_pull_ups(peak, swing, expected):
    person = Person("pull-up")
    for pull in there_and_back(peak) * 3:
        person.show(*hanging(pull, swing))
    assert person.result == expected


@pytest.mark.parametrize("face", ["below the hands", "never seen"])
def test_the_face_does_not_decide_a_pull_up(face):
    person = Person("pull-up")
    for pull in there_and_back(1.0) * 3:
        image, world = hanging(pull)
        if face == "never seen":
            del image["left_mouth"]
        else:
            image["left_mouth"] = Landmark(0.45, image["left_shoulder"].y, 0.0, 0.9)
        person.show(image, world)
    assert person.result == (3, 3, {})


@pytest.mark.parametrize(
    ("elbow", "shoulder_y"),
    [
        pytest.param(105, BAR + 0.04, id="elbows not bent enough"),
        pytest.param(70, BAR + 0.15, id="shoulders far below the hands"),
    ],
)
def test_a_pull_up_needs_both_bent_arms_and_high_shoulders(elbow, shoulder_y):
    person = Person("pull-up")
    for part in there_and_back(1.0) * 3:
        hang = BAR + 0.30
        person.show(*arms(170 - (170 - elbow) * part, hang - (hang - shoulder_y) * part, BAR))
    assert person.result == (0, 0, {"pull higher": 3})


def test_lowering_the_arms_on_the_floor_is_not_a_pull_up():
    person = Person("pull-up")
    for hands in there_and_back(1.0) * 3:
        person.show(*standing(hands))
    assert person.result == (0, 0, {})


def test_pulling_the_hands_down_to_the_shoulders_is_not_a_pull_up():
    """The arms and head end up as at the top of a pull-up, but the body did not rise."""
    person = Person("pull-up")
    for down in there_and_back(1.0) * 3:
        person.show(*arms(170 - 100 * down, 0.4, 0.1 + 0.28 * down))
    assert person.result == (0, 0, {})


def test_letting_go_before_the_arms_are_straight_is_not_a_rep():
    """Hanging on the bar again later must not finish the earlier rep."""
    person = Person("pull-up")
    for pull in [0, 0, *(i / 10 for i in range(11)), 0.9, 0.8, 0.7, 0.6, 0.5]:
        person.show(*hanging(pull))
    for _ in range(40):
        person.show(*standing(1.0))
    for _ in range(5):
        person.show(*hanging(0))
    assert person.result == (0, 0, {})
    for pull in there_and_back(1.0):
        person.show(*hanging(pull))
    assert person.result == (1, 1, {})


def test_a_face_hidden_by_the_bar_does_not_add_a_rep():
    person = Person("pull-up")
    for i, pull in enumerate(there_and_back(1.0)):
        image, world = hanging(pull)
        if 7 <= i <= 9:
            del image["left_mouth"]
        person.show(image, world)
    assert person.result == (1, 1, {})


def on_the_floor(back, thigh=60, knee=60):
    """Side view of someone lying down: slopes of the back and thigh, and the knee angle."""

    def step(start, length, degrees):
        angle = math.radians(degrees)
        return start[0] + length * math.cos(angle), start[1] - length * math.sin(angle)

    hip = (0.5, 0.8)
    knee_point = step(hip, 0.2, thigh)
    points = {
        "shoulder": step(hip, 0.25, 180 - back),
        "hip": hip,
        "knee": knee_point,
        "ankle": step(knee_point, 0.2, thigh - (180 - knee)),
    }
    return landmarks(points)


@pytest.mark.parametrize(
    ("rest", "lift", "expected"),
    [
        pytest.param(2, 25, (3, 3, {}), id="crunches"),
        pytest.param(16, 23, (3, 3, {}), id="crunches from a diagonal"),
        pytest.param(2, 9, (0, 0, {"lift your shoulders higher": 3}), id="too small"),
        pytest.param(2, 2, (0, 0, {}), id="nodding or lying still"),
        pytest.param(2, 70, (3, 0, {}), id="sit-ups count, but not as done right"),
    ],
)
def test_crunches(rest, lift, expected):
    person = Person("crunch")
    for extra in [*([0] * 25), *there_and_back(lift) * 3]:
        person.show(on_the_floor(rest + extra))
    assert person.result == expected


@pytest.mark.parametrize("seconds_up", [0.4, 1, 3, 5])
@pytest.mark.parametrize("rest", [2, 16])
def test_crunch_speed_does_not_matter(rest, seconds_up):
    person = Person("crunch")
    for extra in [*([0] * 25), *there_and_back(24, steps=round(seconds_up * 20)) * 3]:
        person.show(on_the_floor(rest + extra))
    assert person.result == (3, 3, {})


def test_moving_on_the_mat_sets_a_new_resting_position():
    person = Person("crunch")
    for back in (4, 14):
        for extra in [*([0] * 25), *there_and_back(24) * 2]:
            person.show(on_the_floor(back + extra))
    assert person.result == (4, 4, {})


def test_moving_only_the_legs_is_not_a_crunch():
    person = Person("crunch")
    for extra in there_and_back(50) * 3:
        person.show(on_the_floor(2, thigh=60 + extra))
    assert person.result == (0, 0, {})


def test_lifting_the_shoulders_with_straight_legs_is_not_a_crunch():
    person = Person("crunch")
    for extra in [*([0] * 25), *there_and_back(25) * 3]:
        person.show(on_the_floor(2 + extra, thigh=2, knee=175))
    assert person.result == (0, 0, {})


def test_swinging_the_legs_up_is_not_a_crunch():
    person = Person("crunch")
    for extra in [*([0] * 25), *there_and_back(20) * 3]:
        person.show(on_the_floor(2 + extra, thigh=60 + 2 * extra, knee=60 + 2 * extra))
    assert person.result == (0, 0, {"keep your feet still": 3})


def test_lying_down_and_getting_up_are_not_crunches():
    person = Person("crunch")
    for back in [*range(90, 0, -5), *([2] * 20), *range(2, 91, 4)]:
        person.show(on_the_floor(back))
    assert person.result == (0, 0, {})


def test_a_hidden_face_does_not_lower_the_pose_confidence():
    estimator = MediaPipePoseEstimator.__new__(MediaPipePoseEstimator)
    points = [SimpleNamespace(x=0.5, y=0.5, z=0.0, visibility=0.8) for _ in range(33)]
    points[9].visibility = points[10].visibility = 0.2
    found = SimpleNamespace(landmark=points)
    estimator.pose = SimpleNamespace(
        process=lambda frame: SimpleNamespace(pose_landmarks=found, pose_world_landmarks=found),
        close=lambda: None,
    )
    estimator._frame_count, estimator._pose_visible = 0, False
    result = estimator.estimate(np.zeros((9, 16, 3), dtype=np.uint8))
    assert result.confidence == pytest.approx(0.8)
    assert result.landmarks["left_mouth"].confidence == 0.2
