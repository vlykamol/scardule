"""MediaPipe-based pose estimation implementation."""

from datetime import datetime
import logging
import numpy as np
import mediapipe as mp
from ..core.types import Landmark, PoseResult
from .interface import PoseEstimator

logger = logging.getLogger(__name__)

# MediaPipe landmark indices for common joints
LANDMARK_NAMES = {
    11: "left_shoulder",
    12: "right_shoulder",
    13: "left_elbow",
    14: "right_elbow",
    15: "left_wrist",
    16: "right_wrist",
    23: "left_hip",
    24: "right_hip",
    25: "left_knee",
    26: "right_knee",
    27: "left_ankle",
    28: "right_ankle",
}


class MediaPipePoseEstimator(PoseEstimator):
    """Pose estimator using MediaPipe Pose model.

    Provides normalized landmarks with confidence scores.
    """

    def __init__(self, model_complexity: int = 1, min_confidence: float = 0.5):
        """Initialize MediaPipe pose estimator.

        Args:
            model_complexity: 0 (lite), 1 (full), or 2 (heavy). Default 1.
            min_confidence: Minimum confidence threshold for pose detection.
        """
        self.model_complexity = model_complexity
        self.min_confidence = min_confidence
        self._frame_count = 0

        self.mp_pose = mp.solutions.pose
        self.pose = self.mp_pose.Pose(
            static_image_mode=False,
            model_complexity=model_complexity,
            smooth_landmarks=True,
            min_detection_confidence=min_confidence,
            min_tracking_confidence=min_confidence,
        )

    def estimate(self, frame: np.ndarray) -> PoseResult:
        """Estimate pose from a video frame.

        Args:
            frame: BGR frame from OpenCV (height, width, 3).

        Returns:
            PoseResult with normalized landmarks and confidence.
        """
        self._frame_count += 1

        # Convert BGR to RGB for MediaPipe
        rgb_frame = frame[:, :, ::-1]

        # Run inference
        results = self.pose.process(rgb_frame)

        # Extract landmarks
        landmarks = {}
        overall_confidence = 0.0

        if results.pose_landmarks:
            confidences = []
            for idx, name in LANDMARK_NAMES.items():
                mp_landmark = results.pose_landmarks.landmark[idx]
                landmark = Landmark(
                    x=float(mp_landmark.x),
                    y=float(mp_landmark.y),
                    z=float(mp_landmark.z),
                    confidence=float(mp_landmark.visibility),
                )
                landmarks[name] = landmark
                confidences.append(float(mp_landmark.visibility))

            overall_confidence = (
                sum(confidences) / len(confidences) if confidences else 0.0
            )
        else:
            logger.warning(
                f"Frame {self._frame_count}: No pose detected. "
                f"Ensure person is clearly visible."
            )
            overall_confidence = 0.0

        return PoseResult(
            frame_id=self._frame_count,
            timestamp=datetime.now(),
            landmarks=landmarks,
            confidence=overall_confidence,
        )

    def __del__(self) -> None:
        """Clean up MediaPipe resources."""
        if hasattr(self, "pose"):
            self.pose.close()
