"""Front plank exercise tracking (hold-based)."""

import logging
import math
import uuid
from datetime import datetime

from ..core.geometry import (
    body_tilt_degrees,
    clearer_side,
    compute_body_angle,
    compute_knee_angle,
)
from ..core.types import (
    ExerciseKind,
    ExerciseStatus,
    HoldEvent,
    Landmark,
    PoseResult,
    done_right_percent,
)
from ..metrics.calories import PLANK_MET
from .base import Exercise
from .hold_timer import HoldState, HoldTimer

logger = logging.getLogger(__name__)

# Form check thresholds (starting values, to be tuned from recordings).
PLANK_MIN_CONFIDENCE = 0.5
PLANK_MAX_HORIZONTAL_ANGLE_DEG = 30.0  # Shoulder-to-ankle line relative to horizontal
PLANK_MIN_BODY_ANGLE_DEG = 160.0  # Shoulder-hip-ankle angle in world_landmarks
PLANK_MIN_KNEE_ANGLE_DEG = 155.0  # Hip-knee-ankle angle in world_landmarks
# How far the elbow or wrist must be below the shoulder, as a fraction of the
# shoulder-to-ankle length. Lying flat gives about 0.05, a low forearm plank about 0.18.
PLANK_MIN_ARM_DROP_RATIO = 0.10

# Feedback messages
MSG_GOOD_FORM = "Hold steady!"
MSG_GET_IN_POSITION = "Get into a plank position to start"
MSG_NOT_HORIZONTAL = "Keep your body horizontal"
MSG_LIFT_HIPS = "Lift your hips"
MSG_LOWER_HIPS = "Lower your hips"
MSG_STRAIGHTEN_KNEES = "Straighten your knees"
MSG_ARMS_BELOW_SHOULDERS = "Place your elbows or wrists under your shoulders"
MSG_LOW_CONFIDENCE = "Low pose confidence—keep head to ankles visible"


def _clear_image_joints(
    landmarks: dict[str, Landmark],
    side: str,
) -> tuple[Landmark, Landmark, Landmark] | None:
    shoulder = landmarks.get(f"{side}_shoulder")
    hip = landmarks.get(f"{side}_hip")
    ankle = landmarks.get(f"{side}_ankle")
    if shoulder is None or hip is None or ankle is None:
        return None
    if min(shoulder.confidence, hip.confidence, ankle.confidence) < PLANK_MIN_CONFIDENCE:
        return None
    return shoulder, hip, ankle


def _hip_deviation_message(shoulder: Landmark, hip: Landmark, ankle: Landmark) -> str:
    """Distinguish sagging hips (below line) from raised/piked hips (above line)."""
    span_x = ankle.x - shoulder.x
    if abs(span_x) < 1e-6:
        return MSG_LIFT_HIPS
    t = (hip.x - shoulder.x) / span_x
    line_y = shoulder.y + t * (ankle.y - shoulder.y)
    # In image coordinates, larger y is lower (closer to the floor).
    return MSG_LIFT_HIPS if hip.y > line_y else MSG_LOWER_HIPS


def _is_supported_on_arms(
    landmarks: dict[str, Landmark],
    side: str,
    shoulder: Landmark,
    ankle: Landmark,
    aspect_ratio: float,
) -> bool:
    """Return True when the visible elbow or wrist is well below the shoulder.

    Being only slightly below is not enough: that is also true when lying flat.
    """
    body_length = math.hypot((ankle.x - shoulder.x) * aspect_ratio, ankle.y - shoulder.y)
    min_drop = PLANK_MIN_ARM_DROP_RATIO * body_length
    for joint in ("elbow", "wrist"):
        pt = landmarks.get(f"{side}_{joint}")
        if (
            pt is not None
            and pt.confidence >= PLANK_MIN_CONFIDENCE
            and pt.y - shoulder.y > min_drop
        ):
            return True
    return False


class PlankExercise(Exercise):
    """Hold-based front plank exercise (supports forearm and straight-arm planks)."""

    name = "plank"
    display_name = "Plank"
    kind = ExerciseKind.HOLD
    met_value = PLANK_MET

    def __init__(self, session_id: str = "", user_weight_kg: float = 70.0):
        self.session_id = session_id or str(uuid.uuid4())
        self.user_weight_kg = user_weight_kg
        self.timer = HoldTimer(session_id=self.session_id)
        self._frame_count = 0
        self._last_timestamp: datetime | None = None

    @property
    def state(self) -> HoldState:
        return self.timer.state

    @property
    def hold_events(self) -> list[HoldEvent]:
        return self.timer.holds

    def check_form(self, pose_result: PoseResult) -> tuple[bool, str]:
        """Validate plank form for one frame using world angles and image geometry."""
        if pose_result.confidence < PLANK_MIN_CONFIDENCE or not pose_result.landmarks:
            return False, MSG_LOW_CONFIDENCE

        side = clearer_side(pose_result.landmarks, ("shoulder", "hip", "ankle"))
        image_joints = _clear_image_joints(pose_result.landmarks, side)
        if image_joints is None:
            return False, MSG_LOW_CONFIDENCE

        shoulder, hip, ankle = image_joints

        aspect_ratio = pose_result.aspect_ratio
        if body_tilt_degrees(shoulder, ankle, aspect_ratio) > PLANK_MAX_HORIZONTAL_ANGLE_DEG:
            return False, MSG_NOT_HORIZONTAL

        if not _is_supported_on_arms(pose_result.landmarks, side, shoulder, ankle, aspect_ratio):
            return False, MSG_ARMS_BELOW_SHOULDERS

        body_angle = compute_body_angle(pose_result.world_landmarks)
        if body_angle <= 0.0:
            return False, MSG_LOW_CONFIDENCE
        if body_angle < PLANK_MIN_BODY_ANGLE_DEG:
            return False, _hip_deviation_message(shoulder, hip, ankle)

        knee_angle = compute_knee_angle(pose_result.world_landmarks)
        if knee_angle <= 0.0:
            return False, MSG_LOW_CONFIDENCE
        if knee_angle < PLANK_MIN_KNEE_ANGLE_DEG:
            return False, MSG_STRAIGHTEN_KNEES

        return True, MSG_GOOD_FORM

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
            feedback = MSG_GET_IN_POSITION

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
        logger.info(f"PlankExercise reset. New session_id: {self.session_id}")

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
