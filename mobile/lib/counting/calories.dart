/// Calorie estimate from MET values. Ports `metrics/calories.py`.
library;

import 'definition.dart';

/// Kilocalories: METs x body weight in kg x hours of [activeSeconds].
///
/// A rough figure; the real number depends on age, fitness and effort.
double calories(
  ExerciseDefinition definition,
  double activeSeconds,
  double weightKg,
) {
  if (!(weightKg > 0)) {
    throw ArgumentError.value(weightKg, 'weightKg', 'must be above 0');
  }
  if (!(activeSeconds >= 0)) {
    throw ArgumentError.value(activeSeconds, 'activeSeconds', 'is negative');
  }
  return definition.met * weightKg * (activeSeconds / 3600.0);
}
