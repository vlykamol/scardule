"""Measurements taken from a pose: joint angles, slopes, distances and coordinates.

Each measurement is described by data, so an exercise file can define its own.
"""

import math
from dataclasses import dataclass

from ..core.geometry import body_tilt_degrees, clearer_side, compute_joint_angle
from ..core.types import Landmark, PoseResult

SIDES = ("left", "right")

# Kind of measurement -> how many joints it needs
MEASUREMENT_JOINTS = {
    "angle": 3,  # Degrees at the middle joint (180 = straight), from 3D positions
    "tilt": 2,  # Degrees between the line through two joints and horizontal (0-90)
    "drop": 2,  # How far the second joint is below the first (negative = above)
    "across": 2,  # Sideways distance between two joints, never negative
    "distance": 2,  # Straight-line distance between two joints
    "line_offset": 3,  # How far joint 2 is below the line from joint 1 to 3 (negative = above)
    "x": 1,  # Position across the picture: 0 = left edge, 1 = right edge
    "y": 1,  # Position down the picture: 0 = top edge, 1 = bottom edge
}
DEGREE_KINDS = ("angle", "tilt")
SCALABLE_KINDS = ("drop", "across", "distance", "line_offset")


@dataclass(frozen=True)
class Measurement:
    """One number measured from a pose.

    Attributes:
        kind: A key of MEASUREMENT_JOINTS.
        joints: Joint names. "elbow" follows `side`; "left_elbow" is always the left one.
        side: "auto" (the more clearly visible side), "left", "right", "average", or
            "lower" (the side whose shoulder is lower in the picture).
        relative_to: For distances, a chain of joints whose length counts as 1. Without it
            the unit is the picture's height, which changes with distance to the camera.
        min_visibility: Joints less visible than this make the measurement unknown.
    """

    kind: str
    joints: tuple[str, ...]
    side: str = "auto"
    relative_to: tuple[str, ...] = ()
    min_visibility: float = 0.0

    def measure(self, pose: PoseResult) -> float | None:
        """Return the value for this pose, or None if it cannot be measured."""
        # Angles need real 3D positions; the rest need to know which way is down
        landmarks = pose.world_landmarks if self.kind == "angle" else pose.landmarks
        if self.side == "average":
            values = [self._measure_side(landmarks, side, pose.aspect_ratio) for side in SIDES]
            known = [value for value in values if value is not None]
            return sum(known) / len(known) if known else None
        side: str | None = self.side
        if side == "auto":
            side = self._auto_side(landmarks)
        elif side == "lower":
            side = lower_side(pose, self.min_visibility)
        return self._measure_side(landmarks, side, pose.aspect_ratio) if side else None

    def _auto_side(self, landmarks: dict[str, Landmark]) -> str:
        sideless = tuple(j for j in self.joints + self.relative_to if not is_one_sided(j))
        return clearer_side(landmarks, sideless) if sideless else "left"

    def _measure_side(
        self, landmarks: dict[str, Landmark], side: str, aspect_ratio: float
    ) -> float | None:
        def find(names: tuple[str, ...]) -> list[Landmark] | None:
            points = [landmarks.get(n if is_one_sided(n) else f"{side}_{n}") for n in names]
            found = [p for p in points if p is not None and p.confidence >= self.min_visibility]
            return found if len(found) == len(names) else None

        points = find(self.joints)
        if points is None:
            return None
        if self.kind == "angle":
            # 0 means two joints are in the same place, so there is no angle to measure
            return compute_joint_angle(*points) or None
        if self.kind == "tilt":
            return body_tilt_degrees(points[0], points[1], aspect_ratio)
        if self.kind == "x":
            return points[0].x
        if self.kind == "y":
            return points[0].y

        if self.kind == "line_offset":
            value = _line_offset(points[0], points[1], points[2])
        else:
            first, last = points
            value = {
                "drop": last.y - first.y,
                "across": abs(last.x - first.x) * aspect_ratio,
                "distance": _image_distance(first, last, aspect_ratio),
            }[self.kind]
        if not self.relative_to:
            return value
        chain = find(self.relative_to)
        if chain is None:
            return None
        length = sum(
            _image_distance(a, b, aspect_ratio) for a, b in zip(chain, chain[1:], strict=False)
        )
        return value / length if length > 1e-6 else None


def is_one_sided(joint: str) -> bool:
    """Whether the joint name already says left or right."""
    return joint.startswith(("left_", "right_"))


def lower_side(pose: PoseResult, min_visibility: float) -> str | None:
    """The person's own side whose shoulder is lower in the picture.

    Returns None if either shoulder is seen less clearly than `min_visibility`.
    """
    left, right = (pose.landmarks.get(f"{side}_shoulder") for side in SIDES)
    if left is None or right is None:
        return None
    if min(left.confidence, right.confidence) < min_visibility:
        return None
    return "left" if left.y > right.y else "right"


def _image_distance(a: Landmark, b: Landmark, aspect_ratio: float) -> float:
    """Distance in the picture, in picture heights."""
    return math.hypot((b.x - a.x) * aspect_ratio, b.y - a.y)


def _line_offset(first: Landmark, middle: Landmark, last: Landmark) -> float:
    """How far `middle` is below the line from `first` to `last` (positive = below)."""
    span_x = last.x - first.x
    if abs(span_x) < 1e-6:
        return 0.0
    t = (middle.x - first.x) / span_x
    line_y = first.y + t * (last.y - first.y)
    return middle.y - line_y
