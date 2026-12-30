"""Command-line interface for Activity Intelligence."""

import argparse
import logging
import sys

from .camera_loop import CameraLoop

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        description="Activity Intelligence - Camera-based push-up tracking",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "--camera",
        action="store_true",
        help="Run camera-based tracking",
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

    args = parser.parse_args()

    # Set logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
        logger.debug("Verbose logging enabled")

    if args.camera:
        logger.info("Starting camera-based tracking")
        logger.info(f"Configuration: weight={args.weight}kg, camera={args.camera_index}")

        camera_loop = CameraLoop(
            camera_index=args.camera_index,
            user_weight_kg=args.weight,
            db_path=args.db,
            target_fps=args.fps,
            record_dir=args.record,
        )

        try:
            summary = camera_loop.run(max_frames=args.max_frames)

            # Print summary
            print("\n" + "=" * 60)
            print("SESSION SUMMARY")
            print("=" * 60)
            print(f"Session ID:              {summary.get('session_id', 'N/A')}")
            print(f"Total Reps:             {summary.get('total_reps', 0)}")
            print(f"Valid Reps:             {summary.get('valid_reps', 0)}")
            print(
                f"Total Duration:         {summary.get('total_duration_seconds', 0.0):.2f} seconds"
            )
            print(f"Average Rep Duration:   {summary.get('average_rep_duration', 0.0):.2f} seconds")
            print(f"Estimated Calories:     {summary.get('estimated_calories', 0.0):.2f} kcal")
            print("=" * 60 + "\n")

        finally:
            camera_loop.close()

    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
