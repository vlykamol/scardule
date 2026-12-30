"""Tests that a rep counts only after passing every state, as the exercise file describes."""

import math
from datetime import datetime, timedelta

import pytest

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import StateExercise
from activity_intelligence.tracking import parse_definition

T0 = datetime(2026, 1, 1)


def state(pose, previous, following, **settings):
    return {"pose": {"knee": pose}, "previous": previous, "next": following, **settings}


def definition(**changes):
    """A made-up exercise with four states, using one knee angle and the ankle's height."""
    data = {
        "name": "sample",
        "display_name": "Sample",
        "met": 5,
        "measurements": {
            "knee": {"angle": ["hip", "knee", "ankle"]},
            "ankle_y": {"y": "ankle"},
        },
        "depth": "knee",
        "start": "up",
        "states": {
            "up": state({"min": 150}, "rising", "going down"),
            "going down": state({"max": 130}, "up", "down"),
            "down": state({"max": 90}, "going down", "rising", missed="go lower"),
            "rising": state({"min": 110}, "down", "up"),
        },
    }
    for name, settings in changes.pop("states", {}).items():
        data["states"][name].update(settings)
    return parse_definition({**data, **changes})


class Person:
    """Feeds an exercise frames, with the knee at a given angle for a given time."""

    def __init__(self, fps=20, **changes):
        self.exercise = StateExercise(definition(**changes))
        self.fps = fps
        self.now = T0
        self.reps = []

    def hold(self, angle, seconds=0.2, ankle_y=0.9, confidence=1.0):
        theta = math.radians(angle)
        points = {
            "hip": (0.0, 0.0),
            "knee": (0.0, 0.4),
            "ankle": (0.4 * math.sin(theta), 0.4 - 0.4 * math.cos(theta)),
        }
        world = {f"left_{k}": Landmark(x, y, 0.0, 1.0) for k, (x, y) in points.items()}
        image = {"left_ankle": Landmark(0.5, ankle_y, 0.0, 1.0)}
        for _ in range(round(seconds * self.fps)):
            status = self.exercise.process_frame(PoseResult(1, self.now, image, confidence, world))
            self.reps += status.new_reps
            self.now += timedelta(seconds=1 / self.fps)
        return status

    def rep(self, *middle):
        for angle in (170, 120, *(middle or (80, 120))):
            self.hold(angle)
        return self.hold(170)

    @property
    def summary(self):
        return self.exercise.get_summary()


def test_rep_counts_once_after_every_state():
    person = Person()
    seen = [person.hold(angle).state for angle in (170, 120, 80, 120)]
    assert seen == ["up", "going down", "down", "rising"]
    assert person.reps == []
    status = person.hold(170, seconds=1)
    assert (status.state, status.progress) == ("up", 1.0)

    (rep,) = person.reps
    assert rep.duration_seconds == pytest.approx(0.6)
    assert rep.max_depth == pytest.approx(80)
    assert (rep.posture_valid, rep.feedback) == (True, "Good rep!")


@pytest.mark.parametrize("fps", [8, 15, 30, 60])
def test_count_does_not_depend_on_frame_rate(fps):
    person = Person(fps=fps, states={"down": {"min_seconds": 0.1}})
    for _ in range(4):
        for angle in (170, 120, 80, 120):
            person.hold(angle, 0.5)
    person.hold(170)
    assert len(person.reps) == 4


def test_skipping_a_state_is_a_miss_with_its_tip():
    person = Person()
    status = person.rep(100, 120)
    assert person.reps == []
    assert status.secondary_text == "Done right: 0% (0 of 1) - go lower"
    person.rep()
    assert (person.summary["total_reps"], person.summary["missed"]) == (1, {"go lower": 1})


def test_must_begin_in_the_start_state():
    person = Person()
    person.hold(80)
    assert person.hold(120).state == "get ready"
    person.hold(170)
    assert person.summary["attempts"] == 0


@pytest.mark.parametrize(("seconds", "reps"), [(0.3, 0), (0.7, 1)])
def test_state_must_be_held_for_min_seconds(seconds, reps):
    person = Person(states={"down": {"min_seconds": 0.5}})
    person.hold(170)
    person.hold(120)
    person.hold(80, seconds)
    person.hold(120, 1.0)  # Time outside the pose does not count towards it
    person.hold(170)
    assert len(person.reps) == reps


def test_one_misread_frame_does_not_end_a_state_early():
    person = Person(states={"down": {"min_seconds": 0.3}})
    person.hold(170)
    person.hold(120)
    person.hold(80, 0.1)
    person.hold(140, 0.05)
    assert person.hold(80, 0.5).state == "down"
    person.hold(120)
    person.hold(170)
    assert len(person.reps) == 1


def test_start_state_can_require_being_held():
    person = Person(states={"up": {"min_seconds": 1}})
    person.rep()
    assert person.summary["attempts"] == 0
    person.hold(170, 1.2)
    person.hold(120)
    person.hold(80)
    person.hold(120)
    person.hold(170)
    assert len(person.reps) == 1


