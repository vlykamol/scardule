"""Selectable exercise interface and registry."""

from .base import Exercise, ExerciseSpec
from .hold_timer import HoldState, HoldTimer
from .plank import PlankExercise
from .registry import (
    available_exercises,
    create_exercise,
    get_exercise_spec,
    load_exercise_folder,
    register_exercise,
)
from .state_exercise import StateExercise

__all__ = [
    "Exercise",
    "ExerciseSpec",
    "HoldState",
    "HoldTimer",
    "PlankExercise",
    "StateExercise",
    "available_exercises",
    "create_exercise",
    "get_exercise_spec",
    "load_exercise_folder",
    "register_exercise",
]
