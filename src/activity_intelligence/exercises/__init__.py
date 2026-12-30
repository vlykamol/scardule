"""Selectable exercise interface and registry."""

from .base import Exercise, ExerciseSpec
from .hold_timer import HoldState, HoldTimer
from .plank import PlankExercise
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
    "HoldState",
    "HoldTimer",
    "PlankExercise",
    "PushUpExercise",
    "available_exercises",
    "create_exercise",
    "get_exercise_spec",
    "register_exercise",
]
