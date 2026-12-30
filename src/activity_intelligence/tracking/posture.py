"""Posture validation for push-up form.

Checks for common posture errors: sagging hips, bent back, etc.
"""

from ..core.types import PoseResult
from ..pose.angles import compute_hip_angle

# Hip angle thresholds (degrees)
# For a straight body in a push-up, hip angle should be ~160-180 degrees
HIP_SAGGING_THRESHOLD = 140.0  # Below this = sagging hips


class PostureChecker:
    """Validates push-up posture from pose estimates."""

    def __init__(
        self,
        hip_sagging_threshold: float = HIP_SAGGING_THRESHOLD,
        min_confidence: float = 0.5,
    ):
        """Initialize posture checker.

        Args:
            hip_sagging_threshold: Minimum hip angle (degrees) to avoid sagging.
            min_confidence: Minimum pose confidence to assess posture.
        """
        self.hip_sagging_threshold = hip_sagging_threshold
        self.min_confidence = min_confidence

    def check(self, pose_result: PoseResult) -> tuple[bool, str]:
        """Check posture validity from pose result.

        Args:
            pose_result: PoseResult from estimator.

        Returns:
            Tuple of (is_valid, feedback_message).
        """
        if pose_result.confidence < self.min_confidence:
            return False, "Low pose confidence—move closer or adjust lighting."

        if not pose_result.landmarks:
            return False, "No pose detected."

        hip_angle = compute_hip_angle(pose_result.world_landmarks)
        if 0 < hip_angle < self.hip_sagging_threshold:
            return False, f"Hips sagging (angle: {hip_angle:.1f}°)—keep body straight."

        return True, "Good form!"
