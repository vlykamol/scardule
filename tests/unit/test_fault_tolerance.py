"""Unit tests for fault tolerance in CameraLoop (#15)."""

import sqlite3
import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest

from activity_intelligence.app import factory
from activity_intelligence.app.camera_loop import CameraLoop
from activity_intelligence.core.types import ExerciseKind, ExerciseStatus, PoseResult, RepEvent
from activity_intelligence.exercises.base import Exercise
from activity_intelligence.storage.db import SessionDatabase


class _CountingExercise(Exercise):
    """Emits one rep on each frame where pose.frame_id is in `rep_frames`."""

    name = "fake-rep"
    display_name = "Fake Rep"
    kind = ExerciseKind.REPS
    met_value = 5.0

    def __init__(self, rep_frames: set[int] | None = None, fail_frames: set[int] | None = None):
        self.session_id = "s-fault"
        self.user_weight_kg = 70.0
        self._rep_frames = rep_frames or set()
        self._fail_frames = fail_frames or set()
        self._reps: list[RepEvent] = []

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        if pose_result.frame_id in self._fail_frames:
            raise RuntimeError("exercise boom")
        new_reps: list[RepEvent] = []
        if pose_result.frame_id in self._rep_frames:
            rep = RepEvent(
                rep_number=len(self._reps) + 1,
                session_id=self.session_id,
                timestamp=pose_result.timestamp,
                duration_seconds=1.0,
                max_depth=90.0,
                posture_valid=True,
            )
            self._reps.append(rep)
            new_reps.append(rep)
        return ExerciseStatus(
            state="ok", progress=float(len(self._reps)), feedback="ok", new_reps=new_reps
        )

    def reset(self) -> None:
        self._reps.clear()

    def get_summary(self) -> dict:
        return {
            "session_id": self.session_id,
            "exercise": self.name,
            "display_name": self.display_name,
            "kind": self.kind.value,
            "total_reps": len(self._reps),
            "valid_reps": len(self._reps),
            "total_duration_seconds": float(len(self._reps)),
        }


class _MemoryStore:
    def __init__(self, fail_rep_calls: int = 0, fail_end_calls: int = 0):
        self.sessions: list[str] = []
        self.reps: list[RepEvent] = []
        self.ended: list[str] = []
        self.closed = False
        self._fail_rep_calls = fail_rep_calls
        self._fail_end_calls = fail_end_calls

    def save_session(self, session_id, user_weight_kg, notes="", exercise="push-up"):
        self.sessions.append(session_id)

    def save_rep(self, rep_event):
        if self._fail_rep_calls > 0:
            self._fail_rep_calls -= 1
            raise RuntimeError("database is locked")
        self.reps.append(rep_event)

    def save_hold(self, hold_event):
        pass

    def end_session(self, session_id):
        if self._fail_end_calls > 0:
            self._fail_end_calls -= 1
            raise RuntimeError("database is locked")
        self.ended.append(session_id)

    def close(self):
        self.closed = True


class _FakeSource:
    def __init__(
        self,
        fail_frames: set[int] | None = None,
        total: int = 30,
        *,
        eof_is_finished: bool = False,
        fail_open: bool = False,
    ):
        self.fail_frames = fail_frames or set()
        self.total = total
        self.eof_is_finished = eof_is_finished
        self.fail_open = fail_open
        self.finished = False
        self.calls = 0
        self.closed = False

    def open(self):
        if self.fail_open:
            raise RuntimeError("camera exploded on open")
        return True

    def read(self):
        self.calls += 1
        if self.calls > self.total:
            if self.eof_is_finished:
                self.finished = True
            return False, None
        if self.calls in self.fail_frames:
            return False, None
        return True, np.full((10, 10, 3), self.calls, dtype=np.uint8)

    def close(self):
        self.closed = True


class _FakeEstimator:
    def __init__(self, fail_calls: set[int] | None = None):
        self.fail_calls = fail_calls or set()
        self.calls = 0
        self._t0 = datetime(2026, 1, 1)

    def estimate(self, frame):
        self.calls += 1
        if self.calls in self.fail_calls:
            raise RuntimeError("mediapipe boom")
        return PoseResult(
            frame_id=self.calls,
            timestamp=self._t0 + timedelta(seconds=self.calls),
            landmarks={},
            confidence=0.9,
        )


