"""Unit tests for selectable exercise modes, DB migration, and hold persistence."""

import sqlite3
from datetime import datetime, timedelta

import cv2
import numpy as np
import pytest

from activity_intelligence.app import camera_loop as camera_loop_module
from activity_intelligence.app.cli import build_parser, format_session_summary
from activity_intelligence.core.types import (
    ExerciseKind,
    ExerciseStatus,
    HoldEvent,
    PoseResult,
    RepEvent,
)
from activity_intelligence.exercises import (
    Exercise,
    ExerciseSpec,
    StateExercise,
    available_exercises,
    create_exercise,
    get_exercise_spec,
    register_exercise,
)
from activity_intelligence.exercises import registry as registry_module
from activity_intelligence.storage.db import SessionDatabase
from activity_intelligence.storage.repo import SessionRepository
from activity_intelligence.ui.overlay import OverlayRenderer

RealVideoCapture = cv2.VideoCapture


class SampleRepExercise(Exercise):
    """Minimal rep-based exercise for testing the Exercise interface."""

    name = "sample-rep"
    display_name = "Sample Rep"
    kind = ExerciseKind.REPS
    met_value = 5.0

    def __init__(self, session_id: str = "", user_weight_kg: float = 70.0):
        self.session_id = session_id or "rep-session"
        self.user_weight_kg = user_weight_kg
        self._reps: list[RepEvent] = []

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        new_reps: list[RepEvent] = []
        if pose_result.frame_id % 2 == 0:
            rep = RepEvent(
                rep_number=len(self._reps) + 1,
                session_id=self.session_id,
                timestamp=pose_result.timestamp,
                duration_seconds=1.5,
                max_depth=85.0,
                posture_valid=True,
                feedback="Good rep!",
            )
            self._reps.append(rep)
            new_reps.append(rep)
        return ExerciseStatus(
            state="top" if new_reps else "idle",
            progress=float(len(self._reps)),
            feedback="Good rep!" if new_reps else "Ready",
            new_reps=new_reps,
            progress_label=f"Reps: {len(self._reps)}",
        )

    def reset(self) -> None:
        self._reps.clear()

    def get_summary(self) -> dict:
        total_duration = sum(r.duration_seconds for r in self._reps)
        return {
            "session_id": self.session_id,
            "exercise": self.name,
            "display_name": self.display_name,
            "kind": self.kind.value,
            "met_value": self.met_value,
            "total_reps": len(self._reps),
            "valid_reps": len(self._reps),
            "total_duration_seconds": total_duration,
            "average_rep_duration": total_duration / len(self._reps) if self._reps else 0.0,
        }

    @property
    def rep_events(self) -> list[RepEvent]:
        return list(self._reps)


class SampleHoldExercise(Exercise):
    """Minimal hold-based exercise measuring elapsed PoseResult timestamps."""

    name = "sample-hold"
    display_name = "Sample Hold"
    kind = ExerciseKind.HOLD
    met_value = 3.8

    def __init__(self, session_id: str = "", user_weight_kg: float = 70.0):
        self.session_id = session_id or "hold-session"
        self.user_weight_kg = user_weight_kg
        self._holds: list[HoldEvent] = []
        self._started_at: datetime | None = None
        self._elapsed = 0.0

    def process_frame(self, pose_result: PoseResult) -> ExerciseStatus:
        active = pose_result.confidence >= 0.5
        new_holds: list[HoldEvent] = []
        if active:
            if self._started_at is None:
                self._started_at = pose_result.timestamp
            self._elapsed = (pose_result.timestamp - self._started_at).total_seconds()
            return ExerciseStatus(
                state="holding",
                progress=self._elapsed,
                feedback="Hold steady!",
                progress_label=f"Hold: {self._elapsed:.1f}s",
                secondary_text=f"Best: {self._best():.1f}s",
            )
        if self._started_at is not None:
            new_holds.extend(self.finalize())
        return ExerciseStatus(
            state="idle",
            progress=0.0,
            feedback="Get into position",
            new_holds=new_holds,
            progress_label="Hold: 0.0s",
        )

    def finalize(self) -> list[HoldEvent]:
        if self._started_at is None:
            return []
        event = HoldEvent(
            hold_number=len(self._holds) + 1,
            session_id=self.session_id,
            started_at=self._started_at,
            duration_seconds=self._elapsed,
            posture_valid=True,
            side=None,
            feedback="Solid hold!",
        )
        self._holds.append(event)
        self._started_at = None
        self._elapsed = 0.0
        return [event]

    def _best(self) -> float:
        completed_best = max((h.duration_seconds for h in self._holds), default=0.0)
        return max(completed_best, self._elapsed)

    def reset(self) -> None:
        self._holds.clear()
        self._started_at = None
        self._elapsed = 0.0

    def get_summary(self) -> dict:
        total = sum(h.duration_seconds for h in self._holds)
        return {
            "session_id": self.session_id,
            "exercise": self.name,
            "display_name": self.display_name,
            "kind": self.kind.value,
            "met_value": self.met_value,
            "total_holds": len(self._holds),
            "total_duration_seconds": total,
            "best_hold_seconds": max((h.duration_seconds for h in self._holds), default=0.0),
        }

    @property
    def hold_events(self) -> list[HoldEvent]:
        return list(self._holds)


