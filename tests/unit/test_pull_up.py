"""Unit tests for pull-up mode using synthetic landmarks."""

import math
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import create_exercise
from activity_intelligence.exercises.pull_up import (
    MSG_LOWER_ALL_THE_WAY,
    MSG_PULL_HIGHER,
    MSG_SWINGING,
    PULL_UP_MIN_CONFIDENCE,
    PullUpExercise,
    PullUpState,
)
from activity_intelligence.pose.mediapipe_estimator import (
    EXTRA_LANDMARK_NAMES,
    LANDMARK_NAMES,
    MediaPipePoseEstimator,
)


def make_pull_up_pose(
    frame_id: int,
    timestamp: datetime,
    elbow_angle: float,
    *,
    wrists_above_shoulders: bool = True,
    chin_over_hands: bool = False,
    hip_x_offset: float = 0.0,
    hidden_left_arm: bool = False,
    mouth_visible: bool = True,
    bent_knees: bool = False,
    confidence: float = 0.95,
) -> PoseResult:
    """Build synthetic image and world landmarks for a pull-up frame."""
    theta = math.radians(elbow_angle)
    wrist_y = 0.15 if wrists_above_shoulders else 0.60
    shoulder_y = 0.35 if wrists_above_shoulders else 0.30
    mouth_y = (wrist_y - 0.05) if chin_over_hands else (shoulder_y - 0.08)

    # Image landmarks: vertical positions matter; intentionally skew angles slightly to ensure
    # the tracker relies on world_landmarks for elbow angles.
    image_landmarks = {
        "left_shoulder": Landmark(x=0.40, y=shoulder_y, z=0.0, confidence=confidence),
        "right_shoulder": Landmark(x=0.60, y=shoulder_y, z=0.0, confidence=confidence),
        "left_elbow": Landmark(x=0.38, y=0.25, z=0.0, confidence=confidence),
        "right_elbow": Landmark(x=0.62, y=0.25, z=0.0, confidence=confidence),
        "left_wrist": Landmark(x=0.40, y=wrist_y, z=0.0, confidence=confidence),
        "right_wrist": Landmark(x=0.60, y=wrist_y, z=0.0, confidence=confidence),
        "left_hip": Landmark(x=0.42 + hip_x_offset, y=0.60, z=0.0, confidence=confidence),
        "right_hip": Landmark(x=0.58 + hip_x_offset, y=0.60, z=0.0, confidence=confidence),
        "left_knee": Landmark(
            x=0.42 + hip_x_offset,
            y=0.72 if bent_knees else 0.80,
            z=0.15 if bent_knees else 0.0,
            confidence=confidence,
        ),
        "right_knee": Landmark(
            x=0.58 + hip_x_offset,
            y=0.72 if bent_knees else 0.80,
            z=0.15 if bent_knees else 0.0,
            confidence=confidence,
        ),
        "left_ankle": Landmark(x=0.42 + hip_x_offset, y=0.95, z=0.0, confidence=confidence),
        "right_ankle": Landmark(x=0.58 + hip_x_offset, y=0.95, z=0.0, confidence=confidence),
        "mouth_left": Landmark(
            x=0.47, y=mouth_y, z=0.0, confidence=confidence if mouth_visible else 0.1
        ),
        "mouth_right": Landmark(
            x=0.53, y=mouth_y, z=0.0, confidence=confidence if mouth_visible else 0.1
        ),
    }

    # World landmarks: exact elbow angle in 3D meters.
    world_points = {
        "shoulder": (0.0, 0.2, 0.0),
        "elbow": (0.0, 0.0, 0.0),
        "wrist": (0.2 * math.sin(theta), 0.2 * math.cos(theta), 0.0),
        "hip": (0.0, -0.3, 0.0),
        "knee": (0.0, -0.5, 0.2 if bent_knees else 0.0),
        "ankle": (0.0, -0.7, 0.0),
    }
    world_landmarks = {
        f"{side}_{name}": Landmark(
            x=x + (-0.15 if side == "left" else 0.15),
            y=y,
            z=z,
            confidence=confidence,
        )
        for side in ("left", "right")
        for name, (x, y, z) in world_points.items()
    }
    if hidden_left_arm:
        # Left arm is occluded and badly estimated as straight while right arm performs the rep.
        world_landmarks["left_elbow"] = Landmark(x=-0.15, y=0.0, z=0.0, confidence=0.1)
        world_landmarks["left_wrist"] = Landmark(x=-0.15, y=-0.2, z=0.0, confidence=0.1)

    return PoseResult(
        frame_id=frame_id,
        timestamp=timestamp,
        landmarks=image_landmarks,
        confidence=confidence,
        world_landmarks=world_landmarks,
    )


