"""Main camera loop for real-time exercise tracking.

Receives its frame source, pose estimator, exercise, overlay, display,
optional recorder, and session store so each part can be swapped or tested
without importing OpenCV, MediaPipe, or SQLite here.

Transient faults in pose estimation, overlay rendering, recording, storage,
or frame capture do not abort the session or lose counted reps/holds.
"""

import logging

import numpy as np

from ..core.types import HoldEvent, PoseResult, RepEvent
from ..exercises import Exercise
from ..metrics.calories import estimate_calories
from ..pose.interface import PoseEstimator
from .interfaces import FrameDisplay, FrameRecorder, FrameSource, Overlay, SessionStore

logger = logging.getLogger(__name__)

MAX_CONSECUTIVE_POSE_FAILURES = 10
MAX_CONSECUTIVE_READ_FAILURES = 10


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
        max_pose_failures: int = MAX_CONSECUTIVE_POSE_FAILURES,
        max_read_failures: int = MAX_CONSECUTIVE_READ_FAILURES,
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
        self.max_pose_failures = max_pose_failures
        self.max_read_failures = max_read_failures

        self._pending_reps: list[RepEvent] = []
        self._pending_holds: list[HoldEvent] = []
        self._pending_session_starts: set[str] = set()
        self._recording_failed = False
        self._overlay_error_count = 0
        self._pose_error_count = 0
        self._read_error_count = 0
        self._warnings: list[str] = []
        self._stop_reason = ""

        self._start_session(self.exercise.session_id)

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
            return self._build_summary(0, stop_reason="Could not open camera or video source.")

        frame_count = 0
        consecutive_pose_failures = 0
        consecutive_read_failures = 0
        stop_reason = ""

        try:
            logger.info("Camera loop started. Press 'q' to quit, 'r' to reset session.")
            window_title = f"Activity Intelligence - {self.exercise.display_name} Tracker"

            while True:
                if max_frames > 0 and frame_count >= max_frames:
                    logger.info("Reached max frames limit: %d", max_frames)
                    break

                ret, frame = self._read_frame()
                if not ret or frame is None:
                    consecutive_read_failures += 1
                    self._read_error_count += 1
                    if consecutive_read_failures >= self.max_read_failures:
                        stop_reason = (
                            f"Stopped after {consecutive_read_failures} missed camera frames "
                            "in a row."
                        )
                        logger.error(stop_reason)
                        break
                    logger.warning(
                        "Missed frame (%d/%d), retrying",
                        consecutive_read_failures,
                        self.max_read_failures,
                    )
                    continue
                consecutive_read_failures = 0

                frame_count += 1

                # Record before the overlay is drawn, so the session can be replayed
                self._write_recording(frame)

                pose_result = self._estimate_pose(frame)
                if pose_result is None:
                    consecutive_pose_failures += 1
                    self._pose_error_count += 1
                    if consecutive_pose_failures >= self.max_pose_failures:
                        stop_reason = (
                            f"Stopped after {consecutive_pose_failures} pose estimation errors "
                            "in a row."
                        )
                        logger.error(stop_reason)
                        break
                    continue
                consecutive_pose_failures = 0

                status = self.exercise.process_frame(pose_result)
                self._queue_and_flush_events(status.new_reps, status.new_holds)

                frame_to_show = self._render_overlay(frame, pose_result, status)
                self.display.show(window_title, frame_to_show)

                key = self.display.poll_key()
                if key == ord("q"):
                    logger.info("User pressed 'q', exiting loop")
                    break
                if key == ord("r"):
                    self._reset_session()
        finally:
            self._close_io()
            self._queue_and_flush_events([], self.exercise.finalize())
            self._end_session(self.exercise.session_id)

        summary = self._build_summary(frame_count, stop_reason=stop_reason)
        logger.info("Session summary: %s", summary)
        return summary

    def _read_frame(self) -> tuple[bool, np.ndarray | None]:
        try:
            return self.frame_source.read()
        except Exception as error:
            logger.warning("Frame source read failed: %s", error)
            return False, None

    def _estimate_pose(self, frame: np.ndarray) -> PoseResult | None:
        try:
            return self.pose_estimator.estimate(frame)
        except Exception as error:
            logger.warning("Pose estimation failed on frame; skipping: %s", error)
            return None

    def _write_recording(self, frame: np.ndarray) -> None:
        if self.recorder is None or self._recording_failed:
            return
        try:
            self.recorder.write(frame)
        except Exception as error:
            self._recording_failed = True
            message = f"Recording stopped due to error: {error}"
            logger.warning(message)
            self._warnings.append(message)
            self._safe_close(self.recorder.close, "recorder")

    def _render_overlay(self, frame: np.ndarray, pose_result: PoseResult, status) -> np.ndarray:
        try:
            return self.overlay_renderer.render(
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
        except Exception as error:
            self._overlay_error_count += 1
            logger.warning("Overlay failed; showing plain frame: %s", error)
            return frame

    def _start_session(self, session_id: str) -> None:
        try:
            self.store.save_session(
                session_id,
                self.user_weight_kg,
                exercise=self.exercise.name,
            )
        except Exception as error:
            logger.warning("Could not save session %s yet; will retry: %s", session_id, error)
            self._pending_session_starts.add(session_id)

    def _end_session(self, session_id: str) -> None:
        if session_id in self._pending_session_starts:
            return
        try:
            self.store.end_session(session_id)
        except Exception as error:
            message = f"Could not mark session {session_id} as ended: {error}"
            logger.warning(message)
            self._warnings.append(message)

    def _queue_and_flush_events(self, new_reps: list[RepEvent], new_holds: list[HoldEvent]) -> None:
        self._pending_reps.extend(new_reps)
        self._pending_holds.extend(new_holds)
        self._flush_pending()

    def _flush_pending(self) -> None:
        for session_id in list(self._pending_session_starts):
            try:
                self.store.save_session(
                    session_id,
                    self.user_weight_kg,
                    exercise=self.exercise.name,
                )
                self._pending_session_starts.discard(session_id)
            except Exception as error:
                logger.warning("Retry saving session %s failed: %s", session_id, error)

        remaining_reps: list[RepEvent] = []
        for rep_event in self._pending_reps:
            if rep_event.session_id in self._pending_session_starts:
                remaining_reps.append(rep_event)
                continue
            try:
                self.store.save_rep(rep_event)
            except Exception as error:
                logger.warning(
                    "Could not save rep #%d yet; will retry: %s", rep_event.rep_number, error
                )
                remaining_reps.append(rep_event)
        self._pending_reps = remaining_reps

        remaining_holds: list[HoldEvent] = []
        for hold_event in self._pending_holds:
            if hold_event.session_id in self._pending_session_starts:
                remaining_holds.append(hold_event)
                continue
            try:
                self.store.save_hold(hold_event)
            except Exception as error:
                logger.warning(
                    "Could not save hold #%d yet; will retry: %s", hold_event.hold_number, error
                )
                remaining_holds.append(hold_event)
        self._pending_holds = remaining_holds

    def _reset_session(self) -> None:
        logger.info("User pressed 'r', resetting counter")
        self._queue_and_flush_events([], self.exercise.finalize())
        self._end_session(self.exercise.session_id)
        self.exercise.reset()
        self._start_session(self.exercise.session_id)

    def _close_io(self) -> None:
        self._safe_close(self.frame_source.close, "frame source")
        if self.recorder is not None and not self._recording_failed:
            self._safe_close(self.recorder.close, "recorder")
        self._safe_close(self.display.close, "display")
        logger.info("Frame source released and display closed")

    @staticmethod
    def _safe_close(close_fn, label: str) -> None:
        try:
            close_fn()
        except Exception as error:
            logger.warning("Failed to close %s: %s", label, error)

    def _build_summary(self, frame_count: int, *, stop_reason: str = "") -> dict:
        summary = self.exercise.get_summary()
        summary["elapsed_frames"] = frame_count
        summary["estimated_calories"] = estimate_calories(
            self.user_weight_kg,
            summary.get("total_duration_seconds", 0.0),
            met_value=self.exercise.met_value,
        )
        warnings = list(self._warnings)
        if self._pose_error_count:
            warnings.append(f"Skipped {self._pose_error_count} frame(s) due to pose errors.")
        if self._overlay_error_count:
            warnings.append(f"Overlay failed on {self._overlay_error_count} frame(s).")
        if self._read_error_count:
            warnings.append(f"Missed {self._read_error_count} camera frame(s).")
        if self._pending_reps:
            warnings.append(f"{len(self._pending_reps)} rep(s) could not be saved.")
        if self._pending_holds:
            warnings.append(f"{len(self._pending_holds)} hold(s) could not be saved.")
        summary["warnings"] = warnings
        summary["unsaved_reps"] = len(self._pending_reps)
        summary["unsaved_holds"] = len(self._pending_holds)
        if stop_reason:
            self._stop_reason = stop_reason
            summary["stop_reason"] = stop_reason
        return summary

    def close(self) -> None:
        """Close the session store."""
        self._safe_close(self.store.close, "session store")
        logger.info("CameraLoop closed")
