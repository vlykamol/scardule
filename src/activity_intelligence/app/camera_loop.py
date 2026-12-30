"""Main camera loop for real-time exercise tracking.

Orchestrates pose estimation, exercise tracking, persistence, and overlay rendering.
"""

import logging
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

from ..core.types import HoldEvent, RepEvent
from ..exercises import Exercise, PushUpExercise, create_exercise
from ..metrics.calories import estimate_calories
from ..pose.mediapipe_estimator import MediaPipePoseEstimator
from ..storage.db import SessionDatabase
from ..storage.repo import SessionRepository
from ..tracking.rep_counter import RepCounter
from ..ui.overlay import OverlayRenderer

logger = logging.getLogger(__name__)


class CameraLoop:
    """Main camera loop orchestrator."""

    def __init__(
        self,
        camera_index: int = 0,
        user_weight_kg: float = 70.0,
        db_path: str = "activity_intelligence.db",
        target_fps: int = 30,
        record_dir: str | None = None,
        exercise_name: str = "push-up",
    ):
        """Initialize camera loop.

        Args:
            camera_index: Camera device index (0 for default).
            user_weight_kg: User weight in kg.
            db_path: Path to SQLite database.
            target_fps: Target FPS for processing.
            record_dir: Folder to save the raw camera video in (None = do not record).
            exercise_name: Registered exercise CLI name (default: "push-up").
        """
        self.camera_index = camera_index
        self.user_weight_kg = user_weight_kg
        self.target_fps = target_fps
        self.record_dir = Path(record_dir).expanduser() if record_dir else None
        self._video_writer: cv2.VideoWriter | None = None

        # Initialize components
        self.pose_estimator = MediaPipePoseEstimator(model_complexity=1)
        self.exercise: Exercise = create_exercise(exercise_name, user_weight_kg=user_weight_kg)
        # Keep rep_counter exposed for backwards compatibility with push-up callers/tests
        self.rep_counter: RepCounter | None = (
            self.exercise.counter if isinstance(self.exercise, PushUpExercise) else None
        )
        self.overlay_renderer = OverlayRenderer(draw_skeleton=True)

        # Initialize storage
        self.db = SessionDatabase(db_path)
        self.repo = SessionRepository(self.db)
        self.repo.save_session(
            self.exercise.session_id,
            user_weight_kg,
            exercise=self.exercise.name,
        )

        logger.info(
            f"CameraLoop initialized: "
            f"exercise={self.exercise.name}, "
            f"camera_index={camera_index}, "
            f"user_weight={user_weight_kg}kg, "
            f"session_id={self.exercise.session_id}"
        )

    def run(self, max_frames: int = 0) -> dict:
        """Run camera loop until user exits or max frames reached.

        Args:
            max_frames: Maximum frames to process (0 = unlimited).

        Returns:
            Summary dictionary with session stats.
        """
        cap = cv2.VideoCapture(self.camera_index)

        if not cap.isOpened():
            logger.error(f"Failed to open camera {self.camera_index}")
            return {}

        try:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)

            frame_count = 0

            logger.info("Camera loop started. Press 'q' to quit, 'r' to reset session.")

            while True:
                ret, frame = cap.read()
                if not ret:
                    logger.warning("Failed to read frame")
                    break

                frame_count += 1

                if max_frames > 0 and frame_count > max_frames:
                    logger.info(f"Reached max frames limit: {max_frames}")
                    break

                # Record before the overlay is drawn, so the session can be replayed
                if self.record_dir:
                    self._record_frame(frame)

                # Estimate pose
                pose_result = self.pose_estimator.estimate(frame)

                # Update active exercise
                status = self.exercise.process_frame(pose_result)

                # Persist newly completed reps or holds exactly once
                self._save_events(status.new_reps, status.new_holds)

                # Render overlay
                frame_with_overlay = self.overlay_renderer.render(
                    frame,
                    pose_result,
                    int(status.progress),
                    status.feedback,
                    status.state,
                    exercise_name=self.exercise.display_name,
                    progress_label=status.progress_label or None,
                    is_error=status.is_error,
                    secondary_text=status.secondary_text,
                )

                # Display frame
                window_title = f"Activity Intelligence - {self.exercise.display_name} Tracker"
                cv2.imshow(window_title, frame_with_overlay)

                # Handle user input
                key = cv2.waitKey(1) & 0xFF
                if key == ord("q"):
                    logger.info("User pressed 'q', exiting loop")
                    break
                elif key == ord("r"):
                    logger.info("User pressed 'r', resetting counter")
                    self._save_events([], self.exercise.finalize())
                    self.repo.end_session(self.exercise.session_id)
                    self.exercise.reset()
                    self.repo.save_session(
                        self.exercise.session_id,
                        self.user_weight_kg,
                        exercise=self.exercise.name,
                    )

        finally:
            cap.release()
            if self._video_writer:
                self._video_writer.release()
                self._video_writer = None
            cv2.destroyAllWindows()
            logger.info("Camera released and windows destroyed")
            # Save last: a database error must not leave the camera or recording open
            self._save_events([], self.exercise.finalize())
            self.repo.end_session(self.exercise.session_id)

        # Return summary
        summary = self.exercise.get_summary()
        summary["elapsed_frames"] = frame_count

        # Estimate calories using active exercise's MET value
        calories = estimate_calories(
            self.user_weight_kg,
            summary.get("total_duration_seconds", 0.0),
            met_value=self.exercise.met_value,
        )
        summary["estimated_calories"] = calories

        logger.info(f"Session summary: {summary}")

        return summary

    def _record_frame(self, frame: np.ndarray) -> None:
        """Append a raw frame to this run's video, creating the file on first use."""
        if self.record_dir is None:
            return
        if self._video_writer is None:
            self.record_dir.mkdir(parents=True, exist_ok=True)
            path = self.record_dir / f"{self.exercise.name}-{datetime.now():%Y%m%d-%H%M%S}.mp4"
            height, width = frame.shape[:2]
            fourcc = cv2.VideoWriter.fourcc(*"mp4v")
            self._video_writer = cv2.VideoWriter(
                str(path), fourcc, float(self.target_fps), (width, height)
            )
            if not self._video_writer.isOpened():
                raise RuntimeError(f"Could not create video file {path}")
            logger.info(f"Recording camera video to {path}")
        self._video_writer.write(frame)

    def _save_events(self, new_reps: list[RepEvent], new_holds: list[HoldEvent]) -> None:
        """Persist newly emitted rep and hold events."""
        for rep_event in new_reps:
            self.repo.save_rep(rep_event)
        for hold_event in new_holds:
            self.repo.save_hold(hold_event)

    def close(self) -> None:
        """Clean up resources."""
        self.db.close()
        logger.info("CameraLoop closed")
