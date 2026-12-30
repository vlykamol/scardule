"""MediaPipe-based pose estimation implementation."""

import logging
from datetime import datetime
from typing import Any

import mediapipe as mp
import numpy as np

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

# Additional landmarks used by specific exercises (e.g. pull-up chin height).
# Kept separate from LANDMARK_NAMES so overall_confidence stays identical for push-ups.
EXTRA_LANDMARK_NAMES = {
    9: "mouth_left",
    10: "mouth_right",
}

ALL_LANDMARK_NAMES = {**LANDMARK_NAMES, **EXTRA_LANDMARK_NAMES}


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
        self._pose_visible = False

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
        landmarks: dict[str, Landmark] = {}
        world_landmarks: dict[str, Landmark] = {}
        overall_confidence = 0.0

        if results.pose_landmarks:
            landmarks = self._extract_landmarks(results.pose_landmarks)
            world_landmarks = self._extract_landmarks(results.pose_world_landmarks)
            core_confidences = [landmarks[name].confidence for name in LANDMARK_NAMES.values()]
            overall_confidence = sum(core_confidences) / len(core_confidences)
        elif self._pose_visible or self._frame_count == 1:
            # Log only when the pose is lost, not on every frame without one
            logger.warning(
                f"Frame {self._frame_count}: No pose detected. Ensure person is clearly visible."
            )
        self._pose_visible = bool(landmarks)

        return PoseResult(
            frame_id=self._frame_count,
            timestamp=datetime.now(),
            landmarks=landmarks,
            confidence=overall_confidence,
            world_landmarks=world_landmarks,
        )

    @staticmethod
    def _extract_landmarks(mp_landmarks: Any) -> dict[str, Landmark]:
        """Convert a MediaPipe landmark list to the named joints we use."""
        return {
            name: Landmark(
                x=float(mp_landmarks.landmark[idx].x),
                y=float(mp_landmarks.landmark[idx].y),
                z=float(mp_landmarks.landmark[idx].z),
                confidence=float(mp_landmarks.landmark[idx].visibility),
            )
            for idx, name in ALL_LANDMARK_NAMES.items()
        }

    def __del__(self) -> None:
        """Clean up MediaPipe resources."""
        if hasattr(self, "pose"):
            self.pose.close()
