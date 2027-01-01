"""Writes made-up pose sequences and what the Python app shows for each of their frames,
for test/counting/parity_test.dart. No recordings of people are used.

    PYTHONPATH=src python -B mobile/tool/make_parity.py OUTPUT_FOLDER
"""

import json
import math
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.exercises import HoldExercise, create_exercise
from activity_intelligence.metrics.calories import estimate_calories
from tests.unit.test_plank import make_plank_pose
from tests.unit.test_pull_up_crunch import hanging, on_the_floor, standing
from tests.unit.test_rep_counting import push_up_pose
from tests.unit import test_side_plank as side_plank

NAMES = ["squat", "push-up", "pull-up", "crunch", "plank", "side-plank"]
START = datetime(2000, 1, 1)


def squat(knee_angle, back):
    bend = math.radians(180 - knee_angle) / 2
    knee = (0.5 + 0.2 * math.sin(bend), 0.9 - 0.2 * math.cos(bend))
    hip = (knee[0] - 0.2 * math.sin(bend), knee[1] - 0.2 * math.cos(bend))
    lean = math.radians(back)
    points = {
        "shoulder": (hip[0] + 0.3 * math.cos(lean), hip[1] - 0.3 * math.sin(lean)),
        "hip": hip,
        "knee": knee,
        "ankle": (0.5, 0.9),
    }
    return {f"left_{n}": Landmark(x, y, 0.0, 0.9) for n, (x, y) in points.items()}


def made(image, world=None, aspect=1.0):
    return PoseResult(1, START, image, 0.9, world or image, aspect_ratio=aspect)


def segment(rng, name):
    """A list of poses for one stretch of doing something."""
    if name in ("plank", "side-plank"):
        frames = int(rng.uniform(0.05, 6) * 20)
        if name == "plank":
            options = rng.choice(
                [{}] * 5
                + [
                    {"hip_offset_y": 0.09},
                    {"hip_offset_y": -0.09},
                    {"knee_bent": True},
                    {"arms_below_shoulders": False},
                    {"horizontal_deg": 50},
                    {"forearm": False},
                ]
            )
            return [make_plank_pose(1, START, **options) for _ in range(frames)]
        options = rng.choice(
            [{}] * 5
            + [
                {"moved": side_plank.HIPS_DOWN},
                {"moved": side_plank.ROLLED},
                {"moved": side_plank.STANDING},
                {"moved": side_plank.RAISED_ARM},
                {"moved": side_plank.STRAIGHT_ARM},
                {"moved": side_plank.SIDE_VIEW_FRONT_PLANK},
                {"bent_knees": True},
                {"hidden": (("low", "ankle"),)},
            ]
        )
        side = rng.choice(["left", "right"])
        return [side_plank.pose(0, side, **options) for _ in range(frames)]

    # One movement there and back, maybe too shallow or with bad form
    depth = rng.choice([1.0, 1.0, 1.0, 0.8, 0.6, 0.3, 0.0])
    steps = rng.randint(3, 30)
    rise = [depth * i / steps for i in range(steps + 1)]
    path = rise + [depth] * rng.randint(0, 25) + rise[::-1] + [0.0] * rng.randint(0, 30)
    poses = []
    if name == "squat":
        lowest = rng.choice([70, 70, 55, 47, 35])
        for p in path:
            poses.append(made(squat(172 - 102 * p, 85 - p * (85 - lowest))))
    elif name == "push-up":
        options = rng.choice([{}] * 4 + [{"hips_bent": True}, {"standing": True},
                                        {"lying": True}, {"shoulder_drops": False}])
        for p in path:
            poses.append(push_up_pose(round(170 - 100 * p), START, **options))
    elif name == "pull-up":
        swing = rng.choice([0.0, 0.0, 0.35])
        on_floor = rng.random() < 0.15
        for p in path:
            image, world = standing(p) if on_floor else hanging(p, swing)
            poses.append(made(image, world))
    else:
        back, knee = rng.choice([(40, 60), (40, 60), (15, 60), (75, 60), (40, 170)])
        for p in path:
            poses.append(made(on_the_floor(back * p, knee=knee)))
    return poses


