"""Crunch exercise tracking (rep-based, calibrated to the user's resting pose)."""

import logging
import math
import uuid
from datetime import datetime
from enum import Enum

from ..core.types import ExerciseKind, ExerciseStatus, Landmark, PoseResult, RepEvent
from ..metrics.calories import CRUNCH_MET
from ..pose.angles import _clearer_side, compute_hip_angle, compute_joint_angle
from .base import Exercise

logger = logging.getLogger(__name__)

# Calibration and rep thresholds (starting values, to be tuned from recordings).
CRUNCH_MIN_CONFIDENCE = 0.5
CRUNCH_CALIBRATION_SECONDS = 1.0  # Lie still this long to record resting pose
CRUNCH_CALIBRATION_STABILITY_DEG = 5.0  # Max hip-angle drift allowed during calibration
CRUNCH_MAX_RESTING_TORSO_DEG = 30.0  # Torso must be close to the floor to calibrate
CRUNCH_MAX_KNEE_ANGLE_DEG = 140.0  # Knees bent (checked only when ankle is visible)

# Angle deltas relative to the user's own resting shoulder-hip-knee angle (world_landmarks).
CRUNCH_LIFTING_DROP_DEG = 8.0  # Below resting to enter LIFTING
CRUNCH_TOP_DROP_DEG = 15.0  # Below resting (with shoulder rise) to reach TOP
CRUNCH_RETURN_TOLERANCE_DEG = 5.0  # Within this of resting to complete the rep

# Image-coordinate checks (world_landmarks are hip-centered and cannot detect whole-body rise).
CRUNCH_MIN_SHOULDER_RISE_RATIO = 0.08  # Min upward shoulder shift / torso length
CRUNCH_SITUP_TORSO_DEG = 45.0  # Torso angle above floor that flags a sit-up (poor form)

# Light exponential smoothing to damp noise when lying down (1.0 disables smoothing).
CRUNCH_ANGLE_SMOOTHING_ALPHA = 0.6

# Feedback messages
MSG_LIE_STILL = "Lie still to start"
MSG_LIFT_HIGHER = "Lift your shoulders higher"
MSG_SITUP = "That's a sit-up: keep your lower back down"
MSG_LOW_CONFIDENCE = "Low pose confidence—keep head to knees visible"


class CrunchState(Enum):
    """Finite state machine states for crunch rep counting."""

    CALIBRATING = "calibrating"  # Recording resting pose while user lies still
    LYING = "lying"  # At resting position
    LIFTING = "lifting"  # Shoulders beginning to lift off the floor
    TOP = "top"  # Peak crunch reached (with shoulders raised)


def _clear_image_shoulder_hip(
    landmarks: dict[str, Landmark],
    side: str,
) -> tuple[Landmark, Landmark] | None:
    shoulder = landmarks.get(f"{side}_shoulder")
    hip = landmarks.get(f"{side}_hip")
    if shoulder is None or hip is None:
        return None
    if min(shoulder.confidence, hip.confidence) < CRUNCH_MIN_CONFIDENCE:
        return None
    return shoulder, hip


def _torso_angle_from_floor(shoulder: Landmark, hip: Landmark) -> float:
    """Angle in degrees between the shoulder-hip line and horizontal in image coords."""
    dx = abs(shoulder.x - hip.x)
    dy = abs(shoulder.y - hip.y)
    if dx < 1e-6 and dy < 1e-6:
        return 90.0
    return math.degrees(math.atan2(dy, dx))


def _visible_knee_angle(world_landmarks: dict[str, Landmark], side: str) -> float | None:
    """Return hip-knee-ankle angle if all three joints on `side` are visible, else None."""
    hip = world_landmarks.get(f"{side}_hip")
    knee = world_landmarks.get(f"{side}_knee")
    ankle = world_landmarks.get(f"{side}_ankle")
    if hip is None or knee is None or ankle is None:
        return None
    if min(hip.confidence, knee.confidence, ankle.confidence) < CRUNCH_MIN_CONFIDENCE:
        return None
    angle = compute_joint_angle(hip, knee, ankle)
    return angle if angle > 0.0 else None


