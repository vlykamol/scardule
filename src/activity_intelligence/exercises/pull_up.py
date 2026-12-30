"""Pull-up exercise tracking (rep-based)."""

import logging
import uuid
from datetime import datetime
from enum import Enum

from ..core.types import ExerciseKind, ExerciseStatus, Landmark, PoseResult, RepEvent
from ..metrics.calories import PULL_UP_MET
from ..pose.angles import compute_elbow_angle
from .base import Exercise

logger = logging.getLogger(__name__)

# Elbow angle thresholds (degrees, from world_landmarks on the clearer side).
# 180 is a straight arm; the angle shrinks as the elbow bends.
PULL_UP_HANG_ELBOW_THRESHOLD = 150.0  # Above this = arms straight in dead hang
PULL_UP_PULLING_ELBOW_THRESHOLD = 130.0  # Below this = actively pulling up
PULL_UP_TOP_ELBOW_THRESHOLD = 80.0  # Below this (with chin over hands) = top
PULL_UP_LOWERING_ELBOW_THRESHOLD = 100.0  # Above this = lowering back toward hang

# Minimum landmark visibility for pose and bar/chin checks.
PULL_UP_MIN_CONFIDENCE = 0.5

# Image-coordinate hip drift relative to torso height (shoulder-to-hip) that flags kipping.
PULL_UP_HIP_SWING_RATIO = 0.25

# Feedback messages
MSG_GET_TO_HANG = "Hang from the bar with straight arms to start"
MSG_PULL_HIGHER = "Pull higher: chin over the bar"
MSG_LOWER_ALL_THE_WAY = "Lower all the way down"
MSG_SWINGING = "Minimize swinging or kipping"
MSG_LOW_CONFIDENCE = "Low pose confidence—ensure hands, head and hips are visible"


class PullUpState(Enum):
    """Finite state machine states for pull-up rep counting."""

    IDLE = "idle"  # Not yet in a valid hang
    HANG = "hang"  # Both wrists above shoulders, arms straight
    PULLING = "pulling"  # Pulling up toward the bar
    TOP = "top"  # Chin at or above hands and elbows bent past top threshold
    LOWERING = "lowering"  # Coming back down from top toward hang


def _is_visible(landmark: Landmark | None, min_conf: float = PULL_UP_MIN_CONFIDENCE) -> bool:
    return landmark is not None and landmark.confidence >= min_conf


def _visible_points(
    landmarks: dict[str, Landmark],
    names: tuple[str, ...],
    min_conf: float = PULL_UP_MIN_CONFIDENCE,
) -> list[Landmark]:
    """Return all named landmarks that are present and meet the visibility threshold."""
    result: list[Landmark] = []
    for name in names:
        pt = landmarks.get(name)
        if pt is not None and pt.confidence >= min_conf:
            result.append(pt)
    return result


def _wrists_above_shoulders(landmarks: dict[str, Landmark]) -> bool:
    """Return True when both wrists are clearly visible above their shoulders in the image."""
    left_wrist = landmarks.get("left_wrist")
    right_wrist = landmarks.get("right_wrist")
    left_shoulder = landmarks.get("left_shoulder")
    right_shoulder = landmarks.get("right_shoulder")
    if not all(_is_visible(pt) for pt in (left_wrist, right_wrist, left_shoulder, right_shoulder)):
        return False
    assert left_wrist and right_wrist and left_shoulder and right_shoulder
    # In image coordinates, smaller y is higher on screen.
    return left_wrist.y < left_shoulder.y and right_wrist.y < right_shoulder.y


def _chin_at_or_above_hands(landmarks: dict[str, Landmark]) -> bool | None:
    """Compare mouth-midpoint height against wrist height in image coordinates.

    Returns:
        True if chin/mouth is at or above the hands, False if below, or None if
        mouth or wrist landmarks are temporarily missing/occluded.
    """
    visible_mouth = _visible_points(landmarks, ("mouth_left", "mouth_right"))
    visible_wrists = _visible_points(landmarks, ("left_wrist", "right_wrist"))

    if not visible_mouth or not visible_wrists:
        return None

    chin_y = sum(p.y for p in visible_mouth) / len(visible_mouth)
    hands_y = sum(p.y for p in visible_wrists) / len(visible_wrists)
    return chin_y <= hands_y


def _hip_midpoint(landmarks: dict[str, Landmark]) -> tuple[float, float] | None:
    """Return the image-coordinate midpoint of visible hip landmarks."""
    hips = _visible_points(landmarks, ("left_hip", "right_hip"))
    if not hips:
        return None
    return (
        sum(p.x for p in hips) / len(hips),
        sum(p.y for p in hips) / len(hips),
    )