@pytest.fixture
def isolated_registry(monkeypatch):
    """Give the test a copy of the exercise registry, so the real one never changes."""
    monkeypatch.setattr(registry_module, "_REGISTRY", dict(registry_module._REGISTRY))


def _pose(frame_id: int, ts: datetime, confidence: float = 0.9) -> PoseResult:
    return PoseResult(frame_id=frame_id, timestamp=ts, landmarks={}, confidence=confidence)


def test_default_exercise_is_push_up():
    """CLI defaults to push-up and registry builds it from its file."""
    args = build_parser().parse_args(["--camera"])
    assert args.exercise == "push-up"

    exercise = create_exercise("push-up", user_weight_kg=75.0)
    assert isinstance(exercise, StateExercise)
    assert exercise.kind == ExerciseKind.REPS
    assert exercise.met_value == 8.0


def test_unknown_exercise_lists_valid_choices(capsys):
    """Unknown exercise name fails and reports valid choices."""
    with pytest.raises(ValueError, match="push-up"):
        get_exercise_spec("not-a-real-exercise")

    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["--camera", "--exercise", "not-a-real-exercise"])
    assert exc.value.code == 2
    assert "push-up" in capsys.readouterr().err


def test_sample_rep_and_hold_exercises_via_registry(isolated_registry):
    """Both rep-based and hold-based exercises work through the shared interface."""
    register_exercise(
        ExerciseSpec(
            name=SampleRepExercise.name,
            display_name=SampleRepExercise.display_name,
            kind=SampleRepExercise.kind,
            met_value=SampleRepExercise.met_value,
            factory=lambda sid, w: SampleRepExercise(session_id=sid, user_weight_kg=w),
        )
    )
    register_exercise(
        ExerciseSpec(
            name=SampleHoldExercise.name,
            display_name=SampleHoldExercise.display_name,
            kind=SampleHoldExercise.kind,
            met_value=SampleHoldExercise.met_value,
            factory=lambda sid, w: SampleHoldExercise(session_id=sid, user_weight_kg=w),
        )
    )
    assert "sample-rep" in available_exercises()
    assert "sample-hold" in available_exercises()

    t0 = datetime(2026, 1, 1, 12, 0, 0)
    rep_ex = create_exercise("sample-rep")
    s1 = rep_ex.process_frame(_pose(1, t0))
    s2 = rep_ex.process_frame(_pose(2, t0 + timedelta(seconds=1)))
    assert len(s1.new_reps) == 0
    assert len(s2.new_reps) == 1
    assert rep_ex.get_summary()["total_reps"] == 1

    # Hold timing depends on real elapsed timestamps, not frame count
    hold_ex_15fps = create_exercise("sample-hold")
    for i in range(15 * 10 + 1):
        hold_ex_15fps.process_frame(_pose(i + 1, t0 + timedelta(seconds=i / 15)))
    holds_15 = hold_ex_15fps.finalize()

    hold_ex_30fps = create_exercise("sample-hold")
    for i in range(30 * 10 + 1):
        hold_ex_30fps.process_frame(_pose(i + 1, t0 + timedelta(seconds=i / 30)))
    holds_30 = hold_ex_30fps.finalize()

    assert len(holds_15) == 1
    assert len(holds_30) == 1
    assert holds_15[0].duration_seconds == pytest.approx(10.0)
    assert holds_30[0].duration_seconds == pytest.approx(10.0)


