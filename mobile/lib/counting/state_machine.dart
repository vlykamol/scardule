/// Follows a person through the states of an exercise definition. Ports
/// `tracking/state_machine.py`.
///
/// A rep counts only when every state was passed in order, each held for long
/// enough, with good form. Time comes from the pose timestamps, so results do not
/// depend on frame rate. Times are kept in whole microseconds, like Python's
/// `datetime`, so that limits such as "longer than 1.0s" behave the same.
library;

import 'dart:collection';
import 'dart:math' as math;

import 'definition.dart';
import 'pose.dart';

/// Changes are measured from the average of this long in the start state, just
/// before the rep. Longer would include getting into position.
const double _baselineSeconds = 1.0;

/// Measurement name to value, or null if unknown.
typedef Values = Map<String, double?>;

double _secondsBetween(int from, int to) => (to - from) / 1000000;

/// How one trip through the states ended.
class RepResult {
  const RepResult({
    required this.counted,
    required this.seconds,
    required this.durationSeconds,
    required this.depth,
    this.problem = '',
  });

  /// Whether it was a rep.
  final bool counted;

  /// When it ended: the [PoseFrame.seconds] of that frame.
  final double seconds;

  /// Time since leaving the start state.
  final double durationSeconds;

  /// Smallest value of the definition's depth measurement.
  final double depth;

  /// Why it did not count, or what was wrong with the form of a counted rep.
  final String problem;
}

/// What has been seen since leaving the start state.
class _Attempt {
  _Attempt(this.startedAt) : enteredStateAt = startedAt;

  final int startedAt;
  int enteredStateAt;
  double depth = 180.0;
  final Map<String, double> held = {}; // State name to seconds in its pose
  final Map<int, double> badForm = {}; // Form rule index to seconds
  ExerciseState? tooSlow;
  final Set<String> seen = {}; // attempt.during measurements that matched
  bool leftRange = false; // attempt.always was broken
}

/// Moves through an exercise's states, one frame at a time.
class RepStateMachine {
  RepStateMachine(this.definition) {
    reset();
  }

  final ExerciseDefinition definition;

  int? _index; // Position in definition.states; null = not started
  _Attempt? _attempt;
  double _startHeld = 0.0;
  late _Baseline _baseline;
  late _Baseline _newRest;
  int? _lastClear;
  Values _lastValues = const {};

  /// Forgets everything and waits for the start state.
  void reset() {
    _index = null;
    _attempt = null;
    _startHeld = 0.0;
    _baseline = _newBaseline();
    _newRest = _newBaseline();
    _lastClear = null;
    _lastValues = const {};
  }

  /// Measurements with a change limit in the start state must be steady to within
  /// half of it.
  _Baseline _newBaseline() => _Baseline({
    for (final MapEntry(key: name, value: limits)
        in definition.states.first.pose.entries)
      if (limits.usesChange)
        name:
            [
              limits.minChange,
              limits.maxChange,
            ].nonNulls.map((change) => change.abs()).reduce(math.min) /
            2,
  });

  /// Current state, or null while waiting for the start state.
  ExerciseState? get state {
    final index = _index;
    return index == null ? null : definition.states[index];
  }

  /// Whether the person is visible enough to judge this frame.
  bool isClear(PoseFrame pose) =>
      pose.landmarks.isNotEmpty && pose.confidence >= definition.minConfidence;

  /// Processes one frame and returns the rep or failed rep that ended on it, if
  /// any. [values] are the definition's measurements of [pose].
  RepResult? update(PoseFrame pose, Values values) {
    final now = (pose.seconds * 1000000).round();
    var elapsed = 0.0;
    final lastClear = _lastClear;
    if (lastClear != null) {
      elapsed = math.max(0.0, _secondsBetween(lastClear, now));
      if (elapsed > definition.lostSeconds) {
        reset(); // Not clearly visible for too long, so start over
        elapsed = 0.0;
      }
    }
    if (!isClear(pose)) {
      // Keep the state, so a short tracking dropout does not cost a rep
      _lastValues = const {};
      return null;
    }

    // What was seen in the last clear frame lasted until this one
    _addTime(_lastValues, elapsed);
    _lastClear = now;
    _lastValues = values;

    final attempt = _attempt;
    final index = _index;
    if (attempt != null && index != null) {
      return _continueRep(attempt, index, values, now, pose.seconds);
    }
    _waitInStart(values, now);
    return null;
  }

  /// Message of the first form rule broken in the last clear frame, or "".
  String formProblem() => _brokenRule(_lastValues)?.message ?? '';

