"""Abstract base class and metadata for selectable exercises."""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass

from ..core.types import ExerciseKind, ExerciseStatus, HoldEvent, PoseResult, RepEvent


class Exercise(ABC):
    """Unified interface for both rep-based and hold-based exercises.

    Every exercise accepts a PoseResult per frame and returns an ExerciseStatus
    containing the current state, progress, feedback, and any newly completed
    rep or hold events.
    """

    name: str
    display_name: str
    kind: ExerciseKind
    met_value: float
    session_id: str
    user_weight_kg: float

    @abstractmethod
    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        """Process one frame of pose data and return the updated status."""

    @abstractmethod
    def reset(self) -> None:
        """Reset tracking state and start a new session ID."""

    @abstractmethod
    def get_summary(self) -> dict:
        """Return session summary statistics for this exercise."""

    def finalize(self) -> list[HoldEvent]:
        """Flush any in-progress hold events when a session ends or resets."""
        return []

    @property
    def rep_events(self) -> list[RepEvent]:
        """Completed rep events (for rep-based exercises)."""
        return []

    @property
    def hold_events(self) -> list[HoldEvent]:
        """Completed hold events (for hold-based exercises)."""
        return []


@dataclass(frozen=True)
class ExerciseSpec:
    """Registration metadata for a selectable exercise mode."""

    name: str
    display_name: str
    kind: ExerciseKind
    met_value: float
    factory: Callable[[str, float], Exercise]
