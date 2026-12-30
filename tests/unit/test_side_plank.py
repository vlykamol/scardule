"""Tests for the built-in side plank file and for timing each side separately."""

from datetime import datetime, timedelta

import pytest

from activity_intelligence.app.cli import format_session_summary
from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import HoldExercise, create_exercise
from activity_intelligence.tracking import parse_definition

T0 = datetime(2026, 1, 1)
FPS = 10
OTHER = {"left": "right", "right": "left"}

# x, y in the picture. "low" and "top" are the sides nearer to and further from the floor.
SIDE_PLANK = {
    "low": {
        "shoulder": (0.28, 0.52),
        "elbow": (0.28, 0.72),
        "wrist": (0.34, 0.72),
        "hip": (0.55, 0.60),
        "knee": (0.69, 0.66),
        "ankle": (0.82, 0.72),
    },
    "top": {
        "shoulder": (0.28, 0.36),
        "elbow": (0.32, 0.44),
        "wrist": (0.46, 0.50),
        "hip": (0.55, 0.48),
        "knee": (0.69, 0.56),
        "ankle": (0.82, 0.62),
    },
}
STRAIGHT_ARM = {("low", "elbow"): (0.28, 0.64), ("low", "wrist"): (0.28, 0.76)}
RAISED_ARM = {("top", "elbow"): (0.28, 0.20), ("top", "wrist"): (0.28, 0.08)}
HIPS_DOWN = {("low", "hip"): (0.55, 0.74), ("top", "hip"): (0.55, 0.62)}
ROLLED = {("top", "shoulder"): (0.34, 0.47)}
# Seen from the side the shoulders are almost in line, so one is only just above the other
SIDE_VIEW_FRONT_PLANK = {
    ("top", joint): (x + 0.005, y - 0.027) for joint, (x, y) in SIDE_PLANK["low"].items()
}
STANDING = {
    (side, joint): (0.45 + dx, y)
    for side, dx in (("low", 0.0), ("top", 0.1))
    for joint, y in {
        "shoulder": 0.25,
        "elbow": 0.40,
        "wrist": 0.52,
        "hip": 0.55,
        "knee": 0.75,
        "ankle": 0.92,
    }.items()
}


def pose(at, side="left", moved=None, *, bent_knees=False, hidden=()):
    """A side plank on `side`, with some joints moved or hidden."""
    moved = moved or {}
    names = {"low": side, "top": OTHER[side]}
    image = {
        f"{names[level]}_{joint}": Landmark(
            *moved.get((level, joint), xy), 0.0, 0.1 if (level, joint) in hidden else 0.95
        )
        for level, joints in SIDE_PLANK.items()
        for joint, xy in joints.items()
    }
    hip_y = -0.35 if moved is HIPS_DOWN else 0.0
    straight = {
        "shoulder": (-0.6, 0.0),
        "elbow": (-0.6, -0.25),
        "wrist": (-0.45, -0.25),
        "hip": (0.0, hip_y),
        "knee": (0.3, 0.25 if bent_knees else 0.0),
        "ankle": (0.6, 0.0),
    }
    world = {
        name: Landmark(*straight[name.split("_")[1]], 0.0, point.confidence)
        for name, point in image.items()
    }
    return PoseResult(1, T0 + timedelta(seconds=at), image, 0.95, world)


def run(*parts):
    """Run (seconds, pose options) parts and return the exercise and its holds."""
    exercise = create_exercise("side-plank")
    holds, frame = [], 0
    for seconds, options in parts:
        for _ in range(round(seconds * FPS)):
            holds += exercise.process_frame(pose(frame / FPS, **options)).new_holds
            frame += 1
    holds += exercise.finalize()
    assert holds == exercise.hold_events
    return exercise, [(hold.side, round(hold.duration_seconds, 1)) for hold in holds]


LEFT = {"side": "left"}
RIGHT = {"side": "right"}