def test_state_must_not_last_longer_than_max_seconds():
    person = Person(states={"down": {"max_seconds": 1}})
    person.hold(170)
    person.hold(120)
    person.hold(80, 2)
    person.hold(120)
    person.hold(170)
    assert person.reps == []
    assert person.summary["missed"] == {"down took too long": 1}


def form(**settings):
    return [{"pose": {"ankle_y": {"min": 0.8}}, "message": "feet down", **settings}]


def one_rep_with_feet_up(person, seconds):
    person.hold(170)
    person.hold(120)
    status = person.hold(80, seconds, ankle_y=0.5)
    person.hold(80)
    person.hold(120)
    person.hold(170)
    return status


def test_bad_form_stops_a_rep_counting():
    person = Person(form=form(grace_seconds=0.2))
    status = one_rep_with_feet_up(person, 0.1)
    assert (status.feedback, status.is_error) == ("feet down", True)
    assert len(person.reps) == 1  # Brief enough to forgive

    one_rep_with_feet_up(person, 0.5)
    assert len(person.reps) == 1
    assert person.summary["missed"] == {"feet down": 1}


def test_optional_form_rule_counts_the_rep_but_not_as_done_right():
    person = Person(form=form(required=False))
    one_rep_with_feet_up(person, 0.5)
    (rep,) = person.reps
    assert (rep.posture_valid, rep.feedback) == (False, "feet down")
    assert (person.summary["valid_reps"], person.summary["done_right_percent"]) == (0, 0)


def test_changes_are_measured_from_the_start_state():
    person = Person(
        states={"down": {"pose": {"knee": {"max": 90}, "ankle_y": {"max_change": -0.1}}}}
    )
    person.rep()
    assert person.reps == []
    person.hold(120)
    person.hold(80, ankle_y=0.7)
    person.hold(120)
    person.hold(170)
    assert len(person.reps) == 1


def test_start_state_can_require_coming_back_to_the_same_place():
    """The change applies on the way back, not when first getting into position."""
    back = {"up": {"pose": {"knee": {"min": 150}, "ankle_y": {"min": 0.0, "max_change": 0.05}}}}
    person = Person(states=back)
    for angle in (170, 120, 80, 120):
        person.hold(angle, ankle_y=0.5)
    person.hold(170, ankle_y=0.7)
    assert person.reps == []
    person.hold(170, ankle_y=0.52)
    assert len(person.reps) == 1


@pytest.mark.parametrize(
    ("attempt", "attempts"),
    [
        ({"during": {"knee": {"max": 95}}}, 0),
        ({"during": {"knee": {"max": 105}}}, 1),
        ({"always": {"ankle_y": {"max": 0.8}}}, 0),
        ({"always": {"ankle_y": {"max": 1.0}}}, 1),
    ],
)
def test_other_movements_are_not_missed_reps(attempt, attempts):
    person = Person(attempt=attempt)
    person.rep(100, 120)
    assert person.summary["attempts"] == attempts


@pytest.mark.parametrize(("seconds", "reps"), [(0.5, 1), (2.0, 0)])
def test_short_tracking_loss_is_forgiven_but_a_long_one_is_not(seconds, reps):
    person = Person()
    person.hold(170)
    person.hold(120)
    person.hold(80)
    status = person.hold(80, seconds, confidence=0.1)
    assert status.is_error
    assert "Low pose confidence" in status.feedback
    person.hold(120)
    person.hold(170)
    assert len(person.reps) == reps
    assert person.summary["attempts"] == reps


def test_no_person_and_clock_going_backwards_are_safe():
    person = Person()
    assert person.exercise.process_frame(PoseResult(1, T0, {}, 0.0)).state == "get ready"
    person.hold(170)
    person.now -= timedelta(seconds=5)
    person.hold(120)
    assert person.rep().progress == 1.0


def test_hints_and_reset():
    person = Person(states={"up": {"hint": "stand tall"}})
    assert person.hold(100).feedback == "stand tall"
    person.rep()
    session = person.exercise.session_id
    person.hold(120)
    person.exercise.reset()
    assert person.exercise.session_id != session
    assert person.exercise.rep_events == []
    assert person.summary["done_right_percent"] is None
    assert person.hold(80).state == "get ready"


def test_debug_log_shows_measurements_for_tuning(caplog):
    with caplog.at_level("DEBUG"):
        Person().rep()
    assert "State down: knee=80.00, ankle_y=0.90" in caplog.text


def test_a_rep_starts_only_in_good_form_also_after_an_ignored_movement():
    person = Person(form=form(grace_seconds=9), attempt={"during": {"knee": {"max": 50}}})
    assert person.hold(170, ankle_y=0.5).state == "get ready"
    person.rep(100, 120)
    person.hold(120)
    person.hold(100)
    assert person.hold(170, ankle_y=0.5).state == "get ready"
    assert person.hold(170).state == "up"


def test_time_when_the_person_was_not_visible_is_not_bad_form():
    person = Person(form=form(grace_seconds=0.2))
    person.hold(170)
    person.hold(120)
    person.hold(80, 0.05, ankle_y=0.5)
    person.hold(80, 0.6, confidence=0.1)
    person.hold(80)
    person.hold(120)
    person.hold(170)
    assert len(person.reps) == 1
