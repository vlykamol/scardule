"""Unit tests for side plank mode."""

from datetime import datetime, timedelta

import pytest

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import create_exercise
from activity_intelligence.exercises.side_plank import (
    MSG_LIFT_HIPS,
    MSG_STACK_SHOULDERS,
    SidePlankExercise,
)


def make_side_plank_pose(
    frame_id: int,
    timestamp: datetime,
    *,
    supporting_side: str = "left",
    stacked: bool = True,
    hips_lifted: bool = True,
    knee_bent: bool = False,
    forearm: bool = True,
    standing: bool = False,
    front_plank: bool = False,
    top_arm_raised: bool = False,
    hidden_top_hip_ankle: bool = False,
    confidence: float = 0.95,
) -> PoseResult:
    """Build synthetic side plank landmarks facing the camera."""
    top_side = "right" if supporting_side == "left" else "left"

    if standing:
        landmarks = {
            f"{s}_shoulder": Landmark(x=x, y=0.25, z=0.0, confidence=confidence)
            for s, x in (("left", 0.42), ("right", 0.58))
        }
        landmarks.update(
            {
                f"{s}_elbow": Landmark(x=x, y=0.40, z=0.0, confidence=confidence)
                for s, x in (("left", 0.40), ("right", 0.60))
            }
        )
        landmarks.update(
            {
                f"{s}_wrist": Landmark(x=x, y=0.55, z=0.0, confidence=confidence)
                for s, x in (("left", 0.40), ("right", 0.60))
            }
        )
        landmarks.update(
            {
                f"{s}_hip": Landmark(x=x, y=0.55, z=0.0, confidence=confidence)
                for s, x in (("left", 0.44), ("right", 0.56))
            }
        )
        landmarks.update(
            {
                f"{s}_knee": Landmark(x=x, y=0.75, z=0.0, confidence=confidence)
                for s, x in (("left", 0.44), ("right", 0.56))
            }
        )
        landmarks.update(
            {
                f"{s}_ankle": Landmark(x=x, y=0.92, z=0.0, confidence=confidence)
                for s, x in (("left", 0.44), ("right", 0.56))
            }
        )
    elif front_plank:
        landmarks = {
            f"{s}_shoulder": Landmark(x=x, y=0.45, z=0.0, confidence=confidence)
            for s, x in (("left", 0.42), ("right", 0.58))
        }
        landmarks.update(
            {
                f"{s}_elbow": Landmark(x=x, y=0.62, z=0.0, confidence=confidence)
                for s, x in (("left", 0.42), ("right", 0.58))
            }
        )
        landmarks.update(
            {
                f"{s}_wrist": Landmark(x=x, y=0.65, z=0.0, confidence=confidence)
                for s, x in (("left", 0.42), ("right", 0.58))
            }
        )
        landmarks.update(
            {
                f"{s}_hip": Landmark(x=x, y=0.52, z=0.0, confidence=confidence)
                for s, x in (("left", 0.44), ("right", 0.56))
            }
        )
        landmarks.update(
            {
                f"{s}_knee": Landmark(x=x, y=0.60, z=0.0, confidence=confidence)
                for s, x in (("left", 0.44), ("right", 0.56))
            }
        )
        landmarks.update(
            {
                f"{s}_ankle": Landmark(x=x, y=0.68, z=0.0, confidence=confidence)
                for s, x in (("left", 0.44), ("right", 0.56))
            }
        )
    else:
        # Side plank: shoulders stacked vertically if `stacked`, otherwise flat/rolled.
        sup_sy = 0.52
        top_sy = 0.36 if stacked else 0.50
        sup_sx = 0.28
        top_sx = 0.28 if stacked else 0.42

        sup_ey = 0.72 if forearm else 0.64
        sup_wy = 0.72 if forearm else 0.76
        sup_wx = 0.34 if forearm else 0.28

        top_ey = 0.20 if top_arm_raised else 0.44
        top_wy = 0.08 if top_arm_raised else 0.50
        top_wx = 0.28 if top_arm_raised else 0.46

        # Floor line runs from support (0.28..0.34, 0.72) to ankle (0.82, 0.72).
        hip_y = 0.60 if hips_lifted else 0.74
        knee_y = 0.74 if knee_bent else 0.66

        landmarks = {
            f"{supporting_side}_shoulder": Landmark(
                x=sup_sx, y=sup_sy, z=0.0, confidence=confidence
            ),
            f"{top_side}_shoulder": Landmark(x=top_sx, y=top_sy, z=0.0, confidence=confidence),
            f"{supporting_side}_elbow": Landmark(x=sup_sx, y=sup_ey, z=0.0, confidence=confidence),
            f"{supporting_side}_wrist": Landmark(x=sup_wx, y=sup_wy, z=0.0, confidence=confidence),
            f"{top_side}_elbow": Landmark(x=top_sx + 0.04, y=top_ey, z=0.0, confidence=confidence),
            f"{top_side}_wrist": Landmark(x=top_wx, y=top_wy, z=0.0, confidence=confidence),
            f"{supporting_side}_hip": Landmark(x=0.55, y=hip_y, z=0.0, confidence=confidence),
            f"{top_side}_hip": Landmark(
                x=0.55,
                y=hip_y - 0.12,
                z=0.0,
                confidence=0.1 if hidden_top_hip_ankle else confidence,
            ),
            f"{supporting_side}_knee": Landmark(x=0.69, y=knee_y, z=0.0, confidence=confidence),
            f"{top_side}_knee": Landmark(
                x=0.69,
                y=knee_y - 0.10,
                z=0.0,
                confidence=0.1 if hidden_top_hip_ankle else confidence,
            ),
            f"{supporting_side}_ankle": Landmark(x=0.82, y=0.72, z=0.0, confidence=confidence),
            f"{top_side}_ankle": Landmark(
                x=0.82,
                y=0.62,
                z=0.0,
                confidence=0.1 if hidden_top_hip_ankle else confidence,
            ),
        }

    # World landmarks: straight body and straight knees unless knee_bent is True.
    world_hip_y = 0.0 if hips_lifted else -0.35
    world_knee_y = 0.25 if knee_bent else 0.0
    world_landmarks = {
        f"{s}_{name}": Landmark(x=x, y=y, z=z, confidence=confidence)
        for s in ("left", "right")
        for name, (x, y, z) in {
            "shoulder": (-0.60, 0.0, 0.0),
            "elbow": (-0.60, -0.25, 0.0),
            "wrist": (-0.45, -0.25, 0.0),
            "hip": (0.0, world_hip_y, 0.0),
            "knee": (0.30, world_knee_y, 0.0),
            "ankle": (0.60, 0.0, 0.0),
        }.items()
    }
    if hidden_top_hip_ankle:
        for joint in ("hip", "knee", "ankle"):
            world_landmarks[f"{top_side}_{joint}"] = Landmark(x=0.5, y=0.8, z=0.0, confidence=0.1)

    return PoseResult(
        frame_id=frame_id,
        timestamp=timestamp,
        landmarks=landmarks,
        confidence=confidence,
        world_landmarks=world_landmarks,
    )