def disturb(rng, poses, noise):
    """Camera trouble: jitter, uneven frame times, dropouts and unclear stretches."""
    seconds, result, trouble, left = 0.0, [], None, 0
    for pose in poses:
        seconds += rng.choice([0.05] * 8 + [0.033, 0.1])
        if rng.random() < 0.004:
            seconds += rng.uniform(0.3, 4)
        if left == 0 and rng.random() < 0.012:
            trouble = rng.choice(["empty", "unclear", "joint"])
            left = rng.randint(1, rng.choice([4, 15, 90]))
        elif left == 0:
            trouble = None
        left = max(left - 1, 0)

        def shaken(points):
            return {
                name: [
                    round(p.x + rng.gauss(0, noise), 5),
                    round(p.y + rng.gauss(0, noise), 5),
                    round(p.z, 5),
                    round(p.confidence, 5),
                ]
                for name, p in points.items()
            }

        image, world = shaken(pose.landmarks), shaken(pose.world_landmarks)
        confidence = pose.confidence
        if trouble == "empty":
            image, world, confidence = {}, {}, 0.0
        elif trouble == "unclear":
            confidence = 0.2
        elif trouble == "joint" and image:
            hidden = rng.choice(sorted(image))
            for points in (image, world):
                if hidden in points:
                    points[hidden][3] = 0.1
        result.append(
            {"t": round(seconds, 4), "c": confidence, "a": pose.aspect_ratio, "i": image, "w": world}
        )
    return result


def pose_result(data):
    def marks(points):
        return {name: Landmark(*values) for name, values in points.items()}

    return PoseResult(
        1,
        START + timedelta(seconds=data["t"]),
        marks(data["i"]),
        data["c"],
        marks(data["w"]),
        aspect_ratio=data["a"],
    )


def evaluate(name, saved):
    """What the Python app shows for every pose, and at the end of the session."""
    exercise = create_exercise(name)
    hold = isinstance(exercise, HoldExercise)
    latest = {}
    if not hold:
        update = exercise.machine.update

        def watched(pose):
            latest["result"] = update(pose)
            return latest["result"]

        exercise.machine.update = watched

    frames = []
    for data in saved:
        pose = pose_result(data)
        status = exercise.process_frame(pose)
        summary = exercise.get_summary()
        want = {
            "state": status.state,
            "feedback": status.feedback,
            "values": {
                key: measure.measure(pose) if pose.landmarks else None
                for key, measure in exercise.definition.measurements.items()
            },
        }
        if hold:
            timer = exercise.timer
            current = timer.current_elapsed(pose.timestamp)
            done = [h.duration_seconds for h in timer.holds]
            held = sum(done) + current
            total = held + timer.bad_form_seconds
            want |= {
                "current": current,
                "total": held,
                "best": max(timer.best_hold_seconds, current),
                "side": timer.active_side,
                "holds": len(done),
                "bad": timer.bad_form_seconds,
                "percent": int(100 * held / total) if total > 0 else None,
                "bySide": {
                    side: sum(h.duration_seconds for h in timer.holds if h.side == side)
                    + (current if timer.active_side == side else 0.0)
                    for side in ("left", "right")
                }
                if exercise.definition.per_side
                else {},
            }
        else:
            result = latest["result"]
            want |= {
                "reps": summary["total_reps"],
                "missed": sum(summary["missed"].values()),
                "reasons": summary["missed"],
                "percent": summary["done_right_percent"],
                "active": summary["total_duration_seconds"],
                "result": None
                if result is None
                else {
                    "counted": result.counted,
                    "problem": result.problem,
                    "seconds": (result.timestamp - START).total_seconds(),
                    "duration": result.duration_seconds,
                    "depth": result.depth,
                },
            }
        frames.append(want)

    exercise.finalize()
    summary = exercise.get_summary()
    end = {
        "active": summary["total_duration_seconds"],
        "percent": summary["done_right_percent"],
        "calories": estimate_calories(70.0, summary["total_duration_seconds"], exercise.met_value),
    }
    if hold:
        end["holds"] = [[h.duration_seconds, h.side] for h in exercise.hold_events]
    return frames, end


def main(folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    yaml = {
        name: (ROOT / f"src/activity_intelligence/exercises/definitions/{name}.yaml").read_text()
        for name in NAMES
    }
    for name in NAMES:
        for seed in range(12):
            rng = random.Random(f"{name}-{seed}")
            poses = []
            for _ in range(rng.randint(10, 30)):
                poses += segment(rng, name)
            saved = disturb(rng, poses, rng.choice([0.0, 0.0, 0.002, 0.008]))
            runs = []
            # Each exercise's own rules, and one other exercise's on the same poses
            for label in (name, NAMES[(NAMES.index(name) + 1 + seed % 5) % len(NAMES)]):
                frames, end = evaluate(label, saved)
                runs.append({"label": label, "yaml": yaml[label], "expected": frames, "end": end})
            (folder / f"fuzz-{name}-{seed}.json").write_text(json.dumps({"poses": saved, "runs": runs}))


if __name__ == "__main__":
    main(sys.argv[1])
