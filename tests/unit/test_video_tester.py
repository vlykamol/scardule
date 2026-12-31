"""Tests for the video tester: reading a video, applying rules and the local server."""

import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime

import cv2
import numpy as np
import pytest

from activity_intelligence.core.types import Landmark, PoseResult
from activity_intelligence.devtools.analyze import evaluate, read_video
from activity_intelligence.devtools.scores import matches
from activity_intelligence.devtools.server import LocalServer, VideoStore
from activity_intelligence.exercises import registry
from activity_intelligence.pose.interface import PoseEstimator

FPS = 10


class Squatter(PoseEstimator):
    """A side view that stands, then squats once, whatever the picture."""

    def __init__(self):
        self.frame = 0

    def estimate(self, frame):
        down = 10 <= self.frame < 25
        self.frame += 1
        hip = (0.35, 0.7) if down else (0.5, 0.5)
        points = {
            "shoulder": (hip[0] + (0.05 if down else 0), hip[1] - 0.3),
            "hip": hip,
            "knee": (0.5, 0.7),
            "ankle": (0.5, 0.9),
        }
        marks = {f"left_{name}": Landmark(x, y, 0.0, 0.9) for name, (x, y) in points.items()}
        return PoseResult(self.frame, datetime.now(), marks, 0.9, marks)


def make_video(path, frames=35):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (64, 48))
    for _ in range(frames):
        writer.write(np.zeros((48, 64, 3), dtype=np.uint8))
    writer.release()
    return path


def test_reps_and_values_are_reported_in_video_time(tmp_path):
    video = make_video(tmp_path / "squat.mp4")
    assert read_video(video, tmp_path, Squatter()) == 35
    result = evaluate(tmp_path, "squat")

    assert result["summary"]["total_reps"] == 1
    [event] = result["events"]
    assert event["kind"] == "counted"
    assert event["time"] == pytest.approx(2.5, abs=0.15)
    assert result["frames"][0]["values"]["knee"] == pytest.approx(180, abs=1)
    assert {"where": "bottom", "bound": "max", "value": 105} in result["limits"]["knee"]
    assert (tmp_path / "frames" / "34.jpg").is_file()


def test_a_wrong_frame_rate_can_be_corrected(tmp_path):
    read_video(make_video(tmp_path / "v.mp4"), tmp_path, Squatter(), fps=5)
    assert evaluate(tmp_path, "squat")["frames"][-1]["t"] == pytest.approx(34 / 5)


class Planker(PoseEstimator):
    """A side view of a plank on the forearms, whatever the picture."""

    def estimate(self, frame):
        points = {
            "shoulder": (0.25, 0.6),
            "elbow": (0.25, 0.75),
            "wrist": (0.15, 0.75),
            "hip": (0.5, 0.65),
            "knee": (0.65, 0.68),
            "ankle": (0.8, 0.71),
        }
        marks = {f"left_{name}": Landmark(x, y, 0.0, 0.9) for name, (x, y) in points.items()}
        return PoseResult(1, datetime.now(), marks, 0.9, marks)


def test_a_hold_is_reported_with_its_length(tmp_path):
    read_video(make_video(tmp_path / "v.mp4"), tmp_path, Planker())
    [event] = evaluate(tmp_path, "plank")["events"]
    assert event["start"] == pytest.approx(0, abs=0.1)
    assert event["time"] == pytest.approx(3.4, abs=0.15)
    assert event["text"].startswith("Hold 1: 3.")


def test_a_file_that_is_not_a_video_is_refused(tmp_path):
    bad = tmp_path / "notes.mp4"
    bad.write_text("not a video")
    with pytest.raises(ValueError, match="No frames"):
        read_video(bad, tmp_path, Squatter())