def test_each_side_is_timed_separately_with_any_arm_position():
    exercise, holds = run(
        (10, LEFT), (10, {**LEFT, "moved": RAISED_ARM}), (22, {**RIGHT, "moved": STRAIGHT_ARM})
    )
    assert [side for side, _ in holds] == ["left", "right"]
    assert [seconds for _, seconds in holds] == pytest.approx([20, 22], abs=0.2)

    summary = exercise.get_summary()
    assert summary["left_total_seconds"] == pytest.approx(20, abs=0.2)
    assert summary["right_best_seconds"] == pytest.approx(22, abs=0.2)
    assert summary["side_difference_seconds"] == pytest.approx(2, abs=0.3)
    assert summary["done_right_percent"] == 100
    assert "Side Difference:" in format_session_summary(summary)


def test_brief_left_right_mix_up_does_not_split_a_hold():
    _, holds = run((5, LEFT), (0.4, RIGHT), (5, LEFT))
    assert holds == [("left", pytest.approx(10.4, abs=0.2))]


def test_flicker_while_changing_side_does_not_delay_the_new_hold():
    changing = [
        part for _ in range(3) for part in ((0.6, RIGHT), (0.1, {**RIGHT, "moved": ROLLED}))
    ]
    _, holds = run((5, LEFT), *changing, (5, RIGHT))
    assert holds == [("left", pytest.approx(5, abs=0.2)), ("right", pytest.approx(7.1, abs=0.2))]


def test_getting_up_to_change_side_is_not_timed():
    _, holds = run((10, LEFT), (2, {"moved": STANDING}), (10, RIGHT))
    assert holds == [("left", pytest.approx(10, abs=0.2)), ("right", pytest.approx(10, abs=0.2))]


def test_ending_just_after_a_mix_up_does_not_credit_the_wrong_side():
    _, holds = run((5, LEFT), (0.8, RIGHT))
    assert holds == [("left", pytest.approx(5, abs=0.2))]


@pytest.mark.parametrize(
    ("options", "tip"),
    [
        ({"moved": SIDE_VIEW_FRONT_PLANK}, "Stack your shoulders"),
        ({"moved": ROLLED}, "Stack your shoulders"),
        ({"moved": HIPS_DOWN}, "Lift your hips"),
        ({"moved": STANDING}, "Get into a side plank, facing the camera"),
        ({"bent_knees": True}, "Straighten your knees"),
        ({"hidden": [("low", "shoulder")]}, "Low pose confidence"),
        ({"hidden": [("top", "shoulder")]}, "Low pose confidence"),
    ],
)
@pytest.mark.parametrize("side", ["left", "right"])
def test_other_poses_add_no_time_and_explain_why(side, options, tip):
    exercise, holds = run((5, {"side": side, **options}))
    assert holds == []
    assert exercise.check_form(pose(0, side, **options))[1].startswith(tip)


def test_hidden_upper_hip_and_legs_do_not_matter():
    hidden = [("top", joint) for joint in ("hip", "knee", "ankle")]
    _, holds = run((5, {**RIGHT, "hidden": hidden}))
    assert holds == [("right", pytest.approx(5, abs=0.2))]


def test_the_side_is_shown_and_reset_clears_it():
    exercise = create_exercise("side-plank")
    first = exercise.process_frame(pose(0, "right"))
    assert first.feedback == "Starting right side hold..."
    for frame in range(1, 30):
        status = exercise.process_frame(pose(frame / FPS, "right"))
    assert status.progress_label == "Hold (right): 2.9s"
    exercise.process_frame(pose(3, "left"))
    exercise.reset()
    assert exercise.finalize() == []
    assert exercise.get_summary()["right_total_seconds"] == 0


def test_unclear_side_is_not_timed_even_if_no_rule_needs_it():
    exercise = HoldExercise(
        parse_definition(
            {
                "name": "leg-hold",
                "display_name": "Leg hold",
                "kind": "hold",
                "met": 3,
                "measurements": {"knee": {"angle": ["hip", "knee", "ankle"]}},
                "hold": {
                    "per_side": True,
                    "rules": [{"pose": {"knee": {"min": 155}}, "message": "Straighten"}],
                },
            }
        )
    )
    for frame in range(30):
        exercise.process_frame(pose(frame / FPS, hidden=[("top", "shoulder")]))
    assert exercise.finalize() == []


def test_front_plank_has_no_sides():
    assert "left_total_seconds" not in create_exercise("plank").get_summary()
