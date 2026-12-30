"""Real OpenCV, MediaPipe, and SQLite implementations wired into CameraLoop."""

import logging
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from ..exercises import create_exercise
from ..pose.mediapipe_estimator import MediaPipePoseEstimator
from ..storage.db import SessionDatabase
from ..storage.repo import SessionRepository
from ..ui.overlay import OverlayRenderer
from .camera_loop import CameraLoop

logger = logging.getLogger(__name__)


class OpenCVFrameSource:
    """Reads frames from a camera index or a saved video file using OpenCV."""

    def __init__(self, source: int | str | Path = 0, width: int = 1280, height: int = 720):
        self.source = str(source) if isinstance(source, Path) else source
        self.width = width
        self.height = height
        self._cap: cv2.VideoCapture | None = None

    def open(self) -> bool:
        self._cap = cv2.VideoCapture(self.source)
        if not self._cap.isOpened():
            logger.error("Failed to open video source %r", self.source)
            self._cap = None
            return False
        if isinstance(self.source, int):
            self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
            self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        return True

    def read(self) -> tuple[bool, np.ndarray | None]:
        if self._cap is None:
            return False, None
        ret, frame = self._cap.read()
        if not ret:
            return False, None
        return True, frame

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


class OpenCVDisplay:
    """Displays frames in an OpenCV window and polls keyboard input."""

    def show(self, title: str, frame: np.ndarray) -> None:
        cv2.imshow(title, frame)

    def poll_key(self) -> int:
        return int(cv2.waitKey(1) & 0xFF)

    def close(self) -> None:
        cv2.destroyAllWindows()


class OpenCVRecorder:
    """Writes raw BGR frames to an MP4 file, opening the writer on first frame."""

    def __init__(self, record_dir: str | Path, exercise_name: str, fps: int = 30):
        self.record_dir = Path(record_dir).expanduser()
        self.exercise_name = exercise_name
        self.fps = fps
        self._writer: cv2.VideoWriter | None = None
        self.output_path: Path | None = None

    def write(self, frame: np.ndarray) -> None:
        if self._writer is None:
            self.record_dir.mkdir(parents=True, exist_ok=True)
            path = self.record_dir / f"{self.exercise_name}-{datetime.now():%Y%m%d-%H%M%S}.mp4"
            height, width = frame.shape[:2]
            fourcc = cv2.VideoWriter.fourcc(*"mp4v")
            self._writer = cv2.VideoWriter(str(path), fourcc, float(self.fps), (width, height))
            if not self._writer.isOpened():
                self._writer = None
                raise RuntimeError(f"Could not create video file {path}")
            self.output_path = path
            logger.info("Recording camera video to %s", path)
        self._writer.write(frame)

    def close(self) -> None:
        if self._writer is not None:
            self._writer.release()
            self._writer = None


def build_camera_loop(
    *,
    camera_index: int = 0,
    user_weight_kg: float = 70.0,
    db_path: str = "activity_intelligence.db",
    target_fps: int = 30,
    record_dir: str | None = None,
    exercise_name: str = "push-up",
    video_path: str | Path | None = None,
) -> CameraLoop:
    """Construct a CameraLoop wired with real OpenCV, MediaPipe, and SQLite components."""
    source: int | str | Path = video_path if video_path is not None else camera_index
    frame_source = OpenCVFrameSource(source)
    pose_estimator = MediaPipePoseEstimator(model_complexity=1)
    exercise = create_exercise(exercise_name, user_weight_kg=user_weight_kg)
    overlay_renderer = OverlayRenderer(draw_skeleton=True)
    display = OpenCVDisplay()
    recorder = OpenCVRecorder(record_dir, exercise.name, fps=target_fps) if record_dir else None
    db = SessionDatabase(db_path)
    store = SessionRepository(db)
    return CameraLoop(
        frame_source=frame_source,
        pose_estimator=pose_estimator,
        exercise=exercise,
        overlay_renderer=overlay_renderer,
        display=display,
        store=store,
        recorder=recorder,
        user_weight_kg=user_weight_kg,
    )