  /// Handles a frame before a rep: get into the start state, or leave it.
  void _waitInStart(Values values, int now) {
    final start = definition.states[0];
    final first = definition.states[1];
    if (_index == null) {
      if (_canStart(values) && _brokenRule(values, required: true) == null) {
        _index = 0;
        _startHeld = 0.0;
        _baseline = _newBaseline();
        _baseline.add(values, now);
      }
    } else if (_matches(start.pose, values)) {
      _baseline.add(values, now);
    } else if (_matches(first.pose, values)) {
      if (_startHeld < start.minSeconds) {
        _index = null; // Moved before being ready
        return;
      }
      final attempt = _attempt = _Attempt(now);
      _index = 1;
      _observe(attempt, values);
    } else if (_canStart(values)) {
      _baseline.add(values, now); // Shifting a little, but no rep has begun
    }
  }

  /// Handles a frame during a rep. Moves on by at most one state per frame.
  RepResult? _continueRep(
    _Attempt attempt,
    int index,
    Values values,
    int now,
    double seconds,
  ) {
    final states = definition.states;
    final state = states[index];
    final nextIndex = (index + 1) % states.length;
    _observe(attempt, values);
    if (_hasSettledElsewhere(values, now)) return null;

    final inState = _secondsBetween(attempt.enteredStateAt, now);
    if (state.maxSeconds != null && inState > state.maxSeconds!) {
      attempt.tooSlow ??= state;
    }

    final atStart = _matches(states[0].pose, values);
    final String problem;
    // A state cannot be left early, so one misread frame does not skip past it
    if ((attempt.held[state.name] ?? 0.0) < state.minSeconds) {
      if (!atStart) return null;
      problem = state.missed.isNotEmpty
          ? state.missed
          : 'hold ${state.name} for ${_formatG(state.minSeconds)}s';
    } else if (nextIndex == 0 || !_matches(states[nextIndex].pose, values)) {
      if (!atStart) return null;
      problem = nextIndex == 0 ? '' : _notReached(states[nextIndex]);
    } else {
      _index = nextIndex;
      attempt.enteredStateAt = now;
      return null;
    }
    _index = 0;
    return _finish(attempt, problem, values, now, seconds);
  }

  /// Notices someone who only moved to a new resting position, and rests there
  /// instead. Without this, a start state with a change limit could never be
  /// reached again.
  bool _hasSettledElsewhere(Values values, int now) {
    if (!_canStart(values) || _matches(definition.states[0].pose, values)) {
      _newRest = _newBaseline();
      return false;
    }
    _newRest.add(values, now);
    if (!_newRest.isKnownSteady) return false;
    _attempt = null;
    _startHeld = _baselineSeconds;
    _baseline = _newRest;
    _newRest = _newBaseline();
    _index = 0;
    return true;
  }

  static String _notReached(ExerciseState state) =>
      state.missed.isNotEmpty ? state.missed : '${state.name} not reached';

  /// Ends the rep at the start state and decides whether it counts. [problem]
  /// says which state was missed, or is "" if all were passed.
  RepResult? _finish(
    _Attempt attempt,
    String problem,
    Values values,
    int now,
    double seconds,
  ) {
    _attempt = null;
    _startHeld = 0.0;
    _baseline.restart();
    _baseline.add(values, now);
    final duration = _secondsBetween(attempt.startedAt, now);

    final broken = [
      for (final (index, rule) in definition.form.indexed)
        if ((attempt.badForm[index] ?? 0.0) > rule.graceSeconds) rule,
    ];
    final badForm =
        broken.where((rule) => rule.required).firstOrNull?.message ?? '';
    final tooSlow = attempt.tooSlow == null
        ? ''
        : '${attempt.tooSlow!.name} took too long';
    final reason = badForm.isNotEmpty
        ? badForm
        : (problem.isNotEmpty ? problem : tooSlow);
    if (reason.isNotEmpty) {
      final tried = definition.attemptDuring.keys.every(attempt.seen.contains);
      if (!tried || attempt.leftRange) {
        _index =
            null; // Still getting into position, so look for the start again
        return null;
      }
    } else if (duration < definition.minRepSeconds) {
      _index = null; // Too quick to be a rep
      return null;
    }

    return RepResult(
      counted: reason.isEmpty,
      seconds: seconds,
      durationSeconds: duration,
      depth: attempt.depth,
      problem: reason.isNotEmpty ? reason : (broken.firstOrNull?.message ?? ''),
    );
  }

