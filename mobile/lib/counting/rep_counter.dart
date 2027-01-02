/// Counts reps of one exercise and says what to show. Ports
/// `exercises/state_exercise.py`.
library;

import 'dart:collection';

import 'definition.dart';
import 'exercise_counter.dart';
import 'pose.dart';
import 'state_machine.dart';

const String _stateNotStarted = 'get ready';
const String _notVisible =
    'Low pose confidence: move closer or adjust lighting';

/// Tracks any exercise described by an [ExerciseDefinition].
class RepCounter implements ExerciseCounter {
  RepCounter(this.definition) : _machine = RepStateMachine(definition) {
    if (definition.kind != 'reps') {
      throw ArgumentError.value(definition.name, 'definition', 'not for reps');
    }
    reset();
  }

  @override
  final ExerciseDefinition definition;
  final RepStateMachine _machine;

  int _reps = 0;
  int _missed = 0;
  int _good = 0; // Counted reps with nothing wrong
  double _activeSeconds = 0.0;
  String _tip = '';
  final Map<String, int> _missedReasons = {};
  String _feedback = '';
  Values _values = {};

  /// Processes one frame and returns the rep or missed rep that ended on it, if
  /// any.
  @override
  RepResult? update(PoseFrame frame) {
    _values = {
      for (final MapEntry(key: name, value: measurement)
          in definition.measurements.entries)
        name: frame.landmarks.isEmpty ? null : measurement.measure(frame),
    };
    final result = _machine.update(frame, _values);
    if (result != null) {
      _tip = result.counted ? '' : result.problem;
      if (result.counted) {
        _reps++;
        if (result.problem.isEmpty) _good++;
        _activeSeconds += result.durationSeconds;
      } else {
        _missed++;
        _missedReasons.update(result.problem, (n) => n + 1, ifAbsent: () => 1);
      }
    }

    final state = _machine.state;
    final problem = _machine.isClear(frame)
        ? _machine.formProblem()
        : _notVisible;
    final start = definition.states.first;
    if (result != null && result.counted) {
      _feedback = 'Rep #$_reps complete!';
    } else if (problem.isNotEmpty) {
      _feedback = problem;
    } else if (state == null) {
      _feedback = start.hint.isNotEmpty
          ? start.hint
          : 'Get into the ${start.name} position';
    } else {
      _feedback = state.hint.isNotEmpty
          ? state.hint
          : 'Reps: $_reps | ${state.name}';
    }
    return result;
  }

  /// Reps counted.
  int get reps => _reps;

  /// Attempts that did not count.
  int get missed => _missed;

  /// How often each reason made an attempt not count.
  Map<String, int> get missedReasons => UnmodifiableMapView(_missedReasons);

  /// Why the last attempt was missed; "" if it counted.
  String get tip => _tip;

  /// Reps in good form out of all attempts.
  @override
  int? get doneRightPercent => donePercent(_good, _reps + _missed - _good);

  @override
  double get activeSeconds => _activeSeconds;

  /// Nothing to close: only whole reps count.
  @override
  void finish() {}

  /// Current state, or "get ready" while waiting for the start state.
  @override
  String get stateName => _machine.state?.name ?? _stateNotStarted;

  /// Guidance for the last frame; "" before the first one.
  @override
  String get feedback => _feedback;

  /// The last frame's measurements by name; null where unknown.
  @override
  Map<String, double?> get values => UnmodifiableMapView(_values);

  /// Starts a new set.
  @override
  void reset() {
    _machine.reset();
    _reps = 0;
    _missed = 0;
    _good = 0;
    _activeSeconds = 0.0;
    _tip = '';
    _missedReasons.clear();
    _feedback = '';
    _values = {for (final name in definition.measurements.keys) name: null};
  }
}
