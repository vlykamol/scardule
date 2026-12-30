"""OpenCV-based overlay rendering for real-time feedback.

Renders rep count, posture feedback, FPS, and joint positions.
Does not contain business logic—only rendering of pre-computed values.
"""

from datetime import datetime

import cv2
import numpy as np

from ..core.types import PoseResult, TrackingState

# Colors (BGR for OpenCV)
COLOR_TEXT = (255, 255, 255)  # White
COLOR_REP_COUNT = (0, 255, 0)  # Green
COLOR_FEEDBACK_GOOD = (0, 255, 0)  # Green
COLOR_FEEDBACK_BAD = (0, 0, 255)  # Red
COLOR_JOINT = (0, 255, 255)  # Cyan
COLOR_CONNECTION = (255, 0, 0)  # Blue

# Skeleton connections (joint pairs to draw)
SKELETON_CONNECTIONS = [
    ("left_shoulder", "left_elbow"),
    ("left_elbow", "left_wrist"),
    ("right_shoulder", "right_elbow"),
    ("right_elbow", "right_wrist"),
    ("left_shoulder", "left_hip"),
    ("right_shoulder", "right_hip"),
    ("left_hip", "left_knee"),
    ("right_hip", "right_knee"),
    ("left_knee", "left_ankle"),
    ("right_knee", "right_ankle"),
]

FONT = cv2.FONT_HERSHEY_SIMPLEX
FONT_SCALE = 0.6
THICKNESS = 2


class OverlayRenderer:
    """Renders visual feedback on video frames."""

    def __init__(self, draw_skeleton: bool = True):
        """Initialize overlay renderer.

        Args:
            draw_skeleton: Whether to draw pose skeleton.
        """
        self.draw_skeleton = draw_skeleton
        self._fps_buffer: list[float] = []
        self._last_frame_time: datetime | None = None

    def render(
        self,
        frame: np.ndarray,
        pose_result: PoseResult,
        rep_count: int,
        feedback: str,
        state: TrackingState | str,
        *,
        exercise_name: str = "Push-up",
        progress_label: str | None = None,
        is_error: bool | None = None,
        secondary_text: str = "",
    ) -> np.ndarray:
        """Render overlay on frame.

        Args:
            frame: BGR frame from OpenCV.
            pose_result: Pose estimation result.
            rep_count: Current rep count (used when progress_label is None).
            feedback: Feedback message (from tracking module).
            state: Current state (TrackingState enum or string).
            exercise_name: Display name of the active exercise.
            progress_label: Optional formatted progress string (e.g. "Hold: 12.3s").
            is_error: Optional explicit error flag controlling feedback color.
            secondary_text: Optional extra line of live info (e.g. best hold).

        Returns:
            Frame with overlay rendered.
        """
        frame_copy = frame.copy()
        height, width = frame_copy.shape[:2]

        # Draw pose skeleton
        if self.draw_skeleton and pose_result.landmarks:
            frame_copy = self._draw_skeleton(frame_copy, pose_result, width, height)

        state_label = state.value if isinstance(state, TrackingState) else state
        has_error = is_error if is_error is not None else (state == TrackingState.POSTURE_ERROR)

        # Draw exercise name (top-left, small header)
        cv2.putText(
            frame_copy,
            exercise_name,
            (20, 25),
            FONT,
            FONT_SCALE,
            COLOR_TEXT,
            THICKNESS,
        )

        # Draw progress readout (top-left, large)
        primary_text = progress_label if progress_label is not None else f"Reps: {rep_count}"
        cv2.putText(
            frame_copy,
            primary_text,
            (20, 70),
            FONT,
            1.4,
            COLOR_REP_COUNT,
            3,
        )

        # Draw feedback (below progress readout)
        feedback_color = COLOR_FEEDBACK_BAD if has_error else COLOR_FEEDBACK_GOOD
        cv2.putText(
            frame_copy,
            feedback,
            (20, 110),
            FONT,
            FONT_SCALE,
            feedback_color,
            THICKNESS,
        )

        # Draw state (top-right)
        state_text = f"State: {state_label}"
        text_size = cv2.getTextSize(state_text, FONT, FONT_SCALE, THICKNESS)[0]
        cv2.putText(
            frame_copy,
            state_text,
            (width - text_size[0] - 20, 60),
            FONT,
            FONT_SCALE,
            COLOR_TEXT,
            THICKNESS,
        )

        # Draw FPS (bottom-right)
        fps_text = self._get_fps_text()
        fps_size = cv2.getTextSize(fps_text, FONT, FONT_SCALE, THICKNESS)[0]
        cv2.putText(
            frame_copy,
            fps_text,
            (width - fps_size[0] - 20, height - 20),
            FONT,
            FONT_SCALE,
            COLOR_TEXT,
            THICKNESS,
        )

        # Draw pose confidence (top-left, below feedback)
        conf_text = f"Confidence: {pose_result.confidence:.2f}"
        cv2.putText(
            frame_copy,
            conf_text,
            (20, 145),
            FONT,
            0.5,
            COLOR_TEXT,
            1,
        )

        if secondary_text:
            cv2.putText(
                frame_copy,
                secondary_text,
                (20, 175),
                FONT,
                FONT_SCALE,
                COLOR_TEXT,
                THICKNESS,
            )

        return frame_copy

    def _draw_skeleton(
        self,
        frame: np.ndarray,
        pose_result: PoseResult,
        width: int,
        height: int,
    ) -> np.ndarray:
        """Draw pose skeleton on frame.

        Args:
            frame: Frame to draw on.
            pose_result: Pose result with landmarks.
            width: Frame width.
            height: Frame height.

        Returns:
            Frame with skeleton drawn.
        """
        # Draw connections
        for joint_a, joint_b in SKELETON_CONNECTIONS:
            if joint_a not in pose_result.landmarks or joint_b not in pose_result.landmarks:
                continue

            landmark_a = pose_result.landmarks[joint_a]
            landmark_b = pose_result.landmarks[joint_b]

            # Skip if confidence is too low
            if landmark_a.confidence < 0.3 or landmark_b.confidence < 0.3:
                continue

            pt_a = (int(landmark_a.x * width), int(landmark_a.y * height))
            pt_b = (int(landmark_b.x * width), int(landmark_b.y * height))

            cv2.line(frame, pt_a, pt_b, COLOR_CONNECTION, 2)

        # Draw joints
        for landmark in pose_result.landmarks.values():
            if landmark.confidence < 0.3:
                continue

            pt = (int(landmark.x * width), int(landmark.y * height))
            cv2.circle(frame, pt, 4, COLOR_JOINT, -1)

        return frame

    def _get_fps_text(self) -> str:
        """Compute and return FPS text.

        Returns:
            FPS text string.
        """
        now = datetime.now()

        if self._last_frame_time:
            delta = (now - self._last_frame_time).total_seconds()
            if delta > 0:
                self._fps_buffer.append(1.0 / delta)
                # Keep last 30 frames for averaging
                if len(self._fps_buffer) > 30:
                    self._fps_buffer.pop(0)

        self._last_frame_time = now

        if self._fps_buffer:
            avg_fps = sum(self._fps_buffer) / len(self._fps_buffer)
            return f"FPS: {avg_fps:.1f}"
        else:
            return "FPS: --"
