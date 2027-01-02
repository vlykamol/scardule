import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:scardule/history.dart';
import 'package:scardule/progress_page.dart';

void main() {
  late Directory folder;
  setUp(() => folder = Directory.systemTemp.createTempSync('progress'));
  tearDown(() => folder.deleteSync(recursive: true));

  Future<void> show(WidgetTester tester, History? history, TargetPlatform platform) async {
    tester.view.physicalSize = const Size(390, 844);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(
      MaterialApp(
        theme: ThemeData.dark().copyWith(platform: platform),
        home: ProgressPage(history: history, today: DateTime(2027, 1, 20)), // A Wednesday
      ),
    );
  }

  testWidgets('encourages starting when there is nothing', (tester) async {
    await show(tester, null, TargetPlatform.iOS);
    expect(find.textContaining('Your first set'), findsOneWidget);
    expect(find.textContaining('All time: 0 reps'), findsOneWidget);
  });

  for (final platform in [TargetPlatform.iOS, TargetPlatform.android]) {
    testWidgets('totals each period without overflow on $platform', (tester) async {
      final history = (await tester.runAsync(() async {
        final history = await History.open(folder.path);
        Future<void> add(DateTime when, int reps, {String exercise = 'squat', double hold = 0}) =>
            history.add(
              WorkoutRecord(
                when: when,
                exercise: exercise,
                reps: reps,
                holdSeconds: hold,
                calories: 99999,
              ),
            );
        await add(DateTime(2027, 1, 20, 9), 11);
        await add(DateTime(2027, 1, 18, 9), 22, exercise: 'push-up'); // Monday
        await add(DateTime(2027, 1, 2, 9), 44);
        await add(DateTime(2025, 6, 1, 9), 99999, exercise: 'crunch');
        await add(DateTime(2027, 1, 20, 10), 0, exercise: 'plank', hold: 99999);
        return history;
      }))!;
      await show(tester, history, platform);
      expect(find.text('11'), findsWidgets);
      for (final (name, reps) in [('Week', 33), ('Month', 77), ('Year', 77), ('All time', 100076)]) {
        await tester.tap(find.text(name));
        await tester.pumpAndSettle();
        expect(find.text('$reps'), findsWidgets, reason: name);
        expect(tester.takeException(), isNull, reason: name);
      }
      await tester.scrollUntilVisible(find.text('Plank'), 200);
      expect(find.text('1666:39'), findsWidgets);
      expect(tester.takeException(), isNull);
    });
  }
}
