"""Unit tests for front plank mode and shared HoldTimer rules."""

import math
from datetime import datetime, timedelta

import numpy as np
import pytest

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import HoldExercise, create_exercise
from activity_intelligence.exercises.hold_timer import HoldState
from activity_intelligence.pose.mediapipe_estimator import MediaPipePoseEstimator

MSG_ARMS_BELOW_SHOULDERS = "Place your elbows or wrists under your shoulders"
MSG_LIFT_HIPS = "Lift your hips"
MSG_LOWER_HIPS = "Lower your hips"
MSG_NOT_HORIZONTAL = "Keep your body horizontal"


def PlankExercise(**kwargs):
    """Build the built-in plank exercise loaded from definitions/plank.yaml."""
    return create_exercise("plank", **kwargs)


def make_plank_pose(
    frame_id: int,
    timestamp: datetime,
    *,
    horizontal_deg: float = 0.0,
    hip_offset_y: float = 0.0,
    knee_bent: bool = False,
    forearm: bool = True,
    arms_below_shoulders: bool = True,
    hidden_left_side: bool = False,
    confidence: float = 0.95,
) -> PoseResult:
    """Build synthetic plank landmarks.

    `hip_offset_y > 0` lowers hips toward the floor (sagging).
    `hip_offset_y < 0` raises hips toward the ceiling (piking).
    """
    rad = math.radians(horizontal_deg)
    dx = math.cos(rad)
    dy = math.sin(rad)

    sx, sy = 0.25, 0.50
    hx, hy = sx + 0.30 * dx, sy + 0.30 * dy + hip_offset_y
    kx, ky = sx + 0.45 * dx, sy + 0.45 * dy + (0.12 if knee_bent else 0.0)
    ax, ay = sx + 0.60 * dx, sy + 0.60 * dy

    arm_drop = 0.15 if arms_below_shoulders else -0.05
    ex, ey = sx, sy + arm_drop
    wx, wy = (sx + 0.08, ey) if forearm else (sx, sy + 2 * arm_drop)

    img_points = {
        "shoulder": (sx, sy),
        "elbow": (ex, ey),
        "wrist": (wx, wy),
        "hip": (hx, hy),
        "knee": (kx, ky),
        "ankle": (ax, ay),
    }
    landmarks = {
        f"{side}_{name}": Landmark(x=x, y=y, z=0.0, confidence=confidence)
        for side in ("left", "right")
        for name, (x, y) in img_points.items()
    }

    # World landmarks in meters (y up/down inverted or matching doesn't affect joint angle)
    world_hip_y = hip_offset_y * 2.0
    world_knee_y = 0.30 if knee_bent else 0.0
    world_points = {
        "shoulder": (-0.60, 0.0, 0.0),
        "elbow": (-0.60, -0.25 if arms_below_shoulders else 0.10, 0.0),
        "wrist": (-0.45, -0.25, 0.0) if forearm else (-0.60, -0.50, 0.0),
        "hip": (0.0, world_hip_y, 0.0),
        "knee": (0.30, world_knee_y, 0.0),
        "ankle": (0.60, 0.0, 0.0),
    }
    world_landmarks = {
        f"{side}_{name}": Landmark(x=x, y=y, z=z, confidence=confidence)
        for side in ("left", "right")
        for name, (x, y, z) in world_points.items()
    }

    if hidden_left_side:
        # Left side is occluded with bad sagging hip; right side stays valid.
        for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle"):
            landmarks[f"left_{joint}"] = Landmark(x=0.5, y=0.9, z=0.0, confidence=0.1)
            world_landmarks[f"left_{joint}"] = Landmark(x=0.0, y=0.8, z=0.0, confidence=0.1)

    return PoseResult(
        frame_id=frame_id,
        timestamp=timestamp,
        landmarks=landmarks,
        confidence=confidence,
        world_landmarks=world_landmarks,
    )


def test_registry_creates_plank_exercise():
    ex = create_exercise("plank", user_weight_kg=70.0)
    assert isinstance(ex, HoldExercise)
    assert ex.name == "plank"
    assert ex.met_value == 2.8


@pytest.mark.parametrize("fps", [15, 30])
def test_30s_plank_matches_stopwatch_at_15_and_30_fps(fps):
    """Hold duration is within 1 second of 30s and independent of frame rate."""
    ex = PlankExercise()
    t0 = datetime(2026, 1, 1, 12, 0, 0)
    total_frames = fps * 30 + 1
    for i in range(total_frames):
        ts = t0 + timedelta(seconds=i / fps)
        ex.process_frame(make_plank_pose(i + 1, ts))

    holds = ex.finalize()
    assert len(holds) == 1
    assert abs(holds[0].duration_seconds - 30.0) <= 1.0
    assert ex.get_summary()["total_duration_seconds"] == pytest.approx(holds[0].duration_seconds)
    assert ex.get_summary()["best_hold_seconds"] == pytest.approx(holds[0].duration_seconds)
    assert ex.get_summary()["total_holds"] == 1


