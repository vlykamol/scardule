/// Keeps the body points of a session on the phone, so a wrong count can be looked into.
///
/// One JSON object per line, in the same shape as the desktop tester's poses. No pictures
/// are saved. The files show up in the Files app under Scardule.
library;

import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';

import 'counting/counting.dart';

class SessionLog {
  SessionLog._(this._sink, this.name, this._maxBytes);

  /// About 15 minutes of counting.
  static const maxBytes = 50 * 1000 * 1000;

  /// How many sessions are kept, the new one included.
  static const keep = 3;

  static Future<SessionLog> open() async => openIn(await getApplicationDocumentsDirectory());

  static Future<SessionLog> openIn(
    Directory folder, {
    int maxBytes = maxBytes,
    int keep = keep,
  }) async {
    await _removeOld(folder, keep - 1);
    final stamp = DateTime.now().toIso8601String().substring(0, 19).replaceAll(':', '-');
    final name = 'session-$stamp.jsonl';
    return SessionLog._(File('${folder.path}/$name').openWrite(), name, maxBytes);
  }

  /// Keeps the newest [count] sessions that hold anything, and deletes the others.
  static Future<void> _removeOld(Directory folder, int count) async {
    final sessions = [
      await for (final entry in folder.list())
        if (entry is File && RegExp(r'session-[^/]*\.jsonl$').hasMatch(entry.path)) entry,
    ]..sort((a, b) => b.path.compareTo(a.path)); // names are times, so newest first
    var kept = 0;
    for (final session in sessions) {
      if (kept < count && await session.length() > 0) {
        kept++;
      } else {
        await session.delete();
      }
    }
  }

  final IOSink _sink;
  final String name;
  final int _maxBytes;
  int _written = 0;
  bool _closed = false;

  /// [context] is saved with the frame: the exercise, camera and so on. Frames past the
  /// size limit are dropped.
  void add(PoseFrame frame, Map<String, Object?> context) {
    if (_closed || _written >= _maxBytes) return;
    // Five decimals is finer than the model can see, and much shorter.
    double short(double value) => (value * 1e5).roundToDouble() / 1e5;
    Map<String, List<double>> points(Map<String, Landmark> landmarks) => {
      for (final MapEntry(:key, :value) in landmarks.entries)
        key: [short(value.x), short(value.y), short(value.z), short(value.confidence)],
    };
    final line = jsonEncode({
      ...context,
      't': frame.seconds,
      'c': short(frame.confidence),
      'a': frame.aspectRatio,
      'i': points(frame.landmarks),
      'w': points(frame.worldLandmarks),
    });
    _written += line.length + 1;
    _sink.writeln(line);
  }

  Future<void> close() async {
    if (_closed) return;
    _closed = true;
    await _sink.close();
  }
}