@pytest.fixture
def server(tmp_path):
    server = LocalServer(VideoStore(tmp_path / "runs", Squatter), 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def fetch(url, data=None, headers=None):
    request = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as error:
        return error.code, error.read()


def test_upload_then_see_the_result(server, tmp_path):
    video = make_video(tmp_path / "squat.mp4").read_bytes()
    status, body = fetch(f"{server}/api/runs?name=../../squat.mp4", video, {"X-Tester": "1"})
    assert status == 201
    run = f"{server}/api/runs/{json.loads(body)['id']}"

    for _ in range(100):
        info = json.loads(fetch(run)[1])
        if info["status"] in ("ready", "failed"):
            break
        time.sleep(0.05)
    assert (info["status"], info["name"]) == ("ready", "squat.mp4")

    assert json.loads(fetch(f"{run}/result?exercise=squat")[1])["summary"]["total_reps"] == 1
    assert fetch(f"{run}/result?exercise=nothing")[0] == 400
    assert fetch(f"{run}/frame/0.jpg")[1][:2] == b"\xff\xd8"
    assert fetch(f"{run}/frame/999.jpg")[0] == 404
    assert b"Exercise video tester" in fetch(server + "/")[1]


@pytest.fixture
def forget_new_exercises():
    """Saving registers an exercise for the whole program, so remove it again."""
    before = dict(registry._REGISTRY)
    yield
    registry._REGISTRY.clear()
    registry._REGISTRY.update(before)


def uploaded(server, tmp_path):
    video = make_video(tmp_path / "squat.mp4").read_bytes()
    body = fetch(f"{server}/api/runs?name=squat.mp4", video, {"X-Tester": "1"})[1]
    run = f"{server}/api/runs/{json.loads(body)['id']}"
    for _ in range(100):
        if json.loads(fetch(run)[1])["status"] == "ready":
            return run
        time.sleep(0.05)
    raise AssertionError("The video was never ready")


def post(url, text):
    status, body = fetch(url, text.encode(), {"X-Tester": "1"})
    return status, json.loads(body)


def test_edit_try_and_save_an_exercise(server, tmp_path, forget_new_exercises):
    run = uploaded(server, tmp_path)
    original = json.loads(fetch(f"{server}/api/exercises/squat")[1])["text"]
    # The test figure never reaches a knee angle this small
    stricter = original.replace("knee: {max: 105}", "knee: {max: 20}")
    assert stricter != original

    status, result = post(f"{run}/result", stricter)
    assert (status, result["summary"]["total_reps"]) == (200, 0)
    assert json.loads(fetch(f"{server}/api/exercises/squat")[1])["text"] == original

    status, reply = post(f"{server}/api/exercises", stricter)
    assert status == 400 and "built in" in reply["error"]

    mine = stricter.replace("name: squat\n", "name: deep-squat\n")
    assert post(f"{server}/api/exercises", mine) == (201, {"name": "deep-squat"})
    assert post(f"{server}/api/exercises", mine)[0] == 201  # Saving again replaces it
    assert "deep-squat" in json.loads(fetch(f"{server}/api/exercises")[1])
    assert json.loads(fetch(f"{server}/api/exercises/deep-squat")[1])["text"] == mine
    saved = tmp_path / "runs" / "exercises" / "deep-squat.yaml"
    assert saved.read_text() == mine


def test_a_mistake_in_an_exercise_is_explained(server, tmp_path):
    run = uploaded(server, tmp_path)
    for url in (f"{run}/result", f"{server}/api/exercises"):
        status, reply = post(url, "name: squat\nmet: [")
        assert status == 400 and "cannot read" in reply["error"]
    status, reply = post(f"{server}/api/exercises", "name: ../../evil\n")
    assert status == 400 and "small letters" in reply["error"]
    assert fetch(f"{server}/api/exercises", b"name: x")[0] == 403
    assert fetch(f"{server}/api/exercises/nothing")[0] == 404


def test_scores_compare_every_video_with_its_true_count(server, tmp_path):
    first, second = uploaded(server, tmp_path), uploaded(server, tmp_path)
    assert post(f"{server}/api/score", "") == (200, [])
    for run, expected in ((first, 1), (second, 3)):
        truth = json.dumps({"exercise": "squat", "expected": expected})
        assert post(f"{run}/truth", truth)[0] == 200

    rows = post(f"{server}/api/score", "")[1]
    assert sorted((r["expected"], r["saved"], r["ok"], r["before"]) for r in rows) == [
        (1, 1, True, None),
        (3, 1, False, None),
    ]

    original = json.loads(fetch(f"{server}/api/exercises/squat")[1])["text"]
    stricter = original.replace("knee: {max: 105}", "knee: {max: 20}")
    rows = post(f"{server}/api/score", stricter)[1]
    assert [(r["yours"], r["yours_ok"], r["before"]) for r in rows] == [(0, False, 1)] * 2


def test_a_hold_matches_within_a_second():
    assert matches(30, 29.2, hold=True)
    assert not matches(30, 28.9, hold=True)
    assert not matches(10, 9, hold=False)


@pytest.mark.parametrize(
    "truth",
    [
        '{"exercise": "nothing", "expected": 1}',
        '{"exercise": "squat", "expected": -1}',
        '{"exercise": "squat", "expected": "ten"}',
        "not json",
    ],
)
def test_a_true_count_that_makes_no_sense_is_refused(server, tmp_path, truth):
    assert post(f"{uploaded(server, tmp_path)}/truth", truth)[0] == 400


def test_a_run_cut_off_by_a_restart_is_marked_failed(tmp_path):
    run = tmp_path / "abc"
    run.mkdir()
    (run / "info.json").write_text(json.dumps({"id": "abc", "added": "", "status": "reading"}))
    assert VideoStore(tmp_path, Squatter).info("abc")["status"] == "failed"


def test_other_websites_cannot_use_the_server(server):
    assert fetch(f"{server}/api/runs", headers={"Host": "example.com"})[0] == 403
    assert fetch(f"{server}/api/runs?name=a.mp4", b"x")[0] == 403
    assert fetch(f"{server}/api/runs/..%2F..%2Fsecret")[0] == 404