def _run_pull_up_rep(
    exercise: PullUpExercise,
    t: datetime,
    frame_id: int,
    *,
    peak_angle: float = 65.0,
    chin_over: bool = True,
    hip_x_offset: float = 0.0,
    hidden_left_arm: bool = False,
    bent_knees: bool = False,
) -> tuple[datetime, int, list[str]]:
    """Feed one full pull-up motion and return updated time, frame_id, and feedback messages."""
    angles = [165.0, 140.0, 120.0, 95.0, peak_angle, 95.0, 115.0, 140.0, 165.0]
    feedbacks: list[str] = []
    for angle in angles:
        t += timedelta(milliseconds=200)
        frame_id += 1
        pose = make_pull_up_pose(
            frame_id,
            t,
            angle,
            chin_over_hands=chin_over and angle <= 80.0,
            hip_x_offset=hip_x_offset if angle < 130.0 else 0.0,
            hidden_left_arm=hidden_left_arm,
            bent_knees=bent_knees,
        )
        feedbacks.append(exercise.process_frame(pose).feedback)
    return t, frame_id, feedbacks


def test_registry_creates_pull_up_exercise():
    exercise = create_exercise("pull-up", user_weight_kg=75.0)
    assert isinstance(exercise, PullUpExercise)
    assert exercise.met_value == 7.5


def test_mouth_landmarks_do_not_change_push_up_confidence():
    """Extra mouth landmarks are extracted without altering overall_confidence."""
    raw = [SimpleNamespace(x=0.5, y=0.5, z=0.0, visibility=0.9) for _ in range(33)]
    for idx in EXTRA_LANDMARK_NAMES:
        raw[idx].visibility = 0.1
    mp_list = SimpleNamespace(landmark=raw)

    extracted = MediaPipePoseEstimator._extract_landmarks(mp_list)
    assert "mouth_left" in extracted
    assert "mouth_right" in extracted
    core_conf = [extracted[name].confidence for name in LANDMARK_NAMES.values()]
    assert sum(core_conf) / len(core_conf) == pytest.approx(0.9)


def test_counts_full_reps_once_each_and_allows_bent_knees():
    ex = PullUpExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    frame_id = 1
    # Start in hang
    ex.process_frame(make_pull_up_pose(frame_id, t, 165.0, bent_knees=True))
    assert ex.state == PullUpState.HANG

    for _ in range(5):
        t, frame_id, _ = _run_pull_up_rep(ex, t, frame_id, bent_knees=True)

    assert ex.rep_count == 5
    assert all(r.posture_valid for r in ex.rep_events)
    assert all(r.max_depth == pytest.approx(65.0) for r in ex.rep_events)


def test_counts_with_one_hidden_side():
    ex = PullUpExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    ex.process_frame(make_pull_up_pose(1, t, 165.0, hidden_left_arm=True))
    t, _, _ = _run_pull_up_rep(ex, t, 1, hidden_left_arm=True)
    assert ex.rep_count == 1


