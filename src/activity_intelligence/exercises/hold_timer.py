"""Reusable real-time hold timer shared by plank and side plank exercises."""

from datetime import datetime
from enum import Enum

from ..core.types import HoldEvent

# Shared timing rules (seconds) based on PoseResult timestamps, not frame counts.
HOLD_START_DELAY_SECONDS = 1.0  # Must hold good form this long before a hold starts
HOLD_GRACE_SECONDS = 0.5  # Ignore form breaks shorter than this (tracking flicker)
HOLD_END_TIMEOUT_SECONDS = 3.0  # End the hold after this much broken form / no pose


class HoldState(Enum):
    """States for timed hold exercises."""

    IDLE = "idle"  # Not in position
    CONFIRMING = "confirming"  # Good form held, waiting for start delay
    HOLDING = "holding"  # Actively timing a valid hold
    PAUSED = "paused"  # Form broken >= grace period; waiting to recover or end


class HoldTimer:
    """Tracks real-time hold durations with start delay, flicker grace, pause, and timeout."""

    def __init__(
        self,
        session_id: str,
        *,
        start_delay_seconds: float = HOLD_START_DELAY_SECONDS,
        grace_seconds: float = HOLD_GRACE_SECONDS,
        end_timeout_seconds: float = HOLD_END_TIMEOUT_SECONDS,
    ):
        self.session_id = session_id
        self.start_delay_seconds = start_delay_seconds
        self.grace_seconds = grace_seconds
        self.end_timeout_seconds = end_timeout_seconds

        self._state = HoldState.IDLE
        self._holds: list[HoldEvent] = []
        self._confirm_start: datetime | None = None
        self._hold_started_at: datetime | None = None
        self._segment_start: datetime | None = None
        self._accumulated_seconds = 0.0
        self._break_start: datetime | None = None
        self._bad_form_since: datetime | None = None  # Set if the last frame had bad form
        self._break_bad_seconds = 0.0  # Bad form seen in the current break
        self._bad_form_seconds = 0.0
        self._side: str | None = None

    @property
    def state(self) -> HoldState:
        return self._state

    @property
    def active_side(self) -> str | None:
        return self._side

    @property
    def holds(self) -> list[HoldEvent]:
        return list(self._holds)

    @property
    def bad_form_seconds(self) -> float:
        """Time in bad form between good stretches of a hold.

        Leaves out breaks shorter than the grace period, frames where the form could not be
        seen, and the break that ends a hold, because that is the person getting up.
        """
        return self._bad_form_seconds

    @property
    def current_duration(self) -> float:
        return self._accumulated_seconds

    def current_elapsed(self, timestamp: datetime) -> float:
        """Elapsed good-form seconds for the active hold at `timestamp`."""
        if self._state == HoldState.HOLDING and self._segment_start is not None:
            return self._accumulated_seconds + max(
                0.0, (timestamp - self._segment_start).total_seconds()
            )
        if self._state == HoldState.PAUSED:
            return self._accumulated_seconds
        return 0.0

    @property
    def best_hold_seconds(self) -> float:
        completed = max((h.duration_seconds for h in self._holds), default=0.0)
        return max(completed, self._accumulated_seconds)

    def update(
        self,
        timestamp: datetime,
        is_valid: bool,
        side: str | None = None,
        form_visible: bool = True,
    ) -> list[HoldEvent]:
        """Advance timer with one frame's validity flag and real timestamp.

        Args:
            timestamp: When the frame was captured.
            is_valid: Whether the form was good.
            side: Supporting side, if the exercise has one.
            form_visible: False if the pose was too unclear to judge the form.
        """
        # Each frame's verdict applies until the next frame arrives
        if self._bad_form_since is not None and self._break_start is not None:
            self._break_bad_seconds += max(0.0, (timestamp - self._bad_form_since).total_seconds())
        self._bad_form_since = timestamp if form_visible and not is_valid else None

        if self._state == HoldState.IDLE:
            if is_valid:
                self._state = HoldState.CONFIRMING
                self._confirm_start = timestamp
                self._side = side
            return []

        if self._state == HoldState.CONFIRMING:
            return self._update_confirming(timestamp, is_valid, side)

        if self._state == HoldState.HOLDING:
            return self._update_holding(timestamp, is_valid)

        return self._update_paused(timestamp, is_valid)

    def _update_confirming(
        self,
        timestamp: datetime,
        is_valid: bool,
        side: str | None,
    ) -> list[HoldEvent]:
        if not is_valid:
            self._clear_active()
            return []
        if self._confirm_start is None:
            self._confirm_start = timestamp
            self._side = side
            return []
        held_for = (timestamp - self._confirm_start).total_seconds()
        if held_for >= self.start_delay_seconds:
            # Credit time from when good form actually began so a 30s hold reads ~30s.
            self._state = HoldState.HOLDING
            self._hold_started_at = self._confirm_start
            self._segment_start = self._confirm_start
            self._accumulated_seconds = 0.0
            self._break_start = None
        return []

    def _update_holding(self, timestamp: datetime, is_valid: bool) -> list[HoldEvent]:
        if is_valid:
            # Brief flicker shorter than grace period is ignored.
            self._break_start = None
            self._break_bad_seconds = 0.0
            return []

        if self._break_start is None:
            self._break_start = timestamp
            return []

        break_duration = (timestamp - self._break_start).total_seconds()
        if break_duration >= self.grace_seconds:
            if self._segment_start is not None:
                self._accumulated_seconds += max(
                    0.0, (self._break_start - self._segment_start).total_seconds()
                )
            self._segment_start = None
            self._state = HoldState.PAUSED
            if break_duration >= self.end_timeout_seconds:
                return self.finalize()
        return []

    def _update_paused(self, timestamp: datetime, is_valid: bool) -> list[HoldEvent]:
        if is_valid:
            self._state = HoldState.HOLDING
            self._segment_start = timestamp
            self._break_start = None
            self._bad_form_seconds += self._break_bad_seconds
            self._break_bad_seconds = 0.0
            return []

        if self._break_start is not None:
            break_duration = (timestamp - self._break_start).total_seconds()
            if break_duration >= self.end_timeout_seconds:
                return self.finalize()
        return []

    def finalize(self, feedback: str = "Hold complete!") -> list[HoldEvent]:
        """Close out any in-progress hold and return it (or [] if none active)."""
        if self._state not in (HoldState.HOLDING, HoldState.PAUSED):
            self._clear_active()
            return []

        duration = self._accumulated_seconds
        if self._state == HoldState.HOLDING and self._segment_start is not None:
            end_ts = self._break_start if self._break_start is not None else self._segment_start
            duration += max(0.0, (end_ts - self._segment_start).total_seconds())

        event = HoldEvent(
            hold_number=len(self._holds) + 1,
            session_id=self.session_id,
            started_at=self._hold_started_at or datetime.now(),
            duration_seconds=max(0.0, duration),
            posture_valid=True,
            side=self._side,
            feedback=feedback,
        )
        self._holds.append(event)
        self._clear_active()
        return [event]

    def finalize_at(self, timestamp: datetime, feedback: str = "Hold complete!") -> list[HoldEvent]:
        """Close out any in-progress hold using `timestamp` as the end of an active segment."""
        if self._state == HoldState.HOLDING and self._segment_start is not None:
            end_ts = self._break_start if self._break_start is not None else timestamp
            self._accumulated_seconds += max(0.0, (end_ts - self._segment_start).total_seconds())
            self._segment_start = None
        return self.finalize(feedback=feedback)

    def _clear_active(self) -> None:
        self._state = HoldState.IDLE
        self._confirm_start = None
        self._hold_started_at = None
        self._segment_start = None
        self._accumulated_seconds = 0.0
        self._break_start = None
        self._break_bad_seconds = 0.0
        self._side = None

    def reset(self, session_id: str) -> None:
        """Reset all completed holds and active timer state for a new session."""
        self.session_id = session_id
        self._holds.clear()
        self._bad_form_since = None
        self._bad_form_seconds = 0.0
        self._clear_active()
