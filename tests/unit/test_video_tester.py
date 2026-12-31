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
from activity_intelligence.devtools.server import LocalServer, VideoStore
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


def test_a_run_cut_off_by_a_restart_is_marked_failed(tmp_path):
    run = tmp_path / "abc"
    run.mkdir()
    (run / "info.json").write_text(json.dumps({"id": "abc", "added": "", "status": "reading"}))
    assert VideoStore(tmp_path, Squatter).info("abc")["status"] == "failed"


def test_other_websites_cannot_use_the_server(server):
    assert fetch(f"{server}/api/runs", headers={"Host": "example.com"})[0] == 403
    assert fetch(f"{server}/api/runs?name=a.mp4", b"x")[0] == 403
    assert fetch(f"{server}/api/runs/..%2F..%2Fsecret")[0] == 404