class CrunchExercise(Exercise):
    """Rep-based crunch exercise calibrated to the user's resting position.

    Uses world_landmarks on the clearer side for the shoulder-hip-knee angle,
    and image landmarks to confirm shoulders rise (filtering out leg raises)
    and to detect full sit-ups (torso > 45° from horizontal).
    """

    name = "crunch"
    display_name = "Crunch"
    kind = ExerciseKind.REPS
    met_value = CRUNCH_MET

    def __init__(self, session_id: str = "", user_weight_kg: float = 70.0):
        self.session_id = session_id or str(uuid.uuid4())
        self.user_weight_kg = user_weight_kg
        self._state = CrunchState.CALIBRATING
        self._rep_events: list[RepEvent] = []
        self._frame_count = 0

        # Calibration buffers
        self._calib_start: datetime | None = None
        self._calib_angles: list[float] = []
        self._calib_shoulder_ys: list[float] = []
        self._calib_torso_lengths: list[float] = []

        # Learned resting baseline
        self._rest_hip_angle: float | None = None
        self._rest_shoulder_y: float | None = None
        self._rest_torso_length: float | None = None

        # Per-frame smoothing and rep attempt tracking
        self._smoothed_hip_angle: float | None = None
        self._rep_start: datetime | None = None
        self._min_hip_angle = 180.0
        self._max_torso_deg = 0.0
        self._situp_detected = False
        self._shallow_warning = False

    @property
    def state(self) -> CrunchState:
        return self._state

    @property
    def rep_count(self) -> int:
        return len(self._rep_events)

    @property
    def rep_events(self) -> list[RepEvent]:
        return list(self._rep_events)

    @property
    def resting_hip_angle(self) -> float | None:
        return self._rest_hip_angle

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        self._frame_count += 1

        if pose_result.confidence < CRUNCH_MIN_CONFIDENCE or not pose_result.landmarks:
            return self._status(MSG_LOW_CONFIDENCE, is_error=True)

        side = _clearer_side(pose_result.landmarks, ("shoulder", "hip", "knee"))
        sh_hip = _clear_image_shoulder_hip(pose_result.landmarks, side)
        raw_hip_angle = compute_hip_angle(pose_result.world_landmarks)
        if sh_hip is None or raw_hip_angle <= 0.0:
            return self._status(MSG_LOW_CONFIDENCE, is_error=True)

        shoulder, hip = sh_hip
        hip_angle = self._smooth_angle(raw_hip_angle)
        torso_deg = _torso_angle_from_floor(shoulder, hip)
        torso_length = math.hypot(shoulder.x - hip.x, shoulder.y - hip.y)
        knee_angle = _visible_knee_angle(pose_result.world_landmarks, side)

        if self._state == CrunchState.CALIBRATING:
            self._calibrate(
                pose_result.timestamp, hip_angle, shoulder.y, torso_deg, torso_length, knee_angle
            )
            feedback = (
                MSG_LIE_STILL if self._state == CrunchState.CALIBRATING else "Ready! Start crunches"
            )
            return self._status(feedback)

        new_reps = self._advance(pose_result.timestamp, hip_angle, shoulder.y, torso_deg)
        feedback, is_error = self._build_feedback(new_reps[0] if new_reps else None)
        return self._status(feedback, is_error=is_error, new_reps=new_reps)

    def _smooth_angle(self, angle: float) -> float:
        if self._smoothed_hip_angle is None:
            self._smoothed_hip_angle = angle
        else:
            alpha = CRUNCH_ANGLE_SMOOTHING_ALPHA
            self._smoothed_hip_angle = alpha * angle + (1.0 - alpha) * self._smoothed_hip_angle
        return self._smoothed_hip_angle

    def _calibrate(
        self,
        timestamp: datetime,
        hip_angle: float,
        shoulder_y: float,
        torso_deg: float,
        torso_length: float,
        knee_angle: float | None,
    ) -> None:
        knees_ok = knee_angle is None or knee_angle <= CRUNCH_MAX_KNEE_ANGLE_DEG
        if torso_deg > CRUNCH_MAX_RESTING_TORSO_DEG or not knees_ok or torso_length < 1e-4:
            self._clear_calibration()
            return

        if self._calib_start is None:
            self._calib_start = timestamp
            self._calib_angles = [hip_angle]
            self._calib_shoulder_ys = [shoulder_y]
            self._calib_torso_lengths = [torso_length]
            return

        if abs(hip_angle - self._calib_angles[0]) > CRUNCH_CALIBRATION_STABILITY_DEG:
            self._calib_start = timestamp
            self._calib_angles = [hip_angle]
            self._calib_shoulder_ys = [shoulder_y]
            self._calib_torso_lengths = [torso_length]
            return

        self._calib_angles.append(hip_angle)
        self._calib_shoulder_ys.append(shoulder_y)
        self._calib_torso_lengths.append(torso_length)

        if (timestamp - self._calib_start).total_seconds() >= CRUNCH_CALIBRATION_SECONDS:
            self._rest_hip_angle = sum(self._calib_angles) / len(self._calib_angles)
            self._rest_shoulder_y = sum(self._calib_shoulder_ys) / len(self._calib_shoulder_ys)
            self._rest_torso_length = sum(self._calib_torso_lengths) / len(
                self._calib_torso_lengths
            )
            self._state = CrunchState.LYING
            logger.info(f"Crunch baseline calibrated: hip_angle={self._rest_hip_angle:.1f}°")

    def _clear_calibration(self) -> None:
        self._calib_start = None
        self._calib_angles.clear()
        self._calib_shoulder_ys.clear()
        self._calib_torso_lengths.clear()

    def _shoulders_rose(self, shoulder_y: float) -> bool:
        if self._rest_shoulder_y is None or self._rest_torso_length is None:
            return False
        # Smaller y in image coordinates means shoulders rose higher off the floor.
        rise_ratio = (self._rest_shoulder_y - shoulder_y) / self._rest_torso_length
        return rise_ratio >= CRUNCH_MIN_SHOULDER_RISE_RATIO

    def _advance(
        self,
        timestamp: datetime,
        hip_angle: float,
        shoulder_y: float,
        torso_deg: float,
    ) -> list[RepEvent]:
        assert self._rest_hip_angle is not None
        drop = self._rest_hip_angle - hip_angle
        shoulders_up = self._shoulders_rose(shoulder_y)

        if self._state == CrunchState.LYING:
            if drop >= CRUNCH_LIFTING_DROP_DEG and shoulders_up:
                self._state = CrunchState.LIFTING
                self._rep_start = timestamp
                self._min_hip_angle = hip_angle
                self._max_torso_deg = torso_deg
                self._situp_detected = torso_deg > CRUNCH_SITUP_TORSO_DEG
                self._shallow_warning = False
            return []

        if self._state == CrunchState.LIFTING:
            self._min_hip_angle = min(self._min_hip_angle, hip_angle)
            self._max_torso_deg = max(self._max_torso_deg, torso_deg)
            if torso_deg > CRUNCH_SITUP_TORSO_DEG:
                self._situp_detected = True

            if drop >= CRUNCH_TOP_DROP_DEG and shoulders_up:
                self._state = CrunchState.TOP
            elif drop <= CRUNCH_RETURN_TOLERANCE_DEG:
                # Returned to floor without reaching crunch peak.
                self._shallow_warning = True
                self._reset_attempt()
                self._state = CrunchState.LYING
            return []

        # CrunchState.TOP
        self._min_hip_angle = min(self._min_hip_angle, hip_angle)
        self._max_torso_deg = max(self._max_torso_deg, torso_deg)
        if torso_deg > CRUNCH_SITUP_TORSO_DEG:
            self._situp_detected = True

        if drop <= CRUNCH_RETURN_TOLERANCE_DEG:
            duration = (timestamp - self._rep_start).total_seconds() if self._rep_start else 0.0
            rep = RepEvent(
                rep_number=len(self._rep_events) + 1,
                session_id=self.session_id,
                timestamp=timestamp,
                duration_seconds=max(0.0, duration),
                max_depth=self._min_hip_angle,
                posture_valid=not self._situp_detected,
                feedback=MSG_SITUP if self._situp_detected else "Good rep!",
            )
            self._rep_events.append(rep)
            self._shallow_warning = False
            self._reset_attempt()
            self._state = CrunchState.LYING
            return [rep]
        return []

    def _reset_attempt(self) -> None:
        self._rep_start = None
        self._min_hip_angle = 180.0
        self._max_torso_deg = 0.0
        self._situp_detected = False

    def _build_feedback(self, completed_rep: RepEvent | None) -> tuple[str, bool]:
        if completed_rep is not None:
            if not completed_rep.posture_valid:
                return MSG_SITUP, True
            return f"Rep #{self.rep_count} complete!", False
        if self._situp_detected:
            return MSG_SITUP, True
        if self._shallow_warning and self._state == CrunchState.LYING:
            return MSG_LIFT_HIGHER, True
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
        self._state = CrunchState.CALIBRATING
        self._rep_events.clear()
        self._frame_count = 0
        self._clear_calibration()
        self._rest_hip_angle = None
        self._rest_shoulder_y = None
        self._rest_torso_length = None
        self._smoothed_hip_angle = None
        self._reset_attempt()
        self._shallow_warning = False
        logger.info(f"CrunchExercise reset. New session_id: {self.session_id}")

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
