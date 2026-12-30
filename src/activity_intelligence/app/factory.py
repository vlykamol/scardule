"""Real OpenCV, MediaPipe, and SQLite implementations wired into CameraLoop."""

import logging
import shutil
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

MIN_FREE_DISK_BYTES = 5 * 1024 * 1024  # 5 MB safety margin while recording
DISK_CHECK_INTERVAL_FRAMES = 30  # Check free space and file growth once per ~second


class OpenCVFrameSource:
    """Reads frames from a camera index or a saved video file using OpenCV."""

    def __init__(self, source: int | str | Path = 0, width: int = 1280, height: int = 720):
        self.source = str(source) if isinstance(source, Path) else source
        self.width = width
        self.height = height
        self._cap: cv2.VideoCapture | None = None
        self.finished = False

    def open(self) -> bool:
        self.finished = False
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
            if not isinstance(self.source, int):
                self.finished = True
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
    """Writes raw BGR frames to an MP4 file, checking disk space and file integrity."""

    def __init__(
        self,
        record_dir: str | Path,
        exercise_name: str,
        fps: int = 30,
        *,
        min_free_bytes: int = MIN_FREE_DISK_BYTES,
        check_interval_frames: int = DISK_CHECK_INTERVAL_FRAMES,
    ):
        self.record_dir = Path(record_dir).expanduser()
        self.exercise_name = exercise_name
        self.fps = fps
        self.min_free_bytes = min_free_bytes
        self.check_interval_frames = check_interval_frames
        self._writer: cv2.VideoWriter | None = None
        self.output_path: Path | None = None
        self._frames_written = 0
        self._last_size = -1

    def write(self, frame: np.ndarray) -> None:
        if self._writer is None:
            self.record_dir.mkdir(parents=True, exist_ok=True)
            self._check_free_space()
            path = self.record_dir / f"{self.exercise_name}-{datetime.now():%Y%m%d-%H%M%S}.mp4"
            height, width = frame.shape[:2]
            fourcc = cv2.VideoWriter.fourcc(*"mp4v")
            self._writer = cv2.VideoWriter(str(path), fourcc, float(self.fps), (width, height))
            if not self._writer.isOpened():
                self._writer = None
                raise RuntimeError(f"Could not create video file {path}")
            self.output_path = path
            self._frames_written = 0
            self._last_size = -1
            logger.info("Recording camera video to %s", path)

        self._writer.write(frame)
        self._frames_written += 1

        if self._frames_written % self.check_interval_frames == 0:
            self._check_free_space()
            self._check_file_growing()

    def _check_free_space(self) -> None:
        free = shutil.disk_usage(self.record_dir).free
        if free < self.min_free_bytes:
            raise OSError(f"Low disk space in {self.record_dir} ({free} bytes free)")

    def _check_file_growing(self) -> None:
        if self.output_path is None:
            return
        size = self.output_path.stat().st_size
        if self._last_size >= 0 and size <= self._last_size:
            raise OSError(f"Recording file {self.output_path} stopped growing (disk may be full)")
        self._last_size = size

    def close(self) -> None:
        path = self.output_path
        frames_written = self._frames_written
        if self._writer is not None:
            self._writer.release()
            self._writer = None
        if path is not None and frames_written > 0:
            cap = cv2.VideoCapture(str(path))
            try:
                ok, _ = cap.read() if cap.isOpened() else (False, None)
            finally:
                cap.release()
            if not ok:
                raise OSError(f"Recording file {path} could not be read back after closing")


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
    db = SessionDatabase(db_path, timeout=1.0)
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
