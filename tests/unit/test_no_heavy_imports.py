"""Tests ensuring exercise and tracking logic stay free of MediaPipe and OpenCV."""

import ast
import subprocess
import sys
from pathlib import Path

SRC_ROOT = Path(__file__).resolve().parents[2] / "src" / "activity_intelligence"


def test_tracking_and_exercises_count_push_up_without_mediapipe_or_cv2():
    """Blocking mediapipe and cv2 still lets tracking and exercises count one push-up."""
    script = """
import math
import sys
from datetime import datetime, timedelta

sys.modules["mediapipe"] = None
sys.modules["cv2"] = None

from activity_intelligence import tracking, exercises
from activity_intelligence.core.types import Landmark, PoseResult

ex = exercises.create_exercise("push-up")
now = datetime(2026, 1, 1)
frame = timedelta(seconds=1 / 20)
angles = [*range(170, 80, -5), *range(80, 171, 5)]

for idx, elbow in enumerate(angles, start=1):
    bend = (170 - elbow) / 90
    theta = math.radians(elbow)
    shoulder_y = 0.45 + 0.30 * bend
    img_pts = {
        "shoulder": (0.30, shoulder_y),
        "elbow": (0.30, shoulder_y + 0.15),
        "wrist": (0.30, 0.80),
        "hip": (0.48, (shoulder_y + 0.80) / 2),
        "knee": (0.60, 0.75),
        "ankle": (0.75, 0.80),
    }
    world_pts = {
        "shoulder": (0.0, 0.0),
        "elbow": (0.0, 0.3),
        "wrist": (0.3 * math.sin(theta), 0.3 - 0.3 * math.cos(theta)),
        "hip": (0.6, 0.0),
        "knee": (1.0, 0.0),
        "ankle": (1.4, 0.0),
    }
    image = {
        f"{side}_{name}": Landmark(x=x, y=y, z=0.0, confidence=0.9)
        for side in ("left", "right")
        for name, (x, y) in img_pts.items()
    }
    world = {
        f"{side}_{name}": Landmark(x=x, y=y, z=0.0, confidence=0.9)
        for side in ("left", "right")
        for name, (x, y) in world_pts.items()
    }
    ex.process_frame(PoseResult(idx, now, image, 0.9, world, aspect_ratio=16 / 9))
    now += frame

assert ex.get_summary()["total_reps"] == 1
assert tracking.measurements.Measurement is not None
assert "mediapipe" not in sys.modules or sys.modules["mediapipe"] is None
assert "cv2" not in sys.modules or sys.modules["cv2"] is None
"""
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"


def test_no_module_imports_private_names_from_another_module():
    """No source module imports a leading-underscore name from another module."""
    offenders: list[str] = []
    for path in sorted(SRC_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    if alias.name.startswith("_") and not alias.name.startswith("__"):
                        rel = path.relative_to(SRC_ROOT)
                        offenders.append(f"{rel}:{node.lineno} imports {alias.name}")
    assert offenders == [], f"Private cross-module imports found: {offenders}"