def test_migrates_legacy_database_without_losing_data(tmp_path):
    """Opening a pre-exercise schema keeps existing sessions and reps as push-ups."""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE sessions (
            session_id TEXT PRIMARY KEY,
            started_at TIMESTAMP NOT NULL,
            ended_at TIMESTAMP,
            user_weight_kg REAL NOT NULL,
            notes TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE rep_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            rep_number INTEGER NOT NULL,
            timestamp TIMESTAMP NOT NULL,
            duration_seconds REAL NOT NULL,
            max_depth REAL NOT NULL,
            posture_valid INTEGER NOT NULL,
            feedback TEXT,
            FOREIGN KEY (session_id) REFERENCES sessions(session_id)
        )
        """
    )
    ts = datetime(2026, 1, 1, 10, 0, 0)
    conn.execute(
        "INSERT INTO sessions (session_id, started_at, user_weight_kg, notes) VALUES (?, ?, ?, ?)",
        ("old-session", ts, 70.0, "legacy"),
    )
    conn.execute(
        """
        INSERT INTO rep_events
        (session_id, rep_number, timestamp, duration_seconds, max_depth, posture_valid, feedback)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        ("old-session", 1, ts, 2.0, 88.0, 1, "Good rep!"),
    )
    conn.commit()
    conn.close()

    with SessionDatabase(db_path) as db:
        session = db.get_session("old-session")
        assert session is not None
        assert session["exercise"] == "push-up"
        assert session["notes"] == "legacy"

        reps = db.get_rep_events("old-session")
        assert len(reps) == 1
        assert reps[0]["rep_number"] == 1

        # Holds table is also available after migration
        repo = SessionRepository(db)
        hold = HoldEvent(
            hold_number=1,
            session_id="old-session",
            started_at=ts,
            duration_seconds=30.0,
            posture_valid=True,
            side="left",
            feedback="Great hold!",
        )
        repo.save_hold(hold)
        loaded = repo.load_holds("old-session")
        assert len(loaded) == 1
        assert loaded[0].duration_seconds == pytest.approx(30.0)
        assert loaded[0].side == "left"