class _FakeOverlay:
    def __init__(self, fail_calls: set[int] | None = None):
        self.fail_calls = fail_calls or set()
        self.calls = 0

    def render(self, frame, *args, **kwargs):
        self.calls += 1
        if self.calls in self.fail_calls:
            raise RuntimeError("overlay boom")
        return np.zeros_like(frame)


class _FakeDisplay:
    def __init__(self, fail_show: set[int] | None = None, fail_key: set[int] | None = None):
        self.fail_show = fail_show or set()
        self.fail_key = fail_key or set()
        self.show_calls = 0
        self.key_calls = 0
        self.shown: list[np.ndarray] = []
        self.closed = False

    def show(self, title, frame):
        self.show_calls += 1
        if self.show_calls in self.fail_show:
            raise RuntimeError("display boom")
        self.shown.append(frame)

    def poll_key(self):
        self.key_calls += 1
        if self.key_calls in self.fail_key:
            raise RuntimeError("key boom")
        return 0xFF

    def close(self):
        self.closed = True


class _FakeRecorder:
    def __init__(self, fail_on: int | None = None):
        self.fail_on = fail_on
        self.calls = 0
        self.closed = False

    def write(self, frame):
        self.calls += 1
        if self.fail_on is not None and self.calls == self.fail_on:
            raise OSError("disk full")

    def close(self):
        self.closed = True


def _make_loop(**overrides) -> CameraLoop:
    defaults: dict = {
        "frame_source": _FakeSource(total=30),
        "pose_estimator": _FakeEstimator(),
        "exercise": _CountingExercise(),
        "overlay_renderer": _FakeOverlay(),
        "display": _FakeDisplay(),
        "store": _MemoryStore(),
        "recorder": _FakeRecorder(),
        "read_retry_seconds": 0.05,
        "read_retry_sleep_seconds": 0.005,
        "save_retry_interval_seconds": 0.0,
        "exit_save_retry_seconds": 0.0,
    }
    defaults.update(overrides)
    return CameraLoop(**defaults)


def test_single_pose_error_skips_frame_and_continues():
    src = _FakeSource(total=30)
    est = _FakeEstimator(fail_calls={10})
    loop = _make_loop(frame_source=src, pose_estimator=est)
    summary = loop.run(max_frames=30)
    assert summary["elapsed_frames"] == 30
    assert "stop_reason" not in summary
    assert any("pose errors" in w for w in summary["warnings"])
    assert src.closed and loop.recorder.closed  # type: ignore[union-attr]


def test_repeated_pose_errors_stop_cleanly_with_summary():
    src = _FakeSource(total=50)
    est = _FakeEstimator(fail_calls=set(range(1, 50)))
    loop = _make_loop(frame_source=src, pose_estimator=est, max_pose_failures=5)
    summary = loop.run()
    assert "5 pose/tracking errors" in summary["stop_reason"]
    assert src.closed and loop.recorder.closed  # type: ignore[union-attr]


def test_overlay_error_shows_plain_frame_and_continues():
    src = _FakeSource(total=30)
    display = _FakeDisplay()
    overlay = _FakeOverlay(fail_calls={10})
    loop = _make_loop(frame_source=src, display=display, overlay_renderer=overlay)
    summary = loop.run(max_frames=30)
    assert summary["elapsed_frames"] == 30
    assert int(display.shown[9][0, 0, 0]) == 10
    assert any("Overlay failed" in w for w in summary["warnings"])


def test_display_key_and_exercise_errors_do_not_crash():
    display = _FakeDisplay(fail_show={5}, fail_key={6})
    exercise = _CountingExercise(rep_frames={15}, fail_frames={10})
    loop = _make_loop(display=display, exercise=exercise)
    summary = loop.run(max_frames=30)
    assert summary["elapsed_frames"] == 30
    assert summary["total_reps"] == 1
    assert any("tracking errors" in w for w in summary["warnings"])
    assert any("Display or key input failed" in w for w in summary["warnings"])


def test_recording_error_warns_once_closes_recorder_and_continues():
    recorder = _FakeRecorder(fail_on=10)
    loop = _make_loop(recorder=recorder)
    summary = loop.run(max_frames=30)
    assert summary["elapsed_frames"] == 30
    assert recorder.closed
    assert recorder.calls == 10
    assert sum("Recording stopped" in w for w in summary["warnings"]) == 1


