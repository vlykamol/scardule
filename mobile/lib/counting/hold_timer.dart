/// Times holds from frame timestamps. Ports `exercises/hold_timer.py`.
///
/// All times are whole microseconds, like Python's `datetime`.
library;

import 'dart:math' as math;

double secondsBetween(int from, int to) => (to - from) / 1000000;

enum HoldState {
  /// Not in position.
  idle,

  /// Good form, waiting for the start delay.
  confirming,

  /// Timing a hold.
  holding,

  /// Form broken for the grace period; waiting to recover or end.
  paused,
}

/// A finished hold.
class Hold {
  const Hold(this.seconds, this.side);

  final double seconds;

  /// 'left', 'right', or null if the exercise has no sides.
  final String? side;
}

/// Tracks hold durations with a start delay, forgiveness of flicker, pause and
/// timeout.
class HoldTimer {
  HoldTimer({
    required this.startDelaySeconds,
    required this.graceSeconds,
    required this.endTimeoutSeconds,
  });

  final double startDelaySeconds, graceSeconds, endTimeoutSeconds;

  HoldState _state = HoldState.idle;
  final List<Hold> _holds = [];
  int? _confirmStart, _segmentStart, _breakStart;
  int? _badFormSince; // Set if the last frame had bad form
  double _accumulated = 0.0;
  double _breakBad = 0.0; // Bad form seen in the current break
  double _badForm = 0.0;
  String? _side;

  HoldState get state => _state;
  String? get activeSide => _side;
  List<Hold> get holds => List.unmodifiable(_holds);

  /// Time in bad form between good stretches of a hold. Leaves out short breaks,
  /// frames where the form could not be seen, and the break that ends a hold.
  double get badFormSeconds => _badForm;

  /// Good-form seconds of the running hold at [now].
  double currentElapsed(int now) {
    final start = _segmentStart;
    if (_state == HoldState.holding && start != null) {
      return _accumulated + math.max(0.0, secondsBetween(start, now));
    }
    return _state == HoldState.paused ? _accumulated : 0.0;
  }

  double get bestHoldSeconds => math.max(
    _holds.fold(0.0, (best, h) => math.max(best, h.seconds)),
    _accumulated,
  );

  /// Takes one frame's verdict. [formVisible] is false if the pose was too
  /// unclear to judge the form.
  void update(int now, bool valid, {String? side, bool formVisible = true}) {
    // Each frame's verdict applies until the next frame arrives
    final since = _badFormSince;
    if (since != null && _breakStart != null) {
      _breakBad += math.max(0.0, secondsBetween(since, now));
    }
    _badFormSince = formVisible && !valid ? now : null;

    switch (_state) {
      case HoldState.idle:
        if (valid) {
          _state = HoldState.confirming;
          _confirmStart = now;
          _side = side;
        }
      case HoldState.confirming:
        _updateConfirming(now, valid);
      case HoldState.holding:
        _updateHolding(now, valid);
      case HoldState.paused:
        _updatePaused(now, valid);
    }
  }

  void _updateConfirming(int now, bool valid) {
    if (!valid) {
      _clearActive();
      return;
    }
    if (secondsBetween(_confirmStart!, now) >= startDelaySeconds) {
      // Time counts from when good form began, so a 30s hold reads about 30s
      _state = HoldState.holding;
      _segmentStart = _confirmStart;
      _accumulated = 0.0;
      _breakStart = null;
    }
  }

  void _updateHolding(int now, bool valid) {
    if (valid) {
      // Flicker shorter than the grace period is ignored
      _breakStart = null;
      _breakBad = 0.0;
      return;
    }
    final breakStart = _breakStart;
    if (breakStart == null) {
      _breakStart = now;
      return;
    }
    final broken = secondsBetween(breakStart, now);
    if (broken >= graceSeconds) {
      final start = _segmentStart;
      if (start != null) {
        _accumulated += math.max(0.0, secondsBetween(start, breakStart));
      }
      _segmentStart = null;
      _state = HoldState.paused;
      if (broken >= endTimeoutSeconds) finish();
    }
  }

  void _updatePaused(int now, bool valid) {
    if (valid) {
      _state = HoldState.holding;
      _segmentStart = now;
      _breakStart = null;
      _badForm += _breakBad;
      _breakBad = 0.0;
      return;
    }
    final breakStart = _breakStart;
    if (breakStart != null &&
        secondsBetween(breakStart, now) >= endTimeoutSeconds) {
      finish();
    }
  }

  /// Saves the running hold, if there is one.
  void finish() {
    if (_state != HoldState.holding && _state != HoldState.paused) {
      _clearActive();
      return;
    }
    var duration = _accumulated;
    final start = _segmentStart;
    if (_state == HoldState.holding && start != null) {
      duration += math.max(0.0, secondsBetween(start, _breakStart ?? start));
    }
    _holds.add(Hold(math.max(0.0, duration), _side));
    _clearActive();
  }

  /// Like [finish], with a running stretch ending at [now].
  void finishAt(int now) {
    final start = _segmentStart;
    if (_state == HoldState.holding && start != null) {
      _accumulated += math.max(0.0, secondsBetween(start, _breakStart ?? now));
      _segmentStart = null;
    }
    finish();
  }

  void _clearActive() {
    _state = HoldState.idle;
    _confirmStart = null;
    _segmentStart = null;
    _accumulated = 0.0;
    _breakStart = null;
    _breakBad = 0.0;
    _side = null;
  }

  void reset() {
    _holds.clear();
    _badFormSince = null;
    _badForm = 0.0;
    _clearActive();
  }
}
