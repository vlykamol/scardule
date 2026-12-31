"""Run a video through the pipeline, and keep what is needed to show why reps counted.

Reading the poses is slow and applying an exercise's rules to them is fast, so they are
separate steps: the poses are saved once and any exercise can then be tried on them.
"""

import json
import math
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import cv2

from ..core.types import ExerciseStatus, Landmark, PoseResult
from ..exercises import Exercise, HoldExercise, StateExercise, create_exercise
from ..pose.interface import PoseEstimator
from ..tracking.definition import AnyDefinition, ExerciseDefinition, HoldDefinition

START = datetime(2000, 1, 1)
FRAME_WIDTH = 640  # Saved pictures are only for looking at; poses use the full frame


def read_video(
    video: Path,
    run_dir: Path,
    estimator: PoseEstimator,
    fps: float | None = None,
    progress: Callable[[int, int], None] = lambda done, total: None,
) -> int:
    """Save each frame as a picture and its pose in `run_dir`. Returns the number of frames.

    Frame times come from the video, not the clock, so the speed of this computer makes no
    difference. Give `fps` when the file states a wrong frame rate.
    """
    capture = cv2.VideoCapture(str(video))
    try:
        stated = capture.get(cv2.CAP_PROP_FPS)
        if not (math.isfinite(stated) and 1 <= stated <= 240):
            stated = 30.0
        total = max(int(capture.get(cv2.CAP_PROP_FRAME_COUNT)), 0)
        frames_dir = run_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)

        poses: list[dict] = []
        previous = -1.0
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            number = len(poses)
            seconds = capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
            if fps:
                seconds = number / fps
            elif seconds <= previous:
                seconds = previous + 1 / stated
            previous = seconds

            pose = estimator.estimate(frame)
            poses.append(_pose_to_data(pose, seconds))

            height, width = frame.shape[:2]
            if width > FRAME_WIDTH:
                size = (FRAME_WIDTH, round(height * FRAME_WIDTH / width))
                frame = cv2.resize(frame, size)
            cv2.imwrite(str(frames_dir / f"{number}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
            progress(number + 1, max(total, number + 1))
    finally:
        capture.release()

    if not poses:
        raise ValueError("No frames could be read. Is this a video file?")
    (run_dir / "poses.json").write_text(json.dumps(poses), encoding="utf-8")
    return len(poses)


def evaluate(run_dir: Path, chosen: str | AnyDefinition) -> dict[str, Any]:
    """Apply an exercise to saved poses, noting what happened at every frame.

    `chosen` is the name of a known exercise, or a definition that is being edited.
    """
    saved = json.loads((run_dir / "poses.json").read_text(encoding="utf-8"))
    exercise: Exercise
    if isinstance(chosen, str):
        exercise = create_exercise(chosen)
    elif isinstance(chosen, HoldDefinition):
        exercise = HoldExercise(chosen)
    else:
        exercise = StateExercise(chosen)
    definition: Any = exercise.definition  # type: ignore[attr-defined]

    frames: list[dict] = []
    events: list[dict] = []
    missed: dict[str, int] = {}
    for item in saved:
        pose = _pose_from_data(item, len(frames) + 1)
        status: ExerciseStatus = exercise.process_frame(pose)
        now = item["t"]
        for rep in status.new_reps:
            events.append(
                {
                    "kind": "counted" if rep.posture_valid else "poor",
                    "time": now,
                    "start": max(now - rep.duration_seconds, 0),
                    "text": f"Rep {rep.rep_number}: {rep.feedback} (depth {rep.max_depth:.0f})",
                }
            )
        summary = exercise.get_summary()
        for reason, count in summary.get("missed", {}).items():
            if count > missed.get(reason, 0):
                events.append(
                    {"kind": "missed", "time": now, "start": now, "text": f"Missed: {reason}"}
                )
                missed[reason] = count

        frames.append(
            {
                "t": now,
                "state": status.state,
                "feedback": status.feedback,
                "label": status.progress_label,
                "values": {
                    name: _rounded(measure.measure(pose)) if pose.landmarks else None
                    for name, measure in definition.measurements.items()
                },
                "points": {name: point[:2] + point[3:] for name, point in item["i"].items()},
            }
        )

    if isinstance(exercise, HoldExercise):
        exercise.finalize()
        for hold in exercise.hold_events:
            start = (hold.started_at - START).total_seconds()
            side = f" ({hold.side})" if hold.side else ""
            events.append(
                {
                    "kind": "counted",
                    "time": start + hold.duration_seconds,
                    "start": start,
                    "text": f"Hold {hold.hold_number}{side}: {hold.duration_seconds:.1f}s",
                }
            )

    summary = exercise.get_summary()
    summary.pop("session_id", None)
    return {
        "frames": frames,
        "events": events,
        "summary": summary,
        "limits": _limits(definition),
    }


def _limits(definition: Any) -> dict[str, list[dict]]:
    """Measurement name -> the values its states or rules compare it with."""
    if isinstance(definition, ExerciseDefinition):
        groups = [(state.name, state.pose) for state in definition.states]
        groups += [("form", rule.pose) for rule in definition.form]
    else:
        groups = [("hold", rule.pose) for rule in definition.rules]

    limits: dict[str, list[dict]] = {name: [] for name in definition.measurements}
    for where, pose in groups:
        for name, limit in pose.items():
            for bound, value in (("min", limit.min), ("max", limit.max)):
                if value is not None:
                    limits[name].append({"where": where, "bound": bound, "value": value})
    return limits


def _rounded(value: float | None) -> float | None:
    return None if value is None else round(value, 3)


def _pose_to_data(pose: PoseResult, seconds: float) -> dict:
    def points(landmarks: dict[str, Landmark]) -> dict:
        return {
            name: [round(v, 5) for v in (p.x, p.y, p.z, p.confidence)]
            for name, p in landmarks.items()
        }

    return {
        "t": round(seconds, 4),
        "c": pose.confidence,
        "a": pose.aspect_ratio,
        "i": points(pose.landmarks),
        "w": points(pose.world_landmarks),
    }


def _pose_from_data(data: dict, frame_id: int) -> PoseResult:
    return PoseResult(
        frame_id=frame_id,
        timestamp=START + timedelta(seconds=data["t"]),
        landmarks={name: Landmark(*values) for name, values in data["i"].items()},
        confidence=data["c"],
        world_landmarks={name: Landmark(*values) for name, values in data["w"].items()},
        aspect_ratio=data["a"],
    )
