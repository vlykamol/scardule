"""Tests for rep counting from landmarks through to the database."""

import math
from datetime import datetime

import cv2
import numpy as np
import pytest

from activity_intelligence.app import camera_loop as camera_loop_module
from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.tracking.rep_counter import RepCounter


def make_pose(elbow_angle: float, hidden_left_arm: bool = False) -> PoseResult:
    """Build a straight-bodied pose whose elbows are bent to the given angle.

    With hidden_left_arm, the left arm has low visibility and is misread as straight.
    """
    theta = math.radians(elbow_angle)
    points = {
        "shoulder": (0.3, 0.3),
        "elbow": (0.3, 0.5),
        "wrist": (0.3 + 0.2 * math.sin(theta), 0.5 - 0.2 * math.cos(theta)),
        "hip": (0.6, 0.3),
        "knee": (0.8, 0.3),
    }
    landmarks = {
        f"{side}_{name}": Landmark(x=x, y=y, z=0.0, confidence=1.0)
        for side in ("left", "right")
        for name, (x, y) in points.items()
    }
    if hidden_left_arm:
        landmarks["left_wrist"] = Landmark(x=0.3, y=0.7, z=0.0, confidence=0.1)
    return PoseResult(
        frame_id=1,
        timestamp=datetime.now(),
        landmarks=landmarks,
        confidence=1.0,
        world_landmarks=landmarks,
    )


def push_up_angles(deepest: int, reps: int) -> list[int]:
    """Elbow angles for push-ups from straight arms (170) down to `deepest` and back."""
    one_rep = list(range(170, deepest, -5)) + list(range(deepest, 171, 5))
    return one_rep * reps


@pytest.mark.parametrize(("deepest", "expected"), [(70, 10), (90, 10), (105, 10), (125, 0)])
def test_counts_realistic_push_ups(deepest, expected):
    """Full push-ups count; shallow dips do not."""
    counter = RepCounter()
    for angle in push_up_angles(deepest, reps=10):
        counter.process_frame(make_pose(angle))

    assert counter.rep_count == expected
    assert all(e.max_depth == pytest.approx(deepest) for e in counter.rep_events)


def test_counts_from_visible_arm_when_other_is_hidden():
    """A misread far arm (diagonal or side view) must not stop reps counting."""
    counter = RepCounter()
    for angle in push_up_angles(70, reps=6):
        counter.process_frame(make_pose(angle, hidden_left_arm=True))

    assert counter.rep_count == 6


def test_camera_loop_saves_each_rep_once(monkeypatch, tmp_path):
    """Reps are stored once each after a mid-run reset, and every frame is recorded."""
    frames_per_set = len(push_up_angles(90, reps=3))
    angles = iter(push_up_angles(90, reps=6))

    class FakeEstimator:
        def __init__(self, **kwargs):
            pass

        def estimate(self, frame):
            return make_pose(next(angles))

    class FakeCapture:
        def __init__(self, index):
            pass

        def isOpened(self):
            return True

        def set(self, prop, value):
            return True

        def read(self):
            return True, np.zeros((72, 128, 3), dtype=np.uint8)

        def release(self):
            pass

    # Press 'r' (reset) after the first set of three, nothing otherwise
    keys = iter([-1] * (frames_per_set - 1) + [ord("r")] + [-1] * frames_per_set)
    monkeypatch.setattr(camera_loop_module, "MediaPipePoseEstimator", FakeEstimator)
    monkeypatch.setattr(camera_loop_module.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(camera_loop_module.cv2, "imshow", lambda *args: None)
    monkeypatch.setattr(camera_loop_module.cv2, "waitKey", lambda delay: next(keys))
    monkeypatch.setattr(camera_loop_module.cv2, "destroyAllWindows", lambda: None)

    loop = camera_loop_module.CameraLoop(
        db_path=str(tmp_path / "test.db"), record_dir=str(tmp_path)
    )
    first_session = loop.rep_counter.session_id
    try:
        summary = loop.run(max_frames=2 * frames_per_set)
        second_session = loop.rep_counter.session_id

        assert summary["total_reps"] == 3
        assert second_session != first_session
        for session_id in (first_session, second_session):
            rows = loop.db.get_rep_events(session_id)
            assert [row["rep_number"] for row in rows] == [1, 2, 3]
    finally:
        loop.close()

    monkeypatch.undo()
    (video,) = tmp_path.glob("*.mp4")
    capture = cv2.VideoCapture(str(video))
    recorded = 0
    while capture.read()[0]:
        recorded += 1
    assert recorded == 2 * frames_per_set
