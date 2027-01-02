import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:scardule/history.dart';

WorkoutRecord record(int minute, {String exercise = 'squat'}) => WorkoutRecord(
  when: DateTime(2027, 1, 1, 12, minute),
  exercise: exercise,
  reps: 8,
  missed: 2,
  durationSeconds: 40,
  doneRightPercent: 80,
  calories: 3.9,
);

void main() {
  late Directory folder;
  setUp(() => folder = Directory.systemTemp.createTempSync('history'));
  tearDown(() => folder.deleteSync(recursive: true));

  File file() => File('${folder.path}/history.json');

  test('keeps workouts, newest first, and the weight', () async {
    final history = await History.open(folder.path);
    expect(history.records, isEmpty);
    expect(history.bodyWeightKg, null);
    await Future.wait([history.add(record(1)), history.add(record(2))]);
    history.bodyWeightKg = 72.5;
    await history.saved;

    final again = await History.open(folder.path);
    expect(again.records.map((r) => r.when.minute), [2, 1]);
    expect(again.records.first.toJson(), record(2).toJson());
    expect(again.bodyWeightKg, 72.5);

    await again.clear();
    final cleared = await History.open(folder.path);
    expect(cleared.records, isEmpty);
    expect(cleared.bodyWeightKg, 72.5);
  });

  test('a history saved before totals were kept loses nothing and is added up', () async {
    // Exactly as the previous version of the app wrote it: no "days".
    final old = [for (var i = 3; i > 0; i--) record(i).toJson()];
    file().writeAsStringSync(jsonEncode({'bodyWeightKg': 70, 'records': old}));

    final history = await History.open(folder.path);
    expect(history.records.map((r) => r.toJson()).toList(), old);
    expect(history.bodyWeightKg, 70);
    final all = history.between(null, DateTime(2027, 1, 2))['squat']!;
    expect((all.sets, all.reps), (3, 24));
    expect(all.calories, closeTo(11.7, 1e-9));

    // The next save keeps the old workouts, and they are not counted twice after it.
    await history.add(record(4));
    final again = await History.open(folder.path);
    expect(again.records.map((r) => r.toJson()).skip(1).toList(), old);
    expect(again.on(DateTime(2027, 1, 1))['squat']!.reps, 32);
    expect(again.bodyWeightKg, 70);
  });

  test('totals outlive the workouts that are trimmed, and follow the period', () async {
    final history = await History.open(folder.path);
    for (var i = 0; i <= History.maxRecords; i++) {
      await history.add(record(i));
    }
    final now = DateTime(2027, 1, 2, 9);
    for (final (period, reps) in [
      (Period.today, null),
      (Period.week, 8 * 501),
      (Period.year, 8 * 501),
      (Period.all, 8 * 501),
    ]) {
      expect(history.between(startOf(period, now), now)['squat']?.reps, reps, reason: '$period');
    }
    expect((await History.open(folder.path)).between(null, now)['squat']!.reps, 8 * 501);
  });

  test('keeps only the newest 500', () async {
    final history = await History.open(folder.path);
    for (var i = 0; i <= History.maxRecords; i++) {
      await history.add(record(i));
    }
    expect(history.records, hasLength(500));
    expect(history.records.last.when, record(1).when);
  });

  test('reads what it can of a damaged file', () async {
    for (final text in ['', '{"records": [', '[1]', '{"records": 3}']) {
      file().writeAsStringSync(text);
      expect((await History.open(folder.path)).records, isEmpty, reason: text);
    }
    file().writeAsBytesSync([0xff, 0xfe, 0x00]);
    expect((await History.open(folder.path)).records, isEmpty);

    file().writeAsStringSync(
      '{"bodyWeightKg": "heavy", "records": [null, {"when": "x"}, '
      '{"when": "2027-01-01", "exercise": "plank", "reps": 0, "missed": 0, '
      '"holdSeconds": 30, "durationSeconds": 30, "calories": 1.6}]}',
    );
    final history = await History.open(folder.path);
    expect(history.records.single.holdSeconds, 30);
    expect(history.bodyWeightKg, null);
  });
}
