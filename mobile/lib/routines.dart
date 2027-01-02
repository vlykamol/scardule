/// The user's roadmaps: exercises done one after another, on chosen weekdays at a set time.
/// Kept in one small JSON file on the phone.
library;

import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';

import 'menu.dart';

/// One exercise of a roadmap.
class RoutineStep {
  const RoutineStep(this.exercise, this.target);

  final String exercise;

  /// Reps, or seconds for a hold.
  final int target;

  bool get isHold => holdExercises.contains(exercise);

  /// As shown: "10 push-ups", "45 s plank", "1 min plank".
  String get label {
    if (isHold) {
      final time = target % 60 == 0 ? '${target ~/ 60} min' : '$target s';
      return '$time ${exerciseTitle(exercise).toLowerCase()}';
    }
    final plural = target == 1
        ? exercise
        : exercise == 'crunch'
        ? 'crunches'
        : '${exercise}s';
    return '$target $plural';
  }
}

class Routine {
  const Routine({
    required this.id,
    required this.name,
    required this.steps,
    required this.days,
    required this.minuteOfDay,
    this.remind = true,
  });

  /// Throws if a field is missing or of the wrong type.
  factory Routine.fromJson(Map<String, dynamic> json) => Routine(
    id: json['id'] as String,
    name: json['name'] as String,
    steps: [
      for (final step in json['steps'] as List)
        if (exercises.contains((step as Map)['exercise']))
          RoutineStep(step['exercise'] as String, (step['target'] as int).clamp(1, maxTarget)),
    ],
    days: {
      for (final day in json['days'] as List)
        if (day is int && day >= 1 && day <= 7) day,
    },
    minuteOfDay: (json['minuteOfDay'] as int).clamp(0, 24 * 60 - 1),
    remind: json['remind'] as bool? ?? true,
  );

  static const maxTarget = 600;

  final String id, name;
  final List<RoutineStep> steps;

  /// Weekdays as in [DateTime.weekday]: 1 is Monday.
  final Set<int> days;

  /// When it is due, in minutes after midnight.
  final int minuteOfDay;
  final bool remind;

  int get hour => minuteOfDay ~/ 60;
  int get minute => minuteOfDay % 60;

  /// "09:00".
  String get time => '${hour.toString().padLeft(2, '0')}:${minute.toString().padLeft(2, '0')}';

  static const dayNames = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];

  /// "Mon, Tue", "Every day", "Weekdays" or "Not scheduled".
  String get when {
    if (days.isEmpty) return 'Not scheduled';
    if (days.length == 7) return 'Every day';
    if (days.length == 5 && days.every((day) => day <= 5)) return 'Weekdays';
    return [for (final day in days.toList()..sort()) dayNames[day - 1]].join(', ');
  }

  Map<String, dynamic> toJson() => {
    'id': id,
    'name': name,
    'steps': [
      for (final step in steps) {'exercise': step.exercise, 'target': step.target},
    ],
    'days': days.toList()..sort(),
    'minuteOfDay': minuteOfDay,
    'remind': remind,
  };
}

class Routines {
  Routines._(this._file);

  /// iOS holds 64 waiting alerts; seven days of eight roadmaps leaves room for the lock's.
  static const maxRoutines = 8, maxSteps = 20;

  static Future<Routines> open([String? folder]) async {
    final path = folder ?? (await getApplicationDocumentsDirectory()).path;
    final routines = Routines._(File('$path/routines.json'));
    await routines._load();
    return routines;
  }

  final File _file;
  final List<Routine> _all = [];

  /// Steps finished, by day and roadmap.
  final Map<String, Map<String, int>> _done = {};
  Future<void> _saving = Future.value();

  /// In the order they are due in a day.
  List<Routine> get all => List.unmodifiable(_all);

  bool get isFull => _all.length >= maxRoutines;

  /// Those due on [day], earliest first.
  List<Routine> on(DateTime day) => [
    for (final routine in _all)
      if (routine.days.contains(day.weekday)) routine,
  ];

  /// Adds the roadmap, or replaces the one with its id.
  Future<void> put(Routine routine) {
    final at = _all.indexWhere((r) => r.id == routine.id);
    if (at >= 0) {
      _all[at] = routine;
    } else if (!isFull) {
      _all.add(routine);
    }
    _sort();
    return _save();
  }

  Future<void> remove(String id) {
    _all.removeWhere((r) => r.id == id);
    for (final day in _done.values) {
      day.remove(id);
    }
    return _save();
  }

  /// How many steps of the roadmap are finished on [day].
  int doneSteps(String id, DateTime day) => _done[_key(day)]?[id] ?? 0;

  Future<void> markDone(String id, DateTime day, int steps) {
    (_done[_key(day)] ??= {})[id] = steps;
    // Only today's progress is ever read back; a few weeks are plenty.
    final keys = _done.keys.toList()..sort();
    for (final key in keys.take(keys.length > 30 ? keys.length - 30 : 0)) {
      _done.remove(key);
    }
    return _save();
  }

  /// What the phone needs to raise the alerts.
  List<Map<String, Object>> get reminders => [
    for (final routine in _all)
      if (routine.remind && routine.days.isNotEmpty && routine.steps.isNotEmpty)
        {
          'id': routine.id,
          'title': 'Time for ${routine.name}',
          'body': routine.steps.map((step) => step.label).join(', '),
          'days': routine.days.toList()..sort(),
          'hour': routine.hour,
          'minute': routine.minute,
        },
  ];

  static String _key(DateTime day) => day.toIso8601String().substring(0, 10);

  void _sort() => _all.sort((a, b) => a.minuteOfDay.compareTo(b.minuteOfDay));

  Future<void> _load() async {
    final Object? data;
    try {
      data = jsonDecode(await _file.readAsString());
    } on FileSystemException {
      return; // Not there yet
    } on FormatException {
      return;
    }
    if (data is! Map) return;
    final list = data['routines'];
    for (final item in list is List ? list : const []) {
      try {
        _all.add(Routine.fromJson(item as Map<String, dynamic>));
      } on TypeError {
        continue; // One bad roadmap does not lose the others
      }
    }
    final done = data['done'];
    if (done is Map) {
      for (final MapEntry(:key, :value) in done.entries) {
        if (value is! Map) continue;
        _done['$key'] = {
          for (final MapEntry(key: id, value: steps) in value.entries)
            if (steps is int) '$id': steps,
        };
      }
    }
    _sort();
  }

  /// One write at a time, through a second file, as the history does.
  Future<void> _save() {
    final text = jsonEncode({
      'routines': [for (final routine in _all) routine.toJson()],
      'done': _done,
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
