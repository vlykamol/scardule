/// A roadmap played through: each exercise ends at its target and leads to the next. Poses
/// are made up, as there is no camera here. Also checks that the screen leaves nothing behind.
library;

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:leak_tracker_flutter_testing/leak_tracker_flutter_testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:scardule/home.dart';
import 'package:scardule/main.dart';
import 'package:scardule/pose_service.dart';
import 'package:scardule/routines.dart';

import 'counting/poses.dart';

void main() {
  // Every controller, notifier and layer made here must be disposed of by the end.
  LeakTesting.enable();

  testWidgets(
    'reaching a step\'s target offers the next one, then completes',
    experimentalLeakTesting: LeakTesting.settings.withTrackedAll(),
    (tester) async {
      rootBundle.clear();
      final messenger = tester.binding.defaultBinaryMessenger;
      messenger.setMockStreamHandler(
        const EventChannel('dev.fluttercommunity.plus/sensors/accelerometer'),
        MockStreamHandler.inline(
          onListen: (_, sink) {
            for (var i = 0; i < 5; i++) {
              sink.success([0.0, 9.8, 0.0, 0.0]);
            }
          },
        ),
      );
      messenger.setMockMethodCallHandler(
        const MethodChannel('dev.fluttercommunity.plus/sensors/method'),
        (_) async => null,
      );
      messenger.setMockMethodCallHandler(screenChannel, (_) async => null);
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(390, 844);
      addTearDown(tester.view.reset);

      Future<void> settle() async {
        for (var i = 0; i < 10; i++) {
          await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
          await tester.pump(const Duration(milliseconds: 100));
        }
      }

      final done = <int>[];
      await tester.pumpWidget(
        MaterialApp(
          theme: ThemeData.dark(),
          home: WorkoutScreen(
            session: Session(),
            steps: const [RoutineStep('squat', 2), RoutineStep('squat', 1)],
            onStepDone: done.add,
          ),
        ),
      );
      await settle();

      var seconds = 0.0;
      Future<void> squat(int reps) async {
        final dynamic screen = tester.state(find.byType(WorkoutScreen));
        for (final angle in [...List.filled(10, 170), ...angles(70, reps: reps), ...List.filled(10, 170)]) {
          if (find.text('Stop').evaluate().isEmpty) break;
          screen.seePose(
            PoseUpdate(
              squatPose(angle.toDouble(), seconds, 85 - (170 - angle) / 100 * 15),
              width: 480,
              height: 640,
              latencyMs: 0,
              modelMs: 0,
              hasVisibility: true,
            ),
          );
          seconds += 1 / fps;
          await tester.pump();
        }
      }

      Future<void> start() async {
        await tester.tap(find.text('Start'));
        for (var i = 0; i < 5; i++) {
          await tester.pump(const Duration(seconds: 1));
        }
      }

      expect(find.text('Goal: 2 squats'), findsOneWidget);
      await start();
      await squat(3);
      expect(done, [1]);
      expect(find.text('Next: 1 squat'), findsOneWidget);

      await tester.tap(find.text('Next: 1 squat'));
      await settle();
      await start();
      await squat(1);
      expect(done, [1, 2]);
      expect(find.text('Roadmap complete'), findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      await settle();
    },
  );
}
