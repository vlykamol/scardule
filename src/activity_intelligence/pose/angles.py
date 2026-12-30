"""Backwards-compatible re-exports of the pure geometry helpers in core.geometry."""

from ..core.geometry import (
    Vector3,
    body_tilt_degrees,
    clearer_side,
    compute_body_angle,
    compute_elbow_angle,
    compute_hip_angle,
    compute_joint_angle,
    compute_knee_angle,
    compute_left_elbow_angle,
    compute_left_hip_angle,
    compute_right_elbow_angle,
    compute_right_hip_angle,
    landmark_to_vector,
    vector_dot,
    vector_magnitude,
    vector_subtract,
)

__all__ = [
    "Vector3",
    "body_tilt_degrees",
    "clearer_side",
    "compute_body_angle",
    "compute_elbow_angle",
    "compute_hip_angle",
    "compute_joint_angle",
    "compute_knee_angle",
    "compute_left_elbow_angle",
    "compute_left_hip_angle",
    "compute_right_elbow_angle",
    "compute_right_hip_angle",
    "landmark_to_vector",
    "vector_dot",
    "vector_magnitude",
    "vector_subtract",
]
