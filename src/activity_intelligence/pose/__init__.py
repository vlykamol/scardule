"""Pose estimation module.

MediaPipe is imported lazily so code that only needs PoseEstimator or geometry
helpers does not require MediaPipe or OpenCV to be installed.
"""

from typing import TYPE_CHECKING

from .interface import PoseEstimator

if TYPE_CHECKING:
    from .mediapipe_estimator import MediaPipePoseEstimator

__all__ = ["PoseEstimator", "MediaPipePoseEstimator"]


def __getattr__(name: str):
    if name == "MediaPipePoseEstimator":
        from .mediapipe_estimator import MediaPipePoseEstimator

        return MediaPipePoseEstimator
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
