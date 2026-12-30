"""Tests for loading and checking exercise files."""

import copy
from datetime import datetime
from pathlib import Path

import pytest
import yaml

from activity_intelligence.app import cli
from activity_intelligence.core.types import JOINT_NAMES, Landmark, PoseResult
from activity_intelligence.exercises import (
    available_exercises,
    create_exercise,
    load_exercise_folder,
)
from activity_intelligence.exercises.registry import BUILT_IN_FOLDER
from activity_intelligence.pose.mediapipe_estimator import LANDMARK_NAMES
from activity_intelligence.tracking import DefinitionError, load_definition, parse_definition
from activity_intelligence.tracking.measurements import Measurement

from .test_exercises import isolated_registry  # noqa: F401

CURL = """
name: curl
display_name: Biceps Curl
met: 3.5
measurements:
  elbow: {angle: [shoulder, elbow, wrist]}
depth: elbow
start: down
states:
  down: {pose: {elbow: {min: 150}}, previous: up, next: up}
  up: {pose: {elbow: {max: 60}}, previous: down, next: down}
"""


@pytest.fixture
def curl():
    return yaml.safe_load(CURL)


def change(data, path, value):
    """Set (or delete, if value is None) one setting, given its dotted path."""
    *parents, last = path.split(".")
    for key in parents:
        data = data[key]
    if value is None:
        del data[last]
    else:
        data[last] = value


def test_defaults_and_state_order(curl):
    definition = parse_definition(curl)
    assert [state.name for state in definition.states] == ["down", "up"]
    assert definition.min_confidence == 0.5
    assert definition.states[1].max_seconds is None
    assert definition.form == ()


def test_measurements_use_the_same_joints_as_the_estimator():
    assert set(LANDMARK_NAMES.values()) == JOINT_NAMES


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        ("met", None, "met: is missing"),
        ("met", 0, "met: must be above 0"),
        ("met", True, "met: must be a number"),
        ("met", float("nan"), "met: must be a number"),
        ("name", "Biceps Curl", "name: use small letters"),
        ("colour", "red", r"unknown setting\(s\): colour"),
        ("depth", "knee", "depth: unknown measurement 'knee'"),
        ("start", "middle", "start: unknown state 'middle'"),
        ("states", [], "states: expected a group"),
        ("states", {}, "at least 2 states"),
        ("states.up.previous", None, "states.up.previous: is missing"),
        ("states.up.next", "top", "states.up.next: unknown state 'top'"),
        ("states.up.previous", "up", "states.down.next is 'up', but states.up.previous is 'up'"),
        ("states.up.min_seconds", -1, "states.up.min_seconds: must be at least 0"),
        ("states.down.max_seconds", 5, "states.down.max_seconds: resting"),
        ("states.up.pose", {}, "states.up.pose: needs at least one"),
        ("states.up.pose.knee", {"max": 1}, "states.up.pose.knee: unknown measurement"),
        ("states.up.pose.elbow", {}, "states.up.pose.elbow: needs min, max"),
        ("states.up.pose.elbow", {"maximum": 60}, "elbow: unknown setting"),
        ("states.up.pose.elbow", {"min": 60, "max": 50}, "min is above max"),
        ("states.up.pose.elbow", {"min": 100}, "staying still would count reps"),
        ("states.down.pose.elbow", {"min_change": 5}, "changes are measured from the start"),
        ("measurements.elbow", {"angle": ["shoulder", "elbow"]}, "elbow.angle: needs 3 joint"),
        ("measurements.elbow", {"angle": ["a", "elbow", "wrist"]}, "unknown joint 'a'"),
        ("measurements.elbow", {"angle": [["x"], "elbow", "wrist"]}, "unknown joint"),
        ("measurements.elbow", {"side": "left"}, "exactly one of: angle"),
        ("measurements.elbow.side", "both", "side: must be auto"),
        ("measurements.elbow.relative_to", ["hip", "knee"], "only works with"),
        ("form", {"pose": {}}, "form: must be a list"),
        ("form", [{"pose": {"elbow": {"min": 1}}}], r"form\[1\].message: is missing"),
        ("attempt", {"sometimes": {}}, "attempt: unknown setting"),
        ("lost_seconds", 0, "lost_seconds: must be above 0"),
    ],
)
def test_mistakes_are_explained(curl, path, value, message):
    change(curl, path, value)
    with pytest.raises(DefinitionError, match=message):
        parse_definition(curl)


def test_max_seconds_must_allow_min_seconds(curl):
    curl["states"]["up"].update(min_seconds=2, max_seconds=1)
    with pytest.raises(DefinitionError, match="is below min_seconds"):
        parse_definition(curl)


def test_states_must_form_one_loop(curl):
    pose = {"elbow": {"min": 1}}
    curl["states"]["a"] = {"pose": pose, "previous": "b", "next": "b"}
    curl["states"]["b"] = {"pose": pose, "previous": "a", "next": "a"}
    with pytest.raises(DefinitionError, match="never reached from 'down': a, b"):
        parse_definition(curl)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "expected a group of settings"),
        ("a: [", "cannot read exercise file"),
        (CURL + "met: 9\n", "'met' is given twice"),
        ("? [a, b]\n: 1\n", "cannot read exercise file|must be text"),
        ("name: !!python/object/apply:os.getcwd []\n", "cannot read exercise file"),
        (b"\xff\xfe\x00", "cannot read exercise file"),
    ],
)
def test_broken_files_name_the_file(tmp_path, text, message):
    path = tmp_path / "bad.yaml"
    path.write_bytes(text if isinstance(text, bytes) else text.encode())
    with pytest.raises(DefinitionError, match=message) as error:
        load_definition(path)
    assert "bad.yaml" in str(error.value)


