"""Unit tests for crunch mode using synthetic landmarks."""

import math
from datetime import datetime, timedelta

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import create_exercise
from activity_intelligence.exercises.crunch import (
    MSG_LIE_STILL,
    MSG_LIFT_HIGHER,
    MSG_SITUP,
    CrunchExercise,
    CrunchState,
)


def make_crunch_pose(
    frame_id: int,
    timestamp: datetime,
    *,
    torso_deg: float = 0.0,
    hip_angle_deg: float = 120.0,
    knee_bent: bool = True,
    ankle_visible: bool = True,
    hidden_left_side: bool = False,
    confidence: float = 0.95,
) -> PoseResult:
    """Build synthetic side-view crunch landmarks lying on the back."""
    torso_rad = math.radians(torso_deg)
    # Shoulder rises above hip (smaller y) as torso_deg increases from 0 (flat).
    torso_len_img = 0.30
    hip_x, hip_y = 0.55, 0.75
    shoulder_x = hip_x - torso_len_img * math.cos(torso_rad)
    shoulder_y = hip_y - torso_len_img * math.sin(torso_rad)

    knee_x, knee_y = 0.72, 0.52 if knee_bent else 0.75
    ankle_x, ankle_y = 0.85, 0.75

    img_points = {
        "shoulder": (shoulder_x, shoulder_y),
        "elbow": (shoulder_x + 0.04, shoulder_y + 0.02),
        "wrist": (shoulder_x + 0.08, shoulder_y + 0.02),
        "hip": (hip_x, hip_y),
        "knee": (knee_x, knee_y),
        "ankle": (ankle_x, ankle_y),
    }
    landmarks = {
        f"{side}_{name}": Landmark(
            x=x,
            y=y,
            z=0.0,
            confidence=0.1 if (name == "ankle" and not ankle_visible) else confidence,
        )
        for side in ("left", "right")
        for name, (x, y) in img_points.items()
    }

    # World landmarks: exact shoulder-hip-knee angle in 3D meters.
    theta = math.radians(hip_angle_deg)
    thigh_len = 0.45
    world_points = {
        "shoulder": (-0.50, 0.0, 0.0),
        "elbow": (-0.42, 0.05, 0.0),
        "wrist": (-0.34, 0.05, 0.0),
        "hip": (0.0, 0.0, 0.0),
        "knee": (-thigh_len * math.cos(theta), thigh_len * math.sin(theta), 0.0),
        "ankle": (
            -thigh_len * math.cos(theta) + 0.40,
            thigh_len * math.sin(theta) - (0.35 if knee_bent else 0.0),
            0.0,
        ),
    }
    world_landmarks = {
        f"{side}_{name}": Landmark(
            x=x,
            y=y,
            z=z,
            confidence=0.1 if (name == "ankle" and not ankle_visible) else confidence,
        )
        for side in ("left", "right")
        for name, (x, y, z) in world_points.items()
    }

    if hidden_left_side:
        # Left side is hidden and misread as flat; right side performs the crunch.
        for joint in ("shoulder", "hip", "knee"):
            landmarks[f"left_{joint}"] = Landmark(x=0.3, y=0.75, z=0.0, confidence=0.1)
            world_landmarks[f"left_{joint}"] = Landmark(x=0.0, y=0.0, z=0.0, confidence=0.1)
        world_landmarks["left_knee"] = Landmark(x=0.45, y=0.0, z=0.0, confidence=0.1)

    return PoseResult(
        frame_id=frame_id,
        timestamp=timestamp,
        landmarks=landmarks,
        confidence=confidence,
        world_landmarks=world_landmarks,
    )


def _calibrate(
    ex: CrunchExercise,
    t: datetime,
    *,
    frame: int = 0,
    hidden_left_side: bool = False,
    ankle_visible: bool = True,
) -> tuple[datetime, int, list[str]]:
    feedbacks = []
    for _ in range(6):
        frame += 1
        t += timedelta(milliseconds=250)
        status = ex.process_frame(
            make_crunch_pose(
                frame,
                t,
                torso_deg=0.0,
                hip_angle_deg=120.0,
                hidden_left_side=hidden_left_side,
                ankle_visible=ankle_visible,
            )
        )
        feedbacks.append(status.feedback)
    return t, frame, feedbacks


