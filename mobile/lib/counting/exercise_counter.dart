/// What every kind of exercise offers while it is tracked. Ports
/// `exercises/base.py`.
library;

import 'definition.dart';
import 'hold_counter.dart';
import 'pose.dart';
import 'rep_counter.dart';

/// Tracks one exercise: a [RepCounter] or a [HoldCounter].
abstract class ExerciseCounter {
  /// The counter for this kind of exercise.
  factory ExerciseCounter(ExerciseDefinition definition) =>
      definition.kind == 'hold'
      ? HoldCounter(definition)
      : RepCounter(definition);

  ExerciseDefinition get definition;

  /// Processes one camera frame.
  void update(PoseFrame frame);

  /// Ends the set: a hold still running is saved. Call it before reading the
  /// final results.
  void finish();

  /// Starts a new set.
  void reset();

  /// Guidance for the last frame; "" before the first one.
  String get feedback;

  String get stateName;

  /// The last frame's measurements by name; null where unknown.
  Map<String, double?> get values;

  /// Share of the exercise done right, or null if there was nothing to judge.
  int? get doneRightPercent;

  /// Time spent exercising, for the calorie estimate: the length of the counted
  /// reps, or of the holds.
  double get activeSeconds;
}

/// Rounded down, so 100 always means nothing was missed.
int? donePercent(num good, num missed) {
  final total = good + missed;
  return total > 0 ? (100 * good / total).truncate() : null;
}
