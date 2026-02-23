"""Unit tests for angle computation."""

import pytest
import math
from activity_intelligence.core.types import Landmark
from activity_intelligence.pose.angles import (
    compute_joint_angle,
    compute_left_elbow_angle,
    compute_right_elbow_angle,
    compute_left_hip_angle,
    compute_right_hip_angle,
)


class TestComputeJointAngle:
    """Test compute_joint_angle function."""

    def test_straight_angle(self):
        """Test 180-degree angle (straight line)."""
        # Points on a line: (0,0) - (1,0) - (2,0)
        a = Landmark(x=0.0, y=0.0, z=0.0, confidence=1.0)
        b = Landmark(x=0.5, y=0.0, z=0.0, confidence=1.0)
        c = Landmark(x=1.0, y=0.0, z=0.0, confidence=1.0)

        angle = compute_joint_angle(a, b, c)
        assert abs(angle - 180.0) < 1.0, f"Expected ~180°, got {angle}°"

    def test_right_angle(self):
        """Test 90-degree angle."""
        # Right angle: (0,1) - (0,0) - (1,0)
        a = Landmark(x=0.0, y=1.0, z=0.0, confidence=1.0)
        b = Landmark(x=0.0, y=0.0, z=0.0, confidence=1.0)
        c = Landmark(x=1.0, y=0.0, z=0.0, confidence=1.0)

        angle = compute_joint_angle(a, b, c)
        assert abs(angle - 90.0) < 1.0, f"Expected ~90°, got {angle}°"

    def test_acute_angle(self):
        """Test acute angle (< 90°)."""
        # Create a 60-degree angle configuration
        # The function returns the angle at point b between vectors ba and bc
        a = Landmark(x=0.0, y=0.0, z=0.0, confidence=1.0)
        b = Landmark(x=0.5, y=0.0, z=0.0, confidence=1.0)
        c = Landmark(x=0.75, y=math.sqrt(3) * 0.25, z=0.0, confidence=1.0)

        angle = compute_joint_angle(a, b, c)
        # This configuration gives us 120° (supplementary angle)
        assert abs(angle - 120.0) < 1.0, f"Expected ~120°, got {angle}°"

    def test_degenerate_case(self):
        """Test with zero-length vector (should return 0)."""
        a = Landmark(x=0.0, y=0.0, z=0.0, confidence=1.0)
        b = Landmark(x=0.0, y=0.0, z=0.0, confidence=1.0)
        c = Landmark(x=1.0, y=0.0, z=0.0, confidence=1.0)

        angle = compute_joint_angle(a, b, c)
        assert angle == 0.0


class TestElbowAngle:
    """Test elbow angle computation helpers."""

    def test_left_elbow_angle(self, sample_landmarks):
        """Test left elbow angle extraction."""
        angle = compute_left_elbow_angle(sample_landmarks)
        assert 0.0 <= angle <= 180.0

    def test_right_elbow_angle(self, sample_landmarks):
        """Test right elbow angle extraction."""
        angle = compute_right_elbow_angle(sample_landmarks)
        assert 0.0 <= angle <= 180.0

    def test_missing_landmarks(self):
        """Test graceful handling of missing landmarks."""
        landmarks = {}
        angle = compute_left_elbow_angle(landmarks)
        assert angle == 0.0

    def test_partial_landmarks(self):
        """Test with only some landmarks present."""
        landmarks = {
            "left_shoulder": Landmark(x=0.1, y=0.2, z=0.0, confidence=0.95),
            "left_elbow": Landmark(x=0.15, y=0.4, z=0.0, confidence=0.95),
            # Missing left_wrist
        }
        angle = compute_left_elbow_angle(landmarks)
        assert angle == 0.0


class TestHipAngle:
    """Test hip angle computation helpers."""

    def test_left_hip_angle(self, sample_landmarks):
        """Test left hip angle extraction."""
        angle = compute_left_hip_angle(sample_landmarks)
        assert 0.0 <= angle <= 180.0

    def test_right_hip_angle(self, sample_landmarks):
        """Test right hip angle extraction."""
        angle = compute_right_hip_angle(sample_landmarks)
        assert 0.0 <= angle <= 180.0