def test_temporary_database_error_retries_and_saves_every_rep_once():
    store = _MemoryStore(fail_rep_calls=1)
    ex = _CountingExercise(rep_frames={10, 20})
    loop = _make_loop(exercise=ex, store=store)
    summary = loop.run(max_frames=30)
    assert summary["total_reps"] == 2
    assert summary["unsaved_reps"] == 0
    assert [r.rep_number for r in store.reps] == [1, 2]


def test_permanent_database_error_reports_unsaved_count_and_releases_resources():
    store = _MemoryStore(fail_rep_calls=99)
    src = _FakeSource(total=30)
    recorder = _FakeRecorder()
    ex = _CountingExercise(rep_frames={10, 20})
    loop = _make_loop(frame_source=src, exercise=ex, store=store, recorder=recorder)
    summary = loop.run(max_frames=30)
    assert summary["unsaved_reps"] == 2
    assert any("2 rep(s) could not be saved" in w for w in summary["warnings"])
    assert src.closed and recorder.closed


def test_camera_dropout_retries_for_time_window_instead_of_instant_count():
    # 15 instant missed frames in a row take ~0.075s (< 0.15s window), so session continues.
    src = _FakeSource(fail_frames=set(range(10, 25)), total=30)
    loop = _make_loop(
        frame_source=src,
        read_retry_seconds=0.30,
        read_retry_sleep_seconds=0.002,
    )
    summary = loop.run(max_frames=15)
    assert summary["elapsed_frames"] == 15
    assert "stop_reason" not in summary
    assert any("Missed 15 camera frame" in w for w in summary["warnings"])


def test_long_camera_dropout_stops_cleanly_after_retry_window():
    src = _FakeSource(fail_frames=set(range(1, 500)), total=500)
    loop = _make_loop(
        frame_source=src,
        read_retry_seconds=0.03,
        read_retry_sleep_seconds=0.005,
    )
    start = time.monotonic()
    summary = loop.run()
    assert time.monotonic() - start >= 0.025
    assert "camera missed frames" in summary["stop_reason"]
    assert src.closed and loop.recorder.closed  # type: ignore[union-attr]


def test_finished_video_source_ends_without_warning():
    src = _FakeSource(total=10, eof_is_finished=True)
    loop = _make_loop(frame_source=src)
    summary = loop.run()
    assert summary["elapsed_frames"] == 10
    assert "stop_reason" not in summary
    assert summary["warnings"] == []


def test_open_exception_returns_summary_and_cleans_up():
    src = _FakeSource(fail_open=True)
    recorder = _FakeRecorder()
    display = _FakeDisplay()
    loop = _make_loop(frame_source=src, recorder=recorder, display=display)
    summary = loop.run()
    assert "Could not open camera" in summary["stop_reason"]
    assert src.closed and recorder.closed and display.closed


def test_failed_end_session_is_reported():
    store = _MemoryStore(fail_end_calls=99)
    loop = _make_loop(store=store)
    summary = loop.run(max_frames=5)
    assert any("could not be marked as ended" in w for w in summary["warnings"])


def test_session_database_uses_short_default_timeout(tmp_path):
    db = SessionDatabase(tmp_path / "short.db")
    try:
        assert db.connection is not None
    finally:
        db.close()
    import inspect

    assert inspect.signature(SessionDatabase.__init__).parameters["timeout"].default == 0.05


def test_opencv_recorder_handles_300_identical_frames(tmp_path):
    """A calm/still picture must not trip a false 'stopped growing' recording error."""
    import cv2

    rec = factory.OpenCVRecorder(tmp_path, "still-test", fps=30)
    still = np.full((120, 160, 3), 128, dtype=np.uint8)
    for _ in range(300):
        rec.write(still)
    rec.close()

    assert rec.output_path is not None and rec.output_path.exists()
    cap = cv2.VideoCapture(str(rec.output_path))
    try:
        assert cap.isOpened()
        ok, _ = cap.read()
        assert ok is True
    finally:
        cap.release()