def test_camera_loop_saves_holds_and_uses_exercise_met(isolated_registry, monkeypatch, tmp_path):
    """CameraLoop persists hold events (including on exit) and computes exercise-specific calories."""
    register_exercise(
        ExerciseSpec(
            name=SampleHoldExercise.name,
            display_name=SampleHoldExercise.display_name,
            kind=SampleHoldExercise.kind,
            met_value=SampleHoldExercise.met_value,
            factory=lambda sid, w: SampleHoldExercise(session_id=sid, user_weight_kg=w),
        )
    )
    t0 = datetime(2026, 1, 1, 9, 0, 0)
    timestamps = iter([t0, t0 + timedelta(seconds=10), t0 + timedelta(seconds=20)])

    class FakeEstimator:
        def __init__(self, **kwargs):
            pass

        def estimate(self, frame):
            return _pose(1, next(timestamps), confidence=0.95)

    class FakeCapture:
        def __init__(self, index):
            pass

        def isOpened(self):
            return True

        def set(self, prop, value):
            return True

        def read(self):
            return True, np.zeros((72, 128, 3), dtype=np.uint8)

        def release(self):
            pass

    monkeypatch.setattr(camera_loop_module, "MediaPipePoseEstimator", FakeEstimator)
    monkeypatch.setattr(camera_loop_module.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(camera_loop_module.cv2, "imshow", lambda *args: None)
    monkeypatch.setattr(camera_loop_module.cv2, "waitKey", lambda delay: -1)
    monkeypatch.setattr(camera_loop_module.cv2, "destroyAllWindows", lambda: None)

    loop = camera_loop_module.CameraLoop(
        user_weight_kg=70.0,
        db_path=str(tmp_path / "holds.db"),
        exercise_name="sample-hold",
    )
    try:
        summary = loop.run(max_frames=3)
        session = loop.db.get_session(loop.exercise.session_id)
        holds = loop.repo.load_holds(loop.exercise.session_id)

        assert session is not None
        assert session["exercise"] == "sample-hold"
        assert len(holds) == 1
        assert holds[0].duration_seconds == pytest.approx(20.0)
        assert summary["total_holds"] == 1
        expected_kcal = 3.8 * 70.0 * (20.0 / 3600.0)
        assert summary["estimated_calories"] == pytest.approx(expected_kcal)
    finally:
        loop.close()


def test_overlay_and_summary_support_reps_and_holds():
    """Overlay renders custom labels and summary formatting adapts to exercise kind."""
    renderer = OverlayRenderer(draw_skeleton=False)
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    pose = _pose(1, datetime(2026, 1, 1, 12, 0, 0))
    rendered = renderer.render(
        frame,
        pose,
        0,
        "Hold steady!",
        "holding",
        exercise_name="Plank",
        progress_label="Hold: 12.5s",
        is_error=False,
        secondary_text="Best: 20.0s",
    )
    assert rendered.shape == frame.shape
    assert np.any(rendered != 0)

    rep_text = format_session_summary(
        {
            "display_name": "Push-up",
            "session_id": "s1",
            "kind": "reps",
            "total_reps": 10,
            "valid_reps": 10,
            "total_duration_seconds": 25.0,
            "average_rep_duration": 2.5,
            "estimated_calories": 3.89,
        }
    )
    assert "Push-up" in rep_text
    assert "Total Reps:" in rep_text

    hold_text = format_session_summary(
        {
            "display_name": "Side Plank",
            "session_id": "s2",
            "kind": "hold",
            "total_holds": 2,
            "total_duration_seconds": 40.0,
            "best_hold_seconds": 20.0,
            "left_best_seconds": 20.0,
            "left_total_seconds": 20.0,
            "right_best_seconds": 20.0,
            "right_total_seconds": 20.0,
            "side_difference_seconds": 0.0,
            "estimated_calories": 2.96,
        }
    )
    assert "Side Plank" in hold_text
    assert "Total Hold Time:" in hold_text
    assert "Side Difference:" in hold_text


def test_failed_save_on_exit_still_cleans_up(isolated_registry, monkeypatch, tmp_path):
    """A hold that cannot be saved on exit must not leave the camera or recording open."""
    register_exercise(
        ExerciseSpec(
            name=SampleHoldExercise.name,
            display_name=SampleHoldExercise.display_name,
            kind=SampleHoldExercise.kind,
            met_value=SampleHoldExercise.met_value,
            factory=lambda sid, w: SampleHoldExercise(session_id=sid, user_weight_kg=w),
        )
    )
    cleaned_up = []

    class FakeEstimator:
        def __init__(self, **kwargs):
            pass

        def estimate(self, frame):
            return _pose(1, datetime(2026, 1, 1, 9, 0, 0))

    class FakeCapture:
        def __init__(self, index):
            pass

        def isOpened(self):
            return True

        def set(self, prop, value):
            return True

        def read(self):
            return True, np.zeros((72, 128, 3), dtype=np.uint8)

        def release(self):
            cleaned_up.append("camera")

    def failing_save(hold_event):
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(camera_loop_module, "MediaPipePoseEstimator", FakeEstimator)
    monkeypatch.setattr(camera_loop_module.cv2, "VideoCapture", FakeCapture)
    monkeypatch.setattr(camera_loop_module.cv2, "imshow", lambda *args: None)
    monkeypatch.setattr(camera_loop_module.cv2, "waitKey", lambda delay: -1)
    monkeypatch.setattr(
        camera_loop_module.cv2, "destroyAllWindows", lambda: cleaned_up.append("windows")
    )

    loop = camera_loop_module.CameraLoop(
        db_path=str(tmp_path / "holds.db"),
        record_dir=str(tmp_path / "videos"),
        exercise_name="sample-hold",
    )
    monkeypatch.setattr(loop.repo, "save_hold", failing_save)
    try:
        with pytest.raises(sqlite3.OperationalError, match="disk full"):
            loop.run(max_frames=2)
    finally:
        loop.close()

    assert cleaned_up == ["camera", "windows"]
    assert loop._video_writer is None
    video = RealVideoCapture(str(next((tmp_path / "videos").glob("*.mp4"))))
    assert video.isOpened()
    video.release()


def test_sample_exercises_do_not_leak_into_registry():
    """Runs after the tests above; their sample exercises must not stay registered."""
    assert not [name for name in available_exercises() if name.startswith("sample-")]