def test_registry_creates_side_plank_exercise():
    ex = create_exercise("side-plank", user_weight_kg=70.0)
    assert isinstance(ex, SidePlankExercise)
    assert ex.met_value == 2.8


def test_20s_each_side_tracked_separately_and_summary_shows_difference():
    """20s left + 22s right within 1s each, starting a new hold on side switch."""
    ex = SidePlankExercise()
    t0 = datetime(2026, 1, 1, 12, 0, 0)
    frame = 0

    # 20 seconds on left side (with top arm raised on second half)
    for i in range(41):
        frame += 1
        ex.process_frame(
            make_side_plank_pose(
                frame,
                t0 + timedelta(seconds=i * 0.5),
                supporting_side="left",
                top_arm_raised=i >= 20,
            )
        )

    # Switch to right side and hold for 22 seconds
    t_right = t0 + timedelta(seconds=20.5)
    switched_holds = []
    for i in range(45):
        frame += 1
        status = ex.process_frame(
            make_side_plank_pose(
                frame,
                t_right + timedelta(seconds=i * 0.5),
                supporting_side="right",
                forearm=False,
            )
        )
        switched_holds.extend(status.new_holds)

    assert len(switched_holds) == 1
    assert switched_holds[0].side == "left"
    assert abs(switched_holds[0].duration_seconds - 20.0) <= 1.0

    final_holds = ex.finalize()
    assert len(final_holds) == 1
    assert final_holds[0].side == "right"
    assert abs(final_holds[0].duration_seconds - 22.0) <= 1.0

    summary = ex.get_summary()
    assert summary["total_holds"] == 2
    assert abs(summary["left_best_seconds"] - 20.0) <= 1.0
    assert abs(summary["right_best_seconds"] - 22.0) <= 1.0
    assert summary["side_difference_seconds"] == pytest.approx(
        abs(summary["left_total_seconds"] - summary["right_total_seconds"])
    )


