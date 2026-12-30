"""Main camera loop for real-time exercise tracking.

Receives its frame source, pose estimator, exercise, overlay, display,
optional recorder, and session store so each part can be swapped or tested
without importing OpenCV, MediaPipe, or SQLite here.
"""

import logging

from ..core.types import HoldEvent, RepEvent
from ..exercises import Exercise
from ..metrics.calories import estimate_calories
from ..pose.interface import PoseEstimator
from .interfaces import FrameDisplay, FrameRecorder, FrameSource, Overlay, SessionStore

logger = logging.getLogger(__name__)


class CameraLoop:
    """Orchestrates pose estimation, exercise tracking, display, recording, and storage."""

    def __init__(
        self,
        *,
        frame_source: FrameSource,
        pose_estimator: PoseEstimator,
        exercise: Exercise,
        overlay_renderer: Overlay,
        display: FrameDisplay,
        store: SessionStore,
        recorder: FrameRecorder | None = None,
        user_weight_kg: float = 70.0,
    ):
        """Initialize camera loop with its collaborating parts."""
        self.frame_source = frame_source
        self.pose_estimator = pose_estimator
        self.exercise = exercise
        self.overlay_renderer = overlay_renderer
        self.display = display
        self.store = store
        self.recorder = recorder
        self.user_weight_kg = user_weight_kg

        self.store.save_session(
            self.exercise.session_id,
            user_weight_kg,
            exercise=self.exercise.name,
        )

        logger.info(
            "CameraLoop initialized: exercise=%s, user_weight=%skg, session_id=%s",
            self.exercise.name,
            user_weight_kg,
            self.exercise.session_id,
        )

    def run(self, max_frames: int = 0) -> dict:
        """Run the tracking loop until the user quits, frames end, or max_frames is reached."""
        if not self.frame_source.open():
            logger.error("Failed to open frame source")
            return {}

        frame_count = 0
        try:
            logger.info("Camera loop started. Press 'q' to quit, 'r' to reset session.")
            window_title = f"Activity Intelligence - {self.exercise.display_name} Tracker"

            while True:
                ret, frame = self.frame_source.read()
                if not ret or frame is None:
                    logger.warning("Failed to read frame")
                    break

                frame_count += 1
                if max_frames > 0 and frame_count > max_frames:
                    logger.info("Reached max frames limit: %d", max_frames)
                    break

                # Record before the overlay is drawn, so the session can be replayed
                if self.recorder is not None:
                    self.recorder.write(frame)

                pose_result = self.pose_estimator.estimate(frame)
                status = self.exercise.process_frame(pose_result)
                self._save_events(status.new_reps, status.new_holds)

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
                self.display.show(window_title, frame_with_overlay)

                key = self.display.poll_key()
                if key == ord("q"):
                    logger.info("User pressed 'q', exiting loop")
                    break
                if key == ord("r"):
                    logger.info("User pressed 'r', resetting counter")
                    self._save_events([], self.exercise.finalize())
                    self.store.end_session(self.exercise.session_id)
                    self.exercise.reset()
                    self.store.save_session(
                        self.exercise.session_id,
                        self.user_weight_kg,
                        exercise=self.exercise.name,
                    )
        finally:
            self.frame_source.close()
            if self.recorder is not None:
                self.recorder.close()
            self.display.close()
            logger.info("Frame source released and display closed")
            # Save last: a storage error must not leave the camera or recording open
            self._save_events([], self.exercise.finalize())
            self.store.end_session(self.exercise.session_id)

        summary = self.exercise.get_summary()
        summary["elapsed_frames"] = frame_count
        summary["estimated_calories"] = estimate_calories(
            self.user_weight_kg,
            summary.get("total_duration_seconds", 0.0),
            met_value=self.exercise.met_value,
        )
        logger.info("Session summary: %s", summary)
        return summary

    def _save_events(self, new_reps: list[RepEvent], new_holds: list[HoldEvent]) -> None:
        """Persist newly emitted rep and hold events."""
        for rep_event in new_reps:
            self.store.save_rep(rep_event)
        for hold_event in new_holds:
            self.store.save_hold(hold_event)

    def close(self) -> None:
        """Close the session store."""
        self.store.close()
        logger.info("CameraLoop closed")
