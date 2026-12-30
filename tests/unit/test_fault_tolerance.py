"""Unit tests for fault tolerance in CameraLoop (#15)."""

from datetime import datetime, timedelta

import numpy as np

from activity_intelligence.app.camera_loop import CameraLoop
from activity_intelligence.core.types import ExerciseKind, ExerciseStatus, PoseResult, RepEvent
from activity_intelligence.exercises.base import Exercise


class _CountingExercise(Exercise):
    """Emits one rep on each frame where pose.frame_id is in `rep_frames`."""

    name = "fake-rep"
    display_name = "Fake Rep"
    kind = ExerciseKind.REPS
    met_value = 5.0

    def __init__(self, rep_frames: set[int] | None = None):
        self.session_id = "s-fault"
        self.user_weight_kg = 70.0
        self._rep_frames = rep_frames or set()
        self._reps: list[RepEvent] = []

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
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
    def __init__(self, fail_rep_calls: int = 0):
        self.sessions: list[str] = []
        self.reps: list[RepEvent] = []
        self.ended: list[str] = []
        self.closed = False
        self._fail_rep_calls = fail_rep_calls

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
        self.ended.append(session_id)

    def close(self):
        self.closed = True


class _FakeSource:
    def __init__(self, fail_frames: set[int] | None = None, total: int = 30):
        self.fail_frames = fail_frames or set()
        self.total = total
        self.calls = 0
        self.closed = False

    def open(self):
        return True

    def read(self):
        self.calls += 1
        if self.calls > self.total:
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
    def __init__(self):
        self.shown: list[np.ndarray] = []
        self.closed = False

    def show(self, title, frame):
        self.shown.append(frame)

    def poll_key(self):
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
    assert "5 pose estimation errors" in summary["stop_reason"]
    assert src.closed and loop.recorder.closed  # type: ignore[union-attr]


def test_overlay_error_shows_plain_frame_and_continues():
    src = _FakeSource(total=30)
    display = _FakeDisplay()
    overlay = _FakeOverlay(fail_calls={10})
    loop = _make_loop(frame_source=src, display=display, overlay_renderer=overlay)
    summary = loop.run()
    assert summary["elapsed_frames"] == 30
    assert int(display.shown[9][0, 0, 0]) == 10  # Plain frame shown on frame 10
    assert any("Overlay failed" in w for w in summary["warnings"])


def test_recording_error_warns_once_closes_recorder_and_continues():
    recorder = _FakeRecorder(fail_on=10)
    loop = _make_loop(recorder=recorder)
    summary = loop.run()
    assert summary["elapsed_frames"] == 30
    assert recorder.closed
    assert recorder.calls == 10  # Stopped writing after failure
    assert sum("Recording stopped" in w for w in summary["warnings"]) == 1


def test_temporary_database_error_retries_and_saves_every_rep_once():
    store = _MemoryStore(fail_rep_calls=1)
    ex = _CountingExercise(rep_frames={10, 20})
    loop = _make_loop(exercise=ex, store=store)
    summary = loop.run()
    assert summary["total_reps"] == 2
    assert summary["unsaved_reps"] == 0
    assert [r.rep_number for r in store.reps] == [1, 2]


def test_permanent_database_error_reports_unsaved_count_and_releases_resources():
    store = _MemoryStore(fail_rep_calls=99)
    src = _FakeSource(total=30)
    recorder = _FakeRecorder()
    ex = _CountingExercise(rep_frames={10, 20})
    loop = _make_loop(frame_source=src, exercise=ex, store=store, recorder=recorder)
    summary = loop.run()
    assert summary["unsaved_reps"] == 2
    assert any("2 rep(s) could not be saved" in w for w in summary["warnings"])
    assert src.closed and recorder.closed


def test_single_missed_camera_frame_retries_and_continues():
    src = _FakeSource(fail_frames={10}, total=30)
    loop = _make_loop(frame_source=src)
    summary = loop.run(max_frames=29)
    assert summary["elapsed_frames"] == 29
    assert "stop_reason" not in summary
    assert any("Missed 1 camera frame" in w for w in summary["warnings"])
    assert src.closed and loop.recorder.closed  # type: ignore[union-attr]


def test_repeated_missed_camera_frames_stop_cleanly_with_summary():
    src = _FakeSource(fail_frames=set(range(1, 50)), total=50)
    loop = _make_loop(frame_source=src, max_read_failures=5)
    summary = loop.run()
    assert "5 missed camera frames" in summary["stop_reason"]
    assert src.closed and loop.recorder.closed  # type: ignore[union-attr]