def test_half_pull_and_low_chin_count_zero_with_feedback():
    ex = PullUpExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    ex.process_frame(make_pull_up_pose(1, t, 165.0))

    # Half pull (elbow stops at 95°)
    t, frame_id, feedbacks = _run_pull_up_rep(ex, t, 1, peak_angle=95.0, chin_over=False)
    assert ex.rep_count == 0
    assert MSG_PULL_HIGHER in feedbacks

    # Deep elbow bend but chin stays below hands
    _, _, feedbacks2 = _run_pull_up_rep(ex, t, frame_id, peak_angle=65.0, chin_over=False)
    assert ex.rep_count == 0
    assert MSG_PULL_HIGHER in feedbacks2


def test_incomplete_lowering_does_not_complete_rep_and_warns():
    ex = PullUpExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    angles = [165.0, 120.0, 65.0, 115.0, 70.0, 115.0]
    feedbacks = []
    for i, angle in enumerate(angles, start=1):
        t += timedelta(milliseconds=200)
        pose = make_pull_up_pose(i, t, angle, chin_over_hands=angle <= 80.0)
        feedbacks.append(ex.process_frame(pose).feedback)

    assert ex.rep_count == 0
    assert MSG_LOWER_ALL_THE_WAY in feedbacks


def test_swinging_warns_without_blocking_rep():
    ex = PullUpExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    ex.process_frame(make_pull_up_pose(1, t, 165.0))

    _, _, feedbacks = _run_pull_up_rep(ex, t, 1, hip_x_offset=0.15)
    assert ex.rep_count == 1
    assert not ex.rep_events[0].posture_valid
    assert any(MSG_SWINGING in msg for msg in feedbacks)


def test_dead_hang_standing_raised_arms_and_dropoff_count_zero():
    ex = PullUpExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)

    # Dead hang
    for i in range(1, 15):
        t += timedelta(milliseconds=200)
        ex.process_frame(make_pull_up_pose(i, t, 165.0))
    assert ex.rep_count == 0

    # Walking to the bar / standing with arms down, then raising arms and bending down
    for i, (up, angle) in enumerate(
        [(False, 170.0), (True, 165.0), (False, 110.0), (False, 70.0), (False, 170.0)],
        start=20,
    ):
        t += timedelta(milliseconds=200)
        ex.process_frame(make_pull_up_pose(i, t, angle, wrists_above_shoulders=up))
    assert ex.rep_count == 0

    # First rep cannot start already bent without a hang
    for i, angle in enumerate([70.0, 115.0, 165.0], start=30):
        t += timedelta(milliseconds=200)
        ex.process_frame(make_pull_up_pose(i, t, angle, chin_over_hands=angle <= 80.0))
    assert ex.rep_count == 0

    # Dropping off mid-pull counts zero
    for i, (up, angle) in enumerate([(True, 165.0), (True, 120.0), (True, 65.0), (False, 165.0)]):
        t += timedelta(milliseconds=200)
        ex.process_frame(
            make_pull_up_pose(
                40 + i, t, angle, wrists_above_shoulders=up, chin_over_hands=angle < 80
            )
        )
    assert ex.rep_count == 0


def test_tracking_dropout_does_not_add_extra_rep():
    ex = PullUpExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    steps = [
        (165.0, False, True, 0.95),
        (120.0, False, True, 0.95),
        (65.0, True, False, 0.95),  # Bar temporarily hides mouth
        (65.0, True, True, 0.95),
        (65.0, True, True, PULL_UP_MIN_CONFIDENCE - 0.2),  # Brief low-confidence dropout
        (115.0, False, False, 0.95),  # Mouth hidden while lowering
        (165.0, False, True, 0.95),
    ]
    for i, (angle, chin, mouth_vis, conf) in enumerate(steps, start=1):
        t += timedelta(milliseconds=200)
        ex.process_frame(
            make_pull_up_pose(
                i,
                t,
                angle,
                chin_over_hands=chin,
                mouth_visible=mouth_vis,
                confidence=conf,
            )
        )
    assert ex.rep_count == 1
