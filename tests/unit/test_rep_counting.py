"""Tests for counting push-ups from landmarks through to the database."""

import math
from datetime import datetime, timedelta

import cv2
import numpy as np
import pytest

from activity_intelligence.app import camera_loop as camera_loop_module
from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import create_exercise

FRAME = timedelta(seconds=1 / 20)


def push_up_pose(
    elbow_angle,
    timestamp,
    *,
    lying=False,
    standing=False,
    hips_bent=False,
    shoulder_drops=True,
    hidden_left_arm=False,
    confidence=0.9,
):
    """A 16:9 side view. The shoulders come down as the elbows bend, unless told not to."""
    bend = (170 - elbow_angle) / 90 if shoulder_drops else 0.0
    theta = math.radians(elbow_angle)
    shoulder_y = 0.75 if lying else 0.45 + 0.30 * bend
    points = {
        "shoulder": (0.30, shoulder_y),
        # A bending arm points its elbow back, towards the feet
        "elbow": (0.20, shoulder_y + 0.02)
        if lying
        else (0.30 + 0.15 * bend, (shoulder_y + 0.8) / 2),
        "wrist": (0.10, shoulder_y + 0.05) if lying else (0.30, 0.80),
        "hip": (0.48, (shoulder_y + 0.80) / 2),
        "knee": (0.60, 0.75),
        "ankle": (0.75, 0.80),
    }
    if standing:
        points = {
            "shoulder": (0.5, 0.2),
            "elbow": (0.5, 0.35),
            "wrist": (0.5, 0.5 if elbow_angle > 120 else 0.25),
            "hip": (0.5, 0.5),
            "knee": (0.5, 0.7),
            "ankle": (0.5, 0.9),
        }
    world = {
        "shoulder": (0.0, 0.0),
        "elbow": (0.0, 0.3),
        "wrist": (0.3 * math.sin(theta), 0.3 - 0.3 * math.cos(theta)),
        "hip": (0.6, 0.0),
        "knee": (0.6, 0.4) if hips_bent else (1.0, 0.0),
        "ankle": (1.4, 0.0),
    }
    image, meters = (
        {
            f"{side}_{name}": Landmark(x=x, y=y, z=0.0, confidence=confidence)
            for side in ("left", "right")
            for name, (x, y) in positions.items()
        }
        for positions in (points, world)
    )
    if hidden_left_arm:
        # Low visibility, and misread as straight
        image["left_wrist"].confidence = meters["left_wrist"].confidence = 0.1
        meters["left_wrist"].x, meters["left_wrist"].y = 0.0, 0.6
    return PoseResult(1, timestamp, image, confidence, meters, aspect_ratio=16 / 9)


def push_up_angles(deepest, reps=1):
    """Elbow angles for push-ups from straight arms (170) down to `deepest` and back."""
    return [*range(170, deepest, -5), *range(deepest, 171, 5)] * reps


class PushUps:
    """Feeds poses to the push-up exercise at 20 frames per second."""

    def __init__(self):
        self.exercise = create_exercise("push-up")
        self.now = datetime(2026, 1, 1)

    def move(self, angles, **pose):
        for angle in angles:
            status = self.exercise.process_frame(push_up_pose(angle, self.now, **pose))
            self.now += FRAME
        return status

    def do(self, deepest, **pose):
        return self.move(push_up_angles(deepest), **pose)

    @property
    def summary(self):
        return self.exercise.get_summary()


@pytest.mark.parametrize(("deepest", "expected"), [(70, 10), (90, 10), (100, 10), (125, 0)])
def test_counts_realistic_push_ups(deepest, expected):
    """Full push-ups count; shallow dips do not."""
    push_ups = PushUps()
    for _ in range(10):
        push_ups.do(deepest)

    reps = push_ups.exercise.rep_events
    assert len(reps) == expected
    assert all(rep.max_depth == pytest.approx(deepest) for rep in reps)


def test_a_bent_arm_with_the_shoulders_still_high_is_a_half_push_up():
    """The elbow angle alone would pass: seen on video as half reps counting."""
    push_ups = PushUps()
    for angle in push_up_angles(100, reps=3):
        pose = push_up_pose(angle, push_ups.now)
        for side in ("left", "right"):
            elbow = pose.landmarks[f"{side}_elbow"]
            elbow.x = 0.30  # Straight below the shoulder, so the shoulder is far above the hand
        push_ups.exercise.process_frame(pose)
        push_ups.now += FRAME

    assert push_ups.summary["total_reps"] == 0
    assert push_ups.summary["missed"] == {"go lower": 3}


@pytest.mark.parametrize("where", ["lying", "standing"])
def test_moving_the_arms_without_a_push_up_is_not_a_rep(where):
    push_ups = PushUps()
    push_ups.move([170, 170])
    for _ in range(3):
        push_ups.do(70, **{where: True})

    assert push_ups.summary["total_reps"] == 0


def test_hand_release_push_up_counts_once():
    """Down, arms out and back in on the floor, then up."""
    push_ups = PushUps()
    down, up = range(170, 80, -5), range(80, 171, 5)
    for _ in range(3):
        push_ups.move(down)
        push_ups.move([*up, *down], lying=True)
        push_ups.move(up)

    assert push_ups.summary["total_reps"] == 3


def test_counts_from_visible_arm_when_other_is_hidden():
    """A misread far arm (diagonal or side view) must not stop reps counting."""
    push_ups = PushUps()
    for _ in range(6):
        push_ups.do(70, hidden_left_arm=True)

    assert push_ups.summary["total_reps"] == 6


