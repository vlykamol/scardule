"""Registry mapping exercise CLI names to their factories and metadata."""

from ..core.types import ExerciseKind
from ..metrics.calories import CRUNCH_MET, PUSHUP_MET
from .base import Exercise, ExerciseSpec
from .crunch import CrunchExercise
from .push_up import PushUpExercise

_REGISTRY: dict[str, ExerciseSpec] = {}


def register_exercise(spec: ExerciseSpec) -> None:
    """Register an exercise mode under its CLI slug."""
    _REGISTRY[spec.name] = spec


def available_exercises() -> list[str]:
    """Return all registered exercise names."""
    return list(_REGISTRY.keys())


def get_exercise_spec(name: str) -> ExerciseSpec:
    """Look up an exercise spec by name, listing valid choices on failure."""
    if name not in _REGISTRY:
        choices = ", ".join(available_exercises())
        raise ValueError(f"Unknown exercise '{name}'. Valid choices: {choices}")
    return _REGISTRY[name]


def create_exercise(
    name: str,
    session_id: str = "",
    user_weight_kg: float = 70.0,
) -> Exercise:
    """Instantiate a registered exercise by its CLI name."""
    spec = get_exercise_spec(name)
    return spec.factory(session_id, user_weight_kg)


register_exercise(
    ExerciseSpec(
        name=PushUpExercise.name,
        display_name=PushUpExercise.display_name,
        kind=ExerciseKind.REPS,
        met_value=PUSHUP_MET,
        factory=lambda session_id, weight: PushUpExercise(
            session_id=session_id, user_weight_kg=weight
        ),
    )
)

register_exercise(
    ExerciseSpec(
        name=CrunchExercise.name,
        display_name=CrunchExercise.display_name,
        kind=ExerciseKind.REPS,
        met_value=CRUNCH_MET,
        factory=lambda session_id, weight: CrunchExercise(
            session_id=session_id, user_weight_kg=weight
        ),
    )
)
