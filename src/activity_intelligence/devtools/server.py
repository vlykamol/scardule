"""A web page on this computer for trying videos against the exercise rules.

Run `python -m activity_intelligence.devtools.server` and open the address it prints.
Videos stay on this computer, and the server only answers requests from this computer.
"""

import argparse
import json
import logging
import re
import threading
import uuid
from collections.abc import Callable
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import SplitResult, parse_qs, urlsplit

from ..exercises import available_exercises
from ..pose.interface import PoseEstimator
from ..tracking.definition import DefinitionError, load_definition_text
from .analyze import evaluate, read_video
from .camera import read_camera, write_camera
from .exercise_files import ExerciseFiles
from .scores import score_all

logger = logging.getLogger(__name__)

PAGE = Path(__file__).with_name("page.html")
MAX_UPLOAD = 1_000_000_000  # Bytes
MAX_EXERCISE = 100_000  # Bytes
RUN_PATH = re.compile(r"/api/runs/([0-9a-f]{12})(/result|/truth|/frame/(\d+)\.jpg)?")
EXERCISE_PATH = re.compile(r"/api/exercises/([a-z0-9-]+)")


def _mediapipe() -> PoseEstimator:
    from ..pose.mediapipe_estimator import MediaPipePoseEstimator

    return MediaPipePoseEstimator(model_complexity=1)  # The same as the live app


class VideoStore:
    """Uploaded videos and their analyses, one folder for each."""

    def __init__(self, folder: Path, estimator: Callable[[], PoseEstimator] = _mediapipe):
        self.folder = folder
        self.estimator = estimator
        self._one_at_a_time = threading.Lock()
        self._changing = threading.Lock()  # For edits to a finished run
        folder.mkdir(parents=True, exist_ok=True)
        for run in self.runs():  # Left unfinished when the server last stopped
            if run["status"] in ("waiting", "reading"):
                self._save({**run, "status": "failed", "error": "Stopped early. Upload it again."})

    def add(self, name: str, content: Any, length: int, fps: float | None) -> str:
        """Save an uploaded video and start reading its poses."""
        run_id = uuid.uuid4().hex[:12]
        run_dir = self.folder / run_id
        run_dir.mkdir()
        video = run_dir / ("video" + Path(name).suffix.lower()[:8])
        with video.open("wb") as file:
            while length > 0:
                chunk = content.read(min(length, 1 << 20))
                if not chunk:
                    raise ValueError("The upload stopped part way")
                file.write(chunk)
                length -= len(chunk)
        info = {
            "id": run_id,
            "name": Path(name).name,
            "added": datetime.now().isoformat(timespec="seconds"),
            "status": "waiting",
            "done": 0,
            "total": 0,
        }
        self._save(info)
        threading.Thread(target=self._read, args=(info, video, fps), daemon=True).start()
        return run_id

    def _read(self, info: dict, video: Path, fps: float | None) -> None:
        def progress(done: int, total: int) -> None:
            info.update(status="reading", done=done, total=total)
            if done % 15 == 0:
                self._save(info)

        with self._one_at_a_time:
            try:
                frames = read_video(video, video.parent, self.estimator(), fps, progress)
                info.update(status="ready", done=frames, total=frames)
            except Exception as error:  # Shown on the page
                logger.exception("Could not read %s", info["name"])
                info.update(status="failed", error=str(error))
            self._save(info)

    def _save(self, info: dict) -> None:
        folder = self.folder / info["id"]
        partial = folder / "info.tmp"
        partial.write_text(json.dumps(info), encoding="utf-8")
        partial.replace(folder / "info.json")  # Never leaves a half-written file to be read

    def change(self, run_id: str, **values: Any) -> None:
        """Add to what is known about a video that has been read."""
        with self._changing:
            info = self.info(run_id)
            if info is None or info["status"] != "ready":
                raise ValueError("The video is not ready yet")
            self._save({**info, **values})

    def info(self, run_id: str) -> dict | None:
        path = self.folder / run_id / "info.json"
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None

    def runs(self) -> list[dict]:
        found = [self.info(path.parent.name) for path in self.folder.glob("*/info.json")]
        return sorted(filter(None, found), key=lambda run: run["added"], reverse=True)


class LocalServer(ThreadingHTTPServer):
    """A server for `store` on this computer only. Port 0 picks a free one."""

    def __init__(self, store: VideoStore, port: int, exercises: ExerciseFiles | None = None):
        super().__init__(("127.0.0.1", port), _Handler)
        self.store = store
        self.exercises = exercises or ExerciseFiles(store.folder / "exercises")


