"""Pure 3D/2D geometry helpers for pose-based exercises.

No heavy dependencies (MediaPipe, OpenCV, etc.) are imported here so tracking
and exercise logic can run anywhere.
"""

import math
from typing import NamedTuple

from .types import Landmark


class Vector3(NamedTuple):
    """3D vector."""

    x: float
    y: float
    z: float


def landmark_to_vector(landmark: Landmark) -> Vector3:
    """Convert a Landmark to a 3D vector."""
    return Vector3(landmark.x, landmark.y, landmark.z)


def vector_subtract(v1: Vector3, v2: Vector3) -> Vector3:
    """Subtract v2 from v1."""
    return Vector3(v1.x - v2.x, v1.y - v2.y, v1.z - v2.z)


def vector_dot(v1: Vector3, v2: Vector3) -> float:
    """Compute dot product."""
    return v1.x * v2.x + v1.y * v2.y + v1.z * v2.z


def vector_magnitude(v: Vector3) -> float:
    """Compute vector magnitude."""
    return math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)


def compute_joint_angle(landmark_a: Landmark, landmark_b: Landmark, landmark_c: Landmark) -> float:
    """Compute angle at joint B formed by points A-B-C.

    Uses law of cosines: angle = arccos((BA · BC) / (|BA| * |BC|)).

    Args:
        landmark_a: First point (e.g., shoulder).
        landmark_b: Joint vertex (e.g., elbow).
        landmark_c: Third point (e.g., wrist).

    Returns:
        Angle in degrees (0.0 to 180.0).
    """
    v_a = landmark_to_vector(landmark_a)
    v_b = landmark_to_vector(landmark_b)
    v_c = landmark_to_vector(landmark_c)

    ba = vector_subtract(v_a, v_b)
    bc = vector_subtract(v_c, v_b)

    mag_ba = vector_magnitude(ba)
    mag_bc = vector_magnitude(bc)

    if mag_ba < 1e-6 or mag_bc < 1e-6:
        return 0.0

    cos_angle = vector_dot(ba, bc) / (mag_ba * mag_bc)
    # Clamp to avoid numerical errors with acos
    cos_angle = max(-1.0, min(1.0, cos_angle))

    angle_rad = math.acos(cos_angle)
    angle_deg = math.degrees(angle_rad)

    return angle_deg


def compute_left_elbow_angle(landmarks: dict[str, Landmark]) -> float:
    """Compute left elbow angle from pose landmarks.

    Angle between left shoulder -> left elbow -> left wrist.

    Args:
        landmarks: Dictionary of landmark name to Landmark.

    Returns:
        Elbow angle in degrees, or 0.0 if landmarks missing.
    """
    try:
        shoulder = landmarks["left_shoulder"]
        elbow = landmarks["left_elbow"]
        wrist = landmarks["left_wrist"]
        return compute_joint_angle(shoulder, elbow, wrist)
    except KeyError:
        return 0.0


def compute_right_elbow_angle(landmarks: dict[str, Landmark]) -> float:
    """Compute right elbow angle from pose landmarks.

    Angle between right shoulder -> right elbow -> right wrist.

    Args:
        landmarks: Dictionary of landmark name to Landmark.

    Returns:
        Elbow angle in degrees, or 0.0 if landmarks missing.
    """
    try:
        shoulder = landmarks["right_shoulder"]
        elbow = landmarks["right_elbow"]
        wrist = landmarks["right_wrist"]
        return compute_joint_angle(shoulder, elbow, wrist)
    except KeyError:
        return 0.0


def compute_left_hip_angle(landmarks: dict[str, Landmark]) -> float:
    """Compute left hip angle from pose landmarks.

    Angle between left shoulder -> left hip -> left knee.

    Args:
        landmarks: Dictionary of landmark name to Landmark.

    Returns:
        Hip angle in degrees, or 0.0 if landmarks missing.
    """
    try:
        shoulder = landmarks["left_shoulder"]
        hip = landmarks["left_hip"]
        knee = landmarks["left_knee"]
        return compute_joint_angle(shoulder, hip, knee)
    except KeyError:
        return 0.0


def compute_right_hip_angle(landmarks: dict[str, Landmark]) -> float:
    """Compute right hip angle from pose landmarks.

    Angle between right shoulder -> right hip -> right knee.

    Args:
        landmarks: Dictionary of landmark name to Landmark.

    Returns:
        Hip angle in degrees, or 0.0 if landmarks missing.
    """
    try:
        shoulder = landmarks["right_shoulder"]
        hip = landmarks["right_hip"]
        knee = landmarks["right_knee"]
        return compute_joint_angle(shoulder, hip, knee)
    except KeyError:
        return 0.0


def clearer_side(landmarks: dict[str, Landmark], joints: tuple[str, ...]) -> str:
    """Pick the body side whose least visible joint is the more visible one.

    From the side or a diagonal, the far limbs are hidden and their positions are
    guesses, so averaging both sides would corrupt a good measurement.
    """

    def visibility(side: str) -> float:
        points = [landmarks.get(f"{side}_{joint}") for joint in joints]
        return min(p.confidence if p else -1.0 for p in points)

    return "left" if visibility("left") > visibility("right") else "right"


def compute_elbow_angle(landmarks: dict[str, Landmark]) -> float:
    """Compute the elbow angle of the more clearly visible arm.

    Args:
        landmarks: Dictionary of landmark name to Landmark.

    Returns:
        Elbow angle in degrees, or 0.0 if neither arm was detected.
    """
    if clearer_side(landmarks, ("shoulder", "elbow", "wrist")) == "left":
        return compute_left_elbow_angle(landmarks)
    return compute_right_elbow_angle(landmarks)


def compute_hip_angle(landmarks: dict[str, Landmark]) -> float:
    """Compute the hip angle of the more clearly visible side.

    Args:
        landmarks: Dictionary of landmark name to Landmark.

    Returns:
        Hip angle in degrees, or 0.0 if neither side was detected.
    """
    if clearer_side(landmarks, ("shoulder", "hip", "knee")) == "left":
        return compute_left_hip_angle(landmarks)
    return compute_right_hip_angle(landmarks)


def compute_body_angle(landmarks: dict[str, Landmark]) -> float:
    """Compute the shoulder-hip-ankle angle of the more clearly visible side.

    Returns:
        Angle in degrees (180 = straight body), or 0.0 if landmarks are missing.
    """
    side = clearer_side(landmarks, ("shoulder", "hip", "ankle"))
    try:
        return compute_joint_angle(
            landmarks[f"{side}_shoulder"],
            landmarks[f"{side}_hip"],
            landmarks[f"{side}_ankle"],
        )
    except KeyError:
        return 0.0


def compute_knee_angle(landmarks: dict[str, Landmark]) -> float:
    """Compute the hip-knee-ankle angle of the more clearly visible side.

    Returns:
        Angle in degrees (180 = straight leg), or 0.0 if landmarks are missing.
    """
    side = clearer_side(landmarks, ("hip", "knee", "ankle"))
    try:
        return compute_joint_angle(
            landmarks[f"{side}_hip"],
            landmarks[f"{side}_knee"],
            landmarks[f"{side}_ankle"],
        )
    except KeyError:
        return 0.0


def body_tilt_degrees(shoulder: Landmark, ankle: Landmark, aspect_ratio: float) -> float:
    """Angle in degrees between the shoulder-to-ankle line and horizontal in the image."""
    dx = abs(ankle.x - shoulder.x) * aspect_ratio
    dy = abs(ankle.y - shoulder.y)
    if dx < 1e-6 and dy < 1e-6:
        return 90.0
    return math.degrees(math.atan2(dy, dx))
