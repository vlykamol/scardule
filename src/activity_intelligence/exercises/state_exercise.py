"""Rep-based exercise driven entirely by an exercise file."""

import logging
import uuid

from ..core.types import (
    ExerciseKind,
    ExerciseStatus,
    PoseResult,
    RepEvent,
    done_right_percent,
)
from ..tracking.definition import ExerciseDefinition
from ..tracking.state_machine import RepResult, RepStateMachine
from .base import Exercise

logger = logging.getLogger(__name__)

STATE_NOT_STARTED = "get ready"
MSG_NOT_VISIBLE = "Low pose confidence: move closer or adjust lighting"


class StateExercise(Exercise):
    """Tracks any exercise described by an ExerciseDefinition."""

    kind = ExerciseKind.REPS

    def __init__(
        self,
        definition: ExerciseDefinition,
        session_id: str = "",
        user_weight_kg: float = 70.0,
    ):
        self.definition = definition
        self.name = definition.name
        self.display_name = definition.display_name
        self.met_value = definition.met
        self.session_id = session_id or str(uuid.uuid4())
        self.user_weight_kg = user_weight_kg
        self.machine = RepStateMachine(definition)
        self._clear_session()

    def _clear_session(self) -> None:
        self._rep_events: list[RepEvent] = []
        self._missed: dict[str, int] = {}  # Reason -> how many
        self._tip = ""  # Reason the last attempt was missed
        self._frame_count = 0

    @property
    def rep_events(self) -> list[RepEvent]:
        return list(self._rep_events)

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        self._frame_count += 1
        result = self.machine.update(pose_result)
        new_reps = []
        if result is not None:
            self._tip = "" if result.counted else result.problem
            if result.counted:
                new_reps.append(self._add_rep(result))
            else:
                self._missed[result.problem] = self._missed.get(result.problem, 0) + 1

        state = self.machine.state
        problem = (
            self.machine.form_problem() if self.machine.is_clear(pose_result) else MSG_NOT_VISIBLE
        )
        reps = len(self._rep_events)
        if new_reps:
            feedback = f"Rep #{reps} complete!"
        elif problem:
            feedback = problem
        elif state is None:
            feedback = self.definition.states[0].hint or f"Get into the {self._start_name} position"
        else:
            feedback = state.hint or f"Reps: {reps} | {state.name}"

        return ExerciseStatus(
            state=state.name if state else STATE_NOT_STARTED,
            progress=float(reps),
            feedback=feedback,
            is_error=bool(problem) and not new_reps,
            new_reps=new_reps,
            progress_label=f"Reps: {reps}",
            secondary_text=self._done_right_text(),
        )

    @property
    def _start_name(self) -> str:
        return self.definition.states[0].name

    def _add_rep(self, result: RepResult) -> RepEvent:
        rep = RepEvent(
            rep_number=len(self._rep_events) + 1,
            session_id=self.session_id,
            timestamp=result.timestamp,
            duration_seconds=result.duration_seconds,
            max_depth=result.depth,
            posture_valid=not result.problem,
            feedback=result.problem or "Good rep!",
        )
        self._rep_events.append(rep)
        logger.info(
            "Rep #%d completed: %.2fs, max_depth=%.1f°",
            rep.rep_number,
            rep.duration_seconds,
            rep.max_depth,
        )
        return rep

    def _score(self) -> tuple[int, int]:
        """Return (reps in good form, attempts)."""
        good = sum(rep.posture_valid for rep in self._rep_events)
        return good, len(self._rep_events) + sum(self._missed.values())

    def _done_right_text(self) -> str:
        """Live score, with a tip when the last attempt was missed."""
        good, attempts = self._score()
        percent = done_right_percent(good, attempts - good)
        if percent is None:
            return ""
        text = f"Done right: {percent}% ({good} of {attempts})"
        return f"{text} - {self._tip}" if self._tip else text

    def reset(self) -> None:
        self.session_id = str(uuid.uuid4())
        self.machine.reset()
        self._clear_session()
        logger.info("%s reset. New session_id: %s", self.display_name, self.session_id)

    def get_summary(self) -> dict:
        good, attempts = self._score()
        total_duration = sum(rep.duration_seconds for rep in self._rep_events)
        reps = len(self._rep_events)
        return {
            "session_id": self.session_id,
            "exercise": self.name,
            "display_name": self.display_name,
            "kind": self.kind.value,
            "met_value": self.met_value,
            "total_reps": reps,
            "valid_reps": good,
            "attempts": attempts,
            "missed": dict(self._missed),
            "done_right_percent": done_right_percent(good, attempts - good),
            "total_duration_seconds": total_duration,
            "average_rep_duration": total_duration / reps if reps else 0.0,
            "frames_processed": self._frame_count,
            "user_weight_kg": self.user_weight_kg,
        }
