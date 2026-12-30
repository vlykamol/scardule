"""Side plank exercise tracking (hold-based, tracked per supporting side)."""

import logging
import math
import uuid
from datetime import datetime

from ..core.types import ExerciseKind, ExerciseStatus, HoldEvent, Landmark, PoseResult
from ..metrics.calories import SIDE_PLANK_MET
from ..pose.angles import compute_body_angle, compute_joint_angle, compute_knee_angle
from .base import Exercise
from .hold_timer import HoldState, HoldTimer

logger = logging.getLogger(__name__)

# Form and side-stability thresholds (starting values, to be tuned from recordings).
SIDE_PLANK_MIN_CONFIDENCE = 0.5
SIDE_PLANK_MIN_BODY_ANGLE_DEG = 160.0  # Shoulder-hip-ankle angle in world_landmarks
SIDE_PLANK_MIN_KNEE_ANGLE_DEG = 155.0  # Hip-knee-ankle angle (kneeling planks excluded in v1)
SIDE_PLANK_MIN_SHOULDER_STACK_RATIO = 0.65  # |dy| / dist between shoulders (stacked = ~1.0)
SIDE_PLANK_MIN_HIP_LIFT_RATIO = 0.05  # Hip height above support-to-ankle line / body length
SIDE_PLANK_MAX_ARM_X_RATIO = 0.45  # Max |support.x - shoulder.x| / body length
SIDE_PLANK_SIDE_SWITCH_DELAY_SECONDS = 1.0  # Ignore brief left/right tracking swaps

# Feedback messages
MSG_GOOD_FORM = "Hold steady!"
MSG_GET_IN_POSITION = "Get into a side plank facing the camera"
MSG_STACK_SHOULDERS = "Stack your shoulders"
MSG_LIFT_HIPS = "Lift your hips"
MSG_STRAIGHTEN_BODY = "Keep your body in a straight line"
MSG_STRAIGHTEN_KNEES = "Straighten your knees"
MSG_ARM_POSITION = "Place your supporting elbow or wrist under your shoulder"
MSG_LOW_CONFIDENCE = "Low pose confidence—keep head to ankles visible"


def _is_visible(landmark: Landmark | None) -> bool:
    return landmark is not None and landmark.confidence >= SIDE_PLANK_MIN_CONFIDENCE


def _detect_supporting_side(landmarks: dict[str, Landmark]) -> str | None:
    """Return 'left' or 'right' for the lower shoulder in image coordinates."""
    left_shoulder = landmarks.get("left_shoulder")
    right_shoulder = landmarks.get("right_shoulder")
    if left_shoulder is None or right_shoulder is None:
        return None
    if not (_is_visible(left_shoulder) and _is_visible(right_shoulder)):
        return None
    # Larger y in image coordinates means lower (closer to the floor).
    return "left" if left_shoulder.y > right_shoulder.y else "right"


def _shoulders_stacked(landmarks: dict[str, Landmark]) -> bool:
    """Return True when one shoulder sits clearly above the other in the image."""
    left_shoulder = landmarks.get("left_shoulder")
    right_shoulder = landmarks.get("right_shoulder")
    if left_shoulder is None or right_shoulder is None:
        return False
    if not (_is_visible(left_shoulder) and _is_visible(right_shoulder)):
        return False
    dx = right_shoulder.x - left_shoulder.x
    dy = right_shoulder.y - left_shoulder.y
    dist = math.hypot(dx, dy)
    if dist < 1e-4:
        return False
    return abs(dy) / dist >= SIDE_PLANK_MIN_SHOULDER_STACK_RATIO


def _supporting_contact(landmarks: dict[str, Landmark], side: str) -> Landmark | None:
    """Return the supporting wrist or elbow below the shoulder, if visible."""
    shoulder = landmarks.get(f"{side}_shoulder")
    if shoulder is None or not _is_visible(shoulder):
        return None
    candidates: list[Landmark] = []
    for joint in ("elbow", "wrist"):
        pt = landmarks.get(f"{side}_{joint}")
        if pt is not None and _is_visible(pt) and pt.y > shoulder.y:
            candidates.append(pt)
    if not candidates:
        return None
    # Use the lowest visible contact point on the floor.
    return max(candidates, key=lambda pt: pt.y)


