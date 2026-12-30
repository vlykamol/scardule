"""Selectable exercise interface and registry."""

from .base import Exercise, ExerciseSpec
from .push_up import PushUpExercise
from .registry import (
    available_exercises,
    create_exercise,
    get_exercise_spec,
    register_exercise,
)

__all__ = [
    "Exercise",
    "ExerciseSpec",
    "PushUpExercise",
    "available_exercises",
    "create_exercise",
    "get_exercise_spec",
    "register_exercise",
]
