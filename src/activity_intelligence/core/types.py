"""Core type definitions for Activity Intelligence.

Defines data classes for pose landmarks, tracking state, and rep events.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

# Points every pose estimator must provide, each with a left_ and right_ version. The pose
# confidence covers the body joints only, so a hidden face does not make a clear pose unusable.
BODY_JOINT_NAMES = frozenset(
    f"{side}_{joint}"
    for side in ("left", "right")
    for joint in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle")
)
JOINT_NAMES = BODY_JOINT_NAMES | {"left_mouth", "right_mouth"}


class ExerciseKind(Enum):
    """Supported categories of exercises."""

    REPS = "reps"  # Counts discrete repetitions
    HOLD = "hold"  # Counts seconds held in good form


@dataclass
class Landmark:
    """A single body keypoint with position and confidence.

    Attributes:
        x: Normalized x coordinate (typically 0.0 to 1.0, can extend slightly beyond).
        y: Normalized y coordinate (typically 0.0 to 1.0, can extend slightly beyond).
        z: Depth coordinate (relative to hip).
        confidence: Confidence score (0.0 to 1.0).
    """

    x: float
    y: float
    z: float
    confidence: float

    def __post_init__(self) -> None:
        """Validate landmark values.

        Note: MediaPipe x,y coordinates are normalized to the frame but can extend
        beyond [0, 1] when body parts are outside the visible frame.
        We only validate confidence which must be in [0, 1].
        """
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"confidence must be in [0, 1], got {self.confidence}")


@dataclass
class PoseResult:
    """Complete pose estimation result from pose estimator.

    Attributes:
        frame_id: Sequential frame number.
        timestamp: Timestamp when frame was captured.
        landmarks: Joint names to image-normalized landmarks, for drawing. Their x, y
            and z use different scales, so do not measure joint angles from them.
        confidence: Overall pose confidence (0.0 to 1.0).
        world_landmarks: Joint names to 3D landmarks in meters, for measuring angles.
        aspect_ratio: Frame width / height. Image x and y are fractions of the width and
            height, so multiply x by this before measuring a slope in the image.
    """

    frame_id: int
    timestamp: datetime
    landmarks: dict[str, Landmark]
    confidence: float
    world_landmarks: dict[str, Landmark] = field(default_factory=dict)
    aspect_ratio: float = 1.0

    def __post_init__(self) -> None:
        """Validate pose result."""
        if not (0.0 <= self.confidence <= 1.0):
            raise ValueError(f"confidence must be in [0, 1], got {self.confidence}")


def done_right_percent(good: float, missed: float) -> int | None:
    """Share of an exercise done right, or None if there was nothing to judge.

    Rounded down, so 100 always means nothing was missed.
    """
    total = good + missed
    return int(100 * good / total) if total > 0 else None


@dataclass
class RepEvent:
    """A completed push-up repetition with metadata.

    Attributes:
        rep_number: Sequence number of rep (1-based).
        session_id: ID of the session this rep belongs to.
        timestamp: When the rep was completed.
        duration_seconds: How long the rep took (lowering + rising).
        max_depth: Elbow angle at the deepest point of the rep (0-180 degrees, lower = deeper).
        posture_valid: Whether posture was correct throughout.
        feedback: Optional feedback string (e.g., "Good form!" or "Keep back straight").
    """

    rep_number: int
    session_id: str
    timestamp: datetime
    duration_seconds: float
    max_depth: float
    posture_valid: bool
    feedback: str = "Good form!"

    def __post_init__(self) -> None:
        """Validate rep event."""
        if self.rep_number < 1:
            raise ValueError(f"rep_number must be >= 1, got {self.rep_number}")
        if not (0.0 <= self.max_depth <= 180.0):
            raise ValueError(f"max_depth must be in [0, 180], got {self.max_depth}")
        if self.duration_seconds < 0:
            raise ValueError(f"duration_seconds must be >= 0, got {self.duration_seconds}")


@dataclass
class HoldEvent:
    """A completed timed hold (e.g., plank or side plank) with metadata.

    Attributes:
        hold_number: Sequence number of the hold (1-based).
        session_id: ID of the session this hold belongs to.
        started_at: When the hold began.
        duration_seconds: Time held in good form (seconds).
        posture_valid: Whether the hold met form criteria.
        side: Supporting side for unilateral holds ("left", "right", or None).
        feedback: Feedback message for the hold.
    """

    hold_number: int
    session_id: str
    started_at: datetime
    duration_seconds: float
    posture_valid: bool
    side: str | None = None
    feedback: str = "Good form!"

    def __post_init__(self) -> None:
        """Validate hold event."""
        if self.hold_number < 1:
            raise ValueError(f"hold_number must be >= 1, got {self.hold_number}")
        if self.duration_seconds < 0:
            raise ValueError(f"duration_seconds must be >= 0, got {self.duration_seconds}")
        if self.side not in (None, "left", "right"):
            raise ValueError(f"side must be 'left', 'right', or None, got {self.side!r}")


@dataclass
class ExerciseStatus:
    """Per-frame output returned by every Exercise implementation.

    Attributes:
        state: Current exercise state name (e.g., "idle", "holding", "top").
        progress: Numeric progress (rep count for rep-based, hold seconds for hold-based).
        feedback: User-facing feedback message for this frame.
        is_error: Whether feedback represents a posture/form error.
        new_reps: RepEvents completed on this frame (empty for hold exercises).
        new_holds: HoldEvents finalized on this frame (empty for rep exercises).
        progress_label: Formatted primary readout for the overlay.
        secondary_text: Optional extra readout (e.g., best hold or active side).
    """

    state: str
    progress: float
    feedback: str
    is_error: bool = False
    new_reps: list[RepEvent] = field(default_factory=list)
    new_holds: list[HoldEvent] = field(default_factory=list)
    progress_label: str = ""
    secondary_text: str = ""
