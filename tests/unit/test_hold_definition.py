"""Tests for YAML-defined timed hold exercises (#17)."""

import math
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

from activity_intelligence.core.types import ExerciseKind, Landmark, PoseResult
from activity_intelligence.exercises import (
    HoldExercise,
    create_exercise,
    load_exercise_folder,
)
from activity_intelligence.tracking import DefinitionError, load_definition, parse_definition

from .test_exercises import isolated_registry  # noqa: F401

WALL_SIT = """
name: wall-sit
display_name: Wall Sit
kind: hold
met: 3.0
measurements:
  knee: {angle: [hip, knee, ankle]}
  back: {tilt: [shoulder, hip]}
hold:
  min_seconds: 1.0
  grace_seconds: 0.5
  end_seconds: 3.0
  hint: Hold steady!
  rules:
    - pose:
        back: {min: 70}
      message: Keep your back flat
    - pose:
        knee: {min: 75, max: 115}
      message: Bend knees to 90 degrees
"""


def _wall_sit_pose(ts: datetime, knee_deg: float, back_deg: float) -> PoseResult:
    knee_rad = math.radians(knee_deg)
    back_rad = math.radians(back_deg)
    hip = (0.50, 0.55)
    shoulder = (hip[0] + 0.30 * math.cos(back_rad), hip[1] - 0.30 * math.sin(back_rad))
    knee = (0.75, 0.55)
    ankle = (
        knee[0] + 0.30 * math.cos(math.pi - knee_rad),
        knee[1] + 0.30 * math.sin(math.pi - knee_rad),
    )
    img_pts = {"shoulder": shoulder, "hip": hip, "knee": knee, "ankle": ankle}
    world_pts = {
        "shoulder": (0.0, 0.5),
        "hip": (0.0, 0.0),
        "knee": (0.4, 0.0),
        "ankle": (
            0.4 + 0.4 * math.cos(math.pi - knee_rad),
            -0.4 * math.sin(math.pi - knee_rad),
        ),
    }
    image = {
        f"{side}_{name}": Landmark(x=x, y=y, z=0.0, confidence=0.95)
        for side in ("left", "right")
        for name, (x, y) in img_pts.items()
    }
    world = {
        f"{side}_{name}": Landmark(x=x, y=y, z=0.0, confidence=0.95)
        for side in ("left", "right")
        for name, (x, y) in world_pts.items()
    }
    return PoseResult(1, ts, image, 0.95, world)


def test_wall_sit_works_from_file_only(isolated_registry, tmp_path):  # noqa: F811
    (tmp_path / "wall-sit.yaml").write_text(WALL_SIT, encoding="utf-8")
    loaded = load_exercise_folder(tmp_path)
    assert loaded == ["wall-sit"]

    ex = create_exercise("wall-sit", user_weight_kg=70.0)
    assert isinstance(ex, HoldExercise)
    assert ex.kind == ExerciseKind.HOLD
    assert ex.met_value == 3.0

    t0 = datetime(2026, 1, 1, 12, 0, 0)
    for sec in range(11):
        ex.process_frame(_wall_sit_pose(t0 + timedelta(seconds=sec), knee_deg=90.0, back_deg=88.0))
    holds = ex.finalize()
    assert len(holds) == 1
    assert holds[0].duration_seconds == pytest.approx(10.0)

    # Standing straight is rejected with the file's message
    valid, msg = ex.check_form(_wall_sit_pose(t0, knee_deg=175.0, back_deg=88.0))
    assert (valid, msg) == (False, "Bend knees to 90 degrees")


@pytest.mark.parametrize(
    ("mutate", "expected"),
    [
        (lambda d: d.update(kind="timer"), "kind: must be 'reps' or 'hold'"),
        (lambda d: d.pop("hold"), "hold: is missing"),
        (lambda d: d["hold"].update(rules=[]), "hold.rules: needs at least one rule"),
        (lambda d: d["hold"].update(end_seconds=0.2), "hold.end_seconds: is below grace_seconds"),
        (lambda d: d["hold"].update(unknown=1), r"unknown setting\(s\): unknown"),
        (
            lambda d: d["hold"]["rules"][0].update(grace_seconds=0.5),
            r"hold\.rules\[1\]: unknown setting\(s\): grace_seconds",
        ),
        (
            lambda d: d["hold"]["rules"][0].update(required=False),
            r"hold\.rules\[1\]: unknown setting\(s\): required",
        ),
        (
            lambda d: d["hold"]["rules"][0]["pose"]["back"].update(min_change=5),
            r"hold\.rules\[1\]\.pose:.*no start state",
        ),
        (
            lambda d: d["hold"]["rules"][0].update(when={"back": {"min_change": 5}}),
            r"hold\.rules\[1\]\.when:.*no start state",
        ),
    ],
)
def test_bad_hold_file_names_file_and_setting(tmp_path, mutate, expected):
    data = yaml.safe_load(WALL_SIT)
    mutate(data)
    path = tmp_path / "bad-hold.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(DefinitionError, match=f"bad-hold\\.yaml:.*{expected}"):
        load_definition(path)


@pytest.mark.parametrize("joint", ["ankle", "hip"])
def test_plank_reports_low_confidence_for_unclear_joints(joint):
    """Unclear ankles or hips must not be judged as valid or bad form."""
    from .test_plank import make_plank_pose

    pose = make_plank_pose(1, datetime(2026, 1, 1))
    for side in ("left", "right"):
        pose.landmarks[f"{side}_{joint}"].confidence = 0.05
        pose.world_landmarks[f"{side}_{joint}"].confidence = 0.05
    is_valid, feedback = create_exercise("plank").check_form(pose)
    assert is_valid is False
    assert "Low pose confidence" in feedback


@pytest.mark.parametrize("hip_offset_y", [-0.02, -0.04])
def test_plank_slight_pike_below_160_says_lower_hips(hip_offset_y):
    """Body angle < 160° with hip slightly above the line must say 'Lower your hips'."""
    from .test_plank import make_plank_pose

    pose = make_plank_pose(1, datetime(2026, 1, 1), hip_offset_y=hip_offset_y)
    # Force world hip angle to ~150° while keeping image hip slightly above line (within ±0.087).
    for side in ("left", "right"):
        pose.world_landmarks[f"{side}_hip"].y = -0.15
    is_valid, feedback = create_exercise("plank").check_form(pose)
    assert (is_valid, feedback) == (False, "Lower your hips")


def test_plank_slight_sag_below_160_says_lift_hips():
    """Body angle < 160° with hip slightly below the line must say 'Lift your hips'."""
    from .test_plank import make_plank_pose

    pose = make_plank_pose(1, datetime(2026, 1, 1), hip_offset_y=0.02)
    for side in ("left", "right"):
        pose.world_landmarks[f"{side}_hip"].y = 0.15
    is_valid, feedback = create_exercise("plank").check_form(pose)
    assert (is_valid, feedback) == (False, "Lift your hips")


def test_hold_example_in_guide_parses():
    guide = Path(__file__).parents[2] / "docs" / "creating-exercises.md"
    blocks = guide.read_text(encoding="utf-8").split("```yaml\n")
    hold_yaml = next(block.split("```")[0] for block in blocks[1:] if "name: wall-sit" in block)
    assert parse_definition(yaml.safe_load(hold_yaml)).name == "wall-sit"