def test_straight_arm_and_hidden_side_count():
    ex = PlankExercise()
    t0 = datetime(2026, 1, 1, 12, 0, 0)
    for i in range(11):
        ex.process_frame(
            make_plank_pose(
                i + 1,
                t0 + timedelta(seconds=i),
                forearm=False,
                hidden_left_side=True,
            )
        )
    holds = ex.finalize()
    assert len(holds) == 1
    assert holds[0].duration_seconds == pytest.approx(10.0)


def test_standing_kneeling_lying_flat_and_brief_setup_add_no_time():
    ex = PlankExercise()
    t0 = datetime(2026, 1, 1, 12, 0, 0)
    frame = 0
    for kwargs in (
        {"horizontal_deg": 85.0},  # Standing upright
        {"knee_bent": True},  # Kneeling
        {"arms_below_shoulders": False},  # Lying flat / arms up
    ):
        for _ in range(10):
            frame += 1
            ex.process_frame(make_plank_pose(frame, t0 + timedelta(seconds=frame * 0.5), **kwargs))

    # Brief good form (<1s) getting into position
    base = t0 + timedelta(seconds=frame * 0.5 + 1.0)
    ex.process_frame(make_plank_pose(frame + 1, base))
    ex.process_frame(make_plank_pose(frame + 2, base + timedelta(seconds=0.8)))
    ex.process_frame(make_plank_pose(frame + 3, base + timedelta(seconds=1.2), horizontal_deg=85.0))

    assert ex.finalize() == []
    assert ex.get_summary()["total_holds"] == 0
    assert ex.get_summary()["total_duration_seconds"] == 0.0


def test_sagging_and_raised_hips_pause_with_specific_messages():
    ex = PlankExercise()
    t0 = datetime(2026, 1, 1, 12, 0, 0)
    # Valid hold 0..5s
    for i in range(11):
        ex.process_frame(make_plank_pose(i + 1, t0 + timedelta(seconds=i * 0.5)))

    # Sagging hips from 5.0..6.0s -> pauses with "Lift your hips"
    ex.process_frame(make_plank_pose(12, t0 + timedelta(seconds=5.0), hip_offset_y=0.18))
    status_sag = ex.process_frame(
        make_plank_pose(13, t0 + timedelta(seconds=5.6), hip_offset_y=0.18)
    )
    assert status_sag.feedback == MSG_LIFT_HIPS
    assert ex.state == HoldState.PAUSED
    assert status_sag.progress == pytest.approx(5.0)

    # Recover at 6.0s, hold until 8.0s (+2s = 7s total)
    for i, sec in enumerate((6.0, 7.0, 8.0), start=14):
        ex.process_frame(make_plank_pose(i, t0 + timedelta(seconds=sec)))

    # Raised hips from 8.0..9.0s -> pauses with "Lower your hips"
    ex.process_frame(make_plank_pose(17, t0 + timedelta(seconds=8.0), hip_offset_y=-0.18))
    status_pike = ex.process_frame(
        make_plank_pose(18, t0 + timedelta(seconds=8.6), hip_offset_y=-0.18)
    )
    assert status_pike.feedback == MSG_LOWER_HIPS
    assert ex.state == HoldState.PAUSED
    assert status_pike.progress == pytest.approx(7.0)


