"""Command-line interface for Activity Intelligence."""

import argparse
import logging
import sys

from ..core.types import ExerciseKind
from ..exercises import available_exercises
from .camera_loop import CameraLoop

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def format_session_summary(summary: dict) -> str:
    """Format a rep-based or hold-based session summary for terminal output."""
    lines = [
        "=" * 60,
        "SESSION SUMMARY",
        "=" * 60,
        f"Exercise:               {summary.get('display_name', summary.get('exercise', 'Push-up'))}",
        f"Session ID:             {summary.get('session_id', 'N/A')}",
    ]
    if summary.get("kind") == ExerciseKind.HOLD.value:
        lines.extend(
            [
                f"Total Holds:            {summary.get('total_holds', 0)}",
                f"Total Hold Time:        {summary.get('total_duration_seconds', 0.0):.2f} seconds",
                f"Best Hold:              {summary.get('best_hold_seconds', 0.0):.2f} seconds",
            ]
        )
        if "left_total_seconds" in summary or "right_total_seconds" in summary:
            lines.extend(
                [
                    f"Left Best / Total:      {summary.get('left_best_seconds', 0.0):.2f}s / {summary.get('left_total_seconds', 0.0):.2f}s",
                    f"Right Best / Total:     {summary.get('right_best_seconds', 0.0):.2f}s / {summary.get('right_total_seconds', 0.0):.2f}s",
                    f"Side Difference:        {summary.get('side_difference_seconds', 0.0):.2f} seconds",
                ]
            )
    else:
        lines.extend(
            [
                f"Total Reps:             {summary.get('total_reps', 0)}",
                f"Valid Reps:             {summary.get('valid_reps', 0)}",
                f"Total Duration:         {summary.get('total_duration_seconds', 0.0):.2f} seconds",
                f"Average Rep Duration:   {summary.get('average_rep_duration', 0.0):.2f} seconds",
            ]
        )
    lines.extend(
        [
            f"Estimated Calories:     {summary.get('estimated_calories', 0.0):.2f} kcal",
            "=" * 60,
        ]
    )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    choices = available_exercises()
    parser = argparse.ArgumentParser(
        description="Activity Intelligence - Camera-based exercise tracking",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--camera",
        action="store_true",
        help="Run camera-based tracking",
    )
    parser.add_argument(
        "--exercise",
        type=str,
        default="push-up",
        choices=choices,
        help=f"Exercise to track (default: push-up; choices: {', '.join(choices)})",
    )
    parser.add_argument(
        "--camera-index",
        type=int,
        default=0,
        help="Camera device index (default: 0)",
    )
    parser.add_argument(
        "--weight",
        type=float,
        default=70.0,
        help="User weight in kg (default: 70.0)",
    )
    parser.add_argument(
        "--db",
        type=str,
        default="activity_intelligence.db",
        help="Path to SQLite database (default: activity_intelligence.db)",
    )
    parser.add_argument(
        "--fps",
        type=int,
        default=30,
        help="Target FPS (default: 30)",
    )
    parser.add_argument(
        "--max-frames",
        type=int,
        default=0,
        help="Maximum frames to process (0 = unlimited, default: 0)",
    )
    parser.add_argument(
        "--record",
        metavar="DIR",
        help="Save the raw camera video (no audio) in this folder (default: off)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose (DEBUG) logging",
    )
    return parser


def main():
    """Main CLI entry point."""
    parser = build_parser()
    args = parser.parse_args()

    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logger.debug("Verbose logging enabled")

    if args.camera:
        logger.info("Starting camera-based tracking")
        logger.info(
            f"Configuration: exercise={args.exercise}, weight={args.weight}kg, "
            f"camera={args.camera_index}"
        )

        camera_loop = CameraLoop(
            camera_index=args.camera_index,
            user_weight_kg=args.weight,
            db_path=args.db,
            target_fps=args.fps,
            record_dir=args.record,
            exercise_name=args.exercise,
        )

        try:
            summary = camera_loop.run(max_frames=args.max_frames)
            print("\n" + format_session_summary(summary) + "\n")
        finally:
            camera_loop.close()

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
