/// Pose results per second while a person is in view: now, on average, and over the slowest
/// ten seconds.
///
/// Results with nobody in them are cheaper to make, so they are left out. The prototype
/// passes if the figures stay at 15 or more for 15 minutes.
library;

import 'dart:collection';

class SpeedMeter {
  static const _window = 10.0;

  /// When each result with a person arrived, over the last ten seconds.
  final Queue<double> _recent = Queue();
  double? _first;
  double _time = 0;

  /// Start of the current unbroken stretch with a person in view.
  double? _since;
  double? _previous;
  int _results = 0;
  int _seen = 0;
  double _timeSeen = 0;

  /// Lowest rate over any ten seconds with a person in view, or null before the first.
  double? lowest;

  double now = 0;

  void add(double seconds, {required bool person}) {
    _first ??= seconds;
    _results++;
    if (person) {
      _seen++;
      if (_previous != null) _timeSeen += seconds - _previous!;
      _previous = seconds;
      _since ??= seconds;
      _recent.add(seconds);
    } else {
      _previous = null;
      _since = null;
      _recent.clear();
    }
    tick(seconds);
  }

  /// No frames are being sent to the model, so the quiet that follows is not slowness.
  void pause() {
    _previous = null;
    _since = null;
    _recent.clear();
    now = 0;
  }

  /// Brings the figures up to date, so that a model that stops answering shows as slow.
  void tick(double seconds) {
    if (_first == null) return;
    _time = seconds;
    while (_recent.isNotEmpty && seconds - _recent.first > _window) {
      _recent.removeFirst();
    }
    final since = _since;
    if (since == null) {
      now = 0;
      return;
    }
    final span = (seconds - since).clamp(0.0, 2.0);
    final lately = _recent.where((time) => time > seconds - 2).length;
    now = span > 0.5 ? lately / span : 0;
    if (seconds - since >= _window) {
      final rate = _recent.length / _window;
      if (lowest == null || rate < lowest!) lowest = rate;
    }
  }

  /// Seconds since the first result.
  double get elapsed => _first == null ? 0 : _time - _first!;

  double get average => _timeSeen > 0 ? (_seen - 1) / _timeSeen : 0;

  int? get seenPercent => _results == 0 ? null : (100 * _seen / _results).round();
}
