"""Calorie estimation for push-up training sessions.

Uses MET (Metabolic Equivalent of Task) values to estimate energy expenditure.

Assumptions:
    - Push-ups are classified as moderate intensity: ~8 METs
    - MET formula: Calories = METs × weight_kg × duration_hours
    - This is an approximation; actual calorie burn varies by individual factors
      (age, fitness level, effort intensity, etc.)
"""

import logging

logger = logging.getLogger(__name__)

# MET value for push-ups (moderate intensity)
# Source: https://health.gov/sites/default/files/2019-09/paguide508.pdf
PUSHUP_MET = 8.0

# 2024 Adult Compendium of Physical Activities: light effort calisthenics (plank) = 2.8 METs
# (Issue #4 started at 3.8 for moderate calisthenics; confirmed as 2.8 for plank specifically.)
PLANK_MET = 2.8
SIDE_PLANK_MET = PLANK_MET


def estimate_calories(
    weight_kg: float,
    duration_seconds: float,
    met_value: float = PUSHUP_MET,
) -> float:
    """Estimate calories burned during push-up session.

    Formula: Calories = METs × weight_kg × duration_hours

    Args:
        weight_kg: User body weight in kilograms.
        duration_seconds: Total session duration in seconds.
        met_value: MET value for activity (default: 8.0 for push-ups).

    Returns:
        Estimated calories burned (kcal).

    Raises:
        ValueError: If weight_kg <= 0 or duration_seconds < 0.
    """
    if weight_kg <= 0:
        raise ValueError(f"weight_kg must be > 0, got {weight_kg}")
    if duration_seconds < 0:
        raise ValueError(f"duration_seconds must be >= 0, got {duration_seconds}")

    duration_hours = duration_seconds / 3600.0
    calories = met_value * weight_kg * duration_hours

    logger.debug(
        f"Calorie estimate: {calories:.2f} kcal "
        f"({met_value} METs × {weight_kg} kg × {duration_hours:.4f} h)"
    )

    return calories


def estimate_calories_from_rep_events(
    weight_kg: float,
    rep_events: list,
    met_value: float = PUSHUP_MET,
) -> float:
    """Estimate total calories from a list of RepEvent objects.

    Args:
        weight_kg: User body weight in kilograms.
        rep_events: List of RepEvent objects with duration_seconds.
        met_value: MET value for activity (default: 8.0 for push-ups).

    Returns:
        Total estimated calories burned (kcal).
    """
    total_duration = sum(event.duration_seconds for event in rep_events)
    return estimate_calories(weight_kg, total_duration, met_value)
