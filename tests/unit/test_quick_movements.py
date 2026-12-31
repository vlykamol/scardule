"""A movement too quick to be a rep, such as a dip while walking, is ignored."""

from datetime import datetime, timedelta

import pytest

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import create_exercise

FPS = 20


def squat_pose(down, at):
    hip = (0.35, 0.7) if down else (0.5, 0.5)
    points = {
        "shoulder": (hip[0] + (0.05 if down else 0), hip[1] - 0.3),
        "hip": hip,
        "knee": (0.5, 0.7),
        "ankle": (0.5, 0.9),
    }
    marks = {f"left_{name}": Landmark(x, y, 0.0, 0.9) for name, (x, y) in points.items()}
    return PoseResult(1, datetime(2026, 1, 1) + timedelta(seconds=at), marks, 0.9, marks)


@pytest.mark.parametrize(("seconds_down", "reps"), [(0.5, 0), (1.2, 1)])
def test_only_a_squat_that_takes_long_enough_is_counted(seconds_down, reps):
    exercise = create_exercise("squat")
    frames = [False] * FPS + [True] * round(seconds_down * FPS) + [False] * FPS
    for number, down in enumerate(frames):
        exercise.process_frame(squat_pose(down, number / FPS))

    summary = exercise.get_summary()
    assert (summary["total_reps"], summary["missed"]) == (reps, {})


def test_a_quick_movement_does_not_stop_the_next_squat():
    exercise = create_exercise("squat")
    frames = [False] * FPS + [True] * 8 + [False] * 8 + [True] * 30 + [False] * FPS
    for number, down in enumerate(frames):
        exercise.process_frame(squat_pose(down, number / FPS))

    assert exercise.get_summary()["total_reps"] == 1
