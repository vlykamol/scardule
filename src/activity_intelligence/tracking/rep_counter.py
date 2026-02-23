"""Main rep counting orchestrator combining FSM and posture checks."""

import logging
from datetime import datetime
import uuid
from ..core.types import PoseResult, RepEvent, TrackingState
from ..pose.angles import compute_left_elbow_angle, compute_right_elbow_angle
from .fsm import PushUpFSM
from .posture import PostureChecker

logger = logging.getLogger(__name__)


class RepCounter:
    """Orchestrates rep counting using FSM + posture validation.

    Combines MediaPipe pose results, angle computation, and FSM updates
    to produce rep counts and feedback.
    """

    def __init__(self, session_id: str = "", user_weight_kg: float = 70.0):
        """Initialize rep counter.

        Args:
            session_id: Session identifier. Generated if not provided.
            user_weight_kg: User weight in kg (for calorie calculations later).
        """
        self.session_id = session_id or str(uuid.uuid4())
        self.user_weight_kg = user_weight_kg
        self.fsm = PushUpFSM()
        self.posture_checker = PostureChecker()
        self._rep_events: list[RepEvent] = []
        self._frame_count = 0

    @property
    def rep_count(self) -> int:
        """Get current rep count."""
        return self.fsm.rep_count

    @property
    def rep_events(self) -> list[RepEvent]:
        """Get all completed rep events."""
        return self._rep_events.copy()

    def process_frame(
        self, pose_result: PoseResult
    ) -> tuple[int, str, TrackingState]:
        """Process one frame of pose data.

        Args:
            pose_result: PoseResult from pose estimator.

        Returns:
            Tuple of (rep_count, feedback, current_state).
        """
        self._frame_count += 1

        # Check posture
        posture_valid, posture_feedback = self.posture_checker.check(pose_result)

        # Get elbow angles (use average or max to be robust)
        left_elbow = compute_left_elbow_angle(pose_result.landmarks)
        right_elbow = compute_right_elbow_angle(pose_result.landmarks)

        # Use average of both elbows, fallback to either if one missing
        if left_elbow > 0 and right_elbow > 0:
            elbow_angle = (left_elbow + right_elbow) / 2.0
        elif left_elbow > 0:
            elbow_angle = left_elbow
        elif right_elbow > 0:
            elbow_angle = right_elbow
        else:
            elbow_angle = 0.0

        # Update FSM
        prev_rep_count = self.fsm.rep_count
        current_state, new_reps = self.fsm.update(elbow_angle, posture_valid)

        # If a rep was completed, create RepEvent
        if new_reps > 0:
            rep_metadata = self.fsm.get_rep_metadata()
            rep_event = RepEvent(
                rep_number=self.fsm.rep_count,
                session_id=self.session_id,
                timestamp=pose_result.timestamp,
                duration_seconds=rep_metadata.get("duration_seconds", 0.0),
                max_depth=rep_metadata.get("max_depth", 0.0),
                posture_valid=posture_valid,
                feedback=posture_feedback if not posture_valid else "Good rep!",
            )
            self._rep_events.append(rep_event)
            logger.info(
                f"Rep #{rep_event.rep_number} completed: "
                f"{rep_event.duration_seconds:.2f}s, "
                f"max_depth={rep_event.max_depth:.1f}°"
            )

        # Generate feedback
        if current_state == TrackingState.POSTURE_ERROR:
            feedback = posture_feedback
        elif new_reps > 0:
            feedback = f"Rep #{self.fsm.rep_count} complete!"
        else:
            feedback = f"Reps: {self.fsm.rep_count} | {current_state.value}"

        return self.fsm.rep_count, feedback, current_state

    def reset(self) -> None:
        """Reset counter and start new session."""
        self.session_id = str(uuid.uuid4())
        self.fsm.reset()
        self._rep_events = []
        self._frame_count = 0
        logger.info(f"RepCounter reset. New session_id: {self.session_id}")

    def get_summary(self) -> dict:
        """Get session summary statistics.

        Returns:
            Dictionary with rep count, event list, and metadata.
        """
        total_duration = sum(e.duration_seconds for e in self._rep_events)
        avg_duration = (
            total_duration / len(self._rep_events)
            if self._rep_events
            else 0.0
        )
        valid_reps = sum(1 for e in self._rep_events if e.posture_valid)

        return {
            "session_id": self.session_id,
            "total_reps": len(self._rep_events),
            "valid_reps": valid_reps,
            "total_duration_seconds": total_duration,
            "average_rep_duration": avg_duration,
            "frames_processed": self._frame_count,
            "user_weight_kg": self.user_weight_kg,
        }
