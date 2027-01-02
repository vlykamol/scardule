/// Times a hold and says what to show. Ports `exercises/hold_exercise.py`.
library;

import 'dart:collection';

import 'definition.dart';
import 'exercise_counter.dart';
import 'hold_timer.dart';
import 'measurements.dart';
import 'pose.dart';

const String _notVisible = 'Low pose confidence—keep head to ankles visible';

/// A new side must be seen this long to start a new hold, because MediaPipe can
/// briefly swap left and right.
const double _sideSwitchSeconds = 1.0;

const List<String> _sides = ['left', 'right'];

/// Tracks any timed hold described by an [ExerciseDefinition].
class HoldCounter implements ExerciseCounter {
  HoldCounter(this.definition)
    : _hold =
          definition.hold ??
          (throw ArgumentError.value(
            definition.name,
            'definition',
            'not a hold',
          )),
      _timer = HoldTimer(
        startDelaySeconds: definition.hold!.minSeconds,
        graceSeconds: definition.hold!.graceSeconds,
        endTimeoutSeconds: definition.hold!.endSeconds,
      ) {
    reset();
  }

  @override
  final ExerciseDefinition definition;
  final HoldSettings _hold;
  final HoldTimer _timer;

  int? _last; // Time of the last frame
  // Set while the timed side and the side seen in the picture differ
  int? _otherSideSince, _otherSideSeen;
  String _feedback = '';
  Map<String, double?> _values = {};

  @override
  void update(PoseFrame frame) {
    final now = (frame.seconds * 1000000).round();
    _last = now;
    _values = {
      for (final MapEntry(key: name, value: measurement)
          in definition.measurements.entries)
        name: frame.landmarks.isEmpty ? null : measurement.measure(frame),
    };

    var (valid, feedback) = _checkForm(frame);
    String? side;
    if (_hold.perSide) {
      side = lowerSide(frame, definition.minConfidence);
      if (side == null) (valid, feedback) = (false, _notVisible);
    }
    _updateTimer(now, valid, side, formVisible: feedback != _notVisible);

    if (_timer.state == HoldState.confirming && valid) {
      final active = _timer.activeSide;
      feedback = active != null
          ? 'Starting $active side hold...'
          : 'Starting hold...';
    } else if (_timer.state == HoldState.idle && valid) {
      feedback = _hold.startHint;
    }
    _feedback = feedback;
  }

  /// Checks every hold rule in order.
  (bool, String) _checkForm(PoseFrame frame) {
    if (frame.confidence < definition.minConfidence ||
        frame.landmarks.isEmpty) {
      return (false, _notVisible);
    }
    for (final rule in _hold.rules) {
      var applies = true;
      for (final MapEntry(key: name, value: limits) in rule.when.entries) {
        final value = _values[name];
        if (value == null) return (false, _notVisible);
        if (!limits.allows(value, null)) {
          applies = false;
          break;
        }
      }
      if (!applies) continue;
      for (final MapEntry(key: name, value: limits) in rule.pose.entries) {
        final value = _values[name];
        if (value == null) return (false, _notVisible);
        if (!limits.allows(value, null)) return (false, rule.message);
      }
    }
    return (true, _hold.hint);
  }

  /// Advances the timer, starting a new hold when the person changes side.
  void _updateTimer(
    int now,
    bool valid,
    String? side, {
    required bool formVisible,
  }) {
    final active = _timer.activeSide;
    if (!valid || active == null || side == active) {
      final seen = _otherSideSeen;
      if (side != active &&
          seen != null &&
          secondsBetween(seen, now) < _hold.graceSeconds) {
        return; // Flicker on the new side must not restart the wait
      }
      _otherSideSince = _otherSideSeen = null;
      _timer.update(now, valid, side: side, formVisible: formVisible);
      return;
    }

    _otherSideSeen = now;
    final since = _otherSideSince ??= now;
    if (secondsBetween(since, now) < _sideSwitchSeconds) return;

    // The new side is real, so its time counts from when it was first seen
    _otherSideSince = _otherSideSeen = null;
    _timer.finishAt(since);
    _timer.update(since, true, side: side);
    _timer.update(now, true, side: side);
  }

  @override
  void finish() {
    final end = _otherSideSince ?? _last;
    end == null ? _timer.finish() : _timer.finishAt(end);
  }

  @override
  void reset() {
    _timer.reset();
    _last = null;
    _otherSideSince = _otherSideSeen = null;
    _feedback = '';
    _values = {for (final name in definition.measurements.keys) name: null};
  }

  @override
  String get feedback => _feedback;

  /// 'idle', 'confirming', 'holding' or 'paused'.
  @override
  String get stateName => _timer.state.name;

  @override
  Map<String, double?> get values => UnmodifiableMapView(_values);

  /// Length of the running hold; 0 when none is.
  double get currentSeconds {
    final last = _last;
    return last == null ? 0.0 : _timer.currentElapsed(last);
  }

  double get _completedSeconds =>
      _timer.holds.fold(0.0, (sum, hold) => sum + hold.seconds);

  /// All holds of this set, the running one included.
  double get totalSeconds => _completedSeconds + currentSeconds;

  @override
  double get activeSeconds => totalSeconds;

  double get bestSeconds {
    final current = currentSeconds;
    final best = _timer.bestHoldSeconds;
    return best > current ? best : current;
  }

  /// The side being timed, or null.
  String? get activeSide => _timer.activeSide;

  /// Total for each of 'left' and 'right'; empty if the exercise has no sides.
  Map<String, double> get secondsBySide => {
    if (_hold.perSide)
      for (final side in _sides)
        side:
            _timer.holds
                .where((hold) => hold.side == side)
                .fold(0.0, (sum, hold) => sum + hold.seconds) +
            (_timer.activeSide == side ? currentSeconds : 0.0),
  };

  /// Finished holds.
  int get holds => _timer.holds.length;

  double get badFormSeconds => _timer.badFormSeconds;

  @override
  int? get doneRightPercent => donePercent(totalSeconds, badFormSeconds);
}
