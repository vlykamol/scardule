/// The whole screen with a pretend motion sensor. There is no camera here, so this covers
/// the choice of exercise, the request to turn the phone, and that both layouts fit.
library;

import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:scardule/exercise_icons.dart';
import 'package:scardule/main.dart';

const _sensor = EventChannel('dev.fluttercommunity.plus/sensors/accelerometer');

const _upright = [0.0, 9.8, 0.0];
const _sideways = [9.8, 0.0, 0.0];
const _flat = [0.0, 0.0, 9.8];

/// An iPhone 13 to 15 in points.
const _tall = Size(390, 844);
const _wide = Size(844, 390);

void main() {
  late MockStreamHandlerEventSink sensor;

  /// Reading an exercise file takes real time and then needs the test's clock to move on.
  Future<void> settle(WidgetTester tester) async {
    for (var i = 0; i < 10; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 20)));
      await tester.pump(const Duration(milliseconds: 100));
    }
  }

  Future<void> hold(WidgetTester tester, List<double> gravity, Size screen) async {
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = screen;
    for (var i = 0; i < 20; i++) {
      sensor.success([...gravity, 0.0]);
    }
    await tester.pump();
  }

  /// What the app last asked of the screen lock.
  final awake = <bool>[];

  var exits = 0;

  Future<void> open(WidgetTester tester, {Duration idleAfter = idleLimit}) async {
    awake.clear();
    // A file read begun in an earlier test never finishes in this one.
    rootBundle.clear();
    final messenger = tester.binding.defaultBinaryMessenger;
    messenger.setMockStreamHandler(
      _sensor,
      MockStreamHandler.inline(
        onListen: (_, sink) {
          sensor = sink;
        },
      ),
    );
    messenger.setMockMethodCallHandler(
      const MethodChannel('dev.fluttercommunity.plus/sensors/method'),
      (_) async => null,
    );
    messenger.setMockMethodCallHandler(screenChannel, (call) async {
      awake.add(call.arguments as bool);
      return null;
    });
    addTearDown(tester.view.reset);
    tester.view.devicePixelRatio = 1;
    tester.view.physicalSize = _tall;
    await tester.pumpWidget(ScarduleApp(idleAfter: idleAfter, onExit: () => exits++));
    await settle(tester);
  }

  /// From the home screen, or back to it first, into an exercise.
  Future<void> choose(WidgetTester tester, String exercise) async {
    if (find.byTooltip('Back').evaluate().isNotEmpty) {
      await tester.tap(find.byTooltip('Back').last);
      await settle(tester);
    }
    tester.view.physicalSize = _tall;
    await tester.pump();
    final card = find.text('${exercise[0].toUpperCase()}${exercise.substring(1)}');
    await tester.scrollUntilVisible(card, 200, scrollable: find.byType(Scrollable).first);
    await tester.ensureVisible(card);
    await tester.pumpAndSettle();
    await tester.tap(card);
    await settle(tester);
  }

  testWidgets('squat asks for an upright phone', (tester) async {
    await open(tester);
    await choose(tester, 'squat');

    await hold(tester, _upright, _tall);
    expect(find.text('Counting is paused'), findsNothing);

    await hold(tester, _sideways, _wide);
    expect(find.textContaining('Hold the phone upright'), findsOneWidget);

    await hold(tester, _flat, _tall);
    expect(find.textContaining('lying too flat'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('push-up asks for a sideways phone, and fits the screen both ways', (tester) async {
    await open(tester);
    await choose(tester, 'push-up');
    await hold(tester, _upright, _tall);
    expect(find.textContaining('Turn the phone sideways'), findsOneWidget);

    await hold(tester, _sideways, _wide);
    expect(find.text('Counting is paused'), findsNothing);
    expect(find.textContaining('Side view, whole body'), findsOneWidget);
    for (final exercise in ['squat', 'pull-up', 'crunch']) {
      await choose(tester, exercise);
      await hold(tester, _sideways, _wide);
      expect(tester.takeException(), isNull, reason: '$exercise does not fit');
    }
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('with nobody in view it pauses and lets the screen lock', (tester) async {
    await open(tester, idleAfter: const Duration(milliseconds: 100));
    await choose(tester, 'squat');
    await hold(tester, _upright, _tall);
    await settle(tester);
    expect(find.textContaining('Paused to save the battery'), findsOneWidget);
    expect(awake, [true, false]);

    await tester.tap(find.textContaining('Tap to resume'));
    await tester.pump();
    expect(find.textContaining('Paused to save the battery'), findsNothing);
    expect(awake.last, isTrue);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('the home screen has no camera or Start', (tester) async {
    await open(tester);
    expect(find.text('Scardule'), findsOneWidget);
    expect(find.text('0 day streak'), findsOneWidget);
    expect(find.text('Start'), findsNothing);
    expect(awake, isEmpty);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('Start counts down five seconds, and Stop gives the result', (tester) async {
    await open(tester);
    await choose(tester, 'squat');
    await hold(tester, _upright, _tall);
    await tester.tap(find.text('Start'));
    await tester.pump();
    expect(find.text('5'), findsOneWidget);
    for (var second = 0; second < 4; second++) {
      await tester.pump(const Duration(seconds: 1));
    }
    expect(find.text('Get into place'), findsOneWidget);
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Get into place'), findsNothing);
    expect(find.text('missed'), findsOneWidget);
    expect(find.byTooltip('Back'), findsNothing);

    await tester.tap(find.text('Stop'));
    await tester.pump();
    expect(find.text('counted'), findsOneWidget);
    expect(find.text('missed'), findsOneWidget);
    expect(find.text('Start'), findsNothing);
    expect(awake.last, isFalse);
    await tester.tap(find.text('Again'));
    await tester.pump();
    expect(find.text('Start'), findsOneWidget);
    await tester.tap(find.byTooltip('Back'));
    await settle(tester);
    // Home again, still scrolled to the card that was tapped, with its counts.
    expect(find.text('Squat'), findsOneWidget);
    expect(find.text('0 today'), findsWidgets);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('Stop during the countdown cancels it', (tester) async {
    await open(tester);
    await choose(tester, 'squat');
    await hold(tester, _upright, _tall);
    await tester.tap(find.text('Start'));
    await tester.pump(const Duration(seconds: 3));
    await tester.tap(find.text('Stop'));
    await tester.pump(const Duration(seconds: 12));
    expect(find.text('Start'), findsOneWidget);
    expect(find.text('counted'), findsNothing);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('the exit button asks first', (tester) async {
    exits = 0;
    await open(tester);
    Future<void> pressExit() async {
      await tester.tap(find.byTooltip('Menu'));
      await settle(tester);
      await tester.ensureVisible(find.text('Exit'));
      await tester.tap(find.text('Exit'));
      await settle(tester);
    }

    await pressExit();
    await tester.tap(find.text('Stay'));
    await settle(tester);
    expect(exits, 0);
    await pressExit();
    await tester.tap(find.text('Exit'));
    await settle(tester);
    expect(exits, 1);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('a plank shows time held, from the menu with Apple controls', (tester) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
    await open(tester);
    await choose(tester, 'plank');
    await hold(tester, _sideways, _wide);
    await tester.tap(find.text('Start'));
    for (var second = 0; second < 10; second++) {
      await tester.pump(const Duration(seconds: 1));
    }
    expect(find.text('0:00'), findsWidgets);
    await tester.tap(find.text('Stop'));
    await tester.pump();
    expect(find.text('held'), findsOneWidget);
    await tester.pumpWidget(const SizedBox());
    debugDefaultTargetPlatformOverride = null;
  });

  testWidgets('on iPhone a swipe from either side, or mid-screen, goes back', (tester) async {
    debugDefaultTargetPlatformOverride = TargetPlatform.iOS;
    await open(tester);
    for (final (from, by) in [(5.0, 300.0), (200.0, 150.0), (385.0, -150.0)]) {
      await tester.tap(find.byTooltip('Menu'));
      await settle(tester);
      await tester.tap(find.text('History'));
      await settle(tester);
      expect(find.text('0 day streak'), findsNothing);
      await tester.timedDragFrom(Offset(from, 400), Offset(by, 0), const Duration(milliseconds: 300));
      await settle(tester);
      expect(find.text('0 day streak'), findsOneWidget, reason: 'swipe from $from');
    }
    await tester.pumpWidget(const SizedBox());
    debugDefaultTargetPlatformOverride = null;
  });

  testWidgets('App lock is in the menu', (tester) async {
    await open(tester);
    await tester.tap(find.byTooltip('Menu'));
    await settle(tester);
    expect(find.text('App lock'), findsOneWidget);
    // The exercises are on the home screen only, each with its own picture.
    expect(find.descendant(of: find.byType(Drawer), matching: find.text('Squat')), findsNothing);
    expect(find.byType(ExerciseIcon), findsWidgets);
    await tester.pumpWidget(const SizedBox());
  });

  testWidgets('the streak calendar opens from the menu', (tester) async {
    await open(tester);
    await tester.tap(find.byTooltip('Menu'));
    await settle(tester);
    await tester.tap(find.text('Streak'));
    await settle(tester);
    expect(find.text('day streak'), findsOneWidget);
    expect(find.text('Work out today to start one'), findsOneWidget);
    await tester.tap(find.byTooltip('Previous month'));
    await tester.pump();
    expect(tester.takeException(), isNull);
    await tester.pumpWidget(const SizedBox());
  });
}
