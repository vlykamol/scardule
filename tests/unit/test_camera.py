"""The camera section of an exercise file, and changing it from the video tester."""

import json

import pytest

from activity_intelligence.devtools.camera import read_camera, write_camera
from activity_intelligence.exercises import available_exercises, create_exercise
from activity_intelligence.exercises.registry import BUILT_IN_FOLDER
from activity_intelligence.tracking.definition import DefinitionError, load_definition_text

from .test_video_tester import fetch, post, server  # noqa: F401

FILE = """# My exercise
name: test
kind: hold
met: 2.0
display_name: Test
orientation: landscape  # a comment
{camera}
measurements:
  hip: {{angle: [shoulder, hip, ankle]}}
hold:
  rules:
    - pose: {{hip: {{min: 160}}}}
      message: straight
"""

CAMERA = """camera:
  view: side  # from the side
  # about the hint
  hint: Side view
  visible:
    - shoulder  # one
    - hip
  top_margin: 0.1  # room
"""

SETTINGS = {
    "orientation": "landscape",
    "view": "side",
    "hint": "Side view",
    "visible": ["shoulder", "hip"],
    "top_margin": 0.1,
}


@pytest.mark.parametrize(
    ("name", "view", "visible", "margin"),
    [
        ("squat", "side", "shoulder hip knee ankle", 0.02),
        ("push-up", "side", "shoulder elbow wrist hip ankle", 0.02),
        ("pull-up", "either", "wrist elbow shoulder hip", 0.25),
        ("crunch", "side", "shoulder hip knee", 0.02),
        ("plank", "side", "shoulder hip ankle", 0.02),
        ("side-plank", "front", "shoulder hip ankle", 0.02),
    ],
)
def test_built_in_exercises_say_how_to_film_them(name, view, visible, margin):
    camera = create_exercise(name).definition.camera
    assert (camera.view, camera.visible, camera.top_margin) == (
        view,
        tuple(visible.split()),
        margin,
    )
    assert camera.hint
    assert len(available_exercises()) == 6


def test_the_section_is_optional_and_so_is_the_margin():
    assert load_definition_text(FILE.format(camera="")).camera is None
    text = FILE.format(camera=CAMERA.replace("  top_margin: 0.1  # room\n", ""))
    assert load_definition_text(text).camera.top_margin == 0


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ("view: side", "view: back", "camera.view"),
        ("  view: side  # from the side\n", "", "camera.view: is missing"),
        ("hint: Side view", "hint: ''", "camera.hint"),
        ("  hint: Side view\n", "", "camera.hint: is missing"),
        ("- shoulder", "- head", "unknown joint"),
        ("- shoulder", "- left_shoulder", "leave out left_"),
        ("- shoulder", "- hip", "twice"),
        ("    - shoulder  # one\n    - hip\n", "    []\n", "at least one"),
        ("top_margin: 0.1", "top_margin: 0.6", "at most 0.5"),
        ("top_margin: 0.1", "top_margin: -0.1", "at least 0"),
        ("top_margin", "margin", "unknown setting"),
        (CAMERA, "camera:\n", "expected a group"),
    ],
)
def test_mistakes_are_explained(old, new, message):
    assert old in CAMERA
    with pytest.raises(DefinitionError, match=message):
        load_definition_text(FILE.format(camera=CAMERA.replace(old, new)))


def test_unchanged_settings_leave_the_file_as_it_is():
    for path in BUILT_IN_FOLDER.glob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        read = read_camera(text)
        settings = {"orientation": read["orientation"], **read["camera"]}
        assert write_camera(text, settings) == text
    text = FILE.format(camera=CAMERA)
    assert write_camera(text, {**SETTINGS, "visible": ["hip", "shoulder"]}) == text


def test_changes_keep_the_comments():
    text = FILE.format(camera=CAMERA)
    changed = write_camera(
        text,
        {
            "orientation": "portrait",
            "view": "front",
            "hint": 'Face it: "whole" body # all',
            "visible": ["knee", "ankle"],
            "top_margin": 0.25,
        },
    )
    for comment in (
        "# My exercise",
        "# a comment",
        "# from the side",
        "# about the hint",
        "# room",
    ):
        assert comment in changed
    assert read_camera(changed) == {
        "orientation": "portrait",
        "camera": {
            "view": "front",
            "hint": 'Face it: "whole" body # all',
            "visible": ["knee", "ankle"],
            "top_margin": 0.25,
        },
    }
    assert changed.split("measurements:")[1] == text.split("measurements:")[1]


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
@pytest.mark.parametrize("orientation_line", ["orientation: landscape  # a comment\n", ""])
def test_a_missing_section_is_added(newline, orientation_line):
    text = FILE.format(camera="").replace("orientation: landscape  # a comment\n", orientation_line)
    changed = write_camera(text.replace("\n", newline), SETTINGS)
    assert read_camera(changed)["camera"]["visible"] == ["shoulder", "hip"]
    assert read_camera(changed)["orientation"] == "landscape"
    assert changed.count("\n") == changed.count(newline)


@pytest.mark.parametrize(
    "camera",
    [
        "camera: {view: side, hint: Side view, visible: [hip]}  # short\n",
        "camera:\n  view: side\n  hint: Side view\n  visible: [hip]\n# after\n",
    ],
)
def test_a_missing_margin_is_added(camera):
    changed = write_camera(FILE.format(camera=camera), {**SETTINGS, "top_margin": 0.3})
    assert read_camera(changed)["camera"]["top_margin"] == 0.3
    assert "# short" in changed or "# after" in changed


@pytest.mark.parametrize(
    "settings",
    [
        None,
        {},
        {**SETTINGS, "hint": " "},
        {**SETTINGS, "visible": []},
        {**SETTINGS, "top_margin": None},
        {**SETTINGS, "orientation": "sideways"},
    ],
)
def test_wrong_settings_are_refused(settings):
    with pytest.raises(DefinitionError):
        write_camera(FILE.format(camera=CAMERA), settings)


def test_the_server_reads_and_writes_the_settings(server):  # noqa: F811
    url = f"{server}/api/camera"
    text = FILE.format(camera="")
    status, reply = post(url, json.dumps({"text": text}))
    assert (status, reply["camera"], reply["orientation"]) == (200, None, "landscape")

    status, reply = post(url, json.dumps({"text": text, "settings": SETTINGS}))
    assert status == 200 and reply["camera"]["hint"] == "Side view"
    assert load_definition_text(reply["text"]).camera is not None

    for body in ("[]", "not json", json.dumps({"text": "name: ["})):
        assert post(url, body)[0] == 400
    assert fetch(url, b"{}")[0] == 403
