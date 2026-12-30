"""Small protocols for the parts passed into CameraLoop."""

from typing import Protocol

import numpy as np

from ..core.types import HoldEvent, PoseResult, RepEvent


class FrameSource(Protocol):
    """Provides video frames from a camera or saved video file."""

    def open(self) -> bool:
        """Open the source. Return False if it cannot be opened."""
        ...

    def read(self) -> tuple[bool, np.ndarray | None]:
        """Read the next frame as (ok, frame)."""
        ...

    def close(self) -> None:
        """Release the underlying video source."""
        ...


class FrameDisplay(Protocol):
    """Shows rendered frames and reads key presses."""

    def show(self, title: str, frame: np.ndarray) -> None:
        """Display one frame in a window."""
        ...

    def poll_key(self) -> int:
        """Return the pressed key code (masked to 0xFF) or 0xFF when none."""
        ...

    def close(self) -> None:
        """Close any open windows."""
        ...


class FrameRecorder(Protocol):
    """Writes raw video frames to storage."""

    def write(self, frame: np.ndarray) -> None:
        """Append one raw frame to the recording."""
        ...

    def close(self) -> None:
        """Flush and close the recording."""
        ...


class Overlay(Protocol):
    """Draws tracking status onto a video frame."""

    def render(
        self,
        frame: np.ndarray,
        pose_result: PoseResult,
        rep_count: int,
        feedback: str,
        state: str,
        *,
        exercise_name: str = "Push-up",
        progress_label: str | None = None,
        is_error: bool = False,
        secondary_text: str = "",
    ) -> np.ndarray:
        """Return a frame with the overlay rendered."""
        ...


class SessionStore(Protocol):
    """Persists sessions, completed reps, and completed holds."""

    def save_session(
        self,
        session_id: str,
        user_weight_kg: float,
        notes: str = "",
        exercise: str = "push-up",
    ) -> None: ...

    def save_rep(self, rep_event: RepEvent) -> None: ...

    def save_hold(self, hold_event: HoldEvent) -> None: ...

    def end_session(self, session_id: str) -> None: ...

    def close(self) -> None: ...
