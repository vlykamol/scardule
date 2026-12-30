"""Registry mapping exercise CLI names to their factories and metadata."""

import logging
from pathlib import Path

from ..core.types import ExerciseKind
from ..tracking.definition import (
    AnyDefinition,
    DefinitionError,
    HoldDefinition,
    load_definition,
)
from .base import Exercise, ExerciseSpec
from .hold_exercise import HoldExercise
from .state_exercise import StateExercise

logger = logging.getLogger(__name__)

BUILT_IN_FOLDER = Path(__file__).parent / "definitions"

_REGISTRY: dict[str, ExerciseSpec] = {}


def register_exercise(spec: ExerciseSpec) -> None:
    """Register an exercise mode under its CLI slug."""
    _REGISTRY[spec.name] = spec


def load_exercise_folder(folder: str | Path) -> list[str]:
    """Register every .yaml exercise file in a folder and return their names.

    A file may replace an exercise that is already registered, so a built-in one can be
    customised by copying its file.

    Raises:
        DefinitionError: If the folder has no exercise files, any file is wrong, or two
            files use the same name. Nothing is registered then.
    """
    folder = Path(folder).expanduser()
    paths = sorted(p for p in folder.glob("*") if p.suffix.lower() in (".yaml", ".yml"))
    if not paths:
        raise DefinitionError(f"{folder}: no .yaml exercise files found")

    found: dict[str, tuple[Path, AnyDefinition]] = {}
    for path in paths:
        definition = load_definition(path)
        if definition.name in found:
            other = found[definition.name][0].name
            raise DefinitionError(f"{path}: name {definition.name!r} is already used by {other}")
        found[definition.name] = (path, definition)

    for path, definition in found.values():
        if definition.name in _REGISTRY:
            logger.warning("%s replaces the exercise %r", path, definition.name)
        register_exercise(_spec_from_definition(definition))
    return list(found)


def _spec_from_definition(definition: AnyDefinition) -> ExerciseSpec:
    if isinstance(definition, HoldDefinition):
        return ExerciseSpec(
            name=definition.name,
            display_name=definition.display_name,
            kind=ExerciseKind.HOLD,
            met_value=definition.met,
            factory=lambda session_id, weight: HoldExercise(
                definition, session_id=session_id, user_weight_kg=weight
            ),
        )
    return ExerciseSpec(
        name=definition.name,
        display_name=definition.display_name,
        kind=ExerciseKind.REPS,
        met_value=definition.met,
        factory=lambda session_id, weight: StateExercise(
            definition, session_id=session_id, user_weight_kg=weight
        ),
    )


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


load_exercise_folder(BUILT_IN_FOLDER)
