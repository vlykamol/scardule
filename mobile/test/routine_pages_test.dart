import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:scardule/routine_pages.dart';
import 'package:scardule/routines.dart';

void main() {
  for (final platform in [TargetPlatform.iOS, TargetPlatform.android]) {
    testWidgets('creates a roadmap and deletes it (${platform.name})', (tester) async {
      tester.view.physicalSize = const Size(390, 844);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);

      final folder = (await tester.runAsync(() => Directory.systemTemp.createTemp('routines')))!;
      addTearDown(() => folder.deleteSync(recursive: true));
      final routines = (await tester.runAsync(() => Routines.open(folder.path)))!;
      var changes = 0;

      await tester.pumpWidget(
        MaterialApp(
          theme: ThemeData.dark().copyWith(platform: platform),
          home: RoutinesPage(
            routines: routines,
            onStart: (_) {},
            onChanged: () async => changes++,
          ),
        ),
      );

      Future<void> tap(Finder finder) async {
        await tester.ensureVisible(finder);
        await tester.pumpAndSettle();
        await tester.tap(finder);
        await tester.pumpAndSettle();
      }

      // The file is written in real time, the page moves on in test time.
      Future<void> written() async {
        for (var i = 0; i < 5; i++) {
          await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 40)));
          await tester.pumpAndSettle();
        }
      }

      await tap(find.text('Create a roadmap'));
      await tap(find.text('Mon'));
      await tap(find.text('Tue'));
      for (final exercise in ['Push-up', 'Plank']) {
        await tap(find.text('Add exercise'));
        await tap(find.text(exercise));
      }
      await tap(find.byTooltip('Move up: Plank'));
      await tap(find.byTooltip('More: Push-up'));

      // The time picker opens and closes.
      await tap(find.text('09:00'));
      await tap(find.text(platform == TargetPlatform.iOS ? 'Done' : 'OK'));

      await tap(find.text('Save'));
      await written();
      expect(changes, 1);
      expect(find.text('Roadmap 1'), findsOneWidget);
      expect(find.text('Mon, Tue at 09:00'), findsOneWidget);

      final saved = (await tester.runAsync(() => Routines.open(folder.path)))!.all.single;
      expect(saved.days, {1, 2});
      expect([for (final step in saved.steps) step.label], ['1 min plank', '11 push-ups']);

      await tap(find.text('Roadmap 1'));
      await tap(find.text('Delete'));
      await tap(find.text('Delete').last); // The dialog's
      await written();
      expect(changes, 2);
      expect(find.text('Create a roadmap'), findsOneWidget);
      expect((await tester.runAsync(() => Routines.open(folder.path)))!.all, isEmpty);
      expect(tester.takeException(), isNull);
    });
  }
}