class _Handler(BaseHTTPRequestHandler):
    server: LocalServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        logger.debug(format, *args)

    def _local(self) -> bool:
        # Stops another website from reaching this server under its own host name
        port = self.server.server_port
        if self.headers.get("Host") in (f"127.0.0.1:{port}", f"localhost:{port}"):
            return True
        self.send_error(HTTPStatus.FORBIDDEN)
        return False

    def _send(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, status: int = 200) -> None:
        self._send(json.dumps(data).encode(), "application/json", status)

    def do_GET(self) -> None:
        if not self._local():
            return
        url = urlsplit(self.path)
        match = RUN_PATH.fullmatch(url.path)
        if url.path == "/":
            self._send(PAGE.read_bytes(), "text/html; charset=utf-8")
        elif url.path == "/api/exercises":
            self._json(list(available_exercises()))
        elif url.path == "/api/runs":
            self._json(self.server.store.runs())
        elif (name := EXERCISE_PATH.fullmatch(url.path)) and (
            text := self.server.exercises.read(name[1])
        ) is not None:
            self._json({"text": text})
        elif match and (info := self.server.store.info(match[1])):
            self._run(info, match, parse_qs(url.query))
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def _run(self, info: dict, match: re.Match, query: dict[str, list[str]]) -> None:
        run_dir = self.server.store.folder / match[1]
        if not match[2]:
            self._json(info)
        elif match[2] == "/result":
            self._result(info, run_dir, query.get("exercise", [""])[0])
        elif (picture := run_dir / "frames" / f"{int(match[3])}.jpg").is_file():
            self._send(picture.read_bytes(), "image/jpeg")
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def _result(self, info: dict, run_dir: Path, exercise: str) -> None:
        if info["status"] != "ready":
            self._json({"error": "The video is not ready yet"}, 409)
        elif exercise not in available_exercises():
            self._json({"error": f"Unknown exercise {exercise!r}"}, 400)
        else:
            self._json(evaluate(run_dir, exercise))

    def do_POST(self) -> None:
        if not self._local():
            return
        # A browser will not let another website send this header here
        if self.headers.get("X-Tester") != "1":
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        try:
            self._post(urlsplit(self.path))
        except (ValueError, OSError) as error:  # DefinitionError is a ValueError
            self.close_connection = True
            self._json({"error": str(error)}, 400)

    def _post(self, url: SplitResult) -> None:
        store = self.server.store
        match = RUN_PATH.fullmatch(url.path)
        info = store.info(match[1]) if match else None
        if url.path == "/api/runs":
            self._json({"id": self._upload(parse_qs(url.query))}, 201)
        elif url.path == "/api/exercises":
            self._json({"name": self.server.exercises.save(self._text())}, 201)
        elif url.path == "/api/camera":
            self._camera()
        elif url.path == "/api/score":
            self._score()
        elif match and info and match[2] == "/result":
            self._try(info, store.folder / match[1])
        elif match and info and match[2] == "/truth":
            self._truth(match[1])
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def _truth(self, run_id: str) -> None:
        """Note what really happened in a video: reps done, or seconds held."""
        sent = json.loads(self._text())
        exercise, expected = sent.get("exercise"), sent.get("expected")
        if exercise not in available_exercises():
            raise ValueError(f"Unknown exercise {exercise!r}")
        if isinstance(expected, bool) or not isinstance(expected, int | float) or expected < 0:
            raise ValueError("The true count must be a number, 0 or more")
        truth = {"exercise": exercise, "expected": expected}
        self.server.store.change(run_id, truth=truth, last=None)
        self._json(truth)

    def _camera(self) -> None:
        """Read the camera settings of an exercise text, or put new ones into it."""
        sent = json.loads(self._text())
        text = sent.get("text") if isinstance(sent, dict) else None
        if not isinstance(text, str):
            raise ValueError("Send the exercise file as 'text'")
        if "settings" in sent:
            text = write_camera(text, sent["settings"])
        self._json({"text": text, **read_camera(text)})

    def _score(self) -> None:
        """Score every video, and also with the exercise being edited if one is sent."""
        length = int(self.headers.get("Content-Length", 0))
        edited = load_definition_text(self._text()) if length else None
        store = self.server.store
        rows = score_all(store.folder, store.runs(), edited)
        for row in rows:  # Remembered, to show what a later change did
            if "saved" in row:
                store.change(row["id"], last=row["saved"])
        self._json(rows)

    def _text(self) -> str:
        length = int(self.headers.get("Content-Length", 0))
        if not 0 < length <= MAX_EXERCISE:
            raise DefinitionError("The exercise file is empty or too large")
        return self.rfile.read(length).decode("utf-8")

    def _try(self, info: dict, run_dir: Path) -> None:
        """Run an exercise that is being edited, without saving it."""
        definition = load_definition_text(self._text())
        if info["status"] != "ready":
            self._json({"error": "The video is not ready yet"}, 409)
        else:
            self._json(evaluate(run_dir, definition))

    def _upload(self, query: dict[str, list[str]]) -> str:
        length = int(self.headers.get("Content-Length", 0))
        fps = float(query["fps"][0]) if "fps" in query else None
        if not 0 < length <= MAX_UPLOAD:
            raise ValueError("The video must be between 1 byte and 1 GB")
        if fps is not None and not 1 <= fps <= 240:
            raise ValueError("Frames per second must be from 1 to 240")
        name = query.get("name", ["video.mp4"])[0]
        return self.server.store.add(name, self.rfile, length, fps)


def main() -> None:
    parser = argparse.ArgumentParser(description="Try videos against the exercise rules")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--folder",
        type=Path,
        default=Path.home() / "scardule-tester",
        help="Where uploaded videos are kept (default: ~/scardule-tester)",
    )
    parser.add_argument(
        "--exercise-dir",
        type=Path,
        help="Folder for your own exercise files (default: exercises, inside --folder)",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s")
    store = VideoStore(args.folder)
    exercises = ExerciseFiles(args.exercise_dir or args.folder / "exercises")
    server = LocalServer(store, args.port, exercises)
    print(f"Open http://127.0.0.1:{server.server_port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
