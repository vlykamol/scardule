"""Finite State Machine for push-up rep counting.

Tracks state transitions based on elbow angle to count complete reps.
"""

import logging
from datetime import datetime
from ..core.types import TrackingState

logger = logging.getLogger(__name__)

# Elbow angle thresholds (in degrees)
ELBOW_TOP_THRESHOLD = 30.0  # Arms nearly straight
ELBOW_TRANSITION_THRESHOLD = 60.0  # Rough midpoint for state transitions
ELBOW_BOTTOM_THRESHOLD = 100.0  # Elbows bent, approaching 90 degrees


class PushUpFSM:
    """Finite State Machine for tracking push-up repetitions.

    States and transitions:
        IDLE -> LOWERING: Elbow angle decreases from extended position
        LOWERING -> BOTTOM: Elbow angle > BOTTOM_THRESHOLD
        BOTTOM -> RISING: Elbow angle starts increasing
        RISING -> TOP: Elbow angle < TOP_THRESHOLD (rep complete)
        TOP -> LOWERING: Next rep begins
        Any state -> POSTURE_ERROR: Bad posture detected (external)
        POSTURE_ERROR -> IDLE: Reset on posture recovery
    """

    def __init__(self):
        """Initialize FSM in IDLE state."""
        self._state = TrackingState.IDLE
        self._last_elbow_angle = 180.0  # Assume arms extended initially
        self._rep_count = 0
        self._current_rep_start = None
        self._current_rep_max_depth = 0.0
        self._state_entry_time = datetime.now()

    @property
    def state(self) -> TrackingState:
        """Get current FSM state."""
        return self._state

    @property
    def rep_count(self) -> int:
        """Get number of completed reps."""
        return self._rep_count

    def set_state(self, new_state: TrackingState) -> None:
        """Forcibly set FSM state (for error recovery)."""
        if new_state != self._state:
            logger.debug(f"FSM state transition: {self._state.value} -> {new_state.value}")
            self._state = new_state
            self._state_entry_time = datetime.now()

    def update(self, elbow_angle: float, posture_valid: bool = True) -> tuple[TrackingState, int]:
        """Update FSM with new elbow angle and posture status.

        Args:
            elbow_angle: Current elbow angle in degrees (0-180).
            posture_valid: Whether posture checks passed.

        Returns:
            Tuple of (current_state, completed_reps_this_frame).
        """
        completed_reps_this_frame = 0

        # Handle posture errors
        if not posture_valid and self._state != TrackingState.POSTURE_ERROR:
            logger.info("Posture error detected, entering POSTURE_ERROR state")
            self.set_state(TrackingState.POSTURE_ERROR)
            return self._state, 0

        if self._state == TrackingState.POSTURE_ERROR:
            if posture_valid:
                logger.info("Posture recovered, returning to IDLE")
                self.set_state(TrackingState.IDLE)
                self._last_elbow_angle = elbow_angle
            return self._state, 0

        # Main state machine logic
        if self._state == TrackingState.IDLE:
            # Wait for user to start lowering (elbow angle increasing)
            if elbow_angle > ELBOW_TRANSITION_THRESHOLD:
                logger.debug("Starting rep: entering LOWERING state")
                self.set_state(TrackingState.LOWERING)
                self._current_rep_start = datetime.now()
                self._current_rep_max_depth = elbow_angle

        elif self._state == TrackingState.LOWERING:
            # Track depth as user lowers
            self._current_rep_max_depth = max(self._current_rep_max_depth, elbow_angle)
            # Move to BOTTOM when elbow bends significantly
            if elbow_angle > ELBOW_BOTTOM_THRESHOLD:
                logger.debug("Bottom reached: entering BOTTOM state")
                self.set_state(TrackingState.BOTTOM)

        elif self._state == TrackingState.BOTTOM:
            # Wait for user to start rising (elbow angle decreasing)
            if elbow_angle < ELBOW_TRANSITION_THRESHOLD:
                logger.debug("User rising: entering RISING state")
                self.set_state(TrackingState.RISING)

        elif self._state == TrackingState.RISING:
            # Track as user rises; rep completes when elbow nearly straight
            if elbow_angle < ELBOW_TOP_THRESHOLD:
                logger.debug("Rep complete: entering TOP state, incrementing count")
                self.set_state(TrackingState.TOP)
                self._rep_count += 1
                completed_reps_this_frame = 1

        elif self._state == TrackingState.TOP:
            # Rep completed; wait for next rep to start
            if elbow_angle > ELBOW_TRANSITION_THRESHOLD:
                logger.debug("Starting next rep: re-entering LOWERING state")
                self.set_state(TrackingState.LOWERING)
                self._current_rep_start = datetime.now()
                self._current_rep_max_depth = elbow_angle

        self._last_elbow_angle = elbow_angle
        return self._state, completed_reps_this_frame

    def get_rep_metadata(self) -> dict:
        """Get metadata about the current/last rep.

        Returns:
            Dictionary with rep timing and depth info.
        """
        duration = 0.0
        if self._current_rep_start:
            duration = (datetime.now() - self._current_rep_start).total_seconds()

        return {
            "current_rep_start": self._current_rep_start,
            "duration_seconds": duration,
            "max_depth": self._current_rep_max_depth,
        }

    def reset(self) -> None:
        """Reset FSM to initial state."""
        self._state = TrackingState.IDLE
        self._last_elbow_angle = 180.0
        self._rep_count = 0
        self._current_rep_start = None
        self._current_rep_max_depth = 0.0
        self._state_entry_time = datetime.now()
        logger.info("FSM reset to IDLE state, rep count set to 0")
