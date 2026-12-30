"""Abstract interface for pose estimation."""

from abc import ABC, abstractmethod

import numpy as np

from ..core.types import PoseResult


class PoseEstimator(ABC):
    """Abstract base class for pose estimation models.

    Implementers should return normalized landmarks (0.0-1.0 range) with confidence scores.
    """

    @abstractmethod
    def estimate(self, frame: np.ndarray) -> PoseResult:
        """Estimate pose from a video frame.

        Args:
            frame: BGR frame from OpenCV (height, width, 3).

        Returns:
            PoseResult with landmarks normalized to [0, 1] range and confidence scores.
        """
        pass
