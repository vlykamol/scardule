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

/// What one exercise came to over a day or longer.
class Totals {
  int sets = 0, reps = 0;
  double holdSeconds = 0, durationSeconds = 0, calories = 0;

  void add(Totals other) {
    sets += other.sets;
    reps += other.reps;
    holdSeconds += other.holdSeconds;
    durationSeconds += other.durationSeconds;
    calories += other.calories;
  }

  List<num> toJson() => [sets, reps, holdSeconds, durationSeconds, calories];
}

/// The stretch of time a figure covers. Weeks start on Monday.
enum Period { today, week, month, year, all }

/// The first day of [period], or null for all time.
DateTime? startOf(Period period, DateTime now) => switch (period) {
  Period.today => DateTime(now.year, now.month, now.day),
  Period.week => DateTime(now.year, now.month, now.day - now.weekday + 1),
  Period.month => DateTime(now.year, now.month),
  Period.year => DateTime(now.year),
  Period.all => null,
};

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

  /// Totals by day and exercise. Never trimmed, so that yearly and all-time figures
  /// stay true after old workouts leave [records]. A year of daily use is about 50 kB.
  final Map<DateTime, Map<String, Totals>> _days = {};
  double? _bodyWeightKg;
  Future<void> _saving = Future.value();

  /// Newest first.
  List<WorkoutRecord> get records => List.unmodifiable(_records);

  double? get bodyWeightKg => _bodyWeightKg;

  /// The days with at least one workout.
  Set<DateTime> get days => _days.keys.toSet();

  /// What was done on [day], by exercise.
  Map<String, Totals> on(DateTime day) => between(day, day);

  /// Totals by exercise from the day [from] to the day [to], both included. A null [from]
  /// means since the start.
  Map<String, Totals> between(DateTime? from, DateTime to) {
    final result = <String, Totals>{};
    for (final MapEntry(key: day, value: exercises) in _days.entries) {
      if (day.isAfter(to) || (from != null && day.isBefore(DateTime(from.year, from.month, from.day)))) {
        continue;
      }
      for (final MapEntry(:key, :value) in exercises.entries) {
        (result[key] ??= Totals()).add(value);
      }
    }
    return result;
  }

  /// Saved in the background; see [saved]. A weight that is not a positive
  /// number unsets it.
  set bodyWeightKg(double? kg) {
    _bodyWeightKg = _validWeight(kg);
    _save().ignore();
  }

  /// Completes when everything changed so far is on disk.
  Future<void> get saved => _saving;

  Future<void> add(WorkoutRecord record) {
    _count(record);
    _records.add(record);
    _sortAndCap();
    return _save();
  }

  /// Deletes all workouts. The body weight stays.
  Future<void> clear() {
    _records.clear();
    _days.clear();
    return _save();
  }

  void _count(WorkoutRecord r) {
    final when = r.when.toLocal();
    final day = _days[DateTime(when.year, when.month, when.day)] ??= {};
    (day[r.exercise] ??= Totals()).add(
      Totals()
        ..sets = 1
        ..reps = r.reps
        ..holdSeconds = r.holdSeconds
        ..durationSeconds = r.durationSeconds
        ..calories = r.calories,
    );
  }

  void _loadDays(Map<dynamic, dynamic> days) {
    for (final MapEntry(:key, :value) in days.entries) {
      final day = DateTime.tryParse('$key');
      if (day == null || value is! Map) continue;
      for (final MapEntry(key: exercise, value: row) in value.entries) {
        if (row is! List || row.length != 5 || row.any((n) => n is! num || !n.isFinite)) continue;
        (_days[day] ??= {})['$exercise'] = Totals()
          ..sets = (row[0] as num).toInt()
          ..reps = (row[1] as num).toInt()
          ..holdSeconds = (row[2] as num).toDouble()
          ..durationSeconds = (row[3] as num).toDouble()
          ..calories = (row[4] as num).toDouble();
      }
    }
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
    // A history saved before totals were kept is added up once.
    final days = data['days'];
    if (days is Map) {
      _loadDays(days);
    } else {
      _records.forEach(_count);
    }
    _sortAndCap();
  }

  /// Writes one change at a time, through a second file, so that closing the
  /// app halfway leaves the old history.
  Future<void> _save() {
    final text = jsonEncode({
      'bodyWeightKg': _bodyWeightKg,
      'records': [for (final record in _records) record.toJson()],
      'days': {
        for (final MapEntry(key: day, value: exercises) in _days.entries)
          day.toIso8601String().substring(0, 10): {
            for (final MapEntry(:key, :value) in exercises.entries) key: value.toJson(),
          },
      },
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