def _run_crunch(
    ex: CrunchExercise,
    t: datetime,
    frame: int,
    *,
    peak_torso_deg: float = 28.0,
    peak_hip_deg: float = 95.0,
    hidden_left_side: bool = False,
    ankle_visible: bool = True,
) -> tuple[datetime, int, list[str]]:
    steps = [
        (0.0, 120.0),
        (peak_torso_deg * 0.5, 120.0 - (120.0 - peak_hip_deg) * 0.5),
        (peak_torso_deg, peak_hip_deg),
        (peak_torso_deg, peak_hip_deg),
        (peak_torso_deg * 0.5, 120.0 - (120.0 - peak_hip_deg) * 0.5),
        (0.0, 120.0),
        (0.0, 120.0),
        (0.0, 120.0),
    ]
    feedbacks = []
    for torso, hip in steps:
        frame += 1
        t += timedelta(milliseconds=200)
        status = ex.process_frame(
            make_crunch_pose(
                frame,
                t,
                torso_deg=torso,
                hip_angle_deg=hip,
                hidden_left_side=hidden_left_side,
                ankle_visible=ankle_visible,
            )
        )
        feedbacks.append(status.feedback)
    return t, frame, feedbacks


def test_registry_creates_crunch_exercise():
    ex = create_exercise("crunch", user_weight_kg=70.0)
    assert isinstance(ex, CrunchExercise)
    assert ex.met_value == 2.8


def test_calibration_shows_lie_still_and_counts_ten_crunches():
    ex = CrunchExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    t, frame, calib_feedbacks = _calibrate(ex, t, ankle_visible=False)
    assert MSG_LIE_STILL in calib_feedbacks
    assert ex.state == CrunchState.LYING

    for _ in range(10):
        t, frame, _ = _run_crunch(ex, t, frame, ankle_visible=False)

    assert ex.rep_count == 10
    assert all(r.posture_valid for r in ex.rep_events)


def test_counts_with_one_hidden_side():
    ex = CrunchExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    t, frame, _ = _calibrate(ex, t, hidden_left_side=True)
    for _ in range(3):
        t, frame, _ = _run_crunch(ex, t, frame, hidden_left_side=True)
    assert ex.rep_count == 3


def test_shallow_lift_counts_zero_and_prompts_higher():
    ex = CrunchExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    t, frame, _ = _calibrate(ex, t)
    _, _, feedbacks = _run_crunch(ex, t, frame, peak_torso_deg=18.0, peak_hip_deg=109.0)
    assert ex.rep_count == 0
    assert MSG_LIFT_HIGHER in feedbacks


def test_head_nods_leg_raises_lying_still_and_getting_up_count_zero():
    ex = CrunchExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)

    # Lying down / standing before calibration
    for i in range(1, 6):
        t += timedelta(milliseconds=250)
        ex.process_frame(make_crunch_pose(i, t, torso_deg=75.0, hip_angle_deg=120.0))
    assert ex.state == CrunchState.CALIBRATING
    assert ex.rep_count == 0

    t, frame, _ = _calibrate(ex, t, frame=6)

    # Lying still and nodding head (shoulders & hip angle unchanged)
    for _ in range(10):
        frame += 1
        t += timedelta(milliseconds=200)
        ex.process_frame(make_crunch_pose(frame, t, torso_deg=0.0, hip_angle_deg=120.0))
    assert ex.rep_count == 0

    # Leg raises: hip angle drops sharply, but shoulders stay flat on the floor
    for hip_deg in (120.0, 100.0, 80.0, 80.0, 100.0, 120.0):
        frame += 1
        t += timedelta(milliseconds=200)
        ex.process_frame(make_crunch_pose(frame, t, torso_deg=0.0, hip_angle_deg=hip_deg))
    assert ex.rep_count == 0

    # Getting up (torso rises past 45° and does not return to floor)
    for torso, hip in ((25.0, 100.0), (50.0, 85.0), (80.0, 75.0), (85.0, 75.0)):
        frame += 1
        t += timedelta(milliseconds=200)
        ex.process_frame(make_crunch_pose(frame, t, torso_deg=torso, hip_angle_deg=hip))
    assert ex.rep_count == 0


def test_situp_counts_once_and_marks_poor_form():
    ex = CrunchExercise()
    t = datetime(2026, 1, 1, 12, 0, 0)
    t, frame, _ = _calibrate(ex, t)
    _, _, feedbacks = _run_crunch(ex, t, frame, peak_torso_deg=65.0, peak_hip_deg=70.0)

    assert ex.rep_count == 1
    assert ex.rep_events[0].posture_valid is False
    assert ex.rep_events[0].feedback == MSG_SITUP
    assert MSG_SITUP in feedbacks
    # Follow-up frame back in LYING should not keep showing sit-up error.
    after = ex.process_frame(
        make_crunch_pose(frame + 1, t + timedelta(seconds=5), torso_deg=0.0, hip_angle_deg=120.0)
    )
    assert after.feedback != MSG_SITUP