def _torso_height(landmarks: dict[str, Landmark]) -> float | None:
    """Return vertical shoulder-to-hip span in image coordinates."""
    shoulders = _visible_points(landmarks, ("left_shoulder", "right_shoulder"))
    hip = _hip_midpoint(landmarks)
    if not shoulders or hip is None:
        return None
    shoulder_y = sum(p.y for p in shoulders) / len(shoulders)
    height = abs(hip[1] - shoulder_y)
    return height if height > 1e-4 else None


class PullUpExercise(Exercise):
    """Rep-based pull-up exercise.

    Counts only full hang -> pulling -> top -> lowering -> hang cycles.
    Uses world_landmarks on the clearer side for elbow angles, and image
    landmarks for vertical bar/chin checks and hip-swing detection.
    """

    name = "pull-up"
    display_name = "Pull-up"
    kind = ExerciseKind.REPS
    met_value = PULL_UP_MET

    def __init__(self, session_id: str = "", user_weight_kg: float = 70.0):
        self.session_id = session_id or str(uuid.uuid4())
        self.user_weight_kg = user_weight_kg
        self._state = PullUpState.IDLE
        self._rep_events: list[RepEvent] = []
        self._frame_count = 0
        self._rep_start: datetime | None = None
        self._min_elbow_angle = 180.0
        self._hang_hip_x: float | None = None
        self._swing_detected = False
        self._partial_warning = False
        self._incomplete_lower_warning = False

    @property
    def state(self) -> PullUpState:
        return self._state

    @property
    def rep_count(self) -> int:
        return len(self._rep_events)

    @property
    def rep_events(self) -> list[RepEvent]:
        return list(self._rep_events)

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        self._frame_count += 1

        if pose_result.confidence < PULL_UP_MIN_CONFIDENCE or not pose_result.landmarks:
            # Hold current FSM state across short tracking dropouts so no extra rep is counted.
            return self._status(MSG_LOW_CONFIDENCE, is_error=True)

        elbow_angle = compute_elbow_angle(pose_result.world_landmarks)
        if elbow_angle <= 0.0:
            return self._status(MSG_LOW_CONFIDENCE, is_error=True)

        wrists_up = _wrists_above_shoulders(pose_result.landmarks)
        chin_over = _chin_at_or_above_hands(pose_result.landmarks)
        hip = _hip_midpoint(pose_result.landmarks)
        self._update_swing_check(pose_result.landmarks)

        new_reps = self._advance(
            pose_result.timestamp,
            elbow_angle=elbow_angle,
            wrists_up=wrists_up,
            chin_over=chin_over,
            hip_x=hip[0] if hip is not None else None,
        )

        feedback, is_error = self._build_feedback(bool(new_reps))
        return self._status(feedback, is_error=is_error, new_reps=new_reps)

    def _update_swing_check(self, landmarks: dict[str, Landmark]) -> None:
        if self._state not in (PullUpState.PULLING, PullUpState.TOP, PullUpState.LOWERING):
            return
        if self._hang_hip_x is None:
            return
        hip = _hip_midpoint(landmarks)
        torso = _torso_height(landmarks)
        if hip is None or torso is None:
            return
        if abs(hip[0] - self._hang_hip_x) / torso > PULL_UP_HIP_SWING_RATIO:
            self._swing_detected = True

    def _advance(
        self,
        timestamp: datetime,
        elbow_angle: float,
        wrists_up: bool,
        chin_over: bool | None,
        hip_x: float | None,
    ) -> list[RepEvent]:
        if self._state == PullUpState.IDLE:
            if wrists_up and elbow_angle > PULL_UP_HANG_ELBOW_THRESHOLD:
                self._enter_hang(hip_x)
            return []

        if not wrists_up:
            # Dropped off the bar or lowered arms; reset without counting.
            self._reset_rep_attempt()
            self._hang_hip_x = None
            self._state = PullUpState.IDLE
            return []

        if self._state == PullUpState.HANG:
            self._advance_from_hang(timestamp, elbow_angle)
            return []
        if self._state == PullUpState.PULLING:
            self._advance_from_pulling(elbow_angle, chin_over)
            return []
        if self._state == PullUpState.TOP:
            self._min_elbow_angle = min(self._min_elbow_angle, elbow_angle)
            if elbow_angle > PULL_UP_LOWERING_ELBOW_THRESHOLD:
                self._state = PullUpState.LOWERING
            return []
        return self._advance_from_lowering(timestamp, elbow_angle)

    def _advance_from_hang(self, timestamp: datetime, elbow_angle: float) -> None:
        if elbow_angle < PULL_UP_PULLING_ELBOW_THRESHOLD:
            self._state = PullUpState.PULLING
            self._rep_start = timestamp
            self._min_elbow_angle = elbow_angle
            self._swing_detected = False
            self._partial_warning = False
            self._incomplete_lower_warning = False

    def _advance_from_pulling(self, elbow_angle: float, chin_over: bool | None) -> None:
        self._min_elbow_angle = min(self._min_elbow_angle, elbow_angle)
        if elbow_angle < PULL_UP_TOP_ELBOW_THRESHOLD and chin_over is True:
            self._state = PullUpState.TOP
            self._partial_warning = False
        elif elbow_angle > PULL_UP_HANG_ELBOW_THRESHOLD:
            # Returned to hang without reaching top -> half pull.
            self._partial_warning = True
            self._reset_rep_attempt()
            self._state = PullUpState.HANG

    def _advance_from_lowering(self, timestamp: datetime, elbow_angle: float) -> list[RepEvent]:
        if elbow_angle > PULL_UP_HANG_ELBOW_THRESHOLD:
            duration = (timestamp - self._rep_start).total_seconds() if self._rep_start else 0.0
            rep = RepEvent(
                rep_number=len(self._rep_events) + 1,
                session_id=self.session_id,
                timestamp=timestamp,
                duration_seconds=max(0.0, duration),
                max_depth=self._min_elbow_angle,
                posture_valid=not self._swing_detected,
                feedback=MSG_SWINGING if self._swing_detected else "Good rep!",
            )
            self._rep_events.append(rep)
            self._incomplete_lower_warning = False
            self._rep_start = None
            self._min_elbow_angle = 180.0
            self._state = PullUpState.HANG
            return [rep]
        if elbow_angle < PULL_UP_TOP_ELBOW_THRESHOLD:
            # Started pulling again without extending arms fully.
            self._incomplete_lower_warning = True
        return []

    def _enter_hang(self, hip_x: float | None) -> None:
        self._state = PullUpState.HANG
        self._hang_hip_x = hip_x
        self._swing_detected = False

    def _reset_rep_attempt(self) -> None:
        self._rep_start = None
        self._min_elbow_angle = 180.0
        self._swing_detected = False

    def _build_feedback(self, completed_rep: bool) -> tuple[str, bool]:
        if completed_rep:
            if self._swing_detected:
                return f"Rep #{self.rep_count} complete! {MSG_SWINGING}", False
            return f"Rep #{self.rep_count} complete!", False
        if self._state == PullUpState.IDLE:
            return MSG_GET_TO_HANG, False
        if self._partial_warning and self._state == PullUpState.HANG:
            return MSG_PULL_HIGHER, True
        if self._incomplete_lower_warning and self._state == PullUpState.LOWERING:
            return MSG_LOWER_ALL_THE_WAY, True
        if self._swing_detected:
            return MSG_SWINGING, True
        return f"Reps: {self.rep_count} | {self._state.value}", False

    def _status(
        self,
        feedback: str,
        *,
        is_error: bool = False,
        new_reps: list[RepEvent] | None = None,
    ) -> ExerciseStatus:
        return ExerciseStatus(
            state=self._state.value,
            progress=float(self.rep_count),
            feedback=feedback,
            is_error=is_error,
            new_reps=new_reps or [],
            progress_label=f"Reps: {self.rep_count}",
        )

    def reset(self) -> None:
        self.session_id = str(uuid.uuid4())
        self._state = PullUpState.IDLE
        self._rep_events.clear()
        self._frame_count = 0
        self._rep_start = None
        self._min_elbow_angle = 180.0
        self._hang_hip_x = None
        self._swing_detected = False
        self._partial_warning = False
        self._incomplete_lower_warning = False
        logger.info(f"PullUpExercise reset. New session_id: {self.session_id}")

    def get_summary(self) -> dict:
        total_duration = sum(e.duration_seconds for e in self._rep_events)
        avg_duration = total_duration / len(self._rep_events) if self._rep_events else 0.0
        valid_reps = sum(1 for e in self._rep_events if e.posture_valid)
        return {
            "session_id": self.session_id,
            "exercise": self.name,
            "display_name": self.display_name,
            "kind": self.kind.value,
            "met_value": self.met_value,
            "total_reps": len(self._rep_events),
            "valid_reps": valid_reps,
            "total_duration_seconds": total_duration,
            "average_rep_duration": avg_duration,
            "frames_processed": self._frame_count,
            "user_weight_kg": self.user_weight_kg,
        }