def test_brief_left_right_tracking_swap_does_not_split_hold():
    ex = SidePlankExercise()
    t0 = datetime(2026, 1, 1, 12, 0, 0)
    emitted = []
    # Left side 0..5s
    for i in range(11):
        emitted.extend(
            ex.process_frame(
                make_side_plank_pose(i + 1, t0 + timedelta(seconds=i * 0.5), supporting_side="left")
            ).new_holds
        )
    # Brief 0.4s swap to "right"
    emitted.extend(
        ex.process_frame(
            make_side_plank_pose(12, t0 + timedelta(seconds=5.2), supporting_side="right")
        ).new_holds
    )
    emitted.extend(
        ex.process_frame(
            make_side_plank_pose(13, t0 + timedelta(seconds=5.4), supporting_side="right")
        ).new_holds
    )
    # Back to "left" through 10s
    for i, sec in enumerate((5.6, 6.0, 8.0, 10.0), start=14):
        emitted.extend(
            ex.process_frame(
                make_side_plank_pose(i, t0 + timedelta(seconds=sec), supporting_side="left")
            ).new_holds
        )

    assert emitted == []
    holds = ex.finalize()
    assert len(holds) == 1
    assert holds[0].side == "left"
    assert holds[0].duration_seconds == pytest.approx(10.0)


def test_non_side_planks_and_hidden_top_side():
    ex = SidePlankExercise()
    t0 = datetime(2026, 1, 1, 12, 0, 0)
    frame = 0
    for kwargs in (
        {"hips_lifted": False},  # Lying on side, hips down
        {"front_plank": True},  # Front plank
        {"standing": True},  # Standing upright
        {"knee_bent": True},  # Kneeling side plank (excluded in v1)
    ):
        for _ in range(10):
            frame += 1
            ex.process_frame(
                make_side_plank_pose(frame, t0 + timedelta(seconds=frame * 0.5), **kwargs)
            )

    assert ex.finalize() == []
    assert ex.get_summary()["total_holds"] == 0

    # Check feedback messages directly
    _, fb_hips, _ = ex.check_form(make_side_plank_pose(100, t0, hips_lifted=False))
    assert fb_hips == MSG_LIFT_HIPS
    _, fb_stack, _ = ex.check_form(make_side_plank_pose(101, t0, stacked=False))
    assert fb_stack == MSG_STACK_SHOULDERS

    # Hidden top hip/ankle still validates using supporting side
    valid, _, side = ex.check_form(
        make_side_plank_pose(102, t0, supporting_side="right", hidden_top_hip_ankle=True)
    )
    assert valid is True
    assert side == "right"
