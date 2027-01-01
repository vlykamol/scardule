/// Finished workouts and the body weight, in one small JSON file on the phone.
/// The phone's counterpart of the Python app's `storage/`.
library;

import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';

/// One finished set.
class WorkoutRecord {
  const WorkoutRecord({
    required this.when,
    required this.exercise,
    this.reps = 0,
    this.missed = 0,
    this.holdSeconds = 0.0,
    this.durationSeconds = 0.0,
    this.doneRightPercent,
    this.calories = 0.0,
  });

  /// Throws if a field is missing or of the wrong type.
  factory WorkoutRecord.fromJson(Map<String, dynamic> json) => WorkoutRecord(
    when: DateTime.parse(json['when'] as String),
    exercise: json['exercise'] as String,
    reps: (json['reps'] as num).toInt(),
    missed: (json['missed'] as num).toInt(),
    holdSeconds: (json['holdSeconds'] as num).toDouble(),
    durationSeconds: (json['durationSeconds'] as num).toDouble(),
    doneRightPercent: (json['doneRightPercent'] as num?)?.toInt(),
    calories: (json['calories'] as num).toDouble(),
  );

  final DateTime when;
  final String exercise;
  final int reps, missed;
  final double holdSeconds, durationSeconds;
  final int? doneRightPercent;
  final double calories;

  Map<String, dynamic> toJson() => {
    'when': when.toIso8601String(),
    'exercise': exercise,
    'reps': reps,
    'missed': missed,
    'holdSeconds': holdSeconds,
    'durationSeconds': durationSeconds,
    'doneRightPercent': doneRightPercent,
    'calories': calories,
  };
}

class History {
  History._(this._file);

  /// How many workouts are kept; the oldest go first.
  static const maxRecords = 500;

  /// Reads the history in [folder], by default the app's documents. A damaged
  /// file gives what can still be read, which may be nothing.
  static Future<History> open([String? folder]) async {
    final path = folder ?? (await getApplicationDocumentsDirectory()).path;
    final history = History._(File('$path/history.json'));
    await history._load();
    return history;
  }

  final File _file;
  final List<WorkoutRecord> _records = []; // Newest first
  double? _bodyWeightKg;
  Future<void> _saving = Future.value();

  /// Newest first.
  List<WorkoutRecord> get records => List.unmodifiable(_records);

  double? get bodyWeightKg => _bodyWeightKg;

  /// Saved in the background; see [saved]. A weight that is not a positive
  /// number unsets it.
  set bodyWeightKg(double? kg) {
    _bodyWeightKg = _validWeight(kg);
    _save().ignore();
  }

  /// Completes when everything changed so far is on disk.
  Future<void> get saved => _saving;

  Future<void> add(WorkoutRecord record) {
    _records.add(record);
    _sortAndCap();
    return _save();
  }

  /// Deletes all workouts. The body weight stays.
  Future<void> clear() {
    _records.clear();
    return _save();
  }

  static double? _validWeight(Object? kg) =>
      kg is num && kg > 0 && kg.isFinite ? kg.toDouble() : null;

  void _sortAndCap() {
    _records.sort((a, b) => b.when.compareTo(a.when));
    if (_records.length > maxRecords) {
      _records.removeRange(maxRecords, _records.length);
    }
  }

  Future<void> _load() async {
    final Object? data;
    try {
      data = jsonDecode(await _file.readAsString());
    } on FileSystemException {
      return; // Not there yet, or not readable
    } on FormatException {
      return;
    }
    if (data is! Map) return;
    _bodyWeightKg = _validWeight(data['bodyWeightKg']);
    final records = data['records'];
    if (records is! List) return;
    for (final item in records) {
      try {
        _records.add(WorkoutRecord.fromJson(item as Map<String, dynamic>));
      } on TypeError {
        continue; // One bad record does not lose the others
      } on FormatException {
        continue;
      } on UnsupportedError {
        continue; // A number too large for a whole number
      }
    }
    _sortAndCap();
  }

  /// Writes one change at a time, through a second file, so that closing the
  /// app halfway leaves the old history.
  Future<void> _save() {
    final text = jsonEncode({
      'bodyWeightKg': _bodyWeightKg,
      'records': [for (final record in _records) record.toJson()],
    });
    final write = _saving.catchError((_) {}).then((_) async {
      final temporary = File('${_file.path}.tmp');
      await temporary.writeAsString(text, flush: true);
      await temporary.rename(_file.path);
    });
    _saving = write;
    return write;
  }
}
