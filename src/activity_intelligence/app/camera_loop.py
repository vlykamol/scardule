"""Main camera loop for real-time exercise tracking.

Receives its frame source, pose estimator, exercise, overlay, display,
optional recorder, and session store so each part can be swapped or tested
without importing OpenCV, MediaPipe, or SQLite here.

Transient faults in pose estimation, exercise processing, overlay rendering,
display, recording, storage, or frame capture do not abort the session or lose
counted reps/holds.
"""

import logging
import time

import numpy as np

from ..core.types import HoldEvent, PoseResult, RepEvent
from ..exercises import Exercise
from ..metrics.calories import estimate_calories
from ..pose.interface import PoseEstimator
from .interfaces import FrameDisplay, FrameRecorder, FrameSource, Overlay, SessionStore

logger = logging.getLogger(__name__)

MAX_CONSECUTIVE_POSE_FAILURES = 10
MAX_READ_RETRY_SECONDS = 1.5
READ_RETRY_SLEEP_SECONDS = 0.02
SAVE_RETRY_INTERVAL_SECONDS = 1.0
EXIT_SAVE_RETRY_SECONDS = 3.0
EXIT_SAVE_RETRY_SLEEP_SECONDS = 0.1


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
        read_retry_seconds: float = MAX_READ_RETRY_SECONDS,
        read_retry_sleep_seconds: float = READ_RETRY_SLEEP_SECONDS,
        save_retry_interval_seconds: float = SAVE_RETRY_INTERVAL_SECONDS,
        exit_save_retry_seconds: float = EXIT_SAVE_RETRY_SECONDS,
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
        self.read_retry_seconds = read_retry_seconds
        self.read_retry_sleep_seconds = read_retry_sleep_seconds
        self.save_retry_interval_seconds = save_retry_interval_seconds
        self.exit_save_retry_seconds = exit_save_retry_seconds

        self._pending_reps: list[RepEvent] = []
        self._pending_holds: list[HoldEvent] = []
        self._pending_session_starts: set[str] = set()
        self._pending_session_ends: set[str] = set()
        self._last_save_attempt = 0.0
        self._recording_failed = False
        self._overlay_error_count = 0
        self._display_error_count = 0
        self._pose_error_count = 0
        self._exercise_error_count = 0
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
        frame_count = 0
        consecutive_frame_errors = 0
        read_failure_since: float | None = None
        stop_reason = ""

        try:
            open_error = self._open_source()
            if open_error:
                return self._build_summary(0, stop_reason=open_error)

            logger.info("Camera loop started. Press 'q' to quit, 'r' to reset session.")
            window_title = f"Activity Intelligence - {self.exercise.display_name} Tracker"

            while max_frames <= 0 or frame_count < max_frames:
                ret, frame = self._read_frame()
                if not ret or frame is None:
                    read_failure_since, stop_reason = self._handle_missed_frame(read_failure_since)
                    if stop_reason or getattr(self.frame_source, "finished", False):
                        break
                    continue
                read_failure_since = None

                frame_count += 1
                self._write_recording(frame)

                pose_result = self._estimate_pose(frame)
                status = self._process_pose(pose_result) if pose_result is not None else None
                if status is None:
                    consecutive_frame_errors += 1
                    if consecutive_frame_errors >= self.max_pose_failures:
                        stop_reason = (
                            f"Stopped after {consecutive_frame_errors} pose/tracking errors "
                            "in a row."
                        )
                        logger.error(stop_reason)
                        break
                    continue
                consecutive_frame_errors = 0

                self._queue_and_flush_events(status.new_reps, status.new_holds, force=False)
                self._show_frame(window_title, self._render_overlay(frame, pose_result, status))

                key = self._poll_key()
                if key == ord("q"):
                    logger.info("User pressed 'q', exiting loop")
                    break
                if key == ord("r"):
                    self._reset_session()
        finally:
            self._close_io()
            self._finalize_and_flush()

        summary = self._build_summary(frame_count, stop_reason=stop_reason)
        logger.info("Session summary: %s", summary)
        return summary

    def _open_source(self) -> str:
        try:
            opened = self.frame_source.open()
        except Exception as error:
            message = f"Could not open camera or video source: {error}"
            logger.error(message)
            return message
        if not opened:
            message = "Could not open camera or video source."
            logger.error(message)
            return message
        return ""

    def _handle_missed_frame(self, failure_since: float | None) -> tuple[float | None, str]:
        if getattr(self.frame_source, "finished", False):
            logger.info("Frame source reached end of stream")
            return None, ""
        now = time.monotonic()
        if failure_since is None:
            failure_since = now
        self._read_error_count += 1
        elapsed = now - failure_since
        if elapsed >= self.read_retry_seconds:
            reason = f"Stopped after camera missed frames for {elapsed:.1f} seconds."
            logger.error(reason)
            return failure_since, reason
        logger.warning("Missed frame (%.2fs/%.2fs), retrying", elapsed, self.read_retry_seconds)
        if self.read_retry_sleep_seconds > 0:
            time.sleep(self.read_retry_sleep_seconds)
        return failure_since, ""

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
            self._pose_error_count += 1
            logger.warning("Pose estimation failed on frame; skipping: %s", error)
            return None

    def _process_pose(self, pose_result: PoseResult):
        try:
            return self.exercise.process_frame(pose_result)
        except Exception as error:
            self._exercise_error_count += 1
            logger.warning("Exercise tracking failed on frame; skipping: %s", error)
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
            self._safe_close(self.recorder.close, "recorder", record_warning=False)

    def _render_overlay(self, frame: np.ndarray, pose_result: PoseResult | None, status):
        if pose_result is None:
            return frame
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

    def _show_frame(self, title: str, frame: np.ndarray) -> None:
        try:
            self.display.show(title, frame)
        except Exception as error:
            self._display_error_count += 1
            logger.warning("Display failed on frame; continuing: %s", error)

    def _poll_key(self) -> int:
        try:
            return self.display.poll_key()
        except Exception as error:
            self._display_error_count += 1
            logger.warning("Key polling failed on frame; continuing: %s", error)
            return 0xFF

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
            self._last_save_attempt = time.monotonic()

    def _end_session(self, session_id: str) -> None:
        self._pending_session_ends.add(session_id)

    def _queue_and_flush_events(
        self,
        new_reps: list[RepEvent],
        new_holds: list[HoldEvent],
        *,
        force: bool,
    ) -> None:
        self._pending_reps.extend(new_reps)
        self._pending_holds.extend(new_holds)
        if not self._has_pending_saves():
            return
        now = time.monotonic()
        if force or (now - self._last_save_attempt) >= self.save_retry_interval_seconds:
            self._flush_pending()
            # Measure retry backoff from when the attempt *ended*, so a slow lock
            # cannot keep the loop permanently stuck retrying.
            self._last_save_attempt = time.monotonic() if self._has_pending_saves() else 0.0

    def _has_pending_saves(self) -> bool:
        return bool(
            self._pending_session_starts
            or self._pending_reps
            or self._pending_holds
            or self._pending_session_ends
        )

    def _flush_pending(self) -> None:
        # Stop at the first failure so a locked database adds at most one short wait per retry.
        if not self._flush_session_starts():
            return
        remaining_reps, ok = self._flush_items(self._pending_reps, self.store.save_rep, "rep")
        self._pending_reps = remaining_reps
        if not ok:
            return
        remaining_holds, ok = self._flush_items(self._pending_holds, self.store.save_hold, "hold")
        self._pending_holds = remaining_holds
        if not ok:
            return
        self._flush_session_ends()

    def _flush_session_starts(self) -> bool:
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
                return False
        return True

    def _flush_items(self, events: list, save_fn, label: str) -> tuple[list, bool]:
        for idx, event in enumerate(events):
            try:
                save_fn(event)
            except Exception as error:
                logger.warning("Could not save %s yet; will retry: %s", label, error)
                return events[idx:], False
        return [], True

    def _flush_session_ends(self) -> bool:
        for session_id in list(self._pending_session_ends):
            try:
                self.store.end_session(session_id)
                self._pending_session_ends.discard(session_id)
            except Exception as error:
                logger.warning("Could not mark session %s as ended yet: %s", session_id, error)
                return False
        return True

    def _finalize_and_flush(self) -> None:
        try:
            final_holds = self.exercise.finalize()
        except Exception as error:
            final_holds = []
            message = f"Could not finalize exercise on exit: {error}"
            logger.warning(message)
            self._warnings.append(message)
        self._end_session(self.exercise.session_id)
        self._pending_holds.extend(final_holds)
        deadline = time.monotonic() + self.exit_save_retry_seconds
        while self._has_pending_saves():
            self._flush_pending()
            if not self._has_pending_saves() or time.monotonic() >= deadline:
                break
            time.sleep(EXIT_SAVE_RETRY_SLEEP_SECONDS)
        self._last_save_attempt = time.monotonic() if self._has_pending_saves() else 0.0

    def _reset_session(self) -> None:
        logger.info("User pressed 'r', resetting counter")
        self._finalize_and_flush()
        self.exercise.reset()
        self._start_session(self.exercise.session_id)

    def _close_io(self) -> None:
        self._safe_close(self.frame_source.close, "frame source")
        if self.recorder is not None and not self._recording_failed:
            self._safe_close(self.recorder.close, "recorder", record_warning=True)
        self._safe_close(self.display.close, "display")
        logger.info("Frame source released and display closed")

    def _safe_close(self, close_fn, label: str, *, record_warning: bool = False) -> None:
        try:
            close_fn()
        except Exception as error:
            message = f"Failed to close {label}: {error}"
            logger.warning(message)
            if record_warning:
                self._warnings.append(message)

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
        if self._exercise_error_count:
            warnings.append(
                f"Skipped {self._exercise_error_count} frame(s) due to tracking errors."
            )
        if self._overlay_error_count:
            warnings.append(f"Overlay failed on {self._overlay_error_count} frame(s).")
        if self._display_error_count:
            warnings.append(f"Display or key input failed on {self._display_error_count} frame(s).")
        if self._read_error_count:
            warnings.append(f"Missed {self._read_error_count} camera frame(s).")
        if self._pending_reps:
            warnings.append(f"{len(self._pending_reps)} rep(s) could not be saved.")
        if self._pending_holds:
            warnings.append(f"{len(self._pending_holds)} hold(s) could not be saved.")
        if self._pending_session_ends:
            warnings.append(
                f"{len(self._pending_session_ends)} session(s) could not be marked as ended."
            )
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