def test_flicker_under_half_second_is_ignored_and_3s_break_starts_new_hold():
    ex = PlankExercise()
    t0 = datetime(2026, 1, 1, 12, 0, 0)

    # Hold 0..4s with a 0.3s tracking flicker at 2.0s
    for i, sec in enumerate((0.0, 1.0, 2.0)):
        ex.process_frame(make_plank_pose(i + 1, t0 + timedelta(seconds=sec)))
    ex.process_frame(make_plank_pose(4, t0 + timedelta(seconds=2.1), confidence=0.1))
    ex.process_frame(make_plank_pose(5, t0 + timedelta(seconds=2.4)))
    ex.process_frame(make_plank_pose(6, t0 + timedelta(seconds=4.0)))

    # Break >= 3s ends hold #1 at 4.0s
    ex.process_frame(make_plank_pose(7, t0 + timedelta(seconds=4.1), confidence=0.1))
    status_end = ex.process_frame(make_plank_pose(8, t0 + timedelta(seconds=7.2), confidence=0.1))
    assert len(status_end.new_holds) == 1
    assert status_end.new_holds[0].duration_seconds == pytest.approx(4.1)
    assert ex.state == HoldState.IDLE

    # Second plank 10..15s -> hold #2
    for i, sec in enumerate((10.0, 11.0, 13.0, 15.0), start=9):
        ex.process_frame(make_plank_pose(i, t0 + timedelta(seconds=sec)))
    second_holds = ex.finalize()
    assert len(second_holds) == 1
    assert second_holds[0].hold_number == 2
    assert second_holds[0].duration_seconds == pytest.approx(5.0)

    summary = ex.get_summary()
    assert summary["total_holds"] == 2
    assert summary["best_hold_seconds"] == pytest.approx(5.0)
    assert summary["total_duration_seconds"] == pytest.approx(9.1)


def make_floor_pose(shoulder, ankle, elbow, wrist) -> PoseResult:
    """Build a straight body from (distance, height) points in meters, seen by a 16:9 camera."""

    def along_body(t):
        return tuple(s + t * (a - s) for s, a in zip(shoulder, ankle, strict=True))

    points = {
        "shoulder": shoulder,
        "elbow": elbow,
        "wrist": wrist,
        "hip": along_body(0.42),
        "knee": along_body(0.71),
        "ankle": ankle,
    }
    # The camera sees an area 3.2 m wide and 1.8 m high
    image = {name: (0.1 + x / 3.2, 0.9 - y / 1.8) for name, (x, y) in points.items()}
    world = {name: (x, -y) for name, (x, y) in points.items()}
    landmarks, world_landmarks = (
        {
            f"{side}_{name}": Landmark(x=x, y=y, z=0.0, confidence=0.95)
            for side in ("left", "right")
            for name, (x, y) in positions.items()
        }
        for positions in (image, world)
    )
    return PoseResult(
        frame_id=1,
        timestamp=datetime(2026, 1, 1),
        landmarks=landmarks,
        confidence=0.95,
        world_landmarks=world_landmarks,
        aspect_ratio=16 / 9,
    )


@pytest.mark.parametrize(
    ("shoulder", "ankle", "elbow", "wrist"),
    [
        pytest.param((0, 0.55), (1.33, 0.10), (0, 0.30), (0, 0.05), id="straight-arm"),
        pytest.param((0, 0.60), (1.31, 0.10), (0, 0.33), (0, 0.05), id="long straight arms"),
        pytest.param((0, 0.30), (1.38, 0.10), (0, 0.05), (0.25, 0.05), id="forearm"),
    ],
)
def test_real_plank_proportions_are_valid_on_a_wide_frame(shoulder, ankle, elbow, wrist):
    is_valid, feedback = PlankExercise().check_form(make_floor_pose(shoulder, ankle, elbow, wrist))
    assert is_valid, feedback


def test_too_steep_is_still_rejected_on_a_wide_frame():
    """Hands on a high support: about 37 degrees, over the 30 degree limit."""
    pose = make_floor_pose((0, 0.95), (1.12, 0.10), (0, 0.70), (0, 0.45))
    assert PlankExercise().check_form(pose) == (False, MSG_NOT_HORIZONTAL)


@pytest.mark.parametrize(
    ("elbow", "wrist"),
    [
        pytest.param((0.28, 0.07), (0.50, 0.04), id="arms by sides"),
        pytest.param((-0.25, 0.05), (-0.50, 0.04), id="arms overhead"),
        pytest.param((0.05, 0.06), (-0.15, 0.04), id="hands by shoulders"),
    ],
)
def test_lying_flat_with_arms_on_the_floor_is_not_a_plank(elbow, wrist):
    """The shoulder joint sits above the floor, so resting arms are slightly below it."""
    pose = make_floor_pose((0, 0.12), (1.4, 0.06), elbow, wrist)
    assert PlankExercise().check_form(pose) == (False, MSG_ARMS_BELOW_SHOULDERS)


def test_estimator_reports_the_frame_aspect_ratio():
    class NoPose:
        pose_landmarks = None

        def process(self, frame):
            return self

        def close(self):
            pass

    estimator = MediaPipePoseEstimator.__new__(MediaPipePoseEstimator)
    estimator.pose = NoPose()
    estimator._frame_count = 0
    estimator._pose_visible = False
    result = estimator.estimate(np.zeros((720, 1280, 3), dtype=np.uint8))
    assert result.aspect_ratio == pytest.approx(16 / 9)
