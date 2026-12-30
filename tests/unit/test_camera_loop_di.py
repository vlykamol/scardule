"""Tests for CameraLoop dependency injection and module boundaries."""

import ast
from pathlib import Path

CAMERA_LOOP_PATH = (
    Path(__file__).resolve().parents[2] / "src" / "activity_intelligence" / "app" / "camera_loop.py"
)

FORBIDDEN_IMPORTS = {
    "cv2",
    "mediapipe",
    "sqlite3",
    "MediaPipePoseEstimator",
    "OverlayRenderer",
    "SessionDatabase",
    "SessionRepository",
}


def test_camera_loop_does_not_import_heavy_libraries_or_wrappers():
    """CameraLoop only depends on small interfaces and domain types."""
    tree = ast.parse(CAMERA_LOOP_PATH.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported.add(node.module.split(".")[0])
            for alias in node.names:
                imported.add(alias.name)
    assert imported.isdisjoint(FORBIDDEN_IMPORTS), (
        f"Forbidden imports in camera_loop.py: {sorted(imported & FORBIDDEN_IMPORTS)}"
    )
