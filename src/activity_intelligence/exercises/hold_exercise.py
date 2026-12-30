"""Hold-based exercise driven entirely by a HoldDefinition file."""

import logging
import uuid
from datetime import datetime

from ..core.types import (
    ExerciseKind,
    ExerciseStatus,
    HoldEvent,
    PoseResult,
    done_right_percent,
)
from ..tracking.definition import HoldDefinition
from .base import Exercise
from .hold_timer import HoldState, HoldTimer

logger = logging.getLogger(__name__)

MSG_LOW_CONFIDENCE = "Low pose confidence—keep head to ankles visible"


class HoldExercise(Exercise):
    """Tracks any timed hold described by a HoldDefinition."""

    kind = ExerciseKind.HOLD

    def __init__(
        self,
        definition: HoldDefinition,
        session_id: str = "",
        user_weight_kg: float = 70.0,
    ):
        self.definition = definition
        self.name = definition.name
        self.display_name = definition.display_name
        self.met_value = definition.met
        self.session_id = session_id or str(uuid.uuid4())
        self.user_weight_kg = user_weight_kg
        self.timer = HoldTimer(
            session_id=self.session_id,
            start_delay_seconds=definition.min_seconds,
            grace_seconds=definition.grace_seconds,
            end_timeout_seconds=definition.end_seconds,
        )
        self._frame_count = 0
        self._last_timestamp: datetime | None = None

    @property
    def state(self) -> HoldState:
        return self.timer.state

    @property
    def hold_events(self) -> list[HoldEvent]:
        return self.timer.holds

    def check_form(self, pose_result: PoseResult) -> tuple[bool, str]:
        """Evaluate every hold rule in order using the definition's measurements."""
        if pose_result.confidence < self.definition.min_confidence or not pose_result.landmarks:
            return False, MSG_LOW_CONFIDENCE

        values: dict[str, float | None] = {
            name: measurement.measure(pose_result)
            for name, measurement in self.definition.measurements.items()
        }

        for rule in self.definition.rules:
            when_matches = True
            for name, limits in rule.when.items():
                value = values.get(name)
                if value is None:
                    return False, MSG_LOW_CONFIDENCE
                if not limits.allows(value, None):
                    when_matches = False
                    break
            if not when_matches:
                continue
            for name, limits in rule.pose.items():
                value = values.get(name)
                if value is None:
                    return False, MSG_LOW_CONFIDENCE
                if not limits.allows(value, None):
                    return False, rule.message

        return True, self.definition.hint

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        self._frame_count += 1
        self._last_timestamp = pose_result.timestamp

        is_valid, feedback = self.check_form(pose_result)
        new_holds = self.timer.update(
            pose_result.timestamp, is_valid, form_visible=feedback != MSG_LOW_CONFIDENCE
        )

        current = self.timer.current_elapsed(pose_result.timestamp)
        best = max(self.timer.best_hold_seconds, current)

        if self.timer.state == HoldState.CONFIRMING and is_valid:
            feedback = "Starting hold..."
        elif self.timer.state == HoldState.IDLE and is_valid:
            feedback = self.definition.start_hint

        held = sum(h.duration_seconds for h in self.timer.holds) + current
        percent = done_right_percent(held, self.timer.bad_form_seconds)
        secondary_text = f"Best: {best:.1f}s"
        if percent is not None:
            secondary_text += f" | Done right: {percent}%"

        return ExerciseStatus(
            state=self.timer.state.value,
            progress=current,
            feedback=feedback,
            is_error=not is_valid and self.timer.state in (HoldState.HOLDING, HoldState.PAUSED),
            new_holds=new_holds,
            progress_label=f"Hold: {current:.1f}s",
            secondary_text=secondary_text,
        )

    def finalize(self) -> list[HoldEvent]:
        if self._last_timestamp is not None:
            return self.timer.finalize_at(self._last_timestamp)
        return self.timer.finalize()

    def reset(self) -> None:
        self.session_id = str(uuid.uuid4())
        self.timer.reset(self.session_id)
        self._frame_count = 0
        self._last_timestamp = None
        logger.info("%s reset. New session_id: %s", self.display_name, self.session_id)

    def get_summary(self) -> dict:
        holds = self.timer.holds
        total_duration = sum(h.duration_seconds for h in holds)
        best_hold = max((h.duration_seconds for h in holds), default=0.0)
        return {
            "session_id": self.session_id,
            "exercise": self.name,
            "display_name": self.display_name,
            "kind": self.kind.value,
            "met_value": self.met_value,
            "total_holds": len(holds),
            "total_duration_seconds": total_duration,
            "best_hold_seconds": best_hold,
            "bad_form_seconds": self.timer.bad_form_seconds,
            "done_right_percent": done_right_percent(total_duration, self.timer.bad_form_seconds),
            "frames_processed": self._frame_count,
            "user_weight_kg": self.user_weight_kg,
        }
