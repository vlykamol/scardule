"""Each exercise says how to stand the phone that films it."""

import pytest

from activity_intelligence.exercises import available_exercises, create_exercise
from activity_intelligence.tracking.definition import DefinitionError, load_definition_text


@pytest.mark.parametrize(
    ("name", "orientation"),
    [
        ("squat", "portrait"),
        ("pull-up", "portrait"),
        ("push-up", "landscape"),
        ("crunch", "landscape"),
        ("plank", "landscape"),
        ("side-plank", "landscape"),
    ],
)
def test_built_in_exercises_say_how_to_stand_the_phone(name, orientation):
    assert create_exercise(name).definition.orientation == orientation


def test_every_built_in_exercise_is_covered():
    assert len(available_exercises()) == 6


FILE = """
name: {name}
kind: hold
met: 2.0
display_name: Test
measurements:
  hip: {{angle: [shoulder, hip, ankle]}}
hold:
  rules:
    - pose: {{hip: {{min: 160}}}}
      message: straight
"""


def test_the_setting_is_optional():
    assert load_definition_text(FILE.format(name="test")).orientation == "portrait"


def test_anything_else_is_refused():
    with pytest.raises(DefinitionError, match="orientation"):
        load_definition_text(FILE.format(name="test") + "orientation: sideways\n")
