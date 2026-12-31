"""Compare what the rules count on each video with what really happened."""

from pathlib import Path
from typing import Any

from ..tracking.definition import AnyDefinition, HoldDefinition
from .analyze import evaluate

HOLD_TOLERANCE = 1.0  # Seconds a hold may differ from a stopwatch and still match


def score(run_dir: Path, exercise: str | AnyDefinition) -> dict[str, Any]:
    """Reps counted, or seconds held, when `exercise` is applied to a video."""
    summary = evaluate(run_dir, exercise)["summary"]
    if "total_holds" in summary:
        return {"got": round(summary["total_duration_seconds"], 1), "hold": True}
    return {"got": summary["total_reps"], "hold": False}


def matches(expected: float, got: float, hold: bool) -> bool:
    return abs(got - expected) <= (HOLD_TOLERANCE if hold else 0)


def score_all(
    folder: Path, runs: list[dict], edited: AnyDefinition | None = None
) -> list[dict[str, Any]]:
    """One row for every video with a true count.

    With `edited`, the videos of the exercise with that name are also scored with it.
    """
    rows = []
    for run in runs:
        truth = run.get("truth")
        if run["status"] != "ready" or not truth:
            continue
        row = {"id": run["id"], "name": run["name"], **truth, "before": run.get("last")}
        try:
            saved = score(folder / run["id"], truth["exercise"])
        except ValueError as error:  # The exercise no longer exists
            rows.append({**row, "error": str(error)})
            continue
        row.update(saved=saved["got"], ok=matches(truth["expected"], saved["got"], saved["hold"]))
        if edited is not None and edited.name == truth["exercise"]:
            if isinstance(edited, HoldDefinition) == saved["hold"]:
                yours = score(folder / run["id"], edited)["got"]
                row.update(yours=yours, yours_ok=matches(truth["expected"], yours, saved["hold"]))
        rows.append(row)
    return rows