def _reference_joints(
    landmarks: dict[str, Landmark],
    side: str,
) -> tuple[Landmark, Landmark, Landmark] | None:
    """Return visible shoulder, hip, ankle from `side`, falling back to the opposite side."""
    other = "right" if side == "left" else "left"
    for candidate in (side, other):
        shoulder = landmarks.get(f"{candidate}_shoulder")
        hip = landmarks.get(f"{candidate}_hip")
        ankle = landmarks.get(f"{candidate}_ankle")
        if (
            shoulder is not None
            and hip is not None
            and ankle is not None
            and _is_visible(shoulder)
            and _is_visible(hip)
            and _is_visible(ankle)
        ):
            return shoulder, hip, ankle
    return None


def _hips_lifted_above_support_line(
    support: Landmark,
    hip: Landmark,
    ankle: Landmark,
    body_length: float,
) -> bool:
    """Return True when the hips are clearly above the support-to-ankle line."""
    span_x = ankle.x - support.x
    if abs(span_x) < 1e-5:
        return False
    t = (hip.x - support.x) / span_x
    line_y = support.y + t * (ankle.y - support.y)
    # In image coords, smaller y is higher above the floor.
    return (line_y - hip.y) >= SIDE_PLANK_MIN_HIP_LIFT_RATIO * body_length


def _world_body_angle(world_landmarks: dict[str, Landmark], side: str) -> float:
    """Compute shoulder-hip-ankle angle using world_landmarks on `side` or clearer side."""
    pts = [
        world_landmarks.get(f"{side}_shoulder"),
        world_landmarks.get(f"{side}_hip"),
        world_landmarks.get(f"{side}_ankle"),
    ]
    if all(p is not None and p.confidence >= SIDE_PLANK_MIN_CONFIDENCE for p in pts):
        assert pts[0] and pts[1] and pts[2]
        return compute_joint_angle(pts[0], pts[1], pts[2])
    return compute_body_angle(world_landmarks)


def _side_stats(holds: list[HoldEvent], side: str) -> tuple[float, float]:
    side_holds = [h.duration_seconds for h in holds if h.side == side]
    return (max(side_holds, default=0.0), sum(side_holds))


