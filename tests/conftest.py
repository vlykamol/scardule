"""Pytest configuration and shared fixtures."""

from datetime import datetime

import pytest

from activity_intelligence.core.types import Landmark, PoseResult


@pytest.fixture
def sample_landmarks() -> dict[str, Landmark]:
    """Create sample landmarks for testing."""
    return {
        "left_shoulder": Landmark(x=0.1, y=0.2, z=0.0, confidence=0.95),
        "left_elbow": Landmark(x=0.15, y=0.4, z=0.0, confidence=0.95),
        "left_wrist": Landmark(x=0.2, y=0.6, z=0.0, confidence=0.95),
        "right_shoulder": Landmark(x=0.9, y=0.2, z=0.0, confidence=0.95),
        "right_elbow": Landmark(x=0.85, y=0.4, z=0.0, confidence=0.95),
        "right_wrist": Landmark(x=0.8, y=0.6, z=0.0, confidence=0.95),
        "left_hip": Landmark(x=0.2, y=0.6, z=0.0, confidence=0.95),
        "right_hip": Landmark(x=0.8, y=0.6, z=0.0, confidence=0.95),
        "left_knee": Landmark(x=0.2, y=0.8, z=0.0, confidence=0.95),
        "right_knee": Landmark(x=0.8, y=0.8, z=0.0, confidence=0.95),
    }


@pytest.fixture
def sample_pose_result(sample_landmarks) -> PoseResult:
    """Create a sample pose result."""
    return PoseResult(
        frame_id=1,
        timestamp=datetime.now(),
        landmarks=sample_landmarks,
        confidence=0.95,
    )
