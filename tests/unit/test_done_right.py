"""Tests for the percentage of an exercise that was done right."""

from datetime import datetime, timedelta

import pytest

from activity_intelligence.app.cli import format_session_summary
from activity_intelligence.core.types import done_right_percent
from activity_intelligence.exercises import create_exercise

from .test_plank import make_plank_pose
from .test_rep_counting import PushUps

T0 = datetime(2026, 1, 1)


@pytest.mark.parametrize(
    ("good", "missed", "expected"), [(0, 0, None), (0, 2, 0), (3, 1, 75), (999, 1, 99), (5, 0, 100)]
)
def test_percent(good, missed, expected):
    assert done_right_percent(good, missed) == expected


def test_push_ups_report_share_done_right_and_why_others_missed():
    push_ups = PushUps()
    for _ in range(3):
        push_ups.do(85)
    assert push_ups.summary["done_right_percent"] == 100

    assert push_ups.do(120).secondary_text == "Done right: 75% (3 of 4) - go lower"
    bent = push_ups.do(85, hips_bent=True)
    assert bent.secondary_text == "Done right: 60% (3 of 5) - keep your body straight"
    assert push_ups.do(85).secondary_text == "Done right: 66% (4 of 6)"

    assert (push_ups.summary["total_reps"], push_ups.summary["attempts"]) == (4, 6)
    assert push_ups.summary["missed"] == {"go lower": 1, "keep your body straight": 1}
    text = format_session_summary(push_ups.summary)
    assert "66% (4 of 6 attempts)" in text
    assert "Missed 1x: go lower" in text

    push_ups.exercise.reset()
    assert push_ups.summary["done_right_percent"] is None
    assert "Done Right" not in format_session_summary(push_ups.summary)


@pytest.mark.parametrize(
    ("deepest", "kwargs"),
    [
        pytest.param(120, {"shoulder_drops": False}, id="moving an arm during setup"),
        pytest.param(120, {"confidence": 0.3}, id="pose unclear"),
        pytest.param(145, {}, id="tiny elbow movement"),
    ],
)
def test_other_movements_are_not_attempts(deepest, kwargs):
    push_ups = PushUps()
    push_ups.do(170)
    push_ups.do(deepest, **kwargs)
    push_ups.do(170)
    assert push_ups.summary["attempts"] == 0


def run_plank(*parts):
    """Run (seconds, pose options) parts at 10 frames per second."""
    exercise = create_exercise("plank")
    frame = 0
    for seconds, kwargs in parts:
        for _ in range(seconds * 10):
            exercise.process_frame(
                make_plank_pose(frame, T0 + timedelta(seconds=frame / 10), **kwargs)
            )
            frame += 1
    exercise.finalize()
    return exercise.get_summary()


SAGGING = {"hip_offset_y": 0.18}


@pytest.mark.parametrize(
    ("parts", "expected"),
    [
        pytest.param([(10, {})], 100, id="good throughout"),
        pytest.param([(8, {}), (2, SAGGING), (8, {})], 88, id="sagged for 2 of 18 seconds"),
        pytest.param([(8, {}), (2, {"confidence": 0.1}), (8, {})], 100, id="could not see"),
        pytest.param([(10, {}), (5, {"horizontal_deg": 85.0})], 100, id="stood up at the end"),
        pytest.param([(5, {"horizontal_deg": 85.0})], None, id="never planked"),
    ],
)
def test_plank_reports_share_of_time_in_good_form(parts, expected):
    summary = run_plank(*parts)
    assert summary["done_right_percent"] == expected
    assert ("Done Right" in format_session_summary(summary)) == (expected is not None)