def test_built_in_files_are_registered():
    names = {load_definition(path).name for path in BUILT_IN_FOLDER.glob("*.yaml")}
    assert {"push-up", "squat", "pull-up", "crunch"} <= names <= set(available_exercises())


def test_folder_adds_and_customises_exercises(isolated_registry, tmp_path):  # noqa: F811
    (tmp_path / "curl.yaml").write_text(CURL)
    push_up = (BUILT_IN_FOLDER / "push-up.yaml").read_text().replace("met: 8.0", "met: 3.8")
    (tmp_path / "mine.yml").write_text(push_up)
    (tmp_path / "notes.txt").write_text("not an exercise")

    assert load_exercise_folder(tmp_path) == ["curl", "push-up"]
    assert create_exercise("curl").display_name == "Biceps Curl"
    assert create_exercise("push-up").met_value == 3.8


def test_nothing_is_registered_if_any_file_is_wrong(isolated_registry, tmp_path):  # noqa: F811
    with pytest.raises(DefinitionError, match="no .yaml exercise files"):
        load_exercise_folder(tmp_path)
    (tmp_path / "a.yaml").write_text(CURL)
    (tmp_path / "b.yaml").write_text(CURL)
    with pytest.raises(DefinitionError, match="b.yaml: name 'curl' is already used by a.yaml"):
        load_exercise_folder(tmp_path)
    assert "curl" not in available_exercises()


def make_pose(points, world=None, visibility=1.0):
    """Points are x, y in the picture; frames are twice as wide as they are high."""
    image, meters = (
        {name: Landmark(x, y, 0.0, visibility) for name, (x, y) in p.items()}
        for p in (points, world or points)
    )
    return PoseResult(1, datetime(2026, 1, 1), image, 1.0, meters, aspect_ratio=2.0)


ARM = {
    "left_shoulder": (0.2, 0.2),
    "left_elbow": (0.2, 0.4),
    "left_wrist": (0.3, 0.4),
    "right_shoulder": (0.5, 0.2),
    "right_elbow": (0.5, 0.3),
    "right_wrist": (0.5, 0.4),
}


@pytest.mark.parametrize(
    ("measurement", "expected"),
    [
        (Measurement("angle", ("shoulder", "elbow", "wrist"), "left"), 90.0),
        (Measurement("angle", ("shoulder", "elbow", "wrist"), "right"), 180.0),
        (Measurement("angle", ("shoulder", "elbow", "wrist"), "average"), 135.0),
        (Measurement("tilt", ("shoulder", "wrist"), "left"), 45.0),
        (Measurement("drop", ("shoulder", "wrist"), "left"), 0.2),
        (Measurement("drop", ("wrist", "shoulder"), "left"), -0.2),
        (Measurement("across", ("left_wrist", "right_wrist")), 0.4),
        (Measurement("distance", ("elbow", "wrist"), "left"), 0.2),
        (Measurement("x", ("wrist",), "left"), 0.3),
        (Measurement("y", ("wrist",), "left"), 0.4),
        (
            Measurement(
                "drop", ("shoulder", "wrist"), "left", relative_to=("shoulder", "elbow", "wrist")
            ),
            0.5,
        ),
        (Measurement("y", ("knee",)), None),
        (Measurement("drop", ("wrist", "wrist"), relative_to=("wrist", "wrist")), None),
        (Measurement("angle", ("elbow", "elbow", "wrist")), None),
    ],
)
def test_measurements(measurement, expected):
    value = measurement.measure(make_pose(ARM))
    assert value == (None if expected is None else pytest.approx(expected))


def test_hidden_joints_are_unknown_and_auto_picks_the_clearer_side():
    pose = make_pose(ARM, visibility=0.4)
    assert Measurement("y", ("wrist",), min_visibility=0.5).measure(pose) is None
    clearer = copy.deepcopy(pose)
    clearer.landmarks["left_wrist"].confidence = 0.9
    clearer.landmarks["left_wrist"].y = 0.7
    assert Measurement("y", ("wrist",)).measure(clearer) == 0.7


def test_command_line_loads_your_own_exercises(isolated_registry, monkeypatch, tmp_path, capsys):  # noqa: F811
    (tmp_path / "curl.yaml").write_text(CURL)
    started = []

    class FakeLoop:
        def __init__(self, **settings):
            started.append(settings["exercise_name"])

        def run(self, max_frames):
            return {}

        def close(self):
            pass

    monkeypatch.setattr(cli, "build_camera_loop", FakeLoop)
    args = ["prog", "--camera", "--exercise-dir", str(tmp_path), "--exercise", "curl"]
    monkeypatch.setattr("sys.argv", args)
    cli.main()
    assert started == ["curl"]

    (tmp_path / "curl.yaml").write_text(CURL.replace("met: 3.5", "met: lots"))
    with pytest.raises(SystemExit) as error:
        cli.main()
    assert "curl.yaml: met: must be a number, got 'lots'" in str(error.value)


def test_example_in_the_guide_works():
    guide = Path(__file__).parents[2] / "docs" / "creating-exercises.md"
    example = guide.read_text(encoding="utf-8").split("```yaml\n")[1].split("```")[0]
    assert parse_definition(yaml.safe_load(example)).name == "curl"
