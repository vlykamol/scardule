"""Unit tests for calorie estimation."""

import pytest
from activity_intelligence.metrics.calories import estimate_calories


class TestEstimateCalories:
    """Test MET-based calorie estimation."""

    def test_basic_calculation(self):
        """Test basic calorie calculation."""
        # 70 kg, 1 hour, 8 METs = 560 kcal
        calories = estimate_calories(weight_kg=70.0, duration_seconds=3600.0, met_value=8.0)
        assert abs(calories - 560.0) < 0.1

    def test_zero_duration(self):
        """Test with zero duration."""
        calories = estimate_calories(weight_kg=70.0, duration_seconds=0.0)
        assert calories == 0.0

    def test_light_activity(self):
        """Test with light activity (low MET value)."""
        # 70 kg, 30 min (1800s), 3 METs
        # Formula: 3 × 70 × (1800/3600) = 3 × 70 × 0.5 = 105 kcal
        calories = estimate_calories(
            weight_kg=70.0, duration_seconds=1800.0, met_value=3.0
        )
        assert abs(calories - 105.0) < 0.1

    def test_heavy_activity(self):
        """Test with heavy activity (high MET value)."""
        # 80 kg, 20 min (1200s), 10 METs
        # Formula: 10 × 80 × (1200/3600) = 10 × 80 × 0.333... = 266.67 kcal
        calories = estimate_calories(
            weight_kg=80.0, duration_seconds=1200.0, met_value=10.0
        )
        assert abs(calories - 266.67) < 0.1

    def test_pushup_typical_session(self):
        """Test typical push-up session."""
        # 70 kg, 50 reps × 3 sec = 150 sec, 8 METs
        calories = estimate_calories(
            weight_kg=70.0, duration_seconds=150.0, met_value=8.0
        )
        assert abs(calories - 23.33) < 0.1

    def test_invalid_weight(self):
        """Test with invalid weight."""
        with pytest.raises(ValueError):
            estimate_calories(weight_kg=0.0, duration_seconds=100.0)

        with pytest.raises(ValueError):
            estimate_calories(weight_kg=-50.0, duration_seconds=100.0)

    def test_invalid_duration(self):
        """Test with invalid duration."""
        with pytest.raises(ValueError):
            estimate_calories(weight_kg=70.0, duration_seconds=-100.0)

    def test_different_weights(self):
        """Test that heavier people burn more calories."""
        light_person = estimate_calories(50.0, 1800.0, 8.0)
        heavy_person = estimate_calories(100.0, 1800.0, 8.0)
        
        assert heavy_person == 2 * light_person