  /// Credits time to the current state's pose and to any broken form rules.
  void _addTime(Values values, double seconds) {
    final state = this.state;
    if (state == null || seconds <= 0.0) return;
    final attempt = _attempt;
    if (attempt == null) {
      if (_canStart(values)) _startHeld += seconds;
      return;
    }
    if (_matches(state.pose, values)) {
      attempt.held[state.name] = (attempt.held[state.name] ?? 0.0) + seconds;
    }
    for (final (index, rule) in definition.form.indexed) {
      if (_outside(rule.pose, values)) {
        attempt.badForm[index] = (attempt.badForm[index] ?? 0.0) + seconds;
      }
    }
  }

  /// Notes the depth, and whether this looks like a real attempt.
  void _observe(_Attempt attempt, Values values) {
    final depth = values[definition.depth];
    if (depth != null) attempt.depth = math.min(attempt.depth, depth);
    for (final MapEntry(key: name, value: limits)
        in definition.attemptDuring.entries) {
      if (_matches({name: limits}, values)) attempt.seen.add(name);
    }
    if (_outside(definition.attemptAlways, values)) attempt.leftRange = true;
  }

  /// Whether this is the start pose. Changes are ignored: this pose is what they
  /// compare to.
  bool _canStart(Values values) {
    for (final MapEntry(key: name, value: limits)
        in definition.states[0].pose.entries) {
      final value = values[name];
      if (value == null || !limits.inRange(value)) return false;
    }
    return true;
  }

  /// Whether every limit is met. An unknown measurement does not match.
  bool _matches(Pose pose, Values values) {
    for (final MapEntry(key: name, value: limits) in pose.entries) {
      final value = values[name];
      if (value == null || !limits.allows(value, _baseline.get(name))) {
        return false;
      }
    }
    return true;
  }

  /// Whether any limit is clearly broken. An unknown measurement is not.
  bool _outside(Pose pose, Values values) {
    for (final MapEntry(key: name, value: limits) in pose.entries) {
      final value = values[name];
      if (value == null) continue;
      final baseline = _baseline.get(name);
      if (limits.usesChange && baseline == null) continue;
      if (!limits.allows(value, baseline)) return true;
    }
    return false;
  }

  FormRule? _brokenRule(Values values, {bool required = false}) {
    for (final rule in definition.form) {
      if ((rule.required || !required) && _outside(rule.pose, values)) {
        return rule;
      }
    }
    return null;
  }
}

/// What each measurement reads while resting in the start state.
///
/// This is the average of the last moments. If [_steadyWithin] names
/// measurements, it only follows while those readings stay that close together,
/// so a slow start of a rep does not pull the resting values along with it.
class _Baseline {
  _Baseline(this._steadyWithin);

  final Map<String, double> _steadyWithin;
  Values _steady = {};
  final Queue<(int, Values)> _recent = Queue();

  /// Whether a steady resting position was seen.
  bool get isKnownSteady => _steady.isNotEmpty;

  /// Forgets the last moments after a rep, but keeps the steady resting values.
  void restart() => _recent.clear();

  void add(Values values, int now) {
    _recent.add((now, values));
    var full = false;
    while (_secondsBetween(_recent.first.$1, now) > _baselineSeconds) {
      _recent.removeFirst();
      full = true;
    }
    if (full && _steadyWithin.isNotEmpty && _isSteady()) {
      _steady = {for (final name in values.keys) name: ?_average(name)};
    }
  }

  double? get(String name) => _steady[name] ?? _average(name);

  bool _isSteady() {
    for (final MapEntry(key: name, value: room) in _steadyWithin.entries) {
      final known = _known(name);
      if (known.isEmpty ||
          known.reduce(math.max) - known.reduce(math.min) > room) {
        return false;
      }
    }
    return true;
  }

  double? _average(String name) {
    var sum = 0.0;
    var count = 0;
    for (final (_, values) in _recent) {
      final value = values[name];
      if (value != null) {
        sum += value;
        count++;
      }
    }
    return count == 0 ? null : sum / count;
  }

  List<double> _known(String name) => [
    for (final (_, values) in _recent) ?values[name],
  ];
}

/// Python's `format(value, 'g')`, used in the "hold ... for 0.2s" message.
String _formatG(double value) {
  if (value == 0) return '0';
  String trim(String digits) => digits.contains('.')
      ? digits.replaceFirst(RegExp(r'\.?0+$'), '')
      : digits;
  final parts = value.toStringAsExponential(5).split('e');
  final exponent = int.parse(parts[1]);
  if (exponent < -4 || exponent >= 6) {
    final sign = exponent < 0 ? '-' : '+';
    return '${trim(parts[0])}e$sign${'${exponent.abs()}'.padLeft(2, '0')}';
  }
  return trim(value.toStringAsFixed(5 - exponent));
}