def squat_pose(knee_angle, timestamp, back_tilt):
    """A side view of someone bending their knees, with their back at the given slope."""
    bend = math.radians(180 - knee_angle) / 2
    ankle = (0.5, 0.9)
    knee = (0.5 + 0.2 * math.sin(bend), 0.9 - 0.2 * math.cos(bend))
    hip = (knee[0] - 0.2 * math.sin(bend), knee[1] - 0.2 * math.cos(bend))
    lean = math.radians(back_tilt)
    shoulder = (hip[0] + 0.3 * math.cos(lean), hip[1] - 0.3 * math.sin(lean))
    points = {"shoulder": shoulder, "hip": hip, "knee": knee, "ankle": ankle}
    landmarks = {f"left_{name}": Landmark(x, y, 0.0, 0.9) for name, (x, y) in points.items()}
    return PoseResult(1, timestamp, landmarks, 0.9, landmarks)


@pytest.mark.parametrize(
    ("deepest", "lowest_back", "reps", "missed"),
    [
        pytest.param(70, 70, 3, {}, id="squat"),
        pytest.param(115, 75, 0, {"go lower": 3}, id="too shallow"),
        pytest.param(100, 70, 0, {"go lower": 3}, id="half squat"),
        pytest.param(80, 35, 0, {}, id="bending over to pick something up"),
        pytest.param(145, 80, 0, {}, id="walking"),
    ],
)
def test_squats(deepest, lowest_back, reps, missed):
    exercise = create_exercise("squat")
    now = datetime(2026, 1, 1)
    for angle in [*range(170, deepest, -5), *range(deepest, 171, 5)] * 3:
        done = (170 - angle) / (170 - deepest)
        exercise.process_frame(squat_pose(angle, now, 85 - done * (85 - lowest_back)))
        now += FRAME
    summary = exercise.get_summary()
    assert (summary["total_reps"], summary["missed"]) == (reps, missed)


class _FakeFrameSource:
    def open(self):
        return True

    def read(self):
        return True, np.zeros((72, 128, 3), dtype=np.uint8)

    def close(self):
        pass


class _FakeOverlay:
    def render(self, frame, *args, **kwargs):
        return frame


class _FakeDisplay:
    def __init__(self, keys=None):
        self._keys = iter(keys) if keys is not None else None

    def show(self, title, frame):
        pass

    def poll_key(self):
        return (next(self._keys) & 0xFF) if self._keys is not None else 0xFF

    def close(self):
        pass


class _FakeRecorder:
    def __init__(self):
        self.frames: list[np.ndarray] = []

    def write(self, frame):
        self.frames.append(frame)

    def close(self):
        pass


def test_camera_loop_saves_each_rep_once(tmp_path):
    """Reps are stored once each after a mid-run reset, and every frame is recorded."""
    from activity_intelligence.storage.db import SessionDatabase
    from activity_intelligence.storage.repo import SessionRepository

    frames_per_set = len(push_up_angles(90, reps=3))
    times = iter(datetime(2026, 1, 1) + i * FRAME for i in range(1000))
    angles = iter(push_up_angles(90, reps=6))
    keys = [-1] * (frames_per_set - 1) + [ord("r")] + [-1] * frames_per_set
    recorder = _FakeRecorder()

    class FakeEstimator:
        def estimate(self, frame):
            return push_up_pose(next(angles), next(times))

    db = SessionDatabase(tmp_path / "test.db")
    store = SessionRepository(db)
    loop = camera_loop_module.CameraLoop(
        frame_source=_FakeFrameSource(),
        pose_estimator=FakeEstimator(),
        exercise=create_exercise("push-up"),
        overlay_renderer=_FakeOverlay(),
        display=_FakeDisplay(keys),
        store=store,
        recorder=recorder,
    )
    first_session = loop.exercise.session_id
    try:
        summary = loop.run(max_frames=2 * frames_per_set)
        second_session = loop.exercise.session_id

        assert summary["total_reps"] == 3
        assert second_session != first_session
        for session_id in (first_session, second_session):
            rows = db.get_rep_events(session_id)
            assert [row["rep_number"] for row in rows] == [1, 2, 3]
    finally:
        loop.close()

    assert len(recorder.frames) == 2 * frames_per_set


def test_camera_loop_can_replay_saved_video(tmp_path):
    """A saved video file works as the FrameSource passed to CameraLoop."""
    from activity_intelligence.app.factory import OpenCVFrameSource
    from activity_intelligence.storage.db import SessionDatabase
    from activity_intelligence.storage.repo import SessionRepository

    video_path = tmp_path / "sample.mp4"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter.fourcc(*"mp4v"), 20.0, (128, 72))
    total_frames = len(push_up_angles(90, reps=2))
    for _ in range(total_frames):
        writer.write(np.zeros((72, 128, 3), dtype=np.uint8))
    writer.release()

    angles = iter(push_up_angles(90, reps=2))
    times = iter(datetime(2026, 1, 1) + i * FRAME for i in range(total_frames))

    class FakeEstimator:
        def estimate(self, frame):
            return push_up_pose(next(angles), next(times))

    store = SessionRepository(SessionDatabase(tmp_path / "replay.db"))
    loop = camera_loop_module.CameraLoop(
        frame_source=OpenCVFrameSource(video_path),
        pose_estimator=FakeEstimator(),
        exercise=create_exercise("push-up"),
        overlay_renderer=_FakeOverlay(),
        display=_FakeDisplay(),
        store=store,
    )
    try:
        summary = loop.run()
        assert summary["elapsed_frames"] == total_frames
        assert summary["total_reps"] == 2
        assert "stop_reason" not in summary
    finally:
        loop.close()