class SidePlankExercise(Exercise):
    """Hold-based side plank exercise tracking left and right sides separately."""

    name = "side-plank"
    display_name = "Side Plank"
    kind = ExerciseKind.HOLD
    met_value = SIDE_PLANK_MET

    def __init__(self, session_id: str = "", user_weight_kg: float = 70.0):
        self.session_id = session_id or str(uuid.uuid4())
        self.user_weight_kg = user_weight_kg
        self.timer = HoldTimer(session_id=self.session_id)
        self._frame_count = 0
        self._last_timestamp: datetime | None = None
        self._confirmed_side: str | None = None
        self._pending_side: str | None = None
        self._pending_side_since: datetime | None = None

    @property
    def state(self) -> HoldState:
        return self.timer.state

    @property
    def active_side(self) -> str | None:
        return self._confirmed_side

    @property
    def hold_events(self) -> list[HoldEvent]:
        return self.timer.holds

    def check_form(self, pose_result: PoseResult) -> tuple[bool, str, str | None]:
        """Validate side plank form and return (is_valid, feedback, detected_side)."""
        if pose_result.confidence < SIDE_PLANK_MIN_CONFIDENCE or not pose_result.landmarks:
            return False, MSG_LOW_CONFIDENCE, None

        side = _detect_supporting_side(pose_result.landmarks)
        if side is None:
            return False, MSG_LOW_CONFIDENCE, None

        if not _shoulders_stacked(pose_result.landmarks):
            return False, MSG_STACK_SHOULDERS, side

        refs = _reference_joints(pose_result.landmarks, side)
        if refs is None:
            return False, MSG_LOW_CONFIDENCE, side
        shoulder, hip, ankle = refs
        body_length = math.hypot(ankle.x - shoulder.x, ankle.y - shoulder.y)
        if body_length < 1e-4:
            return False, MSG_LOW_CONFIDENCE, side

        support = _supporting_contact(pose_result.landmarks, side)
        if support is None:
            return False, MSG_ARM_POSITION, side

        support_shoulder = pose_result.landmarks[f"{side}_shoulder"]
        if abs(support.x - support_shoulder.x) > SIDE_PLANK_MAX_ARM_X_RATIO * body_length:
            return False, MSG_ARM_POSITION, side

        if not _hips_lifted_above_support_line(support, hip, ankle, body_length):
            return False, MSG_LIFT_HIPS, side

        return self._check_world_angles(pose_result.world_landmarks, side)

    @staticmethod
    def _check_world_angles(
        world_landmarks: dict[str, Landmark],
        side: str,
    ) -> tuple[bool, str, str]:
        body_angle = _world_body_angle(world_landmarks, side)
        if body_angle <= 0.0:
            return False, MSG_LOW_CONFIDENCE, side
        if body_angle < SIDE_PLANK_MIN_BODY_ANGLE_DEG:
            return False, MSG_STRAIGHTEN_BODY, side

        knee_angle = compute_knee_angle(world_landmarks)
        if knee_angle <= 0.0:
            return False, MSG_LOW_CONFIDENCE, side
        if knee_angle < SIDE_PLANK_MIN_KNEE_ANGLE_DEG:
            return False, MSG_STRAIGHTEN_KNEES, side

        return True, MSG_GOOD_FORM, side

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        self._frame_count += 1
        timestamp = pose_result.timestamp
        self._last_timestamp = timestamp

        is_valid, feedback, detected_side = self.check_form(pose_result)
        new_holds = self._update_side_and_timer(timestamp, is_valid, detected_side)

        current = self.timer.current_elapsed(timestamp)
        best = max(self.timer.best_hold_seconds, current)
        side_label = self._confirmed_side or detected_side or "--"

        if self.timer.state == HoldState.CONFIRMING and is_valid:
            feedback = f"Starting {side_label} side hold..."
        elif self.timer.state == HoldState.IDLE and is_valid:
            feedback = MSG_GET_IN_POSITION

        return ExerciseStatus(
            state=self.timer.state.value,
            progress=current,
            feedback=feedback,
            is_error=not is_valid and self.timer.state in (HoldState.HOLDING, HoldState.PAUSED),
            new_holds=new_holds,
            progress_label=f"Hold ({side_label}): {current:.1f}s",
            secondary_text=f"Best: {best:.1f}s | Side: {side_label}",
        )

    def _update_side_and_timer(
        self,
        timestamp: datetime,
        is_valid: bool,
        detected_side: str | None,
    ) -> list[HoldEvent]:
        new_holds: list[HoldEvent] = []

        if self._confirmed_side is None:
            if is_valid and detected_side is not None:
                self._confirmed_side = detected_side
                self._pending_side = None
                self._pending_side_since = None
            new_holds.extend(self.timer.update(timestamp, is_valid, side=self._confirmed_side))
            return new_holds

        if detected_side is None or detected_side == self._confirmed_side:
            self._pending_side = None
            self._pending_side_since = None
            new_holds.extend(self.timer.update(timestamp, is_valid, side=self._confirmed_side))
            if self.timer.state == HoldState.IDLE:
                self._confirmed_side = None
            return new_holds

        # Detected side differs: require it to remain stable before switching holds.
        if self._pending_side != detected_side:
            self._pending_side = detected_side
            self._pending_side_since = timestamp
            # Treat brief left/right swap as noise on the current hold.
            return new_holds

        assert self._pending_side_since is not None
        if (timestamp - self._pending_side_since).total_seconds() >= (
            SIDE_PLANK_SIDE_SWITCH_DELAY_SECONDS
        ):
            new_holds.extend(self.timer.finalize_at(self._pending_side_since))
            self._confirmed_side = detected_side
            self._pending_side = None
            self._pending_side_since = None
            # Start confirming the new side from when it first stabilized.
            new_holds.extend(self.timer.update(timestamp, is_valid, side=self._confirmed_side))
        return new_holds

    def finalize(self) -> list[HoldEvent]:
        if self._last_timestamp is not None:
            return self.timer.finalize_at(self._last_timestamp)
        return self.timer.finalize()

    def reset(self) -> None:
        self.session_id = str(uuid.uuid4())
        self.timer.reset(self.session_id)
        self._frame_count = 0
        self._last_timestamp = None
        self._confirmed_side = None
        self._pending_side = None
        self._pending_side_since = None
        logger.info(f"SidePlankExercise reset. New session_id: {self.session_id}")

    def get_summary(self) -> dict:
        holds = self.timer.holds
        total_duration = sum(h.duration_seconds for h in holds)
        best_hold = max((h.duration_seconds for h in holds), default=0.0)
        left_best, left_total = _side_stats(holds, "left")
        right_best, right_total = _side_stats(holds, "right")
        return {
            "session_id": self.session_id,
            "exercise": self.name,
            "display_name": self.display_name,
            "kind": self.kind.value,
            "met_value": self.met_value,
            "total_holds": len(holds),
            "total_duration_seconds": total_duration,
            "best_hold_seconds": best_hold,
            "left_best_seconds": left_best,
            "left_total_seconds": left_total,
            "right_best_seconds": right_best,
            "right_total_seconds": right_total,
            "side_difference_seconds": abs(left_total - right_total),
            "frames_processed": self._frame_count,
            "user_weight_kg": self.user_weight_kg,
        }
