"""Push-up exercise adapter wrapping the existing RepCounter unchanged."""

from ..core.types import ExerciseKind, ExerciseStatus, PoseResult, RepEvent, TrackingState
from ..metrics.calories import PUSHUP_MET
from ..tracking.rep_counter import RepCounter
from .base import Exercise


class PushUpExercise(Exercise):
    """Rep-based push-up exercise backed by RepCounter."""

    name = "push-up"
    display_name = "Push-up"
    kind = ExerciseKind.REPS
    met_value = PUSHUP_MET

    def __init__(self, session_id: str = "", user_weight_kg: float = 70.0):
        self.counter = RepCounter(session_id=session_id, user_weight_kg=user_weight_kg)
        self.user_weight_kg = user_weight_kg
        self._emitted_rep_count = 0

    @property
    def session_id(self) -> str:
        return self.counter.session_id

    @session_id.setter
    def session_id(self, value: str) -> None:
        self.counter.session_id = value

    @property
    def rep_events(self) -> list[RepEvent]:
        return self.counter.rep_events

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        rep_count, feedback, state = self.counter.process_frame(pose_result)
        all_reps = self.counter.rep_events
        new_reps = all_reps[self._emitted_rep_count :]
        self._emitted_rep_count = len(all_reps)

        return ExerciseStatus(
            state=state.value,
            progress=float(rep_count),
            feedback=feedback,
            is_error=state == TrackingState.POSTURE_ERROR,
            new_reps=new_reps,
            progress_label=f"Reps: {rep_count}",
        )

    def reset(self) -> None:
        self.counter.reset()
        self._emitted_rep_count = 0

    def get_summary(self) -> dict:
        summary = self.counter.get_summary()
        summary["exercise"] = self.name
        summary["display_name"] = self.display_name
        summary["kind"] = self.kind.value
        summary["met_value"] = self.met_value
        return summary