def test_real_sqlite_lock_does_not_freeze_loop_or_lose_reps(tmp_path):
    """While another connection holds an EXCLUSIVE lock, reps keep counting without freezing."""
    import sqlite3

    from activity_intelligence.storage.repo import SessionRepository

    db_path = tmp_path / "locked.db"
    db = SessionDatabase(db_path, timeout=0.05)
    store = SessionRepository(db)

    # Lock the database from a second connection before reps arrive.
    locker = sqlite3.connect(str(db_path), isolation_level=None)
    locker.execute("BEGIN EXCLUSIVE")
    try:
        ex = _CountingExercise(rep_frames={3, 6, 9, 12, 15, 18})
        loop = _make_loop(
            frame_source=_FakeSource(total=20),
            exercise=ex,
            store=store,
            save_retry_interval_seconds=1.0,
            exit_save_retry_seconds=0.0,
        )
        start = time.monotonic()
        summary = loop.run(max_frames=20)
        elapsed = time.monotonic() - start
        # With 50 ms timeout and stop-on-first-failure, only ~1 wait occurs (~0.05-0.2s),
        # never freezing for seconds across all 6 waiting reps.
        assert summary["total_reps"] == 6
        assert summary["unsaved_reps"] == 6
        assert elapsed < 1.0
    finally:
        locker.execute("ROLLBACK")
        locker.close()

    # Once unlocked, flushing saves every waiting rep exactly once and ends the session.
    loop._flush_pending()
    assert len(db.get_rep_events(ex.session_id)) == 6
    assert db.get_session(ex.session_id)["ended_at"] is not None
    loop.close()


def test_exit_flush_retries_brief_lock_and_saves_everything():
    store = _MemoryStore(fail_rep_calls=2)
    ex = _CountingExercise(rep_frames={5, 10})
    loop = _make_loop(
        frame_source=_FakeSource(total=10),
        exercise=ex,
        store=store,
        save_retry_interval_seconds=10.0,
        exit_save_retry_seconds=2.0,
    )
    summary = loop.run(max_frames=10)
    assert summary["total_reps"] == 2
    assert summary["unsaved_reps"] == 0
    assert [r.rep_number for r in store.reps] == [1, 2]
    assert store.ended == [ex.session_id]


def test_opencv_recorder_detects_low_disk_space_and_corrupt_close(monkeypatch, tmp_path):
    monkeypatch.setattr(
        factory.shutil, "disk_usage", lambda _path: SimpleNamespace(free=1024, total=1024)
    )
    rec = factory.OpenCVRecorder(tmp_path, "push-up", min_free_bytes=5 * 1024 * 1024)
    with pytest.raises(OSError, match="Low disk space"):
        rec.write(np.zeros((72, 128, 3), dtype=np.uint8))

    # Corrupt/unreadable file on close raises OSError so CameraLoop records a warning.
    bad_video = tmp_path / "corrupt.mp4"
    bad_video.write_bytes(b"not a valid mp4")
    rec2 = factory.OpenCVRecorder(tmp_path, "push-up")
    rec2.output_path = bad_video
    rec2._frames_written = 10
    with pytest.raises(OSError, match="could not be read back"):
        rec2.close()


def test_saves_retried_while_another_program_reads_are_stored_once(tmp_path):
    """A reader lets the insert through but blocks the commit, so the insert must be undone."""
    db_path = tmp_path / "read.db"
    now = datetime(2026, 1, 1)
    with SessionDatabase(db_path) as db:
        saves = [
            lambda: db.create_session("s1", 70.0),
            lambda: db.save_rep_event("s1", 1, now, 1.5, 80.0, True),
            lambda: db.save_hold_event("s1", 1, now, 30.0, True),
            lambda: db.end_session("s1"),
        ]
        reader = sqlite3.connect(db_path)
        try:
            for save in saves:
                reader.execute("BEGIN")
                reader.execute("SELECT COUNT(*) FROM sessions").fetchone()
                for _ in range(2):
                    with pytest.raises(sqlite3.OperationalError, match="locked"):
                        save()
                reader.rollback()
                save()
        finally:
            reader.close()

        assert len(db.get_rep_events("s1")) == 1
        assert len(db.get_hold_events("s1")) == 1
        session = db.get_session("s1")
        assert session is not None and session["ended_at"] is not None
